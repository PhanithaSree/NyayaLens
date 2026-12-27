"""Tests of the growing log file, including real separate programs.

Written with unittest and the standard library only, so the same file also runs on a system
without our packages: python3 -m unittest tests.test_durable_log
"""

import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from app.citation import durable_log
from app.citation.durable_log import DurableLog, LogError

WORKER = Path(__file__).with_name("log_worker.py")


def never(lines: list[str]) -> bool:
    return False


class LogTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "log.jsonl"
        self.path.touch()
        self.log = DurableLog(self.path, timeout=0.3)

    def start(self, *arguments: object) -> subprocess.Popen:
        process = subprocess.Popen(
            [sys.executable, "-B", str(WORKER), *map(str, arguments)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )
        self.addCleanup(self.stop, process)
        return process

    @staticmethod
    def stop(process: subprocess.Popen) -> None:
        if process.poll() is None:
            process.kill()
        process.communicate()


class OneProgram(LogTest):
    def test_lines_are_added_in_order(self) -> None:
        self.assertTrue(self.log.append("one", never))
        self.assertTrue(self.log.append("zwei ü", never))
        self.assertEqual(self.log.lines(), ["one", "zwei ü"])
        self.assertEqual(self.path.read_bytes(), "one\nzwei ü\n".encode())

    def test_a_saved_line_is_not_added_again(self) -> None:
        self.log.append("one", never)
        self.assertFalse(self.log.append("one", lambda lines: "one" in lines))
        self.assertEqual(self.log.lines(), ["one"])

    def test_one_entry_is_one_line(self) -> None:
        with self.assertRaises(ValueError):
            self.log.append("one\ntwo", never)

    def test_a_missing_log_is_an_error_and_is_not_created(self) -> None:
        self.path.unlink()
        with self.assertRaises(LogError):
            self.log.lines()
        with self.assertRaises(LogError):
            self.log.append("one", never)
        self.assertFalse(self.path.exists())

    def test_a_log_that_cannot_be_written_is_not_readable_either(self) -> None:
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            self.skipTest("the administrator may write to every file")
        self.path.chmod(0o444)
        self.addCleanup(self.path.chmod, 0o666)
        with self.assertRaises(LogError):
            self.log.lines()

    def test_half_a_line_is_damage(self) -> None:
        self.path.write_bytes(b"one\ntw")  # As after a crash in the middle of writing
        with self.assertRaisesRegex(LogError, "damaged"):
            self.log.lines()
        with self.assertRaisesRegex(LogError, "damaged"):
            self.log.append("three", never)
        self.assertEqual(self.path.read_bytes(), b"one\ntw")

    def test_the_line_is_on_disk_before_append_returns(self) -> None:
        at_sync = []

        def sync(fd: int) -> None:
            at_sync.append(self.path.stat().st_size)

        with mock.patch.object(durable_log.os, "fsync", sync):
            self.log.append("one", never)
        self.assertEqual(at_sync, [4])

    def test_nothing_is_left_when_the_disk_does_not_confirm(self) -> None:
        self.log.append("one", never)
        with mock.patch.object(durable_log.os, "fsync", side_effect=OSError(5, "disk error")):
            with self.assertRaisesRegex(LogError, "disk error"):
                self.log.append("two", never)
        self.assertEqual(self.log.lines(), ["one"])

    def test_nothing_is_left_of_a_line_that_did_not_fit(self) -> None:
        self.log.append("one", never)

        class FullDisk(durable_log.FileIO):
            def write(self, content) -> int:
                return super().write(content[:2])

        with mock.patch.object(durable_log, "FileIO", FullDisk):
            with self.assertRaises(LogError):
                self.log.append("two", never)
        self.assertEqual(self.path.read_bytes(), b"one\n")

    def test_threads(self) -> None:
        log = DurableLog(self.path, timeout=30)
        gate = threading.Barrier(8)
        written = []

        def work(name: int) -> None:
            gate.wait()
            for line in ("same", f"own {name}"):
                written.append(log.append(line, lambda lines, line=line: line in lines))

        threads = [threading.Thread(target=work, args=[i]) for i in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(sorted(log.lines()), sorted(["same", *(f"own {i}" for i in range(8))]))
        self.assertEqual(sum(written), 9)

    def test_two_users_in_one_program_block_each_other(self) -> None:
        with DurableLog(self.path)._locked(), self.assertRaisesRegex(LogError, "in use"):
            self.log.lines()


class SeparatePrograms(LogTest):
    def test_another_program_keeps_us_out_until_it_releases_the_lock(self) -> None:
        other = self.start("hold", self.path)
        self.assertEqual(other.stdout.readline().strip(), "locked")
        started = time.monotonic()
        with self.assertRaisesRegex(LogError, "in use by another program"):
            self.log.append("one", never)
        self.assertGreaterEqual(time.monotonic() - started, 0.3)
        with self.assertRaisesRegex(LogError, "in use by another program"):
            self.log.lines()
        other.communicate("release\n", timeout=30)
        self.assertTrue(self.log.append("one", never))
        self.assertEqual(self.log.lines(), ["one"])

    def test_we_wait_for_a_lock_that_is_released_in_time(self) -> None:
        other = self.start("hold", self.path)
        other.stdout.readline()
        release = threading.Timer(0.3, lambda: (other.stdin.write("\n"), other.stdin.flush()))
        release.start()
        self.assertTrue(DurableLog(self.path, timeout=30).append("one", never))
        release.join()

    def test_our_lock_keeps_another_program_out(self) -> None:
        other = self.start("write", self.path, "a", 1)
        other.stdout.readline()
        with self.log._locked():
            other.stdin.write("go\n")
            other.stdin.flush()
            time.sleep(0.5)
            self.assertIsNone(other.poll())
            self.assertEqual(self.path.stat().st_size, 0)
        other.communicate(timeout=30)
        self.assertEqual(len(self.log.lines()), 1)

    def test_a_killed_program_leaves_no_lock_behind(self) -> None:
        other = self.start("hold", self.path)
        other.stdout.readline()
        other.kill()
        other.wait(timeout=30)
        self.assertTrue(DurableLog(self.path, timeout=5).append("one", never))

    def write_together(self, names: list[str], count: int) -> int:
        """Starts one program per name at the same moment. Returns how many lines they wrote."""
        programs = [self.start("write", self.path, name, count) for name in names]
        for program in programs:
            self.assertEqual(program.stdout.readline().strip(), "ready")
        for program in programs:
            program.stdin.write("go\n")
            program.stdin.flush()
        reader = DurableLog(self.path, timeout=30)
        while any(program.poll() is None for program in programs):
            for line in reader.lines():  # Raises an error on half a line
                self.assertEqual(len(line.split(" ")[1]), 3000)
        return sum(int(program.stdout.readline()) for program in programs)

    def test_different_lines_from_four_programs_are_all_complete(self) -> None:
        self.assertEqual(self.write_together(["a", "b", "c", "d"], 25), 100)
        found = [line.split(" ")[0] for line in self.log.lines()]
        self.assertEqual(sorted(found), sorted(f"{n}-{i}" for n in "abcd" for i in range(25)))

    def test_the_same_lines_from_four_programs_are_saved_once(self) -> None:
        self.assertEqual(self.write_together(["same"] * 4, 25), 25)
        found = [line.split(" ")[0] for line in self.log.lines()]
        self.assertEqual(sorted(found), sorted(f"same-{i}" for i in range(25)))


if __name__ == "__main__":
    unittest.main()

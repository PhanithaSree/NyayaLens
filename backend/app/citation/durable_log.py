"""A text file that only grows, safe for several threads and programs at the same time.

A line is either saved completely or not at all, and `append` returns only after the disk has
confirmed it. Uses the standard library only, so it can be tested on any system without packages.
"""

import os
import sys
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from io import FileIO
from pathlib import Path

RETRY_SECONDS = 0.01

# Both kinds of lock belong to an open file. The system releases them when a program ends,
# even after a crash, so a leftover lock file never blocks anyone.
if sys.platform == "win32":
    import errno
    import msvcrt

    def _try_lock(fd: int) -> bool:
        os.lseek(fd, 0, os.SEEK_SET)  # Windows locks bytes, here always the first one
        try:
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        except OSError as error:
            if error.errno in (errno.EACCES, errno.EDEADLK):
                return False
            raise
        return True

    def _unlock(fd: int) -> None:
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)

else:
    import fcntl

    def _try_lock(fd: int) -> bool:
        try:
            # flock, not lockf: lockf would not separate two users inside one program
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        return True

    def _unlock(fd: int) -> None:
        fcntl.flock(fd, fcntl.LOCK_UN)


class LogError(Exception):
    """The log cannot be read, or a line could not be saved."""


class DurableLog:
    def __init__(self, path: Path, timeout: float = 5.0) -> None:
        self.path = path
        self.lock_path = path.with_suffix(".lock")
        self.timeout = timeout
        self._thread_lock = threading.Lock()

    def lines(self) -> list[str]:
        """Every line. Fails if the file is missing, damaged or not writable."""
        try:
            # Opened for writing too: a log that cannot be written must not look usable
            with self._locked(), FileIO(self.path, "r+") as file:
                return self._split(file.readall())
        except OSError as error:
            raise LogError(f"Cannot open {self.path.name}: {error.strerror}") from error

    def append(self, line: str, is_saved: Callable[[list[str]], bool]) -> bool:
        """Saves a line, unless `is_saved` finds it among the lines already there.

        True if this call wrote it. Either way, the line is on disk when this returns.
        """
        if "\n" in line or "\r" in line:
            raise ValueError("One entry must be one line")
        record = f"{line}\n".encode()
        try:
            with self._locked(), FileIO(self.path, "r+") as file:
                before = file.readall()
                if is_saved(self._split(before)):
                    os.fsync(file.fileno())
                    return False
                try:
                    file.seek(len(before))
                    if file.write(record) != len(record):
                        raise OSError(None, "the line was not written completely")
                    os.fsync(file.fileno())
                except BaseException:
                    # Never leave half a line. If this fails too, readers see the damage.
                    with suppress(OSError):
                        file.truncate(len(before))
                        os.fsync(file.fileno())
                    raise
                return True
        except OSError as error:
            raise LogError(f"Cannot save to {self.path.name}: {error.strerror}") from error

    @contextmanager
    def _locked(self) -> Iterator[None]:
        deadline = time.monotonic() + self.timeout
        if not self._thread_lock.acquire(timeout=self.timeout):
            raise LogError(f"{self.path.name} is in use")
        try:
            with self.lock_path.open("ab") as lock_file:
                while not _try_lock(lock_file.fileno()):
                    if time.monotonic() >= deadline:
                        raise LogError(f"{self.path.name} is in use by another program")
                    time.sleep(RETRY_SECONDS)
                try:
                    yield
                finally:
                    # Closing the file releases the lock as well
                    with suppress(OSError):
                        _unlock(lock_file.fileno())
        finally:
            self._thread_lock.release()

    def _split(self, content: bytes) -> list[str]:
        if not content:
            return []
        if not content.endswith(b"\n"):
            raise LogError(f"{self.path.name} is damaged: its last line is not complete")
        try:
            return content.decode("utf-8").split("\n")[:-1]
        except UnicodeDecodeError as error:
            raise LogError(f"{self.path.name} is damaged: it is not UTF-8 text") from error

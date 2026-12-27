"""Command: python -m evaluation.measure_search [--processes 5]

Measures the time and memory of search for both models, on Windows. Each run is a new process
with one model, and the models alternate, one at a time. All raw values go to data/reports/.
These are measurements of one computer on one day, not a general benchmark.
"""

import argparse
import ctypes
import json
import os
import platform
import subprocess
import sys
import tempfile
import time
import winreg
from collections.abc import Callable
from ctypes import wintypes
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from app.core.config import get_settings
from app.db.session import create_db_engine
from app.embedding.__main__ import read_only
from app.embedding.embedder import load_embedder
from app.embedding.models import SPECS
from app.embedding.store import EmbeddingFileStore
from app.retrieval.search import load_searcher
from app.retrieval.sources import trace_hits

MB = 1024 * 1024
MIN_FREE_BEFORE_RUN = 500 * MB
MIN_FREE_DURING_RUN = 200 * MB
RUN_TIMEOUT = 120  # Seconds
TOP_K = 10
SEARCH_ROUNDS = 50
EMBED_ROUNDS = 5
TIMINGS = ("search_ms", "embed_question_ms", "trace_10_hits_ms")
# If one process's median is this many times another's, the result is called unstable
UNSTABLE_RATIO = 2

# They only have to look like real questions. Whether the results are good is Task 1.7.
QUESTIONS = (
    "Can the President reject a mercy petition without considering medical records?",
    "When can anticipatory bail be granted?",
    "What is the limitation period for filing an appeal?",
    "When can a court cancel bail that was already granted?",
    "Is a dying declaration enough for a conviction?",
    "Who appoints an arbitrator when the parties cannot agree?",
    "When can a High Court quash criminal proceedings?",
    "What must be proved for specific performance of a contract?",
    "How is compensation calculated in a motor accident claim?",
    "Can a second appeal be decided without a substantial question of law?",
    "When is an employee entitled to back wages after reinstatement?",
    "What is the test for circumstantial evidence?",
    "Can seniority be changed after many years?",
    "What are the duties of a financial creditor in insolvency proceedings?",
    "When can income tax reassessment be started again?",
    "Is delay in lodging the first information report fatal to the prosecution?",
    "How does a court decide whether land acquisition has lapsed?",
    "What is the effect of an unregistered sale deed?",
    "Can a tenant be evicted for not paying rent?",
    "When is a will considered to be proved?",
)


# --- Windows counters ---


class _ProcessMemory(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD)] + [
        (name, ctypes.c_size_t)
        for name in ("peak_ram", "ram", "_1", "_2", "_3", "_4", "_5", "peak_reserved", "reserved")
    ]


class _SystemMemory(ctypes.Structure):
    _fields_ = [("length", wintypes.DWORD), ("load", wintypes.DWORD)] + [
        (name, ctypes.c_uint64)
        for name in ("total", "free", "commit_limit", "commit_free", "_1", "_2", "_3")
    ]


class _Power(ctypes.Structure):
    _fields_ = [(name, ctypes.c_ubyte) for name in ("ac", "flag", "percent", "saver")] + [
        ("life", wintypes.DWORD),
        ("full_life", wintypes.DWORD),
    ]


_kernel = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel.GetCurrentProcess.restype = wintypes.HANDLE
_kernel.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD]


def _require(done: int) -> None:
    if not done:
        raise ctypes.WinError(ctypes.get_last_error())


def process_memory() -> dict[str, float]:
    """RAM is what the process uses now; reserved memory can partly be on disk."""
    counters = _ProcessMemory()
    counters.cb = ctypes.sizeof(counters)
    _require(
        _kernel.K32GetProcessMemoryInfo(
            _kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb
        )
    )
    names = ("ram", "reserved", "peak_ram", "peak_reserved")
    return {f"{name}_mb": round(getattr(counters, name) / MB, 1) for name in names}


def system_memory() -> _SystemMemory:
    status = _SystemMemory()
    status.length = ctypes.sizeof(status)
    _require(_kernel.GlobalMemoryStatusEx(ctypes.byref(status)))
    return status


def power() -> dict[str, object]:
    status = _Power()
    _require(_kernel.GetSystemPowerStatus(ctypes.byref(status)))
    scheme = subprocess.run(["powercfg", "/getactivescheme"], capture_output=True, text=True)
    return {
        "plugged_in": {0: False, 1: True}.get(status.ac),
        "battery_percent": status.percent if status.percent <= 100 else None,
        "battery_saver": bool(status.saver),
        "plan": scheme.stdout.partition("(")[2].partition(")")[0] or None,
    }


def cpu_busy_percent(seconds: float = 1.0) -> float:
    """How busy the whole computer is, so that other programs' work is noticed."""

    def times() -> tuple[int, int]:
        idle, kernel, user = wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME()
        _require(
            _kernel.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user))
        )
        idle, kernel, user = (
            (t.dwHighDateTime << 32) + t.dwLowDateTime for t in (idle, kernel, user)
        )
        return idle, kernel + user  # Windows counts idle time as kernel time

    idle, total = times()
    time.sleep(seconds)
    idle_after, total_after = times()
    return round(100 * (1 - (idle_after - idle) / (total_after - total)), 1)


# --- One run, in its own process ---


def timed(action: Callable[[], object]) -> tuple[float, object]:
    started = time.perf_counter_ns()
    result = action()
    return (time.perf_counter_ns() - started) / 1e6, result


def measure(chunk_set: str) -> dict[str, object]:
    settings = get_settings()
    spec = SPECS[chunk_set]
    engine = create_db_engine(read_only(settings.database_url))
    memory = {"1_after_imports": process_memory()}

    store = EmbeddingFileStore(settings.data_dir / "embeddings", spec)
    load_ms, searcher = timed(lambda: load_searcher(engine, store))
    memory["2_searcher_loaded"] = process_memory()
    model_ms, embedder = timed(lambda: load_embedder(spec, settings.data_dir / "models"))
    memory["3_model_loaded"] = process_memory()

    # The first call of each kind is often slower, so it is kept apart. It is also the warm-up.
    first_embed, question = timed(lambda: embedder.embed_question("Is this the first question?"))
    first_search, hits = timed(lambda: searcher.search(question, TOP_K))
    first_trace, _ = timed(lambda: trace_hits(engine, hits))

    embed_ms, questions = [], []
    for round_number in range(EMBED_ROUNDS):
        for text in QUESTIONS:
            ms, question = timed(lambda text=text: embedder.embed_question(text))
            embed_ms.append(ms)
            if round_number == 0:
                questions.append(question)
    memory["4_questions_embedded"] = process_memory()

    search_ms, results = [], []
    for round_number in range(SEARCH_ROUNDS):
        for question in questions:
            ms, hits = timed(lambda question=question: searcher.search(question, TOP_K))
            search_ms.append(ms)
            if round_number == 0:
                results.append(hits)
    memory["5_searched"] = process_memory()

    trace_ms = []
    for hits in results:
        ms, sources = timed(lambda hits=hits: trace_hits(engine, hits))
        assert len(sources) == TOP_K
        trace_ms.append(ms)
    memory["6_traced"] = process_memory()

    return {
        "chunks": len(searcher),
        "vector_mb": round(len(searcher) * spec.dimensions * 4 / MB, 2),
        "load_searcher_ms": load_ms,
        "load_model_ms": model_ms,
        "first_call_ms": {
            "embed_question": first_embed,
            "search": first_search,
            "trace_10_hits": first_trace,
        },
        "embed_question_ms": embed_ms,
        "search_ms": search_ms,
        "trace_10_hits_ms": trace_ms,
        "memory": memory,
    }


# --- All runs ---


def run_in_new_process(chunk_set: str) -> dict[str, object]:
    before = system_memory()
    run = {
        "chunk_set": chunk_set,
        "started": datetime.now(UTC).isoformat(timespec="seconds"),
        "free_ram_before_mb": before.free // MB,
        "cpu_busy_before_percent": cpu_busy_percent(),
    }
    if before.free < MIN_FREE_BEFORE_RUN:
        return run | {"stopped": "too little free RAM before the run"}
    command = [sys.executable, "-m", "evaluation.measure_search", "--one-run", chunk_set]
    lowest = before.free
    # Output goes to files, because a full pipe would block the process
    with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as errors:
        child = subprocess.Popen(command, stdout=output, stderr=errors)
        deadline = time.monotonic() + RUN_TIMEOUT
        stopped = None
        while child.poll() is None:
            lowest = min(lowest, system_memory().free)
            if lowest < MIN_FREE_DURING_RUN:
                stopped = "too little free RAM during the run"
            elif time.monotonic() > deadline:
                stopped = "the run took too long"
            if stopped:
                child.kill()
                child.wait()
                break
            time.sleep(0.25)
        output.seek(0)
        errors.seek(0)
        run["lowest_free_ram_mb"] = lowest // MB
        if stopped is None and child.returncode != 0:
            stopped = "the run failed: " + errors.read().decode(errors="replace")[-500:]
        return run | ({"stopped": stopped} if stopped else json.loads(output.read()))


def summarize(runs: list[dict]) -> dict[str, object]:
    """Pooled values of all processes, and how much the processes differ."""

    def spread(per_process: list[float]) -> dict[str, object]:
        low, high = min(per_process), max(per_process)
        return {
            "lowest_process": round(low, 3),
            "highest_process": round(high, 3),
            "unstable": high > UNSTABLE_RATIO * low,
        }

    summary: dict[str, object] = {"processes": len(runs)}
    for name in ("load_searcher_ms", "load_model_ms"):
        values = [run[name] for run in runs]
        summary[name] = {"values": len(values), "median": round(float(np.median(values)), 1)}
        summary[name] |= spread(values)
    for name in TIMINGS:
        pooled = np.concatenate([run[name] for run in runs])
        summary[name] = {
            "values": len(pooled),
            "median": round(float(np.median(pooled)), 3),
            "p95": round(float(np.percentile(pooled, 95)), 3),
            "max": round(float(pooled.max()), 3),
        } | spread([float(np.median(run[name])) for run in runs])
    summary["memory_mb"] = {
        stage: {
            counter: {
                "median": round(float(np.median(values)), 1),
                "lowest_process": min(values),
                "highest_process": max(values),
            }
            for counter in runs[0]["memory"][stage]
            if (values := [run["memory"][stage][counter] for run in runs])
        }
        for stage in runs[0]["memory"]
    }
    return summary


def conditions() -> dict[str, object]:
    def git(*arguments: str) -> str:
        done = subprocess.run(["git", *arguments], capture_output=True, text=True, check=True)
        return done.stdout.strip()

    import onnxruntime
    import sqlalchemy
    import tokenizers

    with winreg.OpenKey(
        winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
    ) as key:
        processor = winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
    memory = system_memory()
    return {
        "processor": processor,
        "logical_processors": os.cpu_count(),
        "total_ram_mb": memory.total // MB,
        "free_ram_at_start_mb": memory.free // MB,
        "windows": platform.version(),
        "power": power(),
        "python": platform.python_version(),
        "packages": {
            module.__name__: module.__version__
            for module in (np, onnxruntime, tokenizers, sqlalchemy)
        },
        "commit": git("rev-parse", "HEAD"),
        "uncommitted_files": git("status", "--short", "--untracked-files=all").splitlines(),
    }


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m evaluation.measure_search")
    parser.add_argument("--processes", type=int, default=5, help="new processes per model")
    parser.add_argument("--one-run", choices=SPECS, help=argparse.SUPPRESS)
    options = parser.parse_args()
    if options.one_run:
        print(json.dumps(measure(options.one_run)))
        return 0

    now = datetime.now(UTC)
    report = {
        "note": "Measurements of one computer on one day. Not a general benchmark.",
        "date": now.isoformat(timespec="seconds"),
        "conditions": conditions(),
        "method": {
            "order": "models alternate, one process at a time",
            "questions": QUESTIONS,
            "top_k": TOP_K,
            "search_rounds": SEARCH_ROUNDS,
            "embed_rounds": EMBED_ROUNDS,
            "unstable_ratio": UNSTABLE_RATIO,
        },
    }
    runs = []
    for number in range(options.processes):
        for chunk_set in SPECS:
            run = run_in_new_process(chunk_set)
            runs.append(run)
            print(number + 1, chunk_set, run.get("stopped", "done"), flush=True)
            if "stopped" in run:
                break
        if "stopped" in runs[-1]:
            break
    report["complete"] = "stopped" not in runs[-1]
    report["power_at_end"] = power()
    finished = [run for run in runs if "stopped" not in run]
    report["summary"] = {
        chunk_set: summarize(own)
        for chunk_set in SPECS
        if (own := [run for run in finished if run["chunk_set"] == chunk_set])
    }
    report["runs"] = runs
    path = get_settings().data_dir / "reports" / f"search-performance-{now:%Y%m%dT%H%M%SZ}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    print("Report:", Path(path).name)
    return 0 if report["complete"] else 1


if __name__ == "__main__":
    sys.exit(main())

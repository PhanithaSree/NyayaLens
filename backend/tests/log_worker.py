"""A separate program used by test_durable_log.py. Standard library only.

log_worker.py hold LOG          takes the lock and keeps it until a line arrives
log_worker.py write LOG NAME N  waits for a line, then saves N lines called NAME-0, NAME-1...
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.citation.durable_log import DurableLog  # noqa: E402

PADDING = "x" * 3000  # Long lines make a half-written line more likely, if that were possible


def main() -> None:
    action, path = sys.argv[1], Path(sys.argv[2])
    log = DurableLog(path, timeout=30)
    if action == "hold":
        with log._locked():
            print("locked", flush=True)
            sys.stdin.readline()
        return
    name, count = sys.argv[3], int(sys.argv[4])
    print("ready", flush=True)
    sys.stdin.readline()
    written = 0
    for i in range(count):
        line = f"{name}-{i} {PADDING}"
        written += log.append(line, lambda lines, line=line: line in lines)
    print(written, flush=True)


if __name__ == "__main__":
    main()

"""Command: python -m app.chunking [--rebuild | --delete]"""

import argparse
import json
import sys
from dataclasses import asdict
from datetime import UTC, datetime

from sqlalchemy import inspect

from app.chunking.pipeline import delete_chunks, run, summarize
from app.chunking.tokens import MODELS, TokenizerError, load_counter
from app.core.config import get_settings
from app.db.session import create_db_engine

OUTCOMES = ("chunked", "skipped", "failed")


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.chunking",
        description="Split the parsed judgments into chunks. Safe to stop and run again.",
    )
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--rebuild", action="store_true", help="replace the stored chunks")
    choice.add_argument(
        "--delete", action="store_true", help="remove all chunks; paragraphs are kept"
    )
    options = parser.parse_args()

    settings = get_settings()
    engine = create_db_engine(settings.database_url)
    if not inspect(engine).has_table("judgments"):
        print("The database has no tables. Run: python -m alembic upgrade head", file=sys.stderr)
        return 2

    try:
        if options.delete:
            print(f"Deleted {delete_chunks(engine)} chunks")
            return 0
        counters = {model: load_counter(model, settings.data_dir / "models") for model in MODELS}
    except (TokenizerError, ValueError) as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 2

    results = []
    for result in run(engine, counters, rebuild=options.rebuild):
        results.append(result)
        counts = ", ".join(f"{name}: {count}" for name, count in result.chunks.items())
        print(f"{result.outcome:8} {result.dataset_path:22} {result.detail or counts}".rstrip())

    stored = summarize(engine)
    outcomes = {name: sum(r.outcome == name for r in results) for name in OUTCOMES}
    print("\nThis run:", ", ".join(f"{count} {name}" for name, count in outcomes.items()))
    for name, totals in stored.items():
        print(f"  {name}: " + ", ".join(f"{key} {value}" for key, value in totals.items()))

    report = settings.data_dir / "reports" / f"chunking-{datetime.now(UTC):%Y%m%dT%H%M%SZ}.json"
    report.parent.mkdir(parents=True, exist_ok=True)
    content = {
        "this_run": outcomes,
        "models": [asdict(model) for model in MODELS],
        "stored": stored,
        "judgments": [asdict(result) for result in results],
    }
    report.write_text(json.dumps(content, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Report:", report)
    return 1 if outcomes["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())

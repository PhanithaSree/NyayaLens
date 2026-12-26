"""Command: python -m app.ingestion [--reparse | --check-text]"""

import argparse
import json
import sys
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

from app.core.config import PROJECT_DIR, get_settings
from app.db.session import create_db_engine, schema_problem
from app.ingestion.pipeline import count_stored, run
from app.ingestion.source import SourceError, load_approved_list


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.ingestion",
        description="Download and parse the approved judgments. Safe to stop and run again.",
    )
    parser.add_argument(
        "--list", type=Path, default=PROJECT_DIR / "docs" / "ingestion-sample.csv",
        help="approved list of judgments (default: docs/ingestion-sample.csv)",
    )  # fmt: skip
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument(
        "--reparse", action="store_true",
        help="replace the stored paragraphs of judgments that are already parsed",
    )  # fmt: skip
    choice.add_argument(
        "--check-text", action="store_true",
        help="only look for unreadable content in stored judgments, and save the warnings; "
        "paragraphs and chunks are not changed",
    )  # fmt: skip
    options = parser.parse_args()

    settings = get_settings()
    engine = create_db_engine(settings.database_url)
    if problem := schema_problem(engine):
        print(problem, file=sys.stderr)
        return 2

    results = []
    try:
        for result in run(
            engine,
            load_approved_list(options.list),
            settings.data_dir,
            reparse=options.reparse,
            check_text=options.check_text,
        ):
            results.append(result)
            detail = result.error or "; ".join(result.warnings)
            note = "INCOMPLETE: " if result.unreadable_pages else ""
            print(f"{result.outcome:8} {result.dataset_path:22} {note}{detail}".rstrip())
    except SourceError as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 2

    stored = count_stored(engine)
    outcomes = {name: sum(r.outcome == name for r in results) for name in OUTCOMES}
    print("\nThis run:", ", ".join(f"{count} {name}" for name, count in outcomes.items()))
    print("Downloaded:", sum(r.downloaded for r in results))
    for name, count in stored.items():
        print(f"  {name}: {count}")

    report = settings.data_dir / "reports" / f"ingestion-{datetime.now(UTC):%Y%m%dT%H%M%SZ}.json"
    report.parent.mkdir(parents=True, exist_ok=True)
    content = {"this_run": outcomes, "stored": stored, "judgments": [asdict(r) for r in results]}
    report.write_text(json.dumps(content, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Report:", report)
    return 1 if outcomes["failed"] else 0


OUTCOMES = ("parsed", "checked", "skipped", "failed")

if __name__ == "__main__":
    sys.exit(main())

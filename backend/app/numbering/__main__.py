"""Command: python -m app.numbering [--dataset NAME]

Checks the stored paragraph numbers of one dataset and writes a report to
data/reports/numbering/. It opens the database read-only and connects to nothing else.
"""

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from sqlalchemy.exc import OperationalError

from app.core.config import PROJECT_DIR, get_settings
from app.db.session import create_db_engine
from app.embedding.__main__ import read_only
from app.numbering.report import Report, build_report, write_report
from app.numbering.rules import NumberResult, ParagraphResult, ReasonCode

EXPECTED = PROJECT_DIR / "docs" / "numbering-expected.json"

# Database and PDF folder, inside the data folder. All but the first are validation sets.
DATASETS = {
    "mvp50": ("nyayalens.db", "raw/pdfs"),
    "validation80": ("validation/step7/extra/extra.db", "validation/raw/pdfs"),
    "recheck22": ("validation/recheck/recheck.db", "validation/recheck/raw/pdfs"),
    # The same 80 PDFs, read by an earlier parser that also found false numbers
    "old_parser80": ("validation/validation.db", "validation/raw/pdfs"),
}


def known_cases(report: Report, expected: dict[str, Any]) -> tuple[list[str], int]:
    """One line for each known case of this dataset, and how many were not withheld."""
    found = {(p.cnr, p.position): p for j in report.judgments for p in j.paragraphs}
    lines: list[str] = []
    passed = 0
    for group in ("missed_numbers", "false_numbers", "false_number_candidates"):
        cases = [case for case in expected[group] if case["dataset"] == report.dataset]
        if not cases:
            continue
        withheld = 0
        details = []
        for case in cases:
            result = found.get((case["cnr"], case["position"]))
            details.append(f"  {_describe(case, result)}")
            withheld += (
                result is not None
                and result.text_sha256 == case["text_sha256"]
                and result.result == NumberResult.UNCERTAIN
            )
        lines += [f"{group}: {withheld} of {len(cases)} withheld", *details]
        passed += len(cases) - withheld
    return lines, passed


def _describe(case: dict[str, Any], result: ParagraphResult | None) -> str:
    name = f"{case['cnr']} position {case['position']}, number {case['detected_number']}"
    if result is None or result.text_sha256 != case["text_sha256"]:
        return f"CHANGED   {name}: the stored paragraph is no longer the one in the list"
    if result.result != NumberResult.UNCERTAIN:
        return f"NOT CAUGHT {name}"
    codes = sorted({str(reason.code) for reason in result.reasons})
    named = {reason.found for reason in result.reasons} & set(case.get("missed", []))
    if "missed" in case and not named:
        return f"withheld, but NOT for the missed number: {name}: {', '.join(codes)}"
    if codes == [ReasonCode.NUMBER_REPEATED]:
        return f"withheld, only as a repeated number: {name}"
    return f"withheld  {name}: {', '.join(codes)}"


def main(arguments: Sequence[str] | None = None, expected_file: Path = EXPECTED) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.numbering",
        description="Look for reasons to doubt the stored paragraph numbers. Report only.",
    )
    parser.add_argument("--dataset", choices=DATASETS, default="mvp50")
    options = parser.parse_args(arguments)

    data_dir = get_settings().data_dir
    database, pdf_dir = (data_dir / part for part in DATASETS[options.dataset])
    engine = create_db_engine(read_only(f"sqlite:///{database.as_posix()}"))
    try:
        report = build_report(options.dataset, database, engine, pdf_dir)
    except (OperationalError, OSError) as error:
        print(f"Cannot read the database: {error}", file=sys.stderr)
        return 2
    finally:
        engine.dispose()

    path = write_report(report, data_dir / "reports" / "numbering")
    print(f"Dataset {report.dataset}, rules version {report.rules_version}: ", end="")
    print(f"{len(report.judgments)} judgments")
    for title, counts in (
        ("Paragraphs", report.results),
        ("Numbers with this reason", report.reasons),
        ("Withheld for this reason alone", report.only_reason),
    ):
        print(f"{title}: " + ", ".join(f"{name} {count}" for name, count in counts.items()))
    unmatched = sum(len(judgment.unmatched_paragraphs) for judgment in report.judgments)
    print(f"Paragraphs not matched to PDF lines: {unmatched}")
    for judgment in report.judgments:
        if judgment.problem:
            print(f"PROBLEM {judgment.cnr}: {judgment.problem}")
    lines, passed = known_cases(report, json.loads(expected_file.read_text(encoding="utf-8")))
    print("\n".join(lines))
    print(f"Report: {path}")
    return 1 if passed or any(judgment.problem for judgment in report.judgments) else 0


if __name__ == "__main__":
    sys.exit(main())

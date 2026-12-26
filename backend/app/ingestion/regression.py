"""Checks that the parser still gives the same result for the approved judgments.

    python -m app.ingestion.regression            compare with the saved fingerprints
    python -m app.ingestion.regression --record   save fingerprints of the stored rows

It never changes the database or the PDFs. A fingerprint is a checksum of all rows of one
judgment, so the file holds no judgment text.
"""

import argparse
import hashlib
import json
import sys
from collections.abc import Iterable
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import PROJECT_DIR, get_settings
from app.db.models import Judgment, Paragraph
from app.db.session import create_db_engine
from app.ingestion.parser import ParseError, parse_judgment
from app.ingestion.pdf_text import extract_pages

FINGERPRINTS = PROJECT_DIR / "docs" / "ingestion-fingerprints.json"

Row = tuple[str, str | None, int, int, str]  # Section, number, first page, last page, text


def fingerprint(rows: Iterable[Row]) -> str:
    content = json.dumps([list(row) for row in rows], ensure_ascii=False)
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def stored_fingerprints(database_url: str) -> dict[str, str]:
    columns = (
        Paragraph.section_type,
        Paragraph.paragraph_number,
        Paragraph.page_start,
        Paragraph.page_end,
        Paragraph.text,
    )
    with Session(create_db_engine(database_url)) as session:
        judgments = session.execute(
            select(Judgment.id, Judgment.dataset_path).order_by(Judgment.dataset_path)
        ).all()
        return {
            path: fingerprint(
                (str(section), number, start, end, text)
                for section, number, start, end, text in session.execute(
                    select(*columns)
                    .where(Paragraph.judgment_id == judgment_id)
                    .order_by(Paragraph.position)
                )
            )
            for judgment_id, path in judgments
        }


def parsed_fingerprint(pdf: Path) -> str:
    try:
        parsed = parse_judgment(extract_pages(pdf))
    except ParseError as error:
        return f"not parsed: {error}"
    return fingerprint(
        (str(p.section_type), p.number, p.page_start, p.page_end, p.text) for p in parsed.paragraphs
    )


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m app.ingestion.regression")
    parser.add_argument("--record", action="store_true", help="save the stored rows' fingerprints")
    options = parser.parse_args()
    settings = get_settings()

    if options.record:
        if FINGERPRINTS.exists():
            print(f"{FINGERPRINTS} already exists. Delete it first to replace it.", file=sys.stderr)
            return 2
        stored = stored_fingerprints(settings.database_url)
        FINGERPRINTS.write_text(json.dumps(stored, indent=2) + "\n", encoding="utf-8")
        print(f"Recorded {len(stored)} judgments")
        return 0

    expected: dict[str, str] = json.loads(FINGERPRINTS.read_text(encoding="utf-8"))
    pdfs = [settings.data_dir / "raw" / "pdfs" / f"{path}_EN.pdf" for path in expected]
    with ProcessPoolExecutor(max_workers=4) as pool:
        found = dict(zip(expected, pool.map(parsed_fingerprint, pdfs), strict=True))
    changed = [path for path in expected if found[path] != expected[path]]
    for path in changed:
        print("CHANGED", path, found[path] if found[path].startswith("not") else "")
    print(f"{len(expected) - len(changed)} of {len(expected)} judgments are unchanged")
    return 1 if changed else 0


if __name__ == "__main__":
    sys.exit(main())

"""Moves each approved judgment from "selected" to "downloaded" to "parsed".

Every step is saved, so a stopped run continues where it left off. A judgment that fails
is recorded with its reason, and the others continue.

With check_text, stored judgments are only checked for content that cannot be read. Their
paragraphs and chunks stay as they are.
"""

import logging
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import Engine, delete, func, select
from sqlalchemy.orm import Session

from app.db.models import (
    Chunk,
    IngestionStatus,
    Judgment,
    Paragraph,
    Stage,
    TextCheck,
)
from app.ingestion.parser import ParsedJudgment, parse_judgment
from app.ingestion.pdf_text import extract_pages, find_unreadable_pages
from app.ingestion.quality import check_quality
from app.ingestion.source import (
    LICENSE,
    ApprovedJudgment,
    Fetch,
    download,
    ensure_pdf,
    load_metadata,
)

logger = logging.getLogger(__name__)


@dataclass
class Result:
    cnr: str
    dataset_path: str
    outcome: str  # "parsed", "checked", "skipped" or "failed"
    downloaded: bool = False
    error: str | None = None
    warnings: list[str] = field(default_factory=list)
    unreadable_pages: list[int] | None = None  # None: not checked in this run
    pages: int = 0
    rows: dict[str, int] = field(default_factory=dict)
    numbered: int = 0


def run(
    engine: Engine,
    items: list[ApprovedJudgment],
    data_dir: Path,
    *,
    reparse: bool = False,
    check_text: bool = False,
    fetch: Fetch = download,
) -> Iterable[Result]:
    """Processes the judgments one by one, giving each result as soon as it is saved."""
    pdf_dir = data_dir / "raw" / "pdfs"
    if check_text:
        for item in items:
            yield _check_stored(engine, item, pdf_dir, fetch)
        return
    _register(engine, items, data_dir, fetch)
    for item in items:
        yield _process(engine, item, pdf_dir, reparse, fetch)


def _register(engine: Engine, items: list[ApprovedJudgment], data_dir: Path, fetch: Fetch) -> None:
    """Adds judgments that are not in the database yet, as "selected"."""
    with Session(engine) as session, session.begin():
        known = set(session.scalars(select(Judgment.cnr)))
        new = [item for item in items if item.cnr not in known]
        if not new:
            return
        metadata = load_metadata(new, data_dir / "raw" / "metadata", fetch)
        for item in new:
            judgment = Judgment(
                **metadata[item.cnr].model_dump(), source_url=item.source_url, license=LICENSE
            )
            judgment.ingestion_status = IngestionStatus(stage=Stage.SELECTED)
            session.add(judgment)


def _process(
    engine: Engine, item: ApprovedJudgment, pdf_dir: Path, reparse: bool, fetch: Fetch
) -> Result:
    result = Result(item.cnr, item.dataset_path, "parsed")
    step = Stage.DOWNLOADED
    with Session(engine) as session:
        judgment = session.scalars(select(Judgment).where(Judgment.cnr == item.cnr)).one()
        status = judgment.ingestion_status
        if status is None:
            raise RuntimeError(f"{item.cnr} has no ingestion status")
        if status.stage in (Stage.CHUNKED, Stage.INDEXED) or _has_chunks(session, judgment):
            if reparse:
                result.outcome = "failed"
                result.error = "Not parsed again: its chunks must be deleted first"
            else:
                result.outcome = "skipped"
            return result
        if status.stage == Stage.PARSED and not reparse:
            result.outcome = "skipped"
            return result

        status.attempts += 1
        session.commit()
        try:
            path, result.downloaded = ensure_pdf(item, pdf_dir, fetch)
            judgment.pdf_sha256 = item.sha256  # ensure_pdf has checked the file against it
            _set_stage(status, Stage.DOWNLOADED)
            session.commit()

            step = Stage.PARSED
            parsed = _read(path, judgment.title, result)
            status.unreadable_pages = result.unreadable_pages
            status.warnings = result.warnings
            session.execute(delete(Paragraph).where(Paragraph.judgment_id == judgment.id))
            session.add_all(
                Paragraph(
                    judgment_id=judgment.id,
                    position=position,
                    paragraph_number=p.number,
                    page_start=p.page_start,
                    page_end=p.page_end,
                    section_type=p.section_type,
                    text=p.text,
                )
                for position, p in enumerate(parsed.paragraphs, start=1)
            )
            _set_stage(status, Stage.PARSED)
            session.commit()
        except Exception as error:
            # One bad file must not stop the rest. The reason is saved, not hidden.
            session.rollback()
            result.outcome = "failed"
            result.error = f"{type(error).__name__}: {error}"[:500]
            # Paragraphs from an earlier run would no longer match the "failed" status.
            session.execute(delete(Paragraph).where(Paragraph.judgment_id == judgment.id))
            _set_stage(status, Stage.FAILED, failed_stage=step, error=result.error)
            status.unreadable_pages = status.warnings = None
            session.commit()
            logger.warning("%s failed at %s: %s", item.cnr, step, result.error)
            return result

    return result


def _read(path: Path, title: str, result: Result) -> ParsedJudgment:
    """Reads, parses and checks one PDF, and fills in the result."""
    pages = extract_pages(path)
    parsed = parse_judgment(pages)
    unreadable = find_unreadable_pages(path)
    result.warnings = check_quality(pages, parsed, title, unreadable)
    result.unreadable_pages = unreadable
    result.pages = len(pages)
    result.rows = dict(Counter(str(p.section_type) for p in parsed.paragraphs))
    result.numbered = sum(p.number is not None for p in parsed.paragraphs)
    return parsed


def _check_stored(engine: Engine, item: ApprovedJudgment, pdf_dir: Path, fetch: Fetch) -> Result:
    """Saves warnings for a stored judgment, if the PDF still gives exactly the stored rows."""
    result = Result(item.cnr, item.dataset_path, "checked")
    with Session(engine) as session:
        judgment = session.scalars(select(Judgment).where(Judgment.cnr == item.cnr)).one_or_none()
        status = judgment.ingestion_status if judgment else None
        if status is None or status.stage not in (Stage.PARSED, Stage.CHUNKED, Stage.INDEXED):
            result.outcome = "skipped"
            return result
        try:
            path, result.downloaded = ensure_pdf(item, pdf_dir, fetch)
            parsed = _read(path, judgment.title, result)
        except Exception as error:
            result.outcome = "failed"
            result.error = f"{type(error).__name__}: {error}"[:500]
            return result
        stored = [
            (p.section_type, p.paragraph_number, p.page_start, p.page_end, p.text)
            for p in judgment.paragraphs
        ]
        found = [
            (p.section_type, p.number, p.page_start, p.page_end, p.text) for p in parsed.paragraphs
        ]
        if stored != found:
            result.outcome = "failed"
            result.error = "The PDF now gives different paragraphs, so nothing was saved"
            return result
        status.unreadable_pages = result.unreadable_pages
        status.warnings = result.warnings
        session.commit()
    return result


def _set_stage(
    status: IngestionStatus,
    stage: Stage,
    failed_stage: Stage | None = None,
    error: str | None = None,
) -> None:
    status.stage = stage
    status.failed_stage = failed_stage
    status.error_message = error


def _has_chunks(session: Session, judgment: Judgment) -> bool:
    query = select(Chunk.id).where(Chunk.judgment_id == judgment.id).limit(1)
    return session.scalar(query) is not None


def count_stored(engine: Engine) -> dict[str, int]:
    """Totals read back from the database, not from the run."""
    with Session(engine) as session:
        stages = session.execute(
            select(IngestionStatus.stage, func.count()).group_by(IngestionStatus.stage)
        )
        sections = session.execute(
            select(Paragraph.section_type, func.count()).group_by(Paragraph.section_type)
        )
        numbered = session.scalar(
            select(func.count()).where(Paragraph.paragraph_number.is_not(None))
        )
        # Only judgments with stored text: a failed one has nothing to check.
        checks = Counter(
            status.text_check
            for status in session.scalars(select(IngestionStatus))
            if status.stage in (Stage.PARSED, Stage.CHUNKED, Stage.INDEXED)
        )
        return {
            **{f"judgments {stage}": count for stage, count in stages},
            **{f"text {check}": checks[check] for check in TextCheck},
            **{f"rows {section}": count for section, count in sections},
            "rows with a paragraph number": numbered or 0,
        }

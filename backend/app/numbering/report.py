"""Runs the Validator on stored judgments and writes a report. Changes nothing else.

The report holds numbers, positions and reasons, never the text of a judgment.
"""

import hashlib
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.db.models import Judgment, Paragraph, SectionType
from app.ingestion.pdf_text import PdfReadError, extract_pages, find_unreadable_pages
from app.numbering.lines import StoredText, match_lines
from app.numbering.rules import (
    RULES_VERSION,
    JudgmentInput,
    NumberResult,
    ParagraphInput,
    ParagraphResult,
    ReasonCode,
    validate,
)

WORKERS = 3


@dataclass(frozen=True)
class StoredJudgment:
    cnr: str
    dataset_path: str
    pdf_sha256: str | None
    paragraphs: list[tuple[int, str | None, int, int, str]]  # Position, number, pages, text


class JudgmentReport(BaseModel):
    cnr: str
    dataset_path: str
    problem: str | None  # Why the PDF could not be used. Every number is then withheld
    unreadable_pages: list[int]
    unmatched_paragraphs: list[int]
    paragraphs: list[ParagraphResult]


class Report(BaseModel):
    rules_version: str = RULES_VERSION
    note: str = (
        "Automatic result. 'validated' means no rule found a problem: not checked by a human,"
        " and nothing about claim support."
    )
    dataset: str
    database_sha256: str
    results: dict[str, int]
    reasons: dict[str, int]  # Numbers with this reason. One number can have several
    only_reason: dict[str, int]  # Numbers withheld for this reason alone
    judgments: list[JudgmentReport]


def read_judgments(engine: Engine) -> list[StoredJudgment]:
    """The court's own paragraphs of every judgment that has any."""
    with Session(engine) as session:
        found = []
        for judgment_id, cnr, path, checksum in session.execute(
            select(Judgment.id, Judgment.cnr, Judgment.dataset_path, Judgment.pdf_sha256).order_by(
                Judgment.dataset_path
            )
        ).all():
            rows = session.execute(
                select(
                    Paragraph.position,
                    Paragraph.paragraph_number,
                    Paragraph.page_start,
                    Paragraph.page_end,
                    Paragraph.text,
                )
                .where(
                    Paragraph.judgment_id == judgment_id,
                    Paragraph.section_type == SectionType.JUDGMENT,
                )
                .order_by(Paragraph.position)
            ).all()
            if rows:
                found.append(StoredJudgment(cnr, path, checksum, [tuple(row) for row in rows]))
        return found


def check_judgment(judgment: StoredJudgment, pdf_dir: Path) -> JudgmentReport:
    pdf = pdf_dir / f"{judgment.dataset_path}_EN.pdf"
    texts = [StoredText(start, end, text) for _, _, start, end, text in judgment.paragraphs]
    problem = None
    unreadable: list[int] = []
    lines = [None] * len(texts)
    try:
        if hashlib.sha256(pdf.read_bytes()).hexdigest() != judgment.pdf_sha256:
            problem = "The PDF is not the one that was stored"
        else:
            lines = match_lines(extract_pages(pdf), texts)
            unreadable = find_unreadable_pages(pdf)
    except (OSError, PdfReadError):
        problem = "The PDF is missing or cannot be read"

    paragraphs = [
        ParagraphInput(position, number, start, end, text, found)
        for (position, number, start, end, text), found in zip(
            judgment.paragraphs, lines, strict=True
        )
    ]
    return JudgmentReport(
        cnr=judgment.cnr,
        dataset_path=judgment.dataset_path,
        problem=problem,
        unreadable_pages=unreadable,
        unmatched_paragraphs=[p.position for p in paragraphs if p.lines is None],
        paragraphs=validate(JudgmentInput(judgment.cnr, paragraphs, unreadable)),
    )


def build_report(dataset: str, database: Path, engine: Engine, pdf_dir: Path) -> Report:
    judgments = read_judgments(engine)
    with ProcessPoolExecutor(max_workers=WORKERS) as pool:
        checked = list(pool.map(check_judgment, judgments, [pdf_dir] * len(judgments)))

    results = Counter(str(p.result) for j in checked for p in j.paragraphs)
    reasons: Counter[str] = Counter()
    only: Counter[str] = Counter()
    for judgment in checked:
        for paragraph in judgment.paragraphs:
            codes = {str(reason.code) for reason in paragraph.reasons}
            reasons.update(codes)
            if len(codes) == 1:
                only.update(codes)
    return Report(
        dataset=dataset,
        database_sha256=hashlib.sha256(database.read_bytes()).hexdigest(),
        results={str(result): results[result] for result in NumberResult},
        reasons={str(code): reasons[code] for code in ReasonCode},
        only_reason={str(code): only[code] for code in ReasonCode},
        judgments=checked,
    )


def write_report(report: Report, folder: Path) -> Path:
    """Never replaces an earlier report."""
    folder.mkdir(parents=True, exist_ok=True)
    time = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    path = folder / f"numbering-{report.dataset}-v{report.rules_version}-{time}.json"
    with path.open("x", encoding="utf-8", newline="\n") as file:
        json.dump(report.model_dump(mode="json"), file, ensure_ascii=False, indent=1)
        file.write("\n")
    return path

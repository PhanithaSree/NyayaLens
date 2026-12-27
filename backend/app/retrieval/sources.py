"""Follows search results back to the original paragraphs, their pages and their judgment.

This shows where a text comes from. It does not show that the text answers a question or
supports a statement. Internal only: nothing here is ready to be shown as a citation.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.chunking.chunker import PART_SEPARATOR
from app.db.models import Chunk, ChunkParagraph, Judgment, Paragraph, SectionType
from app.embedding.store import text_checksum
from app.retrieval.search import ChunkHit

# The form written by chunk_key(): CNR, chunk set, position
CHUNK_KEY = re.compile(r"([^:]{16}):([^:]+):([1-9][0-9]{0,8})")


class TraceError(Exception):
    """A search result does not lead to a trustworthy source."""


@dataclass(frozen=True)
class JudgmentSource:
    cnr: str  # Unique and permanent
    dataset_path: str
    title: str
    neutral_citation: str | None
    scr_citation: str
    decision_date: date
    source_url: str
    pdf_sha256: str
    license: str


@dataclass(frozen=True)
class ParagraphSource:
    """A whole original paragraph, and which part of it the chunk covers."""

    paragraph_id: int  # The database's row number, never a chunk's. Changes after a new parse.
    position: int  # With the CNR, this names the paragraph without using row numbers
    detected_number: str | None  # As found in the PDF. Some are known to be wrong.
    page_start: int  # Pages of the PDF file for the whole paragraph, not only for the part
    page_end: int
    text: str
    char_start: int
    char_end: int

    @property
    def covered_text(self) -> str:
        return self.text[self.char_start : self.char_end]


@dataclass(frozen=True)
class ChunkSource:
    hit: ChunkHit
    judgment: JudgmentSource
    paragraphs: tuple[ParagraphSource, ...]  # In the order of the judgment


def trace_hits(engine: Engine, hits: Iterable[ChunkHit]) -> list[ChunkSource]:
    """The source of every hit, in the same order. One untraceable hit stops everything."""
    with Session(engine) as session:
        return [_trace(session, hit) for hit in hits]


def _trace(session: Session, hit: ChunkHit) -> ChunkSource:
    key = hit.chunk_key
    parts = CHUNK_KEY.fullmatch(key)
    if not parts:
        raise TraceError(f"Not a chunk key: {key!r}")
    cnr, chunk_set, position = parts.groups()
    row = session.execute(
        select(Chunk, Judgment)
        .join(Judgment, Judgment.id == Chunk.judgment_id)
        .where(Judgment.cnr == cnr, Chunk.chunk_set == chunk_set, Chunk.position == int(position))
    ).one_or_none()
    if row is None:
        raise TraceError(f"{key} is not in the database")
    chunk, judgment = row
    # After chunks are rebuilt, the same key can belong to another text
    if text_checksum(chunk.text) != hit.text_sha256:
        raise TraceError(f"{key}: the text has changed since the vectors were loaded")
    if not (judgment.source_url.strip() and judgment.pdf_sha256):
        raise TraceError(f"{key}: the judgment has no PDF link or checksum")

    links = session.execute(
        select(ChunkParagraph, Paragraph)
        .join(Paragraph, Paragraph.id == ChunkParagraph.paragraph_id)
        .where(ChunkParagraph.chunk_id == chunk.id)
        .order_by(Paragraph.position)
    ).all()
    paragraphs = tuple(_paragraph_source(key, chunk, link, paragraph) for link, paragraph in links)
    # Also fails when no paragraph is linked, because a chunk's text is never empty
    if PART_SEPARATOR.join(paragraph.covered_text for paragraph in paragraphs) != chunk.text:
        raise TraceError(f"{key}: the text does not match its {len(paragraphs)} linked paragraphs")
    return ChunkSource(hit, _judgment_source(judgment), paragraphs)


def _paragraph_source(
    key: str, chunk: Chunk, link: ChunkParagraph, paragraph: Paragraph
) -> ParagraphSource:
    # The database does not enforce these three rules
    if paragraph.judgment_id != chunk.judgment_id:
        raise TraceError(f"{key} is linked to a paragraph of another judgment")
    if paragraph.section_type != SectionType.JUDGMENT:
        raise TraceError(f"{key} is linked to text that is not the court's own")
    # Checked here, because Python shortens a range that is too long without an error
    if not 0 <= link.char_start < link.char_end <= len(paragraph.text):
        raise TraceError(f"{key} has a character range outside its paragraph")
    return ParagraphSource(
        paragraph_id=paragraph.id,
        position=paragraph.position,
        detected_number=paragraph.paragraph_number,
        page_start=paragraph.page_start,
        page_end=paragraph.page_end,
        text=paragraph.text,
        char_start=link.char_start,
        char_end=link.char_end,
    )


def _judgment_source(judgment: Judgment) -> JudgmentSource:
    return JudgmentSource(
        cnr=judgment.cnr,
        dataset_path=judgment.dataset_path,
        title=judgment.title,
        neutral_citation=judgment.neutral_citation,
        scr_citation=judgment.scr_citation,
        decision_date=judgment.decision_date,
        source_url=judgment.source_url,
        pdf_sha256=judgment.pdf_sha256,
        license=judgment.license,
    )

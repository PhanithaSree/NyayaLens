"""Chunks each parsed judgment and saves the result.

All chunk sets of a judgment are saved together or not at all, so a stopped run can simply
be started again. A judgment that fails is recorded with its reason, and the others continue.
"""

import hashlib
import json
import logging
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from sqlalchemy import Engine, delete, func, select
from sqlalchemy.orm import Session

from app.chunking.checks import check_chunks
from app.chunking.chunker import NewChunk, SourceParagraph, chunk_key, chunk_paragraphs
from app.chunking.tokens import CountTokens, EmbeddingModel
from app.db.models import (
    Chunk,
    ChunkParagraph,
    IngestionStatus,
    Judgment,
    Paragraph,
    Stage,
)

logger = logging.getLogger(__name__)


@dataclass
class Result:
    cnr: str
    dataset_path: str
    outcome: str  # "chunked", "skipped" or "failed"
    detail: str = ""
    chunks: dict[str, int] = field(default_factory=dict)


def run(
    engine: Engine, counters: Mapping[EmbeddingModel, CountTokens], *, rebuild: bool = False
) -> Iterable[Result]:
    """Processes the judgments one by one, giving each result as soon as it is saved."""
    with Session(engine) as session:
        ids = session.scalars(select(Judgment.id).order_by(Judgment.id)).all()
    for judgment_id in ids:
        yield _process(engine, judgment_id, counters, rebuild)


def _process(
    engine: Engine, judgment_id: int, counters: Mapping[EmbeddingModel, CountTokens], rebuild: bool
) -> Result:
    with Session(engine) as session:
        judgment = session.get_one(Judgment, judgment_id)
        result = Result(judgment.cnr, judgment.dataset_path, "skipped")
        status = judgment.ingestion_status
        if status is None:
            raise RuntimeError(f"{judgment.cnr} has no ingestion status")

        if status.stage == Stage.INDEXED:
            result.detail = "already indexed"
            return result
        failed_here = status.stage == Stage.FAILED and status.failed_stage == Stage.CHUNKED
        if status.stage not in (Stage.PARSED, Stage.CHUNKED) and not failed_here:
            result.detail = f"not parsed yet (stage: {status.stage})"
            return result

        existing = set(
            session.scalars(
                select(Chunk.chunk_set).where(Chunk.judgment_id == judgment_id).distinct()
            )
        )
        wanted = {m: c for m, c in counters.items() if rebuild or m.chunk_set not in existing}
        if not wanted:
            return result

        status.attempts += 1
        session.commit()
        try:
            paragraphs = [
                SourceParagraph(p.id, p.position, p.paragraph_number, p.section_type, p.text)
                for p in judgment.paragraphs
            ]
            for model, count in wanted.items():
                chunks = chunk_paragraphs(paragraphs, model.max_tokens, model.overlap_tokens, count)
                if not chunks:
                    raise ValueError("no judgment text to chunk")
                check_chunks(paragraphs, chunks, model.max_tokens, count)
                session.execute(
                    delete(Chunk).where(
                        Chunk.judgment_id == judgment_id, Chunk.chunk_set == model.chunk_set
                    )
                )
                session.add_all(_to_rows(judgment_id, model.chunk_set, chunks))
                result.chunks[model.chunk_set] = len(chunks)
            status.stage = Stage.CHUNKED
            status.failed_stage = status.error_message = None
            session.commit()
            result.outcome = "chunked"
        except Exception as error:
            # One bad judgment must not stop the rest. The reason is saved, not hidden.
            session.rollback()
            result.outcome = "failed"
            result.detail = f"{type(error).__name__}: {error}"[:500]
            result.chunks = {}
            # Chunks from an earlier run would no longer match the "failed" status.
            session.execute(delete(Chunk).where(Chunk.judgment_id == judgment_id))
            status.stage = Stage.FAILED
            status.failed_stage = Stage.CHUNKED
            status.error_message = result.detail
            session.commit()
            logger.warning("%s failed at chunking: %s", judgment.cnr, result.detail)
    return result


def _to_rows(judgment_id: int, chunk_set: str, chunks: list[NewChunk]) -> list[Chunk]:
    return [
        Chunk(
            judgment_id=judgment_id,
            chunk_set=chunk_set,
            position=position,
            text=chunk.text,
            token_count=chunk.token_count,
            paragraph_links=[
                ChunkParagraph(
                    paragraph_id=part.paragraph.id, char_start=part.start, char_end=part.end
                )
                for part in chunk.parts
            ],
        )
        for position, chunk in enumerate(chunks, start=1)
    ]


def delete_chunks(engine: Engine) -> int:
    """Removes every chunk and returns the judgments to "parsed". Paragraphs are kept."""
    with Session(engine) as session, session.begin():
        indexed = select(IngestionStatus).where(IngestionStatus.stage == Stage.INDEXED).limit(1)
        if session.scalar(indexed) is not None:
            raise ValueError("Some judgments are indexed. Remove them from the index first")
        for status in session.scalars(
            select(IngestionStatus).where(IngestionStatus.stage == Stage.CHUNKED)
        ):
            status.stage = Stage.PARSED
        return session.execute(delete(Chunk)).rowcount


def summarize(engine: Engine) -> dict[str, dict[str, int | str]]:
    """Totals and a fingerprint of each chunk set, read back from the database.

    Two runs with the same fingerprint stored the same IDs, texts and links.
    """
    summary: dict[str, dict[str, int | str]] = {}
    with Session(engine) as session:
        totals = session.execute(
            select(Chunk.chunk_set, func.count(), func.max(Chunk.token_count))
            .group_by(Chunk.chunk_set)
            .order_by(Chunk.chunk_set)
        ).all()
        for chunk_set, chunks, largest in totals:
            # Positions, not row numbers, because row numbers change after a rebuild.
            rows = session.execute(
                select(
                    Judgment.cnr,
                    Chunk.position,
                    Chunk.token_count,
                    Chunk.text,
                    Paragraph.position,
                    ChunkParagraph.char_start,
                    ChunkParagraph.char_end,
                )
                .join(Chunk, Chunk.judgment_id == Judgment.id)
                .join(ChunkParagraph, ChunkParagraph.chunk_id == Chunk.id)
                .join(Paragraph, Paragraph.id == ChunkParagraph.paragraph_id)
                .where(Chunk.chunk_set == chunk_set)
                .order_by(Judgment.cnr, Chunk.position, Paragraph.position)
            )
            digest = hashlib.sha256()
            links = 0
            for cnr, position, *rest in rows:
                line = json.dumps([chunk_key(cnr, chunk_set, position), *rest])
                digest.update(line.encode() + b"\n")
                links += 1
            summary[chunk_set] = {
                "chunks": chunks,
                "links": links,
                "largest": largest,
                "fingerprint": digest.hexdigest(),
            }
    return summary

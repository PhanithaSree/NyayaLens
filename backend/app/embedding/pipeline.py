"""Creates the vectors of one chunk set, one judgment at a time.

The database is only read. A judgment whose vectors are current is skipped, so a stopped run
can simply be started again.
"""

import logging
from collections.abc import Iterator
from dataclasses import dataclass

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.db.models import Chunk, Judgment
from app.embedding.embedder import Embedder, EmbeddingError
from app.embedding.store import EmbeddingFileStore

logger = logging.getLogger(__name__)


@dataclass
class JudgmentChunks:
    cnr: str
    dataset_path: str
    positions: list[int]
    texts: list[str]
    token_counts: list[int]


@dataclass
class Result:
    cnr: str
    dataset_path: str
    outcome: str  # "embedded", "skipped" or "failed"
    vectors: int = 0
    detail: str = ""


@dataclass
class Coverage:
    """Compares the vector files with the chunks in the database."""

    judgments: int
    chunks: int
    current_vectors: int
    missing: list[str]  # No file
    outdated: list[str]  # Changed text, another model, or a damaged file
    extra: list[str]  # A file without chunks in the database

    @property
    def complete(self) -> bool:
        return self.chunks > 0 and not (self.missing or self.outdated or self.extra)


def read_chunks(engine: Engine, chunk_set: str) -> Iterator[JudgmentChunks]:
    with Session(engine) as session:
        judgments = session.execute(
            select(Judgment.id, Judgment.cnr, Judgment.dataset_path)
            .where(Judgment.chunks.any(Chunk.chunk_set == chunk_set))
            .order_by(Judgment.id)
        ).all()
        for judgment_id, cnr, dataset_path in judgments:
            rows = session.execute(
                select(Chunk.position, Chunk.text, Chunk.token_count)
                .where(Chunk.judgment_id == judgment_id, Chunk.chunk_set == chunk_set)
                .order_by(Chunk.position)
            ).all()
            positions, texts, token_counts = (list(column) for column in zip(*rows, strict=True))
            yield JudgmentChunks(cnr, dataset_path, positions, texts, token_counts)


def run(
    engine: Engine, embedder: Embedder, store: EmbeddingFileStore, *, rebuild: bool = False
) -> Iterator[Result]:
    """Gives each result as soon as its file is saved."""
    if store.spec != embedder.spec:
        raise ValueError("The store and the embedder are for different models")
    for judgment in read_chunks(engine, store.spec.chunk_set):
        result = Result(judgment.cnr, judgment.dataset_path, "skipped")
        if rebuild or not store.is_current(judgment.cnr, judgment.positions, judgment.texts):
            store.remove_manifest()  # The set is not complete until everything is current again
            try:
                _embed(judgment, embedder, store)
                result.outcome = "embedded"
                result.vectors = len(judgment.positions)
            except Exception as error:
                # One bad judgment must not stop the rest. The reason is reported, not hidden.
                result.outcome = "failed"
                result.detail = f"{type(error).__name__}: {error}"[:500]
                logger.warning("%s failed at embedding: %s", judgment.cnr, result.detail)
        yield result


def _embed(judgment: JudgmentChunks, embedder: Embedder, store: EmbeddingFileStore) -> None:
    token_ids = embedder.tokenize(judgment.texts)
    for position, ids, stored in zip(
        judgment.positions, token_ids, judgment.token_counts, strict=True
    ):
        if len(ids) != stored:
            raise EmbeddingError(f"Chunk {position} has {len(ids)} tokens, but {stored} are stored")
    vectors = embedder.embed_tokens(token_ids)
    store.save(judgment.cnr, judgment.positions, judgment.texts, vectors)


def check(engine: Engine, store: EmbeddingFileStore) -> Coverage:
    coverage = Coverage(0, 0, 0, [], [], [])
    files = store.cnrs()
    for judgment in read_chunks(engine, store.spec.chunk_set):
        coverage.judgments += 1
        coverage.chunks += len(judgment.positions)
        if judgment.cnr not in files:
            coverage.missing.append(judgment.cnr)
        elif store.is_current(judgment.cnr, judgment.positions, judgment.texts):
            coverage.current_vectors += len(judgment.positions)
        else:
            coverage.outdated.append(judgment.cnr)
        files.discard(judgment.cnr)
    coverage.extra = sorted(files)
    return coverage

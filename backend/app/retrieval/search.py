"""Exact search: compares the question with every chunk vector of one model.

A result holds the chunk's key, score and text checksum. The text and its source stay in the
database; `sources.py` finds them.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

import numpy as np
from sqlalchemy import Engine

from app.chunking.chunker import chunk_key
from app.embedding.embedder import QuestionVector
from app.embedding.models import EmbeddingSpec
from app.embedding.pipeline import read_chunks
from app.embedding.store import (
    LENGTH_TOLERANCE,
    EmbeddingFileStore,
    VectorFileError,
    text_checksum,
)

# Tiny calculation differences appear after the sixth decimal. They must not decide the order.
SCORE_DECIMALS = 6


class SearchError(Exception):
    """The stored vectors or the question cannot be used for a correct search."""


@dataclass(frozen=True)
class ChunkHit:
    chunk_key: str
    # Cosine similarity (-1 to 1), BM25 or RRF score. Only comparable within one method, and
    # it measures closeness, not legal support.
    score: float
    text_sha256: str  # Of the text that was searched, so that a later change is noticed


class VectorSearcher(Protocol):
    """What hybrid search needs. NumPy provides it now; Qdrant could later."""

    def search(self, question: QuestionVector, k: int) -> list[ChunkHit]: ...


class NumpyVectorSearcher:
    """Holds all vectors of one model in memory. Use `load_searcher` to create it."""

    def __init__(
        self,
        spec: EmbeddingSpec,
        chunk_keys: Sequence[str],
        text_sha256: Sequence[str],
        vectors: np.ndarray,
    ) -> None:
        """Row n of `vectors` belongs to key n and checksum n. If scores are equal, the earlier
        row wins."""
        if vectors.shape != (len(chunk_keys), spec.dimensions):
            raise SearchError(f"{len(chunk_keys)} chunk keys, but vectors of shape {vectors.shape}")
        if len(text_sha256) != len(chunk_keys):
            raise SearchError(f"{len(chunk_keys)} chunk keys, but {len(text_sha256)} checksums")
        self.spec = spec
        self._chunk_keys = list(chunk_keys)
        self._text_sha256 = list(text_sha256)
        self._vectors = vectors

    def __len__(self) -> int:
        return len(self._chunk_keys)

    def search(self, question: QuestionVector, k: int) -> list[ChunkHit]:
        """The k most similar chunks, best first. Fewer if there are not k chunks."""
        if k < 1:
            raise ValueError("k must be at least 1")
        self._check(question)
        # Every vector has length 1, so the dot product is the cosine similarity
        scores = (self._vectors @ question.vector).astype(np.float64).round(SCORE_DECIMALS)
        # argsort puts the smallest first, so the minus sign puts the best score first.
        # "stable" keeps equal scores in row order.
        best_rows = np.argsort(-scores, kind="stable")[:k]
        return [
            ChunkHit(self._chunk_keys[row], float(scores[row]), self._text_sha256[row])
            for row in best_rows
        ]

    def _check(self, question: QuestionVector) -> None:
        # First, because vectors of another model can have the right shape
        if question.model_fingerprint != self.spec.fingerprint():
            raise SearchError("The question was embedded by another model or version")
        vector = question.vector
        if vector.shape != (self.spec.dimensions,) or vector.dtype != np.float32:
            raise SearchError(
                f"Expected {self.spec.dimensions} float32 numbers, "
                f"not {vector.dtype} of shape {vector.shape}"
            )
        # Written so that an invalid number (NaN) fails too
        if not abs(np.linalg.norm(vector) - 1) <= LENGTH_TOLERANCE:
            raise SearchError("The question vector does not have length 1")


def load_searcher(engine: Engine, store: EmbeddingFileStore) -> NumpyVectorSearcher:
    """Loads the vectors of every chunk in the database, or none at all.

    The database decides which chunks exist, so a leftover file can never give a result.
    """
    chunk_set = store.spec.chunk_set
    chunk_keys: list[str] = []
    text_sha256: list[str] = []
    # The empty first part lets a database without chunks give an empty searcher
    parts = [np.empty((0, store.spec.dimensions), dtype=np.float32)]
    problems: list[str] = []
    # Sorted by CNR, then position: this is the order of equal scores. Database row numbers
    # would not do, because they change after a rebuild.
    for judgment in sorted(read_chunks(engine, chunk_set), key=lambda judgment: judgment.cnr):
        try:
            stored = store.load(judgment.cnr)
        except VectorFileError as error:
            problems.append(str(error))
            continue
        checksums = [text_checksum(text) for text in judgment.texts]
        if stored.positions != judgment.positions or stored.text_sha256 != checksums:
            problems.append(f"{judgment.cnr}: the vectors are outdated")
            continue
        chunk_keys += [chunk_key(judgment.cnr, chunk_set, p) for p in judgment.positions]
        text_sha256 += checksums
        parts.append(stored.vectors)
    if problems:
        raise SearchError(
            f"{len(problems)} judgments have no usable vectors for {chunk_set}. "
            f"First: {problems[0]}. See: python -m app.embedding {chunk_set} --check"
        )
    return NumpyVectorSearcher(store.spec, chunk_keys, text_sha256, np.concatenate(parts))

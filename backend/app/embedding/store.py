"""Vector files: data/embeddings/<chunk set>/<CNR>.npz, one per judgment.

A file holds the chunk positions, a checksum of each chunk's text, and the vectors. With the
CNR and the chunk set, a position gives the chunk's permanent ID (see `chunk_key`). The text
itself stays in the database.
"""

import hashlib
import json
import os
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from app.embedding.models import EmbeddingSpec

MANIFEST = "manifest.json"
LENGTH_TOLERANCE = 1e-5


class VectorFileError(Exception):
    """The vectors are damaged, or do not belong to this model."""


@dataclass(frozen=True)
class StoredVectors:
    positions: list[int]
    text_sha256: list[str]
    vectors: np.ndarray


def text_checksum(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


class EmbeddingFileStore:
    """The vector files of one model."""

    def __init__(self, root: Path, spec: EmbeddingSpec) -> None:
        self.spec = spec
        self.folder = root / spec.chunk_set

    def path(self, cnr: str) -> Path:
        return self.folder / f"{cnr}.npz"

    def cnrs(self) -> set[str]:
        return {path.stem for path in self.folder.glob("*.npz")}

    def save(self, cnr: str, positions: Sequence[int], texts: Sequence[str], vectors) -> None:
        self._check(positions, texts, vectors)
        self.folder.mkdir(parents=True, exist_ok=True)
        # Written under another name first, so a stopped run never leaves half a file.
        partial = self.folder / f"{cnr}.part"
        with partial.open("wb") as file:
            np.savez(
                file,
                # Read back by load(), so a file of another model is never accepted
                model=np.array(self.spec.fingerprint()),
                positions=np.array(positions, dtype=np.int32),
                text_sha256=np.array([text_checksum(text) for text in texts]),
                vectors=vectors,
            )
            file.flush()
            os.fsync(file.fileno())
        partial.replace(self.path(cnr))

    def load(self, cnr: str) -> StoredVectors:
        try:
            with np.load(self.path(cnr), allow_pickle=False) as data:
                model = str(data["model"])
                stored = StoredVectors(
                    data["positions"].tolist(), data["text_sha256"].tolist(), data["vectors"]
                )
        except (OSError, ValueError, KeyError, EOFError, zipfile.BadZipFile) as error:
            raise VectorFileError(f"{cnr}: cannot read the vector file: {error}") from error
        if model != self.spec.fingerprint():
            raise VectorFileError(f"{cnr}: the vectors were made by another model or version")
        self._check(stored.positions, stored.text_sha256, stored.vectors)
        return stored

    def is_current(self, cnr: str, positions: Sequence[int], texts: Sequence[str]) -> bool:
        """False if the file is missing, damaged, of another model, or if any text changed."""
        try:
            stored = self.load(cnr)
        except VectorFileError:
            return False
        return stored.positions == list(positions) and stored.text_sha256 == [
            text_checksum(text) for text in texts
        ]

    def write_manifest(self, judgments: int, vectors: int) -> None:
        """Describes the finished set. Only written when every judgment has its vectors."""
        content = {
            "model": self.spec.identity(),
            "model_fingerprint": self.spec.fingerprint(),
            "judgments": judgments,
            "vectors": vectors,
        }
        partial = self.folder / f"{MANIFEST}.part"
        partial.write_text(json.dumps(content, indent=2), encoding="utf-8")
        partial.replace(self.folder / MANIFEST)

    def remove_manifest(self) -> None:
        (self.folder / MANIFEST).unlink(missing_ok=True)

    def _check(self, positions: Sequence[int], texts: Sequence[str], vectors: np.ndarray) -> None:
        expected = (len(positions), self.spec.dimensions)
        if vectors.shape != expected or vectors.dtype != np.float32 or len(texts) != len(positions):
            raise VectorFileError(f"Expected vectors of shape {expected}, not {vectors.shape}")
        if len(set(positions)) != len(positions):
            raise VectorFileError("A chunk has two vectors")
        lengths = np.linalg.norm(vectors, axis=1)
        # Written so that an invalid number (NaN) fails too
        if not (np.abs(lengths - 1) <= LENGTH_TOLERANCE).all():
            raise VectorFileError("A vector does not have length 1")

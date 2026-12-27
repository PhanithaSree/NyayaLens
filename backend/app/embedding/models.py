"""The two embedding models, their exact files, and how each one makes its vector.

Both models give 384 numbers, so using the wrong one causes no error. Everything that decides
the vector is therefore fixed here and stored next to the vectors.
"""

import hashlib
import json
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import BinaryIO

from app.chunking.tokens import MODELS, EmbeddingModel

WEIGHTS_FILE = "onnx/model.onnx"
READ_SIZE = 1024 * 1024


class ModelFileError(Exception):
    """The model file is missing, changed or cannot be downloaded."""


class Pooling(StrEnum):
    """How the vectors of all tokens become one vector. The model's authors decide this."""

    MEAN = "mean"  # The average of all tokens
    CLS = "cls"  # Only the special first token


@dataclass(frozen=True)
class EmbeddingSpec:
    model: EmbeddingModel  # Shared with chunking: same version, tokenizer and token limit
    weights_sha256: str
    weights_bytes: int
    pooling: Pooling
    dimensions: int = 384
    # Put before questions, never before chunks. It does not change the stored vectors, so it
    # is not part of identity(): adding it there would make every stored file unusable.
    question_prefix: str = ""

    @property
    def chunk_set(self) -> str:
        return self.model.chunk_set

    @property
    def weights_url(self) -> str:
        return (
            f"https://huggingface.co/{self.model.repository}/resolve/"
            f"{self.model.revision}/{WEIGHTS_FILE}"
        )

    def identity(self) -> dict[str, str | int]:
        """Everything that changes the stored vectors. Never compare different identities."""
        return {
            "chunk_set": self.model.chunk_set,
            "repository": self.model.repository,
            "revision": self.model.revision,
            "weights_file": WEIGHTS_FILE,
            "weights_sha256": self.weights_sha256,
            "tokenizer_sha256": self.model.tokenizer_sha256,
            "max_tokens": self.model.max_tokens,
            "pooling": str(self.pooling),
            "normalized": "length 1",
            "dimensions": self.dimensions,
        }

    def fingerprint(self) -> str:
        content = json.dumps(self.identity(), sort_keys=True)
        return hashlib.sha256(content.encode()).hexdigest()


_BY_CHUNK_SET = {model.chunk_set: model for model in MODELS}

SPECS = {
    spec.chunk_set: spec
    for spec in (
        EmbeddingSpec(
            model=_BY_CHUNK_SET["minilm-256-v1"],
            weights_sha256="6fd5d72fe4589f189f8ebc006442dbb529bb7ce38f8082112682524616046452",
            weights_bytes=90_405_214,
            pooling=Pooling.MEAN,
        ),
        EmbeddingSpec(
            model=_BY_CHUNK_SET["bge-small-512-v1"],
            weights_sha256="828e1496d7fabb79cfa4dcd84fa38625c0d3d21da474a00f08db0f559940cf35",
            weights_bytes=133_093_490,
            pooling=Pooling.CLS,
            # Recommended by the model's authors for short questions that search longer texts
            question_prefix="Represent this sentence for searching relevant passages: ",
        ),
    )
}


def _open_url(url: str) -> BinaryIO:
    return urllib.request.urlopen(url, timeout=60)


def get_weights(
    spec: EmbeddingSpec, folder: Path, open_url: Callable[[str], BinaryIO] = _open_url
) -> Path:
    """The path of the checked model file, downloading it the first time."""
    path = folder / spec.chunk_set / "model.onnx"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_suffix(".part")
        try:
            with open_url(spec.weights_url) as source, partial.open("wb") as target:
                left = spec.weights_bytes + 1  # Never store more than expected
                while left > 0 and (block := source.read(min(READ_SIZE, left))):
                    target.write(block)
                    left -= len(block)
            _check(spec, partial)
            partial.replace(path)
        except OSError as error:
            raise ModelFileError(f"Cannot get {spec.model.repository}: {error}") from error
        finally:
            partial.unlink(missing_ok=True)
        return path
    _check(spec, path)
    return path


def _check(spec: EmbeddingSpec, path: Path) -> None:
    with path.open("rb") as file:
        found = hashlib.file_digest(file, "sha256").hexdigest()
    if found != spec.weights_sha256:
        raise ModelFileError(f"The model file of {spec.model.repository} is not the expected file")

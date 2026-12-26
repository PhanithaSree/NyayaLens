"""Counts tokens exactly as each embedding model does.

Only the small tokenizer file is downloaded. No model weights are needed to count.
"""

import hashlib
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from tokenizers import Tokenizer

# Takes text and returns its number of tokens, including the model's special tokens.
CountTokens = Callable[[str], int]


class TokenizerError(Exception):
    """The tokenizer file is missing, changed or cannot be used."""


@dataclass(frozen=True)
class EmbeddingModel:
    # The name stored with each chunk. Raise the version when a chunking rule changes.
    chunk_set: str
    repository: str
    revision: str  # An exact version, so the file cannot change later
    tokenizer_sha256: str
    max_tokens: int  # The model reads no further than this
    overlap_tokens: int

    @property
    def tokenizer_url(self) -> str:
        return f"https://huggingface.co/{self.repository}/resolve/{self.revision}/tokenizer.json"


MODELS = (
    EmbeddingModel(
        chunk_set="minilm-256-v1",
        repository="sentence-transformers/all-MiniLM-L6-v2",
        revision="1110a243fdf4706b3f48f1d95db1a4f5529b4d41",
        tokenizer_sha256="be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
        max_tokens=256,
        overlap_tokens=50,
    ),
    EmbeddingModel(
        chunk_set="bge-small-512-v1",
        repository="BAAI/bge-small-en-v1.5",
        revision="5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
        tokenizer_sha256="d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66",
        max_tokens=512,
        overlap_tokens=64,
    ),
)


def _download(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=60) as response:
        return response.read(5_000_000)


def load_counter(
    model: EmbeddingModel, folder: Path, fetch: Callable[[str], bytes] = _download
) -> CountTokens:
    """Returns the model's token counter, downloading its tokenizer the first time."""
    path = folder / model.chunk_set / "tokenizer.json"
    try:
        content = path.read_bytes() if path.exists() else fetch(model.tokenizer_url)
    except OSError as error:
        raise TokenizerError(f"Cannot get the tokenizer of {model.repository}: {error}") from error
    if hashlib.sha256(content).hexdigest() != model.tokenizer_sha256:
        raise TokenizerError(f"The tokenizer of {model.repository} is not the expected file")
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)

    tokenizer = Tokenizer.from_str(content.decode("utf-8"))
    # MiniLM's file cuts text at 128 tokens. Left on, every chunk would seem to fit.
    tokenizer.no_truncation()
    tokenizer.no_padding()
    return lambda text: len(tokenizer.encode(text).ids)

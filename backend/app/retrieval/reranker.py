"""A small cross-encoder that reads the question and a chunk together and scores the pair.

Slower than vectors or BM25, so it only sees the best results of the hybrid search. A score
puts results in order. It is not a probability, and not a sign of legal support.
"""

import hashlib
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import BinaryIO

import numpy as np
from sqlalchemy import Engine
from tokenizers import Tokenizer

from app.chunking.chunker import chunk_key
from app.embedding.pipeline import read_chunks
from app.retrieval.hybrid import HybridSearcher, RankedChunk

REPOSITORY = "cross-encoder/ms-marco-MiniLM-L6-v2"  # Apache-2.0
REVISION = "233902d25c440f23af6f7d6e94d2946bac0bee0a"  # An exact version, so it cannot change
FOLDER = "reranker-minilm-l6-v2-quint8"
MAX_TOKENS = 512  # For the question and the chunk together

# Fixed by the user before any score was known. Never tuned on the evaluation questions.
RERANK_TOP = 20
RETURN_BEST = 5


class RerankerError(Exception):
    """A model file is missing, changed or cannot be downloaded, or the input is not usable."""


@dataclass(frozen=True)
class ModelFile:
    remote: str
    local: str
    size: int
    sha256: str


FILES = (
    # Quantized: the weights are stored as 8-bit whole numbers instead of 32-bit decimals.
    # About a quarter of the size, but the scores differ a little from the full model.
    ModelFile(
        "onnx/model_quint8_avx2.onnx",
        "model.onnx",
        23_200_716,
        "c80a8b34256ea453093d612e3ac48d3d965a0c0a48c7906709af8b8e28461bf9",
    ),
    ModelFile(
        "tokenizer.json",
        "tokenizer.json",
        711_396,
        "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66",
    ),
)

# Takes token IDs, the mask and the segment (0 question, 1 chunk). Returns one score per pair.
RunModel = Callable[[np.ndarray, np.ndarray, np.ndarray], np.ndarray]


@dataclass(frozen=True)
class PairScore:
    score: float
    cut: bool  # The end of the chunk did not fit and was not read


class Reranker:
    def __init__(self, tokenizer: Tokenizer, run_model: RunModel) -> None:
        self._tokenizer = tokenizer
        self._tokenizer.no_padding()
        # A chunk can fill the 512 tokens alone. Only its end is cut, never the question.
        self._tokenizer.enable_truncation(MAX_TOKENS, strategy="only_second")
        self._run_model = run_model

    def score(self, question: str, texts: Sequence[str]) -> list[PairScore]:
        """One result per text, in the order given. Higher means a better match."""
        if not question.strip():
            raise RerankerError("The question is empty")
        return [self._score_pair(question, text) for text in texts]

    def _score_pair(self, question: str, text: str) -> PairScore:
        # One pair at a time: in a batch, a quantized model's score also depends on the others
        pair = self._tokenizer.encode(question, text)
        ids, mask, segments = (
            np.array([values], dtype=np.int64)
            for values in (pair.ids, pair.attention_mask, pair.type_ids)
        )
        score = float(self._run_model(ids, mask, segments).reshape(-1)[0])
        if not np.isfinite(score):
            raise RerankerError("The model returned an invalid score")
        return PairScore(score, cut=bool(pair.overflowing))


class RerankedSearcher:
    """Hybrid search, then the reranker puts its first 20 results in a new order."""

    def __init__(
        self, hybrid: HybridSearcher, reranker: Reranker, texts: Mapping[str, str]
    ) -> None:
        self._hybrid = hybrid
        self._reranker = reranker
        self._texts = texts  # Chunk key to text

    def search(self, question: str) -> list[RankedChunk]:
        """The best 5. Each keeps its earlier ranks, and hit.score is still the RRF score."""
        found = self._hybrid.search(question, RERANK_TOP)
        pairs = self._reranker.score(question, [self._texts[item.hit.chunk_key] for item in found])
        order = sorted(zip(pairs, found, strict=True), key=lambda p: (-p[0].score, p[1].rrf_rank))
        return [
            replace(item, rerank_rank=rank)
            for rank, (_, item) in enumerate(order[:RETURN_BEST], start=1)
        ]


def load_texts(engine: Engine, chunk_set: str) -> dict[str, str]:
    return {
        chunk_key(judgment.cnr, chunk_set, position): text
        for judgment in read_chunks(engine, chunk_set)
        for position, text in zip(judgment.positions, judgment.texts, strict=True)
    }


def _open_url(url: str) -> BinaryIO:
    return urllib.request.urlopen(url, timeout=60)


def get_file(
    file: ModelFile, folder: Path, open_url: Callable[[str], BinaryIO] = _open_url
) -> Path:
    """The path of the checked file, downloading it the first time."""
    path = folder / FOLDER / file.local
    try:
        if path.exists():
            content = path.read_bytes()
        else:
            url = f"https://huggingface.co/{REPOSITORY}/resolve/{REVISION}/{file.remote}"
            with open_url(url) as source:
                content = source.read(file.size + 1)  # Never more than expected
    except OSError as error:
        raise RerankerError(f"Cannot get {file.remote}: {error}") from error
    if hashlib.sha256(content).hexdigest() != file.sha256:
        raise RerankerError(f"{file.remote} is not the expected file")
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_suffix(".part")
        partial.write_bytes(content)
        partial.replace(path)
    return path


def load_reranker(models_folder: Path) -> Reranker:
    model, tokenizer = (get_file(file, models_folder) for file in FILES)
    return Reranker(Tokenizer.from_file(str(tokenizer)), _load_model(model))


def _load_model(path: Path) -> RunModel:
    # Imported here, so that using the other searches does not load the runtime
    import onnxruntime

    onnxruntime.disable_telemetry_events()
    options = onnxruntime.SessionOptions()
    # Without these, memory is kept for every new text length
    options.enable_cpu_mem_arena = False
    options.enable_mem_pattern = False
    session = onnxruntime.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])

    def run(ids: np.ndarray, mask: np.ndarray, segments: np.ndarray) -> np.ndarray:
        inputs = {"input_ids": ids, "attention_mask": mask, "token_type_ids": segments}
        return session.run(None, inputs)[0]

    return run

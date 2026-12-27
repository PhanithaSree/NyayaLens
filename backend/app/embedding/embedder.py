"""Turns text into vectors on this computer, with ONNX Runtime.

Nothing is ever cut off silently: a text over the model's limit is an error.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from tokenizers import Tokenizer

from app.chunking.tokens import load_counter
from app.embedding.models import EmbeddingSpec, Pooling, get_weights

# Memory grows with the batch: 2,048 tokens are 8 texts of 256, or 4 of 512.
MAX_BATCH_TOKENS = 2048

# Takes token IDs and a mask (1 for a real token, 0 for padding), both [texts, tokens].
# Returns one vector per token: [texts, tokens, dimensions].
RunModel = Callable[[np.ndarray, np.ndarray], np.ndarray]


class EmbeddingError(Exception):
    """The text cannot be embedded correctly."""


@dataclass(frozen=True, eq=False)
class QuestionVector:
    """A question's vector and the model that made it. Only compare it with the same model's."""

    vector: np.ndarray  # One row of numbers, with length 1
    model_fingerprint: str


class Embedder:
    def __init__(self, spec: EmbeddingSpec, tokenizer: Tokenizer, run_model: RunModel) -> None:
        self.spec = spec
        self._tokenizer = tokenizer
        # MiniLM's file cuts text at 128 tokens and pads it. Both would go unnoticed.
        self._tokenizer.no_truncation()
        self._tokenizer.no_padding()
        self._run_model = run_model

    def tokenize(self, texts: Sequence[str]) -> list[list[int]]:
        """Token IDs of each text, including the model's special tokens."""
        return [encoding.ids for encoding in self._tokenizer.encode_batch(list(texts))]

    def embed(self, texts: Sequence[str]) -> np.ndarray:
        return self.embed_tokens(self.tokenize(texts))

    def embed_question(self, question: str) -> QuestionVector:
        """Chunks use embed(): some models expect a prefix, but only before questions."""
        # Asks the tokenizer, because some invisible characters are not spaces but give no tokens
        if not self._tokenizer.encode(question, add_special_tokens=False).ids:
            raise EmbeddingError("The question is empty")
        vector = self.embed([self.spec.question_prefix + question])[0]
        return QuestionVector(vector, self.spec.fingerprint())

    def embed_tokens(self, token_ids: Sequence[Sequence[int]]) -> np.ndarray:
        """One vector of length 1 per text, in the order given."""
        limit = self.spec.model.max_tokens
        for ids in token_ids:
            if len(ids) > limit:
                raise EmbeddingError(f"{len(ids)} tokens, but the model reads only {limit}")
        vectors = np.zeros((len(token_ids), self.spec.dimensions), dtype=np.float32)
        for batch in make_batches([len(ids) for ids in token_ids]):
            vectors[batch] = self._embed_batch([token_ids[index] for index in batch])
        return vectors

    def _embed_batch(self, token_ids: list[Sequence[int]]) -> np.ndarray:
        longest = max(len(ids) for ids in token_ids)
        ids = np.zeros((len(token_ids), longest), dtype=np.int64)
        mask = np.zeros_like(ids)
        for row, tokens in enumerate(token_ids):
            ids[row, : len(tokens)] = tokens
            mask[row, : len(tokens)] = 1
        vectors = pool(self._run_model(ids, mask), mask, self.spec.pooling)
        if vectors.shape != (len(token_ids), self.spec.dimensions):
            raise EmbeddingError(f"The model returned vectors of shape {vectors.shape}")
        lengths = np.linalg.norm(vectors, axis=1, keepdims=True)
        if not np.isfinite(lengths).all() or (lengths == 0).any():
            raise EmbeddingError("The model returned an invalid vector")
        return vectors / lengths


def make_batches(lengths: Sequence[int], max_tokens: int = MAX_BATCH_TOKENS) -> list[list[int]]:
    """Groups texts of similar length, so that little work is wasted on padding.

    Every text in a batch is padded to the longest one, so that decides the size.
    """
    batches: list[list[int]] = []
    for index in sorted(range(len(lengths)), key=lambda i: (lengths[i], i)):
        # Sorted, so this text is the longest of its batch
        if batches and (len(batches[-1]) + 1) * lengths[index] <= max_tokens:
            batches[-1].append(index)
        else:
            batches.append([index])
    return batches


def pool(token_vectors: np.ndarray, mask: np.ndarray, pooling: Pooling) -> np.ndarray:
    """One vector per text. Padding must not count."""
    if pooling is Pooling.CLS:
        return token_vectors[:, 0]
    weights = mask[:, :, np.newaxis].astype(token_vectors.dtype)
    return (token_vectors * weights).sum(axis=1) / weights.sum(axis=1)


def load_embedder(spec: EmbeddingSpec, models_folder: Path) -> Embedder:
    """Checks both model files and loads the model. Load only one at a time."""
    load_counter(spec.model, models_folder)  # Downloads the tokenizer if needed, and checks it
    tokenizer = Tokenizer.from_file(str(models_folder / spec.chunk_set / "tokenizer.json"))
    return Embedder(spec, tokenizer, _load_model(get_weights(spec, models_folder)))


def _load_model(path: Path) -> RunModel:
    # Imported here, so that checking stored vectors does not load the runtime
    import onnxruntime

    onnxruntime.disable_telemetry_events()
    options = onnxruntime.SessionOptions()
    # Without these, memory is kept for every new text length
    options.enable_cpu_mem_arena = False
    options.enable_mem_pattern = False
    session = onnxruntime.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])

    def run(ids: np.ndarray, mask: np.ndarray) -> np.ndarray:
        inputs = {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)}
        return session.run(["last_hidden_state"], inputs)[0]

    return run

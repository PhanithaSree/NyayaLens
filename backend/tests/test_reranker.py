"""Reranker tests with a made-up tokenizer and model. Nothing is downloaded."""

import hashlib
import io

import numpy as np
import pytest
from tokenizers import Tokenizer, models, pre_tokenizers

from app.retrieval.hybrid import RankedChunk
from app.retrieval.reranker import (
    FOLDER,
    ModelFile,
    RerankedSearcher,
    Reranker,
    RerankerError,
    get_file,
)
from app.retrieval.search import ChunkHit


@pytest.fixture
def reranker() -> Reranker:
    words = {"[UNK]": 0, "bail": 1, "rent": 2, "x": 3}
    tokenizer = Tokenizer(models.WordLevel(words, unk_token="[UNK]"))
    tokenizer.pre_tokenizer = pre_tokenizers.Whitespace()

    def share_of_question_words(ids, mask, segments):
        question, text = ids[segments == 0], ids[segments == 1]
        return np.array([[np.isin(text, question).mean()]])

    return Reranker(tokenizer, share_of_question_words)


def test_scores_keep_the_order_of_the_texts(reranker):
    scores = [pair.score for pair in reranker.score("bail", ["rent x", "bail", "bail x"])]
    assert scores == [0, 1, 0.5]


def test_a_text_that_does_not_fit_is_reported_as_cut(reranker):
    fits, too_long = reranker.score("bail", ["x " * 511, "x " * 512])
    assert (fits.cut, too_long.cut) == (False, True)


def test_an_empty_question_is_refused(reranker):
    with pytest.raises(RerankerError):
        reranker.score("  ", ["bail"])


def test_the_top_20_are_reranked_and_the_best_5_returned(reranker):
    texts = {f"c{place}": "rent" for place in range(1, 31)}
    texts |= {"c20": "bail", "c12": "bail x", "c21": "bail"}  # c21 is outside the top 20

    class FakeHybrid:
        def search(self, question, k):
            return [RankedChunk(ChunkHit(f"c{n}", 1 / n, ""), n, n, None) for n in range(1, k + 1)]

    results = RerankedSearcher(FakeHybrid(), reranker, texts).search("bail")

    # Equal scores keep the order of the hybrid search
    assert [(r.hit.chunk_key, r.rerank_rank, r.rrf_rank) for r in results] == [
        ("c20", 1, 20),
        ("c12", 2, 12),
        ("c1", 3, 1),
        ("c2", 4, 2),
        ("c3", 5, 3),
    ]


def test_a_changed_file_is_refused_and_not_saved(tmp_path):
    good = b"model"
    file = ModelFile("m.onnx", "m.onnx", len(good), hashlib.sha256(good).hexdigest())
    with pytest.raises(RerankerError):
        get_file(file, tmp_path, lambda url: io.BytesIO(b"other"))
    assert not (tmp_path / FOLDER).exists()
    path = get_file(file, tmp_path, lambda url: io.BytesIO(good))
    path.write_bytes(b"changed later")
    with pytest.raises(RerankerError):
        get_file(file, tmp_path)

"""BM25 and hybrid search tests. All text is made up."""

import numpy as np
import pytest

from app.embedding.embedder import QuestionVector
from app.embedding.store import text_checksum
from app.retrieval import hybrid
from app.retrieval.bm25 import Bm25Searcher, match_query
from app.retrieval.search import ChunkHit

TEXTS = {
    "murder": "He was convicted under Section 302 of the I.P.C. and sentenced to life.",
    "cruelty": "The complaint under Section 498-A IPC alleged cruelty by the husband.",
    "quash": "The High Court may quash proceedings under Section 482 of the Cr.P.C.",
    "rent": "The tenant did not pay the rent, so the eviction petition was allowed.",
    "bail": "Bail was refused because the accused might threaten witnesses.",
    "lease": "The lease had expired and the landlord wanted the premises back.",
}


@pytest.fixture
def bm25() -> Bm25Searcher:
    titles = ["RAO versus STATE"] * 3 + ["MEHTA versus GUPTA"] * 3
    return Bm25Searcher(list(TEXTS), titles, list(TEXTS.values()))


def keys(hits: list[ChunkHit]) -> list[str]:
    return [hit.chunk_key for hit in hits]


@pytest.mark.parametrize(
    ("question", "best"),
    [
        ("302", "murder"),
        ("What is the punishment under section 302?", "murder"),
        ("498A", "cruelty"),
        ("498-a", "cruelty"),
        ("Section 482 CrPC", "quash"),
        ("Can a tenant be evicted for not paying rent?", "rent"),  # "evicted" finds "eviction"
    ],
)
def test_section_numbers_and_natural_questions_find_the_right_text(bm25, question, best):
    assert keys(bm25.search(question, 3))[0] == best


@pytest.mark.parametrize("question", ["IPC", "I.P.C.", "ipc"])
def test_short_legal_terms_are_found_in_every_spelling(bm25, question):
    assert set(keys(bm25.search(question, 5))) == {"murder", "cruelty"}


def test_a_party_name_finds_the_judgment_by_its_title(bm25):
    assert set(keys(bm25.search("What was decided in Mehta v. Gupta?", 5))) == {
        "rent",
        "bail",
        "lease",
    }


@pytest.mark.parametrize(
    "question",
    [
        '"302',
        "302 AND",
        "NOT 302",
        "text:302",
        "302*",
        "(302",
        "^302 OR",
        "302 -- ; DROP",
        "NEAR(302",
    ],
)
def test_special_characters_are_plain_text(bm25, question):
    assert "murder" in keys(bm25.search(question, 5))


@pytest.mark.parametrize("question", ["", "  ?!*\"'", "zebra"])
def test_nothing_to_find_gives_no_result(bm25, question):
    assert bm25.search(question, 5) == []


def test_question_words_are_left_out_unless_there_is_nothing_else():
    assert match_query("What is bail?") == '"bail"'
    assert match_query("what is it") == '"what" OR "is" OR "it"'


def test_best_first_and_no_more_than_k(bm25):
    hits = bm25.search("section IPC cruelty husband", 2)
    assert keys(hits) == ["cruelty", "murder"]
    assert hits[0].score > hits[1].score > 0


class FakeSemantic:
    def search(self, question: QuestionVector, k: int) -> list[ChunkHit]:
        found = [("bail", 0.9), ("murder", 0.8), ("rent", 0.7)]
        return [ChunkHit(key, score, text_checksum(TEXTS[key])) for key, score in found][:k]


def test_hybrid_results_show_the_rank_of_every_method(bm25, monkeypatch):
    # RRF has its own tests. Here a fixed order shows that the ranks are reported correctly.
    given = []

    def join(rankings):
        given.extend(rankings)
        return [("murder", 0.03), ("bail", 0.02), ("cruelty", 0.01), ("rent", 0.005)]

    monkeypatch.setattr(hybrid, "reciprocal_rank_fusion", join)
    vector = QuestionVector(np.zeros(4, dtype=np.float32), "model")
    searcher = hybrid.HybridSearcher(lambda _: vector, FakeSemantic(), bm25)

    results = searcher.search("302 IPC", 3)

    assert given == [["bail", "murder", "rent"], ["murder", "cruelty"]]
    assert [
        (r.hit.chunk_key, r.rrf_rank, r.semantic_rank, r.bm25_rank, r.hit.score) for r in results
    ] == [("murder", 1, 2, 1, 0.03), ("bail", 2, 1, None, 0.02), ("cruelty", 3, None, 2, 0.01)]
    assert results[0].hit.text_sha256 == text_checksum(TEXTS["murder"])

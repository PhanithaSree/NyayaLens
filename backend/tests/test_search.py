"""Exact search tests. The vectors are small enough to check the scores by hand."""

from dataclasses import replace

import numpy as np
import pytest
from sqlalchemy import Engine, delete, update
from sqlalchemy.orm import Session
from test_db import make_chunk, make_judgment
from test_embedding import SET, make_spec

from app.db.models import Base, Chunk
from app.db.session import create_db_engine
from app.embedding.embedder import QuestionVector
from app.embedding.models import SPECS, Pooling
from app.embedding.store import EmbeddingFileStore, text_checksum
from app.retrieval.search import ChunkHit, NumpyVectorSearcher, SearchError, load_searcher

SPEC = make_spec()  # Vectors of 4 numbers


def rows(*vectors) -> np.ndarray:
    return np.array(vectors, dtype=np.float32).reshape(-1, 4)


def ask(*numbers, spec=SPEC) -> QuestionVector:
    return QuestionVector(np.array(numbers, dtype=np.float32), spec.fingerprint())


QUESTION = ask(1, 0, 0, 0)


def make_searcher(keys, vectors, spec=SPEC) -> NumpyVectorSearcher:
    return NumpyVectorSearcher(spec, keys, [f"checksum of {key}" for key in keys], vectors)


def hit(key: str, score: float) -> ChunkHit:
    return ChunkHit(key, score, f"checksum of {key}")


@pytest.fixture
def searcher() -> NumpyVectorSearcher:
    vectors = rows([0.6, 0.8, 0, 0], [0.8, 0.6, 0, 0], [0, 1, 0, 0], [-1, 0, 0, 0])
    return make_searcher(["A", "B", "C", "D"], vectors)


# --- Search ---


def test_scores_and_order_match_the_calculation_by_hand(searcher):
    assert searcher.search(QUESTION, 4) == [
        hit("B", 0.8),
        hit("A", 0.6),
        hit("C", 0.0),
        hit("D", -1.0),
    ]


@pytest.mark.parametrize(("k", "keys"), [(1, "B"), (2, "BA"), (4, "BACD"), (100, "BACD")])
def test_top_k(searcher, k, keys):
    assert [hit.chunk_key for hit in searcher.search(QUESTION, k)] == list(keys)


@pytest.mark.parametrize("k", [0, -1])
def test_k_must_be_positive(searcher, k):
    with pytest.raises(ValueError, match="at least 1"):
        searcher.search(QUESTION, k)


def test_scores_equal_cosine_similarity_of_vectors_of_any_length():
    random = np.random.default_rng(3)
    raw, question = random.normal(size=(500, 4)), random.normal(size=4)
    # The full formula, one chunk at a time, before anything has length 1
    expected = {
        str(n): sum(a * b for a, b in zip(row, question, strict=True))
        / (sum(a * a for a in row) ** 0.5 * sum(b * b for b in question) ** 0.5)
        for n, row in enumerate(raw)
    }
    vectors = (raw / np.linalg.norm(raw, axis=1, keepdims=True)).astype(np.float32)
    searcher = make_searcher(list(expected), vectors)
    hits = searcher.search(ask(*(question / np.linalg.norm(question))), 500)
    assert {hit.chunk_key: hit.score for hit in hits} == pytest.approx(expected, abs=2e-6)
    assert [hit.score for hit in hits] == sorted((hit.score for hit in hits), reverse=True)


def test_equal_scores_keep_row_order():
    keys = [str(n) for n in range(50)]
    searcher = make_searcher(keys, rows(*[[0.6, 0.8, 0, 0]] * 50))
    assert [hit.chunk_key for hit in searcher.search(QUESTION, 5)] == keys[:5]


def test_a_difference_after_the_sixth_decimal_does_not_decide_the_order():
    searcher = make_searcher(["first", "second"], rows([0.6, 0.8, 0, 0], [0.6000001, 0.8, 0, 0]))
    assert [hit.chunk_key for hit in searcher.search(QUESTION, 2)] == ["first", "second"]


def test_an_empty_searcher_finds_nothing_but_still_checks_the_question():
    searcher = make_searcher([], rows())
    assert searcher.search(QUESTION, 5) == []
    with pytest.raises(SearchError):
        searcher.search(ask(1, 0, 0), 5)


def test_a_question_of_another_model_is_refused(searcher):
    # The same numbers and the same shape: only the fingerprint is different
    with pytest.raises(SearchError, match="another model"):
        searcher.search(ask(1, 0, 0, 0, spec=make_spec(pooling=Pooling.CLS)), 1)


def test_minilm_and_bge_refuse_each_others_questions():
    vector = np.eye(1, 384, dtype=np.float32)
    searchers = [make_searcher(["A"], vector, spec) for spec in SPECS.values()]
    questions = [QuestionVector(vector[0], spec.fingerprint()) for spec in SPECS.values()]
    for i, searcher in enumerate(searchers):
        assert searcher.search(questions[i], 1) == [hit("A", 1.0)]
        with pytest.raises(SearchError, match="another model"):
            searcher.search(questions[1 - i], 1)


@pytest.mark.parametrize(
    "vector",
    [
        np.array([1, 0, 0], dtype=np.float32),  # Too short
        np.array([[1, 0, 0, 0]], dtype=np.float32),  # A table instead of one row
        np.array([1, 0, 0, 0], dtype=np.float64),  # Another number type
        np.array([3, 4, 0, 0], dtype=np.float32),  # Length 5
        np.zeros(4, dtype=np.float32),
        np.array([np.nan, 0, 0, 0], dtype=np.float32),
        np.array([np.inf, 0, 0, 0], dtype=np.float32),
    ],
)
def test_an_invalid_question_vector_is_refused(searcher, vector):
    with pytest.raises(SearchError):
        searcher.search(QuestionVector(vector, SPEC.fingerprint()), 1)


@pytest.mark.parametrize(
    ("keys", "vectors"), [(["A"], rows([1, 0, 0, 0], [0, 1, 0, 0])), (["A"], np.ones((1, 3)))]
)
def test_keys_and_vectors_must_fit_together(keys, vectors):
    with pytest.raises(SearchError):
        make_searcher(keys, vectors)


def test_every_key_needs_a_checksum():
    with pytest.raises(SearchError, match="2 chunk keys, but 1 checksums"):
        NumpyVectorSearcher(SPEC, ["A", "B"], ["a"], rows([1, 0, 0, 0], [0, 1, 0, 0]))


# --- Loading ---


@pytest.fixture
def engine(tmp_path) -> Engine:
    """Judgment 2 is added first, so its database row number is lower than judgment 1's."""
    engine = create_db_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    Base.metadata.create_all(engine)
    with Session(engine) as session, session.begin():
        for number, chunks in ((2, 1), (1, 11)):
            own = [make_chunk(p, chunk_set=SET, text=f"{number}-{p}") for p in range(1, chunks + 1)]
            other = make_chunk(1, chunk_set="another-set")
            session.add(make_judgment(number, chunks=[*own, other]))
            session.flush()
    return engine


@pytest.fixture
def store(tmp_path) -> EmbeddingFileStore:
    """Every chunk has the same vector, so every score is equal."""
    store = EmbeddingFileStore(tmp_path / "embeddings", SPEC)
    for number, chunks in ((2, 1), (1, 11)):
        positions = list(range(1, chunks + 1))
        texts = [f"{number}-{p}" for p in positions]
        store.save(cnr(number), positions, texts, rows(*[[1, 0, 0, 0]] * chunks))
    return store


def cnr(number: int) -> str:
    return f"TEST{number:012d}"


def test_ties_are_ordered_by_cnr_then_position_as_a_number(engine, store):
    searcher = load_searcher(engine, store)
    assert len(searcher) == 12
    # As text, 10 and 11 would come before 2. By database row, judgment 2 would come first.
    expected = [f"{cnr(1)}:{SET}:{p}" for p in range(1, 12)] + [f"{cnr(2)}:{SET}:1"]
    assert [hit.chunk_key for hit in searcher.search(QUESTION, 20)] == expected


def test_each_key_gets_its_own_vector_and_checksum(engine, store):
    vectors = rows(*[[1, 0, 0, 0]] * 11)
    vectors[6] = [0, 0, 1, 0]
    store.save(cnr(1), range(1, 12), [f"1-{p}" for p in range(1, 12)], vectors)
    best = load_searcher(engine, store).search(ask(0, 0, 1, 0), 1)
    assert best == [ChunkHit(f"{cnr(1)}:{SET}:7", 1.0, text_checksum("1-7"))]


def test_a_missing_file_stops_loading(engine, store):
    store.path(cnr(2)).unlink()
    with pytest.raises(SearchError, match=f"1 judgments .* First: {cnr(2)}"):
        load_searcher(engine, store)


def test_a_damaged_file_stops_loading(engine, store):
    store.path(cnr(2)).write_bytes(b"not a vector file")
    with pytest.raises(SearchError, match="cannot read"):
        load_searcher(engine, store)


@pytest.mark.parametrize(
    "change",
    [
        update(Chunk).where(Chunk.text == "1-3").values(text="changed"),
        delete(Chunk).where(Chunk.text == "1-3"),
    ],
)
def test_outdated_vectors_stop_loading(engine, store, change):
    with Session(engine) as session, session.begin():
        session.execute(change)
    with pytest.raises(SearchError, match="outdated"):
        load_searcher(engine, store)


def test_files_of_another_model_stop_loading(engine, store):
    other = EmbeddingFileStore(store.folder.parent, replace(SPEC, pooling=Pooling.CLS))
    with pytest.raises(SearchError, match="another model"):
        load_searcher(engine, other)


def test_a_file_that_is_not_in_the_database_is_never_searched(engine, store):
    store.save(cnr(9), [1], ["deleted judgment"], rows([1, 0, 0, 0]))
    hits = load_searcher(engine, store).search(QUESTION, 100)
    assert len(hits) == 12
    assert not any(hit.chunk_key.startswith(cnr(9)) for hit in hits)


def test_a_database_without_chunks_gives_an_empty_searcher(tmp_path, store):
    engine = create_db_engine(f"sqlite:///{(tmp_path / 'empty.db').as_posix()}")
    Base.metadata.create_all(engine)
    searcher = load_searcher(engine, store)
    assert len(searcher) == 0
    assert searcher.search(QUESTION, 5) == []

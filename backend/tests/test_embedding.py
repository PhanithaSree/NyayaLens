"""Embedding tests. They use a tiny made-up model; nothing uses the internet."""

import hashlib
import io
import json
import sys
from dataclasses import replace

import numpy as np
import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session
from test_db import make_chunk, make_judgment
from tokenizers import Tokenizer, models, normalizers, pre_tokenizers, processors

from app.chunking.tokens import MODELS, EmbeddingModel
from app.core.config import Settings
from app.db.models import Base, Chunk
from app.db.session import create_db_engine
from app.embedding import __main__ as command
from app.embedding.embedder import Embedder, EmbeddingError, make_batches, pool
from app.embedding.models import SPECS, EmbeddingSpec, ModelFileError, Pooling, get_weights
from app.embedding.pipeline import check, run
from app.embedding.store import EmbeddingFileStore, VectorFileError

SET = "test-v1"
WORDS = ["court", "appeal", "bail", "arrest", "contract"]


def make_spec(weights: bytes = b"weights", pooling=Pooling.MEAN, **changes) -> EmbeddingSpec:
    model = replace(EmbeddingModel(SET, "owner/name", "abc", "0" * 64, 20, 5), **changes)
    return EmbeddingSpec(model, hashlib.sha256(weights).hexdigest(), len(weights), pooling, 4)


def make_tokenizer() -> Tokenizer:
    """Cuts and pads at 5 tokens, as MiniLM's file does at 128."""
    vocab = {"[PAD]": 0, "[UNK]": 1, "[CLS]": 2, "[SEP]": 3}
    vocab |= {word: number for number, word in enumerate(WORDS, start=4)}
    tokenizer = Tokenizer(models.WordPiece(vocab, unk_token="[UNK]"))
    tokenizer.normalizer = normalizers.BertNormalizer()  # Cleans text, as both real ones do
    tokenizer.pre_tokenizer = pre_tokenizers.BertPreTokenizer()
    tokenizer.post_processor = processors.TemplateProcessing(
        single="[CLS] $A [SEP]", special_tokens=[("[CLS]", 2), ("[SEP]", 3)]
    )
    tokenizer.enable_truncation(5)
    tokenizer.enable_padding(length=5)
    return tokenizer


class FakeModel:
    """Each token's vector depends on the whole text, but never on padding."""

    def __init__(self) -> None:
        self.shapes: list[tuple[int, int]] = []

    def __call__(self, ids: np.ndarray, mask: np.ndarray) -> np.ndarray:
        self.shapes.append(ids.shape)
        table = np.random.default_rng(0).normal(size=(20, 4)).astype(np.float32)
        own = table[ids]
        text_sum = (own * mask[:, :, None]).sum(axis=1, keepdims=True)
        # Padding gets large numbers, so counting it by mistake changes the result
        return np.where(mask[:, :, None] == 1, own + text_sum, 1000.0).astype(np.float32)


@pytest.fixture
def fake() -> FakeModel:
    return FakeModel()


@pytest.fixture
def embedder(fake) -> Embedder:
    return Embedder(make_spec(), make_tokenizer(), fake)


# --- Models ---


def test_every_chunk_set_has_exactly_one_model():
    assert set(SPECS) == {model.chunk_set for model in MODELS}
    assert all(spec.model in MODELS for spec in SPECS.values())


def test_pooling_is_what_each_models_authors_published():
    assert SPECS["minilm-256-v1"].pooling is Pooling.MEAN
    assert SPECS["bge-small-512-v1"].pooling is Pooling.CLS


def test_anything_that_changes_the_vectors_changes_the_fingerprint():
    changed = [
        make_spec(b"other"),
        make_spec(pooling=Pooling.CLS),
        make_spec(revision="def"),
        make_spec(tokenizer_sha256="1" * 64),
        make_spec(chunk_set="test-v2"),
    ]
    assert len({spec.fingerprint() for spec in [make_spec(), *changed]}) == 6


def test_the_stored_vectors_still_belong_to_these_models():
    # Written out, so that a change that makes every stored vector file unusable is noticed
    assert {name: spec.fingerprint() for name, spec in SPECS.items()} == {
        "minilm-256-v1": "449bb594a829777e21ea2d1943e922f78f04872df4349dd0051ccf15cb2a3167",
        "bge-small-512-v1": "a7a28afca1eabb9c7f43f99161a509f39722232637413b56c58bbdcb0f338d5c",
    }


def test_only_bge_has_a_question_prefix():
    assert SPECS["minilm-256-v1"].question_prefix == ""
    assert SPECS["bge-small-512-v1"].question_prefix == (
        "Represent this sentence for searching relevant passages: "
    )


def test_weights_are_downloaded_once_and_checked_every_time(tmp_path):
    urls = []

    def open_url(url):
        urls.append(url)
        return io.BytesIO(b"weights")

    path = get_weights(make_spec(), tmp_path, open_url)
    assert get_weights(make_spec(), tmp_path, open_url) == path
    assert urls == ["https://huggingface.co/owner/name/resolve/abc/onnx/model.onnx"]

    path.write_bytes(b"changed")
    with pytest.raises(ModelFileError, match="not the expected file"):
        get_weights(make_spec(), tmp_path, open_url)


@pytest.mark.parametrize("content", [b"weightz", b"weights and more", b""])
def test_a_wrong_download_is_not_kept(tmp_path, content):
    with pytest.raises(ModelFileError):
        get_weights(make_spec(), tmp_path, lambda url: io.BytesIO(content))
    assert not [path for path in tmp_path.rglob("*") if path.is_file()]


# --- Embedder ---


def test_tokenizer_does_not_cut_or_pad(embedder):
    assert [len(ids) for ids in embedder.tokenize(["court " * 12, "court"])] == [14, 3]


def test_a_text_over_the_limit_is_an_error(embedder, fake):
    assert embedder.embed(["court " * 18]).shape == (1, 4)  # 20 tokens: exactly the limit
    fake.shapes.clear()
    with pytest.raises(EmbeddingError, match="21 tokens, but the model reads only 20"):
        embedder.embed(["court", "court " * 19])
    assert fake.shapes == []  # Nothing is embedded


@pytest.mark.parametrize("pooling", Pooling)
def test_batching_changes_neither_order_nor_vectors(fake, pooling):
    embedder = Embedder(make_spec(pooling=pooling), make_tokenizer(), fake)
    texts = ["appeal " * 9, "bail", "court arrest contract", "court", "contract " * 18]
    together = embedder.embed(texts)
    assert fake.shapes == [(5, 20)]
    alone = np.vstack([embedder.embed([one]) for one in texts])
    np.testing.assert_allclose(together, alone, atol=1e-6)
    np.testing.assert_allclose(np.linalg.norm(together, axis=1), 1, atol=1e-6)


def test_batches_hold_every_text_once_and_respect_the_limit():
    lengths = [int(n) for n in np.random.default_rng(1).integers(3, 513, 300)]
    batches = make_batches(lengths, 2048)
    assert sorted(index for batch in batches for index in batch) == list(range(300))
    assert max(len(batch) * max(lengths[i] for i in batch) for batch in batches) <= 2048
    assert len(make_batches([512] * 9, 2048)) == 3
    assert make_batches([]) == []


def test_pooling_by_hand():
    vectors = np.array([[[1, 0], [3, 4], [90, 90]]], dtype=np.float32)
    mask = np.array([[1, 1, 0]])
    assert pool(vectors, mask, Pooling.MEAN).tolist() == [[2, 2]]
    assert pool(vectors, mask, Pooling.CLS).tolist() == [[1, 0]]


@pytest.mark.parametrize("bad", [0.0, float("nan"), float("inf")])
def test_an_invalid_vector_from_the_model_is_an_error(bad):
    def broken(ids, mask):
        return np.full((*ids.shape, 4), bad, dtype=np.float32)

    with pytest.raises(EmbeddingError):
        Embedder(make_spec(), make_tokenizer(), broken).embed(["court"])


# --- Questions ---


@pytest.fixture
def prefixed(fake) -> Embedder:
    """A model that, like bge-small, expects a prefix before questions."""
    return Embedder(replace(make_spec(), question_prefix="arrest: "), make_tokenizer(), fake)


def test_a_question_becomes_one_vector_that_names_its_model(embedder):
    question = embedder.embed_question("bail appeal")
    assert question.vector.shape == (4,)
    assert question.vector.dtype == np.float32
    assert np.linalg.norm(question.vector) == pytest.approx(1, abs=1e-6)
    assert question.model_fingerprint == embedder.spec.fingerprint()


def test_without_a_prefix_a_question_is_embedded_like_a_chunk(embedder):
    np.testing.assert_array_equal(
        embedder.embed_question("bail").vector, embedder.embed(["bail"])[0]
    )


def test_the_prefix_is_used_for_questions_only(embedder, prefixed):
    question = prefixed.embed_question("bail").vector
    np.testing.assert_array_equal(question, embedder.embed(["arrest: bail"])[0])
    assert not np.allclose(question, embedder.embed(["bail"])[0])
    np.testing.assert_array_equal(prefixed.embed(["bail"]), embedder.embed(["bail"]))


def test_the_prefix_does_not_change_the_fingerprint(embedder, prefixed):
    assert prefixed.spec.fingerprint() == embedder.spec.fingerprint()


def test_questions_of_different_models_have_different_fingerprints(embedder, fake):
    other = Embedder(make_spec(pooling=Pooling.CLS), make_tokenizer(), fake)
    first, second = (one.embed_question("bail") for one in (embedder, other))
    assert first.vector.shape == second.vector.shape
    assert first.model_fingerprint != second.model_fingerprint


@pytest.mark.parametrize("question", ["", "   ", "\n\t", "\u200b", "\x00"])
def test_an_empty_question_is_an_error(prefixed, fake, question):
    with pytest.raises(EmbeddingError, match="question is empty"):
        prefixed.embed_question(question)
    assert fake.shapes == []  # The model is not called with only the prefix


def test_the_prefix_counts_towards_the_limit(prefixed, fake):
    # Special tokens 2, prefix 2 ("arrest" and ":"), question 16: exactly the limit of 20
    assert prefixed.embed_question("court " * 16).vector.shape == (4,)
    fake.shapes.clear()
    with pytest.raises(EmbeddingError, match="21 tokens, but the model reads only 20"):
        prefixed.embed_question("court " * 17)
    assert fake.shapes == []


@pytest.mark.parametrize(
    ("dimensions", "value"), [(3, 1.0), (4, 0.0), (4, float("nan")), (4, float("inf"))]
)
def test_an_invalid_question_vector_is_an_error(dimensions, value):
    def broken(ids, mask):
        return np.full((*ids.shape, dimensions), value, dtype=np.float32)

    with pytest.raises(EmbeddingError, match="The model returned"):
        Embedder(make_spec(), make_tokenizer(), broken).embed_question("bail")


# --- Store ---


def unit(n: int, dimensions: int = 4) -> np.ndarray:
    vectors = np.random.default_rng(n).normal(size=(n, dimensions)).astype(np.float32)
    return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


@pytest.fixture
def store(tmp_path) -> EmbeddingFileStore:
    return EmbeddingFileStore(tmp_path / "embeddings", make_spec())


def test_saved_vectors_come_back_unchanged(store):
    vectors = unit(2)
    store.save("A", [1, 2], ["one", "two"], vectors)
    stored = store.load("A")
    assert stored.positions == [1, 2]
    assert stored.text_sha256 == [hashlib.sha256(t).hexdigest() for t in (b"one", b"two")]
    assert np.array_equal(stored.vectors, vectors)
    assert [path.name for path in store.folder.iterdir()] == ["A.npz"]


def test_only_the_same_chunks_are_current(store):
    store.save("A", [1, 2], ["one", "two"], unit(2))
    assert store.is_current("A", [1, 2], ["one", "two"])
    assert not store.is_current("A", [1, 2], ["one", "two changed"])
    assert not store.is_current("A", [1], ["one"])
    assert not store.is_current("A", [1, 3], ["one", "two"])
    assert not store.is_current("B", [1, 2], ["one", "two"])


def test_a_file_of_another_model_is_refused(store):
    store.save("A", [1], ["one"], unit(1))
    other = EmbeddingFileStore(store.folder.parent, make_spec(pooling=Pooling.CLS))
    with pytest.raises(VectorFileError, match="another model"):
        other.load("A")
    assert not other.is_current("A", [1], ["one"])


@pytest.mark.parametrize("damage", [b"", b"not a zip file", None])
def test_a_damaged_file_is_not_current(store, damage):
    store.save("A", [1], ["one"], unit(1))
    path = store.path("A")
    path.write_bytes(path.read_bytes()[:-60] if damage is None else damage)
    assert not store.is_current("A", [1], ["one"])


@pytest.mark.parametrize(
    "positions, vectors",
    [
        ([1, 2], unit(1)),  # A vector is missing
        ([1, 1], unit(2)),  # The same chunk twice
        ([1], unit(1, 5)),  # Wrong size
        ([1], unit(1) * 2),  # Wrong length
        ([1], unit(1) * np.float32("nan")),
        ([1], unit(1).astype(np.float64)),
    ],
)
def test_wrong_vectors_are_not_saved(store, positions, vectors):
    with pytest.raises(VectorFileError):
        store.save("A", positions, ["text"] * len(positions), vectors)
    assert store.cnrs() == set()


# --- Pipeline ---


@pytest.fixture
def engine(tmp_path) -> Engine:
    engine = create_db_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    Base.metadata.create_all(engine)
    with Session(engine) as session, session.begin():
        for number in (1, 2, 3):
            texts = [WORDS[number], f"{WORDS[number]} court"]
            session.add(
                make_judgment(
                    number,
                    chunks=[
                        make_chunk(i, chunk_set=SET, text=t, token_count=len(t.split()) + 2)
                        for i, t in enumerate(texts, start=1)
                    ]
                    + [make_chunk(1, chunk_set="another-set")],
                )
            )
    return engine


def outcomes(results) -> list[str]:
    return [result.outcome for result in results]


def test_every_chunk_gets_its_own_vector(engine, embedder, store):
    assert outcomes(run(engine, embedder, store)) == ["embedded"] * 3
    coverage = check(engine, store)
    assert coverage.complete
    assert (coverage.judgments, coverage.chunks, coverage.current_vectors) == (3, 6, 6)
    stored = store.load("TEST000000000002")
    np.testing.assert_allclose(stored.vectors[1], embedder.embed(["bail court"])[0], atol=1e-6)


def test_second_run_skips_everything(engine, embedder, store, fake):
    list(run(engine, embedder, store))
    fake.shapes.clear()
    assert outcomes(run(engine, embedder, store)) == ["skipped"] * 3
    assert fake.shapes == []
    assert outcomes(run(engine, embedder, store, rebuild=True)) == ["embedded"] * 3


def test_a_stopped_run_continues(engine, embedder, store):
    results = run(engine, embedder, store)
    next(results)
    results.close()
    assert not check(engine, store).complete
    assert outcomes(run(engine, embedder, store)) == ["skipped", "embedded", "embedded"]
    assert check(engine, store).complete


def test_a_changed_chunk_is_found_and_only_that_judgment_is_embedded_again(engine, embedder, store):
    list(run(engine, embedder, store))
    store.write_manifest(3, 6)
    with Session(engine) as session, session.begin():
        session.get_one(Chunk, 1).text = "contract"
    assert check(engine, store).outdated == ["TEST000000000001"]
    assert outcomes(run(engine, embedder, store)) == ["embedded", "skipped", "skipped"]
    assert check(engine, store).complete
    assert not (store.folder / "manifest.json").exists()  # Written again by the command


def test_a_different_token_count_fails_that_judgment_only(engine, embedder, store):
    with Session(engine) as session, session.begin():
        session.get_one(Chunk, 1).token_count = 9
    results = list(run(engine, embedder, store))
    assert outcomes(results) == ["failed", "embedded", "embedded"]
    assert results[0].detail == "EmbeddingError: Chunk 1 has 3 tokens, but 9 are stored"
    assert check(engine, store).missing == ["TEST000000000001"]


def test_a_file_without_chunks_is_reported(engine, embedder, store):
    list(run(engine, embedder, store))
    store.save("OLD", [1], ["gone"], unit(1))
    coverage = check(engine, store)
    assert coverage.extra == ["OLD"]
    assert not coverage.complete


def test_store_and_embedder_must_be_the_same_model(engine, embedder, tmp_path):
    other = EmbeddingFileStore(tmp_path, make_spec(pooling=Pooling.CLS))
    with pytest.raises(ValueError, match="different models"):
        list(run(engine, embedder, other))


# --- Command ---


def test_database_is_opened_read_only(engine, tmp_path):
    folder = tmp_path / "with space & #"
    folder.mkdir()
    (folder / "copy.db").write_bytes((tmp_path / "test.db").read_bytes())
    opened = create_db_engine(command.read_only(f"sqlite:///{(folder / 'copy.db').as_posix()}"))
    with opened.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM judgments")) == 3
        with pytest.raises(OperationalError, match="readonly"):
            connection.execute(text("DELETE FROM chunks"))
    opened.dispose()


def test_command_embeds_checks_and_reports(engine, embedder, tmp_path, monkeypatch, capsys):
    settings = Settings(
        _env_file=None,
        data_dir=tmp_path,
        database_url=f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
    )
    monkeypatch.setattr(command, "get_settings", lambda: settings)
    monkeypatch.setattr(command, "SPECS", {SET: embedder.spec})
    monkeypatch.setattr(command, "load_embedder", lambda spec, folder: embedder)
    before = (tmp_path / "test.db").read_bytes()

    monkeypatch.setattr(sys, "argv", ["embedding", SET, "--check"])
    assert command.main() == 1  # Nothing is embedded yet
    monkeypatch.setattr(sys, "argv", ["embedding", SET])
    assert command.main() == 0
    monkeypatch.setattr(sys, "argv", ["embedding", SET, "--check"])
    assert command.main() == 0
    assert "6 of 6 chunks have a current vector" in capsys.readouterr().out

    manifest = json.loads((tmp_path / "embeddings" / SET / "manifest.json").read_text())
    assert (manifest["judgments"], manifest["vectors"]) == (3, 6)
    assert manifest["model"]["pooling"] == "mean"
    [report] = (tmp_path / "reports").glob("embedding-*.json")
    assert json.loads(report.read_text())["this_run"] == {"embedded": 3, "skipped": 0, "failed": 0}
    assert (tmp_path / "test.db").read_bytes() == before

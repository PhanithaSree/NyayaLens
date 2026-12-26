"""Chunking tests. All text is made up, and nothing uses the internet."""

import hashlib
import random
from dataclasses import replace

import pytest
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session
from test_db import make_judgment
from tokenizers import Tokenizer, models, pre_tokenizers, processors

from app.chunking import pipeline
from app.chunking.checks import ChunkCheckError, check_chunks
from app.chunking.chunker import (
    ChunkPart,
    NewChunk,
    SourceParagraph,
    chunk_key,
    chunk_paragraphs,
)
from app.chunking.pipeline import delete_chunks, run, summarize
from app.chunking.sentences import split_sentences
from app.chunking.tokens import MODELS, EmbeddingModel, TokenizerError, load_counter
from app.db.models import Base, Chunk, ChunkParagraph, IngestionStatus, Judgment, Paragraph
from app.db.session import create_db_engine


def count(text: str) -> int:
    """A simple stand-in: one token per word, plus the two special tokens."""
    return len(text.split()) + 2


def words(n: int, name: str = "w") -> str:
    return " ".join(f"{name}{i}" for i in range(n))


def sentences(n: int, length: int = 10) -> str:
    return " ".join(f"S{i} {words(length - 2)} end." for i in range(n))


def para(position: int, text: str, section: str = "judgment", number=None) -> SourceParagraph:
    return SourceParagraph(100 + position, position, number, section, text)


def chunk(paragraphs, max_tokens=100, overlap=20, count=count) -> list[NewChunk]:
    """Chunks, and always applies the independent check too."""
    chunks = chunk_paragraphs(paragraphs, max_tokens, overlap, count)
    check_chunks(paragraphs, chunks, max_tokens, count)
    return chunks


def ranges(chunks: list[NewChunk]) -> list[list[tuple[int, int, int]]]:
    return [[(p.paragraph.position, p.start, p.end) for p in c.parts] for c in chunks]


# --- Tokens ---


@pytest.fixture
def tokenizer_file() -> bytes:
    """A tiny tokenizer that cuts text at 5 tokens, as MiniLM's file does at 128."""
    vocab = {"[UNK]": 0, "[CLS]": 1, "[SEP]": 2, "a": 3}
    tokenizer = Tokenizer(models.WordPiece(vocab, unk_token="[UNK]"))
    tokenizer.pre_tokenizer = pre_tokenizers.BertPreTokenizer()
    tokenizer.post_processor = processors.TemplateProcessing(
        single="[CLS] $A [SEP]", special_tokens=[("[CLS]", 1), ("[SEP]", 2)]
    )
    tokenizer.enable_truncation(5)
    tokenizer.enable_padding(length=5)
    return tokenizer.to_str().encode()


def make_model(content: bytes = b"", name: str = "test-v1", **changes) -> EmbeddingModel:
    sha = hashlib.sha256(content).hexdigest()
    return replace(EmbeddingModel(name, "owner/name", "abc", sha, 100, 20), **changes)


def test_counter_ignores_the_files_own_cutting_and_padding(tokenizer_file, tmp_path):
    counter = load_counter(make_model(tokenizer_file), tmp_path, lambda url: tokenizer_file)
    assert counter("a " * 50) == 52  # Not 5
    assert counter("") == 2  # Not padded to 5


def test_tokenizer_is_downloaded_once(tokenizer_file, tmp_path):
    urls = []

    def fetch(url: str) -> bytes:
        urls.append(url)
        return tokenizer_file

    for _ in range(2):
        load_counter(make_model(tokenizer_file), tmp_path, fetch)
    assert urls == ["https://huggingface.co/owner/name/resolve/abc/tokenizer.json"]


def test_changed_tokenizer_is_rejected_and_not_kept(tokenizer_file, tmp_path):
    with pytest.raises(TokenizerError, match="not the expected file"):
        load_counter(make_model(tokenizer_file), tmp_path, lambda url: b"other")
    assert not list(tmp_path.rglob("*.json"))


def test_missing_internet_gives_a_clear_error(tmp_path):
    def fetch(url: str) -> bytes:
        raise TimeoutError("no connection")

    with pytest.raises(TokenizerError, match="no connection"):
        load_counter(make_model(), tmp_path, fetch)


def test_real_models_use_their_own_limits():
    limits = {m.chunk_set: (m.max_tokens, m.overlap_tokens) for m in MODELS}
    assert limits == {"minilm-256-v1": (256, 50), "bge-small-512-v1": (512, 64)}


# --- Sentences ---


def split(text: str) -> list[str]:
    spans = [span for block in split_sentences(text) for span in block]
    assert "".join(text[a:b] for a, b in spans) == text  # Nothing lost
    return [text[a:b].strip() for a, b in spans]


@pytest.mark.parametrize(
    "text",
    [
        "The case of State v. Ram applies here.",
        "See Nos. 5 and 6 of the list.",
        "Union of India & Ors. (2019) 5 SCC 1 applies.",
        "Justice A. K. Rao wrote this.",
        "See Art. 14 and Rs. 500 paid by Mr. Das.",
        "12. The appeal fails.",
        "5.1. The appeal fails.",
        "Paragraph 12.1 applies.",
        "See notification no. 5 of 2020.",
    ],
)
def test_these_are_one_sentence(text):
    assert split(text) == [text]


def test_sentence_ends():
    assert split("It fails. Costs follow! Why? (a) First; (b) second.") == [
        "It fails.", "Costs follow!", "Why?", "(a) First;", "(b) second.",
    ]  # fmt: skip
    assert split("He said “no.” The court agreed.") == ["He said “no.”", "The court agreed."]


def test_blank_lines_always_separate():
    assert split("the court held\n\nquoted words") == ["the court held", "quoted words"]


# --- Joining and separating ---


def test_paragraph_that_fits_is_one_whole_chunk():
    paragraphs = [para(1, words(70)), para(2, words(70))]
    assert ranges(chunk(paragraphs)) == [
        [(1, 0, len(paragraphs[0].text))], [(2, 0, len(paragraphs[1].text))],
    ]  # fmt: skip


def test_limit_is_exact():
    assert [c.token_count for c in chunk([para(1, words(98))])] == [100]
    assert len(chunk([para(1, words(99))])) == 2


def test_short_rows_join_the_next_with_exact_offsets():
    paragraphs = [para(1, "FACTS"), para(2, "1. Leave granted."), para(3, words(70))]
    result = chunk(paragraphs)
    assert ranges(result) == [[(1, 0, 5), (2, 0, 17), (3, 0, len(paragraphs[2].text))]]
    assert result[0].text == f"FACTS\n\n1. Leave granted.\n\n{words(70)}"


def test_heading_joins_the_text_below_it_not_the_paragraph_above():
    result = chunk(
        [
            para(1, "42. No costs.", number="42"),
            para(2, "43. Pending applications are closed.", number="43"),
            para(3, "THE LAW"),
            para(4, "44. The law is clear.", number="44"),
        ]
    )
    assert [[p.paragraph.position for p in c.parts] for c in result] == [[1, 2], [3, 4]]


def test_short_rows_join_when_the_judgment_has_no_numbers():
    assert len(chunk([para(1, "Leave granted."), para(2, "Heard both sides.")])) == 1


def test_short_row_stays_alone_if_the_next_does_not_fit():
    joined = chunk([para(1, "FACTS"), para(2, words(97))])
    assert [c.token_count for c in joined] == [100]
    apart = chunk([para(1, "FACTS"), para(2, words(98))])
    assert [c.token_count for c in apart] == [3, 100]


def test_short_row_before_a_long_paragraph_and_at_the_end():
    result = chunk([para(1, "FACTS"), para(2, sentences(20)), para(3, "Appeal allowed.")])
    assert result[0].text == "FACTS"
    assert result[-1].text == "Appeal allowed."
    assert all(len(c.parts) == 1 for c in result)


@pytest.mark.parametrize("section", ["headnote", "other"])
def test_only_the_courts_words_are_chunked(section):
    result = chunk([para(1, "Editor.", section), para(2, "Court."), para(3, "Editor.", section)])
    assert [c.text for c in result] == ["Court."]


def test_separate_opinions_are_never_joined():
    result = chunk([para(1, "I agree."), para(2, "A. RAO, J.", "other"), para(3, "I dissent.")])
    assert [c.text for c in result] == ["I agree.", "I dissent."]


def test_input_order_does_not_matter():
    paragraphs = [para(i, words(20 + i, f"p{i}x")) for i in range(1, 8)]
    assert chunk(paragraphs[::-1]) == chunk(paragraphs)


def test_judgment_without_court_text_gives_no_chunks():
    assert chunk([para(1, "Editor.", "headnote")]) == []


# --- Splitting ---


def test_long_paragraph_is_cut_at_sentence_ends_with_overlap():
    result = chunk([para(1, sentences(30))])
    assert len(result) > 3
    assert all(c.text.startswith("S") and c.text.endswith("end.") for c in result)
    for before, after in zip(result, result[1:], strict=False):
        assert after.parts[0].start < before.parts[0].end < after.parts[0].end
        shared = before.parts[0].paragraph.text[after.parts[0].start : before.parts[0].end]
        assert len(shared.split()) == 20  # Two whole sentences: exactly the allowance


def test_overlap_counts_towards_the_limit():
    assert max(c.token_count for c in chunk([para(1, sentences(50, 7))], 30, 14)) <= 30


def test_no_overlap_if_the_last_sentence_is_too_long():
    result = chunk([para(1, sentences(8, 40))])
    for before, after in zip(result, result[1:], strict=False):
        assert after.parts[0].start >= before.parts[0].end


def test_blank_line_in_the_second_half_is_preferred():
    text = sentences(7) + "\n\n" + sentences(10)
    assert chunk([para(1, text)])[0].text == sentences(7)
    early = sentences(2) + "\n\n" + sentences(15)
    assert len(chunk([para(1, early)])[0].text) > len(sentences(2))  # Would be too short


def test_sentence_over_the_limit_is_cut_between_words():
    result = chunk([para(1, words(250))])
    assert [c.token_count for c in result] == [100, 100, 56]
    assert " ".join(c.text for c in result) == words(250)


def test_huge_word_is_cut_inside():
    def count_characters(text: str) -> int:
        return len(text) + 2

    result = chunk([para(1, "x" * 250)], count=count_characters)
    assert [c.token_count for c in result] == [100, 100, 56]


def test_random_text_never_breaks_a_rule():
    """chunk() runs the independent check, so this covers limits, mapping and lost text."""
    rng = random.Random(1)
    for _ in range(300):
        paragraphs = []
        for position in range(1, rng.randint(2, 9)):
            parts = [
                rng.choice(["Word", "v.", "No.", "end.", "(a)", "x;", "\n\n", "“Q.”", "12."])
                for _ in range(rng.choice([1, 5, 60, 400]))
            ]
            section = rng.choice(["judgment"] * 4 + ["other", "headnote"])
            paragraphs.append(para(position, "Start " + " ".join(parts) + " stop", section))
        limit = rng.choice([8, 30, 100])
        chunk(paragraphs, limit, rng.choice([0, limit // 5, limit]))


# --- The independent check ---

SOURCE = [para(1, "One two."), para(2, "Three four."), para(3, "Editor.", "other"), para(4, "Six.")]


def make_chunk(*parts: tuple[SourceParagraph, int, int], text=None, tokens=None) -> NewChunk:
    made = tuple(ChunkPart(*part) for part in parts)
    text = "\n\n".join(p.text for p in made) if text is None else text
    return NewChunk(made, text, tokens or count(text))


ONE, TWO, FOUR = ((p, 0, len(p.text)) for p in (SOURCE[0], SOURCE[1], SOURCE[3]))


@pytest.mark.parametrize(
    ("chunks", "message"),
    [
        ([make_chunk(ONE), make_chunk(TWO)], "in no chunk"),
        ([make_chunk((SOURCE[0], 0, 7)), make_chunk(TWO), make_chunk(FOUR)], "1 characters"),
        ([make_chunk(ONE, text="One  two.")], "does not match"),
        ([make_chunk(ONE, tokens=9)], "not 9"),
        ([make_chunk((SOURCE[2], 0, 7))], "not this judgment's own"),
        ([make_chunk((para(9, "Another case."), 0, 7))], "not this judgment's own"),
        ([make_chunk(TWO, FOUR)], "not next to each other"),
        ([make_chunk(TWO, ONE)], "not next to each other"),
        ([make_chunk((SOURCE[0], 4, 8), TWO)], "not whole"),
        ([make_chunk((SOURCE[0], 0, 99))], "outside its paragraph"),
        ([make_chunk()], "does not match"),
    ],
)
def test_check_finds_each_mistake(chunks, message):
    with pytest.raises(ChunkCheckError, match=message):
        check_chunks(SOURCE, chunks, 100, count)


def test_check_finds_a_chunk_over_the_limit():
    with pytest.raises(ChunkCheckError, match="the limit is 3"):
        check_chunks(SOURCE, [make_chunk(ONE)], 3, count)


# --- Saving ---

SMALL, LARGE = (
    make_model(name="small-v1", max_tokens=50, overlap_tokens=10),
    make_model(name="l-v1"),
)
COUNTERS = {SMALL: count, LARGE: count}


@pytest.fixture
def engine(tmp_path) -> Engine:
    engine = create_db_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    Base.metadata.create_all(engine)
    with Session(engine) as session, session.begin():
        for n in range(1, 4):
            judgment = make_judgment(cnr=f"ESCR01000000{n:04}", dataset_path=f"2020_{n}")
            judgment.ingestion_status = IngestionStatus(stage="parsed")
            rows = [
                ("headnote", None, "Editor's summary."),
                ("judgment", "5", "5. Leave granted."),
                ("judgment", None, sentences(30)),
                ("other", None, "A. RAO, J."),
                ("judgment", "5", "5. I dissent."),  # The same number again
            ]
            judgment.paragraphs = [
                Paragraph(
                    position=i, section_type=section, paragraph_number=number,
                    page_start=1, page_end=2, text=text,
                )
                for i, (section, number, text) in enumerate(rows, start=1)
            ]  # fmt: skip
            session.add(judgment)
    return engine


def outcomes(results) -> list[str]:
    return [result.outcome for result in results]


def stages(engine: Engine) -> list[str]:
    with Session(engine) as session:
        return list(
            session.scalars(select(IngestionStatus.stage).order_by(IngestionStatus.judgment_id))
        )


def total(engine: Engine, table) -> int:
    with Session(engine) as session:
        return session.scalar(select(func.count()).select_from(table))


def test_saved_chunks_lead_back_to_exact_text_and_details(engine):
    assert outcomes(run(engine, COUNTERS)) == ["chunked"] * 3
    assert stages(engine) == ["chunked"] * 3
    with Session(engine) as session:
        chunks = session.scalars(select(Chunk)).all()
        assert {c.chunk_set for c in chunks} == {"small-v1", "l-v1"}
        for stored in chunks:
            links = sorted(stored.paragraph_links, key=lambda link: link.paragraph.position)
            parts = [link.paragraph.text[link.char_start : link.char_end] for link in links]
            assert stored.text == "\n\n".join(parts)
            for link in links:
                assert link.paragraph.judgment_id == stored.judgment_id
                assert link.paragraph.section_type == "judgment"
                assert (link.paragraph.page_start, link.paragraph.page_end) == (1, 2)


def test_repeated_paragraph_numbers_keep_separate_links(engine):
    list(run(engine, {LARGE: count}))
    with Session(engine) as session:
        judgment = session.scalars(select(Judgment)).first()
        linked = {
            link.paragraph.position
            for c in judgment.chunks
            for link in c.paragraph_links
            if link.paragraph.paragraph_number == "5"
        }
        assert linked == {2, 5}


def test_second_run_skips_everything(engine):
    list(run(engine, COUNTERS))
    before = summarize(engine)
    assert outcomes(run(engine, COUNTERS)) == ["skipped"] * 3
    assert summarize(engine) == before


def test_rebuild_gives_the_same_fingerprint(engine):
    list(run(engine, COUNTERS))
    before = summarize(engine)
    assert outcomes(run(engine, COUNTERS, rebuild=True)) == ["chunked"] * 3
    assert summarize(engine) == before
    # A changed character must change it, or the comparison would prove nothing.
    with Session(engine) as session, session.begin():
        session.scalars(select(Chunk)).first().text += "x"
    assert summarize(engine) != before


def test_stopped_run_continues(engine):
    results = iter(run(engine, COUNTERS))
    next(results)
    results.close()
    assert stages(engine) == ["chunked", "parsed", "parsed"]
    assert outcomes(run(engine, COUNTERS)) == ["skipped", "chunked", "chunked"]


def test_new_chunk_set_is_added_without_touching_the_first(engine):
    list(run(engine, {SMALL: count}))
    before = summarize(engine)["small-v1"]
    assert outcomes(run(engine, COUNTERS)) == ["chunked"] * 3
    after = summarize(engine)
    assert after["small-v1"] == before and "l-v1" in after


def test_one_failure_saves_nothing_and_does_not_stop_the_rest(engine, monkeypatch):
    real, calls = pipeline.check_chunks, []

    def fail_on_the_second_set(*args):
        calls.append(args)
        if len(calls) == 2:  # The first set of this judgment has already been added
            raise ChunkCheckError("made-up problem")
        real(*args)

    monkeypatch.setattr(pipeline, "check_chunks", fail_on_the_second_set)
    results = list(run(engine, COUNTERS))
    assert outcomes(results) == ["failed", "chunked", "chunked"]
    assert "made-up problem" in results[0].detail
    with Session(engine) as session:
        first = session.scalars(select(Judgment).order_by(Judgment.id)).first()
        assert first.chunks == []
        assert first.ingestion_status.failed_stage == "chunked"
    assert outcomes(run(engine, COUNTERS)) == ["chunked", "skipped", "skipped"]
    assert stages(engine) == ["chunked"] * 3


@pytest.mark.parametrize("stage", ["selected", "downloaded", "indexed"])
def test_other_stages_are_left_alone(engine, stage):
    with Session(engine) as session, session.begin():
        session.scalars(select(IngestionStatus)).first().stage = stage
    result = next(iter(run(engine, COUNTERS, rebuild=True)))
    assert result.outcome == "skipped" and result.detail
    assert stages(engine)[0] == stage


def test_delete_removes_chunks_and_keeps_paragraphs(engine):
    list(run(engine, COUNTERS))
    paragraphs = total(engine, Paragraph)
    assert delete_chunks(engine) > 0
    assert (total(engine, Chunk), total(engine, ChunkParagraph)) == (0, 0)
    assert total(engine, Paragraph) == paragraphs
    assert stages(engine) == ["parsed"] * 3


def test_delete_is_refused_once_indexed(engine):
    list(run(engine, COUNTERS))
    chunks = total(engine, Chunk)
    with Session(engine) as session, session.begin():
        session.scalars(select(IngestionStatus)).first().stage = "indexed"
    with pytest.raises(ValueError, match="index"):
        delete_chunks(engine)
    assert total(engine, Chunk) == chunks


def test_chunk_key():
    assert chunk_key("ESCR010000010001", "small-v1", 3) == "ESCR010000010001:small-v1:3"

"""Tracing tests: from a search result back to the original paragraphs."""

from datetime import date

import pytest
from sqlalchemy import Engine, delete, update
from sqlalchemy.orm import Session
from test_db import make_chunk, make_judgment, make_paragraph

from app.chunking.chunker import chunk_key
from app.db.models import Base, Chunk, ChunkParagraph, Judgment, Paragraph, SectionType
from app.db.session import create_db_engine
from app.embedding.store import text_checksum
from app.retrieval.search import ChunkHit
from app.retrieval.sources import JudgmentSource, TraceError, trace_hits

SET = "test-v1"
CNR = "TEST000000000001"
OTHER_CNR = "TEST000000000002"
LONG = "First part. Second part. Third part."
# Position: (paragraph number, text). 2 and 4 share a number; 3 has none.
PARAGRAPHS = {1: ("1", LONG), 2: ("2", "Short one."), 3: (None, "No number."), 4: ("2", "Again.")}
# Position: (paragraph position, start, end). Chunks 1 and 2 overlap by "Second part."
CHUNKS = {
    1: [(1, 0, 24)],
    2: [(1, 12, 36)],
    3: [(2, 0, 10), (3, 0, 10), (4, 0, 6)],
}
TEXTS = {
    1: "First part. Second part.",
    2: "Second part. Third part.",
    3: "Short one.\n\nNo number.\n\nAgain.",
}


@pytest.fixture
def engine(tmp_path) -> Engine:
    engine = create_db_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    Base.metadata.create_all(engine)
    with Session(engine) as session, session.begin():
        session.add(
            make_judgment(2, pdf_sha256="b" * 64, paragraphs=[make_paragraph(1, text="Other.")])
        )
        session.flush()
        paragraphs = {
            # Row numbers run backwards, so sorting by them would give the wrong order
            position: make_paragraph(
                position,
                id=100 - position,
                paragraph_number=number,
                text=text,
                page_start=position,
                page_end=9,
            )
            for position, (number, text) in PARAGRAPHS.items()
        }
        judgment = make_judgment(1, pdf_sha256="a" * 64, paragraphs=list(paragraphs.values()))
        session.add(judgment)
        session.flush()
        for position, links in CHUNKS.items():
            chunk = make_chunk(position, chunk_set=SET, text=TEXTS[position])
            chunk.paragraph_links = [
                ChunkParagraph(paragraph_id=paragraphs[p].id, char_start=start, char_end=end)
                for p, start, end in links
            ]
            judgment.chunks.append(chunk)
    return engine


def make_hit(position: int, text: str | None = None, score: float = 0.5) -> ChunkHit:
    checksum = text_checksum(TEXTS[position] if text is None else text)
    return ChunkHit(chunk_key(CNR, SET, position), score, checksum)


def change(engine: Engine, statement) -> None:
    with Session(engine) as session, session.begin():
        assert session.execute(statement).rowcount == 1


def paragraph_ids(engine: Engine) -> dict[tuple[str, int], int]:
    with Session(engine) as session:
        rows = session.query(Judgment.cnr, Paragraph.position, Paragraph.id).join(
            Paragraph.judgment
        )
        return {(cnr, position): id for cnr, position, id in rows}


# --- Correct results ---


def test_a_chunk_of_several_paragraphs_gives_each_one_in_order(engine):
    hit = make_hit(3)
    [source] = trace_hits(engine, [hit])
    assert source.hit is hit
    assert [
        (p.position, p.detected_number, p.page_start, p.page_end, p.covered_text)
        for p in source.paragraphs
    ] == [
        (2, "2", 2, 9, "Short one."),
        (3, None, 3, 9, "No number."),
        (4, "2", 4, 9, "Again."),  # The same number as position 2, but another paragraph
    ]


def test_a_split_paragraph_gives_the_whole_text_and_the_exact_part(engine):
    first, second = trace_hits(engine, [make_hit(1), make_hit(2)])
    [a], [b] = first.paragraphs, second.paragraphs
    assert a.paragraph_id == b.paragraph_id
    assert a.text == b.text == LONG
    assert (a.char_start, a.char_end, b.char_start, b.char_end) == (0, 24, 12, 36)
    assert (a.covered_text, b.covered_text) == (TEXTS[1], TEXTS[2])


def test_paragraph_ids_are_the_paragraphs_own_rows(engine):
    ids = paragraph_ids(engine)
    [source] = trace_hits(engine, [make_hit(3)])
    assert [p.paragraph_id for p in source.paragraphs] == [ids[CNR, n] for n in (2, 3, 4)]
    assert [p.paragraph_id for p in source.paragraphs] == [98, 97, 96]


def test_the_judgment_and_its_pdf_are_named(engine):
    [source] = trace_hits(engine, [make_hit(1)])
    assert source.judgment == JudgmentSource(
        cnr=CNR,
        dataset_path="2023_1",
        title="A versus B",
        neutral_citation=None,
        scr_citation="[2023] 1 S.C.R. 1",
        decision_date=date(2023, 7, 14),
        source_url="https://example.org/a.pdf",
        pdf_sha256="a" * 64,
        license="CC-BY-4.0",
    )


def test_order_and_repeats_are_kept(engine):
    hits = [make_hit(3, score=0.9), make_hit(1, score=0.8), make_hit(3, score=0.9)]
    assert [source.hit for source in trace_hits(engine, hits)] == hits


def test_no_hits_give_no_sources(engine):
    assert trace_hits(engine, []) == []


# --- Refused results ---


@pytest.mark.parametrize(
    "key",
    [
        "",
        CNR,
        f"{CNR}:{SET}",
        f"{CNR}:{SET}:",
        f"{CNR}:{SET}:0",
        f"{CNR}:{SET}:01",
        f"{CNR}:{SET}:-1",
        f"{CNR}:{SET}:1 ",
        f"{CNR}:{SET}:1\n",
        f"{CNR}:{SET}:1:1",
        f"{CNR}:{SET}:\u0661",  # A digit of another script
        f"{CNR}:{SET}:{'9' * 30}",  # Too large for the database
        f"SHORT:{SET}:1",
        f"{CNR}::1",
    ],
)
def test_a_malformed_key_is_refused(engine, key):
    with pytest.raises(TraceError, match="Not a chunk key"):
        trace_hits(engine, [ChunkHit(key, 0.5, "")])


@pytest.mark.parametrize(
    "key", [f"{CNR}:{SET}:4", f"{CNR}:other-v1:1", f"{OTHER_CNR}:{SET}:1", f"{'X' * 16}:{SET}:1"]
)
def test_an_unknown_chunk_is_refused(engine, key):
    with pytest.raises(TraceError, match="not in the database"):
        trace_hits(engine, [ChunkHit(key, 0.5, "")])


def test_a_text_changed_after_loading_is_refused(engine):
    with pytest.raises(TraceError, match="has changed"):
        trace_hits(engine, [make_hit(1, text="The text that was searched.")])


def test_a_judgment_without_a_pdf_checksum_is_refused(engine):
    change(engine, update(Judgment).where(Judgment.cnr == CNR).values(pdf_sha256=None))
    with pytest.raises(TraceError, match="no PDF link or checksum"):
        trace_hits(engine, [make_hit(1)])


def test_a_judgment_without_a_pdf_link_is_refused(engine):
    change(engine, update(Judgment).where(Judgment.cnr == CNR).values(source_url=" "))
    with pytest.raises(TraceError, match="no PDF link or checksum"):
        trace_hits(engine, [make_hit(1)])


def test_a_chunk_without_paragraphs_is_refused(engine):
    chunk = Chunk.__table__
    link = ChunkParagraph.__table__
    first = chunk.select().with_only_columns(chunk.c.id).where(chunk.c.position == 1)
    change(engine, delete(link).where(link.c.chunk_id == first.scalar_subquery()))
    with pytest.raises(TraceError, match="its 0 linked paragraphs"):
        trace_hits(engine, [make_hit(1)])


def link_of(engine: Engine, paragraph_position: int):
    """Selects the link of a paragraph that only chunk 3 uses."""
    return update(ChunkParagraph).where(
        ChunkParagraph.paragraph_id == paragraph_ids(engine)[CNR, paragraph_position]
    )


def test_a_paragraph_of_another_judgment_is_refused(engine):
    other = paragraph_ids(engine)[OTHER_CNR, 1]
    # Its text also starts with six fitting characters, so only the owner is wrong
    change(engine, update(Paragraph).where(Paragraph.id == other).values(text="Again."))
    change(engine, link_of(engine, 4).values(paragraph_id=other))
    with pytest.raises(TraceError, match="another judgment"):
        trace_hits(engine, [make_hit(3)])


@pytest.mark.parametrize("section", [SectionType.HEADNOTE, SectionType.OTHER])
def test_text_that_is_not_the_courts_own_is_refused(engine, section):
    change(
        engine,
        update(Paragraph)
        .where(Paragraph.id == paragraph_ids(engine)[CNR, 3])
        .values(section_type=section),
    )
    with pytest.raises(TraceError, match="not the court's own"):
        trace_hits(engine, [make_hit(3)])


def test_a_range_outside_the_paragraph_is_refused(engine):
    # Python would shorten this range and give the right text, hiding the damaged link
    change(engine, link_of(engine, 4).values(char_end=7))
    with pytest.raises(TraceError, match="outside its paragraph"):
        trace_hits(engine, [make_hit(3)])


def test_a_range_that_gives_another_text_is_refused(engine):
    change(engine, link_of(engine, 4).values(char_end=5))
    with pytest.raises(TraceError, match="does not match its 3 linked paragraphs"):
        trace_hits(engine, [make_hit(3)])


def test_one_untraceable_hit_stops_the_whole_call(engine):
    with pytest.raises(TraceError):
        trace_hits(engine, [make_hit(1), ChunkHit(f"{CNR}:{SET}:99", 0.4, "")])

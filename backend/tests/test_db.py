"""Database tests. They use a real SQLite file built by the migrations, not mocks."""

from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, delete, func, inspect, select, text
from sqlalchemy.exc import IntegrityError, StatementError
from sqlalchemy.orm import Session

from app.db.models import (
    Base,
    Chunk,
    ChunkParagraph,
    IngestionStatus,
    Judgment,
    Paragraph,
    SectionType,
    Stage,
    TextCheck,
)
from app.db.session import create_db_engine, schema_problem

BACKEND_DIR = Path(__file__).resolve().parents[1]
TABLES = {"judgments", "ingestion_status", "paragraphs", "chunks", "chunk_paragraphs"}


@pytest.fixture
def url(tmp_path: Path) -> str:
    return f"sqlite:///{(tmp_path / 'new folder' / 'test.db').as_posix()}"


@pytest.fixture
def alembic_config(url: str) -> Config:
    config = Config(BACKEND_DIR / "alembic.ini")
    config.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    return config


@pytest.fixture
def engine(url: str, alembic_config: Config) -> Iterator[Engine]:
    command.upgrade(alembic_config, "head")
    engine = create_db_engine(url)
    yield engine
    engine.dispose()


@pytest.fixture
def session(engine: Engine) -> Iterator[Session]:
    with Session(engine) as session:
        yield session


def make_judgment(number: int = 1, **changes: object) -> Judgment:
    values = {
        "cnr": f"TEST{number:012d}",
        "dataset_path": f"2023_{number}",
        "title": "A versus B",
        "scr_citation": "[2023] 1 S.C.R. 1",
        "decision_date": date(2023, 7, 14),
        "source_url": "https://example.org/a.pdf",
        "license": "CC-BY-4.0",
    }
    return Judgment(**(values | changes))


def make_paragraph(position: int = 1, **changes: object) -> Paragraph:
    values = {
        "position": position,
        "page_start": 1,
        "page_end": 1,
        "section_type": SectionType.JUDGMENT,
        "text": "The appeal is allowed.",
    }
    return Paragraph(**(values | changes))


def make_chunk(position: int = 1, **changes: object) -> Chunk:
    values = {"chunk_set": "minilm-v1", "position": position, "text": "The", "token_count": 3}
    return Chunk(**(values | changes))


def make_status(**changes: object) -> IngestionStatus:
    return IngestionStatus(**({"stage": Stage.SELECTED} | changes))


def count(session: Session, model: type[Base]) -> int:
    return session.scalar(select(func.count()).select_from(model))


# Migrations


def test_upgrade_then_downgrade(engine: Engine, alembic_config: Config) -> None:
    assert set(inspect(engine).get_table_names()) == TABLES | {"alembic_version"}
    command.downgrade(alembic_config, "base")
    assert set(inspect(engine).get_table_names()) == {"alembic_version"}
    command.upgrade(alembic_config, "head")
    assert TABLES <= set(inspect(engine).get_table_names())


def test_migration_matches_models(engine: Engine, alembic_config: Config, tmp_path: Path) -> None:
    command.check(alembic_config)  # Raises an error if tables, columns or keys differ

    # Alembic does not compare CHECK rules, so compare those here.
    from_models = create_db_engine(f"sqlite:///{(tmp_path / 'models.db').as_posix()}")
    Base.metadata.create_all(from_models)
    for table in TABLES:
        expected, actual = (
            {(rule["name"], rule["sqltext"]) for rule in inspect(e).get_check_constraints(table)}
            for e in (from_models, engine)
        )
        assert expected and actual == expected
    from_models.dispose()


def test_text_check_migration_keeps_existing_rows(url: str, alembic_config: Config) -> None:
    command.upgrade(alembic_config, "0001")
    engine = create_db_engine(url)
    assert "ingestion_status has no unreadable_pages, warnings" in schema_problem(engine)
    insert = """
        INSERT INTO judgments VALUES
            (1, 'TEST000000000001', '2023_1', 'A versus B', NULL, '[2023] 1 S.C.R. 1',
             '2023-07-14', NULL, NULL, 'https://example.org', 'CC-BY-4.0', NULL, '2023-07-14');
        INSERT INTO ingestion_status VALUES (1, 'chunked', NULL, NULL, 3, '2023-07-14 00:00:00');
        INSERT INTO paragraphs VALUES (7, 1, 1, '4', 2, 3, 'judgment', 'Allowed.');
        INSERT INTO chunks VALUES (9, 1, 'a', 1, 'Allowed.', 3);
        INSERT INTO chunk_paragraphs VALUES (9, 7, 0, 8);"""

    def rows() -> list[list[tuple]]:
        with engine.connect() as connection:
            tables = sorted(TABLES)
            return [
                [tuple(r) for r in connection.execute(text(f"SELECT * FROM {t}"))] for t in tables
            ]

    with engine.begin() as connection:
        for statement in insert.split(";")[:-1]:
            connection.execute(text(statement))
    before = rows()

    command.upgrade(alembic_config, "head")
    assert schema_problem(engine) is None
    with Session(engine) as session:
        status = session.get(IngestionStatus, 1)
        assert (status.stage, status.attempts) == ("chunked", 3)
        assert status.text_check == TextCheck.NOT_CHECKED

    command.downgrade(alembic_config, "0001")
    assert rows() == before
    engine.dispose()


def test_empty_database_is_reported(tmp_path: Path) -> None:
    engine = create_db_engine(f"sqlite:///{(tmp_path / 'empty.db').as_posix()}")
    assert "alembic upgrade head" in schema_problem(engine)
    engine.dispose()


@pytest.mark.parametrize(
    ("pages", "stored", "expected"),
    [
        (None, None, "not checked"),
        ([], "[]", "no gaps found"),
        ([8, 17], "[8, 17]", "incomplete"),
    ],
)
def test_not_checked_differs_from_nothing_found(session, pages, stored, expected) -> None:
    session.add(make_judgment(ingestion_status=make_status(unreadable_pages=pages)))
    session.commit()
    session.expire_all()
    assert session.scalar(text("SELECT unreadable_pages FROM ingestion_status")) == stored
    assert session.scalars(select(IngestionStatus)).one().text_check == expected


# Relationships


def test_search_result_leads_back_to_exact_paragraph_text(session: Session) -> None:
    """One chunk covers two paragraphs, and one paragraph is split across two chunks."""
    short = make_paragraph(1, paragraph_number="12", text="Bail is the rule.")
    long = make_paragraph(2, paragraph_number="13", text="Jail is the exception. Liberty matters.")
    first, second = make_chunk(1), make_chunk(2)
    first.paragraph_links = [
        ChunkParagraph(paragraph=short, char_start=0, char_end=17),
        ChunkParagraph(paragraph=long, char_start=0, char_end=22),
    ]
    second.paragraph_links = [ChunkParagraph(paragraph=long, char_start=23, char_end=39)]
    session.add(
        make_judgment(
            paragraphs=[short, long], chunks=[first, second], ingestion_status=make_status()
        )
    )
    session.commit()
    session.expire_all()

    def cited(chunk: Chunk) -> list[tuple[str | None, str]]:
        links = sorted(chunk.paragraph_links, key=lambda link: link.paragraph.position)
        return [
            (link.paragraph.paragraph_number, link.paragraph.text[link.char_start : link.char_end])
            for link in links
        ]

    assert cited(first) == [("12", "Bail is the rule."), ("13", "Jail is the exception.")]
    assert cited(second) == [("13", "Liberty matters.")]
    assert second.judgment.ingestion_status.stage == Stage.SELECTED


def test_legitimate_repeats_are_allowed(session: Session) -> None:
    # Two judgments sharing a neutral citation; two opinions that both start at paragraph 1;
    # a paragraph with no number; chunks for two embedding models.
    session.add_all(
        [
            make_judgment(
                1,
                neutral_citation="2023 INSC 606",
                paragraphs=[
                    make_paragraph(1, paragraph_number="1"),
                    make_paragraph(2, paragraph_number="1"),
                    make_paragraph(3, paragraph_number=None),
                ],
                chunks=[make_chunk(1), make_chunk(1, chunk_set="bge-small-v1")],
            ),
            make_judgment(2, neutral_citation="2023 INSC 606"),
        ]
    )
    session.commit()


# Rules


@pytest.mark.parametrize(
    "judgment",
    [
        pytest.param(lambda: make_judgment(2, cnr="TEST000000000001"), id="repeated CNR"),
        pytest.param(lambda: make_judgment(2, dataset_path="2023_1"), id="repeated dataset path"),
        pytest.param(lambda: make_judgment(2, cnr="SHORT"), id="CNR of wrong length"),
        pytest.param(lambda: make_judgment(2, title=""), id="empty title"),
        pytest.param(lambda: make_judgment(2, title=None), id="missing title"),
        pytest.param(lambda: make_judgment(2, pdf_sha256="abc"), id="wrong checksum length"),
    ],
)
def test_invalid_judgment_is_rejected(session: Session, judgment) -> None:
    session.add(make_judgment(1))
    session.commit()
    session.add(judgment())
    with pytest.raises(IntegrityError):
        session.commit()


@pytest.mark.parametrize(
    "child",
    [
        pytest.param(lambda: make_paragraph(1), id="repeated paragraph position"),
        pytest.param(lambda: make_paragraph(0), id="paragraph position 0"),
        pytest.param(lambda: make_paragraph(2, paragraph_number=""), id="empty paragraph number"),
        pytest.param(lambda: make_paragraph(2, page_start=0), id="page 0"),
        pytest.param(lambda: make_paragraph(2, page_start=5, page_end=4), id="pages reversed"),
        pytest.param(lambda: make_paragraph(2, section_type="summary"), id="unknown section"),
        pytest.param(lambda: make_paragraph(2, text=""), id="empty paragraph"),
        pytest.param(lambda: make_chunk(1), id="repeated chunk position"),
        pytest.param(lambda: make_chunk(0), id="chunk position 0"),
        pytest.param(lambda: make_chunk(2, chunk_set=""), id="unnamed chunk set"),
        pytest.param(lambda: make_chunk(2, text=""), id="empty chunk"),
        pytest.param(lambda: make_chunk(2, token_count=0), id="chunk without tokens"),
        pytest.param(lambda: make_status(stage="done"), id="unknown stage"),
        pytest.param(lambda: make_status(stage="failed"), id="failure without a step"),
        pytest.param(
            lambda: make_status(stage="parsed", failed_stage="parsed"), id="step without failure"
        ),
        pytest.param(
            lambda: make_status(stage="failed", failed_stage="selected"), id="impossible failure"
        ),
        pytest.param(lambda: make_status(attempts=-1), id="negative attempts"),
    ],
)
def test_invalid_child_is_rejected(session: Session, child) -> None:
    judgment = make_judgment(paragraphs=[make_paragraph(1)], chunks=[make_chunk(1)])
    session.add(judgment)
    session.commit()
    row = child()
    row.judgment_id = judgment.id
    session.add(row)
    with pytest.raises(IntegrityError):
        session.commit()


@pytest.mark.parametrize(("start", "end"), [(-1, 3), (3, 3), (5, 2)])
def test_invalid_text_range_is_rejected(session: Session, start: int, end: int) -> None:
    judgment = make_judgment(paragraphs=[make_paragraph()], chunks=[make_chunk()])
    session.add(judgment)
    session.commit()
    session.add(
        ChunkParagraph(
            chunk=judgment.chunks[0],
            paragraph=judgment.paragraphs[0],
            char_start=start,
            char_end=end,
        )
    )
    with pytest.raises(IntegrityError):
        session.commit()


@pytest.mark.parametrize("make", [make_paragraph, make_chunk, make_status])
def test_orphans_are_rejected(session: Session, make) -> None:
    row = make()
    row.judgment_id = 999
    session.add(row)
    with pytest.raises(IntegrityError, match="FOREIGN KEY"):
        session.commit()


def test_foreign_keys_are_on_for_every_connection(engine: Engine) -> None:
    with engine.connect() as first, engine.connect() as second:
        for connection in (first, second):
            assert connection.scalar(text("PRAGMA foreign_keys")) == 1


# Deleting


@pytest.fixture
def linked(session: Session) -> Judgment:
    paragraph, chunk = make_paragraph(), make_chunk()
    chunk.paragraph_links = [ChunkParagraph(paragraph=paragraph, char_start=0, char_end=3)]
    judgment = make_judgment(paragraphs=[paragraph], chunks=[chunk], ingestion_status=make_status())
    session.add(judgment)
    session.commit()
    return judgment


@pytest.mark.parametrize("loaded", [True, False])
def test_deleting_a_judgment_removes_everything_under_it(
    session: Session, linked: Judgment, loaded: bool
) -> None:
    if loaded:
        assert linked.paragraphs and linked.chunks and linked.ingestion_status
    session.delete(linked)
    session.commit()
    for model in (Judgment, IngestionStatus, Paragraph, Chunk, ChunkParagraph):
        assert count(session, model) == 0


def test_chunks_can_be_rebuilt_without_losing_paragraphs(
    session: Session, linked: Judgment
) -> None:
    session.execute(delete(Chunk).where(Chunk.chunk_set == "minilm-v1"))
    session.commit()
    assert count(session, ChunkParagraph) == 0
    assert count(session, Paragraph) == 1


def test_paragraph_in_use_cannot_be_deleted(session: Session, linked: Judgment) -> None:
    with pytest.raises(IntegrityError, match="FOREIGN KEY"):
        session.execute(delete(Paragraph))


# Times


def test_times_are_stored_and_returned_in_utc(session: Session) -> None:
    india = timezone(timedelta(hours=5, minutes=30))
    judgment = make_judgment(created_at=datetime(2026, 1, 1, 5, 30, tzinfo=india))
    session.add(judgment)
    session.commit()
    session.expire_all()
    assert judgment.created_at == datetime(2026, 1, 1, tzinfo=UTC)
    assert judgment.created_at.tzinfo == UTC


def test_time_without_a_time_zone_is_rejected(session: Session) -> None:
    session.add(make_judgment(created_at=datetime(2026, 1, 1)))
    with pytest.raises(StatementError, match="time zone"):
        session.commit()

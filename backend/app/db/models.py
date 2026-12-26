"""Database tables.

judgments ──┬── ingestion_status   (one each)
            ├── paragraphs         (what we cite)
            └── chunks             (what we search)
                  └── chunk_paragraphs links each chunk to the paragraphs it covers

The database enforces the rules below, so a bug elsewhere cannot store invalid data.
Changing a table here also needs an Alembic migration.
"""

from datetime import UTC, date, datetime
from enum import StrEnum

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    Dialect,
    ForeignKey,
    MetaData,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class SectionType(StrEnum):
    JUDGMENT = "judgment"  # The court's own words: the only text that may be cited
    HEADNOTE = "headnote"  # Editorial summary: never evidence
    OTHER = "other"


class Stage(StrEnum):
    """The last step that finished, or FAILED."""

    SELECTED = "selected"
    DOWNLOADED = "downloaded"
    PARSED = "parsed"
    CHUNKED = "chunked"
    INDEXED = "indexed"
    FAILED = "failed"


class TextCheck(StrEnum):
    """Whether pages were checked for content that cannot be read, such as a picture of a table."""

    NOT_CHECKED = "not checked"
    INCOMPLETE = "incomplete"
    NO_GAPS_FOUND = "no gaps found"


# Steps that do work, and so can fail.
WORK_STAGES = (Stage.DOWNLOADED, Stage.PARSED, Stage.CHUNKED, Stage.INDEXED)


def _one_of(column: str, values: type[StrEnum] | tuple[StrEnum, ...]) -> str:
    """Builds a SQL rule such as: stage IN ('selected', 'parsed')."""
    allowed = ", ".join(f"'{value}'" for value in values)
    return f"{column} IN ({allowed})"


class UtcDateTime(TypeDecorator[datetime]):
    """Keeps times in UTC. SQLite drops the time zone, so it is restored on reading."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("Times must include a time zone")
        return value.astimezone(UTC)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def utc_now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    # Fixed names let later migrations find and change a constraint.
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


# passive_deletes="all" below means: leave deletions to the database's foreign-key rules.


class Judgment(Base):
    """One case. Every case detail shown to a user comes from here, never from the LLM."""

    __tablename__ = "judgments"
    __table_args__ = (
        CheckConstraint("length(cnr) = 16", name="cnr_length"),
        CheckConstraint("length(title) > 0", name="title_not_empty"),
        CheckConstraint("pdf_sha256 IS NULL OR length(pdf_sha256) = 64", name="pdf_sha256_length"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    cnr: Mapped[str] = mapped_column(String(16), unique=True)
    dataset_path: Mapped[str] = mapped_column(String(100), unique=True)
    title: Mapped[str] = mapped_column(String(1000))
    # Not unique: 96 neutral citations in the dataset are shared by several documents.
    neutral_citation: Mapped[str | None] = mapped_column(String(50), index=True)
    scr_citation: Mapped[str] = mapped_column(String(100))
    decision_date: Mapped[date]
    outcome: Mapped[str | None] = mapped_column(String(200))
    # "Listed", because the source sometimes leaves out judges.
    judges_listed: Mapped[str | None] = mapped_column(String(500))
    source_url: Mapped[str] = mapped_column(String(500))
    license: Mapped[str] = mapped_column(String(100))
    # Empty until the PDF is downloaded.
    pdf_sha256: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)

    ingestion_status: Mapped["IngestionStatus | None"] = relationship(
        back_populates="judgment", passive_deletes="all"
    )
    paragraphs: Mapped[list["Paragraph"]] = relationship(
        back_populates="judgment", order_by="Paragraph.position", passive_deletes="all"
    )
    chunks: Mapped[list["Chunk"]] = relationship(back_populates="judgment", passive_deletes="all")


class IngestionStatus(Base):
    """How far one judgment has got. It shares the judgment's ID, so there is at most one."""

    __tablename__ = "ingestion_status"
    __table_args__ = (
        CheckConstraint(_one_of("stage", Stage), name="stage_valid"),
        CheckConstraint(_one_of("failed_stage", WORK_STAGES), name="failed_stage_valid"),
        # "failed" must say which step failed; any other stage must not.
        CheckConstraint(
            "(stage = 'failed' AND failed_stage IS NOT NULL)"
            " OR (stage <> 'failed' AND failed_stage IS NULL)",
            name="failure_has_stage",
        ),
        CheckConstraint("attempts >= 0", name="attempts_not_negative"),
    )

    judgment_id: Mapped[int] = mapped_column(
        ForeignKey("judgments.id", ondelete="CASCADE"), primary_key=True
    )
    stage: Mapped[str] = mapped_column(String(20), default=Stage.SELECTED, index=True)
    failed_stage: Mapped[str | None] = mapped_column(String(20))
    error_message: Mapped[str | None] = mapped_column(Text)
    attempts: Mapped[int] = mapped_column(default=0)
    # Empty (NULL): not checked. []: checked, nothing found. [8, 17]: content is missing there.
    unreadable_pages: Mapped[list[int] | None] = mapped_column(JSON(none_as_null=True))
    # Things a person should check, such as "paragraph number 7 not found". NULL: not checked.
    warnings: Mapped[list[str] | None] = mapped_column(JSON(none_as_null=True))
    updated_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now, onupdate=utc_now)

    judgment: Mapped[Judgment] = relationship(back_populates="ingestion_status")

    @property
    def text_check(self) -> TextCheck:
        if self.unreadable_pages is None:
            return TextCheck.NOT_CHECKED
        return TextCheck.INCOMPLETE if self.unreadable_pages else TextCheck.NO_GAPS_FOUND


class Paragraph(Base):
    """One paragraph of original text. This is what an answer cites."""

    __tablename__ = "paragraphs"
    __table_args__ = (
        UniqueConstraint("judgment_id", "position"),
        CheckConstraint("position >= 1", name="position_positive"),
        CheckConstraint(
            "paragraph_number IS NULL OR length(paragraph_number) > 0",
            name="paragraph_number_not_empty",
        ),
        CheckConstraint("page_start >= 1 AND page_end >= page_start", name="pages_in_order"),
        CheckConstraint(_one_of("section_type", SectionType), name="section_type_valid"),
        CheckConstraint("length(text) > 0", name="text_not_empty"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    judgment_id: Mapped[int] = mapped_column(ForeignKey("judgments.id", ondelete="CASCADE"))
    # Our own order: 1, 2, 3... Always present and unique within a judgment.
    position: Mapped[int]
    # The court's number, as text because of forms like "12.1". Empty if not detected.
    # Not unique: separate opinions in one judgment can each start again at 1.
    paragraph_number: Mapped[str | None] = mapped_column(String(20))
    # Pages of the PDF file, counted from 1. Printed page numbers can differ.
    page_start: Mapped[int]
    page_end: Mapped[int]
    section_type: Mapped[str] = mapped_column(String(20))
    text: Mapped[str] = mapped_column(Text)

    judgment: Mapped[Judgment] = relationship(back_populates="paragraphs")
    chunk_links: Mapped[list["ChunkParagraph"]] = relationship(
        back_populates="paragraph", passive_deletes="all"
    )


class Chunk(Base):
    """A piece of text sized for an embedding model. Can be deleted and rebuilt."""

    __tablename__ = "chunks"
    __table_args__ = (
        UniqueConstraint("judgment_id", "chunk_set", "position"),
        CheckConstraint("length(chunk_set) > 0", name="chunk_set_not_empty"),
        CheckConstraint("position >= 1", name="position_positive"),
        CheckConstraint("length(text) > 0", name="text_not_empty"),
        CheckConstraint("token_count >= 1", name="token_count_positive"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    judgment_id: Mapped[int] = mapped_column(ForeignKey("judgments.id", ondelete="CASCADE"))
    # Embedding model and chunking version, so sets for two models can exist side by side.
    chunk_set: Mapped[str] = mapped_column(String(100), index=True)
    position: Mapped[int]
    text: Mapped[str] = mapped_column(Text)
    token_count: Mapped[int]

    judgment: Mapped[Judgment] = relationship(back_populates="chunks")
    paragraph_links: Mapped[list["ChunkParagraph"]] = relationship(
        back_populates="chunk", passive_deletes="all"
    )


class ChunkParagraph(Base):
    """Links a chunk to a paragraph it covers, and to the exact part of that paragraph."""

    __tablename__ = "chunk_paragraphs"
    __table_args__ = (
        CheckConstraint("char_start >= 0 AND char_end > char_start", name="range_valid"),
    )

    chunk_id: Mapped[int] = mapped_column(
        ForeignKey("chunks.id", ondelete="CASCADE"), primary_key=True
    )
    # No CASCADE: a paragraph cannot be deleted while a chunk still points to it.
    paragraph_id: Mapped[int] = mapped_column(
        ForeignKey("paragraphs.id"), primary_key=True, index=True
    )
    # Works like a Python slice: paragraph.text[char_start:char_end]
    char_start: Mapped[int]
    char_end: Mapped[int]

    chunk: Mapped[Chunk] = relationship(back_populates="paragraph_links")
    paragraph: Mapped[Paragraph] = relationship(back_populates="chunk_links")

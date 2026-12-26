"""create judgment tables

Revision ID: 0001
Revises:
Create Date: 2026-12-26 13:52:41.558945
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "judgments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("cnr", sa.String(length=16), nullable=False),
        sa.Column("dataset_path", sa.String(length=100), nullable=False),
        sa.Column("title", sa.String(length=1000), nullable=False),
        sa.Column("neutral_citation", sa.String(length=50), nullable=True),
        sa.Column("scr_citation", sa.String(length=100), nullable=False),
        sa.Column("decision_date", sa.Date(), nullable=False),
        sa.Column("outcome", sa.String(length=200), nullable=True),
        sa.Column("judges_listed", sa.String(length=500), nullable=True),
        sa.Column("source_url", sa.String(length=500), nullable=False),
        sa.Column("license", sa.String(length=100), nullable=False),
        sa.Column("pdf_sha256", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("length(cnr) = 16", name=op.f("ck_judgments_cnr_length")),
        sa.CheckConstraint("length(title) > 0", name=op.f("ck_judgments_title_not_empty")),
        sa.CheckConstraint(
            "pdf_sha256 IS NULL OR length(pdf_sha256) = 64",
            name=op.f("ck_judgments_pdf_sha256_length"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_judgments")),
        sa.UniqueConstraint("cnr", name=op.f("uq_judgments_cnr")),
        sa.UniqueConstraint("dataset_path", name=op.f("uq_judgments_dataset_path")),
    )
    op.create_index("ix_judgments_neutral_citation", "judgments", ["neutral_citation"])

    op.create_table(
        "chunks",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("judgment_id", sa.Integer(), nullable=False),
        sa.Column("chunk_set", sa.String(length=100), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("token_count", sa.Integer(), nullable=False),
        sa.CheckConstraint("length(chunk_set) > 0", name=op.f("ck_chunks_chunk_set_not_empty")),
        sa.CheckConstraint("length(text) > 0", name=op.f("ck_chunks_text_not_empty")),
        sa.CheckConstraint("position >= 1", name=op.f("ck_chunks_position_positive")),
        sa.CheckConstraint("token_count >= 1", name=op.f("ck_chunks_token_count_positive")),
        sa.ForeignKeyConstraint(
            ["judgment_id"],
            ["judgments.id"],
            name=op.f("fk_chunks_judgment_id_judgments"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_chunks")),
        sa.UniqueConstraint(
            "judgment_id",
            "chunk_set",
            "position",
            name=op.f("uq_chunks_judgment_id_chunk_set_position"),
        ),
    )
    op.create_index("ix_chunks_chunk_set", "chunks", ["chunk_set"])

    op.create_table(
        "ingestion_status",
        sa.Column("judgment_id", sa.Integer(), nullable=False),
        sa.Column("stage", sa.String(length=20), nullable=False),
        sa.Column("failed_stage", sa.String(length=20), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "(stage = 'failed' AND failed_stage IS NOT NULL)"
            " OR (stage <> 'failed' AND failed_stage IS NULL)",
            name=op.f("ck_ingestion_status_failure_has_stage"),
        ),
        sa.CheckConstraint(
            "failed_stage IN ('downloaded', 'parsed', 'chunked', 'indexed')",
            name=op.f("ck_ingestion_status_failed_stage_valid"),
        ),
        sa.CheckConstraint(
            "stage IN ('selected', 'downloaded', 'parsed', 'chunked', 'indexed', 'failed')",
            name=op.f("ck_ingestion_status_stage_valid"),
        ),
        sa.CheckConstraint("attempts >= 0", name=op.f("ck_ingestion_status_attempts_not_negative")),
        sa.ForeignKeyConstraint(
            ["judgment_id"],
            ["judgments.id"],
            name=op.f("fk_ingestion_status_judgment_id_judgments"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("judgment_id", name=op.f("pk_ingestion_status")),
    )
    op.create_index("ix_ingestion_status_stage", "ingestion_status", ["stage"])

    op.create_table(
        "paragraphs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("judgment_id", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("paragraph_number", sa.String(length=20), nullable=True),
        sa.Column("page_start", sa.Integer(), nullable=False),
        sa.Column("page_end", sa.Integer(), nullable=False),
        sa.Column("section_type", sa.String(length=20), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "section_type IN ('judgment', 'headnote', 'other')",
            name=op.f("ck_paragraphs_section_type_valid"),
        ),
        sa.CheckConstraint("length(text) > 0", name=op.f("ck_paragraphs_text_not_empty")),
        sa.CheckConstraint(
            "page_start >= 1 AND page_end >= page_start", name=op.f("ck_paragraphs_pages_in_order")
        ),
        sa.CheckConstraint(
            "paragraph_number IS NULL OR length(paragraph_number) > 0",
            name=op.f("ck_paragraphs_paragraph_number_not_empty"),
        ),
        sa.CheckConstraint("position >= 1", name=op.f("ck_paragraphs_position_positive")),
        sa.ForeignKeyConstraint(
            ["judgment_id"],
            ["judgments.id"],
            name=op.f("fk_paragraphs_judgment_id_judgments"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_paragraphs")),
        sa.UniqueConstraint(
            "judgment_id", "position", name=op.f("uq_paragraphs_judgment_id_position")
        ),
    )
    op.create_table(
        "chunk_paragraphs",
        sa.Column("chunk_id", sa.Integer(), nullable=False),
        sa.Column("paragraph_id", sa.Integer(), nullable=False),
        sa.Column("char_start", sa.Integer(), nullable=False),
        sa.Column("char_end", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "char_start >= 0 AND char_end > char_start",
            name=op.f("ck_chunk_paragraphs_range_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["chunk_id"],
            ["chunks.id"],
            name=op.f("fk_chunk_paragraphs_chunk_id_chunks"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["paragraph_id"],
            ["paragraphs.id"],
            name=op.f("fk_chunk_paragraphs_paragraph_id_paragraphs"),
        ),
        sa.PrimaryKeyConstraint("chunk_id", "paragraph_id", name=op.f("pk_chunk_paragraphs")),
    )
    op.create_index("ix_chunk_paragraphs_paragraph_id", "chunk_paragraphs", ["paragraph_id"])


def downgrade() -> None:
    op.drop_index("ix_chunk_paragraphs_paragraph_id", "chunk_paragraphs")

    op.drop_table("chunk_paragraphs")
    op.drop_table("paragraphs")
    op.drop_index("ix_ingestion_status_stage", "ingestion_status")

    op.drop_table("ingestion_status")
    op.drop_index("ix_chunks_chunk_set", "chunks")

    op.drop_table("chunks")
    op.drop_index("ix_judgments_neutral_citation", "judgments")

    op.drop_table("judgments")

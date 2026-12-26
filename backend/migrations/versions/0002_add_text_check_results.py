"""add text check results to ingestion_status

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-26 20:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Existing rows stay empty, which means "not checked".
    op.add_column("ingestion_status", sa.Column("unreadable_pages", sa.JSON(), nullable=True))
    op.add_column("ingestion_status", sa.Column("warnings", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("ingestion_status", "warnings")
    op.drop_column("ingestion_status", "unreadable_pages")

"""Runs Alembic migrations. Use the `alembic` command from backend/."""

from pathlib import Path
from typing import Any, Literal

from alembic import context
from sqlalchemy import create_engine

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.models import Base, UtcDateTime

config = context.config


def render_item(type_: str, item: Any, autogen_context: Any) -> str | Literal[False]:
    """Writes our UTC type as a plain DateTime, so old migrations never depend on app code."""
    if type_ == "type" and isinstance(item, UtcDateTime):
        return "sa.DateTime(timezone=True)"
    return False


def run_migrations() -> None:
    # Tests set their own address; otherwise use the application settings.
    url = config.get_main_option("sqlalchemy.url") or get_settings().database_url

    # This engine deliberately does not switch on foreign keys. To change a table, SQLite
    # must copy it and drop the original. With foreign keys on, that drop would also
    # delete the rows that depend on it. They are checked after the migration instead.
    engine = create_engine(url)
    is_sqlite = engine.dialect.name == "sqlite"
    if is_sqlite and engine.url.database:
        Path(engine.url.database).parent.mkdir(parents=True, exist_ok=True)

    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=Base.metadata,
            render_as_batch=is_sqlite,
            render_item=render_item,
        )
        with context.begin_transaction():
            context.run_migrations()
            if is_sqlite:
                broken = connection.exec_driver_sql("PRAGMA foreign_key_check").fetchall()
                if broken:
                    raise RuntimeError(f"Migration left {len(broken)} broken foreign keys")
    engine.dispose()


if context.is_offline_mode():
    raise RuntimeError("Offline mode (--sql) is not supported")

# Set only when run from the command line, so tests keep their own logging.
if config.cmd_opts is not None:
    configure_logging(get_settings().log_level)

run_migrations()

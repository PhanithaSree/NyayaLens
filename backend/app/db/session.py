"""Creates the database connection used by the application."""

from sqlalchemy import Engine, create_engine, event, inspect

from app.db.models import Base


def create_db_engine(database_url: str) -> Engine:
    engine = create_engine(database_url)
    if engine.dialect.name == "sqlite":
        # SQLite ignores foreign keys unless every new connection switches them on.
        @event.listens_for(engine, "connect")
        def enable_foreign_keys(dbapi_connection, connection_record) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys = ON")
            cursor.close()

    return engine


def schema_problem(engine: Engine) -> str | None:
    """A message for the user when migrations have not been run, otherwise None."""
    inspector = inspect(engine)
    for table in Base.metadata.sorted_tables:
        stored = (
            {column["name"] for column in inspector.get_columns(table.name)}
            if inspector.has_table(table.name)
            else set()
        )
        if missing := {column.name for column in table.columns} - stored:
            return (
                f"The database is out of date: {table.name} has no {', '.join(sorted(missing))}. "
                "Run: python -m alembic upgrade head"
            )
    return None

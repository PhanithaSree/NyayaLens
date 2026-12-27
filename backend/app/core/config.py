"""Application settings, read from environment variables or backend/.env."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    """Validated at startup, so a wrong value stops the app immediately."""

    model_config = SettingsConfigDict(
        env_prefix="NYAYALENS_",
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        hide_input_in_errors=True,  # A wrong line in .env must never print the key
    )

    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    api_docs_enabled: bool = True
    # Downloaded PDFs, metadata and reports. Never committed to Git.
    data_dir: Path = PROJECT_DIR / "data"
    # SQLite in Phase 1. A custom address should use an absolute path.
    database_url: str = f"sqlite:///{(PROJECT_DIR / 'data' / 'nyayalens.db').as_posix()}"
    # Only for answers. Printing it shows asterisks.
    groq_api_key: SecretStr | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()

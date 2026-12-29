"""Application settings, read from environment variables or backend/.env."""

import re
from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import PositiveInt, SecretStr, model_validator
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

    # Off: only this computer can ask. On: everyone can, within the limits below.
    public_demo: bool = False
    # The only website that may use the API, without a "/" at the end
    page_origin: str | None = None
    questions_per_visitor: PositiveInt = 3  # Each day
    questions_per_day: PositiveInt = 15  # For everyone together

    @model_validator(mode="after")
    def _public_demo_needs_its_page(self) -> Self:
        address = r"https://[a-z0-9.-]+|http://localhost:\d+"  # The second one is only for tests
        if self.public_demo and not re.fullmatch(address, self.page_origin or ""):
            raise ValueError("NYAYALENS_PUBLIC_DEMO needs NYAYALENS_PAGE_ORIGIN=https://<page>")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()

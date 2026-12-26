"""Application settings, read from environment variables or backend/.env."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Validated at startup, so a wrong value stops the app immediately."""

    model_config = SettingsConfigDict(
        env_prefix="NYAYALENS_",
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
    )

    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    api_docs_enabled: bool = True


@lru_cache
def get_settings() -> Settings:
    return Settings()

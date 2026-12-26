import pytest
from fastapi import FastAPI

from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def app() -> FastAPI:
    # _env_file=None keeps a developer's own .env from changing test results.
    return create_app(Settings(_env_file=None))

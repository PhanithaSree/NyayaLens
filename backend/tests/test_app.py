import json
import logging

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings
from app.core.logging import JsonFormatter
from app.main import create_app


def test_health(app: FastAPI) -> None:
    response = TestClient(app).get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": "0.1.0", "answers_ready": False}


def test_invalid_setting_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NYAYALENS_LOG_LEVEL", "LOUD")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_unknown_name_in_env_file_is_rejected(tmp_path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("NYAYALENS_LOG_LEVL=DEBUG\n", encoding="utf-8")
    with pytest.raises(ValidationError):
        Settings(_env_file=env_file)


def test_docs_can_be_disabled() -> None:
    client = TestClient(create_app(Settings(_env_file=None, api_docs_enabled=False)))
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404


def test_unexpected_error_hides_details(app: FastAPI) -> None:
    @app.get("/boom")
    async def boom() -> None:
        raise RuntimeError("secret detail")

    response = TestClient(app, raise_server_exceptions=False).get("/boom")
    assert response.status_code == 500
    assert response.json()["detail"] == "Something went wrong."
    assert "secret detail" not in response.text


def test_log_line_is_json_without_unlisted_fields() -> None:
    record = logging.makeLogRecord({"msg": "hello\nworld", "path": "/x", "question": "private"})
    line = JsonFormatter().format(record)
    assert "\n" not in line
    entry = json.loads(line)
    assert entry["message"] == "hello\nworld"
    assert entry["path"] == "/x"
    assert "question" not in entry

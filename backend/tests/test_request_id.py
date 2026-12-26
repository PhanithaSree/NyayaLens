"""Specification for app/core/request_id.py."""

import json
import logging
import re
from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.logging import JsonFormatter, request_id_var

HEX_ID = re.compile(r"[0-9a-f]{32}")


class LogCollector(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.setFormatter(JsonFormatter())
        self.entries: list[dict] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.entries.append(json.loads(self.format(record)))

    def with_message(self, message: str) -> list[dict]:
        return [entry for entry in self.entries if entry["message"] == message]


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    @app.get("/work")
    async def work() -> dict[str, str]:
        logging.getLogger("test").info("inside request")
        return {"ok": "yes"}

    @app.get("/boom")
    async def boom() -> None:
        raise RuntimeError("secret detail")

    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def logs(client: TestClient) -> Iterator[LogCollector]:
    collector = LogCollector()
    logging.getLogger().addHandler(collector)
    yield collector
    logging.getLogger().removeHandler(collector)


def test_each_response_has_its_own_id(client: TestClient) -> None:
    first = client.get("/work").headers.get("X-Request-ID", "")
    second = client.get("/work").headers.get("X-Request-ID", "")
    assert HEX_ID.fullmatch(first)
    assert HEX_ID.fullmatch(second)
    assert first != second


def test_client_id_is_ignored(client: TestClient) -> None:
    response = client.get("/work", headers={"X-Request-ID": "from-client"})
    assert HEX_ID.fullmatch(response.headers.get("X-Request-ID", ""))


def test_logs_inside_the_request_carry_the_id(client: TestClient, logs: LogCollector) -> None:
    request_id = client.get("/work").headers.get("X-Request-ID")
    assert request_id
    assert [e["request_id"] for e in logs.with_message("inside request")] == [request_id]


def test_one_summary_line_without_query_string(client: TestClient, logs: LogCollector) -> None:
    response = client.get("/work", params={"q": "private question"})
    entries = logs.with_message("request completed")
    assert len(entries) == 1
    entry = entries[0]
    assert entry["request_id"] == response.headers["X-Request-ID"]
    assert (entry["method"], entry["path"], entry["status"]) == ("GET", "/work", 200)
    assert entry["duration_ms"] >= 0
    assert "private" not in json.dumps(logs.entries)


def test_errors_keep_the_id_and_are_logged(client: TestClient, logs: LogCollector) -> None:
    response = client.get("/boom")
    request_id = response.headers.get("X-Request-ID", "")
    assert response.status_code == 500
    assert HEX_ID.fullmatch(request_id)
    assert response.json()["request_id"] == request_id
    entries = logs.with_message("request completed")
    assert [(e["status"], e["request_id"]) for e in entries] == [(500, request_id)]
    assert [e["request_id"] for e in logs.with_message("unexpected error")] == [request_id]


@pytest.mark.parametrize("fails", [False, True])
def test_id_is_cleared_afterwards(fails: bool) -> None:
    """Calls the middleware directly, because each test request has its own context."""
    import asyncio

    from fastapi import Request, Response

    from app.core.request_id import request_id_middleware

    seen: list[str | None] = []

    async def call_next(request: Request) -> Response:
        seen.append(request_id_var.get())
        if fails:
            raise RuntimeError("failure")
        return Response()

    async def run() -> str | None:
        scope = {
            "type": "http",
            "method": "GET",
            "path": "/x",
            "query_string": b"",
            "headers": [],
            "server": ("test", 80),
            "scheme": "http",
        }
        if fails:
            with pytest.raises(RuntimeError):
                await request_id_middleware(Request(scope), call_next)
        else:
            await request_id_middleware(Request(scope), call_next)
        return request_id_var.get()

    assert asyncio.run(run()) is None
    assert seen[0], "the ID must be set while the request runs"

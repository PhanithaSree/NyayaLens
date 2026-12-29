"""The public demo: off by default, one allowed page, and a few live questions a day."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from test_answer import FULL, GOOD_REPLY, FakeModel, make_flow

from app.answer.groq import ModelError, RateLimited
from app.api.answers import AnswerService
from app.core.config import Settings
from app.core.public_demo import DailyLimits, LimitReached
from app.main import create_app

ROOT = Path(__file__).resolve().parents[2]
PAGE = "https://page.example"
QUESTIONS = [f"Must a tenant pay rent in case {n}?" for n in range(9)]


def make_demo(tmp_path, *replies, ready=True, **changes) -> TestClient:
    settings = Settings(_env_file=None, public_demo=True, page_origin=PAGE, **changes)
    app = create_app(settings)
    service = AnswerService(settings)
    service._read_lines = lambda cnr, first, last: None  # No PDFs here
    if ready:
        service._flow, service._engine = make_flow(tmp_path, FakeModel(*replies)), object()
    app.state.answers = service
    return TestClient(app, base_url="https://api.example", client=("10.0.0.1", 5000))


def ask(client, question=QUESTIONS[0], visitor="203.0.113.1", origin=PAGE):
    headers = {"Origin": origin, "X-Forwarded-For": visitor}
    return client.post("/api/answers", json={"question": question}, headers=headers)


def test_the_demo_is_off_by_default_and_needs_its_page():
    assert Settings(_env_file=None).public_demo is False
    for origin in (None, "*", "http://page.example", "https://page.example/"):
        with pytest.raises(ValidationError):
            Settings(_env_file=None, public_demo=True, page_origin=origin)


def test_only_the_page_may_ask(tmp_path):
    client = make_demo(tmp_path, GOOD_REPLY, FULL)
    answer = ask(client)
    assert answer.status_code == 200
    assert answer.headers["access-control-allow-origin"] == PAGE
    other = ask(client, origin="https://evil.example")
    assert other.status_code == 403
    assert "access-control-allow-origin" not in other.headers
    assert client.post("/api/answers", json={"question": "Is it?"}).status_code == 403


def test_a_browser_may_send_the_question(tmp_path):
    asked = {"Access-Control-Request-Method": "POST"}
    asked["Access-Control-Request-Headers"] = "content-type"
    headers = {"Origin": PAGE, **asked}
    reply = make_demo(tmp_path).options("/api/answers", headers=headers)
    assert (reply.status_code, reply.headers["access-control-allow-origin"]) == (200, PAGE)


def test_a_visitor_gets_three_live_questions(tmp_path):
    # The AI check comes from the cache after the first question, because the points are the same
    client = make_demo(tmp_path, GOOD_REPLY, FULL, *[GOOD_REPLY] * 3)
    assert [ask(client, q).status_code for q in QUESTIONS[:4]] == [200, 200, 200, 429]
    limited = ask(client, QUESTIONS[4])
    assert "your 3 live questions" in limited.json()["detail"]["message"]
    assert 0 < int(limited.headers["retry-after"]) <= 86_400
    assert "Retry-After" in limited.headers["access-control-expose-headers"]
    assert ask(client, QUESTIONS[4], visitor="203.0.113.2").status_code == 200


def test_everyone_together_has_a_limit_too(tmp_path):
    client = make_demo(tmp_path, GOOD_REPLY, FULL, GOOD_REPLY, questions_per_day=2)
    visitors = [f"203.0.113.{n}" for n in range(3)]
    replies = [ask(client, q, v) for q, v in zip(QUESTIONS[:3], visitors, strict=True)]
    assert [reply.status_code for reply in replies] == [200, 200, 429]
    assert "All live questions" in replies[2].json()["detail"]["message"]


def test_a_question_without_the_ai_service_does_not_count(tmp_path):
    client = make_demo(tmp_path, RateLimited("Wait.", 9), GOOD_REPLY, FULL, questions_per_day=1)
    assert ask(client, "hello").json()["status"] == "not_a_question_for_us"
    limited = ask(client)
    assert (limited.status_code, limited.json()["detail"]) == (429, "Wait.")
    assert ask(client).status_code == 200
    assert ask(client).status_code == 429


def test_visitors_never_see_messages_for_the_owner(tmp_path):
    client = make_demo(tmp_path, ModelError("Groq refused the key. Check backend/.env."))
    for reply in (ask(client), ask(make_demo(tmp_path, ready=False))):
        assert reply.status_code == 503
        assert ".env" not in reply.text and "saved answers" in reply.json()["detail"]


def test_health_says_when_the_judgments_are_loaded(tmp_path):
    for ready in (False, True):
        reply = make_demo(tmp_path, ready=ready).get("/api/health", headers={"Origin": PAGE})
        assert reply.json()["answers_ready"] is ready
        assert reply.headers["access-control-allow-origin"] == PAGE


def test_a_very_long_request_is_refused(tmp_path):
    headers = {"Origin": PAGE, "Content-Type": "application/json"}
    reply = make_demo(tmp_path).post("/api/answers", content="x" * 30_000, headers=headers)
    assert reply.status_code == 413


def test_the_count_starts_again_the_next_day_and_keeps_no_address():
    clock = [datetime(2026, 12, 29, 23, 59, 0, tzinfo=UTC)]
    limits = DailyLimits(1, 5, now=lambda: clock[0])
    limits.take("203.0.113.1")
    with pytest.raises(LimitReached) as limit:
        limits.take("203.0.113.1")
    assert (limit.value.seconds, limit.value.everyone) == (60, False)
    assert "203.0.113.1" not in str(vars(limits))
    clock[0] = datetime(2026, 12, 30, 0, 0, 1, tzinfo=UTC)
    limits.take("203.0.113.1")


def test_saved_answers_are_word_for_word_from_the_published_run():
    page = ROOT / "frontend" / "src" / "features" / "ask" / "savedAnswers.json"
    saved = json.loads(page.read_text(encoding="utf-8"))["answers"]
    questions = json.loads(
        (ROOT / "backend" / "evaluation" / "questions.json").read_text(encoding="utf-8")
    )["questions"]
    texts = {question["id"]: question["question"] for question in questions}
    published = (ROOT / "docs" / "evaluation" / "final-outputs.md").read_text(encoding="utf-8")
    assert [item["id"] for item in saved] == [2, 6, 11, 16, 18]
    for item in saved:
        assert item["question"] == texts[item["id"]]
        for claim in item["answer"]["claims"]:
            assert claim["claim"] in published
            assert all(quote["quote"] in published for quote in claim["quotes"])
        assert all(claim["claim"] == "" for claim in item["answer"]["removed"])
    refused = saved[-1]["answer"]
    assert (refused["status"], refused["claims"]) == ("not_enough_evidence", [])

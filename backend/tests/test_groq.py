"""The Groq client, without the internet."""

import json
import logging

import httpx
import pytest
from pydantic import SecretStr

from app.answer.groq import MODEL, GroqClient, ModelError, NoKey, RateLimited
from app.answer.schemas import SupportReply
from app.core.config import Settings

KEY = "gsk_test_not_a_real_key"
MESSAGES = [{"role": "user", "content": "private words"}]
CLAIMS = {"claims": [{"claim": "A.", "direct": True, "quotes": []}]}


def body(content: object = CLAIMS, finish: str = "stop") -> dict:
    return {
        "choices": [{"finish_reason": finish, "message": {"content": json.dumps(content)}}],
        "usage": {
            "prompt_tokens": 100,
            "completion_tokens": 50,
            "completion_tokens_details": {"reasoning_tokens": 20},
        },
    }


def client(*responses: httpx.Response | Exception, requests: list | None = None) -> GroqClient:
    left = list(responses)

    def handle(request: httpx.Request) -> httpx.Response:
        if requests is not None:
            requests.append(request)
        response = left.pop(0)
        if isinstance(response, Exception):
            raise response
        return response

    return GroqClient(SecretStr(KEY), httpx.MockTransport(handle))


def test_a_reply_with_its_tokens_and_the_remaining_limit():
    requests: list[httpx.Request] = []
    headers = {
        "x-ratelimit-limit-tokens": "8000",
        "x-ratelimit-limit-requests": "100",
        "x-ratelimit-remaining-tokens": "7850",
    }
    ask = client(httpx.Response(200, json=body(), headers=headers), requests=requests)
    reply = ask(MESSAGES, 2000)
    assert reply.answer.claims[0].claim == "A."
    assert (reply.usage.total, reply.usage.reasoning_tokens) == (150, 20)
    assert (reply.remaining_tokens, reply.warnings) == (7850, ())
    sent = json.loads(requests[0].content)
    assert (sent["model"], sent["reasoning_effort"]) == (MODEL, "low")
    assert sent["max_completion_tokens"] == 2000
    assert sent["response_format"]["json_schema"]["strict"] is True


def test_the_support_check_has_its_own_form():
    requests: list[httpx.Request] = []
    results = {"results": [{"id": "C1Q1", "support": "partly", "reason": "Adds a detail."}]}
    ask = client(httpx.Response(200, json=body(results)), requests=requests)
    assert ask(MESSAGES, 1000, SupportReply).answer.results[0].support == "partly"
    sent = json.loads(requests[0].content)["response_format"]["json_schema"]
    assert (sent["name"], sent["strict"]) == ("support", True)


def test_other_limits_give_a_warning_and_the_answer():
    headers = {"x-ratelimit-limit-tokens": "250000", "x-ratelimit-limit-requests": "1000"}
    reply = client(httpx.Response(200, json=body(), headers=headers))(MESSAGES, 10)
    assert reply.answer.claims
    assert len(reply.warnings) == 2 and "250000 tokens per minute" in reply.warnings[0]


@pytest.mark.parametrize(
    ("headers", "expected"),
    [({"retry-after": "12"}, "12 seconds"), ({"retry-after": "700"}, "12 minutes"), ({}, "later")],
)
def test_the_rate_limit_is_explained_and_not_tried_again(headers, expected):
    requests: list = []
    response = httpx.Response(429, headers=headers, json={"error": {"message": "org_secret"}})
    with pytest.raises(RateLimited, match=expected) as error:
        client(response, requests=requests)(MESSAGES, 10)
    assert len(requests) == 1
    assert "org_secret" not in str(error.value)


@pytest.mark.parametrize(
    "response",
    [
        *[httpx.Response(status, text=KEY) for status in (302, 400, 401, 403, 404, 413, 498, 503)],
        httpx.Response(200, text="not JSON"),
        httpx.Response(200, json=[]),
        httpx.Response(200, json={"choices": []}),
        httpx.Response(200, json=body({"claims": [{"claim": "A."}]})),
        httpx.Response(200, json=body(finish="length")),
        httpx.ConnectError("private words"),
        httpx.ReadTimeout("private words"),
    ],
)
def test_every_failure_is_clear_and_never_shows_the_key_or_the_text(response, caplog):
    caplog.set_level(logging.DEBUG)
    with pytest.raises(ModelError) as error:
        client(response)(MESSAGES, 10)
    for text in (str(error.value), caplog.text):
        assert KEY not in text and "private words" not in text
    assert error.value.__cause__ is None


@pytest.mark.parametrize("key", [None, SecretStr(" ")])
def test_without_a_key_nothing_is_sent(key):
    def fail(request: httpx.Request) -> httpx.Response:
        raise AssertionError("A request was sent")

    with pytest.raises(NoKey, match="NYAYALENS_GROQ_API_KEY"):
        GroqClient(key, httpx.MockTransport(fail))(MESSAGES, 10)


def test_the_key_is_hidden_when_settings_are_printed_or_wrong(tmp_path, monkeypatch):
    monkeypatch.delenv("NYAYALENS_GROQ_API_KEY", raising=False)
    file = tmp_path / ".env"
    file.write_text(f"NYAYALENS_GROQ_API_KEY={KEY}\n", encoding="utf-8")
    settings = Settings(_env_file=file)
    assert settings.groq_api_key.get_secret_value() == KEY
    assert KEY not in repr(settings) + str(settings.model_dump())
    file.write_text(f"GROQ_API_KEY={KEY}\n", encoding="utf-8")  # A wrong name
    try:
        settings = Settings(_env_file=file)
    except ValueError as error:
        assert KEY not in str(error)

"""The only place that talks to Groq. Free plan, one fixed model, never another one."""

import logging
from dataclasses import dataclass, field

import httpx
from pydantic import SecretStr, ValidationError

from app.answer.prompt import Messages
from app.answer.schemas import PickedAnswer, SupportReply, Usage

logger = logging.getLogger(__name__)

URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL = "openai/gpt-oss-120b"
REASONING_EFFORT = "low"
TIMEOUT_SECONDS = 60
# Limits in Groq's documentation, read on 2026-12-27
TOKENS_PER_MINUTE = 8000
REQUESTS_PER_DAY = 100

QUOTE_SCHEMA = {
    "type": "object",
    "properties": {
        "sentence_id": {"type": "string"},
        "speaker": {"type": "string", "enum": ["court", "party", "earlier_case", "unclear"]},
    },
    "required": ["sentence_id", "speaker"],
    "additionalProperties": False,
}
CLAIM_SCHEMA = {
    "type": "object",
    "properties": {
        "claim": {"type": "string"},
        "direct": {"type": "boolean"},
        "quotes": {"type": "array", "items": QUOTE_SCHEMA},
    },
    "required": ["claim", "direct", "quotes"],
    "additionalProperties": False,
}
ANSWER_SCHEMA = {
    "type": "object",
    "properties": {"claims": {"type": "array", "items": CLAIM_SCHEMA}},
    "required": ["claims"],
    "additionalProperties": False,
}


SUPPORT_SCHEMA = {
    "type": "object",
    "properties": {
        "results": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "support": {
                        "type": "string",
                        "enum": ["full", "partly", "none", "opposite"],
                    },
                    "reason": {"type": "string"},
                },
                "required": ["id", "support", "reason"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["results"],
    "additionalProperties": False,
}
SCHEMAS = {PickedAnswer: ("answer", ANSWER_SCHEMA), SupportReply: ("support", SUPPORT_SCHEMA)}


class ModelError(Exception):
    """No usable answer. The message is safe to show: no key, no text of a judgment."""


class RateLimited(ModelError):
    def __init__(self, message: str, seconds: int | None = None) -> None:
        super().__init__(message)
        self.seconds = seconds


class NoKey(ModelError):
    """Nothing was sent."""


ReplyForm = type[PickedAnswer] | type[SupportReply]


@dataclass(frozen=True)
class ModelReply:
    answer: PickedAnswer | SupportReply
    usage: Usage = field(default_factory=Usage)
    remaining_tokens: int | None = None  # In this minute, as reported by Groq
    warnings: tuple[str, ...] = ()


def request_settings(max_tokens: int, form: ReplyForm) -> dict[str, object]:
    """Everything except the messages. Also part of the cache key."""
    name, schema = SCHEMAS[form]
    return {
        "model": MODEL,
        "temperature": 0,
        "max_completion_tokens": max_tokens,  # Includes the reasoning tokens
        "reasoning_effort": REASONING_EFFORT,
        "include_reasoning": False,
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": name, "strict": True, "schema": schema},
        },
    }


class GroqClient:
    def __init__(self, key: SecretStr | None, transport: httpx.BaseTransport | None = None) -> None:
        self._key = key
        self._http = httpx.Client(timeout=TIMEOUT_SECONDS, transport=transport)

    def __call__(
        self, messages: Messages, max_tokens: int, form: ReplyForm = PickedAnswer
    ) -> ModelReply:
        """One request. Never repeated automatically, because every try uses the free limit."""
        if self._key is None or not self._key.get_secret_value().strip():
            raise NoKey("No Groq key found. Add NYAYALENS_GROQ_API_KEY to backend/.env.")
        try:
            response = self._http.post(
                URL,
                json={**request_settings(max_tokens, form), "messages": messages},
                headers={"Authorization": f"Bearer {self._key.get_secret_value().strip()}"},
            )
        # "from None": the original error holds the request, and with it the key
        except httpx.TimeoutException:
            raise ModelError("Groq did not answer in time. Please try again.") from None
        except (httpx.HTTPError, httpx.InvalidURL, UnicodeError):
            raise ModelError("Groq could not be reached. Check the internet connection.") from None
        if response.status_code != 200:
            raise _error(response)
        return _reply(response, form)


def _error(response: httpx.Response) -> ModelError:
    status = response.status_code
    # The code only. Groq's message can contain the account's ID or the text that was sent.
    logger.warning("Groq answered with status %s", status)
    if status == 429:
        wait = _whole_number(response.headers.get("retry-after"))
        when = f"Please try again in {wait_text(wait)}." if wait else "Please try again later."
        return RateLimited(f"The free limit of the AI service is used up for now. {when}", wait)
    if status in (401, 403):
        return ModelError("Groq refused the key. Check NYAYALENS_GROQ_API_KEY in backend/.env.")
    if status == 413:
        return ModelError("The question and its evidence are too long for the free limit.")
    if status == 400:
        return ModelError("The AI service could not give an answer in the agreed form.")
    if status >= 500 or status == 498:
        return ModelError("The AI service is busy or not working. Please try again later.")
    return ModelError(f"The AI service refused the request (status {status}).")


def _reply(response: httpx.Response, form: ReplyForm) -> ModelReply:
    try:
        body = response.json()
        choice, used = body["choices"][0], body["usage"]
        details = used.get("completion_tokens_details") or {}
        usage = Usage(
            prompt_tokens=used["prompt_tokens"],
            completion_tokens=used["completion_tokens"],
            reasoning_tokens=details.get("reasoning_tokens") or 0,
        )
        if choice["finish_reason"] != "stop":
            raise ModelError("The AI service stopped before the answer was complete.")
        answer = form.model_validate_json(choice["message"]["content"])
    except (ValueError, KeyError, IndexError, TypeError, AttributeError, ValidationError):
        raise ModelError("The AI service gave an answer in the wrong form.") from None
    remaining = _whole_number(response.headers.get("x-ratelimit-remaining-tokens"))
    return ModelReply(answer, usage, remaining, _limit_warnings(response.headers))


def _limit_warnings(headers: httpx.Headers) -> tuple[str, ...]:
    """Different limits are reported, never acted on: no other model and no other plan."""
    expected = {
        "x-ratelimit-limit-tokens": (TOKENS_PER_MINUTE, "tokens per minute"),
        "x-ratelimit-limit-requests": (REQUESTS_PER_DAY, "requests per day"),
    }
    return tuple(
        f"Groq reports a limit of {found} {unit}, but the app expects {limit}."
        for name, (limit, unit) in expected.items()
        if (found := _whole_number(headers.get(name))) is not None and found != limit
    )


def _whole_number(text: str | None) -> int | None:
    try:
        return round(float(text)) if text else None
    except (ValueError, OverflowError):
        return None


def wait_text(seconds: int) -> str:
    if seconds < 90:
        return f"{seconds} seconds"
    minutes = -(-seconds // 60)
    return f"{minutes} minutes" if minutes < 90 else f"about {round(minutes / 60)} hours"

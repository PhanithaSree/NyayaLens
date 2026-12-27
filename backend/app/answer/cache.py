"""Keeps the model's replies, so that the same question does not use the free limit twice.

The reply is stored, not the checked answer: every check runs again each time.
"""

import hashlib
import json
import os
from pathlib import Path

from pydantic import ValidationError

from app.answer.groq import ReplyForm, request_settings
from app.answer.prompt import Messages
from app.answer.schemas import PickedAnswer, SupportReply


class ReplyCache:
    def __init__(self, folder: Path) -> None:
        self._folder = folder

    def _path(self, messages: Messages, max_tokens: int, form: ReplyForm) -> Path:
        # The question, evidence, prompt and model are all in here. If one changes, so does the key
        request = {**request_settings(max_tokens, form), "messages": messages}
        text = json.dumps(request, sort_keys=True, ensure_ascii=False)
        return self._folder / f"{hashlib.sha256(text.encode()).hexdigest()}.json"

    def get(
        self, messages: Messages, max_tokens: int, form: ReplyForm = PickedAnswer
    ) -> PickedAnswer | SupportReply | None:
        try:
            return form.model_validate_json(self._path(messages, max_tokens, form).read_bytes())
        except (OSError, ValidationError):
            return None

    def save(
        self, messages: Messages, max_tokens: int, answer: PickedAnswer | SupportReply
    ) -> None:
        path = self._path(messages, max_tokens, type(answer))
        self._folder.mkdir(parents=True, exist_ok=True)
        unfinished = path.with_suffix(f".{os.getpid()}.tmp")
        unfinished.write_text(answer.model_dump_json(), encoding="utf-8")
        unfinished.replace(path)

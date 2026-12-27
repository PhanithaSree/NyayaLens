"""The review list: what was decided about each paragraph number, one JSON file per judgment.

    reviews/<CNR>.json          the reviews, oldest first. The code never changes these files.
    reviews/invalidations.jsonl reviews whose source has changed. The code only adds lines.

A review is about the paragraph *number* only. It does not say that a paragraph is relevant or
that it supports a statement.
"""

import hashlib
import json
from collections.abc import Collection, Iterable
from datetime import date
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Literal, Self, TypeVar

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError, model_validator

from app.citation.durable_log import DurableLog, LogError

REVIEWS_DIR = Path(__file__).parent / "reviews"
LOG_NAME = "invalidations.jsonl"
OPENING_LENGTH = 60

Cnr = Annotated[str, Field(pattern=r"^[A-Z0-9]{16}$")]
Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
AnyModel = TypeVar("AnyModel", bound=BaseModel)


class ReviewFileError(Exception):
    """A review file cannot be trusted, so none of it is used."""


class NumberStatus(StrEnum):
    # Worked out by the code, never written in a file
    NOT_CHECKED = "not_checked"
    NOT_DETECTED = "not_detected"
    # Written in a file
    FLAGGED = "flagged"  # A doubt that nobody has confirmed
    CHECKED = "checked"
    LESS_PRECISE = "less_precise"  # The number is right, but the text also holds sub-paragraphs
    WRONG = "wrong"


class SetBy(StrEnum):
    """Roles, never names or email addresses."""

    OWNER = "project owner"
    CLAUDE = "claude"
    SCREENING = "screening"


# Only a person who compared the paragraph with the PDF may decide these
HUMAN_RESULTS = {NumberStatus.CHECKED, NumberStatus.LESS_PRECISE, NumberStatus.WRONG}


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class Review(_Strict):
    review: int = Field(ge=1)  # 1, 2, 3... within its paragraph
    status: Literal[
        NumberStatus.FLAGGED,
        NumberStatus.CHECKED,
        NumberStatus.LESS_PRECISE,
        NumberStatus.WRONG,
    ]
    # What was reviewed. If any of these four differs from the source, the review is not valid.
    detected_number: str = Field(pattern=r"^\S+$", max_length=20)
    text_sha256: Sha256
    pdf_sha256: Sha256
    opening: str = Field(min_length=1, max_length=OPENING_LENGTH)
    reason: str = Field(pattern=r"\S", max_length=500)
    set_by: SetBy
    set_on: date

    @model_validator(mode="after")
    def _only_a_person_decides(self) -> Self:
        if self.status in HUMAN_RESULTS and self.set_by != SetBy.OWNER:
            raise ValueError(f"{self.set_by} may not set {self.status}")
        return self

    def sha256(self) -> str:
        """Identifies the exact content, to notice when a logged review is edited later."""
        content = json.dumps(self.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(content.encode()).hexdigest()


class ParagraphReviews(_Strict):
    position: int = Field(ge=1)
    reviews: tuple[Review, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _in_order(self) -> Self:
        if [r.review for r in self.reviews] != list(range(1, len(self.reviews) + 1)):
            raise ValueError("reviews must be numbered 1, 2, 3 without a gap")
        dates = [r.set_on for r in self.reviews]
        if dates != sorted(dates):
            raise ValueError("reviews must go from the oldest to the newest")
        return self


class ReviewFile(_Strict):
    format_version: Literal[1]
    cnr: Cnr
    paragraphs: tuple[ParagraphReviews, ...]
    # Opinion parts are added in citation-safety step 3
    parts: tuple[()]

    @model_validator(mode="after")
    def _one_entry_per_paragraph(self) -> Self:
        positions = [p.position for p in self.paragraphs]
        if len(set(positions)) != len(positions):
            raise ValueError("a position has two entries")
        return self


Difference = Literal["text", "pdf", "detected_number", "opening", "paragraph"]


class Invalidation(_Strict):
    """One line of the log: this review is never valid again."""

    cnr: Cnr
    position: int = Field(ge=1)
    review: int = Field(ge=1)
    review_sha256: Sha256
    # "paragraph": the position is gone, or is no longer the court's own text
    changed: tuple[Difference, ...] = Field(min_length=1)
    found_text_sha256: Sha256 | None
    found_pdf_sha256: Sha256 | None
    found_by: Literal["loader", "request", "check"]
    found_at: AwareDatetime

    @property
    def key(self) -> tuple[str, int, int]:
        return self.cnr, self.position, self.review


class InvalidationLog:
    def __init__(self, path: Path, timeout: float = 5.0) -> None:
        self._log = DurableLog(path, timeout)

    def read(self) -> list[Invalidation]:
        return self._parse(self._log.lines())

    def add(self, entry: Invalidation) -> None:
        """On disk when this returns. Does nothing if the review is already in the log."""
        self._log.append(
            entry.model_dump_json(),
            is_saved=lambda lines: any(old.key == entry.key for old in self._parse(lines)),
        )

    def _parse(self, lines: Iterable[str]) -> list[Invalidation]:
        entries = []
        for number, line in enumerate(lines, start=1):
            try:
                entries.append(_from_json(Invalidation, line))
            except ValueError as error:
                raise LogError(f"{self._log.path.name}, line {number}: {error}") from error
        return entries


def read_review_file(path: Path) -> ReviewFile:
    try:
        file = _from_json(ReviewFile, path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise ReviewFileError("the log names this judgment, but its file is missing") from error
    except OSError as error:
        raise ReviewFileError(f"cannot be opened: {error.strerror}") from error
    except ValueError as error:
        raise ReviewFileError(str(error)) from error
    if file.cnr != path.stem:
        raise ReviewFileError(f"contains the reviews of {file.cnr}")
    return file


def check_history(file: ReviewFile, logged: Collection[Invalidation]) -> None:
    """Refuses forbidden changes of status, and logged reviews that were edited or deleted."""
    reviews = {(p.position, r.review): r for p in file.paragraphs for r in p.reviews}
    for entry in logged:
        review = reviews.get((entry.position, entry.review))
        if review is None or review.sha256() != entry.review_sha256:
            raise ReviewFileError(
                f"position {entry.position}, review {entry.review} is in the log, "
                "but was edited or deleted"
            )
    invalid = {(entry.position, entry.review) for entry in logged}
    for paragraph in file.paragraphs:
        before: Review | None = None  # The review that was valid until the next one
        for review in paragraph.reviews:
            if before and before.status in HUMAN_RESULTS and review.set_by != SetBy.OWNER:
                raise ReviewFileError(
                    f"position {paragraph.position}, review {review.review}: "
                    f"{review.set_by} may not replace a human result"
                )
            if before and before.status == review.status == NumberStatus.FLAGGED:
                if before.reason == review.reason:
                    raise ReviewFileError(
                        f"position {paragraph.position}, review {review.review}: "
                        "a second flag needs a new reason"
                    )
            before = None if (paragraph.position, review.review) in invalid else review


def _from_json(model: type[AnyModel], text: str) -> AnyModel:
    """Like model_validate_json, but also refuses a key that appears twice.

    Error messages never repeat the content, because it can hold judgment text.
    """
    try:
        json.loads(text, object_pairs_hook=_unique_keys)
        return model.model_validate_json(text)
    except json.JSONDecodeError as error:
        raise ValueError(f"not valid JSON (line {error.lineno})") from error
    except RecursionError as error:
        raise ValueError("not valid JSON") from error
    except ValidationError as error:
        details = error.errors(include_input=False, include_url=False, include_context=False)
        raise ValueError(
            "; ".join(f"{'.'.join(map(str, d['loc'])) or 'file'}: {d['msg']}" for d in details)
        ) from None


def _unique_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        # Python would silently keep the last one
        raise ValueError("a JSON key appears twice in the same object")
    return result

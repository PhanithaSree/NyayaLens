"""The number Validator: looks for a reason to doubt each paragraph number the parser found.

It accepts a number or withholds it. It never invents or corrects one. "Validated" means that
no rule found a problem. It does not mean that a human checked the number, or that the
paragraph supports a statement.

No rule may name a judgment. After any change to a rule, raise RULES_VERSION and run
every dataset again.
"""

import hashlib
import re
from collections import Counter
from dataclasses import dataclass
from enum import StrEnum
from typing import Self

from pydantic import BaseModel, ConfigDict, model_validator

from app.ingestion.pdf_text import Line
from app.numbering.lines import SAME_COLUMN, Layout, find_layout

RULES_VERSION = "1"

Key = tuple[int, ...]  # "8.1" as (8, 1), so that 8.10 comes after 8.9

# A number at the start of a line, also behind a quotation mark or bracket: "8.1 The", "(2) If"
LINE_START = re.compile(r"^[(\[“\"‘]?(\d{1,3}(?:\.\d{1,3}){0,4})(?=[\s.):\]]|[A-Z“‘(])")
# The same, but printed as the court prints its own numbers: no mark in front, a capital after
PRINTED_NUMBER = re.compile(r"^(\d{1,3}(?:\.\d{1,3}){0,4})\.?\s*(?=[A-Z“‘(])")
MIN_SIZE = 0.87  # Of the normal print size. Smaller lines are footnotes


class ReasonCode(StrEnum):
    NOT_ALIGNED = "not_aligned"
    UNREADABLE_PAGE = "unreadable_page"
    NUMBER_NOT_PRINTED = "number_not_printed"
    SEQUENCE_GAP = "sequence_gap"
    BAD_RESTART = "bad_restart"
    PARENT_MISSING = "parent_missing"
    NUMBER_INSIDE = "number_inside"
    NUMBER_IN_MARGIN = "number_in_margin"
    NUMBER_REPEATED = "number_repeated"


class NumberResult(StrEnum):
    VALIDATED = "validated"
    UNCERTAIN = "uncertain"
    NOT_DETECTED = "not_detected"


@dataclass(frozen=True)
class ParagraphInput:
    position: int
    detected_number: str | None
    page_start: int
    page_end: int
    text: str
    lines: list[Line] | None  # None: the text could not be matched to the PDF


@dataclass(frozen=True)
class JudgmentInput:
    cnr: str
    paragraphs: list[ParagraphInput]  # The court's own paragraphs, in printed order
    unreadable_pages: list[int]


class Reason(BaseModel):
    model_config = ConfigDict(frozen=True)

    code: ReasonCode
    page: int | None = None
    found: str | None = None  # Only the number that caused the doubt, never a sentence


class ParagraphResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    cnr: str
    position: int
    text_sha256: str
    detected_number: str | None
    result: NumberResult
    parent_position: int | None
    reasons: tuple[Reason, ...]

    @model_validator(mode="after")
    def _is_consistent(self) -> Self:
        if (self.result == NumberResult.UNCERTAIN) != bool(self.reasons):
            raise ValueError("An uncertain number needs a reason, and only that one has any")
        if (self.result == NumberResult.NOT_DETECTED) != (self.detected_number is None):
            raise ValueError("Only a paragraph without a number is not_detected")
        return self


@dataclass
class _Numbered:
    """One numbered paragraph while the rules run."""

    paragraph: ParagraphInput
    key: Key
    part: int  # Goes up by one each time the numbering goes back
    reasons: list[Reason]

    def doubt(self, code: ReasonCode, page: int | None = None, found: str | None = None) -> None:
        reason = Reason(code=code, page=page, found=found)
        if reason not in self.reasons:
            self.reasons.append(reason)


def validate(judgment: JudgmentInput) -> list[ParagraphResult]:
    """Every rule runs on every number, so the report shows all reasons, not just the first."""
    layout = find_layout((p.detected_number, p.lines or []) for p in judgment.paragraphs)
    numbered = _number_parts(judgment.paragraphs)
    for item in numbered:
        _check_evidence(item, set(judgment.unreadable_pages))
    _check_sequence(numbered)
    parents = _check_parents(numbered)
    _check_inside(numbered, layout)
    _check_repeats(numbered)

    found = {item.paragraph.position: item for item in numbered}
    return [_result(judgment.cnr, p, found.get(p.position), parents) for p in judgment.paragraphs]


def _result(
    cnr: str, paragraph: ParagraphInput, item: _Numbered | None, parents: dict[int, int]
) -> ParagraphResult:
    if item is None:
        result = NumberResult.NOT_DETECTED
    else:
        result = NumberResult.UNCERTAIN if item.reasons else NumberResult.VALIDATED
    return ParagraphResult(
        cnr=cnr,
        position=paragraph.position,
        text_sha256=hashlib.sha256(paragraph.text.encode("utf-8")).hexdigest(),
        detected_number=paragraph.detected_number,
        result=result,
        parent_position=parents.get(paragraph.position),
        reasons=tuple(item.reasons) if item else (),
    )


def _key(number: str) -> Key:
    """ "6.0" introduces section 6, so it counts as 6."""
    parts = tuple(int(part) for part in number.split("."))
    while len(parts) > 1 and parts[-1] == 0:
        parts = parts[:-1]
    return parts


def _number_parts(paragraphs: list[ParagraphInput]) -> list[_Numbered]:
    numbered: list[_Numbered] = []
    for paragraph in paragraphs:
        if paragraph.detected_number is None:
            continue
        key = _key(paragraph.detected_number)
        part = 0
        if numbered:
            part = numbered[-1].part + (key <= numbered[-1].key)
        numbered.append(_Numbered(paragraph, key, part, []))
    return numbered


def _follows(before: Key, after: Key) -> bool:
    """After 8.1 come 8.1.1 (first child), 8.2 (next) and 9 (next, one level up)."""
    if len(after) > len(before):
        return after[: len(before)] == before and set(after[len(before) :]) == {1}
    level = len(after) - 1
    return after[:level] == before[:level] and after[level] == before[level] + 1


def _starts_next_section(before: Key, after: Key) -> bool:
    """3.4 and then 4.1: section 4 starts, but no paragraph 4 was found."""
    return after == (before[0] + 1, 1)


# --- Rules 1 to 3: can the evidence be trusted? ---


def _check_evidence(item: _Numbered, unreadable_pages: set[int]) -> None:
    paragraph = item.paragraph
    if paragraph.lines is None:
        item.doubt(ReasonCode.NOT_ALIGNED)
    for page in range(paragraph.page_start, paragraph.page_end + 1):
        if page in unreadable_pages:
            item.doubt(ReasonCode.UNREADABLE_PAGE, page)
    if paragraph.lines:
        first = paragraph.lines[0]
        printed = LINE_START.match(first.text)
        if printed is None or printed[1] != paragraph.detected_number:
            item.doubt(ReasonCode.NUMBER_NOT_PRINTED, first.page)


# --- Rules 4 to 6: does the number fit the numbers around it? ---


def _check_sequence(numbered: list[_Numbered]) -> None:
    previous: _Numbered | None = None
    for item in numbered:
        if previous is None or previous.part != item.part:
            if item.key != (1,):
                item.doubt(ReasonCode.BAD_RESTART, item.paragraph.page_start)
        elif not _follows(previous.key, item.key):
            # Something between the two is missing, or one of them is false. Doubt both.
            previous.doubt(
                ReasonCode.SEQUENCE_GAP, item.paragraph.page_start, item.paragraph.detected_number
            )
            item.doubt(
                ReasonCode.SEQUENCE_GAP,
                previous.paragraph.page_start,
                previous.paragraph.detected_number,
            )
        previous = item


def _check_parents(numbered: list[_Numbered]) -> dict[int, int]:
    """Returns the position of each sub-paragraph's parent."""
    parents: dict[int, int] = {}
    seen: dict[tuple[int, Key], int] = {}
    for item in numbered:
        if len(item.key) > 1:
            parent = seen.get((item.part, item.key[:-1]))
            if parent is None:
                missing = ".".join(str(part) for part in item.key[:-1])
                item.doubt(ReasonCode.PARENT_MISSING, item.paragraph.page_start, missing)
            else:
                parents[item.paragraph.position] = parent
        seen[item.part, item.key] = item.paragraph.position
    return parents


# --- Rules 7 and 8: does another paragraph start inside this one? ---


def _check_inside(numbered: list[_Numbered], layout: Layout | None) -> None:
    if layout is None:
        return
    stored = {(item.part, item.key) for item in numbered}
    for item in numbered:
        lines = item.paragraph.lines or []
        current = item.key
        for index, line in enumerate(lines[1:], start=1):
            if line.size < MIN_SIZE * layout.body_size:
                continue
            match = LINE_START.match(line.text)
            if match:
                key = _key(match[1])
                if key == current or _follows(current, key) or _starts_next_section(current, key):
                    item.doubt(ReasonCode.NUMBER_INSIDE, line.page, match[1])
                    # Follow a missed series: after 8.1, look for 8.2. A number that is stored
                    # elsewhere is probably quoted here, so it does not start a series.
                    if (item.part, key) not in stored:
                        current = key
            following = lines[index + 1] if index + 1 < len(lines) else None
            if number := _number_in_margin(line, following, layout):
                item.doubt(ReasonCode.NUMBER_IN_MARGIN, line.page, number)


def _number_in_margin(line: Line, following: Line | None, layout: Layout) -> str | None:
    """A number printed exactly as the court prints its own, whatever its value."""
    match = PRINTED_NUMBER.match(line.text)
    if match is None or layout.number_column is None:
        return None
    if abs(layout.indent(line) - layout.number_column) > SAME_COLUMN:
        return None
    # Where numbers have no column of their own, a quotation can be indented like a first
    # line. But only the court's paragraph returns to the margin on its next line.
    returns = following is None or layout.indent(following) <= 5
    return match[1] if layout.hanging or returns else None


# --- Rule 9: is the number clear? ---


def _check_repeats(numbered: list[_Numbered]) -> None:
    uses = Counter(item.key for item in numbered)
    for item in numbered:
        if uses[item.key] > 1:
            item.doubt(ReasonCode.NUMBER_REPEATED, found=item.paragraph.detected_number)

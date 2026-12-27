"""Chooses the chunks that are sent to the model, and gives them the IDs E1, E2, ..."""

import logging
import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from app.answer.opinions import Opinion, Opinions
from app.citation.durable_log import LogError
from app.citation.numbers import HiddenReason, ReviewedNumbers
from app.numbering.report import Report
from app.numbering.rules import RULES_VERSION, NumberResult, ParagraphResult
from app.retrieval.sources import ChunkSource, JudgmentSource, ParagraphSource

logger = logging.getLogger(__name__)

MAX_CHUNKS = 10
ID_TOKENS = 6  # For the ID and the marks around each sentence, such as "S12": "...",
SENTENCE_LENGTH = 150  # Characters, about the average in our judgments
MAX_TOKENS = 4000  # Counted with the embedding model's tokenizer, so only about right for the LLM


@dataclass(frozen=True)
class EvidenceParagraph:
    source: ParagraphSource
    opinion: Opinion | None

    @property
    def model_text(self) -> str:
        """The chunk's part of the paragraph without its number, so the model cannot repeat it."""
        text, number = self.source.covered_text, self.source.detected_number
        if self.source.char_start == 0 and number:
            text = re.sub(rf"\s*{re.escape(number)}(?![0-9])[.)]?\s*", "", text, count=1)
        return text


@dataclass(frozen=True)
class Evidence:
    id: str
    judgment: JudgmentSource
    paragraphs: tuple[EvidenceParagraph, ...]
    is_conclusion: bool = False  # Where the court states its result, not found by the search


def choose_evidence(
    sources: Iterable[ChunkSource],
    opinions: Opinions,
    count_tokens: Callable[[str], int],
    conclusions: Sequence[Evidence] = (),
) -> list[Evidence]:
    """The best chunks, in order, until the next one does not fit.

    The conclusions of a named case always have a place. They come last, so the lowest ranked
    chunks make room for them. A paragraph that a chosen chunk already has is not sent twice.
    """

    def cost(paragraphs: Iterable[EvidenceParagraph]) -> int:
        texts = [paragraph.model_text for paragraph in paragraphs]
        return sum(count_tokens(t) + ID_TOKENS * (len(t) // SENTENCE_LENGTH + 1) for t in texts)

    chosen: list[Evidence] = []
    tokens = sum(cost(item.paragraphs) for item in conclusions)
    for source in list(sources)[: MAX_CHUNKS - len(conclusions)]:
        paragraphs = tuple(
            EvidenceParagraph(p, opinions.find(source.judgment.cnr, p.position))
            for p in source.paragraphs
        )
        tokens += cost(paragraphs)
        if tokens > MAX_TOKENS:
            break
        chosen.append(Evidence(f"E{len(chosen) + 1}", source.judgment, paragraphs))

    sent = [p.source for item in chosen for p in item.paragraphs]
    for item in conclusions:
        new = tuple(p for p in item.paragraphs if not any(_covers(s, p.source) for s in sent))
        if new:
            id = f"E{len(chosen) + 1}"
            chosen.append(Evidence(id, item.judgment, new, is_conclusion=True))
    return chosen


def _covers(sent: ParagraphSource, wanted: ParagraphSource) -> bool:
    """The end holds the result, so only a little may be missing at the start."""
    little = (wanted.char_end - wanted.char_start) // 5
    return (
        sent.paragraph_id == wanted.paragraph_id
        and sent.char_start <= wanted.char_start + little
        and wanted.char_end <= sent.char_end
    )


class ParagraphNumbers:
    """Which paragraph numbers may be shown (docs/DECISIONS.md, W2). When in doubt, none."""

    def __init__(self, reviews: ReviewedNumbers | None, results: Iterable[ParagraphResult]) -> None:
        self._reviews = reviews
        self._validated = {
            (r.cnr, r.position): r for r in results if r.result == NumberResult.VALIDATED
        }

    def number(
        self, judgment: JudgmentSource, paragraph: ParagraphSource, sha256: str
    ) -> str | None:
        if self._reviews is None:
            return None
        try:
            decision = self._reviews.decide(judgment, paragraph)
        except LogError:
            return None
        if decision.number is not None:
            return decision.number  # Checked by a person
        if decision.hidden_because != HiddenReason.NOT_CHECKED:
            return None  # Flagged, wrong or outdated: stronger than the Validator
        result = self._validated.get((judgment.cnr, paragraph.position))
        if result is None or result.text_sha256 != sha256:
            return None
        return (
            result.detected_number if result.detected_number == paragraph.detected_number else None
        )


def load_results(folder: Path) -> list[ParagraphResult]:
    """The newest Validator report of the 50 judgments. Without a usable one, no number is shown."""
    try:
        newest = max(folder.glob("numbering-mvp50-*.json"), default=None)
        if newest is None:
            logger.warning("No number report found, so no paragraph number is shown")
            return []
        report = Report.model_validate_json(newest.read_bytes())
    except (OSError, ValidationError):
        logger.warning("The number report cannot be read, so no paragraph number is shown")
        return []
    if report.rules_version != RULES_VERSION:
        logger.warning("The number report is from other rules, so no paragraph number is shown")
        return []
    return [result for judgment in report.judgments for result in judgment.paragraphs]

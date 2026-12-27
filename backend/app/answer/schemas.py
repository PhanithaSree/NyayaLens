"""What the model may return, and what the reader is shown."""

from datetime import date
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, computed_field


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# --- Written by the model. Nothing here is trusted before app/answer/verify.py accepts it ---


class Speaker(StrEnum):
    COURT = "court"
    PARTY = "party"
    EARLIER_CASE = "earlier_case"
    UNCLEAR = "unclear"


class PickedQuote(_Strict):
    sentence_id: str  # Such as S12. The model never writes the text of a quote
    speaker: Speaker


class PickedClaim(_Strict):
    claim: str
    direct: bool  # Does it answer the question itself?
    quotes: list[PickedQuote]


class PickedAnswer(_Strict):
    """An empty list means: the evidence does not answer the question."""

    claims: list[PickedClaim]


class Support(StrEnum):
    FULL = "full"
    PARTLY = "partly"
    NONE = "none"
    OPPOSITE = "opposite"  # The quote or the court's conclusion says the reverse


class SupportResult(_Strict):
    id: str
    support: Support
    reason: str


class SupportReply(_Strict):
    """The second call: does each quote support its claim? Only an opinion of the model."""

    results: list[SupportResult]


# --- The same claims with the text that our code put in for the sentence IDs ---


class ModelQuote(_Strict):
    evidence_id: str
    quote: str
    speaker: Speaker


class ModelClaim(_Strict):
    claim: str
    direct: bool = False
    quotes: list[ModelQuote]


class ModelAnswer(_Strict):
    claims: list[ModelClaim]


# --- Shown to the reader. Everything except the claim's sentence comes from the database ---


class ShownQuote(_Strict):
    evidence_id: str
    quote: str  # Cut out of the stored paragraph, not copied from the model
    speaker: Speaker
    speaker_note: str  # Always says that a model decided this
    opinion_label: str | None  # A separate, dissenting or divided opinion
    cnr: str
    position: int
    judgment_title: str
    citation: str
    decision_date: date
    source_url: str
    pdf_page: int  # Of the whole paragraph
    pdf_page_end: int
    quote_page: int | None = None  # Where the quote starts. None: not found, so never guessed
    paragraph_number: str | None  # None: not verified, so never shown
    support: Support | None = None  # None: not checked by the model
    support_reason: str = ""

    @computed_field
    @property
    def place(self) -> str:
        return place_text(self.paragraph_number, self.pdf_page, self.pdf_page_end)


class ShownClaim(_Strict):
    claim: str  # Written by the model
    direct: bool = False  # The model's opinion: it answers the question itself
    quotes: list[ShownQuote]

    @computed_field
    @property
    def support(self) -> Support | None:
        """The best result of its quotes. Quotes without support were removed before."""
        found = {quote.support for quote in self.quotes}
        return next((s for s in (Support.FULL, Support.PARTLY) if s in found), None)


class NoteQuote(_Strict):
    quote: str
    cnr: str
    position: int
    place: str


class NoteView(_Strict):
    heading: str
    quotes: list[NoteQuote]


class DividedNote(_Strict):
    """Fixed text from the label file, with quotes from the database. Not written by the model."""

    judgment_title: str
    citation: str
    source_url: str
    summary: str
    views: list[NoteView] = []  # Empty for a judgment with a majority and a dissent


def place_text(number: str | None, page: int, page_end: int) -> str:
    pages = f"PDF page {page}" if page == page_end else f"PDF pages {page}–{page_end}"
    if number is None:
        return f"{pages}, paragraph number not verified"
    return f"paragraph {number}, {pages}"


class RemovedClaim(_Strict):
    claim: str
    reasons: list[str]


class Candidate(_Strict):
    """One search result, for the panel "How this answer was found"."""

    judgment_title: str
    place: str
    more_paragraphs: int  # A chunk can hold several paragraphs. The place is of the first
    beginning: str
    semantic_rank: int | None  # None: not among the 50 best of this search
    bm25_rank: int | None
    final_rank: int  # After joining both searches (RRF)
    evidence_id: str | None  # None: not sent to the model


class Usage(_Strict):
    prompt_tokens: int = 0
    completion_tokens: int = 0  # Includes the reasoning tokens
    reasoning_tokens: int = 0

    @property
    def total(self) -> int:
        return self.prompt_tokens + self.completion_tokens

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(
            prompt_tokens=self.prompt_tokens + other.prompt_tokens,
            completion_tokens=self.completion_tokens + other.completion_tokens,
            reasoning_tokens=self.reasoning_tokens + other.reasoning_tokens,
        )


class Answer(_Strict):
    status: Literal[
        "answered",
        "not_enough_evidence",
        "case_not_indexed",  # The question names a case that we do not have
        "not_a_question_for_us",
        "unavailable",
    ]
    message: str
    claims: list[ShownClaim] = []
    notes: list[DividedNote] = []
    removed: list[RemovedClaim] = []
    notices: list[str]
    warnings: list[str] = []
    candidates: list[Candidate] = []
    retry_after: int | None = None  # Seconds, when the free limit is used up
    llm_calls: int = 0
    from_cache: bool = False
    usage: Usage = Usage()
    seconds: dict[str, float] = {}  # Time of each step

    @computed_field
    @property
    def has_direct_answer(self) -> bool:
        return any(claim.direct for claim in self.claims)

"""Numbered sentences: the model picks an ID, and our code inserts the exact text.

It uses the splitter of the chunking, which is frozen, and only joins or leaves out its pieces.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from app.answer.evidence import Evidence, EvidenceParagraph
from app.answer.schemas import ModelAnswer, ModelClaim, ModelQuote, PickedAnswer
from app.chunking.sentences import Span, split_sentences

MIN_WORDS = 5  # As for a quote. A shorter piece, such as "(b)" or "Section 33.", joins the next
# Abbreviations that the chunking does not know. The text goes on after them
MORE_ABBREVIATIONS = re.compile(
    r"(?:^|[\s(\[“\"‘'/.])(?:Sr|Jr|Md|Mohd|Suppl?|Sl|St|Secy|Dept)\.\s*$"
)
# Left-out text and editors' notes: "xxx xxx", "***", "[…]", "(emphasis supplied)"
NOISE = re.compile(
    r"[\W_]*(?:[xX]{2,}[\W_]*)*|\W*emphasis\s+(?:supplied|added)(?:\s+by\s+us)?\W*", re.I
)


@dataclass(frozen=True)
class Sentence:
    id: str
    evidence: Evidence
    paragraph: EvidenceParagraph
    text: str


def sentence_spans(text: str) -> list[Span]:
    """Where the sentences are that a model may pick. When in doubt, two pieces stay together."""
    spans: list[Span] = []
    waiting: int | None = None  # Start of a piece that is too short to stand alone
    for start, end in (span for block in split_sentences(text) for span in block):
        if NOISE.fullmatch(text[start:end]):
            waiting = None
            continue
        start = start if waiting is None else waiting
        piece = text[start:end]
        if len(piece.split()) < MIN_WORDS or MORE_ABBREVIATIONS.search(piece):
            waiting = start
            continue
        spans.append((start, end))
        waiting = None
    # A short last sentence can change everything: "We disagree."
    if waiting is not None and spans and spans[-1][1] == waiting:
        spans[-1] = (spans[-1][0], len(text))
    return spans


def number_sentences(evidence: Sequence[Evidence]) -> list[Sentence]:
    """S1, S2, ... through all the evidence. The same evidence always gets the same IDs."""
    found = [
        (item, paragraph, " ".join(paragraph.model_text[start:end].split()))
        for item in evidence
        for paragraph in item.paragraphs
        for start, end in sentence_spans(paragraph.model_text)
    ]
    return [Sentence(f"S{number}", *parts) for number, parts in enumerate(found, start=1)]


def insert_quotes(picked: PickedAnswer, evidence: Sequence[Evidence]) -> ModelAnswer:
    """Puts the text of the sentences in place of their IDs. An unknown ID gets no text."""
    sentences = {sentence.id: sentence for sentence in number_sentences(evidence)}
    claims = []
    for claim in picked.claims:
        quotes = []
        for quote in claim.quotes:
            sentence = sentences.get(quote.sentence_id.strip())
            quotes.append(
                ModelQuote(
                    evidence_id=sentence.evidence.id if sentence else quote.sentence_id,
                    quote=sentence.text if sentence else "",
                    speaker=quote.speaker,
                )
            )
        claims.append(ModelClaim(claim=claim.claim, direct=claim.direct, quotes=quotes))
    return ModelAnswer(claims=claims)

"""The court's own conclusions in a judgment, for the AI check of a claim.

A true quote can still mislead when the court decided the opposite a paragraph later. So the
check also gets the sentences where the court of the same judgment states its result.
"""

import re
from collections.abc import Callable
from functools import cache

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.answer.arguments import is_argument
from app.answer.opinions import Opinions
from app.answer.sentences import sentence_spans
from app.db.models import Judgment, Paragraph, SectionType

MAX_SENTENCES = 2  # For each claim
MAX_WORDS = 90  # Of one sentence
RESULT = re.compile(
    r"\bwe\s+(?:\w+\s+){0,3}(?:hold|conclude|find|answer|declare|clarify)\b"
    r"|\bwe\s+are\s+(?:\w+\s+){0,4}(?:view|opinion)\b|\bin\s+our\s+(?:\w+\s+)?(?:view|opinion)\b"
    r"|\b(?:reference|question|issue)\b.{0,40}\b(?:is|are|stands?)\s+answered\b"
    r"|\bin\s+view\s+of\s+the\s+(?:above|aforesaid|foregoing)\b|\bit\s+is\s+(?:hereby\s+)?held\b"
    r"|\bfor\s+the\s+(?:above|aforesaid|foregoing)\s+reasons\b|\bin\s+conclusion\b"
    r"|\bis\s+(?:accordingly\s+)?declared\b",
    re.I,
)
COMMON = set(
    "the a an of to in on for and or is are was were be been by with that this it its as at from"
    " not no we our which who whom has have had would could may can shall should such any under"
    " section act code court case view held hold".split()
)

# The CNR and the claim, to the sentences that are closest to the claim
FindConclusions = Callable[[str, str], list[str]]


def conclusion_finder(engine: Engine, opinions: Opinions) -> FindConclusions:
    @cache  # 50 judgments
    def results(cnr: str) -> tuple[str, ...]:
        with Session(engine) as session:
            rows = session.execute(
                select(Paragraph.position, Paragraph.text)
                .join(Judgment, Judgment.id == Paragraph.judgment_id)
                .where(Judgment.cnr == cnr, Paragraph.section_type == SectionType.JUDGMENT)
                .order_by(Paragraph.position)
            ).all()
        found = []
        for position, text in rows:
            opinion = opinions.find(cnr, position)
            if opinion and not opinion.is_the_courts:
                continue
            for start, end in sentence_spans(text):
                sentence = " ".join(text[start:end].split())
                if RESULT.search(sentence) and not is_argument(text, start):
                    found.append(_shortened(sentence))
        return tuple(found)

    return lambda cnr, claim: closest(claim, results(cnr))


def closest(claim: str, sentences: tuple[str, ...]) -> list[str]:
    """The sentences that share the most words with the claim. For equal ones, the later one."""
    wanted = _content(claim)
    scored = [(len(wanted & _content(s)), place, s) for place, s in enumerate(sentences)]
    best = sorted((item for item in scored if item[0] > 1), reverse=True)[:MAX_SENTENCES]
    return [sentence for _, _, sentence in best]


def _content(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {word.removesuffix("s") for word in words if word not in COMMON and len(word) > 1}


def _shortened(sentence: str) -> str:
    """Keeps the end, where the result usually is."""
    words = sentence.split()
    return sentence if len(words) <= MAX_WORDS else "… " + " ".join(words[-MAX_WORDS:])

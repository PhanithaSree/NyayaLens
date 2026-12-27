"""The court's own conclusions in a judgment: for the evidence, and for the AI check of a claim.

A search finds what is close to the question, and that is often not the result. So a question
that names a case also gets the final paragraphs where the court of that case states its result.

A true quote can still mislead when the court decided the opposite a paragraph later. So the
check also gets the sentences where the court of the same judgment states its result.
"""

import re
from collections.abc import Callable, Sequence
from dataclasses import replace
from functools import cache

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.answer.arguments import is_argument
from app.answer.opinions import Opinions
from app.answer.sentences import sentence_spans
from app.answer.verify import in_quotation
from app.db.models import Judgment, Paragraph, SectionType
from app.retrieval.sources import ParagraphSource

MAX_SENTENCES = 2  # For each claim
MAX_WORDS = 90  # Of one sentence
RESULT = re.compile(
    r"\bwe\s+(?:\w+\s+){0,3}(?:hold|conclude|find|answer|declare|clarify)\b"
    r"|\bwe\s+are\s+(?:\w+\s+){0,4}(?:view|opinion)\b|\bin\s+our\s+(?:\w+\s+)?(?:view|opinion)\b"
    r"|\b(?:reference|question|issue)s?\b.{0,40}\b(?:is|are|stands?)\s+answered\b"
    r"|\bin\s+view\s+of\s+the\s+(?:above|aforesaid|foregoing)\b|\bit\s+is\s+(?:hereby\s+)?held\b"
    r"|\bfor\s+the\s+(?:above|aforesaid|foregoing)\s+reasons\b|\bin\s+conclusion\b"
    r"|\bis\s+(?:accordingly\s+)?declared\b",
    re.I,
)
# What the court decided about the case, or about the validity of a law
OUTCOME = re.compile(
    r"\b(?:appeals?|petitions?|applications?|references?|judg(?:e)?ments?|orders?|convictions?"
    r"|sentences?|suits?|complaint|amendment|act|rules?|sections?|articles?|parts?|provisions?)\b"
    r"[^;]{0,200}\b(?:is|are|be|stands?|shall|will|cannot)\b"  # Not "was": that is history
    r"[^;]{0,80}(?<![\w-])(?:allowed|dismissed|upheld|affirmed|confirmed|quashed|set\s+aside|restored"
    r"|disposed\s+of|sustained|remitted|remanded|struck\s+down|void|non[\s-]est|ultra\s+vires|invalid|valid"
    r"|unconstitutional|constitutionally\s+infirm|inoperative|operative|no\s+application)\b"
    r"|\b(?:appeals?|petitions?)\s+(?:\w+\s+){0,2}(?:succeeds?|fails?)\b"
    r"|\bwe\s+(?:\w+\s+){0,2}(?:allow|dismiss|uphold|affirm|confirm|quash|set\s+aside|restore"
    r"|direct|order|propose|refer|deem\s+it\s+appropriate)\b"
    r"|\b(?:leads?|come)\s+to\s+the\s+(?:result|conclusion)\b",
    re.I,
)
ROUTINE = re.compile(
    r"\bpending\s+(?:interlocutory\s+)?(?:applications?|IAs?)\b|\border\s+as\s+to\s+costs\b"
    r"|\b(?:the\s+)?registry\b|\bappreciation\b|\bleave\s+granted\b",
    re.I,
)
# "It was observed as follows:" and then text without quotation marks, as our copies often have
OPENS_A_QUOTE = re.compile(
    r"(?:\bas\s+(?:follows|under)|\bthus|\bthat|\bobserved|\bheld|\breads?|\bstates?|\bsays?)\s*[:;][\s–-]",
    re.I,
)
# A numbered paragraph inside this one is of another case or a law, also after its quotation marks
INNER_NUMBER = re.compile(r"\n\s*[“‘\"]?\d{1,3}\.\s")
END_PART = 0.15  # Of the court's paragraphs: how far back the final conclusions may be
END_LEAST = 8  # But at least this many paragraphs
MAX_PARAGRAPHS = 4
MAX_CONCLUSION_TOKENS = 1000  # Of about 4,000 for all evidence, also for two named cases
COMMON = set(
    "the a an of to in on for and or is are was were be been by with that this it its as at from"
    " not no we our which who whom has have had would could may can shall should such any under"
    " section act code court case view held hold".split()
)

CountTokens = Callable[[str], int]
# The CNR and the claim, to the sentences that are closest to the claim
FindConclusions = Callable[[str, str], list[str]]


def conclusion_finder(engine: Engine, opinions: Opinions) -> FindConclusions:
    @cache  # 50 judgments
    def results(cnr: str) -> tuple[str, ...]:
        found = []
        for paragraph in read_court_paragraphs(engine, opinions, cnr):
            text = paragraph.text
            for start, end in sentence_spans(text):
                sentence = " ".join(text[start:end].split())
                if RESULT.search(sentence) and _is_result(text, start, end):
                    found.append(_shortened(sentence))
        return tuple(found)

    return lambda cnr, claim: closest(claim, results(cnr))


def read_court_paragraphs(engine: Engine, opinions: Opinions, cnr: str) -> list[ParagraphSource]:
    """The judgment without the separate opinions, in order."""
    with Session(engine) as session:
        rows = session.scalars(
            select(Paragraph)
            .join(Judgment, Judgment.id == Paragraph.judgment_id)
            .where(Judgment.cnr == cnr, Paragraph.section_type == SectionType.JUDGMENT)
            .order_by(Paragraph.position)
        ).all()
    found = []
    for row in rows:
        opinion = opinions.find(cnr, row.position)
        if opinion is None or opinion.is_the_courts:
            found.append(
                ParagraphSource(
                    paragraph_id=row.id,
                    position=row.position,
                    detected_number=row.paragraph_number,
                    page_start=row.page_start,
                    page_end=row.page_end,
                    text=row.text,
                    char_start=0,
                    char_end=len(row.text),
                )
            )
    return found


def final_conclusions(
    paragraphs: Sequence[ParagraphSource], count_tokens: CountTokens, max_tokens: int
) -> list[ParagraphSource]:
    """The last paragraphs in which the court states its result, in the order of the judgment.

    It looks from the end backwards. Of a long paragraph, only the part around the last such
    sentence is taken.
    """
    end = max(END_LEAST, round(END_PART * len(paragraphs)))
    chosen: list[ParagraphSource] = []
    left = max_tokens
    for paragraph in reversed(paragraphs[-end:]):
        text = paragraph.text
        spans = sentence_spans(text)
        results = [n for n, (a, b) in enumerate(spans) if _is_result(text, a, b)]
        if not results:
            continue
        first, last = results[-1], results[-1]
        limit = min(left, max_tokens // 2)  # So that one paragraph never takes everything
        if count_tokens(text[slice(*spans[last])]) > limit:
            continue

        def fits(a: int, b: int) -> bool:
            return count_tokens(text[spans[a][0] : spans[b][1]]) <= limit  # noqa: B023

        while last + 1 < len(spans) and fits(first, last + 1):
            last += 1
        while first > 0 and fits(first - 1, last):
            first -= 1
        # From the start of the text, the number is recognised and left out of the model's copy
        start = 0 if first == 0 else spans[first][0]
        chosen.append(replace(paragraph, char_start=start, char_end=spans[last][1]))
        left -= count_tokens(text[start : spans[last][1]])
        if len(chosen) == MAX_PARAGRAPHS:
            break
    return chosen[::-1]


def _is_result(text: str, start: int, end: int) -> bool:
    """Does the court itself state a result in this sentence? In doubt, no."""
    sentence = text[start:end]
    # "Whether the Act is void", "if it is void" and "that would make it void" are not results
    outcome = OUTCOME.search(sentence)
    if outcome and re.search(r"\b(?:if|whether|would)\b", sentence[: outcome.end()], re.I):
        outcome = None
    found = RESULT.search(sentence) or outcome
    if found is None or ROUTINE.search(sentence) or INNER_NUMBER.search(text, 0, start):
        return False
    opened = list(OPENS_A_QUOTE.finditer(text, 0, start))
    if opened and not re.search('[”"]', text[opened[-1].end() : start]):
        return False
    return not in_quotation(text, start + found.start()) and not is_argument(text, start)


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

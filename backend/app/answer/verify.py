"""The citation check. Plain code decides, never the model.

It proves that a quote is really in the judgment. It does not prove that the quote supports the
claim. Reasons can reach the page, so they must not contain judgment text.
"""

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from app.answer.arguments import is_argument, reports_an_argument
from app.answer.evidence import Evidence, EvidenceParagraph, ParagraphNumbers
from app.answer.schemas import (
    ModelAnswer,
    ModelClaim,
    ModelQuote,
    RemovedClaim,
    ShownClaim,
    ShownQuote,
    Speaker,
)
from app.embedding.store import text_checksum
from app.retrieval.sources import JudgmentSource

MIN_QUOTE_WORDS = 5
SAME_WORDS = 0.75  # Two points with this share of equal words say the same
NEGATIONS = {"not", "no", "never", "cannot", "without", "nor", "neither"}
# Hyphens, dashes and the minus sign, which look alike. "\\-" is the normal hyphen.
DASHES = "\\-\u2010\u2011\u2012\u2013\u2014\u2015\u2212"
SPEAKER_NOTES = {
    Speaker.COURT: "The judges' own reasoning",
    Speaker.PARTY: "A party's argument, not the court's decision",
    Speaker.EARLIER_CASE: "Relying on an earlier decision",
    Speaker.UNCLEAR: "Speaker unclear",
}
MAY_BE_EARLIER = "May come from an earlier decision (found by code). The AI said: "
NOT_VERIFIED = "(identified by AI, not verified)"

# Reads the paragraph's text again from the database. None: it does not exist.
ReadParagraph = Callable[[str, int], str | None]

NUMBER_OR_PAGE = re.compile(
    r"\b(?:paragraphs?|paras?|pages?|pg|pp?\.)\s*\.?\s*(?:nos?\.?|numbers?)?\s*[(\[]?\d|¶", re.I
)
CITATION = re.compile(
    r"\bAIR\s+\d{4}|\bINSC\b|\b(?:SCC|SCR|S\.C\.R|S\.C\.C)\b|\[\d{4}\]\s*\d|https?:|www\.", re.I
)
THE_USER = re.compile(r"\b(?:you|your|yours|yourself)\b", re.I)
SAYS = (
    r"(?:held|holds|hold|ruled|rules|decided|decides|found|finds|concluded|concludes|said|says"
    r"|observed|observes|stated|states|directed|clarified|affirmed|rejected|accepted)"
)
# "High Court" and "trial court" are other courts, so a judge may report what they found
AS_THE_COURT = re.compile(
    r"(?<!high )(?<!trial )(?<!sessions )(?<!district )(?<!family )(?<!appellate )"
    rf"\b(?:court|bench|majority|judgment)\b(?:\s+\w+){{0,3}}?\s+{SAYS}\b"
    r"|\bit\s+(?:was|is|has\s+been)\s+(?:held|ruled|decided)\b"
    r"|\b(?:according\s+to|opinion\s+of|view\s+of)\s+the\s+(?:supreme\s+)?(?:court|majority|bench)\b"
    r"|\bthe\s+(?:supreme\s+)?court['’]s\b",
    re.I,
)
AS_ONE_JUDGE = re.compile(r"\b(?:(?<!trial )[Jj]udge|Justice [A-Z]\w*|opinion|[Dd]issent\w*)\b")
# Only for judgments in the label file. "A trial judge may ask" and "both judges" are fine
ONE_JUDGE = re.compile(
    r"\bone\s+(?:of\s+the\s+)?(?:\w+\s+)?judges?\b|\bone\s+(?:member|opinion)\s+of\s+the\s+(?:court|bench)\b"
    r"|(?<!trial )\bjudge\s+was\s+of\s+the\s+(?:opinion|view)\b"
    r"|\bdissenting\s+(?:judge|opinion|view)\b|\bseparate\s+opinion\b",
    re.I,
)


@dataclass(frozen=True)
class Verified:
    kept: list[ShownClaim]
    removed: list[RemovedClaim]


def verify(
    answer: ModelAnswer,
    question: str,
    evidence: Sequence[Evidence],
    read_paragraph: ReadParagraph,
    numbers: ParagraphNumbers,
    only: frozenset[str] = frozenset(),
) -> Verified:
    """Every claim must pass every check. One failed quote removes the whole claim.

    `only` holds the CNRs of the cases that the question names. Empty: every judgment is allowed.
    """
    sent = {item.id: item for item in evidence}
    kept, removed = [], []
    for claim in answer.claims:
        reasons: list[str] = []
        found: list[tuple[ModelQuote, Evidence, FoundQuote]] = []
        for quote in claim.quotes:
            item = sent.get(quote.evidence_id)
            if item is None:
                reasons.append(f"{quote.evidence_id[:20]!r} is not an ID of the evidence sent")
                continue
            if only and item.judgment.cnr not in only:
                reasons.append("The quote is from another case than the question names")
                continue
            if len(clean_quote(quote.quote).split()) < MIN_QUOTE_WORDS:
                reasons.append(f"A quote needs at least {MIN_QUOTE_WORDS} words")
                continue
            place = find_quote(quote.quote, item)
            if place is None:
                reasons.append(f"The quote is not word for word inside one paragraph of {item.id}")
                continue
            source = place.paragraph.source
            stored = read_paragraph(item.judgment.cnr, source.position)
            if stored is None or stored != source.text:
                reasons.append(f"The paragraph of {item.id} is not in the database")
                continue
            found.append((quote, item, place))
        if not claim.quotes:
            reasons.append("The claim has no quote")
        reasons += check_wording(
            claim.claim, question, [(e.judgment, f.paragraph) for _, e, f in found]
        )
        reasons += check_speakers(claim, [f.paragraph for _, _, f in found])
        if any(is_argument(f.paragraph.source.text, f.start) for _, _, f in found):
            reasons.append("The quote is a lawyer's argument, as its words show")
        if reasons:
            unique = list(dict.fromkeys(reasons))
            removed.append(RemovedClaim(claim=claim.claim, reasons=unique))
        else:
            shown = [_show(*parts, numbers) for parts in found]
            kept.append(ShownClaim(claim=claim.claim.strip(), direct=claim.direct, quotes=shown))
    return Verified(kept, removed)


def clean_quote(quote: str) -> str:
    """Without the marks a model likes to put around a quote. Marks in the middle stay."""
    edge = r"(?:[\s\"“”…]|\.{3,})+"
    return re.sub(rf"^{edge}|{edge}$", "", quote)


@dataclass(frozen=True)
class FoundQuote:
    paragraph: EvidenceParagraph
    text: str  # As stored, with line breaks as spaces
    start: int  # In the whole stored paragraph


def find_quote(quote: str, evidence: Evidence) -> FoundQuote | None:
    """The paragraph with this quote, and the quote exactly as stored.

    Only letter case, spaces and the shape of quotation marks and dashes may differ, and
    a space after a hyphen. Whole words
    only, so that "able to pay the debt" is not found in "unable to pay the debt".
    """
    quote = clean_quote(quote)
    if not quote:
        return None
    # The stored text can have a space after a hyphen, from a line break: "non- application"
    quote = re.sub(rf"(?<=[{DASHES}])\s+", "", quote)
    pattern = ""
    for part in re.findall(r"\s+|.", quote):
        if part.isspace():
            pattern += r"\s+"
        elif part in "'’‘`´":
            pattern += "['’‘`´]"
        elif part in '"“”„':
            pattern += '["“”„]'
        elif part in DASHES:
            pattern += rf"[{DASHES}]\s*"
        else:
            pattern += re.escape(part)
    start = r"(?<!\w)" if quote[0].isalnum() else ""
    end = r"(?!\w)" if quote[-1].isalnum() else ""
    for paragraph in evidence.paragraphs:
        if match := re.search(start + pattern + end, paragraph.model_text, re.I):
            # The model's text can be shorter at the start: a chunk's part, without the number
            offset = paragraph.source.char_end - len(paragraph.model_text)
            return FoundQuote(paragraph, " ".join(match.group().split()), offset + match.start())
    return None


# "This Court further observed that", "it was held that", "in the case of", "(supra)", a report
EARLIER_WORDS = re.compile(
    r"\bthis court,?(?:\s+(?:has|had|have|also|further|specifically|clearly|again|then|and|in"
    r"|thereafter|while|\w+ly)){0,4}\s+(?:observed|held|laid|reiterated|considered|noted|opined)\b"
    r"|\bit\s+(?:is|was|has\s+been)(?:\s+(?:further|also|then|observed|and)){0,3}\s+(?:observed|held)\b"
    r"|\b(?:observed|held)\b[^.]{0,30}\bas\s+(?:under|follows)\b"
    r"|\bin\s+the\s+case\s+of\b|\bsaid\s+(?:decision|judgment)\b|\(supra\)|\bSCC\b|\bAIR\b|\bS\.?C\.?R\b",
    re.I,
)
WORDS_BEFORE = 250  # Characters before the quote that are searched for these words


def may_be_earlier(text: str, start: int) -> bool:
    """Signs that a passage of a paragraph comes from an earlier decision.

    It is inside quotation marks, or words such as "this Court observed" stand before it. A sign
    is not a proof, and some earlier decisions have no sign.
    """
    return in_quotation(text, start) or bool(EARLIER_WORDS.search(text[:start][-WORDS_BEFORE:]))


def in_quotation(text: str, start: int) -> bool:
    before, after = text[:start], text[start:]
    if before.rfind("“") > before.rfind("”") or before.count('"') % 2:
        return True
    # The quotation can start in the paragraph before this one
    if not re.search("[“”]", before) and re.match("[^“”]*”", after):
        return True
    # ’ is also an apostrophe, so only one that ends a word closes a quotation
    closing = max((m.start() for m in re.finditer(r"’(?!\w)", before)), default=-1)
    return before.rfind("‘") > closing


def tidy(verified: Verified) -> Verified:
    """The direct answer first, and no point that only repeats an earlier one.

    The model is told both too. Code can order and leave out, but it never rewrites a point.
    """
    kept: list[ShownClaim] = []
    removed = list(verified.removed)
    for claim in sorted(verified.kept, key=lambda claim: not claim.direct):  # Keeps the order else
        if any(_repeats(claim, earlier) for earlier in kept):
            removed.append(
                RemovedClaim(claim=claim.claim, reasons=["The claim repeats an earlier one"])
            )
        else:
            kept.append(claim)
    return Verified(kept, removed)


def _repeats(claim: ShownClaim, earlier: ShownClaim) -> bool:
    def quotes(shown: ShownClaim) -> set[tuple[str, int, str]]:
        return {(quote.cnr, quote.position, quote.quote) for quote in shown.quotes}

    if quotes(claim) <= quotes(earlier):  # Every point needs a quote of its own
        return True
    first, second = (set(re.findall(r"\w+", c.claim.lower())) for c in (claim, earlier))
    # "Within 30 days" does not repeat "within 60 days", and "is" does not repeat "is not"
    if any(word.isdigit() or word in NEGATIONS for word in first ^ second):
        return False
    return len(first & second) >= SAME_WORDS * len(first | second)


def check_wording(
    claim: str, question: str, cited: Sequence[tuple[JudgmentSource, EvidenceParagraph]]
) -> list[str]:
    """The model may not write what only the database knows."""
    reasons = []
    if not claim.strip():
        reasons.append("The claim is empty")
    if NUMBER_OR_PAGE.search(claim):
        reasons.append("The claim contains a paragraph or page number")
    if CITATION.search(claim):
        reasons.append("The claim contains a citation or a link")
    if THE_USER.search(claim):
        reasons.append("The claim speaks about the user's own case. State the general rule only")
    texts = [paragraph.source.text for _, paragraph in cited]
    for name in case_names(claim) + short_names(claim, texts):
        if not cited or not all(
            _names(name, question) and _names(name, judgment.title) for judgment, _ in cited
        ):
            reasons.append(
                "The claim names a case that is not both in the question and the cited judgment"
            )
            break
    return reasons


def check_speakers(claim: ModelClaim, paragraphs: Sequence[EvidenceParagraph]) -> list[str]:
    """No party's argument at all. A separate opinion must be worded as one, and stand alone."""
    reasons = []
    as_the_court = AS_THE_COURT.search(claim.claim)
    if any(quote.speaker == Speaker.PARTY for quote in claim.quotes):
        reasons.append("The quote is a party's argument, not the court's answer")
    if reports_an_argument(claim.claim):
        reasons.append("The claim only reports an argument, which is not an answer")
    separate = [p.opinion for p in paragraphs if p.opinion and not p.opinion.is_the_courts]
    if separate:
        if len(separate) != len(paragraphs) or len(set(separate)) > 1:
            reasons.append("The claim mixes a separate opinion with other evidence")
        if as_the_court or not AS_ONE_JUDGE.search(claim.claim):
            reasons.append(
                "A separate opinion must be worded as the opinion of one judge, not of the court"
            )
    elif ONE_JUDGE.search(claim.claim):
        reasons.append("The claim speaks of one judge, but this is the opinion of the whole court")
    return reasons


# --- Case names ---

_WORD = r"[A-Z][\w&'’()@-]*(?:\.[A-Z])*\.?"
_SIDE = rf"{_WORD}(?:\s+(?:(?:of|and|the|&|@)\s+)*{_WORD})*"
VERSUS = re.compile(rf"({_SIDE})\s+(?:v|vs|versus|V|VS|VERSUS)\.?\s+({_SIDE})")
NAMED_CASE = re.compile(rf"({_SIDE})\s+(?:case|judgment|decision|ruling)\b")
# Words that do not tell one case from another
COMMON = set(
    "a an the in of and or as per by under see also this that these those its it our versus vs v"
    " supreme high court courts constitution constitutional bench division full larger single"
    " apex trial sessions family district appellate three-judge two-judge three two five"
    " judge judges majority final earlier later same such each any no every both if when where"
    " while"
    " ltd limited pvt private m/s anr ors another others however thus therefore"
    " magistrate state government registrar president governor arbitrator commission commissioner"
    " board corporation employer authority minister union council collector railway police"
    " indian india act code criminal civil arbitral arbitration tribunal tax tender bail".split()
)


def case_names(text: str) -> list[str]:
    """Names such as "A v. B" and "the Skill Lotto case"."""
    names = [f"{match[1]} {match[2]}" for match in VERSUS.finditer(text)]
    names += [match[1] for match in NAMED_CASE.finditer(text) if _name_words(match[1])]
    return names


def short_names(claim: str, texts: Sequence[str]) -> list[str]:
    """Names such as "Rina Devi", when a cited paragraph mentions "Union of India v. Rina Devi"."""
    sides = {side for text in texts for match in VERSUS.finditer(text) for side in match.groups()}
    return [side for side in sorted(sides) if len(_name_words(side)) > 1 and side in claim]


def _name_words(text: str) -> set[str]:
    words = (word.strip(".,;:()'’\"“”?!") for word in re.split(r"[\s/]+", text))
    words = {re.sub(r"['’]s$", "", word).replace(".", "").lower() for word in words}
    return {word for word in words if len(word) > 1 and word not in COMMON}


def _names(name: str, text: str) -> bool:
    """Is every telling word of the name in the text, or its initials, as ONGC in a title?"""
    wanted = _name_words(name)
    words = [w for w in re.findall(r"[a-z]+", text.lower()) if w not in {"and", "of", "the"}]
    initials = "".join(word[0] for word in words)
    present = _name_words(text) | set(words)
    return bool(wanted) and all(
        word in present or (3 <= len(word) <= 6 and word in initials) for word in wanted
    )


def _show(
    quote: ModelQuote,
    item: Evidence,
    found: FoundQuote,
    numbers: ParagraphNumbers,
) -> ShownQuote:
    paragraph = found.paragraph
    judgment, source = item.judgment, paragraph.source
    note = SPEAKER_NOTES[quote.speaker]
    if quote.speaker in (Speaker.COURT, Speaker.UNCLEAR) and may_be_earlier(
        source.text, found.start
    ):
        note = f"{MAY_BE_EARLIER}{note[0].lower()}{note[1:]}"
    return ShownQuote(
        evidence_id=item.id,
        quote=found.text,
        speaker=quote.speaker,
        speaker_note=f"{note} {NOT_VERIFIED}",
        opinion_label=paragraph.opinion.label if paragraph.opinion else None,
        cnr=judgment.cnr,
        position=source.position,
        judgment_title=judgment.title,
        citation=judgment.neutral_citation or judgment.scr_citation,
        decision_date=judgment.decision_date,
        source_url=judgment.source_url,
        pdf_page=source.page_start,
        pdf_page_end=source.page_end,
        paragraph_number=numbers.number(judgment, source, text_checksum(source.text)),
    )

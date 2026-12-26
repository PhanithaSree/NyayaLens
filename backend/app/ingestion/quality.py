"""Checks a parsed judgment before it is saved."""

import re
from collections.abc import Collection

from app.db.models import SectionType
from app.ingestion.parser import ParsedJudgment
from app.ingestion.pdf_text import Line

MIN_JUDGMENT_WORDS = 30
MIN_PAGE_WORDS = 20
MAX_UNREADABLE_SHARE = 0.001
MIN_TITLE_MATCH = 0.6
# Words that appear in most titles, so they do not show that the right PDF was read.
COMMON_TITLE_WORDS = set("versus and the others ors anr another etc state union india".split())


class QualityError(Exception):
    """The text is not good enough to cite."""


def check_quality(
    pages: list[list[Line]],
    parsed: ParsedJudgment,
    title: str,
    unreadable_pages: Collection[int] = (),
) -> list[str]:
    """Raises an error for unusable text. Returns warnings for things a person should check."""
    text = "\n".join(line.text for page in pages for line in page)
    unreadable = len(re.findall("[\ufffd\ue000-\uf8ff]", text))
    if unreadable > MAX_UNREADABLE_SHARE * len(text):
        raise QualityError(f"{unreadable} unreadable characters")

    court_words = sum(
        len(p.text.split()) for p in parsed.paragraphs if p.section_type == SectionType.JUDGMENT
    )
    if court_words < MIN_JUDGMENT_WORDS:
        raise QualityError(f"only {court_words} words in the judgment")

    match = _title_match(title, pages)
    if match < MIN_TITLE_MATCH:
        raise QualityError(f"title does not match the PDF ({match:.0%} of words found)")

    warnings = list(parsed.warnings)
    for number, page in enumerate(pages, start=1):
        if number in unreadable_pages:
            warnings.append(f"page {number} has a picture or drawn text that cannot be read")
        elif sum(len(line.text.split()) for line in page if len(line.text) > 1) < MIN_PAGE_WORDS:
            warnings.append(f"page {number} has almost no text")
    return warnings


def _title_match(title: str, pages: list[list[Line]]) -> float:
    def words(text: str) -> set[str]:
        return set(re.findall(r"[a-z]{3,}", text.lower())) - COMMON_TITLE_WORDS

    expected = words(title)
    if not expected:
        return 1
    first_pages = " ".join(line.text for page in pages[:2] for line in page)
    return len(expected & words(first_pages)) / len(expected)

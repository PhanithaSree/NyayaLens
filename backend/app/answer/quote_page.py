"""The PDF page on which a quote starts, read from our copy of the PDF. Never guessed.

The database only knows the first and last page of a whole paragraph. This runs after all checks
and changes nothing in them.
"""

import hashlib
import logging
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path

import pypdfium2 as pdfium
from sqlalchemy.exc import SQLAlchemyError

from app.answer.schemas import Answer, ShownClaim, ShownQuote

# The parts of the ingestion, so that both see the same text. The ingestion itself is frozen
from app.ingestion.parser import (
    ParseError,
    _most_common,
    _remove_page_furniture,
    _separate_footnotes,
)
from app.ingestion.pdf_text import Line, _page_lines

logger = logging.getLogger(__name__)
KEPT_RANGES = 64
NEARBY = 3  # Pages before and after, because the page header is recognised by comparing pages

# The body lines of a judgment from one page to another. None: no PDF, or not the one we ingested
ReadLines = Callable[[str, int, int], list[Line] | None]


def add_quote_pages(answer: Answer, read_lines: ReadLines) -> Answer:
    claims: list[ShownClaim] = []
    for claim in answer.claims:
        quotes = [
            quote.model_copy(update={"quote_page": quote_page(quote, read_lines)})
            for quote in claim.quotes
        ]
        claims.append(claim.model_copy(update={"quotes": quotes}))
    return answer.model_copy(update={"claims": claims})


def quote_page(quote: ShownQuote, read_lines: ReadLines) -> int | None:
    if quote.pdf_page == quote.pdf_page_end:
        return quote.pdf_page
    lines = read_lines(quote.cnr, quote.pdf_page, quote.pdf_page_end)
    return None if lines is None else find_page(quote.quote, lines)


def find_page(quote: str, lines: list[Line]) -> int | None:
    """None if the quote is not found, or starts on more than one of these pages."""
    letters, pages = "", []
    for line in lines:
        text = _letters(line.text)
        letters += text
        pages += [line.page] * len(text)
    wanted = _letters(quote)
    if not wanted:
        return None
    found, start = set(), letters.find(wanted)
    while start >= 0:
        found.add(pages[start])
        start = letters.find(wanted, start + 1)
    return found.pop() if len(found) == 1 else None


def _letters(text: str) -> str:
    """Only letters and digits: line breaks change spaces and hyphens, never these."""
    return "".join(character for character in text.lower() if character.isalnum())


def pdf_lines(find_pdf: Callable[[str], tuple[Path, str] | None]) -> ReadLines:
    """Reads the same lines as the ingestion: no page headers, margin letters or footnotes."""

    @lru_cache(maxsize=KEPT_RANGES)
    def read(cnr: str, first: int, last: int) -> list[Line] | None:
        try:
            found = find_pdf(cnr)
            if found is None:
                return None
            path, checksum = found
            content = path.read_bytes()
            if hashlib.sha256(content).hexdigest() != checksum:
                return None
            pages = _read_pages(content, first - NEARBY, last + NEARBY)
            body_size = _most_common(line.size for page in pages for line in page)
            body, _ = _separate_footnotes(_remove_page_furniture(pages), body_size)
        except (OSError, SQLAlchemyError, pdfium.PdfiumError, ParseError, ValueError) as error:
            # Without the page, the answer is still good, so no error here may stop it
            logger.warning("no exact quote pages for %s: %s", cnr, type(error).__name__)
            return None
        return [line for line in body if first <= line.page <= last]

    return read


def _read_pages(content: bytes, first: int, last: int) -> list[list[Line]]:
    document = pdfium.PdfDocument(content)
    try:
        numbers = range(max(first, 1), min(last, len(document)) + 1)
        return [_page_lines(document, number - 1) for number in numbers]
    finally:
        document.close()

"""The page on which a quote starts, on a small PDF made here."""

import hashlib

import pytest
from test_answer import FULL, GOOD_REPLY, FakeModel, make_flow
from test_ingestion import make_pdf

from app.answer.quote_page import add_quote_pages, find_page, pdf_lines
from app.ingestion.pdf_text import Line


def line(page: int, y: float, text: str) -> Line:
    return Line(page=page, x=100, y=y, size=12, text=text)


def test_the_quote_can_cross_pages_and_words_can_be_split():
    lines = [line(3, 100, "The tenant is bound to pay the sub-"), line(4, 700, "stantial rent.")]
    assert find_page("bound to pay the sub- stantial rent", lines) == 3
    assert find_page("“Stantial  rent.”", lines) == 4


@pytest.mark.parametrize("quote", ["The rent is due.", "He never paid.", "…"])
def test_a_page_is_never_guessed(quote):
    # The first is on two pages, the second on none, the third has no letters
    lines = [line(3, 100, "The rent is due."), line(4, 700, "The rent is due.")]
    assert find_page(quote, lines) is None


@pytest.fixture
def pdf(tmp_path):
    def page(number, *texts):
        rows = [line(number, 640 - 14 * i, text) for i, text in enumerate(texts)]
        return [line(number, 700, f"HEADER {number}"), *rows]

    content = make_pdf(
        [
            page(1, "First words.", "More words."),
            page(2, "The rent is", "due on the"),
            page(3, "first day.", "The end."),
        ]
    )
    path = tmp_path / "a.pdf"
    path.write_bytes(content)
    return path, hashlib.sha256(content).hexdigest()


def test_it_reads_the_pdf_without_the_page_headers(pdf):
    lines = pdf_lines(lambda cnr: pdf)("X", 2, 3)
    assert {item.page for item in lines} == {2, 3}
    assert not any("HEADER" in item.text for item in lines)
    assert find_page("due on the first day", lines) == 2


def test_a_missing_or_changed_pdf_gives_no_page(pdf, tmp_path):
    path, _ = pdf
    for found in (None, (path, "0" * 64), (tmp_path / "none.pdf", "0" * 64)):
        assert pdf_lines(lambda cnr, found=found: found)("X", 1, 3) is None


def test_only_the_page_is_added_to_an_answer(tmp_path):
    answer = make_flow(tmp_path, FakeModel(GOOD_REPLY, FULL)).run("Must a tenant pay rent?")
    quote = answer.claims[0].quotes[0]
    long = quote.model_copy(update={"pdf_page": 2, "pdf_page_end": 5})
    claim = answer.claims[0].model_copy(update={"quotes": [long]})
    answer = answer.model_copy(update={"claims": [claim]})

    def pages(read_lines):
        changed = add_quote_pages(answer, read_lines)
        [shown] = changed.claims[0].quotes
        assert shown.model_copy(update={"quote_page": None}) == long
        return shown.quote_page

    assert pages(lambda cnr, first, last: [line(4, 100, long.quote)]) == 4
    assert pages(lambda cnr, first, last: None) is None

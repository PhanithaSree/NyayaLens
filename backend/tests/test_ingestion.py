"""Ingestion tests. All text is made up, and nothing uses the internet."""

import ctypes
import hashlib
import urllib.error
from collections.abc import Callable
from datetime import date
from io import BytesIO
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as parquet
import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c
import pytest
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.db.models import Base, Chunk, IngestionStatus, Judgment, Paragraph
from app.db.session import create_db_engine
from app.ingestion import source
from app.ingestion.parser import ParsedJudgment, ParseError, parse_judgment
from app.ingestion.pdf_text import Line, PdfReadError, extract_pages, find_unreadable_pages
from app.ingestion.pipeline import count_stored, run
from app.ingestion.quality import QualityError, check_quality
from app.ingestion.source import ApprovedJudgment, SourceError, download, load_approved_list

# --- Building pages ---

MARGIN, INDENT, STEP, GAP = 157, 185, 13, 19


class PageMaker:
    """Lays out made-up text the way the older printed reports do."""

    def __init__(self) -> None:
        self.pages: list[list[Line]] = []
        self.new_page()

    def new_page(self) -> "PageMaker":
        page = len(self.pages) + 1
        self.pages.append(
            [Line(page, 134, 678, 11, f"{page} SUPREME COURT REPORTS [2020] 1 S.C.R.")]
        )
        self.y = 635 + GAP
        return self

    def add(self, *lines: str, first=MARGIN, rest=MARGIN, size=11, y=None) -> "PageMaker":
        """Adds one block of lines, with a gap above it."""
        self.y = y or self.y - GAP
        for i, text in enumerate(lines):
            if i:
                self.y -= STEP
            x = first if i == 0 else rest
            self.pages[-1].append(Line(len(self.pages), x, self.y, size, text))
        return self

    def para(self, *lines: str) -> "PageMaker":
        """The court's own paragraph: the first line is indented, the rest are not."""
        return self.add(*lines, first=INDENT)

    def quote(self, *lines: str) -> "PageMaker":
        """A quotation: every line is indented."""
        return self.add(*lines, first=INDENT, rest=INDENT)


def old_layout() -> PageMaker:
    pages = PageMaker()
    pages.add("A v. B").add("HELD : 1. The editor's summary of", "the case.")
    pages.add("CIVIL APPELLATE JURISDICTION : Civil Appeal No. 1 of 2020.")
    pages.new_page()
    return pages.add("The Judgment of the Court was delivered by").add("C. D. NAME, J.")


def judgment_rows(parsed: ParsedJudgment) -> list[tuple[str | None, str]]:
    return [(p.number, p.text) for p in parsed.paragraphs if p.section_type == "judgment"]


def numbers(parsed: ParsedJudgment) -> list[str | None]:
    return [number for number, _ in judgment_rows(parsed)]


# --- Parser ---


def test_headnote_judgment_and_closing_text_are_separated():
    pages = old_layout().para("1. The appeal concerns", "a contract.").para("2. It is", "allowed.")
    pages.add("E. Editor Appeal allowed.", size=8)

    parsed = parse_judgment(pages.pages)

    assert judgment_rows(parsed) == [
        ("1", "1. The appeal concerns a contract."),
        ("2", "2. It is allowed."),
    ]
    sections = {p.text: str(p.section_type) for p in parsed.paragraphs}
    assert sections["HELD : 1. The editor's summary of the case."] == "headnote"
    assert sections["CIVIL APPELLATE JURISDICTION : Civil Appeal No. 1 of 2020."] == "other"
    assert sections["C. D. NAME, J."] == "other"
    assert sections["E. Editor Appeal allowed."] == "other"
    assert not any("SUPREME COURT REPORTS" in text for text in sections)
    assert parsed.warnings == []


@pytest.mark.parametrize("heading", ["Judgment", "Order", "JUDGMENT"])
def test_newer_layout_with_numbers_left_of_the_text(heading):
    pages = PageMaker()
    pages.add("Headnotes†").add("Held: a summary.")
    pages.add("Judgment / Order of the Supreme Court").add(heading).add("C. D. Name, J.")
    for n in range(1, 4):
        pages.add(f"{n}. Paragraph {n} starts here", "and ends here.", first=MARGIN - 24)
    pages.add("3.1 A sub-paragraph starts", "and ends.", first=MARGIN, rest=INDENT)
    pages.add("Result of the case: Appeal allowed.").add(
        "†Headnotes prepared by: E. Editor", size=9
    )

    parsed = parse_judgment(pages.pages)

    assert numbers(parsed) == ["1", "2", "3", "3.1"]
    assert parsed.paragraphs[-2].section_type == "other"  # Result of the case


@pytest.mark.parametrize("verb", ["passed", "delivered"])
def test_orders_of_the_court_are_recognised(verb):
    pages = PageMaker().add("A v. B").add(f"The Order of the Court was {verb} by")
    pages.add("C. D. NAME, J.").para("1. Leave is", "granted.").para("2. The appeal", "fails.")
    assert numbers(parse_judgment(pages.pages)) == ["1", "2"]


@pytest.mark.parametrize(
    "sentence",
    [
        "The following Order of the Court was passed:",
        "The following Judgment of the Court was delivered :",
        "The following Order and Judgment of the Court were delivered:",
        "The Judgments/Order of the Court were delivered by",
    ],
)
@pytest.mark.parametrize("heading", ["ORDER*", "O R D E R", "JUDGMENT"])
def test_other_start_sentences_are_recognised(sentence, heading):
    pages = PageMaker().add("HELD : A summary.").add(sentence).add(heading)
    pages.para("1. Leave is", "granted.").para("2. The appeal", "fails.")
    assert numbers(parse_judgment(pages.pages)) == ["1", "2"]


def test_a_sentence_about_a_judgment_is_not_a_start():
    pages = PageMaker().add("The following judgment of the High Court was delivered in 2010.")
    pages.para("1. Some", "text.")
    with pytest.raises(ParseError):
        parse_judgment(pages.pages)


def test_closing_lines_are_recognised_by_their_print_size():
    pages = old_layout().para("1. The appeal", "fails.")
    pages.add("E. Editor Directions issued.", "(Assisted by : F. Helper)", size=8)
    assert judgment_rows(parse_judgment(pages.pages)) == [("1", "1. The appeal fails.")]


def test_a_longer_small_print_ending_is_not_taken_for_closing_lines():
    pages = old_layout().para("1. The schedule", "follows.")
    pages.add(*[f"Entry number {n}" for n in range(5)], size=8)
    [(_, text)] = judgment_rows(parse_judgment(pages.pages))
    assert text.endswith("Entry number 4")


def test_two_cases_in_one_pdf_are_refused():
    pages = old_layout().para("1. The first", "case.")
    pages.add("E. v. F.").add("HELD : Another summary.")
    pages.add("The Judgment of the Court was delivered by").add("C. D. NAME, J.")
    pages.para("1. The second", "case.")
    with pytest.raises(ParseError, match="more than one case"):
        parse_judgment(pages.pages)


@pytest.mark.parametrize(("words", "refused"), [(4000, False), (5500, True)])
def test_one_paragraph_holding_almost_everything_is_refused(words, refused):
    pages = old_layout().para("1. " + "word " * words, "ends.").para("2. The appeal", "fails.")
    if refused:
        with pytest.raises(ParseError, match="numbering is not reliable: paragraph 1"):
            parse_judgment(pages.pages)
    else:
        assert numbers(parse_judgment(pages.pages)) == ["1", "2"]


def newer_layout() -> PageMaker:
    pages = PageMaker().add("Headnotes†").add("Held: a summary.")
    return pages.add("Judgment / Order of the Supreme Court").add("Judgment").add("C. D. Name, J.")


def hanging(pages: PageMaker, text: str) -> PageMaker:
    """The court's own paragraph in the newer layout: the number is left of the text."""
    return pages.add(text, "and ends here.", first=MARGIN - 24)


def test_contents_table_without_dots_gives_no_paragraph_numbers():
    pages = newer_layout().add("Table of Contents*")
    for entry in ("1 Preface 3-5", "2 Facts 5-19", "3 Conclusion 20"):
        pages.add(entry, first=MARGIN - 14)
    hanging(pages, "1. The first paragraph, of 27.02.2002")
    hanging(pages, "2. The second paragraph")
    hanging(pages, "3. The third paragraph")

    parsed = parse_judgment(pages.pages)

    assert numbers(parsed) == ["1", "2", "3"]
    assert "2 Facts 5-19" in [p.text for p in parsed.paragraphs if p.section_type == "other"]


def test_quoted_clause_number_does_not_replace_the_courts_next_paragraph():
    pages = newer_layout()
    for n in range(1, 6):
        hanging(pages, f"{n}. Paragraph {n}")
    pages.quote("6.1. All taxes payable", "by the buyer.")
    hanging(pages, "6. Paragraph six")
    pages.add("6.1 A real sub-paragraph", "of the court.", first=MARGIN, rest=INDENT)
    pages.add("6.1.1 A deeper", "one.", first=INDENT, rest=INDENT + 24)

    parsed = parse_judgment(pages.pages)

    assert numbers(parsed) == ["1", "2", "3", "4", "5", "6", "6.1", "6.1.1"]
    assert "All taxes payable" in judgment_rows(parsed)[4][1]


def test_one_line_list_items_do_not_replace_the_courts_paragraphs():
    pages = old_layout().para("1. These provisions", "are challenged:")
    pages.para("1. Section 5").quote("“5. Definitions", "are as follows”")
    pages.para("2. Section 21").quote("“21. Committee", "of creditors”")
    pages.para("2. The Code was", "passed in 2016.").para("3. Leave granted.").para(
        "4. It", "ends."
    )

    parsed = parse_judgment(pages.pages)

    assert numbers(parsed) == ["1", "2", "3", "4"]
    assert judgment_rows(parsed)[1] == ("2", "2. The Code was passed in 2016.")
    assert "2. Section 21" in judgment_rows(parsed)[0][1]


def test_table_rows_do_not_run_into_the_courts_numbers():
    pages = newer_layout()
    for n in range(1, 5):
        hanging(pages, f"{n}. Paragraph {n}")
    for n in range(1, 8):
        pages.add(f"{n} Claim {n} Rs. {n}00/-", first=MARGIN - 21)
    hanging(pages, "5. Paragraph 5")
    hanging(pages, "6. Paragraph 6")

    parsed = parse_judgment(pages.pages)

    assert numbers(parsed) == ["1", "2", "3", "4", "5", "6"]
    assert "7 Claim 7" in judgment_rows(parsed)[3][1]


def test_list_items_printed_like_paragraphs_stay_in_the_list():
    pages = old_layout()
    for n in range(1, 4):
        pages.para(f"{n}. Paragraph {n}", "ends.")
    for n in range(1, 7):
        pages.para(f"{n}. the applicant shall", f"meet condition {n};")
    pages.para("4. The appeal", "is allowed.")

    parsed = parse_judgment(pages.pages)

    assert numbers(parsed) == ["1", "2", "3", "4"]
    assert judgment_rows(parsed)[3] == ("4", "4. The appeal is allowed.")


def test_missing_start_is_an_error_not_a_guess():
    pages = PageMaker().add("HELD : A summary.").para("1. This could be anyone's", "text.")
    with pytest.raises(ParseError, match="Start of the judgment not found"):
        parse_judgment(pages.pages)


def test_quoted_numbers_stay_inside_the_paragraph_that_quotes_them():
    pages = old_layout().para("1. An earlier case", "held:")
    pages.quote("“2. A quoted paragraph", "of that case.").quote(
        "2. Another quoted paragraph", "of it."
    )
    pages.para("2. We agree", "with it.")

    rows = judgment_rows(parse_judgment(pages.pages))

    assert [number for number, _ in rows] == ["1", "2"]
    assert "2. Another quoted paragraph of it." in rows[0][1]
    assert rows[1][1] == "2. We agree with it."


def test_one_line_quotation_cannot_skip_ahead_in_the_numbering():
    pages = old_layout().para("1. An earlier case", "held:").quote("3. We hold as follows:")
    pages.para("2. We agree", "with it.").para("3. The appeal", "fails.")
    assert numbers(parse_judgment(pages.pages)) == ["1", "2", "3"]


def test_numbers_are_never_invented():
    pages = old_layout().para("The facts are", "simple.").para("The appeal", "fails.")
    parsed = parse_judgment(pages.pages)
    assert numbers(parsed) == [None, None]
    assert "no paragraph numbers found" in parsed.warnings


def test_a_missing_number_is_reported():
    pages = old_layout().para("1. First", "point.").para("3. Third", "point.")
    parsed = parse_judgment(pages.pages)
    assert numbers(parsed) == ["1", "3"]
    assert "paragraph number missing before 3" in parsed.warnings


def test_numbering_restarts_only_at_a_separate_opinion():
    pages = old_layout().para("1. First", "point.").para("2. Second", "point.")
    pages.para("1. A list item", "in the text.")
    pages.add("E. F. OTHER, J.").para("1. I agree, but", "for other reasons.")
    rows = judgment_rows(parse_judgment(pages.pages))
    assert [number for number, _ in rows] == ["1", "2", "1"]
    assert "1. A list item in the text." in rows[1][1]
    assert rows[2][1].startswith("1. I agree")


def first_opinion() -> PageMaker:
    return old_layout().para("1. The first", "opinion.").para("2. It", "ends.")


@pytest.mark.parametrize(
    "names",
    [
        ["E. F. OTHER, J.*"],
        ["E. F. OTHER, CJI*"],
        ["E. OTHER, F. THIRD AND G.", "FOURTH, JJ."],
    ],
)
def test_other_forms_of_judges_names_start_an_opinion(names):
    pages = first_opinion().add(*names, first=INDENT)
    pages.para("1. I do not", "agree.").para("2. The appeal", "succeeds.")

    parsed = parse_judgment(pages.pages)

    assert numbers(parsed) == ["1", "2", "1", "2"]
    assert " ".join(names) in [p.text for p in parsed.paragraphs if p.section_type == "other"]


def test_names_split_by_a_gap_are_one_heading():
    pages = first_opinion().add("E. OTHER, F. THIRD,").add("G. H. FOURTH AND I. FIFTH, JJ.")
    pages.add("We agree with", "both opinions.")

    parsed = parse_judgment(pages.pages)

    headings = [p.text for p in parsed.paragraphs if p.section_type == "other"]
    assert "E. OTHER, F. THIRD, G. H. FOURTH AND I. FIFTH, JJ." in headings
    assert judgment_rows(parsed)[-1] == (None, "We agree with both opinions.")


@pytest.mark.parametrize("contents", [["INDEX", "A Introduction"], ["A. Introduction ..... 5"]])
def test_an_opinion_can_start_with_a_contents_list(contents):
    pages = first_opinion().add("E. F. OTHER, J", first=INDENT)
    for entry in contents:
        pages.quote(entry)
    pages.quote("A quotation over", "two indented lines.")
    pages.para("1. I do not", "agree.")

    parsed = parse_judgment(pages.pages)

    assert numbers(parsed)[:2] == ["1", "2"]
    assert numbers(parsed)[-1] == "1"  # Numbering starts again
    assert judgment_rows(parsed)[1] == ("2", "2. It ends.")
    assert contents[0] in [p.text for p in parsed.paragraphs if p.section_type == "other"]


def test_a_quoted_judges_name_does_not_split_but_is_reported():
    pages = old_layout().para("1. The earlier", "case said:").quote("E. F. OTHER, J.*")
    pages.quote("“1. The rule is", "settled.”").para("2. We", "agree.")

    parsed = parse_judgment(pages.pages)

    assert numbers(parsed) == ["1", "2"]
    assert parsed.warnings == [
        "possible separate opinion inside paragraph 1 (page 2)",
        "editor's closing lines not found",
    ]


def test_quoted_order_heading_does_not_start_a_new_part():
    pages = old_layout().para("1. The trial court", "said:").add("ORDER", first=300)
    pages.quote("1. The accused is", "summoned.").para("2. That was", "wrong.")
    assert numbers(parse_judgment(pages.pages)) == ["1", "2"]


def test_sub_numbers_must_follow_their_parent():
    pages = old_layout().para("1. First", "point.").para("1.1 Its first", "part.")
    pages.para("1.2 Its second", "part.").para("4.7 Not in", "sequence.").para(
        "2. Second", "point."
    )
    assert numbers(parse_judgment(pages.pages)) == ["1", "1.1", "1.2", "2"]


def test_heading_is_not_added_to_the_paragraph_above_it():
    pages = old_layout().para("1. First", "point.").add("SUBMISSIONS").para("2. Second", "point.")
    rows = judgment_rows(parse_judgment(pages.pages))
    assert rows == [("1", "1. First point."), (None, "SUBMISSIONS"), ("2", "2. Second point.")]


def test_contents_list_is_not_judgment_text():
    pages = old_layout().add("INDEX*").add("Background ............ 5").para("1. First", "point.")
    pages.quote("“Any person ......... shall", "be liable.”").para("2. Second", "point.")
    rows = judgment_rows(parse_judgment(pages.pages))
    assert [number for number, _ in rows] == ["1", "2"]
    assert "......... shall be liable" in rows[0][1]


def test_paragraph_continues_across_pages_without_headers_or_margin_letters():
    pages = old_layout().para("1. This paragraph starts", "on one page and")
    pages.new_page().add("ends on the next.").para("2. Second", "point.")
    for i, letter in enumerate("ABCDEFGH"):
        pages.pages[-1].append(Line(3, 137, 630 - 72 * i, 11, letter))
    pages.pages[-1].sort(key=lambda line: -line.y)

    first = next(p for p in parse_judgment(pages.pages).paragraphs if p.number == "1")

    assert first.text == "1. This paragraph starts on one page and ends on the next."
    assert (first.page_start, first.page_end) == (2, 3)


def test_footnotes_are_kept_apart_from_the_text():
    pages = old_layout().para("1. A case¹ decided", "this point and")
    pages.add("¹ (2001) 1 SCC 1.", size=9, y=130)
    pages.new_page().add("it still applies.").para("2. Second", "point.")
    parsed = parse_judgment(pages.pages)
    assert judgment_rows(parsed)[0][1] == "1. A case¹ decided this point and it still applies."
    assert parsed.paragraphs[-1].text == "¹ (2001) 1 SCC 1."
    assert parsed.paragraphs[-1].section_type == "other"


def test_judge_name_and_first_paragraph_on_one_line():
    pages = PageMaker().add("A v. B").add("The Judgment of the Court was delivered by")
    pages.add("C. D. NAME, J. 1. Leave granted.", first=INDENT).para("2. The appeal", "fails.")
    assert judgment_rows(parse_judgment(pages.pages))[0] == ("1", "1. Leave granted.")


def test_line_end_hyphen_joins_the_word():
    pages = old_layout().para("1. Under sub-", "section 2 of the Act, 5 -", "6 people came.")
    text = judgment_rows(parse_judgment(pages.pages))[0][1]
    assert text == "1. Under sub-section 2 of the Act, 5 - 6 people came."


# --- Quality checks ---


def good_pages() -> list[list[Line]]:
    pages = old_layout().para("1. " + "word " * 30, "ends.").para("2. " + "word " * 30, "ends.")
    pages.add("E. Editor Appeal allowed.", size=8)
    pages.pages[0].insert(1, Line(1, 157, 650, 11, "ALPHA TRADERS v. BETA MOTORS " + "text " * 20))
    return pages.pages


def test_quality_accepts_good_text():
    pages = good_pages()
    assert check_quality(pages, parse_judgment(pages), "ALPHA TRADERS versus BETA MOTORS") == []


def test_quality_rejects_the_wrong_pdf():
    pages = good_pages()
    with pytest.raises(QualityError, match="title does not match"):
        check_quality(pages, parse_judgment(pages), "GAMMA versus DELTA")


def test_quality_rejects_unreadable_and_very_short_text():
    pages = good_pages()
    parsed = parse_judgment(pages)
    pages[0].append(Line(1, 157, 300, 11, "\ufffd" * 20))
    with pytest.raises(QualityError, match="unreadable"):
        check_quality(pages, parsed, "ALPHA versus BETA")

    short = old_layout().para("1. Leave", "granted.").pages
    with pytest.raises(QualityError, match="only 3 words"):
        check_quality(short, parse_judgment(short), "A versus B")


def test_quality_warns_about_a_page_without_text():
    pages = good_pages()
    parsed = parse_judgment(pages)
    pages.append([Line(3, 134, 678, 11, "3 SUPREME COURT REPORTS")])
    assert check_quality(pages, parsed, "ALPHA versus BETA") == ["page 3 has almost no text"]


def test_quality_names_each_page_that_cannot_be_read_once():
    pages = good_pages()
    parsed = parse_judgment(pages)
    pages.append([Line(3, 134, 678, 11, "3 SUPREME COURT REPORTS")])
    assert check_quality(pages, parsed, "ALPHA versus BETA", [1, 3]) == [
        "page 1 has a picture or drawn text that cannot be read",
        "page 3 has a picture or drawn text that cannot be read",
    ]


# --- Reading real PDF files ---


Draw = Callable[[pdfium.PdfDocument, pdfium.PdfPage], None]


def make_pdf(pages: list[list[Line]], *draw: Draw) -> bytes:
    """The functions in "draw" add pictures or shapes to the first page."""
    document = pdfium.PdfDocument.new()
    for index, lines in enumerate(pages):
        page = document.new_page(612, 792)
        for line in lines:
            item = pdfium_c.FPDFPageObj_NewTextObj(document, b"Helvetica", line.size)
            encoded = ctypes.create_string_buffer((line.text + "\0").encode("utf-16-le"))
            pdfium_c.FPDFText_SetText(item, ctypes.cast(encoded, pdfium_c.FPDF_WIDESTRING))
            pdfium_c.FPDFPageObj_Transform(item, 1, 0, 0, 1, line.x, line.y)
            pdfium_c.FPDFPage_InsertObject(page, item)
        for function in draw if index == 0 else ():
            function(document, page)
        page.gen_content()
    buffer = BytesIO()
    document.save(buffer)
    document.close()
    return buffer.getvalue()


def test_pdf_lines_keep_text_position_and_size(tmp_path):
    path = tmp_path / "a.pdf"
    path.write_bytes(
        make_pdf([[Line(1, 157, 600, 11, "Second line"), Line(1, 185, 620, 9, "First line")]])
    )
    [[first, second]] = extract_pages(path)
    assert (first.text, first.x, first.y, first.size) == ("First line", 185, 620, 9)
    assert (second.text, second.page) == ("Second line", 1)


def test_small_raised_digit_is_kept_as_a_footnote_mark(tmp_path):
    path = tmp_path / "a.pdf"
    path.write_bytes(make_pdf([[Line(1, 100, 600, 11, "held"), Line(1, 122, 604, 6, "2")]]))
    assert [line.text for line in extract_pages(path)[0]] == ["held²"]


def test_damaged_pdf_gives_a_clear_error(tmp_path):
    path = tmp_path / "bad.pdf"
    path.write_bytes(b"%PDF-1.4 not really a pdf")
    with pytest.raises(PdfReadError, match="Cannot open"):
        extract_pages(path)


def picture(left: float, bottom: float, width: float, height: float) -> Draw:
    def draw(document, page):
        image = pdfium.PdfImage.new(document)
        bitmap = pdfium.PdfBitmap.new_native(10, 10, pdfium_c.FPDFBitmap_BGR)
        bitmap.fill_rect((0, 0, 0, 255), 0, 0, 10, 10)
        image.set_bitmap(bitmap)
        image.set_matrix(pdfium.PdfMatrix().scale(width, height).translate(left, bottom))
        page.insert_obj(image)

    return draw


def shapes(left: float, bottom: float, count: int, corners: int) -> Draw:
    """Rows of ten small zigzags. Many corners look like drawn letters, few like table lines."""

    def draw(document, page):
        for number in range(count):
            x, y = left + 20 * (number % 10), bottom + 15 * (number // 10)
            path = pdfium_c.FPDFPageObj_CreateNewPath(x, y)
            for corner in range(1, corners):
                pdfium_c.FPDFPath_LineTo(path, x + corner, y + 10 * (corner % 2))
            pdfium_c.FPDFPath_SetDrawMode(path, pdfium_c.FPDF_FILLMODE_ALTERNATE, True)
            pdfium_c.FPDFPage_InsertObject(page, path)

    return draw


TEXT_BLOCK = [Line(1, 100, 300 + 15 * n, 11, "Readable words in a table row") for n in range(10)]


@pytest.mark.parametrize(
    ("draw", "expected"),
    [
        pytest.param([picture(100, 500, 300, 150)], [1], id="picture of a table"),
        pytest.param([picture(100, 500, 20, 20)], [], id="small mark"),
        pytest.param([picture(90, 290, 200, 170)], [], id="picture behind readable text"),
        pytest.param([shapes(100, 500, 60, 12)], [1], id="drawn letters"),
        pytest.param([shapes(100, 300, 100, 4)], [], id="table lines around readable text"),
        pytest.param([shapes(100, 300, 100, 12)], [], id="shapes behind readable text"),
        pytest.param(
            [shapes(100, 600, 60, 12), shapes(100, 300, 100, 12)], [1], id="two separate areas"
        ),
        pytest.param([], [], id="text only"),
    ],
)
def test_pages_with_unreadable_content_are_found(tmp_path, draw, expected):
    path = tmp_path / "a.pdf"
    path.write_bytes(make_pdf([TEXT_BLOCK, TEXT_BLOCK], *draw))
    assert find_unreadable_pages(path) == expected


# --- Pipeline, with a real database and real files ---


@pytest.fixture
def engine(tmp_path) -> Engine:
    engine = create_db_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


class FakeDataset:
    """Stands in for the online dataset, and records what is asked of it."""

    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}
        self.requests: list[str] = []
        self.items: list[ApprovedJudgment] = []
        self.rows: list[dict] = []

    def add(self, number: int, content: bytes | None = None, **details) -> ApprovedJudgment:
        content = make_pdf(good_pages()) if content is None else content
        path = f"2020_1_{number}_{number}"
        url = f"{source.BASE_URL}/data/pdf/year=2020/english/{path}_EN.pdf"
        item = ApprovedJudgment(
            cnr=f"ESCR{number:012}",
            dataset_path=path,
            decision_date=date(2020, 1, 2),
            size_bytes=len(content),
            expected_md5=hashlib.md5(content).hexdigest(),
            sha256=hashlib.sha256(content).hexdigest(),
            source_url=url,
        )
        self.files[url] = content
        self.items.append(item)
        row = {
            "cnr": item.cnr, "path": path, "title": "ALPHA TRADERS  versus BETA MOTORS",
            "decision_date": "02-01-2020", "nc_display": "", "citation": "[2020] 1 S.C.R. 1",
            "disposal_nature": None, "judge": "C. D. NAME",
        }  # fmt: skip
        self.rows.append(row | details)
        buffer = BytesIO()
        parquet.write_table(pa.Table.from_pylist(self.rows), buffer)
        metadata_url = f"{source.BASE_URL}/metadata/parquet/year=2020/metadata.parquet"
        self.files[metadata_url] = buffer.getvalue()
        return item

    def fetch(self, url: str, max_bytes: int) -> bytes:
        self.requests.append(url)
        if url not in self.files:
            raise SourceError(f"Download failed with status 404: {url}")
        return self.files[url]

    def pdf_requests(self) -> int:
        return sum(url.endswith(".pdf") for url in self.requests)


@pytest.fixture
def dataset() -> FakeDataset:
    return FakeDataset()


def ingest(engine, dataset, tmp_path, **options):
    return list(run(engine, dataset.items, tmp_path, fetch=dataset.fetch, **options))


def count(engine: Engine, table) -> int:
    with Session(engine) as session:
        return session.scalar(select(func.count()).select_from(table))


def status_of(engine: Engine, item: ApprovedJudgment) -> IngestionStatus:
    with Session(engine) as session:
        query = select(IngestionStatus).join(Judgment).where(Judgment.cnr == item.cnr)
        return session.scalars(query).one()


def test_judgment_is_saved_with_metadata_and_paragraphs(engine, dataset, tmp_path):
    item = dataset.add(1)
    [result] = ingest(engine, dataset, tmp_path)

    assert (result.outcome, result.downloaded, result.numbered) == ("parsed", True, 2)
    with Session(engine) as session:
        judgment = session.scalars(select(Judgment)).one()
        assert judgment.title == "ALPHA TRADERS versus BETA MOTORS"
        assert judgment.neutral_citation is None and judgment.outcome is None  # Blank stays empty
        assert (judgment.pdf_sha256, judgment.source_url) == (item.sha256, item.source_url)
        assert judgment.license == "CC-BY-4.0"
        assert judgment.ingestion_status.stage == "parsed"
        positions = [p.position for p in judgment.paragraphs]
        assert positions == list(range(1, len(positions) + 1))
        assert [p.paragraph_number for p in judgment.paragraphs if p.paragraph_number] == ["1", "2"]


def test_running_twice_changes_nothing(engine, dataset, tmp_path):
    dataset.add(1)
    ingest(engine, dataset, tmp_path)
    before = (count(engine, Paragraph), len(dataset.requests))

    [result] = ingest(engine, dataset, tmp_path)

    assert result.outcome == "skipped"
    assert (count(engine, Paragraph), len(dataset.requests)) == before
    assert count(engine, Judgment) == 1


def test_stopped_run_continues_with_the_rest(engine, dataset, tmp_path):
    dataset.add(1)
    dataset.add(2)
    interrupted = run(engine, dataset.items, tmp_path, fetch=dataset.fetch)
    next(interrupted)
    interrupted.close()

    assert [r.outcome for r in ingest(engine, dataset, tmp_path)] == ["skipped", "parsed"]
    assert dataset.pdf_requests() == 2  # The first PDF was not downloaded again


def test_local_file_is_reused_when_it_is_the_approved_one(engine, dataset, tmp_path):
    item = dataset.add(1)
    folder = tmp_path / "raw" / "pdfs"
    folder.mkdir(parents=True)
    (folder / f"{item.dataset_path}_EN.pdf").write_bytes(dataset.files[item.source_url])

    [result] = ingest(engine, dataset, tmp_path)

    assert (result.outcome, result.downloaded, dataset.pdf_requests()) == ("parsed", False, 0)


def test_different_local_file_is_rejected_and_left_alone(engine, dataset, tmp_path):
    item = dataset.add(1)
    path = tmp_path / "raw" / "pdfs" / f"{item.dataset_path}_EN.pdf"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"someone's own file")

    [result] = ingest(engine, dataset, tmp_path)

    assert result.outcome == "failed" and "not the approved PDF" in result.error
    assert path.read_bytes() == b"someone's own file"


def test_failed_judgment_is_recorded_and_the_others_continue(engine, dataset, tmp_path):
    damaged = dataset.add(1, content=b"%PDF-1.4 damaged")
    missing = dataset.add(2)
    changed = dataset.add(3)
    good = dataset.add(4)
    original = dataset.files.pop(missing.source_url)
    dataset.files[changed.source_url] = b"x" * changed.size_bytes

    results = ingest(engine, dataset, tmp_path)

    assert [r.outcome for r in results] == ["failed", "failed", "failed", "parsed"]
    assert status_of(engine, damaged).failed_stage == "parsed"
    assert status_of(engine, missing).failed_stage == "downloaded"
    assert "SHA-256" in status_of(engine, changed).error_message
    assert not (tmp_path / "raw" / "pdfs" / f"{changed.dataset_path}_EN.pdf").exists()
    assert status_of(engine, good).stage == "parsed"

    dataset.files[missing.source_url] = original
    assert [r.outcome for r in ingest(engine, dataset, tmp_path)][1] == "parsed"
    status = status_of(engine, missing)
    assert (status.stage, status.attempts, status.error_message) == ("parsed", 2, None)


def test_reparse_replaces_paragraphs_without_duplicates(engine, dataset, tmp_path):
    dataset.add(1)
    ingest(engine, dataset, tmp_path)
    before = count(engine, Paragraph)
    assert [r.outcome for r in ingest(engine, dataset, tmp_path, reparse=True)] == ["parsed"]
    assert count(engine, Paragraph) == before


def test_failed_reparse_leaves_no_old_paragraphs(engine, dataset, tmp_path, monkeypatch):
    dataset.add(1)
    ingest(engine, dataset, tmp_path)

    def fail(pages):
        raise ParseError("test")

    monkeypatch.setattr("app.ingestion.pipeline.parse_judgment", fail)
    assert [r.outcome for r in ingest(engine, dataset, tmp_path, reparse=True)] == ["failed"]
    assert count(engine, Paragraph) == 0


def test_reparse_refuses_when_chunks_exist(engine, dataset, tmp_path):
    dataset.add(1)
    ingest(engine, dataset, tmp_path)
    before = count(engine, Paragraph)
    with Session(engine) as session, session.begin():
        judgment = session.scalars(select(Judgment)).one()
        session.add(
            Chunk(judgment_id=judgment.id, chunk_set="t", position=1, text="x", token_count=1)
        )

    [result] = ingest(engine, dataset, tmp_path, reparse=True)

    assert result.outcome == "failed" and "chunks" in result.error
    assert count(engine, Paragraph) == before


def test_missing_content_is_saved_and_differs_from_nothing_missing(engine, dataset, tmp_path):
    complete = dataset.add(1)
    incomplete = dataset.add(2, make_pdf(good_pages(), picture(100, 100, 300, 150)))
    damaged = dataset.add(3, b"%PDF-1.4 damaged")

    results = ingest(engine, dataset, tmp_path)

    assert [r.unreadable_pages for r in results] == [[], [1], None]
    status = status_of(engine, incomplete)
    assert (status.stage, status.unreadable_pages) == ("parsed", [1])
    assert status.warnings == ["page 1 has a picture or drawn text that cannot be read"]
    checks = [status_of(engine, item).text_check for item in (complete, incomplete, damaged)]
    assert checks == ["no gaps found", "incomplete", "not checked"]
    stored = count_stored(engine)
    assert (stored["text incomplete"], stored["text no gaps found"]) == (1, 1)
    assert stored["text not checked"] == 0  # The damaged file has no stored text


@pytest.fixture
def chunked(engine, dataset, tmp_path) -> ApprovedJudgment:
    """A judgment from before the text check existed: it has chunks and no check result."""
    item = dataset.add(1, make_pdf(good_pages(), picture(100, 100, 300, 150)))
    ingest(engine, dataset, tmp_path)
    with Session(engine) as session, session.begin():
        status = session.scalars(select(IngestionStatus)).one()
        status.stage, status.unreadable_pages, status.warnings = "chunked", None, None
        session.add(
            Chunk(
                judgment_id=status.judgment_id, chunk_set="t", position=1, text="x", token_count=1
            )
        )
    return item


def stored_text(engine: Engine) -> list[tuple]:
    with Session(engine) as session:
        return [
            tuple(row)
            for table in (Paragraph.__table__, Chunk.__table__)
            for row in session.execute(select(table).order_by(table.c.id))
        ]


def test_check_text_changes_only_the_check_result(engine, dataset, tmp_path, chunked):
    dataset.add(2)  # Not stored yet, so there is nothing to check
    before = stored_text(engine)

    results = ingest(engine, dataset, tmp_path, check_text=True)

    assert [r.outcome for r in results] == ["checked", "skipped"]
    status = status_of(engine, chunked)
    assert (status.stage, status.attempts, status.unreadable_pages) == ("chunked", 1, [1])
    assert status.text_check == "incomplete"
    assert stored_text(engine) == before
    assert count(engine, Judgment) == 1


def test_check_text_saves_nothing_when_the_paragraphs_differ(engine, dataset, tmp_path, chunked):
    with Session(engine) as session, session.begin():
        session.scalars(select(Paragraph)).first().text = "Different words"
    before = stored_text(engine)

    [result] = ingest(engine, dataset, tmp_path, check_text=True)

    assert result.outcome == "failed" and "different paragraphs" in result.error
    status = status_of(engine, chunked)
    assert (status.stage, status.text_check) == ("chunked", "not checked")
    assert stored_text(engine) == before


@pytest.mark.parametrize(
    "details", [{"title": " "}, {"decision_date": "03-01-2020"}, {"path": "2020_9_9_9"}]
)
def test_unusable_metadata_stops_before_anything_is_saved(engine, dataset, tmp_path, details):
    dataset.add(1, **details)
    with pytest.raises(SourceError):
        ingest(engine, dataset, tmp_path)
    assert count(engine, Judgment) == 0


# --- Approved list and downloads ---


def test_the_real_approved_list_is_valid():
    path = Path(__file__).resolve().parents[2] / "docs" / "ingestion-sample.csv"
    items = load_approved_list(path)
    assert len(items) == 50
    assert sum(item.size_bytes for item in items) == 20_412_773


def test_approved_list_rejects_another_website(tmp_path):
    item = FakeDataset().add(1).model_dump(mode="json")
    item["source_url"] = "https://example.com/a.pdf"
    path = tmp_path / "list.csv"
    path.write_text(",".join(item) + "\n" + ",".join(map(str, item.values())), encoding="utf-8")
    with pytest.raises(SourceError, match="source_url must be"):
        load_approved_list(path)


def test_download_refuses_other_websites():
    with pytest.raises(SourceError, match="Only the approved dataset"):
        download("https://example.com/a.pdf", 10)


def test_download_retries_connection_errors_but_not_missing_files(monkeypatch):
    calls: list[str] = []
    replies: list = [TimeoutError("slow"), BytesIO(b"data")]

    def fake_open(url, timeout):
        calls.append(url)
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(source.urllib.request, "urlopen", fake_open)
    monkeypatch.setattr(source.time, "sleep", lambda seconds: None)
    url = f"{source.BASE_URL}/a.pdf"

    assert download(url, 10) == b"data"
    assert len(calls) == 2

    replies[:] = [urllib.error.HTTPError(url, 404, "Not Found", None, None)]
    with pytest.raises(SourceError, match="404"):
        download(url, 10)
    assert len(calls) == 3

    replies[:] = [BytesIO(b"far too long")]
    with pytest.raises(SourceError, match="larger than expected"):
        download(url, 4)

"""Number Validator tests. All text is made up, and no real judgment is needed."""

import ast
import hashlib
import json
from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy.orm import Session
from test_db import make_judgment, make_paragraph
from test_ingestion import (
    INDENT,
    MARGIN,
    PageMaker,
    hanging,
    make_pdf,
    newer_layout,
    old_layout,
)

from app.core.config import get_settings
from app.db.models import Base
from app.db.session import create_db_engine
from app.ingestion.parser import parse_judgment
from app.ingestion.pdf_text import Line, extract_pages
from app.numbering import __main__ as command
from app.numbering.lines import StoredText, find_layout, match_lines
from app.numbering.report import StoredJudgment, check_judgment
from app.numbering.rules import (
    JudgmentInput,
    NumberResult,
    ParagraphInput,
    ParagraphResult,
    validate,
)

APP = Path(command.__file__).parents[1]
CNR = "ESCR010000012020"
QUOTE = INDENT + 14  # Further right than the court's own first lines


class Court:
    """Stored paragraphs with their lines, as the parser and the line matcher would give them.

    A test can store them wrongly on purpose: a missed number stays inside the paragraph
    above it, and a false number gets a paragraph of its own.
    """

    def __init__(self) -> None:
        self.paragraphs: list[ParagraphInput] = []
        self.y = 700.0
        self.page = 1

    def add(self, number: str | None, *lines: str | tuple[float, str], first=INDENT) -> "Court":
        """Plain lines go where the court prints them; (x, text) puts a line somewhere else."""
        printed = []
        for index, line in enumerate(lines):
            x, text = line if isinstance(line, tuple) else (first if index == 0 else MARGIN, line)
            self.y -= 13
            printed.append(Line(self.page, x, self.y, 11, text))
        text = " ".join(line.text for line in printed)
        position = len(self.paragraphs) + 1
        self.paragraphs.append(
            ParagraphInput(position, number, self.page, self.page, text, printed)
        )
        return self

    def plain(self, *numbers: str) -> "Court":
        for number in numbers:
            self.add(number, f"{number}. Text of {number}", "goes on", "and ends.")
        return self

    def turn_page(self) -> "Court":
        self.page += 1
        self.y = 700.0
        return self

    def results(self, unreadable: tuple[int, ...] = ()) -> list[ParagraphResult]:
        return validate(JudgmentInput(CNR, self.paragraphs, list(unreadable)))

    def reasons(self, unreadable: tuple[int, ...] = ()) -> dict[str, set[str]]:
        """The reasons of every withheld number."""
        return by_number(self.results(unreadable))


def by_number(results: list[ParagraphResult]) -> dict[str, set[str]]:
    return {
        str(r.detected_number): {str(reason.code) for reason in r.reasons}
        for r in results
        if r.result == NumberResult.UNCERTAIN
    }


def from_pages(pages: PageMaker) -> list[ParagraphResult]:
    """The whole way: printed pages, the real parser, the line matcher and the rules."""
    rows = [
        (position, row)
        for position, row in enumerate(parse_judgment(pages.pages).paragraphs, start=1)
        if row.section_type == "judgment"
    ]
    lines = match_lines(
        pages.pages, [StoredText(row.page_start, row.page_end, row.text) for _, row in rows]
    )
    assert None not in lines
    return validate(
        JudgmentInput(
            CNR,
            [
                ParagraphInput(p, row.number, row.page_start, row.page_end, row.text, found)
                for (p, row), found in zip(rows, lines, strict=True)
            ],
            [],
        )
    )


# --- Finding the lines again ---


def line(text: str, page: int = 1, x: float = MARGIN, y: float = 0, size: float = 11) -> Line:
    return Line(page, x, y, size, text)


def test_a_paragraph_over_two_pages_gets_its_lines_without_headers_and_footnotes():
    pages = [
        [line("1 REPORTS [2020]"), line("1. The court"), line("said that")]
        + [line("¹ See page 4.", size=8)],
        [line("NAME v. NAME", 2), line("A", 2, x=400), line("it agrees.", 2)],
    ]
    assert match_lines(pages, [StoredText(1, 2, "1. The court said that it agrees.")]) == [
        [pages[0][1], pages[0][2], pages[1][2]]
    ]


def test_a_left_out_line_that_fits_by_chance_does_not_stop_the_search():
    # The margin letter "A" fits the start of "A court", but then "A court may" does not fit.
    pages = [[line("1. Leave granted."), line("A", x=400), line("A court may"), line("act.")]]
    assert match_lines(pages, [StoredText(1, 1, "1. Leave granted. A court may act.")]) == [
        [pages[0][0], pages[0][2], pages[0][3]]
    ]


def test_a_text_that_cannot_be_spelled_exactly_gives_no_lines_and_does_not_stop_the_rest():
    pages = [[line("1. The first"), line("paragraph."), line("2. The second.")]]
    stored = [
        StoredText(1, 1, "1. The first paragraf."),
        StoredText(1, 1, "2. The second.x"),  # One letter too many
        StoredText(1, 1, "2. The second."),
        StoredText(9, 9, "3. No such page."),
    ]
    assert match_lines(pages, stored) == [None, None, [pages[0][2]], None]


def test_many_equal_lines_do_not_make_the_search_endless():
    pages = [[line("the same") for _ in range(60)]]
    assert match_lines(pages, [StoredText(1, 1, "the same " * 30 + "end")]) == [None]


def test_equal_paragraphs_get_different_lines():
    pages = [[line("Leave granted.", y=20), line("Leave granted.", y=10)]]
    found = match_lines(pages, [StoredText(1, 1, "Leave granted.")] * 2)
    assert found == [[pages[0][0]], [pages[0][1]]]


def test_a_judges_name_on_the_first_line_is_left_out():
    pages = [[line("A. B. NAME, J. 1. Leave"), line("granted.")]]
    found = match_lines(pages, [StoredText(1, 1, "1. Leave granted.")])
    assert [found_line.text for found_line in found[0] or []] == ["1. Leave", "granted."]


def test_the_layout_is_learned_for_odd_and_even_pages():
    left, right = MARGIN, MARGIN + 14
    paragraphs = [
        (str(n), [line(f"{n}. First", n, x + 28), line("next", n, x), line("last", n, x)])
        for n, x in ((1, left), (2, right), (3, left), (4, right))
    ]
    layout = find_layout(paragraphs)
    assert layout is not None
    assert (layout.margins, layout.number_column) == ((right, left), 28)
    assert not layout.hanging
    assert find_layout([(None, [])]) is None


def test_the_checks_run_even_when_every_line_starts_with_a_number():
    court = Court().add("1", "1. Text").add("2", "2. Text", (INDENT, "2.1 A missed number"))
    assert "number_inside" in court.reasons()["2"]


# --- Numbers that fit ---


def test_correct_numbers_are_validated_with_their_parents():
    court = Court().add(None, "An opening", "without a number.")
    court.plain("1", "2", "2.1", "2.2", "2.2.1", "3")
    results = court.results()

    assert [r.result for r in results] == ["not_detected"] + ["validated"] * 6
    assert [r.parent_position for r in results] == [None, None, None, 3, 3, 5, None]
    assert results[1].text_sha256 == hashlib.sha256(b"1. Text of 1 goes on and ends.").hexdigest()


def test_correct_pages_of_both_layouts_are_validated():
    old = old_layout()
    for n in range(1, 4):
        old.para(f"{n}. Paragraph {n}", "goes on", "and ends.")
    new = newer_layout()
    for n in range(1, 4):
        hanging(new, f"{n}. Paragraph {n}")
    for pages in (old, new):
        results = [r for r in from_pages(pages) if r.detected_number]
        assert [(r.detected_number, r.result) for r in results] == [
            ("1", "validated"),
            ("2", "validated"),
            ("3", "validated"),
        ]


def test_a_section_number_ending_in_zero_counts_as_its_parent():
    assert Court().plain("1", "2.0", "2.1", "3").reasons() == {}


def test_ten_comes_after_nine_at_every_level():
    court = Court().plain("1", *(f"1.{n}" for n in range(1, 12)), "2")
    assert court.reasons() == {}


# --- Rules 1 to 3 ---


def test_a_paragraph_without_lines_is_withheld():
    court = Court().plain("1", "2")
    first = court.paragraphs[0]
    court.paragraphs[0] = ParagraphInput(1, "1", 1, 1, first.text, None)
    assert court.reasons() == {"1": {"not_aligned"}}


def test_numbers_on_an_unreadable_page_are_withheld():
    court = Court().plain("1").turn_page().plain("2").turn_page().plain("3")
    assert court.reasons(unreadable=(2,)) == {"2": {"unreadable_page"}}


def test_an_unreadable_page_in_the_middle_of_a_paragraph_counts():
    court = Court().plain("1")
    p = court.paragraphs[0]
    court.paragraphs[0] = ParagraphInput(1, "1", 1, 3, p.text, p.lines)
    assert court.reasons(unreadable=(2,)) == {"1": {"unreadable_page"}}


@pytest.mark.parametrize("printed", ["The second", "3. The second", "2.1 The second", "22. The"])
def test_a_number_that_is_not_printed_at_the_start_is_withheld(printed):
    court = Court().plain("1").add("2", printed, "goes on.").plain("3")
    assert "number_not_printed" in court.reasons()["2"]


# --- Rules 4 to 6 ---


def test_both_sides_of_a_gap_are_withheld():
    court = Court().plain("1", "2", "4", "5")
    results = court.results()
    assert by_number(results) == {"2": {"sequence_gap"}, "4": {"sequence_gap"}}
    assert [r.reasons[0].found for r in results if r.reasons] == ["4", "2"]


def test_a_missing_sub_paragraph_is_a_gap():
    assert set(Court().plain("1", "1.1", "1.3", "2").reasons()) == {"1.1", "1.3"}


@pytest.mark.parametrize("first", ["2", "5", "1.1"])
def test_numbering_must_begin_at_one(first):
    assert "bad_restart" in Court().plain(first).reasons()[first]


def test_going_back_to_another_number_than_one_is_withheld():
    # A false 3 between 5 and 6: the doubt also reaches the real 6.
    reasons = Court().plain("1", "2", "3", "4", "5", "3", "6").reasons()
    assert "bad_restart" in reasons["3"]
    assert reasons["6"] == {"sequence_gap"}


def test_a_sub_paragraph_needs_its_parent():
    reasons = Court().plain("1", "1.1", "2.1", "2.2", "3").reasons()
    assert reasons == {
        "1.1": {"sequence_gap"},
        "2.1": {"sequence_gap", "parent_missing"},
        "2.2": {"parent_missing"},
    }


def test_a_parent_in_another_opinion_does_not_count():
    reasons = Court().plain("1", "2", "3", "1", "2.1").reasons()
    assert "parent_missing" in reasons["2.1"]


# --- Rules 7 and 8: missed numbers ---


def test_missed_sub_paragraphs_withhold_the_paragraph_that_holds_them():
    court = Court().plain("7")
    court.add(
        "8", "8. The facts:", "8.1. The High Court", "allowed it.", (INDENT, "8.2. Then"), "more."
    )
    court.plain("9")
    result = court.results()[1]

    assert result.result == NumberResult.UNCERTAIN
    assert [r.found for r in result.reasons if r.code == "number_inside"] == ["8.1", "8.2"]
    assert result.detected_number == "8"  # Withheld, never replaced by 8.1
    assert len(court.results()) == 3  # Nothing is added for the missed numbers


@pytest.mark.parametrize(
    ("holder", "missed"),
    [
        ("3.5.2", "3.5.3"),
        ("3.5.2", "3.6"),
        ("3.5.2", "4"),
        ("5.5", "6.0"),
        ("5.5", "6.1"),
        ("6", "7"),
        ("6", "6"),
    ],
)
def test_the_next_number_inside_a_paragraph_is_a_doubt(holder, missed):
    # Printed far to the right, so that only the rule about the value can see it
    court = Court().add(holder, f"{holder}. Text", (QUOTE, f"{missed}. More"), (QUOTE, "text."))
    assert "number_inside" in court.reasons()[holder]
    assert "number_in_margin" not in court.reasons()[holder]


@pytest.mark.parametrize("value", ["27", "1", "11.4"])
def test_any_number_printed_like_the_courts_own_is_a_doubt(value):
    court = Court().plain("1").add("2", "2. Text", (INDENT, f"{value}. In view of"), "this.")
    court.plain("3")
    assert court.reasons() == {"2": {"number_in_margin"}}


def test_a_number_in_the_margin_of_the_newer_layout_is_a_doubt():
    court = Court()
    for n in ("1", "2", "3"):
        court.add(n, f"{n}. Text", "goes on", "and ends.", first=MARGIN - 24)
    court.add("4", "4. Text", (MARGIN - 24, "9. More text"), (INDENT, "here."), first=MARGIN - 24)
    assert court.reasons() == {"4": {"number_in_margin"}}


def test_numbers_missed_by_the_real_parser_are_seen():
    """The parser skips sub-numbers whose text stays indented. This is the known problem."""
    pages = old_layout().para("1. Leave", "granted.").para("2. The facts", "are these:")
    pages.add("2.1. The first fact", "stays indented.", first=INDENT, rest=INDENT + 24)
    pages.add("2.2. The second fact", "does too.", first=INDENT, rest=INDENT + 24)
    pages.para("3. The appeal", "fails.")

    results = [r for r in from_pages(pages) if r.detected_number]

    assert [r.detected_number for r in results] == ["1", "2", "3"]
    assert by_number(results) == {"2": {"number_inside"}}


# --- Text that looks like a number but is not one ---


@pytest.mark.parametrize(
    "text",
    [
        "(2020) 3 SCC 183, it was held",  # A citation, with a year
        "183, and further",
        "2019 was the year",
        "438 of the Code",
        "Section 5.1 applies",
        "12.07.2018, the reference",
        "20(3) of the Constitution",
        "ii. a Roman number",
    ],
)
def test_citations_dates_and_sections_at_a_line_start_raise_no_doubt(text):
    court = Court().plain("1").add("2", "2. As held in", text, "and so on.").plain("3")
    assert court.reasons() == {}


@pytest.mark.parametrize(
    "text", ["3 SCC 183 it was held", "2.10.2012 the order", "(3) If a person"]
)
def test_known_false_alarms_only_withhold_and_never_change_a_number(text):
    """These fit the numbering by chance. Withholding a right number is the safe mistake."""
    court = Court().plain("1").add("2", "2. As held in", text, "and so on.").plain("3")
    if text.startswith("2.10"):
        assert court.reasons() == {}  # 2.10 is not the first child of 2
    else:
        assert court.reasons() == {"2": {"number_inside"}}
    assert [r.detected_number for r in court.results()] == ["1", "2", "3"]


def test_an_unrelated_quoted_paragraph_raises_no_doubt():
    court = Court().plain("1")
    court.add("2", "2. It was held:", (QUOTE, "“14. Both Articles"), (QUOTE, "apply.”"))
    assert court.plain("3").reasons() == {}


def test_a_quoted_paragraph_with_a_fitting_number_is_only_a_false_alarm():
    pages = old_layout().para("1. Leave", "granted.").para("2. It was", "held:")
    pages.quote("“3. A quoted paragraph", "of that case.”").para("3. We", "agree.")
    results = [r for r in from_pages(pages) if r.detected_number]
    assert [r.detected_number for r in results] == ["1", "2", "3"]
    assert by_number(results) == {"2": {"number_inside"}}


def test_small_print_raises_no_doubt():
    court = Court().plain("1", "2")
    lines = court.paragraphs[1].lines or []
    lines.insert(1, Line(1, INDENT, lines[0].y - 5, 8, "3. A footnote"))
    assert court.reasons() == {}


def test_contents_and_table_rows_get_no_result_of_their_own():
    pages = newer_layout().add("Table of Contents*")
    for entry in ("1 Preface 3-5", "2 Facts 5-19", "3 Conclusion 20"):
        pages.add(entry, first=MARGIN - 14)
    for n in range(1, 5):
        hanging(pages, f"{n}. Paragraph {n}")
    for n in range(1, 8):
        pages.add(f"{n} Claim {n} Rs. {n}00/-", first=MARGIN - 14)
    hanging(pages, "5. Paragraph 5")

    results = [r for r in from_pages(pages) if r.detected_number]

    assert [r.detected_number for r in results] == ["1", "2", "3", "4", "5"]
    assert set(by_number(results)) == {"4"}  # The paragraph that holds the table


# --- False numbers ---


def test_table_rows_stored_as_paragraphs_put_a_real_number_in_doubt():
    court = Court()
    for n in ("1", "2", "3"):
        court.add(n, f"{n}. Text", "goes on", "and ends.", first=MARGIN - 24)
    court.add("4", "4 Claim four Rs. 400/-", first=MARGIN - 24)  # A row, not paragraph 4
    court.add("5", "5 Claim five Rs. 500/-", (MARGIN - 24, "4. The real four"), "here.")
    reasons = court.reasons()
    assert "number_in_margin" in reasons["5"]
    # Known limit: a false number that fits the sequence and holds nothing passes.
    assert "4" not in reasons


def test_a_quoted_clause_stored_as_paragraphs_is_withheld():
    reasons = Court().plain("1", "2", "3.1", "3.2", "4").reasons()
    assert set(reasons) == {"2", "3.1", "3.2"}


# --- Rule 9 ---


def test_numbers_used_by_two_opinions_are_withheld():
    reasons = Court().plain("1", "2", "3", "1", "2").reasons()
    assert reasons == {"1": {"number_repeated"}, "2": {"number_repeated"}}


def test_two_opinions_from_the_real_parser_are_withheld():
    pages = old_layout().para("1. Leave", "granted.").para("2. The appeal", "fails.")
    pages.add("E. F. OTHER, J.").para("1. I", "disagree.").para("2. The appeal", "succeeds.")
    pages.para("3. No", "costs.")
    results = [r for r in from_pages(pages) if r.detected_number]
    assert [(r.detected_number, r.result) for r in results] == [
        ("1", "uncertain"),
        ("2", "uncertain"),
        ("1", "uncertain"),
        ("2", "uncertain"),
        ("3", "validated"),
    ]


# --- What the Validator can never do ---


def result(**changes) -> ParagraphResult:
    values = {
        "cnr": CNR,
        "position": 1,
        "text_sha256": "0" * 64,
        "detected_number": "1",
        "result": "validated",
        "parent_position": None,
        "reasons": (),
    }
    return ParagraphResult.model_validate(values | changes)


@pytest.mark.parametrize(
    "changes",
    [
        {"result": "uncertain"},
        {"reasons": ({"code": "sequence_gap"},)},
        {"result": "not_detected"},
        {"detected_number": None},
        {"result": "checked"},  # Only a human can say that
    ],
)
def test_contradicting_results_cannot_be_created(changes):
    assert result().result == "validated"
    with pytest.raises(ValidationError):
        result(**changes)


def test_every_number_comes_back_unchanged_and_in_order():
    court = Court().plain("1", "3.2", "2", "2", "7.0").add(None, "Text").plain("99")
    before = list(court.paragraphs)
    results = court.results()
    assert [(r.position, r.detected_number) for r in results] == [
        (p.position, p.detected_number) for p in before
    ]
    assert court.paragraphs == before


def test_the_validator_and_the_citation_code_do_not_know_each_other():
    def imports(folder: str) -> set[str]:
        names = set()
        for file in (APP / folder).glob("*.py"):
            for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
                if isinstance(node, ast.ImportFrom):
                    names.add(node.module or "")
                elif isinstance(node, ast.Import):
                    names.update(alias.name for alias in node.names)
        return names

    assert not [name for name in imports("numbering") if name.startswith("app.citation")]
    # Only the answer step reads the Validator's report (docs/DECISIONS.md, W2 and W3)
    allowed = {"numbering", "answer"}
    others = [p.name for p in APP.iterdir() if p.is_dir() and p.name not in allowed]
    for folder in others:
        assert not [name for name in imports(folder) if name.startswith("app.numbering")], folder


# --- The report and the command, with a small real PDF ---


@pytest.fixture
def data_dir(tmp_path, monkeypatch) -> Path:
    """One judgment: paragraph 2 holds a missed 2.1."""
    texts = ["1. Leave granted.", "2. The secret facts:", "2.1 The first fact.", "3. Dismissed."]
    pdf = tmp_path / "raw" / "pdfs" / "2020_1_1_2_EN.pdf"
    pdf.parent.mkdir(parents=True)
    pdf.write_bytes(make_pdf([[Line(1, 100, 700 - 20 * i, 11, t) for i, t in enumerate(texts)]]))

    engine = create_db_engine(f"sqlite:///{(tmp_path / 'nyayalens.db').as_posix()}")
    Base.metadata.create_all(engine)
    with Session(engine) as session, session.begin():
        judgment = make_judgment(
            cnr=CNR,
            dataset_path="2020_1_1_2",
            pdf_sha256=hashlib.sha256(pdf.read_bytes()).hexdigest(),
        )
        rows = (("1", texts[0]), ("2", f"{texts[1]}\n\n{texts[2]}"), ("3", texts[3]))
        judgment.paragraphs = [
            make_paragraph(position=i, paragraph_number=number, text=text, page_start=1, page_end=1)
            for i, (number, text) in enumerate(rows, start=1)
        ]
        session.add(judgment)
    engine.dispose()
    monkeypatch.setenv("NYAYALENS_DATA_DIR", str(tmp_path))
    get_settings.cache_clear()
    yield tmp_path
    get_settings.cache_clear()


def known(tmp_path: Path, **changes) -> Path:
    text = "2. The secret facts:\n\n2.1 The first fact."
    case = {
        "dataset": "mvp50",
        "cnr": CNR,
        "position": 2,
        "detected_number": "2",
        "text_sha256": hashlib.sha256(text.encode()).hexdigest(),
        "missed": ["2.1"],
    } | changes
    file = tmp_path / "expected.json"
    content = {"missed_numbers": [case], "false_numbers": [], "false_number_candidates": []}
    file.write_text(json.dumps(content), encoding="utf-8")
    return file


def test_the_command_writes_a_report_and_changes_nothing_else(data_dir, capsys):
    expected = known(data_dir)
    before = {p: p.read_bytes() for p in data_dir.rglob("*") if p.is_file()}

    assert command.main([], expected) == 0
    assert command.main([], expected) == 0

    after = {p: p.read_bytes() for p in data_dir.rglob("*") if p.is_file()}
    assert {p: after.pop(p) for p in before} == before
    first, second = after.values()  # Two reports: the second run did not replace the first
    assert first == second
    report = json.loads(first)
    assert report["results"] == {"validated": 2, "uncertain": 1, "not_detected": 0}
    assert report["judgments"][0]["paragraphs"][1]["reasons"] == [
        {"code": "number_inside", "page": 1, "found": "2.1"},
        {"code": "number_in_margin", "page": 1, "found": "2.1"},
    ]
    assert b"secret" not in first  # No judgment text in the report
    assert "1 of 1 withheld" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("changes", "message", "code"),
    [
        ({"position": 1, "detected_number": "1"}, "CHANGED", 1),
        ({"text_sha256": "0" * 64}, "CHANGED", 1),
        ({"missed": ["2.7"]}, "NOT for the missed number", 0),
        ({"dataset": "recheck22"}, "", 0),
    ],
)
def test_known_cases_are_reported_honestly(data_dir, capsys, changes, message, code):
    assert command.main([], known(data_dir, **changes)) == code
    assert message in capsys.readouterr().out


def test_a_known_case_that_passes_fails_the_command(data_dir, capsys):
    text = hashlib.sha256(b"1. Leave granted.").hexdigest()
    expected = known(data_dir, position=1, detected_number="1", text_sha256=text)
    assert command.main([], expected) == 1
    assert "0 of 1 withheld" in (printed := capsys.readouterr().out)
    assert "NOT CAUGHT" in printed


@pytest.mark.parametrize("damage", ["missing", "changed", "broken"])
def test_without_the_right_pdf_every_number_is_withheld(data_dir, damage):
    pdf = data_dir / "raw" / "pdfs" / "2020_1_1_2_EN.pdf"
    checksum = hashlib.sha256(pdf.read_bytes()).hexdigest()
    if damage == "missing":
        pdf.unlink()
    elif damage == "changed":
        pdf.write_bytes(pdf.read_bytes() + b"\n")  # Still readable, but not the stored file
    else:
        pdf.write_bytes(b"not a PDF")
        checksum = hashlib.sha256(b"not a PDF").hexdigest()
    stored = StoredJudgment(CNR, "2020_1_1_2", checksum, [(1, "1", 1, 1, "1. Leave granted.")])

    report = check_judgment(stored, pdf.parent)

    assert report.problem
    assert by_number(report.paragraphs) == {"1": {"not_aligned"}}


def test_the_command_stops_without_a_database(data_dir, capsys):
    (data_dir / "nyayalens.db").unlink()
    assert command.main([], known(data_dir)) == 2
    assert "Cannot read the database" in capsys.readouterr().err
    assert not (data_dir / "nyayalens.db").exists()


def test_made_up_pdf_lines_can_be_read(data_dir):
    pages = extract_pages(data_dir / "raw" / "pdfs" / "2020_1_1_2_EN.pdf")
    assert pages[0][2].text == "2.1 The first fact."

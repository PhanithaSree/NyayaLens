"""Ingestion tests. All text is made up, and nothing uses the internet."""

import ctypes
import hashlib
import urllib.error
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
from app.ingestion.pdf_text import Line, PdfReadError, extract_pages
from app.ingestion.pipeline import run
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


# --- Reading real PDF files ---


def make_pdf(pages: list[list[Line]]) -> bytes:
    document = pdfium.PdfDocument.new()
    for lines in pages:
        page = document.new_page(612, 792)
        for line in lines:
            item = pdfium_c.FPDFPageObj_NewTextObj(document, b"Helvetica", line.size)
            encoded = ctypes.create_string_buffer((line.text + "\0").encode("utf-16-le"))
            pdfium_c.FPDFText_SetText(item, ctypes.cast(encoded, pdfium_c.FPDF_WIDESTRING))
            pdfium_c.FPDFPageObj_Transform(item, 1, 0, 0, 1, line.x, line.y)
            pdfium_c.FPDFPage_InsertObject(page, item)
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

"""Review list tests: which paragraph numbers may be shown. The real log is never written."""

import hashlib
import json
import subprocess
import sys
import threading
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import Engine, delete, event, select, update
from sqlalchemy.orm import Session
from test_db import make_chunk, make_judgment, make_paragraph

from app.chunking.chunker import chunk_key
from app.citation import __main__ as command
from app.citation import durable_log
from app.citation.durable_log import LogError
from app.citation.numbers import HiddenReason, NumberDecision, ReviewedNumbers
from app.citation.reviews import REVIEWS_DIR, Invalidation, NumberStatus, read_review_file
from app.core.config import get_settings
from app.db.models import Base, ChunkParagraph, Judgment, Paragraph, SectionType
from app.db.session import create_db_engine
from app.embedding.store import text_checksum
from app.retrieval.search import ChunkHit
from app.retrieval.sources import trace_hits

CNR, OTHER = "TEST000000000001", "TEST000000000002"
SET = "test-v1"
PDF = b"the original file"
LONG = "8. " + "A long paragraph with many words. " * 5
# Position: (number, text). 3 has no number; 4 and 5 share one; 6 is a headnote.
PARAGRAPHS = {
    1: ("8", LONG),
    2: ("9", "9. Short."),
    3: (None, "No number."),
    4: ("1", "1. First opinion."),
    5: ("1", "1. Second opinion."),
    6: (None, "Headnote."),
}
SHOWN = NumberDecision(NumberStatus.CHECKED, number="8")
OUTDATED = NumberDecision(NumberStatus.NOT_CHECKED, hidden_because=HiddenReason.REVIEW_OUTDATED)


def sha(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


class World:
    """A small real database, PDF folder and review folder."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.url = f"sqlite:///{(folder / 'test.db').as_posix()}"
        self.engine: Engine = create_db_engine(self.url)
        self.pdfs = folder / "data" / "raw" / "pdfs"
        self.reviews = folder / "reviews"
        self.pdfs.mkdir(parents=True)
        self.reviews.mkdir()
        self.log = self.reviews / "invalidations.jsonl"
        self.log.touch()
        Base.metadata.create_all(self.engine)
        with Session(self.engine) as session, session.begin():
            for number in (1, 2):
                (self.pdfs / f"2023_{number}_EN.pdf").write_bytes(PDF)
                judgment = make_judgment(number, pdf_sha256=sha(PDF))
                for position, (detected, text) in PARAGRAPHS.items():
                    kind = SectionType.HEADNOTE if position == 6 else SectionType.JUDGMENT
                    judgment.paragraphs.append(
                        make_paragraph(
                            position, paragraph_number=detected, text=text, section_type=kind
                        )
                    )
                session.add(judgment)
                session.flush()
                for paragraph in judgment.paragraphs[:5]:
                    chunk = make_chunk(paragraph.position, chunk_set=SET, text=paragraph.text)
                    chunk.paragraph_links = [
                        ChunkParagraph(
                            paragraph_id=paragraph.id, char_start=0, char_end=len(paragraph.text)
                        )
                    ]
                    judgment.chunks.append(chunk)

    def write(self, *entries: dict, cnr: str = CNR, **changes: object) -> None:
        content = {"format_version": 1, "cnr": cnr, "paragraphs": entries, "parts": []} | changes
        (self.reviews / f"{cnr}.json").write_text(json.dumps(content), encoding="utf-8")

    def load(self, **options) -> ReviewedNumbers:
        return ReviewedNumbers(self.engine, self.reviews, self.pdfs, **options)

    def source(self, position: int, cnr: str = CNR):
        """The real path: a search hit, traced to its paragraph."""
        with Session(self.engine) as session:
            [text] = session.scalars(
                select(Paragraph.text)
                .join(Judgment)
                .where(Judgment.cnr == cnr, Paragraph.position == position)
            )
        hit = ChunkHit(chunk_key(cnr, SET, position), 0.5, text_checksum(text))
        [source] = trace_hits(self.engine, [hit])
        return source.judgment, source.paragraphs[0]

    def decide(self, numbers: ReviewedNumbers, position: int = 1, cnr: str = CNR):
        return numbers.decide(*self.source(position, cnr))

    def change(self, position: int = 1, **values: object) -> None:
        with Session(self.engine) as session, session.begin():
            judgment = session.scalar(select(Judgment).where(Judgment.cnr == CNR))
            if "pdf_sha256" in values:
                judgment.pdf_sha256 = values.pop("pdf_sha256")
            [paragraph] = [p for p in judgment.paragraphs if p.position == position]
            for name, value in values.items():
                setattr(paragraph, name, value)
                if name == "text":
                    # The chunk follows, as after a rebuild, so tracing still works
                    chunk = next(c for c in judgment.chunks if c.position == position)
                    chunk.text = value
                    chunk.paragraph_links[0].char_end = len(value)

    def logged(self) -> list[dict]:
        return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()]


@pytest.fixture
def world(tmp_path):
    world = World(tmp_path)
    yield world
    world.engine.dispose()


def review(number: int = 1, position: int = 1, **changes: object) -> dict:
    detected, text = PARAGRAPHS[position]
    return {
        "review": number,
        "status": "checked",
        "detected_number": detected,
        "text_sha256": text_checksum(text),
        "pdf_sha256": sha(PDF),
        "opening": text[:60],
        "reason": "Compared with the PDF",
        "set_by": "project owner",
        "set_on": "2026-12-28",
    } | changes


def entry(*reviews: dict, position: int = 1) -> dict:
    return {"position": position, "reviews": reviews or [review(position=position)]}


def flag(number: int = 1, by: str = "claude", reason: str = "Looks wrong") -> dict:
    return review(number, status="flagged", set_by=by, reason=reason)


# --- What may be shown ---


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ("checked", NumberDecision(NumberStatus.CHECKED, "8")),
        ("less_precise", NumberDecision(NumberStatus.LESS_PRECISE, "8")),
        ("wrong", NumberDecision(NumberStatus.WRONG, None, HiddenReason.WRONG)),
        ("flagged", NumberDecision(NumberStatus.FLAGGED, None, HiddenReason.FLAGGED)),
    ],
)
def test_the_status_decides_whether_a_number_is_shown(world, status, expected):
    world.write(entry(review(status=status)))
    numbers = world.load()
    assert world.decide(numbers) == expected
    assert numbers.problems == []
    assert world.logged() == []


def test_without_a_review_nothing_is_shown(world):
    numbers = world.load()
    assert numbers.problems == []  # A judgment without a file is normal
    assert world.decide(numbers) == NumberDecision(
        NumberStatus.NOT_CHECKED, hidden_because=HiddenReason.NOT_CHECKED
    )
    assert world.decide(numbers, 3) == NumberDecision(
        NumberStatus.NOT_DETECTED, hidden_because=HiddenReason.NO_NUMBER_DETECTED
    )


def test_a_review_counts_only_for_its_own_paragraph_and_judgment(world):
    world.write(entry())
    numbers = world.load()
    assert world.decide(numbers) == SHOWN
    assert world.decide(numbers, 2).number is None
    assert world.decide(numbers, 1, OTHER).number is None


def test_a_number_used_twice_waits_for_the_opinion_parts(world):
    world.write(entry(position=4))
    decision = world.decide(world.load(), 4)
    assert decision == NumberDecision(
        NumberStatus.CHECKED, hidden_because=HiddenReason.NUMBER_NOT_UNIQUE
    )


@pytest.mark.parametrize("status", ["not_checked", "not_detected", "flagged", "wrong"])
def test_a_decision_cannot_hold_a_number_that_is_not_allowed(status):
    with pytest.raises(ValueError):
        NumberDecision(status, number="8")


def test_a_decision_has_a_number_or_a_reason():
    with pytest.raises(ValueError):
        NumberDecision(NumberStatus.CHECKED)
    with pytest.raises(ValueError):
        NumberDecision(NumberStatus.CHECKED, "8", HiddenReason.FLAGGED)


# --- The file format ---


def refused(world, message: str) -> None:
    """The whole file is refused, and another judgment still works."""
    world.write(entry(), cnr=OTHER)
    numbers = world.load()
    [problem] = numbers.problems
    assert (problem.kind, problem.cnr) == ("review file refused", CNR)
    assert message in problem.detail
    decision = world.decide(numbers)
    assert (decision.number, decision.hidden_because) == (None, HiddenReason.REVIEW_FILE_REFUSED)
    assert world.decide(numbers, 1, OTHER) == SHOWN
    assert world.logged() == []


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"status": "verified"}, "status"),
        ({"status": "not_checked"}, "status"),
        ({"status": "not_detected"}, "status"),
        ({"detected_number": None}, "detected_number"),
        ({"detected_number": ""}, "detected_number"),
        ({"detected_number": "8 9"}, "detected_number"),
        ({"text_sha256": "abc"}, "text_sha256"),
        ({"pdf_sha256": None}, "pdf_sha256"),
        ({"opening": ""}, "opening"),
        ({"opening": LONG[:61]}, "opening"),
        ({"reason": "  "}, "reason"),
        ({"set_by": "Asha Rao"}, "set_by"),
        ({"set_by": "someone@example.org"}, "set_by"),
        ({"set_on": "yesterday"}, "set_on"),
        ({"review": 2}, "without a gap"),
        ({"review": "1"}, "review"),
        ({"outdated": None}, "Extra inputs"),
        ({"set_by": "claude"}, "claude may not set checked"),
        ({"set_by": "screening", "status": "wrong"}, "screening may not set wrong"),
        ({"set_by": "claude", "status": "less_precise"}, "claude may not set less_precise"),
    ],
)
def test_an_invalid_review_refuses_the_file(world, changes, message):
    world.write(entry(review(**changes)))
    refused(world, message)


@pytest.mark.parametrize("field", list(review()))
def test_every_field_is_required(world, field):
    incomplete = review()
    del incomplete[field]
    world.write(entry(incomplete))
    refused(world, field)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"format_version": 2}, "format_version"),
        ({"parts": [{"first_position": 1}]}, "parts"),
        ({"notes": "x"}, "Extra inputs"),
    ],
)
def test_an_invalid_file_is_refused(world, changes, message):
    world.write(entry(), **changes)
    refused(world, message)


def test_a_file_named_after_another_judgment_is_refused(world):
    world.write(entry(), cnr=OTHER)
    (world.reviews / f"{OTHER}.json").rename(world.reviews / f"{CNR}.json")
    refused(world, f"contains the reviews of {OTHER}")


def test_two_entries_for_one_paragraph_are_refused(world):
    # Neither is chosen, even though one of them would allow the number
    world.write(entry(flag()), entry())
    refused(world, "two entries")


def test_an_entry_without_reviews_is_refused(world):
    world.write({"position": 1, "reviews": []})
    refused(world, "reviews")


def test_a_repeated_json_key_is_refused(world):
    world.write(entry())
    path = world.reviews / f"{CNR}.json"
    text = path.read_text(encoding="utf-8")
    text = text.replace('"status": "checked"', '"status": "wrong", "status": "checked"')
    path.write_text(text, encoding="utf-8")
    refused(world, "key appears twice")


@pytest.mark.parametrize("content", [b"", b"{", b"[]", b"\xff\xfe", b"[" * 100_000])
def test_an_unreadable_file_is_refused(world, content):
    (world.reviews / f"{CNR}.json").write_bytes(content)
    refused(world, "")


def test_a_problem_never_repeats_the_content(world):
    world.write(entry(review(opening="SECRET WORDS " * 10, status="SECRET")))
    [problem] = world.load().problems
    assert "SECRET" not in str(problem)


# --- History and changes of status ---


@pytest.mark.parametrize("human", ["checked", "less_precise", "wrong"])
@pytest.mark.parametrize("by", ["claude", "screening"])
def test_only_the_owner_replaces_a_human_result(world, human, by):
    world.write(entry(review(status=human), flag(2, by)))
    refused(world, f"{by} may not replace a human result")


@pytest.mark.parametrize("first", ["flagged", "checked", "less_precise", "wrong"])
@pytest.mark.parametrize("second", ["flagged", "checked", "less_precise", "wrong"])
def test_the_owner_may_change_every_status_and_the_newest_counts(world, first, second):
    world.write(entry(review(1, status=first), review(2, status=second, reason="Looked again")))
    numbers = world.load()
    assert numbers.problems == []
    decision = world.decide(numbers)
    assert decision.status == second
    assert (decision.number == "8") == (second in ("checked", "less_precise"))


@pytest.mark.parametrize("by", ["claude", "screening", "project owner"])
def test_anyone_may_flag(world, by):
    world.write(entry(flag(1, by), flag(2, by, "Another doubt")))
    assert world.load().problems == []


def test_a_second_flag_needs_a_new_reason(world):
    world.write(entry(flag(1), flag(2)))
    refused(world, "needs a new reason")


def test_reviews_must_be_in_order(world):
    world.write(entry(review(1, set_on="2026-12-29"), review(2, set_on="2026-12-28")))
    refused(world, "oldest to the newest")


# --- A changed source ---

CHANGES = {
    "text": ({"text": LONG + "More."}, ["text"]),
    "opening": ({"text": "8. B" + LONG[4:]}, ["text", "opening"]),
    "number": ({"paragraph_number": "7"}, ["detected_number"]),
    "number gone": ({"paragraph_number": None}, ["detected_number"]),
    "pdf": ({"pdf_sha256": "0" * 64}, ["pdf"]),
}
BACK = {"text": LONG, "paragraph_number": "8", "pdf_sha256": sha(PDF)}


@pytest.mark.parametrize("found_by", ["loader", "request", "check"])
@pytest.mark.parametrize("name", CHANGES)
def test_a_review_stays_invalid_when_the_old_source_returns(world, name, found_by):
    values, changed = CHANGES[name]
    world.write(entry())
    file_before = (world.reviews / f"{CNR}.json").read_bytes()
    numbers = world.load()
    assert world.decide(numbers) == SHOWN

    world.change(**values)
    if found_by == "request":
        decision = world.decide(numbers)
        assert decision.number is None
        assert decision.hidden_because == HiddenReason.REVIEW_OUTDATED
    else:
        [problem] = world.load(found_by=found_by).problems
        assert "review 1 (checked) is no longer valid" in problem.detail
    [line] = world.logged()
    assert (line["cnr"], line["position"], line["review"]) == (CNR, 1, 1)
    assert (line["changed"], line["found_by"]) == (changed, found_by)

    world.change(**BACK)
    assert world.decide(numbers) == OUTDATED  # The program that was running all the time
    restarted = world.load()
    assert world.decide(restarted) == OUTDATED
    assert [p.kind for p in restarted.problems] == ["review outdated"]
    assert len(world.logged()) == 1
    assert (world.reviews / f"{CNR}.json").read_bytes() == file_before


def test_a_fresh_review_brings_the_number_back_and_keeps_the_history(world):
    world.write(entry())
    world.change(text="Other.")
    world.load()
    world.change(**BACK)
    log = world.log.read_bytes()
    world.write(entry(review(1), review(2, reason="Checked again")))
    numbers = world.load()
    assert numbers.problems == []
    assert world.decide(numbers) == SHOWN
    assert world.log.read_bytes() == log


def test_there_is_no_way_back_to_an_older_review(world):
    # Review 1 fits today's text, but the newest review does not
    world.write(entry(review(1), review(2, text_sha256="0" * 64)))
    assert world.decide(world.load()) == OUTDATED


def test_after_an_invalidation_claude_may_flag_again(world):
    world.write(entry())
    world.change(text="Other.")
    world.load()
    new = flag(2) | {"text_sha256": text_checksum("Other."), "opening": "Other."}
    world.write(entry(review(1), new))
    numbers = world.load()
    assert numbers.problems == []
    assert world.decide(numbers).status == NumberStatus.FLAGGED


def test_a_wrong_opening_invalidates_only_that_review(world):
    world.write(entry(review(opening="9. Something else")), entry(position=2))
    numbers = world.load()
    assert world.decide(numbers) == OUTDATED
    assert world.decide(numbers, 2) == NumberDecision(NumberStatus.CHECKED, "9")
    assert [line["changed"] for line in world.logged()] == [["opening"]]
    # Correcting the logged review does not help. It needs a new one.
    world.write(entry(review()), entry(position=2))
    assert "edited or deleted" in world.load().problems[0].detail


@pytest.mark.parametrize("position", [6, 99])
def test_a_paragraph_that_is_gone_or_not_the_courts_text_is_logged(world, position):
    world.write({"position": position, "reviews": [review()]})
    assert [p.kind for p in world.load().problems] == ["review outdated"]
    assert [line["changed"] for line in world.logged()] == [["paragraph"]]


def test_an_empty_database_cancels_no_reviews(world):
    world.write(entry())
    with Session(world.engine) as session, session.begin():
        session.execute(delete(Judgment).where(Judgment.cnr == CNR))
    assert [p.kind for p in world.load().problems] == ["not compared"]
    assert world.logged() == []


@pytest.mark.parametrize("damage", ["edited", "deleted", "file deleted"])
def test_a_logged_review_cannot_be_edited_or_deleted(world, damage):
    world.write(entry(review(1), review(2)))
    world.change(text="Other.")
    world.load()
    world.change(**BACK)
    if damage == "edited":
        world.write(entry(review(1), review(2, reason="Something else")))
    elif damage == "deleted":
        world.write(entry(review(1)))
    else:
        (world.reviews / f"{CNR}.json").unlink()
    numbers = world.load()
    assert [p.kind for p in numbers.problems] == ["review file refused"]
    assert world.decide(numbers).hidden_because == HiddenReason.REVIEW_FILE_REFUSED


# --- The PDF on disk ---


def test_a_missing_pdf_hides_the_number_until_it_returns(world):
    world.write(entry())
    numbers = world.load()
    pdf = world.pdfs / "2023_1_EN.pdf"
    away = pdf.rename(world.folder / "away.pdf")
    hidden = NumberDecision(NumberStatus.CHECKED, hidden_because=HiddenReason.PDF_MISSING)
    assert world.decide(numbers) == hidden
    restarted = world.load()
    assert world.decide(restarted) == hidden
    [problem] = restarted.problems
    assert (problem.kind, problem.cnr) == ("pdf missing", CNR)
    assert problem.detail == "2023_1_EN.pdf"
    away.rename(pdf)
    assert world.decide(numbers) == world.decide(restarted) == SHOWN
    assert world.logged() == []


def test_an_unreadable_pdf_hides_the_number_without_logging(world):
    world.write(entry())
    pdf = world.pdfs / "2023_1_EN.pdf"
    pdf.unlink()
    pdf.mkdir()  # Opening a folder fails on every system
    numbers = world.load()
    assert world.decide(numbers).hidden_because == HiddenReason.PDF_UNREADABLE
    assert [p.kind for p in numbers.problems] == ["pdf unreadable"]
    assert world.logged() == []


@pytest.mark.parametrize("restart", [True, False])
def test_another_pdf_invalidates_the_review_for_good(world, restart):
    world.write(entry())
    numbers = world.load()
    pdf = world.pdfs / "2023_1_EN.pdf"
    pdf.write_bytes(b"another file")
    if restart:
        numbers = world.load()
    assert world.decide(numbers) == OUTDATED
    pdf.write_bytes(PDF)
    assert world.decide(numbers) == world.decide(world.load()) == OUTDATED
    [line] = world.logged()
    assert (line["changed"], line["found_pdf_sha256"]) == (["pdf"], sha(b"another file"))


def test_a_changed_text_is_logged_even_when_the_pdf_is_missing(world):
    world.write(entry())
    numbers = world.load()
    (world.pdfs / "2023_1_EN.pdf").unlink()
    world.change(text="Other.")
    assert world.decide(numbers) == OUTDATED
    assert [line["changed"] for line in world.logged()] == [["text", "opening"]]


# --- The log ---


@pytest.mark.parametrize(
    "content", [None, b'{"cnr": "TEST', b"{}\n", b"\n", b"<<<<<<< HEAD\n", b"\xff\n"]
)
def test_a_missing_or_damaged_log_shows_no_numbers(world, content):
    world.write(entry())
    world.log.unlink() if content is None else world.log.write_bytes(content)
    numbers = world.load()
    assert numbers.numbers_off
    assert [p.kind for p in numbers.problems] == ["log unavailable"]
    decision = world.decide(numbers)
    assert (decision.number, decision.hidden_because) == (None, HiddenReason.LOG_UNAVAILABLE)


def test_a_read_only_log_shows_no_numbers(world):
    world.write(entry())
    world.log.chmod(0o444)
    try:
        assert world.load().numbers_off
    finally:
        world.log.chmod(0o666)


def test_a_log_damaged_while_running_shows_no_numbers_until_the_next_start(world):
    world.write(entry())
    numbers = world.load()
    world.log.write_bytes(b"half")
    assert world.decide(numbers).hidden_because == HiddenReason.LOG_UNAVAILABLE
    world.log.write_bytes(b"")
    assert world.decide(numbers).hidden_because == HiddenReason.LOG_UNAVAILABLE
    assert world.decide(world.load()) == SHOWN


def test_the_line_is_saved_before_the_decision_is_returned(world, monkeypatch):
    world.write(entry())
    numbers = world.load()
    world.change(text="Other.")
    events = []
    real = durable_log.os.fsync
    monkeypatch.setattr(durable_log.os, "fsync", lambda fd: (real(fd), events.append("saved")))
    source = world.source(1)
    events.append(numbers.decide(*source))
    assert events == ["saved", OUTDATED]


def test_no_decision_is_returned_when_the_line_cannot_be_saved(world, monkeypatch):
    world.write(entry(), entry(position=2))
    numbers = world.load()
    world.change(text="Other.")

    def fail(fd):
        raise OSError(5, "disk error")

    with monkeypatch.context() as patch:
        patch.setattr(durable_log.os, "fsync", fail)
        with pytest.raises(LogError):
            world.decide(numbers)
    assert world.log.read_bytes() == b""
    # Other paragraphs lose their number too, until the next start
    assert world.decide(numbers, 2).hidden_because == HiddenReason.LOG_UNAVAILABLE
    # The disk works again: now the line is saved
    assert world.decide(numbers).number is None
    assert len(world.logged()) == 1


def test_the_loader_shows_no_numbers_when_it_cannot_save(world, monkeypatch):
    world.write(entry(), entry(position=2))
    world.change(text="Other.")
    with monkeypatch.context() as patch:
        patch.setattr(durable_log.os, "fsync", lambda fd: (_ for _ in ()).throw(OSError(5, "x")))
        numbers = world.load()
    assert numbers.numbers_off
    assert world.decide(numbers, 2).number is None


def test_many_requests_find_the_same_change_at_once(world):
    world.write(entry())
    numbers = world.load()
    world.change(text="Other.")
    source, gate, found = world.source(1), threading.Barrier(8), []

    def request() -> None:
        gate.wait()
        found.append(numbers.decide(*source))

    threads = [threading.Thread(target=request) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert found == [OUTDATED] * 8
    assert len(world.logged()) == 1


def test_a_second_line_for_the_same_review_is_harmless(world):
    world.write(entry())
    world.change(text="Other.")
    world.load()
    world.log.write_bytes(world.log.read_bytes() * 2)
    assert world.decide(world.load()) == OUTDATED


def test_the_log_message_holds_no_judgment_text(world, caplog):
    world.write(entry())
    world.change(text="SECRET WORDS")
    world.load()
    assert "no longer valid: text, opening" in caplog.text
    assert "SECRET" not in caplog.text


# --- The command, also as a separate program ---


@pytest.fixture
def settings(world, monkeypatch):
    monkeypatch.setenv("NYAYALENS_DATABASE_URL", world.url)
    monkeypatch.setenv("NYAYALENS_DATA_DIR", str(world.folder / "data"))
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_check_reports_and_logs(world, settings, capsys):
    world.write(entry(flag()), entry(position=2))
    assert command.main(["check"], world.reviews) == 0
    assert "Paragraphs with a review: 2" in capsys.readouterr().out
    world.change(text="Other.")
    assert command.main(["check"], world.reviews) == 1
    assert "[review outdated] TEST000000000001 position 1" in capsys.readouterr().out
    assert [line["found_by"] for line in world.logged()] == ["check"]


def test_check_reports_a_missing_pdf(world, settings, capsys):
    world.write(entry())
    (world.pdfs / "2023_1_EN.pdf").unlink()
    assert command.main(["check"], world.reviews) == 1
    assert "2023_1_EN.pdf" in capsys.readouterr().out


def test_check_stops_without_a_database(world, settings, monkeypatch, capsys):
    monkeypatch.setenv("NYAYALENS_DATABASE_URL", f"sqlite:///{world.folder.as_posix()}/no.db")
    get_settings.cache_clear()
    world.write(entry())
    assert command.main(["check"], world.reviews) == 2
    assert not (world.folder / "no.db").exists()
    assert world.logged() == []


def test_a_running_app_and_a_separate_check_work_on_the_same_log(world, settings):
    everything = [entry(position=p) for p in (1, 2, 4, 5)]
    world.write(*everything)
    world.write(*everything, cnr=OTHER)
    numbers = world.load()
    with Session(world.engine) as session, session.begin():
        session.execute(update(Judgment).values(pdf_sha256="0" * 64))
    sources = [world.source(p, cnr) for cnr in (CNR, OTHER) for p in (1, 2, 4, 5)]
    code = (
        "import sys; from pathlib import Path; from app.citation.__main__ import main; "
        "print('ready', flush=True); sys.stdin.readline(); "
        "sys.exit(main(['check'], Path(sys.argv[1])))"
    )
    checks = [
        subprocess.Popen(
            [sys.executable, "-B", "-c", code, str(world.reviews)],
            cwd=REVIEWS_DIR.parents[2],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )
        for _ in range(2)
    ]
    for check in checks:
        assert check.stdout.readline().strip() == "ready"
    for check in checks:  # Now everyone starts at the same moment
        check.stdin.write("go\n")
        check.stdin.flush()
    while any(check.poll() is None for check in checks):
        for source in sources:
            assert numbers.decide(*source) in (SHOWN, OUTDATED)
    for check in checks:
        check.communicate()
    assert [check.returncode for check in checks] == [1, 1]
    lines = world.logged()
    assert len(lines) == 8
    assert len({(line["cnr"], line["position"]) for line in lines}) == 8


def test_a_running_app_sees_what_a_separate_check_logged(world, settings):
    world.write(entry())
    numbers = world.load()
    world.change(text="Other.")
    assert command.main(["check"], world.reviews) == 1
    world.change(**BACK)
    assert world.decide(numbers) == OUTDATED


# --- Nothing else changes, and the committed files ---


def test_the_database_is_only_read(world):
    world.write(entry())
    world.change(text="Other.")
    statements = []

    @event.listens_for(world.engine, "before_cursor_execute")
    def remember(conn, cursor, statement, *rest) -> None:
        statements.append(statement.split()[0].upper())

    numbers = world.load()
    world.decide(numbers)
    assert statements and set(statements) == {"SELECT"}


def test_the_committed_review_files_are_valid():
    files = [read_review_file(path) for path in sorted(REVIEWS_DIR.glob("*.json"))]
    log = REVIEWS_DIR / "invalidations.jsonl"
    for line in log.read_text(encoding="utf-8").splitlines():
        Invalidation.model_validate_json(line)
    known = {(f.cnr, p.position): p.reviews[0] for f in files for p in f.paragraphs}
    for (cnr, position), number in {
        ("ESCR010001792019", 40): "3.5.2",
        ("ESCR010003892022", 34): "6",
        ("ESCR010003202019", 52): "8",
        ("ESCR010007912023", 86): "23",
        ("ESCR010007912023", 94): "30",
    }.items():
        first = known[cnr, position]
        assert (first.detected_number, first.status, first.set_by) == (number, "flagged", "claude")
        assert first.set_on == date(2026, 12, 27)

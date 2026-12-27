"""Fixed notes for judgments in which the judges did not agree. Never written by the model."""

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.answer.evidence import ParagraphNumbers
from app.answer.opinions import Opinions
from app.answer.schemas import DividedNote, NoteQuote, NoteView, place_text
from app.db.models import Judgment, Paragraph
from app.embedding.store import text_checksum
from app.retrieval.sources import JudgmentSource, ParagraphSource


class NoteError(Exception):
    """The label file does not match the database."""


def load_notes(
    engine: Engine, opinions: Opinions, numbers: ParagraphNumbers
) -> dict[str, DividedNote]:
    """Every quote must be in the stored paragraph. Otherwise nothing starts."""
    notes = {}
    with Session(engine) as session:
        for cnr, line in opinions.dissents.items():
            notes[cnr] = _note(_judgment(session, cnr), line)
        for cnr, note in opinions.divided.items():
            judgment = _judgment(session, cnr)
            views = [
                NoteView(
                    heading=part.heading,
                    quotes=[
                        _quote(session, judgment, item.position, item.quote, numbers)
                        for item in part.quotes
                    ],
                )
                for part in note.parts
            ]
            notes[cnr] = _note(judgment, note.summary, views)
    return notes


def _judgment(session: Session, cnr: str) -> Judgment:
    judgment = session.scalar(select(Judgment).where(Judgment.cnr == cnr))
    if judgment is None:
        raise NoteError(f"{cnr} is not in the database")
    return judgment


def _note(judgment: Judgment, summary: str, views: list[NoteView] | None = None) -> DividedNote:
    return DividedNote(
        judgment_title=judgment.title,
        citation=judgment.neutral_citation or judgment.scr_citation,
        source_url=judgment.source_url,
        summary=summary,
        views=views or [],
    )


def _quote(
    session: Session, judgment: Judgment, position: int, quote: str, numbers: ParagraphNumbers
) -> NoteQuote:
    paragraph = session.scalar(
        select(Paragraph).where(
            Paragraph.judgment_id == judgment.id, Paragraph.position == position
        )
    )
    if paragraph is None or quote not in " ".join(paragraph.text.split()):
        raise NoteError(f"{judgment.cnr} position {position} does not contain the note's quote")
    source = ParagraphSource(
        paragraph_id=paragraph.id,
        position=position,
        detected_number=paragraph.paragraph_number,
        page_start=paragraph.page_start,
        page_end=paragraph.page_end,
        text=paragraph.text,
        char_start=0,
        char_end=len(paragraph.text),
    )
    details = JudgmentSource(
        cnr=judgment.cnr,
        dataset_path=judgment.dataset_path,
        title=judgment.title,
        neutral_citation=judgment.neutral_citation,
        scr_citation=judgment.scr_citation,
        decision_date=judgment.decision_date,
        source_url=judgment.source_url,
        pdf_sha256=judgment.pdf_sha256 or "",
        license=judgment.license,
    )
    number = numbers.number(details, source, text_checksum(paragraph.text))
    return NoteQuote(
        quote=quote,
        cnr=judgment.cnr,
        position=position,
        place=place_text(number, paragraph.page_start, paragraph.page_end),
    )

"""Questions and the verifier demo. Only for this computer: there are no accounts yet."""

import ipaddress
import logging
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.answer.demo import DemoCase, DemoError, run_demo
from app.answer.flow import MAX_QUESTION_LENGTH, AnswerFlow
from app.answer.loading import load_flow, read_paragraph
from app.answer.quote_page import ReadLines, add_quote_pages, pdf_lines
from app.answer.schemas import Answer
from app.core.config import Settings
from app.db.models import Judgment
from app.db.session import create_db_engine, schema_problem
from app.embedding.__main__ import read_only
from app.retrieval.__main__ import CHUNK_SET

logger = logging.getLogger(__name__)
LOCAL_NAMES = {"localhost", "127.0.0.1", "::1"}
NOT_READY = "The judgments are not ready on this computer. Follow the setup steps in README.md."

# What the check says, in words for a reader. The first match counts
SIMPLE_REASONS = (
    ("not word for word", "The AI changed or shortened the quote, so it does not match."),
    ("not an ID", "The AI named a source that we did not give it."),
    ("not in the database", "The paragraph does not exist in our database."),
    ("needs at least", "The quote was too short to prove anything."),
    ("has no quote", "The AI gave no quote for this."),
    ("another case", "The AI used another case than the one in the question."),
    ("mixes", "It mixed different speakers or opinions in one claim."),
    ("separate opinion must", "It did not say that this is one judge's opinion, not the court's."),
    ("argument", "This was only a party's argument, not the court's answer."),
    ("speaks of one judge", "It named one judge, but this is the opinion of the whole court."),
    ("repeats an earlier", "It repeated another point."),
    ("names a case", "The AI named a case that it was not allowed to name."),
    ("paragraph or page number", "The AI wrote a paragraph or page number itself."),
    ("citation or a link", "The AI wrote a citation or a link itself."),
    ("user's own case", "It spoke about a personal case instead of the general rule."),
    ("claim is empty", "The AI wrote nothing here."),
    ("says the opposite", "The AI check found that it says the opposite of the court."),
    ("AI check", "The AI check found that the quote does not support the claim."),
)


def simple_reasons(reasons: list[str]) -> list[str]:
    simple = [next((text for sign, text in SIMPLE_REASONS if sign in r), r) for r in reasons]
    return list(dict.fromkeys(simple))


class AnswerService:
    """Loads the models and judgments once, and answers one question at a time."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._loading = threading.Lock()
        self._answering = threading.Lock()  # Also stops a double click from using the limit twice
        self._engine: Engine | None = None
        self._flow: AnswerFlow | None = None
        self._read_lines: ReadLines = pdf_lines(self._find_pdf)

    @asynccontextmanager
    async def lifespan(self, app: FastAPI) -> AsyncIterator[None]:
        # In the background, so the API answers at once and the first question waits less
        threading.Thread(target=self._warm_up, daemon=True).start()
        yield

    def _warm_up(self) -> None:
        try:
            self._load()
        except HTTPException:
            pass  # Logged in _load, and shown when a question is asked

    def _load(self) -> tuple[AnswerFlow, Engine]:
        with self._loading:
            if self._flow is None or self._engine is None:
                try:
                    engine = create_db_engine(read_only(self._settings.database_url))
                    if problem := schema_problem(engine):
                        raise RuntimeError(problem)
                    self._flow, self._engine = load_flow(self._settings, engine), engine
                except Exception as error:
                    logger.error("the answer flow could not be loaded", exc_info=error)
                    raise HTTPException(503, NOT_READY) from None
            return self._flow, self._engine

    def ask(self, question: str) -> Answer:
        flow, _ = self._load()
        with self._answering:
            return add_quote_pages(flow.run(question), self._read_lines)

    def _find_pdf(self, cnr: str) -> tuple[Path, str] | None:
        _, engine = self._load()
        with Session(engine) as session:
            found = session.execute(
                select(Judgment.dataset_path, Judgment.pdf_sha256).where(Judgment.cnr == cnr)
            ).first()
        if found is None or found.pdf_sha256 is None:
            return None
        folder = self._settings.data_dir / "raw" / "pdfs"
        return folder / f"{found.dataset_path}_EN.pdf", found.pdf_sha256

    def demo(self, cnr: str, position: int, quote: str) -> list[DemoCase]:
        _, engine = self._load()
        return run_demo(
            engine, CHUNK_SET, cnr, position, quote, lambda c, p: read_paragraph(engine, c, p)
        )


def only_this_computer(request: Request) -> None:
    """The address must be local, and so must the name, which stops tricks with foreign names."""
    try:
        local = request.client is not None and ipaddress.ip_address(request.client.host).is_loopback
    except ValueError:
        local = False
    if not local or request.url.hostname not in LOCAL_NAMES:
        raise HTTPException(403, "This works only on the computer that runs NyayaLens.")


def get_service(request: Request) -> AnswerService:
    return request.app.state.answers


router = APIRouter(tags=["answers"], dependencies=[Depends(only_this_computer)])
Service = Annotated[AnswerService, Depends(get_service)]


class _Request(BaseModel):
    model_config = ConfigDict(extra="forbid")


class QuestionRequest(_Request):
    question: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_QUESTION_LENGTH),
    ]


class DemoRequest(_Request):
    """A quote from an answer on the page."""

    cnr: Annotated[str, StringConstraints(pattern=r"^[A-Z0-9]{16}$")]
    position: Annotated[int, Field(ge=1, le=100_000)]
    quote: Annotated[str, StringConstraints(min_length=1, max_length=5000)]


class DemoResponse(BaseModel):
    demo: Literal[True] = True
    cases: list[DemoCase]


# Not async: the work is slow, so FastAPI runs it in a thread and other requests go on
@router.post("/answers")
def ask(body: QuestionRequest, service: Service) -> Answer:
    answer = service.ask(body.question)
    if answer.status == "unavailable":
        if answer.retry_after is not None:
            wait = {"Retry-After": str(answer.retry_after)}
            raise HTTPException(429, answer.message, headers=wait)
        raise HTTPException(503, answer.message)
    # Without the sentence: it failed, and it can hold an invented number or case name
    removed = [
        claim.model_copy(update={"claim": "", "reasons": simple_reasons(claim.reasons)})
        for claim in answer.removed
    ]
    return answer.model_copy(update={"removed": removed})


@router.post("/verifier-demo")
def verifier_demo(body: DemoRequest, service: Service) -> DemoResponse:
    """Runs the real check on changed copies of a quote. Never calls the AI service."""
    try:
        cases = service.demo(body.cnr, body.position, body.quote)
    except DemoError:
        raise HTTPException(404, "This quote is not in our judgments.") from None
    simple = [case.model_copy(update={"reasons": simple_reasons(case.reasons)}) for case in cases]
    return DemoResponse(cases=simple)

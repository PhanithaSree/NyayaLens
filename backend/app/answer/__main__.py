"""Command: python -m app.answer "question" [--details]"""

import argparse
import sys
import textwrap
from pathlib import Path

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.answer.cache import ReplyCache
from app.answer.evidence import MAX_CHUNKS, ParagraphNumbers, choose_evidence, load_results
from app.answer.flow import AnswerFlow, Parts
from app.answer.groq import GroqClient
from app.answer.notes import load_notes
from app.answer.opinions import load_opinions
from app.answer.schemas import Answer, Support
from app.citation.numbers import ReviewedNumbers
from app.core.config import BACKEND_DIR, Settings, get_settings
from app.db.models import Judgment, Paragraph
from app.db.session import create_db_engine, schema_problem
from app.embedding.__main__ import read_only
from app.embedding.embedder import load_embedder
from app.embedding.models import SPECS
from app.embedding.store import EmbeddingFileStore
from app.retrieval.__main__ import CHUNK_SET
from app.retrieval.bm25 import load_bm25
from app.retrieval.hybrid import HybridSearcher
from app.retrieval.search import load_searcher
from app.retrieval.sources import trace_hits

SUPPORT_TEXTS = {
    Support.FULL: "AI thinks this supports the summary",
    Support.PARTLY: "AI thinks this only partly supports the summary",
}
REVIEWS_DIR: Path = BACKEND_DIR / "app" / "citation" / "reviews"


def read_paragraph(engine: Engine, cnr: str, position: int) -> str | None:
    with Session(engine) as session:
        return session.scalar(
            select(Paragraph.text)
            .join(Judgment, Judgment.id == Paragraph.judgment_id)
            .where(Judgment.cnr == cnr, Paragraph.position == position)
        )


def load_flow(settings: Settings, engine: Engine) -> AnswerFlow:
    spec = SPECS[CHUNK_SET]
    data = settings.data_dir
    embedder = load_embedder(spec, data / "models")
    semantic = load_searcher(engine, EmbeddingFileStore(data / "embeddings", spec))
    hybrid = HybridSearcher(embedder.embed_question, semantic, load_bm25(engine, CHUNK_SET))
    opinions = load_opinions()

    def count_tokens(text: str) -> int:
        return len(embedder.tokenize([text])[0])

    def find_evidence(question: str):
        hits = [result.hit for result in hybrid.search(question, MAX_CHUNKS)]
        return choose_evidence(trace_hits(engine, hits), opinions, count_tokens)

    reviews = ReviewedNumbers(engine, REVIEWS_DIR, data / "raw" / "pdfs")
    numbers = ParagraphNumbers(reviews, load_results(data / "reports" / "numbering"))
    return AnswerFlow(
        Parts(
            find_evidence=find_evidence,
            ask_model=GroqClient(settings.groq_api_key),
            count_tokens=count_tokens,
            read_paragraph=lambda cnr, position: read_paragraph(engine, cnr, position),
            numbers=numbers,
            cache=ReplyCache(data / "answer_cache"),
            notes=load_notes(engine, opinions, numbers),
        )
    )


def show(answer: Answer, details: bool) -> None:
    def line(text: str, indent: int = 0) -> None:
        space = " " * indent
        print(textwrap.fill(text, 100, initial_indent=space, subsequent_indent=space))

    line(answer.message)
    for number, claim in enumerate(answer.claims, start=1):
        print()
        print(f"{number}.")
        for quote in claim.quotes:  # The quote first, because it is the stronger evidence
            line(f"“{quote.quote}”", 3)
            line(f"{quote.judgment_title}, {quote.citation}, {quote.place}", 3)
            line(f"Speaker: {quote.speaker_note}", 3)
            if quote.opinion_label:
                line(f"! {quote.opinion_label}", 3)
            line("Code check: this quote is in the judgment", 3)
            if quote.support is None:
                line("Support not checked", 3)
            else:
                text = f"{SUPPORT_TEXTS[quote.support]} (can be wrong)."
                line(f"{text} {quote.support_reason}", 3)
        line(f"AI summary: {claim.claim}", 3)
    for note in answer.notes:
        print()
        line(f"NOTE ON {note.judgment_title}, {note.citation}")
        line("A fixed note with quotes from the judgment, not generated for this question.")
        line(note.summary)
        for view in note.views:
            line(f"{view.heading}:", 3)
            for quote in view.quotes:
                line(f"“{quote.quote}” ({quote.place})", 6)
    if details:
        for claim in answer.removed:
            print()
            line(f"REMOVED: {claim.claim}")
            for reason in claim.reasons:
                line(f"- {reason}", 3)
    print()
    for text in [*answer.warnings, *answer.notices]:
        line(f"* {text}")
    if details:
        usage = answer.usage
        print(
            f"\nLLM calls: {answer.llm_calls}, from cache: {answer.from_cache}, tokens:"
            f" {usage.prompt_tokens} in + {usage.completion_tokens} out"
            f" (of which {usage.reasoning_tokens} reasoning) = {usage.total}"
        )
        print(f"Seconds: {answer.seconds}")


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m app.answer")
    parser.add_argument("question")
    parser.add_argument("--details", action="store_true", help="removed claims, tokens and time")
    options = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    settings = get_settings()
    engine = create_db_engine(read_only(settings.database_url))
    if problem := schema_problem(engine):
        print(problem, file=sys.stderr)
        return 2
    show(load_flow(settings, engine).run(options.question), options.details)
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Command: python -m app.answer "question" [--details]"""

import argparse
import sys
import textwrap

from app.answer.loading import load_flow
from app.answer.schemas import Answer, Support
from app.core.config import get_settings
from app.db.session import create_db_engine, schema_problem
from app.embedding.__main__ import read_only

SUPPORT_TEXTS = {
    Support.FULL: "AI thinks this supports the summary",
    Support.PARTLY: "AI thinks this only partly supports the summary",
}


def show(answer: Answer, details: bool) -> None:
    def line(text: str, indent: int = 0) -> None:
        space = " " * indent
        print(textwrap.fill(text, 100, initial_indent=space, subsequent_indent=space))

    line(answer.message)
    if answer.claims and not answer.has_direct_answer:
        line("We found no direct answer. These related points may help.")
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

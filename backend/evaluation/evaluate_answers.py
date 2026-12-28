"""Command: python -m evaluation.evaluate_answers [--set fixes] [--summary]

Asks a set of questions once through the full system, on Groq's free plan. Every question is
saved at once, so a second start goes on with the questions that are missing.
--summary counts the saved answers and writes the review sheet. It asks nothing.

--set first is the first evaluation, our baseline. Its saved results are never changed.
--set fixes has 10 new questions and 5 problem questions, counted apart.
"""

import argparse
import hashlib
import json
import random
import subprocess
import sys
import time
from collections import Counter
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import httpx

from app.answer.flow import MAX_LLM_CALLS, MAX_TOKENS_OF_BOTH_CALLS, AnswerFlow
from app.answer.groq import MODEL, GroqClient
from app.answer.loading import load_flow
from app.answer.schemas import ModelAnswer
from app.core.config import BACKEND_DIR, get_settings
from app.db.session import create_db_engine
from app.embedding.__main__ import read_only
from app.retrieval.reranker import load_texts
from evaluation.evaluate import CHUNK_SET, QUESTIONS, problems

SETS = {"first": QUESTIONS, "fixes": QUESTIONS.with_name("questions-fixes.json")}

PAUSE = 62  # Seconds between questions: the free limit is per minute
SEED = 2026
SHEET_SIZE = 15
SHEET = BACKEND_DIR.parent / "docs" / "answer-review-sheet.md"
REFUSED = {"not_enough_evidence", "case_not_indexed"}
EARLIER = "May come from an earlier decision"


class RecordingTransport(httpx.HTTPTransport):
    """Keeps the status and the limits of each reply. Never the request: it holds the key."""

    def __init__(self) -> None:
        super().__init__()
        self.calls: list[dict] = []

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        started = time.perf_counter()
        response = super().handle_request(request)
        limits = {k: v for k, v in response.headers.items() if k.startswith("x-ratelimit")}
        if "retry-after" in response.headers:
            limits["retry-after"] = response.headers["retry-after"]
        seconds = round(time.perf_counter() - started, 2)
        self.calls.append({"status": response.status_code, "seconds": seconds, "limits": limits})
        return response


class RecordingFlow(AnswerFlow):
    """The normal flow. It also keeps what the check in code decided in each try."""

    def __init__(self, parts) -> None:
        self.checks: list[dict] = []
        super().__init__(parts)

    def _verify(self, state):
        update = super()._verify(state)
        if verified := update.get("verified"):
            self.checks.append(
                {
                    "passed": len(verified.kept),
                    "removed": [claim.model_dump(mode="json") for claim in verified.removed],
                }
            )
        return update


def recording_flow(settings, engine) -> tuple[RecordingFlow, RecordingTransport, list[dict]]:
    """The app's own flow, and the two lists in which its calls and replies are kept."""
    transport, replies = RecordingTransport(), []
    client = GroqClient(settings.groq_api_key, transport)

    def ask(messages, max_tokens, form=ModelAnswer):
        reply = client(messages, max_tokens, form)
        replies.append({"form": form.__name__, "reply": reply.answer.model_dump(mode="json")})
        return reply

    parts = replace(load_flow(settings, engine)._parts, ask_model=ask)
    return RecordingFlow(parts), transport, replies


def ask_all(path: Path, report: dict, questions: list[dict], flow, transport, replies) -> str:
    """Asks what is missing. Returns why it stopped, or an empty text."""
    done = {row["id"] for row in report["rows"]}
    todo = [question for question in questions if question["id"] not in done]
    for index, question in enumerate(todo):
        if index:
            time.sleep(PAUSE)
        for kept in (transport.calls, flow.checks, replies):
            kept.clear()
        answer = flow.run(question["question"])
        if transport.calls and transport.calls[-1]["status"] == 429 and not replies:
            return f"Question {question['id']}: limit reached, not saved. {answer.message}"
        if answer.status == "unavailable" and not transport.calls:
            return f"Question {question['id']}: nothing was sent, not saved. {answer.message}"
        row = {
            "id": question["id"],
            "answerable": question["answerable"],
            "question": question["question"],
            "answer": answer.model_dump(mode="json"),
            "code_checks": list(flow.checks),
            "model_replies": list(replies),
            "calls": list(transport.calls),
        }
        report["rows"].append(row)
        path.write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
        left = _requests_left(row)
        print(
            f"{question['id']:2} {answer.status:20} shown {len(answer.claims)}, "
            f"removed {len(answer.removed)}, tokens {answer.usage.total}, requests left {left}",
            flush=True,
        )
        missing = len(todo) - index - 1
        if left is not None and left < missing * MAX_LLM_CALLS:
            return f"Stopped: {left} requests are not surely enough for {missing} more questions."
    return ""


def _requests_left(row: dict) -> int | None:
    values = [call["limits"].get("x-ratelimit-remaining-requests") for call in row["calls"]]
    return int(values[-1]) if values and values[-1] is not None else None


# --- Counting ---


def summarize(rows: list[dict], questions: list[dict]) -> dict:
    expected = {
        question["id"]: {(p["cnr"], p["position"]) for p in question["expected"]}
        for question in questions
    }
    answerable = [row for row in rows if row["answerable"]]
    others = [row for row in rows if not row["answerable"]]
    shown = [(row, claim, quote) for row in rows for claim, quote in _quotes(row)]
    for_answerable = [(row, quote) for row, _, quote in shown if row["answerable"]]
    correct = [(r, q) for r, q in for_answerable if (q["cnr"], q["position"]) in expected[r["id"]]]
    tries = [check for row in rows for check in row["code_checks"]]
    removed = [claim for check in tries for claim in check["removed"]]
    support = Counter(
        result["support"]
        for row in rows
        for reply in row["model_replies"]
        if reply["form"] == "SupportReply"
        for result in reply["reply"]["results"]
    )
    tokens = [_tokens(row) for row in rows]
    seconds = [round(sum(row["answer"]["seconds"].values()), 1) for row in rows]
    return {
        "answerable": {
            "questions": len(answerable),
            "answered": [r["id"] for r in answerable if r["answer"]["status"] == "answered"],
            "not_answered": {
                r["id"]: r["answer"]["status"]
                for r in answerable
                if r["answer"]["status"] != "answered"
            },
            "shown_quotes": len(for_answerable),
            "quotes_from_an_expected_paragraph": len(correct),
            "questions_with_such_a_quote": sorted({row["id"] for row, _ in correct}),
        },
        "unanswerable": {
            "questions": len(others),
            "refused": [r["id"] for r in others if r["answer"]["status"] in REFUSED],
            "refused_by_the_model": [
                r["id"]
                for r in others
                if r["answer"]["status"] == "not_enough_evidence" and not _written(r)
            ],
            "answered": [r["id"] for r in others if r["answer"]["status"] == "answered"],
            "shown_quotes": len(shown) - len(for_answerable),
        },
        "claims": {
            "written_by_the_model": sum(_written(row) for row in rows),
            "of_these_in_a_second_try": sum(_written(row, second=True) for row in rows),
            "removed_by_code": len(removed),
            "removed_by_the_ai_check": sum(
                sum(check["passed"] for check in row["code_checks"][-1:])
                - len(row["answer"]["claims"])
                for row in rows
            ),
            "shown": sum(len(row["answer"]["claims"]) for row in rows),
            "reasons": Counter(r for claim in removed for r in claim["reasons"]).most_common(),
        },
        "ai_support_per_quote": {name: support[name] for name in ("full", "partly", "none")}
        | {"shown_but_not_checked": sum(quote["support"] is None for _, _, quote in shown)},
        "labels": {
            "shown_quotes": len(shown),
            "separate_or_divided_opinion": sum(bool(q["opinion_label"]) for _, _, q in shown),
            "may_come_from_an_earlier_decision": sum(
                q["speaker_note"].startswith(EARLIER) for _, _, q in shown
            ),
            "questions_with_a_fixed_note": [r["id"] for r in rows if r["answer"]["notes"]],
        },
        "cost": {
            "calls": sum(len(row["calls"]) for row in rows),
            "tokens": sum(tokens),
            "tokens_per_question": [min(tokens), round(sum(tokens) / len(tokens)), max(tokens)],
            "seconds_per_question": [
                min(seconds),
                round(sum(seconds) / len(seconds), 1),
                max(seconds),
            ],
        },
        "failures": {
            row["id"]: found
            for row in rows
            if (
                found := [f"status {c['status']}" for c in row["calls"] if c["status"] != 200]
                + row["answer"]["warnings"]
                + [row["answer"]["message"]] * (row["answer"]["status"] == "unavailable")
            )
        },
        "from_cache": [row["id"] for row in rows if row["answer"]["from_cache"]],
    }


def by_group(rows: list[dict], questions: list[dict]) -> dict:
    """New questions and problem questions are never counted together."""
    groups = list(dict.fromkeys(question.get("group") for question in questions))
    if groups == [None]:
        return summarize(rows, questions)
    ids = {g: {q["id"] for q in questions if q["group"] == g} for g in groups}
    return {g: summarize([row for row in rows if row["id"] in ids[g]], questions) for g in groups}


def _quotes(row: dict) -> list[tuple[dict, dict]]:
    return [(claim, quote) for claim in row["answer"]["claims"] for quote in claim["quotes"]]


def _tokens(row: dict) -> int:
    return row["answer"]["usage"]["prompt_tokens"] + row["answer"]["usage"]["completion_tokens"]


def _written(row: dict, second: bool = False) -> int:
    claims = [len(c["removed"]) + c["passed"] for c in row["code_checks"]]
    return sum(claims[1:] if second else claims)


# --- The review sheet ---


def review_sheet(rows: list[dict]) -> tuple[str, list[dict]]:
    """The sheet for a human, and apart from it what the AI thought, for a later comparison."""
    claims = [(row, claim) for row in rows for claim in row["answer"]["claims"]]
    chosen = random.Random(SEED).sample(claims, min(SHEET_SIZE, len(claims)))
    lines = [
        "# Review sheet: does the quote support the claim?",
        "",
        f"{len(chosen)} of {len(claims)} shown claims, chosen at random (seed {SEED}).",
        "",
        "- Compare the claim with the quote. Open the PDF if the quote alone is not clear.",
        "- Write one answer after each quote: **supports**, **partly** or **does not support**.",
        "- What the AI thought is not in this file. Please look at it only when you are finished.",
        "",
    ]
    opinions = []
    for number, (row, claim) in enumerate(chosen, start=1):
        lines += [
            f"## {number}",
            "",
            f"**Question {row['id']}:** {row['question']}",
            "",
            f"**Claim (written by the AI):** {claim['claim']}",
            "",
        ]
        for letter, quote in zip("abcdefgh", claim["quotes"], strict=False):
            name = f"{number}{letter}" if len(claim["quotes"]) > 1 else str(number)
            lines += [
                f"**Quote {name}:**",
                "",
                f"> {quote['quote']}",
                "",
                f"{quote['judgment_title']}, {quote['citation']}, {quote['place']}"
                f" ([PDF]({quote['source_url']}))",
                "",
                f"**Your answer {name}:** ",
                "",
            ]
            opinions.append(
                {
                    "item": name,
                    "question": row["id"],
                    "claim": claim["claim"],
                    "cnr": quote["cnr"],
                    "position": quote["position"],
                    "ai_support": quote["support"],
                    "ai_reason": quote["support_reason"],
                }
            )
    return "\n".join(lines), opinions


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m evaluation.evaluate_answers")
    parser.add_argument("--summary", action="store_true", help="only count what is saved")
    parser.add_argument("--set", choices=SETS, default="fixes", help="which questions")
    options = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    content = SETS[options.set].read_bytes()
    checksum = hashlib.sha256(content).hexdigest()
    questions = json.loads(content)["questions"]
    settings = get_settings()
    # One file for each version of the questions, so that a second start finds it
    path = settings.data_dir / "reports" / f"answer-evaluation-{checksum[:12]}.json"
    report = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None

    if not options.summary:
        engine = create_db_engine(read_only(settings.database_url))
        answerable = [question for question in questions if question["answerable"]]
        if found := problems(answerable, load_texts(engine, CHUNK_SET)):
            print(*found, sep="\n", file=sys.stderr)
            return 2
        commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True)
        report = report or {
            "started": datetime.now(UTC).isoformat(timespec="seconds"),
            "commit": commit.stdout.strip(),
            "model": MODEL,
            "questions_sha256": checksum,
            "rows": [],
        }
        missing = len(questions) - len(report["rows"])
        print(
            f"{missing} questions to ask: at most {missing * MAX_LLM_CALLS} requests and "
            f"{missing * MAX_TOKENS_OF_BOTH_CALLS} tokens",
            flush=True,
        )
        if stopped := ask_all(path, report, questions, *recording_flow(settings, engine)):
            print(stopped, file=sys.stderr)
            return 1
    if report is None or len(report["rows"]) < len(questions):
        print("Not all questions are answered yet", file=sys.stderr)
        return 1

    summary = by_group(report["rows"], questions)
    print(json.dumps(summary, indent=1, ensure_ascii=False))
    saved = path.with_suffix(".summary.json")
    if options.set == "first" and saved.exists():
        print("The first evaluation is the baseline, so its files were not changed")
        return 0
    saved.write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8")
    if options.set != "first":
        return 0
    if SHEET.exists():  # It can hold the user's answers
        print(f"{SHEET} exists and was not changed")
        return 0
    sheet, opinions = review_sheet(report["rows"])
    SHEET.write_text(sheet, encoding="utf-8")
    path.with_name("answer-review-ai-support.json").write_text(
        json.dumps(opinions, indent=1, ensure_ascii=False), encoding="utf-8"
    )
    print(SHEET)
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Command: python -m evaluation.final_run

Asks the 20 frozen questions once through the app as it is now, on Groq's free plan.
Every answer is saved at once. A second start asks only what is missing.

What the AI support check said goes into a file of its own and is never printed, because the
project owner scores the answers first. The first evaluation's files are not touched.
"""

import hashlib
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

from app.answer.flow import MAX_LLM_CALLS, NOTICES
from app.answer.groq import MODEL, GroqClient, ModelError
from app.core.config import get_settings
from app.db.session import create_db_engine
from app.embedding.__main__ import read_only
from evaluation.evaluate import QUESTIONS
from evaluation.evaluate_answers import (
    REFUSED,
    RecordingTransport,
    ask_all,
    recording_flow,
    summarize,
)
from evaluation.retrieval_metrics import RESULTS

NAME = "answer-evaluation-final.json"
HIDDEN = "answer-evaluation-final.ai-support.json"


def requests_left(client, transport) -> int | None:
    """One very small request: Groq tells its limits only in a reply."""
    try:
        client([{"role": "user", "content": "Return an empty list of claims."}], 200)
    except ModelError:
        pass  # Only the limits matter here, not the reply
    if not transport.calls or transport.calls[-1]["status"] == 429:
        return None
    left = transport.calls[-1]["limits"].get("x-ratelimit-remaining-requests")
    return int(left) if left is not None else None


def shown_text(answer: dict) -> str:
    """What the page shows, without everything that tells what the AI support check said."""
    lines, sources = [answer["message"]], []
    for claim in answer["claims"]:
        numbers = []
        for quote in claim["quotes"]:
            key = (quote["cnr"], quote["position"], quote["quote"])
            if key not in [known for known, _ in sources]:
                sources.append((key, quote))
            numbers.append([known for known, _ in sources].index(key) + 1)
        marks = " ".join(f"[{number}]" for number in dict.fromkeys(numbers))
        lines.append(f"- {claim['claim']} {marks}")
    for number, (_, quote) in enumerate(sources, start=1):
        labels = [label for label in (quote["opinion_label"], quote["speaker_note"]) if label]
        where = f"{quote['judgment_title']}, {quote['citation']}, {quote['place']}"
        lines.append(f"[{number}] “{quote['quote']}” ({where}) {' '.join(labels)}")
    for note in answer["notes"]:
        lines.append(f"Note: {note['judgment_title']}, {note['citation']}: {note['summary']}")
        for view in note["views"]:
            lines.append(f"  {view['heading']}")
            lines += [f"  “{quote['quote']}” ({quote['place']})" for quote in view["quotes"]]
    return "\n".join([*lines, *(notice for notice in NOTICES if notice in answer["notices"])])


def answer_record(row: dict) -> dict:
    """The part of one saved answer that the owner may see before scoring it."""
    answer = row["answer"]
    removed = sum(len(check["removed"]) for check in row["code_checks"])
    passed = sum(check["passed"] for check in row["code_checks"])
    written = removed + passed
    usage = answer["usage"]
    return {
        "output": shown_text(answer),
        "status": answer["status"],
        # "shown" can be lower than "passed_code": later steps also remove points
        "points": {
            "written": written,
            "removed_by_code": removed,
            "passed_code": passed,
            "shown": len(answer["claims"]),
        },
        # The one definition: points that passed the code checks, of those the AI wrote
        "groundedness": {"got": passed, "out_of": written} if written else None,
        # Only the questions without an answer in our judgments should be refused
        "correct_refusal": None if row["answerable"] else answer["status"] in REFUSED,
        "seconds_per_step": answer["seconds"],
        "seconds_total": round(sum(answer["seconds"].values()), 3),
        "tokens": usage["prompt_tokens"] + usage["completion_tokens"],
        "from_cache": answer["from_cache"],
    }


def ai_opinions(rows: list[dict]) -> list[dict]:
    """What the AI support check said, and everything that would give it away."""
    return [
        {
            "number": row["id"],
            "replies": [r["reply"] for r in row["model_replies"] if r["form"] == "SupportReply"],
            "shown": [
                {
                    "claim": claim["claim"],
                    "quotes": [
                        [q["quote"], q["support"], q["support_reason"]] for q in claim["quotes"]
                    ],
                }
                for claim in row["answer"]["claims"]
            ],
            "removed": row["answer"]["removed"],
            "warnings": row["answer"]["warnings"],
        }
        for row in rows
    ]


def save(rows: list[dict], questions: list[dict], results: Path, hidden: Path) -> None:
    records = json.loads(results.read_text(encoding="utf-8"))
    saved = {row["id"]: row for row in rows}
    for record in records:
        if row := saved.get(record["number"]):
            record |= answer_record(row)
    results.write_text(json.dumps(records, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    opinions = {"summary": summarize(rows, questions), "questions": ai_opinions(rows)}
    hidden.write_text(json.dumps(opinions, indent=1, ensure_ascii=False), encoding="utf-8")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    content = QUESTIONS.read_bytes()
    checksum, questions = hashlib.sha256(content).hexdigest(), json.loads(content)["questions"]
    settings = get_settings()
    path = settings.data_dir / "reports" / NAME
    commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True)
    report = {
        "started": datetime.now(UTC).isoformat(timespec="seconds"),
        "commit": commit.stdout.strip(),
        "model": MODEL,
        "questions_sha256": checksum,
        "rows": [],
    }
    if path.exists():
        report = json.loads(path.read_text(encoding="utf-8"))
        if (report["commit"], report["questions_sha256"]) != (commit.stdout.strip(), checksum):
            print("The code or the questions changed since this run started", file=sys.stderr)
            return 2

    stopped, missing = "", len(questions) - len(report["rows"])
    if missing:
        transport = RecordingTransport()
        left = requests_left(GroqClient(settings.groq_api_key, transport), transport)
        print(f"{missing} questions to ask. Requests left today: {left}", flush=True)
        if left is None or left < missing * MAX_LLM_CALLS:
            print(f"Not started: {missing * MAX_LLM_CALLS} may be needed", file=sys.stderr)
            return 1
        engine = create_db_engine(read_only(settings.database_url))
        stopped = ask_all(path, report, questions, *recording_flow(settings, engine))
    if report["rows"]:
        save(report["rows"], questions, RESULTS, path.with_name(HIDDEN))
    print(stopped or f"All {len(questions)} questions are saved in {RESULTS}")
    return 1 if stopped else 0


if __name__ == "__main__":
    sys.exit(main())

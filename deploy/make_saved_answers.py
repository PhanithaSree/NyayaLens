"""Copies five answers of the final run (28 December 2026) into the page. Never calls Groq.

    backend/.venv/Scripts/python.exe deploy/make_saved_answers.py

The text stays word for word. As for every answer, the API's last steps are applied: the page on
which a quote starts, and no text of removed points, only the reason in simple words.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.answer.quote_page import add_quote_pages  # noqa: E402
from app.answer.schemas import Answer  # noqa: E402
from app.api.answers import AnswerService, for_page  # noqa: E402
from app.core.config import Settings  # noqa: E402

RUN = ROOT / "data" / "reports" / "answer-evaluation-final.json"
TARGET = ROOT / "frontend" / "src" / "features" / "ask" / "savedAnswers.json"
QUESTIONS = (2, 6, 11, 16, 18)  # The app refused question 18, and that was correct


def without_calculated(saved: dict) -> dict:
    """The app calculates these again from the other fields."""
    claims = [
        {
            "claim": claim["claim"],
            "direct": claim["direct"],
            "quotes": [{k: v for k, v in q.items() if k != "place"} for q in claim["quotes"]],
        }
        for claim in saved["claims"]
    ]
    kept = {name: value for name, value in saved.items() if name in Answer.model_fields}
    return {**kept, "claims": claims}


def main() -> None:
    run = json.loads(RUN.read_text(encoding="utf-8"))
    rows = {row["id"]: row for row in run["rows"]}
    service = AnswerService(Settings(_env_file=None))
    answers = []
    for id in QUESTIONS:
        saved = Answer.model_validate(without_calculated(rows[id]["answer"]))
        answer = for_page(add_quote_pages(saved, service._read_lines))
        entry = {"id": id, "question": rows[id]["question"]}
        answers.append({**entry, "answer": answer.model_dump(mode="json")})
    content = {"date": "28 December 2026", "model": run["model"], "answers": answers}
    text = json.dumps(content, ensure_ascii=False, indent=1) + "\n"
    TARGET.write_text(text, encoding="utf-8", newline="\n")
    print(f"{TARGET.relative_to(ROOT)}: {len(answers)} answers, {len(text)} characters")


if __name__ == "__main__":
    main()

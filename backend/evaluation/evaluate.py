"""Command: python -m evaluation.evaluate [--check]

Compares four ways to search on the frozen questions and saves every result to data/reports/.
--check only confirms that the questions still match the database. It searches nothing.
"""

import argparse
import hashlib
import json
import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from itertools import combinations
from pathlib import Path

import numpy as np

from app.core.config import get_settings
from app.db.session import create_db_engine
from app.embedding.__main__ import read_only
from app.embedding.embedder import load_embedder
from app.embedding.models import SPECS
from app.embedding.store import EmbeddingFileStore, text_checksum
from app.retrieval.bm25 import load_bm25
from app.retrieval.hybrid import HybridSearcher
from app.retrieval.reranker import RETURN_BEST, RerankedSearcher, load_reranker, load_texts
from app.retrieval.search import load_searcher

TOP = 5
DEEP = 50  # Only to explain a miss: how far down the answer was
CHUNK_SET = "bge-small-512-v1"
QUESTIONS = Path(__file__).with_name("questions.json")

Search = Callable[[str], list[str]]  # A question to chunk keys, best first


def answer_sets(question: dict) -> list[set[str]]:
    """For each correct paragraph, the chunks that contain the answer."""
    return [{c["chunk_key"] for c in p["answer_chunks"]} for p in question["expected"]]


def score(found: Sequence[str], answers: Sequence[set[str]]) -> dict[str, float]:
    """Two chunks of one paragraph count once. Only the first 5 results are looked at."""
    top = list(found[:TOP])
    recall = sum(bool(chunks & set(top)) for chunks in answers) / len(answers)
    first = first_place(top, answers)
    return {"recall": recall, "hit": float(recall > 0), "rr": 1 / first if first else 0.0}


def first_place(found: Sequence[str], answers: Sequence[set[str]]) -> int | None:
    correct = set().union(*answers)
    return next((place for place, key in enumerate(found, start=1) if key in correct), None)


def best_recall(answers: Sequence[set[str]]) -> float:
    """The highest Recall@5 that any search could reach."""
    chunks = sorted(set().union(*answers))
    choices = combinations(chunks, min(TOP, len(chunks)))
    return max(score(choice, answers)["recall"] for choice in choices)


def evaluate(questions: Sequence[dict], methods: dict[str, Search]) -> list[dict]:
    rows = []
    for question in questions:
        answers = answer_sets(question)
        row = {"id": question["id"], "type": question["type"], "question": question["question"]}
        row["best_recall"] = best_recall(answers)
        for name, search in methods.items():
            started = time.perf_counter()
            found = search(question["question"])[:TOP]
            took = (time.perf_counter() - started) * 1000
            row[name] = score(found, answers) | {"ms": round(took, 1), "found": found}
        rows.append(row)
    return rows


def average(rows: Sequence[dict], method: str) -> dict[str, float]:
    return {m: float(np.mean([row[method][m] for row in rows])) for m in ("recall", "hit", "rr")}


def problems(questions: Sequence[dict], texts: dict[str, str]) -> list[str]:
    return [
        f"question {question['id']}: {chunk['chunk_key']} is missing or changed"
        for question in questions
        for paragraph in question["expected"]
        for chunk in paragraph["answer_chunks"]
        if text_checksum(texts.get(chunk["chunk_key"], "")) != chunk["text_sha256"]
    ]


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m evaluation.evaluate")
    parser.add_argument("--check", action="store_true")
    options = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    content = QUESTIONS.read_bytes()
    data = json.loads(content)
    # The unanswerable questions have no correct paragraph, so these numbers cannot cover them
    questions = [question for question in data["questions"] if question["answerable"]]
    settings = get_settings()
    engine = create_db_engine(read_only(settings.database_url))
    texts = load_texts(engine, CHUNK_SET)
    if found := problems(questions, texts):
        print(*found, sep="\n", file=sys.stderr)
        return 2
    best = float(np.mean([best_recall(answer_sets(question)) for question in questions]))
    print(f"{len(questions)} questions match the database. Highest possible Recall@5: {best:.1%}")
    if options.check:
        return 0
    if not data["status"].startswith("approved"):
        print("The questions are not approved", file=sys.stderr)
        return 2

    spec = SPECS[CHUNK_SET]
    embedder = load_embedder(spec, settings.data_dir / "models")
    semantic = load_searcher(engine, EmbeddingFileStore(settings.data_dir / "embeddings", spec))
    bm25 = load_bm25(engine, CHUNK_SET)
    hybrid = HybridSearcher(embedder.embed_question, semantic, bm25)
    reranked = RerankedSearcher(hybrid, load_reranker(settings.data_dir / "models"), texts)
    assert RETURN_BEST == TOP

    def by_meaning(question: str, k: int = TOP) -> list[str]:
        return [hit.chunk_key for hit in semantic.search(embedder.embed_question(question), k)]

    def by_keywords(question: str, k: int = TOP) -> list[str]:
        return [hit.chunk_key for hit in bm25.search(question, k)]

    def joined(question: str, k: int = TOP) -> list[str]:
        return [item.hit.chunk_key for item in hybrid.search(question, k)]

    methods: dict[str, Search] = {
        "semantic": by_meaning,
        "bm25": by_keywords,
        "hybrid": joined,
        "hybrid + reranker": lambda q: [item.hit.chunk_key for item in reranked.search(q)],
    }
    for search in methods.values():  # The first call of each is slower
        search("Is this the first question?")
    rows = evaluate(questions, methods)
    for row, question in zip(rows, questions, strict=True):
        answers = answer_sets(question)
        row["first_place_in_top_50"] = {
            name: first_place(search(question["question"], DEEP), answers)
            for name, search in (
                ("semantic", by_meaning),
                ("bm25", by_keywords),
                ("hybrid", joined),
            )
        }

    groups = {"all": rows}
    for row in rows:
        groups.setdefault(row["type"], []).append(row)
    summary = {
        group: {
            "questions": len(members),
            "best_recall": np.mean([r["best_recall"] for r in members]),
        }
        | {name: average(members, name) for name in methods}
        for group, members in groups.items()
    }
    commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True)
    now = datetime.now(UTC)
    report = {
        "time": now.isoformat(timespec="seconds"),
        "commit": commit.stdout.strip(),
        "questions_sha256": hashlib.sha256(content).hexdigest(),
        "review": data["review"],
        "summary": summary,
        "rows": rows,
    }
    path = settings.data_dir / "reports" / f"evaluation-{now:%Y%m%dT%H%M%SZ}.json"
    path.write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")

    for group, values in summary.items():
        print(f"\n{group} ({values['questions']}), best possible {values['best_recall']:.1%}")
        for name in methods:
            v = values[name]
            print(f"  {name:18} R@5 {v['recall']:.3f}  Hit@5 {v['hit']:.3f}  MRR {v['rr']:.3f}")
    print()
    for name in methods:
        times = [row[name]["ms"] for row in rows]
        print(f"{name:18} median {np.median(times):.0f} ms, slowest {max(times):.0f} ms")
    for row in rows:
        cells = [f"{row[n]['recall']:.2f}/{row[n]['rr']:.2f}" for n in methods]
        print(row["id"], cells, row["first_place_in_top_50"])
    print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())

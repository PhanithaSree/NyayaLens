"""Command: python -m evaluation.retrieval_metrics

Retrieval scores of the frozen questions, without any AI call. It checks that the first scores
can be reproduced, compares four ways to search, scores the search as the app runs it now, and
writes docs/evaluation/results.json. Answers that are already in that file are kept.
"""

import json
import math
import sys
from collections.abc import Sequence
from pathlib import Path

import numpy as np

from app.answer.loading import load_flow
from app.core.config import BACKEND_DIR, get_settings
from app.db.session import create_db_engine
from app.embedding.__main__ import read_only
from app.embedding.embedder import load_embedder
from app.embedding.models import SPECS
from app.embedding.store import EmbeddingFileStore
from app.retrieval.bm25 import load_bm25
from app.retrieval.hybrid import HybridSearcher
from app.retrieval.reranker import RERANK_TOP, RerankedSearcher, load_reranker, load_texts
from app.retrieval.search import load_searcher
from evaluation.evaluate import CHUNK_SET, QUESTIONS, answer_sets, first_place, problems, score

RESULTS = BACKEND_DIR.parent / "docs" / "evaluation" / "results.json"
FIRST_RUN = "evaluation-20261227T132450Z.json"
DEEP = 10


def answer_groups(answers: Sequence[set[str]]) -> list[set[str]]:
    """Correct paragraphs that share a chunk become one group: one result finds them together.

    Only for MAP and nDCG, so that a perfect ranking gets exactly 1.
    """
    groups: list[set[str]] = []
    for chunks in answers:
        joined = set(chunks)
        for group in [g for g in groups if g & joined]:
            joined |= group
            groups.remove(group)
        groups.append(joined)
    return groups


def new_places(found: Sequence[str], answers: Sequence[set[str]], k: int) -> list[int]:
    """The places of results that find a new group. A repeated paragraph does not count again."""
    left, places = answer_groups(answers), []
    for place, key in enumerate(found[:k], start=1):
        hit = [group for group in left if key in group]
        if hit:
            places.append(place)
            left = [group for group in left if group not in hit]
    return places


def metrics(found: Sequence[str], answers: Sequence[set[str]], k: int) -> dict[str, dict]:
    """Every score as "got" out of "out_of"."""
    top = list(found[:k])
    correct = set().union(*answers)
    first = first_place(top, answers)
    return {
        f"precision@{k}": {"got": sum(key in correct for key in top), "out_of": k},
        f"recall@{k}": {
            "got": sum(bool(chunks & set(top)) for chunks in answers),
            "out_of": len(answers),
        },
        f"hit@{k}": {"got": int(first is not None), "out_of": 1},
        f"mrr@{k}": {"got": 1, "out_of": first} if first else {"got": 0, "out_of": 1},
    }


def average_precision(found: Sequence[str], answers: Sequence[set[str]], k: int = DEEP) -> float:
    places = new_places(found, answers, k)
    possible = min(len(answer_groups(answers)), k)
    return sum(n / place for n, place in enumerate(places, start=1)) / possible


def ndcg(found: Sequence[str], answers: Sequence[set[str]], k: int = DEEP) -> float:
    possible = min(len(answer_groups(answers)), k)
    best = sum(1 / math.log2(place + 1) for place in range(1, possible + 1))
    return sum(1 / math.log2(place + 1) for place in new_places(found, answers, k)) / best


def mean(rows: Sequence[dict[str, dict]], name: str) -> float:
    return float(np.mean([row[name]["got"] / row[name]["out_of"] for row in rows]))


def count(rows: Sequence[dict[str, dict]], name: str) -> str:
    return f"{sum(r[name]['got'] for r in rows)}/{sum(r[name]['out_of'] for r in rows)}"


def save_results(data: dict, rows: dict[int, dict]) -> None:
    """One record for each question. Nothing that the answer run wrote is lost."""
    old = json.loads(RESULTS.read_text(encoding="utf-8")) if RESULTS.exists() else []
    kept = {record["number"]: record for record in old}
    records = []
    for question in data["questions"]:
        number = question["id"]
        record = {"number": number, "question": question["question"], "output": ""}
        record |= kept.get(number, {})
        # Without a correct paragraph, these four scores mean nothing
        record["metrics"] = rows.get(number)
        records.append(record)
    RESULTS.parent.mkdir(exist_ok=True)
    RESULTS.write_text(json.dumps(records, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    data = json.loads(QUESTIONS.read_bytes())
    questions = [question for question in data["questions"] if question["answerable"]]
    # Without the key, nothing here can reach the AI service
    settings = get_settings().model_copy(update={"groq_api_key": None})
    engine = create_db_engine(read_only(settings.database_url))
    texts = load_texts(engine, CHUNK_SET)
    if wrong := problems(questions, texts):
        print(*wrong, sep="\n", file=sys.stderr)
        return 2

    spec = SPECS[CHUNK_SET]
    embedder = load_embedder(spec, settings.data_dir / "models")
    semantic = load_searcher(engine, EmbeddingFileStore(settings.data_dir / "embeddings", spec))
    bm25 = load_bm25(engine, CHUNK_SET)
    hybrid = HybridSearcher(embedder.embed_question, semantic, bm25)
    reranker = load_reranker(settings.data_dir / "models")
    reranked = RerankedSearcher(hybrid, reranker, texts)
    parts = load_flow(settings, engine)._parts

    def rerank(question: str) -> list[str]:
        """As RerankedSearcher, which returns 5. Here the first 10 are needed."""
        keys = [item.hit.chunk_key for item in hybrid.search(question, RERANK_TOP)]
        pairs = reranker.score(question, [texts[key] for key in keys])
        order = sorted(range(len(keys)), key=lambda n: (-pairs[n].score, n))
        best = [keys[n] for n in order[:DEEP]]
        official = [item.hit.chunk_key for item in reranked.search(question)]
        assert best[: len(official)] == official
        return best

    def app(question: str) -> list[str]:
        cnrs = parts.find_cases(question).cnrs
        return [item.hit.chunk_key for item in hybrid.search(question, DEEP, cnrs=cnrs)]

    methods = {
        "semantic": lambda q: [
            hit.chunk_key for hit in semantic.search(embedder.embed_question(q), DEEP)
        ],
        "bm25": lambda q: [hit.chunk_key for hit in bm25.search(q, DEEP)],
        "hybrid": lambda q: [item.hit.chunk_key for item in hybrid.search(q, DEEP)],
        "hybrid + reranker": rerank,
        "app now": app,
    }
    found = {
        name: {q["id"]: search(q["question"]) for q in questions}
        for name, search in methods.items()
    }
    answers = {q["id"]: answer_sets(q) for q in questions}

    first_run: Path = settings.data_dir / "reports" / FIRST_RUN
    if first_run.exists():  # Only on the computer of the first run: data/ is not in Git
        same = different = 0
        for row in json.loads(first_run.read_text(encoding="utf-8"))["rows"]:
            for name in list(methods)[:4]:
                new = found[name][row["id"]][:5]
                equal = new == row[name]["found"] and all(
                    math.isclose(value, row[name][key])
                    for key, value in score(new, answers[row["id"]]).items()
                )
                same, different = same + equal, different + (not equal)
        print(f"First run: {same} of {same + different} results and scores are the same\n")

    for k in (5, DEEP):
        print(f"K={k}")
        for name in methods:
            rows = [metrics(found[name][q["id"]], answers[q["id"]], k) for q in questions]
            cells = [
                f"{m} {mean(rows, m):.1%} ({count(rows, m)})" for m in rows[0] if "mrr" not in m
            ]
            line = f"  {name:18} {'  '.join(cells)}  mrr@{k} {mean(rows, f'mrr@{k}'):.3f}"
            if k == DEEP:
                for label, measure in (("map", average_precision), ("ndcg", ndcg)):
                    values = [measure(found[name][q["id"]], answers[q["id"]]) for q in questions]
                    line += f"  {label} {np.mean(values):.3f}"
            print(line)

    print("\nPer question (app now), and plain hybrid search where it differs")
    app_rows = {q["id"]: metrics(found["app now"][q["id"]], answers[q["id"]], 5) for q in questions}
    for q in questions:
        i = q["id"]
        cells = lambda row: "  ".join(f"{v['got']}/{v['out_of']}" for v in row.values())  # noqa: E731
        named = parts.find_cases(q["question"]).cnrs
        evidence, _ = parts.find_evidence(q["question"], named)
        sent = {(e.judgment.cnr, p.source.position) for e in evidence for p in e.paragraphs}
        expected = {(p["cnr"], p["position"]) for p in q["expected"]}
        print(
            f"{i:3} {cells(app_rows[i])}  sent to the AI: {len(expected & sent)}/{len(expected)}"
            f"  passages {len(evidence)}  named: {sorted(named)}"
        )
        if found["app now"][i][:5] != found["hybrid"][i][:5]:
            print("    hybrid:", cells(metrics(found["hybrid"][i], answers[i], 5)))
    repeated = {
        name: sum(
            metrics(found[name][i], answers[i], 5)["precision@5"]["got"]
            - len(new_places(found[name][i], answers[i], 5))
            for i in answers
        )
        for name in methods
    }
    print("\nCorrect results in the top 5 that repeat a paragraph:", repeated)
    save_results(data, app_rows)
    print(RESULTS)
    return 0


if __name__ == "__main__":
    sys.exit(main())

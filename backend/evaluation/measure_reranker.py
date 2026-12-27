"""Command: python -m evaluation.measure_reranker

Measures the RAM and speed of the reranker in 3 new processes, one after the other. It uses the
general questions of measure_search, never the evaluation questions, and judges no result.
One computer on one day, not a general benchmark.
"""

import json
import subprocess
import sys
from datetime import UTC, datetime

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Chunk, Judgment
from app.db.session import create_db_engine
from app.embedding.__main__ import read_only
from app.embedding.embedder import load_embedder
from app.embedding.models import SPECS
from app.embedding.store import EmbeddingFileStore
from app.retrieval.bm25 import load_bm25
from app.retrieval.hybrid import HybridSearcher
from app.retrieval.reranker import REPOSITORY, REVISION, load_reranker
from app.retrieval.search import load_searcher
from evaluation.measure_search import (
    QUESTIONS,
    conditions,
    cpu_busy_percent,
    process_memory,
    system_memory,
    timed,
)

PROCESSES = 3
CANDIDATES = (10, 20, 30)


def measure() -> dict[str, object]:
    settings = get_settings()
    spec = SPECS["bge-small-512-v1"]
    models = settings.data_dir / "models"
    memory = {"1_after_imports": process_memory()}
    load_ms, reranker = timed(lambda: load_reranker(models))
    reranker.score("Is this the first question?", ["word " * 600])  # Warm-up, longest input
    memory["2_reranker_used"] = process_memory()

    engine = create_db_engine(read_only(settings.database_url))
    embedder = load_embedder(spec, models)
    hybrid = HybridSearcher(
        embedder.embed_question,
        load_searcher(engine, EmbeddingFileStore(settings.data_dir / "embeddings", spec)),
        load_bm25(engine, spec.chunk_set),
    )
    hybrid.search("Is this the first question?", 1)
    with Session(engine) as session:
        rows = session.execute(
            select(Judgment.cnr, Chunk.position, Chunk.text)
            .join(Judgment, Judgment.id == Chunk.judgment_id)
            .where(Chunk.chunk_set == spec.chunk_set)
        )
        texts = {f"{cnr}:{spec.chunk_set}:{position}": text for cnr, position, text in rows}
    memory["3_with_whole_search"] = process_memory()

    hybrid_ms, rerank_ms = [], {count: [] for count in CANDIDATES}
    pairs = cut = 0
    for question in QUESTIONS[::2]:  # 10 questions keep the whole measurement near a minute
        ms, found = timed(lambda q=question: hybrid.search(q, max(CANDIDATES)))
        hybrid_ms.append(ms)
        pair_ms = []
        for item in found:
            text = texts[item.hit.chunk_key]
            ms, scores = timed(lambda q=question, t=text: reranker.score(q, [t]))
            pair_ms.append(ms)
            pairs += 1
            cut += scores[0].cut
        # Pairs are scored one at a time, so the first 10 cost the same with or without the rest
        for count in CANDIDATES:
            rerank_ms[count].append(sum(pair_ms[:count]))
    memory["4_after_reranking"] = process_memory()
    return {
        "load_reranker_ms": load_ms,
        "hybrid_search_ms": hybrid_ms,
        "rerank_ms": rerank_ms,
        "pairs": pairs,
        "pairs_cut": cut,
        "memory": memory,
    }


def main() -> None:
    if "--one-run" in sys.argv:
        print(json.dumps(measure()))
        return
    about, runs = conditions(), []
    for _ in range(PROCESSES):
        before = {"free_ram_mb": system_memory().free // 2**20, "cpu_busy": cpu_busy_percent()}
        command = [sys.executable, "-m", "evaluation.measure_reranker", "--one-run"]
        done = subprocess.run(command, capture_output=True, text=True, check=True, timeout=180)
        runs.append(before | json.loads(done.stdout))
    now = datetime.now(UTC)
    report = {"model": REPOSITORY, "revision": REVISION, "conditions": about, "runs": runs}
    path = get_settings().data_dir / "reports" / f"reranker-speed-{now:%Y%m%dT%H%M%SZ}.json"
    path.write_text(json.dumps(report, indent=1), encoding="utf-8")

    for run in runs:
        memory = {stage: values["ram_mb"] for stage, values in run["memory"].items()}
        print(run["free_ram_mb"], "MB free,", run["cpu_busy"], "% busy; RAM", memory)
        print("  peak", run["memory"]["4_after_reranking"]["peak_ram_mb"], "MB")
    for name, series in [("load", [[run["load_reranker_ms"]] for run in runs])] + [
        ("hybrid search", [run["hybrid_search_ms"] for run in runs]),
        *((f"rerank {n}", [run["rerank_ms"][str(n)] for run in runs]) for n in CANDIDATES),
    ]:
        pooled = np.concatenate(series)
        medians = [round(float(np.median(values))) for values in series]
        print(f"{name}: median {np.median(pooled):.0f} ms, p95 {np.percentile(pooled, 95):.0f} ms")
        print("  median of each process:", medians)
    print("pairs cut:", runs[0]["pairs_cut"], "of", runs[0]["pairs"])
    print(path)


if __name__ == "__main__":
    main()

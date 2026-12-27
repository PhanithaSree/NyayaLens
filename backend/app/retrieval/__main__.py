"""Command: python -m app.retrieval "question" [--method hybrid|semantic|bm25|reranked] [--k 5]

"reranked" always reranks the top 20 and shows the best 5.
"""

import argparse
import sys

from app.core.config import get_settings
from app.db.session import create_db_engine, schema_problem
from app.embedding.__main__ import read_only
from app.embedding.embedder import load_embedder
from app.embedding.models import SPECS
from app.embedding.store import EmbeddingFileStore
from app.retrieval.bm25 import load_bm25
from app.retrieval.hybrid import HybridSearcher
from app.retrieval.reranker import RerankedSearcher, load_reranker, load_texts
from app.retrieval.search import load_searcher
from app.retrieval.sources import trace_hits

# Chosen for its longer limit (512 tokens keep more of a paragraph together), not because a
# measurement showed that it is better than MiniLM.
CHUNK_SET = "bge-small-512-v1"


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m app.retrieval")
    parser.add_argument("question")
    parser.add_argument(
        "--method", choices=["hybrid", "semantic", "bm25", "reranked"], default="hybrid"
    )
    parser.add_argument("--k", type=int, default=5)
    options = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    settings = get_settings()
    engine = create_db_engine(read_only(settings.database_url))
    if problem := schema_problem(engine):
        print(problem, file=sys.stderr)
        return 2
    ranks: list[str] = []
    if options.method == "bm25":
        hits = load_bm25(engine, CHUNK_SET).search(options.question, options.k)
    else:
        spec = SPECS[CHUNK_SET]
        embedder = load_embedder(spec, settings.data_dir / "models")
        store = EmbeddingFileStore(settings.data_dir / "embeddings", spec)
        semantic = load_searcher(engine, store)
        if options.method == "semantic":
            hits = semantic.search(embedder.embed_question(options.question), options.k)
        else:
            hybrid = HybridSearcher(embedder.embed_question, semantic, load_bm25(engine, CHUNK_SET))
            if options.method == "reranked":
                reranker = load_reranker(settings.data_dir / "models")
                texts = load_texts(engine, CHUNK_SET)
                results = RerankedSearcher(hybrid, reranker, texts).search(options.question)
            else:
                results = hybrid.search(options.question, options.k)
            hits = [result.hit for result in results]
            ranks = [
                f"semantic {r.semantic_rank}, BM25 {r.bm25_rank}, RRF {r.rrf_rank}" for r in results
            ]

    for place, source in enumerate(trace_hits(engine, hits), start=1):
        first = source.paragraphs[0]
        more = f"  [{ranks[place - 1]}]" if ranks else ""
        print(f"{place}. {source.judgment.title}, PDF page {first.page_start}{more}")
        print(f"   {' '.join(first.covered_text.split())[:200]}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

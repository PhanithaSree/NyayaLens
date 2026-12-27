"""Hybrid search: meaning (vectors) and keywords (BM25), joined with RRF."""

from collections.abc import Callable, Collection
from dataclasses import dataclass

from app.embedding.embedder import QuestionVector
from app.retrieval.bm25 import Bm25Searcher
from app.retrieval.rrf import reciprocal_rank_fusion
from app.retrieval.search import ChunkHit, VectorSearcher

CANDIDATES = 50  # Taken from each method before joining
EVERYTHING = 1_000_000  # More than there will be chunks


@dataclass(frozen=True)
class RankedChunk:
    """One result and its place in every ranking, counted from 1."""

    hit: ChunkHit  # Its score is the RRF score. Pass it to trace_hits() for the source.
    rrf_rank: int
    semantic_rank: int | None  # None: not among the candidates of this method
    bm25_rank: int | None
    rerank_rank: int | None = None  # None: the reranker was not used


class HybridSearcher:
    def __init__(
        self,
        embed_question: Callable[[str], QuestionVector],
        semantic: VectorSearcher,
        bm25: Bm25Searcher,
    ) -> None:
        self._embed_question = embed_question
        self._semantic = semantic
        self._bm25 = bm25

    def search(
        self,
        question: str,
        k: int,
        candidates: int = CANDIDATES,
        cnrs: Collection[str] = (),
    ) -> list[RankedChunk]:
        """The k best chunks, best first. Always returns something, even if nothing fits.

        With `cnrs`, only the chunks of these judgments are ranked.
        """
        if k < 1:
            raise ValueError("k must be at least 1")
        wanted = EVERYTHING if cnrs else candidates
        semantic = self._semantic.search(self._embed_question(question), wanted)
        keywords = self._bm25.search(question, wanted)
        if cnrs:
            semantic = [hit for hit in semantic if _cnr(hit) in cnrs][:candidates]
            keywords = [hit for hit in keywords if _cnr(hit) in cnrs][:candidates]
        semantic_ranks = _ranks(semantic)
        bm25_ranks = _ranks(keywords)
        checksums = {hit.chunk_key: hit.text_sha256 for hit in [*semantic, *keywords]}
        joined = reciprocal_rank_fusion([list(semantic_ranks), list(bm25_ranks)])
        return [
            RankedChunk(
                hit=ChunkHit(key, score, checksums[key]),
                rrf_rank=rank,
                semantic_rank=semantic_ranks.get(key),
                bm25_rank=bm25_ranks.get(key),
            )
            for rank, (key, score) in enumerate(joined[:k], start=1)
        ]


def _cnr(hit: ChunkHit) -> str:
    return hit.chunk_key.split(":", 1)[0]


def _ranks(hits: list[ChunkHit]) -> dict[str, int]:
    return {hit.chunk_key: rank for rank, hit in enumerate(hits, start=1)}

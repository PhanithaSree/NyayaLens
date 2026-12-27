"""Puts the parts of the answer flow together, for the command and for the API."""

from pathlib import Path

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.answer.cache import ReplyCache
from app.answer.conclusion import (
    MAX_CONCLUSION_TOKENS,
    conclusion_finder,
    final_conclusions,
    read_court_paragraphs,
)
from app.answer.evidence import (
    MAX_CHUNKS,
    Evidence,
    EvidenceParagraph,
    ParagraphNumbers,
    choose_evidence,
    load_results,
)
from app.answer.flow import AnswerFlow, Parts
from app.answer.groq import GroqClient
from app.answer.named_case import CaseFinder, make_finder
from app.answer.notes import load_notes
from app.answer.opinions import load_opinions
from app.answer.schemas import Candidate, place_text
from app.citation.numbers import ReviewedNumbers
from app.core.config import BACKEND_DIR, Settings
from app.db.models import Judgment, Paragraph
from app.embedding.embedder import load_embedder
from app.embedding.models import SPECS
from app.embedding.store import EmbeddingFileStore, text_checksum
from app.retrieval.__main__ import CHUNK_SET
from app.retrieval.bm25 import load_bm25
from app.retrieval.hybrid import CANDIDATES, HybridSearcher, RankedChunk
from app.retrieval.search import load_searcher
from app.retrieval.sources import ChunkSource, trace_hits

REVIEWS_DIR: Path = BACKEND_DIR / "app" / "citation" / "reviews"
TOP_OF_EACH = 3  # Best results of each search that the panel shows, also when not sent


def read_paragraph(engine: Engine, cnr: str, position: int) -> str | None:
    with Session(engine) as session:
        return session.scalar(
            select(Paragraph.text)
            .join(Judgment, Judgment.id == Paragraph.judgment_id)
            .where(Judgment.cnr == cnr, Paragraph.position == position)
        )


def load_case_finder(engine: Engine) -> CaseFinder:
    with Session(engine) as session:
        titles = dict(session.execute(select(Judgment.cnr, Judgment.title)).tuples().all())
        return make_finder(titles, session.scalars(select(Paragraph.text)))


def _is_top(result: RankedChunk) -> bool:
    ranks = (result.semantic_rank, result.bm25_rank)
    return any(rank is not None and rank <= TOP_OF_EACH for rank in ranks)


def _candidate(
    result: RankedChunk, source: ChunkSource, evidence_id: str | None, numbers: ParagraphNumbers
) -> Candidate:
    first = source.paragraphs[0]
    number = numbers.number(source.judgment, first, text_checksum(first.text))
    return Candidate(
        judgment_title=source.judgment.title,
        place=place_text(number, first.page_start, first.page_end),
        more_paragraphs=len(source.paragraphs) - 1,
        beginning=" ".join(EvidenceParagraph(first, None).model_text.split())[:160],
        semantic_rank=result.semantic_rank,
        bm25_rank=result.bm25_rank,
        final_rank=result.rrf_rank,
        evidence_id=evidence_id,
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

    reviews = ReviewedNumbers(engine, REVIEWS_DIR, data / "raw" / "pdfs")
    numbers = ParagraphNumbers(reviews, load_results(data / "reports" / "numbering"))

    def find_evidence(
        question: str, cnrs: frozenset[str]
    ) -> tuple[list[Evidence], list[Candidate]]:
        results = hybrid.search(question, 2 * CANDIDATES, cnrs=cnrs)
        shown = [r for r in results if r.rrf_rank <= MAX_CHUNKS or _is_top(r)]
        sources = trace_hits(engine, [result.hit for result in shown])
        judgments = {s.judgment.cnr: s.judgment for s in sources if s.judgment.cnr in cnrs}
        conclusions = [
            Evidence("", judgment, tuple(paragraphs), is_conclusion=True)
            for cnr, judgment in sorted(judgments.items())
            if (
                paragraphs := [
                    EvidenceParagraph(p, opinions.find(cnr, p.position))
                    for p in final_conclusions(
                        read_court_paragraphs(engine, opinions, cnr),
                        count_tokens,
                        MAX_CONCLUSION_TOKENS // len(judgments),
                    )
                ]
            )
        ]
        evidence = choose_evidence(sources[:MAX_CHUNKS], opinions, count_tokens, conclusions)
        ids = [e.id for e in evidence if not e.is_conclusion] + [None] * len(shown)
        candidates = [
            _candidate(result, source, id, numbers)
            for result, source, id in zip(shown, sources, ids, strict=False)
        ]
        return evidence, candidates

    return AnswerFlow(
        Parts(
            find_cases=load_case_finder(engine).find,
            find_evidence=find_evidence,
            find_conclusions=conclusion_finder(engine, opinions),
            ask_model=GroqClient(settings.groq_api_key),
            count_tokens=count_tokens,
            read_paragraph=lambda cnr, position: read_paragraph(engine, cnr, position),
            numbers=numbers,
            cache=ReplyCache(data / "answer_cache"),
            notes=load_notes(engine, opinions, numbers),
        )
    )

"""The "Test the verifier" demo: a real quote, changed on purpose, goes through the real check.

Nothing here can reach the model, and nothing is saved.
"""

from dataclasses import replace

from pydantic import BaseModel
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.answer.evidence import Evidence, EvidenceParagraph, ParagraphNumbers
from app.answer.schemas import ModelAnswer, ModelClaim, ModelQuote, Speaker
from app.answer.verify import ReadParagraph, clean_quote, verify
from app.chunking.chunker import chunk_key
from app.db.models import Chunk, ChunkParagraph, Judgment, Paragraph
from app.embedding.store import text_checksum
from app.retrieval.search import ChunkHit
from app.retrieval.sources import trace_hits

# Worded as an opinion, so that quotes from a separate opinion also pass the wording check
CLAIM = "One judge was of the opinion that this sentence only tests the verifier."
MISSING_POSITION = 999_999


class DemoCase(BaseModel):
    title: str
    quote: str
    accepted: bool
    reasons: list[str]


class DemoError(Exception):
    """The quote is not one of ours, so there is nothing to test."""


def run_demo(
    engine: Engine, chunk_set: str, cnr: str, position: int, quote: str, read: ReadParagraph
) -> list[DemoCase]:
    evidence = _find(engine, chunk_set, cnr, position)
    words = clean_quote(quote).split()
    changed = " ".join([*words[: len(words) // 2], "not", *words[len(words) // 2 :]])
    source = evidence.paragraphs[0].source
    missing = replace(
        evidence,
        paragraphs=(EvidenceParagraph(replace(source, position=MISSING_POSITION), None),),
    )

    def case(title: str, item: Evidence, text: str, id: str = "E1") -> DemoCase:
        asked = ModelQuote(evidence_id=id, quote=text, speaker=Speaker.COURT)
        answer = ModelAnswer(claims=[ModelClaim(claim=CLAIM, quotes=[asked])])
        result = verify(answer, "", [item], read, ParagraphNumbers(None, []))
        reasons = result.removed[0].reasons if result.removed else []
        return DemoCase(title=title, quote=text, accepted=bool(result.kept), reasons=reasons)

    real = case("The real quote, unchanged", evidence, quote)
    if not real.accepted:
        raise DemoError
    return [
        real,
        case('The word "not" added to the quote', evidence, changed),
        case("The quote with a paragraph that does not exist", missing, quote),
        case("The quote with a source that was never sent", evidence, quote, id="E99"),
    ]


def _find(engine: Engine, chunk_set: str, cnr: str, position: int) -> Evidence:
    """The whole paragraph, with the same tracing that real answers use."""
    with Session(engine) as session:
        chunk = session.execute(
            select(Chunk.position, Chunk.text)
            .join(ChunkParagraph, ChunkParagraph.chunk_id == Chunk.id)
            .join(Paragraph, Paragraph.id == ChunkParagraph.paragraph_id)
            .join(Judgment, Judgment.id == Chunk.judgment_id)
            .where(
                Judgment.cnr == cnr, Paragraph.position == position, Chunk.chunk_set == chunk_set
            )
            .order_by(Chunk.position)
            .limit(1)
        ).first()
    if chunk is None:
        raise DemoError
    hit = ChunkHit(chunk_key(cnr, chunk_set, chunk.position), 0.0, text_checksum(chunk.text))
    [found] = trace_hits(engine, [hit])
    [source] = [p for p in found.paragraphs if p.position == position]
    whole = replace(source, char_start=0, char_end=len(source.text))
    return Evidence("E1", found.judgment, (EvidenceParagraph(whole, None),))

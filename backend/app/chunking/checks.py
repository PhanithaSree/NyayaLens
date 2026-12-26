"""Checks finished chunks against the original paragraphs, before anything is saved.

It does not reuse the chunker's logic, so a mistake there cannot hide itself.
"""

from collections.abc import Iterable

from app.chunking.chunker import PART_SEPARATOR, NewChunk, SourceParagraph
from app.chunking.tokens import CountTokens
from app.db.models import SectionType


class ChunkCheckError(Exception):
    """The chunks break a rule, so they must not be saved."""


def check_chunks(
    paragraphs: Iterable[SourceParagraph],
    chunks: list[NewChunk],
    max_tokens: int,
    count: CountTokens,
) -> None:
    source = {p.id: p for p in paragraphs}
    eligible = {id for id, p in source.items() if p.section_type == SectionType.JUDGMENT}
    covered = {id: bytearray(len(source[id].text)) for id in eligible}  # 1 = in a chunk

    for number, chunk in enumerate(chunks, start=1):
        _check_size(number, chunk, max_tokens, count)
        _check_parts(number, chunk, source, eligible)
        for part in chunk.parts:
            covered[part.paragraph.id][part.start : part.end] = b"\x01" * (part.end - part.start)

    for id, marks in covered.items():
        paragraph = source[id]
        lost = [i for i, mark in enumerate(marks) if not mark and not paragraph.text[i].isspace()]
        if lost:
            raise ChunkCheckError(
                f"{len(lost)} characters of the paragraph at position {paragraph.position} are in"
                f" no chunk, starting at character {lost[0]}"
            )


def _check_size(number: int, chunk: NewChunk, max_tokens: int, count: CountTokens) -> None:
    actual = count(chunk.text)
    if actual != chunk.token_count:
        raise ChunkCheckError(f"chunk {number} has {actual} tokens, not {chunk.token_count}")
    if actual > max_tokens:
        raise ChunkCheckError(f"chunk {number} has {actual} tokens; the limit is {max_tokens}")


def _check_parts(
    number: int, chunk: NewChunk, source: dict[int, SourceParagraph], eligible: set[int]
) -> None:
    texts: list[str] = []
    for part in chunk.parts:
        id = part.paragraph.id
        if id not in eligible:
            raise ChunkCheckError(f"chunk {number} uses text that is not this judgment's own")
        text = source[id].text
        if not 0 <= part.start < part.end <= len(text):
            raise ChunkCheckError(f"chunk {number} has a character range outside its paragraph")
        if len(chunk.parts) > 1 and text[part.start : part.end] != text.strip():
            raise ChunkCheckError(f"chunk {number} joins paragraphs that are not whole")
        texts.append(text[part.start : part.end])

    if not texts or chunk.text != PART_SEPARATOR.join(texts):
        raise ChunkCheckError(f"chunk {number} does not match its linked paragraphs")
    # Any row in between, such as a judge's name, would leave a gap here.
    positions = [source[part.paragraph.id].position for part in chunk.parts]
    if positions != list(range(positions[0], positions[0] + len(positions))):
        raise ChunkCheckError(f"chunk {number} joins paragraphs that are not next to each other")

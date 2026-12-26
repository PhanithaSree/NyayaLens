"""Groups and splits the court's paragraphs into chunks that fit an embedding model.

A paragraph that fits stays whole. A very short one joins the next. A long one is split.
This module knows nothing about the database, so the rules are easy to test.
"""

from bisect import bisect_right
from collections.abc import Iterable
from dataclasses import dataclass

from app.chunking.sentences import Span, split_sentences
from app.chunking.tokens import CountTokens
from app.db.models import SectionType

# Shorter rows, such as headings and "Leave granted.", mean little on their own.
SHORT_TOKENS = 64
PART_SEPARATOR = "\n\n"


@dataclass(frozen=True)
class SourceParagraph:
    id: int
    position: int
    number: str | None  # The court's paragraph number
    section_type: str
    text: str


@dataclass(frozen=True)
class ChunkPart:
    """The part of one paragraph that a chunk covers: paragraph.text[start:end]"""

    paragraph: SourceParagraph
    start: int
    end: int

    @property
    def text(self) -> str:
        return self.paragraph.text[self.start : self.end]


@dataclass(frozen=True)
class NewChunk:
    parts: tuple[ChunkPart, ...]
    text: str
    token_count: int


def chunk_key(cnr: str, chunk_set: str, position: int) -> str:
    """The chunk's permanent ID. The database's own row number changes after a rebuild."""
    return f"{cnr}:{chunk_set}:{position}"


def chunk_paragraphs(
    paragraphs: Iterable[SourceParagraph],
    max_tokens: int,
    overlap_tokens: int,
    count: CountTokens,
) -> list[NewChunk]:
    """Chunks one judgment. The same input always gives the same result."""

    def build(*parts: ChunkPart) -> NewChunk:
        text = PART_SEPARATOR.join(part.text for part in parts)
        return NewChunk(parts, text, count(text))

    chunks: list[NewChunk] = []
    for group in _groups(paragraphs):
        waiting: NewChunk | None = None  # The last chunk, while it can still grow
        for paragraph in group:
            whole = build(_trimmed(paragraph, 0, len(paragraph.text)))
            if waiting and _may_join(waiting, whole):
                joined = build(*waiting.parts, *whole.parts)
                if joined.token_count <= max_tokens:
                    waiting = joined
                    continue
            if waiting:
                chunks.append(waiting)
                waiting = None
            if whole.token_count <= max_tokens:
                waiting = whole
            else:
                spans = _split(paragraph.text, max_tokens, overlap_tokens, count)
                chunks += [build(_trimmed(paragraph, *span)) for span in spans]
        if waiting:
            chunks.append(waiting)
    return chunks


def _may_join(waiting: NewChunk, following: NewChunk) -> bool:
    if waiting.token_count >= SHORT_TOKENS:
        return False
    # A short row without a number, after a numbered paragraph, is the next section's heading.
    after_numbered = waiting.parts[-1].paragraph.number is not None
    is_heading = (
        following.parts[0].paragraph.number is None and following.token_count < SHORT_TOKENS
    )
    return not (after_numbered and is_heading)


def _groups(paragraphs: Iterable[SourceParagraph]) -> list[list[SourceParagraph]]:
    """Runs of the court's text with nothing else between them.

    A judge's name is stored as OTHER, so separate opinions always fall in separate groups.
    """
    groups: list[list[SourceParagraph]] = [[]]
    for paragraph in sorted(paragraphs, key=lambda p: p.position):
        if paragraph.section_type != SectionType.JUDGMENT:
            groups.append([])
        else:
            groups[-1].append(paragraph)
    return [group for group in groups if group]


def _trimmed(paragraph: SourceParagraph, start: int, end: int) -> ChunkPart:
    """Leaves out spaces at either end, and moves the positions to match."""
    text = paragraph.text[start:end]
    start += len(text) - len(text.lstrip())
    return ChunkPart(paragraph, start, start + len(text.strip()))


# --- Splitting a long paragraph ---


def _split(text: str, max_tokens: int, overlap_tokens: int, count: CountTokens) -> list[Span]:
    def size(start: int, end: int) -> int:
        return count(text[start:end].strip())

    special_tokens = count("")
    units: list[Span] = []  # The smallest pieces we may need: normally sentences
    block_ends: set[int] = set()  # How many units come before each blank line
    for block in split_sentences(text):
        for start, end in block:
            if size(start, end) <= max_tokens:
                units.append((start, end))
            else:
                units += _cut_sentence(text, start, end, max_tokens, count)
        block_ends.add(len(units))

    pieces: list[Span] = []
    first = done = 0  # The piece starts at unit `first`; units before `done` are covered
    while done < len(units):
        # Each piece takes at least one new unit, so this always finishes.
        last = done + 1
        while last < len(units) and size(units[first][0], units[last][1]) <= max_tokens:
            last += 1
        if last < len(units):
            last = _prefer_blank_line(units, block_ends, first, done, last, max_tokens, size)
        pieces.append((units[first][0], units[last - 1][1]))
        if last == len(units):
            break

        # Repeat the last sentences, if they are short enough to leave room for a new one.
        start = last
        while (
            start - 1 > first
            and size(units[start - 1][0], units[last - 1][1]) - special_tokens <= overlap_tokens
            and size(units[start - 1][0], units[last][1]) <= max_tokens
        ):
            start -= 1
        first, done = start, last
    return pieces


def _prefer_blank_line(units, block_ends, first, done, last, max_tokens, size) -> int:
    """Ends the piece at a blank line instead, if that leaves it at least half full."""
    for end in range(last, done, -1):
        if size(units[first][0], units[end - 1][1]) < max_tokens / 2:
            break
        if end in block_ends:
            return end
    return last


def _cut_sentence(
    text: str, start: int, end: int, max_tokens: int, count: CountTokens
) -> list[Span]:
    """For a sentence longer than the limit: cuts between words, or inside a huge word."""
    spaces = [i + 1 for i in range(start, end - 1) if text[i].isspace()] + [end]
    spans: list[Span] = []
    while start < end:
        for stops in (spaces, range(start + 1, end + 1)):
            stops = stops[bisect_right(stops, start) :]
            fitting = bisect_right(
                stops, max_tokens, key=lambda stop: count(text[start:stop].strip())
            )
            if fitting:
                break
        # A single character always fits, so there is always somewhere to stop.
        spans.append((start, stops[max(fitting, 1) - 1]))
        start = spans[-1][1]
    return spans

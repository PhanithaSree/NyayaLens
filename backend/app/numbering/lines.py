"""Finds the printed lines of each stored paragraph again.

The database keeps a paragraph's text but not where its lines were printed. The checks need
those positions, so this module spells each stored text out of the PDF's lines. It uses only
public results of the parser and changes nothing.
"""

import re
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace

from app.ingestion.pdf_text import Line

# Some files print the judge's name and paragraph 1 on one line: "A. B. NAME, J. 1. Leave..."
NAME_AND_FIRST = re.compile(r"^.{3,80}?\b(?:J|CJI)\.\s(1\. .+)$")
WHOLE_NUMBER = re.compile(r"^\d{1,3}\.?\s")
STARTS_WITH_NUMBER = re.compile(r"^\W?\d")
SAME_COLUMN = 2  # Points. Printed columns vary by about one
MIN_COLUMN_SHARE = 0.1
HANGING = -10  # Numbers this far left of the text have a column of their own, as since 2024


@dataclass(frozen=True)
class StoredText:
    page_start: int
    page_end: int
    text: str


@dataclass(frozen=True)
class Layout:
    """Where one judgment prints its text and its paragraph numbers."""

    body_size: float
    margins: tuple[float, float]  # Left edge of the text on even and odd pages
    number_column: float | None  # Measured from the margin. None: no whole number to learn from

    @property
    def hanging(self) -> bool:
        return self.number_column is not None and self.number_column <= HANGING

    def indent(self, line: Line) -> float:
        return line.x - self.margins[line.page % 2]


def match_lines(
    pages: Sequence[Sequence[Line]], paragraphs: Iterable[StoredText]
) -> list[list[Line] | None]:
    """The lines of each paragraph, in the same order. None where the text cannot be spelled.

    The paragraphs must be in printed order: each one is searched for after the one before it.
    """
    lines = [line for page in pages for line in page]
    letters = [_letters(line.text) for line in lines]
    first_of_page: dict[int, int] = {}
    for index, line in enumerate(lines):
        first_of_page.setdefault(line.page, index)

    result: list[list[Line] | None] = []
    position = 0
    for paragraph in paragraphs:
        start = max(position, first_of_page.get(paragraph.page_start, len(lines)))
        end = next(
            (first_of_page[p] for p in sorted(first_of_page) if p > paragraph.page_end), len(lines)
        )
        found = _spell(_letters(paragraph.text), lines, letters, start, end)
        if found is None:
            result.append(None)  # The next search starts at the same place as this one
            continue
        position = found[-1][0] + 1
        result.append([line for _, line in found])
    return result


def _letters(text: str) -> str:
    """Without spaces: joining lines into a paragraph changes only those."""
    return "".join(text.split())


def _spell(
    wanted: str, lines: list[Line], letters: list[str], start: int, end: int
) -> list[tuple[int, Line]] | None:
    """Chooses lines from start to end that spell the wanted text exactly.

    Lines may be left out, such as a page header or a footnote. A left-out line can match by
    chance: a margin letter "A" where the text goes on with "A court". Then a later line does
    not fit, and the search goes back to the last choice.
    """
    if not wanted:
        return None
    for first in range(start, end):
        opening = _opening(wanted, lines[first], letters[first])
        if opening is None:
            continue
        opening_line, length = opening
        chosen = [(first, opening_line, length)]
        dead_ends: set[tuple[int, int]] = set()
        index, done = first + 1, length
        while True:
            if done == len(wanted):
                return [(i, line) for i, line, _ in chosen]
            if index < end and (index, done) not in dead_ends:
                if letters[index] and wanted.startswith(letters[index], done):
                    chosen.append((index, lines[index], len(letters[index])))
                    done += len(letters[index])
                index += 1
                continue
            # No line is left, or this place failed before. Leave out the last chosen line.
            last, _, length = chosen.pop()
            if not chosen:
                break
            done -= length
            dead_ends.add((last + 1, done + length))
            index = last + 1
    return None


def _opening(wanted: str, line: Line, letters: str) -> tuple[Line, int] | None:
    if letters and wanted.startswith(letters):
        return line, len(letters)
    match = NAME_AND_FIRST.match(line.text)
    if match and wanted.startswith(_letters(match[1])):
        return replace(line, text=match[1]), len(_letters(match[1]))
    return None


def find_layout(paragraphs: Iterable[tuple[str | None, list[Line]]]) -> Layout | None:
    """Learns the layout from the detected number and the lines of every matched paragraph.

    None only when no paragraph was matched. Every number is then withheld anyway.
    """
    known = [(number, lines) for number, lines in paragraphs if lines]
    every_line = [line for _, lines in known for line in lines]
    if not every_line:
        return None
    body_size = Counter(line.size for line in every_line).most_common(1)[0][0]
    full = [line for line in every_line if line.size >= 0.9 * body_size]
    # Lines that start with a number may be in the numbers' own column. Without any other line,
    # use them all: the checks must still run.
    text = [line for line in full if not STARTS_WITH_NUMBER.match(line.text)] or full
    pages = [[line for line in text if line.page % 2 == side] for side in (0, 1)]
    layout = Layout(body_size, (_margin(pages[0] or text), _margin(pages[1] or text)), None)
    columns = Counter(
        round(layout.indent(lines[0]))
        for number, lines in known
        if number and "." not in number and WHOLE_NUMBER.match(lines[0].text)
    )
    return replace(layout, number_column=columns.most_common(1)[0][0] if columns else None)


def _margin(lines: list[Line]) -> float:
    """The column furthest left that holds a real share of the lines. Quotations are inside it."""
    for x in sorted({round(line.x) for line in lines}):
        if sum(abs(line.x - x) <= SAME_COLUMN for line in lines) >= MIN_COLUMN_SHARE * len(lines):
            return x
    return min(line.x for line in lines)

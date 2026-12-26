"""Turns the lines of one Supreme Court Reports PDF into labelled paragraphs.

The PDF mixes the court's words with an editor's. Only the court's words are labelled
JUDGMENT. If we cannot find where they start, we raise an error instead of guessing.
"""

import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field, replace

from app.db.models import SectionType
from app.ingestion.pdf_text import Line

# Older layout: "The Judgment of the Court was delivered by"
DELIVERED = re.compile(
    r"^The (?:Judgments?|Orders?)\W* of the Court (?:was|were) (?:delivered|passed)\b", re.I
)
# Newer layout: "Judgment / Order of the Supreme Court", then a line with just one of them.
COURT_HEADING = re.compile(r"^Judgment\s*/\s*Order of the Supreme Court$", re.I)
OPINION_HEADING = re.compile(r"^(?:JUDGMENTS?|ORDER|O R D E R|J U D G M E N T)$", re.I)
# A judge's name on its own line, such as "DEEPAK GUPTA, J."
AUTHOR = re.compile(r"^[A-Z][\w.'’\- ]{2,60}?,?\s*(?:J|JJ|CJI|CJ)\s*\.?,?\s*:?$")
# Some files print the name and the first paragraph on one line: "A. B. NAME, J. 1. Leave..."
AUTHOR_AND_FIRST = re.compile(r"^([A-Z][A-Z.'’\- ]+, (?:J|CJI)\.) (1\. .+)$")
# Case and lawyer details, between the headnote and the judgment.
CASE_DETAILS = re.compile(r"^(?:[A-Z/ ]+ JURISDICTION\b|Case Arising From$)")
# The editor's closing lines, after the judgment.
CLOSING = re.compile(r"^\W?(?:Headnotes? prepared by|Result of the case)\b", re.I)
OLD_CLOSING = re.compile(
    r"\b(?:appeals?|petitions?|applications?|matters?|references?|suits?|case)\b.*"
    r"\b(?:allowed|dismissed|disposed|referred|answered|rejected|closed)\b",
    re.I,
)
NUMBER = re.compile(r"^(\d{1,3}(?:\.\d{1,2}){0,3})\s*\.{0,2}\s+(?=\S)|^(\d{1,3})\.(?=[A-Z“‘(])")
# "Background ........ 5", or the title of such a list
CONTENTS = re.compile(r"\.{5,}|\.{2,}\s*\d+\W?$|^(?:Table of )?Contents\W?$|^INDEX\W?$", re.I)
FOOTNOTE_MARK = re.compile(r"^(?:[⁰¹²³⁴⁵⁶⁷⁸⁹]+|\d{1,3}\s|[*#†‡])")

MAX_SKIPPED_NUMBERS = 2


class ParseError(Exception):
    """The PDF does not have a structure we can read safely."""


@dataclass
class ParsedParagraph:
    section_type: SectionType
    number: str | None
    page_start: int
    page_end: int
    text: str


@dataclass
class ParsedJudgment:
    paragraphs: list[ParsedParagraph]
    warnings: list[str] = field(default_factory=list)


@dataclass
class _Block:
    """Lines printed together, with a larger gap before and after."""

    lines: list[Line]

    @property
    def text(self) -> str:
        return join_lines(line.text for line in self.lines)


def parse_judgment(pages: list[list[Line]]) -> ParsedJudgment:
    if not any(pages):
        raise ParseError("The PDF has no text")
    body_size = _most_common(line.size for page in pages for line in page)
    body, footnotes = _separate_footnotes(_remove_page_furniture(pages), body_size)

    body = _split_author_from_text(body)
    start, court_start = _find_start(body)
    end = _find_end(body, court_start, body_size)
    court_lines = body[court_start:end]
    if not court_lines:
        raise ParseError("No text found after the start of the judgment")

    leading = _line_spacing(body, body_size)
    warnings: list[str] = []
    paragraphs = _front_matter(body[:start], leading)
    paragraphs += _plain(body[start:court_start], leading, SectionType.OTHER)
    paragraphs += _CourtText(court_lines, body_size, leading, warnings).paragraphs()
    paragraphs += _plain(body[end:], leading, SectionType.OTHER)
    paragraphs += _plain(footnotes, leading, SectionType.OTHER, split=_starts_footnote)
    if end == len(body):
        warnings.append("editor's closing lines not found")
    return ParsedJudgment(paragraphs, warnings)


def join_lines(lines: Iterable[str]) -> str:
    """Joins printed lines. A word split by a hyphen keeps the hyphen: "sub-" + "section"."""
    text = ""
    for line in lines:
        glue = "" if not text or re.search(r"\w-$", text) and line[:1].isalpha() else " "
        text += glue + line
    return text


# --- Removing what is not part of the text ---


def _remove_page_furniture(pages: list[list[Line]]) -> list[list[Line]]:
    """Drops the page header and the letters A to H printed in the margin."""
    pages = [_remove_margin_letters(page) for page in pages]
    top = _body_top(pages)
    return [[line for line in page if line.y <= top + 8] for page in pages]


def _remove_margin_letters(page: list[Line]) -> list[Line]:
    letters = [line for line in page if re.fullmatch("[A-H]", line.text)]
    column = _most_common(round(line.x / 5) for line in letters) if letters else None
    in_column = [line for line in letters if abs(line.x / 5 - (column or 0)) <= 1.5]
    if len(in_column) < 5:
        return page
    return [line for line in page if line not in in_column]


def _body_top(pages: list[list[Line]]) -> float:
    """The height where text starts on most pages: just below the header's large gap."""
    tops = []
    for page in pages:
        first = page[:6]
        gaps = [
            (above.y - below.y, below.y) for above, below in zip(first, first[1:], strict=False)
        ]
        if gaps and max(gaps)[0] >= 22:
            tops.append(round(max(gaps)[1]))
    if not tops:
        raise ParseError("Page headers not recognised")
    return _most_common(tops)


def _separate_footnotes(pages: list[list[Line]], body_size: float) -> tuple[list[Line], list[Line]]:
    """Footnotes are the small text at the bottom of a page, from the first footnote mark."""
    body: list[Line] = []
    footnotes: list[Line] = []
    for page in pages:
        first_small = len(page)
        while first_small and page[first_small - 1].size <= 0.87 * body_size:
            first_small -= 1
        split = next(
            (i for i in range(first_small, len(page)) if FOOTNOTE_MARK.match(page[i].text)),
            len(page),
        )
        body += page[:split]
        footnotes += page[split:]
    return body, footnotes


def _starts_footnote(line: Line) -> bool:
    return bool(FOOTNOTE_MARK.match(line.text))


# --- Finding the court's words ---


def _split_author_from_text(lines: list[Line]) -> list[Line]:
    result: list[Line] = []
    for line in lines:
        match = AUTHOR_AND_FIRST.match(line.text)
        if match:
            # Move the name up a little, so that it counts as separate from the paragraph.
            result.append(replace(line, text=match[1], y=line.y + 2 * line.size))
            result.append(replace(line, text=match[2]))
        else:
            result.append(line)
    return result


def _find_start(lines: list[Line]) -> tuple[int, int]:
    """Returns where the start marker begins, and where the court's text begins."""
    for i, line in enumerate(lines):
        if DELIVERED.match(line.text):
            # The judge's name follows, on this line or one of the next two.
            for j in range(i, min(i + 3, len(lines))):
                if re.search(r"\b(?:J|JJ|CJI|CJ)\s*\.?\s*:?$", lines[j].text):
                    return i, j + 1
                if OPINION_HEADING.match(lines[j].text):
                    return i, j + 1
            return i, i + 1
        if COURT_HEADING.match(line.text):
            for j in range(i + 1, min(i + 4, len(lines) - 1)):
                if OPINION_HEADING.match(lines[j].text):
                    has_author = AUTHOR.match(lines[j + 1].text)
                    return i, j + 2 if has_author else j + 1
    raise ParseError("Start of the judgment not found")


def _find_end(lines: list[Line], start: int, body_size: float) -> int:
    last_page = lines[-1].page
    for i in range(start, len(lines)):
        line = lines[i]
        if line.page < last_page - 1:
            continue
        is_small = line.size <= 0.87 * body_size
        if CLOSING.match(line.text) or (is_small and OLD_CLOSING.search(line.text)):
            return i
    return len(lines)


# --- Building paragraphs ---


def _line_spacing(lines: list[Line], body_size: float) -> float:
    """The normal distance between lines: the smallest one that is common.

    The most common one is not safe. In a short judgment it can be the paragraph gap.
    """
    steps = Counter(
        round(a.y - b.y)
        for a, b in zip(lines, lines[1:], strict=False)
        if a.page == b.page and a.size == b.size == body_size and 0 < a.y - b.y < 2 * body_size
    )
    common = [step for step, count in steps.items() if count >= 0.15 * steps.total()]
    return min(common, default=1.2 * body_size)


def _split_blocks(lines: list[Line], leading: float) -> list[_Block]:
    blocks: list[_Block] = []
    for line in lines:
        previous = blocks[-1].lines[-1] if blocks else None
        if previous is None or _is_new_block(previous, line, leading):
            blocks.append(_Block([line]))
        else:
            blocks[-1].lines.append(line)
    return blocks


def _is_new_block(previous: Line, line: Line, leading: float) -> bool:
    if line.page == previous.page:
        return previous.y - line.y > 1.15 * leading
    # On a new page there is no gap to measure. An unfinished sentence continues.
    if NUMBER.match(line.text):
        return True
    return bool(re.search(r"[.:;?!”\"’)]$", previous.text)) and not line.text[:1].islower()


def _front_matter(lines: list[Line], leading: float) -> list[ParsedParagraph]:
    split = next((i for i, line in enumerate(lines) if CASE_DETAILS.match(line.text)), len(lines))
    return _plain(lines[:split], leading, SectionType.HEADNOTE) + _plain(
        lines[split:], leading, SectionType.OTHER
    )


def _plain(lines, leading, section, split=None) -> list[ParsedParagraph]:
    """Text that is stored but never cited, so its numbers are not recorded."""
    if split:
        blocks: list[_Block] = []
        for line in lines:
            if blocks and not split(line):
                blocks[-1].lines.append(line)
            else:
                blocks.append(_Block([line]))
    else:
        blocks = _split_blocks(lines, leading)
    return [
        ParsedParagraph(section, None, b.lines[0].page, b.lines[-1].page, b.text) for b in blocks
    ]


def _has_main_number(line: Line) -> bool:
    """True for "4. Text" but not for "4.1 Text"."""
    match = NUMBER.match(line.text)
    return bool(match) and "." not in (match[1] or match[2])


class _CourtText:
    """Finds the court's own paragraph numbers.

    A number is accepted only if it is printed where paragraph numbers go AND continues the
    sequence. Everything else, such as numbers in quotations and tables, stays in the text.
    """

    def __init__(
        self, lines: list[Line], body_size: float, leading: float, warnings: list[str]
    ) -> None:
        self.body_size = body_size
        self.warnings = warnings
        self.margins = {
            side: self._margin([line for line in lines if line.page % 2 == side]) for side in (0, 1)
        }
        self.hanging = self._numbers_hang(lines)
        self.blocks = self._split_at_indents(_split_blocks(lines, leading))
        self.last: tuple[int, ...] = (0,)
        self.may_restart = False
        self.rows: list[ParsedParagraph] = []

    def paragraphs(self) -> list[ParsedParagraph]:
        for index, block in enumerate(self.blocks):
            self._add(block, index)
        if not any(row.number for row in self.rows):
            self.warnings.append("no paragraph numbers found")
        return self.rows

    def _margin(self, lines: list[Line]) -> float:
        """The left edge of normal text. Odd and even pages can differ."""
        full = [line for line in lines if line.size >= 0.9 * self.body_size]
        for x in sorted({round(line.x) for line in full}):
            column = [line for line in full if abs(line.x - x) <= 2]
            numbered = sum(_has_main_number(line) for line in column)
            if len(column) >= max(2, 0.04 * len(full)) and numbered < 0.7 * len(column):
                return x
        return min((line.x for line in full), default=0)

    def _numbers_hang(self, lines: list[Line]) -> bool:
        """True if paragraph numbers are printed to the left of the text, as since 2024."""
        left = [line for line in lines if line.x <= self.margins[line.page % 2] - 10]
        return len(left) >= 3 and sum(map(_has_main_number, left)) >= 0.7 * len(left)

    def _indent(self, line: Line) -> float:
        return line.x - self.margins[line.page % 2]

    def _split_at_indents(self, blocks: list[_Block]) -> list[_Block]:
        """Some pages have no extra gap between paragraphs, only an indented first line."""
        result: list[_Block] = []
        for block in blocks:
            result.append(_Block([block.lines[0]]))
            for previous, line in zip(block.lines, block.lines[1:], strict=False):
                steps_in = self._indent(previous) <= 5 and 15 <= self._indent(line) <= 35
                in_number_column = self.hanging and self._indent(line) <= -10
                if (steps_in and NUMBER.match(line.text)) or in_number_column:
                    result.append(_Block([line]))
                else:
                    result[-1].lines.append(line)
        return result

    def _is_quoted(self, block: _Block) -> bool:
        """Every line of a quotation is indented."""
        return min(self._indent(line) for line in block.lines) > 5

    def _is_opinion_heading(self, block: _Block, index: int) -> bool:
        """A judge's name, or "Judgment" or "Order", that starts a new part of the judgment."""
        if len(block.lines) > 1:
            return False
        if not AUTHOR.match(block.text) and not OPINION_HEADING.match(block.text):
            return False
        following = next(
            (b for b in self.blocks[index + 1 :] if len(b.lines) > 1 or NUMBER.match(b.text)), None
        )
        return following is not None and not self._is_quoted(following)

    def _add(self, block: _Block, index: int) -> None:
        text = block.text
        page_start, page_end = block.lines[0].page, block.lines[-1].page
        # A contents list comes before paragraph 1. Later on, dots only mark an omission.
        if self.last == (0,) and CONTENTS.search(text):
            self.rows.append(ParsedParagraph(SectionType.OTHER, None, page_start, page_end, text))
            return
        if self._is_opinion_heading(block, index):
            # Another judge's opinion, or the final order: numbering may start again at 1.
            self.may_restart = True
            self.rows.append(ParsedParagraph(SectionType.OTHER, None, page_start, page_end, text))
            return

        number = self._own_number(block)
        if number:
            self._detach_heading()
            self.rows.append(
                ParsedParagraph(SectionType.JUDGMENT, number, page_start, page_end, text)
            )
        elif self.rows and self.rows[-1].number:
            # Quotations and further text belong to the numbered paragraph above them.
            self.rows[-1].text += "\n\n" + text
            self.rows[-1].page_end = page_end
        else:
            self.rows.append(
                ParsedParagraph(SectionType.JUDGMENT, None, page_start, page_end, text)
            )

    def _own_number(self, block: _Block) -> str | None:
        match = NUMBER.match(block.lines[0].text)
        if not match:
            return None
        found = match[1] or match[2]
        if not self._is_in_number_position(block, found):
            return None
        parts = tuple(int(part) for part in found.split("."))
        restarts = self.may_restart and parts == (1,)
        if not restarts and not self._continues(parts):
            # A new opinion can also open with an unnumbered paragraph and then print "2.".
            restarts = self.may_restart and parts in ((2,), (3,))
            if not restarts:
                return None
        if len(parts) == 1 and not restarts and parts[0] > self.last[0] + 1:
            self.warnings.append(f"paragraph number missing before {found}")
        self.last = parts
        self.may_restart = False
        return found

    def _is_in_number_position(self, block: _Block, found: str) -> bool:
        first = block.lines[0]
        if first.size < 0.9 * self.body_size:
            return False
        if self.hanging:
            return self._indent(first) <= (60 if "." in found else -10)
        following = next((line for line in block.lines if line.y != first.y), None)
        if following is None:
            # One line gives no second line to compare, so skipping a number is not allowed.
            follows_directly = int(found.split(".")[0]) <= self.last[0] + 1
            return self._indent(first) <= 35 and (follows_directly or self.may_restart)
        # The first line is indented and the next returns to the margin. In a quotation,
        # the next line stays indented.
        return self._indent(following) <= 5

    def _continues(self, parts: tuple[int, ...]) -> bool:
        last = self.last
        if len(parts) == 1:
            return last[0] < parts[0] <= last[0] + 1 + MAX_SKIPPED_NUMBERS
        if parts[:-1] == last[: len(parts) - 1]:  # 3.1 to 3.2, or 3.1.4 to 3.2
            previous = last[len(parts) - 1] if len(last) >= len(parts) else 0
            return parts[-1] == previous + 1
        return parts == (last[0] + 1, 1)  # 3.4 to 4.1, when "4" is not printed alone

    def _detach_heading(self) -> None:
        """Moves headings such as "Submissions" out of the paragraph printed above them."""
        row = self.rows[-1] if self.rows else None
        headings: list[str] = []
        while row and row.number and "\n\n" in row.text:
            text, last = row.text.rsplit("\n\n", 1)
            is_sentence = re.search(r"[.;,?!”\"’)\-–]$|^\(?emphasis|^x{3}", last)
            if len(last) > 120 or is_sentence or NUMBER.match(last):
                break
            row.text = text
            headings.insert(0, last)
        for heading in headings:
            page = row.page_end
            self.rows.append(ParsedParagraph(SectionType.JUDGMENT, None, page, page, heading))


def _most_common(values: Iterable):
    return Counter(values).most_common(1)[0][0]

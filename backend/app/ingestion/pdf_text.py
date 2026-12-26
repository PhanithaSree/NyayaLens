"""Reads a PDF as positioned lines of text.

Position and size matter here: they show what plain text hides, such as whether
"6." starts the court's own paragraph 6 or sits inside a quotation.
"""

from collections import Counter
from ctypes import c_double
from dataclasses import dataclass
from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c

LINE_END_HYPHENS = ("\x02", "\ufffe")  # pdfium's marks for a hyphen that ends a line
SUPERSCRIPTS = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")


class PdfReadError(Exception):
    """The file is damaged, locked or not a PDF."""


@dataclass(frozen=True)
class Line:
    page: int  # Counted from 1
    x: float  # Left edge. Larger means further right
    y: float  # Baseline. Larger means higher on the page
    size: float  # Font size of most of the line
    text: str


@dataclass(frozen=True)
class _Char:
    text: str
    x: float
    right: float
    y: float
    size: float


def extract_pages(path: Path) -> list[list[Line]]:
    """Returns the lines of each page, from top to bottom."""
    try:
        document = pdfium.PdfDocument(path)
    except (pdfium.PdfiumError, FileNotFoundError) as error:
        raise PdfReadError(f"Cannot open the PDF: {error}") from error
    try:
        return [_page_lines(document, index) for index in range(len(document))]
    except pdfium.PdfiumError as error:
        raise PdfReadError(f"Cannot read a page: {error}") from error
    finally:
        document.close()


def _page_lines(document: pdfium.PdfDocument, index: int) -> list[Line]:
    page = document[index]
    text_page = page.get_textpage()
    try:
        rows = _split_rows(_read_chars(text_page))
    finally:
        text_page.close()
        page.close()
    lines = [_make_line(index + 1, row) for row in rows]
    return sorted((line for line in lines if line.text), key=lambda line: (-line.y, line.x))


def _read_chars(text_page: pdfium.PdfTextPage) -> list[_Char]:
    chars: list[_Char] = []
    x, y = c_double(), c_double()
    letter_right = 0.0  # Right edge of the last visible letter
    for i in range(text_page.count_chars()):
        text = chr(pdfium_c.FPDFText_GetUnicode(text_page, i))
        left, _, right, _ = text_page.get_charbox(i)
        pdfium_c.FPDFText_GetCharOrigin(text_page, i, x, y)
        if text in "\r\n":
            chars.append(_Char("\n", x.value, x.value, y.value, 0))
            continue
        size = _char_size(text_page, i)
        if (
            text == " "
            and len(chars) > 1
            and chars[-1].x == chars[-2].x  # Two letters drawn as one shape, such as "fi"
            and left < letter_right - 0.15 * size
        ):
            continue  # The space starts inside that shape, so it is false: "fi led" -> "filed"
        if text in LINE_END_HYPHENS:
            text = "-"
        elif ord(text) < 32:
            text = " "  # A list bullet with no readable character
        chars.append(_Char(text, x.value, right, y.value, size))
        if text != " ":
            letter_right = right
    return chars


def _char_size(text_page: pdfium.PdfTextPage, index: int) -> float:
    """Newer PDFs give a font size of 1 and scale it with a matrix."""
    matrix = pdfium_c.FS_MATRIX()
    pdfium_c.FPDFText_GetMatrix(text_page, index, matrix)
    return pdfium_c.FPDFText_GetFontSize(text_page, index) * abs(matrix.d)


def _split_rows(chars: list[_Char]) -> list[list[_Char]]:
    """Groups characters that share a baseline. A raised footnote mark stays with its line."""
    rows: list[list[_Char]] = []
    row: list[_Char] = []
    for char in chars:
        if char.text == "\n":
            continue  # Positions decide instead: pdfium also breaks lines at footnote marks
        if row:
            size = max(row[-1].size, char.size)
            same_height = abs(char.y - row[-1].y) < 0.5 * size
            moves_right = char.x >= row[-1].x - 1
            if not (same_height and moves_right):
                rows.append(row)
                row = []
        row.append(char)
    if row:
        rows.append(row)
    return rows


def _make_line(page: int, row: list[_Char]) -> Line:
    visible = [char for char in row if char.text.strip()]
    if not visible:
        return Line(page, 0, 0, 0, "")
    size = Counter(round(char.size, 1) for char in visible).most_common(1)[0][0]
    baseline = Counter(round(c.y, 1) for c in visible if round(c.size, 1) == size).most_common(1)
    y = baseline[0][0]

    parts: list[str] = []
    previous: _Char | None = None
    for char in row:
        if previous and char.text != " " and char.x - previous.right > 0.25 * size:
            parts.append(" ")
        is_raised = char.size < 0.8 * size and char.y > y + 0.1 * size
        parts.append(char.text.translate(SUPERSCRIPTS) if is_raised else char.text)
        previous = char
    return Line(page, round(visible[0].x, 1), y, size, " ".join("".join(parts).split()))

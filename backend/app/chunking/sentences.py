"""Finds good places to cut a long paragraph."""

import re

Span = tuple[int, int]  # Works like a Python slice: text[start:end]

BLANK_LINE = re.compile(r"\n\n")
# An end mark, any closing quotes or brackets, then a space and what looks like a new start.
# A semicolon counts, because statutes and orders list their points that way.
# "no. 5" is a number, but "he said no." is a sentence.
SENTENCE_END = re.compile(r"(?!(?<=\bno)\.\s+\d)[.?!;][\"'”’)\]]*\s+(?=[A-Z0-9“\"‘'(\[])")
# A full stop after one of these does not end a sentence: "State v. Ram", "Nos. 5 and 6"
ABBREVIATION = re.compile(
    r"(?:^|[\s(\[“\"‘'/.])"
    r"(?:v|vs|Nos?|nos|Arts?|Secs?|Ss?|Cls?|Mrs?|Ms|Dr|Smt|Shri|Sri|Kum|Prof|Hon|Ors|Anr|Ltd|Pvt"
    r"|Co|Corp|Inc|Govt|Rs|Re|cf|viz|etc|ibid|[Pp]aras?|pp?|Vols?|[Ee]ds?|i\.e|e\.g|JJ?|CJI?"
    r"|Addl|Dist|Crl|Civ|Exh?s?|Annex|Sub|[A-Z])\.$"
)
# "12." or "(3)." alone is the number of a point, not a sentence.
LIST_NUMBER = re.compile(r"^\W*\d+(?:\.\d+)*\W*$")


def split_sentences(text: str) -> list[list[Span]]:
    """Returns the sentences of each block. Blocks are separated by blank lines.

    Together the spans cover the whole text, so a wrong guess here can never lose text.
    """
    ends = [match.end() for match in BLANK_LINE.finditer(text)] + [len(text)]
    starts = [0, *ends[:-1]]
    return [
        _sentences(text, start, end) for start, end in zip(starts, ends, strict=True) if end > start
    ]


def _sentences(text: str, start: int, end: int) -> list[Span]:
    spans: list[Span] = []
    for match in SENTENCE_END.finditer(text, start, end):
        sentence = text[start : match.start() + 1]
        if ABBREVIATION.search(sentence) or LIST_NUMBER.match(sentence):
            continue
        spans.append((start, match.end()))
        start = match.end()
    if start < end:
        spans.append((start, end))
    return spans

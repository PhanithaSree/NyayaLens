"""Keyword search with BM25, using SQLite's full-text search (FTS5) in memory.

Meaning-based search is weak at exact terms such as "section 302" or a party's name. BM25 finds
them. The index is built when the program starts; the database file is not changed.
"""

import re
import sqlite3
from collections.abc import Sequence

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.chunking.chunker import chunk_key
from app.db.models import Judgment
from app.embedding.pipeline import read_chunks
from app.embedding.store import text_checksum
from app.retrieval.search import ChunkHit

DOTTED = re.compile(r"\b(?:[A-Za-z]{1,2}\.){2,}")  # "I.P.C.", "Cr.P.C."
SECTION_LETTER = re.compile(r"\b(\d+)-([A-Za-z])\b")  # "498-A"
# Rare in judgments, so BM25 would treat them as important, but they say nothing about the topic
QUESTION_WORDS = frozenset(
    "a an and any are be been can could did do does for from had has have how i if in is it its"
    " may me my of on or our shall should tell that the their there these they this to was we"
    " were what when where whether which who whom whose why will with would you your".split()
)


def normalize(text: str) -> str:
    """One spelling for the same term: "I.P.C." is IPC, "498-A" is 498A."""
    text = DOTTED.sub(lambda match: match[0].replace(".", "") + " ", text)
    return SECTION_LETTER.sub(r"\1\2", text)


def match_query(question: str) -> str | None:
    """A safe FTS5 query: any word may match, and more or rarer matches score higher.

    Every word is put in quotes, so "AND", "*" or a quotation mark cannot act as a command.
    """
    words = list(dict.fromkeys(re.findall(r"[^\W_]+", normalize(question).lower())))
    useful = [word for word in words if word not in QUESTION_WORDS] or words
    return " OR ".join(f'"{word}"' for word in useful) or None


class Bm25Searcher:
    """Holds the index of one chunk set. Use `load_bm25` to create it."""

    def __init__(
        self, chunk_keys: Sequence[str], titles: Sequence[str], texts: Sequence[str]
    ) -> None:
        self._chunk_keys = list(chunk_keys)
        self._text_sha256 = [text_checksum(text) for text in texts]
        # The API answers in several threads. This SQLite build allows sharing one connection.
        self._db = sqlite3.connect(":memory:", check_same_thread=False)
        # content='': keep only the index, not a second copy of the text.
        # porter: "dismissed" also finds "dismissal".
        self._db.execute(
            "CREATE VIRTUAL TABLE chunks USING fts5(title, text, content='',"
            " tokenize='porter unicode61')"
        )
        # The title is searchable too, because a chunk rarely names its own case
        self._db.executemany(
            "INSERT INTO chunks (rowid, title, text) VALUES (?, ?, ?)",
            (
                (row, normalize(title), normalize(text))
                for row, (title, text) in enumerate(zip(titles, texts, strict=True))
            ),
        )

    def __len__(self) -> int:
        return len(self._chunk_keys)

    def search(self, question: str, k: int) -> list[ChunkHit]:
        """The k best matches, best first. Empty if no word of the question is found."""
        if k < 1:
            raise ValueError("k must be at least 1")
        query = match_query(question)
        if query is None:
            return []
        rows = self._db.execute(
            # FTS5 gives better matches a lower number, so the sign is changed for the score
            "SELECT rowid, -bm25(chunks) FROM chunks WHERE chunks MATCH ?"
            " ORDER BY bm25(chunks), rowid LIMIT ?",
            (query, k),
        )
        return [ChunkHit(self._chunk_keys[i], score, self._text_sha256[i]) for i, score in rows]


def load_bm25(engine: Engine, chunk_set: str) -> Bm25Searcher:
    with Session(engine) as session:
        titles = dict(session.execute(select(Judgment.cnr, Judgment.title)).tuples().all())
    keys, names, texts = [], [], []
    for judgment in sorted(read_chunks(engine, chunk_set), key=lambda judgment: judgment.cnr):
        keys += [chunk_key(judgment.cnr, chunk_set, p) for p in judgment.positions]
        names += [titles[judgment.cnr]] * len(judgment.texts)
        texts += judgment.texts
    return Bm25Searcher(keys, names, texts)

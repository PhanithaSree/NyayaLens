"""Whose opinion a paragraph belongs to, for the judgments where the judges wrote separately."""

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator

OPINIONS_FILE = Path(__file__).with_name("opinions.json")


class Opinion(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    from_position: int  # Up to the next opinion, or the end of the judgment
    judges: str
    kind: Literal["court", "agreeing", "partly dissenting", "dissenting", "divided"]
    detail: str | None = None

    @property
    def is_the_courts(self) -> bool:
        return self.kind == "court"

    @property
    def label(self) -> str | None:
        """What the reader must see next to a quote. None for the court's own decision."""
        if self.is_the_courts:
            return None
        if self.kind == "divided":
            return (
                "The judges were divided on part of this case."
                f" From the opinion of {self.judges}, not the court's decision"
            )
        kind = f"{self.kind} {self.detail}" if self.detail else self.kind
        return f"From the separate opinion of {self.judges} ({kind}), not the court's decision"


class NoteQuoteSource(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    position: int
    quote: str


class NotePart(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    heading: str
    quotes: tuple[NoteQuoteSource, ...]


class NoteSource(BaseModel):
    """A fixed note for a judgment without a majority. Written by hand, never by the model."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    summary: str
    parts: tuple[NotePart, ...]


class Opinions(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    note: str
    judgments: dict[str, tuple[Opinion, ...]]
    dissents: dict[str, str] = {}  # One fixed line, for judgments with a majority
    divided: dict[str, NoteSource] = {}

    @model_validator(mode="after")
    def _in_order(self) -> "Opinions":
        for cnr, opinions in self.judgments.items():
            starts = [opinion.from_position for opinion in opinions]
            if starts != sorted(set(starts)):
                raise ValueError(f"{cnr}: the opinions are not in order")
        return self

    def find(self, cnr: str, position: int) -> Opinion | None:
        """The last opinion that starts at or before this paragraph. None: only one opinion."""
        found = None
        for opinion in self.judgments.get(cnr, ()):
            if opinion.from_position <= position:
                found = opinion
        return found


def load_opinions(path: Path = OPINIONS_FILE) -> Opinions:
    return Opinions.model_validate(json.loads(path.read_text(encoding="utf-8")))

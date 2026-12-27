"""Decides whether a paragraph number may be shown. When in doubt, it is not.

A decision without permission holds no number at all, so later code cannot show it by mistake.
It says nothing about whether the paragraph supports a statement.
"""

import hashlib
import logging
import os
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Literal

from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.citation.durable_log import LogError
from app.citation.reviews import (
    LOG_NAME,
    OPENING_LENGTH,
    Difference,
    Invalidation,
    InvalidationLog,
    NumberStatus,
    Review,
    ReviewFileError,
    check_history,
    read_review_file,
)
from app.db.models import Judgment, Paragraph, SectionType
from app.embedding.store import text_checksum
from app.retrieval.sources import JudgmentSource, ParagraphSource

logger = logging.getLogger(__name__)

FoundBy = Literal["loader", "request", "check"]
MAY_BE_SHOWN = {NumberStatus.CHECKED, NumberStatus.LESS_PRECISE}


class HiddenReason(StrEnum):
    NO_NUMBER_DETECTED = "no_number_detected"
    NOT_CHECKED = "not_checked"
    FLAGGED = "flagged"
    WRONG = "wrong"
    REVIEW_OUTDATED = "review_outdated"
    REVIEW_FILE_REFUSED = "review_file_refused"
    LOG_UNAVAILABLE = "log_unavailable"
    PDF_MISSING = "pdf_missing"
    PDF_UNREADABLE = "pdf_unreadable"
    NUMBER_NOT_UNIQUE = "number_not_unique"


@dataclass(frozen=True)
class NumberDecision:
    """Either a number that may be shown, or the reason why there is none."""

    status: NumberStatus
    number: str | None = None
    hidden_because: HiddenReason | None = None

    def __post_init__(self) -> None:
        if (self.number is None) != (self.hidden_because is not None):
            raise ValueError("A decision has either a number or a reason")
        if self.number is not None and self.status not in MAY_BE_SHOWN:
            raise ValueError(f"A number that is {self.status} is never shown")


@dataclass(frozen=True)
class Problem:
    """Something a person should look at. Never contains judgment text."""

    kind: str
    detail: str
    cnr: str | None = None
    position: int | None = None

    def __str__(self) -> str:
        place = [self.cnr, f"position {self.position}" if self.position else None]
        return " ".join(filter(None, [f"[{self.kind}]", *place])) + f": {self.detail}"


@dataclass(frozen=True)
class _Source:
    """What a review is compared with. No text: the paragraph is not in the database."""

    cnr: str
    dataset_path: str
    position: int
    pdf_sha256: str
    text: str | None
    detected_number: str | None


@dataclass(frozen=True)
class _Comparison:
    changed: tuple[Difference, ...]
    found_text_sha256: str | None
    found_pdf_sha256: str | None
    pdf_problem: HiddenReason | None


class ReviewedNumbers:
    """The review list, compared with the database and the PDFs."""

    def __init__(
        self, engine: Engine, reviews_dir: Path, pdf_dir: Path, found_by: FoundBy = "loader"
    ) -> None:
        self.problems: list[Problem] = []
        self.newest: dict[tuple[str, int], Review] = {}
        self._engine = engine
        self._pdf_dir = pdf_dir
        self._pdf_checksums: dict[Path, tuple[int, int, str]] = {}
        self._log = InvalidationLog(reviews_dir / LOG_NAME)
        self._refused: set[str] = set()
        # Set when the log fails. Stays set until the next start, because a change may be unsaved.
        self.numbers_off = False
        try:
            logged = self._log.read()
            self._read_files(reviews_dir, logged)
            self._compare_all({entry.key for entry in logged}, found_by)
        except LogError as error:
            self._switch_off(error)

    def decide(self, judgment: JudgmentSource, paragraph: ParagraphSource) -> NumberDecision:
        """May this paragraph's number be shown? Pass the source from `trace_hits`.

        Raises LogError when the source has changed and that could not be saved. The caller must
        then show the PDF page only.
        """
        no_number = paragraph.detected_number is None
        unchecked = NumberStatus.NOT_DETECTED if no_number else NumberStatus.NOT_CHECKED
        cnr, position = judgment.cnr, paragraph.position
        review = self.newest.get((cnr, position))
        if review is None:
            if no_number:
                reason = HiddenReason.NO_NUMBER_DETECTED
            elif self.numbers_off:
                reason = HiddenReason.LOG_UNAVAILABLE
            elif cnr in self._refused:
                reason = HiddenReason.REVIEW_FILE_REFUSED
            else:
                reason = HiddenReason.NOT_CHECKED
            return NumberDecision(unchecked, hidden_because=reason)

        source = _Source(
            cnr,
            judgment.dataset_path,
            position,
            judgment.pdf_sha256,
            paragraph.text,
            paragraph.detected_number,
        )
        compared = self._compare(review, source)
        try:
            # Read every time, because another program may have added a line
            logged = any(e.key == (cnr, position, review.review) for e in self._log.read())
            if compared.changed and not logged:
                self._invalidate(source, review, compared, "request")
        except LogError as error:
            self._switch_off(error)
            if compared.changed:
                raise
        if self.numbers_off:
            return NumberDecision(unchecked, hidden_because=HiddenReason.LOG_UNAVAILABLE)
        if compared.changed or logged:
            return NumberDecision(unchecked, hidden_because=HiddenReason.REVIEW_OUTDATED)

        if review.status == NumberStatus.FLAGGED:
            reason = HiddenReason.FLAGGED
        elif review.status == NumberStatus.WRONG:
            reason = HiddenReason.WRONG
        elif compared.pdf_problem:
            reason = compared.pdf_problem
        elif not self._is_unique(cnr, review.detected_number):
            reason = HiddenReason.NUMBER_NOT_UNIQUE
        else:
            return NumberDecision(review.status, number=review.detected_number)
        return NumberDecision(review.status, hidden_because=reason)

    def _read_files(self, folder: Path, logged: list[Invalidation]) -> None:
        # A judgment named only in the log is included, to notice a deleted file
        for cnr in sorted({p.stem for p in folder.glob("*.json")} | {e.cnr for e in logged}):
            try:
                file = read_review_file(folder / f"{cnr}.json")
                check_history(file, [entry for entry in logged if entry.cnr == cnr])
            except ReviewFileError as error:
                self._refused.add(cnr)
                self.problems.append(Problem("review file refused", str(error), cnr))
                continue
            for paragraph in file.paragraphs:
                # Only the newest review counts. There is no way back to an older one.
                self.newest[cnr, paragraph.position] = paragraph.reviews[-1]

    def _compare_all(self, logged: set[tuple[str, int, int]], found_by: FoundBy) -> None:
        with Session(self._engine) as session:
            for (cnr, position), review in self.newest.items():
                judgment = session.scalar(select(Judgment).where(Judgment.cnr == cnr))
                if judgment is None or judgment.pdf_sha256 is None:
                    # Not logged: nothing was compared. An empty database must not cancel reviews.
                    detail = "the judgment or its PDF checksum is not in the database"
                    self.problems.append(Problem("not compared", detail, cnr, position))
                    continue
                paragraph = session.scalar(
                    select(Paragraph).where(
                        Paragraph.judgment_id == judgment.id,
                        Paragraph.position == position,
                        Paragraph.section_type == SectionType.JUDGMENT,
                    )
                )
                source = _Source(
                    cnr,
                    judgment.dataset_path,
                    position,
                    judgment.pdf_sha256,
                    paragraph.text if paragraph else None,
                    paragraph.paragraph_number if paragraph else None,
                )
                compared = self._compare(review, source)
                is_logged = (cnr, position, review.review) in logged
                if compared.changed and not is_logged:
                    self._invalidate(source, review, compared, found_by)
                if compared.changed or is_logged:
                    now = ", ".join(compared.changed) or "nothing now, but it did before"
                    detail = (
                        f"review {review.review} ({review.status}) is no longer valid. "
                        f"Different: {now}. A new review is needed"
                    )
                    self.problems.append(Problem("review outdated", detail, cnr, position))
                if compared.pdf_problem:
                    name = self._pdf_path(source).name
                    kind = compared.pdf_problem.replace("_", " ")
                    self.problems.append(Problem(kind, name, cnr, position))

    def _compare(self, review: Review, source: _Source) -> _Comparison:
        found_text = None if source.text is None else text_checksum(source.text)
        on_disk, pdf_problem = self._pdf_checksum(self._pdf_path(source))
        # The database and the file on disk must both have the reviewed checksum
        found_pdf = next(
            (c for c in (source.pdf_sha256, on_disk) if c is not None and c != review.pdf_sha256),
            None,
        )
        changed: list[Difference] = []
        if source.text is None:
            changed.append("paragraph")
        else:
            if found_text != review.text_sha256:
                changed.append("text")
            if source.detected_number != review.detected_number:
                changed.append("detected_number")
            if source.text[:OPENING_LENGTH] != review.opening:
                changed.append("opening")
        if found_pdf is not None:
            changed.append("pdf")
        return _Comparison(tuple(changed), found_text, found_pdf, pdf_problem)

    def _invalidate(
        self, source: _Source, review: Review, compared: _Comparison, found_by: FoundBy
    ) -> None:
        self._log.add(
            Invalidation(
                cnr=source.cnr,
                position=source.position,
                review=review.review,
                review_sha256=review.sha256(),
                changed=compared.changed,
                found_text_sha256=compared.found_text_sha256,
                found_pdf_sha256=compared.found_pdf_sha256,
                found_by=found_by,
                found_at=datetime.now(UTC),
            )
        )
        logger.warning(
            "Review %d of %s position %d is no longer valid: %s",
            review.review,
            source.cnr,
            source.position,
            ", ".join(compared.changed),
        )

    def _switch_off(self, error: LogError) -> None:
        if not self.numbers_off:
            self.problems.append(Problem("log unavailable", f"{error}. No numbers are shown"))
        self.numbers_off = True
        logger.error("Paragraph numbers are switched off until the next start: %s", error)

    def _pdf_path(self, source: _Source) -> Path:
        return self._pdf_dir / f"{source.dataset_path}_EN.pdf"

    def _pdf_checksum(self, path: Path) -> tuple[str | None, HiddenReason | None]:
        """The checksum of the file on disk, or why there is none."""
        try:
            with path.open("rb") as file:
                before = os.fstat(file.fileno())
                known = self._pdf_checksums.get(path)
                if known and known[:2] == (before.st_size, before.st_mtime_ns):
                    return known[2], None
                checksum = hashlib.sha256(file.read()).hexdigest()
                after = os.fstat(file.fileno())
        except FileNotFoundError:
            return None, HiddenReason.PDF_MISSING
        except OSError:
            return None, HiddenReason.PDF_UNREADABLE
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            return None, HiddenReason.PDF_UNREADABLE  # Being written at this moment
        self._pdf_checksums[path] = (after.st_size, after.st_mtime_ns, checksum)
        return checksum, None

    def _is_unique(self, cnr: str, number: str) -> bool:
        """Separate opinions can use the same number. Those wait for the opinion parts (step 3)."""
        with Session(self._engine) as session:
            count = session.scalar(
                select(func.count())
                .select_from(Paragraph)
                .join(Judgment, Judgment.id == Paragraph.judgment_id)
                .where(
                    Judgment.cnr == cnr,
                    Paragraph.paragraph_number == number,
                    Paragraph.section_type == SectionType.JUDGMENT,
                )
            )
        return count == 1

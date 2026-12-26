"""Gets approved judgments from the Indian Supreme Court Judgments dataset.

Only files named in the approved list are ever downloaded.
"""

import csv
import hashlib
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path

import pyarrow.parquet as parquet
from pyarrow import ArrowException
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

BASE_URL = "https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com"
LICENSE = "CC-BY-4.0"
MAX_METADATA_BYTES = 20_000_000
METADATA_COLUMNS = [
    "cnr", "path", "title", "decision_date", "nc_display", "citation", "disposal_nature", "judge"
]  # fmt: skip

# Takes a URL and a size limit, and returns the content.
Fetch = Callable[[str, int], bytes]


class SourceError(Exception):
    """A file or its metadata is missing, changed or not what was approved."""


class ApprovedJudgment(BaseModel):
    """One row of the approved list. The sizes and checksums identify the exact file."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    cnr: str = Field(pattern=r"^[A-Z0-9]{16}$")
    dataset_path: str = Field(pattern=r"^[A-Za-z0-9_]+$")  # Also used as a file name
    decision_date: date
    size_bytes: int = Field(gt=0, le=50_000_000)
    expected_md5: str = Field(pattern=r"^[0-9a-f]{32}$")
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_url: str

    @model_validator(mode="after")
    def check_url(self) -> "ApprovedJudgment":
        expected = (
            f"{BASE_URL}/data/pdf/year={self.decision_date.year}/english/{self.dataset_path}_EN.pdf"
        )
        if self.source_url != expected:
            raise ValueError(f"source_url must be {expected}")
        return self


class CaseMetadata(BaseModel):
    """Case details, copied from the dataset. A blank value stays empty; it is never guessed."""

    model_config = ConfigDict(frozen=True)

    cnr: str
    dataset_path: str
    title: str
    decision_date: date
    neutral_citation: str | None
    scr_citation: str
    outcome: str | None
    judges_listed: str | None


def load_approved_list(path: Path) -> list[ApprovedJudgment]:
    try:
        with path.open(encoding="utf-8", newline="") as file:
            items = [ApprovedJudgment.model_validate(row) for row in csv.DictReader(file)]
    except (OSError, ValidationError) as error:
        raise SourceError(f"Cannot use the approved list {path.name}: {error}") from error
    if not items:
        raise SourceError(f"The approved list {path.name} is empty")
    if len({item.cnr for item in items}) != len(items):
        raise SourceError(f"The approved list {path.name} repeats a CNR")
    return items


def load_metadata(
    items: list[ApprovedJudgment], folder: Path, fetch: Fetch
) -> dict[str, CaseMetadata]:
    """Returns the details of the approved judgments by CNR, one yearly file at a time."""
    wanted = {item.cnr: item for item in items}
    found: dict[str, CaseMetadata] = {}
    for year in sorted({item.decision_date.year for item in items}):
        path = folder / f"{year}.parquet"
        if not path.exists():
            url = f"{BASE_URL}/metadata/parquet/year={year}/metadata.parquet"
            _write_safely(path, fetch(url, MAX_METADATA_BYTES))
        try:
            rows = parquet.read_table(
                path, columns=METADATA_COLUMNS, filters=[("cnr", "in", list(wanted))]
            ).to_pylist()
        except (ArrowException, OSError) as error:
            raise SourceError(f"Cannot read the metadata file {path}: {error}") from error
        for row in rows:
            item = wanted[row["cnr"]]
            details = _to_metadata(row)
            # The same case can be listed under a second year with another path.
            if details.dataset_path == item.dataset_path:
                if details.decision_date != item.decision_date:
                    raise SourceError(f"{item.cnr}: decision date differs from the approved list")
                found[item.cnr] = details
    missing = sorted(set(wanted) - set(found))
    if missing:
        raise SourceError(f"No metadata found for: {', '.join(missing)}")
    return found


def _to_metadata(row: dict) -> CaseMetadata:
    def clean(name: str) -> str | None:
        return " ".join((row[name] or "").split()) or None

    try:
        return CaseMetadata(
            cnr=row["cnr"],
            dataset_path=row["path"],
            title=clean("title"),
            decision_date=datetime.strptime(row["decision_date"], "%d-%m-%Y").date(),
            neutral_citation=clean("nc_display"),
            scr_citation=clean("citation"),
            outcome=clean("disposal_nature"),
            judges_listed=clean("judge"),
        )
    except (TypeError, ValueError) as error:
        raise SourceError(f"{row['cnr']}: unusable metadata: {error}") from error


def ensure_pdf(item: ApprovedJudgment, folder: Path, fetch: Fetch) -> tuple[Path, bool]:
    """Returns the PDF's path, and whether it had to be downloaded.

    A file already in the folder is reused only if it is exactly the approved one.
    """
    path = folder / f"{item.dataset_path}_EN.pdf"
    if path.exists():
        # Never overwritten: the file may be something the user put there.
        _check_file(item, path.read_bytes(), f"The file already in {folder.name}/")
        return path, False
    content = fetch(item.source_url, item.size_bytes)
    _check_file(item, content, "The downloaded file")
    _write_safely(path, content)
    return path, True


def _check_file(item: ApprovedJudgment, content: bytes, name: str) -> None:
    if len(content) != item.size_bytes or hashlib.sha256(content).hexdigest() != item.sha256:
        raise SourceError(f"{name} is not the approved PDF (size or SHA-256 differs)")


def _write_safely(path: Path, content: bytes) -> None:
    """Writes to a temporary name first, so a stopped download never looks complete."""
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".part")
    partial.write_bytes(content)
    partial.replace(path)


def download(url: str, max_bytes: int, attempts: int = 3) -> bytes:
    if not url.startswith(f"{BASE_URL}/"):
        raise SourceError("Only the approved dataset may be downloaded")
    for attempt in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(url, timeout=60) as response:
                content = response.read(max_bytes + 1)
            if len(content) > max_bytes:
                raise SourceError(f"The file is larger than expected: {url}")
            return content
        except urllib.error.HTTPError as error:
            if error.code < 500 or attempt == attempts:
                raise SourceError(f"Download failed with status {error.code}: {url}") from error
        except OSError as error:  # No connection, or a timeout
            if attempt == attempts:
                raise SourceError(f"Download failed: {url}: {error}") from error
        time.sleep(attempt)
    raise AssertionError("unreachable")

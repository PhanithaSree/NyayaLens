"""Command: python -m app.citation check"""

import argparse
import sys
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

from sqlalchemy.exc import OperationalError

from app.citation.numbers import ReviewedNumbers
from app.citation.reviews import REVIEWS_DIR
from app.core.config import get_settings
from app.db.session import create_db_engine, schema_problem
from app.embedding.__main__ import read_only


def main(arguments: Sequence[str] | None = None, reviews_dir: Path = REVIEWS_DIR) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.citation",
        description="Compare the paragraph reviews with the database and the PDFs.",
    )
    parser.add_argument(
        "command",
        choices=["check"],
        help="adds a line to the invalidation log for every review whose source has changed",
    )
    parser.parse_args(arguments)

    settings = get_settings()
    engine = create_db_engine(read_only(settings.database_url))
    try:
        if problem := schema_problem(engine):
            print(problem, file=sys.stderr)
            return 2
        numbers = ReviewedNumbers(
            engine, reviews_dir, settings.data_dir / "raw" / "pdfs", found_by="check"
        )
    except OperationalError as error:
        print(f"Cannot read the database: {error.orig}", file=sys.stderr)
        return 2
    finally:
        engine.dispose()

    statuses = Counter(str(review.status) for review in numbers.newest.values())
    print(f"Paragraphs with a review: {len(numbers.newest)}")
    for status, count in sorted(statuses.items()):
        print(f"  {status}: {count}")
    print(f"Problems: {len(numbers.problems)}")
    for problem in numbers.problems:
        print(f"  {problem}")
    return 1 if numbers.problems else 0


if __name__ == "__main__":
    sys.exit(main())

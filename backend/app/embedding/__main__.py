"""Command: python -m app.embedding CHUNK_SET [--check | --rebuild]"""

import argparse
import json
import sys
import time
from dataclasses import asdict
from datetime import UTC, datetime
from urllib.parse import quote

from sqlalchemy import URL, make_url

from app.chunking.tokens import TokenizerError
from app.core.config import get_settings
from app.db.session import create_db_engine, schema_problem
from app.embedding.embedder import load_embedder
from app.embedding.models import SPECS, ModelFileError
from app.embedding.pipeline import check, run
from app.embedding.store import EmbeddingFileStore

OUTCOMES = ("embedded", "skipped", "failed")


def read_only(database_url: str) -> URL:
    """The same SQLite file, opened so that SQLite itself refuses every change."""
    url = make_url(database_url)
    if url.get_backend_name() != "sqlite" or not url.database:
        return url
    # Built from parts: as one string, a "#" in the path would drop the read-only setting
    path = quote(url.database.replace("\\", "/"), safe="/:")
    return url.set(database=f"file:{path}", query={"mode": "ro", "uri": "true"})


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.embedding",
        description="Create the vectors of one chunk set. Safe to stop and run again.",
    )
    # One model per run: when the program ends, all of the model's memory is free again.
    parser.add_argument("chunk_set", choices=SPECS, help="the chunk set, which decides the model")
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--check", action="store_true", help="compare files and chunks, then stop")
    choice.add_argument("--rebuild", action="store_true", help="create every vector again")
    options = parser.parse_args()

    settings = get_settings()
    spec = SPECS[options.chunk_set]
    store = EmbeddingFileStore(settings.data_dir / "embeddings", spec)
    engine = create_db_engine(read_only(settings.database_url))
    if problem := schema_problem(engine):
        print(problem, file=sys.stderr)
        return 2

    results = []
    seconds = 0.0
    if not options.check:
        try:
            embedder = load_embedder(spec, settings.data_dir / "models")
        except (TokenizerError, ModelFileError) as error:
            print(f"Stopped: {error}", file=sys.stderr)
            return 2
        started = time.perf_counter()
        for result in run(engine, embedder, store, rebuild=options.rebuild):
            results.append(result)
            detail = result.detail or (f"{result.vectors} vectors" if result.vectors else "")
            print(f"{result.outcome:8} {result.dataset_path:22} {detail}".rstrip(), flush=True)
        seconds = time.perf_counter() - started

    coverage = check(engine, store)
    print(
        f"\n{spec.chunk_set}: {coverage.current_vectors} of {coverage.chunks} chunks have a "
        f"current vector, in {coverage.judgments} judgments"
    )
    for name in ("missing", "outdated", "extra"):
        if cnrs := getattr(coverage, name):
            print(f"  {name}: {', '.join(cnrs)}")
    if options.check:
        return 0 if coverage.complete else 1

    if coverage.complete:
        store.write_manifest(coverage.judgments, coverage.current_vectors)
    outcomes = {name: sum(r.outcome == name for r in results) for name in OUTCOMES}
    print("This run:", ", ".join(f"{count} {name}" for name, count in outcomes.items()))
    print(f"Time: {seconds:.0f} seconds")
    now = datetime.now(UTC)
    report = settings.data_dir / "reports" / f"embedding-{spec.chunk_set}-{now:%Y%m%dT%H%M%SZ}.json"
    report.parent.mkdir(parents=True, exist_ok=True)
    content = {
        "model": spec.identity(),
        "this_run": outcomes,
        "seconds": round(seconds, 1),
        "coverage": asdict(coverage),
        "judgments": [asdict(result) for result in results],
    }
    report.write_text(json.dumps(content, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Report:", report)
    return 0 if coverage.complete else 1


if __name__ == "__main__":
    sys.exit(main())

"""Packs the data that the public demo needs into one file. It never uploads anything.

    backend/.venv/Scripts/python.exe deploy/make_data_bundle.py

The file goes to data/deploy/. Its checksum goes to deploy/data-bundle.json, which the Docker
build checks. The same input always gives the same checksum.
"""

import gzip
import hashlib
import io
import json
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
NAME = "nyayalens-demo-data-v1.tar.gz"
CHUNK_SET = "bge-small-512-v1"
ABOUT = """\
NyayaLens demo data: 50 Indian Supreme Court judgments.

Source: Indian Supreme Court Judgments, AWS Open Data
https://registry.opendata.aws/indian-supreme-court-judgments/
Licence: CC-BY-4.0, https://creativecommons.org/licenses/by/4.0/

Changes: the text was extracted from the PDFs, cleaned and split into paragraphs and chunks, and
turned into vectors with BAAI/bge-small-en-v1.5. It can contain errors. The PDFs are unchanged.
Not an official copy, and not legal advice.
"""


def files() -> dict[str, bytes]:
    vectors = sorted((DATA / "embeddings" / CHUNK_SET).glob("*.npz"))
    pdfs = sorted((DATA / "raw" / "pdfs").glob("*.pdf"))
    if len(vectors) != 50 or len(pdfs) != 50:
        raise SystemExit(f"Expected 50 of each, found {len(vectors)} vectors, {len(pdfs)} PDFs")
    # The app also uses the newest one
    report = max((DATA / "reports" / "numbering").glob("numbering-mvp50-*.json"))
    chosen = [DATA / "nyayalens.db", report, *vectors, *pdfs]
    return {
        "ABOUT.txt": ABOUT.encode(),
        **{path.relative_to(DATA).as_posix(): path.read_bytes() for path in chosen},
    }


def main() -> None:
    content = files()
    packed = io.BytesIO()
    # Fixed dates and no owner, so that nothing about this computer is stored
    with (
        gzip.GzipFile(filename="", mode="wb", fileobj=packed, mtime=0) as zipped,
        tarfile.open(fileobj=zipped, mode="w", format=tarfile.USTAR_FORMAT) as archive,
    ):
        for name, data in sorted(content.items()):
            entry = tarfile.TarInfo(name)
            entry.size, entry.mode = len(data), 0o644
            archive.addfile(entry, io.BytesIO(data))
    result = packed.getvalue()
    target = DATA / "deploy" / NAME
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(result)
    about = {
        "file": NAME,
        "url": f"https://github.com/PhanithaSree/NyayaLens/releases/download/demo-data-v1/{NAME}",
        "sha256": hashlib.sha256(result).hexdigest(),
        "bytes": len(result),
        "files": len(content),
    }
    text = json.dumps(about, indent=2) + "\n"
    (ROOT / "deploy" / "data-bundle.json").write_text(text, encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main()

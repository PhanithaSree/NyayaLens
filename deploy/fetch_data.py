"""Used only while the Docker image is built: gets the data file and the model, and checks both.

    python fetch_data.py data-bundle.json <data folder> [other address of the data file]
"""

import hashlib
import io
import json
import sys
import tarfile
import urllib.request
from pathlib import Path


def main() -> None:
    about = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    folder = Path(sys.argv[2])
    url = sys.argv[3] if len(sys.argv) > 3 and sys.argv[3] else about["url"]
    with urllib.request.urlopen(url, timeout=120) as reply:
        packed = reply.read(about["bytes"] + 1)
    if hashlib.sha256(packed).hexdigest() != about["sha256"]:
        raise SystemExit("The data file is not the expected one. Build stopped.")
    folder.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(packed), mode="r:gz") as archive:
        archive.extractall(folder, filter="data")

    # The app's own download: a fixed version, checked by size and SHA-256
    from app.embedding.embedder import load_embedder
    from app.embedding.models import SPECS
    from app.retrieval.__main__ import CHUNK_SET

    load_embedder(SPECS[CHUNK_SET], folder / "models")
    print("data and model are complete")


if __name__ == "__main__":
    main()

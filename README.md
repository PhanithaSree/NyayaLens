# NyayaLens

An evidence-grounded research assistant for Indian Supreme Court judgments.

> **Status: early development.** Ask a legal question on the page, and get quotes from 50 sample Supreme Court judgments. Code checks that every quote is really in the judgment. An AI writes the summaries, and nobody has verified them. It runs on your own computer only.

NyayaLens is a research tool, not a substitute for qualified legal advice.

## Run it locally

You need Python 3.11 and Node 22.12 or newer.

**Backend** (PowerShell, from `backend/`):

```powershell
py -3.11 -m venv .venv
.venv\Scripts\python -m pip install --require-hashes --only-binary :all: -r requirements.lock
.venv\Scripts\python -m pip uninstall -y setuptools
.venv\Scripts\python -m alembic upgrade head
.venv\Scripts\python -m uvicorn app.main:app --reload
```

**Frontend** (second terminal, from `frontend/`):

```powershell
npm install
npm run dev
```

`requirements.lock` lists the exact version and hash of every package, and `pip` refuses a file that does not match. It is made for 64-bit Windows and Python 3.11; on another system, use `pip install -e ".[dev]"` instead, which pins only the direct packages. The `pip uninstall` command removes an old `setuptools` that Python 3.11 can add to new environments; it has known security problems and nothing here needs it.

The `alembic` command creates the SQLite database, `data/nyayalens.db`. Run it again after pulling changes.

Open <http://localhost:5173>. API documentation is at <http://127.0.0.1:8000/docs>.

Settings are optional, except for answers: they need a key of the free plan of [Groq](https://console.groq.com). Copy `backend/.env.example` to `backend/.env` and add the line `NYAYALENS_GROQ_API_KEY=your-key`. Your question and the matching passages are sent to Groq. Answers also need the judgments, chunks and `bge-small-512-v1` embeddings from the steps below.

## Load the sample judgments

From `backend/`, after the `alembic` command:

```powershell
.venv\Scripts\python -m app.ingestion
```

It downloads only the 50 judgments listed in `docs/ingestion-sample.csv` (about 20 MB, plus 6.5 MB of metadata), checks each file, and stores the text with its paragraph and page numbers. Files already in `data/raw/` are not downloaded again. If it stops midway, run it again to continue. Add `--reparse` to process every judgment again.

Each run writes a report to `data/reports/`. The `data/` folder is not in Git.

## Create the chunks

From `backend/`, after loading the judgments:

```powershell
.venv\Scripts\python -m app.chunking
```

This splits each judgment into pieces that fit the embedding models. The first run downloads two tokenizer files (1.2 MB), but no model. If it stops midway, run it again to continue.

| Option | Effect |
|---|---|
| `--rebuild` | Replaces the stored chunks |
| `--delete` | Removes all chunks. Needed before `app.ingestion --reparse` |

## Create the embeddings

From `backend/`, after creating the chunks, one model at a time:

```powershell
.venv\Scripts\python -m app.embedding minilm-256-v1
.venv\Scripts\python -m app.embedding bge-small-512-v1
```

This runs on your computer, without an account or API key. The first run downloads the model (90 MB and 133 MB). The vectors are saved in `data/embeddings/`; the database is only read. If it stops midway, run it again to continue.

| Option | Effect |
|---|---|
| `--check` | Compares the vectors with the chunks and changes nothing |
| `--rebuild` | Creates every vector again |

## Checks

| From | Command |
|---|---|
| `backend/` | `.venv\Scripts\python -m pytest` |
| `backend/` | `.venv\Scripts\python -m ruff check .` |
| `backend/` | `.venv\Scripts\python -m alembic check` (models match the migrations) |
| `backend/` | `.venv-audit\Scripts\python -m pip_audit --strict --require-hashes --disable-pip -r requirements.lock` (known security problems) |
| `frontend/` | `npm run lint` |
| `frontend/` | `npm test` |
| `frontend/` | `npm run build` |

The last backend check needs its own environment, so that the audit tool never mixes with the app:

```powershell
py -3.11 -m venv .venv-audit
.venv-audit\Scripts\python -m pip install --require-hashes --only-binary :all: -r requirements-audit.lock
```

## Data source

Judgments come from the [Indian Supreme Court Judgments](https://registry.opendata.aws/indian-supreme-court-judgments/) dataset, licensed CC-BY-4.0, which is built from the court's eSCR portal. We extract and clean the text, so it can differ from the PDF. Check the official source before relying on it.

## Documentation

- [Product scope](docs/architecture/product-scope.md)
- [System design](docs/architecture/system-design.md)
- [Decisions](docs/DECISIONS.md)
- [Roadmap](docs/ROADMAP.md)

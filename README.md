# NyayaLens

An evidence-grounded research assistant for Indian Supreme Court judgments.

> **Status: early development.** The project skeleton and an empty database exist. There is no search, no LLM and no legal content yet.

NyayaLens is a research tool, not a substitute for qualified legal advice.

## Run it locally

You need Python 3.11 and Node 22.12 or newer.

**Backend** (PowerShell, from `backend/`):

```powershell
py -3.11 -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m alembic upgrade head
.venv\Scripts\python -m uvicorn app.main:app --reload
```

**Frontend** (second terminal, from `frontend/`):

```powershell
npm install
npm run dev
```

The `alembic` command creates the SQLite database, `data/nyayalens.db`. Run it again after pulling changes.

Open <http://localhost:5173>. API documentation is at <http://127.0.0.1:8000/docs>.

Settings are optional. To change them, copy `backend/.env.example` to `backend/.env`.

## Checks

| From | Command |
|---|---|
| `backend/` | `.venv\Scripts\python -m pytest` |
| `backend/` | `.venv\Scripts\python -m ruff check .` |
| `backend/` | `.venv\Scripts\python -m alembic check` (models match the migrations) |
| `frontend/` | `npm test` |
| `frontend/` | `npm run build` (includes type checks) |

## Documentation

- [Product scope](docs/architecture/product-scope.md)
- [System design](docs/architecture/system-design.md)
- [Decisions](docs/DECISIONS.md)
- [Roadmap](docs/ROADMAP.md)

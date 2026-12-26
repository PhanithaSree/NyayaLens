# Progress

- **Current phase:** 1 – Working MVP
- **Current task:** none in progress; waiting for approval
- **Next proposed task:** 1.5 – local embeddings, ChromaDB and semantic retrieval; needs approval, and the two decisions below first
- **Blockers:** none for the MVP. Phase 3 Acts need a permitted source (`architecture/data-ingestion.md` section 6)
- **Test status:** backend 156 of 156 pass; frontend 2 of 2 pass

## Completed

| Date | Task | Output |
|---|---|---|
| 2026-12-26 | Phase 0 Task 1: project setup and Nyaya inspection | `CLAUDE.md`, `docs/{master-prompt,PROGRESS,DECISIONS,ROADMAP,reference-analysis}.md` |
| 2026-12-26 | Phase 0 Task 0.2: Ratio inspection (static reading; no code run) | `docs/reference-analysis.md` section 2 |
| 2026-12-26 | Phase 0 Task 0.3: Law-Aware AI (deep), Niyam SahaAI, NomoSys, Indian Legal RAG (targeted); static reading plus our own measurements, no repository code run | `docs/reference-analysis.md` sections 3–7 |
| 2026-12-26 | Phase 0 Task 0.4: Supreme Court dataset, legislation sources, free LLM limits, hardware | `docs/data-source-analysis.md` |
| 2026-12-26 | Phase 0 Task 0.5: product scope, architecture, proposed decisions, revised legislation plan (approved with changes to A1 and A4) | `docs/architecture/*.md`, `DECISIONS.md`, `ROADMAP.md` |
| 2026-12-26 | Phase 1 Task 1.1: Git repository, FastAPI and React skeletons, configuration, request-ID logging (middleware written by the user, reviewed by Claude) | `backend/`, `frontend/`, `README.md` |
| 2026-12-26 | Phase 1 Task 1.2: SQLite schema with five tables, SQLAlchemy models, first Alembic migration, database tests (written by Claude at the user's request) | `backend/app/db/`, `backend/migrations/`, `backend/tests/test_db.py` |
| 2026-12-26 | Phase 1 Task 1.3: ingestion command; 50 approved judgments parsed, 0 failed, 8 with warnings | `backend/app/ingestion/`, `backend/tests/test_ingestion.py`, `task-1.3-plan.md` section 6 |
| 2026-12-26 | Phase 1 Task 1.4: chunking command; 50 judgments chunked for two models, no text lost, none over the limit (written by Claude at the user's request) | `backend/app/chunking/`, `backend/tests/test_chunking.py`, `task-1.4-plan.md` section 10 |

## Awaiting the user

- Compare a few stored judgments with their PDFs yourself.
- Review Task 1.4 and approve a local commit.
- Task 1.2 is committed; its detailed review was postponed by you.
- Before Task 1.5: approve the extended validation (50–100 judgments) and the topic mix for about 500.
- Any time: request permission for Acts from the Legislative Department.
- Before Task 1.8: check the free limits in your own Groq account, turn on Zero Data Retention, and do not add a payment card.

## Pending

See `ROADMAP.md`.

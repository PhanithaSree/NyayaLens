# Progress

- **Current phase:** 1 – Working MVP
- **Current task:** none; Task 1.5a completed and approved (`task-1.5a-plan.md`)
- **Next proposed task:** 1.5b – two ChromaDB collections, semantic retrieval, PostgreSQL review; needs separate approval
- **Known limitation:** paragraph numbers are unreliable in parts of `2019_14_781_817`, `2023_15_821_840`, `2019_12_768_795` and `2022_4_556_588`. A citation-safety strategy is required before these sources appear in user-facing answers (`DECISIONS.md`, I6)
- **Blockers:** none for Task 1.5b. Phase 3 Acts need a permitted source (`architecture/data-ingestion.md` section 6)
- **Test status:** backend 240 of 240 pass; frontend 2 of 2 pass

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
| 2026-12-26 | Extended ingestion validation on 80 unseen judgments: 74 parsed, 6 refused; **not accepted** (M1, M2, M3 missed); separate database, no code changed | `extended-validation-plan.md` section 10, `validation-sample.csv` |
| 2026-12-26 | Ingestion fixes, steps 1–7: all criteria passed on the same 80 files; the 50 unchanged. Tested in separate databases | `ingestion-fix-plan.md` section 7, `backend/app/ingestion/`, migration 0002 |
| 2026-12-26 | Main database: backup, migration 0002, text check; stored data unchanged | `data/nyayalens.db`, `data/backups/` (not in Git) |
| 2026-12-26 | Ingestion recheck on 22 new judgments: no M rule broken (M3's unreadable-content warning untested); Q4 (86.4%) and Q6 (2 of 5) miss; some paragraph numbers missed. Rules frozen by the user | `ingestion-recheck-plan.md` section 7 |
| 2026-12-26 | Phase 1 Task 1.5a: vectors for both chunk sets (3,996 and 2,743) with ONNX Runtime, saved as files; E1–E11 pass; database unchanged | `backend/app/embedding/`, `backend/tests/test_embedding.py`, `task-1.5a-plan.md` |

## Awaiting the user

- Compare a few stored judgments with their PDFs yourself.
- Approve Task 1.5b separately.
- Agree a citation-safety strategy before sources are shown to users.
- Check the 10 randomly drawn validation judgments listed in `ingestion-fix-plan.md` section 7.
- Task 1.2 is committed; its detailed review was postponed by you.
- Any time: request permission for Acts from the Legislative Department.
- Before Task 1.8: check the free limits in your own Groq account, turn on Zero Data Retention, and do not add a payment card.

## Pending

See `ROADMAP.md`.

# Progress

- **Current phase:** 1 – Working MVP
- **Current task:** 1.5b – semantic retrieval with NumPy exact search. Steps 1–3 of 4 are done: the search works for both models, but is not connected to the API (`DECISIONS.md`, R1–R7 and N1–N7)
- **Next step:** the user reviews and approves the commit of step 3. Then the rest of step 4 (trace results to paragraphs and judgments; measure time and memory), with its own approval
- **Gate before Task 1.6:** the citation-safety design. Its seven questions are open (`DECISIONS.md`)
- **Known limitation:** paragraph numbers are unreliable in parts of four judgments. In `2019_14_781_817` and `2023_15_821_840` a citation names the parent paragraph; in `2019_12_768_795` and `2022_4_556_588` it names the wrong paragraph. Only the last one has a stored warning, and the other 46 are not proven free of the problem (`ingestion-recheck-plan.md` section 7, `DECISIONS.md` I6)
- **Environment:** `backend/.venv` was rebuilt on 2026-12-27 from `backend/requirements.lock` (44 packages, exact versions and hashes); the ChromaDB packages are gone. `pip-audit` found no known vulnerabilities. It runs from its own environment, `backend/.venv-audit`
- **Blockers:** none for Task 1.5b. Phase 3 Acts need a permitted source (`architecture/data-ingestion.md` section 6)
- **Search limitations:** a high score does not prove relevance or legal support, and search returns something even when no judgment has the answer. No metadata filters, paragraph tracing or citation verification yet
- **Test status:** backend 288 of 288 pass; frontend 2 of 2 pass (backend run on 2026-12-27 after 1.5b step 3; frontend last run before Task 1.5b)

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
| 2026-12-27 | Phase 1 Task 1.5b Step 1: ChromaDB rejected for open security advisories; Qdrant local mode chosen, NumPy exact search as baseline (decided by the user) | `DECISIONS.md` Q1–Q10, `ROADMAP.md` |
| 2026-12-27 | Phase 1 Task 1.5b Step 2: backend environment rebuilt without ChromaDB; tests, ruff and Alembic check pass; E1–E10 passed for both models in a trial environment with the same 44 packages; data and code unchanged | `backend/requirements.lock`, `backend/requirements-audit.lock`, `.gitignore`, `README.md` |
| 2026-12-27 | Architecture review: NumPy search for the MVP; Qdrant, LangGraph and PostgreSQL deferred; LangChain selective; citation-safety gate added (decided by the user). Documents only | `DECISIONS.md` R1–R7 and the architecture documents |
| 2026-12-27 | Phase 1 Task 1.5b Step 3: `VectorStore` renamed to `EmbeddingFileStore`; question embedding (`QuestionVector`); exact search (`NumpyVectorSearcher`, `ChunkHit`) for MiniLM and bge-small separately; 48 new tests (written by Claude at the user's request, reviewed by the user). Vector files and database unchanged | `backend/app/embedding/`, `backend/app/retrieval/search.py`, `backend/tests/{test_embedding,test_search}.py`, `DECISIONS.md` N1–N7 |

### First search measurements (2026-12-27)

**Initial measurements, not a benchmark:** few runs on this laptop, while the test suite was also running. Memory was not measured. Proper measurements belong to 1.5b step 4.

| | MiniLM | bge-small |
|---|---|---|
| Chunks searched | 3,996 | 2,743 |
| Load and check all vectors (1 run) | 0.42 s | 0.35 s |
| Embed one question (median of 10 runs) | 4 ms | 10 ms |
| Search, without embedding the question (4 questions) | 0.66–0.82 ms | 0.48–0.77 ms |

For the same 4 questions, the top 10 equalled the full cosine formula for both models. This shows that the calculation is right, not that the results are relevant; Task 1.7 measures relevance.

## Awaiting the user

- Compare a few stored judgments with their PDFs yourself.
- Approve the commit of Task 1.5b step 3.
- Approve the rest of Task 1.5b step 4 separately.
- Decide the seven open citation-safety questions before Task 1.6 (`DECISIONS.md`).
- Check the 10 randomly drawn validation judgments listed in `ingestion-fix-plan.md` section 7.
- Task 1.2 is committed; its detailed review was postponed by you.
- Any time: request permission for Acts from the Legislative Department.
- Before Task 1.8: check the free limits in your own Groq account, turn on Zero Data Retention, and do not add a payment card.

## Pending

See `ROADMAP.md`.

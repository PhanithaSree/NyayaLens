# Progress

- **Current phase:** 1 – Working MVP
- **Current task:** step C, the API endpoint and the page, is built, and the user tried it in the browser and accepted it as a safe point. The new design with the logo is built and approved by the user (`DECISIONS.md`, W21). Tested in a real browser with saved AI replies, without calls to Groq. **Steps B and C are closed** (no more improvements or design changes). Its six live questions were run once: both unanswerable ones were refused correctly, and P. Nallammal shows both judges' views. **The question on Rajendra N. Shah failed:** the court's answer was removed because of a second, altered quote. Raw results: `data/reports/live-answers-20261227T141448Z.json` (not in Git). Small changes after that run were tested only with a fake model
- **Last finished:** Task 1.5b: exact search and source tracing work for both models as internal backend code, not connected to the API (`DECISIONS.md`, R1–R7, N1–N7 and T1–T6)
- **Answer evaluation (step D, 2026-12-27), run once, not an accuracy score:** 15 of 16 answerable questions got an answer, 26 of 43 shown quotes came from an expected paragraph (11 questions), 4 of 4 unanswerable ones were refused. 66 claims written, 24 removed by code, 2 by the AI check. Raw results: `data/reports/answer-evaluation-*.json` (not in Git)
- **Page with one answer and numbered sources (`DECISIONS.md`, W22):** built and approved by the user (2026-12-27). **The UI is closed**
- **Answer fixes (`DECISIONS.md`, W23–W31), built on 2026-12-27, tested with made-up AI replies only:** named cases, sentence IDs, "opposite" check, no party arguments, "one judge", direct answer first, no repair call, removed points only in the panel. Tried with the real model in the final run
- **Court's conclusions for a named case (W32), built on 2026-12-27:** the last change before the test run. Tested with made-up AI replies only
- **One source at a time beside the answer (W33), built on 2026-12-27:** checked in a real browser at three screen sizes, with made-up AI replies
- **Final evaluation plan (user, 2026-12-28), replaces the 10 new and 5 problem questions.** Part 1 is done without Groq: retrieval scores, key points (43, approved by the user on 2026-12-28) and the run command. See `evaluation/README.md`. **Part 2, run once on 2026-12-28** (commit `ef36606`): 15 of 16 answered (question 1 was not), 4 of 4 refused, 68 points written, 2 removed by code, 63 shown, 102,140 tokens. Nothing was changed to improve the results. Questions 4 and 14 have a known problem each (`evaluation/README.md`). **Scored (2026-12-29):** faithfulness 33 of 49 points, relevance 0.88, correctness 0.78, completeness 29 of 43. The user scored 5 answers, Claude as a second AI 10. The app's AI check agreed on 38 of 49 points and was more lenient on 7. **Version 1 is released as `v1.0.0`; the next step is v1.1 and needs approval**
- **Review sheet, finished by the user on 2026-12-28** (first version, before the answer fixes): 13 of 16 quotes got the same answer from the user and the AI check; in the other 3 (1, 4 and 5) the AI was more lenient. The user had seen a second assistant's opinion on exactly these 3. Without them, 13 of 13 match. 15 claims is a small sample; the user is not a lawyer and did not open the PDFs. Details: `answer-review-sheet.md`
- **README:** written, with the final results (2026-12-29). Its setup steps were tested in a clean copy, without a real answer. Code: MIT licence
- **New commit IDs (2026-12-28 and 2026-12-29):** the history was rewritten twice before publishing: first to replace the author's email address, then to remove two internal files and tidy the commit messages. All other files, the dates, the order and the author of each commit are the same. The saved reports in `data/reports/` keep the old IDs: `7861435` is now `5b20456` (first search scores), `e1db3ce` is now `f0c2632` (first answers) and `a696125` is now `ef36606` (final run)
- **Known limitations of step B** (no more fixes planned):
  - The AI support check is too lenient. In Claude's opinion (not verified) it called 3 of 8 claims fully supported that were only partly supported
  - The model altered or shortened many quotes, so good claims were lost. Fixed by W25: no changed quote in the final run
  - Signs of an earlier decision are incomplete and sometimes wrong: indented quotations have no quotation marks in the stored text
  - The note on P. Nallammal was compared with the judgment by a second AI assistant only; no human has checked it. What happened after May 2025 was not checked
  - The model's speaker, and a claim's meaning, cannot be verified by code. An instruction hidden in a judgment could still influence a claim that has a real quote
- **Known limitation:** paragraph numbers are unreliable in parts of four judgments. In `2019_14_781_817` and `2023_15_821_840` a citation names the parent paragraph; in `2019_12_768_795` and `2022_4_556_588` it names the wrong paragraph. Only the last one has a stored warning, and the other 46 are not proven free of the problem (`ingestion-recheck-plan.md` section 7, `DECISIONS.md` I6). Source tracing finds the right text and page, but passes the wrong number on
- **Known limitation:** the stored text is not always letter-perfect. The PDF says "cut off has"; we stored "cut offhas". A search for common cases found 7 in 4 paragraphs of 2 judgments (`2023_15_513_524`, `2025_5_1854_1890`); there may be more. The ingestion rules are frozen (I5), so nothing was changed. It matters if exact quotes are ever shown
- **Environment:** `backend/.venv` was rebuilt on 2026-12-27 from `backend/requirements.lock` (44 packages, exact versions and hashes); the ChromaDB packages are gone. `pip-audit` found no known vulnerabilities. It runs from its own environment, `backend/.venv-audit`. Step B added `langgraph`, `httpx` and 23 dependencies: now 69 packages, still no known vulnerabilities
- **Blockers:** Phase 3 Acts need a permitted source (`architecture/data-ingestion.md` section 6)
- **Search limitations:** a high score does not prove relevance or legal support, and search returns something even when no judgment has the answer. Tracing shows where a text comes from, not that it supports a statement. Whether the results are relevant has not been measured (Tasks 1.6 and 1.7). No metadata filters or citation verification yet, and no citation may be shown to users
- **Public demo, online since 2026-12-29:** https://nyayalens-kqwy.onrender.com (`deployment.md`, `DECISIONS.md` PD1–PD8): two free Render services. Tried on this computer in Linux with 512 MB and made-up AI replies: highest app memory 366 MB, the same top 5 as on Windows for all 20 questions, 5 saved answers open while the server sleeps. **Start and answer times at 0.1 CPU were not reliably measured there:** this computer was too busy. On Render, two new live questions took the server 3.7 and 2.9 seconds (2026-12-29); the wake-up time was not measured yet
- **Test status:** backend 842 of 842 and frontend 49 of 49 pass (2026-12-29), lint finds nothing

## Completed

| Date | Task | Output |
|---|---|---|
| 2026-12-26 | Phase 0 Task 1: project setup and Nyaya inspection | `docs/{PROGRESS,DECISIONS,ROADMAP,reference-analysis}.md` |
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
| 2026-12-27 | Phase 1 Task 1.5b Step 4: source tracing (`trace_hits`) and a text checksum in `ChunkHit`; 35 new tests. All 6,739 chunks (3,996 MiniLM, 2,743 bge-small) gave the same result as separately written SQL; all 50 PDFs match their stored checksums. Time and memory measured in two series. Data unchanged | `backend/app/retrieval/{sources,search}.py`, `backend/tests/{test_sources,test_search}.py`, `backend/evaluation/measure_search.py`, `DECISIONS.md` T1–T6 |
| 2026-12-27 | Citation-safety design approved by the user (seven decisions, five corrections, two clarifications) and recorded. Documents only, no code or data changed | `DECISIONS.md` CS1–CS18, `ROADMAP.md`, `architecture/{rag-architecture,evaluation,product-scope,data-ingestion,system-design,agent-workflows}.md` |
| 2026-12-27 | Citation safety, step 2: review list, statuses, invalidation log, loader and `check` command; 149 new tests. The 17 tests of the log, with separate programs, also pass on Ubuntu (WSL). 25 safeguards removed one at a time in a copy: each time a test failed. The five known doubts are recorded as `flagged` and match SQLite and the PDFs. Database, PDFs and vectors unchanged. Commit `36a18cb` | `backend/app/citation/`, `backend/tests/{test_reviews,test_durable_log,log_worker}.py`, `.gitignore`, `DECISIONS.md` CS19–CS24 |
| 2026-12-27 | Automatic number checks, Phase A: Validator with nine rules, report only; 77 new tests. All 21 known paragraphs with missed numbers are withheld; 15 of 19 known false numbers of the earlier parser and 2 of 10 extra candidates are withheld, **the other 12 pass**. Two runs gave identical reports. 24 rules and safeguards removed one at a time in a copy: each time a test failed. 554 files (data, parser, schema, reviews, existing tests) unchanged | `backend/app/numbering/`, `backend/tests/test_numbering.py`, `numbering-expected.json`, `DECISIONS.md` V1–V6 |

### Search quality, first run on the frozen questions (2026-12-27, commit `5b20456`)

16 answerable questions: a small set, where one question changes Hit@5 by 6 points. Small differences prove nothing. Highest possible Recall@5: 0.977. Raw results: `data/reports/evaluation-20261227T132450Z.json` (not in Git).

| Method | Recall@5 | Hit@5 | MRR (first 5) | Median time |
|---|---|---|---|---|
| Semantic | 0.376 | 0.750 | 0.531 | 15 ms |
| BM25 | 0.348 | 0.688 | 0.526 | 3 ms |
| Hybrid (RRF) | 0.358 | 0.750 | 0.549 | 18 ms |
| Hybrid + reranker | 0.412 | 0.688 | 0.495 | 1,201 ms |

- **Decision (user):** hybrid stays the default, without the reranker. The reranker's code and results are kept for the README. Nothing is tuned on these 16 questions.
- Hybrid did no better than semantic search overall. The reranker finds more of the correct paragraphs, but misses one more question and is much slower.
- No method finds the answer to questions 13 and 14 in its first 5.
- For question 14, the first semantic result is paragraph 70, which was removed from the correct paragraphs before the run. The questions were not changed afterwards.

### Search measurements of step 4 (2026-12-27)

**Initial measurements, not a reliable benchmark.** The computer was not quiet: other programs used 13–92% of the processor before the runs, and most times were unstable. Each series used 5 new processes per model, one at a time, alternating between the models. The second series was added because of the busy first one, and both are kept. Values are *first series / second series*, in milliseconds.

| | Values per series | Median | p95 | Slowest | Medians of single processes, both series |
|---|---|---|---|---|---|
| **MiniLM:** search, top 10 | 5,000 | 0.70 / 0.82 | 1.2 / 1.6 | 3.0 / 4.7 | 0.48–1.12 |
| Embed a question | 500 | 4.2 / 4.7 | 6.5 / 10.1 | 22.8 / 16.7 | 3.3–7.9 |
| Trace 10 hits | 100 | 11.4 / 20.2 | 23.7 / 36.8 | 28.1 / 76.4 | 7.7–28.9 |
| Load the searcher | 5 | 115 / 235 | – | 432 / 968 | 95–968 |
| Load the model | 5 | 419 / 501 | – | 669 / 1,126 | 392–1,126 |
| **bge-small:** search, top 10 | 5,000 | 0.60 / 0.75 | 1.0 / 1.5 | 25.2 / 24.5 | 0.46–0.91 |
| Embed a question | 500 | 11.6 / 17.3 | 17.1 / 48.5 | 28.1 / 223.9 | 7.9–32.8 |
| Trace 10 hits | 100 | 11.9 / 24.5 | 21.3 / 74.6 | 24.1 / 193.7 | 9.7–45.9 |
| Load the searcher | 5 | 123 / 260 | – | 305 / 1,609 | 83–1,609 |
| Load the model | 5 | 578 / 897 | – | 818 / 2,525 | 439–2,525 |

A result is *unstable* when one process's median is more than twice another's. First series: loading the searcher and tracing, for both models. Second series: everything except bge-small's search.

| RAM in MB (median; the two series differ by less than 1 MB) | MiniLM | bge-small |
|---|---|---|
| After imports | 61 | 61 |
| Searcher loaded | 74 | 72 |
| Model loaded | 194 | 236 |
| After embedding, searching and tracing | 196 | 238 |
| **Peak** | **237** | **277** |
| Peak reserved memory, which can partly be on disk | 440 | 480 |

- **Conditions:** Intel i5-1135G7, 8 GB RAM, Windows 11, plugged in, "Balanced" plan; Python 3.11.1, NumPy 2.4.6, ONNX Runtime 1.32.0. Free RAM was 543–1,305 MB before a run and at least 356 MB during one.
- **Limits:** the files were probably still in Windows' memory, so loading is not a cold start. FastAPI, the LLM call and several users are not included. The memory of the whole app is still unknown.
- **Raw values:** `data/reports/search-performance-20261227T073914Z.json` and `…T074025Z.json` (not in Git). Repeat with `python -m evaluation.measure_search` from `backend/`.
- **These numbers say nothing about the quality of the results.** Task 1.7 compares the models.

### First search measurements of step 3 (2026-12-27; history, replaced by the step 4 measurements above)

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
- Optional: compare a few known cases in `numbering-expected.json` with the PDFs. Claude checked them, not you.
- Decide two open questions (end of `DECISIONS.md`): no statements despite enough evidence, before step 6; the judgment identifier in API links, in Task 1.10.
- Compare the five sample traces from step 4 with their PDFs.
- Later, in citation-safety step 4: compare 5 paragraph records and 15 opinion parts with their PDFs (`architecture/data-ingestion.md`, section 8).
- Check the 10 randomly drawn validation judgments listed in `ingestion-fix-plan.md` section 7.
- Task 1.2 is committed; its detailed review was postponed by you.
- Any time: request permission for Acts from the Legislative Department.
- Before Task 1.8: check the free limits in your own Groq account, turn on Zero Data Retention, and do not add a payment card.

## Pending

See `ROADMAP.md`.

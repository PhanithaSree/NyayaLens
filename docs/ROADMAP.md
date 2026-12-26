# Roadmap

**Status: Phase 0 and Phase 1 grouping approved by the user on 2026-12-26.** Task 0.5 changes approved the same day. Numbers in brackets are the items in master prompt section 16.

## Phase 0 – Research and architecture (5 tasks)

| Task | Scope | Output |
|---|---|---|
| 0.1 ✅ | Project setup; inspect Nyaya [1] | setup docs, `reference-analysis.md` |
| 0.2 ✅ | Inspect Ratio [2] | `reference-analysis.md` |
| 0.3 ✅ | Inspect Law-Aware AI; targeted look at the secondary repos [3, 4] | `reference-analysis.md` |
| 0.4 ✅ | Supreme Court dataset, legislation sources, free-tier LLM limits, this machine's hardware [6, 7] | `data-source-analysis.md` |
| 0.5 ✅ | Commercial product features, MVP requirements, architecture, technology choices [5, 8, 9, 10] | `architecture/*.md`, `DECISIONS.md` |

## Phase 1 – Working MVP (12 tasks)

| Task | Scope | You write first |
|---|---|---|
| 1.1 ✅ | Git repo, FastAPI and React skeletons, config, request-ID logging; Python 3.11 environment [1, 2] | Request-ID middleware |
| 1.2 ✅ | SQLite through SQLAlchemy and Alembic; database schema: judgments, paragraphs, chunks, ingestion status [3] | |
| 1.3 ✅ | Sample ingestion: PDF extraction and metadata; cleaning, headnote separation, paragraphs, quality checks, resuming; `pypdfium2` quality test; 50 approved judgments only (`task-1.3-plan.md`) [4, 5, 6] | |
| 1.4 ✅ | Legal-aware chunking that keeps paragraph numbers [7] | Chunking |
| 1.5a ✅ | Local embeddings with ONNX Runtime for both chunk sets, saved as checked vector files (`task-1.5a-plan.md`) [8] | |
| 1.5b | Two ChromaDB collections filled from those files; semantic retrieval; measure memory and speed, then reassess PostgreSQL [9, 10] | |
| 1.6 | Evaluation set (30–50 questions) and retrieval metrics [17] | Review expected sources |
| 1.7 | Baseline run; MiniLM vs bge-small comparison [17] | |
| 1.8 | Free-tier LLM client, response cache, token budget, LangChain RAG chain [11, 12] | |
| 1.9 | LangGraph: intent → retrieve → answer → citation check → fallback [13] | Routing, citation check |
| 1.10 | Chat API, input validation, rate limiting, prompt-injection tests [15, 18] | |
| 1.11 | React chat with citations, supporting paragraphs and coverage notice [14] | |
| 1.12 | End-to-end tests, answer evaluation, README, screenshots, demo, free-hosting check [16] | |

**Before Task 1.5, each with its own approval:**
1. ✅ Extended validation of ingestion on 80 unseen judgments. Result: not accepted (`extended-validation-plan.md` section 10).
2. ✅ Ingestion fixes, then a recheck on 22 new judgments. Rules frozen with known limitations (`ingestion-recheck-plan.md` section 7).

**Before any user-facing answer shows a source:** an approved citation-safety strategy for unreliable paragraph numbers (`DECISIONS.md`, I6).

The 50 judgments are the MVP corpus. Expanding it is considered only after the MVP is evaluated (A4).

**Milestone:** ask a question, get a grounded answer, open the cited paragraph.

## Phase 2 – Advanced RAG
BM25, hybrid retrieval with RRF (you write RRF first), metadata filters, query rewriting, multi-query, MMR, compression, cross-encoder, follow-up questions. Each is measured against the 1.7 baseline and kept only if it helps.

## Phase 3 – Legal intelligence
**Revised legislation plan**

1. **During the MVP:** official links only; no Act text is stored. The user requests written permission or API Setu access.
2. **Phase 3, first task:** confirm a permitted source and record its terms. No automated download from India Code without written permission.
3. **If a source is cleared:** ingest selected Acts, then provision mapping (IPC/BNS, CrPC/BNSS, Evidence Act/BSA).
4. **If not:** keep links only, and leave mapping out unless each row has a source we may use.

Work that does not need Acts can go first: case comparison, deeper citation verification, precedent treatment where data exists, reports. Built as nodes in the existing graph.

## Phase 4 – Agents and MCP
Remaining agents, human approval, external MCP integrations.

## Phase 5 – Updates and production readiness
Private uploads with OCR, incremental ingestion, scheduled sync, monitoring and alerts, stronger security, observability, Docker, deployment docs.

Phases 2–5 will be split into tasks when each one starts.

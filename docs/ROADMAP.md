# Roadmap

**Status: Phase 0 and Phase 1 grouping approved by the user on 2026-12-26.** Task 0.5 changes approved the same day. Numbers in brackets are the items in master prompt section 16.

## Version 1: the current plan (user, 2026-12-27; wins over everything below)

Existing 50 judgments only. The user approves after each of A, B, C and D, not after small steps.

| Step | Work |
|---|---|
| A | Hybrid search: semantic + BM25 + RRF, then a small local reranker if memory allows. About 20 evaluation questions with expected paragraphs, reviewed by the user |
| B | Grounded answers from the free Groq API; citation check in code; small LangGraph flow: route → retrieve → answer → verify → fallback. Rule-based routing, at most 2 LLM calls per question |
| C | One FastAPI endpoint and one React page: question, answer, evidence paragraphs, verification badges, "not legal advice" notice |
| D | Recall@5, Hit@5 and MRR for semantic, hybrid, and hybrid + reranker; citation validity. Real numbers only. Then the README |

**Step A, embedding model:** bge-small only. It was chosen because it accepts longer text (512 tokens), so more of a paragraph stays together. This is a choice, not a measured result.

**Step B, separate opinions (user, 2026-12-27; built, waiting for review):** a paragraph from a separate or dissenting opinion is labelled as such and never presented as the court's decision. In P. Nallammal, where there is no majority, every paragraph of both opinions is labelled "The judges were divided on part of this case", the joint order is not, and neither opinion is presented as the court's decision. How we know: `DECISIONS.md`, W8.

**Step B, earlier decisions (user, 2026-12-27; built, waiting for review):** if a paragraph relies on an earlier case, the answer says "relying on" that case, not that this court said it first. Known examples: question 1, paragraph 13 (Rina Devi) and question 8, paragraph 12 (Rajesh Jain).

**Checkpoint C, also planned (user, 2026-12-27; built; the user tried it and it works):**

- **"How this answer was found" panel**, collapsed by default: the route, the top semantic and BM25 results, the order after RRF and after reranking, the paragraphs sent to the LLM, the verification result of each citation, and the time taken. Real data only.
- **"Test the verifier" button**, labelled as a demo: it changes one citation of the current answer to a paragraph that does not exist and runs the same verification code, to show that it is caught. The changed answer is never saved as a real answer.
- **Order inside an answer:** the quote first and larger, then the claim as "AI summary". The code check and the AI check are shown separately.

## After version 1 (user, 2026-12-29)

Each version needs its own approval.

| Version | Work |
|---|---|
| v1.1 | Better paragraph search: search again inside the best-matching judgment. Also the problems found in the final run: question 1 (no answer), question 4 (a struck-down rule shown without saying so) and question 14 (a lawyer's argument labelled as the court's reasoning). Needs new questions for a fair test |
| v1.2 | Traces of each question, and a small dashboard |
| v2 | An MCP server with `search_judgments` and `verify_quote`. This replaces the earlier decision not to build one |
| v3 | Comparison of cases, with a report |

## Not planned now

Older ideas. None of them is approved.

- Show the PDF beside the answer, with the quote marked.
- Add Acts and map old to new provisions, only from a source that permits it (Phase 3 below).
- Add more judgments. First: Validator rules version 2, a measurement on new judgments, and opinion parts (next section).
- Other Phase 2 methods: filters, query rewriting, multi-query, MMR, compression, follow-up questions.
- More agents, human approval and external MCP servers (Phase 4).
- Private uploads with OCR, scheduled updates, and accounts (Phase 5). A small public demo is prepared: `deployment.md`.
- PostgreSQL with pgvector, and Qdrant (Later backlog). The PostgreSQL review was done for the public demo (`DECISIONS.md`, PD3).

**The sections below are the older plan, kept as history.** Where they differ, the parts above win.

## Before adding new judgments

Not planned now. All work on the parser and the number Validator has stopped.

- **Rules version 2:** also doubt a stored number that is printed again, like the court's own, inside another paragraph.
- **The 12 known false numbers that still pass** (all from the earlier parser, none in the 50 judgments): 7–10 in `2024_1_281_305`, 2 in `2019_10_381_530`, 1–7 in `2024_1_743_908`. Version 2 would catch an estimated 11.
- **Phase B:** measure the Validator on new judgments, with the answers locked first.
- **Phase C:** opinion parts, so that repeated numbers can be shown.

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
| 1.5b ✅ | Semantic retrieval with NumPy exact cosine search over the vector files; steps below (`DECISIONS.md`, R1–R7, N1–N7 and T1–T6) [9, 10] | None: Claude wrote the search function at the user's request (N7) |
| **Gate** | **Citation safety.** Design approved ✅ (`DECISIONS.md`, CS1–CS18); steps 1–4 below must be finished before 1.6, because its questions are labelled with expected paragraphs | Review of 5 records and 15 parts (step 4) |
| 1.6 | Evaluation set (30–50 questions) and retrieval metrics [17] | Compare every selected paragraph with its PDF |
| 1.7 | Baseline run; MiniLM vs bge-small comparison [17] | |
| 1.8 | Free-tier LLM client, response cache, token budget, structured output. The LangChain packages are chosen and approved here (R5) [11, 12] | |
| 1.9 | Answer workflow in plain Python: intent → retrieve → answer → citation check → fallback. Includes citation-safety steps 5 and 6. LangGraph is deferred (R4) [13] | Routing, citation check |
| 1.10 | Chat API, input validation, rate limiting, prompt-injection tests; includes citation-safety step 7 (API) [15, 18] | |
| 1.11 | React chat with citations, supporting paragraphs and coverage notice; includes citation-safety step 7 (UI) [14] | |
| 1.12 | End-to-end tests, answer evaluation, README, screenshots, demo, free-hosting check. No public link before the PostgreSQL review (R3) [16] | |

**Steps of Task 1.5b, each with its own approval:**
1. ✅ Record the decision and its alternatives.
2. ✅ Clean the Python environment: ChromaDB packages removed, `pip-audit`, tests and E1–E11 pass (commit `7701544`).
3. ✅ File class renamed to `EmbeddingFileStore`; question embedding (`QuestionVector`, with bge-small's question prefix), `NumpyVectorSearcher` and `ChunkHit` built, with tests. Claude wrote the search function and explained it; the user reviewed it. `VectorSearcher` is added only when a second implementation needs it.
4. ✅ Verified:
   - 3,996 and 2,743 vectors; every chunk key and text hash matches SQLite.
   - Every chunk traces to its paragraphs, pages, judgment and PDF, with the same result as separately written SQL.
   - Search time and memory measured in two series. The memory values are consistent; the times are initial measurements from a busy computer (`PROGRESS.md`).

**Not part of Task 1.5b:** result quality (1.6 and 1.7), citation checks (1.9), the API (1.10) and the UI (1.11). Search and tracing are internal code until then.

The Qdrant steps planned earlier are deferred (R2).

**Before Task 1.5, each with its own approval:**
1. ✅ Extended validation of ingestion on 80 unseen judgments. Result: not accepted (`extended-validation-plan.md` section 10).
2. ✅ Ingestion fixes, then a recheck on 22 new judgments. Rules frozen with known limitations (`ingestion-recheck-plan.md` section 7).

**Steps of citation safety, each with its own approval** (called S1–S7 in the discussion; decisions CS1–CS18):

| Step | When | Work |
|---|---|---|
| 1 ✅ | Before 1.6 | Record the decisions and the design. Documents only |
| 2 ✅ | Before 1.6 | Review list, statuses and transition rules, loader with checksum checks, invalidation log, `check` command, tests (CS19–CS24) |
| 3 | Before 1.6 | **Automatic number checks** (`DECISIONS.md`, V1–V6). Phase A, report only: built, waits for review. Not approved to start: B (measure on new judgments), C (opinion parts), D (store results and connect them), E (optional parser improvements). The law-report page check also stays in this step |
| 4 | Before 1.6 | **Your PDF review:** 5 paragraph records and 15 parts (`architecture/data-ingestion.md`, section 8). Will shrink to samples and exceptions if Phase D is approved. Starts with a small command that fills in the checksums for you |
| 5 | Task 1.9 | Page finder and citation builder. Law-report page only where step 3 validated it |
| 6 | Task 1.9 | Citation check on the LLM's output. **You write the first version.** Measured on at least 60 labelled statements |
| 7 | Tasks 1.10 and 1.11 | API and UI: the `answer_withheld` status, the notice about removed statements, and the wording of CS7 |

Task 1.6 has its own approval after step 4. No user-facing answer shows a citation before all of this is built and tested (I6 and R6). This covers the chat API (1.10) and the chat page (1.11).

The 50 judgments are the MVP corpus. Expanding it is considered only after the MVP is evaluated (A4).

**Milestone:** ask a question, get a grounded answer, open the cited paragraph.

## Phase 2 – Advanced RAG
BM25, hybrid retrieval with RRF (you write RRF first), metadata filters, query rewriting, multi-query, MMR, compression, cross-encoder, follow-up questions. Each is measured against the 1.7 baseline and kept only if it helps. LangChain parts to evaluate here: retriever interface, `EnsembleRetriever` (hybrid search with RRF, compared with yours), MMR, `MultiQueryRetriever` and `CrossEncoderReranker` (R5).

## Phase 3 – Legal intelligence
**Revised legislation plan**

1. **During the MVP:** official links only; no Act text is stored. The user requests written permission or API Setu access.
2. **Phase 3, first task:** confirm a permitted source and record its terms. No automated download from India Code without written permission.
3. **If a source is cleared:** ingest selected Acts, then provision mapping (IPC/BNS, CrPC/BNSS, Evidence Act/BSA).
4. **If not:** keep links only, and leave mapping out unless each row has a source we may use.

Work that does not need Acts can go first: case comparison, deeper citation verification, precedent treatment where data exists, reports. LangGraph is reconsidered here, when comparison and verification bring real branching (R4).

## Phase 4 – Agents and MCP
Remaining agents, human approval, external MCP integrations.

## Phase 5 – Updates and production readiness
Private uploads with OCR, incremental ingestion, scheduled sync, monitoring and alerts, stronger security, observability, Docker, deployment docs.

## Later backlog
- ✅ **PostgreSQL review:** done for the public demo on 2026-12-29, SQLite stays (`DECISIONS.md`, PD3). To be repeated for more servers, more data or uploads. The original entry: moved from Task 1.5b by the user, 2026-12-27; must be done **before any public deployment**, even if that happens in Task 1.12: compare SQLite with PostgreSQL, and NumPy search with pgvector, using measured memory and speed. No migration has been tested yet.
- **Qdrant:** reconsider only if measured requirements justify it (R2).

Phases 2–5 will be split into tasks when each one starts.

# System design

Status: **approved** by the user on 2026-12-26, with changes to the database (A1) and judgment selection (A4). Labels are explained in `product-scope.md`. Updated on 2026-12-27 with the citation-safety design (`../DECISIONS.md`, CS1–CS24). Only its review list is built.

## 1. Overview

```mermaid
flowchart LR
  subgraph Browser
    UI[React + Vite]
  end
  subgraph API["FastAPI process"]
    R[Routes, validation, limits] --> G[Answer workflow: plain Python]
    G --> RET[Retriever + query embedder]
    G --> CHK[Citation check and builder: code, planned]
    G --> LLMC[LLM client + cache + daily budget]
  end
  subgraph Offline["Ingestion command, run separately"]
    ING[Download, parse, chunk, embed]
  end
  UI -->|HTTP| R
  RET --> VEC[(.npz files: vectors)]
  RET --> DB[(SQLite file: text and metadata)]
  CHK --> DB
  CHK --> REV[(Review list in Git)]
  ING --> DB
  ING --> VEC
  S3[(Public judgments dataset)] --> ING
  LLMC -->|question + public judgment text| GROQ[Groq free plan]
```

**Two rules shape the design**

1. **The relational database holds the truth.** It is SQLite in Phase 1. The `.npz` files hold vectors, chunk positions and checksums, never legal text, and can be rebuilt at any time.
2. **The LLM writes sentences, not facts about sources.** Case names, citations, pages and links shown to the user come from the database. A paragraph number is shown only after a human checked it against the PDF (CS3, CS12).

## 2. Fitting an 8 GB computer

| Measured [Fact] | Value |
|---|---|
| RAM free with VS Code and Claude open | 0.8–1.2 GB |
| MiniLM: peak RAM while embedding all chunks | 259 MB |
| bge-small: peak RAM while embedding all chunks | 313 MB |
| Embedding one question, either model (Task 1.5a; newer values below) | Under 20 ms |

The embedding figures are from Task 1.5a, with ONNX Runtime and at most 2,048 tokens per batch. Reserved memory, which can include swap, was 484 and 576 MB (`../task-1.5a-plan.md`). A short early test had shown 267 and 639 MB.

| Running the app | Memory [Estimate] |
|---|---|
| FastAPI, NumPy search, one embedding model | 0.6–0.9 GB |
| SQLite | Inside the API process; no separate server |
| Vite development server | 0.2–0.3 GB |
| One browser tab | 0.3–0.5 GB |
| **Total** | **1.1–1.7 GB** |

This is more than is currently free, so some programs must be closed. The design therefore requires:

- **No Docker for daily development.** Docker Desktop runs a Linux virtual machine and would compete for the same RAM. Docker files come in Phase 5.
- **Indexing never runs beside the API.** It is a separate command that exits and frees its memory.
- **One embedding model loaded at a time**, in small batches.
- **No local LLM** in the plan.
- One API worker process.

The embedder uses ONNX Runtime, not PyTorch (decision V2).

**Search without the API, measured in Task 1.5b:** peak RAM was 237 MB (MiniLM) and 277 MB (bge-small), including the model, the vectors and Python. The vectors and their keys add only 11–13 MB. Embedding a question took a median of 4–5 ms (MiniLM) and 12–17 ms (bge-small), with single values up to 224 ms on a busy computer. These times are initial measurements, not a reliable benchmark (`../PROGRESS.md`). The memory of the API with search is still unmeasured; it can be measured when the API exists (Task 1.10).

## 3. Technology choices

**Status on 2026-12-27** (decisions R1–R7 in `../DECISIONS.md`)

| Status | Technologies |
|---|---|
| **Implemented and tested** | SQLite with SQLAlchemy and Alembic; PDF ingestion; chunking; ONNX Runtime embeddings in `.npz` files; NumPy exact search (`NumpyVectorSearcher`) and source tracing (`trace_hits`), both internal and not yet connected to the API; paragraph review list with invalidation log (`app/citation/`), also internal; number Validator (`app/numbering/`), report only; basic FastAPI app (health check, request IDs); React skeleton |
| **Approved, not implemented** | Groq connection; selected LangChain parts; answer workflow in plain Python; the rest of citation safety (opinion parts, screening, citation builder and check); research API and chat page |
| **Built for version 1** (`DECISIONS.md`, W4–W15) | BM25, RRF, a reranker (not in the default); LangGraph flow, citation check and Groq client in `app/answer/` (`POST /api/answers` and `POST /api/verifier-demo`, this computer only) |
| **Deferred** | Qdrant; PostgreSQL and pgvector; MMR and query rewriting |
| **Rejected** | ChromaDB; Sentence Transformers with PyTorch for embedding; LangSmith as a service; a local LLM in the MVP |

| Area | Choice | Why | Trade-off | Alternatives considered |
|---|---|---|---|---|
| Language | Python 3.11 | Current LangChain, LangGraph and FastAPI need 3.11+ [Fact]; already installed | Installed copy is 3.11.1, an early release, and should be updated | 3.10: support ended. 3.14: compatibility unchecked |
| API | FastAPI + Pydantic | Typed validation, automatic API docs | None significant here | Flask: more manual validation |
| Database | **SQLite for Phase 1** | One file, no server, least memory | One writer at a time; looser type checks; fewer features | **PostgreSQL**: stronger constraints and concurrency, and still an option. Deferred to the review before public deployment (R3) |
| Database access | SQLAlchemy + Alembic | Schema changes are recorded; keeps a move to PostgreSQL possible | Some learning effort | Raw SQL: less code at first, harder to evolve |
| Vectors | NumPy exact cosine search over the `.npz` files (built in Task 1.5b; not yet connected to the API) | Exact; median under 1 ms per search in our tests, p95 1.0–1.6 ms; no new package | Filters and loading are our own code | **Qdrant**: deferred; its local mode does the same exact search. ChromaDB: rejected for open security advisories. pgvector: reviewed with PostgreSQL. sqlite-vec: still early. FAISS: no metadata handling. Details: `../DECISIONS.md` |
| Embeddings | MiniLM or bge-small with ONNX Runtime, chosen by Task 1.7 | Local and free | bge-small is about 2.6 times slower to index [Fact, Task 1.5a] | Sentence Transformers: more RAM and about 48 packages. Paid APIs: ruled out |
| LLM | Groq `gpt-oss-120b` | Strict output schema, no input retention by default, tool calling [Fact] | Small daily limit; needs internet | Gemini: may use inputs for training. OpenRouter: 50 requests/day. Ollama: too heavy |
| Orchestration | Plain Python functions | The MVP steps are almost a straight line | May be wrapped as graph nodes later | **LangGraph**: deferred until a workflow has meaningful branching (R4). Planned for routing, shared state, branching, comparison and verification. Search, database reads and citation checks stay ordinary Python |
| RAG building blocks | LangChain, selectively: model integration and structured output first, retrieval parts evaluated in Phase 2 (R5) | Learning goal; easy provider change | Frequent version changes; `langchain-core` also installs `langsmith` and `meteorjson`. Packages are chosen in Task 1.8 | Ingestion, paragraph mapping, traceability and citation checks stay custom |
| PDF text | `pypdfium2`, which also gives text positions | Permissive licenses [Fact] | Passed the extraction test in Task 1.3 (`../task-1.3-plan.md`) | **PyMuPDF**: good, but AGPL [Fact], which would restrict how we license NyayaLens |
| Frontend | React, Vite, JavaScript, Material UI, Axios | Your stack | API mismatches are not caught before running, so tests matter more; MUI adds size | TypeScript: used at first, then replaced at your request. Plain CSS: lighter, slower to build |
| Background work | A command-line ingestion tool | Nothing extra to run | No live progress until Phase 5 | Celery and Redis: not justified for one user |
| Logs | Standard Python logging as JSON | Free and private | No dashboard | LangSmith: sends data to a third party |

### Keeping PostgreSQL possible

Rules for all database code, starting in Task 1.2:

- Use SQLAlchemy models and queries only. No SQLite-only SQL outside one small, marked module.
- The database address is one setting, `NYAYALENS_DATABASE_URL`.
- Turn on foreign-key checks for every SQLite connection, because SQLite leaves them off by default.
- Define lengths, uniqueness and allowed values as constraints. SQLite accepts wrong types more easily than PostgreSQL.
- Every schema change goes through Alembic, in a form that works on both databases.

This makes a move *possible*, not free: data must still be copied and all tests run again on PostgreSQL.

**Reassessment before public deployment (R3).** No migration to PostgreSQL has been tested. First measure the app with SQLite: memory, query time, and indexing time. Move only if SQLite causes a measured problem and there is enough free memory. The two databases never run at the same time during initial development.

## 4. Backend structure

Folders are created only when a task needs them.

```text
backend/app/
  api/         routes and request/response schemas
  core/        settings, logging, errors
  db/          models and sessions
  ingestion/   download, parse
  chunking/    split paragraphs to fit each model
  embedding/   models, embedder, vector files
  retrieval/   vector search, tracing results to their source
  citation/    review list and whether a number may be shown; planned: opinion parts,
               screening, citation builder and check
    reviews/   one JSON file per reviewed judgment and the invalidation log, kept in Git
  numbering/   automatic checks of paragraph numbers; only answer/ reads its report
  answer/      evidence, Groq client, citation check and the LangGraph flow
  llm/         client, cache, budget, prompts
backend/migrations/   Alembic database migrations
backend/evaluation/   search time and memory; later: questions, metrics, runner
backend/tests/
frontend/src/
  api/         the only place that calls the backend; checks the response
  features/    ask (question, waiting) and answer (cards, notes, demo, panel)
  components/  shared parts
  utils/       pure functions, such as short case names
  styles/      tokens.css (all colours and timings) and global rules
```

This is simpler than the structure in the master prompt. `agents/`, `mcp/` and `integrations/` are added when they have contents.

## 5. API (MVP)

| Endpoint | Purpose |
|---|---|
| `POST /api/research` | Ask a question; returns status, statements, citations and evidence |
| `GET /api/judgments/{id}` | Judgment details |
| `GET /api/judgments/{id}/paragraphs?around=…` | The cited paragraph with its neighbours |
| `GET /api/coverage` | Real counts and date range of indexed judgments |
| `GET /api/health` | Whether the database, vectors and settings are ready. Built so far: status and version only |

`status` is one of `answered`, `insufficient_evidence`, `answer_withheld`, `nothing_found`, `search_failed`, `llm_unavailable` or `limit_reached`. If the LLM is unavailable, the retrieved paragraphs are still returned.

- **`answer_withheld` (planned, CS15):** an answer was generated, but no statement passed the citation checks. The response has the located sources and no answer text. It is not `insufficient_evidence`, which means the LLM said the evidence is not enough.
- **`answered`** also returns how many statements were removed.
- Every returned source follows the same rules: PDF page always, paragraph number only when a human checked it, "Source located" and "Claim support has not been checked". Exact response fields are designed in Task 1.10.

## 6. Frontend (MVP)

| Screen | Contents |
|---|---|
| **Research** | Question box, coverage notice, statements with citation buttons, notice about removed statements, evidence panel, clear failure messages |
| **Judgment view** | Case details, highlighted paragraph with neighbours, source link |

- The dashboard, library, comparison, reports and updates pages arrive with their features. No placeholder pages and no invented statistics.
- Judgment and model text is shown as plain text, never inserted as HTML.

## 7. LLM access and zero spending

1. Model names come from settings and must be on an **allowlist of free models** in the code. The app refuses to start otherwise.
2. OpenRouter IDs, if ever used, must end in `:free`.
3. **There is no automatic switch between providers.** Changing provider is a manual setting.
4. A **daily budget counter** in the database stops calls before the free limit is reached.
5. On a rate-limit error, the app shows a message and the retrieved sources. It does not retry in a loop.
6. **Your part:** never add a payment card to these accounts. This is the strongest protection, because code cannot control provider billing.

**Cache:** an exact match on question, evidence, model, prompt version and settings. We do not reuse answers for merely similar questions, because "Section 302" and "Section 304" look similar but are different law. Failures are not cached.

## 8. Security

| Risk | MVP protection |
|---|---|
| Instructions hidden in a judgment | Evidence is marked as data; the model has no tools; output must match a schema; citations are checked in code. Tested in Task 1.10 |
| Script injection in the page | Text only, no raw HTML |
| Database injection | Parameterised queries. User or model text is never run as a query |
| Abuse and cost | Question length limit, request rate limit, daily LLM budget |
| Secrets | `.env` only, excluded from Git; keys never logged |
| Confidential facts typed into a question | The UI warns that questions are sent to Groq. Turn on its Zero Data Retention setting, because inputs may otherwise be kept for up to 30 days to investigate faults or abuse [Fact] |
| Exposure to the network | Server listens on this computer only; only our frontend may call it |
| Error leaks | Users see a message and request ID; details go to the log |
| Untrusted PDFs | Known source, size limit, page limit, and a time limit for parsing |

Prompt-injection protection lowers the risk but cannot remove it. A misleading answer can still pass the citation check.

**Before any public deployment:** login or strict limits, HTTPS, and a new review. Free hosting is checked in Task 1.12.

## 9. Observability

Each request gets an ID, returned to the user and used in every log line. One database row per question records:

- workflow path and final status
- retrieved chunk IDs and scores
- time spent on search, LLM and checking
- tokens used, model, prompt version, cache hit
- statements passed and removed, with a reason code for each removal

Questions are stored only in the local database, not in log files. Phase 5 will consider a free, self-hosted dashboard if memory allows.

## 10. Main risks

| Risk | Likelihood | Response |
|---|---|---|
| Groq changes limits or withdraws the model | High; it withdrew several in 2026 [Fact] | Model is a setting; Gemini tested as a manual alternative |
| Too little RAM | High | Section 2 rules; SQLite; ONNX |
| Paragraph numbers missed | Medium: 18% of recent sample PDFs [Fact] | Cite the page and say so |
| Paragraph number stored but wrong or less precise | Known in 4 of the 50 judgments; the others are not proven free of it | Show the PDF page only, until a human has checked the number (CS3) |
| An argument is presented as the court's finding | Medium | UI warning now; passage labels in Phase 3 |
| Acts cannot be obtained | Medium | See `data-ingestion.md`, section 6 |

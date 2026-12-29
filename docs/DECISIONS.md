# Decisions

## Accepted (set by the master prompt)

| ID | Decision | Reason | Trade-off |
|---|---|---|---|
| D1 | Zero API spending; free tiers and local models only | Hard budget limit | Rate limits, smaller models |
| D2 | Local embeddings; compare `all-MiniLM-L6-v2` (256-token input) with `bge-small-en-v1.5` (512) on our evaluation set | Free, private, evidence-based choice | CPU embedding time |
| D3 | (*Replaced for the MVP by R4: same steps, in plain Python.*) Small LangGraph graph in the MVP: intent → retrieve → answer → citation check → fallback | Phase 3 features become nodes, avoiding a rewrite | More setup than a plain chain |
| D4 | Citation check in code against the database | An LLM cannot vouch for its own citations | Needs reliable paragraph identity from ingestion |
| D5 | Evaluation set (30–50 questions, reviewed by the user) before retrieval tuning | Prevents tuning to a flattering metric | Manual labelling effort |
| D6 | Judgments first; Acts in Phase 3 | Keeps the MVP small | No authoritative statute answers until then |

## Accepted in Task 0.5 (approved by the user on 2026-12-26)

The user changed A1 and A4 and approved the rest. Reasons and alternatives are in `architecture/`.

### Main decisions

| ID | Decision | Main alternative | Why it matters |
|---|---|---|---|
| A1 | **SQLite for Phase 1**, through SQLAlchemy so PostgreSQL stays possible. Reassess in Task 1.5 using measured memory and performance (*moved to before public deployment, see Q10 and R3*). Never run both during initial development. No Docker in daily work | PostgreSQL, installed natively (the original proposal) | The computer has about 1 GB of free RAM |
| A2 | **`pypdfium2`** for PDF text. It passed the Task 1.3 test: over 99.9% of words match `pypdf`, and it is much faster | PyMuPDF, whose AGPL license would restrict how we license NyayaLens | Affects the public repository |
| A3 | **Official India Code links only**, until there is written permission or another clearly permitted source. No automated restricted downloads | A few hand-downloaded PDFs for local use | Phase 3 mapping depends on the result |
| A4 | **Current (user, 2026-12-26): the 50 ingested judgments are the MVP corpus.** The 80 validation judgments only test ingestion. 500 is not a requirement; expansion is considered only after the 50-judgment MVP is finished and evaluated. *Earlier version:* stratified sample of about 500 judgments, 2019–2025, from several legal domains. The final distribution comes from the available metadata and planned evaluation questions. Source IDs and provenance are kept. **Changed 2026-12-26:** 50 chosen judgments first, only to validate ingestion; then 50–100 more as a separate stage; topic mix decided just before Task 1.5; no download of up to 1,000 PDFs | 300 criminal and 200 arbitration and contract (the original proposal) | Shapes the evaluation questions and demo |

### Other architecture decisions

| ID | Decision | Reason | Trade-off |
|---|---|---|---|
| A5 | Python 3.11 | Current libraries need it | The installed 3.11.1 should be updated |
| A6 | The relational database holds the truth; the vector files hold vectors, chunk positions and checksums, never legal text (*ChromaDB, then Qdrant, were planned here; see R1 and R2*) | The index can be rebuilt safely | Two stores to keep in step |
| A7 | Ingestion is a separate command, never run beside the API | Memory | No live progress page yet |
| A8 | Groq `gpt-oss-120b`; Gemini only by manual change, for public text | Best free privacy terms and strict output schema | About 40 new questions a day [Estimate] |
| A9 | One LLM call per question; the second is kept for Phase 2 rewriting | Saves the daily limit | No automatic repair of a poor answer |
| A10 | Intent uses rules, not an LLM, and never blocks a question | No cost, predictable | Less flexible |
| A11 | Free-model allowlist and daily budget counter in code | Protects zero spending | Models must be added by hand |
| A12 | Evidence labels point to single paragraphs, not chunks | A chunk may cover several paragraphs | More work when preparing evidence |
| A13 | UI says "Source located", never "Verified", in the MVP | The check proves existence, not support | Less impressive, but true |
| A14 | **JavaScript** and Material UI in the frontend (changed from TypeScript at the user's request, 2026-12-26) | Matches the user's preferred stack | API mismatches are not caught before running; tests cover this instead |
| A15 | No login in the MVP; it runs on this computer only | Smaller scope | Must be revisited before any public link |

### Verdicts on P1–P6

| ID | Verdict | Final wording |
|---|---|---|
| P1 | **Modify** | Page is always required. The paragraph number is stored when detected; otherwise it is explicitly empty and the UI says so. 18% of recent PDFs would fail a strict rule |
| P2 | **Accept** | Count with the embedding model's own tokenizer, including special tokens and headers |
| P3 | **Accept** | Primary sources only; also record checksum, dataset date and license |
| P4 | **Modify** | Label by judgment and paragraph, or by page where no number exists |
| P5 | **Defer** | Show court and date only. Every MVP document is a Supreme Court judgment, so there is no authority difference to rank |
| P6 | **Defer to Phase 3** | Same fields, plus who checked the mapping. Needs a permitted source first |

### Verdicts on the other candidates

| Candidate | Verdict | Note |
|---|---|---|
| Separate original, header and generated text | **Accept** | Only original judgment text is evidence |
| Citations required by the output schema | **Accept** | Strict schema on Groq |
| No similarity threshold alone for fallback | **Accept** | |
| Argument or holding label for passages | **Defer to Phase 3** | Hard to do reliably; the UI warns meanwhile |
| Identifier filtering combined with ranking | **Defer to Phase 2** | Never a bare lookup |
| Evaluation by question type, with index size | **Accept** | |
| Precedent status "not verified" by default | **Accept** | From the MVP onwards |
| Fail loudly when a chunk is too long | **Modify** | That judgment fails and is reported; the others continue |
| Fallback based on evidence and citation results | **Accept** | |
| "Search failed" separate from "nothing found" | **Accept** | |
| No confidence score unless measured | **Accept** | |
| Real small-database test for each search path | **Accept** | |
| Commentary labelled separately | **Reject for now** | P3 excludes commentary completely, so the label has no use |
| Never run user or model text as a query | **Accept** | From the MVP, not only Phase 3 |
| Uploads separated by user, with a warning | **Defer to Phase 5** | |
| About 500 judgments, 2019–2025 | **Modify** | 50 as the MVP corpus; 500 optional, considered after the MVP is evaluated (A4) |
| Page citation when no number is found | **Accept** | Merged into P1. Since 2026-12-27 a detected number is also hidden until a human has checked it (CS3) |
| Headnotes stored separately, not evidence | **Accept** | They may guide which judgments we select |
| Unique key `path` or CNR | **Modify** | CNR only: present in every row and unique across 38,439 judgments |

The candidates on Acts, LLM, database and Python are covered by A3, A8, A1 and A5.

### Rejected for the MVP

| Idea | Reason |
|---|---|
| Local LLM as a planned fallback | Too heavy for 8 GB of RAM |
| Redis, Celery, daily Docker use | No need for one user; uses memory |
| LangSmith | Sends data to a third party; local records are enough |
| Knowledge graph | We have no reliable citation data to fill it |
| Corrective retry (as in Ratio) | Needs three LLM calls; our limit is two |
| HyDE | Lowered recall in Ratio's own test, and costs an LLM call |
| Cached answers for *similar* questions | "Section 302" and "Section 304" look alike but are different law |

## Accepted in Task 1.2 (schema approved by the user on 2026-12-26)

| ID | Decision | Reason | Trade-off |
|---|---|---|---|
| S1 | Five tables, with `chunk_paragraphs` linking chunks to paragraphs | A chunk can cover several paragraphs, and a paragraph can be split across chunks | One extra join |
| S2 | `ingestion_status` separate from `judgments`; `ingestion_runs` postponed | Case facts and process state change for different reasons | No history of past runs yet |
| S3 | Paragraph numbers are text and may repeat; `position` is the unique order | Forms like "12.1", and separate opinions that restart at 1 | A citation needs more than the number to be unique |
| S4 | The database enforces the rules (unique, foreign key, allowed values) | A bug elsewhere cannot store invalid data | Changing an allowed value needs a migration |

## Accepted in Task 1.4 (plan approved by the user on 2026-12-26)

| ID | Decision | Reason | Trade-off |
|---|---|---|---|
| C1 | One paragraph per chunk; join only rows under 64 tokens; split only paragraphs over the limit | One topic per chunk, and exact links to what we cite | More chunks than filling each one |
| C2 | One chunk set per model, at its real limit (256 and 512 tokens) | A fair comparison in Task 1.7 | Two sets to store and index |
| C3 | Overlap of whole sentences, up to 50 and 64 tokens, only inside a split paragraph | Keeps context across a cut without repeating whole paragraphs | Some cuts have no overlap |
| C4 | Chunk ID is CNR, chunk set and position | The same after every rebuild | A rule change needs a new version in the set name |

## Accepted with the ingestion fix plan (approved by the user on 2026-12-26)

| ID | Decision | Reason | Trade-off |
|---|---|---|---|
| I1 | `ingestion_status` gets `unreadable_pages` and `warnings` (migration 0002; applied to the main database on 2026-12-26) | Later steps can warn the user. Empty means not checked, `[]` means nothing found | Lists are stored as JSON, so SQL cannot easily search inside them |
| I2 | Refuse a PDF that contains two cases | One record cannot cite two cases correctly | The file is not searchable |
| I3 | Refuse a judgment when one numbered paragraph has over 5,000 words and over half of the text | Its numbering cannot be trusted | The file is not searchable |
| I4 | Leave a paragraph unnumbered when unsure | A missing number is safer than a false citation | Some citations need the page instead |

## Accepted after the ingestion recheck (approved by the user on 2026-12-26)

| ID | Decision | Reason | Trade-off |
|---|---|---|---|
| I5 | Freeze the ingestion rules as in commit `5e2a930` | No critical rule was broken on 22 new judgments (M3's unreadable-content warning was not tested) | Some paragraph numbers are missed, in 4 known MVP judgments (`ingestion-recheck-plan.md` section 7) |
| I6 | Known unreliable paragraph numbers are never shown as verified legal citations. An explicit citation-safety strategy is required before those sources appear in user-facing answers | A paragraph can exist in the database and still carry the wrong number, so the existence check alone (D4) does not catch this | The strategy was designed and approved on 2026-12-27 (CS1–CS24); it is **only partly built** |

## Accepted for Task 1.5 (approved by the user on 2026-12-26)

| ID | Decision | Reason | Trade-off |
|---|---|---|---|
| V1 | Split Task 1.5: **1.5a** creates and checks the vectors; **1.5b** adds search, with its own approval (*first planned with ChromaDB, then Qdrant; now NumPy, see R1*) | One new thing at a time, so errors are easier to find | One more step |
| V2 | **ONNX Runtime** instead of Sentence Transformers for embedding | Less RAM on this computer: 259 and 313 MB, against 510 and 568 MB with Sentence Transformers on 20 texts; no PyTorch | We write the pooling step ourselves, so it is compared with the official output |
| V3 | Vectors are first saved as `.npz` files, one per judgment, in `data/embeddings/<chunk set>/`. (*Replaced by R1: NumPy searches these files directly.*) Later they are loaded into **two separate collections**, one per model | Vectors are checked before a vector store is involved, exact search stays possible for evaluation, and a damaged index can be refilled | About 12 MB (measured), and a second store to keep in step |
| V4 | Embed both chunk sets, each only with its own model | Task 1.7 chooses with evidence | Two sets to keep |
| V5 | Every vector file carries a fingerprint of everything that changes the vectors: model version, weights, tokenizer, limit and pooling | Both models give 384 numbers, so a mix-up causes no error by itself | Changing any of these means embedding again |
| V6 | (*History: ChromaDB was later rejected, see Q3.*) Keep V2 and V3 after comparing them again with Sentence Transformers writing straight into ChromaDB (user, 2026-12-26) | ChromaDB 1.5.9 compares only the *name* of the embedding function, which is the same for both models, so it would not notice a mix-up. Checks and tests for this already exist here | More code of our own; the alternative would also have worked |

## Accepted for Task 1.5b: vector store (decided by the user on 2026-12-27)

This replaces the earlier ChromaDB plan and wins over every ChromaDB mention in the original project brief (not published).

**Changed later the same day:** the user deferred Qdrant and chose NumPy exact search for the MVP (R1 and R2 below). The Qdrant entries are kept as history, to show what was considered and why it changed. Q3, Q4, Q6 and Q10 still apply.

| ID | Decision | Reason | Trade-off |
|---|---|---|---|
| Q1 | **Deferred (R2).** The app uses **Qdrant in embedded local mode**, through `qdrant-client` directly (not `langchain-qdrant`) | No server to run; no `orjson`; the same client can later talk to a Qdrant server | Qdrant describes local mode as meant for development, prototyping and testing. Not yet tested on this laptop |
| Q2 | **Replaced by R1:** NumPy is now the MVP's search, not only the baseline. **NumPy exact search** stays as the accuracy baseline and for tests | Simple enough to check by reading; needs no new package | Two implementations behind one `VectorStore` interface |
| Q3 | **ChromaDB is rejected** | `chromadb` 1.5.9 has 4 open advisories and needs `orjson` 3.13.0, which also has 4; no fixed release of either is listed (OSV, 2026-12-27) | The work on the ChromaDB plan is dropped |
| Q4 | SQLite stays the source of truth. Text is always read from SQLite; the search side holds no legal text | One place to correct an error; the vectors can be rebuilt | One extra lookup per search |
| Q5 | **Deferred (R2).** Two collections, cosine distance, 384 dimensions: `minilm-256-v1` (3,996 points) and `bge-small-512-v1` (2,743 points) | Vectors of different models must never be compared | Two collections to keep in step |
| Q6 | Use the existing `.npz` vectors and keep the files | No embedding is repeated; any later search index can be built from them | About 12 MB on disk; must be made again if the chunks or the model change |
| Q7 | **Deferred (R2).** Point ID: UUIDv5 of the chunk ID with a fixed namespace. Payload: `chunk_id`, CNR, year, chunk-set version, text hash, model fingerprint. `chunk_id` is the chunk key `CNR:chunk_set:position` | Importing twice overwrites the same points instead of adding copies. The CNR replaces `judgment_id`, a row number that can change after a rebuild. The fingerprint shows which model made a vector | The payload repeats some SQLite data, which must be kept in step |
| Q8 | **Deferred (R2).** One process at a time: one FastAPI worker, and the app is stopped before an import | Local mode locks its folder and refuses a second process | No import while the app runs |
| Q9 | **Deferred (R2).** Plan the move to a Qdrant server when a collection nears 20,000 points: about 250 judgments for MiniLM, 365 for bge-small [Estimate]. Not added now | Above 20,000 points the client itself warns against local mode | A server needs memory and care of its own |
| Q10 | The PostgreSQL review is moved, not dropped: it is in the later backlog and must be done before deployment | SQLite is enough for one user and 50 judgments | The change comes later, with more data to move |

**Wording rule:** NumPy search and Qdrant local mode are both exact: they compare the question with every vector. Never call them HNSW or approximate search in code, docs or README.

**Earlier search path (history):** question → ONNX query embedding → `VectorStore` interface → `QdrantStore` (app) or `NumpyStore` (baseline and tests) → chunk IDs → SQLite. Replaced by the path under R1–R7.

### Limits of Qdrant local mode (for a later review)

- **It is for development and testing.** That is how Qdrant describes it. If we ever use it, the README must say so.
- **It gives no accuracy gain over NumPy.** Both do the same exact search. The gain is storage, filters and a path to a server.
- **We only open Qdrant folders we built ourselves.** Points are saved as Python pickle, which can be unsafe to load from others. A damaged folder is rebuilt from the `.npz` files.

### Alternatives compared

| Option | For | Against | Result |
|---|---|---|---|
| NumPy exact search | Nothing to install. Measured here: median 0.41 ms (MiniLM) and 0.34 ms (bge-small) per search, without embedding the question | No filters, storage format or server path; we write them ourselves | **Chosen for the MVP (R1)** |
| Qdrant, local mode | Storage, filters and a client that also works with a server; 8 packages more than before ChromaDB, about 6.4 MB to download; no known advisory (OSV, 2026-12-27) | Same exact search as NumPy, so no gain in accuracy, and none expected in speed; one process; all vectors in memory; points saved as Python pickle | Chosen first, then **deferred (R2)** |
| pgvector | Vectors beside the relational data; exact by default, with HNSW available; suits several users and hosting | Needs a PostgreSQL server, about 100–200 MB of memory [Estimate], a build or Docker on Windows, and moving the database or keeping two | **Deferred (R3)**; reviewed with PostgreSQL |
| ChromaDB | Easy to use; many examples | Open advisories (Q3); 48 packages; its approximate search found 97–98.6% of the true top 10 in our test with random vectors | Rejected |
| sqlite-vec | 0.3 MB; works inside SQLite; exact; no known advisory | Version 0.1.9, still early; no server path | Not chosen |

### What was checked

- **Checked by Claude:** local mode's search method, 20,000-point warning and folder lock, by reading the `qdrant-client` 1.21.0 source; advisories, by asking OSV about each package version. OSV is not a full `pip-audit` run.
- **Reported by the user:** `qdrant-client` 1.21.0 and its dependencies passed `pip-audit` on Linux on 2026-12-27. It still has to be audited and tested on this Windows laptop.
- **Checked in the main database (read-only):** all 50 judgments have a CNR, all 50 are different, and all have the same 16-character form. The database also enforces this with a unique, not-null column. The chunk key is built only from the CNR, the chunk set and the chunk's position in the judgment, so it contains no row number. A position can still point to different text after a chunking change; the text hash detects that.

## Architecture decisions (confirmed by the user on 2026-12-27)

These win over any earlier entry, architecture document or part of the original project brief that conflicts, including its section 21 item 3 (LangGraph in the MVP).

| ID | Decision | Reason | Trade-off |
|---|---|---|---|
| R1 | **NumPy exact cosine search** for the MVP, over the `.npz` files | Exact; 0.41 and 0.34 ms per search in our first test (later measurements: `PROGRESS.md`); no new package; easy to explain | Filters and loading are our own code |
| R2 | **Qdrant is deferred.** Reconsider only if measured requirements justify it | Its local mode does the same exact search, with 8 more packages and a second copy of the vectors | No vector database experience in the MVP |
| R3 | SQLite stays the source of truth for legal text and citations. **PostgreSQL and pgvector are deferred** to a review before public deployment | One user, 50 judgments, about 1 GB of free RAM | A later move means copying data and testing again. **No migration to PostgreSQL has been tested** |
| R4 | **LangGraph is deferred** until a workflow has meaningful branching. Replaces D3 for the MVP | The MVP steps are almost a straight line, so plain Python is enough | The steps may have to be wrapped as graph nodes later |
| R5 | **LangChain is used selectively**, for model integration and for retrieval parts where useful. Ingestion, paragraph mapping, evidence traceability and citation checks stay custom | We learn the ecosystem without losing control of citations | `langchain-core` also installs `langsmith` and `meteorjson` (a fork of `orjson`), so **the exact packages and their installation stay open until Task 1.8** |
| R6 | **Citation safety is designed before Task 1.6**, and built before any user-facing answer shows a citation | Task 1.6 labels expected paragraphs, and existence checks pass even for a wrong number (I6) | One more step before evaluation |
| R7 | Names: `EmbeddingFileStore` saves and loads `.npz` files; `VectorSearcher` is the search abstraction, added when appropriate; `NumpyVectorSearcher` is the exact search; `ChunkHit` is one result, with the chunk identifier and score | `VectorStore` means file storage in our code but search in LangChain | Built in Task 1.5b step 3, except `VectorSearcher`, which waits for a second implementation |

**Search path (built as internal code; not connected to the API):** question → embedding, with the same model as the chunks → NumPy exact cosine search → candidate chunk IDs and scores → SQLite → original paragraphs → page, number and judgment.

### Search design (approved by the user on 2026-12-27, Task 1.5b step 3)

Code: `app/embedding/embedder.py` (question) and `app/retrieval/search.py` (search).

| ID | Decision | Reason | Trade-off |
|---|---|---|---|
| N1 | **Every chunk is compared.** All vectors have length 1, so the dot product is the cosine similarity | Exact, and fast enough for a few thousand vectors | Time grows with the number of chunks |
| N2 | **One searcher per model.** A `QuestionVector` carries its model's fingerprint, and the searcher refuses any other. It also checks the size, number type and length 1 | MiniLM and bge-small both give 384 numbers, so a mix-up would cause no error by itself | Two models need two searchers. Their scores cannot be compared |
| N3 | bge-small's **question prefix is not part of the fingerprint** | It never touches the stored vectors. Adding it would make every stored bge-small file unusable | A changed prefix is not noticed through the fingerprint; a test checks the exact text |
| N4 | An **empty or over-long question is an error**, never cut. The prefix counts towards the limit | A cut question could change its meaning without anyone noticing | The user must shorten the question |
| N5 | **All or nothing when loading.** A missing, damaged or outdated file, or one of another model, stops loading. SQLite decides which chunks exist, so leftover files are ignored | An incomplete search would look normal | One bad file stops all search. The check runs only when loading, so the searcher must be loaded again after the database changes |
| N6 | **Fixed order for equal scores:** scores are rounded to six decimals; ties go by CNR, then by chunk position as a number | The same question always gives the same order, and tiny calculation differences do not decide it | The order of a tie has no legal meaning |
| N7 | **Claude writes the NumPy search function** and explains each important line; the user reviews it. RRF, workflow routing and the citation check are still written first by the user | The user wants to understand the search flow, not study NumPy in depth | Less practice in writing NumPy |

**Limitations:**
- Similarity does not prove relevance or legal support. Two chunks can score high and argue opposite sides.
- Search always returns the closest chunks, even when no judgment answers the question. The answer workflow (Task 1.9) needs a way to say "not found".
- Identical or nearly identical chunks can fill several of the top places.
- Not built: metadata filters (Phase 2) and citation verification (R6; Task 1.9). Tracing results to paragraphs was added in step 4, below. The citation-safety design is recorded at the end (CS1–CS18).

### Source tracing (approved by the user on 2026-12-27, Task 1.5b step 4)

Code: `trace_hits()` in `app/retrieval/sources.py`. Internal only: **no citation is approved for display to users** (I6, R6).

| ID | Decision | Reason | Trade-off |
|---|---|---|---|
| T1 | **`ChunkHit` also carries the SHA-256 of the searched text**, and tracing refuses a chunk whose text is different now. Extends R7 | After a rebuild, the same chunk key can belong to another text, and the wrong source would look normal | The searcher must be loaded again after a rebuild |
| T2 | **Chunk identity and paragraph identity stay separate.** A chunk is what we search; a paragraph is what could be cited. A result lists every covered paragraph with its full text and the exact character range | A chunk can cover up to 4 paragraphs, and one paragraph can be split over up to 37 chunks, so a chunk ID cannot name a paragraph | More data per result |
| T3 | **A paragraph is named permanently by CNR and position.** Its database ID is also returned, but changes when a judgment is parsed again | Evaluation labels (Task 1.6) must survive a rebuild | A changed parsing rule can still move positions |
| T4 | **The number is called `detected_number`** and has no reliability mark | It is what was found in the PDF, and some are wrong. Reliability is kept in a separate reviewed list (CS1, CS3) | Every user of the field must know this |
| T5 | **Refuse instead of guess:** a malformed or unknown key, no linked paragraph, another judgment's paragraph, text that is not the court's own, a wrong character range, text that cannot be rebuilt exactly, or no PDF link or checksum | The database does not enforce most of these rules | One untraceable result stops the whole call |
| T6 | **Tracing does not establish claim support** | It shows where a text comes from, not that it answers a question or supports a statement | A separate check is needed (Phase 3) |

**Limitations:**
- **Wrong paragraph numbers pass through.** In `2019_12_768_795`, text printed as 3.5.3–3.5.5 is stored under 3.5.2; in `2022_4_556_588`, 7 is stored under 6. In `2019_14_781_817` and `2023_15_821_840` the number names the parent paragraph. The other 46 judgments are not proven free of this.
- **Pages belong to the whole paragraph,** not to the part a chunk covers.
- **"Exact text" means exactly what we stored.** The PDF can differ: "cut off has" was stored as "cut offhas" (7 known cases in 4 paragraphs of 2 judgments). This comes from the frozen ingestion rules (I5).

### Citation safety (approved by the user on 2026-12-27)

**Partly built.** Step 2 (review list, statuses, invalidation log, loader) is built as internal code and not connected to the API. Steps 3–7 are not built. No citation may be shown to users until everything is built and tested (R6). How it works: `architecture/rag-architecture.md`, section 6. What has to be reviewed: `architecture/data-ingestion.md`, section 8.

The IDs start with `CS` because S1–S4 and P1–P6 already name other decisions above. The last column gives the label used in the discussion.

**The seven questions**

| ID | Decision | Reason | Trade-off | Label |
|---|---|---|---|---|
| CS1 | Reviews are kept in a **reviewed list in Git**, one file per judgment. An entry names the paragraph by CNR, position and SHA-256 of its text | Survives a database rebuild, and Git shows who changed what | Must be kept in step with the database, so checksums are compared | 1A |
| CS2 | Reliability is recorded **per paragraph**. A judgment has a separate review status. No flag does **not** mean verified | One bad number does not condemn a whole judgment, and one good number does not clear it | Two levels to explain | 2C |
| CS3 | A paragraph number is shown **only after a human compared it with the PDF**. Otherwise the citation gives the PDF page, without a number | A wrong number is worse than none | Few numbers are shown at first | 3D |
| CS4 | **Less precise** and **wrong** are treated differently. Less precise, once confirmed by a human, reads "within paragraph 8". Wrong is never shown | A parent paragraph still leads the reader to the right place | One more status | 4B, corrected by CS8 |
| CS5 | Code screens all 50 judgments for likely problems. A human checks **every paragraph chosen for Task 1.6**. The rest stay "not checked" | Effort goes where the evaluation depends on it | Screening misses some problems | 5D |
| CS6 | A repeated number is shown with its page and its opinion or part. A judge's opinion is **never attributed to the Court** unless a human confirmed that it is the majority | The same number can appear in two opinions that disagree | 15 parts to review by hand | 6B |
| CS7 | The UI says **"Source located"** and **"Claim support has not been checked"** | Existence is not support (A13, T6) | Less impressive, but true | 7C |

**Corrections, clarifications and additions**

| ID | Decision | Reason | Trade-off | Label |
|---|---|---|---|---|
| CS8 | **`wrong` needs human confirmation**, like `checked` and `less_precise`. A doubt is `flagged` or `not_checked`. *Replaces the part of 4B that said "when uncertain, classify as wrong"* | An unconfirmed suspicion is not a fact | None for safety: no unconfirmed number is shown either way | Correction 2 |
| CS9 | **`flagged`** is a status of its own: a possible problem, not confirmed. Software, Claude or a human may set it | Keeps known doubts visible until someone looks | One more status | P1 |
| CS10 | **A checksum mismatch** (paragraph text or PDF) ends the validity of the human review and hides the number. **The earlier review is kept for audit, never silently erased.** Only a fresh human review can bring the number back | The review was about another text, but what was decided remains useful history | Every text or PDF change costs a new review | Clarification 1 |
| CS11 | The review list and the screening are built **before Task 1.6** | Task 1.6 labels paragraphs, so their identity must be settled first | Evaluation starts later | P2 |
| CS12 | **The LLM never supplies citation details.** It gets evidence labels, text and a part description. Code adds case name, citation, page and number from our data | An LLM cannot vouch for its own citations (D4) | Statements must read well without them | Rule |
| CS13 | The detected number at the start of a paragraph is left out of the **LLM's copy only**. **The stored text is never changed and stays the source of truth.** The copy is never stored as evidence, displayed or treated as a verbatim quotation | The LLM cannot repeat a number it did not see, and readers see the original | The LLM's input differs from the displayed text | P4, clarification 2 |
| CS14 | A statement in which the LLM writes a law-report citation, page or paragraph reference is **removed whole**. Instrument paragraphs, case names and case numbers pass only when they appear in the cited evidence. Unclear means removed. Code never edits a statement | Catches invented citations without banning sections, articles and dates | Some legitimate statements are lost, and unusual wording can slip through | P4, correction 4 |
| CS15 | One or more valid statements: show them, and how many were removed. **None left: `answer_withheld`**, a new status, with no answer text. *Replaces "no statements remain → insufficient evidence"* | The evidence may be fine when only the LLM's wording failed | One more status in the API and UI | Correction 1 |
| CS16 | Numbers printed **inside displayed source text** stay visible | Source text is shown as stored, not edited | A reader may see a number that we do not vouch for | P3 |
| CS17 | An evaluation label may add a **character range** to the paragraph | Some paragraphs are several pages long | A little more labelling work | P5 |
| CS18 | The printed **law-report page is optional**. It is shown beside the PDF page only when the calculation passed for every page of that judgment; one failure means PDF page only | Useful to lawyers, harmful if wrong | A check for each judgment | P6, correction 5 |

**Limits of this design**
- It does not check **claim support**. A correct citation can stand beside a statement the paragraph does not support.
- An allowed section or article number can still be the wrong one.
- Stored text can differ slightly from the PDF (T5 limitations: "cut offhas"), so exact quotation is not promised for it either.
- A human review can be mistaken. The list records who checked and when.

**Still open**
- **Quotation-mark filter: deferred and NOT approved.** Words in quotation marks in an LLM statement look like a verbatim quotation, but may come from the LLM's copy or be invented. Idea to discuss in step 6: remove the statement unless the quoted words are found in the *original* stored text. It must not be built without the user's approval.
- **The LLM returns no statements but says the evidence is enough.** No status covers this: `answer_withheld` does not fit, because no answer was generated. To be decided before step 6.
- **A stable judgment identifier for API links.** The planned API uses `{id}`; a database ID can change after a rebuild, while the CNR is stable. To be decided in Task 1.10.

### Review list as built (approved by the user on 2026-12-27, citation-safety step 2)

Code: `app/citation/`. How it works: `architecture/data-ingestion.md`, section 8.

| ID | Decision | Reason | Trade-off |
|---|---|---|---|
| CS19 | **Every review records four things:** text checksum, PDF checksum, detected number and opening words (the first 60 characters). If **any** of them differs from the source, that review is invalid | The number is stored apart from the text, so a text checksum alone would miss a changed number | A typing mistake also costs a new review |
| CS20 | **Invalidations go to a log that only grows,** `reviews/invalidations.jsonl`, in Git. A logged review is never valid again, even if the old text returns. There is no undo. The code never changes a review file | Hiding the number only while the source differs would bring an old review back by itself | A false alarm costs a new review. The running app can change a file in Git; it never commits |
| CS21 | **The line is on disk before a decision is returned.** If it cannot be saved, an error is raised instead, and all numbers stay hidden until the next start. A missing, damaged or read-only log also hides all numbers | A change that was seen but not saved could be forgotten | One damaged file hides every number |
| CS22 | **A missing or unreadable PDF hides the number but does not cancel the review.** The number returns with the same file. A *different* PDF cancels the review | A file that is away has not changed | Without the PDFs, no number is ever shown. Hosting must include them |
| CS23 | **`checked` always needs a detected number.** A paragraph without one has no entry in the review list and stays `not_detected`. Relevance for Task 1.6 is recorded in the evaluation label, not here | Whether a number is right and whether a paragraph is relevant are different questions | A numbered paragraph chosen for Task 1.6 needs two records |
| CS24 | **A number used twice in a judgment stays hidden** until step 3 adds confirmed opinion parts. The project owner may also change their own result back to `flagged` | Two opinions can use the same number (CS6) | Nothing can be shown for those paragraphs yet |

**Limits**
- The code checks the *role* written in a review. It cannot prove who wrote it. The Git diff is the real protection.
- A change that nobody saw cannot be logged: if the text changes and returns before any start, request or `check`, the old review still counts. Run `check` after every ingestion.
- Discarding uncommitted changes in Git, or an older commit, can remove a line from the log.
- A PDF that changes without a new size or modification time is noticed at the next start or `check`.

### Automatic checks of paragraph numbers (direction approved by the user on 2026-12-27)

A second program, the **number Validator** (`app/numbering/`), looks for a reason to doubt each number that the parser found. It replaces most of the planned hand review; people look at samples and exceptions.

| ID | Decision | Reason | Trade-off |
|---|---|---|---|
| V1 | **The parser stays as it is.** The Validator is separate: it reads the stored paragraphs and the PDF's lines, and changes neither | A change of the parser would move positions, and so rebuild chunks, vectors and reviews | It must find each paragraph's lines again |
| V2 | **It only accepts or withholds** a number the parser found. It never invents or corrects one | An automatic correction would be a new, unchecked number | A missed number stays missed; only the paragraph around it is withheld |
| V3 | Results are `validated`, `uncertain` (always with reasons) and `not_detected`. **`validated` is never `checked`**, which only a human can set, and says nothing about claim support. No percentages | Too few known errors to calculate an honest confidence | Two sets of words to keep apart |
| V4 | **Phase A is report-only.** It is not connected to `decide()`, the API or the database, and changes no review. Reports go to `data/reports/numbering/` | Measure first, use later | No number is shown because of it |
| V5 | **A number used twice in a judgment is withheld** until Phase C adds opinion parts (as in CS24) | "Paragraph 12" could be either of two opinions | Hundreds of probably right numbers are withheld |
| V6 | **Known cases are saved before the rules run on them** (`docs/numbering-expected.json`). No rule names a judgment, and a changed rule gets a new version and a full rerun | Prevents tuning to known examples | None of the 152 PDFs is independent any more, so accuracy can only be measured in Phase B |

**Later phases, none approved to start:** B – measure on new judgments, answers locked first; C – opinion parts; D – store results and connect them to `decide()`; E – optional parser improvements.

**What this changes:** CS3 (human check of every number shown), CS5 (screening) and CS8 will be revised in Phase D. **Until then they apply unchanged.** Phase B replaces the statement that no further validation set is planned.

**Result of Phase A (built on 2026-12-27, rules version 1, waiting for the user's review)**

- All 21 known paragraphs with missed numbers are withheld, and the reason names the missed number each time.
- **4 of the 19 known false numbers pass, and 8 of the 10 separate candidates.** All 29 come from an earlier parser; none is in the current data. The 12 are table rows or list headings that continue the court's numbering and contain nothing suspicious themselves.
- Measured, **not built**: also doubting a stored number that is printed again, like the court's own, inside another paragraph. It would catch 11 of the 12 and withhold 12 more numbers in the current data (5 in the MVP). It would be rules version 2 and needs the user's approval.
- Details: `architecture/data-ingestion.md`, section 9.

## Version 1 scope (decided by the user on 2026-12-27; replaces earlier decisions where they differ)

| ID | Decision | Replaces |
|---|---|---|
| W1 | Scope is steps A–D in `ROADMAP.md`, on the 50 judgments. The rest is future work | The task order of Phase 1; the gate before Task 1.6 |
| W2 | **A `validated` number is shown** with judgment and PDF page. **A withheld one is never shown or guessed:** judgment, PDF page and "paragraph number not verified". The paragraph stays searchable | CS3 (human check of every number), V4 |
| W3 | The validation result is read from the report or a small lookup file. No schema change. Paragraphs are identified by their stable key, never by the printed number | Phase D of V1–V6 |
| W4 | A small LangGraph flow with rule-based routing | R4 (LangGraph deferred) |
| W5 | BM25, RRF and a small reranker are part of version 1 | Phase 2 of the roadmap |
| W6 | Qdrant only if it already works. It is not installed, so NumPy search is used behind the same interface | – |

Unchanged: `validated` is not a human check, and says nothing about claim support. A `flagged` review still hides a number.

| ID | Decision (2026-12-27, step A) |
|---|---|
| W7 | bge-small only, chosen for its longer limit (512 tokens). A choice, not a measured result. RRF uses k = 60; equal scores are sorted by chunk key (logic given by the user) |
| W8 | A paragraph from a separate or dissenting opinion is labelled and never presented as the court's decision (step B). In the evaluation, question 12 counts the majority only |
| W9 | Evaluation: only chunks that contain the answer count. Recall@5, Hit@5 and MRR are reported; unanswerable questions are left out of all three |
| W10 | Reranker `cross-encoder/ms-marco-MiniLM-L6-v2`, 8-bit quantized, exact revision and checksums in `app/retrieval/reranker.py`. **Fixed before any score:** it reranks the top 20 and returns the best 5, and is not tuned on the evaluation questions. **Result:** mixed, and about 1.2 seconds slower, so it is not part of the default search (user, 2026-12-27). The code stays |
| W11 | Step B sends at most 10 chunks and about 4,000 tokens. At most two LLM calls: the second is the support check when claims passed, or the repair when none did. It must fit this minute's limit and 7,500 tokens for both calls (reasoning included); otherwise "support not checked" or "not enough evidence" (user, 2026-12-27) |
| W12 | Personal questions are answered from the judgments, without predicting the user's case. Only empty, too long or clearly non-legal input is stopped (user, 2026-12-27) |
| W13 | The citation check removes a claim if one of its quotes fails. A claim from a party's argument or a separate opinion must be worded as one and may not be mixed with other evidence; code cannot tell whether the model named the right speaker, so the reader sees "identified by AI, not verified" |
| W14 | Groq is called directly with `httpx`, one fixed model. Other limits than expected give a warning only. Replies are saved in `data/answer_cache/`, and every check runs again when one is reused |
| W15 | Only `app/answer/` may read the Validator's report (follows W2 and W3; replaces the report-only rule V4 for this folder) |
| W16 | Quotes may differ from the stored text in letter case, spaces, the shape of quotation marks and dashes, and "…" at the ends. The stored text is always shown (user, 2026-12-27) |
| W17 | The AI support check sees only the claims that passed and their quotes. A quote that does not support its claim is removed, and the claim too if no quote is left; "partly" is labelled. It is shown apart from the code check as "AI check, can be wrong" (user, 2026-12-27) |
| W18 | Code shows "may come from an earlier decision" when a quote is inside quotation marks or follows words such as "this Court observed", whatever the model says (user, 2026-12-27) |
| W19 | When the model uses P. Nallammal, also in removed claims, a fixed note shows both views, "no majority on this point" and the joint order. Text in `app/answer/opinions.json`, drafted by Claude. **The user accepted it as correct; a second AI assistant compared it with the judgment on the Supreme Court website; no human has checked it yet** (user, 2026-12-27) |
| W20 | For Manoharan, Rajendra N. Shah and ONGC v. Afcons, one fixed line names the judge who dissented and on what. The AI support check is never shown as "verified" or in green (user, 2026-12-27) |
| W21 | The frontend stays JavaScript (follows A14), organised by feature. The response is described with JSDoc and its shape is checked in `src/api/`. Trade-off: a mismatch with the backend is found when the page runs, not before; then the page shows an error and no answer. Our own CSS does the styling; Material UI is kept for the button and the text box only (user, 2026-12-27) |
| W22 | The page shows one answer with numbered sources. It joins the claims that passed, in their order and exact words; the page calls them "points". The API adds `quote_page`, the PDF page where a quote starts, read from our copy of the PDF after all checks; if it is not found or not unique, the page range of the paragraph is shown. `quote_page.py` uses a few private functions of the frozen ingestion, so that both read the same text (user, 2026-12-27) |
| W23 | **Answer fixes, one round (user, 2026-12-27).** The first evaluation showed the problems; its results stay unchanged as the baseline. All fixes were built and are tested together, so we cannot say how much each one helped |
| W24 | A question that names one of our cases uses that case only: in the search, in the evidence and again in the citation check. For a case that we do not have, code says so before any AI call. A name alone ("Pyare Lal") works for our cases; an unknown name alone is not recognised. If a question names one of ours and another case, ours is used |
| W25 | The model returns sentence IDs and never the text of a quote. Code inserts the stored sentence, and the word-for-word check stays as a safety test. Sentences come from the splitter of the chunking, which is unchanged; short pieces are joined, never offered alone. Replaces "the model copies a passage" |
| W26 | The second LLM call is only the support check. The repair call is gone (replaces that part of W11). The check also gets up to two conclusions of the same court for each claim, chosen by code, and the new result "opposite" removes the claim. For a separate opinion no conclusion is sent. If the limit is tight, fewer conclusions are sent and the page says so |
| W27 | A party's argument is never shown, also when worded "It was argued" (replaces that part of W13). Either the model's label or the words of the judgment are enough: the quoted sentence, or the opening of its paragraph until the court speaks |
| W28 | "One judge" is allowed only for separate opinions in the label file |
| W29 | The point that answers the question comes first. If none passes, the others are shown under "We found no direct answer. These related points may help." Which point is direct is the model's opinion. Code leaves out a repeated point; that points do not start with the same words is only asked of the model, because code never rewrites a point |
| W30 | Removed points are counted and explained only in "How this answer was found" (replaces that part of W22). If all were removed, the page says "We found related passages, but no answer passed our checks." |
| W31 | Second question set `questions-fixes.json`: 10 new questions, approved by the user and reviewed by a second AI assistant, and 5 problem questions, reported apart. **No human has checked the expected paragraphs yet** |
| W32 | **Half answers (user, 2026-12-27).** For Rajendra N. Shah, the search did not send the paragraphs with the result (71 and 80), so the answer gave one half only. Now a question that names one of our cases always gets the court's final conclusions: up to 4 paragraphs with a result, from the last 15% of the court's own opinion (at least 8 paragraphs), at most about 1,000 of the 4,000 tokens. The lowest ranked passages make room. Code finds them by usual words ("we hold", "the appeal is dismissed", "is ultra vires"); separate opinions, lawyers' arguments and quoted text are left out as far as code can see. The model must say both parts of a divided result. The rule was read on 42 judgments, without the judgments expected by the 10 new questions; it can miss a result in other words |
| W33 | The page shows one source at a time beside the answer, with numbered buttons. On a phone it opens below the chosen point. The verifier demo tests the source that is shown (user, 2026-12-27) |

**W8, how a separate opinion is found.** A line with only a judge's name starts an opinion. Lines such as "Per X, J." belong to the summary before the judgment and must be left out. This finds 6 of the 50 judgments, and a separate search for words such as "my learned brother" finds the same 6. Positions are counted in the database:

| Judgment | First opinion (PDF pages) | Second opinion (PDF pages, start in the database) | Second opinion is |
|---|---|---|---|
| Ambalal Sarabhai v. K.S. Infraspace, `ESCR010002412019` | A.S. Bopanna (7–17) | R. Banumathi (17–29, from 55) | Agreeing |
| Nevada Properties v. State of Maharashtra, `ESCR010003522019` | Sanjiv Khanna, with Ranjan Gogoi (13–30) | Deepak Gupta (31–35, from 79) | Agreeing, with extra reasons |
| Manoharan v. State, `ESCR010004452019` | R.F. Nariman, with Surya Kant (17–50) | Sanjiv Khanna (50–71, from 111) | **Dissenting on the sentence**, agreeing on the conviction |
| Union of India v. Rajendra N. Shah, `ESCR010002732021` | R.F. Nariman, with B.R. Gavai (17–77) | K.M. Joseph (77–101, from 163) | **Partly dissenting**, on severability |
| ONGC v. Afcons, `ESCR010005902022` | D.Y. Chandrachud, with Surya Kant (18–127) | Sanjiv Khanna (127–167, from 358) | **Partly dissenting**, on who fixes the fee |
| P. Nallammal v. State, `ESCR010007532025` | Sudhanshu Dhulia (5–17, from 41) | Ahsanuddin Amanullah (17–37, from 73) | **Judges divided**, no majority on the wife's conviction. The joint order (page 37, from 121) is the court's |

In the first five, the first opinion is the court's decision.

**No majority (user, 2026-12-27):** every paragraph of both P. Nallammal opinions is labelled "The judges were divided on part of this case", because code cannot tell which paragraphs are about the disputed point. The joint order is not labelled. Neither opinion is presented as the court's decision.

**Limits:** the name line shows that an opinion is separate, not whether it agrees; that column was read by Claude from the opinions and the summaries before them. A dissent of another case quoted inside a paragraph is not detected. The rule was checked on these 50 judgments only.

## Public demo (approved by the user on 2026-12-29)

How it works and how to run it: [deployment.md](deployment.md). Search, prompts, answer logic and the evaluation questions are unchanged.

| No. | Decision | Why | What we give up |
|---|---|---|---|
| PD1 | **Two free Render services:** a static site with the page and saved answers, and a Docker service with only the API | The page opens at once, also while the API sleeps | Two addresses to keep in step |
| PD2 | **CORS for the page's address only,** no rewrite from the page to the API | Render's documentation does not confirm a rewrite for POST and slow answers | The API's address is visible |
| PD3 | **PostgreSQL review done: read-only SQLite stays** for the demo, and NumPy search too. This closes the review that R3 and Q10 asked for before a public version | One server, 50 judgments, 13 MB, no writes. PostgreSQL would add a network connection, and Render's free one ends after 30 days | Must be reviewed again for several servers, more data or uploads. PostgreSQL itself was not measured |
| PD4 | **Data in a GitHub release file, checked by SHA-256** in the build; the model comes from Hugging Face in a fixed version | Not in Git, and the build stops if a file differs | One more file to upload when the data changes |
| PD5 | **Live questions: 3 a day for each visitor, 15 for everyone.** Counted in memory | Groq's free limit is small. No database is needed for it | A restart starts the count again |
| PD6 | **Saved answers of questions 2, 6, 11, 16 and 18** from the final run, clearly labelled. Question 18 is a correct refusal | They need no server and no AI call | They do not show the known problems of questions 1, 4 and 14; the README does |
| PD7 | **Public access is a setting, off by default** | A mistake on an own computer cannot open the API | None |
| PD8 | **One model thread on the public server,** set when it starts and not in the search code | The threads used about three times the CPU. The question vectors are byte for byte the same | None found |
| PD9 | **Anant Raj Ltd. v. State of Haryana stays complete in the public data file,** with the email address of a government office (user, 2026-12-29) | It is part of a published judgment, and stored court text is never changed | None |

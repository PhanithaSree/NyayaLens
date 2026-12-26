# Decisions

## Accepted (set by the master prompt)

| ID | Decision | Reason | Trade-off |
|---|---|---|---|
| D1 | Zero API spending; free tiers and local models only | Hard budget limit | Rate limits, smaller models |
| D2 | Local embeddings; compare `all-MiniLM-L6-v2` (256-token input) with `bge-small-en-v1.5` (512) on our evaluation set | Free, private, evidence-based choice | CPU embedding time |
| D3 | Small LangGraph graph in the MVP: intent → retrieve → answer → citation check → fallback | Phase 3 features become nodes, avoiding a rewrite | More setup than a plain chain |
| D4 | Citation check in code against the database | An LLM cannot vouch for its own citations | Needs reliable paragraph identity from ingestion |
| D5 | Evaluation set (30–50 questions, reviewed by the user) before retrieval tuning | Prevents tuning to a flattering metric | Manual labelling effort |
| D6 | Judgments first; Acts in Phase 3 | Keeps the MVP small | No authoritative statute answers until then |

## Accepted in Task 0.5 (approved by the user on 2026-12-26)

The user changed A1 and A4 and approved the rest. Reasons and alternatives are in `architecture/`.

### Main decisions

| ID | Decision | Main alternative | Why it matters |
|---|---|---|---|
| A1 | **SQLite for Phase 1**, through SQLAlchemy so PostgreSQL stays possible. Reassess in Task 1.5 using measured memory and performance. Never run both during initial development. No Docker in daily work | PostgreSQL, installed natively (the original proposal) | The computer has about 1 GB of free RAM |
| A2 | **`pypdfium2`** for PDF text. It passed the Task 1.3 test: over 99.9% of words match `pypdf`, and it is much faster | PyMuPDF, whose AGPL license would restrict how we license NyayaLens | Affects the public repository |
| A3 | **Official India Code links only**, until there is written permission or another clearly permitted source. No automated restricted downloads | A few hand-downloaded PDFs for local use | Phase 3 mapping depends on the result |
| A4 | **Current (user, 2026-12-26): the 50 ingested judgments are the MVP corpus.** The 80 validation judgments only test ingestion. 500 is not a requirement; expansion is considered only after the 50-judgment MVP is finished and evaluated. *Earlier version:* stratified sample of about 500 judgments, 2019–2025, from several legal domains. The final distribution comes from the available metadata and planned evaluation questions. Source IDs and provenance are kept. **Changed 2026-12-26:** 50 chosen judgments first, only to validate ingestion; then 50–100 more as a separate stage; topic mix decided just before Task 1.5; no download of up to 1,000 PDFs | 300 criminal and 200 arbitration and contract (the original proposal) | Shapes the evaluation questions and demo |

### Other architecture decisions

| ID | Decision | Reason | Trade-off |
|---|---|---|---|
| A5 | Python 3.11 | Current libraries need it | The installed 3.11.1 should be updated |
| A6 | The relational database holds the truth; Chroma holds vectors and IDs only | The index can be rebuilt safely | Two stores to keep in step |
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
| Page citation when no number is found | **Accept** | Merged into P1 |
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
| I5 | Freeze the ingestion rules as in commit `f5e10b9` | No critical rule was broken on 22 new judgments (M3's unreadable-content warning was not tested) | Some paragraph numbers are missed, in 4 known MVP judgments (`ingestion-recheck-plan.md` section 7) |
| I6 | Known unreliable paragraph numbers are never shown as verified legal citations. An explicit citation-safety strategy is required before those sources appear in user-facing answers | A paragraph can exist in the database and still carry the wrong number, so the existence check alone (D4) does not catch this | The strategy is **not designed yet**; it needs its own approval |

## Accepted for Task 1.5 (approved by the user on 2026-12-26)

| ID | Decision | Reason | Trade-off |
|---|---|---|---|
| V1 | Split Task 1.5: **1.5a** creates and checks the vectors; **1.5b** adds ChromaDB, search and the PostgreSQL review, with its own approval | One new thing at a time, so errors are easier to find | One more step |
| V2 | **ONNX Runtime** instead of Sentence Transformers for embedding | Less RAM on this computer: 259 and 313 MB, against 510 and 568 MB with Sentence Transformers on 20 texts; no PyTorch; ChromaDB needs it anyway | We write the pooling step ourselves, so it is compared with the official output |
| V3 | Vectors are first saved as `.npz` files, one per judgment, in `data/embeddings/<chunk set>/`. Later they are loaded into **two separate ChromaDB collections**, one per model | Vectors are checked before ChromaDB is involved, exact search stays possible for evaluation, and a damaged index can be refilled | About 10 MB, and a second store to keep in step |
| V4 | Embed both chunk sets, each only with its own model | Task 1.7 chooses with evidence | Two sets to keep |
| V5 | Every vector file carries a fingerprint of everything that changes the vectors: model version, weights, tokenizer, limit and pooling | Both models give 384 numbers, so a mix-up causes no error by itself | Changing any of these means embedding again |
| V6 | Keep V2 and V3 after comparing them again with Sentence Transformers writing straight into ChromaDB (user, 2026-12-26) | ChromaDB 1.5.9 compares only the *name* of the embedding function, which is the same for both models, so it would not notice a mix-up. Checks and tests for this already exist here | More code of our own; the alternative would also have worked |

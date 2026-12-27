# RAG architecture

Status: **approved** by the user on 2026-12-26, with changes to the database (A1) and judgment selection (A4). Labels are explained in `product-scope.md`. Updated on 2026-12-27 with decisions R1–R7 and the citation-safety design CS1–CS18 (`../DECISIONS.md`).

## 1. From question to answer (MVP)

**Partly built.** Built so far: ingestion, chunking, the stored vectors, question embedding and the NumPy exact search (`NumpyVectorSearcher`), and tracing chunks back to their original paragraphs (`trace_hits`). These are internal code, not yet connected to the API. Removing repeats and all later steps are planned. The quality of the results has not been measured (Tasks 1.6 and 1.7). The steps run in plain Python; LangGraph is deferred (R4).

```text
question
 → validate length and characters
 → embed locally, with the same model as the chunks
 → NumPy exact cosine search over the .npz vectors: candidate chunk IDs and scores
 → SQLite: load the real text and metadata
 → map chunks back to their original paragraphs, remove repeats
 → fill the evidence budget, best first, one label per paragraph
 → LLM: statements, each with evidence labels
 → code: check labels and wording, remove statements that fail
 → code: build the citations from our own data
 → show passed statements, or explain why there is no answer
```

The MVP deliberately uses plain semantic search. In Ratio's own test, dense search alone recalled 0.44, against 0.72 for BM25 and 0.80 for hybrid with reranking (25 questions) [Reported]. **Expect the MVP baseline to be modest.** Its purpose is to let Phase 2 prove each improvement.

## 2. Paragraphs and chunks

They are different things and stored separately.

| | Paragraph | Chunk |
|---|---|---|
| Purpose | What we **cite** | What we **search** |
| Boundary | Set by the court | Set by us, to fit the model |
| Stability | Permanent | Rebuilt when the model or method changes |

Each chunk records which paragraphs it covers, so any search result leads back to citable paragraphs.

### Requirements for the chunker (Task 1.4; plan in `../task-1.4-plan.md`)

1. Never exceed the embedding model's limit, counted with **that model's tokenizer**, including special tokens and any header. A chunk over the limit is an error, not a warning.
2. Do not mix text from two judgments, or headnotes with judgment text.
3. Prefer paragraph boundaries. Split a long paragraph at sentence ends.
4. Keep the paragraph links and page numbers of every chunk.
5. The same input always gives the same chunks and IDs.
6. Lose no text: joining the pieces must account for the whole judgment.

These are test conditions, not an algorithm. Indian Legal RAG shows why they matter: 96.6% of its chunks were too long for its model, and no error appeared [Fact].

### Separate text fields

| Field | Used for search | Used as evidence |
|---|---|---|
| Original judgment text | Yes | **Yes** |
| Header: case name, citation | Optional; tested in Task 1.7 | No |
| Headnote | No in the MVP | **Never** |
| Text written by an LLM | No | **Never** |

## 3. Embeddings

| | MiniLM | bge-small |
|---|---|---|
| Input limit | 256 tokens | 512 tokens |
| Vector size | 384 | 384 |
| Embed the 50 MVP judgments | About 4 minutes [Estimate from Task 1.5a] | About 7 minutes [Estimate from Task 1.5a] |
| Pooling | Average of all tokens | First token |
| License | Apache-2.0 | MIT |

- Vectors are first saved as checked files (`../task-1.5a-plan.md`). In Task 1.5b, NumPy searches them directly. They are rebuildable copies; SQLite stays the source of truth for text and citations.
- **The search is exact:** the question is compared with every vector. All vectors have length 1, so cosine similarity is a simple dot product.
- Each model's vectors are searched separately. Both models give 384 numbers, so the searcher checks the model fingerprint and refuses a question from the other model.
- The question must use the same model as the vectors. The searcher checks this for every question (built). The API must also check it at startup (not built yet).
- bge-small's recommended question prefix is applied to questions only (built in Task 1.5b).
- Task 1.7 decides. If the difference is within the noise, choose MiniLM for speed and memory.

## 4. Token budget

| Part | Tokens [Estimate] |
|---|---|
| Instructions and output schema | 600 |
| Question | up to 200 |
| Evidence | up to 3,200 |
| Answer, including model reasoning | up to 1,000 |
| **Total** | **about 5,000** |

- Evidence is added in rank order until the next item would not fit. Items are never cut in the middle.
- At most two chunks come from one judgment at first, so one long case cannot fill the budget. This is a setting.
- `gpt-oss` spends tokens on reasoning, so reasoning effort is set low.
- Tokens are counted before sending, and actual usage is recorded.

## 5. Generation

The model returns a strict structure:

```text
enough_evidence: true or false
statements: [ { text, evidence: ["E1", "E3"] } ]
missing: what the evidence does not cover
```

- **Each label is one paragraph, not one chunk.** A chunk can cover paragraphs 12 to 14, so a label on the chunk could not say which one is cited. If only part of a long paragraph was retrieved, the label covers that part and links to the full paragraph.
- Labels `E1…En` exist only for one request. The model never sees or writes database IDs.
- The model is told not to write case names or citations itself. The app adds them from the database, and removes statements that contain an invented one (section 6).
- The detected paragraph number is left out of the model's copy. The stored text is not changed, and only the stored text is shown as the source (section 6).
- The evidence is placed between markers and described as quoted material, not instructions.
- Temperature is 0. This reduces variation but does not guarantee identical answers.

## 6. Citation safety and citation check

### Three levels

| Level | Question it answers | Status |
|---|---|---|
| 1. Source traceability | Which judgment and PDF is this from? | Built for internal use (Task 1.5b); all 6,739 chunks checked |
| 2. Paragraph traceability | Which exact text, page and paragraph? | Built for internal use (Task 1.5b), but the paragraph number can be wrong |
| 3. Claim support | Does the paragraph support the statement? | Not built. Reviewed by hand in Task 1.12; automatic check in Phase 3 |

Passing one level says nothing about the next one. **Source traceability does not establish claim support,** and no level is approved for display to users yet.

### What a citation can use

| Item | In the database |
|---|---|
| Judgment identity (CNR) | Yes, unique |
| Page of the original PDF | Yes, first and last page |
| Original paragraph number | Yes, or empty when not detected: 242 of 2,704 judgment paragraphs. A number can also repeat within a judgment |
| Internal paragraph position | Yes, unique within a judgment. With the CNR, it names a paragraph without database row numbers |
| Exact source text | Yes, as stored, with the character range each chunk covers. It can differ slightly from the PDF: "cut off has" became "cut offhas" (`../DECISIONS.md`, T1–T6) |
| Provenance | Yes: source link, license, PDF checksum |
| **Whether the number is reliable** | **No.** It is kept in a reviewed list in Git (CS1, built). Nothing is confirmed by a human yet, so no number can be shown |

### Known unreliable numbers

| Judgment | Effect on a citation | Stored warning |
|---|---|---|
| `2019_14_781_817` | Names the parent paragraph: less precise | No |
| `2023_15_821_840` | Names the parent paragraph: less precise | No |
| `2019_12_768_795` | **Names the wrong paragraph** | No |
| `2022_4_556_588` | **Names the wrong paragraph** | Yes |

- **The existence check and source tracing pass for all four**, so it must not be read as proof that the number is right.
- The stored page range still covers the text in all four (`../ingestion-recheck-plan.md`, section 7).
- **None is confirmed by a human yet,** so the five affected paragraphs count as `flagged`. The exact list is in `data-ingestion.md`, section 8.
- These are the *known* cases, not proof that the other 46 have none.

### The approved design (CS1–CS24; only the review list is built)

**Main rule:** the LLM never supplies citation details. It returns statements with evidence labels, and code builds each citation from our own data. Anything unknown or uncertain is treated as not reliable.

Package: `app/citation/`. **Built (step 2):** the review list, its statuses, the invalidation log and the decision whether a number may be shown (`ReviewedNumbers.decide`). **Planned:** opinion parts, screening, the page finder and the citation builder. The order of work is in `../ROADMAP.md`.

#### Status of a paragraph number

| Status | Meaning | Set by | What a citation shows |
|---|---|---|---|
| `not_checked` | Nobody has reviewed it, or the review is no longer valid. The default | Code | PDF page only |
| `flagged` | Possible problem, not confirmed | Screening, Claude or a human | PDF page only |
| `checked` | Number, start, end and opinion part confirmed against the PDF | **Human only** | "paragraph 24" and the page |
| `less_precise` | Number confirmed, but the stored text also holds its sub-paragraphs | **Human only** | "within paragraph 8" and the page |
| `wrong` | Confirmed incorrect | **Human only** | PDF page only, never the number |
| `not_detected` | No number was found in the text | Code | PDF page, "paragraph number not detected" |

| From | To | When |
|---|---|---|
| `not_checked` | `flagged` | Screening, Claude or a human has a doubt |
| `not_checked` or `flagged` | `checked`, `less_precise` or `wrong` | A human compared it with the PDF |
| `flagged` | `flagged`, with a note | A human looked and is still unsure |
| A human result | Another human result, or `flagged` | The project owner corrects it or has a new doubt; the earlier review is kept |
| Any stored status | `not_checked`, logged and reported | The text, PDF, detected number or opening words no longer match (CS19) |

- **Screening and Claude never replace a valid human result.** The loader refuses such a file. If screening disagrees, it reports the conflict (step 3).
- **A judgment has its own review status,** worked out by code (step 3, not built): whether it was screened, and whether none, some or all of its paragraphs were checked by a human. No flag does not mean verified.

#### When the source no longer matches (CS10, CS19–CS22; built)

1. The review stops being valid at once, and the number is hidden. The citation gives the PDF page only.
2. A line is added to `invalidations.jsonl` and saved to disk **before** any decision is returned. The review file itself is not changed, so the earlier review keeps its status, reason, reviewer role, date and checksums.
3. A report names the paragraph and its **earlier** status, so a former `wrong` or `flagged` is not forgotten.
4. A fresh human review is added as a **new** record. Only that can bring the number back. An invalidated review never becomes valid again, even if the old text returns.

A missing or unreadable PDF is different: the number is hidden, but nothing is logged, and it returns with the same file.

The same applies to the review of an opinion part.

#### Original text and the LLM's copy (CS13)

| | Original text | LLM's copy |
|---|---|---|
| Where | SQLite. **The source of truth** | Made for one request, never stored as evidence |
| Number at the start of the paragraph | Kept | Left out |
| Shown to the user as source text | **Yes** | **Never** |
| May be treated as a quotation of our stored text | Yes | **Never** |
| Used for checksums, character ranges and evaluation labels | Yes | Never |

Example: the stored text begins "24. The appellant…". The LLM receives "The appellant…". The user who opens the source sees "24. The appellant…".

An LLM statement is the model's own wording, and is never presented as the court's words.

#### What a citation shows

- Case name and citation, from the database.
- PDF page, always, and the paragraph number when its status allows it.
- **Opinion or part,** for judgments with several. The words "the Court" are used only when a human confirmed the part as the majority. If the LLM writes "the Court held" about any other part, the statement is removed whole. This wording check is imperfect.
- **Law-report page, optional (CS18).** Shown beside the PDF page only if, for that judgment: the PDF checksum matches; the number of PDF pages equals the report's page range; and the expected printed number is found in the margin of **every** page. One failure means PDF page only, for the whole judgment. A research check passed for all 50 (1,639 pages), but project code must repeat it first.
- "Source located" and "Claim support has not been checked".

The original source text is displayed unchanged, so printed numbers inside it stay visible (CS16).

### Citation check (you write the first version in Task 1.9)

**For each statement.** If any check fails, the **whole statement** is removed. Code never edits the LLM's text.

| Check | Passes when |
|---|---|
| 1. Label present | The statement has at least one label |
| 2. Labels known | **Every** label was offered in this request |
| 3. Source exists | Each label's judgment and paragraph are in the database, and its text is still the text that was retrieved. **Existence only**, see above. A failure is also logged as an error. An outdated *review* is different: it only hides the number (CS10) and does not remove the statement |
| 4. No citation written by the LLM (CS14) | See the next table |

| In the statement | Result |
|---|---|
| Law-report or neutral citation, such as "(1980) 2 SCC 684" or "2020 INSC 184" | Always removed |
| Page reference, such as "on page 406" | Always removed |
| Paragraph reference, such as "(para 3.5.4)" | Removed, except a paragraph of a Schedule, Memorandum, notification or similar instrument whose same phrase is in the cited evidence |
| Case name or case number | Passes only if it is in the cited evidence |
| Section, article, rule, clause, date, amount, percentage | Passes. Whether it is the *right* section is claim support, which is not checked |
| Unclear | Removed |

Only a reason code is logged, not the statement.

**For the whole answer (CS15)**

| Situation | Status | What the user sees |
|---|---|---|
| Search returned no usable evidence | `nothing_found` | "No matching passages were found in the indexed judgments." |
| The LLM says the evidence is not enough | `insufficient_evidence` | That message, and the located sources |
| **One or more valid statements** | `answered` | Those statements, and how many were removed: "The answer may be incomplete." |
| **No valid statement left** | `answer_withheld` | "An answer was generated but did not pass the citation checks.", and the located sources. No answer text |

`search_failed`, `llm_unavailable` and `limit_reached` stay as they are.

- Removing a statement can change how the rest reads, for example when it held an exception. So each statement must make sense on its own, and the notice is always shown.
- **What we know about check 4:** a draft outside the project handled 27 of 27 examples as intended, but Claude wrote the examples and adjusted the draft to them, so this is **not an accuracy result**. On 12,173 sentences from judgments it would remove 6.1%; judgments cite far more than an answer should, so this does not predict the rate for answers.
- **Known gaps:** "the twenty-fourth paragraph" slips through; "The Tenth Schedule stands independently of Paragraph 7" is wrongly removed; a case name written in an unusual form can be missed.
- **Deferred, not approved:** a filter for quotation marks in an LLM statement (`../DECISIONS.md`, end of the citation-safety section). It is not one of the checks above.
- **The UI wording must be exact:** "Source located", not "Verified". The check proves that the paragraph exists and was used, not that it supports the statement. That is the Phase 3 check.

## 7. Phase 2 experiments

Each is compared with the 1.7 baseline on the same questions, and kept only if it helps.

**LangChain parts to evaluate (R5).** None is installed. Packages are chosen in Task 1.8.

| Part | Assessment | When |
|---|---|---|
| Model integration, structured output | Useful; compare with Groq's own smaller client | Task 1.8 |
| Retriever interface | A thin wrapper around our search, only if another LangChain part needs it | Phase 2 |
| Hybrid search and RRF (`EnsembleRetriever`) | You write RRF first, then compare | Phase 2 |
| MMR | A small function in `langchain-core` | Phase 2 |
| Query rewriting (`MultiQueryRetriever`) | Uses the second LLM call | Phase 2 |
| Reranking (`CrossEncoderReranker`) | Its usual local model needs PyTorch; compare with our ONNX Runtime | Phase 2 |

| Order | Technique | Notes for this project |
|---|---|---|
| 1 | BM25 | Compare `rank-bm25` in memory with SQLite's built-in full-text search, which also offers BM25. PostgreSQL's built-in search does not |
| 2 | RRF | You write it first |
| 3 | Filters and exact citations | Used **with** ranking, never as a bare lookup. Ratio's lookup returned unranked results |
| 4 | Cross-encoder | `ms-marco-MiniLM-L6-v2`, 91 MB, Apache-2.0 [Fact]. Rerank about 20 items, probably 1–3 seconds [Estimate] |
| 5 | Query rewriting | Uses the second LLM call; needed for follow-up questions |
| 6 | MMR, multi-query, compression | Lower priority. Compression must select original sentences, never rewrite them |

Not planned: HyDE, which reduced recall in Ratio's test (0.44 to 0.36) [Reported], and LLM summaries inside chunks.

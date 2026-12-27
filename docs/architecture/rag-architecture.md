# RAG architecture

Status: **approved** by the user on 2026-12-26, with changes to the database (A1) and judgment selection (A4). Labels are explained in `product-scope.md`. Updated on 2026-12-27 with decisions R1–R7 (`../DECISIONS.md`).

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
 → code: check labels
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
- The model is told not to write case names or citations itself. The app adds them from the database.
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
| **Whether the number is reliable** | **No. This is the gap** |

### Known unreliable numbers

| Judgment | Effect on a citation | Stored warning |
|---|---|---|
| `2019_14_781_817` | Names the parent paragraph: less precise | No |
| `2023_15_821_840` | Names the parent paragraph: less precise | No |
| `2019_12_768_795` | **Names the wrong paragraph** | No |
| `2022_4_556_588` | **Names the wrong paragraph** | Yes |

- **The existence check and source tracing pass for all four**, so it must not be read as proof that the number is right.
- The stored page range still covers the text in all four (`../ingestion-recheck-plan.md`, section 7).
- These are the *known* cases, not proof that the other 46 have none.

**The design is not decided.** The open questions are in `../DECISIONS.md`. It is approved before Task 1.6 and built before any answer shows a citation (R6).

### Citation check (you write the first version in Task 1.9)

| Check | If it fails |
|---|---|
| 1. Each statement has at least one label | Remove the statement |
| 2. The label was offered in this request | Remove the label |
| 3. Its judgment and paragraph (or page) exist in the database. **Existence only**, see above | Remove the label and log an error |
| 4. Any citation written in the text, such as `2023 INSC 606`, appears in the evidence used | Remove the statement |

- Removing a statement can change how the rest reads, so statements must make sense on their own.
- Check 4 finds citations in known formats. It cannot reliably catch a case *name* written from memory.
- If no statements remain, the result becomes "insufficient evidence".
- The UI says how many statements were removed.
- **The UI wording must be exact:** "Source located", not "Verified". The check proves the paragraph exists and was used. It does not prove that the paragraph supports the statement. That is the Phase 3 check.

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

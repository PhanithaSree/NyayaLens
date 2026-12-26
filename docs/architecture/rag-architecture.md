# RAG architecture

Status: **approved** by the user on 2026-12-26, with changes to the database (A1) and judgment selection (A4). Labels are explained in `product-scope.md`.

## 1. From question to answer (MVP)

```text
question
 → validate length and characters
 → embed locally
 → Chroma: nearest chunks
 → database: load the real text and metadata
 → split chunks back into their paragraphs, remove repeats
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

- Vectors are first saved as checked files (`../task-1.5a-plan.md`). Task 1.5b loads them into ChromaDB.
- Each model has its own Chroma collection, named like its chunk set. Both models give 384 numbers, so our code must check that model and collection match.
- The query must use the same model as the index. The API checks this at startup.
- bge-small's recommended question prefix is applied to questions only.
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

## 6. Citation check (you write the first version in Task 1.9)

| Check | If it fails |
|---|---|
| 1. Each statement has at least one label | Remove the statement |
| 2. The label was offered in this request | Remove the label |
| 3. Its judgment and paragraph (or page) exist in the database | Remove the label and log an error |
| 4. Any citation written in the text, such as `2023 INSC 606`, appears in the evidence used | Remove the statement |

- Removing a statement can change how the rest reads, so statements must make sense on their own.
- Check 4 finds citations in known formats. It cannot reliably catch a case *name* written from memory.
- If no statements remain, the result becomes "insufficient evidence".
- The UI says how many statements were removed.
- **The UI wording must be exact:** "Source located", not "Verified". The check proves the paragraph exists and was used. It does not prove that the paragraph supports the statement. That is the Phase 3 check.

## 7. Phase 2 experiments

Each is compared with the 1.7 baseline on the same questions, and kept only if it helps.

| Order | Technique | Notes for this project |
|---|---|---|
| 1 | BM25 | Compare `rank-bm25` in memory with SQLite's built-in full-text search, which also offers BM25. PostgreSQL's built-in search does not |
| 2 | RRF | You write it first |
| 3 | Filters and exact citations | Used **with** ranking, never as a bare lookup. Ratio's lookup returned unranked results |
| 4 | Cross-encoder | `ms-marco-MiniLM-L6-v2`, 91 MB, Apache-2.0 [Fact]. Rerank about 20 items, probably 1–3 seconds [Estimate] |
| 5 | Query rewriting | Uses the second LLM call; needed for follow-up questions |
| 6 | MMR, multi-query, compression | Lower priority. Compression must select original sentences, never rewrite them |

Not planned: HyDE, which reduced recall in Ratio's test (0.44 to 0.36) [Reported], and LLM summaries inside chunks.

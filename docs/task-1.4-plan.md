# Task 1.4: legal-aware chunking (plan and results)

Status: **done on 2026-12-26.** Results are in section 10. Sections 1–9 are the approved plan, so their chunk counts are estimates. Figures marked [Measured] come from a temporary script outside the project, run on the 50 stored judgments with the models' own tokenizers.

## 1. Why chunk after finding paragraphs?

A paragraph is what we **cite**. A chunk is what we **search**. The court decides the size of a paragraph, but the embedding model has a fixed input limit and silently ignores anything beyond it.

| Judgment text only [Measured] | MiniLM (256 tokens) | bge-small (512 tokens) |
|---|---|---|
| Paragraphs over the limit | 693 of 2,704 (26%) | 257 (10%) |
| Text that search would never see | 37% | 19% |

Very short paragraphs are also a problem: 589 rows have under 64 tokens. "Leave granted." or a heading means little on its own.

## 2. Strategy: paragraph first

1. Use only `judgment` rows. Headnotes, footnotes and editor's text are never chunked.
2. A paragraph that fits becomes one chunk.
3. A row under 64 tokens is joined to the next one, if both fit. A short heading never joins the numbered paragraph above it, because it belongs to the text below.
4. A paragraph that is too long is split (section 5). Its pieces are not mixed with other paragraphs.
5. Never join across an `other` row, such as a judge's name. This keeps separate opinions apart.

| Alternative | Chunks, 256 / 512 [Measured] | Why not |
|---|---|---|
| **Join only short rows (proposed)** | 3,817 / 2,693 | |
| Fill every chunk to the limit | 3,456 / 1,709 | Up to 10 paragraphs in one chunk mixes topics, which can blur search |
| Exactly one paragraph per chunk | 4,179 / 3,137 | About 400 chunks under 40 tokens |
| Fixed size, such as LangChain's splitter | Not measured | Ignores paragraph boundaries, so links to paragraphs must be rebuilt |
| Split where the meaning changes | Not measured | Needs embeddings, which this task excludes |

These counts use an overlap of one eighth of the limit. We cannot yet say which gives the best **search** results. Task 1.7 measures that.

## 3. Chunk size and overlap

**Size:** the model's real limit, including the 2 special tokens it adds. One chunk set per model, so Task 1.7 can compare them fairly.

| Chunk set | Limit | Overlap, at most |
|---|---|---|
| `minilm-256-v1` | 256 | 50 tokens |
| `bge-small-512-v1` | 512 | 64 tokens |

**Overlap:** only between pieces of one split paragraph, and only whole sentences. Whole paragraphs do not overlap, because they already end where the court ended them. With MiniLM, a limit of about 50 tokens gives 72% of the cuts some overlap, against 44% for 32 tokens. With bge-small, 64 gives 86% [Measured]. The rest have none, because the last sentence is longer than the allowance.

**Counting trap:** MiniLM's tokenizer file is set to cut text at 128 tokens. Unless that is turned off, every chunk appears to fit [Measured].

Both tokenizers gave the same count for all 2,704 rows [Measured], but each set still uses its own.

## 4. What is preserved

Nothing is copied into the chunk. It is reached through links, so it cannot go out of step.

| Detail | Where it comes from |
|---|---|
| Paragraph ID, exact characters used | `chunk_paragraphs` |
| Paragraph number, page range, order | `paragraphs`, through the link |
| Title, citation, date, judges, source URL | `judgments`, through `judgment_id` |
| Stable name for ChromaDB later | CNR + chunk set + position. No new column |

**Page limit:** we store the first and last page of each paragraph, not the page of each sentence. For 147 paragraphs covering three or more pages, a piece can show only the paragraph's range. The widest is 16 pages. An exact page would need a change to ingestion, so it is **not** part of this task. We can decide in Task 1.9, when citations are built.

## 5. Long paragraphs

Split at the best place available, in this order:

1. blank lines between blocks, such as before a quotation
2. sentence ends, ignoring legal abbreviations such as "v.", "No." and "Ors."
3. words, only if one sentence is longer than the whole limit (once in our data, with MiniLM)

Pieces are filled up to the limit, but end at a blank line if that leaves them at least half full. The 5,429-word paragraph (no. 14, paragraph 104, PDF pages 82–96) has 6,892 tokens. It becomes about 34 MiniLM pieces or 16 bge-small pieces, all linked to paragraph 104 [Measured].

**Risk:** a piece may contain only a quotation from another case, without the words that introduce it. The link to the full paragraph lets later steps show that context.

## 6. Mapping chunks to paragraphs

The Task 1.2 tables already support this, so no migration is needed.

| Case | Links |
|---|---|
| One paragraph, one chunk | 1 link, covering the whole paragraph |
| Three short paragraphs joined | 3 links, each covering a whole paragraph |
| Paragraph 104 split | One link per piece, such as characters 0–1,150, then 980–2,100 (illustrative) |

**Main safety rule:** a chunk's text must equal its linked paragraph parts joined by blank lines. The code checks this before saving, so a chunk cannot contain text that is not in a citable paragraph.

## 7. Implementation

New package `backend/app/chunking/`:

| File | Job |
|---|---|
| `tokens.py` | Load each model's tokenizer at a fixed version, with cutting turned off |
| `sentences.py` | Find sentence ends in legal text |
| `chunker.py` | The rules above. No database and no internet, so it is easy to test |
| `checks.py` | Checks finished chunks without using the chunker's logic (added after the plan) |
| `pipeline.py` | Read paragraphs, check chunks, save them, continue after a stop |
| `__main__.py` | `python -m app.chunking`, with `--rebuild` and `--delete` |

- Both chunk sets of a judgment are saved together or not at all. Its stage then becomes `chunked`.
- If one judgment fails, its reason is saved and the others continue.
- Existing chunks are replaced only with `--rebuild` or removed with `--delete`.
- **Ingestion code does not change.** It already refuses to re-parse a judgment that has chunks, so `--delete` comes first.
- Also changed: `pyproject.toml`, `README.md` and `docs/`.

**Downloads:** the free `tokenizers` library and its small dependencies (under 25 MB [Estimate]), and two tokenizer files (0.5 MB and 0.7 MB). No model weights.

## 8. Tests and edge cases

| Area | Tests |
|---|---|
| Limit | Exactly at the limit; one token over; the 128-token trap; no chunk over the limit |
| Nothing lost | Every character of judgment text, except spaces at a cut, is in at least one chunk |
| Mapping | Chunk text equals its linked parts; the link and chunk belong to the same judgment |
| Separation | No headnote or `other` text; no joining across opinions or judgments |
| Repeated numbers | Two paragraphs numbered 5 keep separate IDs |
| No numbers | Judgments 15 and 37 still work |
| Short rows | Heading joined to the next paragraph; short last row; heading before a long paragraph |
| Long rows | Long paragraph; one sentence over the limit; overlap never causes an endless loop |
| Sentences | "v.", "No.", "Ors.", initials, "(2019) 5 SCC 1", quotations, "12.1" |
| Repeatable | Two runs give the same chunks; no duplicates after a forced stop |
| Failures | One judgment fails, others continue; nothing half saved |

Then a real run on all 50, the same checks on the stored data, and a look at about 20 chunks by eye, including paragraph 104.

## 9. Not in this task

Embeddings, ChromaDB, retrieval, changes to ingestion, and adding the case name to chunk text (tested in Task 1.7).

## 10. Results

| | `minilm-256-v1` | `bge-small-512-v1` |
|---|---|---|
| Chunks | 3,996 | 2,743 |
| Links to paragraphs | 4,338 | 3,167 |
| Largest chunk, in tokens | 256 | 512 |
| Median chunk, in tokens | 180 | 197 |
| Chunks under 40 tokens | 126 | 66 |
| Pieces of the 5,429-word paragraph | 37 | 18 |

| Check on the stored data | Result |
|---|---|
| Judgments chunked / failed | 50 / 0 |
| Chunks over the limit | 0 |
| Judgment characters missing from all chunks | 0 of 2,425,698, not counting spaces |
| Chunks that differ from their linked text | 0 |
| Chunks with headnotes, or mixing opinions or judgments | 0 |
| Stopped by force, then run again | Continued, with no duplicates |
| Rebuilt, and deleted then created again | Same fingerprint each time |
| Judgments and paragraphs before and after | Unchanged |
| Backend tests | 156 of 156 pass |

The stored data was checked by a separate script that uses none of the chunking code.

**Found by reading chunks, not by tests:** at first, 26 headings joined the paragraph above them. The rule in section 2 was corrected, a test was added, and all chunks were rebuilt.

### Known limits

- **Some tiny chunks remain,** such as a heading directly before a long paragraph, or a last line like "The appeals are allowed accordingly." They may add noise to search. Task 1.7 can measure this.
- **A piece may be only a quotation** from another case, without its introduction.
- **A piece shows its paragraph's page range,** not its exact page.
- **21 tokens are unknown to the models,** mostly words touching a rare bracket mark. The text is stored correctly, but search cannot read those words.
- Chunk quality for search is not measured yet.

**When a rule changes,** raise the version in the chunk set name, such as `minilm-256-v2`, so old and new chunks are never confused.

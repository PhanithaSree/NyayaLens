# Task 1.5a: embeddings

> **History:** ChromaDB, named here as the vector store, was rejected on 2026-12-27. The MVP uses NumPy exact search; see [R1](DECISIONS.md#architecture-decisions-confirmed-by-the-user-on-2026-12-27).
>
> **Update, 2026-12-27:** the search and bge-small's question prefix, described below as not started or not implemented, were built in Task 1.5b step 3; see [N1–N7](DECISIONS.md#search-design-approved-by-the-user-on-2026-12-27-task-15b-step-3). The search is not yet connected to the API. The text below stays as it was when Task 1.5a was completed.

Status: **completed and approved by the user on 2026-12-26.** All checks E1–E11 pass. ChromaDB and search are Task 1.5b and have not been started.

An embedding turns a text into 384 numbers that represent its meaning, so that search can find texts with a similar meaning. It finds candidates; it does not prove that a text answers a question.

## 1. Design

```text
chunks (SQLite, read-only)
 → tokenize; the count must equal the stored count and fit the limit
 → ONNX model, at most 2,048 tokens per batch
 → pool (one vector per text) → scale to length 1
 → data/embeddings/<chunk set>/<CNR>.npz
```

| | `minilm-256-v1` | `bge-small-512-v1` |
|---|---|---|
| Model | `sentence-transformers/all-MiniLM-L6-v2` | `BAAI/bge-small-en-v1.5` |
| Version | `1110a243fdf4706b3f48f1d95db1a4f5529b4d41` | `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a` |
| License | Apache-2.0 | MIT |
| Token limit | 256 | 512 |
| Pooling | Average of all tokens | First token |

- **One file per judgment** holds chunk positions, a SHA-256 of each chunk's text, the vectors, and a fingerprint of the model.
- **Way back to the source:** CNR + chunk set + position → `chunks` → `chunk_paragraphs` → `paragraphs` → page and paragraph number. No legal text or case detail is copied.
- **A file is used only if** it has the right model fingerprint and every text checksum matches. Otherwise it is made again.
- **Safe to stop:** a file gets its final name only when it is complete. `manifest.json` is written only when the whole set is complete.

**Command** (from `backend/`): `python -m app.embedding CHUNK_SET [--check | --rebuild]`. One model per run, so its memory is freed at the end.

## 2. Results

| | MiniLM | bge-small |
|---|---|---|
| Vectors / chunks | 3,996 / 3,996 | 2,743 / 2,743 |
| Judgments | 50 | 50 |
| Final run | 3,673 vectors in 227 s (16 per second) | 2,058 vectors in 332 s (6 per second) |
| Whole set in one go [Estimate] | About 4 minutes | About 7 minutes |
| Peak RAM (working set) | 259 MB | 313 MB |
| Peak reserved memory (can include swap) | 484 MB | 576 MB |
| Size on disk | 7.2 MB | 5.0 MB |

Each set was made in two runs, because each was stopped once and resumed.

| # | Check | MiniLM | bge-small |
|---|---|---|---|
| E1 | Exactly one vector per chunk; text checksums match | 0 missing, 0 extra | 0 missing, 0 extra |
| E2 | Token count differs from the stored one, or over the limit | 0 (largest 256) | 0 (largest 512) |
| E3 | Wrong size, invalid number, or length not 1 | 0 | 0 |
| E4 | Alone or in a batch, lowest similarity (20 chosen and 60 random chunks) | 0.9999998 | 0.9999998 |
| E5 | Same as official Sentence Transformers, lowest similarity (20 chunks, shortest to longest) | 0.9999999 | 0.9999999 |
| E6 | Stopped by force, then resumed | 6 finished files kept unchanged, 44 added | 13 kept unchanged, 37 added |
| E7 | Second run | 50 skipped, files unchanged | 50 skipped, files unchanged |
| E8 | One text changed in a copy of the database | That judgment reported as outdated | Same |
| E9 | Main database | Same SHA-256 before and after | Same |
| E10 | Peak RAM limit (400 and 800 MB) | Pass | Pass |
| E11 | Tests | 240 of 240 pass: 203 existing, 37 new | |

- **E1–E3 and E5** were checked by a separate script that uses none of the embedding code.
- **E4 and E5 can fail:** counting padding lowered the similarity to 0.20 (MiniLM) and 0.51 (bge-small), and the wrong pooling to at most 0.47 and 0.98. The limits are 0.9999 and 0.999.
- **E10:** the plan did not say which memory figure the limits meant. They are read as RAM. MiniLM's reserved memory is above 400 MB.
- **Protected files:** 387 checksums (main database, backup, PDFs, tokenizers, existing code, migrations) are unchanged. All 50 judgments, 5,382 paragraphs, 6,739 chunks and 7,505 links equal the backup.

## 3. Known limits

- **Search quality is not measured.** These checks show that the vectors are correct, not that search is good (Tasks 1.6 and 1.7).
- **bge-small's question prefix** is not implemented yet. It belongs to search (Task 1.5b).
- **MiniLM gives almost the same vector** to three pairs of texts that differ only in capitals or spaces, such as "Leave granted." and "Leave Granted."
- **Unreliable paragraph numbers:** 27 MiniLM and 14 bge-small chunks touch the known problem paragraphs. Decision I6 still applies before any source is shown.
- **After a chunking change,** run the command again. ChromaDB must then be refilled as well.

# Data ingestion

Status: **approved** by the user on 2026-12-26, with changes to the database (A1) and judgment selection (A4). Labels are explained in `product-scope.md`.

## 1. Pipeline

```mermaid
flowchart LR
  M[Metadata files] --> S[Select judgments]
  S --> D[Download PDF<br/>record checksum]
  D --> P[Extract text by page]
  P --> C[Remove headers<br/>separate headnote]
  C --> N[Find paragraphs]
  N --> Q{Quality checks}
  Q -->|pass| K[Chunk]
  Q -->|fail| X[Mark failed with reason]
  K --> E[Embed and index]
```

It runs as a command on your computer, one stage at a time. Each judgment has a status, so the command can stop and continue. Re-running never creates duplicates.

`selected → downloaded → parsed → chunked → indexed`, or `failed` with a reason and the stage.

## 2. Corpus

| Item | Plan |
|---|---|
| Source | Indian Supreme Court Judgments dataset, CC-BY-4.0, public [Fact] |
| Years | Decided 2019–2025. Numbered paragraphs found in 82% of that sample, and in 8 of 84 older PDFs [Fact] |
| **Initial MVP dataset** | The **50** existing judgments, chosen in Task 1.3 (`../task-1.3-plan.md`). First meant only to validate the pipeline; made the MVP corpus by decision A4 |
| **Validation datasets** | **80** and **22** other judgments, used only to test ingestion, in separate databases. **Not part of the MVP** (`../extended-validation-plan.md`, `../ingestion-recheck-plan.md`) |
| **Future expansion** | About **500** judgments may be considered later, only after the MVP is evaluated and with the user's approval. Not a requirement |
| Download | About 175 MB for 500 [Estimate], if the expansion is approved. We download single PDFs, not yearly archives |

### Stratified selection (future expansion only)

**Not used for the 50 MVP judgments, and not approved yet.** The 50 do not set the topic mix of a larger corpus.

If the expansion is approved, about 500 judgments would be chosen so that each group, or *stratum*, is represented on purpose rather than by luck.

| Stratum | Source | Reliability |
|---|---|---|
| Decision year, 2019–2025 | Metadata | Present in every row [Fact] |
| Outcome | Metadata | Missing in 2.5% [Fact] |
| Legal domain | **Not in the metadata.** We infer it from the headnotes | Must be checked by hand on a sample |

**Candidate domains:** criminal, constitutional, civil procedure and property, commercial and arbitration, tax, service and employment, family, and others we find.

**Steps**

1. Agree how to find the domains, starting from the metadata we already have. The earlier idea of downloading up to 1,000 PDFs was rejected by the user on 2026-12-26.
2. Infer each domain with simple written rules. Record it as *inferred*, with the rule version. Unclear ones stay `unclassified`.
3. Count what is really available in each domain.
4. Propose a final distribution using those counts and the topics planned for the evaluation questions. **You approve it before the 500 are downloaded or indexed.**
5. Select at random within each group with a recorded seed, so the same sample can be made again.

Headnotes may guide *selection*, never evidence. A manifest records CNR, dataset path, source URL, checksum, year, inferred domain and reason for selection.

**Bias to state openly:** reported judgments only, recent years, and judgments chosen by us. Results will not represent all Indian case law.

## 3. Database tables

**Built in Task 1.2** (code: `backend/app/db/models.py`)

| Table | Main contents |
|---|---|
| `judgments` | Our ID, **CNR (unique)**, dataset path, title, neutral and SCR citations, decision date, outcome, judges as listed, source URL, license, checksum |
| `ingestion_status` | One row per judgment: stage, failed step, error, attempts |
| `paragraphs` | Judgment, position, paragraph number **or empty**, PDF page start and end, section type, original text |
| `chunks` | Judgment, chunk set (model and chunking version), position, text, token count |
| `chunk_paragraphs` | Which paragraphs each chunk covers, and which characters of each |

```mermaid
erDiagram
  judgments ||--o| ingestion_status : "has"
  judgments ||--o{ paragraphs : "contains"
  judgments ||--o{ chunks : "is split into"
  chunks ||--o{ chunk_paragraphs : "covers"
  paragraphs ||--o{ chunk_paragraphs : "appears in"
```

**Added when a task needs them:** `research_runs` (one row per question; see `system-design.md`, section 9), `llm_cache`, `llm_usage`, and possibly `ingestion_runs`.

- **Deletion:** removing a judgment removes everything under it. Removing chunks keeps the paragraphs. A paragraph cannot be removed while a chunk points to it.
- **Not enforced by the database:** that a chunk and its linked paragraph belong to the *same* judgment, and that every judgment has a status row and every chunk at least one link. The code that writes them must check this (Tasks 1.3 and 1.4).
- **Migrations** run with foreign keys off, because SQLite changes a table by copying and dropping it. In our test, the same change with them on deleted the dependent paragraphs. All keys are checked at the end of each migration.
- **Unique key:** CNR. It is present in every row and unique across all 38,439 judgments [Fact, checked in this task]. Neutral citations cannot be used, because 96 are shared by more than one document [Fact].
- **Year:** taken from the decision date. 5,181 rows are repeats stored under a second year [Fact].
- **Judge:** shown as "judge listed in the source", because the list can be incomplete [Fact].
- **Deleting or replacing data** needs an explicit command.

## 4. Paragraph rules

1. A number is stored only if it is found in the text **and** fits the sequence. We never invent or fill in a number.
2. If numbering is not found, the text is stored in page order with an empty number. The citation then reads "PDF page 12 (paragraph number not detected)". PDF pages are counted from 1 and can differ from the printed page.
3. Section types are `judgment`, `headnote` and `other`. Only `judgment` is searched or cited.
4. If the start of the judgment cannot be found reliably, the file is marked failed for review. Guessing could present a headnote as the court's words.
5. Editor's text after the judgment, such as "Headnotes prepared by", is stored as `other`. All 50 files in the Task 1.3 sample end with an editor's line [Fact].
6. Numbering may restart only at a new opinion or order. The same number can then appear twice in one judgment (7 of the 50 [Fact]), so a citation also needs the page or the judge.
7. A quotation, and any number inside it, stays with the paragraph that quotes it.
8. Short headings are stored as `judgment` without a number. Footnotes, judge names and contents lists are stored as `other`.

The parser uses the position and size of each line, not only its words. That is how it tells a paragraph number from a number in a quotation.

**Quality checks:** text on every page, enough words per page, few unreadable characters, numbers in order, title matching the metadata. The report shows how many passed, failed and lack paragraph numbers.

Results for the first 50 are in `../task-1.3-plan.md`, section 6. OCR is not needed, because every sampled PDF had text [Fact]. It is added with uploads in Phase 5, which may include scans.

## 5. Attribution

Each judgment shows the dataset, its CC-BY-4.0 license and the eSCR source. The README repeats this. The PDFs and extracted text stay out of GitHub, and a script lets others download them.

## 6. Acts: revised plan

**The original plan was to ingest Acts from India Code. That cannot be automated without written permission** [Fact].

| When | Action |
|---|---|
| **MVP** | Show official links only, in a small list that you check by hand in a browser. Provisions appear only as quoted by the court |
| **Now, in parallel** | You request written permission or API Setu access from the Legislative Department. I can draft the letter |
| **Start of Phase 3** | Choose a source from the table below. If none is permitted, Acts stay as links and mapping is reduced |

| Possible source | What we found | Verdict |
|---|---|---|
| India Code, with permission | Section-level records for major Acts | **Preferred** |
| India Code, a few PDFs downloaded by hand | Policy allows personal, non-commercial downloading | Possible for local use only. Not for GitHub or a public site |
| [Ministry of Home Affairs](https://www.mha.gov.in/en/commoncontent/new-criminal-laws) | Search results show the new criminal-law PDFs there. We could not find its reuse policy | Check its terms by hand first |
| [e-Gazette](https://egazette.gov.in/Aboutus.aspx) | Official publication. Reuse terms not confirmed | Check first |
| [PRS Legislative Research](https://prsindia.org/) | Its site footer states CC BY 4.0. Whether that covers copies of Acts is unclear | Check first |
| [nyaya-statute-db](https://huggingface.co/datasets/NyayaLabs98/nyaya-statute-db) | BNS, BNSS, BSA and mapping tables. Its card says it was collected from India Code, partly by API | **Do not use.** Its "public domain" label is the author's view and does not replace permission |

The Copyright Act copy we read allows reproducing an Act only *together with commentary or other original matter*. Whether our app qualifies is a legal question we cannot settle ourselves.

**Mapping records (Phase 3)** hold: old provision, new provision, relation (`exact`, `partial`, `none`, `uncertain`), source, effective date and who checked it. A mapping without a source is not shown.

## 7. Updates (Phase 5)

The dataset's maintainers state updates twice a month [Fact]. We compare CNR and checksum, add new files, and keep old versions. The UI will say "last updated on …", never "real time".

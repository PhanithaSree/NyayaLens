# Data ingestion

Status: **approved** by the user on 2026-12-26, with changes to the database (A1) and judgment selection (A4). Labels are explained in `product-scope.md`. Section 8 was added on 2026-12-27 (`../DECISIONS.md`, CS1–CS24).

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
2. If numbering is not found, the text is stored in page order with an empty number. The citation then reads "PDF page 12 (paragraph number not detected)". PDF pages are counted from 1 and can differ from the printed page. A number that *was* found is still not shown to users until a human has checked it (section 8).
3. Section types are `judgment`, `headnote` and `other`. Only `judgment` is searched or cited.
4. If the start of the judgment cannot be found reliably, the file is marked failed for review. Guessing could present a headnote as the court's words.
5. Editor's text after the judgment, such as "Headnotes prepared by", is stored as `other`. All 50 files in the Task 1.3 sample end with an editor's line [Fact].
6. Numbering may restart only at a new opinion or order. The same number can then appear twice in one judgment (7 of the 50 [Fact]), so a citation needs the page **and** the opinion or part (CS6).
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

## 8. Paragraph and opinion review

**The review list is built** (citation-safety step 2; `../DECISIONS.md`, CS1–CS11 and CS19–CS24). Opinion parts and screening are not. The ingestion rules stay frozen (I5): a review never changes stored text or numbers. It only decides whether a number may be shown. The statuses are explained in `rag-architecture.md`, section 6.

### The review list

`backend/app/citation/reviews/<CNR>.json`, one file per reviewed judgment, in Git. A judgment without a file is normal: its paragraphs are `not_checked`.

| Level | Fields |
|---|---|
| File | `format_version`, `cnr`, `paragraphs`, `parts` (must stay empty until step 3) |
| Paragraph | `position`, `reviews` (the history, oldest first; only the newest counts) |
| Review | `review` (1, 2, 3…), `status`, `detected_number`, `text_sha256`, `pdf_sha256`, `opening` (first 60 characters), `reason`, `set_by`, `set_on` |

- **`set_by`** is `project owner`, `claude` or `screening`, never a name or email address. Only the project owner may set `checked`, `less_precise` or `wrong`.
- **To correct a review, add a new one.** Never edit or delete an old one.
- **A file with a mistake is refused as a whole:** invalid JSON, a repeated key, two entries for one paragraph, an unknown status or field, a forbidden change of status, or a logged review that was edited or deleted. Other judgments keep working.
- **Planned for step 3:** each opinion part gets a first position and the same kind of history, with type, author and majority status (`majority`, `separate`, `dissenting` or `unclear`).

### The invalidation log

`reviews/invalidations.jsonl`, in Git. When the text, PDF, detected number or opening words of a review no longer match the source, the code adds one line and that review is never valid again. The code only adds lines. Several requests and programs can write at the same time: they take turns through a lock file, `invalidations.lock`, which is not in Git.

| Situation | Number hidden | Logged |
|---|---|---|
| Text, PDF, number or opening differs; or the paragraph is gone | Yes | Yes |
| PDF missing or unreadable | Yes, until the same file is back | No |
| The whole judgment is missing from the database | Yes | No, nothing was compared |
| The log is missing, damaged or cannot be written | **All** numbers, until the next start | – |

### The command

Run this from `backend/` **after every ingestion**, and before committing a review:

```powershell
.venv\Scripts\python -m app.citation check
```

It compares every review with the database and the PDFs, and adds a line to the log for each one that no longer matches. It ends with 0 (no problems), 1 (problems found) or 2 (it could not run). Stop the app before replacing PDFs, because a half-copied file looks like a different one.

### To review in step 4: 5 paragraph records in 4 judgments

*Position* is our stored order in the judgment, not the printed number. The last column is a **suspicion**; all five are recorded as `flagged` in the review list, set by Claude, until a human compared them with the PDF.

| # | Judgment | CNR | Position | Stored number | PDF pages | Also contains | Suspected |
|---|---|---|---|---|---|---|---|
| 1 | `2019_12_768_795` | `ESCR010001792019` | 40 | 3.5.2 | 9–10 | 3.5.3, 3.5.4, 3.5.5 | Wrong |
| 2 | `2022_4_556_588` | `ESCR010003892022` | 34 | 6 | 6–10 | 7 | Wrong |
| 3 | `2019_14_781_817` | `ESCR010003202019` | 52 | 8 | 6–10 | 8.1–8.5 | Less precise |
| 4 | `2023_15_821_840` | `ESCR010007912023` | 86 | 23 | 16–17 | 23.1–23.3 | Less precise |
| 5 | `2023_15_821_840` | `ESCR010007912023` | 94 | 30 | 19–20 | 30.1, 30.2 | Less precise |

### To review in step 4: 15 opinions or parts in 7 judgments

In these judgments the numbering restarts, so 182 numbers appear more than once within a judgment (366 paragraphs). For each part, a human confirms the start, the author or type, and the majority status. No majority status is suggested here.

| Judgment | CNR | Part | Positions | Starts on PDF page |
|---|---|---|---|---|
| `2019_13_605_633` | `ESCR010002412019` | A. S. Bopanna J. | 40–54 | 7 |
| | | R. Banumathi J. | 56–83 | 17 |
| `2019_15_223_257` | `ESCR010003522019` | Sanjiv Khanna J. | 57–78 | 13 |
| | | Deepak Gupta J. | 80–91 | 31 |
| `2019_18_1007_1077` | `ESCR010004452019` | R. F. Nariman J. | 86–110 | 17 |
| | | Sanjiv Khanna J. | 112–151 | 50 |
| `2021_5_458_558` | `ESCR010002732021` | R. F. Nariman J. | 83–162 | 17 |
| | | K. M. Joseph J. | 164–195 | 77 |
| `2022_10_660_826` | `ESCR010005902022` | Dr. Dhananjaya Y Chandrachud J. | 88–357 | 18 |
| | | Sanjiv Khanna J. | 359–420 | 127 |
| `2024_11_1042_1063` | `ESCR010006892024` | Dr Dhananjaya Y Chandrachud CJI | 32–73 | 3 |
| | | "Order" in another petition | 75–88 | 19 |
| `2025_5_1854_1890` | `ESCR010007532025` | Sudhanshu Dhulia J. | 42–71 | 5 |
| | | Ahsanuddin Amanullah J. | 74–120 | 17 |
| | | Joint "Order" | 122–124 | 37 |

Task 1.6 adds more reviews: every paragraph chosen for it is compared with its PDF.

## 9. Automatic number checks (Phase A, report only)

Code: `backend/app/numbering/`. Decisions: `../DECISIONS.md`, V1–V6. The parser *finds* numbers; the Validator looks for a reason to *doubt* each one. It is not connected to `decide()`, the API or the database, so no number is shown because of it.

### How it works

1. **`lines.py`** finds the printed lines of each stored paragraph again, by spelling its text out of the PDF's lines. If the text does not fit exactly, there is no match and the number is withheld.
2. **`rules.py`** runs nine rules on every number. One reason is enough to withhold it.
3. **`report.py`** writes a JSON file to `data/reports/numbering/`: numbers, positions, pages and reasons, but no judgment text. It never replaces an earlier report.

| # | Reason | The number is withheld when |
|---|---|---|
| 1 | `not_aligned` | the paragraph's text could not be matched to the PDF, or the PDF is missing or another file |
| 2 | `unreadable_page` | the paragraph touches a page with content we cannot read |
| 3 | `number_not_printed` | its first line does not start with this number |
| 4 | `sequence_gap` | the numbers jump, such as 5 to 7. Both sides are withheld |
| 5 | `bad_restart` | numbering begins, or begins again, at another number than 1 |
| 6 | `parent_missing` | 4.1 is stored but 4 is not |
| 7 | `number_inside` | a line inside starts with the same number, the next one or the first child |
| 8 | `number_in_margin` | a line inside starts with any number printed exactly like the court's own |
| 9 | `number_repeated` | the same number is used twice in the judgment (until opinion parts exist) |

```powershell
.venv\Scripts\python -m app.numbering                         # The 50 MVP judgments
.venv\Scripts\python -m app.numbering --dataset validation80  # Or recheck22, old_parser80
```

It ends with 0, 1 (a known case passed, or a PDF problem) or 2 (it could not run). `old_parser80` ends with 1 on purpose: 12 known false numbers pass.

### Results of rules version 1 (2026-12-27)

These judgments were also used to design the rules, so **this is not an independent accuracy measurement**. Phase B is needed for that.

| | MVP 50 | 80 set | 22 set |
|---|---|---|---|
| Judgments with text | 50 | 78 | 20 |
| Detected numbers | 2,462 | 4,371 | 1,056 |
| `validated` | 2,024 (82.2%) | 3,364 (77.0%) | 904 (85.6%) |
| Withheld only because the number is repeated | 346 | 882 | 101 |
| Withheld for another reason | 92 (3.7%) | 125 (2.9%) | 51 (4.8%) |
| Paragraphs without a number | 242 | 434 | 55 |
| Paragraphs matched to their lines (target 99.5%) | 2,704 of 2,704 | 4,798 of 4,805 (99.85%) | 1,110 of 1,111 (99.91%) |

The 8 unmatched paragraphs have no number, so no number was withheld for that reason.

| Known cases (`docs/numbering-expected.json`) | Withheld | |
|---|---|---|
| Paragraphs that hold missed numbers, in the MVP | 5 of 5 | The missed number is named each time |
| The same, in the 80 and 22 sets | 16 of 16 | The missed number is named each time |
| False numbers of the earlier parser | **15 of 19** | 4 of the 15 only because the number is repeated. The other 4 pass: 7–10 in `2024_1_281_305`, rows of a table |
| Separate false-number candidates, all confirmed on the page | **2 of 10** | 8 pass: 2 in `2019_10_381_530` (a list heading), 1–7 in `2024_1_743_908` (a contents table) |

**Compared with the locked answers** (current parser, viewed pages only): 994 correct numbers validated, 0 wrong numbers validated, 134 correct numbers withheld, 101 of them because of a repeated number (alone or with another reason). 0 wrong is weak evidence here: the current parser has no known false number on those pages.

### Limits

- **A false number that fits the sequence passes** if nothing in its own paragraph looks suspicious.
- Parser and Validator read the same PDF text. A mistake in reading the PDF is invisible to both.
- Roman numerals, letters and numbers in the middle of a line are not checked.
- It cannot tell a quoted "8.1" from the court's own, so it withholds both.
- A right number is often withheld: quoted statutes, numbered lists and tables start lines with fitting numbers.

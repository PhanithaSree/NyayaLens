# Task 1.3: PDF text and metadata (plan and results)

Status: **done on 2026-12-26.** Results are in section 6. Sections 1–5 are the approved plan, corrected where the real files showed something different.

## 1. Scope

| In Task 1.3 | Not in Task 1.3 |
|---|---|
| Download the 50 PDFs listed below | The 500-judgment corpus, or any other PDF |
| Extract text page by page | Choosing the legal topic mix (just before Task 1.5) |
| Clean page headers and margin letters | Extended validation on 50–100 more judgments (separate stage) |
| Separate the headnote and the editor's closing text | Chunking (Task 1.4) |
| Find paragraphs and their numbers | Embeddings and ChromaDB (Task 1.5) |
| Save metadata and source details | OCR |
| Quality checks, failure handling, resuming | |

## 2. Workflow

```mermaid
flowchart LR
  A[Approved list<br/>of 50] --> B[Read metadata<br/>selected]
  B --> C[Download PDF<br/>check size and checksum<br/>downloaded]
  C --> D[Extract text<br/>by page]
  D --> E[Clean page<br/>headers]
  E --> F[Separate headnote,<br/>judgment, closing text]
  F --> G[Find<br/>paragraphs]
  G --> H{Quality<br/>checks}
  H -->|pass| I[Save to SQLite<br/>parsed]
  H -->|fail| J[Save the reason<br/>failed]
```

- The command downloads only what is in `docs/ingestion-sample.csv`. It has no option to fetch a whole year.
- Each judgment is saved completely or not at all. Running the command again continues, and creates no duplicates.
- A download whose size or MD5 differs from the approved list is rejected. We also store our own SHA-256.
- One failed judgment does not stop the others.

## 3. Rules learned from the sample files

| Finding | Rule |
|---|---|
| The judgment starts in four ways (table in section 5) | Recognise all four. If none is found, mark the file failed; never guess |
| "ORDER" can also appear inside a judgment | Only a heading in the right position counts as the start |
| All 50 files end with an editor's line, such as "Headnotes prepared by" or "Nidhi Jain Appeal allowed." | Store it as `other`, never as the court's words |
| Separate opinions, orders and quoted lists restart at 1 | A restart is accepted only at a new opinion or order. Otherwise the number is left empty |
| Some paragraphs have no number | Keep the text and leave the number empty |
| One page (number 26, page 17) has only its header as text | Report pages with too little text for a manual look |

## 4. Files, downloads and tests

**Files:** `backend/app/ingestion/{__init__,__main__,source,pdf_text,parser,quality,pipeline}.py`, `backend/tests/test_ingestion.py`; changes to `config.py`, `.env.example`, `pyproject.toml`, `README.md` and `docs/`.

| Planned download | Size |
|---|---|
| 50 PDFs | 20.4 MB, exact |
| Metadata files for 2019–2025 | 6.5 MB |
| `pypdfium2` and `pyarrow` | About 35 MB |

Only the two libraries were downloaded. The PDFs and metadata were already on this computer from Task 0.4, so we checked and copied them.

**Tests**

1. Compare `pypdfium2` with `pypdf` on the sample first (decision A2). If it does badly, stop and report.
2. Parser tests with short made-up text for each rule above.
3. Pipeline tests with a temporary database: running twice, stopping midway, damaged PDF, failed download, wrong checksum. No internet needed.
4. Real run on the 50, reporting how many passed, failed or lack paragraph numbers.
5. Compare 20 of the 50 with their PDFs by hand, covering all four start styles.

## 5. The 50 judgments

`docs/ingestion-sample.csv` is the exact list. It adds CNR, decision date, neutral citation, outcome, size in bytes and expected MD5.

- **Years:** 7 each, except 8 for 2023, when the layout changed.
- **Total:** 20,412,773 bytes and 1,639 pages.
- **Sizes:** read from the source on 2026-12-26 without downloading the PDFs.

| Start | How the court's text begins | Count |
|---|---|---|
| A | "The Judgment(s) of the Court was/were delivered by" | 26 |
| B | "The Order of the Court was passed/delivered by" | 4 |
| C | Newer layout, heading "Judgment" | 16 |
| D | Newer layout, heading "Order" | 4 |

**How they were chosen:** from 96 PDFs for 2019–2025, sampled in Task 0.4 and still in a temporary folder outside the project. That let us choose by real layout. The features were found by script, and the unusual files were checked by reading parts of their text.

**Limits:** we picked difficult files on purpose and have already seen them. Results show whether the parser handles known problems, not how well it will do on all judgments. The later validation on unseen judgments measures that.

| No. | Judgment (link opens the source PDF) | Pages | Size | Start | Why selected |
|---|---|---|---|---|---|
| 1 | [Md. Allauddin Khan v. The State Of Bihar & Ors.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2019/english/2019_5_876_880_EN.pdf) | 5 | 155 KB | A | Short, simple case (5 pages). The baseline for the older layout |
| 2 | [Kanna Timma Kanaji Madiwal (D) Through Lrs. v. Ramachandra Tim…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2019/english/2019_12_768_795_EN.pdf) | 28 | 441 KB | A | Numbered headnote (1.1, 1.2) that must not be mistaken for judgment paragraphs |
| 3 | [ONGC Labour Union v. ONGC Dehradun & Ors.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2019/english/2019_13_458_469_EN.pdf) | 12 | 431 KB | A | Sub-numbered paragraphs (5.1, 6.4), and the outcome is missing from the metadata |
| 4 | [Ambalal Sarabhai Enterprises Ltd. v. K. S. Infraspace LLP & An…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2019/english/2019_13_605_633_EN.pdf) | 29 | 522 KB | A | "The Judgments of the Court were delivered": two opinions, so numbering restarts |
| 5 | [Dr. Tanvi Behl v. Shrey Goel & Ors.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2019/english/2019_14_781_817_EN.pdf) | 37 | 626 KB | B | "The Order of the Court was passed by", with sub-numbers down to 11.2.1 |
| 6 | [Nevada Properties Private Limited Through Its Director v. Stat…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2019/english/2019_15_223_257_EN.pdf) | 35 | 396 KB | A | Second judge's separate opinion on page 31 restarts numbering |
| 7 | [Manoharan v. State By Inspector Of Police, Variety Hall Police…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2019/english/2019_18_1007_1077_EN.pdf) | 71 | 787 KB | A | Long (71 pages). The headnote itself names judges and has numbered points; separate opinion on page 50 |
| 8 | [Today Merchandise Pvt Ltd & v. Anil Kumar Luthra](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2020/english/2020_4_471_475_EN.pdf) | 5 | 127 KB | A | Short (5 pages) with only 8 numbered paragraphs |
| 9 | [Delhi Television Ltd. v. Deputy Commissioner Of Income Tax](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2020/english/2020_7_649_673_EN.pdf) | 25 | 549 KB | A | Clean run of 44 paragraphs, with footnotes. A control case |
| 10 | [Vinay Sharma v. Union Of India And Others](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2020/english/2020_10_393_409_EN.pdf) | 17 | 201 KB | B | "The Order of the Court was delivered by", with quoted numbers and dates at line starts |
| 11 | [Pyare Lal v. State Of Haryana](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2020/english/2020_6_249_271_EN.pdf) | 23 | 100 KB | B | "The Order of the Court was passed by"; many quoted paragraphs carry other cases' numbers |
| 12 | [Skill Lotto Solutions Pvt. Ltd. v. Union Of India & Ors.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2020/english/2020_13_151_197_EN.pdf) | 47 | 595 KB | A | Long run of 83 paragraphs (47 pages) after a numbered headnote |
| 13 | [D. Raghu And Others v. R. Basaveswarudu And Others Etc.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2020/english/2020_5_74_175_EN.pdf) | 102 | 1,013 KB | A | 102 pages, with quoted lists that restart at 1 inside the judgment |
| 14 | [Chebrolu Leela Prasad Rao & Ors. v. State Of A.P. & Ors.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2020/english/2020_6_28_162_EN.pdf) | 135 | 417 KB | A | 135 pages and about 154 paragraphs. The longest numbering run |
| 15 | [UMC Technologies Private Ltd. v. Food Corporation Of India & A…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2021/english/2021_4_396_396_EN.pdf) | 1 | 106 KB | B | One page, no headnote and no paragraph numbers |
| 16 | [Geeta Gupta v. Ramesh Chandra Dwivedi & Ors.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2021/english/2021_9_73_80_EN.pdf) | 8 | 150 KB | A | Short (8 pages) with a clean run of 18. A control case |
| 17 | [Anant Raj Ltd. (Formerly M/S. Anant Raj Industries Ltd.) v. St…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2021/english/2021_6_1021_1039_EN.pdf) | 19 | 234 KB | A | Clean run of 46 paragraphs. A control case |
| 18 | [Bharat Sanchar Nigam Ltd. & Anr. v. M/S Nortel Networks India…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2021/english/2021_2_644_676_EN.pdf) | 33 | 673 KB | A | Many footnotes that start with a number, like paragraphs do |
| 19 | [Kumer Singh v. State Of Rajasthan & Anr](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2021/english/2021_6_539_561_EN.pdf) | 23 | 451 KB | A | Table on the last page has rows numbered from 1 |
| 20 | [The State Of Madhya Pradesh & Ors. v. Pujari Utthan Avam Kalya…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2021/english/2021_7_685_709_EN.pdf) | 25 | 412 KB | A | Numbered headnote, and many quoted numbered passages |
| 21 | [Union Of India v. Rajendra N. Shah And Another](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2021/english/2021_5_458_558_EN.pdf) | 101 | 965 KB | A | 101 pages, two opinions, and a long numbered headnote |
| 22 | [Ajaya Kumar Das & Anr v. Divisional Manager & Anr](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2022/english/2022_1_468_472_EN.pdf) | 5 | 157 KB | A | Short (5 pages) with 9 paragraphs |
| 23 | [M/S Bharat Coking Coal Ltd. v. Mahendra Pal Bhatia And Ors.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2022/english/2022_13_287_294_EN.pdf) | 8 | 406 KB | A | Headnote has no "HELD" heading, so that word cannot be relied on |
| 24 | [Venkatesh @ Chandra & Anr. Etc v. State Of Karnataka](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2022/english/2022_4_556_588_EN.pdf) | 33 | 485 KB | A | An "ORDER" heading inside the judgment, where numbering restarts |
| 25 | [Abid-Ul-Islam v. Inder Sain Dua](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2022/english/2022_2_1016_1040_EN.pdf) | 25 | 391 KB | A | Quoted numbers interrupt the paragraph sequence |
| 26 | [Union Of India And Others v. Munshi Ram](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2022/english/2022_10_1135_1162_EN.pdf) | 28 | 849 KB | A | Page 17 has no text except its header; mostly sub-numbered paragraphs (2.1, 3.10) |
| 27 | [M/S. R.K. Industries (Unit-Ii) LLP v. M/S. H.R. Commercials Pr…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2022/english/2022_12_667_719_EN.pdf) | 53 | 486 KB | A | 53 pages, many footnotes, and a quoted list that restarts at 1 |
| 28 | [Oil And Natural Gas Corporation Ltd v. Afcons Gunanusa JV](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2022/english/2022_10_660_826_EN.pdf) | 167 | 2,582 KB | A | Largest file (167 pages): contents list, editor's note before the judgment, two opinions |
| 29 | [GPSK Capital Private Limited (Formerly Known As Mantri Finance…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2023/english/2023_2_737_745_EN.pdf) | 9 | 174 KB | A | A case-number line sits between the judge's name and paragraph 1; no "HELD" heading |
| 30 | [Vinod Kumar & Ors. v. District Magistrate Mau & Ors.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2023/english/2023_10_387_410_EN.pdf) | 24 | 449 KB | A | First paragraph is unnumbered, and an "ORDER" heading is quoted inside |
| 31 | [Derha v. Vishal & Anr.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2023/english/2023_11_937_942_EN.pdf) | 6 | 195 KB | C | Short (6 pages) and clean. The baseline for the newer 2023 layout |
| 32 | [Wazir Khan v. State Of Uttarakhand](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2023/english/2023_11_39_48_EN.pdf) | 10 | 230 KB | D | Newer 2023 layout, but the start heading is "ORDER" |
| 33 | [Nitisha And Others v. Union Of India And Others](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2023/english/2023_15_513_524_EN.pdf) | 12 | 279 KB | C | Table rows numbered from 1, and editor's text after the judgment ends |
| 34 | [M/S North Eastern Chemicals Industries (P) Ltd. & Anr v. M/S A…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2023/english/2023_15_821_840_EN.pdf) | 20 | 306 KB | C | Broken letters in the PDF text ("fi led" for "filed"), and quoted sub-numbers |
| 35 | [Commanding Officer, Railway Protection Special Force, Mumbai v…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2023/english/2023_12_660_681_EN.pdf) | 22 | 287 KB | C | 64 paragraphs in 22 pages, so paragraphs are short |
| 36 | [Munna Pandey v. State Of Bihar](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2023/english/2023_11_1005_1063_EN.pdf) | 59 | 670 KB | C | 59 pages with 79 paragraphs. A long case in the newer 2023 layout |
| 37 | [Tarun Dhameja v. Sunil Dhameja & Anr.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2024/english/2024_12_987_992_EN.pdf) | 6 | 111 KB | D | "Order" with no paragraph numbers; neutral citation missing from the metadata |
| 38 | [Doli Rani Saha v. Union Of India](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2024/english/2024_8_391_400_EN.pdf) | 10 | 135 KB | D | "Order" with 24 clean paragraph numbers. Contrast with the unnumbered one |
| 39 | [M/S S.S. Production And Anr. P1: M/S S. S. Production P2: Tr.…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2024/english/2024_10_2248_2264_EN.pdf) | 17 | 178 KB | C | First paragraph is unnumbered, and the title has several joined party names |
| 40 | [Justice Shailendra Singh & Ors. v. Union Of India & Ors.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2024/english/2024_11_1042_1063_EN.pdf) | 22 | 201 KB | C | Contains a second "Order" on page 19 for another petition, where numbering restarts |
| 41 | [Delhi Race Club (1940) Ltd. & Ors. v. State Of Uttar Pradesh &…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2024/english/2024_8_670_699_EN.pdf) | 30 | 241 KB | C | Quotes a lower court's "ORDER" inside the judgment |
| 42 | [V. Vincent Velankanni v. The Union Of India And Others](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2024/english/2024_10_126_149_EN.pdf) | 24 | 228 KB | C | 58 paragraphs with many footnotes |
| 43 | [Mansoor Saheb (Dead) & Ors. v. Salima (D) By Lrs. & Ors.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2024/english/2024_12_923_946_EN.pdf) | 24 | 325 KB | C | Neutral citation missing from the metadata, and many footnotes |
| 44 | [K. Gopi v. The Sub-Registrar & Ors.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2025/english/2025_5_47_57_EN.pdf) | 11 | 128 KB | C | Clean run of 19 paragraphs. The baseline for the current layout |
| 45 | [Vaneeta Patnaik v. Nirmal Kanti Chakrabarti & Ors.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2025/english/2025_10_253_262_EN.pdf) | 10 | 126 KB | D | "Order" with 36 paragraphs in 10 pages |
| 46 | [Delhi Pollution Control Committee v. Lodhi Property Co. Ltd. E…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2025/english/2025_8_362_394_EN.pdf) | 33 | 275 KB | C | Contents list first, and its numbers look like paragraphs |
| 47 | [Soumen Paul & Ors. v. Shrabani Nayek & Ors.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2025/english/2025_4_651_680_EN.pdf) | 30 | 227 KB | C | Section headings are numbered too, so two number sequences mix |
| 48 | [P. Nallammal v. State By The Inspector Of Police, Vigilance An…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2025/english/2025_5_1854_1890_EN.pdf) | 37 | 267 KB | C | Two full judgments, each under its own "Judgment" heading (pages 5 and 17) |
| 49 | [Ramayana Ispat Pvt. Ltd. And Anr. v. State Of Rajasthan & Ors.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2025/english/2025_4_436_487_EN.pdf) | 52 | 304 KB | C | 52 pages with 70 paragraphs and many bracketed lists like (1) |
| 50 | [M/S U.P. Asbestos Limited v. State Of Rajasthan & Others](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2025/english/2025_9_1419_1489_EN.pdf) | 71 | 372 KB | C | 71 pages with an index, decimal numbers (10.1.1), and no outcome in the metadata |

## 6. Results

### Source files

All 50 PDFs were found locally. Each matched the approved list on size and MD5, so none was downloaded. The list now also holds a SHA-256 for each file, and the command checks it.

### `pypdfium2` test (decision A2): passed

Compared with `pypdf` on the 50 PDFs, over 99.9% of words were the same (561,390 shared, of 561,719 and 561,471). There were no unreadable characters. Plain text took about 6 seconds against 139.

### Real run

| Check | Result |
|---|---|
| Judgments parsed / failed | 50 / 0 |
| Judgments with paragraph numbers | 48. The other two (15 and 37) print none |
| Stored rows | 2,704 judgment, 1,453 headnote, 1,225 other |
| Rows with a paragraph number | 2,462, holding 99.5% of the judgment words |
| Words lost in parsing | None, apart from page headers and margin letters |
| Metadata and SHA-256 compared with the source | 50 of 50 match |
| Stopped by force after 25 seconds, then run again | Continued, with no duplicates |
| Backend tests | 96 of 96 pass |

**Check by eye:** Claude compared 39 page images from 20 judgments with the stored rows, covering all four start styles. No wrong number or boundary was found. This was two pages per judgment at most, not a full reading.

### Warnings (8 judgments)

| No. | Warning | Cause |
|---|---|---|
| 12, 30, 39, 50 | No paragraph 1 | The first paragraph is printed without a number |
| 24 | No paragraph 7 | It is indented like a quotation, so its text is inside paragraph 6 |
| 26 | Page 17 has almost no text | A table with no readable text. **Its content is missing from our data** |
| 15, 37 | No paragraph numbers | None are printed; these will be cited by page |

### Known limits

- **Numbers can repeat within a judgment.** Seven of the 50 contain separate opinions or orders that restart the numbering, giving 182 repeated numbers. A citation such as "paragraph 5" also needs the page or the judge.
- **Some paragraphs are very long.** Quotations stay with the paragraph that quotes them. The median is 111 words, 39 rows have over 1,000, and the longest has 5,429. Chunking must split these.
- Tables become plain text, and footnotes are stored as `other`.
- The case title and list of judges are labelled `headnote`.
- Some source PDFs have missing spaces, such as "petitionfor". We keep them as they are.
- The rules were adjusted on these same 50 files, so this does not show accuracy on other judgments.

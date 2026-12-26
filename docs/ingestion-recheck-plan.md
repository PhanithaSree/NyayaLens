# Ingestion recheck plan: 22 new judgments

Status: **run on 2026-12-26; ingestion rules frozen by the user with known limitations.** No M rule was broken, but M3's unreadable-content warning was not tested. Q4 and Q6 miss. Results are in section 7; sections 1–6 are the plan as approved.

**Question to answer:** do the fixed ingestion rules (commit `f5e10b9`) work on judgments that were not used to write them?

## 1. Selection

| Group | Judgments | Pages | Bytes | Purpose |
|---|---|---|---|---|
| Random | 14 | 273 | 3,565,225 | Ordinary judgments: 2 per year, one from the shorter half and one from the longer half |
| Targeted | 8 | 491 | 4,901,655 | One for each kind of problem we fixed |
| **Total** | **22** | **764** | **8,466,880** | |

- **Drawn from** 5,741 judgments, 2019–2025, using metadata already on this computer.
- **Left out:** the 50 MVP judgments, the 80 validation judgments, 208 PDFs used in earlier research, and any judgment sharing a title or neutral citation with the 130.
- **Fixed random seed:** 20261227. One slot was redrawn (seed 20261228): the first No. 16 was a 5-page order, too short to test separate opinions. Only metadata had been seen.
- No judgment is swapped after its PDF is opened.

| Year | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 |
|---|---|---|---|---|---|---|---|
| Judgments | 3 | 5 | 2 | 2 | 4 | 3 | 3 |

| Pages | 1–5 | 6–10 | 11–20 | 21–50 | 51–100 | Over 100 |
|---|---|---|---|---|---|---|
| Judgments | 2 | 5 | 5 | 6 | 1 | 3 |

**Expected layout:** 16 older and 6 newer, judged by volume (the change came around 2023, volume 11). The real layout, start sentence, tables and separate opinions are only known once the PDFs are opened, so "likely" in the list is a guess from the metadata.

## 2. Candidates

Sizes were read on 2026-12-26 with header-only requests.

| No. | ID | Case | Year | Pages | Bytes | Link | Why |
|---|---|---|---|---|---|---|---|
| 1 | `2019_6_188_193`<br>ESCR010008142019 | Pr. Commissioner of Income Tax Central 2 v. M/S A.A. Estate Pvt. LTD. | 2019 | 6 | 158,419 | [PDF](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2019/english/2019_6_188_193_EN.pdf) | Random draw from the shorter half of 2019 |
| 2 | `2019_5_836_850`<br>ESCR010007842019 | The State of Madhya Pradesh v. Suresh | 2019 | 15 | 215,915 | [PDF](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2019/english/2019_5_836_850_EN.pdf) | Random draw from the longer half of 2019 |
| 3 | `2020_3_986_998`<br>ESCR010002572020 | Life Insurance Corporation of India v. Mukesh Poonamchand Shah | 2020 | 13 | 173,109 | [PDF](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2020/english/2020_3_986_998_EN.pdf) | Random draw from the shorter half of 2020 |
| 4 | `2020_12_279_300`<br>ESCR010000692020 | Shanti Devi Alias Shanti Mishra v. Union of India & Ors. | 2020 | 22 | 242,646 | [PDF](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2020/english/2020_12_279_300_EN.pdf) | Random draw from the longer half of 2020 |
| 5 | `2021_11_1_8`<br>ESCR010005912021 | Gyan Prakash Arya v. M/S Titan Industries Limited | 2021 | 8 | 265,236 | [PDF](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2021/english/2021_11_1_8_EN.pdf) | Random draw from the shorter half of 2021 |
| 6 | `2021_1_1111_1134`<br>ESCR010000542021 | Subodh Kumar v. Shamim Ahmed | 2021 | 24 | 302,356 | [PDF](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2021/english/2021_1_1111_1134_EN.pdf) | Random draw from the longer half of 2021 |
| 7 | `2022_1_998_1005`<br>ESCR010000762022 | M/S Mongia Realty and Buildwell Private Limited v. Manik Sethi | 2022 | 8 | 149,790 | [PDF](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2022/english/2022_1_998_1005_EN.pdf) | Random draw from the shorter half of 2022 |
| 8 | `2022_11_1098_1116`<br>ESCR010006522022 | Registrar of Assurances & Anr. v. Asl Vyapar Private LTD. & Anr | 2022 | 19 | 310,881 | [PDF](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2022/english/2022_11_1098_1116_EN.pdf) | Random draw from the longer half of 2022 |
| 9 | `2023_3_644_648`<br>ESCR010002182023 | Super Diamond Tools & Ors. v. K. Mohan Rao | 2023 | 5 | 206,640 | [PDF](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2023/english/2023_3_644_648_EN.pdf) | Random draw from the shorter half of 2023 |
| 10 | `2023_6_85_134`<br>ESCR010003772023 | Moser Baer Karamchari Union Thr. President Mahesh Chand Sharma v. Union of India and Ors. | 2023 | 50 | 698,059 | [PDF](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2023/english/2023_6_85_134_EN.pdf) | Random draw from the longer half of 2023 |
| 11 | `2024_11_1335_1342`<br>ESCR010007052024 | The State of Punjab & Anr. v. M/S Ferrous Alloy Forgings P LTD. & Ors. | 2024 | 8 | 119,186 | [PDF](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2024/english/2024_11_1335_1342_EN.pdf) | Random draw from the shorter half of 2024 |
| 12 | `2024_8_1086_1145`<br>ESCR010005652024 | Shajan Skaria v. the State of Kerala & Anr. | 2024 | 60 | 384,467 | [PDF](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2024/english/2024_8_1086_1145_EN.pdf) | Random draw from the longer half of 2024 |
| 13 | `2025_3_1165_1173`<br>ESCR010004432025 | Sanjay Sadashiv Bendre & Anr. v. the State of Maharashtra & Ors. | 2025 | 9 | 115,024 | [PDF](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2025/english/2025_3_1165_1173_EN.pdf) | Random draw from the shorter half of 2025 |
| 14 | `2025_1_1691_1716`<br>ESCR010004972025 | Irfan Alias Bhayu Mevati v. State of Madhya Pradesh | 2025 | 26 | 223,497 | [PDF](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2025/english/2025_1_1691_1716_EN.pdf) | Random draw from the longer half of 2025 |
| 15 | `2020_8_583_730`<br>ESCR010004712020 | Tamil Nadu Medical Officers Association & Ors v. Union of India & Others | 2020 | 148 | 2,125,956 | [PDF](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2020/english/2020_8_583_730_EN.pdf) | Bench of 5 judges, older layout: separate opinions are more likely |
| 16 | `2024_3_462_584`<br>ESCR010001522024 | Sita Soren v. Union of India | 2024 | 123 | 768,336 | [PDF](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2024/english/2024_3_462_584_EN.pdf) | Bench of 7 judges, newer layout, at least 30 pages: separate opinions are more likely |
| 17 | `2023_4_916_938`<br>ESCR010003082023 | Yamal Manojbhai v. Union of India & Ors | 2023 | 23 | 590,590 | [PDF](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2023/english/2023_4_916_938_EN.pdf) | Referred to a larger bench: the judges may have disagreed |
| 18 | `2019_1_208_222`<br>ESCR010004802019 | Madhav Hari Joshi v. Divisional Manager, Life Insurance Corporation of India & Anr. | 2019 | 15 | 190,343 | [PDF](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2019/english/2019_1_208_222_EN.pdf) | Its page range overlaps another case, so the PDF may hold two cases |
| 19 | `2020_7_1010_1013`<br>ESCR010004132020 | Padma Mishra v. State of Uttarakhand & Anr. | 2020 | 4 | 120,341 | [PDF](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2020/english/2020_7_1010_1013_EN.pdf) | Very short (4 pages): probably an order with a different start sentence |
| 20 | `2020_6_198_230`<br>ESCR010003772020 | Allianz General Insurance Co Ltd & Anr v. the State of Madhya Pradesh | 2020 | 33 | 116,747 | [PDF](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2020/english/2020_6_198_230_EN.pdf) | Insurance case: tables of amounts are likely |
| 21 | `2025_1_1782_1908`<br>ESCR010005012025 | Independent Sugar Corporation LTD. v. Girish Sriram Juneja & Ors. | 2025 | 127 | 728,784 | [PDF](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2025/english/2025_1_1782_1908_EN.pdf) | Long (127 pages), newer layout: contents list and sub-numbers are likely |
| 22 | `2023_10_824_841`<br>ESCR010005092023 | Trust Estate Khimji Keshawji & Anr v. the Kolkata Municipal Corporation & Ors. | 2023 | 18 | 260,558 | [PDF](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2023/english/2023_10_824_841_EN.pdf) | 2023, volume 10 or 11, where the page layout changed |

## 3. Download

- **Total: 8,466,880 bytes (8.5 MB).** Largest: No. 15, 2.1 MB.
- **No metadata download is needed.**
- Same public dataset (CC-BY-4.0), no account, no cost. One file at a time, only from this list. Size and MD5 must match.
- The list with MD5 values is in `data/validation/recheck/candidates.csv`, which Git ignores.

## 4. Method

1. Download into `data/validation/recheck/`. The main database is not used.
2. **Write the answers first,** from page images: start, end, and up to 4 random pages of each judgment (at most 132 pages), plus every page where a judge's name suggests a separate opinion. Record the paragraph numbers, opinions, unreadable content, and whether a refusal would be right. Lock the file with a checksum.
3. Run ingestion **once**, with the committed code, into a new database.
4. Compare with the answers. Whole-file checks: lost text, number order, very long paragraphs, metadata, and a second PDF library.
5. View every page with a warning, a break in the numbering or a mismatch.

No code changes during the test.

## 5. Pass and fail criteria

**Must pass, all 22 judgments. One confirmed case means the recheck fails.**

| # | Rule | Limit |
|---|---|---|
| M1 | Editor's text stored as the court's words | 0 |
| M2 | One judge's text inside another judge's paragraph | 0 |
| M3 | Text lost, or unreadable content on a page, without a warning | 0 |
| M4 | A failure without a recorded reason | 0 |
| M5 | Metadata or checksum mismatch | 0 |
| M6 | PDF with two cases that is accepted | 0 |

**Quality**

| # | Measure | Pass |
|---|---|---|
| Q1 | Random judgments that fail | 0 of 14 passes; 1 is discussed with you; 2 or more fails |
| Q2 | Targeted judgments that fail | At most 1 of 8 |
| Q3 | Stored numbers that are correct (viewed pages) | At least 99% |
| Q4 | Printed numbers found, wrongly refused files included | At least 95% |
| Q5 | Numbered paragraphs that start correctly (parsed files) | At least 95% |
| Q6 | Separate opinions found | At least 90% |
| Q7 | Words matching `pypdf` | At least 99.5% in each judgment, unless explained |
| Q8 | Unreadable-content warnings that are false alarms | At most 2 pages |

**A judgment fails** if it breaks an M rule, has any confirmed wrong paragraph number, or is refused wrongly.
**A refusal is correct** only if the page images show two cases or unusable numbering. An unknown start sentence is a wrong refusal: safe, but it counts.
**Too little evidence:** with fewer than 8 separate opinions, Q6 is reported but is not proof. The same applies if no file has unreadable content or two cases.

| Result | Next step |
|---|---|
| Everything passes | I recommend accepting ingestion for the MVP |
| All M pass, some Q miss | We discuss each cause and you decide |
| Any M fails | Not accepted. I report the cause and propose a fix, without changing code |

## 6. What this test cannot show

- It is small. Even 0 failures in the 14 random judgments only suggests a true failure rate below about 19%.
- Viewed pages are a sample. The whole-file checks reduce the risk of missed problems but do not remove it.
- Claude writes the answers and can be wrong. I suggest you check 3 judgments yourself.
- If a rule is changed afterwards, these 22 are no longer unseen.

## 7. Results

One run of the committed code (`f5e10b9`) in a separate database. The answers were locked before the run (SHA-256 `6af073d4…5a0c`). 22 files, 8,466,880 bytes; every size and MD5 matched. **20 parsed, 2 refused.**

| # | Result | Limit | Outcome |
|---|---|---|---|
| M1 | 0 | 0 | Pass |
| M2 | 0 | 0 | Pass; only 2 separate opinions were in the parsed files |
| M3 | 0 | 0 | Pass for lost text only. **The unreadable-content warning was not tested:** none of the 764 pages had unreadable content |
| M4 | 0 | 0 | Pass; both refusals have a recorded reason |
| M5 | 0 | 0 | Pass |
| M6 | 0 | 0 | Pass; one two-case PDF (No. 18), refused |
| Q1 | 0 of 14 | 0 | Pass as defined, but see "Missed numbers": No. 4 |
| Q2 | 1 of 8 (No. 21) | 1 | Pass as defined, but see "Missed numbers": Nos. 15, 16 and 22 |
| Q3 | 318 of 318 stored numbers = 100% | 99% | Pass; this is not citation accuracy (see below) |
| Q4 | 318 of 368 = 86.4% | 95% | **Miss** |
| Q5 | 318 of 325 = 97.8% | 95% | Pass |
| Q6 | 2 of 5 = 40% | 90% | **Miss**; fewer than 8 opinions, so too little evidence either way |
| Q7 | Lowest 98.95% (No. 3), others at least 99.55% | 99.5% | Pass, explained: footnote marks are stored as superscripts. Characters match 100% |
| Q8 | 0 pages | 2 | Pass for false alarms only; no real case to detect |

**Refusals**
- No. 18, "The PDF contains more than one case": correct. A second case starts on page 10.
- No. 21, "Start of the judgment not found": **wrong**. A contents list stands between the court heading (page 15) and the real heading, "Judgment#" (page 16), and the parser does not know the mark "#". No wrong text was stored. This one file causes both misses: 43 of the 50 numbers missed in Q4, and all 3 opinions missed in Q6.

**Other warning:** No. 22, "paragraph number missing before 2". True: the page prints "Leave granted." without a number.

**Missed numbers.** The text is kept, but inside an earlier paragraph, so a citation can name the wrong paragraph. None of these gaps gave a warning.

| No. | Judgment | Group | Missed | Stored inside |
|---|---|---|---|---|
| 4 | `2020_12_279_300` | **Random** | 3.1, 3.2, 3.3, 3.4, 3.5, 3.6, 3.7 | 3 |
| 15 | `2020_8_583_730` | Targeted | 6.0, 7.0, 8.0, 9.2, 9.3, 27 | 5.5, 6.8, 7.10, 9.1, 9.1, 20 |
| 16 | `2024_3_462_584` | Targeted | 16.10 | 16.9 |
| 22 | `2023_10_824_841` | Targeted | 3.1, 3.2, 3.3, 3.4, 3.5, 3.6 | 3 |

These 20 come from a whole-file text search and page images. Only 7 of them are on the pages viewed for Q4 and Q5. No. 21 was refused, so all its numbers are missing too.

The plan counts a judgment as failed for a *wrong* number and does not mention a *missed* one. If missed numbers count, Q1 becomes 1 of 14 ("discussed with you") and Q2 becomes 4 of 8 (**miss**).

**Q3 is not citation accuracy.** It says that every *stored* number we viewed is printed at the start of that paragraph. It does not say that a citation to that number is right: the stored paragraph can also hold the text of later paragraphs whose numbers were missed. Citation accuracy has not been measured.

### Known citation problems in the 50 MVP judgments

Same kind of gap, found with the same search on the stored text and the PDF text. The search can miss other forms, so these four are the *known* cases, not proof that the other 46 have none.

| Judgment | Missed | Stored inside | Effect on a citation | Warning stored |
|---|---|---|---|---|
| `2019_14_781_817` | 8.1, 8.2, 8.3, 8.4, 8.5 | 8 | Names the parent paragraph: less precise | No |
| `2023_15_821_840` | 23.1, 23.2, 23.3; 30.1, 30.2 | 23; 30 | Names the parent paragraph: less precise | No |
| `2019_12_768_795` | 3.5.3, 3.5.4, 3.5.5 | 3.5.2 | **Names the wrong paragraph** | No |
| `2022_4_556_588` | 7 | 6 | **Names the wrong paragraph** | Yes, "paragraph number missing before 8" |

The stored page range still covers the text in each case. An empty warning list therefore does not mean that the paragraph numbers are reliable.

### Decision (user, 2026-12-26)

The ingestion rules are **frozen** as in commit `f5e10b9`, with these limitations. No code, database, PDF or chunk was changed, and no further validation set is planned. Known unreliable paragraph numbers must not be shown as verified legal citations (`DECISIONS.md`, I5 and I6).

**Protection:** 181 checksums (main database, backup, original PDFs, code, migrations) were unchanged after the run.

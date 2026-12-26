# Ingestion fix plan

Status: **approved; steps 1–8 done on 2026-12-26 (step 8 is the local commit); results in section 7.** Steps 9 and 10 need separate approval. The main database, its chunks and the PDFs are unchanged. Sections 1–6 are the plan as approved.

**Goal:** fix the six causes found in `extended-validation-plan.md` section 10, without changing what is already correct in the 50 MVP judgments.

## 1. How this plan was checked

I tried each parser rule in a throwaway copy of the code outside the project, on all 130 PDFs we have. It only read the PDFs and databases. Figures marked [Trial] come from it. The trial is not the final code: it has no tests and is not in the project.

| [Trial] | Now | With the fixes |
|---|---|---|
| MVP judgments whose stored text would change | – | **0 of 50** |
| Printed numbers found on the viewed pages (all 80) | 750 of 843 (89.0%) | 810 of 843 (96.1%) |
| False numbers on the viewed pages | 9 | 0 |
| Separate opinions found | 6 of 12 | 12 of 12 |
| Files refused | 6 | 2 (17 and 18, on purpose) |
| Pages with unreadable tables that are reported | 12 of 42 | 42 of 42 |

**These figures are optimistic.** The rules were written while looking at these files. Only new judgments can show how well they really work.

The first version of two rules would have damaged 3 of the 50 judgments. That is why every step below is compared with the 50 before the next one starts.

## 2. The six causes

All parser functions are in `backend/app/ingestion/parser.py`.

### Cause 1: different start sentence (10, 18, 66, 77, 79, 80)

| | |
|---|---|
| **Root cause** | The pattern `DELIVERED` accepts only "The Judgment(s)/Order(s) of the Court was/were delivered/passed". It does not know "The **following** Order of the Court…", "Order **and** Judgment" or "Judgments**/**Order". `OPINION_HEADING` also rejects "ORDER*" |
| **Where** | `DELIVERED`, `OPINION_HEADING`, `_find_start()` |
| **Fix** | Allow an optional "following", a pair of words joined by "/", "and" or "&", and a footnote mark after the heading |
| **Why it works** | It adds only the wordings we have seen. The sentence must still start the line and contain "of the Court was/were delivered/passed" |
| **Risks** | A headnote could contain the sentence, and we would start too early. In 130 files it appears once per file, except No. 17 (cause 6). Unknown wordings are still refused, not guessed |
| **Tests** | One test for each wording; "ORDER*"; a sentence that only mentions a judgment must not match; the existing "missing start is an error" test must still pass |
| **Effect on the 50** | None [Trial] |

**One consequence:** No. 18 then parses, but badly. After paragraph 1 it uses headings and "(i), (ii)" instead of numbers, and its unusual margins hide paragraph 2. One "paragraph 1" would hold 24,675 words, 99% of the judgment. So I propose a **safety check**: refuse a file when one numbered paragraph has over 5,000 words *and* over half of the judgment. No other file in the 130 reaches both limits.

### Cause 2: judge's name not recognised (9, 64, 65, 70)

| | |
|---|---|
| **Root cause** | Three separate faults: (a) `AUTHOR` rejects a "*" after the name; (b) `_is_opinion_heading()` accepts only one line, so names over two lines fail; (c) it also rejects a heading when the next text is indented, to avoid quoted headings. A contents list is indented too, so a real heading above one is rejected |
| **Where** | `AUTHOR`, `_find_start()`, `_is_opinion_heading()`, and the contents rule in `_add()` |
| **Fix** | Allow a footnote mark; allow several names in capitals on up to 3 lines ending in "J." or "JJ."; accept a heading followed directly by a contents list; treat that list as contents, not as judgment text |
| **Safety check** | Warn when a line that looks like a judge's name stays inside a numbered paragraph |
| **Why it works** | Once the heading is recognised, existing code already starts a new part and lets numbering restart at 1 |
| **Risks** | A quoted judgment with a judge's name could be taken as a new opinion. The indentation check stays for every other case. Lists of judges give harmless warnings (No. 76 has one) |
| **Tests** | One test for each fault; the existing "quoted order heading" test must still pass; a quoted judge's name must not split a paragraph |
| **Effect on the 50** | None [Trial] |

**Not solved by the trial:** in No. 65 a list of five names is split by a page layout gap, and its first line is stored as judgment text. The real fix should join the two lines.

### Cause 3: unreadable tables (missing-table detection)

Here the text is a picture, or each letter is drawn as a shape. No PDF text library can read it.

| | |
|---|---|
| **Root cause** | `_page_lines()` reads only text and never looks at pictures or shapes. `check_quality()` warns only when a page has under 20 words, so a page with a missing table *and* normal text passes. Warnings are also written only to a report file, never to the database, so later steps cannot see them |
| **Where** | `pdf_text.py` (`extract_pages()` and a new function), `quality.py` (`check_quality()`), `pipeline.py` (`Result`, `_process()`), `__main__.py`, `db/models.py` (`IngestionStatus`), one new migration |
| **Risks** | Limits are based on 42 pages. Very small drawings are not detected |
| **Effect on the 50** | Text unchanged. **5 judgments would be marked incomplete, on 9 pages** |

**Detection.** For each page:
1. Find pictures covering over 1% of the page, and areas with many complex shapes. Simple table borders do not count.
2. Count the readable letters inside that area.
3. Almost none means the content is unreadable.

| [Trial, 130 files] | Pages | Letters per 100 square points |
|---|---|---|
| Unreadable content | 42 | 0 to 0.06 |
| Shapes with readable text on top | 4 | 0.39 to 1.42 |
| **Proposed limit** | | **0.2** |

There were no false alarms. Every flagged page was confirmed on its image or by words missing from the text.

**Reporting.** `stage` still says how far the work got. A separate field says whether the text is complete:

| New field in `ingestion_status` | Meaning |
|---|---|
| `unreadable_pages` | Empty: **not checked**. `[]`: checked, nothing missing. `[22, 114, 157]`: content missing on these pages |
| `warnings` | The messages that today exist only in the report file |

- The command prints `incomplete` instead of `parsed` for these files, and the summary counts them.
- Later, an answer that uses a paragraph on such a page can say "Part of page 114 could not be read. Open the PDF." That belongs to the answer and interface tasks.
- OCR stays deferred. This list shows exactly which pages would need it.

**Tests:** a page with a large picture; a page with drawn letters; a table with borders and normal text (no warning); shapes with readable text on top (no warning); "not checked" and "nothing missing" stay different; migration up and down; warnings survive a restart.

**Not covered:** tables with readable text are stored as plain lines, so the link between columns can be unclear. That is a separate improvement.

### Cause 4: false paragraph numbers (52, 54, 65, 70, 73, 74, 75)

| Pattern | Judgments | Root cause | Fix |
|---|---|---|---|
| Contents table without dots, "1 Preface 3-5" | 75 | `CONTENTS` recognises only dotted lines | After a contents title, lines ending in a page number are contents |
| Quoted clause "6.1" taken before the real 6 | 54, 70 | `_continues()` allows 5 → 6.1, and `_is_in_number_position()` allows deep indentation for sub-numbers | Without its parent, a sub-number is accepted only at the text margin |
| Short list item "2. Section 21" | 73, 74 | A one-line item is accepted if it follows directly | Look ahead: if the same number later starts a full paragraph by the same judge, prefer that one |
| Table or list that runs into the court's numbers: 1–6, then 7 | 52, 65 | Rejected list numbers are forgotten, so item 7 looks like paragraph 7 | Remember a list that began at 1. Its next item stays in the list |

| | |
|---|---|
| **Where** | `_add()`, `_own_number()`, `_is_in_number_position()`, `CONTENTS`, and one new look-ahead function |
| **Also** | In the newer layout, a main number must be in the same column as the other numbers |
| **Why it works** | Each rule uses evidence the parser already has but ignores: the neighbouring numbers and the exact position |
| **Risks** | **The riskiest fix.** A rule that is too strict loses real numbers. My first version removed 34 correct rows from one MVP judgment. The parser prefers missing a number (the citation falls back to the page) over a false one |
| **Tests** | One test for each pattern; a real sub-paragraph such as "10.11.1" must still be found; a real one-line paragraph ("Leave granted.") must still be found; the 50 must stay identical |
| **Effect on the 50** | None with the refined rules [Trial] |

### Cause 5: different closing line (64, 67, 68, 73)

| | |
|---|---|
| **Root cause** | `OLD_CLOSING` needs a word such as "appeal" followed by "dismissed". "Directions issued" and "Referred questions answered" do not fit |
| **Where** | `_find_end()` |
| **Fix** | Use the layout, not the words: up to 4 lines of small print at the very end are the editor's closing lines. The current patterns stay as a second method |
| **Why it works** | In all 130 files, the older layout ends with 1 to 3 such lines. The newer layout has clear labels, which already work |
| **Risks** | A judgment ending in small print could lose up to 4 lines from the citable text. They are still stored, marked `other` |
| **Tests** | An unknown closing wording; five or more small lines are not removed; the newer layout is unchanged |
| **Effect on the 50** | None [Trial] |

### Cause 6: two cases in one PDF (17)

| | |
|---|---|
| **Root cause** | `_find_start()` stops at the first start sentence. Nothing checks for a second one, so the second case and its headnote join the first case |
| **Where** | `parse_judgment()`, after `_find_end()` |
| **Fix** | If a second start sentence appears inside the court's text, refuse the file: "The PDF contains more than one case" |
| **Why it works** | Every file has exactly one start sentence, except No. 17 [Trial, 130 files] |
| **Risks** | A judgment quoting that sentence on its own line would be refused. That is visible and safe |
| **Alternative** | Keep the first case and cut the rest. More useful, but the second case would be missing, and finding the exact cut is harder. One file in 130 does not justify it now |
| **Tests** | Two cases give the error; two judges in one case do not |
| **Effect on the 50** | None [Trial] |

## 3. Not included

**Missed numbers** (cause 7 in the results): "2.1" printed like a normal paragraph, and numbering that restarts under a case number (judgments 2, 8, 12, 23, 24). The text is kept under the paragraph above, so the citation is less exact but not false. With the other fixes, numbers found reach 96.1%, above the 95% limit.

## 4. Effect on the 50 and their chunks

| | Expected |
|---|---|
| Stored paragraphs | Identical in all 50 |
| Chunks | **No rebuild needed** if the paragraphs are identical |
| New information | 5 judgments marked incomplete, on 9 pages |

| Judgment | Pages with unreadable content |
|---|---|
| `2022_10_1135_1162` | 8, 17, 18 |
| `2022_10_660_826` (ONGC v. Afcons) | 22, 114, 157 |
| `2022_4_556_588` | 11 |
| `2024_12_923_946` | 5 |
| `2019_18_1007_1077` | 26 |

The main database would need the two new fields, and one run that fills **only** those fields. Reparsing is not needed. This happens only after the results are reviewed, with a backup and **separate approval**.

## 5. Proposed order

Each step ends with the full test suite and a comparison with the 50. If any stored row differs, I stop and show you the difference.

| Step | Work | Why here |
|---|---|---|
| 1 | Record a fingerprint of the 50 judgments' rows; add a read-only comparison command | Protects what works before anything changes |
| 2 | Causes 1 and 5: start and closing | Simple and independent |
| 3 | Cause 6 and the safety check for oversized paragraphs | Must be ready before newly accepted files are trusted |
| 4 | Cause 2: judge's names | Sets the boundaries that numbering depends on |
| 5 | Cause 4: false numbers, one pattern at a time | The riskiest, so it comes after the boundaries are right |
| 6 | Cause 3: detection, then the two fields, migration and command output, in a test database | Does not affect the parser |
| 7 | Full run on the 50 and the 80 in new separate databases; same locked answers and criteria; results for your review | Shows the combined effect |
| | **Stop. Each of these needs its own approval:** | |
| 8 | Commit the code locally | |
| 9 | Back up the main database, add the two fields and fill them | |
| 10 | Test on about 20 new judgments; I will first give you the list and exact sizes | The only fair test of the new rules |

**Passing:** 0 changed rows in the 50; no M1–M5 failure and no confirmed false number in the 80; the Q limits met. A refused file with a reason is acceptable for 17 and 18.

## 6. Decisions for you

| # | Question | Recommendation |
|---|---|---|
| 1 | Save warnings in the database (needs a migration), or only in the report file? | Database. Otherwise later steps cannot warn the user |
| 2 | PDF with two cases: refuse, or keep the first case? | Refuse |
| 3 | No. 18, with almost no numbers: refuse, or store it with page citations only? | Refuse for now |
| 4 | Leave the missed numbers (section 3) for later? | Yes |

## 7. Results of steps 1–7

The files were run again into new databases in `data/validation/step7/` (ignored by Git), with the locked answers.

**These results are optimistic:** the rules were written while looking at these 130 files. Step 10 is the only fair test.

### The original 50

| Check | Result |
|---|---|
| Rows after a fresh run, compared with the main database | 5,382 of 5,382 identical |
| Migration and `--check-text` on a copy of the main database | Judgments, paragraphs, 6,739 chunks and 7,505 links identical |
| Migration undone on that copy | Original data back |
| Text check | 45 with no gaps found, 5 incomplete on the 9 expected pages |

### The additional 80

| | Before | After |
|---|---|---|
| Parsed / refused | 74 / 6 | 78 / 2 (17: two cases; 18: unreliable numbering) |
| Random judgments with a serious problem | 9 of 63 | 2 of 63 (the two refusals) |
| Targeted judgments with a serious problem | 13 of 17 | 0 of 17 |
| Incomplete, with page warnings | not recorded | 7 judgments, 33 pages |

### Criteria

| # | Rule | Limit | Before | After | |
|---|---|---|---|---|---|
| M1 | Editor's text stored as the court's words | 0 | 5 | 0 | Pass |
| M2 | One judge's text inside another's paragraph | 0 | 4 | 0 | Pass |
| M3 | Text lost without a warning | 0 | 6 | 0 | Pass |
| M4 | Failure without a reason | 0 | 0 | 0 | Pass |
| M5 | Metadata or checksum mismatch | 0 | 0 | 0 | Pass |
| Q1 | Random judgments that fail | 3 of 63 | 9 | 2 | Pass |
| Q2 | Targeted judgments that fail | 2 of 17 | 13 | 0 | Pass |
| Q3 | Stored numbers that are correct | 99% | 98.8% | 810 of 810 (100%) | Pass |
| Q4 | Printed numbers found, refused files included | 95% | 89.0% | 810 of 843 (96.1%) | Pass |
| Q5 | Numbered paragraphs that start correctly, parsed files only | 95% | 95.9% | 810 of 833 (97.2%) | Pass |
| Q6 | Separate opinions found | 90% | 6 of 12 | 12 of 12 | Pass |
| Q7 | Words matching `pypdf` | 99.5% | lowest 97.9% | the same | Pass with the same explanation: joined letters and footnote marks; lowest by characters 99.8% |

Q3 to Q5 cover the 329 viewed pages. In addition, 37 pages with changed or newly accepted text were compared with their images: no false number. In all 78 files the numbers are in order.

### Known limitations

- 23 printed numbers on the viewed pages of parsed files are not detected (2, 8, 12, 23, 24). The text is kept in the paragraph above.
- Unreadable content is reported, not read; that needs OCR. Very small drawings, or ones with normal text close around them, can be missed. "No gaps found" is therefore not a guarantee.
- Tables with readable text are stored as plain lines, so the link between columns can be unclear.
- A contents list without page numbers (No. 9) or its column titles (No. 75) are stored as unnumbered judgment rows.
- A list of judges can give a harmless "possible separate opinion" warning (No. 76).
- Unknown wordings of the start sentence are still refused.

### Changes from the plan

- Unreadable areas are grouped: shapes more than 20 points apart, up or down the page, are checked separately. One box around all shapes could hide a drawn table when normal text lies between two drawings.
- Commands now stop with a clear message when the database has not been migrated. **The new code therefore cannot use the main database until step 9.**

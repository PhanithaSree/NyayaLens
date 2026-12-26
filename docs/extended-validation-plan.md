# Extended validation plan: 80 unseen judgments

Status: **completed on 2026-12-26. Ingestion is not accepted yet; see section 10.** Sections 1–9 are the approved plan.

These 80 judgments only test ingestion. They are not part of the MVP corpus, which stays at the first 50. A corpus of 500 is optional (decision A4), so "the 500" in section 5 now means "any larger corpus".

**Question to answer:** does the ingestion from Task 1.3 work on judgments it has never seen? Its rules were adjusted on the first 50, so those results cannot tell us.

## 1. Selection

| Group | Judgments | Pages | Size | Purpose |
|---|---|---|---|---|
| Random | 63 | 1,871 | 29.0 MB | Estimate how often ingestion fails on ordinary judgments |
| Targeted | 17 | 1,233 | 17.1 MB | Test difficult cases on purpose |
| **Total** | **80** | **3,104** | **46.2 MB** | |

- **Source:** 5,879 judgments from 2019–2025, using the metadata already on this computer.
- **Left out:** our existing 50, and all 208 PDFs used in earlier research.
- **Random group:** 9 per year. Each year was sorted by length and every n-th judgment taken from a random start, so short and long ones are both included. The random seed is fixed (20261226).
- **Targeted group:** 7 benches of 5 or more judges, 3 references to a larger bench, 3 very long, 2 very short, 2 from mid-2023.
- **Results of the two groups are reported separately.** Mixing them would distort the failure rate.
- No judgment will be swapped after we see its result.

| Year | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 |
|---|---|---|---|---|---|---|---|
| Judgments | 12 | 11 | 10 | 10 | 14 | 13 | 10 |

| Pages | Judgments |
|---|---|
| 1–5 | 4 |
| 6–10 | 17 |
| 11–20 | 23 |
| 21–50 | 22 |
| 51–100 | 4 |
| Over 100 | 10 |

**Not known before opening the files:** the start style, the paragraph layout, and which judgments contain separate opinions. Bench size and outcome only make these more likely.

## 2. Download

- **Total: 46,169,859 bytes (46.2 MB).** Largest file: 3.7 MB.
- Sizes and MD5 values were read on 2026-12-26 with header-only requests. MD5 is the source's own checksum (ETag).
- Section 9 has every link and size. `validation-sample.csv` also has the CNR, citation, outcome and MD5.
- One file at a time, only from this list, from the public Amazon S3 dataset. No account and no cost.
- Each file must match the listed size and MD5. We then record its SHA-256, which ingestion needs.

## 3. License

| Point | Status |
|---|---|
| The [AWS registry entry](https://registry.opendata.aws/indian-supreme-court-judgments/) states CC-BY-4.0 | Checked again on 2026-12-26 |
| The [project README](https://github.com/vanga/indian-supreme-court-judgments) says free to use, share and adapt, with attribution | Checked again on 2026-12-26 |
| The official eSCR policy asks for clear acknowledgement and excludes third-party material | Checked in Task 0.4 |

Downloading and processing these files locally is allowed under that license. We give attribution in the README, and PDFs and extracted text stay out of Git. This is our reading, not legal advice.

## 4. Validation method

**Keep it separate.** The 80 go into their own folder and database (`data/validation/`), using settings that already exist. The current 50 judgments, their chunks and the ingestion code are not touched.

**Write the answers first.** Before running ingestion, Claude looks at page images and records the correct answers for each judgment. That file is locked with a checksum. Only then is ingestion run and compared. Otherwise, seeing the output could influence the answers.

Pages viewed for each judgment: where the court's text starts, where it ends, and two random pages between them. That is about 320 of 3,104 pages.

| Part | How it is checked |
|---|---|
| PDF extraction | All 80: compare words with a second library (`pypdf`), count unreadable characters, list pages with almost no text |
| No text lost | All 80: every extracted word is stored, except page headers and margin letters |
| Headnote separation | All 80: page and first words of the court's text, and where the editor's closing text begins, against the recorded answers |
| Paragraph detection | On the viewed pages: does each printed paragraph start a new row, and does nothing else? |
| Paragraph numbering | On the viewed pages: numbers missed, and numbers stored that are not the court's own. All 80: gaps in the sequence |
| Separate opinions | All 80: search the text for judge names, then confirm on the page image. Compare each opinion's start and numbering |
| Metadata | All 80: compare with the source files |
| Reliability | Stop midway, continue, and check for duplicates |

**You** then check 10 judgments yourself, chosen at random, because Claude's answers can also be wrong.

## 5. Success criteria

**Must pass, all 80 judgments.** One confirmed case stops us.

| # | Rule | Limit |
|---|---|---|
| M1 | Headnote or editor's text stored as the court's words | 0 judgments |
| M2 | One judge's text stored inside another judge's paragraph | 0 judgments |
| M3 | Text lost without a warning | 0 judgments |
| M4 | A failure without a recorded reason | 0 judgments |
| M5 | Metadata or checksum mismatch | 0 judgments |

**Quality**

| # | Measure | Pass | Needs a fix |
|---|---|---|---|
| Q1 | Random group: judgments that fail | At most 3 of 63 | 4 or more |
| Q2 | Targeted group: judgments that fail | At most 2 of 17 | 3 or more |
| Q3 | Stored numbers that are correct (viewed pages) | At least 99% | Below 99% |
| Q4 | Printed numbers that were found (viewed pages) | At least 95% | Below 95% |
| Q5 | Paragraph starts that are correct (viewed pages) | At least 95% | Below 95% |
| Q6 | Separate opinions whose start was found | At least 90% | Below 90% |
| Q7 | Words matching the second library | At least 99.5% in each judgment | Below, unless explained |

Q3 is stricter than Q4 because a wrong number gives a false citation. A missing number only falls back to the page.

**Decision**

| Result | Next step |
|---|---|
| All M and Q pass | Ingestion is accepted for the 500 |
| All M pass, some Q miss | We discuss each cause; you decide whether to fix or accept it |
| Any M misses | Fix before the 500. The change needs your approval |

**After any fix,** these 80 are no longer unseen. The fix is checked on them and the first 50, then on about 20 new judgments, with separate approval.

**How sure can we be?** With 0 failures in 63, the true failure rate is probably below about 5%. With 3 failures it could still be about 12%. This applies to a mix with equal numbers from each year.

## 6. Storage

| Item | Size |
|---|---|
| PDFs | 46.2 MB, exact |
| Copy of the metadata files | 6.5 MB |
| Separate database | About 9 MB [Estimate, from the first 50] |
| Page images, deleted afterwards | Up to 100 MB [Estimate] |
| **Kept afterwards** | **About 62 MB** |

The computer has 240 GB free. The main database does not grow. Everything is under `data/`, which Git ignores.

## 7. Risks

| Risk | Response |
|---|---|
| A layout we have not seen | Ingestion marks the file failed instead of guessing. We report it |
| Few separate opinions in the sample | We report how many there were. With fewer than 8, Q6 is "not enough evidence", not a pass |
| Claude's recorded answers are wrong | Your check of 10 judgments; every mismatch is looked at again on the page |
| Viewed pages miss a problem elsewhere | Whole-file checks for gaps, lost words and judge names. Some risk remains |
| Tables or scanned pages with no text | Report the page. OCR is not part of this stage |
| Files changed at the source since today | Size and MD5 reject them. You are told; nothing is replaced silently |
| Download stops | Finished files are kept, and the rest continue later |
| Very long judgments use much memory | One file at a time. The largest has 292 pages; the first 50 went up to 167 |
| Pressure to adjust rules during the test | No ingestion change during this stage |

## 8. What would be added

- `docs/validation-sample.csv`: this list, with SHA-256 added after download
- `backend/tools/validate_ingestion.py`: downloads the listed files and compares results with the recorded answers
- `docs/validation-answers.csv`: the recorded answers
- Results in this document

No new library in the project. `pypdf`, used only for comparison, is already in a temporary environment. No embeddings, no ChromaDB, no chunking of these judgments, and no paid service.

**Steps after approval:** download and check → record answers → run ingestion → compare → your check of 10 → report and stop.

## 9. The 80 judgments

Each title links to the exact PDF. "Bench" is the number of judges in the source metadata.

| No. | Judgment | Year | Pages | Bench | Size (bytes) | Why selected |
|---|---|---|---|---|---|---|
| 1 | [Ragini Sinha v. State of Bihar & Ors.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2019/english/2019_1_68_73_EN.pdf) | 2019 | 6 | 2 | 155,053 | Random draw |
| 2 | [Cto, Anti Evasion, Circle Iii, Rajasthan, Jaipur v. M/s Praso…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2019/english/2019_2_1047_1054_EN.pdf) | 2019 | 8 | 2 | 470,853 | Random draw |
| 3 | [Shiv Shankar Prasad Singh v. the State of Bihar](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2019/english/2019_3_1078_1087_EN.pdf) | 2019 | 10 | 2 | 156,000 | Random draw |
| 4 | [Globe Ground India Employees Union v. Lufthansa German Airlin…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2019/english/2019_6_641_652_EN.pdf) | 2019 | 12 | 2 | 295,973 | Random draw |
| 5 | [The Additional Commissioner (legal), Commercial Taxes, Rajast…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2019/english/2019_1_130_144_EN.pdf) | 2019 | 15 | 3 | 366,912 | Random draw |
| 6 | [National Insurance Company Ltd. v. Mannat Johal & Ors. Etc. E…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2019/english/2019_6_683_700_EN.pdf) | 2019 | 18 | 2 | 332,123 | Random draw |
| 7 | [Munishamappa & Ors. v. State of Karnataka](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2019/english/2019_2_386_408_EN.pdf) | 2019 | 23 | 2 | 209,681 | Random draw |
| 8 | [Mahanagar Telephone Nigam Ltd. v. Canara Bank & Ors.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2019/english/2019_11_660_692_EN.pdf) | 2019 | 33 | 2 | 335,177 | Random draw |
| 9 | [Rojer Mathew v. South Indian Bank Ltd. & Ors.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2019/english/2019_16_1_251_EN.pdf) | 2019 | 251 | 5 | 2,989,387 | Random draw |
| 10 | [Pawan Kumar Gupta v. State of Nct of Delhi](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2020/english/2020_4_1055_1060_EN.pdf) | 2020 | 6 | 3 | 178,965 | Random draw |
| 11 | [Shreyas Sinha v. the West Bengal National University of Jurid…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2020/english/2020_9_869_877_EN.pdf) | 2020 | 9 | 3 | 354,645 | Random draw |
| 12 | [Mohammade Yusuf & Ors. v. Rajkumar & Ors.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2020/english/2020_3_649_660_EN.pdf) | 2020 | 12 | 2 | 407,009 | Random draw |
| 13 | [Shyam Sahni v. Arjun Prakash and Others](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2020/english/2020_7_117_130_EN.pdf) | 2020 | 14 | 2 | 199,592 | Random draw |
| 14 | [Kashmira Devi v. State of Uttarakhand & Ors.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2020/english/2020_1_152_169_EN.pdf) | 2020 | 18 | 2 | 228,446 | Random draw |
| 15 | [Pilcom v. West Bengal-](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2020/english/2020_6_620_641_EN.pdf) | 2020 | 22 | 2 | 511,219 | Random draw |
| 16 | [Pappu Deo Yadav v. Naresh Kumar and Ors.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2020/english/2020_7_968_996_EN.pdf) | 2020 | 29 | 3 | 687,661 | Random draw |
| 17 | [Dr. Vijayakumaran C.p.v. v. Central University of Kerala & Or…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2020/english/2020_3_374_417_EN.pdf) | 2020 | 44 | 3 | 639,059 | Random draw |
| 18 | [Government of India v. 1.vedanta Limited (formerly Cairn Indi…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2020/english/2020_12_1_101_EN.pdf) | 2020 | 101 | 3 | 1,677,441 | Random draw |
| 19 | [Punjab State Civil Supplies Corporation Ltd. & Anr. v. M/s. R…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2021/english/2021_7_1132_1137_EN.pdf) | 2021 | 6 | 2 | 214,448 | Random draw |
| 20 | [P. Satyanarayana v. Nandyala Rama Krishna Reddy](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2021/english/2021_9_489_496_EN.pdf) | 2021 | 8 | 2 | 215,777 | Random draw |
| 21 | [Anjali Rathi and Others v. Today Homes & Infrastructure Pvt.…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2021/english/2021_9_152_162_EN.pdf) | 2021 | 11 | 3 | 167,614 | Random draw |
| 22 | [G H Bajranga (dead) By Lrs. v. the State of Madhya Pradesh &…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2021/english/2021_1_130_143_EN.pdf) | 2021 | 14 | 3 | 206,834 | Random draw |
| 23 | [Pooran Chand v. Chancellor & Ors.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2021/english/2021_1_782_798_EN.pdf) | 2021 | 17 | 3 | 311,422 | Random draw |
| 24 | [Phoenix Arc Pvt. Ltd. v. Ketulbhai Ramubhai Patel](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2021/english/2021_1_1043_1063_EN.pdf) | 2021 | 21 | 3 | 255,125 | Random draw |
| 25 | [P.b. Nayak & Ors. v. Managing Director, Bhilai Steel Plant &…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2021/english/2021_10_432_459_EN.pdf) | 2021 | 28 | 2 | 296,929 | Random draw |
| 26 | [Manmohan Nanda v. United India Assurance Co. Ltd. & Anr](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2021/english/2021_11_1138_1180_EN.pdf) | 2021 | 43 | 2 | 1,128,508 | Random draw |
| 27 | [Gujarat Urja Vikas Nigam Limited v. Mr. Amit Gupta & Ors.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2021/english/2021_13_611_736_EN.pdf) | 2021 | 126 | 2 | 1,919,564 | Random draw |
| 28 | [Union of India & Anr. v. Subhash Chander Sehgal & Ors.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2022/english/2022_7_151_155_EN.pdf) | 2022 | 5 | 2 | 128,368 | Random draw |
| 29 | [Solomon Selvaraj & Ors. v. Indirani Bhagawan Singh & Ors.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2022/english/2022_16_642_649_EN.pdf) | 2022 | 8 | 2 | 60,414 | Random draw |
| 30 | [Ram Kumar v. State of Uttar Pradesh and Ors.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2022/english/2022_7_231_240_EN.pdf) | 2022 | 10 | 2 | 197,168 | Random draw |
| 31 | [The State of Manipur & Ors v. Buyamayum Abdul Hanan @ Anand &…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2022/english/2022_15_760_772_EN.pdf) | 2022 | 13 | 2 | 192,655 | Random draw |
| 32 | [Gurmail Singh & Anr v. State of Uttar Pradesh & Anr.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2022/english/2022_13_1011_1026_EN.pdf) | 2022 | 16 | 2 | 317,124 | Random draw |
| 33 | [K. Srinivasappa & Ors. v. M. Mallamma & Ors.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2022/english/2022_4_190_208_EN.pdf) | 2022 | 19 | 2 | 260,746 | Random draw |
| 34 | [Urban Infrastructure Real Estate Fund v. Dharmesh S. Jain And…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2022/english/2022_3_1148_1172_EN.pdf) | 2022 | 25 | 2 | 276,892 | Random draw |
| 35 | [Yamuna Expressway Industrial Development Authority Etc. v. Sh…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2022/english/2022_5_1034_1071_EN.pdf) | 2022 | 38 | 2 | 344,203 | Random draw |
| 36 | [Himanshu Kumar and Others v. State of Chhattisgarh and Others](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2022/english/2022_11_724_807_EN.pdf) | 2022 | 84 | 2 | 2,287,846 | Random draw |
| 37 | [Govt. of Nct Delhi & Ors. v. Dhannu & Anr](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2023/english/2023_2_397_401_EN.pdf) | 2023 | 5 | 3 | 126,258 | Random draw |
| 38 | [Ilavarasan v. the Superitendent of Police & Ors.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2023/english/2023_15_325_331_EN.pdf) | 2023 | 7 | 2 | 219,242 | Random draw |
| 39 | [Delhi Development Authority v. Surender Singh & Ors.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2023/english/2023_3_345_353_EN.pdf) | 2023 | 9 | 2 | 216,492 | Random draw |
| 40 | [Rupesh Manger (thapa) v. State of Sikkim](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2023/english/2023_12_578_589_EN.pdf) | 2023 | 12 | 2 | 375,624 | Random draw |
| 41 | [Ashok Ram Parhad & Ors. v. the State of Maharashtra & Ors.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2023/english/2023_2_900_913_EN.pdf) | 2023 | 14 | 2 | 334,949 | Random draw |
| 42 | [The State of Rajasthan & Ors. v. Sharwan Kumar Kumawat Etc. E…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2023/english/2023_11_1_18_EN.pdf) | 2023 | 18 | 2 | 667,081 | Random draw |
| 43 | [Office of the Odisha Lokayukta v. Dr. Pradeep Kumar Panigrahi…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2023/english/2023_2_560_581_EN.pdf) | 2023 | 22 | 2 | 261,143 | Random draw |
| 44 | [Prakash Nishad @ Kewat Zinak Nishad v. State of Maharashtra](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2023/english/2023_8_152_182_EN.pdf) | 2023 | 31 | 3 | 3,177,347 | Random draw |
| 45 | [Narayan Chetanram Chaudhary v. the State of Maharashtra](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2023/english/2023_6_1055_1114_EN.pdf) | 2023 | 60 | 3 | 690,118 | Random draw |
| 46 | [Rama Kt. Barman (died) Thr. Lrs. v. Md. Mahim Ali & Ors.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2024/english/2024_8_727_732_EN.pdf) | 2024 | 6 | 2 | 89,872 | Random draw |
| 47 | [M/s D. Khosla and Company v. the Union of India](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2024/english/2024_8_113_120_EN.pdf) | 2024 | 8 | 2 | 119,133 | Random draw |
| 48 | [Kalvakuntla Kavitha v. Directorate of Enforcement](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2024/english/2024_8_717_726_EN.pdf) | 2024 | 10 | 2 | 137,376 | Random draw |
| 49 | [Shazia Aman Khan and Another v. the State of Orissa and Others](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2024/english/2024_3_10_22_EN.pdf) | 2024 | 13 | 2 | 163,309 | Random draw |
| 50 | [Hdfc Bank Ltd. v. the State of Bihar & Ors.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2024/english/2024_10_1902_1917_EN.pdf) | 2024 | 16 | 2 | 168,974 | Random draw |
| 51 | [Balveer Batra v. the New India Assurance Company & Anr.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2024/english/2024_2_1204_1222_EN.pdf) | 2024 | 19 | 2 | 147,166 | Random draw |
| 52 | [S.v. Samudram v. State of Karnataka & Anr](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2024/english/2024_1_281_305_EN.pdf) | 2024 | 25 | 2 | 213,730 | Random draw |
| 53 | [In Re: T.n. Godavarman Thirumulpad v. Union of India & Ors.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2024/english/2024_12_1838_1874_EN.pdf) | 2024 | 37 | 3 | 308,898 | Random draw |
| 54 | [Opg Power Generation Private Limited v. Enexio Power Cooling…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2024/english/2024_9_490_608_EN.pdf) | 2024 | 119 | 3 | 441,660 | Random draw |
| 55 | [Jupally Lakshmikantha Reddy v. State of Andhra Pradesh & Anr.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2025/english/2025_10_58_65_EN.pdf) | 2025 | 8 | 2 | 137,401 | Random draw |
| 56 | [S. Vishnu Ganga & Ors. v. M/s Oriental Insurance Company Limi…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2025/english/2025_1_1163_1172_EN.pdf) | 2025 | 10 | 2 | 149,705 | Random draw |
| 57 | [Subhelal @ Sushil Sahu v. the State of Chhattisgarh](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2025/english/2025_2_636_647_EN.pdf) | 2025 | 12 | 2 | 142,351 | Random draw |
| 58 | [In Re: “city Hounded By Strays, Kids Pay Price” Versus](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2025/english/2025_8_1861_1874_EN.pdf) | 2025 | 14 | 3 | 143,775 | Random draw |
| 59 | [Kiran v. Rajkumar Jivraj Jain & Anr.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2025/english/2025_9_283_299_EN.pdf) | 2025 | 17 | 3 | 169,059 | Random draw |
| 60 | [Manohar and Others v. the State of Maharashtra & Others](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2025/english/2025_7_1675_1696_EN.pdf) | 2025 | 22 | 2 | 197,955 | Random draw |
| 61 | [Putai v. State of Uttar Pradesh](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2025/english/2025_8_2108_2135_EN.pdf) | 2025 | 28 | 3 | 208,913 | Random draw |
| 62 | [Reena Banerjee and Another v. Government of Nct of Delhi And…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2025/english/2025_9_855_894_EN.pdf) | 2025 | 40 | 2 | 274,710 | Random draw |
| 63 | [Asf Buildtech Private Limited v. Shapoorji Pallonji and Compa…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2025/english/2025_5_1565_1730_EN.pdf) | 2025 | 166 | 2 | 764,507 | Random draw |
| 64 | [Kantaru Rajeevaru v. Indian Young Lawyers Association Thr. It…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2019/english/2019_17_599_660_EN.pdf) | 2019 | 62 | 5 | 1,248,159 | Bench of 5 judges: separate opinions are more likely |
| 65 | [Sushila Aggarwal and Others v. State (nct of Delhi) and Anoth…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2020/english/2020_2_1_131_EN.pdf) | 2020 | 131 | 5 | 2,028,059 | Bench of 5 judges: separate opinions are more likely |
| 66 | [Beghar Foundation Through Its Secretary and Anr. v. Justice K…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2021/english/2021_1_681_693_EN.pdf) | 2021 | 13 | 5 | 209,579 | Bench of 5 judges: separate opinions are more likely |
| 67 | [Sukhpal Singh Khaira v. the State of Punjab](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2022/english/2022_10_156_189_EN.pdf) | 2022 | 34 | 5 | 349,769 | Bench of 5 judges: separate opinions are more likely |
| 68 | [The Animal Welfare Board of India and Ors. v. Union of India…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2023/english/2023_7_426_475_EN.pdf) | 2023 | 50 | 5 | 3,688,518 | Bench of 5 judges: separate opinions are more likely |
| 69 | [Mineral Area Development Authority & Anr. v. M/s Steel Author…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2024/english/2024_8_540_560_EN.pdf) | 2024 | 21 | 8 | 263,130 | Bench of 8 judges: separate opinions are more likely |
| 70 | [Gayatri Balasamy v. M/s Isg Novasoft Technologies Limited](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2025/english/2025_4_2080_2236_EN.pdf) | 2025 | 157 | 5 | 771,433 | Bench of 5 judges: separate opinions are more likely |
| 71 | [Dbs Bank Limited Singapore v. Ruchi Soya Industries Limited A…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2024/english/2024_1_114_139_EN.pdf) | 2024 | 26 | 2 | 205,773 | Referred to a larger bench: the judges may have disagreed |
| 72 | [Bhasker & Anr. v. Ayodhya Jewellers](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2023/english/2023_7_964_976_EN.pdf) | 2023 | 13 | 2 | 452,647 | Referred to a larger bench: the judges may have disagreed |
| 73 | [Sakshi Arha v. the Rajasthan High Court and Others](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2023/english/2023_9_583_636_EN.pdf) | 2023 | 54 | 2 | 1,831,139 | Referred to a larger bench: the judges may have disagreed |
| 74 | [Pioneer Urban Land and Infrastructure Limited & Anr. v. Union…](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2019/english/2019_10_381_530_EN.pdf) | 2019 | 150 | 3 | 630,695 | Very long (150 pages) |
| 75 | [Bilkis Yakub Rasool v. Union of India & Others](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2024/english/2024_1_743_908_EN.pdf) | 2024 | 166 | 2 | 953,426 | Very long (166 pages) |
| 76 | [Tofan Singh v. State of Tamil Nadu](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2020/english/2020_12_583_874_EN.pdf) | 2020 | 292 | 3 | 3,331,199 | Very long (292 pages) |
| 77 | [Birla Institute of Technology v. the State of Jharkhand & Ors.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2019/english/2019_1_310_311_EN.pdf) | 2019 | 2 | 2 | 107,522 | Very short (2 pages) |
| 78 | [Rajasekar v. State Rep. By the Inspector of Police](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2024/english/2024_2_152_154_EN.pdf) | 2024 | 3 | 1 | 68,013 | Very short (3 pages) |
| 79 | [Reserve Bank of India & Ors. v. A.k. Nair & Ors.](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2023/english/2023_10_775_823_EN.pdf) | 2023 | 49 | 2 | 629,432 | Mid-2023, close to the change of page layout |
| 80 | [State of Punjab v. Kewal Krishan](https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com/data/pdf/year=2023/english/2023_10_1_10_EN.pdf) | 2023 | 10 | 2 | 377,785 | Mid-2023, close to the change of page layout |
| | **Total** | | **3,104** | | **46,169,859** | |

## 10. Results (2026-12-26)

**Verdict: not accepted.** Three must-pass rules (M1, M2, M3) and five quality measures were missed. No ingestion code was changed.

| | Random (63) | Targeted (17) |
|---|---|---|
| Parsed | 61 | 13 |
| Refused, with a recorded reason | 2 | 4 |
| **Judgments with at least one confirmed serious problem** | **9 (14%)** | **13 (76%)** |

"Serious problem" means: refused, any M1–M5 failure, or a wrong paragraph number. The random group is the one that estimates ordinary judgments; with 63 files the true rate could be roughly 8–25%.

### Must pass

| # | Rule | Result | Judgments |
|---|---|---|---|
| M1 | Headnote or editor's text stored as the court's words | **5, missed** | 17, 64, 67, 68, 73 |
| M2 | One judge's text inside another's paragraph | **4, missed** | 9, 64, 65, 70 |
| M3 | Text lost without a warning | **6, missed** | 7, 36, 44, 68, 72, 73 (21 pages) |
| M4 | Failure without a recorded reason | 0, passed | |
| M5 | Metadata or checksum mismatch | 0, passed | |

### Quality

| # | Measure | Limit | Random | Targeted | All 80 | Verdict |
|---|---|---|---|---|---|---|
| Q1, Q2 | Judgments that fail | 3 and 2 | 9 | 13 | 22 | **Missed** |
| Q3 | Stored numbers that are correct | 99% | 654 of 654 | 96 of 105 | 750 of 759 (98.8%) | **Missed** |
| Q4 | Printed numbers found, counting refused files as not found | 95% | 654 of 704 (92.9%) | 96 of 139 (69.1%) | 750 of 843 (89.0%) | **Missed** |
| Q4 | The same, parsed files only | – | 95.9% | 96.0% | 750 of 782 (95.9%) | For information |
| Q5 | Numbered paragraphs that start correctly, parsed files only | 95% | 95.9% | 96.0% | 95.9% | Passed for parsed files; 89.0% if refused files count |
| Q6 | Separate opinions whose start was found | 90% | 2 of 3 | 4 of 9 | 6 of 12 (50%) | **Missed** |
| Q7 | Words matching `pypdf` | 99.5% | lowest 97.9% | lowest 99.5% | | Passed: differences are joined letters ("fi", "ff") and footnote marks, where our text is the better one. By characters the lowest match is 99.8% |

Q3 to Q5 cover the 329 viewed pages only. Q5 covers numbered paragraphs; starts of unnumbered paragraphs were not scored. Outside those pages we also confirmed 19 false numbers, in 52, 54, 65, 70 and 73.

### Causes

| # | Cause | Judgments | Effect |
|---|---|---|---|
| 1 | Start sentence worded differently, such as "The following Order of the Court was passed" | 10, 18, 66, 77, 79, 80 | Refused. Safe, but not searchable |
| 2 | Judge's name not recognised as a new opinion: a "*" after the name, names over two lines, or a contents list after the name | 9, 64, 65, 70 | Words attributed to the wrong judge. In 9, one row holds 73 pages |
| 3 | Editor's last line worded differently, such as "Directions issued" | 64, 67, 68, 73 | One short editor's line stored as the court's words |
| 4 | Two cases in one PDF | 17 | The second case and its headnote are stored inside paragraph 16 of the first |
| 5 | Tables or family trees that are pictures or drawn shapes, not text | 7, 26, 36, 44, 68, 72, 73 | Missing text. Pages with under 20 words give a warning; the others give none. `pypdf` cannot read them either |
| 6 | A number in a contents table, list or quotation taken as a paragraph number | 52, 54, 65, 70, 73, 74, 75 | False number. The court's real paragraph is then merged into another |
| 7 | Numbering restarts under a case number, or "2.1" is printed like a normal paragraph | 2, 8, 12, 23, 24 | Number missed; text is kept in the paragraph above |

### What worked

- After a forced stop, the second run kept the finished files and continued. Its 8,625 rows are identical to those of a clean run.
- 0 files were downloaded again and there are no duplicate judgments.
- Every line of readable text is stored, except page headers and margin letters.

### Effect on the 50 MVP judgments

The same read-only checks were run on the main database:

- **Cause 5 is present in 5 of the 50, on 9 pages, without a warning:** `2022_4_556_588` (page 11), `2022_10_1135_1162` (pages 8, 17, 18), `2022_10_660_826` (22, 114, 157), `2024_12_923_946` (5), `2019_18_1007_1077` (26). The second is ONGC v. Afcons, and the lost table is the arbitrators' fee schedule it interprets.
- Searches for merged opinions, editor's closing lines and absent numbers found no new problem. These searches are simpler than viewing pages, so they do not prove there is none.

### Changes from the plan

- The scripts and answers are in `data/validation/`, which Git ignores, not in `backend/tools/` and `docs/`. No code was added to the project.
- The answers were locked before ingestion (SHA-256 `c4289420…5e6347`) and not changed afterwards.
- Two checks were added after the first comparison: pages with pictures or drawn shapes, and absent numbers. They found cause 5 on unwarned pages and part of cause 6.

### Corrections made while planning the fixes

The first version of these results missed the following. They were found when trying the fixes, and the figures above are corrected:
- Judgment 52 has five false numbers taken from a table, so 9 random judgments have a serious problem, not 8.
- More false numbers in 65 and 73, which had already failed for other reasons.
- A fifth MVP judgment with an unreadable table.

The fixes are proposed in `ingestion-fix-plan.md`.

### For your own check

Ten judgments drawn at random (seed 10): **2, 5, 27, 36, 55, 60, 62, 63, 74, 80.** Not done yet.

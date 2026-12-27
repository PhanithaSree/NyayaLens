# Evaluation plan

Status: **approved** by the user on 2026-12-26, with changes to the database (A1) and judgment selection (A4). Labels are explained in `product-scope.md`.

> **Updated on 2026-12-27 (`../DECISIONS.md`, CS1–CS18):** the citation-safety design is approved and its review list is built. Its steps 3 and 4 (`../ROADMAP.md`) also come before the question set (Task 1.6), because labels point to paragraphs and some paragraph numbers are unreliable. "Citation located" means only that the source exists.

## 1. Question set (Task 1.6)

40 questions, within the agreed 30–50.

| Type | Count | Tests |
|---|---|---|
| Legal issue or concept | 14 | Meaning-based search |
| Statutory provision in judgments | 8 | "Section 482 CrPC" and similar |
| Specific case | 6 | Finding a named judgment |
| Several judgments needed | 4 | Coverage |
| **Not answerable** from our data | 8 | Honest refusal |

Each record has the question, type, expected judgment CNRs and **paragraphs**, a short note on why, and who reviewed it.

**How a label names a paragraph:** by CNR, position and the SHA-256 of its text, never by the detected number, a chunk ID or a database ID. A **character range** in the original stored text is optional, for long paragraphs (CS17). It records where the relevant passage is; the metrics in section 2 still count whole paragraphs.

**Rules**

- Questions cover several of the legal domains found in the 50-judgment MVP corpus. That corpus was chosen to cover different PDF layouts (`../task-1.3-plan.md`), not by stratified sampling, and does not represent Indian case law as a whole. Results by domain are shown as counts only, because each group is small.
- Labels point to paragraphs, not chunks, so different chunkers can be compared fairly.
- I may draft questions. **You compare every expected paragraph with its PDF** (CS5). Two separate questions, two separate records (CS23):
  - *Is the paragraph relevant, and is its text on that PDF page?* This goes into the **label**, with your role and the date. It works for paragraphs without a number too.
  - *Is its number right?* This goes into the **review list**, only when a number was detected. Paragraphs nobody reviewed stay "not checked".
  - Neither says anything about the other: a relevant paragraph can have a wrong number.
- If a paragraph's text or PDF checksum changes, its label is no longer valid and needs a fresh review. The earlier review is kept (CS10).
- Drafts are written without copying the paragraph's wording.
- 25 questions are for development and 15 are held back. The held-back set is used only for final comparisons.
- New relevant paragraphs found later are reviewed and added, and all methods are scored again.
- Labels are fixed before retrieval is tuned.

## 2. Retrieval metrics

No LLM is needed, so these can run at any time without using our daily limit.

| Metric | Question it answers |
|---|---|
| Recall@5, Recall@10 | Did we find the expected paragraphs? **Main metric: Recall@10** |
| MRR@10 | How high is the first correct result? |
| nDCG@10 | Is the overall order good? |
| Precision@5 | How much of the top 5 is relevant? |
| Judgment-level Recall@10 | Right case, even if the wrong paragraph? |

A chunk counts as correct only if it covers an expected paragraph. Document type and keywords never count. Unlabelled results count as wrong, so precision is likely to be understated.

Retrieval metrics use the 32 answerable questions, split between both sets.

**Reading results:** with 32 questions, one question can change Recall by about 3 points, and by more within the smaller sets. We report results question by question, with a range from resampling, and do not call small differences improvements.

## 3. Answer evaluation (Task 1.12)

| Check | Method |
|---|---|
| Citation located | Code. Existence only, not support |
| Statement supported by its paragraph | **You**, on a 3-point scale: supported, partly, not supported |
| Correct refusal on the 8 unanswerable questions | Code, then your review |
| Wrong refusal on answerable questions | Code |
| Usefulness | Your short rating |

- One model and one prompt version for the full run, with no provider change.
- 40 questions at 5,000 tokens use the full Groq daily allowance [Estimate]. The run saves progress and can continue the next day.
- An LLM judge, such as RAGAS, may be added in Phase 2 as a second opinion, never as the ground truth. It would use more of the daily limit.

## 4. Workflow checks

Routing accuracy for each path, citation-check results on deliberately false labels, and the failure rate. Most of these are ordinary tests.

**Citation written by the LLM (check 4 of `rag-architecture.md`, section 6).** Before any answer is shown, measure it on **at least 60 labelled statements**: some with invented citations, some legitimate ones with sections, articles, dates and instrument paragraphs. Report both errors separately:

- **Missed:** an invented citation passed.
- **Wrongly removed:** a legitimate statement was rejected.

The statements used to write the rules are not used to measure them. For real answers, also count how many statements were removed and how often the result was `answer_withheld`.

Each search path needs at least one test with a **real small database**. In Law-Aware AI, a mock used the wrong method name and hid a broken step [traced, not tested].

## 5. Records for every run

- date, code version, question-set version
- number of judgments and chunks
- embedding model, chunking version and settings
- raw results for each question
- scores **by question type**, not only one average

Raw files are kept and never edited. Every score in the README names its run and index size. Failed experiments are recorded too.

## 6. Decisions

| Decision | Rule |
|---|---|
| MiniLM or bge-small (1.7) | Higher Recall@10 on the development set, confirmed on the held-back set. If the difference is within the noise, choose MiniLM |
| Keep a Phase 2 technique | It improves the development set, does not harm the held-back set, and adds acceptable delay |
| MVP ready (1.12) | Every shown citation opens a real paragraph; no unchecked paragraph number is shown; no invented case appears; the results are published as measured |

We set **no target score** before the baseline exists. A target chosen now would be a guess.

# Evaluation

**Status:** the search and the answers are measured. The answers were scored by the project owner and, for the larger part, by a second AI.

## Goal
We test NyayaLens at three levels with the same 20 questions: does the search find the right paragraphs (retrieval), are the written points supported by them (generation), and is the final output useful and correct (end to end)?

## Golden dataset
20 questions about our 50 Supreme Court judgments: 16 can be answered, 4 cannot. Each of the 16 has a short answer and its correct paragraphs, 50 in total. The questions were frozen before the first measurement ([list](../evaluation-questions.md)).

| Who | What |
|---|---|
| Claude | Found the questions and the correct paragraphs. Claude also built the search |
| Project owner | Read and approved all questions, in Claude's summary |
| A second AI assistant | Compared questions 1, 8, 9, 12 and 14 with the judgment texts |
| Project owner | Compared the expected paragraphs and key points of questions 1, 2 and 4 with the judgment PDFs on 28 December 2026, before the run of the fixed version. All were correct |
| Nobody yet | Compared the other 13 questions with an answer with the PDFs. The project owner is not a lawyer, and no lawyer was involved |

`backend/evaluation/questions.json` still says "No human has checked the PDFs yet." That sentence describes the state before the project owner's check. The file stays unchanged, because its checksum identifies the frozen questions.

The 43 [key points](key-points.md) of the golden answers were approved by the project owner on 28 December 2026 with help from a second AI assistant. Only those of questions 1, 2 and 4 were compared with the PDFs. **Completeness** is the number of key points in the answer, out of all key points of the question.

## What each metric means
- **Precision@5:** how many of the first 5 results are correct.
- **Recall@5:** how many of the correct paragraphs are in the first 5 results.
- **Hit@5:** whether at least one of the first 5 results is correct.
- **MRR@5:** 1 divided by the place of the first correct result, or 0 if there is none.
- **Groundedness:** how many of the points written by the AI passed the checks in code. The main check: is the quote really in the judgment?
- **Points shown:** how many of the points written by the AI reached the user. This is lower, because later steps also remove points.
- **Refusal:** whether a question without an answer in our judgments is refused.
- **Faithfulness:** whether the quotes really support the point. **Relevance:** whether the answer fits the question. **Correctness:** whether it matches the golden answer. **Completeness:** how many key points it covers. The project owner and a second AI scored these.

**How we count.** The search returns chunks (pieces of text). A chunk is correct only if it is listed for the question, because it holds the part of the paragraph with the answer. If two chunks of one paragraph are found, both count for precision, but the paragraph counts once for recall. This happened 2 times in the top 5 of hybrid search.

## Retrieval results
16 questions, 80 results in the top 5, 50 correct paragraphs. Percentages are averages over the questions. The counts beside them are totals, so 18/50 is not exactly 35.8%.

| Method | Precision@5 | Recall@5 | Hit@5 | MRR@5 |
|---|---|---|---|---|
| Semantic | 23.8% (19/80) | 37.6% (18/50) | 75.0% (12/16) | 0.531 |
| BM25 (words) | 21.3% (17/80) | 34.8% (17/50) | 68.8% (11/16) | 0.526 |
| Hybrid | 23.8% (19/80) | 35.8% (18/50) | 75.0% (12/16) | 0.549 |
| Hybrid + reranker | 27.5% (22/80) | 41.2% (20/50) | 68.8% (11/16) | 0.495 |
| **App now:** hybrid + named-case rule | 25.0% (20/80) | 39.0% (19/50) | 81.2% (13/16) | 0.580 |

- The methods are close. With 16 questions, one question changes Hit@5 by 6 points, so this does not prove that one method is better.
- The best possible Recall@5 is 97.7%, because question 9 has 8 correct paragraphs. Most questions have 2 or 3, so the best possible Precision@5 is also far below 100%.
- **The named-case rule** searches only the case that the question names. It changed the first 5 results of two questions. In question 15 a correct paragraph is now second; before, none was in the first 5. In question 16 the scores stayed the same.
- For questions 12, 13 and 14 no correct paragraph is in the first 5.
- The app sends the AI up to 10 passages, and for a named case also the court's final conclusions. These scores do not include that. For question 12 both correct paragraphs reach the AI; for 13 and 14 none does.
- The first measurement can be reproduced: all 64 result lists and scores (16 questions, 4 methods) are the same.

Scores for each question: [results.json](results.json).

## Answer results
The same 20 questions, each asked once per version. First version: 27 December 2026. After the fixes: 28 December 2026.

| What | First version | After the fixes |
|---|---|---|
| Answered, of those that can be answered | 15 of 16 (94%) | 15 of 16 (94%) |
| Not answered, although an answer exists | Question 3 | **Question 1** |
| Correctly refused, of those without an answer | 4 of 4 | 4 of 4 |
| Points written by the AI | 66 | 68 |
| Removed by the code checks | 24 | 2 |
| **Groundedness:** passed the code checks, of those written | 42 of 66 (64%) | 66 of 68 (97%) |
| **Points shown to the user**, of those written | 40 of 66 (61%) | 63 of 68 (93%) |
| Shown quotes from an expected paragraph | 26 of 43 (60%), in 11 of 16 questions | 45 of 82 (55%), in 12 of 16 questions |
| Requests to Groq | 35 | 34, and 1 to read the limit |
| Tokens | 90,424 | 102,140 |
| Median time per question | 2.0 s | 2.8 s |
| Slowest question | 12.1 s (question 1) | 10.7 s (question 6) |
| Cost | No money | No money |

**How to read this**
- **Question 1 got no answer.** One of its two correct paragraphs was among the passages, in third place, but the AI wrote no point.
- **Fewer removals do not mean that the AI became more careful.** In the first version the AI copied the quotes, and 23 of the 24 removals were changed quotes. Now code inserts the stored sentence, so this error can hardly happen.
- **Groundedness says that a quote is real, not that it supports the point.** Questions 4 and 14 below show the difference.
- **The same questions were used to find the problems.** A better score is partly expected and does not show how new questions would do.
- **The laptop slept during the run.** The run then continued, and no question was asked twice. Some times may be too long: 6.9 of the 10.7 seconds of question 6 were our own search.
- Points that passed the code can still be removed later, by the AI check or as repeats: 2 in the first version, 3 after the fixes.
- A quote from another paragraph is not always wrong.

All 20 answers with their quotes: [final-outputs.md](final-outputs.md). Numbers for each question: [results.json](results.json).

**First version, review by hand.** The project owner reviewed 15 of the 40 points ([sheet](../answer-review-sheet.md)): 13 of 16 quotes got the same result as the AI check, and the AI was more lenient on the other 3. Before that, the owner had seen a second AI assistant's opinion on exactly these 3.

## Quality scores
The 16 questions that can be answered, scored after the run by comparing the answers with the golden answers.

| Metric | Result | What it counts |
|---|---|---|
| **Faithfulness** | 33 of 49 scored points (67%) | Points that their quotes fully support. The other 16 are partly supported |
| **Answer relevance** | 0.88 | Average of 16 answers: yes = 1, partly = 0.5, no = 0 |
| **Correctness** | 0.78 | Average of 16 answers: correct = 1 (10 answers), partly = 0.5 (5), wrong = 0 (1) |
| **Completeness** | 29 of 43 key points (67%) | 0.68 as an average per question |

**Who scored what**

| Who | Answers | Points |
|---|---|---|
| Project owner | 5 (questions 2, 6, 11, 12 and 16) | 8, of which 7 are fully supported |
| Claude, as a second AI | 10 | 41, of which 26 are fully supported |
| By rule | 1: question 1 is 0, because no answer was shown | None |
| Not scored | None | 14 of the 63 shown points, all in the owner's 5 answers |

- **Most scores come from an AI.** Claude also helped to build NyayaLens, so it is not an independent judge.
- **The owner's scores are not fully independent.** Claude explained some legal wording before the owner scored. After seeing Claude's scores, the owner changed one point score and two key point counts. The first scores are saved too.
- **Nobody who scored is a lawyer.**

All scores with their reasons: [evaluation-report.xlsx](evaluation-report.xlsx) and [scores.json](scores.json).

## The app's own AI check, compared with these scores
In the app, a second AI call says whether each quote supports its point. We compared its opinion with the 49 scored points. For a point with several quotes, the best opinion counts, as in the app.

| | App: full support | App: partly |
|---|---|---|
| **Our score: supports** (33) | 29 | 4 |
| **Our score: partly** (16) | **7** | 9 |

| | Same result | App more lenient | App stricter |
|---|---|---|---|
| All 49 points | **38 (78%)** | **7 (14%)** | 4 (8%) |
| Scored by the owner (8) | 7 | 0 | 1 |
| Scored by Claude (41) | 31 | 7 | 3 |

- **The app's check missed 7 of the 16 weak points:** question 4 point 3, question 5 points 1 and 3, question 7 point 4, and question 14 points 1, 2 and 4. Both known problems below are among them.
- A check that always says "full support" would already agree on 33 of 49 points (67%), so 78% is only a little better.
- Points that the app's check removed were not scored, so its removals are not measured here.
- These scores are not proven to be right either. No score was changed because of this comparison.

## Known problems in the answers
Found by comparing two answers with the stored judgment text after the run. Not fixed in version 1.

- **Question 4, a rule that was struck down.** One point says that registration is refused without the original deed, unless a revenue record is produced. The quote is real (K. Gopi, paragraph 13), but there the court only describes Rule 55A(i) of the Tamil Nadu Registration Rules. The court declares this rule invalid in paragraph 16 and sets the judgments below aside in paragraph 17. The answer does not say so.
- **Question 14, a lawyer's argument shown as the court's view.** Quotes 1 and 3 come from paragraph 6 of Skill Lotto, which gives the arguments of the government's lawyer. The app labels them "The judges' own reasoning", and the first point says "the Court held". The court later reached the same result in its own words (paragraphs 48, 49, 61 and 62), so the conclusion is right but the source is wrong.

## Limits
- 20 questions and 50 judgments are a small test. The results are not valid for Indian law in general.
- Claude made the questions and the search, so the questions may suit the search.
- The fixed version was tested with the questions that we had used to find the problems.
- Only questions 4 and 14 were compared with the full judgment text after the run. The scores compare points with their quotes, so other answers can have similar problems.
- A paragraph that is correct but not in our list counts as wrong.
- The AI check and the scores can be wrong. Most scores come from an AI, and nobody who scored is a lawyer.

## How to run it
In `backend/`, with the virtual environment active:

```
python -m evaluation.retrieval_metrics   # Retrieval. Asks no AI, needs no key
python -m evaluation.final_run           # The 20 answers, on Groq's free plan
```

The second command first reads how many requests are left and stops if they may not be enough. It saves each answer at once. If it stops, start it again: saved questions are not asked again. It needs at most 41 requests and 150,000 tokens.

## Appendix: K=10

| Method | Precision@10 | Recall@10 | Hit@10 | MRR@10 | MAP@10 | nDCG@10 |
|---|---|---|---|---|---|---|
| Semantic | 20.6% (33/160) | 67.0% (32/50) | 81.2% (13/16) | 0.537 | 0.339 | 0.479 |
| BM25 | 15.0% (24/160) | 47.6% (24/50) | 87.5% (14/16) | 0.550 | 0.296 | 0.404 |
| Hybrid | 17.5% (28/160) | 54.3% (27/50) | 81.2% (13/16) | 0.559 | 0.323 | 0.441 |
| Hybrid + reranker | 17.5% (28/160) | 53.2% (26/50) | 75.0% (12/16) | 0.503 | 0.314 | 0.425 |
| App now | 18.1% (29/160) | 57.4% (28/50) | 87.5% (14/16) | 0.591 | 0.339 | 0.465 |

- **MAP@10** is higher when all correct paragraphs come early. **nDCG@10** is similar, but a late place costs less.
- In both, a second chunk of the same paragraph gives no extra credit, and correct paragraphs that share one chunk count as one.
- In the first 10 results, semantic search alone found more correct paragraphs than the app's search (32 against 28).

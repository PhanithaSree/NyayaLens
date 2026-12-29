# NyayaLens

A research assistant that answers legal questions from 50 Indian Supreme Court judgments and shows the court's own words for every point.

**[Live demo](https://nyayalens-kqwy.onrender.com)**: the saved answers open at once. The live server may need a few minutes to wake up, and live questions are limited each day.

![A question going through NyayaLens, from the page to the checked answer](docs/images/animation.gif)

> **Research assistant, not legal advice.** The points are written by an AI and can be wrong. Read the judgment before you rely on them.

## The problem

An AI can write a legal answer that sounds right but cites a case that does not exist, or a quote that the court never wrote. The reader sees this only by opening every judgment.

**What NyayaLens does differently**

- **The AI never writes a quote.** It names a sentence, and code inserts the stored text of that sentence.
- **Code checks every quote** against the database before it is shown. A point with a failed quote is removed.
- **Doubt is visible.** If a paragraph number is not safe, you see the PDF page and "paragraph number not verified".
- **It can refuse.** If the passages do not answer the question, or you name a case that is not in the database, it says so.

The code check shows that a quote is really in the judgment. It does **not** prove that the quote supports the point. A second AI call gives an opinion on that, and it can be wrong too.

## How it works

![Architecture: preparing the data once, and answering every question](docs/images/1-architecture.png)

![Flowchart: the path of one question, with every place where it can stop](docs/images/flowchart.png)

1. **Route:** code stops input that is clearly not a legal question, and looks for the name of a case.
2. **Retrieve:** code searches by meaning and by words, joins both results, and picks up to 10 passages.
3. **Answer:** the AI writes short points and gives the ID of the sentence behind each one (first AI call).
4. **Verify:** code inserts the stored sentences, compares them with the database and removes points that fail.
5. **Support:** the AI gives its opinion on whether each quote supports its point (second AI call).
6. **Finish:** code puts the direct answer first, removes repeated points and returns the result.

If nothing is left to show at any step, a fallback says why. There are never more than two AI calls for one question.

## Why the AI returns sentence IDs

In the first version, the AI copied the quotes itself. We ran 20 questions on 27 December 2026:

| Points in the first run | Number |
|---|---|
| Written by the AI | 66 |
| Removed by the code check | 24 |
| ...of these, because a quote was not word for word in the judgment | 23 |
| Removed by the AI support check | 2 |
| Shown | 40 |

The check worked, but about one point in three (23 of 66) was lost because of a changed or shortened quote. So every sentence sent to the AI now has an ID, such as `S12`. The AI returns only the ID, and code inserts the stored sentence. The word-for-word check stays as a safety test.

After this change, 2 of 68 points were removed by the code check, and none because of a changed quote.

## Evaluation

20 questions, frozen before the first measurement: 16 can be answered from the 50 judgments and 4 cannot. The 16 have 50 correct paragraphs in total.

**Search: the first 5 results for the 16 questions**

| Method | Precision@5 | Recall@5 | Hit@5 | MRR@5 |
|---|---|---|---|---|
| Semantic | 23.8% (19/80) | 37.6% (18/50) | 75.0% (12/16) | 0.531 |
| BM25 (words) | 21.3% (17/80) | 34.8% (17/50) | 68.8% (11/16) | 0.526 |
| Hybrid | 23.8% (19/80) | 35.8% (18/50) | 75.0% (12/16) | 0.549 |
| Hybrid + reranker | 27.5% (22/80) | 41.2% (20/50) | 68.8% (11/16) | 0.495 |
| **In the app:** hybrid + named-case rule | 25.0% (20/80) | 39.0% (19/50) | 81.2% (13/16) | 0.580 |

Percentages are averages over the questions, and the counts are totals, so they can differ a little. With only 16 questions, small differences prove nothing. Claude Code prepared the questions and the correct paragraphs, and the project owner approved the questions. The project owner compared questions 1, 2 and 4 with the PDFs on 28 December 2026, before the run of the current version. The other 13 questions with an answer were not compared with the PDFs, and no lawyer has checked any of them.

**Answers: the same 20 questions, before and after the fixes**

| What | First version | Current version |
|---|---|---|
| Answered, of those that can be answered | 15 of 16 | 15 of 16 |
| Correctly refused, of those without an answer | 4 of 4 | 4 of 4 |
| Groundedness: points that passed the code checks | 42 of 66 (64%) | 66 of 68 (97%) |
| Points shown to the user | 40 of 66 (61%) | 63 of 68 (93%) |
| Tokens for all questions | 90,424 | 102,140 |
| Median and slowest time | 2.0 s and 12.1 s | 2.8 s and 10.7 s |

Groundedness rose mainly because code now inserts the quotes. It shows that the quotes are real, **not** that the answers are right. The same questions were used to find the problems, so new questions may do worse. The laptop slept during the second run, so some times may be too long.

**Quality of the current answers, for the 16 questions that can be answered**

| Metric | Result |
|---|---|
| Faithfulness: points fully supported by their quotes | 33 of 49 scored points (67%) |
| Answer relevance | 0.88 of 1 |
| Correctness | 0.78 of 1 |
| Completeness: key points covered | 29 of 43 (67%; 0.68 per question) |

**Who scored:** the project owner scored 5 answers and 8 points, and Claude, as a second AI, scored 10 answers and 41 points. Question 1 is 0 by rule, and 14 shown points were not scored. The owner's scores are not fully independent, because Claude explained some legal wording first. Nobody is a lawyer.

**The app's own AI check** gave the same result on 38 of the 49 points (78%). It was more lenient on 7 and stricter on 4.

**Full report with every score:** [evaluation-report.xlsx](docs/evaluation/evaluation-report.xlsx)

All 20 answers with their quotes: [final-outputs.md](docs/evaluation/final-outputs.md). What each metric means, how we count and the limits: [docs/evaluation](docs/evaluation/README.md).

## Main decisions and trade-offs

| Decision | Why | What we give up |
|---|---|---|
| **SQLite** | One file and no server. Enough for one user and 50 judgments on a computer with 8 GB of RAM | Not ready for many users or several servers. We reviewed PostgreSQL for the public demo and kept SQLite, because the demo only reads |
| **NumPy search** | Compares the question with all 2,743 pieces of text, so it is exact. Easy to read, and no vector database is needed | We write filters ourselves. It gets slower as the data grows |
| **Hybrid search** | Search by meaning helps with everyday words. Search by words helps with names and section numbers | On our 16 questions it was not clearly better than semantic search alone |
| **No reranker** | Mixed result: better Precision and Recall, worse Hit and MRR, and about 1.2 seconds more per question | Some correct paragraphs stay lower in the list |
| **Low AI freedom** | Temperature 0, a fixed answer format, sentence IDs only, and at most two calls. Every reply is checked | Answers are short points, not flowing text. Good points can be removed |

All decisions, also the rejected ones: [docs/DECISIONS.md](docs/DECISIONS.md).

## Tech stack

| Part | Tools |
|---|---|
| Backend | Python 3.11, FastAPI, Pydantic, SQLAlchemy, Alembic, SQLite |
| PDF text | pypdfium2 |
| Search | bge-small-en-v1.5 on ONNX Runtime, NumPy, BM25 in SQLite FTS5, reciprocal rank fusion |
| Answer flow | LangGraph; `openai/gpt-oss-120b` on Groq's free plan, called with httpx |
| Frontend | React 19 (JavaScript), Vite, Material UI, Axios |
| Tests | pytest, Ruff, Vitest, ESLint |

## Setup on Windows

You need 64-bit Windows, [Python 3.11](https://www.python.org/downloads/), [Node.js](https://nodejs.org) 22.12 or newer, Git, and about 1 GB of free space. Use PowerShell.

**1. Install the backend.** From the project folder:

```powershell
cd backend
py -3.11 -m venv .venv
.venv\Scripts\python -m pip install --require-hashes --only-binary :all: -r requirements.lock
.venv\Scripts\python -m pip uninstall -y setuptools
```

The last line removes an old package that Python can add by itself. It has known security problems, and nothing here needs it.

**2. Prepare the data.** Still in `backend`, one after the other:

```powershell
.venv\Scripts\python -m alembic upgrade head
.venv\Scripts\python -m app.ingestion
.venv\Scripts\python -m app.numbering
.venv\Scripts\python -m app.chunking
.venv\Scripts\python -m app.embedding bge-small-512-v1
```

These commands create the database, download 50 judgments (about 26 MB with their details), check the paragraph numbers, cut the text into pieces, and turn the pieces into vectors. The last one downloads a model of 133 MB and is the slowest: in our test it took about 9 minutes. No account is needed. If a command stops midway, run it again.

**3. Add a Groq key.** Answers need a free key from [console.groq.com](https://console.groq.com). Copy the example file, open `.env`, remove the `# ` before `NYAYALENS_GROQ_API_KEY=` and put your key after the `=`:

```powershell
Copy-Item .env.example .env
notepad .env
```

Your question and the matching passages are sent to Groq, so do not type private details. `.env` is not in Git. Never share it.

**4. Start the backend:**

```powershell
.venv\Scripts\python -m uvicorn app.main:app
```

**5. Start the page.** In a second PowerShell window, from the project folder:

```powershell
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173>. The API is described at <http://127.0.0.1:8000/docs>.

**Run the tests**

```powershell
# In backend
.venv\Scripts\python -m pytest
.venv\Scripts\python -m ruff check .

# In frontend
npm test
npm run lint
npm run build
```

## Limits

- Only 50 judgments, from 2019 to 2025. No Acts, no High Courts, and no check whether a judgment is still good law.
- The search often misses correct paragraphs, as the table above shows.
- **Question 1 of our test gets no answer**, although the judgments have one and the search found a correct paragraph.
- **A real quote can still mislead.** In question 4, one point repeats a state rule without saying that the court struck it down. In question 14, two quotes are the arguments of the government's lawyer, but the app labels them as the court's reasoning. [Details](docs/evaluation/README.md#known-problems-in-the-answers)
- **The app's own AI check misses weak points.** It said "full support" for 7 of the 16 points that we scored as only partly supported.
- Who is speaking in a quote (the court, a party or an earlier judgment) is partly the AI's opinion.
- The text is read from PDFs, so small errors are possible, such as a missing space.
- Groq's free plan limits how many questions can be asked in a day.
- It is made for one user on one computer, without a login. The public demo is a small version with daily limits. On 29 December 2026, two new live questions took its server 3.7 and 2.9 seconds. Its wake-up time was not measured yet. Details: [docs/deployment.md](docs/deployment.md).

## Future work

| Version | Plan |
|---|---|
| **v1.1** | Better search for the right paragraph, and the problems of questions 1, 4 and 14 above |
| **v1.2** | Traces of each question, and a small dashboard |
| **v2** | An MCP server with two tools: `search_judgments` and `verify_quote` |
| **v3** | Comparison of cases, with a report |

## Data source and licence

The judgments come from the [Indian Supreme Court Judgments](https://registry.opendata.aws/indian-supreme-court-judgments/) dataset on AWS Open Data, licensed under [CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/). It is built from the court's eSCR portal. We extracted, cleaned and split the text, so it can differ from the PDF. The PDFs are not in this repository.

The code is under the [MIT licence](LICENSE). The judgments, and text quoted from them in this repository, are CC-BY-4.0 and are **not** covered by MIT.

## How it was built

Built with Claude Code as an AI coding assistant. I set the scope, made the design decisions, approved each step and led the evaluation.

**NyayaLens is a research assistant, not legal advice.** For a real case, ask a qualified lawyer.

# NyayaLens

A research assistant that answers legal questions from 50 Indian Supreme Court judgments and shows the court's own words for every point.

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

This change was made after the first run. Its effect is not measured yet.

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

**Answers of the current version**

> **NOT MEASURED YET.** The results will be added here after the run.

What each metric means, how we count, the results of the first version and the limits: [docs/evaluation](docs/evaluation/README.md).

## Main decisions and trade-offs

| Decision | Why | What we give up |
|---|---|---|
| **SQLite** | One file and no server. Enough for one user and 50 judgments on a computer with 8 GB of RAM | Not ready for many users. PostgreSQL is to be reviewed before any public version |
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
- A real quote can still be used for a wrong point. The AI's own check can miss this.
- Who is speaking in a quote (the court, a party or an earlier judgment) is partly the AI's opinion.
- The text is read from PDFs, so small errors are possible, such as a missing space.
- Groq's free plan limits how many questions can be asked in a day.
- It runs on one computer, for one user, without a login.

## Future work

- Measure the answers of the current version.
- Search again inside the best judgment, to find the right paragraph more often.
- Separate the arguments of the parties from the reasoning of the court.
- Show the PDF beside the answer, with the quote marked.
- Add Acts, but only from a source that permits it.

## Data source and licence

The judgments come from the [Indian Supreme Court Judgments](https://registry.opendata.aws/indian-supreme-court-judgments/) dataset on AWS Open Data, licensed under [CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/). It is built from the court's eSCR portal. We extracted, cleaned and split the text, so it can differ from the PDF. The PDFs are not in this repository.

The code is under the [MIT licence](LICENSE). The judgments, and text quoted from them in this repository, are CC-BY-4.0 and are **not** covered by MIT.

## How it was built

This is a portfolio and learning project, built with the help of [Claude Code](https://claude.com/claude-code). Claude Code wrote most of the code. The project owner made the main decisions, gave the logic for joining the two searches (RRF) and reviewed the work.

**NyayaLens is a research assistant, not legal advice.** For a real case, ask a qualified lawyer.

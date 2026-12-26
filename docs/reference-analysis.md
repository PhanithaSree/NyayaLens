# Reference analysis

## 1. Nyaya – Legal Research Assistant

- Repository: https://github.com/sanskar-94/legal-research-assistant
- Inspected: commit `61e4552` (2 November 2026), on 26 December 2026
- Method: read the source and recorded results; ran small independent checks on the result files, mapping table and splitting regexes. The application, its tests and its index build were **not** run.

### Summary

A clean, well-commented Python RAG pipeline with a command-line interface. Its structure is a good model for our MVP. Its citations, however, only prove that a source *number* was valid, and its corpus and retrieval metric are weaker than the headline figures suggest.

### Facts

| Area | What the code does |
|---|---|
| Stack | Python, Pydantic, ChromaDB, Sentence Transformers, OpenAI-compatible client. No LangChain, LangGraph, web API or relational database |
| Flow | IPC/BNS lookup → query classification → semantic + exact-match search → weighted RRF → authority re-ranking → top 4 → LLM → citation parsing → confidence score |
| Corpus | Five Hugging Face datasets; README reports 112,555 chunks. India Code and Indian Kanoon downloads are optional |
| PDF parsing | PyMuPDF, with Tesseract OCR for pages under 50 characters |
| Chunking | By section, article or numbered paragraph. About 450 estimated tokens, 800 max, 50 overlap |
| Embeddings | `all-MiniLM-L6-v2` |
| Keyword search | Exact substring match on section numbers, citations and party names, ordered by embedding similarity. **Not BM25** |
| Re-ranking | 0.50 semantic + 0.25 RRF + 0.25 authority. No cross-encoder |
| LLM | Nemotron through NVIDIA's API, or a locally fine-tuned SmolLM2-135M |
| Citations | The model writes `[SOURCE_N]`; code checks that N is within the list sent |
| UI | Command line only. A Streamlit UI existed and was removed on 1 November 2026 |
| Tests | 240 test functions; README says 300 tests, which may count parameterised cases. No CI configuration |
| License | **None found.** Treat the code as unavailable for reuse |

### Strengths worth learning from (ideas only)

1. **One module per stage, one result object.** Dependencies are passed in, so tests can mock the vector store and LLM.
2. **Useful partial results.** With no LLM key, or after an LLM failure, it still returns the retrieved sources.
3. **Search weights depend on query type.** "Section 302" leans on exact match; conceptual questions lean on semantics.
4. **Whole-identifier matching.** "Article 21" does not match "Article 210".
5. **Repeatable indexing.** Chunk IDs are deterministic, so re-running updates rather than duplicates.
6. **Retrieval ablations** use one cached candidate pool, so configurations are compared fairly.
7. **An honest limitations section** in the README.

### Problems found

**Citations and evidence**

1. **Paragraph numbers are lost.** The judgment splitter removes the number it splits on: a test input of `12. The appeal is allowed.` came out as `The appeal is allowed.` The metadata has a paragraph field, but the chunker never fills it and the vector store does not save it. Pinpoint citation is therefore impossible.
2. **Citation validation is only a range check.** `[SOURCE_2]` passes if at least two sources were sent, even if source 2 says something else. A word-overlap support check exists, but only in evaluation; users never see it.
3. **The hallucination metric skips 16 hard-coded case-name fragments**, including Kesavananda Bharati and Maneka Gandhi. Those names are never flagged when unsupported, and several are test questions.

**Corpus**

4. **Q&A pairs are treated as law.** Question-and-answer records are labelled statute, constitution or judgment by keyword. Anything labelled statute or constitution gets the maximum authority score of 1.0.
5. **Most judgment metadata is missing.** The Hugging Face judgments are loaded with an empty case name. The README acknowledges this.
6. **Citation count never affects ranking.** The README lists it as a signal, but it is not stored in the index, so every judgment gets the default value.

**Chunking and embedding**

7. **Chunks can exceed the embedder's limit.** MiniLM's configured maximum is 256 tokens; chunks may reach about 800. Text past the limit is not represented in the vector. Length is also estimated as words × 1.3 rather than measured.

**Evaluation**

8. **Retrieval precision is very lenient.** A chunk counts as relevant if it has the expected document type *or* any one expected keyword, such as "punishment". On the 10 case-lookup questions:

   | Run | Retrieval precision | Questions answered with a valid citation |
   |---|---|---|
   | B | 1.00 | 20% |
   | C | 1.00 | 50% |
   | D | 1.00 (keyword-only: 0.57) | 40% |

9. **Some recorded Run A values cannot be what their labels say.** `Hit@4` for one question must be 0 or 1, and `P@4` a multiple of 0.25. All 49 recorded values of each break that rule (for example `Hit@4` = 0.8213). The cause is unknown; we should not cite those fields.
10. **No labelled correct sources.** Questions list keywords and document types, not the judgment or paragraph that answers them, so true recall cannot be measured.

**Legal mapping**

11. **The IPC/BNS table is thin.** It has 63 rows with no exact/partial flag, source link or effective dates, and no CrPC/BNSS or Evidence Act/BSA mapping. Sedition (IPC 124A) → BNS 152 is presented as a plain correspondence although the offence was reworded. IPC 377 is described simply as "decriminalised", but *Navtej Singh Johar* read it down only for consensual acts between adults.

**Security**

12. **No prompt-injection defence** was found: retrieved text enters the prompt with no instruction to treat it as data. There is also no query length limit.
13. **The Indian Kanoon script scrapes HTML with a browser User-Agent.** We should not follow this; use permitted datasets.

### What NyayaLens should do differently

| Nyaya | NyayaLens | Where |
|---|---|---|
| Source number is in range | Judgment and paragraph exist in our database, and the paragraph was actually retrieved | 1.9 |
| Paragraph numbers dropped | Paragraph and page kept from parsing to UI | 1.3, 1.4 |
| Estimated token counts | Counted with the model's tokenizer; chunks fit | 1.4 |
| Mixed Q&A corpus | Primary judgments with recorded source | 1.3 |
| Keyword or type relevance | Expected judgment and paragraph, reviewed by hand | 1.6 |
| Substring search | BM25 plus exact identifier matching, each measured | Phase 2 |
| Plain mapping table | Relation type, official source and dates | Phase 3 |
| Command line | API and React UI with openable citations | 1.10, 1.11 |

Passing our citation check will still not prove that a paragraph *supports* a claim. That is a separate Phase 3 check, and the UI must not blur the two.

### Not accessible or not verified

- The built vector index (about 1.7 GB) and fine-tuned model weights are not in the repository.
- Test results, answer quality and speed were not reproduced.
- Source datasets were not opened; statements about them come from the loading code and README.
- The project report PDF was not reviewed.
- How many real chunks exceed 256 tokens was not measured.

## 2. Ratio – Indian Legal RAG Engine

- Repository: https://github.com/rasinmuhammed/ratio
- Inspected: commit `d5718b6` (18 September 2026), on 26 December 2026
- Method: **static reading only.** No Ratio code was executed. Items marked *(traced)* were worked out by following the code by hand, not observed in a running system. Measured results are Ratio's own; its labels and result files are not in the repository, so we could not check them.

### Summary

Ratio's strongest part is its research log, `retrieval_notes.md`, which records failures as carefully as wins. Its retrieval design is well ahead of Nyaya's. The weak point is the gap between what was measured and what the deployed app does: several advertised features are not connected, or are undermined by a later change.

### Facts

| Area | What the code does |
|---|---|
| Stack | Python, FastAPI, NumPy, Sentence Transformers, SQLite, Next.js. Vectors are `.npy` files searched in memory: no vector database. LangChain appears only in one RAGAS script; no LangGraph |
| Corpus | OpenNyAI InJudgements (Hugging Face): 11,970 rows, 10,588 distinct judgments after removing duplicates |
| Chunking | Numbered paragraphs → blank lines → sentences → hard split. 450 tokens, **counted with the model's tokenizer**; 200-character overlap |
| Chunk header | Court, title and case number, plus an optional LLM-written case summary |
| Embeddings | `bge-small-en-v1.5` (512-token input) with its recommended query prefix |
| Retrieval | Router → exact identifier lookup, or BM25 + dense with RRF → `bge-reranker-base` over 50 candidates → authority multiplier |
| Voice labels | Regex marks each passage as argument, holding, both or neither |
| Generation | Groq by default; three other providers. 6,000-unit context budget |
| Agent | Hand-written tool loop: search, explore network, submit answer; up to 5 turns |
| Corrective step | After a refusal, splits the question, retrieves again and regenerates |
| Tests | 210 test functions; the five most recent CI runs passed. The retrieval evaluation is not part of CI |
| License | **MIT.** Reuse is allowed with the copyright notice. Our rule is still to learn, not copy |

### Their most useful measurements

Conceptual questions, 25 LLM-written questions on a 6,476-chunk sample index, k = 5:

| Method | Recall | MRR |
|---|---|---|
| Dense only | 0.440 | 0.263 |
| HyDE (search with an LLM-written passage) | 0.360 | 0.198 |
| BM25 | 0.720 | 0.561 |
| Hybrid + cross-encoder | **0.800** | **0.597** |

Twenty-five questions is a small set, so treat this as direction rather than proof.

Other findings worth carrying forward:

- **Identifier queries need lookup, not ranking.** "AIR 1974" and "AIR 1006" look nearly identical to an embedding model. On these queries plain hybrid scored below BM25 alone.
- **Silent truncation is real.** With an earlier 256-token model, 34% of their chunks were cut without any error. This supports our proposal P2.
- **A legal-specific embedding model lost** to `bge-small` on their data, in a small 669-chunk test.
- **Similarity scores cannot detect irrelevant questions.** Nonsense text scored higher than a coherent off-topic question, so a simple score threshold will not work as our fallback trigger.
- **Small indexes flatter results.** BM25 fell from 62.7% to 52.4% of achievable recall when the corpus grew 64 times.

### Strengths worth learning from

1. **Tokenizer-measured chunks**, with truncated chunks counted and reported at build time.
2. **Separating who is speaking.** Judgments record losing arguments beside the court's findings; citing counsel's submission as law is a serious error Nyaya does not address.
3. **A citation field required by the output schema**, so a claim without a source cannot be produced. Their 15-question test reported 0% uncited claims and 91.2% citation precision, though 6 of the 15 were refusals, leaving 9 answers.
4. **Claim-level support checking** with a different model from the one that wrote the answer.
5. **Metrics split by question type**, so one average cannot hide a weakness.
6. **Safe caching.** Identifier questions match only on exact text; other questions need 0.97 similarity.
7. **Resumable indexing**, and a check that the index and query use the same embedding model.

### Problems found

**Retrieval**

1. **Exact matches are not ranked** *(traced)*. Lookup returns chunks in corpus order and keeps the first k. "Is a dying declaration enough under Section 302?" would fill every slot with the first chunks mentioning Section 302, and semantic search never runs. Their labels only use strings found in 2–12 chunks, so evaluation cannot reveal this.
2. **The router misses common forms** *(traced)*. It needs a capital S in "Section", ignores SCC citations, and does not tell Section 302 of the IPC from Section 302 of another Act. `AIR 1974 Patna 164` is reduced to `AIR 1974`, which is a year rather than a case.
3. **Authority weighting is partly inactive** *(traced)*. It looks for codes such as `high_court_db` in a field holding names such as "Patna High Court", so High Courts get the default weight. The citation bonus reaches its cap at 7 citations, while the corpus median is 6. The README says this feature is unmeasured, and no test covers it.

**Evidence and citations**

4. **LLM-written summaries are stored inside the source text.** When summaries are built, the model, the voice classifier and the support checker all see generated text as though it were the judgment. A summary saying "the court held that…" makes counsel's argument register as a holding *(traced)*.
5. **The citation schema is not used by the app.** Only the audit script calls it. The API and agent use ordinary text answers, yet the website presents the schema's 0% and 91.2% figures as product behaviour.
6. **Invalid citations are detected but not shown.** The agent endpoint returns them; the web page never reads them.
7. **No paragraph identity.** Numbers usually remain in the text, but paragraph number is not stored as a field. Links go to the whole judgment.
8. **The `/stream` endpoint drops the grounding rules** *(traced)*. It sends the sources as the system message and omits the actual system prompt. The current web page uses a different endpoint.
9. **Wider context crowds out sources** *(traced)*. `/query` expands each hit to three chunks, about 5,600 characters, but the 6,000 budget counts characters, not tokens. Typically one source fits where six were requested.

**Precedent and graph**

10. **Overruling detection is unsafe** *(traced)*. It looks for words within 200 characters, so "has *not* been overruled" is marked overruled, and when one case overrules another, both are marked.
11. **SCC citations lose their volume number** *(traced)*. `(1998) 2 SCC 341` and `(1998) 7 SCC 341` become the same key, so a warning about one case can attach to another.
12. **The "citation network" is not a citation network.** It links chunks with similar embeddings, but the agent is told it contains citations. This is precisely what our rule against inferring precedent status from similarity forbids.

**Evaluation and claims**

13. **The headline exact-match result is circular.** The labels and the router use nearly the same patterns, so a perfect MRR of 1.000 is expected. The notes say so openly; the README table does not.
14. **"Labelled by hand" does not match the scripts.** The 288 exact queries are generated by pattern matching and the 25 conceptual ones by an LLM.
15. **Results and scale come from different indexes.** The README table was measured on the small sample index, while the text describes 414,122 chunks and the website 580,939.

**Interface and security**

16. **The web page blocks ordinary legal questions** *(traced)*. Its maths filter rejects any text with "what is" followed later by a digit, including "What is Section 302 IPC?".
17. **Mixing endpoints can break the cache** *(traced)*. `/query` and `/agent_stream` share one cache but store different shapes.
18. **Security gaps:** no prompt-injection defence; the rate limit trusts a header the caller can set; `/submit_correction` has no login, rate limit or size limit; the streaming endpoints have no query length limit; full queries are stored in the audit log.

### Nyaya and Ratio compared

| | Nyaya | Ratio |
|---|---|---|
| Fits embedder limit | No guarantee | Yes, measured |
| Keyword search | Substring match | BM25 + exact index |
| Re-ranking | Weighted formula | Cross-encoder |
| Paragraph number stored | No | No |
| Citation check at run time | Number in range | Number in range |
| Knows who is speaking | No | Yes, by regex |
| Evaluation labels | Keywords | Chunk IDs, but generated |
| Reuse license | None | MIT |

**Neither project can cite a verified paragraph.** That remains the clearest gap for NyayaLens to fill.

### Candidate proposals for Task 0.5

Reviewed in Task 0.5; the proposed verdicts are in `DECISIONS.md`.

| Idea | Evidence | Would affect |
|---|---|---|
| Store original text, header and generated text in separate fields; only original text can be evidence | Problem 4 | 1.2, 1.4 |
| Require citations in the output schema, in the path users actually use | Strength 3, problem 5 | 1.8 |
| Do not use a similarity threshold alone to trigger fallback | Nonsense query test | 1.9 |
| Record an argument / holding label for passages | Strength 2 | Phase 2 or 3 |
| Combine identifier *filtering* with semantic ranking, never a bare lookup | Problem 1 | Phase 2 |
| Report evaluation by question type, with index size beside every result | Problems 13, 15 | 1.6, 1.7 |
| Precedent status stays "not verified" unless a reliable source states it | Problems 10–12 | Phase 3 |

Ratio's corrective step makes two extra LLM calls, three in total, which exceeds our limit of two per question. Our MVP fallback should explain the missing evidence instead of retrying.

### Not accessible or not verified

- Index, labels, summaries, treatment data and evaluation outputs are excluded from the repository.
- Neither the live website nor its API was tested, so we do not know which index it serves.
- Tests were not run locally; we relied on the public CI status.
- *(Traced)* items should be confirmed by a test before being quoted as proven bugs.
- **For Task 0.4:** the InJudgements dataset is listed on Hugging Face as Apache-2.0, about 293 MB to download, with access terms to accept first. It is a possible alternative source, not yet evaluated.

## 3. Law-Aware AI

- Repository: https://github.com/Neerajdec2005/Law-Aware-AI
- Inspected: commit `ccbbc7b` (23 March 2026, the only commit), on 26 December 2026

**How to read sections 3–6.** No code from these four repositories was executed, and no app or test suite was run.

- **[Verified]**: confirmed directly in the source or files, by search, or by our own measurement.
- **[Traced]**: behaviour worked out by following the code by hand. Likely, but confirm with a test before quoting it as a bug.
- **[README only]**: claimed in the README, with no supporting code found.

### Summary

This is the only reference project that uses LangGraph, and its graph is a useful, readable example of routing. The knowledge graph behind it cannot answer queries as written, and the workflow hides that failure from the user. Its main value to us is as a list of failures to design against.

### Facts [Verified]

| Area | What the code does |
|---|---|
| Stack | Python, LangGraph, LangChain (Groq), ChromaDB, Neo4j, Flask. Also includes a Web3 connection unrelated to legal research |
| Data | No corpus included. The user supplies PDFs |
| Extraction | PyMuPDF and pdfplumber; keeps whichever output is longer |
| Entities | Regex for acts, sections and case numbers; spaCy for people and courts, first 10,000 characters only |
| Chunking | Generic splitter: 1,000 characters, 200 overlap |
| Embeddings | No embedding function is configured, so Chroma's default is used. Every chunk's metadata says `text-embedding-ada-002`, which is wrong |
| Retrieval | Vector search, top 5. No BM25, fusion or re-ranking |
| Tests | 16 test functions; no CI |
| Evaluation | None |
| License | **README says MIT, but there is no license file and GitHub detects none.** Treated as unlicensed: ideas only |

### LangGraph workflow [Verified]

```text
route_query (keyword rules, no LLM)
  ├─ vector only ──► vector_search ───────────────────► synthesize
  ├─ graph only ───► graph_search ────────────────────► synthesize
  └─ hybrid/complex ► vector_search ► graph_search ───► synthesize
synthesize (1 LLM call) ─► answer looks weak? ─ yes ─► external case API ─► final
                                               └ no ─────────────────────► final
```

There are no loops, checkpoints or citation check. "Multi-step reasoning" is one LLM call with a different prompt.

### Strengths worth learning from

1. **Typed state with small nodes and separate routing functions.** Easy to read and to test.
2. **Routing without an LLM call**, which suits our two-call budget.
3. **Retrieval failure does not crash the request.** The idea is right, but the failure must also be reported (problem 3).
4. **The graph is optional**, so the app starts without Neo4j.
5. **Mostly parameterised Cypher queries**, and uniqueness constraints on node IDs.

### Problems found

**Workflow**

1. **Confidence does not measure evidence** [Verified]. It is a fixed number per route: 0.9 for graph only and complex, 0.8 or 0.7 otherwise. An answer with no retrieved evidence can still read "High Confidence – Results based on comprehensive legal database analysis".
2. **The fallback judges wording, not evidence** [Verified]. It triggers if the answer is under 100 characters, contains "insufficient" or "not found", or lacks words such as "case" or "act". A fluent unsupported answer passes; a correct short one does not.
3. **Failures are hidden** [Verified]. Search errors become empty lists, and the LLM is still asked for a "comprehensive" answer on the hybrid and complex routes.
4. **Some statute questions never reach the text** [Traced]. "What does Section 302 IPC say about murder" matches the "section + number" rule and goes to the graph only.

**Knowledge graph**

5. **Agent graph queries always return nothing** [Traced, wiring verified]. `GraphPopulationPipeline` runs queries through `self.driver`, but only its inner `graph` object has a driver. The error is caught and an empty list returned.
6. **A second `query_graph` silently replaces the first** [Verified]. The class defines the method twice; Python keeps the later one.
7. **Fixing problem 5 would expose another** [Traced]. Unrecognised questions are passed to Neo4j as raw Cypher, so a user could send a command that changes or deletes data.
8. **No citation relationships are ever created** [Verified]. `CITES` is read in several places and written nowhere. Precedent nodes are never created, and party nodes are never linked to cases.
9. **Case identity is unreliable** [Traced]. The ID is the first item of an unordered set of case numbers found in the text, so it can be a *cited* case and can change between runs. The judgment date is the PDF file's creation date [Verified].

**Retrieval and ingestion**

10. **Naming a known Act can empty the results** [Traced]. The filter uses `$regex` on metadata, which Chroma documents only for document text, and a field `acts` that is stored under another name. The error is caught and returns no results.
11. **Ingestion can fail when an entity type is missing** [Traced]. Empty lists are stored as metadata, and Chroma's documentation says empty arrays are not allowed.
12. **Paragraph structure is destroyed** [Traced]. Cleaning drops every line under 10 characters, including blank lines and paragraph numbers standing alone.

**Citations**

13. **The prompt forbids them** [Verified]: "Do not mention the source documents in the answer itself". The API returns only *counts* of results. The complex route asks for "relevant legal citations", which invites the model to supply them from memory.

**Tests**

14. **A passing test can hide a broken step** [Traced]. The agent test mocks `similarity_search`, but the code calls `search_similar`; the resulting error is swallowed. It also mocks the graph, which hides problem 5.

**Security** [Verified]

15. No login: `/api/chats` lists every user's chats. Cross-origin access is open to all, and the server listens on all network interfaces by default.
16. A default Flask secret key is in the source, and raw error text is returned to users.
17. User and model text is inserted into the page as HTML without escaping, which allows script injection.
18. `test_api_key.py` prints the first 15 characters of the configured API key.

**README compared with code** [Verified]

| README claim | Finding |
|---|---|
| CAPTCHA handling with EasyOCR; Selenium scraping | [README only] No such code. We would not use this approach in any case |
| `main.py scrape` | Calls `scrape_judgments`, which does not exist |
| Streamlit or Gradio interface | [README only] The interface is Flask |
| Setup by copying `.env.example` | `GROQ_API_KEY` is required but missing from the example file |

## 4. Niyam SahaAI (targeted)

- Repository: https://github.com/niyam-sahaai/niyam-sahaai, commit `9909084` (10 October 2024)
- The README says the project is now LawGlance. That successor was **not** inspected.
- License: **Apache-2.0**. This covers the project's own code, not necessarily the third-party text in its database (problem 1).

### Facts [Verified]

Two small Streamlit scripts using LangChain, OpenAI and a committed Chroma database of 3,787 chunks. It needs a paid OpenAI key, so we cannot use it under our zero-cost rule. No tests or evaluation.

**Worth learning:** rewriting a follow-up question into a standalone one before retrieval. This costs an extra LLM call, so it fits only if our budget allows. Shipping a ready-built sample index also makes a demo easy to start.

### Problems found

1. **The "Constitution" is not the Constitution** [Verified that it is commentary]. 1,953 of 3,787 chunks (52%) come from a textbook-style commentary running to about 2,440 pages, with synopsis headings, footnotes and case discussion. It appears to be a published book; we did not identify the title or its copyright status. Users would see an author's opinion presented as constitutional text.
2. **No section number is stored** [Verified]. BNS, BNSS and BSA chunks carry only chapter details. Just 7 of 1,834 begin at a section number, so most start mid-provision.
3. **Weak source display** [Verified]. `app.py` shows no sources. `main.py` gives the model metadata for the first of two retrieved documents only.
4. **A `.env` file is committed** [Verified]. We checked its shape without printing the value: it is 25 characters with spaces and no `sk-` prefix, so it looks like a placeholder, not a real key. Committing the file is still a risky habit.

## 5. NomoSys (targeted)

- Repository: https://github.com/dhanaraj02/NomoSyss, commit `c95dc37` (25 June 2026, the only commit). Its README points to a different repository, `KarthikMaiya/NomoSys`, which was not inspected.
- License: **none.** Ideas only.

### Agentic patterns

**There are none to adopt** [Verified]. It has no LangGraph, tool calling, planning or loop. It is a fixed pipeline: extract case facts, retrieve law, make one LLM call.

**Worth learning:**

- **Extracting an uploaded document once into structured facts**, then reusing them for each question. This fits our Phase 5 upload feature.
- **Keeping case facts and law in separate prompt sections**, so allegations are not mistaken for law.
- Input length limits through Pydantic, and temporary files deleted after use.

### README compared with code [Verified]

| README claim | Code |
|---|---|
| "Functions completely offline"; case details "never leave your machine" | **Every uploaded document is sent to Google Gemini.** Non-English answers go through Google Translate. The interface says "Built for confidentiality" |
| RRF with an ensemble retriever | [README only] Not in the code |
| Uploaded document stored in FAISS | [README only] Only the extracted facts are kept |
| Multilingual embedding model | Uses `all-MiniLM-L6-v2`, an English model, and queries are not translated first |
| Pytest unit and integration tests | [README only] No tests |
| OpenAI as an alternative provider | [README only] Not in the code |
| Queries the Constitution, BNS and other Acts | Only the Constitution PDF is included |

### Other problems

1. **It invites invented citations** [Verified]. The prompt prefers BNS, BNSS and BSA and requires a list of sources, but none of those Acts is in the corpus. The model must rely on memory. The API returns no retrieved sources to check against.
2. **Users share one uploaded case** [Verified]. It is stored once for the whole server, so one user's case facts can appear in another user's answers.
3. **The model is told to hide its basis**: never say "based on retrieved information" [Verified]. It also rates "case strength" with no stated method.
4. No login and no upload size limit [Verified]. `pdf2image`, needed for PDF uploads, is missing from the requirements file.

## 6. Indian Legal RAG (targeted)

- Repository: https://github.com/AmanulFarhan/Indian-Legal-Rag, commit `2e71009` (20 September 2026)
- License: **none.** Ideas only.

### Facts [Verified]

FastAPI and React; Pinecone; Gemini; `all-MiniLM-L6-v2` in the example configuration. The corpus is seven official Acts as PDFs. It has no judgments, keyword search, re-ranking or tests. The README is notably honest about its limitations.

**Worth learning:**

- **`data/SOURCES.md`** records an India Code link for each Act. We should record the source, link and date for every document, and can use the list as a lead in Task 0.4.
- **Page numbers kept from extraction to display**, with stable chunk IDs such as `bns-p12-c0`.
- **Prompt rules** to preserve conditions and exceptions, and to state the limits of the available evidence.

### Problems found

1. **Most of the text is invisible to search** [Verified by our measurement]. Chunks hold up to 900 words, but the model reads only 256 tokens. Of 970 chunks, **937 (96.6%) are too long, and about 60% of all tokens are never embedded.** No error is raised. This is the strongest evidence so far for our token-limit rule.
2. **Chunks follow pages, not sections** [Verified]. A provision crossing a page is split with no overlap, and section numbers are not stored.
3. **Pages with fewer than 40 words are dropped without a message** [Verified]. In our measurement this affected 10 pages, some of them likely covers.
4. **Citations are requested, then removed** [Verified]. The model labels claims `[S1]`, nothing checks the labels, and the web page deletes them. The reader sees a source list but cannot tell which source supports which claim.
5. **The evaluation cannot be trusted** [Verified]. It has five questions and checks only the file name. The RTI question expects `rti`, but the file is `rta.pdf`, so it always fails. The BNS check also accepts `bnss.pdf`, because the name contains `bns`.
6. **Uploaded documents go to Gemini** [Verified]. We found no warning in the web page. Raw error text is also returned to users.

*Measurement method: we extracted the seven PDFs with `pdftotext`, repeated the 900/150-word chunking rule in our own script, and counted tokens with the model's own tokenizer. The project uses PyMuPDF, so exact counts may differ slightly.*

## 7. What the six projects show together

| | Nyaya | Ratio | Law-Aware AI | Niyam | NomoSys | Indian Legal RAG |
|---|---|---|---|---|---|---|
| LangGraph | No | No | **Yes** | No | No | No |
| Keyword search | Substring | **BM25** | No | No | No | No |
| Chunks fit the embedder | Not guaranteed | **Measured** | Not measured | Not checked | Not measured | **No (3.4% fit)** |
| Paragraph or section stored | No | No | Section list per document | No | No | Page only |
| Citation check in code | Number in range | Number in range | None | None | None | None |
| Retrieval evaluation | Yes, lenient | Yes, strongest | None | None | None | 5 questions, broken |
| License | None | MIT | None (README says MIT) | Apache-2.0 | None | None |

1. **No project verifies that a cited paragraph exists.** This remains the clearest gap for NyayaLens.
2. **Failures are often silent**: truncated chunks, swallowed errors, missing filters. Our system should report them.
3. **README claims are not evidence.** Several projects advertise features that the shipped code does not contain or does not connect.
4. **A knowledge graph adds nothing without reliable citation data.** This supports leaving it until after the MVP.

### Candidate proposals for Task 0.5

Reviewed in Task 0.5; the proposed verdicts are in `DECISIONS.md`.

| Idea | Evidence | Would affect |
|---|---|---|
| Fail ingestion, or report loudly, if any chunk exceeds the token limit | Section 6, problem 1 | 1.4, 1.5 |
| Trigger fallback from evidence and citation results, never from answer wording | Section 3, problems 1–2 | 1.9 |
| Keep "search failed" separate from "nothing found" in graph state, and tell the user which happened | Section 3, problem 3 | 1.9 |
| Do not show a confidence score unless it is measured | Section 3, problem 1 | 1.9, 1.11 |
| Include at least one test per retrieval path using a real small database, not mocks | Section 3, problem 14 | 1.5, 1.12 |
| Keep a source record for every document, and label commentary separately from primary law | Sections 4 and 6 | 1.2, 1.3 |
| Never run user or model text as a database query | Section 3, problem 7 | Phase 3 |
| Keep uploads separate per user, with a warning before third-party processing | Sections 5 and 6 | Phase 5 |

### Not verified

- No application, test suite or live site was run for sections 3–6. *[Traced]* items need a test to confirm.
- Law-Aware AI's behaviour can vary with library versions, because its requirements set only minimums. The Chroma rules come from its current documentation.
- Outside Law-Aware AI, the review was targeted: front ends were searched, not read in full.

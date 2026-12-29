# Product scope

Status: **approved** by the user on 2026-12-26, with changes to the database (A1) and judgment selection (A4).

> **Updated on 2026-12-27 (`../DECISIONS.md`, CS1–CS18):** M3 checks that a paragraph exists. That does not prove that its number is right, or that it supports the statement. The citation-safety design for M2, M3, M4 and M7 is approved. Only its review list is built; no answer shows a citation before all of it is built and tested.

**Labels used in all architecture documents**

- **[Fact]**: verified in our research. Sources are in `../reference-analysis.md` and `../data-source-analysis.md`, or linked here.
- **[Reported]**: published by another project or vendor. We did not repeat the test.
- **[Estimate]**: calculated, not measured.
- **[Recommendation]**: a design choice. Anything unlabelled in these documents is a recommendation.

## 1. What NyayaLens is

A research assistant for Indian Supreme Court judgments. Every statement in an answer links to a paragraph the user can open and read.

**The main difference:** none of the six projects we studied checks that a cited paragraph really exists [Fact]. NyayaLens will, using code rather than an LLM.

**What it is not:** legal advice, a complete case-law database, or a source of current law.

## 2. Lessons from commercial products

These are vendor descriptions. We have not used the products.

| Product | Described features | Our response |
|---|---|---|
| [Manupatra AI](https://www.manupatra.ai/legal-ai-solutions) | Judgment summaries, [comparison of two judgments](https://www.manupatrafast.com/Defaults/training-manual-Aisearch-on-Manupatra.aspx), questions within one judgment | Comparison in Phase 3, starting with two judgments. Questions within one judgment in Phase 2 |
| [LexisNexis Protégé](https://www.lexisnexis.com/en-ca/products/protege) | Conversational research, summaries, drafting, uploaded-document analysis, linked citation checking | Linked citations in the MVP; uploads in Phase 5. No drafting |

They have licensed databases and editorial staff who record how cases are treated. We do not, so we must not imply that we know whether a case is still good law.

A [Stanford study](https://arxiv.org/abs/2405.20362) found that commercial legal AI tools still gave false or unsupported answers in 17% to 33% of its test questions [Reported]. It also separates a citation that *exists* from one that *supports the claim*. We keep the same separation: the MVP checks existence, and Phase 3 checks support.

## 3. MVP (Phase 1)

### Included

| # | Feature | Done when |
|---|---|---|
| M1 | Ask a research question in English | An answer or a clear explanation is returned |
| M2 | Answer made of separate statements, each with citations | No statement is shown without a citation that passed the check |
| M3 | Citation check in code | Judgment and paragraph exist in our database and were given to the model. Statements in which the model wrote a citation itself are removed |
| M4 | Open the cited paragraph in context | One click shows the original paragraph text, PDF page, case name and citation. The paragraph number appears only if a human checked it; the opinion or part is named where a judgment has several |
| M5 | Source links | Each judgment names its source; official links are shown for Acts we recognise |
| M6 | Honest limits | Coverage notice, "not legal advice" notice, "precedent status not verified", "claim support has not been checked", and a warning not to enter confidential facts, because questions go to Groq |
| M7 | Useful failure | "Search failed", "nothing found", "not enough evidence", "answer withheld by the citation checks" and "daily limit reached" are different messages. The user is told how many statements were removed |
| M8 | The 50 existing Supreme Court judgments, 2019–2025 (decision A4). About 500 may be considered later, subject to evaluation and the user's approval | Ingestion can be repeated, and reports failures |
| M9 | Evaluation | 30–50 reviewed questions, with saved raw results |
| M10 | Basic security | Input limits, rate limits, injection tests, no secrets in logs |

### Not included, and why

| Left out | Reason |
|---|---|
| Text of Acts | No permitted source yet. The app may show a provision *as quoted by the court*, labelled that way |
| Follow-up questions | Needs query rewriting. Each question stands alone, and the UI says so |
| Uploads | Needs privacy warnings and separation between users |
| Comparison, reports, provision mapping | Phase 3 |
| Login | The MVP runs on your computer only |
| Word-by-word streaming | Text would appear before its citations were checked |
| Confidence score | We have no measured basis for one |

### Limits

| Item | Limit |
|---|---|
| LLM calls | 1 per question by design; 2 is the hard maximum |
| Tokens | About 5,000 by design; 6,000 maximum |
| Questions per day | About 40 new ones on Groq [Estimate: 200,000 ÷ 5,000]. Repeated questions come from the cache |
| Cost | ₹0 |

## 4. Later phases

| Phase | Features | Condition |
|---|---|---|
| **2 – Better retrieval** | BM25, hybrid search with RRF, filters, exact citation lookup, reranking, follow-up questions, questions within one judgment. MMR, multi-query and compression are experiments | Each is kept only if it beats the baseline |
| **3 – Legal intelligence** | Acts, IPC/BNS, CrPC/BNSS and Evidence Act/BSA mapping, evidence-support check, comparison, reports with PDF export, precedent treatment | Acts and mapping wait for a **permitted source**. Treatment only where a reliable source states it |
| **4 – Agents and MCP** | Remaining agents, human approval, external MCP servers | A useful server must exist; we will not add MCP only for show |
| **5 – Updates and production** | Uploads, new-judgment sync, dashboard, alerts, login, Docker, deployment | Uploads need user separation and a privacy warning |

### Where each feature of the project brief lands

| Feature | MVP | Later |
|---|---|---|
| 1. Research chatbot | Issue search, supporting paragraphs, metadata, source links | Similar judgments and judgment summaries (2–3), old and new provisions compared (3) |
| 2. Document RAG | PDF text, chunking, embeddings, semantic search over **our** judgments | Advanced retrieval (2), user uploads and OCR (5) |
| 3. Case comparison | – | 3 |
| 4. Citation verification | Check 1, existence. Check 2, metadata, is covered because the app writes it from the database | Checks 3 and 4, whether the paragraph supports the statement (3) |
| 5. Research reports | – | 3 |
| 6. Judgment monitoring | – | Sync, topic subscriptions, court filters, notifications (5) |

Not planned: legal drafting, outcome prediction, "case strength" ratings, High Court data, and languages other than English. They can be reconsidered after Phase 5.

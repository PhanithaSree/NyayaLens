# Data source, LLM and hardware analysis

Phase 0 Task 0.4. Checked on 26 December 2026. Provider limits and website policies change, so re-check them before relying on them.

**Labels**

- **[Verified]**: read from the official source, or measured by us.
- **[Estimate]**: calculated from verified numbers; the method is shown.
- **[Unverified]**: claimed somewhere, or could not be confirmed.

Nothing here is legal advice. The copyright notes are our reading of published policies.

## 1. Main findings

1. **The Supreme Court dataset is usable.** It is public, needs no account, and we can download single PDFs instead of the full set.
2. **Paragraph numbers are only dependable in recent judgments.** We found them in 82% of sampled PDFs from 2019–2025, and in 8 of 84 older ones. Our citation promise depends on them, so the MVP should start with 2019 onwards.
3. **India Code does not permit automated access without written permission.** This blocks the current Phase 3 plan of ingesting Acts from it by script.
4. **Groq is the best fit for the free LLM**, but its free plan allows only about 33 questions a day for us [Estimate].
5. **This laptop can run the embeddings, but not a useful local LLM comfortably.** RAM is the main limit.

## 2. Supreme Court judgments

Source: [AWS Open Data Registry](https://registry.opendata.aws/indian-supreme-court-judgments/) and [project repository](https://github.com/vanga/indian-supreme-court-judgments). The maintainers collected the files from the official [eSCR site](https://scr.sci.gov.in/).

### Availability and size [Verified]

| Item | Finding |
|---|---|
| Access | Public S3 bucket over HTTPS. No AWS account or key |
| Updates | Latest files dated 24 December 2026 |
| English PDFs | **22.7 GB** in archives, 43,614 files |
| Regional-language PDFs | 51.5 GB. Not needed for the MVP |
| Structured metadata (Parquet) | About 50 MB for all years. We downloaded this |
| One year of English PDFs | 177–451 MB for 2020–2025 |
| Single PDFs | Can be downloaded individually |

The repository says about 35,000 judgments and 52 GB. Both figures are out of date.

### License

- The registry and repository state **CC-BY-4.0** [Verified]. This requires attribution.
- The eSCR [copyright policy](https://scr.sci.gov.in/scrsearch/?p=pdf_search/footerlinks/cp&escr_flag=) requires "duly & prominently acknowledging the source", and excludes third-party material [Verified].
- Section 52(1)(q)(iv) of the Copyright Act allows reproducing a court judgment unless the court prohibits it. We read this in a [third-party copy](https://indiankanoon.org/doc/1013176/) because the official site failed to load.
- The eSCR site says its content is "not meant for legal evidence" [Verified]. Our UI should link to the source and tell users to check it.

**Conclusion:** suitable for this project, with attribution to both the dataset and eSCR.

### Metadata quality [Verified, all 43,620 rows]

| Check | Result |
|---|---|
| Unique judgments | **38,439**. The other 5,181 rows are exact repeats stored under two years |
| Title, SCR citation, CNR, decision date | Present in every row |
| Neutral citation (e.g. `2023 INSC 606`) | Missing in 0.4%. **96 are shared by more than one document**, so it cannot be a unique key |
| Petitioner, respondent, judge | Missing in 18 rows |
| Disposal nature | Missing in 2.5% |
| Author judge | **Empty in every row** |
| Description | Empty in 97% |
| Judge | Can be incomplete. `[2023] 10 S.C.R. 387` lists one judge; the PDF names two |

**What this means for ingestion**

- Use `path` or `cnr` as the unique key, and remove repeats.
- Take the year from `decision_date`, not the folder name.
- Do not claim to know the bench or the author from metadata alone.

### PDF quality [Verified on a sample]

We downloaded 208 random English PDFs and tested 168 of them, 12 from each of 14 years. "Numbered" means our script found an unbroken run of at least paragraphs 1 to 5.

| Years sampled | Numbered paragraphs | Text |
|---|---|---|
| 1955, 1980, 1998 | 3 of 36 | Scanned pages with a hidden OCR text layer; visible errors |
| 2006, 2010, 2014, 2017 | 5 of 48 | Mostly scanned pages with OCR text |
| 2019–2025 | **69 of 84 (82%)** | Digital text, very few bad characters |

- Every sampled PDF had extractable text, so we do not need to run OCR for the MVP.
- "Not found" does not always mean "not numbered". Short orders may have no numbers, and OCR errors can hide them.
- Layout noise to remove: page headers, and margin letters A–H in reports up to about 2023.
- **Headnotes come before the judgment.** They are editorial summaries, not the court's words, yet contain phrases such as "Held". They must be stored separately and never cited as the judgment. In some reports headnote points are numbered too (`1.1`), which can confuse paragraph parsing.
- These are *reported* judgments. The set does not include every Supreme Court decision [Estimate, from the SCR citations on every row].

### Suggested MVP sample

About 500 judgments decided in 2019–2025, chosen to cover several legal topics.

- 5,880 unique judgments are available for those years [Verified].
- Download: about 175 MB, at roughly 350 KB each [Estimate].
- Mean length in our sample: 13,000 tokens; median 9,300; longest 91,000 [Verified].

### Alternative: OpenNyAI InJudgements

[Hugging Face dataset](https://huggingface.co/datasets/opennyaiorg/InJudgements_dataset): Apache-2.0, sampled from Indian Kanoon, includes other courts, last updated May 2024, and requires accepting access terms [Verified]. It is a weaker fit because it is older and not from the official source. We did not inspect its contents.

## 3. Legislation

### India Code

India Code has moved from `indiacode.nic.in` to [indiacode.gov.in](https://indiacode.gov.in/). **Old links now open the home page** [Verified on one PDF link and one Act page], so the links collected by Indian Legal RAG are no longer reliable.

**Technically it is excellent** [Verified]. A public interface returns each section as a separate record with number, heading, text and footnotes. It holds 358 records for the BNS, 531 for the BNSS and 268 for the Contract Act.

**Its policies do not allow us to use that by script** [Verified in the site's own policy text]:

- Users must "not use any automated means to access the Portal for any purpose without our express written permission".
- "Systematic extraction, scraping, or harvesting of substantial portions" is prohibited without permission.
- API data "must not be cached, stored, or redistributed without permission", and its use "requires written authorization".
- Personal, non-commercial viewing, downloading and printing is allowed, with notices kept.

> **Disclosure:** we found these terms only after making scripted requests to the site: roughly 200 for its web page code, which is where the policy text was, and a few dozen for searches and Act records. We downloaded no Act PDFs and stored no Act text in the project. Automated access stopped as soon as the terms were read, and must not resume without permission.

The site also publishes an API guide for **API Setu**, the government's API gateway [Verified that the guide exists]. We did not read it, and could not confirm how to apply or whether it is free [Unverified].

### Other sources

| Source | Status |
|---|---|
| [e-Gazette](https://egazette.gov.in/Aboutus.aspx) | Search summary says free public access. Reuse terms not confirmed [Unverified] |
| legislative.gov.in, sci.gov.in | Refused our automated request (403). We did not try to get around it |
| Copyright Act s. 52(1)(q)(ii) | Allows reproducing an Act **only together with commentary or other original matter**. Whether our app meets that condition is unclear [Unverified] |

### Permitted alternatives (added in Task 0.5)

| Source | Finding | Usable now? |
|---|---|---|
| [Ministry of Home Affairs](https://www.mha.gov.in/en/commoncontent/new-criminal-laws) | A search summary lists PDFs of the new criminal laws. We could not extract its copyright policy [Unverified] | Check its terms by hand |
| [PRS Legislative Research](https://prsindia.org/) | Site footer states CC BY 4.0 [Verified]. Whether this covers copies of Acts is unclear [Unverified] | Check first |
| [nyaya-statute-db](https://huggingface.co/datasets/NyayaLabs98/nyaya-statute-db) | 5,063 rows, including 1,257 old-to-new mapping rows. Labelled public domain by its author, but collected from India Code PDFs and its API [Verified from its card] | **No.** The label conflicts with India Code's policy |
| IEEE DataPort BNS file | Collected by automated browser; no license shown | **No** |
| data.gov.in | We found no suitable Acts dataset | No |

No source is confirmed as cleared for storing and publicly showing Act text. The plan is in `architecture/data-ingestion.md`, section 6.

### Options for Acts (reviewed in Task 0.5)

| Option | For | Against |
|---|---|---|
| **A. You download a few Act PDFs in a browser** for local, non-commercial use | Fits the wording on personal downloads; about 5–8 files | Storing them in a searchable database, or hosting them publicly, may go beyond "personal use" |
| **B. Request written permission or API Setu access** | Clearest permission; best data | May be slow or refused |
| **C. Link to India Code without storing text** | Linking is allowed without permission | The app cannot quote Acts |

**Recommendation:** begin B early because it takes time. Use C in the MVP, which already covers judgments only. Use A locally if needed, keep the files out of GitHub, and do not deploy them publicly without permission.

## 4. Free LLM providers

No account was created and no model was called, so answer quality is **not** compared here.

| | Groq | Google Gemini API | OpenRouter `:free` | Ollama (local) |
|---|---|---|---|---|
| Candidate | `openai/gpt-oss-120b` | `gemini-3.8-flash`, `gemini-3.5-flash-lite` | `z-ai/glm-5.3:free`, others | `qwen3:1.7b` or `4b` |
| Context window | 131,072 | 1,048,576 | Up to about 1M | 40K (1.7b), 256K (4b); RAM limits it first |
| Free limits | **10 requests/min, 100/day, 8K tokens/min, 200K tokens/day** | Shown only inside AI Studio after sign-in | 20/min, **50/day** | None |
| Tool calling | Yes | Yes | Varies; most free models | Not checked |
| Structured output | **Strict schema mode** | Yes | Some free models | Not checked |
| Free inputs used to improve products | No: not retained by default | **Yes**, and humans may review them | Depends on the provider | No: stays on this computer |
| Card needed | No for the free plan | No for the free tier | No | No |

All rows are [Verified] from official documentation except where stated. The Ollama context figures are from its model library.

Sources: Groq [limits](https://console.groq.com/docs/rate-limits), [models](https://console.groq.com/docs/models), [structured output](https://console.groq.com/docs/structured-outputs), [data](https://console.groq.com/docs/your-data); Gemini [limits](https://ai.google.dev/gemini-api/docs/rate-limits), [pricing](https://ai.google.dev/gemini-api/docs/pricing), [terms](https://ai.google.dev/gemini-api/terms); OpenRouter [limits](https://openrouter.ai/docs/api-reference/limits), [free models](https://openrouter.ai/docs/guides/routing/model-variants/free); [Ollama library](https://ollama.com/library/qwen3/tags).

### Points to watch

- **Groq's page contradicts itself.** The table is headed "Free Plan Limits", but nearby text calls the figures Developer limits. Several third-party sites report 1,000 requests a day. We plan for the lower official number; your account's limits page will settle it.
- **Groq may keep inputs for up to 30 days** to investigate faults or abuse. A Zero Data Retention setting turns this off.
- **Gemini's terms say not to submit "sensitive, confidential, or personal information"** to the free service. It must never receive private uploads. Public judgments are acceptable. India is a supported region.
- **OpenRouter bills if a paid model is in the fallback list.** Only IDs ending in `:free` could be used.
- **Models disappear.** Groq has withdrawn several this year, including Llama 3.3 70B from general access. The model name must be a setting, not fixed in code.

### What the limits mean for us [Estimate]

At about 6,000 tokens and 2 calls per question:

| | Groq | OpenRouter |
|---|---|---|
| By requests | 50 questions/day | 25 questions/day |
| By tokens | **33 questions/day** | Not published |
| Speed | About 1 question/min | Up to 10/min |

A 50-question evaluation would take two days on Groq. Response caching is therefore essential, and retrieval must be tested without calling an LLM.

### Recommendation (for Task 0.5)

1. **Primary:** Groq `gpt-oss-120b`. Strict structured output suits code-checked citations, and its privacy terms are the best of the hosted options.
2. **Manual alternative:** Gemini, for public judgment text only. Never switch automatically.
3. **Zero-spend protection:** do not add a payment card to any provider.

## 5. This computer

### Hardware [Verified]

| Part | Finding |
|---|---|
| CPU | Intel Core i5-1135G7, 4 cores, 8 threads |
| RAM | **8 GB (7.8 usable), with only 0.8–1.2 GB free** during our checks |
| GPU | Intel Iris Xe, integrated. No NVIDIA GPU, so no CUDA |
| Storage | 477 GB NVMe SSD, 241 GB free |
| Installed | Python 3.14, 3.11 and 3.10; Node 22; Git; Docker |
| Not installed | Ollama, PostgreSQL, Tesseract |

VS Code and Claude used about 2.4 GB of RAM together.

### Embedding speed [Verified, short test]

Measured on real judgment text with ONNX Runtime, about 18 seconds per model, on mains power, with other programs open.

| Model | Chunk size | Speed |
|---|---|---|
| `all-MiniLM-L6-v2` | 256 tokens | 17.1 chunks/s |
| `bge-small-en-v1.5` | 512 tokens | 2.6 chunks/s |

Indexing time [Estimate: about 60 MiniLM or 32 bge chunks per judgment, allowing for overlap]:

| Judgments | MiniLM | bge-small |
|---|---|---|
| 500 | 30 minutes | 1.7 hours |
| 5,880 (all of 2019–2025) | 6 hours | 20 hours |

Both suit a 500-judgment MVP. Actual times will change with PyTorch, chunk size and free memory. Indexing must be resumable.

### Local LLM [Estimate]

| Model | Download [Verified] | On this computer |
|---|---|---|
| `qwen3:1.7b` | 1.4 GB | Should run with other programs closed; likely too weak for careful legal answers |
| `qwen3:4b` | 2.5 GB (**needs your approval**) | Tight; prompts of 5,000 tokens may take minutes |
| `qwen3:8b` | 5.2 GB | Not practical |

We did not install Ollama or test any model. **A local LLM should be an optional offline fallback, not part of the MVP plan.**

### Setup risks

- **Python:** `python` currently starts 3.10, which reached end of life in October 2026. The latest LangGraph (1.3.6) and LangChain (1.7.1) need 3.11 or newer. Use the installed **3.11**; support for 3.14 across our libraries is not checked.
- **RAM:** running Docker, PostgreSQL, the backend, an embedding model and a browser together may exceed 8 GB. Task 0.5 should consider SQLite for development, or a native PostgreSQL install.

## 6. Questions for Task 0.5

Reviewed in Task 0.5; the proposed verdicts are in `DECISIONS.md`.

| Topic | Suggestion | Evidence |
|---|---|---|
| MVP corpus | About 500 judgments, 2019–2025 | Section 2, PDF quality |
| No detected paragraph number | Cite the page and say so; never invent a number | 18% of recent PDFs |
| Headnotes | Store separately; exclude from evidence | Section 2 |
| Unique key | `path` or `cnr`, not neutral citation | Section 2, metadata |
| Acts | Start a permission request; link only in the MVP | Section 3 |
| LLM | Groq primary, Gemini manual, no automatic switch | Section 4 |
| Database | SQLite or PostgreSQL in development | Section 5 |
| Python | 3.11 | Section 5 |

## 7. Not verified

- Groq and Gemini limits for your own accounts.
- Answer quality and real latency of any LLM.
- API Setu access and e-Gazette reuse terms.
- Paragraph detection on the full dataset. Our result is from 168 PDFs, and the parser was a simple test script.
- Free hosting, which is planned for Task 1.12.

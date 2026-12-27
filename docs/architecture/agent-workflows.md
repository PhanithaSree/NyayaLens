# Agent workflows

Status: **approved** by the user on 2026-12-26, with changes to the database (A1) and judgment selection (A4). Labels are explained in `product-scope.md`.

> **Updated on 2026-12-27 (`../DECISIONS.md`, R4 and CS1–CS18):** LangGraph is deferred. For the MVP, read "graph" and "node" below as ordinary Python steps, with the same order and routing. LangGraph features, such as checkpoints, wait until a workflow has meaningful branching. `check_citations` follows the citation-safety design in `rag-architecture.md`, section 6. That design is approved; so far only its review list is built, and nothing is connected to this workflow.

## 1. MVP graph

```mermaid
flowchart TD
  S([START]) --> I[classify_intent<br/>rules, no LLM]
  I --> R[retrieve<br/>local]
  R -->|results| A[answer<br/>1 LLM call]
  R -->|nothing found or search failed| F[fallback<br/>no LLM]
  A -->|statements returned| C[check_citations<br/>code]
  A -->|not enough evidence, limit or LLM error| F
  C -->|at least one passed| B[build_citations<br/>code]
  B --> E([END])
  C -->|none passed: answer_withheld| F
  F --> E
```

You write the first version of the routing in Task 1.9.

### Nodes

| Node | Input | Output | LLM |
|---|---|---|---|
| `classify_intent` | Question | Intent and notices | No |
| `retrieve` | Question | Evidence and `search_status` | No |
| `answer` | Question, evidence | Draft statements | **1 call** |
| `check_citations` | Draft, evidence | Passed statements; removed count and reason codes. A statement that fails is removed whole, never edited | No |
| `build_citations` | Passed statements, evidence, review list | Case name, citation, PDF page, opinion or part, and the paragraph number only if a human checked it | No |
| `fallback` | Status | Message, located sources, suggestions. Sources follow the same citation rules. Never any answer text | No |

### State

```text
request_id, question
intent, notices[]
search_status: ok | empty | failed
evidence[]: label, CNR, paragraph position, page, original text, score
draft: enough_evidence, statements[], missing
result: passed statements[] with citations, removed count, reason codes
status: final status sent to the user
timings, token usage
```

**The LLM's copy of the evidence** leaves out the detected number at the start of each paragraph. It is made for the LLM call only; `evidence[]` keeps the original text, and only the original is shown (CS13).

**Final status**

| Status | Set when |
|---|---|
| `answered` | At least one statement passed |
| `answer_withheld` | An answer was generated, but no statement passed |
| `insufficient_evidence` | The LLM said the evidence is not enough |
| `nothing_found` | Search returned no usable evidence |
| `search_failed`, `llm_unavailable`, `limit_reached` | A technical failure or a limit |

Nodes return only the fields they change. Errors are recorded in the state, never hidden.

## 2. Design choices

**Intent uses rules and never blocks a question.** Ratio's filter rejects ordinary questions such as "What is Section 302 IPC?" [traced, not tested]. Our rules only add notices:

| Detected | Notice |
|---|---|
| Asks for the text of an Act | Acts are not indexed; shows the official link |
| Asks to compare or make a report | Not available yet; answers as normal research |
| Asks for personal legal advice | Research only; suggests a qualified lawyer |

An LLM classifier would use one of our two calls. We will add one only if evaluation shows that the rules fail.

**Fallback depends on evidence, not on how the answer sounds.** Law-Aware AI checks for short answers and certain words, so a fluent unsupported answer passes [Fact]. A similarity threshold is also unreliable: in Ratio's test, nonsense scored above a sensible off-topic question [Reported].

**"Search failed" and "nothing found" are different states.** Law-Aware AI turns errors into empty results [Fact], which would make a user believe no case exists.

**Clarifying questions** wait for Phase 2, because a reply needs conversation state. Until then, the fallback suggests how to rephrase.

**No repair loop.** If a statement fails the citation check, code removes the whole statement instead of asking the LLM again. This protects the token budget.

**No saved conversation state in the MVP.** LangGraph checkpoints are added with follow-up questions in Phase 2, and used for human approval in Phase 4.

## 3. Growing the graph

| Phase | Added | LLM use |
|---|---|---|
| 2 | `rewrite_query`, `rerank`, conversation state | Rewriting uses call 2 |
| 3 | `check_support`, `compare`, `report`, provision lookup | Needs a new budget, to be approved then |
| 4 | Tool selection, MCP tools, `human_approval` | To be decided |

### Agents in the master prompt

| Agent | How it is built | Phase |
|---|---|---|
| Intent classification | Rules; an LLM only if needed | 1 |
| Legal research | `retrieve` and `answer`; tool selection later | 1, then 4 |
| Citation verification | In code: the source exists, and the LLM wrote no citation of its own. Support check later | 1, then 3 |
| Fallback | Code | 1 |
| Case comparison | One extraction per judgment, then a comparison; run in sequence to respect rate limits | 3 |
| Research report | Mostly templates filled with checked statements | 3 |

In the MVP, these are steps in a workflow, not independent agents. The README should say so. Tool choice by the model begins in Phase 4.

**Phase 3 limit to plan for:** Groq allows 8,000 tokens a minute [Fact]. Comparing two long judgments will need selected passages, not full text, and may take several minutes.

## 4. MCP (Phase 4)

No legal MCP server has been verified yet. A server is accepted only if it:

1. does something our direct code does not
2. is free and has acceptable terms
3. gives read-only access, or asks for approval before writing
4. returns content we can treat as untrusted data

Web search results would be shown as leads, never as evidence, because they are not in our database.

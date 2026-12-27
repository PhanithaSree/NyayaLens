/**
 * What the backend sends (backend/app/answer/schemas.py), and a check that it is really there.
 *
 * @typedef {object} Quote
 * @property {string} evidence_id
 * @property {string} quote           Cut out of the stored judgment. Never change it.
 * @property {string} speaker_note    Who is speaking, with the AI's doubt in words
 * @property {string|null} opinion_label  Set for a separate, dissenting or divided opinion
 * @property {string} cnr             With position, names the paragraph
 * @property {number} position
 * @property {string} judgment_title
 * @property {string} citation
 * @property {string} source_url
 * @property {string|null} paragraph_number  null: not verified, so never shown
 * @property {number} pdf_page        First page of the whole paragraph
 * @property {number} pdf_page_end
 * @property {number|null} quote_page Where the quote starts. null: not found
 * @property {"full"|"partly"|null} support  The AI's opinion. null: not checked
 * @property {string} support_reason
 *
 * @typedef {{claim: string, support: "full"|"partly"|null, quotes: Quote[]}} Claim
 *          Written by the AI. The page calls it a "point". Its support is the best of its quotes
 * @typedef {{claim: string, reasons: string[]}} RemovedClaim  The claim is always empty here
 *
 * @typedef {object} Note             Fixed text for judges who did not agree
 * @property {string} judgment_title
 * @property {string} citation
 * @property {string} source_url
 * @property {string} summary
 * @property {{heading: string, quotes: {quote: string, place: string}[]}[]} views
 *           Empty when there is a majority and one judge dissented
 *
 * @typedef {object} Candidate        One search result
 * @property {string} judgment_title
 * @property {string} place
 * @property {number} more_paragraphs
 * @property {string} beginning
 * @property {number|null} semantic_rank  null: not in the best 50
 * @property {number|null} bm25_rank
 * @property {number} final_rank
 * @property {string|null} evidence_id    null: not sent to the AI
 *
 * @typedef {object} Answer
 * @property {"answered"|"not_enough_evidence"|"case_not_indexed"|"not_a_question_for_us"} status
 * @property {string} message
 * @property {Claim[]} claims       The direct answer first
 * @property {boolean} has_direct_answer  Does a claim answer the question itself? The AI's opinion
 * @property {RemovedClaim[]} removed
 * @property {Note[]} notes
 * @property {Candidate[]} candidates
 * @property {string[]} warnings
 * @property {Object<string, number>} seconds  One entry for each step that ran
 * @property {{prompt_tokens: number, completion_tokens: number}} usage
 * @property {number} llm_calls
 * @property {boolean} from_cache
 *
 * @typedef {object} DemoCase
 * @property {string} title
 * @property {string} quote
 * @property {{kind: "added"|"removed", before: string, word: string, after: string}|null} change
 *           The word that we changed. null: the words of the quote are unchanged
 * @property {boolean} accepted
 * @property {string[]} reasons
 */

export class BadResponseError extends Error {}

const text = (value) => typeof value === "string";
const number = (value) => typeof value === "number";
const flag = (value) => typeof value === "boolean";
const orNull = (check) => (value) => value === null || check(value);
const oneOf = (...values) => (value) => values.includes(value);
const listOf = (check) => (value) => Array.isArray(value) && value.every(check);
const shape = (checks) => (value) =>
  typeof value === "object" &&
  value !== null &&
  Object.entries(checks).every(([name, check]) => check(value[name]));

const SUPPORT = oneOf("full", "partly", null);
const quote = shape({
  evidence_id: text,
  quote: text,
  speaker_note: text,
  opinion_label: orNull(text),
  cnr: text,
  position: number,
  judgment_title: text,
  citation: text,
  source_url: text,
  paragraph_number: orNull(text),
  pdf_page: number,
  pdf_page_end: number,
  quote_page: orNull(number),
  support: SUPPORT,
  support_reason: text,
});
const note = shape({
  judgment_title: text,
  citation: text,
  source_url: text,
  summary: text,
  views: listOf(shape({ heading: text, quotes: listOf(shape({ quote: text, place: text })) })),
});
const candidate = shape({
  judgment_title: text,
  place: text,
  more_paragraphs: number,
  beginning: text,
  semantic_rank: orNull(number),
  bm25_rank: orNull(number),
  final_rank: number,
  evidence_id: orNull(text),
});
const answer = shape({
  status: oneOf("answered", "not_enough_evidence", "case_not_indexed", "not_a_question_for_us"),
  message: text,
  has_direct_answer: flag,
  claims: listOf(shape({ claim: text, support: SUPPORT, quotes: listOf(quote) })),
  removed: listOf(shape({ reasons: listOf(text) })),
  notes: listOf(note),
  candidates: listOf(candidate),
  warnings: listOf(text),
  seconds: (value) => shape({})(value) && Object.values(value).every(number),
  usage: shape({ prompt_tokens: number, completion_tokens: number }),
  llm_calls: number,
  from_cache: flag,
});
const change = shape({
  kind: oneOf("added", "removed"),
  before: text,
  word: text,
  after: text,
});
const demoCase = shape({
  title: text,
  quote: text,
  change: orNull(change),
  accepted: flag,
  reasons: listOf(text),
});
const demo = shape({ cases: listOf(demoCase) });

const checked = (check) => (data) => {
  if (!check(data)) throw new BadResponseError();
  return data;
};

/** @type {(data: unknown) => Answer} */
export const checkAnswer = checked(answer);
/** @type {(data: unknown) => {cases: DemoCase[]}} */
export const checkDemo = checked(demo);

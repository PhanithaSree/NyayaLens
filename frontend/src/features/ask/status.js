/** Everything the page can be. It is always exactly one of these. */
export const STATUS = Object.freeze({
  IDLE: "idle",
  LOADING: "loading",
  ANSWERED: "answered",
  RELATED: "related", // Points that passed, but none answers the question itself
  DIVIDED: "divided", // The judges had no majority
  NO_ANSWER: "noAnswer",
  NOT_OUR_CASE: "notOurCase", // The question names a case that we do not have
  CLAIMS_FAILED: "claimsFailed", // The AI made claims, but none passed
  RATE_LIMITED: "rateLimited",
  ERROR: "error",
});

/** @param {import("../../api/answerShape").Answer} answer */
export function statusOf(answer) {
  if (answer.notes.some((note) => note.views.length > 0)) return STATUS.DIVIDED;
  if (answer.status === "case_not_indexed") return STATUS.NOT_OUR_CASE;
  if (answer.claims.length > 0) return answer.has_direct_answer ? STATUS.ANSWERED : STATUS.RELATED;
  return answer.removed.length > 0 ? STATUS.CLAIMS_FAILED : STATUS.NO_ANSWER;
}

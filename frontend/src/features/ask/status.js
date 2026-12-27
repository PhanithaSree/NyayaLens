/** Everything the page can be. It is always exactly one of these. */
export const STATUS = Object.freeze({
  IDLE: "idle",
  LOADING: "loading",
  ANSWERED: "answered",
  DIVIDED: "divided", // The judges had no majority
  NO_ANSWER: "noAnswer",
  CLAIMS_FAILED: "claimsFailed", // The AI made claims, but none passed
  RATE_LIMITED: "rateLimited",
  ERROR: "error",
});

/** @param {import("../../api/answerShape").Answer} answer */
export function statusOf(answer) {
  if (answer.notes.some((note) => note.views.length > 0)) return STATUS.DIVIDED;
  if (answer.claims.length > 0) return STATUS.ANSWERED;
  const claimsFailed = answer.removed.length > 0 || "repair" in answer.seconds;
  return claimsFailed ? STATUS.CLAIMS_FAILED : STATUS.NO_ANSWER;
}

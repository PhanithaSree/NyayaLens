import axios from "axios";

import { BadResponseError, checkAnswer, checkDemo } from "./answerShape";

const http = axios.create({ baseURL: "/api" });
const ANSWER_TIMEOUT = 150_000; // The first question also loads the models
const DEMO_TIMEOUT = 30_000;
const DEFAULT_WAIT = 60;

export async function askQuestion(question, signal) {
  const options = { signal, timeout: ANSWER_TIMEOUT };
  return checkAnswer((await http.post("/answers", { question }, options)).data);
}

/** Runs the real check on changed copies of a quote. This never calls the AI service. */
export async function testVerifier({ cnr, position, quote }) {
  const body = { cnr, position, quote };
  return checkDemo((await http.post("/verifier-demo", body, { timeout: DEMO_TIMEOUT })).data);
}

/**
 * Any failed request in words for the page.
 * @returns {{message: string, waitSeconds: number|null}} waitSeconds is set for the rate limit
 */
export function describeError(error) {
  if (error instanceof BadResponseError) {
    const message = "The backend sent an answer that this page cannot read, so we do not show it.";
    return { message, waitSeconds: null };
  }
  const { response } = error;
  const detail = response?.data?.detail;
  if (response?.status === 429) {
    const seconds = Math.ceil(Number(response.headers?.["retry-after"]));
    return { message: String(detail ?? ""), waitSeconds: seconds > 0 ? seconds : DEFAULT_WAIT };
  }
  if (typeof detail === "string") return { message: detail, waitSeconds: null };
  if (error.code === "ECONNABORTED") {
    return { message: "This took too long.", waitSeconds: null };
  }
  // Without a message of ours, the answer comes from Vite: the backend is not running
  return { message: "The backend does not answer. Start it on port 8000.", waitSeconds: null };
}

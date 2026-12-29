import axios from "axios";

import { IS_DEMO, SERVER_URL } from "../config";
import { BadResponseError, checkAnswer, checkDemo } from "./answerShape";

const http = axios.create({ baseURL: `${SERVER_URL}/api` });
const ANSWER_TIMEOUT = 150_000; // The first question also loads the models
const DEMO_TIMEOUT = 30_000;
const HEALTH_TIMEOUT = 60_000;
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

/** False while the server sleeps, starts or loads the judgments. Never an error. */
export async function serverIsReady(signal) {
  try {
    const { data } = await http.get("/health", { signal, timeout: HEALTH_TIMEOUT });
    return data?.answers_ready === true;
  } catch {
    return false;
  }
}

/**
 * Any failed request in words for the page.
 * @returns {{message: string, waitSeconds: number|null, ownLimit?: boolean, unreachable?: boolean}}
 *          waitSeconds is set for a limit, and ownLimit if it is the limit of this demo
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
    const waitSeconds = seconds > 0 ? seconds : DEFAULT_WAIT;
    if (detail?.own) return { message: String(detail.message), waitSeconds, ownLimit: true };
    return { message: String(detail ?? ""), waitSeconds };
  }
  if (typeof detail === "string") return { message: detail, waitSeconds: null };
  if (error.code === "ECONNABORTED") {
    return { message: "This took too long.", waitSeconds: null };
  }
  if (IS_DEMO) {
    const message = "The live server did not answer. It may be asleep. The saved answers still work.";
    return { message, waitSeconds: null, unreachable: true };
  }
  // Without a message of ours, the answer comes from Vite: the backend is not running
  return { message: "The backend does not answer. Start it on port 8000.", waitSeconds: null };
}

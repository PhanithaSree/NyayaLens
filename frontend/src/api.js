import axios from "axios";

const client = axios.create({ baseURL: "/api" });

// An answer normally takes a few seconds. The first one also loads the models.
const ANSWER_TIMEOUT = 150_000;

export async function askQuestion(question, signal) {
  const options = { signal, timeout: ANSWER_TIMEOUT };
  return (await client.post("/answers", { question }, options)).data;
}

// Runs the citation check on changed copies of a quote. This never calls the AI service.
export async function testVerifier({ cnr, position, quote }) {
  const body = { cnr, position, quote };
  return (await client.post("/verifier-demo", body, { timeout: 30_000 })).data;
}

// Turns a failed request into { kind, message, seconds } for the page.
export function describeError(error) {
  const response = error.response;
  const detail = typeof response?.data?.detail === "string" ? response.data.detail : null;
  if (response?.status === 429) {
    const seconds = Number(response.headers?.["retry-after"]);
    return { kind: "limit", message: detail, seconds: seconds > 0 ? Math.ceil(seconds) : 60 };
  }
  if (detail) return { kind: "error", message: detail };
  if (error.code === "ECONNABORTED") {
    return { kind: "error", message: "This took too long. Please try again." };
  }
  // Without a message of ours, the answer comes from Vite: the backend is not running
  return {
    kind: "error",
    message: "The backend does not answer. Start it on port 8000, then try again.",
  };
}

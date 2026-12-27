import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { askQuestion, testVerifier } from "./api";
import App from "./App";
import { EXAMPLES } from "./components/QuestionForm";

vi.mock("./api", async (original) => ({
  ...(await original()),
  askQuestion: vi.fn(),
  testVerifier: vi.fn(),
}));

beforeEach(() => vi.clearAllMocks());
afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

const QUOTE = {
  evidence_id: "E1",
  quote: "The tenant is bound to pay the rent.",
  speaker: "court",
  speaker_note: "The judges' own reasoning (identified by AI, not verified)",
  opinion_label: null,
  cnr: "TEST000000000001",
  position: 7,
  judgment_title: "RAM versus SHYAM",
  citation: "2023INSC1",
  source_url: "https://example.org/a.pdf",
  place: "PDF page 4, paragraph number not verified",
  support: "full",
  support_reason: "It says so.",
};
const ANSWER = {
  status: "answered",
  message: "Checked claims: 1.",
  claims: [{ claim: "A tenant must pay.", support: "full", quotes: [QUOTE] }],
  notes: [],
  removed: [],
  notices: ["Not legal advice.", "We checked that each quote is really in the judgment."],
  warnings: [],
  candidates: [],
  seconds: { route: 0, retrieve: 0.05, answer: 1.2, verify: 0.01 },
  usage: { prompt_tokens: 100, completion_tokens: 20, reasoning_tokens: 0 },
  llm_calls: 1,
  from_cache: false,
};

const ask = (answer) => {
  askQuestion.mockResolvedValue({ ...ANSWER, ...answer });
  render(<App />);
  fireEvent.click(screen.getByText(EXAMPLES[0]));
};
const failWith = (error) => {
  askQuestion.mockRejectedValue(error);
  render(<App />);
  fireEvent.click(screen.getByText(EXAMPLES[0]));
};

test("shows the notice at once, and four examples", () => {
  render(<App />);
  expect(screen.getByText(/not legal advice/)).toBeTruthy();
  expect(EXAMPLES).toHaveLength(4);
  expect(screen.getByRole("button", { name: "Ask" }).disabled).toBe(true);
});

test("asks the typed question, and stops a question that is too long", () => {
  askQuestion.mockReturnValue(new Promise(() => {}));
  render(<App />);
  const box = screen.getByLabelText("Your legal question");
  fireEvent.change(box, { target: { value: "x".repeat(1001) } });
  expect(screen.getByRole("button", { name: "Ask" }).disabled).toBe(true);
  fireEvent.change(box, { target: { value: "  Must I pay?  " } });
  fireEvent.click(screen.getByRole("button", { name: "Ask" }));
  expect(askQuestion.mock.calls[0][0]).toBe("Must I pay?");
  expect(screen.getByText(/Searching the judgments/)).toBeTruthy();
});

test("shows the quote before the AI summary, with separate badges", async () => {
  ask({});
  const card = await screen.findByRole("article", { name: "Result 1" });
  const text = card.textContent;
  expect(text.indexOf(QUOTE.quote)).toBeLessThan(text.indexOf("AI summary"));
  expect(text.indexOf("AI summary")).toBeLessThan(text.indexOf("A tenant must pay."));
  expect(text).toContain("RAM versus SHYAM");
  expect(text).toContain("PDF page 4, paragraph number not verified");
  expect(text).toContain("identified by AI, not verified");
  expect(within(card).getByText(/Quote found in judgment/)).toBeTruthy();
  expect(screen.getByText(/not legal advice/)).toBeTruthy();
});

test.each([
  ["full", "AI thinks this supports the summary"],
  ["partly", "AI thinks this only partly supports the summary"],
  [null, "Support not checked"],
])("never shows the AI check (%s) in green or as verified", async (support, label) => {
  ask({ claims: [{ claim: "A.", support, quotes: [{ ...QUOTE, support }] }] });
  const badge = (await screen.findByText(label)).closest(".MuiChip-root");
  expect(badge.className).not.toMatch(/success/i);
  expect(badge.textContent).not.toMatch(/verified/i);
});

test("labels a separate opinion and shows the fixed note", async () => {
  ask({
    claims: [{ claim: "A.", support: null, quotes: [{ ...QUOTE, opinion_label: "One judge" }] }],
    notes: [{ judgment_title: "A", citation: "B", source_url: "C", summary: "No majority", views: [] }],
  });
  expect(await screen.findByText("One judge")).toBeTruthy();
  expect(screen.getByText("No majority")).toBeTruthy();
});

test("shows how many claims were removed, and why", async () => {
  ask({ removed: [{ claim: "", reasons: ["The AI changed or shortened the quote."] }] });
  expect(await screen.findByText(/1 claim was removed/)).toBeTruthy();
  expect(screen.getByText("The AI changed or shortened the quote.")).toBeTruthy();
});

test("says clearly when there is no answer", async () => {
  ask({ status: "not_enough_evidence", message: "Not enough evidence.", claims: [] });
  expect(await screen.findByText("No answer found")).toBeTruthy();
  expect(screen.getByText("Not enough evidence.")).toBeTruthy();
});

test("the panel is closed at first and shows the real steps", async () => {
  ask({});
  const button = await screen.findByRole("button", { name: /How this answer was found/ });
  expect(button.getAttribute("aria-expanded")).toBe("false");
  expect(screen.queryByText("Search the judgments")).toBeNull();
  fireEvent.click(button);
  expect(screen.getByText("Search the judgments")).toBeTruthy();
  expect(screen.queryByText(/correct failed claims/)).toBeNull(); // This step did not run
});

test("counts down the rate limit and never asks again by itself", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  failWith({ response: { status: 429, headers: { "retry-after": "2" }, data: { detail: "x" } } });
  expect(await screen.findByText(/try again in 2 s/)).toBeTruthy();
  expect(screen.getByRole("button", { name: "Try again" }).disabled).toBe(true);
  await act(() => vi.advanceTimersByTimeAsync(2600));
  expect(screen.getByText(/try again now/)).toBeTruthy();
  expect(askQuestion).toHaveBeenCalledTimes(1);
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(askQuestion).toHaveBeenCalledTimes(2);
});

test("explains other errors", async () => {
  failWith({ response: { status: 500, data: "" } });
  expect(await screen.findByText(/backend does not answer/)).toBeTruthy();
  cleanup();
  failWith({ response: { status: 503, data: { detail: "Groq is busy." } } });
  expect(await screen.findByText("Groq is busy.")).toBeTruthy();
});

test("the verifier demo is marked as a demo and asks no question", async () => {
  testVerifier.mockResolvedValue({
    cases: [
      { title: "Real", accepted: true, reasons: [] },
      { title: "Changed", accepted: false, reasons: ["It does not match."] },
    ],
  });
  ask({});
  fireEvent.click(await screen.findByRole("button", { name: /demo/i }));
  expect(await screen.findByText("Real: accepted")).toBeTruthy();
  expect(screen.getByText("Changed: caught and removed")).toBeTruthy();
  expect(screen.getByText(/does not use the AI service/)).toBeTruthy();
  expect(askQuestion).toHaveBeenCalledTimes(1);
});

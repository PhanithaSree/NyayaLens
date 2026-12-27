import { act, cleanup, fireEvent, render, renderHook, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

// Only the network is replaced, so the shape check of the API client runs too
const { post } = vi.hoisted(() => ({ post: vi.fn() }));
vi.mock("axios", () => ({ default: { create: () => ({ post }) } }));

import App from "./App";
import ErrorBoundary from "./components/ErrorBoundary";
import { EXAMPLES } from "./features/ask/questions";
import { useAskQuestion } from "./features/ask/useAskQuestion";

beforeEach(() => {
  post.mockReset();
  Element.prototype.scrollIntoView = vi.fn(); // jsdom does not have it
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

const QUOTE = {
  evidence_id: "E1",
  quote: "The tenant is bound to pay the rent.",
  speaker_note: "The judges' own reasoning (identified by AI, not verified)",
  opinion_label: null,
  cnr: "TEST000000000001",
  position: 7,
  judgment_title: "RAM & ORS. versus STATE OF KERALA",
  citation: "2023INSC1",
  source_url: "https://example.org/a.pdf",
  place: "PDF page 4, paragraph number not verified",
  support: "full",
  support_reason: "It says so.",
};
const NOTE = {
  judgment_title: "A versus B",
  citation: "2022INSC2",
  source_url: "https://example.org/b.pdf",
  summary: "There is no majority on this point.",
  views: [
    { heading: "Both judges accepted X", quotes: [{ quote: "We agree.", place: "PDF page 1" }] },
    { heading: "Justice P: guilty", quotes: [{ quote: "She did.", place: "PDF page 2" }] },
    { heading: "Justice Q: not guilty", quotes: [{ quote: "She did not.", place: "PDF page 3" }] },
  ],
};
const CANDIDATE = {
  judgment_title: "RAM & ORS. versus STATE OF KERALA",
  place: "PDF page 4",
  more_paragraphs: 0,
  beginning: "The tenant",
  semantic_rank: 1,
  bm25_rank: null,
  final_rank: 1,
  evidence_id: "E1",
};
const ANSWER = {
  status: "answered",
  message: "Checked claims: 1.",
  claims: [{ claim: "A tenant must pay.", quotes: [QUOTE] }],
  notes: [],
  removed: [],
  warnings: [],
  candidates: [CANDIDATE],
  seconds: { route: 0, retrieve: 0.05, answer: 1.2, verify: 0.01, support: 0.5 },
  usage: { prompt_tokens: 100, completion_tokens: 20 },
  llm_calls: 2,
  from_cache: false,
};
const NOTHING = { status: "not_enough_evidence", claims: [] };

const askExample = () => {
  render(<App />);
  fireEvent.click(screen.getByText(EXAMPLES[0]));
};
const ask = (changes = {}) => {
  post.mockResolvedValueOnce({ data: { ...ANSWER, ...changes } });
  askExample();
};
const failWith = (response) => {
  post.mockRejectedValue({ response });
  askExample();
};
const title = (name) => screen.findByRole("heading", { level: 2, name });

test("idle: shows the notices and four examples", () => {
  render(<App />);
  expect(screen.getByText("Research assistant, not legal advice")).toBeTruthy();
  const home = screen.getByRole("link", { name: "NyayaLens" });
  expect(home.querySelector("svg").getAttribute("aria-hidden")).toBe("true");
  expect(screen.getByText("50 sample judgments only")).toBeTruthy();
  expect(screen.getByText(/goes to Groq/)).toBeTruthy();
  expect(EXAMPLES).toHaveLength(4);
  expect(screen.getByRole("button", { name: "Ask" }).disabled).toBe(true);
});

test("loading: sends the typed question and lights no step", () => {
  post.mockReturnValue(new Promise(() => {}));
  const { container } = render(<App />);
  const box = screen.getByLabelText("Your legal question");
  fireEvent.change(box, { target: { value: "x".repeat(1001) } });
  expect(screen.getByRole("button", { name: "Ask" }).disabled).toBe(true);
  fireEvent.change(box, { target: { value: "  Must I pay?  " } });
  fireEvent.click(screen.getByRole("button", { name: "Ask" }));
  expect(post.mock.calls[0].slice(0, 2)).toEqual(["/answers", { question: "Must I pay?" }]);
  expect(screen.getByText(/Searching the judgments/)).toBeTruthy();
  expect(container.querySelector(".scales--moving")).toBeTruthy();
  expect(container.querySelectorAll(".step--done")).toHaveLength(0);
});

test("answered: the quote comes first, then the checks and the AI summary", async () => {
  ask();
  const text = (await screen.findByRole("article", { name: "Result 1" })).textContent;
  const order = [QUOTE.quote, "Ram v. State of Kerala", "Quote found in judgment", "AI summary"];
  const places = order.map((part) => text.indexOf(part));
  expect(places).not.toContain(-1);
  expect(places).toEqual([...places].sort((a, b) => a - b));
  expect(text).toContain("RAM & ORS. versus STATE OF KERALA");
  expect(text).toContain(QUOTE.place);
  expect(text).toContain("identified by AI, not verified");
  expect(text).toContain("can be wrong");
  expect(screen.getByText("1 quote shown, no claims removed.")).toBeTruthy();
  expect(document.activeElement).toBe(await title("What the judgments say"));
  expect(screen.getByText("Try another example")).toBeTruthy();
  expect(document.querySelectorAll(".step--done")).toHaveLength(4);
});

test("the AI check is lit only if it gave a result, and is never green", async () => {
  ask({ claims: [{ claim: "A.", quotes: [{ ...QUOTE, support: null, support_reason: "" }] }] });
  expect(await screen.findByText(/did not check if this quote supports/)).toBeTruthy();
  expect(document.querySelectorAll(".step--done")).toHaveLength(3);
  expect(document.querySelectorAll(".stamp--found")).toHaveLength(1);
});

test("answered: marks a doubt and gives grouped reasons for removed claims", async () => {
  const reasons = ["The AI changed or shortened the quote, so it does not match."];
  ask({
    claims: [{ claim: "A.", quotes: [{ ...QUOTE, opinion_label: "One judge" }] }],
    removed: [{ reasons }, { reasons }],
  });
  expect((await screen.findByText("One judge")).className).toBe("doubt");
  expect(screen.getByText(/1 quote shown, 2 claims removed/)).toBeTruthy();
  expect(screen.getByText(/^2 claims: the AI changed/)).toBeTruthy();
});

test("divided: one card for each judge, the rest below", async () => {
  ask({ ...NOTHING, notes: [NOTE] });
  await title("The judges did not agree");
  const note = screen.getByRole("complementary");
  const cards = note.querySelectorAll(".note__judges .view");
  expect([...cards].map((card) => card.querySelector("h3").textContent)).toEqual([
    "Justice P",
    "Justice Q",
  ]);
  expect(within(note).getByText("Both judges accepted X").closest("details")).toBeTruthy();
});

test("noAnswer: does not guess", async () => {
  ask(NOTHING);
  await title("We found no answer to this in our 50 judgments. So we will not guess.");
  expect(screen.queryByRole("article")).toBeNull();
});

test("noAnswer: gives the reason of the backend for other input", async () => {
  ask({ status: "not_a_question_for_us", claims: [], message: "Please ask a legal question." });
  expect(await screen.findByText("Please ask a legal question.")).toBeTruthy();
});

test("claimsFailed: says that no claim passed", async () => {
  ask({ ...NOTHING, removed: [{ reasons: ["It does not match."] }] });
  await title(/No claim passed our checks/);
});

test("rateLimited: counts down and never asks again by itself", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  failWith({ status: 429, headers: { "retry-after": "2" }, data: { detail: "x" } });
  expect(await screen.findByText(/try again in 2 s/)).toBeTruthy();
  expect(screen.getByRole("button", { name: "Try again" }).disabled).toBe(true);
  await act(() => vi.advanceTimersByTimeAsync(2600));
  expect(screen.getByText(/try again now/)).toBeTruthy();
  expect(post).toHaveBeenCalledTimes(1);
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(post).toHaveBeenCalledTimes(2);
});

test("error: explains it", async () => {
  failWith({ status: 500, data: "" });
  expect(await screen.findByText(/backend does not answer/)).toBeTruthy();
  cleanup();
  failWith({ status: 503, data: { detail: "Groq is busy." } });
  expect(await screen.findByText("Groq is busy.")).toBeTruthy();
});

const { place, ...QUOTE_WITHOUT_PLACE } = QUOTE;
test.each([
  ["no claims", { claims: undefined }],
  ["a quote without a place", { claims: [{ claim: "A.", quotes: [QUOTE_WITHOUT_PLACE] }] }],
  ["an unknown status", { status: "new" }],
])("error: a broken response with %s is not shown", async (_, changes) => {
  ask(changes);
  await title("That did not work");
  expect(screen.getByText(/cannot read/)).toBeTruthy();
  expect(screen.queryByRole("article")).toBeNull();
});

test("a late reply to an old question is ignored", async () => {
  let answerOld;
  post.mockReturnValueOnce(new Promise((resolve) => (answerOld = resolve)));
  post.mockResolvedValueOnce({ data: { ...ANSWER, claims: [{ claim: "New.", quotes: [QUOTE] }] } });
  const { result } = renderHook(() => useAskQuestion());
  act(() => void result.current.ask("old"));
  await act(() => result.current.ask("new"));
  await act(async () => answerOld({ data: { ...ANSWER, claims: [] } }));
  expect(result.current.state.question).toBe("new");
  expect(result.current.state.answer.claims[0].claim).toBe("New.");
  expect(post.mock.calls[0][2].signal.aborted).toBe(true);
});

test("the panel is closed at first and shows only the steps that ran", async () => {
  ask();
  const panel = (await screen.findByText("How this answer was found")).closest("details");
  expect(panel.open).toBe(false);
  expect(within(panel).getByText("Search the judgments")).toBeTruthy();
  expect(within(panel).queryByText(/correct failed claims/)).toBeNull();
  expect(within(panel).getByText("not in top 50")).toBeTruthy();
});

test("the verifier demo stamps what it caught and asks no question", async () => {
  ask();
  const changed = "The AI changed or shortened the quote, so it does not match.";
  const caught = (title, change = null) => ({
    title,
    quote: "Q",
    change,
    accepted: false,
    reasons: [changed],
  });
  const real = { title: "Real", quote: "Q", change: null, accepted: true, reasons: [] };
  const change = { kind: "removed", before: "It is", word: "not", after: "due." };
  const cases = [real, caught("Changed", change), caught("No paragraph"), caught("No source")];
  post.mockResolvedValueOnce({ data: { cases } });
  fireEvent.click(await screen.findByRole("button", { name: /demo/i }));
  await waitFor(() => expect(screen.getAllByText("Caught")).toHaveLength(3));
  expect(screen.getAllByText(/^We changed the quote/)).toHaveLength(3);
  expect(screen.queryByText(/^The AI changed/)).toBeNull();
  const mark = document.querySelector(".demo__change");
  expect([mark.tagName, mark.closest("blockquote").textContent]).toEqual(["DEL", "“It is not due.”"]);
  expect(screen.getByText(/does not use the AI service/)).toBeTruthy();
  expect(post.mock.calls.map(([url]) => url)).toEqual(["/answers", "/verifier-demo"]);
});

test("the error boundary shows a message instead of an empty page", () => {
  vi.spyOn(console, "error").mockImplementation(() => {});
  const Broken = () => {
    throw new Error("x");
  };
  render(
    <ErrorBoundary message="Could not be shown.">
      <Broken />
    </ErrorBoundary>,
  );
  expect(screen.getByRole("alert").textContent).toBe("Could not be shown.");
});

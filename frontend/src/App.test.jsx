import { act, cleanup, fireEvent, render, renderHook, screen, waitFor, within } from "@testing-library/react";
import { StrictMode } from "react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

// Only the network is replaced, so the shape check of the API client runs too
const { post } = vi.hoisted(() => ({ post: vi.fn() }));
vi.mock("axios", () => ({ default: { create: () => ({ post }) } }));
// Loader.test.jsx tests the waiting. Here it would only make the tests slow
vi.mock("./features/ask/timing", async (original) => ({ ...(await original()), MIN_LOADING_MS: 0 }));

import App from "./App";
import ErrorBoundary from "./components/ErrorBoundary";
import { EXAMPLES } from "./features/ask/questions";
import { useAskQuestion } from "./features/ask/useAskQuestion";

const screenIs = (size) =>
  vi.stubGlobal("matchMedia", () => ({
    matches: size === "narrow",
    addEventListener() {},
    removeEventListener() {},
  }));

beforeEach(() => {
  post.mockReset();
  // jsdom does not have it. Newer browsers return a promise
  Element.prototype.scrollIntoView = vi.fn(() => Promise.resolve());
  vi.stubGlobal("scrollBy", vi.fn());
  screenIs("wide");
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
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
  paragraph_number: null,
  pdf_page: 4,
  pdf_page_end: 9,
  quote_page: 6,
  support: "full",
  support_reason: "It says so.",
};
const second = { ...QUOTE, position: 8, quote: "The rent is due on the first day." };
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
  has_direct_answer: true,
  claims: [{ claim: "A tenant must pay.", support: "full", quotes: [QUOTE] }],
  notes: [],
  removed: [],
  warnings: [],
  candidates: [CANDIDATE],
  seconds: { route: 0, retrieve: 0.05, answer: 1.2, verify: 0.01, support: 0.5 },
  usage: { prompt_tokens: 100, completion_tokens: 20 },
  llm_calls: 2,
  from_cache: false,
};
const NOTHING = { status: "not_enough_evidence", claims: [], has_direct_answer: false };

const NONE_PASSED = "We found related passages, but no answer passed our checks.";

const askExample = () => {
  render(<App />, { wrapper: StrictMode }); // As in main.jsx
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
  expect(screen.getByRole("button", { name: "Searching…" }).disabled).toBe(true);
  expect(screen.getByRole("status").textContent).toBe("Searching the judgments");
  expect(screen.getByText("Reading judgments and checking every quote")).toBeTruthy();
  expect(container.querySelectorAll(".scales--moving")).toHaveLength(1); // Not the one at the top
  expect(container.querySelector(".steps")).toBeNull();
});

test("answered: one answer in the exact words, with numbers that lead to the sources", async () => {
  ask({
    claims: [
      { claim: "A tenant must pay.", support: "full", quotes: [QUOTE] },
      { claim: "It is due on day one.", support: "partly", quotes: [second, QUOTE] },
    ],
  });
  const card = await screen.findByRole("article", { name: "Answer written by AI" });
  expect(within(card).getAllByRole("listitem").map((line) => line.textContent)).toEqual([
    "A tenant must pay. [1]",
    "It is due on day one. [2][1]partly supported",
  ]);
  expect(within(card).getByText(/Each number shows the court’s own words/)).toBeTruthy();
  const heading = await title("Answer");
  await waitFor(() => expect(document.activeElement).toBe(heading));
  expect(screen.getAllByRole("status")[0].textContent).toBe("");

  screen.getByRole("heading", { name: "Source 1 of 2" }); // Not three
});

const third = { ...QUOTE, position: 9, quote: "The rent is paid in cash." };
const THREE_SOURCES = {
  claims: [
    { claim: "A tenant must pay.", support: "full", quotes: [QUOTE] },
    { claim: "It is due on day one.", support: "full", quotes: [second, third] },
  ],
};
// What the reader sees: the number, the quote and the marked point always belong together
const shown = () => {
  const [source, ...more] = screen.getAllByRole("article", { name: /^Source/ });
  expect(more).toEqual([]);
  return {
    source: source.getAttribute("aria-label"),
    quote: source.querySelector("mark").textContent,
    title: screen.getByRole("heading", { name: /^Source . of/ }).textContent,
    point: document.querySelector(".point--marked > span").textContent,
  };
};
const press = (name) => {
  const button = screen.getByRole("button", { name });
  button.focus();
  fireEvent.click(button);
};

test.each(["wide", "narrow"])("one source at a time, on a %s screen", async (size) => {
  screenIs(size);
  ask(THREE_SOURCES);
  await title("Answer");
  expect(shown()).toEqual({
    source: "Source 1",
    quote: `“${QUOTE.quote}”`,
    title: "Source 1 of 3",
    point: "A tenant must pay.",
  });
  const message = screen.getAllByRole("status").find((item) => item.closest(".answer"));
  expect(message.textContent).toBe(""); // Nothing was changed yet

  press("Source 3"); // A number inside a point
  expect(shown()).toMatchObject({ title: "Source 3 of 3", quote: `“${third.quote}”` });
  expect(shown().point).toBe("It is due on day one.");
  expect(message.textContent).toMatch(/^Source 3 of 3 is shown: Ram v. State of Kerala/);
  expect(screen.getByRole("button", { name: "Source 3" }).getAttribute("aria-pressed")).toBe("true");

  press("Show source 1"); // A number above the source
  expect(shown()).toMatchObject({ source: "Source 1", point: "A tenant must pay." });
  // On a phone, the panel has moved, and the keyboard focus moved with it
  expect(document.activeElement.getAttribute("aria-label")).toBe("Show source 1");

  fireEvent.click(screen.getByText("It is due on day one.")); // The point itself
  expect(shown()).toMatchObject({ source: "Source 2", point: "It is due on day one." });
});

test("on a phone, the source opens directly below its point", async () => {
  screenIs("narrow");
  ask(THREE_SOURCES);
  await title("Answer");
  press("Source 2");
  const point = screen.getByText("It is due on day one.").closest(".point");
  expect(point.nextElementSibling.textContent).toContain("Source 2 of 3");
});

test("a source shows the quote, the short and full name, the page and the stamp", async () => {
  ask();
  const source = await screen.findByRole("article", { name: "Source 1" });
  const text = source.textContent;
  expect(text).toContain(QUOTE.quote);
  expect(text).toContain("Ram v. State of Kerala");
  expect(text).toContain("RAM & ORS. versus STATE OF KERALA");
  expect(text).toContain("Paragraph number not verified, PDF page 6");
  expect(within(source).getByText("Quote found in judgment").className).toContain("stamp--found");
  const link = within(source).getByRole("link", { name: /^Open PDF at page 6/ });
  expect(link.getAttribute("href")).toBe("https://example.org/a.pdf#page=6");
  expect(link.target).toBe("_blank");
  const details = within(source).getByText("More details").closest("details");
  expect(details.open).toBe(false);
  expect(details.textContent).toContain("identified by AI, not verified");
  expect(details.textContent).toContain("This opinion can be wrong");
});

test("an unknown page is not guessed", async () => {
  ask({ claims: [{ claim: "A.", support: null, quotes: [{ ...QUOTE, support: null, quote_page: null }] }] });
  const link = await screen.findByRole("link", { name: /^Open PDF, pages 4–9/ });
  expect(link.getAttribute("href")).toBe("https://example.org/a.pdf#page=4");
  expect(screen.getByText(/did not check if this quote supports/)).toBeTruthy();
});

test("warnings are always visible, and removed points only in the panel below", async () => {
  const reasons = ["The AI changed or shortened the quote, so it does not match."];
  const earlier = "May come from an earlier decision (found by code)";
  const quote = { ...QUOTE, opinion_label: "One judge", speaker_note: `${earlier}. The AI said: X` };
  ask({
    claims: [{ claim: "A.", support: null, quotes: [quote] }],
    removed: [{ reasons }, { reasons }],
  });
  for (const warning of ["One judge", earlier]) {
    const shown = await screen.findByText(warning);
    expect(shown.className).toContain("doubt");
    expect(shown.closest("details")).toBeNull();
  }
  const panel = screen.getByText("How this answer was found").closest("details");
  expect(panel.open).toBe(false);
  for (const text of ["2 points were removed.", /^2 points: the AI changed/]) {
    expect(screen.getByText(text).closest("details")).toBe(panel); // The only place
  }
  // Not the whole page: a saved question has this word
  expect(document.querySelector(".results").textContent).not.toMatch(/claim/i);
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

test("divided: says when no point passed, and counts them only in the panel", async () => {
  ask({ ...NOTHING, notes: [NOTE], removed: [{ reasons: ["It does not match."] }] });
  await title("The judges did not agree");
  expect(screen.getByText(NONE_PASSED).closest("details")).toBeNull();
  const count = screen.getByText("1 point was removed.");
  expect(count.closest("details").textContent).toContain("How we searched");
});

test("related: keeps the points when none is a direct answer", async () => {
  ask({ has_direct_answer: false });
  await title("We found no direct answer. These related points may help.");
  expect(screen.getByRole("article", { name: "Answer written by AI" })).toBeTruthy();
});

test("notOurCase: names the case that we do not have", async () => {
  const message = "We do not have “A v. B” in our database.";
  ask({ ...NOTHING, status: "case_not_indexed", message });
  await title("We do not have this case");
  expect(screen.getByText(message)).toBeTruthy();
});

test("divided: the note comes before what the AI found", async () => {
  ask({ notes: [NOTE] });
  await title("The judges did not agree");
  const found = screen.getByRole("article", { name: "Answer written by AI" });
  const order = screen.getByRole("complementary").compareDocumentPosition(found);
  expect(order & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
});

test("noAnswer: does not guess", async () => {
  ask(NOTHING);
  await title("We found no answer to this in our 50 judgments. So we will not guess.");
  expect(screen.getByText("How we searched")).toBeTruthy();
  expect(screen.queryByText("How this answer was found")).toBeNull();
  expect(screen.queryByRole("article")).toBeNull();
});

test("noAnswer: gives the reason of the backend for other input", async () => {
  ask({ status: "not_a_question_for_us", claims: [], message: "Please ask a legal question." });
  expect(await screen.findByText("Please ask a legal question.")).toBeTruthy();
});

test("claimsFailed: says that no claim passed", async () => {
  ask({ ...NOTHING, removed: [{ reasons: ["It does not match."] }] });
  await title(NONE_PASSED);
  expect(screen.getByText("1 point was removed.").closest("details")).toBeTruthy();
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

const { pdf_page, ...QUOTE_WITHOUT_PAGE } = QUOTE;
test.each([
  ["no claims", { claims: undefined }],
  ["a quote without a page", { claims: [{ claim: "A.", support: null, quotes: [QUOTE_WITHOUT_PAGE] }] }],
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
  post.mockResolvedValueOnce({ data: { ...ANSWER, claims: [{ claim: "New.", support: null, quotes: [QUOTE] }] } });
  const { result } = renderHook(() => useAskQuestion());
  act(() => void result.current.ask("old"));
  await act(() => result.current.ask("new"));
  await act(async () => answerOld({ data: { ...ANSWER, claims: [] } }));
  expect(result.current.state.question).toBe("new");
  expect(result.current.state.answer.claims[0].claim).toBe("New.");
  expect(post.mock.calls[0][2].signal.aborted).toBe(true);
});

test("the panel is closed at first and shows the four steps with their times", async () => {
  ask();
  const panel = (await screen.findByText("How this answer was found")).closest("details");
  expect(panel.open).toBe(false);
  const steps = [...panel.querySelectorAll(".step")].map((step) => step.textContent);
  expect(steps).toEqual([
    "✓Search: 0.05 s",
    "✓Answer: 1.20 s",
    "✓Quote check: 0.01 s",
    "✓AI check: 0.50 s",
  ]);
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

test("the verifier demo tests the source that is shown", async () => {
  ask(THREE_SOURCES);
  await title("Answer");
  press("Show source 2");
  post.mockResolvedValueOnce({ data: { cases: [] } });
  press(/demo/i);
  expect(await screen.findByText(/We changed copies of source 2/)).toBeTruthy();
  expect(post.mock.calls.at(-1)[1]).toMatchObject({ position: 8 });
  press("Show source 3"); // The old demo closes: it was about another source
  expect(screen.queryByText(/We changed copies/)).toBeNull();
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

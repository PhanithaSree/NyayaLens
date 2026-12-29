import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

const { get, post } = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock("axios", () => ({ default: { create: () => ({ get, post }) } }));
vi.mock("./config", async (original) => ({ ...(await original()), IS_DEMO: true }));
vi.mock("./features/ask/timing", async (original) => ({ ...(await original()), MIN_LOADING_MS: 0 }));

import { checkAnswer } from "./api/answerShape";
import App from "./App";
import saved from "./features/ask/savedAnswers.json";

const WAKING =
  "The live server is waking up. This can take a few minutes. Try a saved answer meanwhile.";
const health = (ready) => ({ data: { status: "ok", version: "1", answers_ready: ready } });
const after = (milliseconds) => act(() => vi.advanceTimersByTimeAsync(milliseconds));
const askButton = () => screen.getByRole("button", { name: "Ask" });
const type = () =>
  fireEvent.change(screen.getByLabelText("Your legal question"), { target: { value: "Must I?" } });

beforeEach(() => {
  vi.useFakeTimers();
  get.mockReset();
  post.mockReset();
  Element.prototype.scrollIntoView = vi.fn();
  vi.stubGlobal("matchMedia", () => ({
    matches: false,
    addEventListener() {},
    removeEventListener() {},
  }));
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

test("opening the page wakes the server, and questions wait until it is ready", async () => {
  get.mockRejectedValueOnce(new Error("asleep"));
  get.mockResolvedValueOnce(health(false));
  get.mockResolvedValue(health(true));
  render(<App />);
  type();
  expect(screen.getByText(WAKING)).toBeTruthy();
  expect(askButton().disabled).toBe(true);
  await after(5000);
  expect(screen.getByText(WAKING)).toBeTruthy(); // It answers, but still loads the judgments
  await after(5000);
  expect(screen.getByText(/The live server is ready. You can ask 3 live questions/)).toBeTruthy();
  expect(askButton().disabled).toBe(false);
  await after(60_000);
  expect(get).toHaveBeenCalledTimes(3); // Then it lets the server sleep again
});

test("it stops asking a server that never answers", async () => {
  get.mockRejectedValue(new Error("asleep"));
  render(<App />);
  await after(6 * 60 * 1000);
  expect(screen.getByText(/does not answer. The saved answers still work/)).toBeTruthy();
  const calls = get.mock.calls.length;
  await after(60_000);
  expect(get).toHaveBeenCalledTimes(calls);
});

test.each(saved.answers.map((item) => [item.id, item]))(
  "saved answer %i opens without the server and says that it is saved",
  async (_, item) => {
    get.mockReturnValue(new Promise(() => {}));
    checkAnswer(item.answer); // The page can read it
    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: new RegExp(`^${item.question.slice(0, 40)}`) }));
    await after(0);
    expect(screen.getByText(/^Saved answer from 28 December 2026. It is not a new answer/)).toBeTruthy();
    expect(screen.getByText("Research assistant, not legal advice")).toBeTruthy();
    const text = document.querySelector(".results").textContent; // With every special space of the AI
    for (const { claim } of item.answer.claims) expect(text).toContain(claim);
    if (item.answer.claims.length === 0) {
      expect(screen.getByRole("heading", { name: /we will not guess/ })).toBeTruthy();
    }
    expect(post).not.toHaveBeenCalled();
  },
);

const askLive = async (response) => {
  get.mockResolvedValue(health(true));
  post.mockRejectedValue({ response });
  render(<App />);
  await after(0);
  type();
  fireEvent.click(askButton());
  await after(0);
};

test("the daily limit is explained, without a button that cannot work", async () => {
  const message = "You have used your 3 live questions for today. The saved answers still work.";
  const headers = { "retry-after": "30000" };
  await askLive({ status: 429, headers, data: { detail: { message, own: true } } });
  expect(screen.getByRole("heading", { name: "The free limit is reached" })).toBeTruthy();
  expect(screen.getByText(message)).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
});

test("a server that fell asleep is woken again", async () => {
  await askLive(undefined);
  expect(screen.getByText(/The live server did not answer/)).toBeTruthy();
  expect(get).toHaveBeenCalledTimes(2);
});

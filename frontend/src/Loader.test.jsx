import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

const { post } = vi.hoisted(() => ({ post: vi.fn() }));
vi.mock("axios", () => ({ default: { create: () => ({ post }) } }));

import App from "./App";
import { EXAMPLES } from "./features/ask/questions";

const NO_ANSWER = {
  ...{ status: "not_enough_evidence", message: "", claims: [], has_direct_answer: false, removed: [], notes: [] },
  ...{ candidates: [], warnings: [], seconds: {}, llm_calls: 0, from_cache: true },
  usage: { prompt_tokens: 0, completion_tokens: 0 },
};
const after = (milliseconds) => act(() => vi.advanceTimersByTimeAsync(milliseconds));
const heading = () => screen.queryByRole("heading", { name: /We found no answer/ });

beforeEach(() => {
  vi.useFakeTimers();
  Element.prototype.scrollIntoView = vi.fn();
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

const askWithDelay = (milliseconds, answer = { data: NO_ANSWER }) => {
  post.mockImplementation(
    () => new Promise((resolve) => setTimeout(() => resolve(answer), milliseconds)),
  );
  render(<App />);
  fireEvent.click(screen.getByText(EXAMPLES[0]));
};

test("a saved answer shows the loader for 0.8 seconds, and the page scrolls once", async () => {
  askWithDelay(5);
  expect(screen.getByText(/Your question:/).parentElement.textContent).toContain(EXAMPLES[0]);
  await after(790);
  expect(heading()).toBeNull();
  await after(20);
  expect(heading()).toBeTruthy();
  expect(document.querySelector(".loader--leaving")).toBeTruthy();
  expect(document.querySelector(".scales--moving")).toBeNull();
  expect(Element.prototype.scrollIntoView).toHaveBeenCalledTimes(1);
});

test("a slow answer changes the text after 8 seconds, and then waits no longer", async () => {
  askWithDelay(9000);
  await after(7900);
  expect(screen.getByText("Reading judgments and checking every quote")).toBeTruthy();
  await after(200);
  expect(screen.getByText("This is taking longer than usual")).toBeTruthy();
  await after(910);
  expect(heading()).toBeTruthy();
});

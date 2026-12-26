import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { getHealth } from "./api";
import App from "./App";

vi.mock("./api");

afterEach(cleanup);

test("shows the API version when the API answers", async () => {
  vi.mocked(getHealth).mockResolvedValue({ status: "ok", version: "9.9.9" });
  render(<App />);
  expect(await screen.findByText(/version 9\.9\.9/)).toBeTruthy();
});

test("shows an error when the API cannot be reached", async () => {
  vi.mocked(getHealth).mockRejectedValue(new Error("offline"));
  render(<App />);
  expect(await screen.findByText(/Cannot reach the API/)).toBeTruthy();
});

import { useState } from "react";

import { describeError, testVerifier } from "../../api/client";

const CLOSED = { phase: "closed", cases: [], message: "" };

export function useVerifierDemo(quote) {
  const [demo, setDemo] = useState(CLOSED);

  const run = async () => {
    setDemo({ ...CLOSED, phase: "running" });
    try {
      const { cases } = await testVerifier(quote);
      setDemo({ ...CLOSED, phase: "done", cases });
    } catch (error) {
      setDemo({ ...CLOSED, phase: "failed", message: describeError(error).message });
    }
  };

  return { demo, run, close: () => setDemo(CLOSED) };
}

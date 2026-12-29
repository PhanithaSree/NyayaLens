import { useEffect, useRef } from "react";

import ErrorBoundary from "../../components/ErrorBoundary";
import { STATUS } from "../ask/status";
import "./answer.css";
import LoaderPanel from "./LoaderPanel";
import ResultBody from "./ResultBody";

/** The place of the answer. It is there from the start of the search, so nothing jumps later. */
export default function Results({ state, onRetry }) {
  const top = useRef(null);
  const loading = state.status === STATUS.LOADING;

  // With braces: newer browsers return a promise here, and React would take it for a cleanup
  useEffect(() => {
    top.current.scrollIntoView();
  }, []);

  return (
    <section className="results" aria-label="Result" aria-busy={loading}>
      <div className="wrap">
        <p className="results__question" ref={top}>
          <span className="soft">{state.savedOn ? "Saved question:" : "Your question:"}</span>{" "}
          {state.question}
        </p>
        {state.savedOn && (
          <p className="saved-label">
            Saved answer from {state.savedOn}. It is not a new answer: the AI service was not asked.
          </p>
        )}
        <div className="stage">
          <LoaderPanel leaving={!loading} />
          {!loading && (
            <ErrorBoundary message="This answer could not be shown. Please ask again.">
              <ResultBody state={state} onRetry={onRetry} />
            </ErrorBoundary>
          )}
        </div>
      </div>
    </section>
  );
}

import SearchResults from "./SearchResults";
import "./trace.css";

const STEPS = {
  route: "Check the question",
  retrieve: "Search the judgments",
  answer: "Ask the AI for claims and quotes",
  verify: "Check every quote in code",
  repair: "Ask the AI to correct failed claims",
  support: "Ask the AI if the quotes support the claims",
};

const time = (seconds) => (seconds < 0.01 ? "under 0.01 s" : `${seconds.toFixed(2)} s`);

/** @param {{answer: import("../../api/answerShape").Answer}} props */
export default function TracePanel({ answer }) {
  const steps = Object.entries(STEPS).filter(([name]) => name in answer.seconds);
  const total = Object.values(answer.seconds).reduce((sum, value) => sum + value, 0);
  const tokens = answer.usage.prompt_tokens + answer.usage.completion_tokens;
  const quotes = answer.claims.flatMap((claim, index) =>
    claim.quotes.map((quote) => ({ ...quote, result: index + 1 })),
  );

  return (
    <details className="card trace">
      <summary className="trace__title">How this answer was found</summary>

      <h3>Steps</h3>
      <dl className="trace__steps small">
        {steps.map(([name, label]) => (
          <div key={name}>
            <dt>{label}</dt>
            <dd>{time(answer.seconds[name])}</dd>
          </div>
        ))}
      </dl>
      <p className="small soft">
        Total {time(total)}. AI calls for this answer: {answer.llm_calls}, tokens: {tokens}.
        {answer.from_cache && " A saved AI reply was used, and the quotes were checked again."}
      </p>

      {answer.candidates.length > 0 && <SearchResults candidates={answer.candidates} />}

      {quotes.length + answer.removed.length > 0 && (
        <>
          <h3>Result of the quote check</h3>
          <ul className="small">
            {quotes.map((quote, index) => (
              <li key={index}>
                Result {quote.result}, from {quote.evidence_id}: quote found in judgment ({quote.place})
              </li>
            ))}
            {answer.removed.map((claim, index) => (
              <li key={`removed-${index}`}>Removed: {claim.reasons.join(" ")}</li>
            ))}
          </ul>
        </>
      )}
    </details>
  );
}

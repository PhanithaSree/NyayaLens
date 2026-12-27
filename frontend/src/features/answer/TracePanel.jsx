import { placeText, pointWording } from "../../utils/answerText";
import SearchResults from "./SearchResults";
import StepRow from "./StepRow";
import "./trace.css";

/** @param {{answer: import("../../api/answerShape").Answer}} props */
export default function TracePanel({ answer, sources }) {
  const total = Object.values(answer.seconds).reduce((sum, value) => sum + value, 0);
  const tokens = answer.usage.prompt_tokens + answer.usage.completion_tokens;

  return (
    <details className="card trace">
      <summary className="trace__title">
        {sources.length > 0 ? "How this answer was found" : "How we searched"}
      </summary>

      <h3>Steps</h3>
      <StepRow answer={answer} />
      <p className="small soft">
        Total {total.toFixed(2)} s. AI calls for this answer: {answer.llm_calls}, tokens: {tokens}.
        {answer.from_cache && " A saved AI reply was used, and the quotes were checked again."}
        {"repair" in answer.seconds && " No point passed at first, so the AI got a second try."}
      </p>

      {answer.candidates.length > 0 && <SearchResults candidates={answer.candidates} />}

      {sources.length + answer.removed.length > 0 && (
        <>
          <h3>Result of the quote check</h3>
          <ul className="small">
            {sources.map((quote, index) => (
              <li key={index}>
                Source {index + 1}, from {quote.evidence_id}: quote found in judgment (
                {placeText(quote)})
              </li>
            ))}
            {answer.removed.map((point, index) => (
              <li key={`removed-${index}`}>Removed: {pointWording(point.reasons.join(" "))}</li>
            ))}
          </ul>
        </>
      )}
    </details>
  );
}

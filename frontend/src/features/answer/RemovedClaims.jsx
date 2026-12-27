import { countsText, groupReasons } from "../../utils/answerText";

/** The status line. It gives only reasons: a removed claim can hold an invented name or number. */
export default function RemovedClaims({ answer }) {
  if (answer.removed.length === 0) return <p className="counts">{countsText(answer)}.</p>;
  return (
    <details className="counts">
      <summary>
        {countsText(answer)}. <span className="counts__why">Why?</span>
      </summary>
      <ul>
        {groupReasons(answer.removed).map((reason) => (
          <li key={reason}>{reason}</li>
        ))}
      </ul>
    </details>
  );
}

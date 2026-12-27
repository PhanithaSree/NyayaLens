import { groupReasons, removedText } from "../../utils/answerText";

/** It gives only reasons: a removed point can hold an invented name or number. */
export default function RemovedPoints({ removed }) {
  return (
    <details className="removed small">
      <summary>
        {removedText(removed)}. <span className="removed__why">Why?</span>
      </summary>
      <ul>
        {groupReasons(removed).map((reason) => (
          <li key={reason}>{reason}</li>
        ))}
      </ul>
    </details>
  );
}

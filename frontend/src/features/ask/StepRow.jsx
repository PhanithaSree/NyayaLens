/** @param {import("../../api/answerShape").Answer} answer */
function stepsOf(answer) {
  const ran = (name) => answer !== null && name in answer.seconds;
  const quotes = answer?.claims.flatMap((claim) => claim.quotes) ?? [];
  return [
    { label: "Search", done: ran("retrieve") },
    { label: "Answer", done: ran("answer") },
    { label: "Quote check", done: ran("verify") },
    // This check can run and still give no result
    { label: "AI check", done: ran("support") && quotes.some((quote) => quote.support !== null) },
  ];
}

/**
 * The backend sends one reply at the end, so it cannot report steps while it works.
 * We light them when the answer is here, and never pretend to know more.
 */
export default function StepRow({ answer }) {
  return (
    <ol className="steps" aria-label="Steps of an answer">
      {stepsOf(answer).map(({ label, done }) => (
        <li key={label} className={done ? "step step--done" : "step"}>
          <span className="step__dot" aria-hidden="true">
            {done ? "✓" : ""}
          </span>
          {label}
          {answer && <span className="visually-hidden">{done ? ": done" : ": no result"}</span>}
        </li>
      ))}
    </ol>
  );
}

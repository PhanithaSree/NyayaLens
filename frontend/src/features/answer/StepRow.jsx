const time = (seconds) => (seconds < 0.01 ? "under 0.01 s" : `${seconds.toFixed(2)} s`);

/** @param {import("../../api/answerShape").Answer} answer */
function stepsOf({ seconds, claims }) {
  const checked = claims.some((claim) => claim.quotes.some((quote) => quote.support !== null));
  return [
    { label: "Search", took: seconds.retrieve },
    // With a second try, both together
    { label: "Answer", took: "answer" in seconds ? seconds.answer + (seconds.repair ?? 0) : undefined },
    { label: "Quote check", took: seconds.verify },
    // This check can run and still give no result
    { label: "AI check", took: checked ? seconds.support : undefined },
  ];
}

export default function StepRow({ answer }) {
  return (
    <ol className="steps">
      {stepsOf(answer).map(({ label, took }) => {
        const done = took !== undefined;
        return (
          <li key={label} className={done ? "step step--done" : "step"}>
            <span className="step__dot" aria-hidden="true">
              {done ? "✓" : ""}
            </span>
            {label}: {done ? time(took) : "no result"}
          </li>
        );
      })}
    </ol>
  );
}

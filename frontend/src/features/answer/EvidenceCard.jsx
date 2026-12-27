import CaseName from "../../components/CaseName";
import MarginChecks from "./MarginChecks";
import VerifierDemo from "./VerifierDemo";

const LAST_STEP = 3; // From the fourth card on, cards rise together, so nobody waits longer

function Evidence({ quote, summary }) {
  return (
    <div className="evidence">
      <div>
        <blockquote className="quote">
          <mark className="quote__mark">“{quote.quote}”</mark>
        </blockquote>
        <CaseName title={quote.judgment_title} citation={quote.citation} />
      </div>
      <MarginChecks quote={quote} />
      {summary && (
        <div className="summary">
          <h3 className="summary__title">AI summary</h3>
          <p>{summary}</p>
        </div>
      )}
      <VerifierDemo quote={quote} />
    </div>
  );
}

/** @param {{claim: import("../../api/answerShape").Claim, index: number}} props */
export default function EvidenceCard({ claim, index }) {
  return (
    <article
      className="card card--rise"
      aria-label={`Result ${index + 1}`}
      style={{ "--i": Math.min(index, LAST_STEP) }}
    >
      {claim.quotes.map((quote, position) => (
        <Evidence
          key={`${quote.cnr}-${quote.position}-${quote.quote}`}
          quote={quote}
          summary={position === claim.quotes.length - 1 ? claim.claim : null}
        />
      ))}
    </article>
  );
}

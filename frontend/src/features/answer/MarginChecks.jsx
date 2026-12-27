import { splitSpeaker } from "../../utils/answerText";

const SUPPORT = {
  full: "The AI thinks this quote supports the summary.",
  partly: "The AI thinks this quote supports the summary only partly.",
};

/** Green is only for the check in code. The opinion of the AI stays plain text. */
export default function MarginChecks({ quote }) {
  const { doubt, speaker } = splitSpeaker(quote.speaker_note);
  const support = SUPPORT[quote.support];
  return (
    <div className="margin small">
      <p className="stamp stamp--found">Quote found in judgment</p>
      <p>
        {quote.place}
        <br />
        <a href={quote.source_url} target="_blank" rel="noopener noreferrer">
          Open the PDF<span className="visually-hidden"> (new tab)</span>
        </a>
      </p>
      {quote.opinion_label && <p className="doubt">{quote.opinion_label}</p>}
      {doubt && <p className="doubt">{doubt}</p>}
      <p>
        <strong>Who is speaking:</strong> {speaker}
      </p>
      {support ? (
        <p className="soft">
          {support} {quote.support_reason} This opinion can be wrong.
        </p>
      ) : (
        <p className="soft">The AI did not check if this quote supports the summary.</p>
      )}
    </div>
  );
}

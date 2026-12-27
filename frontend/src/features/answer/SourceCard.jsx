import CaseName from "../../components/CaseName";
import { pdfLink, placeText, splitSpeaker } from "../../utils/answerText";

const SUPPORT = {
  full: "The AI thinks this quote supports its point.",
  partly: "The AI thinks this quote supports its point only partly.",
};

/** @param {{quote: import("../../api/answerShape").Quote, number: number, shown: boolean}} props */
export default function SourceCard({ quote, number, shown }) {
  const { doubt, speaker } = splitSpeaker(quote.speaker_note);
  const { href, label } = pdfLink(quote);
  const support = SUPPORT[quote.support];
  return (
    // Hidden also from screen readers and the keyboard: see answer.css
    <article className="source" aria-label={`Source ${number}`} aria-hidden={!shown}>
      <blockquote className="quote">
        <mark className="quote__mark">“{quote.quote}”</mark>
      </blockquote>
      <CaseName title={quote.judgment_title} citation={quote.citation} />
      <p className="small">
        {placeText(quote)}
        <br />
        <a href={href} target="_blank" rel="noopener noreferrer">
          {label}
          <span className="visually-hidden"> (new tab)</span>
        </a>
      </p>
      <p className="stamp stamp--found small">Quote found in judgment</p>
      {quote.opinion_label && <p className="doubt small">{quote.opinion_label}</p>}
      {doubt && <p className="doubt small">{doubt}</p>}
      <details className="small">
        <summary>More details</summary>
        <p>
          <strong>Who is speaking:</strong> {speaker}
        </p>
        <p>
          <strong>AI opinion:</strong>{" "}
          {support
            ? `${support} ${quote.support_reason} This opinion can be wrong.`
            : "The AI did not check if this quote supports its point."}
        </p>
      </details>
    </article>
  );
}

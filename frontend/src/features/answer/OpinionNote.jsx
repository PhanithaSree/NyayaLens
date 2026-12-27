import CaseName from "../../components/CaseName";
import { splitViews } from "../../utils/answerText";

function Quotes({ quotes }) {
  return quotes.map(({ quote, place }) => (
    <div key={quote} className="view__quote">
      <blockquote>“{quote}”</blockquote>
      <p className="small soft">{place}</p>
    </div>
  ));
}

/**
 * Our fixed note for judges who did not agree. The AI does not write it.
 * @param {{note: import("../../api/answerShape").Note}} props
 */
export default function OpinionNote({ note }) {
  const { judges, others } = splitViews(note.views);
  return (
    <aside className="card note" aria-label="Note about the judges">
      <p>{note.summary}</p>
      <CaseName title={note.judgment_title} citation={note.citation} />
      {judges.length > 0 && (
        <div className="note__judges">
          {judges.map(({ judge, position, quotes }) => (
            <section key={judge} className="view">
              <h3>{judge}</h3>
              <p className="view__position">{position}</p>
              <Quotes quotes={quotes} />
            </section>
          ))}
        </div>
      )}
      {others.length > 0 && (
        <details>
          <summary>What both judges accepted, and their joint order</summary>
          {others.map(({ heading, quotes }) => (
            <section key={heading} className="view__other">
              <h3>{heading}</h3>
              <Quotes quotes={quotes} />
            </section>
          ))}
        </details>
      )}
      <p className="small soft">
        This is a fixed note, not written by the AI for this question.{" "}
        <a href={note.source_url} target="_blank" rel="noopener noreferrer">
          Open the PDF<span className="visually-hidden"> (new tab)</span>
        </a>
      </p>
    </aside>
  );
}

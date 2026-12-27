import SourceCard from "./SourceCard";

/**
 * One source at a time. Beside the answer, all of them lie in the same place and only one is
 * visible. So the panel is always as high as the longest one, and nothing below it jumps.
 */
export default function SourcePanel({ sources, choice }) {
  const { source, changed, chooseSource, panel } = choice;
  return (
    <section
      className={changed ? "card sources sources--still" : "card sources"}
      aria-labelledby="sources-title"
      ref={panel}
    >
      <div className="sources__top">
        <h3 id="sources-title">
          Source {source} of {sources.length}
        </h3>
        {sources.length > 1 && (
          <div className="sources__numbers" role="group" aria-label="Choose a source">
            {sources.map((_, index) => {
              const number = index + 1;
              return (
                <button
                  key={number}
                  type="button"
                  data-source={number}
                  className={number === source ? "number number--active" : "number"}
                  aria-label={`Show source ${number}`}
                  aria-pressed={number === source}
                  onClick={(event) => chooseSource(number, event.currentTarget)}
                >
                  {number}
                </button>
              );
            })}
          </div>
        )}
      </div>
      <div className="sources__stack">
        {sources.map((quote, index) => (
          <SourceCard key={index} quote={quote} number={index + 1} shown={index + 1 === source} />
        ))}
      </div>
    </section>
  );
}

/** The points in their order and exact wording. Nothing is rewritten here. */
export default function AnswerCard({ title, points, active, onSource, children }) {
  return (
    <article className="card answer__card" aria-label="Answer written by AI">
      {title && <h3>{title}</h3>}
      <ul className="answer__points">
        {points.map((point, index) => (
          <li key={index}>
            <span>{point.text}</span>{" "}
            {point.numbers.map((number) => (
              <button
                key={number}
                type="button"
                className={active === number ? "cite cite--active" : "cite"}
                aria-label={`Source ${number}`}
                onClick={() => onSource(number)}
              >
                [{number}]
              </button>
            ))}
            {point.support === "partly" && <span className="partly">partly supported</span>}
          </li>
        ))}
      </ul>
      <p className="small soft">Written by AI. Each number links to the court’s own words.</p>
      {children}
    </article>
  );
}

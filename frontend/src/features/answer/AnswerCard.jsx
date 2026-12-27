/**
 * The points in their order and exact wording. Nothing is rewritten here.
 * With a panel, the source opens below the marked point.
 */
export default function AnswerCard({ title, points, choice, panel }) {
  return (
    <article className="card answer__card" aria-label="Answer written by AI">
      {title && <h3>{title}</h3>}
      <ul className="answer__points">
        {points.map((point, index) => {
          const marked = choice.point === index;
          return (
            <li key={index}>
              {/* A shortcut for the mouse and the finger. By keyboard, the numbers do the same */}
              <div
                className={marked ? "point point--marked" : "point"}
                onClick={(event) => {
                  if (!event.target.closest("button")) choice.choosePoint(index, event.currentTarget);
                }}
              >
                <span>{point.text}</span>{" "}
                {point.numbers.map((number) => {
                  const active = marked && choice.source === number;
                  return (
                    <button
                      key={number}
                      type="button"
                      className={active ? "cite cite--active" : "cite"}
                      aria-label={`Source ${number}`}
                      aria-pressed={active}
                      onClick={(event) => choice.chooseInPoint(index, number, event.currentTarget)}
                    >
                      [{number}]
                    </button>
                  );
                })}
                {point.support === "partly" && <span className="partly">partly supported</span>}
              </div>
              {marked && panel}
            </li>
          );
        })}
      </ul>
      <p className="small soft">Written by AI. Each number shows the court’s own words.</p>
    </article>
  );
}

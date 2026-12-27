import { useRef, useState } from "react";

import AnswerCard from "./AnswerCard";
import SourceCard from "./SourceCard";

/** The answer on the left, the court's words on the right. A number leads to its source. */
export default function AnswerWithSources({ title, points, sources, children }) {
  const [active, setActive] = useState(null);
  const cards = useRef(new Map());

  const showSource = (number) => {
    setActive(number);
    const card = cards.current.get(number);
    card.focus({ preventScroll: true });
    card.scrollIntoView({ block: "nearest" }); // Does nothing if the card is already visible
  };

  return (
    <div className="answer">
      <AnswerCard title={title} points={points} active={active} onSource={showSource}>
        {children}
      </AnswerCard>
      <section className="sources" aria-labelledby="sources-title">
        <h3 id="sources-title">Sources</h3>
        {sources.map((quote, index) => (
          <SourceCard
            key={index}
            quote={quote}
            number={index + 1}
            active={active === index + 1}
            cardRef={(card) => {
              if (card) cards.current.set(index + 1, card);
              else cards.current.delete(index + 1);
            }}
          />
        ))}
      </section>
    </div>
  );
}

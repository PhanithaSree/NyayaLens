import { useState } from "react";

import "./ask.css";
import Examples from "./Examples";
import QuestionForm from "./QuestionForm";
import ScalesLoader from "./ScalesLoader";
import { STATUS } from "./status";
import StepRow from "./StepRow";

export default function AskSection({ state, onAsk }) {
  const [question, setQuestion] = useState("");
  const loading = state.status === STATUS.LOADING;

  const askExample = (example) => {
    setQuestion(example);
    onAsk(example);
  };

  return (
    <section className="ask" aria-labelledby="ask-title">
      <div className="wrap">
        <div className="ask__intro">
          <div>
            <h1 id="ask-title" className="ask__title">
              See the court’s own words first
            </h1>
            <p className="ask__scope">
              Answers cover <strong>50 sample judgments only</strong> of the Supreme Court of India,
              not Acts or other judgments.
            </p>
          </div>
          <ScalesLoader moving={loading} />
        </div>
        <QuestionForm question={question} onChange={setQuestion} onAsk={onAsk} busy={loading} />
        <Examples closed={state.hadResult} busy={loading} onPick={askExample} />
        <StepRow answer={state.answer} />
        <p role="status" className="ask__status">
          {loading &&
            "Searching the judgments and checking the quotes. The first question can take longer."}
        </p>
      </div>
    </section>
  );
}

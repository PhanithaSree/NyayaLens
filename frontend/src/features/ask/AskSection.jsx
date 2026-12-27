import { useState } from "react";

import ScalesLoader from "../../components/ScalesLoader";
import "./ask.css";
import Examples from "./Examples";
import QuestionForm from "./QuestionForm";
import { STATUS } from "./status";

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
              Answers you can check against the court’s own words
            </h1>
            <p className="ask__scope">
              Answers cover <strong>50 sample judgments only</strong> of the Supreme Court of India,
              not Acts or other judgments.
            </p>
          </div>
          <ScalesLoader />
        </div>
        <QuestionForm question={question} onChange={setQuestion} onAsk={onAsk} busy={loading} />
        <Examples closed={state.run > 0} busy={loading} onPick={askExample} />
      </div>
    </section>
  );
}

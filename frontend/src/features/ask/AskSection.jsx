import { useState } from "react";

import ScalesLoader from "../../components/ScalesLoader";
import { IS_DEMO } from "../../config";
import "./ask.css";
import Examples from "./Examples";
import QuestionForm from "./QuestionForm";
import SavedAnswers from "./SavedAnswers";
import ServerNote from "./ServerNote";
import { STATUS } from "./status";
import { SERVER } from "./useServer";

export default function AskSection({ state, server, onAsk, onSaved }) {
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
        <QuestionForm
          question={question}
          onChange={setQuestion}
          onAsk={onAsk}
          busy={loading}
          ready={server === SERVER.READY}
        />
        <ServerNote server={server} />
        {/* In the demo, a click here would use up one of the few live questions */}
        {!IS_DEMO && <Examples closed={state.run > 0} busy={loading} onPick={askExample} />}
        <SavedAnswers closed={state.run > 0} onPick={onSaved} />
      </div>
    </section>
  );
}

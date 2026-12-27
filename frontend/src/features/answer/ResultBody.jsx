import { useEffect, useRef } from "react";

import { numberSources, pointWording } from "../../utils/answerText";
import { STATUS } from "../ask/status";
import AnswerWithSources from "./AnswerWithSources";
import Failure from "./Failure";
import OpinionNote from "./OpinionNote";
import RemovedPoints from "./RemovedPoints";
import TracePanel from "./TracePanel";
import VerifierDemo from "./VerifierDemo";

const HEADINGS = {
  [STATUS.ANSWERED]: "Answer",
  [STATUS.DIVIDED]: "The judges did not agree",
  [STATUS.NO_ANSWER]: "We found no answer to this in our 50 judgments. So we will not guess.",
  [STATUS.CLAIMS_FAILED]: "No point passed our checks. So we show none.",
  [STATUS.RATE_LIMITED]: "The free limit is reached",
  [STATUS.ERROR]: "That did not work",
};
const TEXTS = {
  [STATUS.NO_ANSWER]:
    "Only 50 sample judgments are in our database. This does not mean that the law has no answer.",
  [STATUS.CLAIMS_FAILED]:
    "The AI wrote an answer, but its quotes did not pass our check in code. You can ask in other words.",
  [STATUS.DIVIDED]: "The AI gave no answer that passed our checks.",
};
const OTHER_INPUT = "not_a_question_for_us";

export default function ResultBody({ state, onRetry }) {
  const { status, answer, failure } = state;
  const heading = useRef(null);
  const otherInput = answer?.status === OTHER_INPUT;

  // A screen reader reads the heading when it gets the focus. The page itself stays where it is
  useEffect(() => {
    heading.current.focus({ preventScroll: true });
  }, []);

  return (
    <div className="results__body">
      <h2 className="results__title" ref={heading} tabIndex={-1}>
        {otherInput ? "This cannot be answered here" : HEADINGS[status]}
      </h2>
      {failure && <Failure failure={failure} onRetry={onRetry} />}
      {otherInput && <p className="card">{answer.message}</p>}
      {answer && !otherInput && <Findings status={status} answer={answer} />}
    </div>
  );
}

/** @param {{status: string, answer: import("../../api/answerShape").Answer}} props */
function Findings({ status, answer }) {
  const { points, sources } = numberSources(answer.claims);
  const removed = answer.removed.length > 0 && <RemovedPoints removed={answer.removed} />;
  return (
    <>
      {/* Our fixed note comes first: with divided judges, one answer alone would mislead */}
      {answer.notes.map((note) => (
        <OpinionNote key={note.citation} note={note} />
      ))}
      {points.length > 0 ? (
        <AnswerWithSources
          title={status === STATUS.DIVIDED ? "What the AI found" : null}
          points={points}
          sources={sources}
        >
          {removed}
        </AnswerWithSources>
      ) : (
        <div className="card">
          <p>{TEXTS[status]}</p>
          {removed}
        </div>
      )}
      {answer.warnings.map((warning) => (
        <p key={warning} className="doubt">
          {pointWording(warning)}
        </p>
      ))}
      {sources.length > 0 && <VerifierDemo quote={sources[0]} />}
      <TracePanel answer={answer} sources={sources} />
    </>
  );
}

import { useEffect, useRef } from "react";

import { numberSources, pointWording } from "../../utils/answerText";
import { STATUS } from "../ask/status";
import AnswerWithSources from "./AnswerWithSources";
import Failure from "./Failure";
import OpinionNote from "./OpinionNote";
import TracePanel from "./TracePanel";
import { useSourceChoice } from "./useSourceChoice";
import VerifierDemo from "./VerifierDemo";

const NO_DIRECT_ANSWER = "We found no direct answer. These related points may help.";
const NONE_PASSED = "We found related passages, but no answer passed our checks.";
const HEADINGS = {
  [STATUS.ANSWERED]: "Answer",
  [STATUS.RELATED]: NO_DIRECT_ANSWER,
  [STATUS.DIVIDED]: "The judges did not agree",
  [STATUS.NOT_OUR_CASE]: "We do not have this case",
  [STATUS.NO_ANSWER]: "We found no answer to this in our 50 judgments. So we will not guess.",
  [STATUS.CLAIMS_FAILED]: NONE_PASSED,
  [STATUS.RATE_LIMITED]: "The free limit is reached",
  [STATUS.ERROR]: "That did not work",
};
const TEXTS = {
  [STATUS.NO_ANSWER]:
    "Only 50 sample judgments are in our database. This does not mean that the law has no answer.",
  [STATUS.CLAIMS_FAILED]:
    "So we show none of it. You can ask in other words, or see below what we found.",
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

function textWithoutPoints(status, answer) {
  if (status === STATUS.NOT_OUR_CASE) return answer.message;
  if (status !== STATUS.DIVIDED) return TEXTS[status];
  return answer.removed.length > 0 ? NONE_PASSED : "The AI gave no answer to this.";
}

/** @param {{status: string, answer: import("../../api/answerShape").Answer}} props */
function Findings({ status, answer }) {
  const { points, sources } = numberSources(answer.claims);
  const choice = useSourceChoice(points);
  const divided = status === STATUS.DIVIDED;
  return (
    <>
      {/* Our fixed note comes first: with divided judges, one answer alone would mislead */}
      {answer.notes.map((note) => (
        <OpinionNote key={note.citation} note={note} />
      ))}
      {points.length > 0 ? (
        <AnswerWithSources
          title={divided ? (answer.has_direct_answer ? "What the AI found" : NO_DIRECT_ANSWER) : null}
          points={points}
          sources={sources}
          choice={choice}
        />
      ) : (
        <div className="card">
          <p>{textWithoutPoints(status, answer)}</p>
        </div>
      )}
      {answer.warnings.map((warning) => (
        <p key={warning} className="doubt">
          {pointWording(warning)}
        </p>
      ))}
      {sources.length > 0 && (
        // The key closes the demo of another source
        <VerifierDemo
          key={choice.source}
          quote={sources[choice.source - 1]}
          number={choice.source}
        />
      )}
      <TracePanel answer={answer} sources={sources} />
    </>
  );
}

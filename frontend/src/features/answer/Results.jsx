import { useEffect, useRef } from "react";

import { STATUS } from "../ask/status";
import "./answer.css";
import EvidenceCard from "./EvidenceCard";
import Failure from "./Failure";
import NoResult from "./NoResult";
import OpinionNote from "./OpinionNote";
import RemovedClaims from "./RemovedClaims";
import TracePanel from "./TracePanel";

const HEADINGS = {
  [STATUS.ANSWERED]: "What the judgments say",
  [STATUS.DIVIDED]: "The judges did not agree",
  [STATUS.NO_ANSWER]: "We found no answer to this in our 50 judgments. So we will not guess.",
  [STATUS.CLAIMS_FAILED]: "No claim passed our checks. So we show none.",
  [STATUS.RATE_LIMITED]: "The free limit is reached",
  [STATUS.ERROR]: "That did not work",
};

function headingFor({ status, answer }) {
  if (answer?.status === "not_a_question_for_us") return "This cannot be answered here";
  return HEADINGS[status];
}

export default function Results({ state, onRetry }) {
  const { status, question, answer, failure } = state;
  const heading = useRef(null);

  // A screen reader reads the heading when it gets the focus
  useEffect(() => {
    heading.current.focus({ preventScroll: true });
    heading.current.scrollIntoView();
  }, []);

  return (
    <section className="results" aria-labelledby="results-title">
      <div className="wrap results__stack">
        <div>
          <h2 id="results-title" className="results__title" ref={heading} tabIndex={-1}>
            {headingFor(state)}
          </h2>
          <p className="soft results__question">Your question: {question}</p>
        </div>
        {failure && <Failure failure={failure} onRetry={onRetry} />}
        {answer && <Answer status={status} answer={answer} />}
      </div>
    </section>
  );
}

/** @param {{status: string, answer: import("../../api/answerShape").Answer}} props */
function Answer({ status, answer }) {
  return (
    <>
      {(answer.claims.length > 0 || answer.removed.length > 0) && <RemovedClaims answer={answer} />}
      {answer.claims.length === 0 && <NoResult status={status} answer={answer} />}
      {answer.notes.map((note) => (
        <OpinionNote key={note.citation} note={note} />
      ))}
      {answer.claims.map((claim, index) => (
        <EvidenceCard key={index} claim={claim} index={index} />
      ))}
      {answer.warnings.map((warning) => (
        <p key={warning} className="doubt">
          {warning}
        </p>
      ))}
      {answer.status !== "not_a_question_for_us" && <TracePanel answer={answer} />}
    </>
  );
}

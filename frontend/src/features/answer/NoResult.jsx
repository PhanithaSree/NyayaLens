import { STATUS } from "../ask/status";

const TEXTS = {
  [STATUS.NO_ANSWER]:
    "Only 50 sample judgments are in our database. This does not mean that the law has no answer.",
  [STATUS.CLAIMS_FAILED]:
    "The AI wrote an answer, but its quotes did not pass our check in code. You can ask in other words.",
  [STATUS.DIVIDED]:
    "The AI gave no answer that passed our checks. Below is our fixed note about this judgment.",
};

/** An answer without claims. For input that is no question for us, the backend explains it. */
export default function NoResult({ status, answer }) {
  const otherInput = answer.status === "not_a_question_for_us";
  return <p className="card">{otherInput ? answer.message : TEXTS[status]}</p>;
}

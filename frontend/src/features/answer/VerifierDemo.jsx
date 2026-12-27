import Button from "../../components/Button";
import { demoReason } from "../../utils/answerText";
import "./demo.css";
import { useVerifierDemo } from "./useVerifierDemo";

/** The quote with our change marked: an added word, or a removed word with a line through it. */
function DemoQuote({ quote, change }) {
  if (!change) return <>“{quote}”</>;
  const Mark = change.kind === "added" ? "ins" : "del";
  return (
    <>
      “{change.before} <Mark className="demo__change">{change.word}</Mark> {change.after}”
    </>
  );
}

function DemoCase({ item, index }) {
  const caught = !item.accepted;
  return (
    <li className={caught ? "demo__case demo__case--caught" : "demo__case"} style={{ "--i": index }}>
      <div>
        <h4>{item.title}</h4>
        <blockquote className="demo__quote">
          <DemoQuote quote={item.quote} change={item.change} />
        </blockquote>
        {item.reasons.map((reason) => (
          <p key={reason}>{demoReason(reason)}</p>
        ))}
      </div>
      <p className={caught ? "stamp stamp--caught" : "stamp stamp--found"}>
        {caught ? "Caught" : "Quote found"}
      </p>
    </li>
  );
}

/** Shows that the check catches false citations. It changes copies, never the answer itself. */
export default function VerifierDemo({ quote, number }) {
  const { demo, run, close } = useVerifierDemo(quote);
  const open = demo.phase === "done" || demo.phase === "failed";
  return (
    <div className="card demo small">
      <Button
        onClick={open ? close : run}
        disabled={demo.phase === "running"}
        aria-expanded={open}
      >
        {open ? "Close the demo" : "Test the verifier (demo)"}
      </Button>
      <div role="status">
        {demo.phase === "failed" && <p>{demo.message}</p>}
        {demo.phase === "done" && (
          <div className="demo__box">
            <h3>Demo: can the check be fooled?</h3>
            <p className="soft">
              We changed copies of source {number} on purpose and ran the same check as for real answers.
              This does not use the AI service, and nothing is saved.
            </p>
            <ol className="demo__cases">
              {demo.cases.map((item, index) => (
                <DemoCase key={item.title} item={item} index={index} />
              ))}
            </ol>
          </div>
        )}
      </div>
    </div>
  );
}

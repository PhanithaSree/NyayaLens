import TextareaAutosize from "@mui/material/TextareaAutosize";

import Button from "../../components/Button";
import { MAX_LENGTH } from "./questions";

export default function QuestionForm({ question, onChange, onAsk, busy, ready }) {
  const tooLong = question.length > MAX_LENGTH;
  const canAsk = ready && !busy && !tooLong && question.trim() !== "";

  const submit = (event) => {
    event.preventDefault();
    if (canAsk) onAsk(question);
  };
  const submitWithEnter = (event) => {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) submit(event);
  };

  return (
    <form className="question" onSubmit={submit}>
      <label htmlFor="question">Your legal question</label>
      <div className="question__row">
        <TextareaAutosize
          id="question"
          className="question__box"
          minRows={2}
          maxRows={8}
          value={question}
          onChange={(event) => onChange(event.target.value)}
          onKeyDown={submitWithEnter}
          aria-describedby="question-help"
          aria-invalid={tooLong}
        />
        <Button look="main" type="submit" disabled={!canAsk}>
          {busy ? "Searching…" : "Ask"}
        </Button>
      </div>
      <p id="question-help" className="question__help">
        {tooLong
          ? `Please use at most ${MAX_LENGTH} characters (now ${question.length}).`
          : "Your question goes to Groq, an outside AI service. Leave out names and private details."}
      </p>
    </form>
  );
}

import Button from "../../components/Button";
import saved from "./savedAnswers.json";

export default function SavedAnswers({ closed, onPick }) {
  const list = (
    <ul className="examples__list">
      {saved.answers.map((item) => (
        <li key={item.id}>
          <Button look="example" onClick={() => onPick({ ...item, date: saved.date })}>
            <span>
              {item.question}
              {item.answer.claims.length === 0 && (
                <span className="examples__note"> Example of a question without an answer</span>
              )}
            </span>
          </Button>
        </li>
      ))}
    </ul>
  );
  if (closed) {
    return (
      <details className="examples">
        <summary>More saved answers</summary>
        {list}
      </details>
    );
  }
  return (
    <div className="examples">
      <p>Saved answers from our test run of {saved.date}. They open at once.</p>
      {list}
    </div>
  );
}

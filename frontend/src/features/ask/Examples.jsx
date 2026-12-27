import Button from "../../components/Button";
import { EXAMPLES } from "./questions";

export default function Examples({ closed, busy, onPick }) {
  const list = (
    <ul className="examples__list">
      {EXAMPLES.map((example) => (
        <li key={example}>
          <Button look="example" disabled={busy} onClick={() => onPick(example)}>
            {example}
          </Button>
        </li>
      ))}
    </ul>
  );
  if (closed) {
    return (
      <details className="examples">
        <summary>Try another example</summary>
        {list}
      </details>
    );
  }
  return (
    <div className="examples">
      <p>Or try an example</p>
      {list}
    </div>
  );
}

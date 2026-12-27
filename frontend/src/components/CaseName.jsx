import { shortenCaseName } from "../utils/caseName";

/** The short name for reading. Opening it shows the name exactly as it is stored. */
export default function CaseName({ title, citation }) {
  return (
    <details className="case-name">
      <summary>{shortenCaseName(title)}</summary>
      <p className="small soft">
        Full name: {title}
        {citation && `, ${citation}`}
      </p>
    </details>
  );
}

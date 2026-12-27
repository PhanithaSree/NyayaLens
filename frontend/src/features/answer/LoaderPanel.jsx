import ScalesLoader from "../../components/ScalesLoader";
import "./loader.css";
import { useSlow } from "./useSlow";

/** It says only what is true at any moment: the backend does not report steps while it works. */
export default function LoaderPanel({ leaving }) {
  const slow = useSlow();
  return (
    <div className={leaving ? "loader loader--leaving" : "loader"} aria-hidden={leaving}>
      <ScalesLoader moving={!leaving} />
      <p className="loader__title">
        Weighing the evidence
        <span className="loader__dots" aria-hidden="true">
          <span>.</span>
          <span>.</span>
          <span>.</span>
        </span>
      </p>
      <p>
        {slow ? "This is taking longer than usual" : "Reading judgments and checking every quote"}
      </p>
    </div>
  );
}

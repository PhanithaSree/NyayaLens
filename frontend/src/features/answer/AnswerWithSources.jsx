import { shortenCaseName } from "../../utils/caseName";
import { placeText } from "../../utils/answerText";
import AnswerCard from "./AnswerCard";
import SourcePanel from "./SourcePanel";
import { useNarrow } from "./useNarrow";

/** The answer and one source: beside it, or on a phone below the marked point. */
export default function AnswerWithSources({ title, points, sources, choice }) {
  const narrow = useNarrow();
  const panel = <SourcePanel sources={sources} choice={choice} />;
  const shown = sources[choice.source - 1];
  return (
    <div className="answer">
      <AnswerCard title={title} points={points} choice={choice} panel={narrow ? panel : null} />
      {!narrow && panel}
      <p role="status" className="visually-hidden">
        {choice.changed &&
          `Source ${choice.source} of ${sources.length} is shown: ${shortenCaseName(shown.judgment_title)}, ${placeText(shown)}`}
      </p>
    </div>
  );
}

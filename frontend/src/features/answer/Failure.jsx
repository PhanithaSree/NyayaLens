import Button from "../../components/Button";
import { useCountdown } from "./useCountdown";

/** Nothing is sent again by itself: only the user's click does that. */
export default function Failure({ failure, onRetry }) {
  const seconds = useCountdown(failure.waitSeconds ?? 0);
  const waiting = seconds > 0;
  const wait = seconds < 90 ? `${seconds} s` : `${Math.ceil(seconds / 60)} min`;
  const limitText = waiting ? `You can try again in ${wait}.` : "You can try again now.";

  // Our own limit lasts until tomorrow, so a button would only disappoint
  if (failure.ownLimit) {
    return (
      <div className="card failure">
        <p>{failure.message}</p>
      </div>
    );
  }
  return (
    <div className="card failure">
      <p>
        {failure.waitSeconds === null
          ? failure.message
          : `The free AI service allows only a few questions per minute and per day. ${limitText}`}
      </p>
      <Button onClick={onRetry} disabled={waiting}>
        Try again
      </Button>
    </div>
  );
}

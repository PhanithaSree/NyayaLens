import Alert from "@mui/material/Alert";
import AlertTitle from "@mui/material/AlertTitle";
import Button from "@mui/material/Button";
import { useEffect, useState } from "react";

// Nothing is sent again automatically: only the user's click does that.
export default function Failure({ failure, onRetry }) {
  // Uses the clock, because browsers slow down timers in a tab that is not visible
  const [end] = useState(() => Date.now() + (failure.seconds ?? 0) * 1000);
  const [now, setNow] = useState(() => Date.now());
  const seconds = Math.max(0, Math.ceil((end - now) / 1000));
  const waiting = seconds > 0;

  useEffect(() => {
    if (!waiting) return undefined;
    const timer = setInterval(() => setNow(Date.now()), 500);
    return () => clearInterval(timer);
  }, [waiting]);

  const limit = failure.kind === "limit";
  const wait = seconds < 90 ? `${seconds} s` : `${Math.ceil(seconds / 60)} min`;
  return (
    <Alert
      severity={limit ? "warning" : "error"}
      action={
        <Button color="inherit" size="small" onClick={onRetry} disabled={waiting}>
          Try again
        </Button>
      }
    >
      <AlertTitle>{limit ? "Free limit reached" : "That did not work"}</AlertTitle>
      {limit
        ? `The free AI service allows only a few questions per minute and per day. ${
            waiting ? `You can try again in ${wait}.` : "You can try again now."
          }`
        : failure.message}
    </Alert>
  );
}

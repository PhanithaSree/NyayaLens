import { IS_DEMO, LIVE_LIMITS } from "../../config";
import { SERVER } from "./useServer";

const TEXTS = {
  [SERVER.WAKING]:
    "The live server is waking up. This can take a few minutes. Try a saved answer meanwhile.",
  [SERVER.DOWN]: "The live server does not answer. The saved answers still work.",
  [SERVER.READY]: `The live server is ready. You can ask ${LIVE_LIMITS.visitor} live questions a day. All visitors together have ${LIVE_LIMITS.everyone}.`,
};

/** Always there in the demo, because screen readers only notice changes inside it. */
export default function ServerNote({ server }) {
  if (!IS_DEMO) return null;
  return (
    <p role="status" className="server-note">
      {TEXTS[server]}
    </p>
  );
}

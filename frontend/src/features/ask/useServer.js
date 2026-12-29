import { useCallback, useEffect, useState } from "react";

import { serverIsReady } from "../../api/client";
import { IS_DEMO } from "../../config";

export const SERVER = Object.freeze({ READY: "ready", WAKING: "waking", DOWN: "down" });
export const ASK_AGAIN_MS = 5000;
export const GIVE_UP_MS = 5 * 60 * 1000;

/** The free server of the demo sleeps. Opening the page wakes it, and we ask until it is ready. */
export function useServer() {
  const [server, setServer] = useState(IS_DEMO ? SERVER.WAKING : SERVER.READY);
  const [round, setRound] = useState(0);

  useEffect(() => {
    if (!IS_DEMO) return undefined;
    const controller = new AbortController();
    const started = Date.now();
    let timer;
    const look = async () => {
      const ready = await serverIsReady(controller.signal);
      if (controller.signal.aborted) return;
      if (ready) setServer(SERVER.READY);
      else if (Date.now() - started > GIVE_UP_MS) setServer(SERVER.DOWN);
      else timer = setTimeout(look, ASK_AGAIN_MS);
    };
    look();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [round]);

  const wakeAgain = useCallback(() => {
    if (!IS_DEMO) return;
    setServer(SERVER.WAKING);
    setRound((number) => number + 1);
  }, []);

  return { server, wakeAgain };
}

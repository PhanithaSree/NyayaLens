import { useSyncExternalStore } from "react";

const query = () => globalThis.matchMedia("(max-width: 48rem)"); // The same width as in answer.css

function subscribe(onChange) {
  const media = query();
  media.addEventListener("change", onChange);
  return () => media.removeEventListener("change", onChange);
}

/** Is there room for one column only? */
export const useNarrow = () => useSyncExternalStore(subscribe, () => query().matches);

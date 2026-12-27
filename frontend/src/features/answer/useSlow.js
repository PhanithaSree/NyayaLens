import { useEffect, useState } from "react";

import { SLOW_AFTER_MS } from "../ask/timing";

/** True when the user has waited for longer than usual. */
export function useSlow() {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), SLOW_AFTER_MS);
    return () => clearTimeout(timer);
  }, []);
  return slow;
}

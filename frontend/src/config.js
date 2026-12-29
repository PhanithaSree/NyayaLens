/** Set only when the page is built for the public demo. On your own computer it is empty. */
export const SERVER_URL = import.meta.env.VITE_API_URL ?? "";
export const IS_DEMO = SERVER_URL !== "";
/** The server decides (backend/app/core/config.py). This is only the text on the page. */
export const LIVE_LIMITS = { visitor: 3, everyone: 15 };

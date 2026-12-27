/** Saved answers come back almost at once. Without this, the loader would only flash. */
export const MIN_LOADING_MS = 800;
export const SLOW_AFTER_MS = 8000;

/** The result or the error of the request, but not before the time is over. */
export async function atLeast(milliseconds, request) {
  const wait = new Promise((resolve) => setTimeout(resolve, milliseconds));
  await Promise.allSettled([request, wait]);
  return request;
}

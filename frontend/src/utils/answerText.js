/** Small changes of wording for the page. None of them touches a quote. */

const lowerStart = (text) =>
  text.replace(/^It did not/, "The AI did not").replace(/^[A-Z](?=[a-z])/, (letter) => letter.toLowerCase());
const plural = (count, word) => `${count} ${word}${count === 1 ? "" : "s"}`;

/** "3 quotes shown, 2 claims removed" */
export function countsText(answer) {
  const quotes = answer.claims.reduce((sum, claim) => sum + claim.quotes.length, 0);
  const removed = answer.removed.length;
  const shown = quotes ? `${plural(quotes, "quote")} shown` : "No AI answer shown";
  return `${shown}, ${removed ? plural(removed, "claim") : "no claims"} removed`;
}

/** Equal reasons together, the most frequent first: "4 claims: the AI changed ..." */
export function groupReasons(removed) {
  const counts = new Map();
  for (const { reasons } of removed) {
    for (const reason of new Set(reasons)) counts.set(reason, (counts.get(reason) ?? 0) + 1);
  }
  return [...counts]
    .sort((a, b) => b[1] - a[1])
    .map(([reason, count]) => `${plural(count, "claim")}: ${lowerStart(reason)}`);
}

const DOUBT = /^(May come from an earlier decision \(found by code\))\.\s*/;

/** Takes the doubt that our code found out of the speaker's text. */
export function splitSpeaker(note) {
  const doubt = note.match(DOUBT);
  return { doubt: doubt?.[1] ?? null, speaker: note.replace(DOUBT, "") };
}

/** In the demo, we made the change and not the AI. */
export function demoReason(reason) {
  return reason
    .replace(/^The AI changed or shortened the quote/, "We changed the quote")
    .replace(/^The AI named a source that we did not give it/, "We named a source that was not sent");
}

/** One view for each judge, and the rest: what both accepted, and the joint order. */
export function splitViews(views) {
  const isJudge = (view) => view.heading.startsWith("Justice ");
  return {
    judges: views.filter(isJudge).map((view) => {
      const [judge, ...position] = view.heading.split(": ");
      return { judge, position: position.join(": "), quotes: view.quotes };
    }),
    others: views.filter((view) => !isJudge(view)),
  };
}

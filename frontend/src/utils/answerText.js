/** Small changes of wording for the page. None of them touches a quote or a point of the answer. */

const plural = (count, word) => `${count} ${word}${count === 1 ? "" : "s"}`;
const lowerStart = (text) =>
  text.replace(/^It did not/, "The AI did not").replace(/^[A-Z](?=[a-z])/, (letter) => letter.toLowerCase());

/** The backend says "claim". On the page, the parts of an answer are called points. */
export const pointWording = (text) => text.replace(/\bclaim(?=s?\b)/g, "point");

/**
 * Gives each quote a number, in the order of the answer. The same quote keeps its number.
 * @param {import("../api/answerShape").Claim[]} claims
 */
export function numberSources(claims) {
  const sources = [];
  const numberOf = (quote) => {
    const same = (other) =>
      other.cnr === quote.cnr && other.position === quote.position && other.quote === quote.quote;
    const index = sources.findIndex(same);
    return index >= 0 ? index + 1 : sources.push(quote);
  };
  const points = claims.map(({ claim, support, quotes }) => ({
    text: claim,
    support,
    numbers: [...new Set(quotes.map(numberOf))],
  }));
  return { points, sources };
}

const FAILED_QUOTE = /^The AI changed or shortened the quote/;

/** "1 point was removed because its quote failed our check" */
export function removedText(removed) {
  const one = removed.length === 1;
  const byQuote = removed.every(({ reasons }) => reasons.every((text) => FAILED_QUOTE.test(text)));
  const [whose, they] = one ? ["its quote", "it"] : ["their quotes", "they"];
  const why = byQuote ? `${whose} failed our check` : `${they} failed our checks`;
  return `${plural(removed.length, "point")} ${one ? "was" : "were"} removed because ${why}`;
}

/** Equal reasons together, the most frequent first: "4 points: the AI changed ..." */
export function groupReasons(removed) {
  const counts = new Map();
  for (const { reasons } of removed) {
    for (const reason of new Set(reasons)) counts.set(reason, (counts.get(reason) ?? 0) + 1);
  }
  return [...counts]
    .sort((a, b) => b[1] - a[1])
    .map(([reason, count]) => `${plural(count, "point")}: ${lowerStart(pointWording(reason))}`);
}

const paragraphPages = ({ pdf_page: first, pdf_page_end: last }) =>
  first === last ? `page ${first}` : `pages ${first}–${last}`;

/** The page where the quote starts, or the pages of its paragraph when we do not know it. */
export function placeText(quote) {
  const { paragraph_number: number, quote_page: page } = quote;
  const paragraph = number === null ? "Paragraph number not verified" : `Paragraph ${number}`;
  return `${paragraph}, PDF ${page === null ? paragraphPages(quote) : `page ${page}`}`;
}

export function pdfLink(quote) {
  const page = quote.quote_page;
  return {
    href: `${quote.source_url}#page=${page ?? quote.pdf_page}`,
    label: page === null ? `Open PDF, ${paragraphPages(quote)}` : `Open PDF at page ${page}`,
  };
}

const FOUND_BY_CODE = /^(May come from an earlier decision \(found by code\))\.\s*/;
const SAID_BY_AI = /^Relying on an earlier decision/;

/** Takes a warning about an earlier decision out of the speaker's text, so it is always visible. */
export function splitSpeaker(note) {
  const found = note.match(FOUND_BY_CODE);
  const doubt = found?.[1] ?? (SAID_BY_AI.test(note) ? note : null);
  return { doubt, speaker: note.replace(FOUND_BY_CODE, "") };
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

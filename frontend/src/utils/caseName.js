const SMALL = new Set(["of", "and", "the", "for", "by", "to", "in"]);
const ABBREVIATIONS = new Set(["LLP", "JV", "ONGC", "UMC", "GPSK"]);
const SPELLINGS = { LTD: "Ltd.", PVT: "Pvt." };
// Where the name of the first party ends and a description or more parties begin
const REST =
  /\s*(?:\(.*|(?:&|\band)\s+(?:ors|anr|others?|another)\b.*|&\s*$|\betc\b.*|\bp1:.*|\bthrough\b.*|,.*|\s@\s.*)$/i;
const DETAILS_OF_STATE = /^(?:the\s+)?state\s+(?:by|rep|represented|through)\b.*$/i;

function normalWord(word, index) {
  const plain = word.replace(/[.,]/g, "");
  if (SPELLINGS[plain]) return SPELLINGS[plain];
  if (ABBREVIATIONS.has(plain) || word === "M/S" || word === "M/S.") {
    return word.startsWith("M/S") ? "M/s" : word;
  }
  // Initials, such as "K." and "S.S."
  if (/^(?:[A-Z]\.)+[A-Z]?$/.test(word) || /^[A-Z]$/.test(word)) return word;
  const lower = word.toLowerCase();
  if (index > 0 && SMALL.has(lower)) return lower;
  return lower.replace(/(^|[-(])\p{L}/gu, (start) => start.toUpperCase());
}

function shortParty(party) {
  if (DETAILS_OF_STATE.test(party.trim())) return "State";
  const first = party.trim().replace(REST, "").replace(/^the\s+/i, "");
  const name = first
    .split(/\s+/)
    .map(normalWord)
    .join(" ");
  return name || party.trim();
}

/**
 * "P. NALLAMMAL versus STATE BY THE INSPECTOR OF POLICE, ..." becomes "P. Nallammal v. State".
 * Only for display: the full name stays available, and quotes never go through here.
 */
export function shortenCaseName(title) {
  const parties = title.split(/\s+versus\s+/i);
  if (parties.length !== 2) return title;
  return parties.map(shortParty).join(" v. ");
}

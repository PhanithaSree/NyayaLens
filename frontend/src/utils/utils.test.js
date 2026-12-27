import { expect, test } from "vitest";

import { demoReason, groupReasons, removedText, splitSpeaker, splitViews } from "./answerText";
import { shortenCaseName } from "./caseName";

// Real names from our judgments
test.each([
  [
    "P. NALLAMMAL versus STATE BY THE INSPECTOR OF POLICE, VIGILANCE AND ANTI-CORRUPTION POLICE",
    "P. Nallammal v. State",
  ],
  ["SOUMEN PAUL & ORS. versus SHRABANI NAYEK & ORS.", "Soumen Paul v. Shrabani Nayek"],
  ["WAZIR KHAN versus STATE OF UTTARAKHAND", "Wazir Khan v. State of Uttarakhand"],
  ["ONGC LABOUR UNION versus ONGC DEHRADUN & ORS.", "ONGC Labour Union v. ONGC Dehradun"],
  ["CHEBROLU LEELA PRASAD RAO & ORS. versus STATE OF A.P. & ORS.", "Chebrolu Leela Prasad Rao v. State of A.P."],
  ["K. GOPI versus THE SUB-REGISTRAR & ORS.", "K. Gopi v. Sub-Registrar"],
  ["In Re: Some Matter", "In Re: Some Matter"], // Not two parties: unchanged
])("shortens %s", (full, short) => {
  expect(shortenCaseName(full)).toBe(short);
});

const CHANGED = "The AI changed or shortened the quote, so it does not match.";

test("says how many points were removed, and groups the reasons", () => {
  const other = "It mixed different speakers or opinions in one claim.";
  const removed = [{ reasons: [other] }, { reasons: [CHANGED, CHANGED] }, { reasons: [CHANGED] }];
  expect(removedText([{ reasons: [CHANGED] }])).toBe(
    "1 point was removed because its quote failed our check",
  );
  expect(removedText(removed)).toBe("3 points were removed because they failed our checks");
  expect(groupReasons(removed)).toEqual([
    "2 points: the AI changed or shortened the quote, so it does not match.",
    "1 point: it mixed different speakers or opinions in one point.",
  ]);
});

test("separates our doubt from the speaker that the AI named", () => {
  const doubt = "May come from an earlier decision (found by code)";
  expect(splitSpeaker(`${doubt}. The AI said: X`)).toEqual({ doubt, speaker: "The AI said: X" });
  expect(splitSpeaker("X")).toEqual({ doubt: null, speaker: "X" });
  const relying = "Relying on an earlier decision (identified by AI, not verified)";
  expect(splitSpeaker(relying).doubt).toBe(relying);
});

test("says in the demo that we made the changes", () => {
  expect(
    demoReason("The AI changed or shortened the quote, so it does not match."),
  ).toBe("We changed the quote, so it does not match.");
  expect(demoReason("The AI named a source that we did not give it.")).not.toMatch(/AI/);
});

test("separates the judges from what both accepted", () => {
  const views = ["Both judges accepted X", "Justice A: guilty", "Justice B: not guilty"].map(
    (heading) => ({ heading, quotes: [] }),
  );
  const { judges, others } = splitViews(views);
  expect(judges.map((view) => [view.judge, view.position])).toEqual([
    ["Justice A", "guilty"],
    ["Justice B", "not guilty"],
  ]);
  expect(others).toEqual([views[0]]);
});

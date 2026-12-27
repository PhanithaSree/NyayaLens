import { expect, test } from "vitest";

import { countsText, demoReason, groupReasons, splitSpeaker, splitViews } from "./answerText";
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

test("groups equal reasons and counts claims", () => {
  const changed = "The AI changed the quote.";
  const removed = [{ reasons: ["Another."] }, { reasons: [changed, changed] }, { reasons: [changed] }];
  expect(groupReasons(removed)).toEqual(["2 claims: the AI changed the quote.", "1 claim: another."]);
  expect(countsText({ claims: [{ quotes: [1] }], removed })).toBe("1 quote shown, 3 claims removed");
  expect(countsText({ claims: [{ quotes: [1, 2] }], removed: [] })).toBe(
    "2 quotes shown, no claims removed",
  );
});

test("separates our doubt from the speaker that the AI named", () => {
  const doubt = "May come from an earlier decision (found by code)";
  expect(splitSpeaker(`${doubt}. The AI said: X`)).toEqual({ doubt, speaker: "The AI said: X" });
  expect(splitSpeaker("X")).toEqual({ doubt: null, speaker: "X" });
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

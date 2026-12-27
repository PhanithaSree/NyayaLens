import CaseName from "../../components/CaseName";

const COLUMNS = ["Final place", "By meaning", "By words", "Passage", "Sent to AI as"];
const rank = (value) => value ?? "not in top 50";

// On a phone, CSS shows each row as a card. That removes the table roles, so we name them here.
function Cell({ column, children }) {
  return (
    <td role="cell" data-label={COLUMNS[column]}>
      <div>{children}</div>
    </td>
  );
}

/** @param {{candidates: import("../../api/answerShape").Candidate[]}} props */
export default function SearchResults({ candidates }) {
  return (
    <>
      <h3>Search results</h3>
      <p className="small soft">
        Two searches run: by meaning and by words. Their rankings are joined, and the best passages
        are sent to the AI. If the question names one of our cases, the court’s final conclusions
        are sent too, also when the search did not find them. A high place does not prove that a passage answers the question.
      </p>
      <table role="table" className="ranks small" aria-label="Search results">
        <thead role="rowgroup">
          <tr role="row">
            {COLUMNS.map((column) => (
              <th key={column} role="columnheader" scope="col">
                {column}
              </th>
            ))}
          </tr>
        </thead>
        <tbody role="rowgroup">
          {candidates.map((item) => (
            <tr role="row" key={item.final_rank}>
              <Cell column={0}>{item.final_rank}</Cell>
              <Cell column={1}>{rank(item.semantic_rank)}</Cell>
              <Cell column={2}>{rank(item.bm25_rank)}</Cell>
              <Cell column={3}>
                <CaseName title={item.judgment_title} />
                <p className="soft">
                  {item.place}
                  {item.more_paragraphs > 0 && ` (+${item.more_paragraphs} more)`}
                </p>
                <p>{item.beginning}…</p>
              </Cell>
              <Cell column={4}>{item.evidence_id ?? "not sent"}</Cell>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}

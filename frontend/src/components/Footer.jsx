import "./layout.css";

const DATASET = "https://registry.opendata.aws/indian-supreme-court-judgments/";
const LICENCE = "https://creativecommons.org/licenses/by/4.0/";

export default function Footer() {
  return (
    <footer className="footer">
      <div className="wrap footer__columns small">
        <section>
          <h2 className="footer__title">What we checked</h2>
          <ul>
            <li>Code found each quote in our stored text of the judgment.</li>
            <li>The judgment and the paragraph exist in our database.</li>
            <li>A paragraph number is shown only if it passed our checks.</li>
          </ul>
        </section>
        <section>
          <h2 className="footer__title">What we did not check</h2>
          <ul>
            <li>If the quote really answers your question. The AI only gives an opinion.</li>
            <li>If the AI named the right speaker.</li>
            <li>If the law has changed since, or what Acts and other judgments say.</li>
          </ul>
        </section>
        <section>
          <h2 className="footer__title">Data</h2>
          <p>
            Judgments: <a href={DATASET}>Indian Supreme Court Judgments</a> dataset,{" "}
            <a href={LICENCE}>CC-BY-4.0</a>. We extracted and cleaned the text, so it can differ from
            the PDF. Check the PDF before you rely on it.
          </p>
        </section>
      </div>
    </footer>
  );
}

"""The citation check: what it accepts, and what it must remove."""

import re
from dataclasses import replace
from datetime import date

import pytest
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.answer.evidence import Evidence, EvidenceParagraph, choose_evidence
from app.answer.notes import NoteError, load_notes
from app.answer.opinions import Opinion, load_opinions
from app.answer.schemas import ModelAnswer, ModelClaim, ModelQuote
from app.answer.verify import may_be_earlier, verify
from app.db.models import Base, Paragraph
from app.db.session import create_db_engine
from app.retrieval.search import ChunkHit
from app.retrieval.sources import ChunkSource, JudgmentSource, ParagraphSource

QUESTION = "Must a tenant pay rent?"
TEXT = "12. The tenant is bound to pay the “agreed rent” to the landlord\nevery month."
GOOD = "The tenant is bound to pay the"
DISSENT = Opinion(from_position=1, judges="A. Judge", kind="dissenting")
DIVIDED = Opinion(from_position=1, judges="B. Judge", kind="divided")


def make_judgment(title: str = "RAM LAL versus STATE OF HARYANA", cnr: str = "TEST000000000001"):
    return JudgmentSource(
        cnr, "2023_1", title, None, "[2023] 1 S.C.R. 1", date(2023, 7, 14), "https://x", "a", "CC"
    )


def make_paragraph(
    text: str = TEXT, position: int = 7, number: str | None = "12", start: int = 0
) -> ParagraphSource:
    return ParagraphSource(1, position, number, 4, 5, text, start, len(text))


def make_evidence(
    text: str = TEXT, opinion: Opinion | None = None, id: str = "E1", title: str | None = None
) -> Evidence:
    judgment = make_judgment(title) if title else make_judgment()
    return Evidence(id, judgment, (EvidenceParagraph(make_paragraph(text), opinion),))


class Numbers:
    def __init__(self, number: str | None = None) -> None:
        self._number = number

    def number(self, *_: object) -> str | None:
        return self._number


def check(
    claim: str = "A tenant must pay the agreed rent.",
    quotes: list[tuple[str, str, str]] | None = None,
    evidence: list[Evidence] | None = None,
    question: str = QUESTION,
    number: str | None = None,
    stored: dict | None = None,
):
    evidence = evidence or [make_evidence()]
    if stored is None:
        stored = {
            (e.judgment.cnr, p.source.position): p.source.text
            for e in evidence
            for p in e.paragraphs
        }
    quotes = [("E1", GOOD, "court")] if quotes is None else quotes
    model_quotes = [ModelQuote(evidence_id=i, quote=q, speaker=s) for i, q, s in quotes]
    answer = ModelAnswer(claims=[ModelClaim(claim=claim, quotes=model_quotes)])
    result = verify(answer, question, evidence, lambda c, p: stored.get((c, p)), Numbers(number))
    assert len(result.kept) + len(result.removed) == 1
    return result


def reasons(**changes: object) -> str:
    [removed] = check(**changes).removed
    return " | ".join(removed.reasons)


# --- Quotes ---


def test_a_good_claim_is_shown_with_details_from_the_database():
    [claim] = check(number="12").kept
    [quote] = claim.quotes
    assert quote.judgment_title == "RAM LAL versus STATE OF HARYANA"
    assert quote.place == "paragraph 12, PDF pages 4–5"
    assert quote.speaker_note == "The judges' own reasoning (identified by AI, not verified)"


def test_an_unverified_number_is_not_shown():
    [claim] = check(number=None).kept
    assert claim.quotes[0].place == "PDF pages 4–5, paragraph number not verified"
    assert "12" not in claim.model_dump_json()


def test_spaces_and_quotation_marks_may_differ_and_the_stored_text_is_shown():
    [claim] = check(quotes=[("E1", '"pay the  "agreed rent" to the landlord every"', "court")]).kept
    assert claim.quotes[0].quote == "pay the “agreed rent” to the landlord every"


@pytest.mark.parametrize(
    "quote",
    [
        "the TENANT is bound to pay the",
        "… The tenant is bound to pay the…",
        '"...the tenant is bound to pay the ..."',
    ],
)
def test_letter_case_and_dots_at_the_ends_are_ignored_but_the_stored_text_is_shown(quote):
    [claim] = check(quotes=[("E1", quote, "court")]).kept
    assert claim.quotes[0].quote == GOOD


def test_dots_do_not_count_as_words():
    assert "at least 5 words" in reasons(quotes=[("E1", "… bound to pay the …", "court")])


def test_only_the_shape_of_a_dash_may_differ():
    evidence = [make_evidence("The non-payment of rent \u2013 for two months \u2013 ends it.")]
    quote = "non\u2011payment of rent - for two months \u2014 ends it"
    [claim] = check(quotes=[("E1", quote, "court")], evidence=evidence).kept
    assert claim.quotes[0].quote == "non-payment of rent \u2013 for two months \u2013 ends it"
    for changed in (quote.replace("\u2011", ""), quote.replace("\u2011", " "), quote + "-"):
        assert reasons(quotes=[("E1", changed, "court")], evidence=evidence)


@pytest.mark.parametrize(
    "quote", ["shows non-application of mind", "shows non- application of mind"]
)
@pytest.mark.parametrize("stored", ["non-application", "non- application", "non-\napplication"])
def test_a_space_after_a_hyphen_is_ignored(quote, stored):
    evidence = [make_evidence(f"The order shows {stored} of mind.")]
    [claim] = check(quotes=[("E1", f"order {quote}", "court")], evidence=evidence).kept
    assert claim.quotes[0].quote == f"order shows {' '.join(stored.split())} of mind"
    changed = [("E1", "order shows non application of mind", "court")]
    assert reasons(quotes=changed, evidence=evidence)


def test_an_id_that_was_not_sent_is_removed():
    assert "not an ID" in reasons(quotes=[("E9", GOOD, "court")])


@pytest.mark.parametrize(
    "quote",
    [
        "The tenant is not bound to pay the",  # A word added
        "The tenant is bound to pay a",  # A word changed
        "The tenant ... to pay the “agreed rent”",  # Words left out
        "The tenant is bound … to the landlord every month",  # "…" in the middle
        "The tenant is bound ... to the landlord every month",
        "e tenant is bound to pay the",  # Starts inside a word
        "12. The tenant is bound to pay",  # The number was never sent to the model
    ],
)
def test_a_changed_quote_is_removed(quote):
    assert "not word for word" in reasons(quotes=[("E1", quote, "court")])


def test_a_quote_from_another_chunk_is_removed():
    other = make_evidence("9. Nothing in this one is about the same thing.", id="E2")
    changed = reasons(evidence=[make_evidence(), other], quotes=[("E2", GOOD, "court")])
    assert "paragraph of E2" in changed


def test_a_quote_over_two_paragraphs_is_removed():
    first, second = make_paragraph("A lease is a contract.", 1, None), make_paragraph()
    item = Evidence(
        "E1", make_judgment(), (EvidenceParagraph(first, None), EvidenceParagraph(second, None))
    )
    quote = "is a contract. The tenant is bound"
    assert "one paragraph" in reasons(evidence=[item], quotes=[("E1", quote, "court")])


@pytest.mark.parametrize(
    "quotes", [[], [("E1", "bound to pay the", "court")], [("E1", "", "court")]]
)
def test_a_missing_or_very_short_quote_is_removed(quotes):
    assert reasons(quotes=quotes)


def test_one_bad_quote_removes_the_whole_claim():
    assert reasons(quotes=[("E1", GOOD, "court"), ("E1", "words that are not in there", "court")])


@pytest.mark.parametrize("stored", [{}, {("TEST000000000001", 7): "Another text."}])
def test_a_paragraph_that_is_not_in_the_database_is_removed(stored):
    assert "not in the database" in reasons(stored=stored)


# --- Wording ---


@pytest.mark.parametrize(
    "claim",
    [
        "Paragraph 12 says rent is due.",
        "Rent is due (para 12).",
        "Rent is due, see page 4.",
        "Rent is due, p. 4.",
        "Paragraph No. 12 says rent is due.",
        "Rent is due under (2019) 3 SCC 572.",
        "Rent is due, see https://example.org.",
        "You must pay rent.",
        "Your landlord will win.",
        " ",
    ],
)
def test_details_that_only_the_database_knows_are_removed(claim):
    assert reasons(claim=claim)


@pytest.mark.parametrize(
    "claim",
    [
        "Under section 12 of the Act of 1958, rent of Rs. 5,000 is due by 1 May 2019.",
        "Article 21 and Order VII Rule 11 do not end the duty to pay rent within 30 days.",
        "The Supreme Court held that rent is due.",
        "The High Court's decision and the Magistrate's decision were wrong on rent.",
    ],
)
def test_sections_years_dates_and_amounts_are_allowed(claim):
    assert check(claim=claim).kept


def test_a_case_name_is_allowed_only_if_the_question_and_the_judgment_have_it():
    asked = "In Ram Lal v. State of Haryana, must the tenant pay?"
    claim = "In Ram Lal v. State of Haryana, the court held that rent is due."
    assert check(claim=claim, question=asked).kept
    assert "names a case" in reasons(claim=claim)  # Not in the question
    other = [make_evidence(title="SITA versus GITA")]
    assert "names a case" in reasons(claim=claim, question=asked, evidence=other)
    assert "names a case" in reasons(claim="In Sita v. Gita, rent is due.", question=asked)
    assert "names a case" in reasons(claim="The Rina Devi case says rent is due.", question=asked)


def test_initials_in_the_question_match_the_full_name():
    title = "OIL AND NATURAL GAS CORPORATION LTD versus AFCONS GUNANUSA JV"
    claim = "In ONGC v. Afcons, the court held that rent is due."
    evidence = [make_evidence(title=title)]
    assert check(claim=claim, question="In ONGC v. Afcons, is rent due?", evidence=evidence).kept


def test_the_short_name_of_an_earlier_case_is_removed():
    evidence = [make_evidence(TEXT + " See Union of India v. Rina Devi on this point.")]
    assert "names a case" in reasons(claim="Relying on Rina Devi, rent is due.", evidence=evidence)


# --- Who is speaking ---


@pytest.mark.parametrize(
    "claim", ["Rent is due.", "It was argued that rent is due.", "The landlord argued so."]
)
def test_a_partys_argument_is_never_shown_however_it_is_worded(claim):
    assert "party's argument" in reasons(claim=claim, quotes=[("E1", GOOD, "party")])


@pytest.mark.parametrize(
    "before",
    [
        "Learned counsel for the appellant, relying on many cases, submitted that rent is owed.",
        "Shri Rao, learned Additional Solicitor General refuting this, submits it is not owed.",
        "It was further contended that rent is owed.",
        "Learned Solicitor General explained it with an example:\n\n",
    ],
)
def test_a_lawyers_words_are_found_when_the_model_calls_them_the_courts(before):
    evidence = [make_evidence(f"12. {before} {GOOD} rent.")]
    assert "lawyer's argument" in reasons(evidence=evidence)


@pytest.mark.parametrize(
    "text",
    [
        "Learned counsel submitted that rent is not owed. We do not agree. {} rent.",
        "The submission that rent is not owed cannot be accepted. {} rent.",
        "We have heard learned counsel. {} rent.",
        "The question is what the parties argued. {} rent.",
    ],
)
def test_the_courts_answer_to_an_argument_is_not_a_lawyers(text):
    assert check(evidence=[make_evidence(text.format(GOOD))]).kept


def test_a_claim_that_only_reports_an_argument_is_removed():
    for claim in ("It was argued that rent is due.", "The appellant contended that rent is due."):
        assert "only reports an argument" in reasons(claim=claim)
    assert check(claim="A tenant who claims a discount must prove it.").kept


def test_one_judge_is_only_for_judgments_in_the_label_file():
    for claim in (
        "One judge was of the opinion that rent is due.",
        "One of the judges expressed the view that rent is due.",
        "The dissenting opinion says that rent is due.",
    ):
        assert "speaks of one judge" in reasons(claim=claim)
    for claim in ("A trial judge may ask about rent.", "Both judges say that rent is due."):
        assert check(claim=claim).kept


@pytest.mark.parametrize("opinion", [DISSENT, DIVIDED])
def test_a_separate_opinion_is_labelled_and_never_worded_as_the_courts(opinion):
    evidence = [make_evidence(opinion=opinion)]
    for claim in (
        "The Supreme Court held that rent is due.",
        "The court has clearly held that rent is due.",
        "In the court's opinion, rent is due.",
        "According to the majority, one judge aside, rent is due.",
        "Rent is due.",
    ):
        assert "separate opinion" in reasons(claim=claim, evidence=evidence)
    [claim] = check(claim="One judge was of the opinion that rent is due.", evidence=evidence).kept
    assert "not the court's decision" in claim.quotes[0].opinion_label


@pytest.mark.parametrize(
    ("before", "expected"),
    [
        ("12. ", False),
        ("12. The “agreed rent” is clear. The tenant's duty is clear. ", False),
        ("12. This Court further observed that ", True),
        ("12. In Rina Devi (supra), the duty was discussed. ", True),
        ("12. The law is settled: “9. Rent is a debt. ", True),
        ("12. The law is settled: ‘9. Rent is a tenant’s debt. ", True),
        ("12. This Court is of the view that ", False),
    ],
)
def test_signs_of_an_earlier_decision_are_shown_whatever_the_model_says(before, expected):
    text = f"{before}The tenant is bound to pay the rent."
    evidence = [make_evidence(text)]
    [claim] = check(evidence=evidence, quotes=[("E1", GOOD, "court")]).kept
    assert ("May come from an earlier decision" in claim.quotes[0].speaker_note) is expected
    assert "identified by AI, not verified" in claim.quotes[0].speaker_note


def test_a_quotation_that_started_in_the_paragraph_before_is_noticed():
    text = "Rent is a debt. It must be paid.” We agree with this view."
    assert may_be_earlier(text, text.index("It must"))
    assert not may_be_earlier(text, text.index("We agree"))


def test_signs_are_searched_in_the_whole_paragraph_not_only_in_the_chunk():
    text = "12. This Court observed: “Rent is a debt. The tenant is bound to pay the rent.”"
    source = make_paragraph(text, start=text.index("The tenant"))
    evidence = [Evidence("E1", make_judgment(), (EvidenceParagraph(source, None),))]
    [claim] = check(evidence=evidence).kept
    assert "May come from an earlier decision" in claim.quotes[0].speaker_note


def test_a_separate_opinion_is_not_mixed_with_the_courts():
    evidence = [make_evidence(), make_evidence(opinion=DISSENT, id="E2")]
    quotes = [("E1", GOOD, "court"), ("E2", GOOD, "court")]
    claim = "One judge was of the opinion that rent is due."
    assert "mixes a separate opinion" in reasons(claim=claim, evidence=evidence, quotes=quotes)


def test_the_label_file_follows_the_approved_table():
    opinions = load_opinions()
    assert len(opinions.judgments) == 6
    for cnr, position, expected in [
        ("ESCR010002412019", 54, None),
        ("ESCR010002412019", 56, "agreeing"),
        ("ESCR010004452019", 112, "dissenting on the sentence"),
        ("ESCR010002732021", 164, "partly dissenting"),
        ("ESCR010005902022", 357, None),
        ("ESCR010005902022", 359, "partly dissenting"),
        ("ESCR010007532025", 42, "The judges were divided on part of this case"),
        ("ESCR010007532025", 74, "The judges were divided on part of this case"),
        ("ESCR010007532025", 122, None),  # The joint order
    ]:
        label = opinions.find(cnr, position).label
        assert label is None if expected is None else expected in label
    assert opinions.find("ESCR010000122020", 60) is None


# --- Evidence ---


def test_evidence_stops_at_ten_chunks_or_4000_tokens_and_hides_the_number():
    source = ChunkSource(ChunkHit("k", 1.0, "s"), make_judgment(), (make_paragraph(),))

    def choose(tokens: int) -> list[Evidence]:
        return choose_evidence([source] * 12, load_opinions(), lambda text: tokens)

    assert [e.id for e in choose(10)] == [f"E{n}" for n in range(1, 11)]
    assert len(choose(1500)) == 2
    assert choose(4001) == []
    assert choose(10)[0].paragraphs[0].model_text.startswith("The tenant")
    assert len(choose(1330)) == 2  # The IDs of the sentences count too: 3 x 1,330 would fit
    # A later part of a paragraph has no number to remove
    later = EvidenceParagraph(make_paragraph("12 12 months of rent", start=3), None)
    assert later.model_text == "12 months of rent"
    assert not re.search("12", choose(10)[0].paragraphs[0].model_text)


def test_the_conclusions_of_a_named_case_replace_the_lowest_ranked_chunks():
    def paragraph(id: int, text: str = "The rent is due today.") -> EvidenceParagraph:
        return EvidenceParagraph(replace(make_paragraph(text), paragraph_id=id), None)

    chunks = [
        ChunkSource(ChunkHit("k", 1.0, "s"), make_judgment(), (paragraph(n).source,))
        for n in range(1, 13)
    ]

    def choose(tokens: int, ids: list[int]) -> list[Evidence]:
        result = Evidence("", make_judgment(), tuple(map(paragraph, ids)), is_conclusion=True)
        return choose_evidence(chunks, load_opinions(), lambda text: tokens, [result])

    def sent(evidence: list[Evidence]) -> list[int]:
        return [p.source.paragraph_id for item in evidence for p in item.paragraphs]

    evidence = choose(10, [98, 99])
    assert sent(evidence) == [*range(1, 10), 98, 99]  # The tenth chunk made room
    assert [item.is_conclusion for item in evidence] == [False] * 9 + [True]
    assert evidence[-1].id == "E10"
    assert sent(choose(900, [98, 99])) == [1, 2, 98, 99]  # Still at most 4,000 tokens
    assert sent(choose(10, [3, 99])) == [*range(1, 10), 99]  # Never the same paragraph twice


# --- The fixed note for judges without a majority ---


@pytest.fixture
def divided_database(tmp_path):
    from test_db import make_judgment as db_judgment
    from test_db import make_paragraph as db_paragraph

    opinions = load_opinions()
    [(cnr, note)] = opinions.divided.items()
    texts: dict[int, str] = {}
    for part in note.parts:
        for item in part.quotes:
            texts[item.position] = f"{texts.get(item.position, '')} {item.quote}".strip()
    engine = create_db_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    Base.metadata.create_all(engine)
    with Session(engine) as session, session.begin():
        rows = [db_paragraph(position, text=text) for position, text in texts.items()]
        session.add(db_judgment(1, cnr=cnr, paragraphs=rows))
        session.add_all(db_judgment(n, cnr=c) for n, c in enumerate(opinions.dissents, start=2))
    return engine, opinions


def test_the_note_has_both_views_no_majority_and_the_joint_order(divided_database):
    engine, opinions = divided_database
    [cnr] = opinions.divided
    note = load_notes(engine, opinions, Numbers())[cnr]
    assert "We have not checked what happened after" in note.summary
    assert "no majority on this point" in note.summary
    headings = " | ".join(view.heading for view in note.views)
    assert "Dhulia: the wife is guilty" in headings
    assert "Amanullah: the wife is not guilty" in headings
    assert "Joint order" in headings
    # Each view quotes only the opinion of its own judge
    for view in note.views[1:]:
        judges = {opinions.find(cnr, quote.position).judges for quote in view.quotes}
        assert len(judges) == 1
        assert judges.pop().split()[-1] in view.heading.replace("Joint order", "joint order")
    assert "paragraph number not verified" in note.views[0].quotes[0].place


def test_the_other_dissents_have_one_line_that_names_the_judge(divided_database):
    engine, opinions = divided_database
    notes = load_notes(engine, opinions, Numbers())
    kinds = {"partly dissenting", "dissenting"}
    dissents = {
        cnr: opinion.judges
        for cnr, parts in opinions.judgments.items()
        for opinion in parts
        if opinion.kind in kinds
    }
    assert len(dissents) == 3 and set(dissents) == set(opinions.dissents)
    for cnr, judge in dissents.items():
        assert f"Justice {judge} dissented" in notes[cnr].summary
        assert notes[cnr].views == []


def test_a_note_that_does_not_match_the_database_stops_the_start(divided_database):
    engine, opinions = divided_database
    with Session(engine) as session, session.begin():
        session.execute(update(Paragraph).where(Paragraph.position == 116).values(text="Changed."))
    with pytest.raises(NoteError, match="116"):
        load_notes(engine, opinions, Numbers())

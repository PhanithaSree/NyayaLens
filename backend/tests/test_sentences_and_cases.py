"""Numbered sentences, case names in questions, and the court's conclusions."""

import json
from dataclasses import replace

import pytest
from sqlalchemy.orm import Session
from test_verify import make_evidence, make_paragraph

from app.answer.conclusion import (
    closest,
    conclusion_finder,
    final_conclusions,
    read_court_paragraphs,
)
from app.answer.named_case import make_finder
from app.answer.opinions import Opinion, Opinions
from app.answer.prompt import first_messages
from app.answer.schemas import PickedAnswer
from app.answer.sentences import insert_quotes, number_sentences, sentence_spans
from app.db.models import Base
from app.db.session import create_db_engine


def split(text: str) -> list[str]:
    return [" ".join(text[start:end].split()) for start, end in sentence_spans(text)]


@pytest.mark.parametrize(
    "sentence",
    [
        "The rule in State of Punjab v. Ram Lal applies to this case.",
        "The rule in Ram vs. Union of India is followed here.",
        "Civil Appeal No. 1234 of 2019 and Nos. 5 and 6 are allowed.",
        "It is reported in [2019] 13 S.C.R. 783 and in (2019) 4 SCC 1.",
        "Under Sec. 102 of the Cr.P.C. and Art. 14 the order is bad.",
        "Section 498-A of the I.P.C. and Section 4.2 of the Rules apply.",
        "Mr. K. M. Joseph and Dr. D. Y. Rao signed the sale deed.",
        "The Sr. Counsel and Md. Khan were heard on Rs. 500 only.",
        "M/s. Rao Pvt. Ltd. and Ors. were the owners of the land.",
    ],
)
def test_a_full_stop_inside_a_sentence_does_not_end_it(sentence):
    assert split(f"{sentence} The appeal is therefore allowed today.") == [
        sentence,
        "The appeal is therefore allowed today.",
    ]


def test_numbered_lists_keep_each_number_with_its_text():
    text = (
        "We answer as follows:\n\n1. The rent is due every month.\n\n(ii) The tenant may ask for a"
        " receipt;\n\n(b). No interest is owed on it.\n\n34.1 The appeal is dismissed with costs."
    )
    assert split(text) == [
        "We answer as follows: 1. The rent is due every month.",
        "(ii) The tenant may ask for a receipt;",
        "(b). No interest is owed on it.",
        "34.1 The appeal is dismissed with costs.",
    ]


def test_left_out_text_is_never_offered_and_short_pieces_are_not_alone():
    text = "The rent is due today.\n\nxxx xxx xxx\n\n[…]\n\nThe tenant must pay it now."
    assert split(f"{text} (emphasis supplied)") == [
        "The rent is due today.",
        "The tenant must pay it now.",
    ]
    assert split("Leave granted.") == []
    # But the reader must see it when the court rejects something in two words
    assert split("It was said that rent is not owed. We disagree.") == [
        "It was said that rent is not owed. We disagree."
    ]


def test_the_ids_run_through_all_evidence_and_give_the_exact_text():
    evidence = [
        make_evidence("12. The rent was due. It was\nnot paid at all."),
        make_evidence("The lease ended in May 2019.", id="E2"),
    ]
    # "The rent was due." is too short to stand alone
    assert [(s.id, s.evidence.id, s.text) for s in number_sentences(evidence)] == [
        ("S1", "E1", "The rent was due. It was not paid at all."),
        ("S2", "E2", "The lease ended in May 2019."),
    ]
    quotes = [{"sentence_id": id, "speaker": "court"} for id in ("S2", "S9")]
    picked = PickedAnswer(claims=[{"claim": "A.", "direct": True, "quotes": quotes}])
    [claim] = insert_quotes(picked, evidence).claims
    assert claim.direct
    assert [(q.evidence_id, q.quote) for q in claim.quotes] == [
        ("E2", "The lease ended in May 2019."),
        ("S9", ""),
    ]


# --- Case names ---

TITLES = {
    "LAL": "PYARE LAL versus STATE OF HARYANA",
    "BEHL": "DR. TANVI BEHL versus SHREY GOEL & ORS.",
    "ONGC": "OIL AND NATURAL GAS CORPORATION LTD versus AFCONS GUNANUSA JV",
    "ASB": "M/S U.P. ASBESTOS LIMITED versus STATE OF RAJASTHAN & OTHERS",
    "KUMAR": "VINOD KUMAR & ORS. versus DISTRICT MAGISTRATE MAU & ORS.",
    "RPSF": "COMMANDING OFFICER, RAILWAY PROTECTION SPECIAL FORCE, MUMBAI versus BHAVNABEN DEVI",
}
WORDS = (
    "murder homicide culpable bail officer commanding railway protection force wife husband rent"
)


@pytest.fixture(scope="module")
def finder():
    return make_finder(TITLES, [WORDS, WORDS])


@pytest.mark.parametrize(
    ("question", "cnr"),
    [
        ("Why was Pyare Lal v. State of Haryana sent to a larger bench?", "LAL"),
        ("why was pyare lal vs state of haryana sent to a larger bench", "LAL"),
        ("Why was Pyare Lal sent to a larger bench?", "LAL"),
        ("What did the court say in the Pyare Lal case?", "LAL"),
        ("Did Tanvi Behl versus Shrey Goel decide it?", "BEHL"),
        ("In ONGC v. Afcons, who fixes the fee?", "ONGC"),
        ("In M/s. U.P. Asbestos Ltd. v. State of Rajasthan, was the tax valid?", "ASB"),
    ],
)
def test_a_case_that_we_have_is_found(finder, question, cnr):
    found = finder.find(question)
    assert (found.cnrs, found.missing) == ({cnr}, ())


@pytest.mark.parametrize(
    "question",
    [
        "What was decided in Kesavananda Bharati v. State of Kerala?",
        "what was decided in kesavananda bharati vs state of kerala",
        "What does the Kesavananda Bharati case say?",
        "In Mohan Lal v. State of Haryana, was bail given?",  # Only a part of our title
    ],
)
def test_a_case_that_we_do_not_have_is_missing(finder, question):
    found = finder.find(question)
    assert found.cnrs == frozenset() and len(found.missing) == 1


@pytest.mark.parametrize(
    "question",
    [
        "What is murder vs culpable homicide?",
        "IPC v. BNS: what changed?",
        "How long does a POCSO case take?",
        "What happens in a murder case in Delhi?",
        "My brother Vinod Kumar was arrested. Can he get bail?",
        "Can the Railway Protection Force arrest me?",
        "Who gets the house, husband or wife?",
    ],
)
def test_ordinary_questions_name_no_case(finder, question):
    found = finder.find(question)
    assert (found.cnrs, found.missing) == (frozenset(), ())


def test_one_of_ours_is_enough_when_two_cases_are_named(finder):
    found = finder.find("How did Pyare Lal v. State of Haryana use Maru Ram v. Union of India?")
    assert (found.cnrs, found.missing) == ({"LAL"}, ())


# --- Conclusions ---


def test_the_conclusion_is_the_courts_and_close_to_the_claim(tmp_path):
    from test_db import make_judgment as db_judgment
    from test_db import make_paragraph as db_paragraph

    texts = [
        "Immovable property can be attached and also locked or sealed by the police.",
        "It was submitted that, in conclusion, the police may seal immovable property.",
        "We hold that the power does not include the power to seal immovable property.",
        "We are of the view that costs should be paid by the State.",
        "In my view, we hold that the police may seal immovable property.",  # A dissent
    ]
    engine = create_db_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    Base.metadata.create_all(engine)
    rows = [db_paragraph(n, text=text) for n, text in enumerate(texts, start=1)]
    with Session(engine) as session, session.begin():
        session.add(db_judgment(1, cnr="TEST000000000001", paragraphs=rows))
    parts = [("court", 1), ("dissenting", 5)]
    opinions = Opinions(
        note="",
        judgments={
            "TEST000000000001": [
                Opinion(from_position=start, judges="A", kind=kind) for kind, start in parts
            ]
        },
    )
    find = conclusion_finder(engine, opinions)
    assert find("TEST000000000001", "The police may seal immovable property.") == [texts[2]]


def test_only_related_conclusions_are_used():
    sentences = ("We hold that rent is due.", "We hold that the sale of the land is void.")
    assert closest("The land sale was void.", sentences) == [sentences[1]]
    assert closest("Bail was refused.", sentences) == []


def final(*texts: str, most: int = 1000) -> list[str]:
    paragraphs = [make_paragraph(text) for text in texts]
    found = final_conclusions(paragraphs, lambda text: len(text.split()), most)
    return [paragraph.covered_text for paragraph in found]


def test_the_final_conclusions_say_both_parts_of_a_divided_result():
    results = [
        "70. As it was not ratified, the amendment is non est for societies within a State.",
        "72. We declare that the amendment is operative for societies in several States.",
        "73. The judgment of the High Court is upheld, except as stated above.",
    ]
    reasons = "71. We now turn to the history of these societies in some detail."
    routine = "74. Pending applications, if any, shall stand disposed of."
    assert final(results[0], reasons, *results[1:], routine) == results


@pytest.mark.parametrize(
    "text",
    [
        "The question is whether the amendment is void for want of ratification.",
        "Even if this part is unconstitutional, the rest of it is not affected.",
        "Learned counsel submitted that the appeal must be allowed and is allowed in part.",
        "The court observed: “In our view, the whole Act is void and of no effect.”",
        "It was held as follows:\n\n68. In our view, the whole Act is void and of no effect.",
        "The scheme applies to a co-operative society and the rules are set out in the Act.",
    ],
)
def test_a_question_an_argument_or_another_case_is_not_a_conclusion(text):
    assert final(text) == []


def test_only_the_end_of_the_judgment_and_a_part_of_a_long_paragraph_are_used():
    early = "5. We hold that the first objection has no merit at all."
    last = "We hold that the rent is due today."
    long = "30. " + "The tenant did not pay the rent in that year. " * 60 + last
    [part] = final(early, *["The tenant lived there for many years."] * 8, long, most=100)
    assert part.endswith(last)
    assert 30 < len(part.split()) <= 50  # Half of the limit at most


def test_a_separate_opinion_is_never_the_final_conclusion(tmp_path):
    from test_db import make_judgment as db_judgment
    from test_db import make_paragraph as db_paragraph

    engine = create_db_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    Base.metadata.create_all(engine)
    texts = ["We allow the appeal of the tenant.", "In my view, we dismiss the appeal here."]
    with Session(engine) as session, session.begin():
        rows = [db_paragraph(n, text=text) for n, text in enumerate(texts, start=1)]
        session.add(db_judgment(1, cnr="TEST000000000001", paragraphs=rows))
    parts = (
        Opinion(from_position=1, judges="A", kind="court"),
        Opinion(from_position=2, judges="B", kind="dissenting"),
    )
    opinions = Opinions(note="x", judgments={"TEST000000000001": parts})
    paragraphs = read_court_paragraphs(engine, opinions, "TEST000000000001")
    found = final_conclusions(paragraphs, lambda text: len(text.split()), 1000)
    assert [paragraph.text for paragraph in found] == texts[:1]


def test_the_model_sees_which_evidence_is_the_conclusion_and_must_say_both_parts():
    found, conclusion = make_evidence(), replace(make_evidence(id="E2"), is_conclusion=True)
    system, user = first_messages("Is it valid?", [found, conclusion])
    items = json.loads(user["content"])["evidence"]
    assert [item.get("final_conclusion") for item in items] == [None, True]
    assert "says both parts" in system["content"]

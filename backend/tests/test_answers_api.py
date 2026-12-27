"""The API for questions and the verifier demo, without the models and without the internet."""

import inspect
import logging
import re

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from test_answer import BAD_REPLY, FULL, GOOD_REPLY, FakeModel, make_flow
from test_sources import CNR, SET, engine  # noqa: F401

from app.answer import demo, support, verify
from app.answer.demo import DemoError, change_meaning, run_demo
from app.answer.groq import ModelError, RateLimited
from app.answer.loading import read_paragraph
from app.api.answers import AnswerService, simple_reasons
from app.core.config import Settings
from app.db.models import Chunk, Paragraph
from app.main import create_app

QUESTION = {"question": "Must a tenant pay rent?"}
DEMO = {"cnr": CNR, "position": 1, "quote": "First part. Second part. Third"}


def make_client(tmp_path, *replies, db=None, address="127.0.0.1", name="localhost"):
    app = create_app(Settings(_env_file=None))
    flow = make_flow(tmp_path, FakeModel(*replies))

    class Service(AnswerService):
        def _load(self):
            return flow, db

    app.state.answers = Service(Settings(_env_file=None))
    return TestClient(app, base_url=f"http://{name}", client=(address, 5000))


def test_an_answer_has_everything_the_page_shows(tmp_path):
    response = make_client(tmp_path, GOOD_REPLY, FULL).post("/api/answers", json=QUESTION)
    assert response.status_code == 200
    body = response.json()
    [claim] = body["claims"]
    assert claim["support"] == "full"
    assert claim["quotes"][0]["place"] == "PDF pages 4–5, paragraph number not verified"
    assert "not legal advice" in body["notices"][0]
    assert {"candidates", "seconds", "llm_calls", "usage", "removed", "notes"} <= set(body)
    assert body["has_direct_answer"] is True


def test_reasons_are_given_in_simple_words(tmp_path):
    response = make_client(tmp_path, BAD_REPLY).post("/api/answers", json=QUESTION)
    assert response.json()["status"] == "not_enough_evidence"
    assert response.json()["removed"] == [
        {"claim": "", "reasons": ["The AI named a source that we did not give it."]}
    ]


def test_every_reason_of_the_checks_has_simple_words():
    code = inspect.getsource(verify) + inspect.getsource(support)
    reasons = re.findall(r'(?:append\(|^\s{16,20})f?"([A-Z{][^"]{12,})"', code, re.M)
    assert len(reasons) >= 12
    for reason in reasons:
        assert simple_reasons([reason]) != [reason], reason


@pytest.mark.parametrize(
    "body",
    [{}, {"question": ""}, {"question": "  "}, {"question": "secret" * 200}, {"question": 5},
     {"question": "Is it?", "model": "another"}, []],
)  # fmt: skip
def test_wrong_input_gets_a_clear_error_without_the_input(tmp_path, body):
    response = make_client(tmp_path).post("/api/answers", json=body)
    assert response.status_code == 422
    assert "not valid" in response.json()["detail"]
    assert "secret" not in response.text


def test_the_rate_limit_and_other_failures(tmp_path):
    client = make_client(tmp_path, RateLimited("Wait 34 seconds.", 34), ModelError("Busy."))
    limited = client.post("/api/answers", json=QUESTION)
    assert (limited.status_code, limited.headers["retry-after"]) == (429, "34")
    assert limited.json() == {"detail": "Wait 34 seconds."}
    failed = client.post("/api/answers", json=QUESTION)
    assert (failed.status_code, failed.json()["detail"]) == (503, "Busy.")


@pytest.mark.parametrize(
    ("address", "name"), [("192.168.1.7", "localhost"), ("127.0.0.1", "evil.example")]
)
def test_other_computers_and_foreign_names_are_refused(tmp_path, address, name):
    client = make_client(tmp_path, GOOD_REPLY, FULL, address=address, name=name)
    assert client.post("/api/answers", json=QUESTION).status_code == 403
    assert client.post("/api/verifier-demo", json=DEMO).status_code == 403


def test_a_form_on_another_website_cannot_ask(tmp_path):
    # Without JSON as its type, a browser would send this from any website without asking first
    client = make_client(tmp_path, GOOD_REPLY, FULL)
    text = '{"question": "Must a tenant pay rent?"}'
    response = client.post("/api/answers", content=text, headers={"Content-Type": "text/plain"})
    assert response.status_code == 422


def test_missing_judgments_are_explained(tmp_path):
    settings = Settings(
        _env_file=None, data_dir=tmp_path, database_url=f"sqlite:///{tmp_path}/no.db"
    )
    client = TestClient(create_app(settings), base_url="http://localhost", client=("127.0.0.1", 1))
    response = client.post("/api/answers", json=QUESTION)
    assert response.status_code == 503
    assert "README" in response.json()["detail"]
    assert client.get("/api/health").status_code == 200


def test_the_question_is_not_logged(tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    make_client(tmp_path, GOOD_REPLY, FULL).post("/api/answers", json=QUESTION)
    assert "tenant" not in caplog.text


# --- The demo ---


def test_the_demo_accepts_the_real_quote_and_catches_every_change(tmp_path, engine):  # noqa: F811
    model_replies = ()  # A call to the model would fail
    client = make_client(tmp_path, *model_replies, db=engine)
    # The test database has its own chunk set
    client.app.state.answers.demo = lambda c, p, q: run_demo(
        engine, SET, c, p, q, lambda cnr, position: read_paragraph(engine, cnr, position)
    )
    response = client.post("/api/verifier-demo", json=DEMO)
    assert response.status_code == 200 and response.json()["demo"] is True
    cases = response.json()["cases"]
    assert [case["accepted"] for case in cases] == [True, False, False, False]
    assert cases[1]["title"] == 'The word "not" added to the quote'
    assert cases[1]["change"]["word"] == "not" and cases[0]["change"] is None
    assert "changed or shortened" in cases[1]["reasons"][0]
    assert "does not exist" in cases[2]["reasons"][0]
    assert "did not give it" in cases[3]["reasons"][0]
    for wrong in ({"quote": "These words are not in there"}, {"position": 77}):
        assert client.post("/api/verifier-demo", json=DEMO | wrong).status_code == 404


@pytest.mark.parametrize(
    ("quote", "kind", "changed"),
    [
        ("This does not impair the powers of the Court.", "removed", None),
        (
            "He is not only liable but not free to go.",
            "removed",
            "He is not only liable but free to go.",
        ),
        ("He must pay, whether or not he signed it.", "added", None),
        ("Not every tenant is bound to pay.", "added", None),  # The rest is still a real quote
        ("It is not a debt.", "added", None),  # Without "not" it would only be too short
        (
            "The tenant is bound to pay the rent.",
            "added",
            "The tenant is bound not to pay the rent.",
        ),
    ],
)
def test_the_demo_removes_a_not_only_where_that_reverses_the_meaning(quote, kind, changed):
    change = change_meaning(quote)
    assert (change.kind, change.word) == (kind, "not")
    if changed:
        assert change.quote == changed


def test_a_quote_without_its_not_is_caught(engine):  # noqa: F811
    text = "The rent is not due today."
    with Session(engine) as session, session.begin():
        session.execute(update(Paragraph).where(Paragraph.text == "Short one.").values(text=text))
        chunk = session.scalars(select(Chunk).where(Chunk.position == 3)).one()
        chunk.text = chunk.text.replace("Short one.", text)
        [link] = [k for k in chunk.paragraph_links if k.paragraph.text == text]
        link.char_end = len(text)
    cases = run_demo(engine, SET, CNR, 2, text, lambda c, p: read_paragraph(engine, c, p))
    assert [case.accepted for case in cases] == [True, False, False, False]
    assert cases[1].title == 'The word "not" removed from the quote'
    assert cases[1].quote == "The rent is due today."
    assert (cases[1].change.before, cases[1].change.after) == ("The rent is", "due today.")


def test_the_demo_needs_a_real_quote_and_cannot_reach_the_model(engine):  # noqa: F811
    with pytest.raises(DemoError):
        run_demo(engine, SET, CNR, 1, "too short", lambda c, p: None)
    assert "groq" not in inspect.getsource(demo).lower()

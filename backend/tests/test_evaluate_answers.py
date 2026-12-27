"""The answer evaluation with a made-up model: saving, going on after a stop, and counting."""

import json
from types import SimpleNamespace

from test_answer import FULL, GOOD_REPLY, FakeModel, make_flow, reply, support

from app.answer.groq import RateLimited
from evaluation import evaluate_answers as evaluation

# Another claim, because the same claim and quote would come from the cache
OTHER_REPLY = reply(("Late rent is allowed.", "S1", "court"))
HALF_GOOD = reply(("A tenant must pay the rent.", "S1", "court"), ("No.", "S9", "court"))
QUESTIONS = [
    {"id": 1, "answerable": True, "question": "Must a tenant pay rent?"},
    {"id": 2, "answerable": True, "question": "Must a tenant pay on time?"},
    {"id": 3, "answerable": True, "question": "Can the rent be late?"},
    {"id": 4, "answerable": False, "question": "Who keeps the dog?"},
]


def ask(tmp_path, monkeypatch, report, *model_replies):
    monkeypatch.setattr(evaluation, "PAUSE", 0)
    model, transport, replies = FakeModel(*model_replies), SimpleNamespace(calls=[]), []

    def record(messages, max_tokens, form):
        call = {"status": 429, "limits": {}}
        transport.calls.append(call)
        answer = model(messages, max_tokens, form)
        call["status"] = 200
        replies.append({"form": form.__name__, "reply": answer.answer.model_dump(mode="json")})
        return answer

    flow = evaluation.RecordingFlow(make_flow(tmp_path, record)._parts)
    path = tmp_path / "report.json"
    stopped = evaluation.ask_all(path, report, QUESTIONS, flow, transport, replies)
    return stopped, json.loads(path.read_text(encoding="utf-8"))


def test_it_goes_on_after_a_stop_and_counts_everything(tmp_path, monkeypatch):
    stopped, saved = ask(
        *(tmp_path, monkeypatch, {"rows": []}),
        *(GOOD_REPLY, FULL, HALF_GOOD, RateLimited("Used up.")),
    )
    assert "Question 3" in stopped
    assert [row["id"] for row in saved["rows"]] == [1, 2]

    stopped, saved = ask(tmp_path, monkeypatch, saved, OTHER_REPLY, support("none"), reply())
    assert stopped == ""
    assert [row["id"] for row in saved["rows"]] == [1, 2, 3, 4]

    quote = saved["rows"][0]["answer"]["claims"][0]["quotes"][0]
    place = {"cnr": quote["cnr"], "position": quote["position"]}
    expected = {1: [place], 2: [place | {"position": 999}]}
    questions = [q | {"expected": expected.get(q["id"], [])} for q in QUESTIONS]
    result = evaluation.summarize(saved["rows"], questions)

    assert result["answerable"]["answered"] == [1, 2]
    assert result["answerable"]["not_answered"] == {3: "not_enough_evidence"}
    assert result["answerable"]["shown_quotes"] == 2
    assert result["answerable"]["quotes_from_an_expected_paragraph"] == 1
    assert result["unanswerable"]["refused_by_the_model"] == [4]
    claims = result["claims"]
    assert claims["written_by_the_model"] == 4 and claims["of_these_in_a_second_try"] == 0
    assert (claims["removed_by_code"], claims["removed_by_the_ai_check"]) == (1, 1)
    assert claims["shown"] == 2
    assert result["ai_support_per_quote"] == {
        "full": 1, "partly": 0, "none": 1, "shown_but_not_checked": 0,
    }  # fmt: skip

    sheet, opinions = evaluation.review_sheet(saved["rows"])
    assert sheet.count("**Your answer") == len(opinions) == 2
    assert "full" not in sheet and [o["ai_support"] for o in opinions].count("full") == 2
    assert evaluation.review_sheet(saved["rows"])[0] == sheet  # The same choice every time


def test_new_and_problem_questions_are_never_counted_together():
    quote = {"cnr": "C", "position": 1, "support": "full", "opinion_label": None}
    quote["speaker_note"] = ""
    answer = {"status": "answered", "claims": [{"quotes": [quote]}], "notes": [], "warnings": []}
    answer |= {"message": "", "seconds": {"answer": 1}, "from_cache": False}
    answer["usage"] = {"prompt_tokens": 10, "completion_tokens": 1}
    checks = [{"passed": 1, "removed": []}]
    rows = [
        {"id": n, "answerable": True, "answer": answer, "code_checks": checks}
        | {"model_replies": [], "calls": []}
        for n in (1, 2, 3)
    ]
    questions = [
        {"id": n, "group": group, "expected": [{"cnr": "C", "position": n}]}
        for n, group in ((1, "new"), (2, "new"), (3, "problem"))
    ]
    result = evaluation.by_group(rows, questions)
    assert result["new"]["answerable"]["answered"] == [1, 2]
    assert result["new"]["answerable"]["questions_with_such_a_quote"] == [1]
    assert result["problem"]["answerable"]["answered"] == [3]


def test_the_second_set_has_new_questions_and_says_that_no_human_checked_it():
    first, fixes = (
        json.loads(evaluation.SETS[name].read_text(encoding="utf-8")) for name in ("first", "fixes")
    )
    groups = [question["group"] for question in fixes["questions"]]
    assert groups == ["new"] * 10 + ["problem"] * 5
    assert [question["id"] for question in fixes["questions"]] == list(range(1, 16))
    asked = {question["question"] for question in first["questions"]}
    assert not asked & {q["question"] for q in fixes["questions"] if q["group"] == "new"}
    used = {p["cnr"] for question in first["questions"] for p in question["expected"]}
    assert not used & {p["cnr"] for q in fixes["questions"][:10] for p in q["expected"]}
    assert "No human has checked" in fixes["review"]

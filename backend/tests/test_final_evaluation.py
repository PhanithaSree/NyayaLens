"""The scores of the final evaluation, and its run with a made-up model. Nothing is sent."""

import json

import pytest
from test_answer import BAD_REPLY, FULL, GOOD_REPLY, reply, support
from test_evaluate_answers import ask

from app.answer.groq import ModelError, RateLimited
from evaluation import evaluate_answers, final_run
from evaluation.retrieval_metrics import average_precision, metrics, ndcg

ANSWERS = [{"a1", "a2"}, {"b"}]  # Two correct paragraphs. The first is in two chunks


def test_a_repeated_paragraph_counts_for_precision_but_only_once_for_recall():
    scores = metrics(["x", "a1", "a2", "y", "z", "b"], ANSWERS, 5)
    assert scores == {
        "precision@5": {"got": 2, "out_of": 5},
        "recall@5": {"got": 1, "out_of": 2},
        "hit@5": {"got": 1, "out_of": 1},
        "mrr@5": {"got": 1, "out_of": 2},
    }
    nothing = metrics(["x"], ANSWERS, 5)
    assert nothing["mrr@5"] == {"got": 0, "out_of": 1} and nothing["hit@5"]["got"] == 0


def test_map_and_ndcg_give_no_credit_for_a_repeated_paragraph():
    assert average_precision(["a1", "b"], ANSWERS) == ndcg(["a1", "b"], ANSWERS) == 1
    assert average_precision(["a1", "a2", "b"], ANSWERS) == pytest.approx((1 + 2 / 3) / 2)
    assert ndcg(["a1", "a2", "b"], ANSWERS) < 1
    # One chunk with two correct paragraphs: nothing better is possible
    assert average_precision(["c"], [{"c"}, {"c"}]) == ndcg(["c"], [{"c"}, {"c"}]) == 1


def test_the_run_goes_on_after_a_stop_and_hides_the_ai_check(tmp_path, monkeypatch):
    replies = (GOOD_REPLY, support("partly", reason="Secret reason."), BAD_REPLY)
    stopped, saved = ask(tmp_path, monkeypatch, {"rows": []}, *replies, RateLimited("Used up."))
    assert "Question 3" in stopped and [row["id"] for row in saved["rows"]] == [1, 2]
    # Questions 1 and 2 are not asked again: the model has replies for 3 and 4 only
    third = reply(("Late rent is allowed.", "S1", "court"))
    stopped, saved = ask(tmp_path, monkeypatch, saved, third, FULL, reply())
    assert not stopped and [row["id"] for row in saved["rows"]] == [1, 2, 3, 4]
    stopped, _ = ask(tmp_path, monkeypatch, saved)  # A third start asks nothing
    assert not stopped

    results, hidden = tmp_path / "results.json", tmp_path / "hidden.json"
    start = [{"number": n, "output": "", "metrics": {"kept": n}} for n in (1, 2, 3, 4)]
    results.write_text(json.dumps(start), encoding="utf-8")
    questions = [{"id": n, "expected": []} for n in (1, 2, 3, 4)]
    final_run.save(saved["rows"], questions, results, hidden)

    text = results.read_text(encoding="utf-8")
    assert (
        "Secret reason" not in text
        and "partly" not in text
        and "support" not in text.replace('"support":', "")
    )
    assert "Secret reason" in hidden.read_text(encoding="utf-8")
    first, second, _, fourth = json.loads(text)
    assert first["metrics"] == {"kept": 1}
    assert "- A tenant must pay the rent. [1]" in first["output"] and "[1] “" in first["output"]
    one_point = {"written": 1, "removed_by_code": 0, "passed_code": 1, "shown": 1}
    assert first["points"] == one_point and first["groundedness"] == {"got": 1, "out_of": 1}
    assert second["points"] == {**one_point, "removed_by_code": 1, "passed_code": 0, "shown": 0}
    assert second["groundedness"] == {"got": 0, "out_of": 1}
    assert first["correct_refusal"] is None and fourth["correct_refusal"] is True
    assert fourth["groundedness"] is None and first["tokens"] > 0


def test_the_limit_is_read_from_a_small_request():
    transport = evaluate_answers.RecordingTransport()

    def client(status, left):
        def send(messages, max_tokens):
            limits = {"x-ratelimit-remaining-requests": left}
            transport.calls.append({"status": status, "limits": limits})
            raise ModelError("Not usable, and it does not matter.")

        return send

    assert final_run.requests_left(client(200, "57"), transport) == 57
    assert final_run.requests_left(client(429, "0"), transport) is None


def test_the_run_never_uses_the_files_of_the_first_evaluation():
    assert "e88fdc702ee5" not in final_run.NAME + final_run.HIDDEN

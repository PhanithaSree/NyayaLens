"""The metrics, checked by hand on made-up results."""

import pytest

from evaluation.evaluate import average, best_recall, evaluate, score


def test_recall_hit_and_rank_of_the_first_correct_result():
    answers = [{"a1", "a2"}, {"b"}, {"c"}, {"d"}]
    # Both chunks of the first paragraph count once
    assert score(["x", "a1", "a2", "b", "y"], answers) == {"recall": 0.5, "hit": 1, "rr": 0.5}


def test_only_the_first_five_results_count():
    assert score(["1", "2", "3", "4", "5", "a"], [{"a"}]) == {"recall": 0, "hit": 0, "rr": 0}


def test_one_chunk_can_contain_two_correct_paragraphs():
    assert score(["ab"], [{"ab"}, {"ab"}])["recall"] == 1


def test_best_possible_recall_with_more_than_five_paragraphs():
    assert best_recall([{str(n)} for n in range(8)]) == pytest.approx(5 / 8)
    assert best_recall([{"a"}, {"b"}]) == 1


def test_every_question_has_the_same_weight():
    def question(number, *chunks):
        expected = [{"answer_chunks": [{"chunk_key": chunk}]} for chunk in chunks]
        return {"id": number, "type": "t", "question": str(number), "expected": expected}

    results = {"1": ["x", "a"], "2": ["b"]}
    rows = evaluate([question(1, "a", "c"), question(2, "b")], {"m": results.get})
    assert average(rows, "m") == {"recall": 0.75, "hit": 1, "rr": 0.75}

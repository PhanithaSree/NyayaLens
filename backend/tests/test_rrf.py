"""Tests for reciprocal rank fusion. The logic is the project owner's."""

import pytest

from app.retrieval.rrf import reciprocal_rank_fusion


def test_an_item_in_both_rankings_adds_both_parts():
    result = reciprocal_rank_fusion([["A", "B"], ["B", "C"]])
    assert [item for item, _ in result] == ["B", "A", "C"]
    assert dict(result) == pytest.approx({"B": 1 / 62 + 1 / 61, "A": 1 / 61, "C": 1 / 62})


def test_two_middle_places_beat_one_first_place():
    first, second = ["A", "x", "B"], ["y", "z", "B"]
    assert reciprocal_rank_fusion([first, second])[0][0] == "B"


def test_k_changes_the_scores():
    assert reciprocal_rank_fusion([["A"]], k=1) == [("A", pytest.approx(0.5))]


def test_equal_scores_are_sorted_by_name():
    result = reciprocal_rank_fusion([["B", "D"], ["A", "C"]])
    assert [item for item, _ in result] == ["A", "B", "C", "D"]


def test_empty_rankings_add_nothing():
    assert reciprocal_rank_fusion([]) == []
    assert reciprocal_rank_fusion([[], ["A"]]) == [("A", pytest.approx(1 / 61))]

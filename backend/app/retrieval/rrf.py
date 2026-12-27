"""Reciprocal rank fusion (RRF): joins several rankings into one."""

from collections.abc import Sequence


def reciprocal_rank_fusion(
    rankings: Sequence[Sequence[str]], k: int = 60
) -> list[tuple[str, float]]:
    """Joins rankings of the same kind of item into one list of (item, score), best first.

    Cosine similarity and BM25 scores have different scales, so they cannot be added. RRF
    uses only the *place* of an item. Each ranking that contains the item adds

        1 / (k + place)        with the first place counted as 1

    Args:
        rankings: One list of chunk keys per search method, best first. An item may be
            missing from a ranking, which then adds nothing for it.
        k: Makes the difference between the top places smaller. 60 is the usual value.

    Returns:
        Every item that is in at least one ranking, once, with the highest score first.
        Items with equal scores are sorted by name, so the result is always the same.

    Example (k=60): with [["A", "B"], ["B", "C"]], B gets 1/62 + 1/61 and comes first,
    then A with 1/61, then C with 1/62.
    """
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, item_id in enumerate(ranking, start=1):
            scores[item_id] = scores.get(item_id, 0) + 1 / (k + rank)
    return sorted(scores.items(), key=lambda pair: (-pair[1], pair[0]))

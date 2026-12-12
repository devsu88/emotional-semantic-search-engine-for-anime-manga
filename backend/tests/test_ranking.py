"""Re-ranking (spec §4.2): the notebook's formula, the slider, missing values, ties."""

import random

import pytest

from animevibe.catalog.models import Title
from animevibe.index import Candidate
from animevibe.ranking import NOTEBOOK_POPULARITY, normalize, rerank


def candidate(uid: int, similarity: float, score: float | None, popularity_rank: int) -> Candidate:
    title = Title(
        uid=uid, title=f"T{uid}", synopsis="", genres=(), year=None, episodes=None, score=score,
        popularity_rank=popularity_rank, image_url=None,
    )  # fmt: skip
    return Candidate(title=title, similarity=similarity)


def random_candidates(seed: int, count: int = 30) -> list[Candidate]:
    rng = random.Random(seed)
    return [
        candidate(uid, rng.uniform(0.2, 0.9), round(rng.uniform(5, 9), 2), rng.randint(1, 15000))
        for uid in rng.sample(range(1, 100000), count)
    ]


def notebook_combined(candidates: list[Candidate]) -> dict[int, float]:
    """The notebook's re-ranking: 0.3 sim + 0.1 score + 0.6 (1 - popularity), each MinMax-scaled."""

    def scale(values: list[float]) -> list[float]:
        low, high = min(values), max(values)
        return [0.5] * len(values) if high == low else [(v - low) / (high - low) for v in values]

    sims = scale([c.similarity for c in candidates])
    scores = scale([c.title.score or 0.0 for c in candidates])
    pops = scale([float(c.title.popularity_rank) for c in candidates])
    return {
        c.title.uid: 0.3 * s + 0.1 * q + 0.6 * (1 - p)
        for c, s, q, p in zip(candidates, sims, scores, pops, strict=True)
    }


@pytest.mark.parametrize("seed", range(5))
def test_the_notebook_slider_reproduces_the_notebook(seed: int) -> None:
    candidates = random_candidates(seed)
    expected = notebook_combined(candidates)
    ranked = rerank(candidates, NOTEBOOK_POPULARITY)
    assert [item.combined for item in ranked] == pytest.approx([expected[item.title.uid] for item in ranked])
    assert [item.title.uid for item in ranked] == sorted(expected, key=lambda uid: -expected[uid])


def test_zero_ignores_popularity() -> None:
    candidates = [candidate(1, 0.9, 7.0, 9000), candidate(2, 0.5, 7.0, 1)]
    assert [item.title.uid for item in rerank(candidates, 0.0)] == [1, 2]
    assert [item.title.uid for item in rerank(candidates, 1.0)] == [2, 1]
    assert [item.title.uid for item in rerank(candidates, -1.0)] == [1, 2]


def test_negative_slider_favours_hidden_gems() -> None:
    candidates = [candidate(1, 0.6, 7.0, 10), candidate(2, 0.6, 7.0, 12000)]
    assert [item.title.uid for item in rerank(candidates, -0.8)] == [2, 1]


@pytest.mark.parametrize("seed", range(10))
def test_raising_the_slider_never_drops_a_more_popular_title_below_a_less_popular_one(seed: int) -> None:
    candidates = random_candidates(seed, count=12)
    rank = {c.title.uid: c.title.popularity_rank for c in candidates}
    sliders = [step / 20 for step in range(-20, 21)]
    orders = [[item.title.uid for item in rerank(candidates, s)] for s in sliders]
    for low, order in enumerate(orders):
        position = {uid: i for i, uid in enumerate(order)}
        ahead = {
            (a, b) for a in position for b in position if rank[a] < rank[b] and position[a] < position[b]
        }
        for later in orders[low + 1 :]:
            later_position = {uid: i for i, uid in enumerate(later)}
            assert all(later_position[a] < later_position[b] for a, b in ahead)


def test_constant_columns_normalize_to_one_half() -> None:
    assert normalize([0.7, 0.7, 0.7]) == [0.5, 0.5, 0.5]
    candidates = [candidate(1, 0.7, 8.0, 100), candidate(2, 0.7, 8.0, 100)]
    assert [item.combined for item in rerank(candidates, 0.6)] == pytest.approx([0.5, 0.5])


def test_missing_values_take_no_part_and_get_zero() -> None:
    assert normalize([None, 6.0, 8.0]) == [0.0, 0.0, 1.0]
    assert normalize([None, 7.0]) == [0.0, 0.5]
    assert normalize([None, None]) == [0.0, 0.0]
    candidates = [candidate(1, 0.8, None, 50), candidate(2, 0.8, 6.0, 50), candidate(3, 0.8, 8.0, 50)]
    by_uid = {item.title.uid: item.combined for item in rerank(candidates, 0.0)}
    # Same similarity (0.5 each), so only quality differs: missing → 0, lowest present → 0, highest → 1.
    assert by_uid == pytest.approx({1: 0.375, 2: 0.375, 3: 0.625})


def test_ties_go_to_similarity_then_uid() -> None:
    candidates = [candidate(7, 0.5, 7.0, 10), candidate(3, 0.5, 7.0, 10), candidate(5, 0.9, 7.0, 10)]
    # At +1 only popularity counts and every title is equally popular.
    assert [item.title.uid for item in rerank(candidates, 1.0)] == [5, 3, 7]


def test_rerank_is_deterministic_and_clamps_the_slider() -> None:
    candidates = random_candidates(42)
    assert rerank(candidates, 0.3) == rerank(list(reversed(candidates)), 0.3)
    assert rerank(candidates, 5.0) == rerank(candidates, 1.0)
    assert rerank([], 0.6) == []

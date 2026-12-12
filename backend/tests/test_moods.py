"""Moods (spec §4.4): the threshold and margin rule, and the moods of the example queries offline."""

import numpy as np
import pytest

from animevibe import embeddings
from animevibe.index import SearchIndex
from animevibe.moods import MARGIN, MOODS, PROTOTYPES, THRESHOLD, classify


def test_every_mood_but_neutral_has_three_or_four_prototypes() -> None:
    assert set(PROTOTYPES) == set(MOODS) - {"neutral"}
    assert all(3 <= len(texts) <= 4 for texts in PROTOTYPES.values())


def test_the_closest_prototype_wins() -> None:
    assert classify([("cozy", 0.41), ("cozy", 0.2), ("dark", 0.35)]) == "cozy"


def test_below_the_threshold_is_neutral() -> None:
    assert classify([("cozy", THRESHOLD - 0.01), ("dark", 0.1)]) == "neutral"
    assert classify([("cozy", THRESHOLD), ("dark", 0.1)]) == "cozy"


def test_a_narrow_lead_is_neutral() -> None:
    assert classify([("cozy", 0.50), ("dark", 0.50 - MARGIN / 2)]) == "neutral"
    assert classify([("cozy", 0.50), ("dark", 0.50 - MARGIN * 1.5)]) == "cozy"


def test_unknown_names_and_empty_input() -> None:
    assert classify([("neutral", 0.99), ("sleepy", 0.9)]) == "neutral"
    assert classify([]) == "neutral"


@pytest.mark.parametrize(
    ("query", "mood"),
    [
        (
            "I want something truly epic and inspiring, that gives me a huge emotional and visual charge",
            "epic",
        ),
        (
            "I'm looking for a melancholic, quiet, and reflective anime, maybe with a slightly mysterious "
            "or supernatural atmosphere",
            "melancholic",
        ),
        ("I need to unwind with a light, funny romantic comedy that makes me feel good", "lighthearted"),
        (
            "Recommend something dark, psychological, a bit unsettling, "
            "that makes you think about human nature",
            "dark",
        ),
        ("A carefree adventure in a colorful fantasy world, to dream a little", "lighthearted"),
        ("a tear-jerking romantic story between a boy and a girl from different social classes", "romantic"),
        ("something cozy and slow, slice of life with good food and friends", "cozy"),
        ("Qualcosa di malinconico e delicato, come un pomeriggio di pioggia", "neutral"),
    ],
)
def test_example_moods_on_the_fixture_index(search_index: SearchIndex, query: str, mood: str) -> None:
    """Offline, the hashing embedder matches shared English words; Italian stays neutral."""
    vector = np.asarray([embeddings.hash_vector(query)], dtype=np.float32)
    assert classify(search_index.mood_similarities(vector)) == mood

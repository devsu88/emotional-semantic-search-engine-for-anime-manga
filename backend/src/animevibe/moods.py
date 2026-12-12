"""Moods: a closed set, each described by short English prototypes (spec §4.4).

The prototypes are embedded at ingest, with the document template, into the index's `moods`
collection. A search's mood is the closest prototype's mood when it is close enough.
"""

import math
from collections.abc import Iterable
from typing import Literal, cast

Mood = Literal["neutral", "melancholic", "epic", "romantic", "dark", "lighthearted", "cozy"]
MOODS: tuple[Mood, ...] = ("neutral", "melancholic", "epic", "romantic", "dark", "lighthearted", "cozy")

MOODS_VERSION = "moods-v1"
"""Recorded in the index manifest; change it whenever a prototype changes."""

THRESHOLD = 0.22
"""τ: the least similarity to a prototype that sets a mood. Calibrated on the golden set with the
Nemotron Embed 1B (step 11): from 0.20 to 0.24 every case gets its mood."""
MARGIN = 0.02
"""How much the best mood must beat the runner-up by."""


def classify(
    similarities: Iterable[tuple[str, float]], threshold: float = THRESHOLD, margin: float = MARGIN
) -> Mood:
    """The mood of the closest prototype, if it is close enough and clearly ahead; else neutral."""
    best: dict[str, float] = {}
    for mood, similarity in similarities:
        if mood in PROTOTYPES:
            best[mood] = max(best.get(mood, -math.inf), similarity)
    ranked = sorted(best.items(), key=lambda item: item[1], reverse=True)
    if not ranked:
        return "neutral"
    mood, top = ranked[0]
    runner_up = ranked[1][1] if len(ranked) > 1 else -math.inf
    if top >= threshold and top - runner_up >= margin:
        return cast("Mood", mood)
    return "neutral"


PROTOTYPES: dict[Mood, tuple[str, ...]] = {
    "melancholic": (
        "a melancholic, quiet and reflective story about loss, memory and distance",
        "a wistful, bittersweet drama full of rain, loneliness and longing",
        "a sad, gentle tale with a mysterious, faintly supernatural atmosphere",
        "a tear-jerking story of grief, goodbyes and things left unsaid",
    ),
    "epic": (
        "an epic, inspiring adventure with huge battles and a hero who never gives up",
        "a grand saga of courage, rivals and impossible odds that gets you hyped",
        "an intense, action-packed war with breathtaking scale and spectacle",
        "a fiery tale of fights, friendship and burning determination",
    ),
    "romantic": (
        "a tender romantic love story between a boy and a girl who slowly fall for each other",
        "a heartfelt romance of first love, longing glances and confessions",
        "a sweet, emotional romance about love against the odds",
    ),
    "dark": (
        "a dark, psychological and unsettling thriller about human nature",
        "a grim, violent story of cruelty, survival and despair",
        "a disturbing horror mystery full of dread and madness",
        "a bleak, morally grey tragedy where every choice has a cost",
    ),
    "lighthearted": (
        "a light, funny comedy full of gags that makes you laugh and feel good",
        "a cheerful, carefree adventure through a colorful fantasy world",
        "an absurd, random and silly comedy with goofy friends",
    ),
    "cozy": (
        "a cozy, slow slice of life with good food, friends and warm everyday moments",
        "a calm, healing story about peaceful countryside life and small joys",
        "a gentle, comforting show to relax with, like warm tea on a soft afternoon",
    ),
}

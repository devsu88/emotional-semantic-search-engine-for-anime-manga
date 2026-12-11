"""Moods: a closed set, each described by short English prototypes (spec §4.4).

The prototypes are embedded at ingest, with the document template, into the index's `moods`
collection. A search's mood is the closest prototype's mood when it is close enough.
"""

from typing import Literal

Mood = Literal["neutral", "melancholic", "epic", "romantic", "dark", "lighthearted", "cozy"]
MOODS: tuple[Mood, ...] = ("neutral", "melancholic", "epic", "romantic", "dark", "lighthearted", "cozy")

MOODS_VERSION = "moods-v1"
"""Recorded in the index manifest; change it whenever a prototype changes."""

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

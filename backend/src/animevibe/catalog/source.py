"""Read the Kaggle CSV files row by row. reviews.csv is 686 MB, so nothing is loaded whole."""

import csv
from collections.abc import Iterator
from pathlib import Path

ANIMES_FILE = "animes.csv"
REVIEWS_FILE = "reviews.csv"
ANIME_COLUMNS = frozenset({"uid", "title", "synopsis", "genre", "aired", "episodes", "members", "popularity"})
REVIEW_COLUMNS = frozenset({"uid", "anime_uid", "text", "score"})

csv.field_size_limit(16 * 1024 * 1024)  # some reviews are longer than csv's 128 KB default


class SourceError(RuntimeError):
    """The files do not have the layout this code expects (a new dataset version, for example)."""


def read_rows(path: Path, required: frozenset[str]) -> Iterator[dict[str, str]]:
    with path.open(encoding="utf-8", errors="replace", newline="") as handle:
        reader = csv.DictReader(handle)
        missing = required.difference(reader.fieldnames or ())
        if missing:
            msg = f"{path.name} lacks the columns {sorted(missing)}"
            raise SourceError(msg)
        yield from reader


def read_animes(directory: Path) -> Iterator[dict[str, str]]:
    return read_rows(directory / ANIMES_FILE, ANIME_COLUMNS)


def read_reviews(directory: Path) -> Iterator[dict[str, str]]:
    return read_rows(directory / REVIEWS_FILE, REVIEW_COLUMNS)

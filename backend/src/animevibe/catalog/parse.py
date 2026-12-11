"""Parse the raw string fields of the Kaggle animes.csv (pure functions).

An empty field is missing and parses to None, never to 0. A field that is present but malformed
raises FieldError; the caller skips that row and counts it.
"""

import ast
import re

POSTER_PATTERN = re.compile(r"https://cdn\.myanimelist\.net/[A-Za-z0-9/_.-]+")
_GENRE_LIST = re.compile(r"\[\s*(?:'[^'\\]*'\s*(?:,\s*'[^'\\]*'\s*)*)?\]")
_YEAR = re.compile(r"\b(1[89]\d\d|20\d\d)\b")


class FieldError(ValueError):
    """A field that is present but cannot be parsed."""


def _blank(raw: str | None) -> bool:
    return raw is None or not raw.strip()


def parse_uid(raw: str | None) -> int:
    return _positive_int(raw, "uid")


def parse_popularity(raw: str | None) -> int:
    return _positive_int(raw, "popularity")


def parse_members(raw: str | None) -> int:
    """Member count, used only to pick among repeated scrapes of a title; 0 when missing."""
    if _blank(raw):
        return 0
    try:
        return max(0, int(float(raw or "")))
    except ValueError as exc:
        raise FieldError(f"members is not a number: {raw!r}") from exc


def parse_genres(raw: str | None) -> tuple[str, ...]:
    """The genre column is a Python list literal such as "['Comedy', 'Sports']"."""
    if _blank(raw):
        return ()
    text = (raw or "").strip()
    if not _GENRE_LIST.fullmatch(text):
        raise FieldError(f"genre is not a list of names: {text[:40]!r}")
    names = ast.literal_eval(text)  # safe: the pattern admits only a list of quoted names
    return tuple(dict.fromkeys(name.strip() for name in names if name.strip()))


def parse_year(aired: str | None) -> int | None:
    """The first year in "Oct 14, 2005 to Jan 13, 2006", "Apr, 2010" or "2015"; None for "Not available"."""
    match = _YEAR.search(aired or "")
    return int(match.group(1)) if match else None


def parse_episodes(raw: str | None) -> int | None:
    """Episode counts are stored as floats ("12.0"); zero or fractional counts are treated as missing."""
    if _blank(raw):
        return None
    try:
        value = float(raw or "")
    except ValueError as exc:
        raise FieldError(f"episodes is not a number: {raw!r}") from exc
    return int(value) if value >= 1 and value.is_integer() else None


def parse_score(raw: str | None) -> float | None:
    """MyAnimeList score, 1 to 10; anything outside that range means unscored."""
    if _blank(raw):
        return None
    try:
        value = float(raw or "")
    except ValueError as exc:
        raise FieldError(f"score is not a number: {raw!r}") from exc
    return value if 1 <= value <= 10 else None


def poster_url(raw: str | None) -> str | None:
    """Keep only plain MyAnimeList CDN image URLs: they end up in an <img src>."""
    text = (raw or "").strip()
    return text if POSTER_PATTERN.fullmatch(text) else None


def _positive_int(raw: str | None, name: str) -> int:
    if _blank(raw):
        raise FieldError(f"{name} is missing")
    try:
        value = float(raw or "")
    except ValueError as exc:
        raise FieldError(f"{name} is not a number: {raw!r}") from exc
    if value < 1 or not value.is_integer():
        raise FieldError(f"{name} is not a positive integer: {raw!r}")
    return int(value)

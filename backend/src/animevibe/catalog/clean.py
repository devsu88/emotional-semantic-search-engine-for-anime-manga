"""Clean the catalog: text cleaning, then title and review selection (pure functions, spec §3.2)."""

import html
import re
from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, replace

from animevibe.catalog import parse
from animevibe.catalog.models import Review, Title

CLEANING_VERSION = "clean-v1"
"""Recorded in the index manifest; change it whenever a rule below changes what gets embedded."""

EXCLUDED_GENRES = frozenset({"Hentai", "Yaoi", "Yuri"})
MIN_SYNOPSIS_CHARS = 250
MIN_REVIEW_CHARS = 30
REVIEW_MAX_CHARS = 350

_TAG = re.compile(r"</?[A-Za-z][^<>]*>")
_URL = re.compile(r"\b(?:https?://|www\.)\S+")
_MAL_REWRITE = re.compile(r"\[\s*Written by MAL Rewrite\s*\]", re.IGNORECASE)
_SOURCE_NOTE = re.compile(r"\(\s*Source:[^)]*\)", re.IGNORECASE)
# Every scraped review starts with "more pics" and the six sub-scores, and ends with "Helpful".
_REVIEW_HEAD = re.compile(
    r"\A\s*more pics\s+Overall\s+\d+\s+Story\s+\d+\s+Animation\s+\d+\s+Sound\s+\d+"
    r"\s+Character\s+\d+\s+Enjoyment\s+\d+",
    re.IGNORECASE,
)
_REVIEW_TAIL = re.compile(r"\s*Helpful\s*\Z", re.IGNORECASE)
_SPACE = re.compile(r"\s+")
_CUT_TRAILERS = " ,;:.-\u2013\u2014"  # spaces, punctuation, hyphen, en and em dash


@dataclass(frozen=True)
class Catalog:
    titles: list[Title]
    skipped_titles: Counter[str]
    skipped_reviews: Counter[str]

    @property
    def review_count(self) -> int:
        return sum(len(title.reviews) for title in self.titles)


def _tidy(text: str) -> str:
    text = html.unescape(text)
    text = _TAG.sub(" ", text)
    text = _URL.sub(" ", text)
    return _SPACE.sub(" ", text).strip()


def clean_synopsis(text: str) -> str:
    """Drop MyAnimeList's credit notes, markup and links; keep the case (embedding models use it)."""
    text = _MAL_REWRITE.sub(" ", text)
    text = _SOURCE_NOTE.sub(" ", text)
    return _tidy(text)


def clean_review(text: str) -> str:
    """Drop the scraped page frame around a review, then markup and links."""
    text = _REVIEW_HEAD.sub(" ", text, count=1)
    text = _REVIEW_TAIL.sub(" ", text)
    return _tidy(text)


def truncate(text: str, limit: int) -> str:
    """At most `limit` characters, cut at a word boundary and ending with "…" when cut."""
    if len(text) <= limit:
        return text
    cut = text[: limit - 1]
    space = cut.rfind(" ")
    if space >= limit // 2:
        cut = cut[:space]
    return cut.rstrip(_CUT_TRAILERS) + "…"


def pick_reviews(candidates: Iterable[tuple[int, int, str]]) -> tuple[Review, ...]:
    """The highest-, median- and lowest-scored reviews, in that order, so the advisor sees a range.

    Each candidate is (review id, score, text). Ties are broken by review id.
    """
    ordered = sorted(candidates, key=lambda candidate: (-candidate[1], candidate[0]))
    count = len(ordered)
    positions = (0, count // 2, count - 1) if count >= 3 else range(count)
    return tuple(Review(score=ordered[i][1], text=ordered[i][2]) for i in positions)


def select_titles(rows: Iterable[Mapping[str, str]]) -> tuple[list[Title], Counter[str]]:
    """One title per uid, without excluded genres, with a synopsis long enough to embed."""
    skipped: Counter[str] = Counter()
    best: dict[int, tuple[tuple[int, int], Title]] = {}
    for row in rows:
        try:
            title = _parse_title(row)
            members = parse.parse_members(row.get("members"))
        except parse.FieldError:
            skipped["bad_row"] += 1
            continue
        # Duplicates are repeated scrapes: keep the one with the most members (the latest).
        rank = (members, -title.popularity_rank)
        previous = best.get(title.uid)
        if previous is not None:
            skipped["duplicate"] += 1
            if previous[0] >= rank:
                continue
        best[title.uid] = (rank, title)

    kept: list[Title] = []
    for _, title in sorted(best.values(), key=lambda item: item[1].uid):
        if EXCLUDED_GENRES.intersection(title.genres):
            skipped["excluded_genre"] += 1
        elif len(title.synopsis) < MIN_SYNOPSIS_CHARS:
            skipped["short_synopsis"] += 1
        else:
            kept.append(title)
    return kept, skipped


def select_reviews(
    rows: Iterable[Mapping[str, str]], uids: Collection[int]
) -> tuple[dict[int, tuple[Review, ...]], Counter[str]]:
    """Up to three cleaned, shortened reviews for each of the given titles."""
    skipped: Counter[str] = Counter()
    seen: set[int] = set()
    candidates: dict[int, list[tuple[int, int, str]]] = defaultdict(list)
    for row in rows:
        try:
            anime = parse.parse_uid(row.get("anime_uid"))
            if anime not in uids:
                skipped["other_title"] += 1
                continue
            review_id = parse.parse_uid(row.get("uid"))
            score = _review_score(row.get("score"))
        except parse.FieldError:
            skipped["bad_row"] += 1
            continue
        if review_id in seen:
            skipped["duplicate"] += 1
            continue
        seen.add(review_id)
        text = clean_review(row.get("text") or "")
        if len(text) < MIN_REVIEW_CHARS:
            skipped["short_review"] += 1
            continue
        candidates[anime].append((review_id, score, truncate(text, REVIEW_MAX_CHARS)))
    return {uid: pick_reviews(found) for uid, found in candidates.items()}, skipped


def build_catalog(
    anime_rows: Iterable[Mapping[str, str]], review_rows: Iterable[Mapping[str, str]]
) -> Catalog:
    """Select the titles, then attach their reviews. `review_rows` is read only after the titles."""
    titles, skipped_titles = select_titles(anime_rows)
    reviews, skipped_reviews = select_reviews(review_rows, {title.uid for title in titles})
    titles = [replace(title, reviews=reviews.get(title.uid, ())) for title in titles]
    return Catalog(titles=titles, skipped_titles=skipped_titles, skipped_reviews=skipped_reviews)


def _parse_title(row: Mapping[str, str]) -> Title:
    name = _tidy(row.get("title") or "")
    if not name:
        msg = "title is missing"
        raise parse.FieldError(msg)
    return Title(
        uid=parse.parse_uid(row.get("uid")),
        title=name,
        synopsis=clean_synopsis(row.get("synopsis") or ""),
        genres=parse.parse_genres(row.get("genre")),
        year=parse.parse_year(row.get("aired")),
        episodes=parse.parse_episodes(row.get("episodes")),
        score=parse.parse_score(row.get("score")),
        popularity_rank=parse.parse_popularity(row.get("popularity")),
        image_url=parse.poster_url(row.get("img_url")),
    )


def _review_score(raw: str | None) -> int:
    try:
        value = int((raw or "").strip())
    except ValueError as exc:
        raise parse.FieldError(f"review score is not an integer: {raw!r}") from exc
    if not 1 <= value <= 10:
        raise parse.FieldError(f"review score out of range: {value}")
    return value

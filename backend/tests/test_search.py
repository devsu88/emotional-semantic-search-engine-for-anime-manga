"""Search (spec §4.1): filters inside the vector query, re-ranking, mood and timings."""

import itertools
from pathlib import Path

import numpy as np
import pytest

from animevibe import search
from animevibe.catalog import clean
from animevibe.catalog.models import Review, Title
from animevibe.catalog.source import read_animes, read_reviews
from animevibe.config import OFFLINE_EMBEDDING_MODEL
from animevibe.embeddings import EmbedResult, HashingEmbedder, hash_vector, template_version
from animevibe.errors import IndexMissingError, IndexModelMismatchError
from animevibe.index import SearchIndex, open_current
from animevibe.ranking import Ranked
from animevibe.search import Filters, build_where

pytestmark = pytest.mark.anyio

GENRE_SETS = [
    (),
    ("Drama",),
    ("Comedy", "School"),
    ("Romance", "Drama"),
    ("Mystery", "Supernatural"),
    ("Kids",),
]
YEARS = [(None, None), (2000, None), (None, 2010), (2005, 2016), (2019, 2019), (2030, None)]
SCORES = [None, 7.5, 8.3]


@pytest.fixture(scope="module")
def catalog_titles(fixtures_dir: Path) -> list[Title]:
    return clean.build_catalog(read_animes(fixtures_dir), read_reviews(fixtures_dir)).titles


def matches(title: Title, filters: Filters) -> bool:
    return (
        all(genre in title.genres for genre in filters.genres)
        and (filters.year_from is None or (title.year is not None and title.year >= filters.year_from))
        and (filters.year_to is None or (title.year is not None and title.year <= filters.year_to))
        and (filters.min_score is None or (title.score is not None and title.score >= filters.min_score))
    )


async def run_search(
    search_index: SearchIndex, query: str, popularity: float = 0.6, **filters: object
) -> search.SearchOutcome:
    return await search.search(
        query,
        Filters(**filters),  # ty: ignore[invalid-argument-type]
        popularity,
        embedder=HashingEmbedder(),
        search_index=search_index,
    )


def test_where_clauses() -> None:
    assert build_where(Filters()) is None
    assert build_where(Filters(min_score=7.5)) == {"score": {"$gte": 7.5}}
    assert build_where(Filters(genres=("Drama", "Romance"), year_from=2000, year_to=2010)) == {
        "$and": [
            {"genres": {"$contains": "Drama"}},
            {"genres": {"$contains": "Romance"}},
            {"year": {"$gte": 2000}},
            {"year": {"$lte": 2010}},
        ]
    }


@pytest.mark.parametrize(("year_from", "year_to"), YEARS)
def test_every_filter_combination_returns_exactly_the_matching_titles(
    search_index: SearchIndex, catalog_titles: list[Title], year_from: int | None, year_to: int | None
) -> None:
    """With 24 titles and 100 candidates, a filtered query must return every match and nothing else."""
    vector = np.asarray([hash_vector("a story")], dtype=np.float32)
    for genres, min_score in itertools.product(GENRE_SETS, SCORES):
        filters = Filters(genres=genres, year_from=year_from, year_to=year_to, min_score=min_score)
        found = search_index.query_titles(vector, build_where(filters))
        expected = {title.uid for title in catalog_titles if matches(title, filters)}
        assert {candidate.title.uid for candidate in found} == expected, filters


async def test_search_returns_ten_ranked_results_with_mood_and_timings(search_index: SearchIndex) -> None:
    outcome = await run_search(
        search_index, "a cozy, slow slice of life with good food and kind friends", 0.0
    )
    assert len(outcome.results) == search.RESULTS
    assert outcome.results[0].title == "Teacup Hill Inn"
    assert [result.rank for result in outcome.results] == list(range(1, 11))
    assert outcome.mood == "cozy"
    assert outcome.candidates == 24
    assert set(outcome.timings_ms) == {"embed", "query", "rank", "total"}
    combined = [item.combined for item in outcome.results]
    assert combined == sorted(combined, reverse=True)


async def test_results_carry_an_excerpt_and_no_reviews(
    search_index: SearchIndex, catalog_titles: list[Title]
) -> None:
    outcome = await run_search(search_index, "a long journey across the sea", 0.0)
    by_uid = {title.uid: title for title in catalog_titles}
    for result in outcome.results:
        full = by_uid[result.uid].synopsis
        assert len(result.synopsis) <= search.SYNOPSIS_EXCERPT_CHARS
        assert result.synopsis == full or (result.synopsis.endswith("…") and len(full) > 600)
        assert result.url == f"https://myanimelist.net/anime/{result.uid}"
        assert round(result.similarity, 4) == result.similarity
    assert not hasattr(outcome.results[0], "reviews")


def test_a_long_synopsis_is_cut_at_a_word_boundary() -> None:
    title = Title(
        uid=7, title="Long", synopsis="word " * 400, genres=("Drama",), year=2001, episodes=None, score=7.0,
        popularity_rank=5, image_url=None, reviews=(Review(9, "kept on the server"),),
    )  # fmt: skip
    result = search.SearchResult.from_ranked(Ranked(title=title, similarity=0.123456, combined=0.5), rank=1)
    assert len(result.synopsis) <= search.SYNOPSIS_EXCERPT_CHARS
    assert result.synopsis.endswith("word…")
    assert (result.similarity, result.combined, result.rank) == (0.1235, 0.5, 1)


async def test_the_slider_changes_the_order(search_index: SearchIndex) -> None:
    mainstream = await run_search(search_index, "a story about friendship", 1.0)
    hidden = await run_search(search_index, "a story about friendship", -1.0)
    assert mainstream.results[0].title == "Skybreaker Legend"
    assert [r.uid for r in hidden.results] != [r.uid for r in mainstream.results]


async def test_filters_apply_to_the_results(search_index: SearchIndex) -> None:
    outcome = await run_search(search_index, "love and longing", genres=("Romance",), min_score=7.5)
    assert outcome.results
    assert all("Romance" in r.genres and (r.score or 0) >= 7.5 for r in outcome.results)


async def test_filters_with_no_match_give_no_results(search_index: SearchIndex) -> None:
    outcome = await run_search(search_index, "a dark psychological thriller", year_from=2030)
    assert outcome.results == []
    assert outcome.mood == "dark"


async def test_repeated_queries_skip_the_embedder(search_index: SearchIndex) -> None:
    embedder = HashingEmbedder()
    first = await search.search("rain", Filters(), 0.6, embedder=embedder, search_index=search_index)
    again = await search.search("rain", Filters(), 0.6, embedder=embedder, search_index=search_index)
    assert (first.embed_cached, again.embed_cached) == (False, True)
    assert [r.uid for r in first.results] == [r.uid for r in again.results]


class RefusingEmbedder(HashingEmbedder):
    async def embed_query(self, text: str) -> EmbedResult:
        raise AssertionError("the embedder must not be called")


@pytest.mark.parametrize("model", [OFFLINE_EMBEDDING_MODEL, "google/gemini-embedding-2"])
async def test_an_unusable_index_fails_before_the_query_is_embedded(
    built_index: Path, tmp_path: Path, model: str
) -> None:
    index_dir = built_index if model != OFFLINE_EMBEDDING_MODEL else tmp_path
    unusable = open_current(index_dir, embedding_model=model, template_version=template_version(model))
    expected = IndexModelMismatchError if index_dir == built_index else IndexMissingError
    with pytest.raises(expected):
        await search.search("rain", Filters(), 0.6, embedder=RefusingEmbedder(), search_index=unusable)

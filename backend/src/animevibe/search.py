"""Search: embed the query, query the index inside the filters, re-rank, pick the mood (spec §4.1).

No language model is involved: the same query, filters and slider give the same results.
"""

import asyncio
import time
from dataclasses import dataclass

from animevibe import index
from animevibe.catalog.clean import truncate
from animevibe.embeddings import Embedder
from animevibe.moods import Mood, classify
from animevibe.ranking import Ranked, rerank

RESULTS = 10
SYNOPSIS_EXCERPT_CHARS = 600
SCORE_DECIMALS = 4


@dataclass(frozen=True, slots=True)
class Filters:
    genres: tuple[str, ...] = ()
    """A title must have all of them."""
    year_from: int | None = None
    year_to: int | None = None
    min_score: float | None = None


def build_where(filters: Filters) -> index.Where | None:
    """The Chroma `where` for the filters. A title without a year or score fails that field's filter."""
    clauses: list[index.Where] = [{"genres": {"$contains": genre}} for genre in filters.genres]
    if filters.year_from is not None:
        clauses.append({"year": {"$gte": filters.year_from}})
    if filters.year_to is not None:
        clauses.append({"year": {"$lte": filters.year_to}})
    if filters.min_score is not None:
        clauses.append({"score": {"$gte": filters.min_score}})
    if not clauses:
        return None
    return clauses[0] if len(clauses) == 1 else {"$and": clauses}


@dataclass(frozen=True, slots=True)
class SearchResult:
    """One result as the browser gets it: an excerpt of the synopsis and no reviews."""

    uid: int
    rank: int
    """Position in the results, from 1."""
    title: str
    year: int | None
    episodes: int | None
    score: float | None
    popularity_rank: int
    genres: tuple[str, ...]
    synopsis: str
    image_url: str | None
    url: str
    similarity: float
    combined: float

    @classmethod
    def from_ranked(cls, item: Ranked, rank: int) -> "SearchResult":
        title = item.title
        return cls(
            uid=title.uid,
            rank=rank,
            title=title.title,
            year=title.year,
            episodes=title.episodes,
            score=title.score,
            popularity_rank=title.popularity_rank,
            genres=title.genres,
            synopsis=truncate(title.synopsis, SYNOPSIS_EXCERPT_CHARS),
            image_url=title.image_url,
            url=title.url,
            similarity=round(item.similarity, SCORE_DECIMALS),
            combined=round(item.combined, SCORE_DECIMALS),
        )


@dataclass(frozen=True, slots=True)
class SearchOutcome:
    mood: Mood
    results: list[SearchResult]
    """At most RESULTS, best first."""
    candidates: int
    timings_ms: dict[str, int]
    embed_tokens: int
    embed_cost: float | None
    embed_cached: bool


def _ms(seconds: float) -> int:
    return round(seconds * 1000)


async def search(
    query: str, filters: Filters, popularity: float, *, embedder: Embedder, search_index: index.SearchIndex
) -> SearchOutcome:
    search_index.ensure_ready()
    started = time.perf_counter()
    embedded = await embedder.embed_query(query)
    vector = embedded.vectors[0]
    embedded_at = time.perf_counter()

    def query_index() -> tuple[list[index.Candidate], list[tuple[str, float]]]:
        where = build_where(filters)
        return search_index.query_titles(vector, where), search_index.mood_similarities(vector)

    # Chroma's calls are synchronous: keep them off the event loop.
    candidates, similarities = await asyncio.to_thread(query_index)
    queried_at = time.perf_counter()
    ranked = rerank(candidates, popularity)[:RESULTS]
    results = [SearchResult.from_ranked(item, rank) for rank, item in enumerate(ranked, start=1)]
    mood = classify(similarities)
    finished = time.perf_counter()
    return SearchOutcome(
        mood=mood,
        results=results,
        timings_ms={
            "embed": _ms(embedded_at - started),
            "query": _ms(queried_at - embedded_at),
            "rank": _ms(finished - queried_at),
            "total": _ms(finished - started),
        },
        embed_tokens=embedded.tokens,
        embed_cost=embedded.cost,
        embed_cached=embedded.cached,
        candidates=len(candidates),
    )

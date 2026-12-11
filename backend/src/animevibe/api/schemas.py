"""Request and response bodies of the JSON API (spec §6). TypeScript types are generated from them."""

from datetime import datetime
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from animevibe.errors import ErrorCode
from animevibe.index import GenreCount, IndexStatus
from animevibe.moods import Mood
from animevibe.search import SearchResult

QUERY_MIN_CHARS = 3
QUERY_MAX_CHARS = 500
YEAR_MIN = 1900
YEAR_MAX = 2100
DEFAULT_POPULARITY = 0.6
"""The notebook's weights (spec §4.2)."""


class Schema(BaseModel):
    """Attribute docstrings become descriptions in the OpenAPI schema and the TypeScript types."""

    model_config = ConfigDict(use_attribute_docstrings=True)


class ErrorDetail(Schema):
    code: ErrorCode
    message: str
    """Safe to show: it never repeats request text or provider details."""


class ErrorResponse(Schema):
    detail: ErrorDetail


class YearRange(Schema):
    min: int
    max: int


class Limits(Schema):
    query: tuple[int, int]
    """Characters after trimming: [min, max]."""
    followups: int
    message: int
    """Characters in a follow-up question."""


class Models(Schema):
    chat: str
    embedding: str


class IndexInfo(Schema):
    status: IndexStatus
    built_at: datetime | None
    partial: bool
    """Built from the N most popular titles only (`make ingest ARGS="--limit N"`)."""


class MetaResponse(Schema):
    titles: int
    snapshot: str | None
    genres: list[GenreCount]
    """Most frequent first."""
    years: YearRange | None
    moods: list[Mood]
    limits: Limits
    models: Models
    index: IndexInfo


Query = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=QUERY_MIN_CHARS, max_length=QUERY_MAX_CHARS)
]
Year = Annotated[int, Field(ge=YEAR_MIN, le=YEAR_MAX)]


class SearchFilters(Schema):
    model_config = ConfigDict(extra="forbid")

    genres: list[str] = Field(default_factory=list)
    """A title must have all of them; each must be one of /api/meta's genres."""
    year_from: Year | None = None
    year_to: Year | None = None
    min_score: float | None = Field(default=None, ge=0, le=10)

    @model_validator(mode="after")
    def _years_in_order(self) -> Self:
        if self.year_from is not None and self.year_to is not None and self.year_from > self.year_to:
            msg = "year_from must not be after year_to"
            raise ValueError(msg)
        return self


class SearchRequest(Schema):
    model_config = ConfigDict(extra="forbid")

    query: Query
    filters: SearchFilters = Field(default_factory=SearchFilters)
    popularity: float = Field(default=DEFAULT_POPULARITY, ge=-1, le=1)
    """-1 hidden gems, 0 ignore popularity, +1 mainstream."""


class Timings(Schema):
    embed: int
    query: int
    rank: int
    total: int


class SearchResponse(Schema):
    mood: Mood
    popularity: float
    results: list[SearchResult]
    timings_ms: Timings

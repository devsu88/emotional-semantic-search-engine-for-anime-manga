"""The JSON routes: meta and search (spec §6). Chat arrives with the advisor."""

from typing import cast

from fastapi import APIRouter, Request

from animevibe import search
from animevibe.advisor import limits
from animevibe.api.errors import ERROR_RESPONSES, MAX_BODY_BYTES
from animevibe.api.schemas import (
    QUERY_MAX_CHARS,
    QUERY_MIN_CHARS,
    IndexInfo,
    Limits,
    MetaResponse,
    Models,
    SearchRequest,
    SearchResponse,
    Timings,
    YearRange,
)
from animevibe.api.services import Services
from animevibe.embeddings import template_version
from animevibe.errors import RequestInvalidError
from animevibe.logging import note
from animevibe.moods import MOODS

router = APIRouter(prefix="/api", max_body_size=MAX_BODY_BYTES)


def services(request: Request) -> Services:
    return cast("Services", request.app.state.services)


@router.get("/meta")
async def get_meta(request: Request) -> MetaResponse:
    """What the UI must not hard-code. Also the Docker health check."""
    shared = services(request)
    manifest = shared.search_index.manifest
    catalog = manifest.catalog if manifest else None
    years = (
        YearRange(min=catalog.year_min, max=catalog.year_max)
        if catalog and catalog.year_min is not None and catalog.year_max is not None
        else None
    )
    return MetaResponse(
        titles=catalog.titles if catalog else 0,
        snapshot=manifest.snapshot if manifest else None,
        genres=catalog.genres if catalog else [],
        years=years,
        moods=list(MOODS),
        limits=Limits(
            query=(QUERY_MIN_CHARS, QUERY_MAX_CHARS),
            followups=limits.FOLLOWUPS,
            message=limits.FOLLOWUP_MAX_CHARS,
        ),
        models=Models(
            chat=shared.settings.active_chat_model, embedding=shared.settings.active_embedding_model
        ),
        index=IndexInfo(
            status=shared.search_index.status,
            built_at=manifest.created_at if manifest else None,
            partial=manifest.partial if manifest else False,
        ),
    )


@router.post("/search", responses=ERROR_RESPONSES)
async def search_titles(body: SearchRequest, request: Request) -> SearchResponse:
    """Ten titles for a described vibe, re-ranked by the popularity slider, with the query's mood."""
    shared = services(request)
    shared.search_index.ensure_ready()
    manifest = shared.search_index.manifest
    known = {genre.name for genre in manifest.catalog.genres} if manifest else set()
    if not known.issuperset(body.filters.genres):
        msg = "filters.genres: use only the genres that /api/meta lists"
        raise RequestInvalidError(msg)
    filters = search.Filters(
        genres=tuple(dict.fromkeys(body.filters.genres)),
        year_from=body.filters.year_from,
        year_to=body.filters.year_to,
        min_score=body.filters.min_score,
    )
    outcome = await search.search(
        body.query,
        filters,
        body.popularity,
        embedder=shared.embedder,
        search_index=shared.search_index,
    )
    note(
        mood=outcome.mood,
        results=len(outcome.results),
        candidates=outcome.candidates,
        popularity=body.popularity,
        filters={
            "genres": list(filters.genres),
            "year_from": filters.year_from,
            "year_to": filters.year_to,
            "min_score": filters.min_score,
        },
        timings_ms=outcome.timings_ms,
        embedding_model=shared.embedder.model,
        template_version=template_version(shared.embedder.model),
        embed_tokens=outcome.embed_tokens,
        embed_cost_usd=outcome.embed_cost,
        embed_cached=outcome.embed_cached,
    )
    return SearchResponse(
        mood=outcome.mood,
        popularity=body.popularity,
        results=outcome.results,
        timings_ms=Timings(**outcome.timings_ms),
    )

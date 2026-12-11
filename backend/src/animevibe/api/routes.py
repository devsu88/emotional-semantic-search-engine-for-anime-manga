"""The routes: meta, search and the advisor's chat stream (spec §6)."""

import asyncio
import time
from typing import cast

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from pydantic import ValidationError

from animevibe import search
from animevibe.advisor import limits
from animevibe.advisor.agent import AdvisorDeps
from animevibe.advisor.stream import SDK_VERSION, AdvisorAdapter, on_complete, timed
from animevibe.api.errors import ERROR_RESPONSES, MAX_BODY_BYTES, describe_validation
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


@router.post("/chat", include_in_schema=False)
async def chat(request: Request) -> StreamingResponse:
    """The advisor's answer as an AI SDK UI message stream (spec §5, §6).

    The body is the AI SDK chat request plus `uids`, the panels on the page. Everything is checked
    before the stream starts, so request errors are plain HTTP errors; a failure after that is an
    `error` chunk carrying a code.
    """
    shared = services(request)
    shared.search_index.ensure_ready()
    try:
        adapter = await AdvisorAdapter.from_request(request, agent=shared.agent, sdk_version=SDK_VERSION)
    except ValidationError as exc:
        raise RequestInvalidError(describe_validation(exc.errors())) from None
    run_input = adapter.run_input
    run_input.messages = limits.without_system_messages(run_input.messages)
    limits.check_conversation(run_input.messages)
    uids = limits.check_uids(run_input.model_extra)
    found = await asyncio.to_thread(shared.search_index.get_titles, uids)
    if len(found) != len(uids):
        msg = "uids: some titles are not in the index; run the search again"
        raise RequestInvalidError(msg)
    questions = sum(message.role == "user" for message in run_input.messages)
    note(trigger=run_input.trigger, messages=len(run_input.messages), followup=questions - 1, uids=len(uids))
    chunks = adapter.run_stream(
        deps=AdvisorDeps(titles=[found[uid] for uid in uids]),
        on_complete=on_complete(uids, first_answer=questions == 1),
    )
    return adapter.streaming_response(timed(chunks, time.perf_counter()))

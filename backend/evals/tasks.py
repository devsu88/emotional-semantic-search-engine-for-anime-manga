"""What a case runs: the search behind the page, then the judge, or the advisor's first answer."""

import asyncio
import math
import time
from dataclasses import dataclass

from pydantic import BaseModel
from pydantic_ai import Agent

from animevibe import index
from animevibe.advisor import grounding
from animevibe.advisor.agent import AdvisorDeps
from animevibe.embeddings import Embedder
from animevibe.moods import Mood
from animevibe.search import Filters, SearchResult, search
from evals.golden import DEFAULT_POPULARITY, Inputs
from evals.judge import AnswerVerdict, Judge, Verdict


class Page(BaseModel):
    """The panels a search shows, and what the evals measure about them."""

    results: list[SearchResult]
    mood: Mood
    mood_similarities: dict[str, float]
    """The closest prototype's similarity for each mood, for calibrating τ."""
    search_ms: int
    embed_cost_usd: float | None

    @property
    def uids(self) -> list[int]:
        return [result.uid for result in self.results]


class RetrievalOutput(BaseModel):
    page: Page
    verdicts: list[Verdict]

    @property
    def fits(self) -> list[bool]:
        """One per result, in page order. A result the judge left out does not fit."""
        fitting = {verdict.uid: verdict.fits for verdict in self.verdicts}
        return [fitting.get(uid, False) for uid in self.page.uids]

    @property
    def precision(self) -> float:
        fits = self.fits
        return sum(fits) / len(fits) if fits else 0.0


class AdvisorOutput(BaseModel):
    page: Page
    answer: str
    cited: list[int]
    violations: list[int]
    citation_count_ok: bool
    first_token_ms: int | None
    """From the start of the search to the answer's first text: the wait of NFR-1."""
    answer_ms: int
    answer_cost_usd: float | None
    input_tokens: int
    cache_read_tokens: int
    output_tokens: int
    verdict: AnswerVerdict

    @property
    def cost_usd(self) -> float | None:
        """The search's embedding and the answer; None when the provider did not say."""
        if self.answer_cost_usd is None:
            return None
        return self.answer_cost_usd + (self.page.embed_cost_usd or 0.0)


def _ms(seconds: float) -> int:
    return round(seconds * 1000)


@dataclass
class Bench:
    """What every case of a run shares."""

    search_index: index.SearchIndex
    embedder: Embedder
    judge: Judge
    popularity: float = DEFAULT_POPULARITY
    """The slider for the cases that do not set it."""
    agent: Agent[AdvisorDeps, str] | None = None

    async def page(self, inputs: Inputs) -> Page:
        popularity = self.popularity if inputs.popularity is None else inputs.popularity
        outcome = await search(
            inputs.query, Filters(), popularity, embedder=self.embedder, search_index=self.search_index
        )
        # The embedder's cache answers this one: no second request.
        vector = (await self.embedder.embed_query(inputs.query)).vectors[0]
        best: dict[str, float] = {}
        for mood, similarity in await asyncio.to_thread(self.search_index.mood_similarities, vector):
            best[mood] = max(best.get(mood, -math.inf), similarity)
        return Page(
            results=outcome.results,
            mood=outcome.mood,
            mood_similarities=best,
            search_ms=outcome.timings_ms["total"],
            embed_cost_usd=outcome.embed_cost,
        )

    async def retrieval(self, inputs: Inputs) -> RetrievalOutput:
        page = await self.page(inputs)
        verdicts = await self.judge.relevance(inputs.query, page.results)
        return RetrievalOutput(page=page, verdicts=verdicts)

    async def advisor(self, inputs: Inputs) -> AdvisorOutput:
        if self.agent is None:
            msg = "the advisor step needs an agent"
            raise RuntimeError(msg)
        page = await self.page(inputs)
        found = await asyncio.to_thread(self.search_index.get_titles, page.uids)
        deps = AdvisorDeps(titles=[found[uid] for uid in page.uids])
        parts: list[str] = []
        first: float | None = None
        started = time.perf_counter()
        async with self.agent.run_stream(inputs.query, deps=deps) as run:
            async for delta in run.stream_text(delta=True, debounce_by=None):
                if first is None and delta:
                    first = time.perf_counter()
                parts.append(delta)
            usage = run.usage
            details = run.response.provider_details or {}
        finished = time.perf_counter()
        answer = "".join(parts)
        checked = grounding.check(answer, page.uids, first_answer=True)
        cost = details.get("cost")
        verdict = await self.judge.answer(inputs.query, page.results, answer)
        return AdvisorOutput(
            page=page,
            answer=answer,
            cited=checked.cited,
            violations=checked.violations,
            citation_count_ok=checked.citation_count_ok,
            first_token_ms=None if first is None else page.search_ms + _ms(first - started),
            answer_ms=_ms(finished - started),
            answer_cost_usd=float(cost) if isinstance(cost, int | float) else None,
            input_tokens=usage.input_tokens,
            cache_read_tokens=usage.cache_read_tokens,
            output_tokens=usage.output_tokens,
            verdict=verdict,
        )

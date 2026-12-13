"""The advisor agent: one model call per answer, no tools, Markdown out (spec §5.1)."""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from importlib.resources import files
from typing import Any

import openai
import pydantic_ai
from pydantic_ai import Agent, RunContext
from pydantic_ai.models import Model
from pydantic_ai.models.openrouter import OpenRouterModel, OpenRouterModelSettings
from pydantic_ai.providers.openrouter import OpenRouterProvider

from animevibe.advisor.context import catalog_block
from animevibe.advisor.offline import scripted_model
from animevibe.catalog.models import Title
from animevibe.config import DataCollection, Settings, base_model

MAX_TOKENS = 700


@dataclass(frozen=True, slots=True)
class Sampling:
    temperature: float | None
    """None: none is sent, for models that take no sampling parameters."""
    top_p: float | None = None
    """None: the provider's default."""


DEFAULT_SAMPLING = Sampling(temperature=0.4)
"""For models whose card recommends nothing (spec §5.1)."""
SAMPLING: dict[str, Sampling] = {
    # The model card samples at temperature 1.0 and top_p 0.95 with reasoning on and off, and the
    # NVIDIA API reference advises against changing both: these are the defaults, sent explicitly.
    "nvidia/nemotron-3-ultra-550b-a55b": Sampling(temperature=1.0, top_p=0.95),
    # None of its providers on OpenRouter takes temperature or top_p, and Pydantic AI drops them
    # with a warning, as for OpenAI's other reasoning models.
    "openai/gpt-6-luna": Sampling(temperature=None),
    # The model card's sampling for text is temperature 1.0 and top_p 0.95 (0.6 is for vision).
    # The advisor of the public demo (intent 0002).
    "nvidia/nemotron-3.5-super-vl": Sampling(temperature=1.0, top_p=0.95),
}
"""Sampling by model slug without its variant suffix."""

FIRST_EVENT_TIMEOUT_S = 15.0
"""The first token must arrive within this time (NFR-8), across the client's retries."""
REQUEST_TIMEOUT_S = 60.0
"""The whole answer must arrive within this time (NFR-8)."""
RETRIES = 2
"""Retries of 429, 5xx and timeouts by the openai client, with backoff and jitter."""

# The server owns stdout (JSON log lines): no first-run banner from Pydantic AI.
pydantic_ai.BANNER_ENABLED = False  # ty: ignore[invalid-assignment] (declared as a plain True)

_VERSION_LINE = re.compile(r"\A<!-- version: (?P<version>[\w.-]+)[^>]*-->\n")


def _load_instructions() -> tuple[str, str]:
    text = files("animevibe.advisor").joinpath("instructions.md").read_text(encoding="utf-8")
    match = _VERSION_LINE.match(text)
    if match is None:
        msg = "advisor/instructions.md must start with <!-- version: ... -->"
        raise RuntimeError(msg)
    return match["version"], text[match.end() :].strip()


PROMPT_VERSION, INSTRUCTIONS = _load_instructions()


@dataclass(frozen=True, slots=True)
class AdvisorDeps:
    titles: list[Title]
    """The panels on the page, in page order, as the index holds them."""


def _catalog(ctx: RunContext[AdvisorDeps]) -> str:
    return catalog_block(ctx.deps.titles)


def model_settings(model: str, data_collection: DataCollection = "deny") -> OpenRouterModelSettings:
    """Reasoning off, usage with cost, and the model's own sampling. Instruction caching only takes
    effect on providers that support explicit cache breakpoints (Anthropic, Gemini)."""
    sampling = SAMPLING.get(base_model(model), DEFAULT_SAMPLING)
    settings = OpenRouterModelSettings(
        max_tokens=MAX_TOKENS,
        first_event_timeout=FIRST_EVENT_TIMEOUT_S,
        request_timeout=REQUEST_TIMEOUT_S,
        openrouter_reasoning={"effort": "none"},
        openrouter_usage={"include": True},
        openrouter_provider={"data_collection": data_collection},
        openrouter_cache_instructions=True,
    )
    if sampling.temperature is not None:
        settings["temperature"] = sampling.temperature
    if sampling.top_p is not None:
        settings["top_p"] = sampling.top_p
    return settings


def reported_cost(details: Mapping[str, Any]) -> float | None:
    """The answer's cost in USD from the response's provider details; None when OpenRouter sent no usage.

    Pydantic AI leaves out a cost of 0, which free models report, but keeps `is_byok` from the same
    usage block: usage without a cost means $0.
    """
    cost = details.get("cost")
    if isinstance(cost, int | float):
        return float(cost)
    return 0.0 if "is_byok" in details else None


def openrouter_model(settings: Settings) -> OpenRouterModel:
    client = openai.AsyncOpenAI(
        base_url=settings.openrouter_base_url,
        api_key=settings.api_key(),
        max_retries=RETRIES,
        timeout=REQUEST_TIMEOUT_S,
    )
    return OpenRouterModel(settings.chat_model, provider=OpenRouterProvider(openai_client=client))


def make_agent(settings: Settings, model: Model | None = None) -> Agent[AdvisorDeps, str]:
    """The advisor with the configured model: OpenRouter online, the scripted model offline.

    The fixed instructions come first and the catalog last, so every request of one search
    starts with the same prefix, which providers can cache.
    """
    if model is None:
        model = scripted_model() if settings.offline else openrouter_model(settings)
    chat_model = settings.active_chat_model
    return Agent(
        model,
        deps_type=AdvisorDeps,
        output_type=str,
        instructions=[INSTRUCTIONS, _catalog],
        model_settings=model_settings(chat_model, settings.data_collection_for(chat_model)),
        name="advisor",
    )


async def aclose(agent: Agent[AdvisorDeps, str]) -> None:
    """Release the model's HTTP client at shutdown."""
    if isinstance(agent.model, OpenRouterModel):
        await agent.model.client.close()

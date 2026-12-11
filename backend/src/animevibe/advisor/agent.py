"""The advisor agent: one model call per answer, no tools, Markdown out (spec §5.1)."""

import re
from dataclasses import dataclass
from importlib.resources import files

import openai
import pydantic_ai
from pydantic_ai import Agent, RunContext
from pydantic_ai.models import Model
from pydantic_ai.models.openrouter import OpenRouterModel, OpenRouterModelSettings
from pydantic_ai.providers.openrouter import OpenRouterProvider

from animevibe.advisor.context import catalog_block
from animevibe.advisor.offline import scripted_model
from animevibe.catalog.models import Title
from animevibe.config import Settings

MAX_TOKENS = 700
TEMPERATURE = 0.4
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


def model_settings() -> OpenRouterModelSettings:
    return OpenRouterModelSettings(
        max_tokens=MAX_TOKENS,
        temperature=TEMPERATURE,
        first_event_timeout=FIRST_EVENT_TIMEOUT_S,
        request_timeout=REQUEST_TIMEOUT_S,
        openrouter_reasoning={"effort": "none"},
        openrouter_usage={"include": True},
        openrouter_provider={"data_collection": "deny"},
        openrouter_cache_instructions=True,
    )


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
    return Agent(
        model,
        deps_type=AdvisorDeps,
        output_type=str,
        instructions=[INSTRUCTIONS, _catalog],
        model_settings=model_settings(),
        name="advisor",
    )


async def aclose(agent: Agent[AdvisorDeps, str]) -> None:
    """Release the model's HTTP client at shutdown."""
    if isinstance(agent.model, OpenRouterModel):
        await agent.model.client.close()

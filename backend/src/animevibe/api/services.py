"""What the routes share, made once at startup: settings, the opened index and the embedder."""

import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

import structlog
from pydantic_ai import Agent
from pydantic_ai.models import Model

from animevibe import embeddings, index
from animevibe.advisor import agent as advisor
from animevibe.catalog import ingest
from animevibe.config import Settings

log = structlog.get_logger()


@dataclass(slots=True)
class Services:
    settings: Settings
    search_index: index.SearchIndex
    embedder: embeddings.Embedder
    agent: Agent[advisor.AdvisorDeps, str]
    scratch_dir: Path | None = None
    """Offline mode's temporary index, removed at shutdown."""

    async def close(self) -> None:
        self.search_index.close()
        await self.embedder.aclose()
        await advisor.aclose(self.agent)
        if self.scratch_dir is not None:
            shutil.rmtree(self.scratch_dir, ignore_errors=True)


async def start(
    settings: Settings, embedder: embeddings.Embedder | None = None, chat_model: Model | None = None
) -> Services:
    """Open the index, or in offline mode build the fixture index in a temporary directory first.

    An embedding model without a template stops the server here, before any request. `embedder`
    and `chat_model` replace the configured ones (tests use them to fake the provider).
    """
    model = settings.active_embedding_model
    template = embeddings.template_version(model)
    scratch_dir: Path | None = None
    index_dir = settings.index_dir
    if settings.offline:
        scratch_dir = Path(tempfile.mkdtemp(prefix="animevibe-offline-"))
        index_dir = scratch_dir
        try:
            await ingest.build_index(
                source=ingest.fixtures_source(settings.fixtures_dir),
                index_dir=index_dir,
                embedder=embeddings.HashingEmbedder(),
            )
        except BaseException:
            shutil.rmtree(scratch_dir, ignore_errors=True)
            raise
    search_index = index.open_current(index_dir, embedding_model=model, template_version=template)
    services = Services(
        settings=settings,
        search_index=search_index,
        embedder=embedder or embeddings.make_embedder(settings, max_retries=embeddings.INTERACTIVE_RETRIES),
        agent=advisor.make_agent(settings, chat_model),
        scratch_dir=scratch_dir,
    )
    manifest = search_index.manifest
    log.info(
        "startup",
        offline=settings.offline,
        index=search_index.status.value,
        build=search_index.path.name if search_index.path else None,
        built_with=manifest.embedding_model if manifest else None,
        titles=manifest.catalog.titles if manifest else 0,
        partial=manifest.partial if manifest else False,
        embedding_model=model,
        template_version=template,
        chat_model=settings.active_chat_model,
        prompt_version=advisor.PROMPT_VERSION,
    )
    return services

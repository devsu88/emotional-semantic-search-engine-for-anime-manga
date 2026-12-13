"""The FastAPI app: the JSON API under /api and the built frontend at /."""

import sys
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
from pydantic_ai.models import Model
from starlette.routing import Match, Mount
from starlette.types import Scope

from animevibe import __version__
from animevibe.api import services
from animevibe.api.errors import install_error_handlers
from animevibe.api.middleware import RequestMiddleware
from animevibe.api.routes import router
from animevibe.config import Settings
from animevibe.embeddings import Embedder
from animevibe.logging import configure_logging


def _operation_id(route: APIRoute) -> str:
    """Name operations after their handler, so the generated TypeScript types read well."""
    return route.name


class FrontendMount(Mount):
    """The built frontend at /, minus /api: a wrong method on an API route then gets the router's
    405 with its Allow header, not the static files' 404 (spec §6)."""

    def matches(self, scope: Scope) -> tuple[Match, Scope]:
        path = scope.get("path", "")
        if path == "/api" or path.startswith("/api/"):
            return Match.NONE, {}
        return super().matches(scope)


def load_settings() -> Settings:
    """The settings from the environment, or exit with the reasons they are not valid."""
    try:
        return Settings()
    except ValidationError as exc:
        reasons = "; ".join(error["msg"].removeprefix("Value error, ") for error in exc.errors())
        sys.exit(f"animevibe cannot start: {reasons}")


def create_app(
    settings: Settings | None = None, *, embedder: Embedder | None = None, chat_model: Model | None = None
) -> FastAPI:
    """Build the app. Run it with `uvicorn animevibe.api:create_app --factory`.

    `embedder` and `chat_model` replace the configured ones (tests use them to fake the provider).
    """
    settings = settings or load_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
        configure_logging(settings.log_level)
        app.state.services = await services.start(settings, embedder, chat_model)
        try:
            yield
        finally:
            await app.state.services.close()

    app = FastAPI(
        title="Vibe Search API",
        version=__version__,
        openapi_url="/api/openapi.json",
        docs_url=None,
        redoc_url=None,
        servers=[{"url": "/"}],
        generate_unique_id_function=_operation_id,
        lifespan=lifespan,
    )
    install_error_handlers(app)
    app.add_middleware(RequestMiddleware)
    app.include_router(router)
    if settings.static_dir.is_dir():
        frontend = StaticFiles(directory=settings.static_dir, html=True)
        app.router.routes.append(FrontendMount("/", app=frontend, name="static"))
    return app

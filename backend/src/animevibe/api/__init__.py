"""The FastAPI app: JSON API under /api and the built frontend at /."""

from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.staticfiles import StaticFiles

from animevibe import __version__
from animevibe.api.routes import router
from animevibe.config import Settings


def _operation_id(route: APIRoute) -> str:
    """Name operations after their handler, so the generated TypeScript types read well."""
    return route.name


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the app. Run it with `uvicorn animevibe.api:create_app --factory`."""
    settings = settings or Settings()
    app = FastAPI(
        title="Vibe Search API",
        version=__version__,
        openapi_url="/api/openapi.json",
        docs_url=None,
        redoc_url=None,
        servers=[{"url": "/"}],
        generate_unique_id_function=_operation_id,
    )
    app.state.settings = settings
    app.include_router(router)
    if settings.static_dir.is_dir():
        app.mount("/", StaticFiles(directory=settings.static_dir, html=True), name="static")
    return app

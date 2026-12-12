# Vibe Search in one image: FastAPI serves the API and the React build (spec §2).
# The app with the index `make ingest` built: docker compose up --build (see compose.yaml).
# Offline mode, with the invented titles and no key:
#   docker build -t animevibe:local . && docker run --rm -e ANIMEVIBE_OFFLINE=1 -p 127.0.0.1:8000:8000 animevibe:local
# Base images are pinned by digest; Dependabot proposes the updates and CI builds them.

FROM node:26.15.0-trixie-slim@sha256:d1bc497dd8ceb2b022365a924f667bca16d1cfe64079911ede70f426a8346818 AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci --no-audit --no-fund
COPY frontend/ ./
# The production build, then the size budget (spec NFR-7).
RUN npm run build

FROM ghcr.io/astral-sh/uv:0.13.14@sha256:c27ad011934a5ce853963fef628d402706dac38f6621bf9ccdae416e8fb225e8 AS uv

FROM python:3.12.16-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS backend
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /build
# The runtime dependencies only (no dev, ingest or eval group), in a layer of their own.
COPY backend/pyproject.toml backend/uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-default-groups --no-install-project
COPY backend/src ./src
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-default-groups --no-editable

FROM python:3.12.16-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
# The package is installed as a wheel, so its paths come from here, not from the repo layout. The
# key comes from the environment (compose reads backend/.env).
ENV PATH=/app/.venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    HOME=/tmp \
    ANIMEVIBE_DATA_DIR=/app/data \
    ANIMEVIBE_FIXTURES_DIR=/app/fixtures \
    ANIMEVIBE_STATIC_DIR=/app/static
RUN groupadd --system --gid 10001 animevibe \
    && useradd --system --uid 10001 --gid animevibe --no-create-home --shell /usr/sbin/nologin animevibe
COPY --from=backend /app/.venv /app/.venv
COPY --from=frontend /build/dist /app/static
COPY backend/fixtures /app/fixtures
USER animevibe
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/meta', timeout=4)"]
CMD ["uvicorn", "animevibe.api:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]

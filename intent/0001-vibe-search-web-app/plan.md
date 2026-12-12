# Plan: Vibe search web app MVP (from spec.md, commit ffe1402)

Status: **implemented**, steps 0–12 (2026-12-12). Approved by the product owner on 2026-12-11. Author: Claude (Stage 3 — Build).

## Context
`spec.md` (accepted on 2026-12-10) defines the app. It is a local FastAPI + React app that turns a described vibe into ten ranked anime shown as manga panels. A streamed advisor recommends titles and answers follow-up questions.

This plan names the files, the order of work and the proof for each step. The aim is that someone who never saw this conversation can build the app from intent.md, spec.md and this file alone.

The repo holds only the frozen notebook (a reference only), README.md and the intent artifacts, so everything below is new. Before this plan was written, spikes in a scratch folder outside the repo exercised the riskiest integrations.

Working rules:
- One commit per step, named `build: <step> (0001)`.
- `make check` is green before every commit.
- A departure from this plan updates plan.md in the same commit.
- No push before Stage 5.

## Toolchain (checked on PyPI, npm, Docker Hub and GitHub on 2026-12-10)
- **Python 3.12** via uv. `.python-version` says `3.12`; the image uses 3.12.16. uv 0.13.14: this machine has 0.13.5, so run `uv self update` first.
- **Backend dependencies.** pyproject sets lower bounds at these versions; uv.lock holds the exact versions.
  - Runtime: fastapi 0.167.0 · uvicorn[standard] 0.56.0 · pydantic 2.14.4 · pydantic-settings 2.16.4 · pydantic-ai-slim[openrouter,ui] 2.80.0 · openai 3.66.0 · chromadb 1.5.9 · structlog 26.1.0.
  - Group `ingest`: polars 2.2.0, kagglehub 1.0.3.
  - Group `eval`: pydantic-evals 2.80.0.
  - Group `dev`: pytest 9.2.0, httpx 0.29.0 (for the TestClient), ruff 0.17.7, ty 1.3.0.
- **Node 26.15.0**, set in `.nvmrc`. Install it with `nvm install`; the default Node stays unchanged.
- **Frontend dependencies**, at exact versions:
  - Runtime: react, react-dom 19.3.1 · ai 7.1.4 · @ai-sdk/react 4.0.199 · zod 4.6.7 (a peer of ai) · streamdown 2.8.2 · @fontsource/dela-gothic-one 5.3.1 · @fontsource-variable/archivo 5.3.1 · @fontsource/ibm-plex-mono 5.3.2.
  - Dev: vite 8.4.2 · @vitejs/plugin-react 6.3.1 · tailwindcss, @tailwindcss/vite 4.3.5 · **typescript 6.0.3** · @types/react 19.3.3 · @types/react-dom 19.3.0 · vitest 5.1.2 · @testing-library/react 16.3.3 · jsdom 31.1.0 · @biomejs/biome 2.6.10 · @playwright/test 1.66.0 · @axe-core/playwright 4.14.1 · @hey-api/openapi-ts 0.99.0.
  - These resolve together with no peer conflicts (spike).
- **Images:** node:26.15.0-trixie-slim (build stage), python:3.12.16-slim-trixie (runtime), ghcr.io/astral-sh/uv:0.13.14 (the uv binary). Step 10 pins them by digest.
- **CI actions:** actions/checkout v7.0.1, actions/setup-node v7.2.0, astral-sh/setup-uv v10.4.2, actions/upload-artifact v7.0.2. Step 10 pins them by commit SHA.

## Spike results (2026-12-10; scratch folder, nothing in the repo)
1. **C-5 is closed.** `VercelAIAdapter` takes `sdk_version=7`, and the client of ai 7.1.4 accepted its stream.
   - The test used ai's own `DefaultChatTransport` and `readUIMessageStream`. The stream ran from start to finish, ended with `[DONE]` and carried the header `x-vercel-ai-ui-message-stream: v1`.
   - The extra body field `uids` gets through, because the request models allow extra fields.
   - A follow-up reaches the model as user, assistant, user.
   - Instructions built per request from `deps` work, and `on_complete` receives the run result.
   - The fallback encoder is not needed.
2. **The adapter leaks error text.** Its error chunk is `str(exception)`, so the spike's provider error text reached the browser. Step 7 fixes this.
3. **The OpenRouter settings are typed keys.**
   - `openrouter_provider` holds `data_collection`, `zdr` and more.
   - `openrouter_reasoning` has an `effort` that accepts `none`.
   - `openrouter_usage` and `openrouter_cache_instructions` exist.
   - `run_stream(timeout=)` limits the time for the whole answer.
4. **Embeddings work through openai's `AsyncOpenAI`**, tested against a fake OpenRouter endpoint. `input_type` and `provider` get through `extra_body`. A 429 with `Retry-After` is retried, and `usage.cost` is read.
5. **Chroma 1.5.9 works the way the spec uses it.**
   - The cosine configuration takes effect.
   - `$contains` on list metadata, `$gte` and `$and` held on all 100 filtered hits.
   - Nulls and empty lists are rejected, so the ingest leaves them out.
   - Opening the index through a relative `current` symlink works.
   - 7,543 vectors at 4,096 dimensions took 13 s to add and 133 MB on disk; a query for 100 took 10–29 ms.
   - **Telemetry is on by default** (`anonymized_telemetry=True`), so the app must turn it off.
6. **Pydantic AI warns with `UserWarning` subclasses**, not `DeprecationWarning`: `PydanticAIDeprecationWarning` and `DeprecatedModelWarning`. pytest needs explicit error filters for both. Also, `result.usage` is now a property.
7. **The embedding prompt formats are confirmed.**
   - Gemini Embedding 2: documents use `title: {title} | text: {content}`, queries use `task: search result | query: {content}`; vectors have 3,072 dimensions.
   - Qwen3-Embedding-8B: queries use `Instruct: {task}\nQuery:{query}` and documents use no prefix; vectors have 4,096 dimensions.
   - OpenRouter documents `input_type` for some models only, and documents no prefixes of its own.

## Deviations from spec.md
| Spec | Instead | Why |
|---|---|---|
| §2.2: TypeScript 7.0.2 | TypeScript 6.0.3 | TypeScript 7's npm package exports only `version` and has no compiler API. @hey-api/openapi-ts prints code with `ts.factory`, so type generation would fail. Biome, Vite and Vitest do not use TypeScript. Dependabot ignores TypeScript major versions until the generator supports 7. |
| §2.2, §7.5, C-10: `streamdown/core` | The main `streamdown` entry with no plugins. It sets `skipHtml`, keeps the default rehype plugins minus `raw`, and uses our own `urlTransform` (keeps only `#anime-<digits>`) and our own `a` component. | Version 2.8.2 has no `core` export, and its default URL transform lets `javascript:` URLs through. |
| §2.2: httpx for embeddings | openai `AsyncOpenAI`, pointed at OpenRouter | It is already installed with pydantic-ai-slim[openrouter], and it brings retries that honour `Retry-After`, timeouts and typed responses. pydantic-ai and openai have moved to `httpx2`. |
| §5.5: text parts only | `text` and `step-start` parts | The AI SDK client adds `step-start` parts to the assistant messages it sends back. |
| C-5: fallback encoder | Not built | The spike passed with `sdk_version=7`. |

## Files (all new; README.md is edited)
```
Makefile  compose.yaml  Dockerfile  .dockerignore  .gitignore  .nvmrc  .python-version
CLAUDE.md        at most 1 page: commands with healthy output, conventions, things Claude gets wrong,
                 verifying your work, workflow
REVIEW.md        passes Bugs, Security and Compliance (spec, plan, deprecated APIs, accessibility,
                 re-running the evals)
.claude/agents/verifier.md      runs the app offline, exercises the Proof section, reports only
.claude/settings.json + hooks/protect-paths.py   blocks edits to the notebook, data/, api/gen/, lockfiles
                      + hooks/guard-secrets.py   blocks a git commit or push whose staged diff holds a key
.github/workflows/ci.yml  .github/dependabot.yml  .github/pull_request_template.md
backend/pyproject.toml  uv.lock  .env.example
backend/src/animevibe/   the modules of spec §2.1, plus:
    advisor/stream.py    adapter subclass: error codes, limits, grounding check
    advisor/offline.py   scripted model for offline mode
backend/fixtures/animes.csv, reviews.csv   24 invented titles in the Kaggle format, with its real noise
backend/tests/           conftest.py (no outbound network; fixture index in tmp) + one test file per module
backend/evals/           golden.yaml, run.py, evaluators.py, results/ (committed), runs/ (gitignored)
frontend/package.json  package-lock.json  index.html  vite.config.ts  tsconfig.json  biome.json
    openapi-ts.config.ts  playwright.config.ts  scripts/check-budget.mjs
frontend/src/   main.tsx, App.tsx, styles/theme.css, api/gen/ (generated, committed), api/client.ts
    lib/          citations, mood, errors
    components/   Header, SearchForm, Examples, Options, GenreDialog, PopularitySlider, AdvisorBalloon,
                  PanelGrid, Panel, FollowUps, AskForm, StatePanel, Markdown, Sfx
    assets/       original SVGs: balloon tail, starburst, rays
frontend/tests/ (Vitest)  frontend/e2e/ (Playwright + axe)
```

## Order of work
0. **Prerequisites.**
   - Run `uv self update`, `uv python install 3.12` and `nvm install 26.15.0`.
   - After step 1, run `npx playwright install chromium`.
   - *Check:* the versions match the toolchain list.
1. **Skeleton and guardrails.**
   - pyproject: the dependency groups and the tool settings. Ruff targets py312, and ty is configured. pytest turns these warnings into errors: `DeprecationWarning` from `animevibe.*` and both Pydantic AI warning classes.
   - An app factory with a stub `/api/meta`, and a Vite app that renders the header.
   - A Makefile; each target arrives with its step.
   - CLAUDE.md, REVIEW.md, the verifier, the hooks, .gitignore and .env.example.
   - *Check:*
     - `make check` is green, with one test on each side;
     - `make types` produces up-to-date types;
     - each hook blocks one deliberate attempt: an edit to the notebook, and a commit that holds a fake `sk-or-v1-` key.
2. **Catalog parsing and cleaning** (`catalog/parse.py`, `catalog/clean.py` and the fixture CSVs).
   - Parsing:
     - genre list literals are checked before `literal_eval`;
     - the year comes from `aired`;
     - missing values stay missing;
     - posters are kept only from the CDN.
   - Cleaning:
     - remove "[Written by MAL Rewrite]", "(Source: …)" and the review frame;
     - cut text to 350 characters at a word boundary.
   - Reviews: keep the highest-, median- and lowest-scored.
   - Titles: remove duplicates, drop the 3 excluded genres, require a synopsis of 250+ characters.
   - *Check:* unit tests on the fixtures.
3. **Embeddings** (`embeddings.py`).
   - Each model has a template with a version id:
     - gemini-embedding-2 and qwen3-embedding-8b carry their prompt inside the text;
     - voyage-4 relies on `input_type`, which step 11 checks.
   - `OpenRouterEmbedder` on `AsyncOpenAI`:
     - timeout 10 s;
     - `max_retries` 2 for interactive calls, 5 for the ingest;
     - batches of 64, 4 in flight;
     - `provider: {data_collection: deny}`;
     - cost added up from the usage data.
   - `HashingEmbedder` for offline runs: blake2b token hashing into 512 dimensions, deterministic.
   - An LRU cache of 256 entries for query embeddings.
   - *Check:* tests through a mock HTTP transport cover:
     - the request body for each model;
     - retries;
     - the mapping of 429 and 5xx to our errors;
     - cache hits.
4. **Index and ingest** (`index.py`, `catalog/ingest.py`, the console script `animevibe-ingest`).
   - The ingest:
     - downloads with kagglehub into `data/kaggle`;
     - cleans with Polars, reading reviews.csv lazily;
     - embeds;
     - writes `builds/<ts>/` with the `titles` and `moods` collections and `manifest.json`;
     - swaps the `current` symlink atomically and keeps the 2 newest builds.
   - Options:
     - a build key turns a repeated run into a no-op, and `--force` rebuilds anyway;
     - `--limit N` builds a partial index;
     - `--no-swap` writes a build without switching or pruning, for eval candidates;
     - `--offline` uses the fixtures and the hashing embedder.
   - Opening the index checks the manifest and reports `ready`, `missing` or `model_mismatch`. Chroma runs with `anonymized_telemetry=False`.
   - *Check:* tests build the fixture index in tmp, then confirm that:
     - a repeated run is a no-op, and `--force` rebuilds;
     - a failed batch leaves `current` untouched;
     - a model mismatch is detected.
5. **Ranking, moods and search** (`ranking.py`, `moods.py`, `search.py`).
   - `rerank` follows spec §4.2.
   - The mood comes from a query on the `moods` collection, with τ 0.30 and a 0.02 margin.
   - `search` embeds the query, builds the filter, fetches 100, reranks and keeps 10, then adds the mood and timings. Synopses are cut to 600 characters.
   - *Check:*
     - `rerank` matches the notebook's formula at +0.6, is monotonic in the slider, gives 0.5 for a constant column and 0 for a missing value, and breaks ties by similarity, then uid;
     - on a grid of filters over the fixture index, every hit satisfies every filter;
     - the mood is right for the fixture queries.
6. **API** (`config.py`, `logging.py`, `api/`).
   - Settings: `OPENROUTER_API_KEY` is a SecretStr, and the app refuses to start without it except offline.
   - Offline mode (`ANIMEVIBE_OFFLINE=1`) builds the fixture index in a temp directory at startup, so it also works when `data/` is read-only.
   - Logging: structlog JSON with the request id, never the query text.
   - Errors in the shape of spec §6.
   - Middleware:
     - a request id;
     - security headers and the CSP on every response;
     - a 64 KB body limit on `/api`.
   - The `meta` and `search` routes, static files from `frontend/dist`, and `make types`.
   - *Check:* API tests cover:
     - validation, including unknown fields;
     - 503 `index_missing` and `index_model_mismatch`;
     - a mocked 429 that becomes `upstream_rate_limited`;
     - the headers on API and static responses;
     - TypeScript types that are up to date.
7. **Advisor** (`advisor/`).
   - `instructions.md` holds advisor-v1 from spec §5.3; `context.py` builds the escaped catalog from the index.
   - The agent: `OpenRouterModel` with:
     - max_tokens 700, temperature 0.4;
     - reasoning effort `none`;
     - usage accounting;
     - `data_collection: deny`;
     - instruction caching.
   - Timeouts: the client's read timeout is 15 s, which bounds the first token, and `run_stream(timeout=60)` bounds the whole answer.
   - `stream.py`:
     - the adapter subclass, with `sdk_version=7`;
     - `on_error` sends only a code: `upstream_rate_limited`, `upstream_error` or `timeout`;
     - `on_complete` runs the grounding check and logs tokens and cost.
   - `/api/chat`: `from_request`, then the §5.5 limits, then uid validation, then `run_stream`.
   - `offline.py`: a scripted model that cites the first two titles in the language of the question.
   - *Check:* FunctionModel tests cover:
     - the chunk sequence, as a contract test;
     - 422 `conversation_limit` and bad uids;
     - a provider error that reaches the client as a code only, with no exception text;
     - a logged grounding violation;
     - an injected `</review>` that stays escaped;
     - client system messages, which are dropped.
8. **Frontend** (`frontend/src`).
   - `theme.css` holds the tokens, moods, screentones and motion, including reduced motion. Fonts come from Fontsource.
   - The components follow the mock.
   - Chat wiring with `useChat` and `DefaultChatTransport`, sending `body: () => ({ uids })`:
     - the first answer is requested once the panels arrive;
     - `regenerate` and `stop`;
     - up to 8 follow-ups.
   - Markdown is set up as in Deviations. A citation link scrolls to its panel and focuses it. PICK stamps come from the first answer.
   - Also: the status region, a theme toggle saved in localStorage, the genre `<dialog>`, and Ctrl/Cmd+Enter.
   - *Check:*
     - Vitest:
       - parsing citations and picks;
       - the link component: a link to a shown uid stays a link, while any other link and raw HTML become text;
       - the options becoming the request body;
       - state transitions, with a fake transport.
     - `make build` within budget: JS ≤ 200 KB and CSS ≤ 30 KB, gzipped.
9. **End to end** (`frontend/e2e`).
   - Playwright drives FastAPI in offline mode with the built frontend, through the flows of spec §10.3. The 429 and index-missing states use route interception.
   - axe at 1440 and 390 px, light and dark, in every state.
   - Also checked:
     - the keyboard path;
     - reduced motion;
     - no CSP violations;
     - fonts ≤ 250 KB.
   - Screenshots are compared with the mock in 2–3 rounds of fixes.
   - *Check:* `make e2e` is green.
10. **Container, CI and docs.**
    - Dockerfile: a Node build stage, then the Python runtime with `uv sync --frozen --no-dev` and the runtime dependencies only. It runs as non-root, with `PYDANTIC_AI_NO_BANNER=1`.
    - compose.yaml:
      - publishes port 8000 on `127.0.0.1` only;
      - reads `env_file: backend/.env`;
      - mounts `./data:/app/data:ro`;
      - health check on `/api/meta`.
    - CI: two jobs, `check` and `e2e`, with actions pinned by SHA.
    - Dependabot for uv, npm, actions and docker, weekly and grouped.
    - The PR template, and a "Run the app" section in the README with the data's source, age and licence status.
    - *Check:* `ANIMEVIBE_OFFLINE=1 docker compose up --build` answers `/api/meta` and a search.
11. **Live run.** It needs the key in `backend/.env` and the Kaggle credentials.
    - For each embedding candidate, `animevibe-ingest --limit 50 --embedding-model …` confirms that:
      - a provider accepts `data_collection: deny`;
      - the vector size is as expected.
    - With the default models, one search and one answer confirm that:
      - reasoning `none` is accepted;
      - a follow-up shows cached tokens;
      - the cost is logged.
    - Then the full `make ingest`:
      - the counts match spec §3.2: 7,543 titles, 5,062 with reviews;
      - the run records cost, duration and peak memory.
    - Measure latency against NFR-1.
    - Then the evals:
      - `make eval` step 1, with one build per embedding candidate;
      - step 2, the chat candidates;
      - calibrate τ.
    - *Result:* a table for the owner's model choice (C-1, C-2). The defaults change only after the owner approves.
12. **Handover.**
    - A last pass on the README and CLAUDE.md.
    - plan.md gets the section "Deviations found during implementation" and a status.
    - Then Stage 4 (verifier, `make check`, `make e2e`, eval results) and Stage 5 (PR, `/code-review`).

## Risks
- **Model behaviour through OpenRouter (step 11) is the least known part.** Unknowns:
  - whether `input_type` is supported;
  - whether reasoning can be turned off;
  - what caching saves;
  - whether a provider exists under `deny`.
  
  Mitigation: `--limit 50` builds and single searches come before the full ingest and the evals. A model with no compliant provider gets flagged (C-13).
- **The manga look has to pass WCAG AA.** Mitigation: the tokens are already contrast-checked, axe runs in every state, and there are 2–3 screenshot rounds against the mock.
- **Bundle size.** Streamdown's unified/remark/rehype chain is measured at step 8. If it breaks the budget, a small renderer for headings, emphasis, links and lists replaces it.
- **AI SDK and Pydantic AI are coupled.** Mitigation: they are pinned together, the step-7 contract test runs in `make check`, and Dependabot groups the two.
- **reviews.csv is 686 MB.** Mitigation: Polars reads it lazily, with only the needed columns and only the kept uids. Step 11 measures peak memory.
- **Ecosystem gaps.** TypeScript stays on 6 until the generator supports 7. Python 3.12 now gets only security fixes, until October 2028.

## Proof
- **`make check`** runs offline, without a key:
  - ruff format and check;
  - ty;
  - pytest, with outbound network blocked and the Pydantic AI warnings as errors;
  - Biome;
  - tsc;
  - Vitest;
  - `vite build` within budget;
  - a check that the API types are up to date.
  
  Healthy output ends with pytest's "N passed", Vitest's pass count and "budget ok".
- **Requirements and their proof:**

  | Requirement | Proved by |
  |---|---|
  | FR-2, FR-5 | `test_search`, `test_index` (grid of filters) |
  | FR-4 | `test_ranking` |
  | FR-6, FR-7, FR-8 | `test_chat`, and Vitest for citations |
  | FR-9 | `test_moods` |
  | FR-11, FR-14, NFR-4 | `test_api` (NFR-4: headers; no key in responses or logs) |
  | FR-13 | `test_ingest` |
  | NFR-6 | `make check` itself |
  | NFR-8 | `test_embeddings`, `test_chat` (timeouts, retries) |
  | FR-1, FR-3, FR-10, FR-12, NFR-5, NFR-7 | `make e2e` |
  | NFR-1, NFR-2, NFR-3 | step 11 and `make eval` |
  | FR-15 | manual check from a clean clone |
- **`make e2e`** runs offline and stays green, with no serious or critical axe violations. Its screenshots go in the PR.
- **`make eval`** needs the key and a real index, and must meet the gates of spec §10.2. The metrics JSON is committed.
- **Manual checks, recorded in the PR:**
  - the ingest counts and cost;
  - `docker compose up --build` from a clean clone;
  - NFR-1 latency with real models;
  - the verifier's report against this plan.

## Deviations found during implementation

### Step 1 (2026-12-11)
- **Env template name.** The template is `backend/env.example`, not `backend/.env.example`: this machine's tool permissions deny every path matching `.env*`, and the template needs no dot.
- **Versions.** Some packages were released after the plan was checked: ty 1.4.0 and @ai-sdk/react 4.0.200 (which still uses ai 7.1.4). Two dev packages are added: @types/node 26.6.12, for the Node APIs in config files and scripts, and @testing-library/dom 10.4.2, a peer of Testing Library.
- **Fonts.** Dela Gothic One loads only its Latin subsets. Fontsource's Japanese CSS for it is 36 KB gzip on its own, over the 30 KB CSS budget. Step 8 adds a subset font with only the glyphs the page uses.
- **Browser for e2e.** Playwright 1.66 ships no Chromium build for Ubuntu 20.04, which this machine runs. Locally, `make e2e` drives the installed Google Chrome (`channel: 'chrome'`); CI uses Playwright's bundled Chromium.
- **Hooks.** Both hooks were tested by feeding them simulated tool calls, in a throwaway git repo for the secrets guard. Claude Code loads project hooks when a session starts, so they take effect from the next one.

### Step 2 (2026-12-11)
- **No Polars.** The catalog is read row by row with Python's `csv` module (`catalog/source.py`), and the cleaning works on rows. On the real files a full pass takes 38 s with a peak of 196 MB. The counts match spec §3.2 exactly: 7,543 titles, 40 genres, 79/198/135/45 without year/episodes/score/poster, 12,910 reviews, 5,062 titles with at least one and 3,650 with three. The kept uids are the same set the spec was written from. `polars` is removed from the `ingest` group.
- **"read more" is not stripped.** It never appears as part of the scraped frame. The one trailing occurrence in 60,000 reviews is the reviewer's own question ("Or read more?").
- **Fixtures.** `backend/fixtures/` holds 28 anime rows (27 uids) and 27 review rows, all invented. Cleaning keeps 24 titles and 21 reviews; the other rows are a repeated scrape, an excluded genre, a short synopsis, a malformed genre field, a duplicate review, a short review, two reviews of titles not kept, and a bad review score. Uids start at 900001, so the MyAnimeList links and CDN poster URLs point at nothing real. `.gitattributes` keeps the `\r\n` inside the CSV fields as they are.

### Step 3 (2026-12-11)
- **`errors.py`.** The errors that become API responses (spec §6) live in one module, `animevibe/errors.py`, because the embeddings, the index, the search and the advisor all raise them; `api/` maps them to responses.
- **`httpx2` is a direct dependency.** The embeddings client accepts an `httpx2.AsyncClient`, which the tests use to put an in-process transport in place of OpenRouter. It was already installed through openai and pydantic-ai.
- **Offline model names.** Offline mode reports its models as `offline/feature-hashing` and `offline/scripted` (constants in `config.py`), so the manifest and `/api/meta` never claim a real model.
- **Async tests** use the anyio pytest plugin, which arrives with the dependencies, instead of adding pytest-asyncio.

### Step 4 (2026-12-11)
- **Vectors are float32 arrays.** The embedders return numpy arrays, so `numpy` is now a direct dependency. A full ingest kept as Python floats would hold about 1 GB at 3,072 dimensions; as float32 it is 93 MB.
- **Full-size check without credits.** An offline build from the real Kaggle files with the hashing embedder took 47 s with a 362 MB peak and 78 MB on disk. It gave the §3.2 counts, and a filtered query for 100 returned only matching titles.
- **Command line.** `--limit N` keeps the N most popular titles. `--offline` requires `--index-dir`, so a fixture build can never replace `data/index`. `make ingest ARGS="…"` passes options through.
- **The manifest carries the catalog summary**: genres with counts, year range, review counts and skipped rows by reason. `/api/meta` reads it without scanning the index.
- **Mood prototypes arrive in this step**, in `moods.py`, because the ingest embeds them. Classification comes in step 5.
- **Tests never read `backend/.env`**: an autouse fixture removes the env file from the settings, so a real key on the machine cannot reach a test.

### Step 5 (2026-12-11)
- **`search` returns results in the shape the browser receives.** Each `SearchResult` has the synopsis cut to 600 characters, no reviews, and similarity and combined rounded to 4 decimals, so the API only serializes them. `rank` is the position from 1; the spec's example shows Emma at 3, its place in the notebook's list.
- **An unusable index fails before the query is embedded.** A missing or mismatched index therefore costs nothing.
- **Chroma's synchronous calls run in a worker thread** (`asyncio.to_thread`), so a search never blocks the event loop.
- **Query length limits (3–500) move to the API request model in step 6**, the module that enforces them.
- **Notebook parity.** The test reproduces the notebook's formula at +0.6 on complete synthetic candidates. The notebook fills a missing score with 0 *before* MinMax; the spec leaves missing values out of the MinMax. The two agree whenever no value is missing.
- **Offline moods.** With the hashing embedder, the six notebook queries and a cozy one get the expected mood through shared English words, while Italian queries stay neutral. The real embedder and τ are checked in step 11.

### Step 6 (2026-12-11)
- **Body limit.** FastAPI 0.167 has its own `max_body_size`, set on the `/api` router, and it covers streamed bodies. When a declared Content-Length is over the limit, Starlette answers a plain-text 413 itself, so the request middleware answers those requests first. Both paths give 422 with `validation`, or `conversation_limit` on chat (§5.5).
- **Two error codes added.** `not_found` (404) and `method_not_allowed` (405) cover routes and methods outside the spec's table, so every `/api` error has the same shape. Static paths keep plain-text errors.
- **Tracebacks without local variables.** structlog's exception transformer shows locals by default, and they could hold the query, the messages or the key. It runs with `show_locals=False`.
- **Unhandled exceptions are answered by our request middleware.** Starlette's own 500 would skip the security headers and the request id.
- **Logging.** There is one JSON line per `/api` request; static files log at debug level. `make serve` turns uvicorn's access log off. Standard-library records, from uvicorn and Chroma, go through the same JSON renderer, with third-party INFO lines hidden.
- **Validation messages name the field and the rule, never the rejected value.** Year filters accept 1900–2100 as a sanity bound; the UI offers the index's range.
- **Response models have no defaults**, so the generated TypeScript marks every field as present. Attribute docstrings become OpenAPI descriptions.
- **The manifest carries `snapshot`** ("MyAnimeList, 2020", or "Invented catalog (offline mode)"), and `/api/meta` returns it.
- **`create_app(settings, embedder=…)` takes a replacement embedder.** Tests use it to prove that a 429 becomes `upstream_rate_limited` with `Retry-After`, going through the real openai client and its retries against a mock transport.
- **Embedders have `aclose()`.** The server and the ingest CLI close their HTTP client.
- **The chat limits live in `advisor/limits.py`.** `/api/meta` reports them now; step 7 enforces them there.
- **New targets: `make serve PORT=…` and `make run`** (build, then serve). Startup stops with a one-line message when the key is missing online, or when the embedding model has no template.

### Step 7 (2026-12-11)
- **Timeouts use Pydantic AI's own deadlines, not the client's read timeout.** `first_event_timeout` 15 s bounds the first token and `request_timeout` 60 s the whole answer. Both span every retry by the openai client (2 retries, with backoff and jitter) and raise `ModelRequestTimeout`, which becomes the `timeout` code. `run_stream(timeout=)` would have reported an abort instead of an error, so it is not used.
- **Only `on_error` is overridden** in the event stream subclass. It keeps the adapter's tool-call closeout and replaces the error text with a code: `upstream_rate_limited`, `upstream_error`, `timeout` or `internal`. These codes are `StreamErrorCode` in `errors.py`. The log records the failure's type and provider status, never its text.
- **System messages from the browser are dropped by our code before the adapter sees them**, which keeps the adapter's warning out of the logs; the adapter still strips any left as a second guard. A conversation must end with a user message (422 `validation`), which `useChat` always does, including for `regenerate`.
- **`/api/chat` is left out of the OpenAPI schema.** Its contract is the AI SDK protocol, held by the contract test. The generated types would describe it wrongly.
- **The grounding check lives in `advisor/grounding.py`**, so the evals can reuse it. The request log line records cited uids, violations, whether a first answer cited 2–3 titles, tokens, cost (OpenRouter's `usage.cost`), finish reason and first-token latency.
- **The instructions file carries its version** in a first-line comment (`advisor-v1`). The loader strips the comment and reads the version from it, so the version has one source.
- **Pydantic AI's first-run banner is off** (`pydantic_ai.BANNER_ENABLED = False`), because the server owns stdout for JSON lines. Step 10 therefore needs no `PYDANTIC_AI_NO_BANNER` variable.
- **`create_app(…, chat_model=…)` takes a replacement model.** Tests use it with `FunctionModel` streams.

### Step 8 (2026-12-11)
- **marked 18.4.1 and our own renderer replace streamdown.** Measured gzipped in a scratch build: React with ai and @ai-sdk/react is 117 KB, and streamdown adds 166 KB, so the initial JS would be about 283 KB against a 200 KB budget. Loading it lazily would only move the wait to the first answer. marked's lexer adds about 17 KB. This is the fallback that Risks names.
  - `src/lib/markdown.tsx` renders headings, paragraphs, emphasis, lists, quotes, code, tables and rules. Raw HTML and images become text, and entities are decoded.
  - While the answer streams, `settle()` shows a half-written link as its label and closes an open `**` or backtick on the last line.
  - The link rule of C-10 is in `components/Markdown.tsx`: only `#anime-<uid>` for a title on the page stays a link.
  - The build is now 143.3 KB of JS and 8.4 KB of CSS, gzipped.
- **A Japanese font subset.** The sound effects and the masthead use a 2.7 KB subset of Dela Gothic One (19 glyphs), not Fontsource's Japanese files (944 KB).
  - `scripts/subset-font.mjs` builds it with fonttools 4.69.1 through uvx and prints the unicode-range for theme.css.
  - `tests/font.test.ts` fails if Japanese text appears outside `src/lib/mood.ts`, or if the range in theme.css is out of date.
  - The OFL licence sits next to the font.
- **No SVG files in `assets/`.** The balloon tail, starburst, speed lines and icons are inline SVG components in `components/Sfx.tsx`, coloured by the theme tokens.
- **One AI SDK `Chat` per search.** `lib/advisor.ts` makes a new `Chat` for each search, so each search starts a new conversation. Its transport sends a fixed `body: { uids }`, not a function.
- **Breakpoints.** md is 47.5625rem: at 760 px and below the page is one column. lg is 62.5rem: from 1,000 px the options sit on the left. The panel grid switches to 4 columns with a container query (`@3xl`), so it follows the width of the results column.
- **Small panels show their genres too** (FR-3), clamped.
- **Files not in the list above:** `lib/advisor.ts`, `lib/format.ts`, `lib/markdown.tsx`, `lib/options.ts` and `lib/theme.ts`. AskForm lives in `components/FollowUps.tsx`.
- **The backend's index-missing message** now says to restart the server after `make ingest`, because the server opens the index only at startup.
- **The visual comparison with the mock** happens with the screenshots of step 9.

### Step 9 (2026-12-11)
- **What runs.** `make e2e` builds the frontend, then Playwright starts the real server in offline mode on port 8199 and stops it with SIGTERM, so it removes its temporary fixture index. 47 tests in 4 files, about 80 s with 4 workers; three repeated runs had no flaky test.
  - `search.spec.ts` covers the flows of spec §10.3, plus a rate-limited search, a missing index at page load and a query that is too short.
  - `page.spec.ts` covers themes, the keyboard path, reduced motion and the font budget. Fonts on a full page come to 89 KB.
  - `a11y.spec.ts` runs axe in 11 states at 1440 and 390 px, light and dark, and on every mood in both themes.
  - `screens.spec.ts` saves 24 screenshots to `frontend/test-results/screens/`.
- **Every test fails on a CSP violation, an error in the page, or a request to another site.** The posters of the invented titles get drawn stand-ins served at the CDN address, and one poster fails on purpose to show the placeholder.
- **The CSP guard found a real violation.** When Zod (inside the AI SDK) builds its first object schema, it calls `new Function` to see whether eval is allowed, and that call alone breaks `script-src`. `src/lib/jitless.ts`, imported first by `main.tsx`, sets Zod's `jitless` option. The CSP stays without `'unsafe-eval'`.
- **The scripted offline answer now arrives at a model's pace**, 40 ms per word, so that Stop and the streaming states can be exercised. Backend unit tests set the pause to 0.
- **A second contrast pass.** axe cannot see the colour behind text on the paper grain and the screentones, so it reports that text as "incomplete". A second pass removes background images and checks contrast on the solid colours. The decorative sound effects are left out (WCAG 1.4.3 exempts decoration); the yellow ones are outlined in ink.
- **Fixes from the screenshot review**, against the mock's markup (the canvas runtime is not available offline):
  - On a wide panel the PICK stamp covered the score. The stamp now sits on the poster, at its bottom on wide and small panels from 761 px. The panel heading carries "— the advisor's pick" for screen readers.
  - The phone header uses the mock's two rows, logotype with toggle and subtitle with mood. "VIBE SEARCH" no longer wraps.
  - The ask box uses the mock's shorter placeholder, "Ask about these panels…".
  - Genre counts in the dialog are read as "Sports 1", not "Sports1".
  - The "Stopped." note has its own element.
- **Vite's chunk-size warning is raised to 700 KB.** The single chunk is about 500 KB minified. The budget that counts, 200 KB gzipped, is still enforced by `check-budget.mjs`.

### Step 10 (2026-12-11)
- **The index is mounted read-write, not `:ro`.** Chroma writes to its SQLite file when it opens the index, even to read it. With a read-only mount the server stops at startup with "attempt to write a readonly database".
  - So the container runs as the host user who owns `data/` (`APP_UID` and `APP_GID`, default 1000).
  - It keeps a read-only root filesystem, a tmpfs `/tmp`, no capabilities and `no-new-privileges`.
  - Compose refuses to start when `data/index` is missing, and does not leave a root-owned empty folder behind.
- **Offline mode runs with `docker run`, not compose.** The compose file needs `backend/.env` (Compose 2.18 on this machine has no optional env files) and the index mount, and offline mode needs neither.
- **The image** installs the backend as a wheel with the runtime dependencies only.
  - The paths come from the `ANIMEVIBE_*_DIR` variables, and the wheel carries `advisor/instructions.md`.
  - The health check lives in the image, so it also covers `docker run`.
  - The image is 641 MB. Most of it is chromadb's dependencies, among them kubernetes (119 MB) and onnxruntime (78 MB), which the app does not use.
- **CI has a third job, `image`.** It builds the image, runs it offline, and checks meta, a search and the health check. Dependabot's base-image updates are tested this way.
- **Dependabot groups the AI SDK and Pydantic AI separately.** They are in different ecosystems (npm and uv), so each gets its own group in its own ecosystem. The e2e job runs the real AI SDK client against the real stream, so a mismatch fails there.
  - A release must be 7 days old before it is proposed.
  - TypeScript majors are ignored. The Python image stays on 3.12 and Node on 26.
- **Checked:**
  - The image builds, and in offline mode it runs as uid 10001 and answers meta, a filtered search and an Italian chat. It is healthy in about 30 s and stops cleanly on SIGTERM.
  - Under compose, a host index opens as uid 1000 in the read-only container, and offline mode works there too.

### Step 11, first part: the eval harness (2026-12-11)
- **The harness had no step of its own.** "Files" and "Proof" name it, and step 11 runs it, but no step in "Order of work" built it. It is built here, offline, before any credit is spent, in its own commit.
- **`make eval`** runs `backend/evals/run.py`:
  - `retrieval` runs search, mood and the judge's verdict on each result (step 1). `advisor` runs search, then the first answer and the judge's score (step 2).
  - `--build` picks the index build. The candidates come from `make ingest ARGS="--embedding-model … --no-swap"`.
  - `--cases` picks a subset of cases, `--popularity` sets the default slider (C-8), and `--chat-model` and `--judge-model` override the models.
  - `--offline` is a free dry run: the invented catalog, the local embedder, the scripted advisor and a stand-in judge. The tests use it.
- **`golden.yaml`** uses pydantic-evals' dataset format and holds the 19 cases of spec §10.2. The expected moods are mine, for the owner to confirm:
  - The romcom, the fantasy adventure and the absurd comedy are lighthearted. The tear-jerker is romantic.
  - The heist and "like Your Name" are neutral, because they name no feeling.
  - Sports is epic, summer is melancholic, horror is dark and food is cozy.
- **The judge** is `anthropic/claude-sonnet-5.5` (`ANIMEVIBE_JUDGE_MODEL`), through OpenRouter, at temperature 0 with `data_collection: deny`. Its instructions are versioned `judge-v1`. Each case costs one call for relevance (a verdict per result) and, in step 2, one call per answer (a score from 1 to 5, the language, and titles named without a link, as C-11 asks).
- **Where the output goes:**
  - Metrics, gates and per-case numbers go to `evals/results/`: uids, booleans and numbers, with no MyAnimeList text. A test checks this.
  - Full pages, answers and judge notes go to `evals/runs/`, which git ignores.
  - Each run records what it spent.
- **Latency.** Cases run one at a time after a warm-up search, as one person would search. The first token is timed from the start of the search.
- **τ calibration.** For each case the run keeps the closest prototype's similarity for each mood. It then reports the accuracy for τ from 0.20 to 0.70 and margins from 0 to 0.05, with every τ that does best. Changing `THRESHOLD` waits for the owner.
- **Gates that a run cannot measure show n/a.** This happens on a subset of cases, or when the provider reports no cost.
- **Config.** pytest's `pythonpath` includes `backend/`, so the tests can import the evals. Ruff's `src` includes `.`, so `evals` sorts as first-party.

### Owner decision: free NVIDIA models (2026-12-12)
- **The owner set the default models** to `nvidia/nemotron-3-ultra-550b-a55b:free` for the advisor and `nvidia/nemotron-3.5-embed-8b:free` for search, in place of the spec's Gemini models. The C-1 and C-2 comparisons are not run.
- **What their specs say.** Sources: OpenRouter's models and endpoints API, NVIDIA's API reference, the Hugging Face card and the technical report.
  - **Nemotron 3 Ultra:** a hybrid Mamba-Transformer MoE, 550B parameters with 55B active.
    - The free variant runs only on NVIDIA: 1M tokens of context, up to 65,536 out, no prompt caching.
    - It accepts `reasoning`, `reasoning_effort`, `temperature`, `top_p`, `max_tokens`, `seed` and tools.
    - Reasoning is on by default (effort `high`); `none` turns it off.
    - The model card samples at temperature 1.0 and top_p 0.95 with reasoning on and off. NVIDIA advises against changing both.
    - Italian is one of its ten languages.
  - **Nemotron 3.5 Embed 8B:** only the free variant exists, and only NVIDIA serves it.
    - 4,096 dimensions, L2-normalized. OpenRouter allows 32,768 tokens per input; NVIDIA's API says 10,240 and cuts the end.
    - It was trained with `query: ` and `passage: ` prefixes. NVIDIA's API adds them from `input_type` and calls it required.
    - OpenRouter forwards `input_type`, sending `document` as `passage`. It offers no `dimensions`.
- **C-13 is flagged.** The only provider of both free endpoints, NVIDIA under its API Trial terms, keeps prompts and may train on them. On the chat endpoint OpenRouter may too.
  - With `data_collection: "deny"`, OpenRouter answers 404 "No endpoints found matching your data policy (Free model training)".
  - So the new setting `ANIMEVIBE_DATA_COLLECTION`, when unset, sends `allow` to free models and `deny` to paid ones (the judge included). Setting it to `deny` with a free model stops the server at startup.
  - For free models this departs from NFR-4, as a consequence of the owner's choice.
- **Settings.**
  - Advisor: reasoning `none`. A per-model table in `advisor/agent.py` gives Nemotron temperature 1.0 and top_p 0.95; other models keep the spec's 0.4. Instruction caching stays on: Pydantic AI applies it only on Anthropic and Gemini routes.
  - Embeddings: template `nemotron-v1`, plain text plus `input_type`.
  - Templates and sampling look a model up without its variant suffix, so `…:free` and `…` share them.
- **OpenRouter's free-tier limits:** 20 requests a minute to a free model, and 50 free requests a day, or 1,000 once $10 of credits have been bought (this account has 1,000).
  - The embedder starts requests to a free model 3 s apart.
  - It waits up to 65 s for each, because OpenRouter gives up after 60 s.
- **Pydantic AI drops a zero cost.** It leaves `cost` out of the provider details when it is 0, so a free answer logged its cost as unknown. `reported_cost` reads usage without a cost as $0, for the log line and the evals.
- **Measured on 2026-12-12**, with invented texts only (the fixture catalog, no MyAnimeList data):
  - **Both models:** with `data_collection: "deny"`, the answer is 404 "No endpoints found matching your data policy (Free model training)".
  - **Chat**, direct and through the app's agent:
    - Reasoning `none` gave 0 reasoning tokens. The first token came in 1.0 to 1.1 s.
    - A first answer of 224 tokens took 4.8 s. It was in Italian and cited two panels, with no grounding violation. It cost $0.
  - **Embeddings:**
    - The vectors have 4,096 dimensions and length 1.
    - `query` and `document` give different vectors for the same text (cosine 0.83) and different token counts (13 and 14), so `input_type` reaches NVIDIA.
    - In the probes, 5 of 8 requests ended with a 504 after 60 s. The other 3 took 41 to 59 s.
    - Through the app, the fixture index (2 requests, 2,799 tokens) took 107 s. One search took 134 s, with at least one retry, and found the right mood (cozy 0.51, then lighthearted 0.31).
  - **So with this embedding endpoint NFR-1 fails** (panels within 2 s). At this speed a full ingest of about 120 batches would take half an hour or more, with retries.
- **Still open (step 11):** the full ingest, the evals and τ. They wait for the owner. The models cost nothing, but the judge does.

### Owner decision: the free Nemotron Embed 1B (2026-12-12)
- **After the 8B's measurements, the owner switched search to `nvidia/nemotron-3.5-embed-1b:free`.**
- **What its specs say.** Sources: NVIDIA's API reference and model overview, the technical report, and OpenRouter's endpoints API.
  - It is distilled from the 8B, with a 1.14B-parameter text model. Its vectors have 2,048 dimensions and are L2-normalized.
  - NVIDIA's API takes up to 10,240 tokens per input and cuts the end. OpenRouter lists 32,768.
  - It uses the same `query: ` and `passage: ` prefixes, which NVIDIA adds from `input_type`.
  - Only NVIDIA serves the free variant, with the same data policy as the 8B. A paid variant runs on DeepInfra at $0.015 per million tokens, with no training or retention.
  - NVIDIA's ViDoRe V3 text score (NDCG@10) is 57.80, against 60.65 for the 8B.
- **Same template:** the 1B and the 8B share the `NEMOTRON` template (`nemotron-v1`).
- **Checked live, with invented texts:**
  - `input_type` reaches NVIDIA: `query` and `document` give different vectors (cosine 0.87) and different token counts (13 and 14).
  - Without `input_type`, NVIDIA embeds a query: the vector is identical to `query`'s. A `query: ` prefix of our own is doubled (15 tokens), so the text stays plain.
  - A request takes 0.2 to 0.6 s. The fixture index (2 requests) took 4.1 s.
  - One search's embedding took 2.1 s. Most of that was the pacer, because the search came less than 3 s after the index build. The mood was right (cozy 0.49, then lighthearted 0.31).
  - The advisor gave its first token in 1.4 s and a whole answer in 6.1 s, citing two panels with no grounding violation.
  - At the same time the free 8B endpoint was down: OpenRouter status −5, with 3% uptime over 30 minutes.
- **`FREE_TIMEOUT_S` (65 s) still applies to every free model.** It only matters when a free endpoint queues.

### Judge settings (2026-12-12)
- **Checked against OpenRouter's data for Sonnet 5.5, the default judge, before step 11 spends anything:**
  - Its reasoning cannot be turned off on OpenRouter, and its effort defaults to high. Reasoning counts against `max_tokens`, so the old 2,000 could leave no room for the ten verdicts (about 400 tokens).
  - None of its five providers takes `temperature`: OpenRouter drops the 0, so its verdicts can vary between runs.
  - It rejects a forced `tool_choice`. Pydantic AI 2.80 already falls back to `auto` for the output tool.
- **So the judge now asks for low effort and allows 8,000 output tokens.** `temperature` 0 stays for judges that take it.
- **Cost at today's prices,** for both runs: 38 calls and about 85,000 input tokens, with reasoning billed as output.
  - With Sonnet 5.5 ($2 in, $10 out per million tokens): about $0.50–0.70. The spec estimated $1–2 a run.
  - Claude Haiku 5.5 ($0.10 / $0.50) or DeepSeek V4.1 Flash 1017 ($0.15 / $0.60 list, $0.02–0.30 in on other providers) would cost a few cents.
- **The owner asked about DeepSeek V4.1 Flash 1017 as the judge.** The choice is still open.

### Owner decision: Claude Haiku 5.5 as the judge (2026-12-12)
- **The owner chose `anthropic/claude-haiku-5.5`** ($0.10 / $0.50 per million tokens). It was weighed against Sonnet 5.5 ($2 / $10) and DeepSeek V4.1 Flash 1017.
- **Against DeepSeek:**
  - It costs about the same.
  - Its Artificial Analysis index is lower: 32 against Haiku's 37, as OpenRouter reports it.
  - Over 40 providers serve it, most at fp4 or fp8, and OpenRouter picks among them by price on every call.
  - Haiku runs the same weights on all five of its providers, and none of them trains on prompts.
- **Haiku is not of the advisor's family** (Nemotron), so it does not grade its own kind. It is weaker than Sonnet (index 55), so its verdicts on borderline cases are less reliable. Read the gates' margins with that in mind.
- **Settings unchanged:**
  - low reasoning effort (Haiku would default to medium);
  - 8,000 output tokens;
  - `data_collection: deny`.
  
  Its providers take no temperature either.
- **Estimated judge spend for step 11:** $0.02–0.04 for one retrieval and one advisor run, and under $0.15 with every extra run.

### Step 11: the answer judge reads the advisor's catalog (2026-12-12)
- **A test on two cases exposed the bug.** The answer judge scored the two answers 1 and 2, and called the episode counts, the years and a reviewer's words invented.
  - The judge saw only each synopsis's 600-character excerpt.
  - The advisor reads the catalog block: the synopsis to 900 characters, three reviews, the year, the episodes and the score.
  - Spec §10.2 judges explanations as "based on synopsis or reviews".
- **The judge now gets the advisor's own `catalog_block`, and its rubric says so.**
  - A fact is supported when the entry's attributes, synopsis or reviews state it or plainly imply it, judged against the catalog alone.
  - The version is now `judge-v2`.
  - The relevance judge is unchanged: it sees what the page shows.
- **The same two cases, retested, scored 3 and 2.** Both notes hold up against the index:
  - One answer adds a content warning and a remark on pace that the catalog does not support.
  - The other quotes "immensely relaxing" for Shirokuma Cafe. The phrase comes from a review of Binchou-tan, another title on the page.

### Step 11: the warm-up and the free tier's pacer (2026-12-12)
- **The first full retrieval run failed the p95 gate on one search.**
  - Every search took 226–455 ms except the first case's, which took 2,636 ms.
  - With 19 cases, the nearest-rank p95 is the slowest search, so that one search failed the gate.
- **The harness itself caused it.**
  - Its warm-up search had just used the free tier's turn, so the first case waited out the pacer's 3 s spacing.
  - A fresh process's first search, measured on its own, took 477 ms.
- **The harness now waits out the pacer after the warm-up.** It uses `Pacer.settle`, which waits without taking a turn.

### Step 11: live run and evals (2026-12-12)
- **Ingest with the free Nemotron Embed 1B:**
  - 7,543 titles, 5,062 of them with reviews, as spec §3.2 counts.
  - 1,224,750 tokens, $0.
  - 7 min 26 s with the download, peak memory 646 MB.
  - The index takes 154 MB, the Kaggle files 666 MB.
- **Candidate build with `qwen/qwen3-embedding-8b`** (`--no-swap`, kept in `data/index/builds/`):
  - 1,191,291 tokens, $0.013.
  - 3 min 23 s, peak memory 1.04 GB.
  - 4,096 dimensions.
- **Checks already done:** the free endpoints' `data_collection` and vector sizes were checked live before (see the owner decisions above), so no `--limit 50` builds were made.
- **Retrieval, 19 cases, judged by Haiku 5.5 (`judge-v2`):**

  | Embedder, slider default | precision@10 (≥ 0.70) | language stability | notebook parity (≥ 3) | mood accuracy | search p95 (≤ 2,000 ms) |
  |---|---|---|---|---|---|
  | Nemotron 1B free, +0.6 | 0.558 | 0.733 | 3 | 0.947 | 379 |
  | Nemotron 1B free, +0.3 | 0.663 | 0.700 | 2 | 0.947 | 998 |
  | Nemotron 1B free, 0 | 0.684 | 0.750 | 3 | 0.947 | 407 |
  | Qwen3 8B, +0.6 | 0.721 | 0.733 | 2 | 0.947 | 8,171 |
  | Qwen3 8B, 0 | 0.742 | 0.650 | 2 | 1.000 | 3,010 |

  - Lowering the slider helps both embedders (C-8).
  - The two tear-jerker cases (a romance across social classes) stay at 0.1–0.4 everywhere: the pages hold romances without the class divide.
  - "like Your Name" names a title without describing it, so the vector search finds noise: 0.1 with the 1B, 0.4–0.5 with Qwen.
  - Qwen's latency varies by provider: a median of 0.7–2 s, with a slowest search of 3–8 s.
- **τ calibration (1B):** 0.30 classifies 18 of 19 moods; `sports` falls to neutral. Any τ from 0.20 to 0.24 classifies all 19.
- **Advisor, 19 cases on the 1B index:**

  | Chat model | explanations (≥ 4) | picks (≥ 1) | grounding | language | first token p95 (≤ 3,000 ms) | cost per answer |
  |---|---|---|---|---|---|---|
  | Nemotron 3 Ultra free, `advisor-v1` | 2.26 | 0.947 | 1 | 1 | 1,832 | $0 |
  | the same, stricter prompt draft (not committed) | 2.33 | 0.944 | 1 | 1 | 2,437 | $0 |
  | GPT-5.6 Luna, `advisor-v1` | 3.79 | 1 | 1 | 1 | 1,671 | $0.0016 |
  | GPT-6 Luna, `advisor-v1` | 4.05 | 0.947 | 1 | 1 | 1,607 | $0.0007 |

  - **Nemotron:** 15 of 19 answers state something their catalog entry does not.
    - Some details come from the model's own knowledge: runtimes, studios, composers, content warnings.
    - Some review quotes are carried over from another title.
    - Telling it not to, in the prompt draft, changed nothing. One case failed with a 502 from NVIDIA.
  - **Luna:** scores 4 on 15 cases. It loses points where the page holds only one fitting title (the two tear-jerkers) and on "like Your Name".
  - **GPT-6 Luna** (asked for by the owner as `openai/gpt-6-luna-decisions`):
    - That slug is a Decisions model: it serves OpenRouter's alpha `/api/alpha/decisions` (typed answers with their probabilities, no text), and `chat/completions` answers it with a 400. It cannot write the advisor's answer, so GPT-6 Luna, the model it serves, was evaluated instead.
    - 6 cases score 5, 9 score 4. The Italian tear-jerker recommends only the one title on its page that fits, without saying that nothing else does: picks fails there. The English twin adds a second pick outside the request and scores 2.
    - Reasoning `none` holds: the billed output tokens are the visible ones.
    - The first answer pays the cache-write price on its input ($0.125 per million tokens instead of $0.10). A later request with the same page reads the cache at $0.01: the two cases repeated from a trial run cost $0.00014–0.00018.
    - Pydantic AI warns that it drops `temperature`: it reads reasoning as on, because the setting is OpenRouter's and not `openai_reasoning_effort`. The model takes no temperature anyway.
- **The judge varies between runs.**
  - Identical pages scored 0.589 and 0.558.
  - Two runs disagreed on whether one entry mentions an age gap.
  - So read differences under about 0.04 as noise.
- **Spend today:** $0.22 by OpenRouter's count.
  - The judge took about $0.16, the Qwen ingest $0.013, GPT-5.6 Luna's answers $0.03 and GPT-6 Luna's $0.015.
  - Free requests: 458 of the 1,000 a day.
- **Open for the owner:**
  - the embedder (C-1) and the chat model (C-2);
  - the slider default (C-8) and τ;
  - the golden set's expected moods.

  No default changes before that.

### Owner decision: GPT-6 Luna, slider 0, τ 0.22 (2026-12-12)
- **Models:** `openai/gpt-6-luna` for the advisor (C-2); the free Nemotron Embed 1B stays for search (C-1).
  - `advisor/agent.py` sends GPT-6 Luna no temperature: `Sampling.temperature` can now be None. Pydantic AI already dropped it, so the requests do not change; its warning goes.
- **Slider default 0** (C-8), where FR-4 said +0.60.
  - `ranking.DEFAULT_POPULARITY` holds it for the API schema and the evals; `ranking.NOTEBOOK_POPULARITY` keeps +0.6.
  - The frontend sends 0 by default. The slider's hint still says that +0.60 reproduces the notebook.
  - At 0, the e2e main flow's page has a different second title (invented, like all fixtures), so the scripted advisor picks that one.
- **Notebook parity stays at +0.6** (§10.2).
  - A retrieval run searches each case again at +0.6 when its own slider differs (`RetrievalOutput.notebook_uids`). The query's embedding comes from the cache.
  - In the table above, the +0.3 and 0 rows measured parity at their own slider.
- **τ 0.22** (`moods.THRESHOLD`), the middle of 0.20–0.24.
  - Sports, which must get its mood, peaks at 0.247. The two cases that must stay neutral are kept there by the margin: their two best moods are 0.001 and 0.013 apart. "like Your Name" also falls under τ, at 0.217.
  - Offline moods do not change: the Italian example's best similarity is 0.167.
- **Retrieval on the new defaults:** precision@10 0.674 (the gate is 0.70), language stability 0.75, notebook parity 3 at +0.6, mood accuracy 1.0 (19 of 19), search p95 434 ms.
- **Advisor (GPT-6 Luna, `advisor-v1`), two runs at each slider:**

  | Slider | explanations (≥ 4) | picks (≥ 1) | first token p95 (≤ 3,000 ms) | cost per answer |
  |---|---|---|---|---|
  | 0, first run | 3.63 | 0.947 | 1,570 | $0.0007 |
  | 0, again on the same pages | 4.00 | 1 | 2,413 | $0.0001 (cache) |
  | +0.6, the run above | 4.05 | 0.947 | 1,607 | $0.0007 |
  | +0.6, again | 4.05 | 0.895 | 1,882 | $0.0007 |

  - Grounding and language are 1 in every run.
  - On the same pages no answer came back word for word, and the cited titles matched in 8 of 19 cases. So one run's mean moves by up to 0.4.
  - At 0 the pages hold less known titles: 23 of 190 have no review (11 at +0.6), and their synopses average 642 characters (789). That may explain part of the gap.
  - Picks fails only on the two tear-jerkers, in 4 of 8 answers: the model recommends the one title on the page that fits. The judge scored those single picks from 3 to 5.
  - One answer at 0 repeated its three picks twice; picks still counts three titles.
- **Spend today:** $0.32 by OpenRouter's count, $0.10 of it for these four runs. Free requests: 593 of 1,000.

### Step 12: handover (2026-12-12)
- **The notebook moved to `notebook/`**, at the owner's request, with the repository's first README next to it. Both are byte for byte as on `main`.
  - `protect-paths.py` now blocks edits to the whole folder, and CLAUDE.md points there.
  - intent.md's Source line still names the old path.
- **The README was rewritten** on the outline of another of the owner's projects: what it does, models, data, how it works, requirements, setup, run, configuration, development, known limitations and licence.
  - Two screenshots from `make e2e` (offline mode, invented catalog), reduced to 256 colours, are in `docs/screenshots/`.
- **No licence yet.** The README says so; the choice is the owner's.
- **Checked:**
  - `make check`, and `make e2e` with 47 passed.
  - The image builds again. Offline it answers meta, a search and a streamed Italian answer that cites two panels.
  - Under `docker compose up --build`, with the real index and models:
    - 7,543 titles;
    - a search in 1.0 s (0.96 s of it the embedding), with the right mood;
    - the answer's first token in 0.96 s, citing three panels;
    - no query text in the logs.
- **Code review** (`/code-review` at level high, on the whole branch). REVIEW.md is not on `main` yet, so the reviewer used its default rules. Three findings:
  - *Important, fixed:* a prune could delete a build that a running server or eval run still had open, once `current` had moved on twice since it started, or once after a `--no-swap` build.
    - Whoever opens a build now holds a shared `flock` on its `.in-use` file until it closes it or exits. The prune deletes an old build only when it can lock that file for itself.
    - `test_a_build_still_open_is_not_pruned` fails on the old code.
  - *Important, fixed:* if `/api/meta` failed while the page loaded (the server still starting), follow-ups stayed off until a reload, because the missing limit read as no questions left.
    - The empty page's error now offers "Try again", a search that succeeds asks for meta again, and the ask form shows no count until meta arrives.
    - Two new Vitest cases fail on the old code.
  - *Nit, not fixed:* the server answers any Host header, so a DNS-rebinding page could call `/api/chat` on the owner's key. An allow-list of hosts (127.0.0.1, localhost) would close it, but its error needs a place among the codes of spec §6. Left for a follow-up change.
- **Verifier** (offline, on 99f9ec6): `make check` and `make e2e` passed, and about 100 HTTP checks of the Proof items and the neighbouring flows found three things:
  - *Fixed:* with a built frontend, a wrong method on `/api/search` or `/api/chat` got the static files' 404, or a 405 with `Allow: GET, HEAD`, instead of 405 `method_not_allowed` with `Allow: POST`.
    - The tests never built a frontend, so they missed it.
    - The frontend is now mounted on everything but `/api`. `test_a_built_frontend_leaves_the_api_errors_alone` fails on the old code.
  - *Recorded here:* besides the chunks spec §6 lists, the stream carries `start-step`, `message-metadata` and `finish-step`. The AI SDK client expects them, and the contract test in `test_chat.py` pins the sequence.
  - *Fixed in the README:* a full ingest makes about 120 requests to the free embedder, more than the 50 free requests a day that OpenRouter allows before $10 of credits are bought.

# Vibe Search

Find anime by feeling: describe what you feel like watching, get ten titles laid out as a manga
page and an advisor that explains its picks.

You type a mood, a vibe or a comparison, such as "something melancholic and beautiful like Your
Name", in English, Italian or another language. Search ranks the 7,543 anime of a MyAnimeList
dataset by meaning, score and popularity, and shows ten of them as manga panels. An advisor
recommends two or three of the panels, says why from their synopses and reviews, and answers
follow-up questions. Search is code; only the advisor is a language model. Both reach their models
through [OpenRouter](https://openrouter.ai), and the posters load from MyAnimeList's image server.

> **Early stage.** A personal project, tested on one Linux machine. The catalog stops in 2020, the
> advisor is a low-cost model, and the evals still miss some of their targets (see
> [Known limitations](#known-limitations)): check its picks against the panels.

Built from a Kaggle notebook for the
[Gen AI Intensive Course Capstone 2025Q1](https://www.kaggle.com/competitions/gen-ai-intensive-course-capstone-2025q1),
kept in [`notebook/`](notebook/) with the repository's first README. The app reimplements its
pipeline with current libraries. The UI is in English; the advisor answers in the language of the
question.

**Try it** at <https://vibe-search-nine.vercel.app>, a public demo on free models with a few
limits (see [Public demo](#public-demo)). The screenshots show offline mode, with the invented
catalog that the tests use.

![Results for a cozy query: the advisor's balloon recommends two titles, stamped PICK on the panels below](docs/screenshots/results.png)

![The dark theme, with follow-up questions in English and Italian](docs/screenshots/follow-up.png)

## What it does

- **Search by feeling.** Up to 500 characters, or one of the example vibes. Each panel shows the
  poster, year, episodes, score, popularity rank, genres, the start of the synopsis and a link to
  MyAnimeList.
- **Filters.** Genres (every selected genre must match), a range of years and a minimum score.
- **Popularity slider.** From hidden gems (−1) to mainstream (+1). At the default, 0, popularity
  is ignored and titles are ranked by how well they match and by score; +0.60 reproduces the
  notebook's weights.
- **Mood.** The page takes the mood of the query (cozy, melancholic, epic, romantic, dark or
  lighthearted), which sets its colours and its sound effect. A query that fits none clearly stays
  neutral.
- **Advisor.** Its answer streams into a speech balloon. Each recommended title links to its panel,
  which gets a PICK stamp. An answer can be stopped and asked again. Links to anything that is not
  on the page are shown as plain text.
- **Follow-ups.** Up to eight questions about the same panels. A new search starts a new chat.
- **Offline mode.** With `ANIMEVIBE_OFFLINE=1` the app serves 24 invented titles with a local
  embedder and a scripted advisor: no key, no dataset, no network.
- **Light and dark themes**, keyboard use and reduced motion, checked against WCAG 2.1 AA with axe.

## Models

| Role | Model | Cost |
|---|---|---|
| Advisor: answers and follow-ups | `openai/gpt-6-luna`, reasoning off | About $0.0007 an answer |
| Search: the index and each query (embeddings) | `nvidia/nemotron-3.5-embed-1b:free`, 2,048 dimensions | Free |
| Judge, for `make eval` only | `anthropic/claude-haiku-5.5` | About $0.01–0.02 a run |

A follow-up about the same page costs less than a first answer, as the page's catalog comes from
the provider's cache. In the evals of 2026-12-12, GPT-6 Luna explained its picks best of the
models tried: 3.6 to 4.05 out of 5 over four runs, against 2.26 for NVIDIA's free
`nvidia/nemotron-3-ultra-550b-a55b:free`, which often adds details that are not in the catalog.

Override the models with `ANIMEVIBE_CHAT_MODEL` and `ANIMEVIBE_EMBEDDING_MODEL`; a new embedding
model needs a new `make ingest`. Free variants (`…:free`) cost nothing, but:

- **Privacy.** Their only provider, NVIDIA, keeps prompts and may train on them, so they work only
  if requests allow data collection. The app sends `data_collection: "allow"` to free models and
  `"deny"` to paid ones. To keep "deny" everywhere, set `ANIMEVIBE_DATA_COLLECTION=deny` and choose
  a paid embedding model: with a free one the server refuses to start.
- **Limits.** OpenRouter allows 20 requests a minute to a free model, and 50 free requests a day
  (1,000 once you have bought $10 of credits). The app spaces its embedding requests 3 s apart.
  A full ingest makes about 120, so below $10 of credits choose a paid embedding model:
  `qwen/qwen3-embedding-8b` built the whole index for $0.013.
- **Speed.** On 2026-12-12 the free 1B embedder answered in under a second. The free 8B embedder
  (`nvidia/nemotron-3.5-embed-8b:free`) took 40 to 60 s a request, and more than half of its
  requests timed out after 60 s.

## Data

- **Source:** the Kaggle dataset
  [marlesson/myanimelist-dataset-animes-profiles-reviews](https://www.kaggle.com/datasets/marlesson/myanimelist-dataset-animes-profiles-reviews),
  version 1: MyAnimeList titles, synopses, scores, popularity and reviews, scraped in 2020.
- **Licence:** the dataset page states none. The dataset, the index and any MyAnimeList text stay
  out of git; the tests use invented titles.
- **Posters** load from MyAnimeList's image server with their 2020 addresses. Some are gone, and a
  drawn placeholder shows instead. The image server sees your IP address.
- Titles in the Hentai, Yaoi and Yuri genres are left out, as in the notebook, and so are titles
  whose synopsis is shorter than 250 characters.

## How it works

- **Backend:** Python 3.12, FastAPI, Chroma embedded in the server (one folder on disk), and
  Pydantic AI for the advisor.
- **Frontend:** React and Vite, with the AI SDK for the streamed chat, served by the backend from
  `frontend/dist`.
- **Ingest:** `make ingest` downloads the dataset, cleans the synopses and reviews, keeps three
  reviews per title (the highest-, median- and lowest-scored, cut to 350 characters), embeds each
  title and writes a new index build. The `current` link moves to a build only once it is complete,
  and the two newest builds are kept.
- **Search:** the query is embedded, Chroma returns the 100 closest titles that pass the filters,
  and they are re-ranked by similarity, score and popularity, weighted by the slider. The top ten
  come back with the page's mood: the mood whose descriptions are closest to the query, when they
  are close enough.
- **Advisor:** the ten titles, with their synopses and review snippets, go to the model as a
  catalog that it is told to treat as data, not instructions. The answer streams in the AI SDK's
  message format, and the server logs any citation of a title that is not on the page.
- **Safety:** the key stays on the server, every response carries a strict Content Security
  Policy, requests over 64 KB are refused, errors reach the browser as codes and never as provider
  text, and the logs never hold the query or the messages.

## Requirements

- [uv](https://docs.astral.sh/uv/), which installs Python 3.12 when it is missing.
- Node 26. The repo pins it in `.nvmrc`; with [nvm](https://github.com/nvm-sh/nvm) run
  `nvm install` in the repo root. The Makefile puts nvm's Node 26 first on `PATH`.
- An [OpenRouter](https://openrouter.ai) key with credit. The advisor costs about $0.0007 an
  answer and the default embedder nothing, but `make ingest` makes about 120 free requests, and
  OpenRouter allows 50 a day until you have bought $10 of credits (see [Models](#models)).
- Kaggle credentials in `~/.kaggle/kaggle.json`, to download the dataset.
- About 1 GB of disk: 666 MB for the dataset and 154 MB for each index build.
- Docker, optional. Google Chrome, only for the end-to-end tests (CI uses Playwright's Chromium).

Only Linux has been tried.

## Setup

```bash
# 1. Install the backend and the frontend from the lockfiles.
make setup

# 2. Put your OpenRouter key in backend/.env, after OPENROUTER_API_KEY=.
cp backend/env.example backend/.env

# 3. Download the dataset and build the search index in data/index. With the default free
#    embedder it costs nothing and takes about 7 minutes, most of them for 120 or so requests
#    at 20 a minute.
make ingest
```

A second `make ingest` does nothing unless the data, the model or the templates changed.

## Run

```bash
make run
```

Open <http://127.0.0.1:8000>, describe what you feel like watching or pick an example, then ask
follow-up questions under the panels. The server listens on the local machine only.

To try it without a key or the dataset:

```bash
ANIMEVIBE_OFFLINE=1 make run
```

### With Docker

After steps 2 and 3 of the setup, run `docker compose up --build` and open
<http://127.0.0.1:8000>. The index is mounted from `data/index`, and the server runs as user
1000:1000; set `APP_UID` and `APP_GID` if your user has other ids (`id -u`, `id -g`).

Offline, with no key and no dataset:

```bash
docker build -t animevibe:local .
docker run --rm -e ANIMEVIBE_OFFLINE=1 -p 127.0.0.1:8000:8000 animevibe:local
```

### Configuration

Settings come from the environment or from `backend/.env`.

| Variable | Default | Meaning |
|---|---|---|
| `OPENROUTER_API_KEY` | none | The key; required unless offline |
| `ANIMEVIBE_CHAT_MODEL` | `openai/gpt-6-luna` | The advisor |
| `ANIMEVIBE_EMBEDDING_MODEL` | `nvidia/nemotron-3.5-embed-1b:free` | Search; a new one needs a new `make ingest` |
| `ANIMEVIBE_JUDGE_MODEL` | `anthropic/claude-haiku-5.5` | The judge of `make eval` |
| `ANIMEVIBE_DATA_COLLECTION` | unset | OpenRouter's data policy; unset sends `deny` to paid models and `allow` to free ones |
| `ANIMEVIBE_OFFLINE` | off | Invented catalog, local embedder and scripted advisor: no key, no network |
| `ANIMEVIBE_DATA_DIR` | `data` | Where the dataset (`kaggle/`) and the index (`index/`) are kept |
| `ANIMEVIBE_LOG_LEVEL` | `INFO` | The level of the JSON logs |

`make run PORT=8080` changes the port. The other settings are in
`backend/src/animevibe/config.py`.

## Public demo

<https://vibe-search-nine.vercel.app> runs the same app on Vercel's free Hobby plan, with the full
index, for anyone with the link. It differs from a local run in three ways:

- **Free models only.** The advisor is `nvidia/nemotron-3.5-super-vl:free` instead of GPT-6 Luna,
  so the demo costs nothing. Its provider, like the free embedder's, may keep what it receives and
  train on it, and the page says so under the search box. Now and then it writes its answer twice
  ([spec](intent/0002-vercel-demo/spec.md), section 1).
- **Shared caps.** OpenRouter allows a free model 20 requests a minute, and the account 1,000 a
  day, for all visitors together; past them, the page says that OpenRouter is rate-limiting. Each
  IP may also send 30 requests a minute to search and the advisor together: about 15 searches,
  since each one also asks the advisor.
- **Cold starts.** The first request after a quiet spell takes 6 to 10 seconds, while the function
  starts and unpacks the index.

Releases run from the owner's machine, because the index never goes through git. They need the
[Vercel CLI](https://vercel.com/docs/cli) and a built index. `make demo-link` links the deploy
folder to the project once, `make demo-preview` deploys a preview behind Vercel's login, and
`make demo-release` and `make demo-rollback` change production. On Hobby a rollback goes back one
release only, and it pins the address: later releases don't get it until `vercel promote
<deployment>`, run in `.vercel-deploy/`, undoes the rollback. The demo's key lives only in
Vercel, as `OPENROUTER_API_KEY`, with a credit limit. [`demo.py`](backend/src/animevibe/demo.py)
explains how the index is packed to fit the plan's limits.

## Development

- Dev servers: `make serve` for the API on port 8000, and `cd frontend && npm run dev` for the UI
  on <http://127.0.0.1:5173> (Vite proxies `/api` to port 8000; run `nvm use` first).
- **One command checks everything**: `make check`. It runs ruff and Biome, ty and tsc, pytest (with
  the network blocked) and Vitest, checks that the API types are up to date, and builds the
  frontend within its size budget. It needs no key.
- `make e2e` runs Playwright and axe on the app in offline mode, 1440 and 390 px wide, in light and
  dark. Screenshots go to `frontend/test-results/screens/`.
- `make types` regenerates `frontend/openapi.json` and the TypeScript client after any API change;
  `make format` applies the ruff and Biome fixes.
- **Quality check with the real models** (needs the key and the index; a run costs a few cents):

  ```bash
  make eval ARGS="retrieval"   # precision@10 by an LLM judge, English and Italian overlap, notebook parity, mood, latency
  make eval ARGS="advisor"     # grounding, two or three picks, answer language, explanation score, first token, cost
  ```

  Both score a golden set of 19 queries: the notebook's six, the same six in Italian, and seven
  more. The targets are in [`spec.md`](intent/0001-vibe-search-web-app/spec.md), section 10.2, and
  the results go to `backend/evals/results/`. Add `--offline` for a free dry run on the invented
  catalog. One run is noisy: run twice before reading a difference as real.

### Layout

| Path | Contents |
|---|---|
| `backend/` | The FastAPI app, ingest and search (`src/animevibe/`), the invented catalog (`fixtures/`), tests (`tests/`) and evals (`evals/`) |
| `frontend/` | React and Vite app (`src/`), Vitest tests (`tests/`), Playwright tests (`e2e/`) |
| `intent/0001-vibe-search-web-app/` | The intent, specification and plan the app was built from, with the build log and the eval results |
| `intent/0002-vercel-demo/` | The same for the public demo, with the advisor test |
| `notebook/` | The original Kaggle notebook and the repository's first README, kept as they were |
| `docs/screenshots/` | The screenshots above |
| `.claude/`, `.github/` | Claude Code hooks and the verifier agent; CI and Dependabot |

### How it was built

The project follows the [AI-native SDLC playbook](https://claude.com/resources/articles/the-ai-native-sdlc-playbook)
with Claude Code: intent, then spec, plan, build with tests and evals, and review. `CLAUDE.md` tells
coding agents how to work in the repo, `REVIEW.md` is the review policy, and
`.claude/agents/verifier.md` is a subagent that runs the app offline and checks a change before it
is merged. Two hooks block hand edits to the notebook, the data, generated files and lockfiles, and
any commit that holds an API key; a third asks the owner before anything changes the demo's
production deployment. CI runs `make check`, `make e2e` and an offline test of the
Docker image on every pull request.

## Known limitations

- **Quality.** On the golden set of 2026-12-12, precision@10 was 0.674 against a target of 0.70,
  and the advisor's explanation score 3.6 to 4.05 against 4.0. On the two tear-jerker queries, half
  of its answers recommend a single title where two or three are asked for. The numbers and the
  cases are in [`plan.md`](intent/0001-vibe-search-web-app/plan.md).
- **Old data.** Nothing after 2020, and some posters are gone.
- **The free embedder's privacy.** Queries go to a provider that keeps prompts and may train on
  them, unless you choose a paid embedding model (see [Models](#models)).
- **Anime only**, despite the notebook's title: the dataset has no manga.
- **No accounts.** Locally the server listens on 127.0.0.1 only; the public demo is open to anyone
  with the link, within the limits above.

## Not supported yet

Manga, titles after 2020, watch lists and accounts, posters stored locally, and a UI in languages
other than English.

## License

No licence has been chosen for this repository yet. The dependencies keep their own licences, all
permissive: FastAPI, Pydantic, Pydantic AI, React, marked and zod (MIT), uvicorn, httpx2 and numpy
(BSD-3-Clause), Chroma, the openai client, kagglehub and the AI SDK (Apache-2.0), and structlog
(MIT or Apache-2.0). The fonts, Dela Gothic One, Archivo and IBM Plex Mono from Fontsource, are
under the SIL Open Font License. The dataset states no licence and is downloaded, not shipped in
this repository (see [Data](#data)); the models run on OpenRouter under their providers' terms.

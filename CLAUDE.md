# Vibe Search

Local web app: describe what you feel like watching, get ten anime as manga panels and a streamed
advisor. Backend FastAPI + Chroma in `backend/` (Python 3.12, uv), frontend React + Vite in
`frontend/` (Node 26), models through OpenRouter. The Kaggle notebook in `notebook/`, with the repo's
first README, is the frozen reference: what to build, never how. Per-change artifacts:
`intent/<id>-<slug>/{intent,spec,plan}.md`.

## Commands (from the repo root)
- `make check`: lint, types, tests, API-types freshness, build with size budget. Offline, no key.
  Healthy output: pytest "N passed", Vitest "Tests N passed", "API types up to date", "budget ok".
- `make e2e`: build, then Playwright and axe on the app in offline mode (the installed Chrome here,
  Playwright's Chromium in CI). Healthy: "N passed". Screenshots go to `frontend/test-results/screens/`.
- `make eval ARGS="retrieval"` or `ARGS="advisor --chat-model …"`: the golden set on a real index
  (spends credits: ask first). Add `--offline` for a free dry run on the invented catalog.
- `make types`: regenerate `frontend/openapi.json` and `frontend/src/api/gen/` after any API change.
- `make setup`: install both sides from the lockfiles. `make format`: apply ruff and Biome fixes.
- `make demo-preview`: stage `.vercel-deploy/` and deploy a preview of the public demo
  (`ARGS="--env ANIMEVIBE_OFFLINE=1"` without the key). `make demo-release` and `demo-rollback`
  change production: only the owner authorizes them, and a hook asks first.

## Conventions
- Search is code, the advisor is a model: retrieval, filters, ranking and mood never call an LLM.
- Model slugs and paths come only from `animevibe/config.py` (env `ANIMEVIBE_*`); fixed limits are
  constants in the module that enforces them.
- Design tokens live only in `frontend/src/styles/theme.css`.
- API errors are `{"detail": {"code", "message"}}` with the codes of spec §6.
- Never log query or message text, or the key.

## Things Claude gets wrong
- Do not read or print `.env` files (a global hook blocks it). `backend/.env` holds `OPENROUTER_API_KEY`.
- `data/` (dataset, index) and MyAnimeList text never go in git: test fixtures are invented.
- Before adding or upgrading a dependency, check its latest stable release and deprecations.
  Python stays on 3.12. TypeScript stays on 6: openapi-ts needs the compiler API that 7 dropped.
- The default `node` on this machine is 22, too old for Vite 8: the Makefile puts nvm's Node 26 first
  on PATH, so run frontend tools through make or with that PATH.
- Generated files and lockfiles are not edited by hand (a project hook blocks it).
- Vercel promotes a project's first deployment to production even without `--prod`; Hobby allows
  one rate-limit rule; the CLI publishes firewall changes only after the owner approves. After
  `vercel rollback`, `--prod` deploys don't get the address until `vercel promote` undoes it.
- Free models (`…:free`, like the default embedder) run only on a provider that may train on
  prompts, so `Settings.data_collection_for` sends `allow` for them and `deny` for paid ones.
  OpenRouter caps them at 20 requests a minute. The free 8B embedder took up to a minute a
  request, the 1B under 1 s.
- One `make eval` run is noisy: on the same pages the advisor's explanation score moved by up to
  0.4 and precision@10 by about 0.03. Run twice before reading a difference as real.

## Verifying your work
Run `make check` before reporting a task done, and paste the tail of its output. If a test fails, fix
the code, not the test. Changes to prompts, models, ranking, templates or cleaning also need
`make eval`, which spends OpenRouter credits: ask the owner first.

## Workflow (AI-native SDLC playbook)
intent.md → spec.md → plan.md (plan mode) → branch `feat/<id>-<slug>` → `make check` → verifier agent →
`/code-review` (REVIEW.md). One commit per plan step; a departure from plan.md updates it in the same
commit. The owner merges; Claude never does.

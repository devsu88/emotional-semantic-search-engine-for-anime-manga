# Spec: public demo of Vibe Search on Vercel

Status: **accepted** with the intent: the owner said to go ahead with the deploy on 2026-12-13, so
this spec and plan.md are records, without review gates of their own. Author: Claude.
Source: intent.md (same folder). 0001's spec stays in force for everything not named here.

## 1. Advisor test (2026-12-13)
The owner asked for a quick test of the free advisor instead of `make eval`. Setup: the full index,
the local server with `ANIMEVIBE_CHAT_MODEL` set, four searches in English and Italian (cozy,
melancholic, epic, romantic) plus a follow-up, repeated.
- `google/gemma-4-26b-a4b-it:free`: 5 of 5 answers failed with `upstream_rate_limited`. OpenRouter
  reported Google AI Studio's shared pool for free use as rate-limited upstream, and still did ten
  minutes later; `gemma-4-31b-it:free` failed the same way.
- `nvidia/nemotron-3.5-super-vl:free` (the owner's choice), at its model card's text sampling
  (temperature 1.0, top_p 0.95) and with reasoning off:
  - 15 of 15 answers streamed. First text after 0.45 to 0.76 s (the ten that were timed); whole
    answer in 1.1 to 5.1 s, except the one cut at the cap below. Every cited title was on the
    page, every answer in the language of the question, cost $0.
  - The follow-up was right (the shortest of three, by episode count).
  - **Known flaw**: on the "epic" search, 2 of 7 answers repeated themselves. One was written
    twice (394 tokens instead of about 200); one repeated until the 700-token cap (9.1 s). The
    other searches: 0 of 8. The same request sent straight to OpenRouter: 0 of 4.
  - With reasoning on (effort `low`), 5 of 5 spent all 700 tokens reasoning and wrote no answer,
    so reasoning stays off.

## 2. Changes to the app
1. `advisor/agent.py`: `SAMPLING` gains `nvidia/nemotron-3.5-super-vl` at its card's text values.
   The default model stays `openai/gpt-6-luna`.
2. **Privacy notice** (frontend). Under the search box, whenever a model in `/api/meta` ends in
   `:free`: "Searches and questions go to free AI models whose providers may keep them and use
   them for training. Don't write anything personal." Plain text in the reading order, before the
   examples; no dialog, nothing to dismiss.
3. **Rate-limit message** (frontend). `apiError` turns a 429 whose body is not in the §6 shape (the
   firewall's) into the client code `too_many_requests`: "Too many requests from this connection.
   Wait a minute, then try again." Search and advisor both show it, with a retry.

## 3. On Vercel
- **Project** `vibe-search` on the owner's Hobby team, linked from the CLI only. No Git connection:
  pushes to GitHub deploy nothing.
- **Deploy folder** `.vercel-deploy/` (gitignored), assembled by `make demo-stage` from the working
  tree. It holds only:
  - `app.py`, the entrypoint: it puts `backend/src` on the import path and calls
    `animevibe.demo.vercel_app()`;
  - `backend/src/animevibe/` and `backend/fixtures/` (for an offline preview);
  - `requirements.txt`, exported from `uv.lock` without the dev, ingest and eval groups, and
    `.python-version` (3.12);
  - `index.tar.gz`: the current build, compacted with SQLite's `VACUUM` (Chroma left 43 MB of
    free pages) and compressed, with a relative `current` symlink. About 70 MB, from 154;
  - `public/`: the built frontend, served by Vercel's CDN;
  - `vercel.json`, generated: region `fra1`, `maxDuration` 90 s, `public/**` left out of the
    function, and the headers below.
- **Start of an instance** (`vercel_app`): `HOME` and the data folder move to `/tmp`, the index is
  unpacked there once (into a scratch folder, then renamed, so two processes cannot leave half an
  index), then `create_app()` as everywhere else.
- **Headers**: the app sets 0001's security headers and CSP on its own responses. `vercel.json`
  sets the same values, taken from `animevibe.api.middleware`, on every path outside `/api/`, so
  the CDN's files carry them too; files under `/assets/` (hashed names) are cached for a year.
- **Environment** (Production and Preview): `ANIMEVIBE_CHAT_MODEL=nvidia/nemotron-3.5-super-vl:free`,
  set by Claude; `OPENROUTER_API_KEY`, sensitive, entered by the owner. A preview without the key
  runs offline with `-e ANIMEVIBE_OFFLINE=1`.
- **Firewall**: two rate-limit rules per IP over 60 s, answered with 429: `/api/search` 10,
  `/api/chat` 20.

## 4. Release and rollback
- `make demo-preview`: stage, then `vercel deploy` from the folder; prints the preview URL.
- `make demo-release`: stage, then `vercel deploy --prod`.
- `make demo-rollback`: `vercel rollback` (on Hobby, back to the previous production deployment).
- **Production gate**: `.claude/hooks/production-gate.py`, a PreToolUse hook on Bash, asks the
  owner before any command that changes production: `vercel` with `--prod`, `promote`,
  `rollback` or `alias`, and the two make targets above.

## 5. Verification
- `make check` and `make e2e` green, with new tests for: packing and unpacking the index (it opens
  READY from the unpacked copy), the generated headers equal to the app's, the notice, the 429.
- An offline preview, checked with `vercel curl`: `/` and an asset with the headers, a search, a
  streamed answer, the function's size and the time of a cold start.
- Then, with the owner's key, a real preview: a search on the full index and an answer.
- Production after the owner's authorization, then a rollback and a redeploy, as a rehearsal.

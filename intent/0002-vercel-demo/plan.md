# Plan: public demo of Vibe Search on Vercel

Status: **live** at https://vibe-search-nine.vercel.app since 2026-12-13. Steps 1 to 9 done.
Author: Claude. Source: spec.md (same folder). Branch `feat/0002-vercel-demo`, one commit per step,
named `build: <step> (0002)`; `make check` green before each. A departure from this plan updates it
in the same commit.

## Steps
1. **Records**: intent accepted, spec.md, this plan.
2. **Advisor sampling**: the `SAMPLING` entry for Nemotron 3.5 Super, with its test.
3. **Frontend**: the privacy notice and the `too_many_requests` message, with Vitest tests and an
   axe check of the notice (meta mocked with free models).
4. **Packaging**: `animevibe/demo.py` (pack and unpack the index, `vercel.json`, the deploy
   folder, `vercel_app`), its tests, the Makefile targets, `.gitignore`.
5. **Production gate**: the hook and its entry in `.claude/settings.json`; checked by a blocked
   attempt.
6. **Vercel, offline**: create and link the project, set `ANIMEVIBE_CHAT_MODEL`, add the firewall
   rules, deploy an offline preview and check it (spec §5). No commit unless something changes.
7. **Owner's key**, entered by the owner in Vercel; then a real preview.
8. **Production** after the owner's authorization.
9. **Docs**: README (demo link, limits, how to release), CLAUDE.md (the targets and the gate),
   this plan's results.

## Proof
`make check`, `make e2e`, the preview checks of spec §5, the owner's look at the live demo.

## Deviations found during implementation
| Spec | Instead | Why |
|---|---|---|
| §3: the whole index packed, unpacked into `/tmp` | Only what Chroma writes is packed (its SQLite file and the moods' vectors: 22 MB, 53 MB unpacked). The titles' vectors (61 MB) ship as files in `index-vectors/` and are linked in. | The first preview failed with "No space left on device": above Vercel's standard size (469 MB here), the Python dependencies are unpacked into the same `/tmp` at start. Chroma only reads the titles' vectors; `make demo-stage` proves it by opening the packed index with them read-only. |
| §3: two rate-limit rules, 10 searches and 20 chat requests a minute | One rule: 30 requests a minute per IP to `/api/search` and `/api/chat` together | Hobby allows one active rate-limit rule. |
| §3: firewall rules set by Claude | Staged by Claude, published once the owner approved it | The CLI publishes a firewall change only after a person approves it, naming the project and a digest of its effects. |
| §4: `vercel deploy` for previews | `vercel deploy --environment preview` | The project's first deployment, made without `--prod`, went to production (below). |
| §2.2: the notice shown when `/api/meta` reports a free model | Shown until `/api/meta` reports none, and when it fails | The verifier showed a search going out before a cold `/api/meta` (10 s in production) answered; the intent wants the notice before the first search. |
| §4: the gate asks before `vercel` with `--prod`, promote, rollback or alias, and the two make targets | Also before redeploy, remove, removing the project, a production flag that is quoted or passed through make (or set before it), and the Vercel tools that pause the project, change its firewall or attack mode, or publish routes and redirects. It reads line continuations, comments, `bash -lc`, backticks and `$(...)`, and the tools' request bodies; `test_production_gate.py` holds the cases | The verifier and the code review found these ways past the gate. |
| 0001's query cache (256 query embeddings, by exact text) | Off on the demo: `vercel_app` sets `ANIMEVIBE_QUERY_CACHE=0` | The code review showed that on a server shared by strangers a cache hit (`embed` 0 ms) tells one visitor that another searched the same words. |
| §3: `maxDuration` 90 s | 300 s, Hobby's maximum | A search on a free embedder may wait 65 s a try, three tries; past the limit Vercel answers with a bare 504 instead of the app's error. |
| Intent and spec §5: the rollback rehearsed once | Not rehearsed: `make demo-rollback` has never run | The owner dropped the rehearsal on 2026-12-13. |
| Step 7: a real preview before production | Production directly, checked live | The owner asked for it. The preview with a placeholder key had already opened the real index on Vercel, and production held a broken build that a failed release could not make worse. |
| — | `vercel.json` names the `fastapi` preset; the deploy folder gets a `.vercelignore` that leaves out environment files | A project created from the CLI has no preset. `vercel link` writes a token into a `.env.local` in the folder. `make demo-stage` deletes it; the ignore file is a second guard. |

**Incident, 2026-12-13.** The first deploy of the new project, an offline check run as
`vercel deploy` without `--prod`, became the production deployment: Vercel promotes a project's
first deployment. It served the invented catalog, and its API failed (the `/tmp` problem above), at
`vibe-search-nine.vercel.app`. That address was never shared. It is the production gate's first
miss: the hook looks for production flags, and this command had none. The owner's release
replaced it the same day.

## Results
- `make check` and `make e2e` green (e2e: 51 passed, the privacy notice in 4 axe states).
- `make demo-stage`: 87.0 MB to upload; the packed index opens READY with 7,543 titles, its vectors
  read-only, and takes 52.8 MB of `/tmp`.
- Offline preview: `/` and `/assets/…` from the CDN with the CSP, `no-referrer` and `nosniff`;
  hashed assets cached for a year; `/api/meta` 200 in 6.1 s cold and 0.33 s warm, with the app's
  headers and a request id; a search in 0.2 s; an answer streamed to `[DONE]`.
- Preview in online mode with a placeholder key (no real key involved): the real index opens on
  Vercel, `/api/meta` READY with 7,543 titles and Nemotron as the advisor, 6.6 s cold and 0.37 s
  warm; a search fails cleanly, 502 `upstream_error`, as it must without a key.
- Vercel: project `vibe-search` (no Git connection), region `fra1`, `ANIMEVIBE_CHAT_MODEL` set for
  Production and Preview, the rate-limit rule live since 2026-12-13. The owner added the demo's
  `OPENROUTER_API_KEY` for Production and Preview.
- Production, 2026-12-13, after `make demo-release`:
  - `/api/meta` READY with 7,543 titles: 10.2 s for the first request after the release, 0.40 s
    after it.
  - A search in 1.8 s (10 results, mood cozy; on the server 0.5 s to embed, 0.9 s to query).
  - An answer streamed in 3.0 s to `[DONE]`, finish `stop`, citing three titles, all among the
    panels.
  - The page from the CDN with its CSP, HSTS, `no-referrer` and `nosniff`.
  - In Chrome: the free-model notice under the search box, ten panels in 0.95 s, the advisor
    done in 5.2 s with three PICK stamps, 10 posters of 10, no CSP violations, console errors
    or failed requests.
  - The rate-limit rule let 30 model requests through in the minute and answered the 31st with
    Vercel's JSON 429 (`x-vercel-mitigated: deny`); the page's tests cover that answer.
  - The logs of those ten minutes: info only, no warnings or errors.
- Verifier, 2026-12-13: `make check`, `make e2e` (51 passed), `make demo-stage` and the gate's cases
  green. Fixed after its report: the gate's gaps and the notice during a cold start (above); staging
  now refuses a folder it did not fill, which it would have emptied, and takes its paths from
  `config.py`.
- Code review, 2026-12-13 (REVIEW.md). Fixed: the gate's remaining gaps and the shared query cache
  (above); staging accepts what `vercel link` leaves on a new machine and a stage that stopped
  halfway; it refuses a partial index, and checks the index against the embedder the demo runs;
  the README now counts 30 requests a minute as about 15 searches. Not done: `make eval` for the
  free advisor, which the owner replaced with a quick test (intent, spec §1).


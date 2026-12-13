# Plan: public demo of Vibe Search on Vercel

Status: **in progress**: steps 1 to 6 done on 2026-12-13; 7 to 9 wait for the owner.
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
8. **Production** after the owner's authorization; the rollback rehearsal.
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
| — | `vercel.json` names the `fastapi` preset; the deploy folder gets a `.vercelignore` that leaves out environment files | A project created from the CLI has no preset. `vercel link` writes a token into a `.env.local` in the folder. `make demo-stage` deletes it; the ignore file is a second guard. |

**Incident, 2026-12-13.** The first deploy of the new project, an offline check run as
`vercel deploy` without `--prod`, became the production deployment: Vercel promotes a project's
first deployment. It served the invented catalog, and its API failed (the `/tmp` problem above), at
`vibe-search-nine.vercel.app`. That address was never shared. It is the production gate's first
miss: the hook looks for production flags, and this command had none. It stays as it is until the
owner's release replaces it.

## Results so far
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
  Production and Preview, the rate-limit rule live since 2026-12-13.


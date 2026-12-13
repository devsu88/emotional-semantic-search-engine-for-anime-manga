# Intent: public demo of Vibe Search on Vercel

Author: owner (product owner), drafted with Claude. Status: **accepted** on 2026-12-13, when the
owner changed the advisor and said to go ahead with the deploy ("procedi col deploy").
Date: 2026-12-13. Source: the owner's request after testing the merged app ("procediamo con il
rilascio della demo su vercel") and the answers below. Builds on 0001, whose intent left public
deployment out of scope.

## Problem
Vibe Search runs only on the owner's machine. Trying it takes a clone of the repository, an
OpenRouter key, Kaggle credentials, the 666 MB dataset and about 7 minutes of `make ingest`. The
repository is public as a companion to the Kaggle capstone, but nobody can see the app working
without that setup.

## Proposed outcome
A public demo at a `.vercel.app` address. Anyone with the link uses the same app as locally: the
full index of 7,543 titles, the same embedder and the same defaults. The advisor is a free model,
so the demo costs nothing to run (resolved 3 below). A page open to strangers also gets guardrails:
1. **Spend cap.** The demo runs on its own OpenRouter key, which the owner creates with a credit
   limit. Both models are free, so the limit only guards against a paid model being configured by
   mistake. OpenRouter's own caps on free models apply: 20 requests a minute per model and 1,000
   a day per account, shared with the owner's local use. Past them, the page says that OpenRouter
   is rate-limiting requests.
2. **Rate limit.** Vercel's firewall limits requests to the API per IP.
3. **Privacy notice.** Before the first search, the page says that searches and questions go to
   free models whose providers may keep them and train on them, and asks visitors not to write
   personal information. It appears whenever a configured model is free.
4. **Release and rollback in one command each**, run from the owner's machine. Claude may deploy
   previews; a production deploy needs the owner's authorization, and a hook enforces it.
5. **README.** It links the demo and states its limits.

## Affected users and systems
- Visitors: anyone with the link, anonymous. New in this change.
- The owner: authorizes releases, owns the demo key and watches its spend.
- Vercel, on the owner's Hobby account: Functions (Python 3.12, Fluid compute) for the API, the CDN
  for the frontend, the firewall. New.
- OpenRouter, through a new key used only by the demo. The local key in `backend/.env` stays local.
- NVIDIA, the only provider of both free models: it receives visitors' searches and questions and
  may keep them.
- MyAnimeList text from the Kaggle dataset (synopses, review excerpts quoted by the advisor):
  visible to the public from now on. The dataset states no licence (0001, C-4).
- The local app (`make run`, Docker, offline mode) keeps working as it does now.

## Constraints
- **Vercel Hobby plan**: free, for personal and non-commercial use.
  - Per function: 300 s at most, 2 GB / 1 vCPU, one region, request and response bodies up to
    4.5 MB, and a 500 MB bundle for Python (5 GB with the large-functions beta).
  - Included each month: 4 h of active CPU, 360 GB-h of memory, 1 GB of Blob storage with 10 GB
    of transfer, 3 custom firewall rules, and 1M requests checked by rate limits.
  - No password protection.
- **Size.** The index takes 154 MB and the runtime Python dependencies 409 MB, together over the
  500 MB limit. Chroma's own dependencies are the bulk: onnxruntime (76 MB), kubernetes (74 MB).
  Hobby also caps a CLI deployment's source files at 100 MB.
- **Chroma writes to its files even to read them** (0001's compose file mounts the index
  read-write for this reason). A function can write only to its temporary folder.
- **Data stays out of git**: the dataset, the index and MyAnimeList text (0001, C-4). A build
  started by a push to GitHub would have no index.
- **The demo key** lives only in Vercel's environment variables, marked sensitive. The owner
  enters it: it never reaches the browser, the logs, git or Claude.
- **Same app as 0001** except the advisor model, which the demo sets in Vercel's environment
  (`ANIMEVIBE_CHAT_MODEL`): the free 1B embedder, slider at 0, mood threshold 0.22, the same
  prompts and ranking. The local default stays GPT-6 Luna. The owner asked for a quick test of
  the free advisor instead of `make eval`.
- **Logs** keep the 0001 rule on Vercel too: no query or message text, no key.
- **Security headers and CSP** of 0001 on every response, including the frontend files that
  Vercel's CDN serves.
- `make check` and `make e2e` stay green.
- **Claude acts up to the production gate** (playbook, Stage 5): previews freely, production only
  with the owner's authorization.

## Success criteria (measurable)
- At the demo's address a search returns ten panels from the full index, the answer streams, and
  follow-up questions work.
- Warm, measured end to end in a browser: panels within 2 s and the answer starting within 3 s,
  as in 0001. The first request after the function has gone idle is measured, and the README
  states it.
- When the demo key reaches its limit, the page says so in plain words, and nothing else breaks.
- Over the per-IP limit, Vercel's firewall answers 429 and the page shows a rate-limit message.
  (The firewall cannot answer in the error shape of 0001's spec §6, so the page recognises the
  status instead.)
- Every response, API or static, carries the security headers and the CSP. Checks find the key
  in no response, bundle or log.
- The privacy notice is visible before the first search, at desktop and mobile widths, and axe
  reports no serious or critical violations.
- Deploy and rollback are one command each, and the rollback is rehearsed once during this
  change.
- The first week of the demo stays within the Hobby plan's included usage.

## Out of scope
- Accounts, saved conversations, server-side sessions (0001, C-12).
- A custom domain, and paid Vercel features: password protection, more regions, larger instances.
- A paid embedder: the owner kept the free one, with a notice.
- Releases triggered by pushes to GitHub: the index is not in git, so releases run from the
  owner's machine.
- Analytics on visitors.

## Resolved during review (2026-12-13)
1. **Audience**: anyone with the link, with a rate limit, a spend cap on a dedicated key and a
   privacy notice. The owner accepts that MyAnimeList text becomes publicly visible in a
   non-commercial demo, although its dataset states no licence.
2. **Embedder**: the free NVIDIA embedder stays. The page warns visitors that their searches may
   be kept and used for training.

3. **Advisor** (owner, 2026-12-13): a free model, so the demo has no spend to cap. The owner
   proposed `google/gemma-4-26b-a4b-it:free`, which failed every request in the test: Google's
   shared pool for free use was rate-limited upstream, and still was 10 minutes later. The owner
   then chose `nvidia/nemotron-3.5-super-vl:free`, which passed the test (spec.md, "Advisor test").

## Decided at the go-ahead (Claude's recommendations; the owner can change any of them)
4. **Index**: in the function bundle, compacted and compressed to about 70 MB to fit the 100 MB
   upload, and unpacked into the function's temporary folder when an instance starts. Vercel Blob
   would allow only about 65 downloads of the index a month; a hosted vector database is a larger
   change.
5. **Deployment**: FastAPI on Vercel's Python runtime, with the frontend on the CDN. Services and
   container images are in beta.
6. **Region**: `fra1` (Frankfurt), near the owner.
7. **Rate limits** per IP: 10 searches and 20 chat requests a minute.
8. **The demo key's credit limit**: $1, never reset. The models are free, so it should stay at $0.
9. **Project name**: `vibe-search`, for `vibe-search.vercel.app` if it is free.

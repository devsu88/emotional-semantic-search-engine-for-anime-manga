# Plan: public demo of Vibe Search on Vercel

Status: **in progress**. Author: Claude. Source: spec.md (same folder). Branch
`feat/0002-vercel-demo`, one commit per step, named `build: <step> (0002)`; `make check` green
before each. A departure from this plan updates it in the same commit.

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

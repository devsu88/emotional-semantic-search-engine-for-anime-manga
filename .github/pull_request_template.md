<!-- One change per pull request, built from its artifacts in intent/<id>-<slug>/. The owner merges. -->

## Change
- Artifacts: `intent/<id>-<slug>/` (intent, spec and plan accepted in commits …, …, …)
- What it does, in two or three lines:

## Departures from plan.md
<!-- Point to the entries under "Deviations found during implementation", or write "none". -->

## Proof
- [ ] `make check`, tail pasted below (pytest "N passed", Vitest "Tests N passed", "API types up to date", "budget ok")
- [ ] `make e2e`: "N passed"; for a UI change, screenshots from `frontend/test-results/screens/`
- [ ] `make eval`, if prompts, models, ranking, templates or cleaning changed (it spends credits: the owner agrees first); metrics committed in `backend/evals/results/`
- [ ] The verifier agent's report
- [ ] The manual checks plan.md names under "Proof"

```
make check tail
```

## Safety
- [ ] No key, env file, `data/` or MyAnimeList text in the diff; test fixtures are invented
- [ ] No log line carries query or message text, or the key
- [ ] After an API change, `make types` was run and the generated files are committed
- [ ] New or upgraded dependencies are at their latest stable release, with no deprecated API in use

## Review
- `/code-review` findings addressed:
- Review rounds before merge:

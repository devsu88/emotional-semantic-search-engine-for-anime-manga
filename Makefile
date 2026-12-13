# Vibe Search. `make help` lists the targets.
SHELL := /bin/bash
.SHELLFLAGS := -eu -o pipefail -c
.DEFAULT_GOAL := help

# Node comes from nvm (version in .nvmrc). Put it first on PATH when it is installed there;
# elsewhere (CI) the node on PATH is used as it is, and `node-ok` checks it.
NODE_VERSION := $(shell cat .nvmrc)
NVM_NODE_BIN := $(HOME)/.nvm/versions/node/v$(NODE_VERSION)/bin
ifneq ($(wildcard $(NVM_NODE_BIN)/node),)
export PATH := $(NVM_NODE_BIN):$(PATH)
endif

PORT ?= 8000
# The public demo on Vercel (intent 0002): its deploy folder, and the CLI (npm install -g vercel).
DEMO_DIR := .vercel-deploy
VERCEL ?= vercel

.PHONY: help setup node-ok lint format typecheck test build types types-check check e2e ingest eval serve run \
	demo-link demo-stage demo-preview demo-release demo-rollback

help: ## List the targets
	@grep -E '^[a-z-]+:.*## ' Makefile | awk 'BEGIN {FS = ":.*## "} {printf "  %-14s %s\n", $$1, $$2}'

setup: node-ok ## Install backend and frontend dependencies from the lockfiles
	cd backend && uv sync --frozen
	cd frontend && npm ci --no-audit --no-fund

node-ok:
	@node -e 'if (Number(process.versions.node.split(".")[0]) < 26) { console.error("Node " + process.version + " is too old: run nvm install (version in .nvmrc)"); process.exit(1); }'

lint: node-ok ## Formatting and lint, both sides
	cd backend && uv run ruff format --check . && uv run ruff check .
	cd frontend && npx biome check .

format: node-ok ## Apply formatting and safe lint fixes
	cd backend && uv run ruff format . && uv run ruff check --fix .
	cd frontend && npx biome check --write .

typecheck: node-ok ## ty and tsc
	cd backend && uv run ty check
	cd frontend && npx tsc --noEmit

test: node-ok ## pytest and Vitest, offline and without a key
	cd backend && uv run pytest -q
	cd frontend && npx vitest run

build: node-ok ## Production build of the frontend, then the size budget
	cd frontend && npx vite build --logLevel warn && node scripts/check-budget.mjs

types: node-ok ## Regenerate the API types after changing the API
	cd backend && uv run python -m animevibe.api.openapi > ../frontend/openapi.json
	cd frontend && npx openapi-ts --silent --no-log-file

types-check: node-ok ## Fail if the committed API types are stale
	@tmp=$$(mktemp -d); trap 'rm -rf "$$tmp"' EXIT; \
	(cd backend && uv run python -m animevibe.api.openapi) > "$$tmp/openapi.json"; \
	(cd frontend && npx openapi-ts -i "$$tmp/openapi.json" -o "$$tmp/gen" --silent --no-log-file); \
	if diff -q "$$tmp/openapi.json" frontend/openapi.json > /dev/null \
		&& diff -rq "$$tmp/gen" frontend/src/api/gen > /dev/null; then \
		echo "API types up to date"; \
	else \
		echo "API types are stale: run make types"; exit 1; \
	fi

check: lint typecheck test types-check build ## Lint, types, unit and API tests, build: offline, no key needed

e2e: build ## Browser tests on the app in offline mode (ARGS="-g stop" etc.; screenshots in frontend/test-results/screens)
	cd frontend && npx playwright test $(ARGS)

ingest: ## Download the dataset and build the search index (needs the key; ARGS="--limit 50" etc.)
	cd backend && uv run animevibe-ingest $(ARGS)

eval: ## Score the golden set on an index: spends credits, ask the owner (ARGS="retrieval", "advisor", "… --offline")
	cd backend && uv run python -m evals.run $(ARGS)

serve: ## Start the server on 127.0.0.1:$(PORT) with the last frontend build (ANIMEVIBE_OFFLINE=1: no key)
	cd backend && uv run uvicorn animevibe.api:create_app --factory --host 127.0.0.1 --port $(PORT) --no-access-log

run: build ## Build the frontend, then serve the app on http://127.0.0.1:$(PORT)
	@$(MAKE) --no-print-directory serve

demo-link: ## Link the demo's deploy folder to its Vercel project, once per machine
	mkdir -p $(DEMO_DIR) && cd $(DEMO_DIR) && $(VERCEL) link --yes --project vibe-search

demo-stage: build ## Assemble the demo's deploy folder: code, packed index, built frontend
	cd backend && uv run python -m animevibe.demo ../$(DEMO_DIR)

demo-preview: demo-stage ## Deploy a preview of the demo (ARGS="--env ANIMEVIBE_OFFLINE=1": no key)
	cd $(DEMO_DIR) && $(VERCEL) deploy --environment preview $(ARGS)

demo-release: demo-stage ## Deploy the demo to production: the owner authorizes it
	cd $(DEMO_DIR) && $(VERCEL) deploy --prod $(ARGS)

demo-rollback: ## Put the demo's previous production deployment back: the owner authorizes it
	cd $(DEMO_DIR) && $(VERCEL) rollback $(ARGS)

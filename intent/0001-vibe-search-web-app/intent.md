# Intent: vibe-based anime search web app (from the capstone notebook)

Author: owner (product owner), drafted with Claude. Status: **accepted** by product owner on 2026-12-10.
Date: 2026-12-10. Source: `emotional-semantic-search-engine-for-anime-manga.ipynb`
(Kaggle Gen AI Intensive capstone, 2025Q1) and the brainstorming answers below.

## Problem
People look for an anime starting from a feeling, not a genre tag: "something melancholic and
beautiful like Your Name", "an epic adventure that gets me hyped". The capstone notebook answers
this with a RAG pipeline (semantic search over MyAnimeList synopses, re-ranking by similarity,
score and popularity, recommendations motivated by synopses and user reviews), but:
- it only runs on Kaggle (paths, Secrets) after a full "Run all" (~6 minutes);
- the answer is text printed in a cell: there is no interface for someone who does not read code;
- it is dated: its models are gone (`text-embedding-004` shut down on 2026-01-14,
  `gemini-2.0-flash` retired) and its stack (google-genai 1.7, ChromaDB 0.6, pandas and
  scikit-learn, f-string prompts, no tests or evals) predates current tools and practices.

## Proposed outcome
A web app on the owner's machine that looks and feels like a manga page. The user describes in
free text (English or Italian) what they feel like watching and gets:
1. ten matching anime laid out as manga panels: poster, title linking to MyAnimeList, score,
   year, episodes, genres, synopsis;
2. a recommendation of 2–3 of them, in a speech balloon, saying why each fits the request,
   grounded in the synopses and in user review excerpts, streamed while it is written;
3. controls to steer the search: genre, year and minimum-score filters, and a
   "hidden gems ↔ mainstream" slider for the weight of popularity;
4. follow-up questions about the results ("which one is the least sad?") in a chat.

The page reacts to the mood of the request (accent colour, screentone, onomatopoeia).
The notebook is the functional reference. The implementation is new, built with current
libraries, frameworks, tools and practices.

## Affected users and systems
- The owner, locally. The repository is public on GitHub as a companion to the Kaggle capstone.
- OpenRouter API (generation and embeddings), with the owner's OpenRouter API key. OpenRouter
  forwards each call to the provider of the chosen model.
- Kaggle dataset `marlesson/myanimelist-dataset-animes-profiles-reviews` (`animes.csv`,
  `reviews.csv`), downloaded with the owner's Kaggle credentials.
- The notebook stays in the repository, unchanged, as the functional reference.

## Constraints
- FastAPI backend (Python) and React frontend, served by a single container.
- Runs locally, directly or with Docker Compose. No public deployment in this change.
- Vector index: ChromaDB embedded (persistent on disk, no separate server).
- Every library, framework and tool at its current stable version when the plan is written,
  pinned in lockfiles. No deprecated APIs, no retired models, no code copied from the notebook
  by default.
- Every model call (generation and embeddings) goes through OpenRouter with one OpenRouter API
  key: no direct provider keys. Models are current ones; their IDs (OpenRouter slugs) are
  configuration.
- The OpenRouter API key stays on the server: never in the browser, in logs or in git. The
  dataset and the built index are not committed (dataset license not verified).
- Data is MyAnimeList as scraped in 2020: anime only, nothing released after 2020.
- The manga look must stay readable and accessible (WCAG 2.1 AA, reduced motion respected).
  Original artwork only: no copyrighted characters or logos.
- Each search spends OpenRouter credits (billed per token). Follow-ups spend more, because they
  resend the conversation.

## Success criteria (measurable)
- From a clean clone, one command builds the index and one starts the app (also `docker compose up`).
- The notebook's sample query "a tear-jerking romantic story between a boy and a girl from different
  social classes" returns titles close to its saved output (Hatsukoi Limited, Eikoku Koi Monogatari
  Emma, Byousoku 5 Centimeter, Tsuki ga Kirei…); the overlap threshold is set in spec.md.
- A golden set of vibe queries (the notebook's examples plus owner-approved ones) meets the
  thresholds set in spec.md. It is re-run on every change of model, prompt, ranking or indexing.
- Cards appear within 2 s of submitting; the recommendation starts streaming within 3 s (local, warm).
- Filters are always respected; moving the slider changes the order; answers only cite titles
  that were shown.
- The UI matches the approved mock (screenshots at desktop and mobile widths, light and dark) and
  automated accessibility checks report no serious or critical violations.
- `make check` (format, lint, types, tests, build) passes offline, without an API key and without
  deprecation warnings from project code.

## Out of scope
- Manga titles (the dataset has none; the manga look is only the UI style).
- Public deployment, user accounts, rate limiting, saved conversations.
- Direct provider APIs and keys (Google, OpenAI, …): every model call goes through OpenRouter.

## Resolved during review (2026-12-10)
Owner's answers during brainstorming and at the intent review:
1. App form: FastAPI + React, one container.
2. First version runs locally and with Docker.
3. Vector index: ChromaDB embedded (rather than an in-memory NumPy index).
4. MVP features: streamed answer, popularity slider, filters (genre/year/score), follow-up chat.
5. "The notebook is dated": use recent libraries, frameworks and tools and current best practices.
6. Work follows the AI-native SDLC playbook (this artifact chain).
7. UI direction: "manga page" (ink on paper, panels, speech balloons, screentones, mood-reactive
   accents), chosen over "anime neon night" and "Japanese editorial" after web research.
8. Model access: OpenRouter, with the owner's OpenRouter API key, instead of a Google (Gemini)
   API key.

## Open questions (carried into spec.md)
- Generation and embedding models: choose from OpenRouter's live model lists (Gemini or others),
  weighing quality, cost and latency. The embedding model must be one that OpenRouter's
  embeddings API serves.
- UI language: English like the repository, with answers in the language of the question?
- "Hidden gems": ignore popularity, or actively favour less popular titles?
- May a follow-up start a new search ("like the second one, but sci-fi")?
- The mood set that drives the theme, and how recommended panels get their "PICK" stamp.

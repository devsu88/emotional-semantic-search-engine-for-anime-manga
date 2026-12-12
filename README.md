# Vibe Search

Describe what you feel like watching, in any language, and get ten anime laid out as a manga page.
An advisor picks two or three of them, says why, and answers follow-up questions. This is a local
web app built from the Kaggle notebook in this repository (see [the original notebook](#the-original-notebook)).

- Search is code: the query's embedding goes through Chroma's vector search, the filters (genres,
  years, score), a popularity slider and a mood for the page. No chat model is involved.
- The advisor is a model, reached through OpenRouter. Its answer streams into a speech balloon and
  may cite only the panels on the page.

## Run the app

You need Python 3.12 with [uv](https://docs.astral.sh/uv/), Node 26 (`nvm install` reads `.nvmrc`),
an [OpenRouter](https://openrouter.ai) key and Kaggle credentials (`~/.kaggle/kaggle.json`). Docker
is optional.

1. `make setup` installs both sides from the lockfiles.
2. `cp backend/env.example backend/.env`, then put your key after `OPENROUTER_API_KEY=`.
3. `make ingest` downloads the dataset and builds the search index in `data/index`. With the
   default free embedding model it costs nothing; its 120 or so requests take about 6 minutes at
   20 a minute (see [Models](#models)). A second run does nothing unless the data, the model or the
   templates changed.
4. `make run`, then open http://127.0.0.1:8000.

To try it without a key or the dataset, `ANIMEVIBE_OFFLINE=1 make run` serves 24 invented titles
with a local embedder and a scripted advisor.

### Models

- **Advisor:** `openai/gpt-6-luna`, with reasoning off. An answer costs about $0.0007, and a
  follow-up about the same page less, as its catalog comes from the provider's cache. In the evals
  of 2026-12-12 it explained its picks best of the models tried: 3.6 to 4.05 out of 5 over four
  runs, against 2.26 for NVIDIA's free `nvidia/nemotron-3-ultra-550b-a55b:free`, which often adds
  details that are not in the catalog.
- **Search:** NVIDIA's free `nvidia/nemotron-3.5-embed-1b:free` (2,048 dimensions, queries and
  documents marked with `input_type`).

Override them with `ANIMEVIBE_CHAT_MODEL` and `ANIMEVIBE_EMBEDDING_MODEL`; a new embedding model
needs a new `make ingest`. Free variants (`…:free`) cost nothing, but:

- **Privacy.** Their only provider, NVIDIA, keeps prompts and may train on them, so they work only
  if requests allow data collection. The app sends `data_collection: "allow"` to free models and
  `"deny"` to paid ones. To keep "deny" everywhere, set `ANIMEVIBE_DATA_COLLECTION=deny` and choose
  a paid embedding model: with a free one the server refuses to start.
- **Limits.** OpenRouter allows 20 requests a minute to a free model, and 50 free requests a day
  (1,000 once you have bought $10 of credits). The app spaces its embedding requests 3 s apart.
- **Speed.** On 2026-12-12 the free 1B embedder answered in under a second. The free 8B embedder
  (`nvidia/nemotron-3.5-embed-8b:free`) took 40 to 60 s a request, and more than half of its
  requests timed out after 60 s.

### With Docker

After steps 2 and 3, run `docker compose up --build` and open http://127.0.0.1:8000. The index is
mounted from `data/index`, and the server runs as user 1000:1000; set `APP_UID` and `APP_GID` if
your user has other ids (`id -u`, `id -g`).

Offline, with no key and no dataset:

    docker build -t animevibe:local .
    docker run --rm -e ANIMEVIBE_OFFLINE=1 -p 127.0.0.1:8000:8000 animevibe:local

## The data

- **Source:** the Kaggle dataset
  [marlesson/myanimelist-dataset-animes-profiles-reviews](https://www.kaggle.com/datasets/marlesson/myanimelist-dataset-animes-profiles-reviews),
  version 1: MyAnimeList titles, synopses, scores, popularity and reviews.
- **Age:** scraped in 2020. Nothing newer is in it.
- **Licence:** the dataset page states none. The dataset, the index and any MyAnimeList text stay
  out of git; tests use invented titles.
- **Posters** load from MyAnimeList's image server with their 2020 addresses. Some are gone, and a
  drawn placeholder shows instead. The image server sees your IP address.
- Titles in the Hentai, Yaoi and Yuri genres are left out, as in the notebook.

## Development

[CLAUDE.md](CLAUDE.md) lists the commands and conventions. `make check` runs offline, without a
key, before every commit; `make e2e` runs the browser tests; `make types` follows any API change;
`make eval` spends OpenRouter credits and follows changes to prompts, models, ranking, templates
or cleaning. Each change starts as `intent/<id>-<slug>/` with `intent.md`, `spec.md` and
`plan.md`; this app is change 0001.

## The original notebook

The Kaggle notebook `emotional-semantic-search-engine-for-anime-manga.ipynb` is kept as it was: the
app reimplements its pipeline with current libraries. Its description follows.

**Gen AI Intensive Course Capstone 2025Q1: Advanced Emotional Semantic Search Engine for Anime/Manga (RAG + ChromaDB + Re-ranking)**

Link to the competion here [Gen AI Intensive Course Capstone 2025Q1](https://www.kaggle.com/competitions/gen-ai-intensive-course-capstone-2025q1)

### The Challenge
Discovering new anime or manga often goes beyond simple genre tags or keyword searches. Users frequently look for titles based on a specific feeling, atmosphere, vibe, or inspiration derived from past experiences (e.g., "something melancholic and beautiful like Your Name", "an epic adventure that gets you hyped like Gurren Lagann"). Traditional search methods struggle to capture these nuanced, emotional queries.

### Our Enhanced Solution:
A Sophisticated RAG Pipeline: This project tackles the challenge by implementing an advanced Retrieval-Augmented Generation (RAG) system specifically designed for vibe-based anime/manga discovery. The pipeline involves several key stages:
- Data Loading & Filtering: We start with datasets containing anime information (synopses, genres, scores, popularity, etc.) and user reviews. Crucially, we apply genre filtering upfront to exclude categories that might skew recommendations, ensuring a more relevant starting pool.
- Preprocessing: Text data (synopses, reviews) is cleaned and prepared for processing.
Semantic Embedding: We leverage Google's powerful text-embedding-004 model via the google-genai library to generate rich semantic embeddings for the anime synopses, capturing their underlying meaning.
- Vector Storage & Indexing: Instead of in-memory arrays, we utilize ChromaDB, a persistent vector database, to efficiently store and index the anime embeddings along with relevant metadata (title, genre, score, popularity). This allows for persistence across sessions and faster retrieval.
- Hybrid Retrieval & Re-ranking: When a user query is received:
  - A vector search is performed in ChromaDB to retrieve an initial set of k_initial candidates based on semantic similarity between the query and anime synopses.
  - A crucial re-ranking step is applied to these candidates. We calculate a combined score based on weighted factors: semantic similarity, user score (quality), and popularity rank (inverse rank, lower is better). This allows high-quality or popular relevant items to surface even if they aren't the absolute closest semantically.
- Context Augmentation: The top k re-ranked anime are then augmented with additional context: their detailed synopses and relevant user review snippets, providing qualitative insights into the perceived vibe and emotional impact.
- Motivated Generation: Finally, Google's Gemini LLM is prompted with the original user query and the rich, augmented context (re-ranked results, synopses, metadata, reviews). The LLM synthesizes this information to generate a personalized, motivated recommendation, explaining why the suggested titles might match the user's desired feeling.
- Notebook Objective: This notebook provides a comprehensive, step-by-step implementation of this advanced RAG pipeline. It covers data loading, filtering, preprocessing, embedding generation, ChromaDB integration, the hybrid retrieval/re-ranking mechanism, review augmentation, LLM-based generation, and includes a section on evaluating the system's performance.

### Key Technologies & Gen AI Capabilities Demonstrated:

- Retrieval-Augmented Generation (RAG): The core architecture.
- Semantic Embeddings: Using google-genai's text-embedding-004.
- Vector Database / Vector Search: Implementation with chromadb.
- LLM Integration: Using google-genai's gemini-2.0-flash for response generation.
- Re-ranking Algorithms: Combining semantic similarity with metadata features.
- Data Preprocessing & Filtering: Essential steps for quality results.
- Context Augmentation: Using reviews and metadata to enrich LLM input.
- Libraries: pandas, numpy, google-genai, chromadb, scikit-learn.

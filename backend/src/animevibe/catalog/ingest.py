"""`make ingest`: download → clean → embed → write a build → make it current (spec §3.4, FR-13).

    animevibe-ingest [--force] [--limit N] [--no-swap] [--embedding-model SLUG]
    animevibe-ingest --offline --index-dir DIR      the invented fixtures, embedded locally

A repeated run with the same files, model, templates and cleaning does nothing unless --force.
Everything is embedded before the build directory is created, so a batch that keeps failing
leaves no partial build behind and `current` as it was.
"""

import argparse
import asyncio
import hashlib
import json
import shutil
import sys
import time
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import ValidationError

from animevibe import embeddings, index
from animevibe.catalog import clean
from animevibe.catalog.models import Title
from animevibe.catalog.source import ANIMES_FILE, REVIEWS_FILE, read_animes, read_reviews
from animevibe.config import Settings
from animevibe.errors import AppError
from animevibe.moods import MOODS_VERSION, PROTOTYPES

DATASET_HANDLE = "marlesson/myanimelist-dataset-animes-profiles-reviews"
DATASET_VERSION = "1"
DATASET_SNAPSHOT = "MyAnimeList, 2020"
FIXTURES_DATASET = "fixtures (invented)"
FIXTURES_SNAPSHOT = "Invented catalog (offline mode)"
_CHUNK = 1 << 20


@dataclass(frozen=True, slots=True)
class Source:
    directory: Path
    dataset: str
    version: str
    snapshot: str
    """What the UI says the catalog is, e.g. "MyAnimeList, 2020"."""


@dataclass(frozen=True, slots=True)
class BuildOutcome:
    status: Literal["built", "unchanged"]
    manifest: index.Manifest
    build_dir: Path


def download(kaggle_dir: Path) -> Source:
    """Fetch the two CSV files of the pinned dataset version (cached by kagglehub in `kaggle_dir`)."""
    import kagglehub  # imported here: an ingest-only dependency that the server never loads

    handle = f"{DATASET_HANDLE}/versions/{DATASET_VERSION}"
    for name in (ANIMES_FILE, REVIEWS_FILE):
        kagglehub.dataset_download(handle, path=name, output_dir=str(kaggle_dir))
    return Source(
        directory=kaggle_dir, dataset=DATASET_HANDLE, version=DATASET_VERSION, snapshot=DATASET_SNAPSHOT
    )


def fixtures_source(directory: Path) -> Source:
    """The invented catalog of tests and offline mode."""
    return Source(directory=directory, dataset=FIXTURES_DATASET, version="1", snapshot=FIXTURES_SNAPSHOT)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def build_key(source: Source, files: dict[str, str], model: str, limit: int | None) -> str:
    parts = {
        "dataset": source.dataset,
        "version": source.version,
        "files": files,
        "model": model,
        "templates": embeddings.template_version(model),
        "cleaning": clean.CLEANING_VERSION,
        "moods": MOODS_VERSION,
        "limit": limit,
    }
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


def most_popular(titles: Sequence[Title], limit: int | None) -> list[Title]:
    """The `limit` most popular titles (all when None), in uid order."""
    if limit is None:
        return list(titles)
    chosen = sorted(titles, key=lambda title: (title.popularity_rank, title.uid))[:limit]
    return sorted(chosen, key=lambda title: title.uid)


def summarize(catalog: clean.Catalog, titles: Sequence[Title]) -> index.CatalogSummary:
    genres = Counter(genre for title in titles for genre in title.genres)
    years = [title.year for title in titles if title.year is not None]
    return index.CatalogSummary(
        titles=len(titles),
        reviews=sum(len(title.reviews) for title in titles),
        titles_with_reviews=sum(1 for title in titles if title.reviews),
        genres=[
            index.GenreCount(name=name, count=count)
            for name, count in sorted(genres.items(), key=lambda g: (-g[1], g[0]))
        ],
        year_min=min(years, default=None),
        year_max=max(years, default=None),
        skipped_titles=dict(sorted(catalog.skipped_titles.items())),
        skipped_reviews=dict(sorted(catalog.skipped_reviews.items())),
    )


async def build_index(
    *,
    source: Source,
    index_dir: Path,
    embedder: embeddings.Embedder,
    force: bool = False,
    limit: int | None = None,
    swap: bool = True,
    report: Callable[[str], None] = lambda _: None,
) -> BuildOutcome:
    started = time.perf_counter()
    files = {name: sha256_file(source.directory / name) for name in (ANIMES_FILE, REVIEWS_FILE)}
    key = build_key(source, files, embedder.model, limit)
    if swap and not force:
        current = index.current_build(index_dir)
        manifest = index.read_manifest(current) if current is not None else None
        if current is not None and manifest is not None and manifest.build_key == key:
            report(f"index unchanged: {current.name} was built from the same files, model and templates")
            return BuildOutcome(status="unchanged", manifest=manifest, build_dir=current)

    report("cleaning the catalog")
    catalog = clean.build_catalog(read_animes(source.directory), read_reviews(source.directory))
    titles = most_popular(catalog.titles, limit)
    report(f"embedding {len(titles)} titles with {embedder.model}")
    step = max(1, len(titles) // 10)

    def progress(done: int, total: int) -> None:
        if done == total or done % step < embeddings.BATCH_SIZE:
            report(f"  {done}/{total}")

    title_result = await embedder.embed_documents([embeddings.document_for(t) for t in titles], progress)
    moods = [(mood, text) for mood, texts in PROTOTYPES.items() for text in texts]
    mood_result = await embedder.embed_documents([embeddings.Document(None, text) for _, text in moods])
    sizes = {title_result.vectors.shape[1], mood_result.vectors.shape[1]}
    if len(sizes) != 1:
        msg = f"title and mood vectors differ in size: {sorted(sizes)}"
        raise RuntimeError(msg)

    costs = [cost for cost in (title_result.cost, mood_result.cost) if cost is not None]
    manifest = index.Manifest(
        build_key=key,
        created_at=datetime.now(UTC),
        dataset=source.dataset,
        dataset_version=source.version,
        snapshot=source.snapshot,
        files=files,
        embedding_model=embedder.model,
        template_version=embeddings.template_version(embedder.model),
        cleaning_version=clean.CLEANING_VERSION,
        moods_version=MOODS_VERSION,
        vector_size=sizes.pop(),
        limit=limit,
        catalog=summarize(catalog, titles),
        tokens=title_result.tokens + mood_result.tokens,
        cost_usd=sum(costs) if costs else None,
        duration_s=round(time.perf_counter() - started, 1),
    )
    build_dir = index_dir / index.BUILDS_DIR / index.build_name()
    try:
        index.write_build(build_dir, titles, title_result.vectors, moods, mood_result.vectors, manifest)
    except BaseException:
        shutil.rmtree(build_dir, ignore_errors=True)
        raise
    if swap:
        index.swap_current(index_dir, build_dir)
        for removed in index.prune_builds(index_dir):
            report(f"removed old build {removed.name}")
    return BuildOutcome(status="built", manifest=manifest, build_dir=build_dir)


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="animevibe-ingest", description=__doc__.splitlines()[0])
    parser.add_argument("--force", action="store_true", help="rebuild even if nothing changed")
    parser.add_argument("--limit", type=int, metavar="N", help="index only the N most popular titles")
    parser.add_argument("--no-swap", action="store_true", help="write the build without making it current")
    parser.add_argument("--embedding-model", metavar="SLUG", help="override ANIMEVIBE_EMBEDDING_MODEL")
    parser.add_argument(
        "--offline", action="store_true", help="the invented fixtures with the local embedder"
    )
    parser.add_argument("--index-dir", type=Path, metavar="DIR", help="default: data/index")
    args = parser.parse_args(argv)
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be at least 1")
    if args.offline and args.index_dir is None:
        parser.error("--offline needs --index-dir, so a fixture index never replaces data/index")
    return args


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)

    def report(line: str) -> None:
        sys.stderr.write(line + "\n")
        sys.stderr.flush()

    try:
        settings = Settings(offline=args.offline)
    except ValidationError as exc:
        report("; ".join(error["msg"].removeprefix("Value error, ") for error in exc.errors()))
        return 2
    if args.embedding_model:
        settings = settings.model_copy(update={"embedding_model": args.embedding_model})
    embedder = embeddings.make_embedder(settings, max_retries=embeddings.INGEST_RETRIES)
    index_dir: Path = args.index_dir or settings.index_dir

    async def run(source: Source) -> BuildOutcome:
        try:
            return await build_index(
                source=source,
                index_dir=index_dir,
                embedder=embedder,
                force=args.force,
                limit=args.limit,
                swap=not args.no_swap,
                report=report,
            )
        finally:
            await embedder.aclose()

    try:
        source = (
            fixtures_source(settings.fixtures_dir) if args.offline else download(settings.data_dir / "kaggle")
        )
        outcome = asyncio.run(run(source))
    except AppError as exc:
        report(f"ingest failed, the current index is unchanged: {exc.message}")
        return 1
    summary = outcome.manifest.model_dump(mode="json")
    summary["status"] = outcome.status
    summary["build"] = str(outcome.build_dir)
    sys.stdout.write(json.dumps(summary, indent=2) + "\n")
    if outcome.status == "built":
        report(
            "restart the server to use the new index"
            if not args.no_swap
            else f"build written: {outcome.build_dir}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

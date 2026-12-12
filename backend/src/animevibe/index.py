"""The search index on disk (spec §3.4).

    data/index/builds/<UTC timestamp>/   a Chroma directory: collections `titles` and `moods`,
                                         and manifest.json, written last
    data/index/current -> builds/<ts>    replaced atomically when a build is complete

The server opens `current` once, at startup, and checks its manifest against the configuration.
Whoever has a build open holds a shared lock on its `.in-use` file until it closes it or exits, and
the ingest deletes an old build only when it can lock that file for itself.
"""

import fcntl
import os
import re
import shutil
import uuid
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any, cast

import chromadb
import numpy as np
from chromadb.api.client import Client
from chromadb.api.collection_configuration import CreateCollectionConfiguration
from chromadb.api.models.Collection import Collection
from chromadb.config import Settings as ChromaSettings
from pydantic import BaseModel, ConfigDict, ValidationError

from animevibe.catalog.models import Review, Title
from animevibe.embeddings import Vectors
from animevibe.errors import IndexMissingError, IndexModelMismatchError

TITLES_COLLECTION = "titles"
MOODS_COLLECTION = "moods"
MANIFEST_FILE = "manifest.json"
BUILDS_DIR = "builds"
CURRENT_LINK = "current"
KEEP_BUILDS = 2
IN_USE_FILE = ".in-use"
"""Locked shared by every process that has the build open, so a prune leaves the build alone."""
CANDIDATES = 100
MANIFEST_FORMAT = 1
_COSINE: CreateCollectionConfiguration = {"hnsw": {"space": "cosine"}}
_BUILD_NAME = re.compile(r"\d{8}T\d{12}Z")

Where = dict[str, Any]


class GenreCount(BaseModel):
    name: str
    count: int


class CatalogSummary(BaseModel):
    titles: int
    reviews: int
    titles_with_reviews: int
    genres: list[GenreCount]
    """Every genre of the indexed titles, most frequent first."""
    year_min: int | None
    year_max: int | None
    skipped_titles: dict[str, int]
    skipped_reviews: dict[str, int]


class Manifest(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    format: int = MANIFEST_FORMAT
    build_key: str
    created_at: datetime
    dataset: str
    dataset_version: str
    snapshot: str
    """What the UI says the catalog is, e.g. "MyAnimeList, 2020"."""
    files: dict[str, str]
    """sha256 of each source file."""
    embedding_model: str
    template_version: str
    cleaning_version: str
    moods_version: str
    vector_size: int
    limit: int | None
    """Set when the build holds only the N most popular titles (`--limit`)."""
    catalog: CatalogSummary
    tokens: int
    cost_usd: float | None
    duration_s: float

    @property
    def partial(self) -> bool:
        return self.limit is not None


class IndexStatus(StrEnum):
    READY = "ready"
    MISSING = "missing"
    MODEL_MISMATCH = "model_mismatch"


@dataclass(frozen=True, slots=True)
class Candidate:
    title: Title
    similarity: float
    """1 - cosine distance."""


def build_name(now: datetime | None = None) -> str:
    return (now or datetime.now(UTC)).strftime("%Y%m%dT%H%M%S%fZ")


def _client(path: Path) -> Client:
    """A Chroma client on a build directory, with Chroma's telemetry (on by default) turned off."""
    client = chromadb.PersistentClient(path=path, settings=ChromaSettings(anonymized_telemetry=False))
    return cast("Client", client)  # typed as ClientAPI, which lacks close()


def title_metadata(title: Title) -> dict[str, Any]:
    """Chroma metadata for a title. Chroma rejects None and empty lists, so missing values are left out."""
    metadata: dict[str, Any] = {"title": title.title, "popularity_rank": title.popularity_rank}
    optional = {
        "genres": list(title.genres),
        "year": title.year,
        "episodes": title.episodes,
        "score": title.score,
        "image_url": title.image_url,
        "reviews": [review.text for review in title.reviews],
        "review_scores": [review.score for review in title.reviews],
    }
    metadata.update({key: value for key, value in optional.items() if value not in (None, [])})
    return metadata


def title_from_record(uid: str, document: str | None, metadata: Mapping[str, Any]) -> Title:
    texts = metadata.get("reviews") or []
    scores = metadata.get("review_scores") or []
    score = metadata.get("score")
    return Title(
        uid=int(uid),
        title=str(metadata["title"]),
        synopsis=document or "",
        genres=tuple(metadata.get("genres") or ()),
        year=metadata.get("year"),
        episodes=metadata.get("episodes"),
        score=float(score) if score is not None else None,
        popularity_rank=int(metadata["popularity_rank"]),
        image_url=metadata.get("image_url"),
        reviews=tuple(Review(score=int(s), text=str(t)) for s, t in zip(scores, texts, strict=False)),
    )


def write_build(
    build_dir: Path,
    titles: Sequence[Title],
    title_vectors: Vectors,
    moods: Sequence[tuple[str, str]],
    mood_vectors: Vectors,
    manifest: Manifest,
) -> None:
    """Write a complete build. The manifest goes last: a directory without one is not a build."""
    build_dir.mkdir(parents=True)
    client = _client(build_dir)
    try:
        collection = client.create_collection(
            TITLES_COLLECTION, configuration=_COSINE, embedding_function=None
        )
        step = client.get_max_batch_size()
        for start in range(0, len(titles), step):
            chunk = titles[start : start + step]
            collection.add(
                ids=[str(title.uid) for title in chunk],
                embeddings=title_vectors[start : start + step],
                documents=[title.synopsis for title in chunk],
                metadatas=[title_metadata(title) for title in chunk],
            )
        prototypes = client.create_collection(
            MOODS_COLLECTION, configuration=_COSINE, embedding_function=None
        )
        prototypes.add(
            ids=[f"{mood}:{i}" for i, (mood, _) in enumerate(moods)],
            embeddings=mood_vectors,
            documents=[text for _, text in moods],
            metadatas=[{"mood": mood} for mood, _ in moods],
        )
    finally:
        client.close()
    (build_dir / MANIFEST_FILE).write_text(manifest.model_dump_json(indent=2) + "\n", encoding="utf-8")


def swap_current(index_dir: Path, build_dir: Path) -> None:
    """Point `current` at the build through an atomic rename of a new relative symlink."""
    link = index_dir / CURRENT_LINK
    if link.exists() and not link.is_symlink():
        msg = f"{link} exists and is not a symlink: move it away, then run the ingest again"
        raise RuntimeError(msg)
    temporary = index_dir / f".{CURRENT_LINK}.{uuid.uuid4().hex}"
    temporary.symlink_to(build_dir.relative_to(index_dir))
    temporary.replace(link)


def builds(index_dir: Path) -> list[Path]:
    """Build directories, oldest first."""
    root = index_dir / BUILDS_DIR
    if not root.is_dir():
        return []
    return sorted(path for path in root.iterdir() if path.is_dir() and _BUILD_NAME.fullmatch(path.name))


def prune_builds(index_dir: Path, keep: int = KEEP_BUILDS) -> list[Path]:
    """Delete all but the `keep` newest builds; never the one `current` points to, nor one that a
    server or an eval run still has open (it may have opened it before `current` moved on)."""
    link = index_dir / CURRENT_LINK
    current = link.resolve() if link.is_symlink() else None
    removed: list[Path] = []
    for old in builds(index_dir)[:-keep]:
        if old.resolve() != current and _remove_unless_open(old):
            removed.append(old)
    return removed


def _remove_unless_open(build_dir: Path) -> bool:
    try:
        lock = os.open(build_dir / IN_USE_FILE, os.O_RDWR | os.O_CREAT, 0o644)
    except OSError:
        return False
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:  # someone has it open
        os.close(lock)
        return False
    try:
        shutil.rmtree(build_dir)
    finally:
        os.close(lock)
    return True


def _hold(build_dir: Path) -> int | None:
    """A shared lock on the build until it is released or the process ends; None if it cannot be taken."""
    try:
        lock = os.open(build_dir / IN_USE_FILE, os.O_RDWR | os.O_CREAT, 0o644)
    except OSError:
        return None
    fcntl.flock(lock, fcntl.LOCK_SH)
    return lock


def _release(lock: int | None) -> None:
    if lock is not None:
        os.close(lock)


def read_manifest(build_dir: Path) -> Manifest | None:
    try:
        return Manifest.model_validate_json((build_dir / MANIFEST_FILE).read_text(encoding="utf-8"))
    except (OSError, ValidationError):
        return None


def current_build(index_dir: Path) -> Path | None:
    link = index_dir / CURRENT_LINK
    target = link.resolve() if link.is_symlink() else None
    return target if target is not None and target.is_dir() else None


def current_manifest(index_dir: Path) -> Manifest | None:
    build_dir = current_build(index_dir)
    return read_manifest(build_dir) if build_dir is not None else None


@dataclass
class SearchIndex:
    """An opened build, or the reason there is none. Query methods raise the matching API error."""

    status: IndexStatus
    manifest: Manifest | None = None
    path: Path | None = None
    _client: Client | None = field(default=None, repr=False)
    _titles: Collection | None = field(default=None, repr=False)
    _moods: Collection | None = field(default=None, repr=False)
    _lock: int | None = field(default=None, repr=False)

    def _ready(self) -> tuple[Collection, Collection]:
        if self.status is IndexStatus.MODEL_MISMATCH:
            raise IndexModelMismatchError
        if self._titles is None or self._moods is None:
            raise IndexMissingError
        return self._titles, self._moods

    def ensure_ready(self) -> None:
        """Raise the API error for a missing or mismatched index, before any money is spent on it."""
        self._ready()

    def query_titles(self, vector: Vectors, where: Where | None, n: int = CANDIDATES) -> list[Candidate]:
        """The `n` titles nearest to `vector` among those that pass `where`, nearest first."""
        titles, _ = self._ready()
        found = titles.query(
            query_embeddings=np.atleast_2d(vector),
            n_results=n,
            where=where,
            include=["documents", "metadatas", "distances"],
        )
        ids = found["ids"][0]
        documents = (found.get("documents") or [[]])[0]
        metadatas = (found.get("metadatas") or [[]])[0]
        distances = (found.get("distances") or [[]])[0]
        return [
            Candidate(
                title=title_from_record(uid, document, metadata or {}), similarity=1.0 - float(distance)
            )
            for uid, document, metadata, distance in zip(ids, documents, metadatas, distances, strict=True)
        ]

    def mood_similarities(self, vector: Vectors) -> list[tuple[str, float]]:
        """(mood, similarity) for every prototype."""
        _, moods = self._ready()
        found = moods.query(
            query_embeddings=np.atleast_2d(vector),
            n_results=moods.count(),
            include=["metadatas", "distances"],
        )
        metadatas = (found.get("metadatas") or [[]])[0]
        distances = (found.get("distances") or [[]])[0]
        return [
            (str((metadata or {})["mood"]), 1.0 - float(distance))
            for metadata, distance in zip(metadatas, distances, strict=True)
        ]

    def get_titles(self, uids: Iterable[int]) -> dict[int, Title]:
        """The titles with these uids that the index holds."""
        titles, _ = self._ready()
        found = titles.get(ids=[str(uid) for uid in uids], include=["documents", "metadatas"])
        documents = found.get("documents") or []
        metadatas = found.get("metadatas") or []
        records = zip(found["ids"], documents, metadatas, strict=True)
        return {
            int(uid): title_from_record(uid, document, metadata or {}) for uid, document, metadata in records
        }

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = self._titles = self._moods = None
        _release(self._lock)
        self._lock = None


def open_build(build_dir: Path, *, embedding_model: str, template_version: str) -> SearchIndex:
    """Open a build for reading after checking that its manifest matches the configuration."""
    manifest = read_manifest(build_dir)
    if manifest is None:
        return SearchIndex(status=IndexStatus.MISSING)
    if manifest.embedding_model != embedding_model or manifest.template_version != template_version:
        return SearchIndex(status=IndexStatus.MODEL_MISMATCH, manifest=manifest, path=build_dir)
    lock = _hold(build_dir)
    try:
        client = _client(build_dir)
    except BaseException:
        _release(lock)
        raise
    try:
        titles = client.get_collection(TITLES_COLLECTION)
        moods = client.get_collection(MOODS_COLLECTION)
    except Exception:  # an unreadable or half-deleted build: report it as missing
        client.close()
        _release(lock)
        return SearchIndex(status=IndexStatus.MISSING, manifest=manifest, path=build_dir)
    return SearchIndex(
        status=IndexStatus.READY,
        manifest=manifest,
        path=build_dir,
        _client=client,
        _titles=titles,
        _moods=moods,
        _lock=lock,
    )


def open_current(index_dir: Path, *, embedding_model: str, template_version: str) -> SearchIndex:
    build_dir = current_build(index_dir)
    if build_dir is None:
        return SearchIndex(status=IndexStatus.MISSING)
    return open_build(build_dir, embedding_model=embedding_model, template_version=template_version)

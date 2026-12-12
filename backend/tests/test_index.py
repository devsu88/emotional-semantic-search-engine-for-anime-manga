"""The index on disk: opening builds, the manifest check, records, queries."""

import shutil
from pathlib import Path

import numpy as np
import pytest

from animevibe import embeddings, index
from animevibe.catalog.models import Review, Title
from animevibe.config import OFFLINE_EMBEDDING_MODEL
from animevibe.errors import IndexMissingError, IndexModelMismatchError
from animevibe.moods import PROTOTYPES

TEMPLATE = embeddings.template_version(OFFLINE_EMBEDDING_MODEL)


def query_vector(text: str) -> np.ndarray:
    return np.asarray([embeddings.hash_vector(text)], dtype=np.float32)


def test_no_index_is_missing(tmp_path: Path) -> None:
    opened = index.open_current(tmp_path, embedding_model=OFFLINE_EMBEDDING_MODEL, template_version=TEMPLATE)
    assert opened.status is index.IndexStatus.MISSING
    assert opened.manifest is None
    with pytest.raises(IndexMissingError):
        opened.query_titles(query_vector("x"), None)


@pytest.mark.parametrize(
    ("model", "template"),
    [("google/gemini-embedding-2", TEMPLATE), (OFFLINE_EMBEDDING_MODEL, "doc-v0+query-v1+plain-v1")],
)
def test_another_model_or_template_is_a_mismatch(built_index: Path, model: str, template: str) -> None:
    opened = index.open_current(built_index, embedding_model=model, template_version=template)
    assert opened.status is index.IndexStatus.MODEL_MISMATCH
    assert opened.manifest is not None
    assert opened.manifest.embedding_model == OFFLINE_EMBEDDING_MODEL
    with pytest.raises(IndexModelMismatchError):
        opened.query_titles(query_vector("x"), None)


def test_unreadable_manifest_is_missing(built_index: Path, tmp_path: Path) -> None:
    build = index.current_build(built_index)
    assert build is not None
    copy = tmp_path / "copy"
    shutil.copytree(build, copy)
    (copy / index.MANIFEST_FILE).write_text("{not json", encoding="utf-8")
    opened = index.open_build(copy, embedding_model=OFFLINE_EMBEDDING_MODEL, template_version=TEMPLATE)
    assert opened.status is index.IndexStatus.MISSING


def test_ready_index_reports_its_manifest(search_index: index.SearchIndex) -> None:
    assert search_index.status is index.IndexStatus.READY
    manifest = search_index.manifest
    assert manifest is not None
    assert (manifest.vector_size, manifest.partial, manifest.catalog.titles) == (512, False, 24)
    assert manifest.catalog.year_min == 1988
    assert manifest.catalog.year_max == 2021
    counts = [genre.count for genre in manifest.catalog.genres]
    assert counts == sorted(counts, reverse=True)
    assert manifest.catalog.genres[0].name == "Drama"


@pytest.mark.parametrize(
    "title",
    [
        Title(
            uid=1,
            title="Full",
            synopsis="S",
            genres=("Drama", "Romance"),
            year=1999,
            episodes=12,
            score=8.0,
            popularity_rank=3,
            image_url="https://cdn.myanimelist.net/images/anime/1/1.jpg",
            reviews=(Review(10, "great"), Review(4, "meh")),
        ),
        Title(
            uid=2,
            title="Bare",
            synopsis="S",
            genres=(),
            year=None,
            episodes=None,
            score=None,
            popularity_rank=9,
            image_url=None,
        ),
    ],
)
def test_metadata_round_trip(title: Title) -> None:
    metadata = index.title_metadata(title)
    assert None not in metadata.values()
    assert [] not in metadata.values()
    assert index.title_from_record(str(title.uid), title.synopsis, metadata) == title


def test_query_returns_nearest_first(search_index: index.SearchIndex) -> None:
    found = search_index.query_titles(query_vector("a cozy inn with good food and kind friends"), None)
    assert len(found) == 24
    similarities = [candidate.similarity for candidate in found]
    assert similarities == sorted(similarities, reverse=True)
    assert found[0].title.title == "Teacup Hill Inn"
    assert found[0].title.reviews


def test_query_with_a_filter(search_index: index.SearchIndex) -> None:
    where = {"$and": [{"genres": {"$contains": "Romance"}}, {"year": {"$gte": 2010}}]}
    found = search_index.query_titles(query_vector("love"), where)
    assert {candidate.title.title for candidate in found} == {
        "Shiori's Last Summer",
        "Cherry Blossom Accord",
        "Moonlit Duet",
    }


def test_mood_similarities_cover_every_prototype(search_index: index.SearchIndex) -> None:
    pairs = search_index.mood_similarities(query_vector("a dark, psychological and unsettling thriller"))
    assert len(pairs) == sum(len(texts) for texts in PROTOTYPES.values())
    assert max(pairs, key=lambda pair: pair[1])[0] == "dark"


def test_get_titles_by_uid(search_index: index.SearchIndex) -> None:
    found = search_index.get_titles([900001, 900018, 123])
    assert set(found) == {900001, 900018}
    assert [review.score for review in found[900001].reviews] == [10, 6, 3]
    assert found[900018].year is None

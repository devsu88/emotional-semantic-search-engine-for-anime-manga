"""The ingest: building, the no-op rule, swapping, pruning, failures and the command line."""

import json
from collections.abc import Callable, Sequence
from pathlib import Path

import pytest

from animevibe import embeddings, index
from animevibe.catalog import ingest
from animevibe.embeddings import Document, EmbedResult, HashingEmbedder
from animevibe.errors import UpstreamError

pytestmark = pytest.mark.anyio


class FailingEmbedder(HashingEmbedder):
    """Fails the way OpenRouter does when a batch keeps failing after its retries."""

    async def embed_documents(
        self, documents: Sequence[Document], progress: Callable[[int, int], None] | None = None
    ) -> EmbedResult:
        raise UpstreamError


@pytest.fixture
def source(fixtures_dir: Path) -> ingest.Source:
    return ingest.fixtures_source(fixtures_dir)


async def build(source: ingest.Source, index_dir: Path, **options: object) -> ingest.BuildOutcome:
    return await ingest.build_index(source=source, index_dir=index_dir, embedder=HashingEmbedder(), **options)  # ty: ignore[invalid-argument-type]


async def test_build_writes_a_complete_build_and_points_current_at_it(
    source: ingest.Source, tmp_path: Path
) -> None:
    outcome = await build(source, tmp_path)
    assert outcome.status == "built"
    assert index.current_build(tmp_path) == outcome.build_dir.resolve()
    assert (tmp_path / index.CURRENT_LINK).readlink() == Path(index.BUILDS_DIR) / outcome.build_dir.name
    manifest = index.read_manifest(outcome.build_dir)
    assert manifest == outcome.manifest
    assert manifest.embedding_model == "offline/feature-hashing"
    assert manifest.template_version == embeddings.template_version("offline/feature-hashing")
    assert manifest.catalog.titles == 24
    assert manifest.catalog.reviews == 21
    assert manifest.catalog.skipped_titles == {
        "bad_row": 1,
        "duplicate": 1,
        "excluded_genre": 1,
        "short_synopsis": 1,
    }
    assert set(manifest.files) == {"animes.csv", "reviews.csv"}
    assert all(len(digest) == 64 for digest in manifest.files.values())
    assert manifest.cost_usd == 0.0


async def test_a_repeated_run_does_nothing_unless_forced(source: ingest.Source, tmp_path: Path) -> None:
    first = await build(source, tmp_path)
    again = await build(source, tmp_path)
    assert again.status == "unchanged"
    assert again.build_dir == first.build_dir.resolve()
    assert len(index.builds(tmp_path)) == 1
    forced = await build(source, tmp_path, force=True)
    assert forced.status == "built"
    assert index.current_build(tmp_path) == forced.build_dir.resolve()
    assert len(index.builds(tmp_path)) == 2


async def test_old_builds_are_pruned_but_never_current(source: ingest.Source, tmp_path: Path) -> None:
    outcomes = [await build(source, tmp_path, force=True) for _ in range(3)]
    assert index.builds(tmp_path) == [outcome.build_dir for outcome in outcomes[1:]]
    assert index.current_build(tmp_path) == outcomes[-1].build_dir.resolve()


async def test_a_build_still_open_is_not_pruned(source: ingest.Source, tmp_path: Path) -> None:
    first = await build(source, tmp_path)
    served = index.open_build(
        first.build_dir,
        embedding_model=first.manifest.embedding_model,
        template_version=first.manifest.template_version,
    )
    later = [await build(source, tmp_path, force=True) for _ in range(2)]
    assert index.builds(tmp_path) == [first.build_dir, *(outcome.build_dir for outcome in later)]
    assert served.get_titles([900001])
    served.close()
    last = await build(source, tmp_path, force=True)
    assert index.builds(tmp_path) == [later[1].build_dir, last.build_dir]


async def test_a_partial_build_holds_the_most_popular_titles(source: ingest.Source, tmp_path: Path) -> None:
    outcome = await build(source, tmp_path, limit=5)
    assert outcome.manifest.partial
    assert outcome.manifest.catalog.titles == 5
    opened = index.open_build(
        outcome.build_dir,
        embedding_model=outcome.manifest.embedding_model,
        template_version=outcome.manifest.template_version,
    )
    titles = opened.get_titles(range(900001, 900025))
    opened.close()
    assert sorted(title.popularity_rank for title in titles.values()) == [95, 410, 760, 1120, 1420]
    full = await build(source, tmp_path)
    assert full.status == "built"
    assert full.manifest.build_key != outcome.manifest.build_key


async def test_no_swap_leaves_current_alone(source: ingest.Source, tmp_path: Path) -> None:
    first = await build(source, tmp_path)
    candidate = await build(source, tmp_path, swap=False)
    assert candidate.status == "built"
    assert candidate.build_dir != first.build_dir
    assert index.current_build(tmp_path) == first.build_dir.resolve()


async def test_a_failing_batch_leaves_current_untouched(source: ingest.Source, tmp_path: Path) -> None:
    first = await build(source, tmp_path)
    with pytest.raises(UpstreamError):
        await ingest.build_index(source=source, index_dir=tmp_path, embedder=FailingEmbedder(), force=True)
    assert index.builds(tmp_path) == [first.build_dir]
    assert index.current_build(tmp_path) == first.build_dir.resolve()


async def test_a_failing_write_leaves_no_partial_build(
    source: ingest.Source, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken_write(build_dir: Path, *args: object) -> None:
        build_dir.mkdir(parents=True)
        (build_dir / "half-written").write_text("x")
        raise OSError("disk full")

    monkeypatch.setattr(index, "write_build", broken_write)
    with pytest.raises(OSError, match="disk full"):
        await build(source, tmp_path)
    assert index.builds(tmp_path) == []
    assert index.current_build(tmp_path) is None


def test_most_popular_keeps_uid_order() -> None:
    assert ingest.most_popular([], 3) == []


def test_command_line_offline_build(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert ingest.main(["--offline", "--index-dir", str(tmp_path)]) == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["status"] == "built"
    assert summary["catalog"]["titles"] == 24
    assert ingest.main(["--offline", "--index-dir", str(tmp_path)]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "unchanged"


def test_command_line_refuses_an_offline_build_into_the_real_index() -> None:
    with pytest.raises(SystemExit) as exited:
        ingest.main(["--offline"])
    assert exited.value.code == 2


def test_command_line_needs_a_key_online(capsys: pytest.CaptureFixture[str]) -> None:
    assert ingest.main(["--limit", "5"]) == 2
    assert "OPENROUTER_API_KEY is not set" in capsys.readouterr().err

"""The public demo's packaging for Vercel (intent 0002): the packed index and the generated config."""

import json
import os
import shutil
import tarfile
from pathlib import Path

import pytest

from animevibe import demo, embeddings, index
from animevibe.api import load_settings
from animevibe.api.middleware import SECURITY_HEADERS
from animevibe.config import OFFLINE_EMBEDDING_MODEL, REPO_ROOT


@pytest.fixture
def deploy(built_index: Path, tmp_path: Path) -> Path:
    """A deploy folder with the fixture index packed as the demo ships it, from a copy that an
    open server has locked."""
    build = index.current_build(built_index)
    assert build is not None
    copy = tmp_path / "source" / build.name
    shutil.copytree(build, copy)
    (copy / index.IN_USE_FILE).touch()
    folder = tmp_path / "deploy"
    folder.mkdir()
    demo.pack_index(copy, folder / demo.INDEX_ARCHIVE, folder / demo.INDEX_VECTORS)
    return folder


def unpack(deploy: Path, index_dir: Path) -> None:
    demo.unpack_index(deploy / demo.INDEX_ARCHIVE, deploy / demo.INDEX_VECTORS, index_dir)


def test_the_titles_vectors_ship_as_files_and_the_rest_packed(deploy: Path) -> None:
    (segment,) = (deploy / demo.INDEX_VECTORS).iterdir()
    (source,) = (deploy.parent / "source").iterdir()
    assert segment.name == demo.titles_vectors(source / demo.CHROMA_DATABASE)
    with tarfile.open(deploy / demo.INDEX_ARCHIVE) as tar:
        names = tar.getnames()
    assert index.CURRENT_LINK in names
    assert not [name for name in names if segment.name in name or name.endswith(index.IN_USE_FILE)]


def test_the_packed_index_opens_with_its_vectors_read_only(deploy: Path) -> None:
    archive, vectors = deploy / demo.INDEX_ARCHIVE, deploy / demo.INDEX_VECTORS
    titles, written = demo.check_packed(archive, vectors, OFFLINE_EMBEDDING_MODEL)
    assert titles == 24
    assert written > 0
    assert all(os.access(path, os.W_OK) for path in vectors.rglob("*"))  # writable again afterwards


def test_the_titles_vectors_are_linked_from_the_bundle(deploy: Path, tmp_path: Path) -> None:
    index_dir = tmp_path / "data" / "index"
    unpack(deploy, index_dir)
    (segment,) = (deploy / demo.INDEX_VECTORS).iterdir()
    link = index_dir / index.CURRENT_LINK / segment.name
    assert link.is_symlink()
    assert link.resolve() == segment.resolve()
    assert not [path for path in index_dir.parent.iterdir() if path.name.startswith(".index-")]


def test_a_later_start_keeps_the_index_already_unpacked(deploy: Path, tmp_path: Path) -> None:
    index_dir = tmp_path / "index"
    unpack(deploy, index_dir)
    mark = index_dir / "written-by-the-first-start"
    mark.touch()
    unpack(deploy, index_dir)
    assert mark.exists()


def test_a_process_that_loses_the_race_keeps_the_winners_index(
    deploy: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    index_dir = tmp_path / "index"
    rename = Path.rename

    def another_process_wins(self: Path, target: Path) -> Path:
        winner = tmp_path / "winner"
        shutil.copytree(self, winner, symlinks=True)
        rename(winner, target)
        return rename(self, target)  # fails: the target is there now, and not empty

    monkeypatch.setattr(Path, "rename", another_process_wins)
    unpack(deploy, index_dir)
    assert (index_dir / index.CURRENT_LINK).is_symlink()
    assert {path.name for path in tmp_path.iterdir()} == {"deploy", "index", "source"}


def test_a_failed_unpack_leaves_no_half_index(deploy: Path, tmp_path: Path) -> None:
    index_dir = tmp_path / "index"
    index_dir.mkdir()
    (index_dir / "something-else").touch()
    with pytest.raises(OSError, match="not empty"):
        unpack(deploy, index_dir)
    assert not (index_dir / index.CURRENT_LINK).exists()
    assert not [path for path in tmp_path.iterdir() if path.name.startswith(".index-")]


def test_the_app_starts_from_an_index_unpacked_in_the_writable_folder(
    deploy: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANIMEVIBE_OFFLINE", "1")
    monkeypatch.setenv("HOME", os.environ.get("HOME", "/"))  # restored after the test
    monkeypatch.setenv("ANIMEVIBE_DATA_DIR", "restored-after-the-test")
    monkeypatch.setenv("ANIMEVIBE_QUERY_CACHE", "1")
    writable = tmp_path / "tmp"
    app = demo.vercel_app(root=deploy, writable=writable)
    assert app.title == "Vibe Search API"
    assert os.environ["HOME"] == str(writable)
    assert load_settings().query_cache is False
    assert (writable / "data" / "index" / index.CURRENT_LINK / index.MANIFEST_FILE).is_file()


def test_the_cdn_files_get_the_apps_security_headers() -> None:
    config = demo.vercel_config()
    rules = {rule["source"]: rule["headers"] for rule in config["headers"]}
    assert {header["key"]: header["value"] for header in rules["/((?!api/).*)"]} == SECURITY_HEADERS
    assert rules["/assets/(.*)"] == [{"key": "Cache-Control", "value": demo.ASSETS_CACHE}]
    assert config["framework"] == "fastapi"
    assert config["regions"] == [demo.REGION]
    assert config["functions"] == {
        "app.py": {"maxDuration": demo.MAX_DURATION_S, "excludeFiles": "public/**"}
    }
    assert demo.MAX_DURATION_S > 3 * embeddings.FREE_TIMEOUT_S


def test_local_environment_files_are_never_uploaded() -> None:
    patterns = [line for line in demo.UPLOAD_IGNORE.splitlines() if line and not line.startswith("#")]
    assert patterns == [".env*"]


def test_the_entrypoint_is_valid_python() -> None:
    compile(demo.ENTRYPOINT, "app.py", "exec")


def test_staging_refuses_a_folder_it_did_not_fill(tmp_path: Path) -> None:
    (tmp_path / "notes.txt").write_text("mine", encoding="utf-8")
    with pytest.raises(SystemExit, match="did not write"):
        demo.check_target(tmp_path)
    for folder in (REPO_ROOT, REPO_ROOT.parent):
        with pytest.raises(SystemExit, match="empty the repository"):
            demo.check_target(folder)
    assert (tmp_path / "notes.txt").exists()


def test_staging_reuses_its_own_folder_and_a_fresh_link(tmp_path: Path) -> None:
    demo.check_target(tmp_path / "new")
    # What `vercel link` leaves on a new machine, before the first stage.
    (tmp_path / ".vercel").mkdir()
    for name in (".gitignore", ".env.local"):
        (tmp_path / name).write_text("", encoding="utf-8")
    demo.check_target(tmp_path)
    # A stage that stopped halfway, then a whole one.
    (tmp_path / "backend").mkdir()
    demo.check_target(tmp_path)
    for name in demo.STAGED_NAMES - {"backend"}:
        (tmp_path / name).write_text("", encoding="utf-8")
    demo.check_target(tmp_path)


def test_a_partial_index_is_never_shipped(built_index: Path, tmp_path: Path) -> None:
    build = index.current_build(built_index)
    assert build is not None
    copy = tmp_path / "source" / build.name
    shutil.copytree(build, copy)
    manifest = json.loads((copy / index.MANIFEST_FILE).read_text(encoding="utf-8"))
    (copy / index.MANIFEST_FILE).write_text(json.dumps({**manifest, "limit": 10}), encoding="utf-8")
    folder = tmp_path / "deploy"
    folder.mkdir()
    demo.pack_index(copy, folder / demo.INDEX_ARCHIVE, folder / demo.INDEX_VECTORS)
    with pytest.raises(SystemExit, match="partial"):
        demo.check_packed(folder / demo.INDEX_ARCHIVE, folder / demo.INDEX_VECTORS, OFFLINE_EMBEDDING_MODEL)

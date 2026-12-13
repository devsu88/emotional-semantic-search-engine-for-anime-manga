"""The public demo's packaging for Vercel (intent 0002): the packed index and the generated config."""

import os
import shutil
import tarfile
from pathlib import Path

import numpy as np
import pytest

from animevibe import demo, embeddings, index
from animevibe.api.middleware import SECURITY_HEADERS
from animevibe.config import OFFLINE_EMBEDDING_MODEL

TEMPLATE = embeddings.template_version(OFFLINE_EMBEDDING_MODEL)


@pytest.fixture
def archive(built_index: Path, tmp_path: Path) -> Path:
    """The fixture index packed as the demo ships it, from a copy that an open server has locked."""
    build = index.current_build(built_index)
    assert build is not None
    copy = tmp_path / "source" / build.name
    shutil.copytree(build, copy)
    (copy / index.IN_USE_FILE).touch()
    packed = tmp_path / demo.INDEX_ARCHIVE
    demo.pack_index(copy, packed)
    return packed


def test_the_packed_index_unpacks_whole_and_opens_ready(archive: Path, tmp_path: Path) -> None:
    with tarfile.open(archive) as tar:
        names = tar.getnames()
    assert index.CURRENT_LINK in names
    assert not [name for name in names if name.endswith(index.IN_USE_FILE)]

    index_dir = tmp_path / "data" / "index"
    demo.unpack_index(archive, index_dir)
    assert (index_dir / index.CURRENT_LINK).is_symlink()
    assert not [path for path in index_dir.parent.iterdir() if path.name.startswith(".index-")]
    opened = index.open_current(index_dir, embedding_model=OFFLINE_EMBEDDING_MODEL, template_version=TEMPLATE)
    try:
        assert opened.status is index.IndexStatus.READY
        assert opened.manifest is not None
        assert opened.manifest.catalog.titles == 24
        vector = np.asarray([embeddings.hash_vector("a rainy afternoon")], dtype=np.float32)
        assert len(opened.query_titles(vector, None, n=3)) == 3
    finally:
        opened.close()


def test_a_later_start_keeps_the_index_already_unpacked(archive: Path, tmp_path: Path) -> None:
    index_dir = tmp_path / "index"
    demo.unpack_index(archive, index_dir)
    mark = index_dir / "written-by-the-first-start"
    mark.touch()
    demo.unpack_index(archive, index_dir)
    assert mark.exists()


def test_a_process_that_loses_the_race_keeps_the_winners_index(
    archive: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    index_dir = tmp_path / "index"
    rename = Path.rename

    def another_process_wins(self: Path, target: Path) -> Path:
        winner = tmp_path / "winner"
        shutil.copytree(self, winner, symlinks=True)
        rename(winner, target)
        return rename(self, target)  # fails: the target is there now, and not empty

    monkeypatch.setattr(Path, "rename", another_process_wins)
    demo.unpack_index(archive, index_dir)
    assert (index_dir / index.CURRENT_LINK).is_symlink()
    assert {path.name for path in tmp_path.iterdir()} == {demo.INDEX_ARCHIVE, "index", "source"}


def test_a_failed_unpack_leaves_no_half_index(archive: Path, tmp_path: Path) -> None:
    index_dir = tmp_path / "index"
    index_dir.mkdir()
    (index_dir / "something-else").touch()
    with pytest.raises(OSError, match="not empty"):
        demo.unpack_index(archive, index_dir)
    assert not (index_dir / index.CURRENT_LINK).exists()
    assert not [path for path in tmp_path.iterdir() if path.name.startswith(".index-")]


def test_the_app_starts_from_an_index_unpacked_in_the_writable_folder(
    archive: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANIMEVIBE_OFFLINE", "1")
    monkeypatch.setenv("HOME", os.environ.get("HOME", "/"))  # restored after the test
    monkeypatch.setenv("ANIMEVIBE_DATA_DIR", "restored-after-the-test")
    root = tmp_path / "deploy"
    root.mkdir()
    archive.rename(root / demo.INDEX_ARCHIVE)
    writable = tmp_path / "tmp"
    app = demo.vercel_app(root=root, writable=writable)
    assert app.title == "Vibe Search API"
    assert os.environ["HOME"] == str(writable)
    assert (writable / "data" / "index" / index.CURRENT_LINK / index.MANIFEST_FILE).is_file()


def test_the_cdn_files_get_the_apps_security_headers() -> None:
    config = demo.vercel_config()
    rules = {rule["source"]: rule["headers"] for rule in config["headers"]}
    assert {header["key"]: header["value"] for header in rules["/((?!api/).*)"]} == SECURITY_HEADERS
    assert rules["/assets/(.*)"] == [{"key": "Cache-Control", "value": demo.ASSETS_CACHE}]
    assert config["regions"] == [demo.REGION]
    assert config["functions"] == {"app.py": {"maxDuration": 90, "excludeFiles": "public/**"}}


def test_the_entrypoint_is_valid_python() -> None:
    compile(demo.ENTRYPOINT, "app.py", "exec")

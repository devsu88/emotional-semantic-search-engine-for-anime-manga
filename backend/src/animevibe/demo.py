"""The public demo on Vercel (intent 0002): its deploy folder, its packed index, its entrypoint.

`make demo-stage` runs `python -m animevibe.demo`, which writes the deploy folder from this working
tree. The folder mirrors the repository's layout, so `config.REPO_ROOT` is its root on Vercel too.
Vercel runs its `app.py`, which calls `vercel_app()`.

Chroma writes to its files even to read them, and a function can write only to its temporary
folder, so every instance unpacks the index there before the app opens it. The index travels
compacted and compressed: Vercel's Hobby plan uploads at most 100 MB of files from the CLI.
"""

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
from contextlib import closing
from pathlib import Path
from typing import Any

from fastapi import FastAPI

from animevibe import embeddings, index
from animevibe.api import create_app, load_settings
from animevibe.api.middleware import SECURITY_HEADERS
from animevibe.config import REPO_ROOT

DEPLOY_DIR = REPO_ROOT / ".vercel-deploy"
INDEX_ARCHIVE = "index.tar.gz"
CHROMA_DATABASE = "chroma.sqlite3"
"""Chroma's SQLite file in a build folder."""
PYTHON_VERSION = "3.12"
REGION = "fra1"
MAX_DURATION_S = 90
"""Above the advisor's 60 s for a whole answer (advisor/agent.py), well below Hobby's 300 s."""
ASSETS_CACHE = "public, max-age=31536000, immutable"
"""For the frontend's files under /assets/, whose names change with their content."""
ENTRYPOINT = '''"""Vercel's entrypoint for the public demo (intent 0002), written by `make demo-stage`."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "backend" / "src"))

from animevibe.demo import vercel_app  # noqa: E402

app = vercel_app()
'''


def pack_index(build: Path, archive: Path) -> None:
    """Write `build` to `archive` (gzipped tar) as `builds/<name>/` plus a relative `current` link.

    The copy is compacted first: the ingest leaves tens of MB of free pages in Chroma's SQLite
    file. The build's lock file stays out.
    """
    with tempfile.TemporaryDirectory(prefix="animevibe-pack-") as scratch:
        root = Path(scratch)
        copy = root / index.BUILDS_DIR / build.name
        shutil.copytree(build, copy, ignore=shutil.ignore_patterns(index.IN_USE_FILE))
        with closing(sqlite3.connect(copy / CHROMA_DATABASE)) as database:
            database.execute("VACUUM")
        (root / index.CURRENT_LINK).symlink_to(Path(index.BUILDS_DIR) / build.name)
        with tarfile.open(archive, "w:gz", compresslevel=9) as tar:
            tar.add(root / index.BUILDS_DIR, arcname=index.BUILDS_DIR)
            tar.add(root / index.CURRENT_LINK, arcname=index.CURRENT_LINK)


def unpack_index(archive: Path, index_dir: Path) -> None:
    """Unpack `archive` as `index_dir`, unless an earlier start of this instance already did.

    The index appears whole or not at all, even when two processes start together: each unpacks
    into a scratch folder beside `index_dir`, and the first rename wins.
    """
    if (index_dir / index.CURRENT_LINK).exists():
        return
    index_dir.parent.mkdir(parents=True, exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix=".index-", dir=index_dir.parent))
    try:
        with tarfile.open(archive) as tar:
            tar.extractall(scratch, filter="data")
        scratch.rename(index_dir)
    except OSError:
        if not (index_dir / index.CURRENT_LINK).exists():
            raise
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def vercel_app(root: Path = REPO_ROOT, writable: Path | None = None) -> FastAPI:
    """The app as Vercel runs it: home and data folders under /tmp, the index unpacked there."""
    writable = writable or Path(tempfile.gettempdir()) / "animevibe"
    os.environ["HOME"] = str(writable)
    os.environ["ANIMEVIBE_DATA_DIR"] = str(writable / "data")
    settings = load_settings()
    unpack_index(root / INDEX_ARCHIVE, settings.index_dir)
    return create_app(settings)


def vercel_config() -> dict[str, Any]:
    """vercel.json. The app sets the security headers on its own answers; the CDN's files get the
    same values here, so the two cannot drift apart."""
    security = [{"key": name, "value": value} for name, value in SECURITY_HEADERS.items()]
    return {
        "$schema": "https://openapi.vercel.sh/vercel.json",
        "regions": [REGION],
        "functions": {"app.py": {"maxDuration": MAX_DURATION_S, "excludeFiles": "public/**"}},
        "headers": [
            {"source": "/((?!api/).*)", "headers": security},
            {"source": "/assets/(.*)", "headers": [{"key": "Cache-Control", "value": ASSETS_CACHE}]},
        ],
    }


def requirements(project: Path) -> str:
    """The runtime dependencies as uv.lock pins them, without the dev, ingest and eval groups."""
    command = ["uv", "export", "--frozen", "--no-default-groups", "--no-emit-project"]
    command += ["--no-hashes", "--no-header", "--no-annotate", "--format", "requirements.txt"]
    # A fixed command: nothing in it comes from outside.
    return subprocess.run(command, cwd=project, check=True, capture_output=True, text=True).stdout  # noqa: S603


def check_packed(archive: Path, embedding_model: str) -> int:
    """Open the packed index the way the demo will; the number of titles it holds."""
    with tempfile.TemporaryDirectory(prefix="animevibe-check-") as scratch:
        index_dir = Path(scratch) / "index"
        unpack_index(archive, index_dir)
        template = embeddings.template_version(embedding_model)
        opened = index.open_current(index_dir, embedding_model=embedding_model, template_version=template)
        try:
            if opened.status is not index.IndexStatus.READY or opened.manifest is None:
                sys.exit(f"the packed index does not open: {opened.status.value}")
            return opened.manifest.catalog.titles
        finally:
            opened.close()


def stage(out: Path = DEPLOY_DIR) -> None:
    """Write the deploy folder: what Vercel uploads, and nothing else (never a .env file or the
    dataset). The folder's `.vercel/`, the CLI's link to the project, is kept."""
    settings = load_settings()
    build = index.current_build(settings.index_dir)
    dist = REPO_ROOT / "frontend" / "dist"
    if build is None:
        sys.exit("No index to deploy: run make ingest.")
    if not (dist / "index.html").is_file():
        sys.exit("No frontend build to deploy: run make build.")
    out.mkdir(exist_ok=True)
    for child in out.iterdir():
        if child.name == ".vercel":
            continue
        if child.is_dir() and not child.is_symlink():
            shutil.rmtree(child)
        else:
            child.unlink()
    source = REPO_ROOT / "backend"
    skip = shutil.ignore_patterns("__pycache__", "*.pyc")
    shutil.copytree(source / "src" / "animevibe", out / "backend" / "src" / "animevibe", ignore=skip)
    shutil.copytree(source / "fixtures", out / "backend" / "fixtures")
    shutil.copytree(dist, out / "public")
    (out / "app.py").write_text(ENTRYPOINT, encoding="utf-8")
    (out / ".python-version").write_text(f"{PYTHON_VERSION}\n", encoding="utf-8")
    (out / "requirements.txt").write_text(requirements(source), encoding="utf-8")
    (out / "vercel.json").write_text(json.dumps(vercel_config(), indent=2) + "\n", encoding="utf-8")
    pack_index(build, out / INDEX_ARCHIVE)
    titles = check_packed(out / INDEX_ARCHIVE, settings.embedding_model)
    size = sum(
        path.stat().st_size for path in out.rglob("*") if path.is_file() and ".vercel" not in path.parts
    )
    archive = (out / INDEX_ARCHIVE).stat().st_size
    sys.stdout.write(
        f"Staged {out}: {size / 1e6:.1f} MB to upload, index {archive / 1e6:.1f} MB with {titles} titles.\n"
    )


if __name__ == "__main__":
    stage(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else DEPLOY_DIR)

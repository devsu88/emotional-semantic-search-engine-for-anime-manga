"""The public demo on Vercel (intent 0002): its deploy folder, its packed index, its entrypoint.

`make demo-stage` runs `python -m animevibe.demo`, which writes the deploy folder from this working
tree. The folder mirrors the repository's layout, so `config.REPO_ROOT` is its root on Vercel too.
Vercel runs its `app.py`, which calls `vercel_app()`.

Chroma writes to its files even to read them, and a function can write only to its temporary
folder, so every instance unpacks the index there before the app opens it. Only the parts Chroma
writes go there, its SQLite file and the moods' vectors: a bundle this large has its Python
dependencies unpacked into the same folder, and the whole index did not fit next to them ("No
space left on device"). The titles' vectors, which Chroma only reads, stay in the read-only bundle
and are linked in. The rest travels compacted and compressed, as Vercel's Hobby plan uploads at
most 100 MB of files from the CLI.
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

import numpy as np
from fastapi import FastAPI

from animevibe import embeddings, index
from animevibe.api import create_app, load_settings
from animevibe.api.middleware import SECURITY_HEADERS
from animevibe.config import REPO_ROOT, Settings

DEPLOY_DIR = REPO_ROOT / ".vercel-deploy"
INDEX_ARCHIVE = "index.tar.gz"
INDEX_VECTORS = "index-vectors"
"""The titles' vectors, as Chroma wrote them: they stay in the bundle."""
CHROMA_DATABASE = "chroma.sqlite3"
"""Chroma's SQLite file in a build folder."""
PYTHON_VERSION = "3.12"
REGION = "fra1"
MAX_DURATION_S = 300
"""Hobby's maximum. The advisor stops at 60 s (advisor/agent.py), but a search on a free embedder
may wait FREE_TIMEOUT_S a try, three tries (embeddings.py): past the limit Vercel would answer
with a bare 504 instead of the app's error."""
ASSETS_CACHE = "public, max-age=31536000, immutable"
"""For the frontend's files under /assets/, whose names change with their content."""
ENTRYPOINT = '''"""Vercel's entrypoint for the public demo (intent 0002), written by `make demo-stage`."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "backend" / "src"))

from animevibe.demo import vercel_app  # noqa: E402

app = vercel_app()
'''
STAGED_NAMES = frozenset(
    {"app.py", ".vercelignore", ".python-version", "requirements.txt", "vercel.json", "backend", "public"}
    | {INDEX_ARCHIVE, INDEX_VECTORS}
)
"""What `stage` writes at the top of its folder."""
LINK_NAMES = frozenset({".vercel", ".gitignore"})
"""What `vercel link` leaves in the folder, besides a local environment file."""
UPLOAD_IGNORE = """# Written by `make demo-stage`. The CLI's `vercel link` leaves a token in a local
# environment file here: never upload one.
.env*
"""


def titles_vectors(database: Path) -> str:
    """The folder of the titles' vectors in a build: the id of the titles collection's vector
    segment, read from Chroma's own tables. `check_packed` proves the result opens."""
    with closing(sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True)) as connection:
        row = connection.execute(
            "SELECT segments.id FROM segments JOIN collections ON segments.collection = collections.id"
            " WHERE collections.name = ? AND segments.scope = 'VECTOR'",
            (index.TITLES_COLLECTION,),
        ).fetchone()
    if row is None:
        raise ValueError(f"No vectors of the {index.TITLES_COLLECTION} collection in {database}")
    return str(row[0])


def pack_index(build: Path, archive: Path, vectors: Path) -> None:
    """Pack `build` for the demo: the titles' vectors as files under `vectors`, the rest in
    `archive` (gzipped tar) as `builds/<name>/` plus a relative `current` link.

    The SQLite file is compacted first: the ingest leaves tens of MB of free pages in it. The
    build's lock file stays out.
    """
    segment = titles_vectors(build / CHROMA_DATABASE)
    shutil.copytree(build / segment, vectors / segment)
    with tempfile.TemporaryDirectory(prefix="animevibe-pack-") as scratch:
        root = Path(scratch)
        copy = root / index.BUILDS_DIR / build.name
        shutil.copytree(build, copy, ignore=shutil.ignore_patterns(index.IN_USE_FILE, segment))
        with closing(sqlite3.connect(copy / CHROMA_DATABASE)) as database:
            database.execute("VACUUM")
        (root / index.CURRENT_LINK).symlink_to(Path(index.BUILDS_DIR) / build.name)
        with tarfile.open(archive, "w:gz", compresslevel=9) as tar:
            tar.add(root / index.BUILDS_DIR, arcname=index.BUILDS_DIR)
            tar.add(root / index.CURRENT_LINK, arcname=index.CURRENT_LINK)


def unpack_index(archive: Path, vectors: Path, index_dir: Path) -> None:
    """Unpack `archive` as `index_dir` and link the folders under `vectors` into its build, unless
    an earlier start of this instance already did.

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
        (build,) = (scratch / index.BUILDS_DIR).iterdir()
        for segment in vectors.iterdir():
            (build / segment.name).symlink_to(segment.resolve(), target_is_directory=True)
        scratch.rename(index_dir)
    except OSError:
        if not (index_dir / index.CURRENT_LINK).exists():
            raise
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def vercel_app(root: Path = REPO_ROOT, writable: Path | None = None) -> FastAPI:
    """The app as Vercel runs it: home and data folders under /tmp, the index unpacked there, and
    no query cache shared between visitors."""
    writable = writable or Path(tempfile.gettempdir()) / "animevibe"
    os.environ["HOME"] = str(writable)
    os.environ["ANIMEVIBE_DATA_DIR"] = str(writable / "data")
    os.environ["ANIMEVIBE_QUERY_CACHE"] = "0"
    settings = load_settings()
    unpack_index(root / INDEX_ARCHIVE, root / INDEX_VECTORS, settings.index_dir)
    return create_app(settings)


def vercel_config() -> dict[str, Any]:
    """vercel.json. The app sets the security headers on its own answers; the CDN's files get the
    same values here, so the two cannot drift apart."""
    security = [{"key": name, "value": value} for name, value in SECURITY_HEADERS.items()]
    return {
        "$schema": "https://openapi.vercel.sh/vercel.json",
        "framework": "fastapi",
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


def _set_writable(folder: Path, writable: bool) -> None:
    for path in [folder, *folder.rglob("*")]:
        path.chmod((0o755 if path.is_dir() else 0o644) if writable else (0o555 if path.is_dir() else 0o444))


def check_packed(archive: Path, vectors: Path, embedding_model: str) -> tuple[int, int]:
    """Open the packed index the way the demo will, with the vectors read-only as in the bundle,
    and query both collections. The number of titles, and the bytes the temporary folder takes."""
    with tempfile.TemporaryDirectory(prefix="animevibe-check-") as scratch:
        bundled = Path(scratch) / INDEX_VECTORS
        shutil.copytree(vectors, bundled)
        _set_writable(bundled, writable=False)
        try:
            index_dir = Path(scratch) / "index"
            unpack_index(archive, bundled, index_dir)
            template = embeddings.template_version(embedding_model)
            opened = index.open_current(index_dir, embedding_model=embedding_model, template_version=template)
            try:
                if opened.status is not index.IndexStatus.READY or opened.manifest is None:
                    sys.exit(f"The packed index does not open with {embedding_model}: {opened.status.value}.")
                if opened.manifest.partial:
                    sys.exit(
                        "The index is partial (make ingest with --limit): the demo needs the whole catalog."
                    )
                probe = np.ones((1, opened.manifest.vector_size), dtype=np.float32)
                if not opened.query_titles(probe, None) or not opened.mood_similarities(probe):
                    sys.exit("The packed index opens but finds nothing.")
                titles = opened.manifest.catalog.titles
            finally:
                opened.close()
            written = sum(path.stat().st_size for path in index_dir.rglob("*") if not path.is_symlink())
            return titles, written
        finally:
            _set_writable(bundled, writable=True)


def check_target(out: Path) -> None:
    """Staging empties its folder first, so refuse a folder that holds anything neither staging nor
    `vercel link` wrote: the repository or a folder above it, a git checkout, or a folder with other
    files (`python -m animevibe.demo ..`). A stage that stopped halfway leaves a folder it accepts."""
    out = out.resolve()
    if out == REPO_ROOT or out in REPO_ROOT.parents or (out / ".git").exists():
        sys.exit(f"Refusing to stage into {out}: it would empty the repository.")
    foreign = sorted(
        child.name
        for child in (out.iterdir() if out.is_dir() else [])
        if child.name not in STAGED_NAMES | LINK_NAMES and not child.name.startswith(".env")
    )
    if foreign:
        sys.exit(f"Refusing to stage into {out}: `make demo-stage` did not write {', '.join(foreign[:3])}.")


def stage(out: Path = DEPLOY_DIR) -> None:
    """Write the deploy folder: what Vercel uploads, and nothing else (never an environment file
    or the dataset). The folder's `.vercel/`, the CLI's link to the project, is kept; everything
    else in it is deleted first, including what the CLI wrote there."""
    settings = load_settings()
    build = index.current_build(settings.index_dir)
    dist = settings.static_dir
    if build is None:
        sys.exit("No index to deploy: run make ingest.")
    if not (dist / "index.html").is_file():
        sys.exit("No frontend build to deploy: run make build.")
    check_target(out)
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
    # The app on Vercel finds them where the repository keeps them: config.REPO_ROOT is the folder.
    shutil.copytree(settings.fixtures_dir, out / "backend" / "fixtures")
    shutil.copytree(dist, out / "public")
    (out / "app.py").write_text(ENTRYPOINT, encoding="utf-8")
    (out / ".vercelignore").write_text(UPLOAD_IGNORE, encoding="utf-8")
    (out / ".python-version").write_text(f"{PYTHON_VERSION}\n", encoding="utf-8")
    (out / "requirements.txt").write_text(requirements(source), encoding="utf-8")
    (out / "vercel.json").write_text(json.dumps(vercel_config(), indent=2) + "\n", encoding="utf-8")
    pack_index(build, out / INDEX_ARCHIVE, out / INDEX_VECTORS)
    # Vercel sets only ANIMEVIBE_CHAT_MODEL, so the demo embeds its queries with the default model.
    demo_embedder = Settings.model_fields["embedding_model"].default
    titles, written = check_packed(out / INDEX_ARCHIVE, out / INDEX_VECTORS, demo_embedder)
    size = sum(
        path.stat().st_size for path in out.rglob("*") if path.is_file() and ".vercel" not in path.parts
    )
    sys.stdout.write(
        f"Staged {out}: {size / 1e6:.1f} MB to upload, an index of {titles} titles that takes"
        f" {written / 1e6:.1f} MB of the function's temporary folder.\n"
    )


if __name__ == "__main__":
    stage(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else DEPLOY_DIR)

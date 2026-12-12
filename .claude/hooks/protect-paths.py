#!/usr/bin/env python3
"""Claude Code PreToolUse hook: block edits to files that only a tool or the owner may change.

Reads the tool call as JSON on stdin. Exit code 2 blocks the call and shows the reason to Claude.
Kept compatible with Python 3.8, the oldest python3 a machine running it may have.
"""

import json
import os
import sys


def blocked_reason(rel):
    """Why the repo-relative POSIX path must not be edited by hand, or None."""
    if rel == "notebook" or rel.startswith("notebook/"):
        return "notebook/ holds the frozen Kaggle notebook and the repo's first README: never edit them or copy the notebook's code"
    if rel == "data" or rel.startswith("data/"):
        return "data/ holds the dataset and the built index: only `make ingest` writes it"
    if rel.startswith("frontend/src/api/gen/") or rel == "frontend/openapi.json":
        return "generated from the FastAPI schema: change the API, then run `make types`"
    if rel in ("backend/uv.lock", "frontend/package-lock.json"):
        return "lockfiles change only through uv (`uv add`, `uv lock`) or npm (`npm install`)"
    return None


def main():
    data = json.load(sys.stdin)
    tool_input = data.get("tool_input") or {}
    path = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
    if not path:
        return 0
    root = os.path.realpath(os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or os.getcwd())
    target = os.path.realpath(path if os.path.isabs(path) else os.path.join(root, path))
    if not target.startswith(root + os.sep):
        return 0
    rel = os.path.relpath(target, root).replace(os.sep, "/")
    reason = blocked_reason(rel)
    if reason:
        sys.stderr.write("[protect-paths] Blocked edit of %s: %s.\n" % (rel, reason))
        return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # a broken hook must say so, not block silently
        sys.stderr.write("[protect-paths] hook error: %s\n" % exc)
        sys.exit(1)

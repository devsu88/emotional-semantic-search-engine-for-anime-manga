#!/usr/bin/env python3
"""Claude Code PreToolUse hook: block `git commit` and `git push` when the changes hold a credential.

For a commit it scans every change against HEAD, staged or not, and the untracked files git does not
ignore, because a `git add` in the same command may stage them. For a push it scans the commits no
remote has yet. Ignored files, such as backend/.env, are never read. The secret is never printed.
Exit code 2 blocks the call. Kept compatible with Python 3.8.
"""

import json
import os
import re
import subprocess
import sys

GIT_ACTION = re.compile(r"\bgit\b[^|;&\n]*?\s(commit|push)\b")

PATTERNS = [
    ("OpenRouter key", re.compile(r"sk-or-v1-[0-9a-fA-F]{32,}")),
    ("Anthropic key", re.compile(r"sk-ant-[A-Za-z0-9_-]{32,}")),
    ("OpenAI-style key", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{32,}")),
    ("Google API key", re.compile(r"AIza[0-9A-Za-z_-]{35}")),
    ("GitHub token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{60,}")),
    ("Kaggle key", re.compile(r'"key"\s*:\s*"[0-9a-f]{32}"')),
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    (
        "API key assignment",
        re.compile(r"\b(?:OPENROUTER|KAGGLE|OPENAI|ANTHROPIC|GOOGLE)_(?:API_)?KEY\s*[=:]\s*['\"]?[A-Za-z0-9_-]{16,}"),
    ),
]
MAX_FILE_BYTES = 2 * 1024 * 1024


def git(root, *args):
    result = subprocess.run(["git", "-C", root, *args], capture_output=True, text=True, errors="replace")
    return result.stdout if result.returncode == 0 else None


def added_lines(diff_text):
    """(file, line) for each line a unified diff adds."""
    current = "?"
    for line in diff_text.splitlines():
        if line.startswith("+++ "):
            current = line[6:] if line.startswith("+++ b/") else line[4:]
        elif line.startswith("+") and not line.startswith("+++"):
            yield current, line[1:]


def commit_candidates(root):
    diff = git(root, "diff", "HEAD", "--no-color", "--no-ext-diff", "-U0")
    if diff is None:  # no commit yet
        diff = (git(root, "diff", "--cached", "--no-color", "-U0") or "") + (
            git(root, "diff", "--no-color", "-U0") or ""
        )
    yield from added_lines(diff)
    untracked = git(root, "ls-files", "--others", "--exclude-standard", "-z") or ""
    for rel in filter(None, untracked.split("\0")):
        path = os.path.join(root, rel)
        try:
            if os.path.getsize(path) > MAX_FILE_BYTES:
                continue
            with open(path, encoding="utf-8", errors="strict") as handle:
                for line in handle:
                    yield rel, line
        except (OSError, UnicodeDecodeError):
            continue  # unreadable or binary


def push_candidates(root):
    log = git(root, "log", "-p", "--no-color", "--no-ext-diff", "--format=", "--branches", "--not", "--remotes")
    yield from added_lines(log or "")


def find_secret(lines):
    for rel, line in lines:
        for label, pattern in PATTERNS:
            if pattern.search(line):
                return label, rel
    return None


def main():
    data = json.load(sys.stdin)
    command = (data.get("tool_input") or {}).get("command") or ""
    actions = set(GIT_ACTION.findall(command))
    if not actions:
        return 0
    root = os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or os.getcwd()
    for action in sorted(actions):
        lines = commit_candidates(root) if action == "commit" else push_candidates(root)
        found = find_secret(lines)
        if found:
            label, rel = found
            sys.stderr.write(
                "[guard-secrets] Blocked git %s: possible %s in %s. Remove it: keys belong in "
                "backend/.env, which git ignores.\n" % (action, label, rel)
            )
            return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # a broken hook must say so, not block silently
        sys.stderr.write("[guard-secrets] hook error: %s\n" % exc)
        sys.exit(1)

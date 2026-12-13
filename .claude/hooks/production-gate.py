#!/usr/bin/env python3
"""Claude Code PreToolUse hook: the production gate of the public demo (intent 0002, playbook Stage 5).

Claude may deploy previews of the demo on its own. Anything that changes what the demo's production
address serves needs the owner, so the hook makes Claude Code ask before it runs:
- a Vercel CLI command that deploys to production, promotes, rolls back, or moves an alias;
- `make demo-release` and `make demo-rollback`;
- the Vercel MCP tools that do the same.
It never blocks and never reads files. Kept compatible with Python 3.8.
"""

import json
import re
import sys

# `vercel`, `vc`, `npx vercel@…`, and the Makefile's $(VERCEL) once expanded.
VERCEL = re.compile(r"(?:^|[\s;&|(/])(?:vercel|vc)(?:@[\w.-]+)?\s+([^;&|\n]*)")
PRODUCTION_FLAG = re.compile(r"(?:^|\s)(?:--prod|--production|--(?:target|environment)[ =]production)(?:\s|$)")
PRODUCTION_COMMANDS = ("promote", "rollback", "alias", "rolling-release")
MAKE_TARGET = re.compile(r"\bmake\b[^;&|\n]*\bdemo-(?:release|rollback)\b")
MCP_TOOL = re.compile(r"^mcp__.*vercel.*__(\w+)$")
MCP_PRODUCTION = re.compile(r"promote|rollback|alias|rolling_release")


def production_command(command):
    """Why `command` would change production, or None."""
    if MAKE_TARGET.search(command):
        return "it runs a release or rollback target of the Makefile"
    for match in VERCEL.finditer(command):
        rest = match.group(1)
        words = rest.split()
        if words and words[0] in PRODUCTION_COMMANDS:
            return "it runs `vercel %s`" % words[0]
        deploys = not words or words[0] in ("deploy", "redeploy") or words[0][0] in "-./"
        if deploys and PRODUCTION_FLAG.search(" " + rest + " "):
            return "it deploys to production"
    return None


def production_tool(name, arguments):
    match = MCP_TOOL.match(name)
    if not match:
        return None
    action = match.group(1)
    if MCP_PRODUCTION.search(action):
        return "the Vercel tool %s changes production" % action
    if str(arguments.get("target", "")).lower() == "production":
        return "the Vercel tool %s targets production" % action
    return None


def main():
    data = json.load(sys.stdin)
    name = data.get("tool_name") or ""
    arguments = data.get("tool_input") or {}
    if name == "Bash":
        reason = production_command(arguments.get("command") or "")
    else:
        reason = production_tool(name, arguments)
    if reason:
        decision = {
            "hookEventName": "PreToolUse",
            "permissionDecision": "ask",
            "permissionDecisionReason": "Production gate (intent 0002): %s. Only the owner can "
            "authorize it." % reason,
        }
        sys.stdout.write(json.dumps({"hookSpecificOutput": decision}) + "\n")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # a broken gate must say so, and stop the call
        sys.stderr.write("[production-gate] hook error: %s\n" % exc)
        sys.exit(2)

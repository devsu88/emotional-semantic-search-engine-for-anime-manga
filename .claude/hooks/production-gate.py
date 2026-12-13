#!/usr/bin/env python3
"""Claude Code PreToolUse hook: the production gate of the public demo (intent 0002, playbook Stage 5).

Claude may deploy previews of the demo on its own. Anything that changes what the demo's production
address serves needs the owner, so the hook makes Claude Code ask before it runs:
- a Vercel CLI command that deploys to production, redeploys, promotes, rolls back, moves an alias,
  or removes deployments or the project;
- `make demo-release`, `make demo-rollback`, and any make command that passes a production flag;
- the Vercel MCP tools that do the same, pause the project, change its firewall or its attack
  mode, or publish routes and redirects.
It reads line continuations, ignores comments, and looks inside `bash -c`, `eval`, backticks and
`$(...)`. It only asks, and never reads files. A command it cannot parse is judged by its words,
leaning towards asking. If the hook itself fails it exits 2, which blocks the call. Kept compatible
with Python 3.8.
"""

import json
import os
import re
import shlex
import sys

PRODUCTION_COMMANDS = ("promote", "rollback", "alias", "aliases", "rolling-release", "redeploy", "remove", "rm")
# Commands that only read: a production flag on them selects what to show.
READ_ONLY = ("ls", "list", "logs", "inspect", "curl", "httpstat", "whoami", "help", "open", "bisect", "metrics", "traces")
# Global options of the CLI that take a value, so the next word is not the command.
VALUED_OPTIONS = ("--cwd", "--scope", "-S", "--token", "-t", "--team", "-T", "--local-config", "-A", "--global-config", "-Q")
MAKE_TARGETS = ("demo-release", "demo-rollback")
SHELLS = ("bash", "sh", "zsh", "dash")
SHELL_COMMAND = re.compile(r"^-[A-Za-z]*c[A-Za-z]*$")  # -c, -lc, -euxc
ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
SUBSTITUTION = re.compile(r"`([^`]*)`|\$\(([^()]*)\)")
OPERATOR = re.compile(r"^[;&|()<>]+$")
PRODUCTION_FLAG = re.compile(r"^--prod(?:uction)?(?:=|$)|^--(?:target|environment)=production$")
RAW_PROGRAM = re.compile(r"\b(?:vercel|vc|make)\b")
RAW_RISK = re.compile(r"--prod|production|\b(?:promote|rollback|alias|rolling-release|redeploy|remove|rm)\b")
MCP_TOOL = re.compile(r"^mcp__.*vercel.*__(\w+)$")
MCP_PRODUCTION = re.compile(
    r"promote|rollback|alias|rolling_release|redeploy|pause_project|delete_project|delete_deployment"
    r"|remove_deployment|(?:update|put)_firewall_config|attack_challenge_mode"
)
MCP_PUBLISH = ("promote", "restore")  # what update_route_versions and update_bulk_redirect_version do


def simple_commands(command):
    """The words of each simple command: operators split them, as do line breaks. A backslash at a
    line's end continues it, and `#` starts no comment, so the gate reads a comment's words too."""
    text = command.replace("\\\n", "").replace("\n", " ; ")
    lexer = shlex.shlex(text, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    lexer.commenters = ""
    commands, words = [], []
    for token in lexer:
        if OPERATOR.match(token):
            if words:
                commands.append(words)
            words = []
        else:
            words.append(token)
    if words:
        commands.append(words)
    return commands


def program(word):
    """`/usr/bin/vercel` and `vercel@65` are both the Vercel CLI."""
    return os.path.basename(word).split("@", 1)[0]


def production_flag(args):
    for index, word in enumerate(args):
        if PRODUCTION_FLAG.search(word):
            return True
        if word in ("--target", "--environment") and args[index + 1 : index + 2] == ["production"]:
            return True
    return False


def vercel_reason(args):
    """Why `vercel <args>` would change production, or None."""
    index = 0
    while index < len(args) and args[index].startswith("-"):
        index += 2 if args[index] in VALUED_OPTIONS else 1
    command = args[index] if index < len(args) else None
    rest = args[index + 1 :]
    if command in PRODUCTION_COMMANDS:
        return "it runs `vercel %s`" % command
    if command in ("project", "projects") and any(word in ("remove", "rm") for word in rest):
        return "it removes the Vercel project"
    if command not in READ_ONLY and production_flag(args):
        return "it targets production"
    return None


def make_reason(args):
    if any(word in MAKE_TARGETS for word in args):
        return "it runs a release or rollback target of the Makefile"
    if any("--prod" in word or "production" in word for word in args):
        return "it passes a production flag to the Makefile"
    return None


def command_reason(words):
    for index, word in enumerate(words):
        name = program(word)
        args = words[index + 1 :]
        if name in ("vercel", "vc"):
            return vercel_reason(args)
        if name in ("make", "gmake"):
            # Variables set before make reach it too: `ARGS=--prod make demo-preview`.
            return make_reason([word for word in words[:index] if ASSIGNMENT.match(word)] + args)
        if name in SHELLS:
            for position, arg in enumerate(args[:-1]):
                if SHELL_COMMAND.match(arg):
                    return production_command(args[position + 1])
        if name == "eval":
            return production_command(" ".join(args))
    return None


def production_command(command):
    """Why `command` would change production, or None."""
    for match in SUBSTITUTION.finditer(command):
        inner = match.group(1) if match.group(1) is not None else match.group(2)
        reason = production_command(inner)
        if reason:
            return reason
    try:
        commands = simple_commands(command)
    except ValueError:  # unbalanced quotes: judge the words
        if RAW_PROGRAM.search(command) and RAW_RISK.search(command):
            return "it may change production (the gate could not parse the command)"
        return None
    for words in commands:
        reason = command_reason(words)
        if reason:
            return reason
    return None


def production_tool(name, arguments):
    match = MCP_TOOL.match(name)
    if not match:
        return None
    action = match.group(1)
    if MCP_PRODUCTION.search(action):
        return "the Vercel tool %s changes production" % action
    # The tools take their choices at the top or, like create_deployment, inside requestBody.
    for body in (arguments, arguments.get("requestBody")):
        if isinstance(body, str):
            try:
                body = json.loads(body)
            except ValueError:
                body = None
        if not isinstance(body, dict):
            continue
        if str(body.get("target", "")).lower() == "production":
            return "the Vercel tool %s targets production" % action
        if str(body.get("action", "")).lower() in MCP_PUBLISH:
            return "the Vercel tool %s publishes to production" % action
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

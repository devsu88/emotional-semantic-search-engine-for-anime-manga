"""The demo's production gate (`.claude/hooks/production-gate.py`, intent 0002): Claude Code asks the
owner before anything changes what production serves, and stays quiet for previews and reads."""

import importlib.util
import json
import subprocess
import sys

import pytest

from animevibe.config import REPO_ROOT

HOOK = REPO_ROOT / ".claude" / "hooks" / "production-gate.py"
_spec = importlib.util.spec_from_file_location("production_gate", HOOK)
assert _spec is not None
assert _spec.loader is not None
gate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gate)

ASKS = [
    "vercel deploy --prod",
    "vercel --prod",
    'vercel deploy "--prod"',
    "vercel deploy --prod=true",
    "vercel deploy --target production",
    "vercel deploy --target=production",
    "vercel deploy --environment production",
    "vercel --cwd .vercel-deploy deploy --prod",
    "cd .vercel-deploy && timeout 600 vercel deploy --prod --yes > out.txt 2>&1",
    "npx -y vercel@65 deploy --prod",
    "echo staged\nvc --prod",
    "vercel promote https://example.vercel.app",
    "vercel rollback",
    "vercel alias set a.vercel.app b.vercel.app",
    "vercel redeploy https://example.vercel.app",
    "vercel remove https://example.vercel.app --yes",
    "vercel project rm vibe-search",
    "make demo-release ARGS=--yes",
    "make -C . demo-rollback",
    "make demo-preview ARGS=--prod",
    'make demo-preview ARGS="--target production"',
    'make demo-preview VERCEL="vercel --prod"',
    "bash -c 'vercel deploy --prod'",
    "bash -lc 'vercel deploy --prod'",
    "sh -ec 'vercel promote https://x.vercel.app'",
    "echo `vercel deploy --prod`",
    'echo "$(vercel promote dpl_1)"',
    "ARGS=--prod make demo-preview",
    "# release the demo\nvercel deploy --prod",
    "vercel deploy --yes \\\n  --prod",
    "vercel \\\n  promote https://x.vercel.app",
    "make demo-preview \\\n  ARGS=--prod",
    "curl -s https://vibe-search-nine.vercel.app/#top && vercel promote dpl_1",
    "echo 'unbalanced && vercel deploy --prod",
]

QUIET = [
    "vercel deploy",
    "vercel deploy --yes --environment preview --env ANIMEVIBE_OFFLINE=1",
    "vercel deploy --target preview",
    "vercel ls --prod",
    "vercel logs --environment production --since 10m --json",
    "vercel curl /api/meta --deployment https://example.vercel.app -- -sS",
    "vercel env ls production",
    "vercel firewall rules ls",
    "make demo-preview",
    "make demo-preview ARGS='--env ANIMEVIBE_OFFLINE=1'",
    "make check",
    'git commit -m "docs: use vercel deploy --prod for releases"',
    'git commit -m "docs: make demo-release asks the owner first"',
    'git grep -n "vercel deploy --prod"',
    "grep -n demo-release Makefile",
]


@pytest.mark.parametrize("command", ASKS)
def test_production_changes_ask_the_owner(command: str) -> None:
    assert gate.production_command(command)


@pytest.mark.parametrize("command", QUIET)
def test_previews_and_reads_pass(command: str) -> None:
    assert gate.production_command(command) is None


@pytest.mark.parametrize(
    ("tool", "arguments", "asks"),
    [
        ("mcp__plugin_vercel_vercel__request_promote", {}, True),
        ("mcp__plugin_vercel_vercel__request_rollback", {}, True),
        ("mcp__plugin_vercel_vercel__pause_project", {}, True),
        ("mcp__plugin_vercel_vercel__update_firewall_config", {}, True),
        ("mcp__plugin_vercel_vercel__update_attack_challenge_mode", {}, True),
        ("mcp__plugin_vercel_vercel__create_deployment", {"target": "production"}, True),
        (
            "mcp__plugin_vercel_vercel__create_deployment",
            {"requestBody": {"name": "vibe-search", "deploymentId": "dpl_1", "target": "production"}},
            True,
        ),
        (
            "mcp__plugin_vercel_vercel__create_deployment",
            {"requestBody": {"name": "vibe-search", "deploymentId": "dpl_1", "target": "preview"}},
            False,
        ),
        (
            "mcp__plugin_vercel_vercel__update_route_versions",
            {"requestBody": {"id": "v1", "action": "promote"}},
            True,
        ),
        (
            "mcp__plugin_vercel_vercel__update_bulk_redirect_version",
            {"requestBody": {"action": "restore"}},
            True,
        ),
        (
            "mcp__plugin_vercel_vercel__update_route_versions",
            {"requestBody": {"id": "v1", "action": "discard"}},
            False,
        ),
        ("mcp__plugin_vercel_vercel__get_firewall_config", {}, False),
        ("mcp__plugin_vercel_vercel__list_deployments", {}, False),
        ("mcp__other__request_promote", {}, False),
    ],
)
def test_vercel_tools(tool: str, arguments: dict[str, object], asks: bool) -> None:
    assert bool(gate.production_tool(tool, arguments)) is asks


def run_hook(stdin: str) -> subprocess.CompletedProcess[str]:
    # The hook is our own file, run with this interpreter on fixed input.
    return subprocess.run(  # noqa: S603
        [sys.executable, str(HOOK)], input=stdin, capture_output=True, text=True, check=False
    )


def test_the_hook_asks_through_claude_codes_contract() -> None:
    result = run_hook(json.dumps({"tool_name": "Bash", "tool_input": {"command": "make demo-release"}}))
    assert result.returncode == 0
    decision = json.loads(result.stdout)["hookSpecificOutput"]
    assert decision["hookEventName"] == "PreToolUse"
    assert decision["permissionDecision"] == "ask"
    quiet = run_hook(json.dumps({"tool_name": "Bash", "tool_input": {"command": "make check"}}))
    assert (quiet.returncode, quiet.stdout) == (0, "")


def test_a_broken_gate_stops_the_call() -> None:
    result = run_hook("not json")
    assert result.returncode == 2
    assert "[production-gate] hook error" in result.stderr

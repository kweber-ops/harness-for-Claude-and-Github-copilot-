"""One adapter per harness: how to start it headless, and how to read what it printed.

Every adapter answers the same four questions, so the runner can treat harnesses alike:

    version()    which build ran (recorded with every result; harnesses change weekly)
    command()    the argv and environment for one unattended run on one task
    transcript() the run as a flat list of turns, for reading afterwards
    SYNC_TARGET  which files tools/sync.py must render for this harness to see the harness tree

Rules all of them follow, each learned from a run on this machine or from the tool's own docs:

* Standard input is closed. OpenCode waits forever on an open pipe; nothing here needs input.
* Every harness gets its own empty home and config directory, so a run never sees the settings,
  sessions or caches of the machine it happens to run on, or of the previous trial.
* The model and the effort level are set explicitly and identically. Harnesses pick different
  defaults (Goose sends "high" when unset, the API default for Sonnet 5.6 is "medium"), and effort
  moves both quality and cost.
* The harness talks to the wiretap, with a placeholder key. See wiretap.py.
* Tool calls are approved automatically. The workspace is a throwaway copy; that, and not a
  permission prompt, is what keeps a run from doing harm.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PASS_THROUGH = ("PATH", "LANG", "LC_ALL", "TZ", "HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY", "https_proxy", "no_proxy", "SSL_CERT_FILE", "NODE_EXTRA_CA_CERTS", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE", "TMPDIR", "SystemRoot")


def base_env(home: Path) -> dict[str, str]:
    """A small, explicit environment: no credentials and no settings leak in from the caller."""
    env = {name: os.environ[name] for name in PASS_THROUGH if name in os.environ}
    env.update(HOME=str(home), TERM="dumb", NO_COLOR="1")
    return env


def _version(argv: list[str]) -> str:
    try:
        out = subprocess.run(argv, capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
        match = re.search(r"\d+\.\d+\.\d+[\w.-]*", out.stdout + out.stderr)
        return match.group(0).rstrip(".-") if match else "unknown"
    except (OSError, subprocess.TimeoutExpired):
        return "not installed"


def _lines(path: Path):
    try:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if line.startswith("{"):
                try:
                    yield json.loads(line)
                except ValueError:
                    continue
    except OSError:
        return


def _pretty(value) -> str:
    return value if isinstance(value, str) else json.dumps(value, indent=2, ensure_ascii=False)


class Adapter:
    name = ""
    binary = ""
    SYNC_TARGET: str | None = None

    def available(self) -> bool:
        return shutil.which(self.binary) is not None

    def version(self) -> str:
        return _version([self.binary, "--version"])

    def command(self, prompt: str, workspace: Path, home: Path, tap_url: str, key: str, *, model: str, effort: str, harness_dir: Path | None) -> tuple[list[str], dict[str, str]]:
        raise NotImplementedError

    def transcript(self, stdout: Path, run_dir: Path) -> list[dict]:
        raise NotImplementedError


class SdkHarness(Adapter):
    """This repository's own harness. It reads the harness tree directly, so nothing is rendered."""

    name = "sdk"
    binary = sys.executable

    def version(self) -> str:
        import anthropic

        return f"sdk_harness on anthropic {anthropic.__version__}"

    def command(self, prompt, workspace, home, tap_url, key, *, model, effort, harness_dir):
        env = base_env(home)
        env.update(ANTHROPIC_API_KEY=key, ANTHROPIC_BASE_URL=tap_url)
        # The module is found through a path given on the command line, not through PYTHONPATH:
        # the agent's shell inherits the environment, and the repository holds the hidden tests.
        boot = "import runpy, sys; sys.path.insert(0, sys.argv.pop(1)); runpy.run_module('sdk_harness', run_name='__main__')"
        argv = [sys.executable, "-c", boot, str(REPO), "run", prompt, "--workspace", str(workspace), "--model", model, "--effort", effort, "--json", "--trace", str(home.parent / "trace.jsonl")]
        # The stock variant is the bare loop: two built-in tools and a five-line system prompt.
        argv += ["--harness-dir", str(harness_dir)] if harness_dir else ["--no-subagents"]
        return argv, env

    def transcript(self, stdout, run_dir):
        turns = []
        for event in _lines(run_dir / "trace.jsonl"):
            kind = event.get("type")
            label = "" if event.get("agent") in (None, "main") else f"[{event['agent']}] "
            if kind in ("system", "user", "assistant"):
                turns.append({"role": kind, "content": label + event.get("text", "")})
            elif kind == "tool_call":
                turns.append({"role": "tool_call", "name": event.get("name", ""), "content": label + _pretty(event.get("input", {}))})
            elif kind == "tool_result":
                turns.append({"role": "tool_result", "name": event.get("name", ""), "content": label + ("[error] " if event.get("is_error") else "") + event.get("content", "")})
        return turns


class ClaudeCode(Adapter):
    name = "claude-code"
    binary = "claude"
    SYNC_TARGET = "claude"

    def command(self, prompt, workspace, home, tap_url, key, *, model, effort, harness_dir):
        env = base_env(home)
        # A fresh config directory is the documented way to run without the user's own settings,
        # memory, plugins and login. With -p an API key in the environment is always used.
        env.update(ANTHROPIC_API_KEY=key, ANTHROPIC_BASE_URL=tap_url, CLAUDE_CONFIG_DIR=str(home / ".claude"), CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1")
        argv = [
            "claude", "-p", prompt,
            "--output-format", "stream-json", "--verbose",
            "--model", model, "--effort", effort,
            # -p starts in manual mode: without these, tool calls that need approval are denied.
            "--permission-mode", "acceptEdits", "--allowedTools", "Bash,Edit,Write,Read,Glob,Grep,Skill,Task",
            "--permission-prompts", "none", "--no-session-persistence",
        ]  # fmt: skip
        return argv, env

    def transcript(self, stdout, run_dir):
        turns = []
        for event in _lines(stdout):
            kind = event.get("type")
            message = event.get("message")
            content = message.get("content") if isinstance(message, dict) else None
            if kind == "assistant" and isinstance(content, list):
                for block in content:
                    if not isinstance(block, dict):
                        continue
                    if block.get("type") == "text" and block.get("text", "").strip():
                        turns.append({"role": "assistant", "content": block["text"]})
                    elif block.get("type") == "tool_use":
                        turns.append({"role": "tool_call", "name": block.get("name", ""), "content": _pretty(block.get("input", {}))})
            elif kind == "user" and isinstance(content, list):
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "tool_result":
                        body = block.get("content")
                        text = body if isinstance(body, str) else "\n".join(part.get("text", "") for part in body or [] if isinstance(part, dict))
                        turns.append({"role": "tool_result", "content": ("[error] " if block.get("is_error") else "") + text})
            elif kind == "result" and event.get("is_error"):
                turns.append({"role": "assistant", "content": f"[the run ended with an error: {event.get('subtype')}]"})
        return turns


class CopilotCli(Adapter):
    """GitHub Copilot CLI, the runtime behind VS Code's Copilot harness, on a model you bring.

    With a custom provider and COPILOT_OFFLINE the CLI needs no GitHub sign-in and no Copilot
    plan: the requests go to the Claude API with your key and are billed there.
    """

    name = "copilot"
    binary = "copilot"
    SYNC_TARGET = "copilot"

    def command(self, prompt, workspace, home, tap_url, key, *, model, effort, harness_dir):
        env = base_env(home)
        env.update(
            COPILOT_HOME=str(home / ".copilot"), COPILOT_CACHE_HOME=str(home / ".cache"),
            COPILOT_PROVIDER_TYPE="anthropic", COPILOT_PROVIDER_BASE_URL=tap_url, COPILOT_PROVIDER_API_KEY=key,
            COPILOT_MODEL=model, COPILOT_OFFLINE="true", COPILOT_AUTO_UPDATE="false",
            # In prompt mode the CLI skips a repository's hooks unless told otherwise.
            GITHUB_COPILOT_PROMPT_MODE_REPO_HOOKS="true",
        )  # fmt: skip
        argv = ["copilot", "-p", prompt, "--allow-all-tools", "--no-ask-user", "--no-auto-update", "--output-format", "json", "--reasoning-effort", effort]
        return argv, env

    def transcript(self, stdout, run_dir):
        turns = []
        for event in _lines(stdout):
            kind, data = event.get("type"), event.get("data") or {}
            if kind == "user.message":
                turns.append({"role": "user", "content": data.get("content", "")})
            elif kind == "assistant.message":
                if (data.get("content") or "").strip():
                    turns.append({"role": "assistant", "content": data["content"]})
                for request in data.get("toolRequests") or []:
                    turns.append({"role": "tool_call", "name": request.get("name", ""), "content": _pretty(request.get("arguments", {}))})
            elif kind == "tool.execution_complete":
                result = data.get("result") or {}
                turns.append({"role": "tool_result", "content": ("" if data.get("success", True) else "[error] ") + str(result.get("content", ""))})
        return turns


class Goose(Adapter):
    name = "goose"
    binary = "goose"
    SYNC_TARGET = "goose"

    def command(self, prompt, workspace, home, tap_url, key, *, model, effort, harness_dir):
        env = base_env(home)
        root = home / "goose"
        self._seed_catalog(root)
        env.update(
            ANTHROPIC_API_KEY=key, ANTHROPIC_HOST=tap_url,
            GOOSE_PATH_ROOT=str(root),        # config, data and state all under the run's own directory
            GOOSE_DISABLE_KEYRING="1",        # no keyring in containers and CI
            GOOSE_PROVIDER="anthropic", GOOSE_MODEL=model,
            GOOSE_MODE="auto",                # a headless run aborts when a tool needs approval
            GOOSE_THINKING_EFFORT=effort,     # unset means "high" for Claude models
            GOOSE_DISABLE_SESSION_NAMING="true",  # naming a session is an extra model call
            # A model newer than the built-in catalog falls back to 4,096 output tokens until the
            # catalog refresh lands, so the limits are stated instead of left to timing.
            GOOSE_MAX_TOKENS="64000", GOOSE_CONTEXT_LIMIT="1000000",
        )  # fmt: skip
        argv = ["goose", "run", "-q", "--no-session", "--max-turns", "100", "--output-format", "stream-json", "-t", prompt]
        return argv, env

    _CATALOG_CACHE = Path.home() / ".cache" / "agent-runs" / "goose-model-catalog"

    def _seed_catalog(self, root: Path) -> None:
        """Goose fetches its model catalog in the background on first start. Until it lands, the
        first request of a run goes out without an effort setting. Reusing a catalog fetched by an
        earlier run makes the first request of every trial identical."""
        target = root / "data" / "model_catalog"
        if self._CATALOG_CACHE.is_dir() and not target.exists():
            shutil.copytree(self._CATALOG_CACHE, target)

    def keep_catalog(self, home: Path) -> None:
        source = home / "goose" / "data" / "model_catalog"
        if source.is_dir() and not self._CATALOG_CACHE.exists():
            self._CATALOG_CACHE.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(source, self._CATALOG_CACHE)

    def transcript(self, stdout, run_dir):
        turns = []
        pending = ""
        for event in _lines(stdout):
            if event.get("type") != "message":
                continue
            message = event.get("message") or {}
            for item in message.get("content") or []:
                kind = item.get("type")
                if kind == "text":
                    if message.get("role") == "assistant":
                        pending += item.get("text", "")  # text arrives in small pieces
                    else:
                        turns.append({"role": "user", "content": item.get("text", "")})
                    continue
                if pending.strip():
                    turns.append({"role": "assistant", "content": pending})
                pending = ""
                if kind == "toolRequest":
                    call = (item.get("toolCall") or {}).get("value") or {}
                    turns.append({"role": "tool_call", "name": call.get("name", ""), "content": _pretty(call.get("arguments", {}))})
                elif kind == "toolResponse":
                    result = item.get("toolResult") or {}
                    value = result.get("value") or {}
                    parts = value.get("content") if isinstance(value, dict) else value
                    text = "\n".join(p.get("text", "") for p in parts or [] if isinstance(p, dict))
                    turns.append({"role": "tool_result", "content": ("[error] " if result.get("status") == "error" or (isinstance(value, dict) and value.get("isError")) else "") + text})
        if pending.strip():
            turns.append({"role": "assistant", "content": pending})
        return turns


class OpenCode(Adapter):
    """OpenCode 1.x, the generation Harness² drives. (OpenCode 2 has different flags and config.)"""

    name = "opencode"
    binary = "opencode"
    SYNC_TARGET = "opencode"

    def command(self, prompt, workspace, home, tap_url, key, *, model, effort, harness_dir):
        env = base_env(home)
        xdg = home / "xdg"
        env.update(
            ANTHROPIC_API_KEY=key, ANTHROPIC_BASE_URL=tap_url + "/v1",
            XDG_CONFIG_HOME=str(xdg / "config"), XDG_DATA_HOME=str(xdg / "data"), XDG_STATE_HOME=str(xdg / "state"), XDG_CACHE_HOME=str(xdg / "cache"),
        )  # fmt: skip
        # When a project has a .opencode/ directory, OpenCode installs its plugin package into it
        # with npm before the session starts (about 64 MB). With an empty npm cache that took
        # between ten seconds and six minutes here, all of it counted as the trial's time. A cache
        # shared between trials is what a machine that has run OpenCode before looks like.
        env["NPM_CONFIG_CACHE"] = str(self._MODELS_CACHE.parent / "npm")
        if self._MODELS_CACHE.is_file():
            # OpenCode downloads its model list from models.dev when a run starts. A run that
            # begins before the download lands ends with "Unexpected server error" and no request
            # at all (seen here on the first run after a pause). A saved copy removes the race.
            env["OPENCODE_MODELS_PATH"] = str(self._MODELS_CACHE)
        # --title: without one, OpenCode asks a small model to name the session (one more call).
        argv = ["opencode", "run", prompt, "--model", f"anthropic/{model}", "--variant", effort, "--format", "json", "--auto", "--title", "bench"]
        return argv, env

    _MODELS_CACHE = Path.home() / ".cache" / "agent-runs" / "opencode-models.json"

    def keep_catalog(self, home: Path) -> None:
        source = home / "xdg" / "cache" / "opencode" / "models.json"
        if source.is_file() and source.stat().st_size > 1000 and not self._MODELS_CACHE.exists():
            self._MODELS_CACHE.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, self._MODELS_CACHE)

    def transcript(self, stdout, run_dir):
        turns = []
        for event in _lines(stdout):
            part = event.get("part") if isinstance(event.get("part"), dict) else {}
            kind = event.get("type")
            if kind == "text" and part.get("text", "").strip():
                turns.append({"role": "assistant", "content": part["text"]})
            elif kind == "tool_use":
                state = part.get("state") or {}
                turns.append({"role": "tool_call", "name": part.get("tool", ""), "content": _pretty(state.get("input", {}))})
                failed = state.get("status") == "error"
                turns.append({"role": "tool_result", "content": ("[error] " if failed else "") + str(state.get("error") if failed else state.get("output", ""))})
            elif kind == "error":
                turns.append({"role": "assistant", "content": f"[error] {_pretty(event.get('error'))}"})
        return turns


ADAPTERS: dict[str, Adapter] = {adapter.name: adapter for adapter in (SdkHarness(), ClaudeCode(), CopilotCli(), Goose(), OpenCode())}

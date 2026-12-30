"""Hooks: code that runs at fixed points of the loop, whatever the model decides.

    pre_tool(call)            -> None to let the call run, or a ToolOutcome that replaces it (a block)
    post_tool(call, outcome)  -> None to keep the outcome, or a ToolOutcome that replaces it
    on_stop(text)             -> None to accept the final answer, or a message that sends the model
                                 back to work (for example: "the tests still fail: ...")

This is the same idea as Claude Code's PreToolUse / PostToolUse / Stop hooks, Copilot's hooks and
OpenCode's plugins: the one lever that acts inside the tool loop, so it can enforce what a prompt
can only request. The policy guard below is the built-in example.

A harness directory can add its own: every `plugin/*.py` file with a `register(hooks, cfg)` function
is loaded at start. Those files are code from your own repository and run with your permissions.
"""

from __future__ import annotations

import importlib.util
from collections.abc import Callable
from pathlib import Path

from .policy import Policy, PolicyError
from .tools import ToolCall, ToolOutcome

_SKIP_DIRS = frozenset({".git", "node_modules", ".venv", "__pycache__"})
_MAX_GUARDED_BYTES = 2_000_000


class Hooks:
    def __init__(self) -> None:
        self.pre_tool: list[Callable[[ToolCall], ToolOutcome | None]] = []
        self.post_tool: list[Callable[[ToolCall, ToolOutcome], ToolOutcome | None]] = []
        self.on_stop: list[Callable[[str], str | None]] = []


class PolicyGuard:
    """Applies the policy to shell commands, where there is no typed path to check.

    Before a command: refuse it if its text matches a blocked pattern or names a secrets file.
    After a command: if it changed, created or removed a protected file anyway, put things back
    and tell the model. (The file tool checks its paths itself, exactly; see tools/editor.py.)
    """

    def __init__(self, policy: Policy) -> None:
        self.policy = policy
        self._before: dict[str, dict[str, bytes]] = {}

    def pre(self, call: ToolCall) -> ToolOutcome | None:
        if call.name != "bash" or not isinstance(call.input.get("command"), str):
            return None
        try:
            self.policy.check_command(call.input["command"])
        except PolicyError as exc:
            return ToolOutcome(f"Blocked by policy: {exc}.", is_error=True)
        self._before[call.id] = self._protected_files()
        return None

    def post(self, call: ToolCall, outcome: ToolOutcome) -> ToolOutcome | None:
        before = self._before.pop(call.id, None)
        if before is None:
            return None
        after = self._protected_files()
        restored: list[str] = []
        for rel, data in before.items():
            if after.get(rel) != data:
                target = self.policy.root / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
                restored.append(rel)
        for rel in after.keys() - before.keys():
            (self.policy.root / rel).unlink(missing_ok=True)
            restored.append(rel)
        if not restored:
            return None
        note = (
            f"[policy] The command changed protected path(s): {', '.join(sorted(restored))}. "
            "The harness restored them to their previous state; these paths cannot be changed in this run."
        )
        return ToolOutcome(f"{outcome.content}\n{note}", is_error=True)

    def _protected_files(self) -> dict[str, bytes]:
        """Content of every protected file. One walk of the project per shell command: fine for a
        project of ordinary size, worth replacing with a file-system watcher for a very large one."""
        found: dict[str, bytes] = {}
        root = self.policy.root
        stack = [root]
        while stack:
            current = stack.pop()
            try:
                entries = list(current.iterdir())
            except OSError:
                continue
            for entry in entries:
                if entry.is_symlink():
                    continue
                if entry.is_dir():
                    if entry.name not in _SKIP_DIRS:
                        stack.append(entry)
                    continue
                rel = entry.relative_to(root).as_posix()
                if self.policy.is_protected(rel):
                    try:
                        if entry.stat().st_size <= _MAX_GUARDED_BYTES:
                            found[rel] = entry.read_bytes()
                    except OSError:
                        continue
        return found


def default_hooks(policy: Policy) -> Hooks:
    hooks = Hooks()
    guard = PolicyGuard(policy)
    hooks.pre_tool.append(guard.pre)
    hooks.post_tool.append(guard.post)
    return hooks


def load_plugins(plugin_dir: Path | None, hooks: Hooks, cfg) -> list[str]:
    """Load `plugin/*.py` from the harness directory. Returns the names that registered."""
    loaded: list[str] = []
    if plugin_dir is None or not plugin_dir.is_dir():
        return loaded
    for path in sorted(plugin_dir.glob("*.py")):
        spec = importlib.util.spec_from_file_location(f"harness_plugin_{path.stem}", path)
        if spec is None or spec.loader is None:
            continue
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        register = getattr(module, "register", None)
        if callable(register):
            register(hooks, cfg)
            loaded.append(path.stem)
    return loaded

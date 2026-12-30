#!/usr/bin/env python3
"""Check one tool call against the policy before it runs. Called by each harness's pre-tool hook.

    python3 guard.py --harness claude|copilot|goose|opencode  < tool-call.json

The harness sends a JSON description of the call on standard input. This script reads policy.toml
(next to it, or one directory up) and answers in the protocol that harness expects:

    claude, goose, opencode   deny = exit code 2 with the reason on standard error
    copilot                   deny = {"permissionDecision": "deny", ...} on standard output

It only ever denies or stays silent. It never prints "allow": approving a call is the harness's
own permission system's job, and a hook that approves would switch that system off.

What it checks: shell commands against the blocked patterns and for names of secrets files; file
paths against the secret and protected globs. It is a tripwire that stops mistakes, not a sandbox.
If it cannot understand its input it lets the call through and says so on standard error, because
a guard that blocks everything when confused gets removed.

Standard library only (Python 3.11+ for tomllib; older versions fall back to the built-in rules).
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import sys
from pathlib import Path

SECRET = (".env", ".env.*", "*.pem", "id_rsa*", "id_ed25519*")
SECRET_EXCEPTIONS = (".env.example", ".env.sample", ".env.template")
DENY = (
    (r"\bgit\s+push\b[^\n;|&]*\s(--force\b|--force-with-lease\b|-f\b)", "force-pushing rewrites history other people rely on"),
    (r"\brm\s+(-[a-zA-Z]*[rR][a-zA-Z]*\s+)+(--no-preserve-root\s+)?/(\s|$)", "it deletes the filesystem root"),
    (r"\b(curl|wget)\b[^\n;&]*\|\s*(sudo\s+)?(ba|z|da)?sh\b", "it runs a script straight from the network"),
)
READ_ONLY_TOOLS = frozenset({"read", "view", "glob", "grep", "ls", "list", "tree", "search", "read_image", "notebookread", "webfetch", "websearch"})
SHELL_TOOLS = frozenset({"bash", "shell", "powershell", "run_in_terminal", "execute", "developer__shell"})
_WORD = re.compile(r"[^\s;|&<>()'\"`$=,]+")


def load_policy(explicit: str | None) -> dict:
    here = Path(__file__).resolve().parent
    candidates = [Path(explicit)] if explicit else [here / "policy.toml", here.parent / "policy.toml"]
    policy = {"secret": SECRET, "protected": (), "deny": DENY}
    for path in candidates:
        if not path.is_file():
            continue
        try:
            import tomllib

            with path.open("rb") as fh:
                data = tomllib.load(fh)
        except Exception as exc:  # unreadable policy: keep the built-in rules rather than none
            print(f"guard: could not read {path} ({exc}); using built-in rules", file=sys.stderr)
            break
        paths = data.get("paths", {})
        policy["secret"] = tuple(paths.get("secret", SECRET))
        policy["protected"] = tuple(paths.get("protected", ()))
        rules = data.get("commands", {}).get("deny")
        if rules is not None:
            policy["deny"] = tuple((r["pattern"], r.get("reason", "the policy blocks it")) for r in rules)
        break
    return policy


def matches(rel: str, patterns) -> bool:
    name = rel.rsplit("/", 1)[-1]
    for pattern in patterns:
        if pattern.endswith("/**") and (rel == pattern[:-3] or rel.startswith(pattern[:-2])):
            return True
        if fnmatch.fnmatchcase(rel, pattern) or ("/" not in pattern and fnmatch.fnmatchcase(name, pattern)):
            return True
    return False


def is_secret(rel: str, policy: dict) -> bool:
    return rel.rsplit("/", 1)[-1] not in SECRET_EXCEPTIONS and matches(rel, policy["secret"])


def normalise(payload: dict) -> tuple[str, dict]:
    """Tool name and arguments, whatever the harness calls them."""
    name = ""
    for key in ("tool_name", "toolName", "tool", "name"):
        if isinstance(payload.get(key), str):
            name = payload[key]
            break
    args: object = {}
    for key in ("tool_input", "toolArgs", "arguments", "input", "args"):
        if key in payload:
            args = payload[key]
            break
    if isinstance(args, str):  # some harnesses send the arguments as a JSON string
        try:
            args = json.loads(args)
        except json.JSONDecodeError:
            args = {"command": args}
    return name, args if isinstance(args, dict) else {}


def decide(payload: dict, policy: dict, root: Path) -> str | None:
    """The reason to deny this call, or None to stay out of the way."""
    name, args = normalise(payload)
    tool = name.lower().rsplit("__", 1)[-1]

    command = args.get("command") or args.get("cmd")
    if isinstance(command, list):
        command = " ".join(str(part) for part in command)
    if isinstance(command, str) and (tool in SHELL_TOOLS or not any(k in args for k in ("path", "file_path", "filePath"))):
        for pattern, reason in policy["deny"]:
            if re.search(pattern, command):
                return f"the command is blocked because {reason}"
        for word in _WORD.findall(command):
            if is_secret(word.removeprefix("./"), policy):
                return f"the command refers to {word}, a secrets file the agent does not read or change"
        return None

    raw = next((args[k] for k in ("file_path", "path", "filePath", "notebook_path") if isinstance(args.get(k), str)), None)
    if raw is None:
        return None
    full = (Path(raw) if os.path.isabs(raw) else root / raw).resolve()
    try:
        rel = full.relative_to(root).as_posix()
    except ValueError:
        rel = full.name  # outside the project: only file-name rules (secrets) can apply
    if is_secret(rel, policy):
        return f"{rel} is a secrets file; the policy does not let the agent read or change it"
    if tool not in READ_ONLY_TOOLS and matches(rel, policy["protected"]):
        return f"{rel} is a protected path; the policy does not allow changing it"
    return None


def _audit(payload: dict, reason: str | None) -> None:
    """With HARNESS_GUARD_LOG set, append one line per decision: proof that the hook ran."""
    log = os.environ.get("HARNESS_GUARD_LOG")
    if not log:
        return
    name, _ = normalise(payload)
    try:
        with open(log, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"tool": name, "decision": "deny" if reason else "pass", "reason": reason or ""}) + "\n")
    except OSError:
        pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check one tool call against the harness policy.")
    parser.add_argument("--harness", choices=("claude", "copilot", "goose", "opencode"), default="claude")
    parser.add_argument("--policy", help="path to policy.toml (default: next to this script, or one directory up)")
    parser.add_argument("--root", help="project directory (default: cwd or working_dir from the payload, or the current directory)")
    args = parser.parse_args(argv)

    try:
        payload = json.loads(sys.stdin.read() or "{}")
        if not isinstance(payload, dict):
            raise ValueError("expected a JSON object")
    except ValueError as exc:
        print(f"guard: input not understood ({exc}); letting the call through", file=sys.stderr)
        return 0

    try:
        root = Path(args.root or payload.get("cwd") or payload.get("working_dir") or os.getcwd()).resolve()
        reason = decide(payload, load_policy(args.policy), root)
    except Exception as exc:  # a bug here must not block all work; Copilot treats any non-zero exit as a deny
        print(f"guard: internal error ({type(exc).__name__}: {exc}); letting the call through", file=sys.stderr)
        return 0
    _audit(payload, reason)
    if reason is None:
        return 0
    message = f"Blocked by the harness policy: {reason}. Choose another way to reach the goal; repeating the call will be blocked again."
    if args.harness == "copilot":
        print(json.dumps({"permissionDecision": "deny", "permissionDecisionReason": message}))
        return 0
    print(message, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Render the harness tree into the files each harness reads.

    python tools/sync.py                         # write into this repository
    python tools/sync.py --check                 # exit 1 if the generated files are out of date
    python tools/sync.py --dest ../other-repo    # install the harness into another repository
    python tools/sync.py --targets goose         # only the files one harness needs

`harness/` is the only place to edit. Every harness finds the same content under its own names:

    source in harness/                 written to                                read by
    ---------------------------------  ----------------------------------------  --------------------------------
    systemprompt, guardrails,          AGENTS.md (a marked block)                Copilot, Goose, OpenCode, Codex,
      memory, tool guidance                                                       Claude Code 2.1.277+ when there
                                                                                  is no CLAUDE.md
    skills/<name>/                     .agents/skills/<name>/                    Copilot, Goose, OpenCode, Codex
                                       .claude/skills/<name>/                    Claude Code
    sub_agents/<name>/AGENT.md         .claude/agents/<name>.md                  Claude Code
                                       .github/agents/<name>.agent.md            Copilot
                                       .agents/agents/<name>.md                  Goose
                                       .opencode/agent/<name>.md                 OpenCode 1.x (what Harness² runs)
    scripts/guard.py + policy.toml     .agents/plugins/harness-guard/scripts/    every hook below
    (hook wiring, generated)           .claude/settings.json  (PreToolUse)       Claude Code
                                       .github/hooks/harness-guard.json          Copilot CLI, VS Code, cloud agent
                                       .agents/plugins/harness-guard/hooks/      Goose
    plugin/<name>.ts                   .opencode/plugin/<name>.ts                OpenCode 1.x (calls the guard)

Generated files are committed, so a harness works without running anything. A manifest
(.agents/harness-manifest.json) records what was generated; `--check` uses it to catch both a
stale render and a hand edit, and a later run removes files whose source was deleted.

Standard library only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TARGETS = ("claude", "copilot", "goose", "opencode")
MANIFEST = ".agents/harness-manifest.json"
BEGIN = "<!-- harness:begin (generated from harness/ by tools/sync.py; edit the source, then run it again) -->"
END = "<!-- harness:end -->"
GUARD_DIR = ".agents/plugins/harness-guard"
ALWAYS_ON = ("systemprompt.md", "guardrails.md", "LongTermMEMORY.md", "tool_descriptions/tool_guidance.md")


# ---- reading the source tree ----------------------------------------------------------------------


def strip_comments(text: str) -> str:
    out, rest = [], text
    while True:
        start = rest.find("<!--")
        if start == -1:
            out.append(rest)
            break
        out.append(rest[:start])
        end = rest.find("-->", start)
        if end == -1:
            break
        rest = rest[end + 3 :]
    return "".join(out).strip()


def frontmatter(text: str) -> tuple[dict[str, str], str]:
    if not text.startswith("---"):
        return {}, text
    end = text.find("\n---", 3)
    if end == -1:
        return {}, text
    meta: dict[str, str] = {}
    current = None
    for line in text[3:end].splitlines():
        if not line.strip():
            continue
        if not line[0].isspace() and ":" in line:
            key, _, value = line.partition(":")
            current = key.strip()
            meta[current] = value.strip().strip("\"'").lstrip(">|").strip()
        elif current:
            meta[current] = f"{meta[current]} {line.strip()}".strip()
    return meta, text[end + 4 :].lstrip("\n")


def instructions(harness: Path) -> str:
    parts = [text for name in ALWAYS_ON if (harness / name).is_file() and (text := strip_comments((harness / name).read_text(encoding="utf-8")))]
    return "\n\n".join(parts)


def skills(harness: Path) -> dict[str, dict[str, bytes]]:
    """skill name -> {path inside the skill directory: content}"""
    found: dict[str, dict[str, bytes]] = {}
    root = harness / "skills"
    if root.is_dir():
        for skill_md in sorted(root.glob("*/SKILL.md")):
            folder = skill_md.parent
            found[folder.name] = {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}
    return found


def subagents(harness: Path) -> dict[str, tuple[dict[str, str], str]]:
    found = {}
    root = harness / "sub_agents"
    if root.is_dir():
        for agent_md in sorted(root.glob("*/AGENT.md")):
            meta, body = frontmatter(agent_md.read_text(encoding="utf-8"))
            found[agent_md.parent.name] = (meta, body.strip() + "\n")
    return found


# ---- rendering ------------------------------------------------------------------------------------


def _agent_file(fields: dict[str, str], body: str) -> bytes:
    header = "\n".join(f"{key}: {value}" for key, value in fields.items())
    return f"---\n{header}\n---\n\n{body}".encode()


def render(harness: Path, targets: tuple[str, ...] = TARGETS) -> dict[str, bytes]:
    """Every generated file as {relative path: content}. AGENTS.md and .claude/settings.json are
    merged into existing files by `apply`; here they hold only the part this tool owns."""
    files: dict[str, bytes] = {}
    files["AGENTS.md"] = f"{BEGIN}\n{instructions(harness)}\n{END}\n".encode()

    for name, content in skills(harness).items():
        for rel, data in content.items():
            if set(targets) & {"copilot", "goose", "opencode"}:
                files[f".agents/skills/{name}/{rel}"] = data
            if "claude" in targets:
                files[f".claude/skills/{name}/{rel}"] = data

    for name, (meta, body) in subagents(harness).items():
        described = {"name": meta.get("name", name), "description": meta.get("description", "")}
        if "claude" in targets:
            files[f".claude/agents/{name}.md"] = _agent_file(described, body)
        if "copilot" in targets:
            files[f".github/agents/{name}.agent.md"] = _agent_file(described, body)
        if "goose" in targets:
            files[f".agents/agents/{name}.md"] = _agent_file(described, body)
        if "opencode" in targets:
            files[f".opencode/agent/{name}.md"] = _agent_file({"description": described["description"], "mode": "subagent"}, body)

    if "opencode" in targets and (harness / "plugin").is_dir():
        # OpenCode has no hook files: code in its tool loop is a plugin. (*.py files in plugin/
        # are hooks for the SDK harness, which loads them itself.)
        for plugin in sorted((harness / "plugin").glob("*.ts")):
            files[f".opencode/plugin/{plugin.name}"] = plugin.read_bytes()

    guard = harness / "scripts" / "guard.py"
    if guard.is_file():
        files[f"{GUARD_DIR}/scripts/guard.py"] = guard.read_bytes()
        if (harness / "policy.toml").is_file():
            files[f"{GUARD_DIR}/scripts/policy.toml"] = (harness / "policy.toml").read_bytes()
        files[f"{GUARD_DIR}/plugin.json"] = _json(
            {"name": "harness-guard", "version": "0.1.0", "description": "Checks tool calls against the harness policy before they run."}
        )
        if "goose" in targets:
            # Goose runs hook commands with `sh -c` and sets PLUGIN_ROOT. on_failure stays at its
            # default (allow): a broken guard must not stop all work. Set it to "block" for
            # policies you depend on.
            files[f"{GUARD_DIR}/hooks/hooks.json"] = _json(
                {
                    "hooks": {
                        "PreToolUse": [
                            {
                                "matcher": "^(shell|write|edit)$",
                                "hooks": [{"type": "command", "command": 'python3 "${PLUGIN_ROOT}/scripts/guard.py" --harness goose', "timeout": 10}],
                            }
                        ]
                    }
                }
            )
        if "claude" in targets:
            files[".claude/settings.json"] = _json({"hooks": {"PreToolUse": [CLAUDE_HOOK]}})
        if "copilot" in targets:
            files[".github/hooks/harness-guard.json"] = _json(
                {
                    "version": 1,
                    "hooks": {"preToolUse": [{"type": "command", "bash": f"python3 {GUARD_DIR}/scripts/guard.py --harness copilot", "timeoutSec": 10}]},
                }
            )
    return files


CLAUDE_HOOK = {
    "matcher": "Bash|Read|Edit|Write|MultiEdit|NotebookEdit",
    "hooks": [{"type": "command", "command": f'python3 "${{CLAUDE_PROJECT_DIR}}/{GUARD_DIR}/scripts/guard.py" --harness claude'}],
}


def _json(value) -> bytes:
    return (json.dumps(value, indent=2) + "\n").encode()


# ---- merging into files that may hold other content ------------------------------------------------


def merge_agents_md(existing: str | None, block: str) -> str:
    """Replace the marked block and keep anything a person wrote around it."""
    if existing is None or not existing.strip():
        return block
    start, end = existing.find(BEGIN), existing.find(END)
    if start != -1 and end != -1:
        return existing[:start] + block.rstrip("\n") + existing[end + len(END) :]
    return existing.rstrip("\n") + "\n\n" + block


def merge_claude_settings(existing: str | None) -> str:
    """Add the guard hook to .claude/settings.json without touching any other setting."""
    data = json.loads(existing) if existing and existing.strip() else {}
    entries = data.setdefault("hooks", {}).setdefault("PreToolUse", [])
    entries[:] = [e for e in entries if not any("harness-guard/scripts/guard.py" in h.get("command", "") for h in e.get("hooks", []))]
    entries.append(CLAUDE_HOOK)
    return json.dumps(data, indent=2) + "\n"


def resolve(files: dict[str, bytes], dest: Path) -> dict[str, bytes]:
    """What each generated path should contain in `dest`, after merging where needed."""
    out = dict(files)
    for rel, merge in (("AGENTS.md", lambda old: merge_agents_md(old, files["AGENTS.md"].decode())), (".claude/settings.json", merge_claude_settings)):
        if rel in out:
            target = dest / rel
            out[rel] = merge(target.read_text(encoding="utf-8") if target.is_file() else None).encode()
    return out


# ---- applying and checking --------------------------------------------------------------------------


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _old_manifest(dest: Path) -> dict[str, str]:
    path = dest / MANIFEST
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("files", {})
    except (OSError, ValueError):
        return {}


def apply(harness: Path, dest: Path, targets: tuple[str, ...] = TARGETS) -> list[str]:
    """Write the generated files into dest. Returns a line per change."""
    wanted = resolve(render(harness, targets), dest)
    changes = []
    for rel in sorted(set(_old_manifest(dest)) - set(wanted) - {"AGENTS.md", ".claude/settings.json"}):
        target = dest / rel
        if target.is_file():
            target.unlink()
            changes.append(f"removed  {rel}")
    for rel, data in sorted(wanted.items()):
        target = dest / rel
        if target.is_file() and target.read_bytes() == data:
            continue
        changes.append(f"{'updated' if target.is_file() else 'created'}  {rel}")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    manifest = {"generated_by": "tools/sync.py", "targets": sorted(targets), "files": {rel: _digest(data) for rel, data in sorted(wanted.items())}}
    manifest_bytes = _json(manifest)
    manifest_path = dest / MANIFEST
    if not manifest_path.is_file() or manifest_path.read_bytes() != manifest_bytes:
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_bytes(manifest_bytes)
        changes.append(f"updated  {MANIFEST}")
    return changes


def check(harness: Path, dest: Path, targets: tuple[str, ...] = TARGETS) -> list[str]:
    """Problems that make dest differ from a fresh render; empty when in sync."""
    wanted = resolve(render(harness, targets), dest)
    problems = []
    for rel, data in sorted(wanted.items()):
        target = dest / rel
        if not target.is_file():
            problems.append(f"missing   {rel}")
        elif target.read_bytes() != data:
            problems.append(f"differs   {rel}")
    for rel in sorted(set(_old_manifest(dest)) - set(wanted)):
        if (dest / rel).is_file():
            problems.append(f"stale     {rel} (its source in harness/ is gone)")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render harness/ into the files each harness reads.")
    parser.add_argument("--harness", type=Path, default=REPO / "harness", help="source tree (default: harness/ in this repository)")
    parser.add_argument("--dest", type=Path, default=REPO, help="repository to write into (default: this one)")
    parser.add_argument("--targets", default=",".join(TARGETS), help=f"comma-separated subset of {', '.join(TARGETS)}")
    parser.add_argument("--check", action="store_true", help="write nothing; exit 1 if the generated files are out of date or were edited by hand")
    args = parser.parse_args(argv)

    targets = tuple(t.strip() for t in args.targets.split(",") if t.strip())
    unknown = [t for t in targets if t not in TARGETS]
    if unknown or not targets:
        parser.error(f"unknown target(s) {unknown}; choose from {', '.join(TARGETS)}")
    harness, dest = args.harness.resolve(), args.dest.resolve()
    if not harness.is_dir():
        parser.error(f"{harness} is not a directory")

    if args.check:
        problems = check(harness, dest, targets)
        for line in problems:
            print(line)
        if problems:
            print("\nThe generated files do not match harness/. Edit harness/, then run: python tools/sync.py", file=sys.stderr)
            return 1
        print("in sync")
        return 0
    changes = apply(harness, dest, targets)
    for line in changes:
        print(line)
    print(f"{len(changes)} change(s)" if changes else "already in sync")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

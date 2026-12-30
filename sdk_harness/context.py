"""Context construction: what the model is told before the first request.

The harness directory holds eight components, the same decomposition Google Research's Harness²
uses (and the same file names, so the directory is also a valid Harness² tree):

    c1  systemprompt.md                      always sent: who the agent is and how it works
    c2  guardrails.md                        always sent: rules that must hold
    c3  LongTermMEMORY.md                    always sent: lessons kept between sessions
    c4  tool_descriptions/tool_guidance.md   always sent: how to use the tools well
    c5  sub_agents/<name>/AGENT.md           listed by name; run on demand in a fresh context
    c6  skills/<name>/SKILL.md               listed by name; the body is loaded only when needed
    c7  scripts/<name>.py                    listed by name; deterministic helpers the agent runs
    c8  plugin/                              code in the tool loop (hooks.py), never shown to the model

Two rules shape this file. Only the always-on parts cost tokens on every request, so everything
that is needed only sometimes is listed by name and description and loaded on demand. And the
system prompt is byte-identical from run to run (no date, no path, no random order), because the
API caches by prefix and any change at the front is billed again in full.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

ALWAYS_ON = (
    "systemprompt.md",
    "guardrails.md",
    "LongTermMEMORY.md",
    "tool_descriptions/tool_guidance.md",
)

BARE_SYSTEM_PROMPT = "You are a software engineering agent. You work on a project directory through the tools provided."


@dataclasses.dataclass(frozen=True)
class Listed:
    """A skill or subagent: always visible as one line, loaded in full only when used."""

    name: str
    description: str
    path: Path
    body: str


@dataclasses.dataclass(frozen=True)
class Harness:
    root: Path | None
    always_on: tuple[str, ...] = ()
    skills: tuple[Listed, ...] = ()
    subagents: tuple[Listed, ...] = ()
    scripts: tuple[tuple[str, str], ...] = ()  # (file name, first docstring line)

    @property
    def policy_file(self) -> Path | None:
        return self.root / "policy.toml" if self.root else None

    @property
    def plugin_dir(self) -> Path | None:
        return self.root / "plugin" if self.root else None

    @property
    def read_roots(self) -> tuple[Path, ...]:
        # The file tool may read skill resources and scripts that live outside the project.
        return (self.root / "skills", self.root / "scripts") if self.root else ()


def load_harness(root: Path | None) -> Harness:
    if root is None:
        return Harness(root=None)
    root = Path(root).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"harness directory {root} does not exist")
    always_on = tuple(text for name in ALWAYS_ON if (text := _strip_comments(_read(root / name))))
    skills = _listed(root / "skills", "SKILL.md")
    subagents = _listed(root / "sub_agents", "AGENT.md")
    scripts = tuple((p.name, _first_doc_line(p)) for p in sorted((root / "scripts").glob("*.py"))) if (root / "scripts").is_dir() else ()
    return Harness(root=root, always_on=always_on, skills=skills, subagents=subagents, scripts=scripts)


def runtime_facts(cfg) -> str:
    """Things only the harness knows. The model can only plan around behaviour it has been told about."""
    lines = [
        "# How this environment behaves",
        f"- bash: each command runs in a fresh shell in the project directory. The working directory carries over to the next command; environment variables and background processes do not. A command is stopped after {cfg.bash_timeout_s:.0f} seconds.",
        "- str_replace_based_edit_tool: paths are relative to the project directory, and paths outside it are refused. An edit is refused if the file changed on disk after you last viewed it; view it again and repeat the edit.",
        f"- Tool output longer than {cfg.tool_output_limit} characters is cut in the middle and marked where it was cut.",
        "- Some actions are blocked by policy. The tool result then says what was blocked and why; choose another way to reach the goal rather than repeating the call.",
    ]
    if cfg.unattended:
        lines.append("- Nobody is available to answer questions or approve anything while you work. Decide, act, and note the assumptions you made in your final summary.")
    lines.append("- When the task is done, stop and reply with a short summary of what you changed and how you checked it.")
    return "\n".join(lines)


def build_system_prompt(harness: Harness, cfg) -> str:
    parts = list(harness.always_on) if harness.always_on else [BARE_SYSTEM_PROMPT]
    parts.insert(1, runtime_facts(cfg))
    if harness.skills:
        index = "\n".join(f"- `{s.name}`: {s.description}" for s in harness.skills)
        parts.append(f"# Skills\nLoad one with the `load_skill` tool when its description matches what you are about to do:\n{index}")
    if harness.subagents and cfg.subagent_depth > 0:
        index = "\n".join(f"- `{a.name}`: {a.description}" for a in harness.subagents)
        parts.append(f"# Subagents\nStart one with the `delegate` tool. It works in its own fresh context and returns only its report:\n{index}")
    if harness.scripts and harness.root:
        index = "\n".join(f"- `{name}`: {doc}" for name, doc in harness.scripts)
        parts.append(f"# Helper scripts\nRun with `python3 {harness.root / 'scripts'}/<name>`:\n{index}")
    return "\n\n".join(parts)


def subagent_system_prompt(harness: Harness, name: str, cfg) -> str:
    agent = next((a for a in harness.subagents if a.name == name), None)
    head = agent.body if agent else "You are a subagent. You were given one self-contained task by another agent. Do it, then reply with a report the other agent can act on without seeing your work."
    return f"{head}\n\n{runtime_facts(cfg)}"


def first_user_message(task: str, cfg) -> str:
    # The project path sits here, not in the system prompt, so that the system prompt stays the
    # same for every project and its cache entry is shared between runs.
    return f"Project directory: {cfg.workspace}\n\n{task.strip()}"


# ---- file helpers -------------------------------------------------------------------------------


def parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    """Split a markdown file into its `key: value` header and its body. No YAML library needed for
    the two fields used here; folded values (`description: >` with indented lines) are joined."""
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
    body = text[end + 4 :].lstrip("\n")
    return meta, body


def _listed(directory: Path, filename: str) -> tuple[Listed, ...]:
    found = []
    if directory.is_dir():
        for path in sorted(directory.glob(f"*/{filename}")):
            meta, body = parse_frontmatter(_read(path))
            name = meta.get("name") or path.parent.name
            found.append(Listed(name=name, description=meta.get("description", "(no description)"), path=path, body=body.strip()))
    return tuple(found)


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


def _strip_comments(text: str) -> str:
    """Drop HTML comments, which component files use for notes to their human authors."""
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


def _first_doc_line(path: Path) -> str:
    for line in _read(path).splitlines():
        stripped = line.strip().strip("\"'").strip()
        if stripped and not stripped.startswith("#"):
            return stripped
    return ""

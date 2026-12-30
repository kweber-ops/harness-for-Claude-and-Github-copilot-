"""The file tool.

`text_editor_20250728` is also defined by Anthropic (no schema in the definition). Compared with
letting the model edit files through the shell, a dedicated tool gives the harness typed arguments,
and with them things a command string cannot offer:

* every path is checked against the policy before anything is read or written;
* an edit is refused when the file changed on disk after the model last saw it, so a stale edit
  cannot overwrite a formatter's or another process's work;
* `str_replace` must match exactly once, so an edit lands where the model meant it or not at all.

There is deliberately no rule that a file must be viewed before it is edited. Current models judge
that themselves, and such a rule mostly buys extra requests.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from ..policy import Policy
from . import ToolOutcome, clip

_SKIP_DIRS = frozenset({".git", "__pycache__", "node_modules", ".venv", ".pytest_cache", ".mypy_cache", ".ruff_cache"})
_MAX_LISTED = 400


class EditorTool:
    name = "str_replace_based_edit_tool"
    definition = {"type": "text_editor_20250728", "name": "str_replace_based_edit_tool"}
    parallel_safe = False

    def __init__(self, policy: Policy, *, output_limit: int) -> None:
        self.policy = policy
        self.output_limit = output_limit
        self._seen: dict[Path, str] = {}  # file -> digest of the content the model last saw or wrote

    def run(self, tool_input: dict) -> ToolOutcome:
        command = tool_input.get("command")
        handler = {"view": self._view, "create": self._create, "str_replace": self._str_replace, "insert": self._insert}.get(command)
        if handler is None:
            return ToolOutcome(f"Error: unknown command {command!r}. Use view, create, str_replace or insert.", is_error=True)
        return handler(tool_input)  # PolicyError propagates; the registry turns it into a blocked result

    # ---- commands -----------------------------------------------------------------------------

    def _view(self, args: dict) -> ToolOutcome:
        path = self.policy.resolve(args.get("path", ""), write=False)
        if path.is_dir():
            return ToolOutcome(self._listing(path))
        if not path.is_file():
            return ToolOutcome(f"Error: {args.get('path')} does not exist.", is_error=True)
        text, problem = self._read(path)
        if problem:
            return ToolOutcome(problem, is_error=True)
        lines = text.split("\n")
        first, last = 1, len(lines)
        view_range = args.get("view_range")
        if view_range is not None:
            if not (isinstance(view_range, list) and len(view_range) == 2 and all(isinstance(n, int) for n in view_range)):
                return ToolOutcome("Error: view_range must be two integers, [first_line, last_line]; -1 as last_line means the end.", is_error=True)
            first = max(view_range[0], 1)
            last = len(lines) if view_range[1] == -1 else min(view_range[1], len(lines))
            if first > last:
                return ToolOutcome(f"Error: view_range {view_range} is empty; the file has {len(lines)} lines.", is_error=True)
        self._seen[path] = _digest(text)
        numbered = "\n".join(f"{number}\t{line}" for number, line in enumerate(lines[first - 1 : last], start=first))
        return ToolOutcome(clip(numbered, self.output_limit) if numbered else "[the file is empty]")

    def _create(self, args: dict) -> ToolOutcome:
        path = self.policy.resolve(args.get("path", ""), write=True)
        content = args.get("file_text")
        if not isinstance(content, str):
            return ToolOutcome("Error: create needs `file_text`, the full content of the file.", is_error=True)
        if path.is_dir():
            return ToolOutcome(f"Error: {args.get('path')} is a directory.", is_error=True)
        stale = self._stale(path)
        if stale:
            return ToolOutcome(stale, is_error=True)
        existed = path.exists()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        self._seen[path] = _digest(content)
        return ToolOutcome(f"{'Replaced' if existed else 'Created'} {self._rel(path)} ({len(content.splitlines())} lines).")

    def _str_replace(self, args: dict) -> ToolOutcome:
        path = self.policy.resolve(args.get("path", ""), write=True)
        old, new = args.get("old_str"), args.get("new_str", "")
        if not isinstance(old, str) or old == "":
            return ToolOutcome("Error: str_replace needs a non-empty `old_str`.", is_error=True)
        if not isinstance(new, str):
            return ToolOutcome("Error: `new_str` must be a string.", is_error=True)
        if not path.is_file():
            return ToolOutcome(f"Error: {args.get('path')} does not exist. Use create to make a new file.", is_error=True)
        stale = self._stale(path)
        if stale:
            return ToolOutcome(stale, is_error=True)
        text, problem = self._read(path)
        if problem:
            return ToolOutcome(problem, is_error=True)
        count = text.count(old)
        if count == 0:
            return ToolOutcome("Error: `old_str` was not found in the file. It must match exactly, including whitespace and line breaks.", is_error=True)
        if count > 1:
            return ToolOutcome(f"Error: `old_str` occurs {count} times. Include more surrounding lines so that it matches exactly once.", is_error=True)
        updated = text.replace(old, new, 1)
        path.write_text(updated, encoding="utf-8")
        self._seen[path] = _digest(updated)
        return ToolOutcome(f"Edited {self._rel(path)}.")

    def _insert(self, args: dict) -> ToolOutcome:
        path = self.policy.resolve(args.get("path", ""), write=True)
        line = args.get("insert_line")
        addition = args.get("insert_text", args.get("new_str"))
        if not isinstance(line, int) or line < 0:
            return ToolOutcome("Error: insert needs `insert_line`, a line number; 0 inserts at the top of the file.", is_error=True)
        if not isinstance(addition, str):
            return ToolOutcome("Error: insert needs `insert_text`.", is_error=True)
        if not path.is_file():
            return ToolOutcome(f"Error: {args.get('path')} does not exist.", is_error=True)
        stale = self._stale(path)
        if stale:
            return ToolOutcome(stale, is_error=True)
        text, problem = self._read(path)
        if problem:
            return ToolOutcome(problem, is_error=True)
        lines = text.split("\n")
        if line > len(lines):
            return ToolOutcome(f"Error: insert_line {line} is past the end of the file ({len(lines)} lines).", is_error=True)
        updated = "\n".join(lines[:line] + addition.split("\n") + lines[line:])
        path.write_text(updated, encoding="utf-8")
        self._seen[path] = _digest(updated)
        return ToolOutcome(f"Inserted {len(addition.splitlines()) or 1} line(s) into {self._rel(path)} after line {line}.")

    # ---- helpers ------------------------------------------------------------------------------

    def _stale(self, path: Path) -> str | None:
        seen = self._seen.get(path)
        if seen is None or not path.is_file():
            return None
        try:
            current = _digest(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError):
            return None
        if current != seen:
            return f"Error: {self._rel(path)} changed on disk after you last viewed it (a command or another process wrote to it). View it again, then repeat the edit."
        return None

    def _read(self, path: Path) -> tuple[str, str | None]:
        try:
            return path.read_text(encoding="utf-8"), None
        except UnicodeDecodeError:
            return "", f"Error: {self._rel(path)} is not UTF-8 text; the file tool cannot show or edit it."
        except OSError as exc:
            return "", f"Error: could not read {self._rel(path)} ({exc})."

    def _listing(self, directory: Path) -> str:
        """Files and directories up to two levels deep, without VCS data and caches."""
        entries: list[str] = []
        base_depth = len(directory.parts)
        for current in sorted(directory.rglob("*")):
            rel = current.relative_to(directory)
            if any(part in _SKIP_DIRS for part in rel.parts) or len(current.parts) - base_depth > 2:
                continue
            entries.append(rel.as_posix() + ("/" if current.is_dir() else ""))
            if len(entries) >= _MAX_LISTED:
                entries.append(f"[... more entries left out; view a subdirectory to see them ...]")
                break
        return "\n".join(entries) if entries else "[the directory is empty]"

    def _rel(self, path: Path) -> str:
        try:
            return path.relative_to(self.policy.root).as_posix()
        except ValueError:
            return str(path)


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()

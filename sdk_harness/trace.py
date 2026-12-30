"""A record of everything that happened in a run.

Reading transcripts is how a harness gets better: a score says that something went wrong, the
trace says what. Every model call, tool call and tool result goes here, as one JSON object per
line while the run is going (so a crash keeps what was already written) and as a list of turns
afterwards for reports.
"""

from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path

# Defence in depth: if a credential ever reaches a tool result, it does not reach the trace file.
_KEY_SHAPES = (
    (re.compile(r"sk-ant-[A-Za-z0-9_-]{8,}"), "sk-ant-<redacted>"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "AKIA<redacted>"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"), "gh_<redacted>"),
)


def redact(text: str) -> str:
    for pattern, replacement in _KEY_SHAPES:
        text = pattern.sub(replacement, text)
    return text


class Trace:
    def __init__(self, path: Path | None = None, *, agent: str = "main", _parent: "Trace | None" = None) -> None:
        self.agent = agent
        self._parent = _parent
        self.events: list[dict] = [] if _parent is None else _parent.events
        self._lock = threading.Lock() if _parent is None else _parent._lock
        self._start = time.monotonic() if _parent is None else _parent._start
        self._file = None
        if _parent is not None:
            self._file = _parent._file
        elif path is not None:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            self._file = Path(path).open("a", encoding="utf-8")

    def child(self, agent: str) -> "Trace":
        """A view for a subagent: same file and clock, its own agent label."""
        return Trace(agent=agent, _parent=self)

    def emit(self, kind: str, **data) -> None:
        event = {"t": round(time.monotonic() - self._start, 3), "agent": self.agent, "type": kind, **data}
        line = redact(json.dumps(event, ensure_ascii=False, default=str))
        with self._lock:
            self.events.append(json.loads(line))
            if self._file is not None:
                self._file.write(line + "\n")
                self._file.flush()

    def close(self) -> None:
        if self._parent is None and self._file is not None:
            self._file.close()
            self._file = None

    def turns(self) -> list[dict]:
        """The main agent's conversation as a flat list of turns:
        {"role": "system" | "user" | "assistant" | "tool_call" | "tool_result", "content": ..., "name"?: ...}"""
        turns: list[dict] = []
        for event in self.events:
            kind = event["type"]
            label = "" if event.get("agent") in (None, "main") else f"[{event['agent']}] "
            if kind in ("system", "user", "assistant"):
                turns.append({"role": kind, "content": label + event.get("text", "")})
            elif kind == "tool_call":
                turns.append({"role": "tool_call", "name": event.get("name", ""), "content": label + json.dumps(event.get("input", {}), indent=2, ensure_ascii=False)})
            elif kind == "tool_result":
                prefix = "[error] " if event.get("is_error") else ""
                turns.append({"role": "tool_result", "name": event.get("name", ""), "content": label + prefix + event.get("content", "")})
        return turns

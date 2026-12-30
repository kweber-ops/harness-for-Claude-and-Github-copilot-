"""Tools: what the model can ask for, and the code that carries each request out.

A tool has two halves. The definition is sent to the API and tells the model the tool exists.
The handler is ordinary code in this process. The model never executes anything: it returns a
`tool_use` block, the registry below runs the handler, and the loop sends the outcome back as a
`tool_result`.
"""

from __future__ import annotations

import dataclasses
from typing import Protocol


@dataclasses.dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    input: dict


@dataclasses.dataclass
class ToolOutcome:
    content: str
    is_error: bool = False


class Tool(Protocol):
    name: str
    definition: dict
    parallel_safe: bool

    def run(self, tool_input: dict) -> ToolOutcome: ...


def clip(text: str, limit: int) -> str:
    """Cut long output in the middle and say so.

    A silent cut makes the model act on text it believes is complete. The marker tells it that
    something is missing and how to get it.
    """
    if len(text) <= limit:
        return text
    head = limit * 2 // 3
    tail = limit - head
    omitted = len(text) - head - tail
    return f"{text[:head]}\n[... {omitted} characters left out by the harness; narrow the request (a line range, head, tail, grep) to see them ...]\n{text[-tail:]}"


class ToolRegistry:
    """Holds the tools for one run and dispatches calls through the hooks."""

    def __init__(self, tools: list[Tool], hooks) -> None:
        self._tools = {tool.name: tool for tool in tools}
        self._order = [tool.name for tool in tools]
        self._hooks = hooks

    def definitions(self) -> list[dict]:
        # Same order on every request: the tool list is part of the cached prefix, and a
        # reordered list would be billed again in full.
        return [self._tools[name].definition for name in self._order]

    def parallel_safe(self, name: str) -> bool:
        tool = self._tools.get(name)
        return bool(tool and tool.parallel_safe)

    def run(self, call: ToolCall) -> ToolOutcome:
        tool = self._tools.get(call.name)
        if tool is None:
            return ToolOutcome(f"Error: there is no tool named {call.name!r}. Available tools: {', '.join(self._order)}.", is_error=True)
        for hook in self._hooks.pre_tool:
            blocked = hook(call)
            if blocked is not None:
                return blocked
        try:
            outcome = tool.run(call.input)
        except Exception as exc:  # a broken handler must reach the model as an error it can act on
            from ..policy import PolicyError

            if isinstance(exc, PolicyError):
                outcome = ToolOutcome(f"Blocked by policy: {exc}.", is_error=True)
            else:
                outcome = ToolOutcome(f"Error: the {call.name} tool failed ({type(exc).__name__}: {exc}).", is_error=True)
        for hook in self._hooks.post_tool:
            replaced = hook(call, outcome)
            if replaced is not None:
                outcome = replaced
        return outcome

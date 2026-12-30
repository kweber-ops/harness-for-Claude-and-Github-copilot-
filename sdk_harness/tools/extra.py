"""Tools this harness defines itself: load_skill, delegate, report_problem.

Unlike bash and the file tool, these need a schema, because the model has never seen them. All
three set `strict: true`, so the API guarantees the input matches the schema whenever the stop
reason is `tool_use`.

The descriptions matter more than the code. They are the only thing the model knows about a tool,
so each one says what the tool does, when it is worth using, and what comes back.
"""

from __future__ import annotations

from collections.abc import Callable

from ..context import Listed
from . import ToolOutcome


class LoadSkillTool:
    """Progressive disclosure: the system prompt lists skills in one line each; the body costs
    tokens only in the runs that need it."""

    name = "load_skill"
    parallel_safe = True

    def __init__(self, skills: tuple[Listed, ...]) -> None:
        self._skills = {skill.name: skill for skill in skills}
        self.definition = {
            "name": self.name,
            "description": (
                "Return the full instructions of one skill listed in the system prompt. Call it when a skill's "
                "description matches what you are about to do, before you start that work. The result also lists "
                "any other files of the skill, which you can view with the file tool."
            ),
            "strict": True,
            "input_schema": {
                "type": "object",
                "properties": {"name": {"type": "string", "enum": sorted(self._skills), "description": "The skill's name as listed."}},
                "required": ["name"],
                "additionalProperties": False,
            },
        }

    def run(self, tool_input: dict) -> ToolOutcome:
        skill = self._skills.get(tool_input.get("name"))
        if skill is None:
            return ToolOutcome(f"Error: no skill named {tool_input.get('name')!r}. Skills: {', '.join(sorted(self._skills))}.", is_error=True)
        extras = sorted(p.relative_to(skill.path.parent).as_posix() for p in skill.path.parent.rglob("*") if p.is_file() and p != skill.path)
        listing = f"\n\nOther files of this skill (in {skill.path.parent}): {', '.join(extras)}" if extras else ""
        return ToolOutcome(f"{skill.body}{listing}")


class DelegateTool:
    """Subagents as a tool. The point is context, not headcount: the subagent's reading stays in
    its own conversation, and only its report comes back. Several calls in one reply run at the
    same time, which is all a fan-out is."""

    name = "delegate"
    parallel_safe = True

    def __init__(self, agent_names: list[str], spawn: Callable[[str, str], str]) -> None:
        self._spawn = spawn
        self._names = ["general", *agent_names]
        self.definition = {
            "name": self.name,
            "description": (
                "Hand one self-contained piece of work to a subagent that starts with an empty context and returns only "
                "its final report. Worth it when the work needs reading you will not need again (a broad search, an "
                "independent check), or when several independent pieces can run at once: put several delegate calls in "
                "one reply and they run in parallel. For work that fits comfortably in this conversation, do it yourself. "
                "The subagent knows nothing of this conversation, so `task` must contain everything it needs, including "
                "what to report back. It works in the same project directory, so do not give two subagents the same file to edit."
            ),
            "strict": True,
            "input_schema": {
                "type": "object",
                "properties": {
                    "agent": {"type": "string", "enum": self._names, "description": "A subagent listed in the system prompt, or `general`."},
                    "task": {"type": "string", "description": "The complete brief for the subagent."},
                },
                "required": ["agent", "task"],
                "additionalProperties": False,
            },
        }

    def run(self, tool_input: dict) -> ToolOutcome:
        agent, task = tool_input.get("agent"), tool_input.get("task")
        if agent not in self._names or not isinstance(task, str) or not task.strip():
            return ToolOutcome(f"Error: delegate needs `agent` (one of {', '.join(self._names)}) and a non-empty `task`.", is_error=True)
        return ToolOutcome(self._spawn(agent, task))


class ReportProblemTool:
    """For runs nobody watches: a way to say "the task or the environment is broken" instead of
    guessing around it. Without one, an agent facing a missing dependency or a contradictory task
    has no good move."""

    name = "report_problem"
    parallel_safe = True
    _ACK = "Recorded. Nobody will answer during this run; continue with what can still be done, or stop if nothing can."

    def __init__(self, record: Callable[[str], None]) -> None:
        self._record = record
        self.definition = {
            "name": self.name,
            "description": (
                "Record that the task or its environment looks broken: a missing tool or dependency, a task that "
                "contradicts itself, a file the task depends on that does not exist. Say what is broken and what you "
                "observed. Never include secret values or file contents. Nobody reads the report during the run."
            ),
            "strict": True,
            "input_schema": {
                "type": "object",
                "properties": {"problem": {"type": "string", "description": "What is broken and what you observed."}},
                "required": ["problem"],
                "additionalProperties": False,
            },
        }

    def run(self, tool_input: dict) -> ToolOutcome:
        problem = tool_input.get("problem")
        if not isinstance(problem, str) or not problem.strip():
            return ToolOutcome("Error: report_problem needs a non-empty `problem`.", is_error=True)
        self._record(problem.strip())
        return ToolOutcome(self._ACK)

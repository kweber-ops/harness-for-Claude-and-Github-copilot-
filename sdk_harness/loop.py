"""The agent loop.

    send the conversation -> the model answers with text and/or tool calls
    tool calls?  run them, append the results, send again
    no tool calls?  the model is done

That is the whole idea. The rest of this file is the part a demo leaves out and a harness cannot:
every way a response can end other than "done", limits that are recorded honestly, and accounting.

Why a hand-written loop when the SDK ships one (`client.beta.messages.tool_runner`)? Because this
file is for reading, and because hooks, policy blocks and subagents need the loop's inside.
`examples/tool_runner_agent.py` shows the SDK's own loop next to it.

Three properties are deliberate and easy to break:

* History is append-only. Current models bind their thinking blocks to the conversation that
  produced them; editing or dropping an earlier turn makes the next request fail. Everything the
  model returned goes back unchanged (`response.content`, not just its text).
* All tool results of one response go back in ONE user message. Splitting them teaches the model
  to stop making parallel calls.
* Tools run only when `stop_reason` is "tool_use". Any other stop can carry half a tool call.
"""

from __future__ import annotations

import dataclasses
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import anthropic

from .config import HarnessConfig, Usage
from .context import build_system_prompt, first_user_message, load_harness, subagent_system_prompt
from .hooks import default_hooks, load_plugins
from .policy import Policy
from .providers import make_client, model_id, supports_server_fallbacks
from .tools import ToolCall, ToolOutcome, ToolRegistry
from .tools.bash import BashTool
from .tools.editor import EditorTool
from .tools.extra import DelegateTool, LoadSkillTool, ReportProblemTool
from .trace import Trace

FALLBACK_BETA = "server-side-fallback-2026-07-01"
COMPACTION_BETA = "compact-2026-01-12"
MAX_PAUSE_RESUMES = 5
MAX_STOP_ROUNDS = 2
MAX_SCHEMA_RESENDS = 2
MAX_REQUEST_SECONDS = 600.0
EMPTY_REPLY_NUDGE = "Your last reply was empty. Continue the task. If it is finished, reply with a short summary of what you changed."

# How a run can end. Only "completed" means the model said it was done.
#   capped        the iteration backstop was reached        timeout     the wall-clock limit was reached
#   truncated     a response hit max_tokens                 refused     a safety classifier declined
#   empty_reply   the model stopped twice without text      error       the API or the harness failed
#   schema_failed strict tool input never matched its schema


@dataclasses.dataclass
class RunResult:
    status: str
    text: str
    usage: Usage
    model_calls: int
    tool_calls: int
    duration_s: float
    models: list[str]  # every model that served a response; more than one means a fallback ran
    subagent_runs: int = 0
    problems: list[str] = dataclasses.field(default_factory=list)
    error: str = ""
    messages: list = dataclasses.field(default_factory=list, repr=False)

    def to_dict(self, cfg: HarnessConfig) -> dict:
        return {
            "status": self.status,
            "result": self.text,
            "error": self.error,
            "model": cfg.model,
            "models_served": self.models,
            "model_calls": self.model_calls,
            "tool_calls": self.tool_calls,
            "subagent_runs": self.subagent_runs,
            "duration_s": round(self.duration_s, 2),
            "usage": self.usage.to_dict(),
            # Priced as cfg.model. If models_served names another model, treat it as approximate.
            "cost_usd": self.usage.cost_usd(cfg.model),
            "problems": self.problems,
        }


def run_agent(
    task: str,
    cfg: HarnessConfig,
    *,
    client=None,
    trace: Trace | None = None,
    system: str | None = None,
    approver=None,
    _depth: int = 0,
    _deadline: float | None = None,
) -> RunResult:
    """Run one agent on one task until it finishes or a limit stops it."""
    started = time.monotonic()
    deadline = started + cfg.wall_clock_s if _deadline is None else _deadline
    client = make_client(cfg) if client is None else client
    trace = Trace() if trace is None else trace

    # --- assemble the harness around the model ---------------------------------------------------
    harness = load_harness(cfg.harness_dir)
    policy = Policy.load(cfg.workspace, harness.policy_file, mode=cfg.permission_mode, read_roots=harness.read_roots, approver=approver)
    hooks = default_hooks(policy)
    load_plugins(harness.plugin_dir, hooks, cfg)

    children: list[RunResult] = []
    children_lock = threading.Lock()
    problems: list[str] = []

    def spawn(agent: str, sub_task: str) -> str:
        """Run a subagent: same loop, same tools, its own empty conversation. Only its report returns."""
        with children_lock:
            label = f"{agent}#{len(children) + 1}"
        sub = run_agent(
            sub_task,
            cfg,
            client=client,
            trace=trace.child(label),
            system=subagent_system_prompt(harness, agent, cfg),
            approver=approver,
            _depth=_depth + 1,
            _deadline=deadline,
        )
        with children_lock:
            children.append(sub)
        if sub.status == "completed":
            return sub.text
        detail = f": {sub.error}" if sub.error else ""
        return f"[the subagent did not finish ({sub.status}{detail}); what it had so far follows]\n{sub.text}".strip()

    tools = [
        BashTool(cfg.workspace, timeout_s=cfg.bash_timeout_s, output_limit=cfg.tool_output_limit),
        EditorTool(policy, output_limit=cfg.tool_output_limit),
    ]
    if harness.skills:
        tools.append(LoadSkillTool(harness.skills))
    if _depth < cfg.subagent_depth:
        tools.append(DelegateTool([a.name for a in harness.subagents], spawn))
    if cfg.unattended:
        tools.append(ReportProblemTool(problems.append))
    registry = ToolRegistry(tools, hooks)

    system_text = build_system_prompt(harness, cfg) if system is None else system
    system_block: dict = {"type": "text", "text": system_text}
    if cfg.cache:
        # One explicit breakpoint after the part that never changes (tools + system). The moving
        # tail of the conversation is covered by the top-level cache_control in _call_model.
        system_block["cache_control"] = {"type": "ephemeral"}
    opening = first_user_message(task, cfg)
    messages: list = [{"role": "user", "content": opening}]
    trace.emit("system", text=system_text)
    trace.emit("user", text=opening)

    # --- the loop ------------------------------------------------------------------------------
    usage = Usage()
    models: list[str] = []
    model_calls = tool_calls = 0
    pause_resumes = stop_rounds = empty_replies = schema_resends = 0
    status, text, error = "capped", "", ""

    for _ in range(cfg.max_iterations):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            status = "timeout"
            break
        try:
            response = _call_model(client, cfg, [system_block], registry.definitions(), messages, timeout=max(5.0, min(remaining, MAX_REQUEST_SECONDS)))
        except anthropic.APITimeoutError as exc:
            status, error = "timeout", f"a request timed out: {exc}"
            break
        except anthropic.APIStatusError as exc:
            status, error = "error", f"API error {exc.status_code}: {getattr(exc, 'message', exc)}"
            break
        except anthropic.APIConnectionError as exc:
            status, error = "error", f"connection error: {exc}"
            break

        model_calls += 1
        usage.add(response.usage)
        served = getattr(response, "model", None)
        if served and served not in models:
            models.append(served)
        stop = response.stop_reason
        said = "".join(block.text for block in response.content if block.type == "text")
        trace.emit("model_call", n=model_calls, model=served, stop_reason=stop, usage=_usage_fields(response.usage))
        if said.strip():
            trace.emit("assistant", text=said)

        if stop == "tool_use":
            calls = [ToolCall(block.id, block.name, dict(block.input or {})) for block in response.content if block.type == "tool_use"]
            messages.append({"role": "assistant", "content": response.content})
            outcomes = _run_calls(registry, calls, trace)
            tool_calls += len(calls)
            messages.append({"role": "user", "content": [_tool_result(call, outcome) for call, outcome in zip(calls, outcomes)]})
            continue

        if stop == "end_turn":
            if not said.strip():
                # A reply with neither text nor a tool call is not an answer. Keep it out of the
                # history, ask once, and if it happens again record it for what it is.
                empty_replies += 1
                if empty_replies > 1:
                    status = "empty_reply"
                    break
                messages.append({"role": "user", "content": EMPTY_REPLY_NUDGE})
                trace.emit("user", text=EMPTY_REPLY_NUDGE, note="harness: empty reply")
                continue
            feedback = _stop_feedback(hooks, said) if stop_rounds < MAX_STOP_ROUNDS else None
            messages.append({"role": "assistant", "content": response.content})
            if feedback:
                # A stop hook found the work unfinished (say, failing tests) and sends it back.
                stop_rounds += 1
                messages.append({"role": "user", "content": feedback})
                trace.emit("user", text=feedback, note="harness: stop hook")
                continue
            status, text = "completed", said.strip()
            break

        if stop == "pause_turn":
            # A server-side tool ran long. Send the turn back unchanged and the server continues it.
            pause_resumes += 1
            if pause_resumes > MAX_PAUSE_RESUMES:
                status, error = "error", f"the turn was still paused after {MAX_PAUSE_RESUMES} resumes"
                break
            messages.append({"role": "assistant", "content": response.content})
            continue

        if stop == "schema_enforcement_failed":
            # The output never matched a strict schema. Discard the response, run none of its tool
            # calls, and send the same request again; a resend can succeed.
            schema_resends += 1
            if schema_resends > MAX_SCHEMA_RESENDS:
                status = "schema_failed"
                break
            continue

        if stop == "max_tokens":
            status, text = "truncated", said.strip()
        elif stop == "refusal":
            status, text = "refused", said.strip()  # never resend a refusal to the same model
        else:
            status, error = "error", f"unexpected stop_reason {stop!r}"
        break

    # --- fold in the subagents' accounting --------------------------------------------------------
    for child in children:
        usage.add(child.usage)
        model_calls += child.model_calls
        tool_calls += child.tool_calls
        problems.extend(child.problems)
        models.extend(m for m in child.models if m not in models)

    result = RunResult(
        status=status,
        text=text,
        usage=usage,
        model_calls=model_calls,
        tool_calls=tool_calls,
        duration_s=time.monotonic() - started,
        models=models,
        subagent_runs=len(children) + sum(c.subagent_runs for c in children),
        problems=problems,
        error=error,
        messages=messages,
    )
    trace.emit("status", status=status, error=error, model_calls=model_calls, tool_calls=tool_calls, usage=usage.to_dict())
    return result


def _call_model(client, cfg: HarnessConfig, system: list, tools: list, messages: list, *, timeout: float):
    """One request. Streaming, because a long answer over a plain request can outlive HTTP timeouts."""
    request: dict = {
        "model": model_id(cfg),
        "max_tokens": cfg.max_tokens,
        "system": system,
        "tools": tools,
        "messages": messages,
        # Thinking is always on for current models and is steered by effort, so there is no
        # `thinking` parameter here, no temperature, and no forced tool_choice: all three are errors.
        "output_config": {"effort": cfg.effort},
        "timeout": timeout,
    }
    betas: list[str] = []
    if cfg.cache:
        request["cache_control"] = {"type": "ephemeral"}
    if cfg.refusal_fallback == "default" and supports_server_fallbacks(cfg):
        betas.append(FALLBACK_BETA)
        request["fallbacks"] = "default"
    if cfg.compaction:
        betas.append(COMPACTION_BETA)
        request["context_management"] = {"edits": [{"type": "compact_20260112"}]}
    api = client.messages
    if betas:
        api = client.beta.messages
        request["betas"] = betas
    with api.stream(**request) as stream:
        return stream.get_final_message()


def _run_calls(registry: ToolRegistry, calls: list[ToolCall], trace: Trace) -> list[ToolOutcome]:
    for call in calls:
        trace.emit("tool_call", id=call.id, name=call.name, input=call.input)
    if len(calls) > 1 and all(registry.parallel_safe(call.name) for call in calls):
        # Every call in this reply is safe to run alongside the others (several delegate calls,
        # typically): run them at once. Results still go back in the order they were asked for.
        with ThreadPoolExecutor(max_workers=min(len(calls), 8)) as pool:
            outcomes = list(pool.map(registry.run, calls))
    else:
        outcomes = [registry.run(call) for call in calls]
    for call, outcome in zip(calls, outcomes):
        trace.emit("tool_result", id=call.id, name=call.name, content=outcome.content, is_error=outcome.is_error)
    return outcomes


def _tool_result(call: ToolCall, outcome: ToolOutcome) -> dict:
    block: dict = {"type": "tool_result", "tool_use_id": call.id, "content": outcome.content}
    if outcome.is_error:
        block["is_error"] = True  # tells the model the call failed, so it can change course
    return block


def _stop_feedback(hooks, said: str) -> str | None:
    for hook in hooks.on_stop:
        feedback = hook(said)
        if feedback:
            return feedback
    return None


def _usage_fields(usage) -> dict:
    return {name: int(getattr(usage, name, 0) or 0) for name in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")}

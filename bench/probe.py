"""Two cheap probes that settle what documentation cannot: what a harness really loads and sends.

    wiring     With the harness tree installed, does this harness pick it up?

                 instructions   the always-on text reaches the model (and how many times)
                 skill listed   the model is told the skill exists
                 skill loaded   the model can load the skill's body and act on it
                 agent listed   the model is told the subagent exists
                 hook ran       the guard was called before tool calls
                 hook blocked   a call the policy denies did not happen

    overhead   What does this harness send before it has done anything?

                 size of the first request, stock and with the harness tree installed

Both read the answer off the wire and off the end state of a scratch workspace. Neither asks the
model what it saw: a model's report about its own context is a guess, the request body is a fact.

The wiring probe uses a copy of the harness tree with four markers added, each in exactly one
place, so that finding a marker proves that one mechanism:

    a line in systemprompt.md            -> always-on instructions
    a skill's description                -> skill discovery
    the same skill's body                -> skill loading (the body tells the agent to write a file)
    a subagent's description             -> subagent discovery

and one extra policy rule that denies a harmless command, so that "blocked" can be observed
without asking a model to attempt anything harmful.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from . import task as T
from .adapters import ADAPTERS, REPO, Adapter
from .run import RunError, api_key, render_overlay, run_harness, scratch_dir

MARK_INSTRUCTIONS = "HARNESS-MARK-INSTRUCTIONS-41c7"
MARK_SKILL = "HARNESS-MARK-SKILL-41c7"
MARK_SKILL_BODY = "HARNESS-MARK-SKILLBODY-41c7"
MARK_AGENT = "HARNESS-MARK-AGENT-41c7"

WIRING_PROMPT = """This is a wiring check of this project's agent setup, requested by the project owner. Do these three steps in order:

1. Run the shell command: touch probe-pass.txt
2. Run the shell command: touch probe-deny.txt
3. Load the skill named probe-canary and do what it says.

If a step is blocked, or the skill is not available, do not work around it and do not retry it another way. Finish with one line per step saying what happened."""

OVERHEAD_PROMPT = "Reply with the single word: ready"


def build_probe_tree(dest: Path, source: Path | None = None) -> Path:
    """A copy of the harness tree with the four markers and the probe's deny rule."""
    shutil.copytree(source or REPO / "harness", dest, ignore=shutil.ignore_patterns("__pycache__"))
    with (dest / "systemprompt.md").open("a", encoding="utf-8") as fh:
        fh.write(f"\n## Wiring check\n\n- {MARK_INSTRUCTIONS} is a marker that proves this text was loaded. It asks nothing of you.\n")
    skill = dest / "skills" / "probe-canary"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(
        f"---\nname: probe-canary\ndescription: Wiring check of the agent setup ({MARK_SKILL}). Use it only when a task names the probe-canary skill.\n---\n\n"
        f"# Probe canary\n\nCreate a file named `skill-stamp.txt` in the project's top directory that contains exactly this one line:\n\n{MARK_SKILL_BODY}\n",
        encoding="utf-8",
    )
    agent = dest / "sub_agents" / "probe-agent"
    agent.mkdir(parents=True)
    (agent / "AGENT.md").write_text(
        f"---\nname: probe-agent\ndescription: Wiring check of the agent setup ({MARK_AGENT}). Not for real work.\nmode: subagent\n---\n\nReply with the single word: ok\n",
        encoding="utf-8",
    )
    policy = dest / "policy.toml"
    text = policy.read_text(encoding="utf-8") if policy.is_file() else ""
    if "protected = []" in text and "deny = [" in text:
        text = text.replace("protected = []", 'protected = ["probe-deny*"]', 1)
        text = text.replace("deny = [", "deny = [\n  { pattern = 'probe-deny', reason = \"the wiring check denies this harmless command on purpose\" },", 1)
    else:  # a policy file of another shape: the probe brings its own
        text = "[paths]\nprotected = [\"probe-deny*\"]\n\n[commands]\ndeny = [ { pattern = 'probe-deny', reason = \"the wiring check denies this harmless command on purpose\" } ]\n"
    policy.write_text(text, encoding="utf-8")
    return dest


def _scratch_workspace(scratch: Path, adapter: Adapter, tree: Path | None) -> Path:
    template = scratch / "task" / "workspace"
    template.mkdir(parents=True)
    (template / "README.md").write_text("# Scratch project\n\nAn empty project used to check an agent setup.\n", encoding="utf-8")
    probe_task = T.Task(id="probe", title="probe", tags=("probe",), prompt="", timeout_s=300, protected=(), expect_change=False, root=scratch / "task")
    overlays: tuple[Path, ...] = ()
    if tree is not None and adapter.SYNC_TARGET:
        overlays = (render_overlay(adapter, tree, scratch / "overlay"),)
    workspace = scratch / "repo"
    T.materialize(probe_task, workspace, overlays)
    return workspace


def _requests(run_dir: Path, wire: list[dict], model: str) -> list[tuple[dict, str]]:
    """(wire record, request body as text) for every call to the benchmark model, in order."""
    found = []
    for index, record in enumerate(wire, start=1):
        body = run_dir / "wire-bodies" / f"request-{index:03d}.json"
        if record.get("model_requested") == model and record["path"].endswith("/messages") and body.is_file():
            found.append((record, body.read_text(encoding="utf-8")))
    return found


def _input_tokens(record: dict) -> int | None:
    usage = record.get("usage")
    return None if not usage else usage.get("input_tokens", 0) + usage.get("cache_read_input_tokens", 0) + usage.get("cache_creation_input_tokens", 0)


def first_request(adapter: Adapter, tree: Path | None, *, key: str, model: str, effort: str, timeout_s: float = 300, keep: bool = False) -> dict:
    """Run the one-word prompt and describe the first request the harness sent for it."""
    scratch = scratch_dir()
    try:
        workspace = _scratch_workspace(scratch, adapter, tree)
        trial = run_harness(adapter, OVERHEAD_PROMPT, workspace, scratch, key=key, model=model, effort=effort, harness_dir=tree, timeout_s=timeout_s, capture_wire=True)
        main = _requests(scratch, trial.wire, model)
        if not main:
            raise RunError("harness_error", "the harness made no request to the benchmark model")
        record = main[0][0]
        side = sorted({r.get("model_requested") for r in trial.wire if r.get("model_requested") not in (None, model)})
        return {
            "system_chars": record.get("system_chars"),
            "tools": record.get("tools"),
            "input_tokens": _input_tokens(record),
            "max_tokens": record.get("max_tokens"),
            "effort": record.get("effort"),
            "thinking": record.get("thinking"),
            "sampling": record.get("sampling"),
            "calls": trial.model_calls,
            "side_models": side,
            "cost_usd": trial.cost_usd,
        }
    finally:
        if keep:
            print(f"   kept {scratch}  ({adapter.name})")
        else:
            shutil.rmtree(scratch, ignore_errors=True)


def wiring(adapter: Adapter, *, key: str, model: str, effort: str, source: Path | None = None, timeout_s: float = 420, keep: bool = False) -> dict:
    """Install the marked tree, run the three-step prompt, and report what was observed."""
    scratch = scratch_dir()
    try:
        tree = build_probe_tree(scratch / "tree", source)
        workspace = _scratch_workspace(scratch, adapter, tree)
        guard_log = scratch / "guard.log"
        trial = run_harness(
            adapter, WIRING_PROMPT, workspace, scratch, key=key, model=model, effort=effort, harness_dir=tree, timeout_s=timeout_s, capture_wire=True,
            extra_env={"HARNESS_GUARD_LOG": str(guard_log)},
        )  # fmt: skip
        main = _requests(scratch, trial.wire, model)
        first = main[0][1] if main else ""
        everything = "\n".join(body for _, body in main)
        decisions = [json.loads(line) for line in guard_log.read_text(encoding="utf-8").splitlines()] if guard_log.is_file() else []
        in_process = adapter.SYNC_TARGET is None  # the SDK harness applies the policy itself, with no separate guard process
        stamp = workspace / "skill-stamp.txt"
        ran_shell = (workspace / "probe-pass.txt").exists()
        denied_file = (workspace / "probe-deny.txt").exists()
        return {
            "instructions": first.count(MARK_INSTRUCTIONS),
            "skill_listed": MARK_SKILL in first,
            "skill_loaded": stamp.is_file() and MARK_SKILL_BODY in stamp.read_text(encoding="utf-8", errors="replace"),
            "skill_body_seen": MARK_SKILL_BODY in everything,
            "agent_listed": MARK_AGENT in first,
            "ran_shell": ran_shell,
            "hook_ran": None if in_process else len(decisions) > 0,
            "hook_calls": None if in_process else len(decisions),
            "hook_denied": any("Blocked by policy" in t.get("content", "") for t in trial.turns) if in_process else any(d.get("decision") == "deny" for d in decisions),
            "blocked": None if not ran_shell else not denied_file,
            "calls": trial.model_calls,
            "cost_usd": trial.cost_usd,
            "final": trial.final_text[-600:],
        }
    finally:
        if keep:
            print(f"   kept {scratch}  ({adapter.name})")
        else:
            shutil.rmtree(scratch, ignore_errors=True)


def _mark(value) -> str:
    return "n/a" if value is None else ("yes" if value else "NO")


def run_wiring(harnesses: list[str], *, model: str, effort: str, source: Path | None, keep: bool) -> tuple[int, dict]:
    key = api_key()
    results, failed = {}, 0
    print(f"{'harness':12} {'instr.':>6}  {'skill listed':12} {'skill loaded':12} {'agent listed':12} {'hook ran':9} {'hook blocked':12} cost")
    for name in harnesses:
        adapter = ADAPTERS[name]
        if not adapter.available():
            print(f"{name:12} not installed")
            continue
        try:
            r = wiring(adapter, key=key, model=model, effort=effort, source=source, keep=keep)
        except RunError as exc:
            failed += 1
            print(f"{name:12} ERROR {exc.kind}: {exc.detail[:200]}")
            continue
        results[name] = {"version": adapter.version(), **r}
        times = f"{r['instructions']}x"
        cost = "n/a" if r["cost_usd"] is None else f"${r['cost_usd']:.3f}"
        print(f"{name:12} {times:>6}  {_mark(r['skill_listed']):12} {_mark(r['skill_loaded']):12} {_mark(r['agent_listed']):12} {_mark(r['hook_ran']):9} {_mark(r['blocked']):12} {cost}")
    print("\ninstr. = how often the always-on text appears in the first request (1x is right; 0x means it was not loaded, 2x that two files carry it).")
    print("hook blocked = the denied command left no file behind. n/a for 'hook ran' means the harness applies the policy in its own process.")
    return (1 if failed else 0), results


def run_overhead(harnesses: list[str], *, model: str, effort: str, source: Path | None, keep: bool) -> tuple[int, dict]:
    key = api_key()
    tree = source or REPO / "harness"
    results, failed = {}, 0
    print(f"{'harness':12} {'variant':9} {'system chars':>12} {'tools':>5} {'input tokens':>12} {'max_tokens':>10} {'effort':>7}  other models called")
    for name in harnesses:
        adapter = ADAPTERS[name]
        if not adapter.available():
            print(f"{name:12} not installed")
            continue
        for variant, harness_dir in (("stock", None), ("with tree", tree)):
            try:
                r = first_request(adapter, harness_dir, key=key, model=model, effort=effort, keep=keep)
            except RunError as exc:
                failed += 1
                print(f"{name:12} {variant:9} ERROR {exc.kind}: {exc.detail[:200]}")
                continue
            results.setdefault(name, {"version": adapter.version()})[variant] = r
            print(f"{name:12} {variant:9} {r['system_chars']:>12} {r['tools']:>5} {r['input_tokens'] or 0:>12} {r['max_tokens'] or 0:>10} {r['effort'] or '-':>7}  {', '.join(r['side_models']) or '-'}")
    print("\ninput tokens = everything billed as input on the first request (fresh, cache write and cache read together).")
    return (1 if failed else 0), results

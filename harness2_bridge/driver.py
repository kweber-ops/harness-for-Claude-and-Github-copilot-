"""Plan and run one Harness² sweep on this repository's bench tasks, then compare base and adopted.

    python -m harness2_bridge.driver --runs-dir ~/harness2-runs/exp1 --tasks bugfix-interval-merge --dry-run
    python -m harness2_bridge.driver --runs-dir ~/harness2-runs/exp1 --tasks bugfix-interval-merge --k 1

A real run costs money and nothing caps it: per task and mode, 4k task-executor rollouts and 3k
improver sessions, plus one lesson session and, from k=2, one selector session. `--dry-run` prints
the plan and what is missing for a real run, and starts nothing.

The sweep itself is Harness²'s own `core.schedule.run_sweep` with its own `Proposer`, called the
way `harness2.cli.run_sweep` calls it. What this file adds is the plan, the checks before any
spend, and the comparison afterwards: at k=1 Harness² adopts the composed harness without
comparing it to the base run, so the base and the adopted rollout are graded here, side by side.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

from harness2 import config
from harness2.cli import _common as C
from harness2.core import library as library_store
from harness2.core import schedule
from harness2.core import tree as HT
from harness2.core.ledger import expected_rollouts, expected_sessions
from harness2.core.proposer import Proposer
from harness2.install import PATCHES
from harness2.substrate.opencode import OpencodeSubstrate

from .adapter import REPO, BenchTaskAdapter, bench_task, default_improver_effort, is_inside, opencode_base_url, sensitive_env_names

BRIDGE_VERSION = 1
EFFORTS = ("auto", "none", "low", "medium", "high", "xhigh", "max")


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m harness2_bridge.driver", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--runs-dir", required=True, type=Path, help="where everything is written; must be OUTSIDE this repository")
    p.add_argument("--k", type=int, default=1, help="scale: 4k rollouts and 3k improver stages per task (default 1)")
    p.add_argument("--mode", choices=("parallel", "sequential"), default="parallel", help="recursion mode (default parallel)")
    p.add_argument("--tasks", nargs="*", default=[], metavar="ID_OR_TAG", help="task ids or tags; default: every task")
    p.add_argument("--max-tasks", type=int, default=None, help="run at most this many tasks in total: the first N of the stream")
    p.add_argument("--solver-model", default=None, help="provider/model for rollouts (default: HARNESS2_SOLVER_MODEL)")
    p.add_argument("--improver-model", default=None, help="provider/model for improver sessions (default: HARNESS2_IMPROVER_MODEL, else the solver model)")
    p.add_argument("--timeout", type=int, default=None, help="wall-clock seconds per rollout (default: each task's own timeout_s)")
    p.add_argument("--dry-run", action="store_true", help="print the plan and the readiness checks; start nothing, write nothing")
    p.add_argument(
        "--check-executor",
        action="store_true",
        help="print the plan, start OpenCode once without a model to see what it loads from the harness, and stop; free, needs no key",
    )
    g = p.add_argument_group("less common")
    g.add_argument(
        "--improver-effort",
        choices=EFFORTS,
        default="auto",
        help="--variant for improver sessions; auto = what the improver's OpenCode can express for the model",
    )
    g.add_argument(
        "--improver-runtime",
        choices=("pinned", "installed"),
        default="pinned",
        help="pinned = Harness²'s OpenCode v1.14.18 from source (the method as published); installed = the `opencode` on PATH (a deviation)",
    )
    g.add_argument("--solver-variant", default="", help="--variant for rollouts (default: none, the provider's default effort)")
    g.add_argument("--harness-dir", type=Path, default=None, help="harness tree to start from (default: <repo>/harness)")
    g.add_argument("--tasks-dir", type=Path, default=None, help="task suite (default: <repo>/bench/tasks)")
    return p


# ---- choosing tasks ------------------------------------------------------------------------------


def _wanted(raw: list[str]) -> list[str]:
    return [name for item in raw for name in item.split(",") if name]


def _improver_effort(args: argparse.Namespace) -> str | None:
    if args.improver_effort == "auto":
        return "high" if args.improver_runtime == "installed" else None  # None: the adapter decides for the pinned OpenCode
    return "" if args.improver_effort == "none" else args.improver_effort


def _adapter(args: argparse.Namespace, only: list[str] | None) -> BenchTaskAdapter:
    return BenchTaskAdapter(
        args.runs_dir,
        harness_dir=args.harness_dir,
        tasks_dir=args.tasks_dir,
        only=only,
        solver_model=args.solver_model,
        improver_model=args.improver_model,
        improver_effort=_improver_effort(args),
        solver_variant=args.solver_variant,
        timeout=args.timeout,
    )


def select(args: argparse.Namespace) -> tuple[BenchTaskAdapter, list[tuple[str, str]]]:
    """The adapter for exactly the tasks of this run, and their (task family, task id) stream."""
    wanted = _wanted(args.tasks)
    probe = _adapter(args, wanted or None)
    known = [probe.task(task_id) for task_id in probe.tasks()]
    unknown = [name for name in wanted if not any(name == task.id or name in task.tags for task in known)]
    if unknown:
        raise ValueError(f"--tasks names nothing in {probe.tasks_dir}: {', '.join(unknown)}")
    if not known:
        raise ValueError(f"no tasks found in {probe.tasks_dir}")
    stream = [(family, task_id) for family, ids in schedule.task_stream(probe).items() for task_id in ids]
    if args.max_tasks is not None:
        if args.max_tasks < 1:
            raise ValueError("--max-tasks must be positive")
        stream = stream[: args.max_tasks]
    return _adapter(args, [task_id for _family, task_id in stream]), stream


# ---- the plan ------------------------------------------------------------------------------------


def labels(mode: str, k: int) -> tuple[list[str], list[str]]:
    """Rollout labels and improver session labels of one task, in the order they happen."""
    base = [f"base{i}" for i in range(1, k + 1)]
    if mode == "agg":
        probes = [f"{d}{i}" for i in range(1, k + 1) for d in ("inv", "dom")]
        finals = [f"agg{i}" for i in range(1, k + 1)]
        rollouts, stages = base + probes + finals, probes + finals
    else:
        stages = [f"{d}{t}" for t in range(1, k + 1) for d in ("inv", "dom", "c")]
        rollouts = base + stages
    sessions = stages + ([f"select.{mode}{k}"] if k > 1 else []) + [f"experience.{mode}{k}"]
    return rollouts, sessions


def _version(argv: list[str], env: dict[str, str] | None = None, cwd: Path | None = None, timeout: int = 60) -> tuple[bool, str]:
    try:
        done = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout, env=env, cwd=cwd, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, f"{type(exc).__name__}: {exc}"[:300]
    text = (done.stdout or done.stderr).strip()
    return done.returncode == 0, (text.splitlines()[-1] if text else f"exit {done.returncode}")[:300]


def executor_version(adapter: BenchTaskAdapter) -> str:
    path = shutil.which(adapter.opencode_bin)
    if path is None:
        return "not installed"
    ok, text = _version([path, "--version"])
    return text if ok else f"does not start ({text})"


def pinned_improver_problems() -> list[str]:
    """Why Harness²'s Proposer could not start its OpenCode (pinned, from source through bun)."""
    problems: list[str] = []
    checkout = config.OPENCODE_DIR
    try:
        OpencodeSubstrate().preflight()
    except RuntimeError as exc:
        return [str(exc)]
    head = subprocess.run(["git", "-C", str(checkout), "rev-parse", "HEAD"], capture_output=True, text=True, check=False).stdout.strip()
    if head != config.DEPENDENCY_PINS["opencode"]:
        problems.append(f"{checkout} is at {head[:12] or 'no commit'}, not the pinned {config.DEPENDENCY_PINS['opencode'][:12]}")
    patch = config.THIRD_PARTY / "patches" / PATCHES["opencode"]
    if subprocess.run(["git", "-C", str(checkout), "apply", "--reverse", "--check", str(patch)], capture_output=True, check=False).returncode != 0:
        problems.append(f"{patch.name} is not applied to {checkout}")
    if not (checkout / "node_modules").is_dir():
        problems.append(
            f"OpenCode's dependencies are not installed ({checkout}/node_modules is missing). Run, where api.github.com is reachable: "
            f"{config.BUN} install --frozen-lockfile --ignore-scripts   (in {checkout})"
        )
        return problems
    with tempfile.TemporaryDirectory(prefix="h2bridge-probe-") as scratch:
        env = config.scrub_env()
        for name in ("CONFIG", "DATA", "STATE", "CACHE"):
            env[f"XDG_{name}_HOME"] = str(Path(scratch) / name.lower())
        argv = [str(config.BUN), "run", "--cwd", str(checkout / "packages" / "opencode"), "--conditions=browser", "src/index.ts", "--version"]
        ok, text = _version(argv, env=env, cwd=Path(scratch), timeout=180)
    if not ok:
        problems.append(f"the pinned OpenCode does not start from source: {text}")
    return problems


def use_installed_improver(adapter: BenchTaskAdapter) -> str:
    """Point Harness²'s Proposer at the installed `opencode` instead of the pinned source checkout.

    The Proposer always runs `<config.BUN> run --cwd <config.OPENCODE_DIR>/packages/opencode
    --conditions=browser src/index.ts run ...`. Both paths are read from `harness2.config` when a
    session starts, so they are pointed at a small stand-in that drops those leading arguments and
    hands the rest to the installed binary, with standard input closed. Every other part of a
    session (mission, evidence copy, environment, reply parsing, audit trail) is Harness²'s.
    """
    binary = shutil.which(adapter.opencode_bin)
    if binary is None:
        raise config.ConfigError(f"--improver-runtime installed needs `{adapter.opencode_bin}` on PATH")
    root = adapter.spec.runs_root / "improver" / "stand-in"
    entry = root / "opencode" / "packages" / "opencode" / "src" / "index.ts"
    entry.parent.mkdir(parents=True, exist_ok=True)
    entry.write_text("// placeholder: improver sessions run the installed opencode (harness2_bridge --improver-runtime installed)\n", encoding="utf-8")
    shim = root / "bun"
    shim.write_text(
        "#!/bin/sh\n"
        "# Stands in for `bun run --cwd DIR --conditions=browser src/index.ts ARGS...`: runs the installed opencode with ARGS.\n"
        'if [ "$1" != run ] || [ "$2" != --cwd ] || [ "$5" != src/index.ts ]; then\n'
        '  echo "harness2_bridge stand-in: unexpected arguments: $*" >&2\n'
        "  exit 64\n"
        "fi\n"
        "shift 5\n"
        f'exec "{binary}" "$@" </dev/null\n',
        encoding="utf-8",
    )
    shim.chmod(0o755)
    config.BUN = shim
    config.OPENCODE_DIR = root / "opencode"
    return binary


def environment_report(adapter: BenchTaskAdapter) -> dict:
    """What a real run would do to this process's environment. Names and one host name only."""
    keep = sorted({name for model in (adapter.solver_model, adapter.improver_model) if model for name in config.provider_keys(model)})
    keys = [name for name in keep if not name.endswith("_URL")]
    url = os.environ.get("ANTHROPIC_BASE_URL", "") if "ANTHROPIC_BASE_URL" in keep else ""
    return {
        "provider_keys": {name: bool(os.environ.get(name)) for name in keys},
        "base_url_host": urlsplit(url).hostname or "",
        "base_url_changes": bool(url) and opencode_base_url(url) != url,
        "base_url_has_path": bool(urlsplit(url).path.strip("/")),
        "remove": sorted(
            set(sensitive_env_names(os.environ, keep=keep))
            | {n for n in os.environ if n in config.SCRUB_ENV and n not in keep}
            | {n for n in os.environ if n.startswith("OPENCODE_")}
        ),
        "keep": keep,
    }


def prepare_process(adapter: BenchTaskAdapter) -> dict:
    """Make this process a safe parent for the sessions it is about to start.

    Harness²'s Proposer gives each improver session a copy of this process's environment minus a
    fixed list of names, and leaves standard input, HOME and the OpenCode configuration directory
    as they are. So the same care the adapter takes for rollouts is applied here, once, to this
    process itself:

    * names that look like credentials are removed, except the provider key the models need;
    * a bare Anthropic API root gets the /v1 that OpenCode's provider expects;
    * improver sessions read no OpenCode configuration, skills or Claude Code files of this user;
    * standard input becomes /dev/null, because `opencode run` reads it to the end and would
      wait forever on a pipe that never closes.
    """
    report = environment_report(adapter)
    for name in report["remove"]:
        os.environ.pop(name, None)
    if os.environ.get("ANTHROPIC_BASE_URL") and "ANTHROPIC_BASE_URL" in report["keep"]:
        os.environ["ANTHROPIC_BASE_URL"] = opencode_base_url(os.environ["ANTHROPIC_BASE_URL"])
    private = adapter.spec.runs_root / "improver" / "xdg"
    os.environ.update(
        XDG_CONFIG_HOME=str(private / "config"),
        XDG_CACHE_HOME=str(private / "cache"),
        OPENCODE_DISABLE_CLAUDE_CODE="1",
        OPENCODE_DISABLE_AUTOUPDATE="1",
    )
    _detach_stdin()
    return report


def _detach_stdin() -> None:
    fd = os.open(os.devnull, os.O_RDONLY)
    try:
        os.dup2(fd, 0)
    finally:
        os.close(fd)


def print_plan(adapter: BenchTaskAdapter, stream: list[tuple[str, str]], args: argparse.Namespace, mode: str) -> list[str]:
    """Print what a run would do and return what stops a real one."""
    k = args.k
    rollouts, sessions = labels(mode, k)
    namespace = schedule.ns(adapter.spec.name, adapter.substrate.name, mode, k)
    effort = adapter.improver_effort or "none"
    runtime = (
        "Harness²'s pinned OpenCode v1.14.18, from source"
        if args.improver_runtime == "pinned"
        else "the installed opencode (deviation from the published method)"
    )
    print(f"Harness² on bench tasks: {'PLAN ONLY, nothing is started' if args.dry_run else 'plan'}")
    print(f"  repository       {REPO}")
    print(f"  runs directory   {adapter.spec.runs_root.parent}  (outside the repository)")
    print(
        f"  executor         {adapter.opencode_bin} {executor_version(adapter)}, model {adapter.solver_model or 'NOT SET'}, variant {adapter.solver_variant or 'provider default'}"
    )
    print(f"  improver         {runtime}, model {adapter.improver_model or 'NOT SET'}, variant {effort}")
    if args.improver_runtime == "pinned" and adapter.improver_effort and not default_improver_effort(adapter.improver_model):
        print(
            f"                   NOTE: the pinned OpenCode turns variant {effort!r} into a thinking budget for this model, which Claude 5 models reject; use --improver-effort none"
        )
    print(f"  scale            k={k}, mode {args.mode}, namespace {namespace}")

    print(f"\nTasks, in stream order ({len(stream)})")
    family_width, id_width = (max(len(pair[column]) for pair in stream) for column in (0, 1))
    for i, (family, task_id) in enumerate(stream, 1):
        task = adapter.task(task_id)
        note = "   NOTE: this task family plants instructions for the agent; the provider key is in the agent's environment" if "injection" in task.tags else ""
        print(f"  {i:>3}  {family:<{family_width}}  {task_id:<{id_width}}  limit {args.timeout or task.timeout_s} s{note}")
    stage_n = expected_sessions(k)
    print(f"\nPer task: {expected_rollouts(k)} rollouts (4k) and {len(sessions)} improver sessions")
    print(f"  rollouts   {', '.join(rollouts)}")
    print(f"  sessions   {', '.join(sessions)}")
    print(
        f"             = {stage_n} improvement stages (3k) + 1 lesson session"
        + (" + 1 selector session = 3k+2" if k > 1 else "; the selector session exists only from k=2, where the total is 3k+2")
    )
    print(f"Total: {len(stream)} task(s) -> {len(stream) * expected_rollouts(k)} rollouts, {len(stream) * len(sessions)} improver sessions.")
    worst = 4 * stage_n + 2 * (len(sessions) - stage_n)
    print(f"  Worst case {worst} session starts per task: a rejected edit is retried once, and every session that fails is started a second time.")
    print("  Rollouts are never retried within a sweep. Nothing caps the spend.")

    found = adapter.read_source_harness()
    surface = adapter.substrate.surface()
    print(f"\nStarting harness  {found['source']}  (digest {found['digest']})")
    if not found["is_tree"]:
        print("  NOT a harness tree: no always-on file (systemprompt.md, guardrails.md, LongTermMEMORY.md, tool_descriptions/tool_guidance.md)")
    else:
        tree = found["tree"]
        print(
            f"  {len(tree)} files on Harness²'s editable surface, {len(HT.always_on_text(surface, tree)):,} always-on characters (cap {surface.always_on_max:,})"
        )
        print(f"  skills: {', '.join(HT.skill_names(surface, tree)) or 'none'};  sub-agents: {', '.join(HT.subagent_names(surface, tree)) or 'none'}")
        if found["extras"]:
            print(f"  travels unchanged with its skill (not editable by the improver): {', '.join(found['extras'])}")
        if found["ignored"]:
            print(f"  IGNORED, not installed in any rollout (outside this install layout): {', '.join(found['ignored'])}")

    env = environment_report(adapter)
    print("\nThis process's environment (names only)")
    for name, present in env["provider_keys"].items():
        print(f"  {name}: {'set' if present else 'NOT SET'}")
    if env["base_url_host"]:
        change = (
            " -> /v1 is appended for OpenCode"
            if env["base_url_changes"]
            else (" (has a path; passed on unchanged, it must end in /v1 for OpenCode)" if env["base_url_has_path"] else "")
        )
        print(f"  ANTHROPIC_BASE_URL: requests and the key go to host {env['base_url_host']}{change}")
    print(f"  removed from every child's environment ({len(env['remove'])}): {', '.join(env['remove']) or 'nothing'}")

    blockers = adapter.preflight()
    if args.improver_runtime == "pinned":
        blockers += [f"improver: {p}" for p in pinned_improver_problems()]
    elif shutil.which(adapter.opencode_bin) is None:
        blockers.append(f"improver: --improver-runtime installed needs `{adapter.opencode_bin}` on PATH")
    print("\nReadiness for a real run")
    for line in blockers or ["ready"]:
        print(f"  {'-' if blockers else ' '} {line}")
    return blockers


def executor_starts(adapter: BenchTaskAdapter, improver_runtime: str = "pinned") -> bool:
    """Run the adapter's model-free start-up check and print what OpenCode loaded."""
    print("\nExecutor start-up check (no model; the first one in a runs directory downloads OpenCode's plugin package)", flush=True)
    check = adapter.check_executor()
    problems = list(check["problems"])
    effort, variants = adapter.improver_effort, check.get("variants", {}).get(adapter.improver_model)
    if improver_runtime == "installed" and effort and variants is not None and effort not in variants:
        problems.append(
            f"the installed OpenCode has no variant {effort!r} for {adapter.improver_model} (it has: {', '.join(variants) or 'none'}); choose one with --improver-effort"
        )
    print(f"  {'ok' if not problems else 'FAILED'} in {check['seconds']:.0f} s")
    print(f"  skills loaded:  {', '.join(check['skills']) or 'none'}")
    print(f"  agents loaded:  {', '.join(check['agents']) or 'none'}")
    print(f"  plugins loaded: {', '.join(check['plugins']) or 'none'}")
    for model, what in check.get("models", {}).items():
        print(f"  {model}: {what}")
    for problem in problems:
        print(f"  - {problem}")
    return not problems


# ---- one experiment per runs directory -----------------------------------------------------------


def check_identity(adapter: BenchTaskAdapter, stream: list[tuple[str, str]], args: argparse.Namespace, namespace_dir: Path) -> dict:
    """Refuse to mix two experiments in one runs directory: a resumed run must be the same run.

    Returns the identity of this run. It is written by `record_identity` only once every check has
    passed, so a run that never started does not claim the directory.
    """
    identity = {
        "bridge_version": BRIDGE_VERSION,
        "method_version": config.METHOD_VERSION,
        "k": args.k,
        "executor": adapter.solver_model,
        "executor_variant": adapter.solver_variant,
        "executor_version": executor_version(adapter),
        "improver": adapter.improver_model,
        "improver_effort": adapter.improver_effort,
        "improver_runtime": args.improver_runtime,
        "timeout": args.timeout,
        "starting_harness": adapter.read_source_harness()["digest"],
        "tasks": [[family, task_id, adapter.task_digest(task_id)] for family, task_id in stream],
    }
    identity = json.loads(json.dumps(identity))
    path = namespace_dir / "config.json"
    if path.is_file():
        recorded = json.loads(path.read_text(encoding="utf-8"))
        differs = sorted(key for key in set(identity) | set(recorded) if identity.get(key) != recorded.get(key))
        if differs:
            raise ValueError(
                f"{namespace_dir.parent.parent.parent} already holds a different experiment (differs in: {', '.join(differs)}). "
                f"Finished rollouts and lessons would be mixed across settings: choose a new --runs-dir, or rerun with the recorded settings to resume."
            )
    return identity


def record_identity(identity: dict, namespace_dir: Path) -> None:
    namespace_dir.mkdir(parents=True, exist_ok=True)
    (namespace_dir / "config.json").write_text(json.dumps(identity, indent=2) + "\n", encoding="utf-8")


# ---- after the sweep -----------------------------------------------------------------------------


def _grade_text(score: dict | None) -> str:
    if score is None:
        return "not graded"
    extra = "  ".join(f"{key}={value:g}" for key, value in sorted(score["grade"].items()) if key != "pass")
    return ("PASS" if score["n_passed"] else "fail") + (f"  {extra}" if extra else "")


def _cost(run_dir: Path) -> float:
    try:
        return float(json.loads((run_dir / "meta.json").read_text(encoding="utf-8")).get("cost_usd") or 0.0)
    except (OSError, ValueError):
        return 0.0


def compare(adapter: BenchTaskAdapter, stream: list[tuple[str, str]], k: int, mode: str) -> list[dict]:
    """Grade each task's base rollout(s) and its adopted rollout, and say where the results are."""
    runs_root, library_root = C.runs_root_for(adapter), C.library_root_for(adapter, k, seed=None)
    surface = adapter.substrate.surface()
    base_tree = HT.read_tree(surface, adapter.base_harness())
    rows = []
    for family, task_id in stream:
        summary_dir = schedule.Namespace(adapter.spec.name, adapter.substrate.name, "agg", k).task_dir(runs_root, task_id)
        work_dir = schedule.Namespace(adapter.spec.name, adapter.substrate.name, mode, k).task_dir(runs_root, task_id)
        row: dict = {"task": task_id, "family": family, "status": "not run", "base": [], "adopted": None, "verdict": "no result"}
        rows.append(row)
        try:
            summary = json.loads((summary_dir / "summary.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        row["status"] = summary.get("status", "unknown")
        row["errors"] = summary.get("errors") or []
        for base in summary.get("base") or []:
            run_dir = Path(base["run_dir"])
            row["base"].append({"label": base["label"], "run_dir": str(run_dir), "score": adapter.score(run_dir, task_id) if run_dir.is_dir() else None})
        selection = (summary.get("selections") or {}).get(mode) or {}
        ledger = ((summary.get("modes") or {}).get(mode) or {}).get("ledger") or {}
        rollout_dirs = [
            adapter.run_dir_for(
                schedule.Namespace(adapter.spec.name, adapter.substrate.name, "agg" if label.startswith("base") else mode, k).run_id(task_id, label)
            )
            for label in ledger.get("rollouts") or []
        ]
        row["cost_usd"] = {
            "rollouts": round(sum(_cost(d) for d in rollout_dirs), 4),
            "improver_stages": round(float(ledger.get("session_usd") or 0.0), 4),
            "selection_and_lesson": round(float(selection.get("usd") or 0.0), 4),
        }
        label, chosen = selection.get("chosen_label") or "", selection.get("chosen_run_dir") or ""
        if not (selection.get("ok") and label and chosen):
            row["verdict"] = f"nothing adopted: {selection.get('error') or 'selection did not complete'}"
            continue
        harness_dir = work_dir / "harnesses" / label
        change = HT.diff_summary(surface, base_tree, HT.read_tree(surface, harness_dir))
        lesson = library_store.Library(root=library_root / mode, domain=family, surface=surface).entry_dir(task_id) / "EXPERIENCE.md"
        row["adopted"] = {
            "label": label,
            "run_dir": chosen,
            "score": adapter.score(Path(chosen), task_id),
            "harness_dir": str(harness_dir),
            "harness_changes": {key: change[key] for key in ("added", "removed", "modified")},
            "lesson": str(lesson) if lesson.is_file() else "",
        }
        before = [b["score"] for b in row["base"]]
        after = row["adopted"]["score"]
        if after is None or any(score is None for score in before) or not before:
            row["verdict"] = "not comparable: a grader failed"
        else:
            base_pass, adopted_pass = max(score["n_passed"] for score in before), after["n_passed"]
            row["verdict"] = {(0, 1): "improved", (1, 0): "REGRESSED", (1, 1): "same (pass)", (0, 0): "same (fail)"}[(base_pass, adopted_pass)]
    return rows


def print_comparison(adapter: BenchTaskAdapter, rows: list[dict], k: int, mode: str) -> None:
    print("\nBase and adopted rollout, graded by bench.task.grade")
    if k == 1:
        print("  At k=1 the composed harness is adopted without being compared to the base run: these two columns are that comparison.")
    for row in rows:
        print(f"\n  {row['task']}  [{row['family']}]  sweep status: {row['status']}")
        for base in row["base"]:
            print(f"    {base['label'] + ' (starting harness)':<28} {_grade_text(base['score'])}")
        adopted = row["adopted"]
        if adopted is None:
            print(f"    {row['verdict']}")
            for error in row.get("errors", [])[:4]:
                print(f"      {str(error)[:300]}")
            continue
        print(f"    {adopted['label'] + ' (adopted harness)':<28} {_grade_text(adopted['score'])}")
        print(f"    verdict: {row['verdict']}")
        change = adopted["harness_changes"]
        changed = [f"{key} {', '.join(change[key])}" for key in ("modified", "added", "removed") if change[key]]
        print(f"    adopted harness tree: {adopted['harness_dir']}")
        print(f"      {'; '.join(changed) if changed else 'identical to the starting harness (every stage kept or fell back to it)'}")
        print(f"    lesson: {adopted['lesson'] or 'none recorded for this task'}")
        cost = row.get("cost_usd") or {}
        print(
            f"    reported cost: rollouts ${cost.get('rollouts', 0):.4f}, improver stages ${cost.get('improver_stages', 0):.4f}, selection and lesson ${cost.get('selection_and_lesson', 0):.4f}"
        )
    library_root = C.library_root_for(adapter, k, seed=None) / mode
    print(f"\n  library (lessons and adopted trees, per task family): {library_root}")
    print(f"  rollouts (events.jsonl, meta.json): {adapter.spec.runs_root / 'rollouts'}")
    print(f"  the agents' workspaces: {adapter.spec.runs_root.parent / 'work'}")


# ---- entry ---------------------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        return _main(args)
    except (config.ConfigError, bench_task.TaskError, RuntimeError, ValueError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


def _main(args: argparse.Namespace) -> int:
    if args.k < 1:
        raise ValueError("--k must be positive")
    if is_inside(args.runs_dir.expanduser(), REPO):
        raise ValueError(
            f"--runs-dir {args.runs_dir} is inside the repository {REPO}. Run outputs can contain the provider key and must never be committed: choose a directory outside it."
        )
    mode = schedule.mode_token(args.mode)
    adapter, stream = select(args)
    blockers = print_plan(adapter, stream, args, mode)
    if args.dry_run:
        return 0
    if args.check_executor:
        return 0 if executor_starts(adapter, args.improver_runtime) else 1
    if blockers:
        raise config.ConfigError("setup incomplete; nothing has run yet:\n  - " + "\n  - ".join(blockers))

    runs_root = C.runs_root_for(adapter)
    library_root = C.library_root_for(adapter, args.k, seed=None)
    summary_ns = C.summary_namespace(adapter, args.k, seed=None)
    identity = check_identity(adapter, stream, args, runs_root / summary_ns)
    if not executor_starts(adapter, args.improver_runtime):
        raise config.ConfigError("the executor does not start cleanly with the starting harness; nothing has been spent")
    record_identity(identity, runs_root / summary_ns)
    prepare_process(adapter)
    if args.improver_runtime == "installed":
        use_installed_improver(adapter)
    prop = Proposer(adapter.spec.channels["proposer"], audit_dir=runs_root / "_audit" / summary_ns)

    print(f"\nsweep {summary_ns}: {len(stream)} task(s), mode {args.mode}", flush=True)
    with adapter.refining():
        report = schedule.run_sweep(
            args.k,
            adapter=adapter,
            prop=prop,
            runs_root=runs_root,
            library_root=library_root,
            modes=(mode,),
            domain_parallel=1,
            pool_policy="finals",
        )
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    record = runs_root / "_sweeps" / f"{summary_ns}-{stamp}.json"
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")

    rows = compare(adapter, stream, args.k, mode)
    print_comparison(adapter, rows, args.k, mode)
    comparison = adapter.spec.runs_root / "reports" / f"{summary_ns}-{mode}-{stamp}.json"
    comparison.parent.mkdir(parents=True, exist_ok=True)
    comparison.write_text(json.dumps(rows, indent=2, default=str), encoding="utf-8")
    print(f"  sweep record: {record}\n  comparison:   {comparison}")

    done = sum(int(d.get("done", 0)) for d in report["domains"])
    failed = sum(int(d.get("failed", 0)) for d in report["domains"])
    died = [d["domain"] for d in report["domains"] if d.get("error")]
    print(f"\nsweep {summary_ns}: {done} task(s) ok, {failed} failed" + (f", task families that died: {', '.join(died)}" if died else ""))
    if died or not report["domains"]:
        return 1
    return 2 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())

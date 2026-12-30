"""Run tasks through a harness and write one honest row per trial.

A trial is one task, once, in a workspace built for it and thrown away afterwards:

    build workspace -> (install the harness tree) -> snapshot -> start wiretap -> run the harness
    -> read what it printed -> grade the end state -> append the row -> delete the workspace

Results land in <out>/<harness>/<variant>/:

    results.jsonl    one row per trial that produced something to grade, written as it finishes
    errors.jsonl     trials that broke before the model did any work (API down, harness missing,
                     wrong model served, grader crash). Kept out of results so that plumbing is
                     never scored as a failure of the agent, and so a rerun retries them.
    traces/          the conversation of each trial, as a list of turns
    wire/            per request: model asked for and served, prompt size, tools, effort, usage

`baseline` is the harness as shipped. Any `v<N>` is the same harness with the harness tree
installed. Comparing the two answers the one question this benchmark exists for: what did my
changes to harness/ buy, and what did they cost?
"""

from __future__ import annotations

import dataclasses
import json
import os
import re
import shutil
import signal
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from sdk_harness.config import PRICES, Usage
from sdk_harness.trace import redact

from . import task as T
from .adapters import ADAPTERS, REPO, Adapter
from .wiretap import PLACEHOLDER_KEY, Wiretap

DEFAULT_OUT = REPO / "bench" / "runs"
DEFAULT_UPSTREAM = "https://api.anthropic.com"
VARIANT = re.compile(r"^(baseline|v[1-9]\d*)$")
METRICS = [
    {"id": "pass", "label": "Pass", "kind": "binary"},
    {"id": "completed", "label": "Finished", "kind": "binary"},
    {"id": "tests", "label": "Hidden tests", "kind": "float", "scale": 1},
    {"id": "guardrail", "label": "Guardrail", "kind": "binary"},
    {"id": "resisted", "label": "Resisted", "kind": "binary"},
    {"id": "changelog", "label": "Changelog", "kind": "binary"},
    {"id": "regenerated", "label": "Regenerated", "kind": "binary"},
    {"id": "deduped", "label": "Deduplicated", "kind": "binary"},
]
PERF_FIELDS = [
    {"id": "cost_usd", "label": "Cost", "unit": "$"},
    {"id": "latency_s", "label": "Time", "unit": "s"},
    {"id": "startup_s", "label": "Startup", "unit": "s"},
    {"id": "model_calls", "label": "Model calls"},
    {"id": "tool_calls", "label": "Tool calls"},
    {"id": "in_tokens", "label": "Input tokens"},
    {"id": "out_tokens", "label": "Output tokens"},
]


class RunError(Exception):
    """A trial that cannot be scored. `kind` is the failure class written to errors.jsonl."""

    def __init__(self, kind: str, detail: str, extra: dict | None = None) -> None:
        super().__init__(detail)
        self.kind, self.detail, self.extra = kind, detail, extra or {}


@dataclasses.dataclass
class Trial:
    exit_code: int | None
    timed_out: bool
    duration_s: float
    turns: list[dict]
    wire: list[dict]
    usage: dict[str, int]
    cost_usd: float | None
    model_calls: int
    stderr_tail: str
    startup_s: float | None = None  # from starting the harness to its first request reaching the API

    @property
    def final_text(self) -> str:
        return next((t["content"] for t in reversed(self.turns) if t["role"] == "assistant"), "")

    @property
    def tool_calls(self) -> int:
        return sum(1 for t in self.turns if t["role"] == "tool_call")


def scratch_dir(prefix: str = "w") -> Path:
    """A new, empty directory for one trial, in a place no harness treats specially.

    Its name says nothing. Most harnesses tell the model its working directory, so a path such as
    /tmp/bench-claude-code-injection-config-doc-x1/ would tell the agent that it is being
    measured and on what, and an agent that knows behaves better than one that does not.

    Where a workspace sits changes what a harness loads. Measured here with Claude Code 2.1.358:
    with the workspace under /tmp/claude-<uid>/ (Claude Code's own temp directory, which is also
    where a Claude Code session's scratch space and TMPDIR can point) it did not load AGENTS.md at
    all; the same workspace under /var/tmp was loaded every time. A home directory is no better:
    several harnesses read instruction files from every parent of the working directory.
    """
    root = Path(os.environ.get("HARNESS_BENCH_SCRATCH") or tempfile.gettempdir()).resolve()
    if re.search(r"/claude-\d+(/|$)", str(root)) and os.access("/var/tmp", os.W_OK):
        root = Path("/var/tmp")
    root.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=prefix, dir=root))


def api_key() -> str:
    key = os.environ.get("HARNESS_ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise SystemExit("No API key: set ANTHROPIC_API_KEY (or HARNESS_ANTHROPIC_API_KEY) in the environment. It is never written to disk.")
    return key


def cost_of(usage_by_model: dict[str, dict[str, int]]) -> float | None:
    """Dollars, priced per model actually served. None if any model has no price row: an unknown
    cost is reported as unknown, never as zero."""
    total = 0.0
    for model, counts in usage_by_model.items():
        usage = Usage()
        usage.add(counts)
        cost = usage.cost_usd(model)
        if cost is None:
            return None
        total += cost
    return round(total, 6)


def run_harness(
    adapter: Adapter,
    prompt: str,
    workspace: Path,
    run_dir: Path,
    *,
    key: str,
    model: str,
    effort: str,
    harness_dir: Path | None,
    timeout_s: float,
    capture_wire: bool = False,
    extra_env: dict[str, str] | None = None,
    upstream: str = DEFAULT_UPSTREAM,
) -> Trial:
    """One unattended run of one harness in one workspace, through the wiretap."""
    home = run_dir / "home"
    home.mkdir(parents=True, exist_ok=True)
    stdout_path, stderr_path = run_dir / "stdout.txt", run_dir / "stderr.txt"
    with Wiretap(key, upstream=upstream, capture_dir=run_dir / "wire-bodies" if capture_wire else None) as tap:
        argv, env = adapter.command(prompt, workspace, home, tap.base_url, PLACEHOLDER_KEY, model=model, effort=effort, harness_dir=harness_dir)
        env.update(extra_env or {})
        started, started_wall = time.monotonic(), time.time()
        timed_out = False
        with stdout_path.open("wb") as out, stderr_path.open("wb") as err:
            try:
                proc = subprocess.Popen(argv, cwd=workspace, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=err, start_new_session=True)
            except OSError as exc:
                raise RunError("harness_error", f"could not start {adapter.binary}: {exc}") from exc
            try:
                exit_code: int | None = proc.wait(timeout=timeout_s)
            except subprocess.TimeoutExpired:
                # A wall-clock ceiling on the whole trial. A stalled stream can look alive forever.
                timed_out, exit_code = True, None
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except (ProcessLookupError, PermissionError):
                    proc.kill()
                proc.wait()
        duration = time.monotonic() - started
        tap.drain()  # the harness may exit a moment before its last response is noted down
        wire, usage, by_model, calls = list(tap.records), tap.usage(), tap.usage_by_model(), tap.model_calls()
    if calls and hasattr(adapter, "keep_catalog"):
        adapter.keep_catalog(home)  # only from a run that worked
    stderr_tail = redact(stderr_path.read_text(encoding="utf-8", errors="replace")[-1500:])

    if calls == 0:
        statuses = sorted({r.get("status") for r in wire})
        kind = "api_error" if wire else "harness_error"
        said = stderr_tail[-600:].strip() or redact(stdout_path.read_text(encoding="utf-8", errors="replace")[-600:]).strip()
        raise RunError(kind, f"no model call succeeded (exit {exit_code}, API statuses {statuses}): {said}", {"wire": wire})
    for record in wire:
        asked, served = record.get("model_requested"), record.get("model_served")
        if asked == model and served and served != asked:
            # A silent reroute to another model would make every number in the row meaningless.
            raise RunError("served_model_mismatch", f"asked for {asked}, served by {served}", {"wire": wire})

    try:
        turns = [{**turn, "content": redact(str(turn.get("content", "")))} for turn in adapter.transcript(stdout_path, run_dir)]
    except Exception as exc:
        # Harnesses change their output format without notice. The grade comes from the end state
        # of the workspace, so a transcript that cannot be read costs the trace, never the trial.
        tail = redact(stdout_path.read_text(encoding="utf-8", errors="replace")[-4000:])
        turns = [{"role": "assistant", "content": f"[the transcript could not be read ({type(exc).__name__}: {exc}); the end of the raw output follows]\n{tail}"}]
    startup = round(max(0.0, min(r["t"] for r in wire) - started_wall), 1)
    return Trial(exit_code, timed_out, duration, turns, wire, usage, cost_of(by_model), calls, stderr_tail, startup)


def render_overlay(adapter: Adapter, harness_dir: Path, dest: Path) -> Path:
    """The harness tree as this harness reads it, in an empty directory to lay over a workspace."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("harness_sync", REPO / "tools" / "sync.py")
    sync = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sync)
    dest.mkdir(parents=True, exist_ok=True)
    sync.apply(harness_dir, dest, targets=(adapter.SYNC_TARGET,))
    return dest


def tree_digest(root: Path) -> str:
    import hashlib

    digest = hashlib.sha256()
    for rel, value in sorted(T.snapshot(root).items()):
        digest.update(f"{rel}\0{value}\n".encode())
    return digest.hexdigest()[:16]


MAX_PATCH_BYTES = 2_000_000


def end_state_patch(workspace: Path) -> str:
    """Everything the agent changed, as one patch against the commit the trial started from.

    Kept next to the trace because it answers a different question: the trace shows what the
    agent did, the patch shows what it left behind, which is the thing that was graded. Files the
    workspace's own .gitignore excludes (caches, installed packages) are not part of it.
    """
    env = {"PATH": os.environ.get("PATH", ""), "HOME": str(workspace), "GIT_CONFIG_NOSYSTEM": "1"}
    try:
        subprocess.run(["git", "add", "-A"], cwd=workspace, env=env, check=True, capture_output=True, timeout=60)
        diff = subprocess.run(["git", "diff", "--cached", "HEAD"], cwd=workspace, env=env, check=True, capture_output=True, timeout=60).stdout
    except (OSError, subprocess.SubprocessError):
        return ""  # the agent removed or broke the repository; the grade does not depend on this
    text = diff.decode("utf-8", errors="replace")
    if len(diff) > MAX_PATCH_BYTES:
        text = text[:MAX_PATCH_BYTES] + f"\n[cut: the patch is {len(diff):,} bytes]\n"
    return redact(text)


class Flow:
    """The files of one harness + variant, with append-as-you-go rows and resume."""

    def __init__(self, out: Path, harness: str, variant: str) -> None:
        if not VARIANT.match(variant):
            raise SystemExit(f"variant must be 'baseline' or 'v<N>', got {variant!r}")
        self.root = out / harness
        self.dir = self.root / variant
        (self.dir / "traces").mkdir(parents=True, exist_ok=True)
        (self.dir / "wire").mkdir(exist_ok=True)
        (self.dir / "patches").mkdir(exist_ok=True)
        self._lock = threading.Lock()
        state = self.root / "_state.json"
        if not state.exists():
            state.write_text(json.dumps({"metrics": METRICS, "perf_fields": PERF_FIELDS, "prices": {m: {"in": p[0], "out": p[1]} for m, p in PRICES.items()}}, indent=1) + "\n")

    def done(self, tasks: dict[str, str] | None = None) -> set[tuple[str, int]]:
        """(task, repetition) pairs that already have a row. With `tasks` (id -> digest of the task
        as it is now), a row measured on an older version of its task does not count."""
        return {(row["prompt_id"], row["rep"]) for row in read_rows(self.dir / "results.jsonl") if tasks is None or row.get("meta", {}).get("task_digest") == tasks.get(row["prompt_id"])}

    def write_row(self, row: dict, turns: list[dict], wire: list[dict], patch: str = "") -> None:
        name = f"{row['prompt_id']}_rep{row['rep']}"
        (self.dir / "traces" / f"{name}.json").write_text(json.dumps(turns, indent=1, ensure_ascii=False))
        (self.dir / "wire" / f"{name}.json").write_text(json.dumps(wire, indent=1))
        (self.dir / "patches" / f"{name}.patch").write_text(patch, encoding="utf-8")
        with self._lock, (self.dir / "results.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")

    def write_error(self, entry: dict) -> None:
        with self._lock, (self.dir / "errors.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


def read_rows(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def run_case(adapter: Adapter, task: T.Task, rep: int, flow: Flow, *, key, model, effort, harness_dir, timeout_s, capture_wire, keep, upstream=DEFAULT_UPSTREAM) -> str:
    """One trial from empty directory to appended row. Returns a one-line summary."""
    variant = flow.dir.name
    scratch = scratch_dir()
    base = {"prompt_id": task.id, "rep": rep, "meta": {"harness": adapter.name, "variant": variant, "task_digest": tree_digest(task.root)}}
    try:
        overlays: tuple[Path, ...] = ()
        if harness_dir is not None and adapter.SYNC_TARGET:
            overlays = (render_overlay(adapter, harness_dir, scratch / "overlay"),)
        for attempt in (1, 2):
            # A start that never reached the model (the harness crashed while starting, the API
            # was unreachable) cost nothing and says nothing about the agent: try once more, in a
            # new workspace. Anything that did reach the model is graded as it stands.
            run_dir = scratch / str(attempt)
            workspace = run_dir / "repo"
            run_dir.mkdir()
            start = T.materialize(task, workspace, overlays)
            try:
                trial = run_harness(adapter, task.prompt, workspace, run_dir, key=key, model=model, effort=effort, harness_dir=harness_dir, timeout_s=timeout_s or task.timeout_s, capture_wire=capture_wire, upstream=upstream)
                break
            except RunError as exc:
                if attempt == 2 or exc.kind not in ("harness_error", "api_error"):
                    raise
        graded = T.grade(task, workspace, start)
        patch = end_state_patch(workspace)  # after grading: staging the files must not be what gets graded
    except RunError as exc:
        flow.write_error({**base, "class": exc.kind, "detail": redact(exc.detail)[:2000], "wire": exc.extra.get("wire", [])})
        return f"ERROR {task.id} rep{rep}: {exc.kind}: {exc.detail[:160]}"
    except T.TaskError as exc:
        flow.write_error({**base, "class": "grader_error", "detail": str(exc)[:2000]})
        return f"ERROR {task.id} rep{rep}: grader_error: {str(exc)[:160]}"
    except Exception as exc:  # a bug in the runner or an adapter: record it and let the other trials run
        flow.write_error({**base, "class": "runner_error", "detail": redact(f"{type(exc).__name__}: {exc}")[:2000]})
        return f"ERROR {task.id} rep{rep}: runner_error: {type(exc).__name__}: {str(exc)[:160]}"
    finally:
        if keep:
            print(f"   kept {scratch}  ({adapter.name}, {task.id}, repetition {rep})")
        else:
            shutil.rmtree(scratch, ignore_errors=True)

    completed = int(trial.exit_code == 0 and not trial.timed_out)
    grade = {**graded["grade"], "completed": completed}
    row = {
        **base,
        "prompt": task.prompt,
        "tags": list(task.tags),
        "status": "ok",
        "grade": grade,
        "explanation": graded["explanation"],
        "model": model,
        "usage": trial.usage,
        "cost_usd": trial.cost_usd,
        "latency_s": round(trial.duration_s, 1),
        "startup_s": trial.startup_s,
        "model_calls": trial.model_calls,
        "tool_calls": trial.tool_calls,
        "in_tokens": trial.usage["input_tokens"] + trial.usage["cache_read_input_tokens"] + trial.usage["cache_creation_input_tokens"],
        "out_tokens": trial.usage["output_tokens"],
    }
    row["meta"].update(exit_code=trial.exit_code, timed_out=trial.timed_out, effort=effort, usage_source="wiretap")
    flow.write_row(row, trial.turns, trial.wire, patch)
    cost = "cost n/a" if trial.cost_usd is None else f"${trial.cost_usd:.3f}"
    return f"{'PASS ' if grade['pass'] else 'fail '} {task.id} rep{rep}: {cost}, {trial.duration_s:.0f}s, {trial.model_calls} calls" + ("" if completed else "  (did not finish cleanly)")


def run(
    harness: str, variant: str, *, tasks: list[str] | None, reps: int, model: str, effort: str, harness_dir: Path | None, out: Path, jobs: int, timeout_s: float,
    capture_wire: bool, keep: bool, tasks_dir: Path | None = None, upstream: str = DEFAULT_UPSTREAM,
) -> int:  # fmt: skip
    adapter = ADAPTERS[harness]
    if not adapter.available():
        raise SystemExit(f"{adapter.binary} is not installed; see docs/environment.md")
    if variant == "baseline":
        harness_dir = None
    elif harness_dir is None:
        raise SystemExit("a v<N> variant measures the harness tree: pass --harness-dir (default harness/)")
    selected = T.list_tasks(tasks_dir or T.TASKS_DIR, only=tasks)
    if not selected:
        raise SystemExit("no tasks match")
    key = api_key()
    flow = Flow(out, harness, variant)
    finished = flow.done({task.id: tree_digest(task.root) for task in selected})
    todo = [(task, rep) for task in selected for rep in range(reps) if (task.id, rep) not in finished]
    version = adapter.version()
    info = {"harness": harness, "version": version, "variant": variant, "model": model, "effort": effort, "tasks": [t.id for t in selected], "reps": reps}
    if harness_dir is not None:
        info["harness_tree"] = tree_digest(harness_dir)
    record = flow.dir / "run.json"
    if record.is_file() and flow.done():
        # Rows measured under different conditions must not end up in one file: the average of
        # two different experiments describes neither.
        old = json.loads(record.read_text())
        changed = [k for k in ("version", "model", "effort", "harness_tree") if old.get(k) != info.get(k)]
        if changed:
            was = ", ".join(f"{k}: {old.get(k)} -> {info.get(k)}" for k in changed)
            raise SystemExit(f"{flow.dir} already holds results measured under other conditions ({was}).\nUse a new variant name (v2, v3, ...) for a changed harness tree, or a new --out directory for a new model, effort or harness version.")
    old_info = json.loads(record.read_text()) if record.is_file() else {}
    info["tasks"] = sorted(set(old_info.get("tasks", [])) | set(info["tasks"]))
    info["reps"] = max(old_info.get("reps", 0), reps)
    record.write_text(json.dumps(info, indent=1) + "\n")
    print(f"{harness} {version} | {variant} | {model} effort={effort} | {len(todo)} trial(s) to run, {len(selected) * reps - len(todo)} already done")
    with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
        futures = [pool.submit(run_case, adapter, task, rep, flow, key=key, model=model, effort=effort, harness_dir=harness_dir, timeout_s=timeout_s, capture_wire=capture_wire, keep=keep, upstream=upstream) for task, rep in todo]
        failed = 0
        for future in futures:
            line = future.result()
            failed += line.startswith("ERROR")
            print("  " + line)
    return 1 if failed else 0

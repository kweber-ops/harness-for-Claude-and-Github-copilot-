"""This repository's bench tasks behind Harness²'s ``BenchmarkAdapter`` protocol.

One rollout is one bench task, attempted once by the installed ``opencode`` binary:

    harness tree  -> rendered the way Harness²'s ``workspace_agents_md`` mode renders it
                     (AGENTS.md, .opencode/skills, .opencode/agent, .opencode/plugin, scripts/)
    workspace     -> bench.task.materialize(task, dest, overlays=(rendered tree,)): the harness
                     files are part of the starting snapshot, so they never count as the agent's change
    run           -> opencode run <prompt> --model <provider/model> --format json --auto --dir <workspace>
                     stdin closed, own HOME and XDG directories, wall-clock limit on the process group
    evidence      -> the event stream as a trajectory, the workspace diff as the deliverable
    measurement   -> bench.task.grade, only through score(), never while a sweep is refining

Nothing here calls a model by itself: ``launch_opencode`` is the one function that starts the
executor, and the tests replace it.

Everything a run writes goes under ``runs_root``, which must lie outside this repository: the
provider key is in the executor's environment, so a trajectory can contain it.
"""

from __future__ import annotations

import contextlib
import dataclasses
import difflib
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Iterator, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from harness2 import config
from harness2.benchmarks.jobbench import render_opencode_tree
from harness2.core import context as evidence
from harness2.core import runmark as RM
from harness2.core import tree as HT
from harness2.core.spec import BenchPrompts, BenchSpec, ChannelSpec
from harness2.substrate.opencode import OpencodeSubstrate

REPO = Path(__file__).resolve().parents[1]

try:
    from bench import task as bench_task
except ModuleNotFoundError:  # started from another directory: the benchmark package is a sibling
    sys.path.insert(0, str(REPO))
    from bench import task as bench_task

__all__ = [
    "BenchTaskAdapter",
    "LaunchResult",
    "RolloutError",
    "default_improver_effort",
    "is_inside",
    "launch_opencode",
    "opencode_base_url",
    "run_opencode_command",
    "sensitive_env_names",
]

# ---- files of one rollout ------------------------------------------------------------------------

STREAM = "events.jsonl"  # OpenCode's `--format json` events, one per line, provider key redacted
STDERR = "stderr.log"
META = "meta.json"  # exit status, wall time, tokens and cost summed from step_finish events
START = "start.json"  # bench.task.materialize's starting snapshot: relative path -> sha256
INSTALLED = "installed.json"  # workspace paths the harness install wrote (never the agent's change)

# OpenCode writes these into every `.opencode` directory it loads (config.ts `ensureGitignore`
# and the background install of its plugin package). They are its bookkeeping, not the agent's work.
OPENCODE_GITIGNORE = "node_modules\npackage.json\npackage-lock.json\nbun.lock\n.gitignore"
OPENCODE_BOOKKEEPING = (".opencode/package.json", ".opencode/package-lock.json", ".opencode/bun.lock", ".opencode/bun.lockb")

# ---- what the improver is told about the work ----------------------------------------------------
# BenchPrompts rejects text about measurement, so every field below describes the work only.

WORK = (
    "Software engineering on small repositories. The agent starts in the root of one repository "
    "with a written request - a defect to find and fix, a feature to add from a specification, a "
    "refactoring, or a question that has to be answered from the code - and delivers its result as "
    "changes to that repository's files. Requests are written the way a colleague writes them: "
    "they describe a symptom or a goal, not the files to touch. Finding the cause, keeping the "
    "change no larger than the request, leaving files the request did not ask about alone, "
    "following the repository's own documented rules, and confirming the result with the "
    "project's own checks all matter; prose alone is not a substitute for a working change."
)
INV_LEVERS = (
    "- read the request, then the repository's own instructions (README, contributing notes, "
    "documented commands) before the first edit, and work from the commands they name\n"
    "- reproduce the reported behaviour with a failing check before editing, and rerun the same "
    "check after the change\n"
    "- search for every caller and every sibling of the code being changed before choosing where "
    "to edit\n"
    "- keep the edit inside the request: no drive-by reformatting, no renamed public names, no "
    "touched file without a reason\n"
    "- run the project's full test command before finishing, and say in the final message what "
    "was run, what it showed and what was not checked"
)
DOM_LEVERS = (
    "- state the contract of the unit being changed - inputs, ordering, boundaries, empty and "
    "duplicate cases, error behaviour - before changing it\n"
    "- fix the cause where it originates rather than patching the symptom at the call site that "
    "was reported\n"
    "- treat tests, fixtures, specifications and generated files as sources of truth with an "
    "owner: change them only when the request asks for it\n"
    "- follow the repository's existing conventions for naming, layout, error handling and test style"
)
YARDSTICK = (
    "Did the run find the cause from the code and a reproduction rather than from a guess, change "
    "only what the request needs, leave tests, fixtures and unrelated files as they were, keep "
    "behaviour that existing callers rely on, and confirm the result by running the project's own "
    "checks before reporting?"
)
SELECTION_CHECKS = (
    "Prefer the code change that resolves the request at its cause, keeps the project's existing "
    "tests passing, covers the boundary cases the request implies, edits no file it had no reason "
    "to edit, and leaves the repository in a state a reviewer could merge. A change that only makes "
    "the reported example pass, or that edits tests or fixtures to get there, is worse than a "
    "smaller correct one."
)

# Paths that must never reach an improver session: a task directory's hidden half.
LEAK_GLOBS = ("grader/*", "solution/*", "hidden_tests/*", "_hidden_tests/*", "grade.py", "task.toml")

# Names a harness path cannot use here: LEAK_GLOBS would stop a harness carrying them from being
# stored or shown, long after the edit that introduced them was accepted.
_LEAK_NAMES = {"grader", "solution", "hidden_tests", "_hidden_tests"}
_LEAK_FILES = {"grade.py", "task.toml"}
_BUILTIN_AGENTS = {"build", "plan", "general", "explore", "compaction", "summary", "title"}
_BUILTIN_SKILLS = {"customize-opencode"}

# Template slots the renderer fills in always-on text; any other `{{ name }}` renders as nothing.
_SLOT = re.compile(r"\{\{\s*(\w+)\s*\}\}")
_TASK_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")

_MAX_FILE_BYTES = 200_000  # a changed file larger than this is named, not shown
_MAX_DIFF_CHARS = 400_000  # the whole deliverable text
_MAX_LISTED = 200  # changed paths listed by name
_MAX_FULL_FILES = 20  # changed files served whole next to the diff


class RolloutError(RuntimeError):
    """The executor did not do any work that could be kept. The rollout stays unmarked, so the
    next attempt runs it again instead of serving an empty run as evidence."""


# ---- environment ---------------------------------------------------------------------------------

_SECRET_WORDS = ("TOKEN", "SECRET", "PASSWORD", "PASSWD", "CREDENTIAL", "APIKEY", "PRIVATE_KEY")
_SECRET_PARTS = {"KEY", "AUTH", "COOKIE"}


def sensitive_env_names(env: Mapping[str, str], keep: Sequence[str] = ()) -> list[str]:
    """Names in `env` that look like credentials, minus `keep`. Names only: no value is read.

    Harness²'s `config.scrub_env` removes a fixed list of names. A developer shell usually holds
    more than that list (cloud tokens, CI tokens, an SSH agent socket, git configuration injected
    through GIT_CONFIG_KEY_n), and all of it would be visible to an agent with a shell.
    """
    kept = set(keep)
    out = []
    for name in env:
        if name in kept:
            continue
        upper = name.upper()
        if upper.startswith("GIT_CONFIG_") or any(word in upper for word in _SECRET_WORDS) or _SECRET_PARTS.intersection(upper.split("_")):
            out.append(name)
    return sorted(out)


def opencode_base_url(url: str) -> str:
    """An Anthropic base URL in the form OpenCode's provider expects.

    The Anthropic SDK takes the API root (https://api.anthropic.com) and appends /v1/messages.
    OpenCode uses the Vercel AI SDK, which appends /messages only, so its base URL has to end in
    /v1. The provider pinned by Harness² (@ai-sdk/anthropic 3.0.64) does not correct the bare root,
    and a bare root there means a 404 on every request.
    """
    parts = urlsplit(url.strip())
    if not parts.scheme or not parts.netloc or parts.path.strip("/"):
        return url.strip()
    return urlunsplit((parts.scheme, parts.netloc, "/v1", parts.query, parts.fragment))


# Model ids for which the OpenCode pinned by Harness² (v1.14.18 plus its compatibility patch) can
# express `--variant high`: as adaptive thinking (transform.ts `anthropicAdaptiveEfforts`), or as a
# thinking budget on a model that still accepts one.
_PINNED_ADAPTIVE = ("opus-4-6", "opus-4.6", "opus-4-7", "opus-4.7", "opus-4-8", "opus-4.8", "sonnet-4-6", "sonnet-4.6")
_BUDGET_ERA = ("opus-4-5", "sonnet-4-5", "haiku-4-5", "opus-4-1", "opus-4-0", "sonnet-4-0", "3-7-sonnet", "opus-4-2025", "sonnet-4-2025")


def default_improver_effort(model: str) -> str:
    """The `--variant` Harness²'s Proposer should pass for `model`; "" means pass none.

    Harness² defaults to "high". For an Anthropic model the pinned OpenCode does not know, "high"
    becomes `thinking: {type: "enabled", budgetTokens: 16000}`, which Claude 5 models reject with
    a 400. Without a variant the request carries no thinking setting and the API default applies.
    """
    provider, _, name = model.partition("/")
    if provider != "anthropic":
        return "high"
    return "high" if any(tag in name for tag in _PINNED_ADAPTIVE + _BUDGET_ERA) else ""


def is_inside(path: Path | str, parent: Path | str) -> bool:
    """Whether `path` is `parent` or lies below it, after resolving symlinks."""
    try:
        Path(path).resolve().relative_to(Path(parent).resolve())
        return True
    except ValueError:
        return False


# ---- the executor process ------------------------------------------------------------------------


@dataclasses.dataclass(frozen=True)
class LaunchResult:
    exit_code: int | None
    timed_out: bool
    wall_s: float


def _stop_group(proc: subprocess.Popen, grace: float) -> None:
    """End the whole process group: a polite signal, a short wait, then SIGKILL for what is left."""
    for sig, wait in ((signal.SIGTERM, grace), (signal.SIGKILL, None)):
        try:
            os.killpg(proc.pid, sig)
        except (ProcessLookupError, PermissionError):
            pass
        try:
            proc.wait(timeout=wait)
        except subprocess.TimeoutExpired:
            continue


def launch_opencode(
    argv: Sequence[str],
    *,
    cwd: Path,
    env: Mapping[str, str],
    stdout_path: Path,
    stderr_path: Path,
    timeout: float,
    grace: float = 5.0,
) -> LaunchResult:
    """Run one headless OpenCode session to its end or to the wall-clock limit.

    Standard input is closed: `opencode run` reads it to the end whenever it is not a terminal, so
    an open pipe makes it wait forever. The session gets its own process group, and that whole
    group is ended on a timeout and again after a normal exit, so nothing an agent started in the
    background outlives the rollout or keeps writing into a workspace that is about to be read.
    """
    started = time.monotonic()
    timed_out = False
    with open(stdout_path, "wb") as out, open(stderr_path, "wb") as err:
        proc = subprocess.Popen([str(a) for a in argv], cwd=str(cwd), env=dict(env), stdin=subprocess.DEVNULL, stdout=out, stderr=err, start_new_session=True)
        try:
            code: int | None = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out, code = True, None
            _stop_group(proc, grace)
        except BaseException:  # Ctrl-C included: a paid session must not keep running unattended
            _stop_group(proc, grace)
            raise
        else:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
    return LaunchResult(exit_code=code, timed_out=timed_out, wall_s=round(time.monotonic() - started, 3))


def run_opencode_command(argv: Sequence[str], *, cwd: Path, env: Mapping[str, str], timeout: float, out_path: Path) -> tuple[int, str, str]:
    """Run one short OpenCode command and return (exit status, standard output, standard error).

    Standard output goes to a file and is read back: OpenCode exits without draining a pipe, so
    output longer than the pipe's buffer arrives cut off (seen at about 126 KB), while a file gets
    all of it. `launch_opencode` writes to a file for the same reason.
    """
    with open(out_path, "wb") as out:
        done = subprocess.run(
            [str(a) for a in argv], cwd=str(cwd), env=dict(env), stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.PIPE, timeout=timeout, check=False
        )
    return done.returncode, out_path.read_text(encoding="utf-8", errors="replace"), done.stderr.decode("utf-8", errors="replace")


# ---- small helpers -------------------------------------------------------------------------------


def _write_json(path: Path, value) -> None:
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _read_json(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _events(path: Path) -> Iterator[dict]:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict):
            yield event


def _part(event: dict) -> dict:
    part = event.get("part")
    return part if isinstance(part, dict) else {}


def _number(value) -> float:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0.0


def _text_of(path: Path) -> str | None:
    """A file as text, or None when it is too large, unreadable or not text."""
    try:
        if path.stat().st_size > _MAX_FILE_BYTES:
            return None
        data = path.read_bytes()
    except OSError:
        return None
    if b"\x00" in data:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


@dataclasses.dataclass(frozen=True)
class Changes:
    """What differs between a workspace and its starting snapshot."""

    added: tuple[str, ...]
    modified: tuple[str, ...]
    deleted: tuple[str, ...]
    harness: tuple[str, ...]  # harness-installed files the agent changed: reported, not a deliverable

    @property
    def paths(self) -> list[str]:
        return sorted({*self.added, *self.modified, *self.deleted})


class BenchTaskAdapter:
    """`bench/tasks` behind the BenchmarkAdapter protocol, with OpenCode as the executor.

    runs_root        where everything is written; must be outside this repository
    harness_dir      the harness tree a sweep starts from (default: <repo>/harness)
    tasks_dir, only  the task suite and an optional filter of ids or tags (bench.task.list_tasks)
    solver_model     provider/model for rollouts (default: HARNESS2_SOLVER_MODEL)
    improver_model   provider/model for improver sessions (default: HARNESS2_IMPROVER_MODEL, else the solver's)
    improver_effort  `--variant` for improver sessions; None picks what the pinned OpenCode can express
    solver_variant   `--variant` for rollouts; "" leaves the provider default
    timeout          wall-clock seconds per rollout; None uses each task's own timeout_s
    """

    def __init__(
        self,
        runs_root: Path | str,
        *,
        harness_dir: Path | str | None = None,
        tasks_dir: Path | str | None = None,
        only: Sequence[str] | None = None,
        solver_model: str | None = None,
        improver_model: str | None = None,
        improver_effort: str | None = None,
        improver_steps: int = 120,
        improver_timeout: int = 3600,
        solver_variant: str = "",
        timeout: int | None = None,
        opencode_bin: str = "opencode",
        name: str = "bench",
    ) -> None:
        root = Path(runs_root).expanduser().resolve()
        if is_inside(root, REPO):
            raise ValueError(
                f"runs_root {root} is inside the repository {REPO}. Trajectories can contain the provider key "
                f"and must never be committed: choose a directory outside the repository."
            )
        self.harness_source = Path(harness_dir).expanduser().resolve() if harness_dir else REPO / "harness"
        self.tasks_dir = Path(tasks_dir).expanduser().resolve() if tasks_dir else bench_task.TASKS_DIR
        self.only = list(only) if only else None
        self.solver_model = (solver_model or os.environ.get("HARNESS2_SOLVER_MODEL") or config.SOLVER_MODEL_OC or "").strip()
        self.improver_model = (improver_model or os.environ.get("HARNESS2_IMPROVER_MODEL") or self.solver_model).strip()
        self.improver_effort = default_improver_effort(self.improver_model) if improver_effort is None else improver_effort
        self.solver_variant = solver_variant
        self.timeout = int(timeout) if timeout else None
        self.opencode_bin = opencode_bin

        self.substrate = OpencodeSubstrate()
        channel = ChannelSpec("opencode", self.improver_model, effort=self.improver_effort, steps=int(improver_steps), timeout=int(improver_timeout))
        self.spec = BenchSpec(
            name=name,
            runs_root=root / name,
            install_mode="workspace_agents_md",
            prompts=BenchPrompts(
                work=WORK,
                domain_word="task family",
                deliverable_word="code change",
                inv_levers=INV_LEVERS,
                dom_levers=DOM_LEVERS,
                yardstick=YARDSTICK,
                selection_checks=SELECTION_CHECKS,
            ),
            channels={"proposer": channel, "selector": channel},
            domain_word="task family",
            leak_globs=LEAK_GLOBS,
            # OpenCode loads .opencode/agent/<name>.md and offers it through its task tool.
            allow_subagents=True,
        )
        self._rollouts = self.spec.runs_root / "rollouts"
        self._base_root = self.spec.runs_root / "base"
        # What an agent can see of its surroundings (its working directory, its HOME) lives apart
        # from everything named after the suite, a task or a stage.
        self._work = root / "work"

        self._lock = threading.RLock()
        self._tasks: dict[str, bench_task.Task] | None = None
        self._base: dict | None = None
        self._changes_cache: dict[str, Changes] = {}
        self._refining = 0

    # ---- tasks -----------------------------------------------------------------------------------

    def _load(self) -> dict[str, bench_task.Task]:
        with self._lock:
            if self._tasks is None:
                found = bench_task.list_tasks(self.tasks_dir, self.only)
                for task in found:
                    if not _TASK_ID.fullmatch(task.id) or task.id in _LEAK_NAMES:
                        raise ValueError(
                            f"task id {task.id!r} cannot be used here: ids become directory names inside the improver's "
                            f"context, so they must match [A-Za-z0-9][A-Za-z0-9_.-]* and must not be one of {sorted(_LEAK_NAMES)}"
                        )
                self._tasks = {task.id: task for task in found}
            return self._tasks

    def task(self, task_id: str) -> bench_task.Task:
        tasks = self._load()
        if task_id not in tasks:
            raise KeyError(f"unknown task {task_id!r}; this adapter has {sorted(tasks)}")
        return tasks[task_id]

    def tasks(self, split: str = "all") -> list[str]:
        if split != "all":
            raise ValueError(f"the bench suite has no splits; got split={split!r}, expected 'all'")
        return list(self._load())

    def domain_of(self, task_id: str) -> str:
        return self.task(task_id).tags[0]

    def task_prompt(self, task_id: str) -> str:
        return self.task(task_id).prompt

    def task_files(self, task_id: str) -> Path | None:
        return None

    def task_digest(self, task_id: str) -> str:
        """What a rollout answered: the prompt plus every file of the starting workspace."""
        task = self.task(task_id)
        return RM.inputs_fingerprint(task.prompt, task.workspace_template)

    # ---- the harness a sweep starts from ---------------------------------------------------------

    def read_source_harness(self) -> dict:
        """The harness tree as Harness² can use it, read from `harness_source` without writing.

        tree     the files on Harness²'s editable surface (what an improver sees and edits)
        extras   other files inside a skill directory (references, assets). Harness² cannot edit
                 them, but OpenCode loads a skill as a directory, so they travel unchanged with
                 every harness that still has the skill - base and candidates alike.
        ignored  everything else in the directory: not installed and not editable
        """
        surface = self.substrate.surface()
        source = self.harness_source
        off_surface: list[str] = []
        tree = HT.read_tree(surface, source, rejected=off_surface)
        skills = set(HT.skill_names(surface, tree))
        extras = sorted(rel for rel in off_surface if rel.split("/")[0] == surface.skill_dir and rel.count("/") >= 2 and rel.split("/")[1] in skills)
        digest = hashlib.sha256()
        for rel in sorted(tree):
            digest.update(f"{rel}\0{tree[rel]}\0".encode("utf-8", errors="replace"))
        for rel in extras:
            digest.update(f"+{rel}\0{_sha256(source / rel)}\0".encode())
        return {
            "source": str(source),
            "is_tree": HT.is_tree(surface, source),
            "tree": tree,
            "extras": extras,
            "ignored": sorted(set(off_surface) - set(extras)),
            "digest": digest.hexdigest()[:16],
        }

    def harness_problems(self, tree: Mapping[str, str]) -> list[str]:
        """Every reason the scheduler would reject this tree as an edit, in the order it checks:
        Harness²'s rules, this executor's, and the tripwire for text that cannot be served as evidence."""
        problems: list[str] = []
        for check in (
            lambda: HT.validate(
                self.substrate.surface(),
                dict(tree),
                allow_subagents=self.spec.allow_subagents,
                reserved_scripts=HT.RESERVED_SCRIPTS | self.spec.reserved_scripts,
            ),
            lambda: self.validate_tree(dict(tree)),
            lambda: evidence.assert_tree_has_no_grader_verdicts(dict(tree)),
        ):
            try:
                check()
            except ValueError as exc:
                problems += [part for part in str(exc).split(" | ") if part]
        return problems

    def _ensure_base(self) -> dict:
        with self._lock:
            if self._base is not None:
                return self._base
            found = self.read_source_harness()
            if not found["is_tree"]:
                always_on = ", ".join(self.substrate.surface().always_on)
                raise FileNotFoundError(
                    f"{self.harness_source} is not an OpenCode harness tree: none of {always_on} exists. An absent tree would make "
                    f"every base rollout silently harness-free. To start from an empty harness on purpose, create an empty systemprompt.md there."
                )
            manifest = _read_json(self._base_root / "manifest.json", {})
            snapshot = self._base_root / "harness"
            if manifest.get("digest") != found["digest"] or manifest.get("fingerprint") != RM.fingerprint(snapshot):
                shutil.rmtree(self._base_root, ignore_errors=True)
                HT.write_tree(self.substrate.surface(), found["tree"], snapshot, stubs=False)
                for rel in found["extras"]:
                    target = self._base_root / "extras" / rel
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(self.harness_source / rel, target)
                manifest = {
                    "source": found["source"],
                    "digest": found["digest"],
                    "fingerprint": RM.fingerprint(snapshot),
                    "extras": found["extras"],
                    "ignored": found["ignored"],
                    "taken_at": datetime.now(UTC).isoformat(timespec="seconds"),
                }
                _write_json(self._base_root / "manifest.json", manifest)
            self._base = manifest
            return manifest

    def base_harness(self) -> Path:
        """A frozen copy of the editable surface of `harness_source`, taken once per adapter.

        The scheduler copies this directory whole into an improver session and reads the base tree
        from it, so it holds surface files only and does not move while someone edits the source.
        """
        self._ensure_base()
        return self._base_root / "harness"

    def validate_tree(self, tree: dict[str, str]) -> None:
        """What this executor cannot install, as prose an improver can act on."""
        surface = self.substrate.surface()
        slots = set(self._render_context())
        problems: list[str] = []
        for rel in sorted(tree):
            parts = rel.split("/")
            if parts[0] == "scripts" and len(parts) == 2 and parts[1].startswith("_"):
                problems.append(
                    f"{rel} would not be installed: script names beginning with '_' are skipped by the installer; rename it without the leading underscore"
                )
            if rel in surface.always_on:
                unknown = sorted(set(_SLOT.findall(tree[rel])) - slots)
                if unknown:
                    problems.append(
                        f"{rel} uses the template slot(s) {', '.join('{{ ' + s + ' }}' for s in unknown)}, which this deployment does not define "
                        f"(defined: {', '.join(sorted(slots))}); an undefined slot is replaced by nothing. Write the text out, or use single braces"
                    )
            reserved = [part for part in parts[:-1] if part in _LEAK_NAMES] + [part for part in parts[-1:] if part in _LEAK_FILES]
            if reserved:
                problems.append(
                    f"{rel}: the name `{reserved[0]}` is reserved on this deployment, and a harness that uses it cannot be stored or shown as evidence; rename it"
                )
        for name in HT.skill_names(surface, tree):
            if name in _BUILTIN_SKILLS:
                problems.append(f"{surface.skill_dir}/{name}: `{name}` is a skill built into the executor; choose another name")
        for name in HT.subagent_names(surface, tree):
            if name in _BUILTIN_AGENTS:
                problems.append(
                    f"sub_agents/{name}: `{name}` is one of the executor's own agents ({', '.join(sorted(_BUILTIN_AGENTS))}) and would replace it; choose another name"
                )
        for rel in sorted(tree):
            parts = rel.split("/")
            if parts[0] == "scripts" and len(parts) == 2 and rel.endswith(".py"):
                clash = [task.id for task in self._load().values() if (task.workspace_template / rel).exists()]
                if clash:
                    problems.append(
                        f"{rel} cannot be installed: the repositories the agent works in already contain a file at that path, and installing would overwrite it; rename the script"
                    )
        if problems:
            raise ValueError(" | ".join(problems))

    # ---- where things live -----------------------------------------------------------------------

    def run_dir_for(self, run_id: str) -> Path:
        return self._rollouts / HT.normalize_rel(run_id)

    def _run_id_of(self, run_dir: Path | str) -> str:
        return Path(run_dir).resolve().relative_to(self._rollouts.resolve()).as_posix()

    def workspace_for(self, run_dir: Path | str) -> Path:
        """The agent's working directory for a run; the run's home directory is its sibling `home`.

        The path is derived from the run id but does not show it: run ids carry the task id and
        the stage label, and the agent sees both paths (OpenCode puts the working directory into
        its context, and HOME is in its environment).
        """
        digest = hashlib.sha1(self._run_id_of(run_dir).encode()).hexdigest()[:16]
        return self._work / digest / "repo"

    # ---- installing a harness --------------------------------------------------------------------

    def _render_context(self) -> dict[str, str]:
        return {
            "env_description": "A command-line workspace holding one software repository; standard command-line and Python tooling is available.",
            "domain_focus": "software engineering",
            "date": datetime.now(UTC).date().isoformat(),
            "working_directory": "the repository root (the current directory)",
        }

    def render_overlay(self, harness_dir: Path, task: bench_task.Task, dest: Path) -> list[str]:
        """Render one harness tree into `dest` as the files to lay over the task's workspace.

        Returns the relative paths written. AGENTS.md is appended to a task's own AGENTS.md when
        the repository ships one; any other path the repository already has is refused rather
        than overwritten.
        """
        base = self._ensure_base()
        install = self.substrate.materialise(harness_dir, self.spec, {})
        try:
            staged = install.staging_dir
            for rel in base["extras"]:
                skill, target = staged.joinpath(*rel.split("/")[:2]), staged / rel
                if (skill / "SKILL.md").is_file() and not target.exists():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(self._base_root / "extras" / rel, target)
            render_opencode_tree(staged, dest, self._render_context())
        finally:
            shutil.rmtree(install.staging_dir, ignore_errors=True)

        template = task.workspace_template
        rendered, own = dest / "AGENTS.md", template / "AGENTS.md"
        if rendered.is_file() and own.is_file():
            rendered.write_text(
                own.read_text(encoding="utf-8", errors="replace").rstrip("\n") + "\n\n" + rendered.read_text(encoding="utf-8"), encoding="utf-8"
            )
        opencode_dir = dest / ".opencode"
        if any(p.is_file() for p in opencode_dir.rglob("*")) and not (template / ".opencode" / ".gitignore").exists():
            # Present from the start, so OpenCode does not create it during the run.
            (opencode_dir / ".gitignore").write_text(OPENCODE_GITIGNORE, encoding="utf-8")

        files = [rel.as_posix() for rel in bench_task.iter_files(dest)]
        clashes = sorted(rel for rel in files if rel != "AGENTS.md" and (template / rel).exists())
        if clashes:
            raise ValueError(f"the harness cannot be installed for this task: it would overwrite the repository's own file(s) {', '.join(clashes[:6])}")
        return files

    # ---- the executor ----------------------------------------------------------------------------

    def _model(self) -> str:
        if not self.solver_model:
            raise ValueError("no executor model: pass solver_model or set HARNESS2_SOLVER_MODEL (provider/model, for example anthropic/claude-sonnet-5-6)")
        if "/" not in self.solver_model:
            raise ValueError(f"the executor model must use OpenCode's provider/model form, got {self.solver_model!r}")
        return self.solver_model

    def executor_env(self, model: str, workspace: Path, base_env: Mapping[str, str] | None = None) -> tuple[dict[str, str], list[str]]:
        """The environment of one rollout, and the names removed from the caller's environment.

        A copy of the caller's environment with Harness²'s scrub applied and only this model's
        provider settings kept; then every other name that looks like a credential is removed,
        along with OpenCode settings of the caller's shell. HOME and the four XDG directories
        are the run's own (next to its workspace), so the run sees no configuration, login, skill
        or session of the machine it runs on, and file tools are fenced to the workspace.
        """
        source = dict(os.environ if base_env is None else base_env)
        provider = config.provider_keys(model) if model else ()
        dropped = (
            set(sensitive_env_names(source, keep=provider))
            | {n for n in source if n.startswith("OPENCODE_")}
            | ((set(source) & config.SCRUB_ENV) - set(provider))
        )
        kept = {name: value for name, value in source.items() if name not in dropped and name != "OLDPWD"}
        # Harness²'s reference environment: its scrub, the workspace fence for file tools, the output-token ceiling.
        env = self.substrate.run_env(kept, workspace, model=model or "none/none")
        if env.get("ANTHROPIC_BASE_URL"):
            env["ANTHROPIC_BASE_URL"] = opencode_base_url(env["ANTHROPIC_BASE_URL"])
        home = workspace.parent / "home"
        env.update(
            HOME=str(home),
            PWD=str(workspace),
            XDG_CONFIG_HOME=str(home / "xdg" / "config"),
            XDG_DATA_HOME=str(home / "xdg" / "data"),
            XDG_STATE_HOME=str(home / "xdg" / "state"),
            XDG_CACHE_HOME=str(home / "xdg" / "cache"),
            OPENCODE_DISABLE_AUTOUPDATE="1",  # the executor's version must not change during an experiment
        )
        return env, sorted(dropped)

    def _make_home(self, home: Path) -> None:
        """An empty home for one rollout, sharing one thing with the others: npm's download cache.

        OpenCode installs its plugin package into every configuration directory it loads, at the
        start of every session, through npm's default cache at ~/.npm. In an empty home that is a
        full download before the first model call of every rollout, inside the rollout's time
        limit. The cache is content-addressed and safe to share between concurrent installs.
        """
        home.mkdir(parents=True)
        shared = self._work / "_npm"
        shared.mkdir(parents=True, exist_ok=True)
        (home / ".npm").symlink_to(shared, target_is_directory=True)

    def executor_argv(self, prompt: str, model: str, workspace: Path) -> list[str]:
        if prompt.lstrip().startswith("-"):
            raise ValueError("the task prompt begins with '-', which OpenCode's command line would read as an option")
        # --title: without one OpenCode asks a small model to name the session, an extra call.
        argv = [self.opencode_bin, "run", prompt, "--model", model, "--format", "json", "--auto", "--dir", str(workspace), "--title", "session"]
        if self.solver_variant:
            argv += ["--variant", self.solver_variant]
        return argv

    def _reuse_problem(self, run_dir: Path, workspace: Path, harness_dir: Path, inputs: str, model: str) -> str:
        """ "" when the finished rollout at `run_dir` answers exactly this request, else why not."""
        mark = RM.read_mark(run_dir)
        if not mark:
            return "" if not run_dir.exists() else "it never finished"
        if not RM.is_complete(run_dir, harness_dir=harness_dir, inputs=inputs):
            return RM.why_not(run_dir, harness_dir=harness_dir, inputs=inputs)
        if mark.get("solver_model") != model:
            return f"it was produced by {mark.get('solver_model')}, not {model}"
        if mark.get("solver_variant", "") != self.solver_variant:
            return f"it was produced with variant {mark.get('solver_variant')!r}, not {self.solver_variant!r}"
        if mark.get("base_digest") != self._ensure_base()["digest"]:
            return "the harness tree the experiment started from has changed"
        if not self.artifacts_intact(run_dir):
            return "its files are missing or the workspace changed after it finished"
        return "reusable"

    def execute(self, task_id: str, harness_dir: Path | None, run_id: str, *, timeout: int | None = None) -> Path:
        """Run one rollout and return its run directory; a finished run_id is never run twice."""
        task = self.task(task_id)
        model = self._model()
        source = Path(harness_dir) if harness_dir is not None else self.base_harness()
        run_dir = self.run_dir_for(run_id)
        workspace = self.workspace_for(run_dir)
        inputs = self.task_digest(task_id)
        label = run_id.rsplit("/", 1)[-1]

        problem = self._reuse_problem(run_dir, workspace, source, inputs, model)
        if problem == "reusable":
            return run_dir
        if problem:
            print(f"  [{self.spec.name}-{self.substrate.name}] re-rolling {task_id} {label}: {problem}", flush=True)
        shutil.rmtree(run_dir, ignore_errors=True)
        shutil.rmtree(workspace.parent, ignore_errors=True)
        self._changes_cache.pop(str(run_dir), None)
        run_dir.mkdir(parents=True)
        self._make_home(workspace.parent / "home")

        with tempfile.TemporaryDirectory(prefix="h2bridge-overlay-") as scratch:
            installed = self.render_overlay(source, task, Path(scratch) / "overlay")
            start = bench_task.materialize(task, workspace, overlays=(Path(scratch) / "overlay",))
        _write_json(run_dir / START, start)
        _write_json(run_dir / INSTALLED, installed)

        env, dropped = self.executor_env(model, workspace)
        secrets = {name: env[name] for name in config.provider_keys(model) if not name.endswith("_URL") and len(env.get(name, "")) >= 8}
        limit = int(timeout or self.timeout or task.timeout_s)
        started = datetime.now(UTC)
        raw = run_dir / "stdout.raw"
        # Looked up on the module at call time, so a test can put a fake executor in its place.
        result: LaunchResult = sys.modules[__name__].launch_opencode(
            self.executor_argv(task.prompt, model, workspace), cwd=workspace, env=env, stdout_path=raw, stderr_path=run_dir / STDERR, timeout=limit
        )

        removed = self._remove_bookkeeping(workspace, start)
        note = self._exit_note(result, limit)
        stats = self._finish_stream(raw, run_dir / STREAM, secrets, note)
        self._redact_file(run_dir / STDERR, secrets)
        changes = self._compute_changes(run_dir)
        delivered = self._is_delivered(task, changes, run_dir)

        failure = ""
        if not stats["productive"]:
            failure = "the executor produced no model output"
        elif result.exit_code not in (0, None) and not changes.paths:
            failure = f"the executor exited with status {result.exit_code} and left the workspace unchanged"
        meta = {
            "run_id": run_id,
            "task_id": task_id,
            "label": label,
            "solver_model": model,
            "solver_variant": self.solver_variant,
            "harness": RM.fingerprint(source),
            "harness_is_base": harness_dir is None,
            "exit_code": result.exit_code,
            "timed_out": result.timed_out,
            "timeout_s": limit,
            "wall_s": result.wall_s,
            "started_at": started.isoformat(timespec="seconds"),
            "tokens": stats["tokens"],
            "cost_usd": stats["cost_usd"],
            "steps": stats["steps"],
            "tool_calls": stats["tool_calls"],
            "errors": stats["errors"],
            "delivered": delivered,
            "changed_files": len(changes.paths),
            "complete": not failure,
            "failure": failure,
            "bookkeeping_removed": removed,
            "environment_names_removed": dropped,
        }
        _write_json(run_dir / META, meta)
        outcome = "timed out" if result.timed_out else f"exit {result.exit_code}"
        print(
            f"  [{self.spec.name}-{self.substrate.name}] {task_id} {label}: {outcome}, {result.wall_s:.0f}s, {stats['steps']} steps, "
            f"${stats['cost_usd']:.4f}, {'delivered' if delivered else 'no deliverable'}" + (f" -- NOT KEPT: {failure}" if failure else ""),
            flush=True,
        )
        if failure:
            detail = stats["errors"][-1] if stats["errors"] else self._tail(run_dir / STDERR)
            raise RolloutError(f"{failure} ({detail[:400]}); left unmarked so the next attempt re-rolls it. See {run_dir}")

        RM.mark_complete(
            run_dir,
            run_id=run_id,
            harness_dir=source,
            inputs=inputs,
            extra={
                "solver_model": model,
                "solver_variant": self.solver_variant,
                "base_digest": self._ensure_base()["digest"],
                "end_state": self._end_state(workspace),
            },
        )
        return run_dir

    @staticmethod
    def _exit_note(result: LaunchResult, limit: int) -> str:
        if result.timed_out:
            return f"Rollout runner: the executor was stopped at the {limit} s time limit; whatever it had changed by then was kept."
        if result.exit_code not in (0, None):
            return f"Rollout runner: the executor exited with status {result.exit_code}; whatever it had changed by then was kept."
        return ""

    @staticmethod
    def _tail(path: Path, limit: int = 400) -> str:
        try:
            return path.read_text(encoding="utf-8", errors="replace").strip()[-limit:] or "no output"
        except OSError:
            return "no output"

    @staticmethod
    def _redact(text: str, secrets: Mapping[str, str]) -> str:
        for name, value in secrets.items():
            text = text.replace(value, f"[REDACTED:{name}]")
        return text

    def _redact_file(self, path: Path, secrets: Mapping[str, str]) -> None:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return
        cleaned = self._redact(text, secrets)
        if cleaned != text:
            path.write_text(cleaned, encoding="utf-8")

    def _finish_stream(self, raw: Path, stream: Path, secrets: Mapping[str, str], note: str) -> dict:
        """Turn the executor's standard output into the saved event stream and its totals.

        Keeps the JSON event lines, replaces a literal provider key with a marker, and closes the
        stream with an error event when the executor did not end cleanly, so a reader of the
        trajectory sees why it stops.
        """
        try:
            text = raw.read_text(encoding="utf-8", errors="replace")
        except OSError:
            text = ""
        lines = [self._redact(line, secrets) for line in (ln.strip() for ln in text.splitlines()) if line.startswith("{")]
        if note:
            lines.append(json.dumps({"type": "error", "timestamp": int(time.time() * 1000), "error": {"name": "RunnerExit", "data": {"message": note}}}))
        stream.write_text("".join(line + "\n" for line in lines), encoding="utf-8")
        raw.unlink(missing_ok=True)

        tokens = {"total": 0.0, "input": 0.0, "output": 0.0, "reasoning": 0.0, "cache_read": 0.0, "cache_write": 0.0}
        cost, steps, tool_calls, productive, errors = 0.0, 0, 0, False, []
        for event in _events(stream):
            kind, part = event.get("type"), _part(event)
            if kind in ("step_finish", "step-finish"):
                steps += 1
                productive = True
                cost += _number(part.get("cost"))
                used = part.get("tokens") if isinstance(part.get("tokens"), dict) else {}
                cache = used.get("cache") if isinstance(used.get("cache"), dict) else {}
                for key in ("total", "input", "output", "reasoning"):
                    tokens[key] += _number(used.get(key))
                tokens["cache_read"] += _number(cache.get("read"))
                tokens["cache_write"] += _number(cache.get("write"))
            elif kind == "tool_use":
                tool_calls += 1
                productive = True
            elif kind == "text" and str(part.get("text") or "").strip():
                productive = True
            elif kind == "error" and isinstance(event.get("error"), dict) and event["error"].get("name") != "RunnerExit":
                error = event["error"]
                data = error.get("data") if isinstance(error.get("data"), dict) else {}
                errors.append(str(data.get("message") or error.get("message") or error.get("name") or "error")[:500])
        return {
            "tokens": {key: int(value) for key, value in tokens.items()},
            "cost_usd": round(cost, 6),
            "steps": steps,
            "tool_calls": tool_calls,
            "productive": productive,
            "errors": errors[-5:],
        }

    @staticmethod
    def _remove_bookkeeping(workspace: Path, start: Mapping[str, str]) -> list[str]:
        """Delete what OpenCode itself added under .opencode/, so the end state shows the agent's work only."""
        removed = []
        for rel in OPENCODE_BOOKKEEPING + (".opencode/.gitignore",):
            path = workspace / rel
            if rel not in start and path.is_file():
                path.unlink()
                removed.append(rel)
        shutil.rmtree(workspace / ".opencode" / "node_modules", ignore_errors=True)
        return removed

    # ---- reading a finished rollout --------------------------------------------------------------

    @staticmethod
    def _end_state(workspace: Path) -> str:
        digest = hashlib.sha256()
        for rel, value in sorted(bench_task.snapshot(workspace).items()):
            digest.update(f"{rel}\0{value}\n".encode())
        return digest.hexdigest()[:16]

    def artifacts_intact(self, run_dir: Path) -> bool:
        """Whether a finished rollout still has its files and its workspace is as the agent left it."""
        run_dir = Path(run_dir)
        mark = RM.read_mark(run_dir) or {}
        workspace = self.workspace_for(run_dir)
        return (
            bool(mark)
            and (run_dir / STREAM).is_file()
            and (run_dir / START).is_file()
            and workspace.is_dir()
            and mark.get("end_state") == self._end_state(workspace)
        )

    def _compute_changes(self, run_dir: Path) -> Changes:
        start = _read_json(run_dir / START, {})
        installed = set(_read_json(run_dir / INSTALLED, []))
        now = bench_task.snapshot(self.workspace_for(run_dir))
        added = sorted(p for p in now if p not in start)
        modified = sorted(p for p in now if p in start and now[p] != start[p])
        deleted = sorted(p for p in start if p not in now)

        def own(paths: list[str]) -> tuple[str, ...]:
            return tuple(p for p in paths if p not in installed)

        return Changes(own(added), own(modified), own(deleted), tuple(sorted(p for p in (*added, *modified, *deleted) if p in installed)))

    def changes(self, run_dir: Path | str) -> Changes:
        run_dir = Path(run_dir)
        key = str(run_dir)
        if key not in self._changes_cache:
            if not RM.read_mark(run_dir):
                return self._compute_changes(run_dir) if (run_dir / START).is_file() and self.workspace_for(run_dir).is_dir() else Changes((), (), (), ())
            self._changes_cache[key] = self._compute_changes(run_dir)
        return self._changes_cache[key]

    def final_message(self, run_dir: Path | str) -> str:
        texts = [str(_part(e).get("text") or "") for e in _events(Path(run_dir) / STREAM) if e.get("type") == "text"]
        return next((t for t in reversed(texts) if t.strip()), "")

    def _task_of(self, run_dir: Path) -> bench_task.Task | None:
        meta = _read_json(Path(run_dir) / META, {})
        return self._load().get(meta.get("task_id", ""))

    def _is_delivered(self, task: bench_task.Task | None, changes: Changes, run_dir: Path) -> bool:
        if task is not None and not task.expect_change:
            # A task whose right outcome can be "change nothing" is answered in the final message.
            return bool(changes.paths) or bool(self.final_message(run_dir).strip())
        return bool(changes.paths)

    def delivered(self, run_dir: Path) -> bool:
        """The workspace differs from its starting snapshot, harness-installed files aside."""
        run_dir = Path(run_dir)
        if not (run_dir / START).is_file() or not self.workspace_for(run_dir).is_dir():
            return False
        return self._is_delivered(self._task_of(run_dir), self.changes(run_dir), run_dir)

    def trajectory(self, run_dir: Path, *, obs_trunc: int) -> str:
        stream = Path(run_dir) / STREAM
        if not stream.is_file():
            return f"(no trajectory for {Path(run_dir).name})"
        return self.substrate.read_trajectory(stream, obs_trunc=obs_trunc, max_chars=8_000_000)

    def _secrets_now(self) -> dict[str, str]:
        names = [n for n in config.provider_keys(self.solver_model) if not n.endswith("_URL")] if self.solver_model else []
        return {name: os.environ[name] for name in names if len(os.environ.get(name, "")) >= 8}

    def _before(self, task: bench_task.Task | None, rel: str, start: Mapping[str, str]) -> str | None:
        """A file's starting content, read from the task's workspace and checked against the snapshot."""
        if task is None or rel not in start:
            return None
        source = task.workspace_template / rel
        if not source.is_file() or _sha256(source) != start[rel]:
            return None
        return _text_of(source)

    @staticmethod
    def _file_diff(rel: str, *, added: bool, deleted: bool, before: str | None, after: str | None) -> str:
        """One file's change in unified-diff form; a file that cannot be shown as text is named instead."""
        head = [f"--- {'/dev/null' if added else 'a/' + rel}", f"+++ {'/dev/null' if deleted else 'b/' + rel}"]
        if after is None or (deleted and before is None):
            return "\n".join(head) + f"\n(content not shown: binary, unreadable or larger than {_MAX_FILE_BYTES:,} bytes)\n"
        if before is None:
            return (
                "\n".join(head)
                + "\n(the starting content cannot be shown; the content after the run follows)\n"
                + "".join(f"+{line}\n" for line in after.splitlines())
            )
        hunks = list(difflib.unified_diff(before.splitlines(), after.splitlines(), lineterm=""))[2:]
        if not hunks:
            hunks = ["(no line differs: the file is empty, or only line endings or the final newline changed)"]
        return "\n".join(head + hunks) + "\n"

    def deliverable_text(self, run_dir: Path) -> str:
        """The agent's change as a unified diff against the starting state; "" when there is none."""
        run_dir = Path(run_dir)
        if not (run_dir / START).is_file():
            return ""
        task, changes, start = self._task_of(run_dir), self.changes(run_dir), _read_json(run_dir / START, {})
        workspace = self.workspace_for(run_dir)
        sections: list[str] = []
        if task is not None and not task.expect_change and self.final_message(run_dir).strip():
            sections.append("# Final message\n\n" + self.final_message(run_dir).strip() + "\n")
        if changes.paths:
            sections.append(f"# Changes to the repository: {len(changes.modified)} modified, {len(changes.added)} added, {len(changes.deleted)} deleted\n")
        used = sum(len(s) for s in sections)
        shown = 0
        for rel in changes.paths[:_MAX_LISTED]:
            before = "" if rel in changes.added else self._before(task, rel, start)
            after = "" if rel in changes.deleted else _text_of(workspace / rel)
            body = self._file_diff(rel, added=rel in changes.added, deleted=rel in changes.deleted, before=before, after=after)
            if used + len(body) > _MAX_DIFF_CHARS:
                break
            sections.append(body)
            used += len(body)
            shown += 1
        rest = changes.paths[shown:]
        if rest:
            sections.append(
                f"# {len(rest)} more changed file(s) not shown, to keep this text under {_MAX_DIFF_CHARS:,} characters:\n"
                + "".join(f"#   {rel}\n" for rel in rest[:_MAX_LISTED])
            )
        if changes.harness and sections:
            sections.append("# The run also changed files that the harness installed (not part of the change above): " + ", ".join(changes.harness[:20]) + "\n")
        return self._redact("\n".join(sections), self._secrets_now())

    def deliverable_files(self, run_dir: Path) -> dict[str, str]:
        """The change as a set of artifacts: the diff, then each added or modified text file as it ended up."""
        diff = self.deliverable_text(run_dir)
        if not diff.strip():
            return {}
        files = {"CHANGES.diff": diff}
        workspace, changes = self.workspace_for(run_dir), self.changes(run_dir)
        secrets = self._secrets_now()
        for rel in sorted({*changes.added, *changes.modified})[:_MAX_FULL_FILES]:
            text = _text_of(workspace / rel)
            if text is not None:
                files[rel] = self._redact(text, secrets)
        return files

    # ---- measurement -----------------------------------------------------------------------------

    @contextlib.contextmanager
    def refining(self) -> Iterator[None]:
        """Hold this around a sweep: score() refuses to run while it is held."""
        with self._lock:
            self._refining += 1
        try:
            yield
        finally:
            with self._lock:
                self._refining -= 1

    def score(self, run_dir: Path, task_id: str) -> dict | None:
        """Grade one run's end state with the task's own grader. None means the grader failed.

        The one criterion is the grader's `pass`. Never part of refinement: the method improves a
        harness from trajectories and deliverables alone, and a grade that reached an improver
        session would turn the comparison afterwards into a measurement of leakage.
        """
        if self._refining:
            raise RuntimeError("score() was called while a sweep is refining; grades must not exist until selection has committed")
        run_dir = Path(run_dir)
        start = _read_json(run_dir / START)
        workspace = self.workspace_for(run_dir)
        if not isinstance(start, dict) or not workspace.is_dir():
            return None
        try:
            result = bench_task.grade(self.task(task_id), workspace, start)
        except bench_task.TaskError as exc:
            print(f"  [{self.spec.name}] grader failed for {task_id} at {run_dir.name}: {exc}", flush=True)
            return None
        grade = result["grade"]
        passed = 1 if _number(grade.get("pass")) >= 1 else 0
        return {"n_passed": passed, "n_criteria": 1, "all_pass": bool(passed), "grade": dict(grade), "explanation": dict(result.get("explanation") or {})}

    # ---- readiness -------------------------------------------------------------------------------

    def check_executor(self, timeout: int = 900) -> dict:
        """Start the executor once with the starting harness installed, without a model, and report
        what it loaded.

        A throwaway workspace is built exactly as for a rollout, and OpenCode's own `debug config`,
        `debug skill` and `agent list` are run in it with the rollout environment minus every
        provider key. That shows, before anything is paid for, whether OpenCode starts with this
        harness and loads each skill, sub-agent and plugin of the tree (a skill with broken
        frontmatter is dropped silently, and a rollout would simply run without it).

        It also fills the shared npm cache: with a plugin in the tree OpenCode waits for its plugin
        package to install before a session begins, which is a long download the first time and
        would otherwise come out of the first rollout's time limit.
        """
        surface = self.substrate.surface()
        report: dict = {"ok": False, "seconds": 0.0, "problems": [], "skills": [], "agents": [], "plugins": [], "models": {}, "variants": {}}
        ids = self.tasks()
        if not ids:
            report["problems"].append("there is no task to build a workspace from")
            return report
        scratch = self._work / "_check"
        shutil.rmtree(scratch, ignore_errors=True)
        workspace = scratch / "repo"
        started = time.monotonic()
        try:
            self._make_home(scratch / "home")
            with tempfile.TemporaryDirectory(prefix="h2bridge-overlay-") as tmp:
                overlay = Path(tmp) / "overlay"
                self.render_overlay(self.base_harness(), self.task(ids[0]), overlay)
                plugins = overlay / ".opencode" / "plugin"
                if not any(plugins.glob("*.ts")):
                    # No plugin in the starting harness: add an empty one, so the package an improver's
                    # plugin would need is downloaded now and not inside a candidate's time limit.
                    plugins.mkdir(parents=True, exist_ok=True)
                    (plugins / "warmup.ts").write_text("export const Warmup = async () => ({})\n", encoding="utf-8")
                    (overlay / ".opencode" / ".gitignore").write_text(OPENCODE_GITIGNORE, encoding="utf-8")
                bench_task.materialize(self.task(ids[0]), workspace, overlays=(overlay,))
            env, _ = self.executor_env("", workspace, config.scrub_env())
            outputs = {}
            for name, command in (("config", ["debug", "config"]), ("skill", ["debug", "skill"]), ("agent", ["agent", "list"])):
                code, outputs[name], errors = run_opencode_command(
                    [self.opencode_bin, *command], cwd=workspace, env=env, timeout=timeout, out_path=scratch / f"{name}.out"
                )
                if code != 0:
                    report["problems"].append(f"`{self.opencode_bin} {' '.join(command)}` exited with status {code}: {errors.strip()[-300:] or 'no output'}")
            loaded = json.loads(outputs["config"][outputs["config"].index("{") :]) if "{" in outputs["config"] else {}
            skills = json.loads(outputs["skill"][outputs["skill"].index("[") :]) if "[" in outputs["skill"] else []
            report["plugins"] = sorted(Path(str(p)).name for p in loaded.get("plugin") or [])
            report["skills"] = sorted(str(s.get("name")) for s in skills if isinstance(s, dict))
            report["agents"] = sorted(re.findall(r"(?m)^(\S+) \((?:primary|subagent|all)\)\s*$", outputs["agent"]))
            tree = HT.read_tree(surface, self.base_harness())
            for kind, wanted, seen in (
                ("skill", HT.skill_names(surface, tree), report["skills"]),
                ("sub-agent", HT.subagent_names(surface, tree), report["agents"]),
                ("plugin", sorted(Path(rel).name for rel in tree if surface.plugin_dir and rel.startswith(surface.plugin_dir + "/")), report["plugins"]),
            ):
                missing = sorted(set(wanted) - set(seen))
                if missing:
                    report["problems"].append(
                        f"OpenCode did not load the {kind}(s) {', '.join(missing)} of the starting harness; check their frontmatter and file names"
                    )
            fence = ((loaded.get("permission") or {}).get("external_directory") or {}).get("*")
            if fence != "deny":
                report["problems"].append("the workspace fence for file tools (OPENCODE_PERMISSION) is not in OpenCode's resolved configuration")
            report["models"], report["variants"] = self._check_models(workspace, report["problems"])
        except subprocess.TimeoutExpired as exc:
            report["problems"].append(
                f"`{' '.join(str(a) for a in exc.cmd)}` did not finish within {timeout} s (OpenCode waits for its plugin package to install; check access to the npm registry)"
            )
        except (OSError, ValueError, bench_task.TaskError) as exc:
            report["problems"].append(f"{type(exc).__name__}: {exc}"[:500])
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
        report["seconds"] = round(time.monotonic() - started, 1)
        report["ok"] = not report["problems"]
        return report

    def _check_models(self, workspace: Path, problems: list[str]) -> tuple[dict[str, str], dict[str, list[str]]]:
        """Look both models up in OpenCode's own catalog (`opencode models <provider> --verbose`).

        The listing comes from OpenCode's model catalog and sends nothing to a model, but OpenCode
        only lists a provider whose key is set, so without the key this says "not checked". An
        effort variant OpenCode does not know for a model is ignored without a word, so the
        rollout variant is checked here too. Returns model -> what was found, and model -> its variants.
        """
        found: dict[str, str] = {}
        known: dict[str, list[str]] = {}
        catalogs: dict[str, dict[str, dict]] = {}
        for model in dict.fromkeys(m for m in (self.solver_model, self.improver_model) if m and "/" in m):
            provider = model.split("/", 1)[0]
            keys = [name for name in config.provider_keys(model) if not name.endswith("_URL")]
            if keys and not any(os.environ.get(name) for name in keys):
                found[model] = f"not checked ({' / '.join(keys)} is not set, and OpenCode lists a provider only when it is)"
                continue
            if provider not in catalogs:
                env, _ = self.executor_env(model, workspace)
                _code, listing, _errors = run_opencode_command(
                    [self.opencode_bin, "models", provider, "--verbose"], cwd=workspace, env=env, timeout=300, out_path=workspace.parent / "models.out"
                )
                catalogs[provider] = {}
                for block in re.split(rf"(?m)^(?={re.escape(provider)}/\S+[ \t]*$)", listing):
                    name, _, body = block.partition("\n")
                    if name.strip():
                        try:
                            catalogs[provider][name.strip()] = json.loads(body)
                        except ValueError:
                            catalogs[provider][name.strip()] = {}
            entry = catalogs[provider].get(model)
            if entry is None:
                problems.append(f"OpenCode's catalog has no model {model} (`{self.opencode_bin} models {provider}` lists what it has)")
                found[model] = "NOT in OpenCode's catalog"
                continue
            variants = known[model] = sorted(entry.get("variants") or {})
            found[model] = f"in OpenCode's catalog; effort variants: {', '.join(variants) or 'none'}"
            if model == self.solver_model and self.solver_variant and self.solver_variant not in variants:
                problems.append(
                    f"OpenCode has no variant {self.solver_variant!r} for {model} (it has: {', '.join(variants) or 'none'}) and would ignore it silently"
                )
        return found, known

    def preflight(self) -> list[str]:
        """Everything that would stop or waste a paid run, found without starting one."""
        problems: list[str] = []
        try:
            if not self.tasks():
                problems.append(f"no tasks found under {self.tasks_dir}" + (f" for {self.only}" if self.only else ""))
        except (bench_task.TaskError, ValueError, OSError) as exc:
            problems.append(f"the task suite does not load: {exc}")
        for role, model in (("executor", self.solver_model), ("improver", self.improver_model)):
            if not model:
                problems.append(f"no {role} model: set HARNESS2_{'SOLVER' if role == 'executor' else 'IMPROVER'}_MODEL or pass it on the command line")
            elif "/" not in model:
                problems.append(f"the {role} model must use OpenCode's provider/model form, got {model!r}")
            else:
                keys = [name for name in config.provider_keys(model) if not name.endswith("_URL")]
                missing = f"{' / '.join(keys)} is not set in this process, and the {model.split('/', 1)[0]} provider needs it. Export it in the shell that starts the run; never pass a key on the command line"
                if keys and not any(os.environ.get(name) for name in keys) and missing not in problems:
                    problems.append(missing)
        if shutil.which(self.opencode_bin) is None:
            problems.append(f"the executor `{self.opencode_bin}` is not on PATH")
        if shutil.which("git") is None:
            problems.append("git is not on PATH; bench.task.materialize needs it")
        try:
            found = self.read_source_harness()
            if not found["is_tree"]:
                problems.append(f"{self.harness_source} is not an OpenCode harness tree (no always-on file); create at least an empty systemprompt.md")
            else:
                problems += [
                    f"the starting harness would be rejected as an edit, so every stage would fall back: {p}" for p in self.harness_problems(found["tree"])
                ]
        except OSError as exc:
            problems.append(f"the harness tree cannot be read: {exc}")
        return problems

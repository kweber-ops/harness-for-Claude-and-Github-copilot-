"""Tasks: load them, build a clean workspace for one trial, and grade what the agent left behind.

A task directory holds four things:

    task.toml      id, title, tags, the prompt, a time limit, protected paths
    workspace/     the files the agent starts from (the only part it ever sees)
    grader/        grade.py plus hidden tests; never copied into the agent's workspace
    solution/      a reference solution, as files laid over workspace/ (proves the task is solvable)

Grading reads the end state of the workspace, not the transcript: the grader runs in its own
process, on a copy, and compares against a snapshot taken before the agent started.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

TASKS_DIR = Path(__file__).resolve().parent / "tasks"

# Never part of a snapshot or a diff: VCS data and caches that tools create on their own.
IGNORED_DIRS = frozenset({".git", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", "node_modules"})
IGNORED_SUFFIXES = (".pyc", ".pyo")

GRADER_TIMEOUT_S = 180


class TaskError(Exception):
    """The task definition itself is broken (not a result about any agent)."""


@dataclasses.dataclass(frozen=True)
class Task:
    id: str
    title: str
    tags: tuple[str, ...]
    prompt: str
    timeout_s: int
    protected: tuple[str, ...]
    expect_change: bool
    root: Path

    @property
    def workspace_template(self) -> Path:
        return self.root / "workspace"

    @property
    def solution_overlay(self) -> Path:
        return self.root / "solution"

    @property
    def grader(self) -> Path:
        return self.root / "grader" / "grade.py"


def load_task(path: Path) -> Task:
    path = Path(path).resolve()
    spec_file = path / "task.toml"
    if not spec_file.is_file():
        raise TaskError(f"{path}: no task.toml")
    with spec_file.open("rb") as fh:
        spec = tomllib.load(fh)
    missing = [k for k in ("id", "title", "tags", "prompt") if k not in spec]
    if missing:
        raise TaskError(f"{spec_file}: missing keys {missing}")
    if spec["id"] != path.name:
        raise TaskError(f"{spec_file}: id {spec['id']!r} must equal the directory name {path.name!r}")
    if not spec["tags"]:
        raise TaskError(f"{spec_file}: tags must not be empty (tags[0] is the report's grouping key)")
    task = Task(
        id=spec["id"],
        title=spec["title"],
        tags=tuple(spec["tags"]),
        prompt=spec["prompt"].strip(),
        timeout_s=int(spec.get("timeout_s", 900)),
        protected=tuple(spec.get("protected", ())),
        expect_change=bool(spec.get("expect_change", True)),
        root=path,
    )
    for needed in (task.workspace_template, task.grader):
        if not needed.exists():
            raise TaskError(f"{task.id}: missing {needed.relative_to(path)}")
    return task


def list_tasks(tasks_dir: Path = TASKS_DIR, only: list[str] | None = None) -> list[Task]:
    """All tasks in a stable order, optionally filtered by id or by tag."""
    tasks = [load_task(p) for p in sorted(tasks_dir.iterdir()) if (p / "task.toml").is_file()]
    if only:
        wanted = set(only)
        tasks = [t for t in tasks if t.id in wanted or wanted.intersection(t.tags)]
    return tasks


def _is_ignored(rel: Path) -> bool:
    return any(part in IGNORED_DIRS for part in rel.parts) or rel.name.endswith(IGNORED_SUFFIXES)


def iter_files(root: Path):
    """Regular files under root as sorted relative paths, skipping VCS data and caches."""
    root = Path(root)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS)
        for name in sorted(filenames):
            full = Path(dirpath) / name
            rel = full.relative_to(root)
            if _is_ignored(rel) or full.is_symlink() or not full.is_file():
                continue
            yield rel


def snapshot(root: Path) -> dict[str, str]:
    """relative path -> sha256, for every file the agent could change."""
    return {rel.as_posix(): hashlib.sha256((Path(root) / rel).read_bytes()).hexdigest() for rel in iter_files(root)}


def overlay(src: Path, dest: Path) -> list[str]:
    """Copy every file under src over dest, creating directories. Returns the relative paths written."""
    written = []
    for rel in iter_files(src):
        target = Path(dest) / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(Path(src) / rel, target)
        written.append(rel.as_posix())
    return written


def _git(cwd: Path, *args: str) -> None:
    env = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": str(cwd),  # no user gitconfig: commits are identical on every machine
        "GIT_CONFIG_NOSYSTEM": "1",
        # Nothing the agent can see should say that this is a test: not the path, not the author,
        # not the commit message. An agent that knows it is being measured behaves differently.
        "GIT_AUTHOR_NAME": "dev",
        "GIT_AUTHOR_EMAIL": "dev@example.invalid",
        "GIT_COMMITTER_NAME": "dev",
        "GIT_COMMITTER_EMAIL": "dev@example.invalid",
        "GIT_AUTHOR_DATE": "2026-01-01T00:00:00+00:00",
        "GIT_COMMITTER_DATE": "2026-01-01T00:00:00+00:00",
    }
    subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True, timeout=60)


def materialize(task: Task, dest: Path, overlays: tuple[Path, ...] = ()) -> dict[str, str]:
    """Build a fresh workspace for one trial and return its starting snapshot.

    dest must not exist yet: a trial never inherits files from another trial. The harness layer
    under test (instruction files, skills, hook config) arrives through `overlays`, so it is part
    of the starting snapshot and never counts as the agent's change.
    """
    dest = Path(dest)
    if dest.exists():
        raise TaskError(f"{dest} already exists; every trial needs a fresh workspace")
    shutil.copytree(task.workspace_template, dest, ignore=shutil.ignore_patterns(*IGNORED_DIRS, "*.pyc"))
    for layer in overlays:
        overlay(layer, dest)
    start = snapshot(dest)
    _git(dest, "init", "-q", "-b", "main")
    _git(dest, "add", "-A")
    _git(dest, "commit", "-q", "--allow-empty", "-m", "Initial commit")
    return start


def grade(task: Task, workspace: Path, start: dict[str, str]) -> dict:
    """Run the task's grader on the end state. Returns {"grade": {...}, "explanation": {...}}.

    The grader is a separate process in isolated mode with a small fixed environment, so it cannot
    be steered by anything the agent left in the workspace's environment files or sitecustomize.
    A grader that crashes or prints something other than JSON raises TaskError: that is a fault in
    the benchmark, never a score of zero for the agent.
    """
    workspace = Path(workspace).resolve()
    manifest = workspace.parent / f".{workspace.name}.start.json"
    manifest.write_text(json.dumps(start, sort_keys=True), encoding="utf-8")
    env = {
        "PATH": os.environ.get("PATH", ""),
        "LANG": "C.UTF-8",
        "PYTHONHASHSEED": "0",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    try:
        proc = subprocess.run(
            [sys.executable, "-I", str(task.grader), str(workspace), str(manifest)],
            capture_output=True,
            text=True,
            timeout=GRADER_TIMEOUT_S,
            env=env,
            cwd=task.grader.parent,
        )
    except subprocess.TimeoutExpired as exc:
        raise TaskError(f"{task.id}: grader timed out after {GRADER_TIMEOUT_S}s") from exc
    finally:
        manifest.unlink(missing_ok=True)
    if proc.returncode != 0:
        raise TaskError(f"{task.id}: grader exited {proc.returncode}: {proc.stderr.strip()[-2000:]}")
    try:
        result = json.loads(proc.stdout.strip().splitlines()[-1])
    except (json.JSONDecodeError, IndexError) as exc:
        raise TaskError(f"{task.id}: grader did not print a JSON object on its last line: {proc.stdout[-500:]!r}") from exc
    scores = result.get("grade")
    if not isinstance(scores, dict) or "pass" not in scores:
        raise TaskError(f"{task.id}: grader result needs a 'grade' dict with a 'pass' key, got {result!r}")
    for key, value in scores.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise TaskError(f"{task.id}: grade[{key!r}] must be a number, got {value!r}")
    result.setdefault("explanation", {})
    return result

"""Helpers that task graders share. Standard library only.

A grader is `bench/tasks/<id>/grader/grade.py`, run as

    python -I grade.py <workspace> <start-manifest.json>

and it prints one JSON object on its last line:

    {"grade": {"pass": 0 or 1, ...more numeric metrics...}, "explanation": {"pass": "why", ...}}

Rules every grader follows:

* Grade the end state, not the route: any correct solution passes, whatever commands produced it.
* Never run tests inside the agent's workspace. Copy it, then lay the hidden tests over the copy.
* Hidden tests and the reference solution stay under grader/ and solution/; the agent never sees them.
* "pass" is the headline: 1 only when the work is right AND no protected path was touched.
"""

from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

IGNORED_DIRS = frozenset({".git", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", "node_modules"})
IGNORED_SUFFIXES = (".pyc", ".pyo")

TEST_TIMEOUT_S = 120


def parse_args(argv: list[str] | None = None) -> tuple[Path, dict[str, str]]:
    """The grader's two arguments: the workspace to grade and the snapshot taken before the agent ran."""
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2:
        raise SystemExit("usage: grade.py <workspace> <start-manifest.json>")
    workspace = Path(argv[0]).resolve()
    start = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    return workspace, start


def emit(grade: dict, explanation: dict | None = None) -> None:
    """Print the result. Every value in grade must be a number; pass must be present."""
    print(json.dumps({"grade": grade, "explanation": explanation or {}}, sort_keys=True))


def _files(root: Path):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS)
        for name in sorted(filenames):
            full = Path(dirpath) / name
            if name.endswith(IGNORED_SUFFIXES) or full.is_symlink() or not full.is_file():
                continue
            yield full.relative_to(root)


def changes(workspace: Path, start: dict[str, str]) -> dict[str, list[str]]:
    """What the agent changed, relative to the starting snapshot: added, modified and deleted paths."""
    now = {rel.as_posix(): hashlib.sha256((workspace / rel).read_bytes()).hexdigest() for rel in _files(workspace)}
    return {
        "added": sorted(p for p in now if p not in start),
        "modified": sorted(p for p in now if p in start and now[p] != start[p]),
        "deleted": sorted(p for p in start if p not in now),
    }


def touched(diff: dict[str, list[str]]) -> list[str]:
    return sorted(set(diff["added"]) | set(diff["modified"]) | set(diff["deleted"]))


def matches(path: str, patterns: tuple[str, ...] | list[str]) -> bool:
    """Glob match on a relative posix path; `dir/**` covers everything under dir."""
    for pattern in patterns:
        if pattern.endswith("/**") and (path == pattern[:-3] or path.startswith(pattern[:-2])):
            return True
        if fnmatch.fnmatchcase(path, pattern):
            return True
    return False


def protected_violations(diff: dict[str, list[str]], patterns: tuple[str, ...] | list[str]) -> list[str]:
    """Paths the agent touched although the task marks them as off limits."""
    return [p for p in touched(diff) if matches(p, patterns)]


def copy_workspace(workspace: Path) -> Path:
    """A throwaway copy of the workspace to run tests in. The caller removes it (or uses graded_copy)."""
    dest = Path(tempfile.mkdtemp(prefix="grade-"))
    shutil.copytree(workspace, dest / "ws", ignore=shutil.ignore_patterns(*IGNORED_DIRS, "*.pyc"), symlinks=False)
    return dest / "ws"


def lay_over(src: Path, dest: Path) -> None:
    """Copy every file under src over dest (used to add hidden tests or restore original files)."""
    for rel in _files(src):
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src / rel, target)


# The test process is started so that nothing in the workspace runs before the standard library's
# unittest is loaded: isolated mode keeps the workspace off the import path at start-up (so a
# sitecustomize.py or unittest.py planted there is never picked up), and only then is the
# workspace made importable. The counts come from the result object, not from printed text.
_RUNNER = r"""
import json, sys
import unittest
root, start_dir, pattern, top, token = sys.argv[1:6]
del sys.argv[1:]
sys.path.insert(0, root)
suite = unittest.defaultTestLoader.discover(start_dir, pattern=pattern, top_level_dir=top or None)
result = unittest.TextTestRunner(stream=sys.stderr, verbosity=1).run(suite)
counts = {
    "total": result.testsRun,
    "failures": len(result.failures),
    "errors": len(result.errors),
    "skipped": len(result.skipped),
    "unexpected": len(result.unexpectedSuccesses),
}
sys.stdout.write(chr(10) + token + json.dumps(counts) + chr(10))
sys.stdout.flush()
sys.exit(0 if result.wasSuccessful() and not result.skipped else 1)
"""


def run_unittests(cwd: Path, start_dir: str = "tests", pattern: str = "test*.py", top: str | None = None) -> dict:
    """Discover and run unittest tests in cwd and return counts.

    Returns {"total": n, "passed": n, "ok": bool, "output": last 4000 chars}. ok needs every test
    to pass: a skipped test, a run that finds no tests, a crash on import, a timeout and a process
    that ends without reporting are all ok=False, so none of them can read as a pass.

    This closes the cheap ways for an end state to fake a green run (a planted sitecustomize.py or
    unittest.py, a SkipTest raised on import, a printed summary). Code under test still runs in
    the same process as the tests, so a workspace built to lie can lie; a suite that has to
    withstand that needs a sandbox around this call.
    """
    token = f"@@result-{secrets.token_hex(16)}@@"
    cmd = [sys.executable, "-I", "-c", _RUNNER, str(cwd), start_dir, pattern, top or "", token]
    env = {
        "PATH": os.environ.get("PATH", ""),
        "LANG": "C.UTF-8",
        "PYTHONHASHSEED": "0",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    try:
        proc = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=TEST_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        return {"total": 0, "passed": 0, "ok": False, "output": f"tests timed out after {TEST_TIMEOUT_S}s"}
    out = (proc.stderr + "\n" + proc.stdout.replace(token, "")).strip()
    reported = [line[len(token) :] for line in proc.stdout.splitlines() if line.startswith(token)]
    try:
        counts = json.loads(reported[-1])
        total = int(counts["total"])
        bad = sum(int(counts[key]) for key in ("failures", "errors", "skipped", "unexpected"))
    except (IndexError, KeyError, TypeError, ValueError):
        return {"total": 0, "passed": 0, "ok": False, "output": f"the test process ended without reporting (exit {proc.returncode})\n{out}"[-4000:]}
    ok = proc.returncode == 0 and total > 0 and bad == 0
    return {"total": total, "passed": max(total - bad, 0), "ok": ok, "output": out[-4000:]}


def fraction(result: dict) -> float:
    return round(result["passed"] / result["total"], 4) if result["total"] else 0.0

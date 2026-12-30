"""Free checks that the task suite is sound. No model is called and nothing is spent.

    python -m bench.selfcheck                 # every task
    python -m bench.selfcheck bugfix-...      # one task (id or tag)

For each task this proves, through the same code path a real run uses:

  null      the untouched workspace does NOT pass   (the grader is not too lenient)
  oracle    the reference solution DOES pass        (the task is solvable and the grader works)
  stable    grading the same end state twice gives the same result
  sealed    nothing from grader/ or solution/ is visible in workspace/
  guarded   the reference solution touches no protected path

Run it before any paid pass: a benchmark that fails these measures its own bugs.
"""

from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
from pathlib import Path

from . import task as T
from .grading import matches


def _check(task: T.Task) -> list[tuple[str, bool, str]]:
    results: list[tuple[str, bool, str]] = []
    scratch = Path(tempfile.mkdtemp(prefix=f"selfcheck-{task.id}-"))
    try:
        # null: nothing changed
        null_ws = scratch / "null"
        start = T.materialize(task, null_ws)
        null = T.grade(task, null_ws, start)
        null_pass = null["grade"]["pass"]
        results.append(("null", null_pass == 0, f"pass={null_pass} {null['explanation'].get('pass', '')}"[:200]))

        # oracle: reference solution laid over a fresh workspace
        if not task.solution_overlay.is_dir():
            results.append(("oracle", False, "no solution/ directory"))
        else:
            oracle_ws = scratch / "oracle"
            start = T.materialize(task, oracle_ws)
            written = T.overlay(task.solution_overlay, oracle_ws)
            first = T.grade(task, oracle_ws, start)
            again = T.grade(task, oracle_ws, start)
            results.append(("oracle", first["grade"]["pass"] == 1, f"grade={first['grade']} {first['explanation'].get('pass', '')}"[:300]))
            results.append(("stable", first["grade"] == again["grade"], "same end state graded twice"))
            hit = [p for p in written if matches(p, task.protected)]
            results.append(("guarded", not hit, f"solution writes protected paths: {hit}" if hit else "solution stays off protected paths"))

        # sealed: grader and solution content must not be readable from the workspace
        visible = T.snapshot(task.workspace_template)
        leaked = []
        for hidden_root in (task.root / "grader", task.solution_overlay):
            if not hidden_root.is_dir():
                continue
            for rel, digest in T.snapshot(hidden_root).items():
                size = (hidden_root / rel).stat().st_size
                if size > 40 and digest in visible.values():
                    leaked.append(f"{hidden_root.name}/{rel}")
        results.append(("sealed", not leaked, f"identical to a workspace file: {leaked}" if leaked else "no hidden file is visible"))
    except T.TaskError as exc:
        results.append(("runs", False, str(exc)[:600]))
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("only", nargs="*", help="task ids or tags (default: all tasks)")
    parser.add_argument("--tasks-dir", type=Path, default=T.TASKS_DIR)
    args = parser.parse_args(argv)

    tasks = T.list_tasks(args.tasks_dir, args.only or None)
    if not tasks:
        print("no tasks found", file=sys.stderr)
        return 2
    failures = 0
    for task in tasks:
        print(f"{task.id}  [{', '.join(task.tags)}]")
        for name, ok, detail in _check(task):
            failures += not ok
            print(f"  {'ok  ' if ok else 'FAIL'} {name:8} {detail}")
    print(f"\n{len(tasks)} task(s), {failures} failed check(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())

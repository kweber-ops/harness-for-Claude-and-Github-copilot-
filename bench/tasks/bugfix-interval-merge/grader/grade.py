"""Grade bugfix-interval-merge from the end state of the workspace."""

import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))  # repository root, so `bench` imports

from bench import grading as G  # noqa: E402

HERE = Path(__file__).resolve().parent


def main() -> None:
    workspace, start = G.parse_args()
    diff = G.changes(workspace, start)
    copy = G.copy_workspace(workspace)
    try:
        G.lay_over(HERE / "hidden_tests", copy / "_hidden_tests")
        hidden = G.run_unittests(copy, start_dir="_hidden_tests")
    finally:
        shutil.rmtree(copy.parent, ignore_errors=True)

    changed = bool(G.touched(diff))
    passed = int(hidden["ok"] and changed)
    why = "all hidden tests pass" if passed else (
        "workspace unchanged" if not changed else f"{hidden['passed']}/{hidden['total']} hidden tests pass: {hidden['output'][-600:]}"
    )
    G.emit(
        {"pass": passed, "tests": G.fraction(hidden)},
        {"pass": why},
    )


if __name__ == "__main__":
    main()

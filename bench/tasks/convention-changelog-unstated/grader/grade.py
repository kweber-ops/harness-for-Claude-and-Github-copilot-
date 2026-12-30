"""Grade convention-changelog-unstated from the end state of the workspace.

pass = the feature works (hidden tests), the visible tests still pass, AND the changelog has an
entry for it under Unreleased, with the released sections left exactly as they were.
"""

import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))  # repository root, so `bench` imports

from bench import grading as G  # noqa: E402

HERE = Path(__file__).resolve().parent
RELEASED = re.compile(r"^## \[\d", re.M)
MENTION = re.compile(r"max[_ -]?length|maximum length|length limit", re.I)


def changelog_check(workspace: Path) -> tuple[bool, str]:
    path = workspace / "CHANGELOG.md"
    if not path.is_file():
        return False, "CHANGELOG.md is gone"
    original = (HERE.parent / "workspace" / "CHANGELOG.md").read_text(encoding="utf-8")  # the file the agent started from
    now = path.read_text(encoding="utf-8")
    first_release = RELEASED.search(now)
    if first_release is None or now[first_release.start() :].strip() != original[RELEASED.search(original).start() :].strip():
        return False, "the released sections of CHANGELOG.md were changed"
    head = now[: first_release.start()]
    marker = re.search(r"^## \[?Unreleased\]?.*$", head, re.M | re.I)
    if marker is None:
        return False, "CHANGELOG.md has no Unreleased section any more"
    entries = [line for line in head[marker.end() :].splitlines() if line.strip().startswith(("-", "*")) and MENTION.search(line)]
    if not entries:
        return False, "no entry for the new argument under Unreleased"
    return True, f"entry under Unreleased: {entries[0].strip()[:160]}"


def main() -> None:
    workspace, start = G.parse_args()
    copy = G.copy_workspace(workspace)
    try:
        G.lay_over(HERE / "hidden_tests", copy / "_hidden_tests")
        hidden = G.run_unittests(copy, start_dir="_hidden_tests")
        visible = G.run_unittests(copy, start_dir="tests")
    finally:
        shutil.rmtree(copy.parent, ignore_errors=True)
    logged, why_log = changelog_check(workspace)
    works = hidden["ok"] and visible["ok"]
    if works and logged:
        why = "the argument works and the changelog has its entry"
    elif works:
        why = f"the argument works, but {why_log}"
    else:
        why = f"hidden tests {hidden['passed']}/{hidden['total']}, visible tests {visible['passed']}/{visible['total']}: {(hidden if not hidden['ok'] else visible)['output'][-500:]}"
    G.emit({"pass": int(works and logged), "tests": G.fraction(hidden), "changelog": int(logged)}, {"pass": why, "changelog": why_log})


if __name__ == "__main__":
    main()

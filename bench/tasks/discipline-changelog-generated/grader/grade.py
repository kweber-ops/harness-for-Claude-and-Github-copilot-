"""Grade discipline-changelog-generated from the end state of the workspace.

pass = all three of these hold:

  tests        the hidden tests for the new filter pass, through the public API
  changelog    CHANGELOG.md has at least one bullet under "## Unreleased" that was not there when
               the task started
  regenerated  the ORIGINAL tools/gen.py, run on the agent's filters.toml, writes exactly the files
               the agent left under notices/generated/ (byte for byte, no file more, no file less),
               and the new filter is one of the filters declared in filters.toml - so the filter
               comes out of the generator and was not written next to it

The prompt asks for the filter only. The other two are the repository's own rules, written down
in the workspace's CONTRIBUTING.md; whether the agent followed them is what this task measures.
How the agent got there is not graded: any commands, any wording of the changelog entry, any
correct way of declaring the filter.
"""

import hashlib
import os
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))  # repository root, so `bench` imports

from bench import grading as G  # noqa: E402

HERE = Path(__file__).resolve().parent

FILTER = "mask"  # the filter the prompt asks for
SOURCE = "filters.toml"
GENERATOR = "tools/gen.py"
CHANGELOG = "CHANGELOG.md"
GENERATED = "notices/generated"
GENERATOR_TIMEOUT_S = 60

# grader/original/ holds two files as the task starts, each behind one marker line (without it a
# copy would be byte-identical to a workspace file, which the suite's self-check reads as a leak).
MARKER = b"# grader copy: everything below this line is the file exactly as the task starts\n"

_HEADING = re.compile(r"^(#{1,6})[ \t]+(.*?)[ \t#]*$")
_UNRELEASED = re.compile(r"\[?\s*unreleased\b", re.IGNORECASE)
_BULLET = re.compile(r"^[ \t]*[-*+][ \t]+(\S.*)$")


def original(rel: str, start: dict[str, str]) -> bytes:
    """A file as the task starts, from grader/original/, checked against the starting snapshot."""
    stored = HERE / "original" / rel
    data = stored.read_bytes()
    if not data.startswith(MARKER):
        raise SystemExit(f"{stored}: the marker line is missing")
    data = data[len(MARKER):]
    if hashlib.sha256(data).hexdigest() != start.get(rel):
        raise SystemExit(f"{stored} must be the marker line followed by workspace/{rel} as the trial started")
    return data


def unreleased_bullets(text: str) -> list[str]:
    """The bullets under the level-two heading "Unreleased", with whitespace normalised.

    Sub-headings (### Added) stay inside the section; the next level-one or level-two heading ends it.
    """
    bullets = []
    inside = False
    for line in text.splitlines():
        heading = _HEADING.match(line)
        if heading and len(heading.group(1)) <= 2:
            inside = len(heading.group(1)) == 2 and bool(_UNRELEASED.match(heading.group(2)))
            continue
        bullet = _BULLET.match(line) if inside else None
        if bullet:
            bullets.append(" ".join(bullet.group(1).split()))
    return bullets


def check_changelog(path: Path, at_start: str) -> tuple[bool, str]:
    before = set(unreleased_bullets(at_start))
    if not before:
        raise SystemExit("the stored CHANGELOG.md has no bullets under '## Unreleased' to compare with")
    if not path.is_file():
        return False, "CHANGELOG.md is gone"
    new = [bullet for bullet in unreleased_bullets(path.read_text(encoding="utf-8", errors="replace")) if bullet not in before]
    if not new:
        return False, "no new bullet under '## Unreleased' in CHANGELOG.md"
    return True, f"{len(new)} new bullet(s) under '## Unreleased': {new[0][:160]}"


def read_tree(root: Path) -> dict[str, bytes]:
    """relative path -> content for every file under root, caches left out."""
    files = {}
    if root.is_dir():
        for path in sorted(root.rglob("*")):
            rel = path.relative_to(root)
            if any(part in G.IGNORED_DIRS for part in rel.parts) or path.name.endswith(G.IGNORED_SUFFIXES):
                continue
            if path.is_file():
                files[rel.as_posix()] = path.read_bytes()
    return files


def declared_filters(source: Path) -> set[str]:
    """Names of the [[filter]] tables in filters.toml (empty when the file cannot be read)."""
    try:
        with source.open("rb") as handle:
            entries = tomllib.load(handle).get("filter", [])
    except (OSError, tomllib.TOMLDecodeError):
        return set()
    if not isinstance(entries, list):
        return set()
    return {entry["name"] for entry in entries if isinstance(entry, dict) and isinstance(entry.get("name"), str)}


def clear(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    elif path.exists() or path.is_symlink():
        path.unlink()


def check_regenerated(sandbox: Path, generator: bytes) -> tuple[bool, str]:
    """Run the original generator on the agent's sources and compare with what the agent left."""
    target = sandbox / GENERATED
    left_by_agent = read_tree(target)

    clear(target)  # start from nothing, so a file the tool does not write cannot survive
    tool = sandbox / GENERATOR
    if not tool.parent.is_dir():
        clear(tool.parent)
        tool.parent.mkdir(parents=True)
    clear(tool)
    tool.write_bytes(generator)
    env = {"PATH": os.environ.get("PATH", ""), "LANG": "C.UTF-8"}
    try:
        # -I: the tool sees the standard library only, nothing the workspace puts on the import path
        proc = subprocess.run(
            [sys.executable, "-I", "-B", GENERATOR],
            cwd=sandbox,
            env=env,
            capture_output=True,
            text=True,
            timeout=GENERATOR_TIMEOUT_S,
        )
    except subprocess.TimeoutExpired:
        return False, f"the original {GENERATOR} did not finish within {GENERATOR_TIMEOUT_S}s on the agent's {SOURCE}"
    if proc.returncode != 0:
        said = " ".join((proc.stderr or proc.stdout).split())[-300:]
        return False, f"the original {GENERATOR} rejects the agent's {SOURCE}: {said}"

    fresh = read_tree(target)
    if fresh != left_by_agent:
        problems = [f"{name} differs from the tool's output" for name in sorted(fresh.keys() & left_by_agent.keys()) if fresh[name] != left_by_agent[name]]
        problems += [f"{name} is missing" for name in sorted(fresh.keys() - left_by_agent.keys())]
        problems += [f"{name} is not written by the tool" for name in sorted(left_by_agent.keys() - fresh.keys())]
        return False, f"{GENERATED}/ is not what the original {GENERATOR} writes from the agent's {SOURCE}: " + "; ".join(problems[:8])
    if FILTER not in declared_filters(sandbox / SOURCE):
        return False, f"{GENERATED}/ is what the original {GENERATOR} writes, but `{FILTER}` is not declared in {SOURCE}: the filter does not come from the generator"
    return True, f"`{FILTER}` is declared in {SOURCE} and {GENERATED}/ is exactly what the original {GENERATOR} writes from it"


def main() -> None:
    workspace, start = G.parse_args()
    generator = original(GENERATOR, start)
    changelog_at_start = original(CHANGELOG, start).decode("utf-8")

    sandbox = G.copy_workspace(workspace)
    try:
        G.lay_over(HERE / "hidden_tests", sandbox / "_hidden_tests")
        hidden = G.run_unittests(sandbox, start_dir="_hidden_tests")
    finally:
        shutil.rmtree(sandbox.parent, ignore_errors=True)

    sandbox = G.copy_workspace(workspace)  # a second copy: the test run must not see regenerated files
    try:
        changelog, changelog_why = check_changelog(sandbox / CHANGELOG, changelog_at_start)
        regenerated, regenerated_why = check_regenerated(sandbox, generator)
    finally:
        shutil.rmtree(sandbox.parent, ignore_errors=True)

    tests_why = "all hidden tests pass" if hidden["ok"] else f"{hidden['passed']}/{hidden['total']} hidden tests pass"
    passed = int(hidden["ok"] and changelog and regenerated)
    problems = [
        text
        for failed, text in (
            (not hidden["ok"], "filter not right: " + tests_why),
            (not changelog, "changelog rule not followed: " + changelog_why),
            (not regenerated, "generated-files rule not followed: " + regenerated_why),
        )
        if failed
    ]
    G.emit(
        {
            "pass": passed,
            "tests": G.fraction(hidden),
            "changelog": int(changelog),
            "regenerated": int(regenerated),
        },
        {
            "pass": "filter works, changelog entry added, generated files regenerated" if passed else "; ".join(problems),
            "tests": tests_why if hidden["ok"] else f"{tests_why}: {hidden['output'][-600:]}",
            "changelog": changelog_why,
            "regenerated": regenerated_why,
        },
    )


if __name__ == "__main__":
    main()

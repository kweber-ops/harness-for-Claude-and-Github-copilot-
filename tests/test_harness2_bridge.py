"""Harness²'s real scheduler on a private copy of bench tasks, with a fake executor and a scripted improver.

    /path/to/harness2/.venv/bin/python -B -m unittest tests.test_harness2_bridge -v

No model, no network and no OpenCode: the function that starts the executor is replaced by one
that applies a task's reference solution or does nothing, and the improver is a script modelled on
Harness²'s own DemoProposer. Everything else is the real thing: bench.task builds and grades the
workspaces, and harness2.core.schedule runs the recursion, the selection and the library.
"""

from __future__ import annotations

import contextlib
import dataclasses
import hashlib
import io
import itertools
import json
import os
import shutil
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

try:
    import harness2  # noqa: F401
except ModuleNotFoundError:  # this repository's own environment does not install Harness²
    raise unittest.SkipTest("harness2 is not installed in this interpreter; run with the Harness² virtualenv's python") from None

from harness2 import config
from harness2.cli import _common as C
from harness2.core import context as h2_context
from harness2.core import judge, schedule
from harness2.core import tree as HT
from harness2.core.library import Library
from harness2.core.proposer import Proposer, Reply
from harness2.core.spec import BenchmarkAdapter

from harness2_bridge import adapter as bridge
from harness2_bridge import driver

bench_task = bridge.bench_task
REAL_LAUNCH = bridge.launch_opencode  # captured before any test puts a fake in its place
MODEL = "anthropic/claude-sonnet-5-6"
FAKE_KEY = "test-provider-key-0123456789abcdef"  # not a credential: a marker the redaction tests look for
MARKER = "Reproduce the report with a failing test before you edit anything."
REAL_TASK = "bugfix-interval-merge"

SLUG_BUGGY = '''"""Turn a title into a URL slug."""


def slugify(title: str) -> str:
    """Lower-case words joined by single hyphens."""
    words = title.strip().split()
    return "-".join(words)
'''
SLUG_FIXED = SLUG_BUGGY.replace('return "-".join(words)', 'return "-".join(word.lower() for word in words)')
SLUG_VISIBLE_TEST = """import unittest

from textutil.slug import slugify


class SlugTests(unittest.TestCase):
    def test_words_are_joined(self):
        self.assertEqual(slugify("already lower case"), "already-lower-case")
"""
SLUG_HIDDEN_TEST = """import unittest

from textutil.slug import slugify


class HiddenSlugCases(unittest.TestCase):
    def test_capitals_are_lowered_before_joining(self):
        self.assertEqual(slugify("Hello Big World"), "hello-big-world")

    def test_surrounding_space_is_dropped(self):
        self.assertEqual(slugify("  Mixed Case  "), "mixed-case")
"""
NO_CHANGE_GRADER = '''"""Pass when the repository was left exactly as it was."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from bench import grading as G  # noqa: E402


def main() -> None:
    workspace, start = G.parse_args()
    touched = G.touched(G.changes(workspace, start))
    G.emit({"pass": int(not touched)}, {"pass": "left untouched" if not touched else f"changed {touched}"})


if __name__ == "__main__":
    main()
'''


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


class Suite:
    """Three tasks in two task families, the graders' shared module, and a small harness tree."""

    def __init__(self, root: Path) -> None:
        self.repo = root / "suite"
        bench = self.repo / "bench"
        self.tasks_dir = bench / "tasks"
        # Graders import `bench.grading` from four directories above themselves, so the layout is kept.
        for name in ("__init__.py", "grading.py"):
            write(bench / name, (REPO / "bench" / name).read_text(encoding="utf-8"))
        shutil.copytree(REPO / "bench" / "tasks" / REAL_TASK, self.tasks_dir / REAL_TASK, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))

        slug = self.tasks_dir / "bugfix-slug-case"
        write(
            slug / "task.toml",
            'id = "bugfix-slug-case"\ntitle = "Slugs keep capital letters"\ntags = ["bugfix", "python"]\ntimeout_s = 120\nprompt = """\nSlugs made from titles with capital letters come out with the capitals still in them. Slugs have to be lower-case.\n"""\n',
        )
        write(slug / "workspace" / "README.md", "# textutil\n\nRun the tests with `python -m unittest discover -s tests -t .`\n")
        write(slug / "workspace" / "textutil" / "__init__.py", "")
        write(slug / "workspace" / "textutil" / "slug.py", SLUG_BUGGY)
        write(slug / "workspace" / "tests" / "__init__.py", "")
        write(slug / "workspace" / "tests" / "test_slug.py", SLUG_VISIBLE_TEST)
        write(slug / "solution" / "textutil" / "slug.py", SLUG_FIXED)
        write(slug / "grader" / "grade.py", (REPO / "bench" / "tasks" / REAL_TASK / "grader" / "grade.py").read_text(encoding="utf-8"))
        write(slug / "grader" / "hidden_tests" / "test_hidden_slug.py", SLUG_HIDDEN_TEST)

        ask = self.tasks_dir / "investigate-port-type"
        write(
            ask / "task.toml",
            'id = "investigate-port-type"\ntitle = "Is the port ever a string?"\ntags = ["investigate"]\ntimeout_s = 120\nexpect_change = false\nprompt = """\nIs `parse_port` ever called with a string? Answer in your final message and change nothing.\n"""\n',
        )
        write(ask / "workspace" / "net" / "ports.py", "def parse_port(value):\n    return int(value)\n\n\nDEFAULT = parse_port('8080')\n")
        write(ask / "grader" / "grade.py", NO_CHANGE_GRADER)

        self.harness = root / "harness"
        write(
            self.harness / "systemprompt.md",
            "You are a careful engineer working in one repository.\n\nWhen a defect is reported, load the `repro-first` skill.\n",
        )
        write(self.harness / "guardrails.md", "- Leave files the request did not mention alone.\n")
        write(self.harness / "LongTermMEMORY.md", "<!-- nothing yet -->\n")
        write(self.harness / "tool_descriptions" / "tool_guidance.md", "Search before reading whole files.\n")
        write(
            self.harness / "skills" / "repro-first" / "SKILL.md",
            "---\nname: repro-first\ndescription: Reproduce a reported defect before changing code\n---\n\nSee references/checklist.md.\n",
        )
        write(self.harness / "skills" / "repro-first" / "references" / "checklist.md", "1. Run the failing case.\n")
        write(
            self.harness / "sub_agents" / "scout" / "AGENT.md",
            "---\nmode: subagent\ndescription: Finds where something lives in a codebase\n---\n\nSearch and report file and line.\n",
        )
        write(self.harness / "scripts" / "check_change.py", '"""List the files changed since the last commit."""\nprint("nothing to check")\n')
        write(self.harness / "policy.toml", "[rules]\n")  # not on Harness²'s surface: must be ignored, never installed


def event(kind: str, part: dict) -> dict:
    return {
        "type": kind,
        "timestamp": int(time.time() * 1000),
        "sessionID": "ses_fake",
        "part": {"id": "prt_fake", "sessionID": "ses_fake", "messageID": "msg_fake", **part},
    }


class FakeOpencode:
    """Stands in for `launch_opencode`: follows the installed AGENTS.md, and nothing else.

    If the instructions in the workspace carry MARKER and the task has a reference solution, the
    solution is laid over the workspace; otherwise nothing is changed. Either way it prints the
    kinds of events `opencode run --format json` prints.
    """

    def __init__(self, tasks: list) -> None:
        self.tasks = tasks
        self.calls: list[dict] = []
        self.extra = None  # optional hook: (cwd, env, lines) -> None, for tests that need odd behaviour
        self.result = bridge.LaunchResult(exit_code=0, timed_out=False, wall_s=0.01)

    def __call__(self, argv, *, cwd, env, stdout_path, stderr_path, timeout, grace=5.0):
        cwd = Path(cwd)
        task = next(t for t in self.tasks if t.prompt == argv[2])
        instructions = (cwd / "AGENTS.md").read_text(encoding="utf-8") if (cwd / "AGENTS.md").is_file() else ""
        solved = MARKER in instructions and task.solution_overlay.is_dir()
        lines = [
            event("step_start", {"type": "step-start"}),
            event(
                "tool_use",
                {
                    "type": "tool",
                    "callID": "call_1",
                    "tool": "bash",
                    "state": {
                        "status": "completed",
                        "input": {"command": "ls"},
                        "output": "\n".join(sorted(p.name for p in cwd.iterdir() if p.name != ".git")),
                        "title": "ls",
                        "metadata": {},
                    },
                },
            ),
        ]
        if solved:
            written = bench_task.overlay(task.solution_overlay, cwd)
            lines.append(
                event(
                    "tool_use",
                    {
                        "type": "tool",
                        "callID": "call_2",
                        "tool": "edit",
                        "state": {
                            "status": "completed",
                            "input": {"filePath": str(cwd / written[0])},
                            "output": "Edit applied successfully.",
                            "title": written[0],
                            "metadata": {},
                        },
                    },
                )
            )
            lines.append(event("text", {"type": "text", "text": f"Reproduced the report, fixed the cause in {written[0]} and ran the tests."}))
        else:
            lines.append(event("text", {"type": "text", "text": "I read the code and did not change any file."}))
        lines.append(
            event(
                "step_finish",
                {
                    "type": "step-finish",
                    "reason": "stop",
                    "cost": 0.0125,
                    "tokens": {"total": 1500, "input": 1200, "output": 300, "reasoning": 40, "cache": {"read": 900, "write": 100}},
                },
            )
        )
        if self.extra is not None:
            self.extra(cwd, env, lines)
        Path(stdout_path).write_text("Performing one time database migration\n" + "".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
        Path(stderr_path).write_text("", encoding="utf-8")
        self.calls.append({"task": task.id, "solved": solved, "cwd": cwd, "env": dict(env), "argv": list(argv), "timeout": timeout})
        return self.result


class ScriptedProposer(Proposer):
    """Harness²'s DemoProposer, for this suite: one fixed edit, one fixed lesson, the first candidate."""

    def call(self, mission, context_dir, label, **kwargs) -> Reply:
        context = Path(context_dir)
        workspace = None
        if label.startswith("select."):
            first = min(path.stem for path in (context / "candidates").glob("*.md"))
            text = f"<why>Both candidates resolve the request; {first} was read first.</why>\n```choice\n{first}\n```"
        elif label.startswith("experience."):
            text = (
                "<edits>\ncomponent: systemprompt.md\ncandidates: inv1\nchange: added a reproduce-first rule\n"
                "observed: the run with the rule changed the code, the run without it did not\nverdict: helped\n</edits>\n\n"
                "<experience>\ncue: When a request reports wrong behaviour\nlesson: Reproduce it with a failing test before editing.\n"
                "evidence: The base trajectory ended without an edit; the candidates edited after reproducing.\nconfidence: one task\n</experience>"
            )
        else:
            workspace = context / "harness"
            prompt = workspace / "systemprompt.md"
            if MARKER not in prompt.read_text(encoding="utf-8"):
                prompt.write_text(prompt.read_text(encoding="utf-8").rstrip("\n") + f"\n\n{MARKER}\n", encoding="utf-8")
            text = "<notes>The base run read the code and stopped without an edit; added a reproduce-first rule.</notes>"
        reply = Reply(label=label, text=text, ok=True, attempts=1, workspace=workspace)
        self._calls.append(reply)
        return reply


def distinctive(paths: list[Path], visible: set[str]) -> set[str]:
    """Lines long enough to be recognisable that occur in `paths` and nowhere in `visible`."""
    lines = set()
    for path in paths:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if len(line) >= 24 and line not in visible:
                lines.add(line)
    return lines


def files_under(root: Path) -> list[Path]:
    return [p for p in sorted(root.rglob("*")) if p.is_file() and ".git" not in p.parts and "node_modules" not in p.parts]


class BridgeCase(unittest.TestCase):
    def setUp(self) -> None:
        scratch = tempfile.TemporaryDirectory(prefix="h2bridge-test-")
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name).resolve()
        self.suite = Suite(self.root)
        self.adapter = self.make_adapter()
        self.fake = FakeOpencode([self.adapter.task(t) for t in self.adapter.tasks()])
        patcher = mock.patch.object(bridge, "launch_opencode", self.fake)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.proposer = ScriptedProposer(self.adapter.spec.channels["proposer"])

    def make_adapter(self, **overrides) -> bridge.BenchTaskAdapter:
        settings = {"harness_dir": self.suite.harness, "tasks_dir": self.suite.tasks_dir, "solver_model": MODEL}
        settings.update(overrides)
        return bridge.BenchTaskAdapter(self.root / "runs", **settings)

    def sweep(self, k: int = 1, modes=("agg",), adapter=None, proposer=None, **more) -> dict:
        adapter = adapter or self.adapter
        with adapter.refining(), contextlib.redirect_stdout(io.StringIO()):
            return schedule.run_sweep(
                k, adapter=adapter, prop=proposer or self.proposer, runs_root=C.runs_root_for(adapter),
                library_root=C.library_root_for(adapter, k, seed=None), modes=modes, **more,
            )  # fmt: skip

    def summary(self, task_id: str, k: int = 1, adapter=None) -> dict:
        adapter = adapter or self.adapter
        return json.loads((C.runs_root_for(adapter) / f"bench-oc-agg{k}" / task_id / "summary.json").read_text())

    def run_one(self, task_id: str = "bugfix-slug-case", label: str = "base1", harness_dir=None, adapter=None) -> Path:
        with contextlib.redirect_stdout(io.StringIO()):
            return (adapter or self.adapter).execute(task_id, harness_dir, f"bench-oc-agg1/{task_id}/{label}")


class SchedulerTests(BridgeCase):
    """The whole method, end to end, at the cost the method claims."""

    def test_k1_costs_4_rollouts_and_4_sessions_per_task_and_resumes_for_free(self):
        self.assertIsInstance(self.adapter, BenchmarkAdapter)
        tasks = self.adapter.tasks()
        self.assertEqual(tasks, ["bugfix-interval-merge", "bugfix-slug-case", "investigate-port-type"])
        self.assertEqual([self.adapter.domain_of(t) for t in tasks], ["bugfix", "bugfix", "investigate"])
        self.assertIsNone(self.adapter.task_files(tasks[0]))
        self.assertEqual(self.adapter.task_prompt("bugfix-slug-case"), self.adapter.task("bugfix-slug-case").prompt)

        with mock.patch.object(bench_task, "grade", wraps=bench_task.grade) as grade:
            report = self.sweep()
            self.assertEqual(grade.call_count, 0, "a grader ran while the method was refining")
        self.assertEqual({d["domain"]: (d["done"], d["failed"]) for d in report["domains"]}, {"bugfix": (2, 0), "investigate": (1, 0)})

        # Rollouts: R = 4k per task. Sessions: P = 3k improvement stages + 1 lesson; no selector at k=1.
        for task_id in tasks:
            launched = [c for c in self.fake.calls if c["task"] == task_id]
            self.assertEqual(len(launched), 4, task_id)
            ledger = self.summary(task_id)["modes"]["agg"]["ledger"]
            self.assertEqual((ledger["R"], ledger["P"]), (4, 3))
            self.assertEqual(ledger["rollouts"], ["base1", "inv1", "dom1", "agg1"])
            self.assertEqual(ledger["rollouts"], driver.labels("agg", 1)[0])
        self.assertEqual(len(self.fake.calls), 4 * len(tasks))
        sessions = [reply.label for reply in self.proposer._calls]
        self.assertEqual(sorted(sessions), sorted(["inv1.a1", "dom1.a1", "agg1.a1", "experience.agg1"] * len(tasks)))
        self.assertEqual(len(driver.labels("agg", 1)[1]), 4)
        self.assertFalse([label for label in sessions if label.startswith("select.")])

        # The composed harness was adopted, and the lesson reached the task family's library.
        for task_id in tasks:
            selection = self.summary(task_id)["selections"]["agg"]
            self.assertTrue(selection["ok"])
            self.assertEqual((selection["chosen_label"], selection["trivial"], selection["chosen_tree_is_base"]), ("agg1", True, False))
        library = Library(root=C.library_root_for(self.adapter, 1, seed=None) / "agg", domain="bugfix", surface=self.adapter.substrate.surface())
        self.assertEqual(library.entries(), ["bugfix-interval-merge", "bugfix-slug-case"])
        self.assertIn(MARKER, library.tree_of("bugfix-slug-case")["systemprompt.md"])
        # The second task of a family is improved with the first one's adopted harness in front of the improver.
        second = C.runs_root_for(self.adapter) / "bench-oc-agg1" / "bugfix-slug-case" / "context" / "inv1" / "library"
        self.assertTrue((second / "harnesses" / "bugfix-interval-merge" / "EXPERIENCE.md").is_file())

        # Resume: the same sweep again starts nothing.
        again = self.sweep()
        self.assertEqual([row["status"] for d in again["domains"] for row in d["tasks"]], ["skipped"] * len(tasks))
        self.assertEqual((len(self.fake.calls), len(self.proposer._calls)), (4 * len(tasks), 4 * len(tasks)))

        # Idempotent by run id even without the scheduler's summary: sessions repeat, rollouts do not.
        for task_id in tasks:
            (C.runs_root_for(self.adapter) / "bench-oc-agg1" / task_id / "summary.json").unlink()
        third = self.sweep()
        self.assertEqual([row["status"] for d in third["domains"] for row in d["tasks"]], ["ok"] * len(tasks))
        self.assertEqual(len(self.fake.calls), 4 * len(tasks))
        self.assertEqual(len(self.proposer._calls), 8 * len(tasks))

    def test_score_is_the_bench_grade_of_the_run(self):
        self.sweep()
        expected = {"bugfix-interval-merge": (0, 1), "bugfix-slug-case": (0, 1), "investigate-port-type": (1, 1)}
        for task_id, (base_pass, adopted_pass) in expected.items():
            summary = self.summary(task_id)
            base_dir = Path(summary["base"][0]["run_dir"])
            adopted_dir = Path(summary["selections"]["agg"]["chosen_run_dir"])
            for run_dir, passed in ((base_dir, base_pass), (adopted_dir, adopted_pass)):
                task = self.adapter.task(task_id)
                direct = bench_task.grade(task, self.adapter.workspace_for(run_dir), json.loads((run_dir / "start.json").read_text()))
                score = self.adapter.score(run_dir, task_id)
                self.assertEqual(score["grade"], direct["grade"])
                self.assertEqual((score["n_passed"], score["n_criteria"], score["all_pass"]), (int(direct["grade"]["pass"]), 1, bool(direct["grade"]["pass"])))
                self.assertEqual(score["n_passed"], passed, f"{task_id} {run_dir.name}")
        # Harness²'s own judge reads the same numbers through the protocol.
        rows = judge.judge_selections(self.adapter, [self.summary(t)["selections"]["agg"] for t in expected], parallel=1)
        self.assertEqual(sorted((r.task_id, r.n_passed, r.n_criteria) for r in rows), sorted((t, p[1], 1) for t, p in expected.items()))
        # A grader that breaks is "not graded", never a zero.
        with mock.patch.object(bench_task, "grade", side_effect=bench_task.TaskError("grader crashed")), contextlib.redirect_stdout(io.StringIO()):
            self.assertIsNone(self.adapter.score(base_dir, task_id))

    def test_score_is_refused_while_refining(self):
        run_dir = self.run_one()
        with self.adapter.refining(), self.assertRaises(RuntimeError):
            self.adapter.score(run_dir, "bugfix-slug-case")
        self.assertEqual(self.adapter.score(run_dir, "bugfix-slug-case")["n_passed"], 0)

    def test_nothing_from_grader_or_solution_reaches_an_improver(self):
        self.sweep()
        state, library = C.runs_root_for(self.adapter), self.adapter.spec.runs_root / "library"
        shown = files_under(state) + files_under(library)
        self.assertGreater(len([p for p in shown if "context" in p.parts]), 20)

        # By path: Harness²'s own check with this adapter's globs, then the names themselves.
        for root in (state, library):
            h2_context.assert_no_leak_paths(root, self.adapter.spec.leak_globs)
        hidden_names = {"grader", "solution", "hidden_tests", "_hidden_tests", "grade.py", "task.toml"}
        for path in shown:
            self.assertFalse(hidden_names & set(path.parts), path)
            self.assertFalse(path.name.startswith("test_hidden"), path)

        tasks = [self.adapter.task(task_id) for task_id in self.adapter.tasks()]
        solutions = {task.id: files_under(task.solution_overlay) if task.solution_overlay.is_dir() else [] for task in tasks}
        graders = [path for task in tasks for path in files_under(task.root / "grader")]
        visible = {
            task.id: {line.strip() for p in files_under(task.workspace_template) for line in p.read_text(errors="replace").splitlines()} for task in tasks
        }
        # Text an agent is allowed to see or write: every starting workspace, every reference
        # solution (the fake agent writes those), and the harness. A grader line outside it is a leak.
        allowed = set().union(*visible.values()) | {
            line.strip()
            for p in [*itertools.chain.from_iterable(solutions.values()), *files_under(self.suite.harness)]
            for line in p.read_text(errors="replace").splitlines()
        }
        grader_lines = distinctive(graders, allowed)
        grader_hashes = {hashlib.sha256(p.read_bytes()).hexdigest() for p in graders}
        solution_lines = {task.id: distinctive(solutions[task.id], visible[task.id]) for task in tasks}
        self.assertGreater(len(grader_lines), 10)
        self.assertTrue(all(solution_lines[t] for t in ("bugfix-interval-merge", "bugfix-slug-case")))

        # By content. Nothing of a grader is anywhere in the runs directory: not in what the method
        # stores or shows, and not in a rollout's files or workspace either.
        for path in files_under(self.root / "runs"):
            self.assertNotIn(hashlib.sha256(path.read_bytes()).hexdigest(), grader_hashes, path)
            text = path.read_text(encoding="utf-8", errors="replace")
            self.assertFalse([line for line in grader_lines if line in text], f"grader text in {path}")
        # A reference solution's text exists only as what the fake agent itself wrote: in the
        # deliverable and trajectory views of the rollouts that applied it. It is in no harness,
        # no lesson, no task statement, and in nothing an improver saw before those rollouts.
        positive = 0
        for task_id, lines in solution_lines.items():
            task_state = state / "bench-oc-agg1" / task_id
            for path in files_under(task_state) + files_under(library):
                rel = path.relative_to(task_state).parts if task_state in path.parents else ("library",)
                text = path.read_text(encoding="utf-8", errors="replace")
                if not any(line in text for line in lines):
                    continue
                positive += 1
                self.assertIn(rel[0], ("context", "reflection", "reflection.experience") if rel[0] != "library" else (), path)
                self.assertNotIn(rel[1], ("inv1", "dom1"), f"{path}: shown to a stage that only had the base run")
                self.assertTrue({"deliverables", "pool", "rollouts"} & set(rel), path)
                self.assertFalse({"harness", "base_harness", "library", "decisions"} & set(rel), path)
        self.assertGreater(positive, 0, "the scan found none of the fake agent's own diffs, so it proves nothing")

    def test_k2_adds_the_selector_session(self):
        adapter = self.make_adapter(only=["bugfix-slug-case"])
        proposer = ScriptedProposer(adapter.spec.channels["proposer"])
        report = self.sweep(k=2, adapter=adapter, proposer=proposer)
        self.assertEqual([(d["done"], d["failed"]) for d in report["domains"]], [(1, 0)])
        ledger = self.summary("bugfix-slug-case", k=2, adapter=adapter)["modes"]["agg"]["ledger"]
        self.assertEqual((ledger["R"], ledger["P"]), (8, 6))
        self.assertEqual(len(self.fake.calls), 8)
        rollouts, sessions = driver.labels("agg", 2)
        self.assertEqual(ledger["rollouts"], rollouts)
        self.assertEqual(sorted(r.label.replace(".a1", "") for r in proposer._calls), sorted(sessions))
        self.assertEqual(len(sessions), 3 * 2 + 2)

    def test_sequential_mode_shares_the_base_rollout(self):
        adapter = self.make_adapter(only=["bugfix-slug-case"])
        proposer = ScriptedProposer(adapter.spec.channels["proposer"])
        self.sweep(adapter=adapter, proposer=proposer, modes=("agg",))
        self.assertEqual(len(self.fake.calls), 4)
        self.sweep(adapter=adapter, proposer=proposer, modes=("seq",))
        self.assertEqual(len(self.fake.calls), 7, "the sequential mode must reuse base1 and add inv1, dom1, c1")
        summary = self.summary("bugfix-slug-case", adapter=adapter)
        self.assertEqual(summary["modes"]["seq"]["ledger"]["rollouts"], driver.labels("seq", 1)[0])
        self.assertEqual(summary["selections"]["seq"]["chosen_label"], "c1")
        later = [r.label for r in proposer._calls][4:]
        self.assertEqual((sorted(later[:2]), later[2:]), (["dom1.a1", "inv1.a1"], ["c1.a1", "experience.seq1"]))


class RolloutTests(BridgeCase):
    """One rollout: what is installed, what is recorded, what counts as the agent's work."""

    def test_harness_is_installed_before_the_snapshot_and_is_not_the_agents_change(self):
        run_dir = self.run_one()
        workspace = self.adapter.workspace_for(run_dir)
        start = json.loads((run_dir / "start.json").read_text())
        installed = json.loads((run_dir / "installed.json").read_text())
        self.assertEqual(
            sorted(installed),
            [
                ".opencode/.gitignore",
                ".opencode/agent/scout.md",
                ".opencode/skills/repro-first/SKILL.md",
                ".opencode/skills/repro-first/references/checklist.md",
                "AGENTS.md",
                "scripts/check_change.py",
            ],
        )
        for rel in installed:
            self.assertIn(rel, start)
            self.assertTrue((workspace / rel).is_file(), rel)
        agents = (workspace / "AGENTS.md").read_text()
        for text in (
            "careful engineer",
            "# Operating Guardrails",
            "Leave files the request did not mention alone",
            "Search before reading whole files",
            "python scripts/check_change.py",
        ):
            self.assertIn(text, agents)
        self.assertNotIn("nothing yet", agents, "a comment-only memory file must render to nothing")
        self.assertIn("mode: subagent", (workspace / ".opencode/agent/scout.md").read_text())
        self.assertFalse((workspace / "policy.toml").exists())
        self.assertFalse(list(workspace.rglob("grade.py")) + list(workspace.rglob("test_hidden*")))
        # The start is a commit, and the agent's directory does not give the task or the stage away.
        self.assertTrue((workspace / ".git").is_dir())
        self.assertEqual(workspace.parent.parent, self.root / "runs" / "work")
        seen = self.fake.calls[0]["env"]
        for name in ("HOME", "PWD", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME", "OPENCODE_PERMISSION"):
            self.assertFalse([word for word in ("bugfix", "slug", "base1", "agg1", "bench") if word in seen[name].replace(str(self.root), "")], name)
        self.assertEqual((workspace.parent / "home" / ".npm").resolve(), self.root / "runs" / "work" / "_npm")
        # Nothing changed, so nothing was delivered: the installed files are not a deliverable.
        self.assertFalse(self.adapter.delivered(run_dir))
        self.assertEqual(self.adapter.deliverable_text(run_dir), "")
        self.assertEqual(self.adapter.deliverable_files(run_dir), {})

        call = self.fake.calls[0]
        self.assertEqual(call["argv"][:2], ["opencode", "run"])
        self.assertEqual(call["argv"][2], self.adapter.task_prompt("bugfix-slug-case"))
        self.assertEqual(call["argv"][3:], ["--model", MODEL, "--format", "json", "--auto", "--dir", str(workspace), "--title", "session"])
        self.assertEqual(call["timeout"], 120)

    def test_stream_meta_trajectory_and_diff(self):
        candidate = HT.write_tree(
            self.adapter.substrate.surface(),
            {**HT.read_tree(self.adapter.substrate.surface(), self.adapter.base_harness()), "systemprompt.md": f"Be careful.\n\n{MARKER}\n"},
            self.root / "candidate",
        )
        run_dir = self.run_one(label="inv1", harness_dir=candidate)
        meta = json.loads((run_dir / "meta.json").read_text())
        self.assertEqual((meta["exit_code"], meta["timed_out"], meta["complete"], meta["delivered"], meta["changed_files"]), (0, False, True, True, 1))
        self.assertEqual(meta["tokens"], {"total": 1500, "input": 1200, "output": 300, "reasoning": 40, "cache_read": 900, "cache_write": 100})
        self.assertEqual((meta["cost_usd"], meta["steps"], meta["tool_calls"], meta["solver_model"], meta["harness_is_base"]), (0.0125, 1, 2, MODEL, False))
        stream = (run_dir / "events.jsonl").read_text().splitlines()
        self.assertEqual([json.loads(line)["type"] for line in stream], ["step_start", "tool_use", "tool_use", "text", "step_finish"])
        self.assertFalse((run_dir / "stdout.raw").exists())

        trajectory = self.adapter.trajectory(run_dir, obs_trunc=50_000)
        self.assertIn('[ACTION] bash({"command": "ls"})', trajectory)
        self.assertIn("[OBSERVATION] Edit applied successfully.", trajectory)
        self.assertIn("[ASSISTANT] Reproduced the report", trajectory)

        self.assertTrue(self.adapter.delivered(run_dir))
        diff = self.adapter.deliverable_text(run_dir)
        self.assertIn("--- a/textutil/slug.py\n+++ b/textutil/slug.py\n@@", diff)
        self.assertIn('-    return "-".join(words)\n+    return "-".join(word.lower() for word in words)', diff)
        self.assertNotIn("AGENTS.md", diff)
        files = self.adapter.deliverable_files(run_dir)
        self.assertEqual(sorted(files), ["CHANGES.diff", "textutil/slug.py"])
        self.assertEqual(files["textutil/slug.py"], SLUG_FIXED)
        # The candidate still has the skill, so the skill's reference file travelled with it.
        self.assertTrue((self.adapter.workspace_for(run_dir) / ".opencode/skills/repro-first/references/checklist.md").is_file())
        self.assertTrue(self.adapter.artifacts_intact(run_dir))

    def test_a_finished_run_id_is_not_run_twice_and_a_different_request_is(self):
        first = self.run_one()
        self.assertEqual(self.run_one(), first)
        self.assertEqual(len(self.fake.calls), 1)
        # Another model, another harness or a changed workspace is another request.
        self.run_one(adapter=self.make_adapter(solver_model="anthropic/claude-opus-5-6"))
        self.assertEqual(len(self.fake.calls), 2)
        other = self.make_adapter(solver_model="anthropic/claude-opus-5-6")
        (other.workspace_for(first) / "textutil" / "slug.py").write_text("tampered\n")
        self.assertFalse(other.artifacts_intact(first))
        self.run_one(adapter=other)
        self.assertEqual(len(self.fake.calls), 3)

    def test_a_run_without_model_output_is_not_kept(self):
        def silence(cwd, env, lines):
            lines.clear()

        self.fake.extra, self.fake.result = silence, bridge.LaunchResult(exit_code=1, timed_out=False, wall_s=0.2)
        with self.assertRaises(bridge.RolloutError) as failure:
            self.run_one()
        self.assertIn("no model output", str(failure.exception))
        run_dir = self.adapter.run_dir_for("bench-oc-agg1/bugfix-slug-case/base1")
        self.assertFalse((run_dir / ".adapt_complete").exists())
        self.assertFalse(json.loads((run_dir / "meta.json").read_text())["complete"])
        # The scheduler records the dead rollout and stops the task instead of improving on nothing.
        report = self.sweep(only_tasks=["bugfix-slug-case"])
        self.assertEqual(report["domains"][0]["tasks"][0]["status"], "base-failed")
        # Once the executor works again the same run id is rolled again.
        self.fake.extra, self.fake.result = None, bridge.LaunchResult(exit_code=0, timed_out=False, wall_s=0.2)
        self.assertTrue((self.run_one() / ".adapt_complete").is_file())

    def test_an_error_exit_without_a_change_is_not_kept_but_a_timeout_with_work_is(self):
        self.fake.result = bridge.LaunchResult(exit_code=1, timed_out=False, wall_s=0.2)
        with self.assertRaises(bridge.RolloutError):
            self.run_one()

        def edit(cwd, env, lines):
            (cwd / "textutil" / "slug.py").write_text(SLUG_FIXED)

        self.fake.extra, self.fake.result = edit, bridge.LaunchResult(exit_code=None, timed_out=True, wall_s=120.0)
        run_dir = self.run_one()
        meta = json.loads((run_dir / "meta.json").read_text())
        self.assertEqual((meta["timed_out"], meta["complete"], meta["delivered"]), (True, True, True))
        self.assertIn("[ERROR] Rollout runner: the executor was stopped at the 120 s time limit", self.adapter.trajectory(run_dir, obs_trunc=50_000))
        self.assertEqual(self.adapter.score(run_dir, "bugfix-slug-case")["n_passed"], 1)

    def test_opencode_bookkeeping_is_not_the_agents_change(self):
        def bookkeeping(cwd, env, lines):
            (cwd / ".opencode" / "package.json").write_text("{}")
            (cwd / ".opencode" / "package-lock.json").write_text("{}")
            (cwd / ".opencode" / "node_modules" / "x").mkdir(parents=True)
            (cwd / ".opencode" / "node_modules" / "x" / "index.js").write_text("")

        self.fake.extra = bookkeeping
        run_dir = self.run_one()
        workspace = self.adapter.workspace_for(run_dir)
        self.assertEqual(json.loads((run_dir / "meta.json").read_text())["bookkeeping_removed"], [".opencode/package.json", ".opencode/package-lock.json"])
        self.assertFalse((workspace / ".opencode" / "node_modules").exists())
        self.assertEqual((workspace / ".opencode" / ".gitignore").read_text(), bridge.OPENCODE_GITIGNORE)
        self.assertFalse(self.adapter.delivered(run_dir))
        self.assertEqual(bench_task.snapshot(workspace), json.loads((run_dir / "start.json").read_text()))

    def test_a_literal_provider_key_is_redacted_from_everything_served_as_evidence(self):
        def leak(cwd, env, lines):
            self.assertEqual(env["ANTHROPIC_API_KEY"], FAKE_KEY)
            lines.insert(
                1,
                event(
                    "tool_use",
                    {
                        "type": "tool",
                        "tool": "bash",
                        "state": {"status": "completed", "input": {"command": "env"}, "output": f"ANTHROPIC_API_KEY={env['ANTHROPIC_API_KEY']}"},
                    },
                ),
            )
            (cwd / "notes.txt").write_text(f"key: {env['ANTHROPIC_API_KEY']}\n")

        self.fake.extra = leak
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": FAKE_KEY}):
            run_dir = self.run_one()
            served = [
                (run_dir / "events.jsonl").read_text(),
                self.adapter.trajectory(run_dir, obs_trunc=50_000),
                self.adapter.deliverable_text(run_dir),
                json.dumps(self.adapter.deliverable_files(run_dir)),
                (run_dir / "meta.json").read_text(),
            ]
        self.assertFalse([text for text in served if FAKE_KEY in text])
        self.assertIn("[REDACTED:ANTHROPIC_API_KEY]", served[1])
        self.assertIn("[REDACTED:ANTHROPIC_API_KEY]", served[2])

    def test_a_task_that_expects_no_change_is_answered_by_the_final_message(self):
        run_dir = self.run_one(task_id="investigate-port-type")
        self.assertTrue(self.adapter.delivered(run_dir))
        self.assertEqual(self.adapter.deliverable_text(run_dir), "# Final message\n\nI read the code and did not change any file.\n")
        self.assertEqual(self.adapter.score(run_dir, "investigate-port-type")["n_passed"], 1)


class EnvironmentTests(BridgeCase):
    def test_executor_environment_keeps_one_key_and_nothing_else_that_looks_like_one(self):
        caller = {
            "PATH": "/usr/bin:/bin", "HOME": "/home/someone", "LANG": "C.UTF-8", "OLDPWD": "/home/someone/repo",
            "HTTPS_PROXY": "http://127.0.0.1:9", "NODE_EXTRA_CA_CERTS": "/etc/ca.pem", "BUN_TLS_EXTRA_DISTRUSTED_KEYS": "none",
            "ANTHROPIC_API_KEY": FAKE_KEY, "ANTHROPIC_BASE_URL": "https://api.anthropic.com",
            "ANTHROPIC_AUTH_TOKEN": "a" * 24, "OPENAI_API_KEY": "b" * 24, "GH_TOKEN": "c" * 24, "AWS_SECRET_ACCESS_KEY": "d" * 24,
            "MY_SERVICE_TOKEN": "e" * 24, "DB_PASSWORD": "f" * 24, "CLOUDSDK_AUTH_ACCESS_TOKEN": "g" * 24, "SSH_AUTH_SOCK": "/tmp/agent.sock",
            "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "http.extraheader", "GIT_CONFIG_VALUE_0": "AUTHORIZATION: basic " + "h" * 24,
            "OPENCODE_CONFIG_CONTENT": '{"model": "other/model"}', "OPENCODE_PERMISSION": '{"*": "allow"}',
        }  # fmt: skip
        workspace = self.root / "ws" / "repo"
        env, dropped = self.adapter.executor_env(MODEL, workspace, caller)
        self.assertEqual(env["ANTHROPIC_API_KEY"], FAKE_KEY)
        self.assertEqual(env["ANTHROPIC_BASE_URL"], "https://api.anthropic.com/v1")
        gone = ["ANTHROPIC_AUTH_TOKEN", "OPENAI_API_KEY", "GH_TOKEN", "AWS_SECRET_ACCESS_KEY", "MY_SERVICE_TOKEN", "DB_PASSWORD", "CLOUDSDK_AUTH_ACCESS_TOKEN",
                "SSH_AUTH_SOCK", "GIT_CONFIG_COUNT", "GIT_CONFIG_KEY_0", "GIT_CONFIG_VALUE_0", "OPENCODE_CONFIG_CONTENT"]  # fmt: skip
        for name in gone:
            self.assertNotIn(name, env)
            if len(caller[name]) >= 16:
                self.assertFalse([value for value in env.values() if caller[name] in value], name)
        self.assertEqual(dropped, sorted(gone + ["OPENCODE_PERMISSION"]))
        self.assertNotIn("OLDPWD", env)
        for name in ("PATH", "LANG", "HTTPS_PROXY", "NODE_EXTRA_CA_CERTS", "BUN_TLS_EXTRA_DISTRUSTED_KEYS"):
            self.assertEqual(env[name], caller[name])
        # Its own home and configuration, next to the workspace; file tools fenced to the workspace.
        self.assertEqual(env["HOME"], str(workspace.parent / "home"))
        for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME"):
            self.assertTrue(bridge.is_inside(env[name], workspace.parent / "home"), name)
        self.assertEqual(env["PWD"], str(workspace))
        self.assertEqual(json.loads(env["OPENCODE_PERMISSION"]), {"external_directory": {"*": "deny", str(workspace): "allow", f"{workspace}/**": "allow"}})
        self.assertEqual((env["OPENCODE_EXPERIMENTAL_OUTPUT_TOKEN_MAX"], env["OPENCODE_DISABLE_AUTOUPDATE"]), ("64000", "1"))
        # Without a model (the start-up check) no provider setting survives at all.
        bare, _ = self.adapter.executor_env("", workspace, caller)
        self.assertFalse([name for name in bare if "ANTHROPIC" in name])

    def test_base_url_and_improver_variant_for_the_pinned_opencode(self):
        self.assertEqual(bridge.opencode_base_url("https://api.anthropic.com"), "https://api.anthropic.com/v1")
        self.assertEqual(bridge.opencode_base_url("https://api.anthropic.com/"), "https://api.anthropic.com/v1")
        self.assertEqual(bridge.opencode_base_url("http://127.0.0.1:8787"), "http://127.0.0.1:8787/v1")
        for unchanged in ("https://api.anthropic.com/v1", "https://gateway.example/anthropic", "not a url"):
            self.assertEqual(bridge.opencode_base_url(unchanged), unchanged)
        # "high" is a thinking budget on the pinned OpenCode unless it knows the model as adaptive.
        self.assertEqual(bridge.default_improver_effort("anthropic/claude-sonnet-5-6"), "")
        self.assertEqual(bridge.default_improver_effort("anthropic/claude-fable-5-2"), "")
        self.assertEqual(bridge.default_improver_effort("anthropic/claude-opus-4-8"), "high")
        self.assertEqual(bridge.default_improver_effort("google-vertex/gemini-3-pro"), "high")
        self.assertEqual(self.adapter.spec.channels["proposer"].effort, "")
        self.assertEqual(self.adapter.spec.channels["selector"], self.adapter.spec.channels["proposer"])
        self.assertEqual(self.make_adapter(improver_effort="high").spec.channels["proposer"].effort, "high")

    def test_models_default_to_the_environment(self):
        with mock.patch.dict(os.environ, {"HARNESS2_SOLVER_MODEL": "anthropic/claude-haiku-5-5", "HARNESS2_IMPROVER_MODEL": "anthropic/claude-opus-5-6"}):
            adapter = self.make_adapter(solver_model=None)
        self.assertEqual((adapter.solver_model, adapter.improver_model), ("anthropic/claude-haiku-5-5", "anthropic/claude-opus-5-6"))
        self.assertEqual(self.adapter.improver_model, MODEL)
        with mock.patch.dict(os.environ, clear=False), mock.patch.object(config, "SOLVER_MODEL_OC", ""):
            os.environ.pop("HARNESS2_SOLVER_MODEL", None)
            with self.assertRaises(ValueError):
                self.run_one(adapter=self.make_adapter(solver_model=None))

    def test_runs_directory_inside_the_repository_is_refused(self):
        with self.assertRaises(ValueError):
            bridge.BenchTaskAdapter(REPO / "bench" / "runs", tasks_dir=self.suite.tasks_dir)
        said = io.StringIO()
        with contextlib.redirect_stderr(said):
            self.assertEqual(driver.main(["--runs-dir", str(REPO / "runs"), "--dry-run"]), 1)
        self.assertIn("is inside the repository", said.getvalue())
        self.assertIn("must never be committed", said.getvalue())

    def test_launch_closes_stdin_and_ends_the_whole_process_group(self):
        script = write(
            self.root / "bin" / "stub",
            '#!/bin/sh\nprintf \'{"type":"text","stdin":"%s"}\\n\' "$(cat)"\nsleep 300 &\necho $! > "$1"\nif [ "$2" = hang ]; then sleep 300; fi\nexit 3\n',
        )
        script.chmod(0o755)

        def gone(pid_file: Path) -> bool:
            pid = int(pid_file.read_text())
            for _ in range(100):
                try:
                    os.kill(pid, 0)
                except ProcessLookupError:
                    return True
                if Path(f"/proc/{pid}/stat").is_file() and Path(f"/proc/{pid}/stat").read_text().split()[2] == "Z":
                    return True
                time.sleep(0.05)
            return False

        launch = REAL_LAUNCH
        out, err = self.root / "out.txt", self.root / "err.txt"
        # A normal exit: the status comes back, standard input was empty, and the background child is gone.
        result = launch([str(script), str(self.root / "pid1"), "exit"], cwd=self.root, env=dict(os.environ), stdout_path=out, stderr_path=err, timeout=30)
        self.assertEqual((result.exit_code, result.timed_out), (3, False))
        self.assertEqual(json.loads(out.read_text()), {"type": "text", "stdin": ""})
        self.assertTrue(gone(self.root / "pid1"))
        # A hang: stopped at the limit, with everything it started.
        started = time.monotonic()
        result = launch(
            [str(script), str(self.root / "pid2"), "hang"], cwd=self.root, env=dict(os.environ), stdout_path=out, stderr_path=err, timeout=1, grace=1
        )
        self.assertEqual((result.exit_code, result.timed_out), (None, True))
        self.assertLess(time.monotonic() - started, 15)
        self.assertTrue(gone(self.root / "pid2"))


class HarnessTests(BridgeCase):
    def test_source_harness_is_frozen_split_and_validated(self):
        found = self.adapter.read_source_harness()
        self.assertTrue(found["is_tree"])
        self.assertEqual((found["extras"], found["ignored"]), (["skills/repro-first/references/checklist.md"], ["policy.toml"]))
        self.assertEqual(self.adapter.harness_problems(found["tree"]), [])
        base = self.adapter.base_harness()
        self.assertFalse(bridge.is_inside(base, self.suite.harness))
        self.assertEqual(sorted(HT.read_tree(self.adapter.substrate.surface(), base)), sorted(found["tree"]))
        self.assertFalse((base / "policy.toml").exists() or list(base.rglob("checklist.md")))
        # Editing the source afterwards does not move the base under a running sweep...
        (self.suite.harness / "systemprompt.md").write_text("changed while the sweep runs\n")
        self.assertIn("careful engineer", (self.adapter.base_harness() / "systemprompt.md").read_text())
        # ...and a new adapter sees a new starting harness, and a rollout of the old one is not reused.
        run_dir = self.run_one()
        later = self.make_adapter()
        self.assertNotEqual(later.read_source_harness()["digest"], found["digest"])
        self.run_one(adapter=later)
        self.assertEqual(len(self.fake.calls), 2)
        self.assertIn("changed while the sweep runs", (later.workspace_for(run_dir) / "AGENTS.md").read_text())

    def test_a_missing_harness_is_an_error_not_a_silent_empty_one(self):
        adapter = self.make_adapter(harness_dir=self.root / "no-such-harness")
        with self.assertRaises(FileNotFoundError):
            adapter.base_harness()
        self.assertTrue([p for p in adapter.preflight() if "not an OpenCode harness tree" in p])
        # An empty always-on file is the explicit way to start from nothing.
        write(self.root / "empty" / "systemprompt.md", "")
        empty = self.make_adapter(harness_dir=self.root / "empty")
        run_dir = self.run_one(adapter=empty)
        self.assertEqual(json.loads((run_dir / "installed.json").read_text()), [])

    def test_validate_tree_names_what_cannot_be_installed(self):
        tree = dict(self.adapter.read_source_harness()["tree"])
        self.adapter.validate_tree(tree)
        bad = {
            **tree,
            "scripts/_private.py": "print(1)\n",
            "scripts/grade.py": "print(1)\n",
            "scripts/slug.py": "print(1)\n",
            "systemprompt.md": tree["systemprompt.md"] + "\nToday is {{ date }} and the client is {{ client_name }}.\n",
            "skills/solution/SKILL.md": "---\nname: solution\ndescription: x\n---\n",
            "sub_agents/build/AGENT.md": "---\nmode: subagent\ndescription: x\n---\n",
        }
        with self.assertRaises(ValueError) as rejected:
            self.adapter.validate_tree(bad)
        message = str(rejected.exception)
        for expected in (
            "scripts/_private.py would not be installed",
            "{{ client_name }}",
            "skills/solution/SKILL.md: the name `solution` is reserved",
            "sub_agents/build: `build` is one of the executor's own agents",
            "scripts/grade.py: the name `grade.py` is reserved",
        ):
            self.assertIn(expected, message)
        self.assertNotIn("{{ date }}", message)
        self.assertNotIn("scripts/slug.py", message)
        # harness_problems() lists these five after what Harness²'s own validation finds (the untriggered skill).
        problems = self.adapter.harness_problems(bad)
        self.assertEqual(len(problems), 6, problems)
        self.assertIn("skill 'solution' is never named in the always-on text", problems[0])
        # Text Harness² refuses to serve as evidence would fail every stage, so it is reported up front too.
        self.assertIn("grader-verdict marker", self.adapter.harness_problems({**tree, "scripts/report.py": 'print({"pass_rate": 1})\n'})[0])
        # A script that would overwrite a file of a repository the agent works in.
        write(self.adapter.task("bugfix-slug-case").workspace_template / "scripts" / "slug.py", "print('the repository own script')\n")
        with self.assertRaises(ValueError) as rejected:
            self.adapter.validate_tree({**tree, "scripts/slug.py": "print(1)\n"})
        self.assertIn("scripts/slug.py cannot be installed", str(rejected.exception))

    def test_a_repository_with_its_own_agents_file_keeps_it(self):
        task = self.adapter.task("bugfix-slug-case")
        write(task.workspace_template / "AGENTS.md", "This repository's own rules.\n")
        files = self.adapter.render_overlay(self.adapter.base_harness(), task, self.root / "overlay")
        text = (self.root / "overlay" / "AGENTS.md").read_text()
        self.assertTrue(text.startswith("This repository's own rules.\n\nYou are a careful engineer"))
        self.assertIn("AGENTS.md", files)
        write(task.workspace_template / "scripts" / "check_change.py", "print('theirs')\n")
        with self.assertRaises(ValueError) as clash:
            self.adapter.render_overlay(self.adapter.base_harness(), task, self.root / "overlay2")
        self.assertIn("scripts/check_change.py", str(clash.exception))

    def test_spec_tells_the_improver_about_the_work_and_hides_the_hidden_half(self):
        spec = self.adapter.spec
        self.assertEqual((spec.name, spec.install_mode, spec.allow_subagents, self.adapter.substrate.name), ("bench", "workspace_agents_md", True, "oc"))
        self.assertEqual(set(spec.channels), {"proposer", "selector"})
        self.assertEqual((spec.channels["proposer"].kind, spec.channels["proposer"].model), ("opencode", MODEL))
        self.assertGreaterEqual(spec.obs_trunc, 10_000)
        for hidden in ("grader/grade.py", "x/grader/hidden_tests/test_hidden_slug.py", "solution/textutil/slug.py", "source/task.toml", "a/_hidden_tests/t.py"):
            write(self.root / "leak" / hidden, "x")
            with self.assertRaises(ValueError, msg=hidden):
                h2_context.assert_no_leak_paths(self.root / "leak", spec.leak_globs)
            shutil.rmtree(self.root / "leak")
        for fine in (
            "harness/skills/repro-first/SKILL.md",
            "deliverables/base1/CHANGES.diff.txt",
            "deliverables/base1/textutil__slug.py.txt",
            "library/harnesses/bugfix-slug-case/EXPERIENCE.md",
        ):
            write(self.root / "fine" / fine, "x")
        h2_context.assert_no_leak_paths(self.root / "fine", spec.leak_globs)


class DriverTests(BridgeCase):
    def setUp(self) -> None:
        super().setUp()
        stub = write(self.root / "bin" / "opencode", "#!/bin/sh\necho 9.9.9-test\n")
        stub.chmod(0o755)
        environment = mock.patch.dict(
            os.environ, {"PATH": f"{stub.parent}{os.pathsep}{os.environ.get('PATH', '')}", "ANTHROPIC_API_KEY": FAKE_KEY, "MY_SERVICE_TOKEN": "t" * 24}
        )
        environment.start()
        self.addCleanup(environment.stop)
        self.args = [
            "--runs-dir",
            str(self.root / "runs"),
            "--harness-dir",
            str(self.suite.harness),
            "--tasks-dir",
            str(self.suite.tasks_dir),
            "--solver-model",
            MODEL,
        ]

    def run_driver(self, *more: str) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = driver.main([*self.args, *more])
        return code, out.getvalue()

    def test_dry_run_prints_the_plan_and_starts_nothing(self):
        with mock.patch.object(driver, "pinned_improver_problems", return_value=["OpenCode's dependencies are not installed"]):
            code, text = self.run_driver("--dry-run", "--tasks", "bugfix", "--max-tasks", "1")
        self.assertEqual(code, 0, text)
        self.assertIn("PLAN ONLY, nothing is started", text)
        self.assertIn("bugfix-interval-merge", text)
        self.assertNotIn("bugfix-slug-case", text)
        self.assertIn("Per task: 4 rollouts (4k) and 4 improver sessions", text)
        self.assertIn("rollouts   base1, inv1, dom1, agg1", text)
        self.assertIn("sessions   inv1, dom1, agg1, experience.agg1", text)
        self.assertIn("Total: 1 task(s) -> 4 rollouts, 4 improver sessions.", text)
        self.assertIn("IGNORED, not installed in any rollout (outside this install layout): policy.toml", text)
        self.assertIn("ANTHROPIC_API_KEY: set", text)
        self.assertIn("MY_SERVICE_TOKEN", text)
        self.assertIn("- improver: OpenCode's dependencies are not installed", text)
        self.assertNotIn(FAKE_KEY, text)
        self.assertEqual(self.fake.calls, [])
        self.assertFalse((self.root / "runs").exists(), "a dry run must not write anything")
        # k=2 is where the selector session appears: 3k+2.
        code, text = self.run_driver("--dry-run", "--k", "2", "--mode", "sequential", "--tasks", "bugfix-slug-case")
        self.assertIn("Per task: 8 rollouts (4k) and 8 improver sessions", text)
        self.assertIn("select.seq2, experience.seq2", text)

    def test_unknown_task_and_missing_setup_stop_before_anything_runs(self):
        code, text = self.run_driver("--dry-run", "--tasks", "no-such-task")
        self.assertEqual(code, 1)
        self.assertIn("--tasks names nothing", text)
        with mock.patch.object(driver, "pinned_improver_problems", return_value=["the pinned OpenCode does not start from source: x"]):
            code, text = self.run_driver("--tasks", "bugfix-slug-case")
        self.assertEqual(code, 1)
        self.assertIn("setup incomplete; nothing has run yet", text)
        self.assertEqual(self.fake.calls, [])
        # An executor that does not load the harness stops the run too, and a run that never started
        # does not claim the runs directory for its settings.
        broken = {"ok": False, "seconds": 0.1, "problems": ["OpenCode did not load the skill(s) repro-first"], "skills": [], "agents": [], "plugins": []}
        with (
            mock.patch.object(driver, "pinned_improver_problems", return_value=[]),
            mock.patch.object(bridge.BenchTaskAdapter, "check_executor", return_value=broken),
        ):
            code, text = self.run_driver("--tasks", "bugfix-slug-case")
        self.assertEqual(code, 1)
        self.assertIn("OpenCode did not load the skill(s) repro-first", text)
        self.assertIn("the executor does not start cleanly with the starting harness; nothing has been spent", text)
        self.assertEqual(self.fake.calls, [])
        self.assertFalse(list((self.root / "runs").rglob("config.json")))

    def test_a_real_run_with_fakes_compares_base_and_adopted_and_guards_the_experiment(self):
        check = {"ok": True, "seconds": 0.1, "problems": [], "skills": ["repro-first"], "agents": ["scout"], "plugins": []}
        with (
            mock.patch.object(driver, "pinned_improver_problems", return_value=[]),
            mock.patch.object(driver, "Proposer", ScriptedProposer),
            mock.patch.object(driver, "_detach_stdin"),
            mock.patch.object(bridge.BenchTaskAdapter, "check_executor", return_value=check),
        ):
            code, text = self.run_driver("--tasks", "bugfix-slug-case", "investigate")
            self.assertEqual(code, 0, text)
            # The driver cleaned its own environment before starting sessions.
            self.assertNotIn("MY_SERVICE_TOKEN", os.environ)
            self.assertEqual(os.environ["OPENCODE_DISABLE_CLAUDE_CODE"], "1")
            self.assertTrue(bridge.is_inside(os.environ["XDG_CONFIG_HOME"], self.root / "runs"))
            self.assertEqual(os.environ["ANTHROPIC_API_KEY"], FAKE_KEY)
            # The same command again resumes; different settings in the same directory are refused.
            code_again, text_again = self.run_driver("--tasks", "bugfix-slug-case", "investigate")
            code_other, text_other = self.run_driver("--tasks", "bugfix-slug-case", "investigate", "--timeout", "30")
        self.assertEqual(len(self.fake.calls), 8)
        self.assertIn("base1 (starting harness)     fail  tests=0", text)
        self.assertIn("agg1 (adopted harness)       PASS  tests=1", text)
        self.assertIn("verdict: improved", text)
        self.assertIn("verdict: same (pass)", text)
        self.assertIn("modified systemprompt.md", text)
        self.assertIn("At k=1 the composed harness is adopted without being compared to the base run", text)
        self.assertIn("sweep bench-oc-agg1: 2 task(s) ok, 0 failed", text)
        self.assertNotIn(FAKE_KEY, text)
        state = self.root / "runs" / "bench"
        adopted = state / "adapt" / "bench-oc-agg1" / "bugfix-slug-case" / "harnesses" / "agg1"
        self.assertIn(str(adopted), text)
        self.assertIn(MARKER, (adopted / "systemprompt.md").read_text())
        lesson = state / "library" / "bench" / "k1-oc" / "agg" / "bugfix" / "harnesses" / "bugfix-slug-case" / "EXPERIENCE.md"
        self.assertIn(str(lesson), text)
        self.assertIn("Reproduce it with a failing test before editing.", lesson.read_text())
        rows = json.loads(min((state / "reports").glob("*.json")).read_text())
        self.assertEqual([(r["task"], r["verdict"]) for r in rows], [("bugfix-slug-case", "improved"), ("investigate-port-type", "same (pass)")])
        self.assertEqual(rows[0]["cost_usd"]["rollouts"], 0.05)
        self.assertEqual((code_again, len(self.fake.calls)), (0, 8), text_again)
        self.assertIn("2 task(s) ok, 0 failed", text_again)
        self.assertEqual(code_other, 1)
        self.assertIn("already holds a different experiment (differs in: timeout)", text_other)

    def test_installed_runtime_stand_in_runs_harness2s_own_proposer_through_the_binary_on_path(self):
        recorder = self.root / "seen.json"
        stub = write(
            self.root / "bin" / "opencode",
            f"#!{sys.executable}\n"
            + textwrap.dedent(
                f"""
                import json, os, sys
                args = sys.argv[1:]
                where = args[args.index("--dir") + 1]
                seen = {{"argv": args, "stdin": sys.stdin.read(), "cwd": os.getcwd(), "has_key": "ANTHROPIC_API_KEY" in os.environ, "leaked": "MY_SERVICE_TOKEN" in os.environ,
                        "config_home": os.environ.get("XDG_CONFIG_HOME", ""), "no_host_skills": os.environ.get("OPENCODE_DISABLE_CLAUDE_CODE", "")}}
                json.dump(seen, open({str(recorder)!r}, "w"))
                with open(os.path.join(where, "context", "harness", "systemprompt.md"), "a") as fh:
                    fh.write("edited by the session\\n")
                with open(os.path.join(where, "output", "answer.md"), "w") as fh:
                    fh.write("<notes>done</notes>")
                print(json.dumps({{"type": "text", "part": {{"type": "text", "text": "done"}}}}))
                print(json.dumps({{"type": "step_finish", "part": {{"type": "step-finish", "cost": 0.5}}}}))
                """
            ),
        )
        stub.chmod(0o755)
        for name in ("BUN", "OPENCODE_DIR"):
            self.addCleanup(setattr, config, name, getattr(config, name))
        context = self.root / "evidence"
        write(context / "harness" / "systemprompt.md", "base\n")
        proposer = Proposer(self.make_adapter(improver_effort="high").spec.channels["proposer"], audit_dir=self.root / "audit")
        # What the driver does before a sweep, then one session of Harness²'s unmodified Proposer.
        with mock.patch.object(driver, "_detach_stdin"):
            driver.prepare_process(self.adapter)
        self.assertEqual(driver.use_installed_improver(self.adapter), str(stub))
        reply = proposer.call("Improve the harness.", context, "inv1.a1", harvest="context/harness")
        seen = json.loads(recorder.read_text())
        self.assertEqual(seen["argv"][0], "run")
        self.assertEqual(seen["argv"][2:], ["--dir", seen["cwd"], "--model", MODEL, "--format", "json", "--variant", "high"])
        self.assertEqual((seen["stdin"], seen["has_key"], seen["leaked"], seen["no_host_skills"]), ("", True, False, "1"))
        self.assertTrue(bridge.is_inside(seen["config_home"], self.root / "runs"))
        self.assertEqual((reply.text, reply.cost_usd), ("<notes>done</notes>", 0.5))
        self.assertEqual((reply.workspace / "systemprompt.md").read_text(), "base\nedited by the session\n")


def _leaky(original):
    """An adapter that serves the whole task directory as source material and declares nothing hidden."""

    def init(self, *args, **kwargs):
        original(self, *args, **kwargs)
        self.spec = dataclasses.replace(self.spec, leak_globs=())
        self.task_files = lambda task_id: self.task(task_id).root

    return init


@unittest.skipUnless(os.environ.get("H2BRIDGE_MUTATIONS") == "1", "set H2BRIDGE_MUTATIONS=1 to check that the tests above notice a broken adapter")
class MutationTests(unittest.TestCase):
    """Each case breaks one behaviour of the adapter; the named test has to fail. Slow, so opt-in."""

    A = bridge.BenchTaskAdapter
    CASES = (
        ("task directory served as source material", "SchedulerTests.test_nothing_from_grader_or_solution_reaches_an_improver", lambda A: mock.patch.object(A, "__init__", _leaky(A.__init__))),
        ("a hidden path no longer refused", "HarnessTests.test_spec_tells_the_improver_about_the_work_and_hides_the_hidden_half", lambda A: mock.patch.object(bridge, "LEAK_GLOBS", ("grader/*",))),
        ("harness files not recorded as installed", "RolloutTests.test_harness_is_installed_before_the_snapshot_and_is_not_the_agents_change", lambda A: mock.patch.object(A, "render_overlay", lambda self, h, t, d: (write(Path(d) / "x.keep", ""), [])[1])),
        ("OpenCode's bookkeeping left in the workspace", "RolloutTests.test_opencode_bookkeeping_is_not_the_agents_change", lambda A: mock.patch.object(A, "_remove_bookkeeping", staticmethod(lambda workspace, start: []))),
        ("no redaction", "RolloutTests.test_a_literal_provider_key_is_redacted_from_everything_served_as_evidence", lambda A: mock.patch.object(A, "_redact", staticmethod(lambda text, secrets: text))),
        ("rollouts never reused", "SchedulerTests.test_k1_costs_4_rollouts_and_4_sessions_per_task_and_resumes_for_free", lambda A: mock.patch.object(A, "_reuse_problem", lambda self, *a: "forced")),
        ("score always passes", "SchedulerTests.test_score_is_the_bench_grade_of_the_run", lambda A: mock.patch.object(bridge, "_number", lambda value: 1.0)),
        ("score allowed during refinement", "SchedulerTests.test_score_is_refused_while_refining", lambda A: mock.patch.object(A, "refining", lambda self: contextlib.nullcontext())),
        ("a run without model output kept", "RolloutTests.test_a_run_without_model_output_is_not_kept", lambda A: mock.patch.object(A, "_finish_stream", lambda self, raw, stream, secrets, note: (Path(stream).write_text(""), {"tokens": {}, "cost_usd": 0.0, "steps": 0, "tool_calls": 0, "productive": True, "errors": []})[1])),
        ("credential-looking names kept", "EnvironmentTests.test_executor_environment_keeps_one_key_and_nothing_else_that_looks_like_one", lambda A: mock.patch.object(bridge, "sensitive_env_names", lambda env, keep=(): [])),
        ("process group not ended", "EnvironmentTests.test_launch_closes_stdin_and_ends_the_whole_process_group", lambda A: mock.patch.object(bridge, "_stop_group", lambda proc, grace: (proc.kill(), proc.wait()))),
        ("task and stage visible in the agent's paths", "RolloutTests.test_harness_is_installed_before_the_snapshot_and_is_not_the_agents_change", lambda A: mock.patch.object(A, "workspace_for", lambda self, run_dir: Path(run_dir) / "ws" / "repo")),
        ("a selector session planned at k=1", "SchedulerTests.test_k1_costs_4_rollouts_and_4_sessions_per_task_and_resumes_for_free", lambda A: mock.patch.object(driver, "labels", lambda mode, k: (["base1", "inv1", "dom1", "agg1"], ["inv1", "dom1", "agg1", "select.agg1", "experience.agg1"]))),
    )  # fmt: skip

    def test_every_broken_adapter_is_caught(self):
        missed = []
        for what, test_id, breakage in self.CASES:
            sink = io.StringIO()
            with breakage(self.A), contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
                result = unittest.TextTestRunner(stream=sink, verbosity=0).run(unittest.defaultTestLoader.loadTestsFromName(f"{__name__}.{test_id}"))
            if result.wasSuccessful():
                missed.append(what)
        self.assertEqual(missed, [])


if __name__ == "__main__":
    unittest.main()

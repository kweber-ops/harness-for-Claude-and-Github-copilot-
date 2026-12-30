"""Benchmark for agent harnesses: small tasks, end-state graders, one runner for every harness.

Layout
------
bench/tasks/<id>/      one task: what the agent sees, how it is graded, a reference solution
bench/task.py          load a task, build a fresh workspace, snapshot it, grade it
bench/grading.py       helpers graders share (copy, diff against the snapshot, run hidden tests)
bench/selfcheck.py     free checks that the suite itself is sound (no model calls)
"""

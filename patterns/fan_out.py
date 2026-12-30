"""Fan-out and fan-in, with the split decided by code.

    uv run python patterns/fan_out.py path/to/project "What does each module do, and how do they depend on each other?"

Shape:      code splits the work  ->  N workers at once, each with a narrow task and an empty
            context  ->  one final call that reads only the workers' reports

Use it when the pieces are known before the model runs (one per file, per directory, per ticket)
and do not depend on each other. The split, the number of workers and what happens to a failed
worker are ordinary code, so they are the same on every run. The price: every worker pays for its
own context, so total tokens grow with the number of pieces even though the wall-clock time does
not.
"""

from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sdk_harness import HarnessConfig, run_agent  # noqa: E402

project = Path(sys.argv[1]).resolve()
question = sys.argv[2]

# 1. Fan out: code decides the pieces. Here: one worker per top-level Python package or file.
pieces = sorted(p for p in project.iterdir() if (p.is_dir() and any(p.glob("*.py"))) or p.suffix == ".py")[:8]
worker_cfg = HarnessConfig(workspace=project, permission_mode="readonly", subagent_depth=0, effort="low", max_iterations=30)


def work(piece: Path):
    task = f"Look only at `{piece.name}` in this project. With that part in mind, answer: {question}\nReply in at most six sentences and name the files you relied on."
    return piece.name, run_agent(task, worker_cfg)


with ThreadPoolExecutor(max_workers=4) as pool:
    reports = list(pool.map(work, pieces))

# 2. A worker that did not finish is reported as such, not silently dropped or treated as an answer.
notes = "\n\n".join(f"## {name}\n{r.text if r.status == 'completed' else f'[no report: this worker ended as {r.status}]'}" for name, r in reports)

# 3. Fan in: one call that sees the reports, not the files.
final = run_agent(f"Colleagues each read one part of a project and reported back. Using only their reports, answer: {question}\n\n{notes}", HarnessConfig(workspace=project, permission_mode="readonly", subagent_depth=0))
print(final.text)

runs = [r for _, r in reports] + [final]
cost = sum(r.usage.cost_usd(worker_cfg.model) or 0 for r in runs)
print(f"\n[{len(pieces)} workers + 1 synthesis, {sum(r.model_calls for r in runs)} model calls, ${cost:.3f}]", file=sys.stderr)

"""One lead with a team, with the split decided by the model.

    uv run python patterns/lead_and_team.py path/to/project "How does a request get from the CLI to the database?"

Shape:      one lead agent  ->  delegates pieces to named colleagues (each in a fresh context)
            ->  reads their reports  ->  may send a draft to a checker  ->  answers

The team is a harness directory (patterns/team/): a system prompt for the lead and one AGENT.md
per colleague. Nothing in this file orchestrates anything; the lead decides what to hand out, and
several delegate calls in one reply run at the same time. Use it when the right split depends on
what the lead finds. The price: you cannot know in advance how many colleagues run or what a run
costs, and the lead's brief to a colleague is the only context that colleague gets.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sdk_harness import HarnessConfig, run_agent  # noqa: E402
from sdk_harness.trace import Trace  # noqa: E402

project = Path(sys.argv[1]).resolve()
cfg = HarnessConfig(workspace=project, harness_dir=Path(__file__).parent / "team", permission_mode="readonly", subagent_depth=1)

trace = Trace()  # kept in memory; pass a path to write it to a file
result = run_agent(sys.argv[2], cfg, trace=trace)
print(result.text)

cost = result.usage.cost_usd(cfg.model)
print(f"\n[{result.status}: the lead started {result.subagent_runs} colleague(s), {result.model_calls} model calls in total, {'cost unknown' if cost is None else f'${cost:.3f}'}]", file=sys.stderr)

"""A mix: fan out several attempts at the same task, then let a separate judge choose.

    uv run python patterns/attempts_and_judge.py path/to/project "Explain the riskiest part of this code and why." 3

Shape:      the same task, N times, independently  ->  a judge that sees the task and the
            answers, without knowing which attempt wrote which  ->  the chosen answer

This is the selection step Google Research's Harness² uses (run several candidates, pick one
blind), in its smallest form. Use it when one attempt is often good but not reliably, and an
answer can be judged more easily than it can be produced. Two things make it honest: the attempts
do not see each other, and the judge gets them shuffled and unlabelled, because a judge that
knows the order prefers the first. The price: N times the cost, plus the judge.
"""

from __future__ import annotations

import random
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sdk_harness import HarnessConfig, run_agent  # noqa: E402

project, task = Path(sys.argv[1]).resolve(), sys.argv[2]
n = int(sys.argv[3]) if len(sys.argv) > 3 else 3
cfg = HarnessConfig(workspace=project, permission_mode="readonly", subagent_depth=0)

with ThreadPoolExecutor(max_workers=n) as pool:
    attempts = [r for r in pool.map(lambda _: run_agent(task, cfg), range(n)) if r.status == "completed"]
if not attempts:
    sys.exit("no attempt finished")

order = list(range(len(attempts)))
random.shuffle(order)
candidates = "\n\n".join(f"### Candidate {label}\n{attempts[i].text}" for label, i in zip("ABCDEFGH", order))
judge = run_agent(
    f"Several people answered the same task independently. Check their answers against the project where they disagree, then choose the one that is most correct and most useful.\n\nTask: {task}\n\n{candidates}\n\nEnd your reply with a line of the form `CHOICE: <letter>`.",
    cfg,
)
letter = judge.text.rsplit("CHOICE:", 1)[-1].strip()[:1].upper() if "CHOICE:" in judge.text else ""
chosen = attempts[order["ABCDEFGH".index(letter)]] if letter and letter in "ABCDEFGH"[: len(order)] else attempts[0]
print(chosen.text)

runs = attempts + [judge]
print(f"\n[{len(attempts)} attempts, judge chose {letter or 'nothing readable, so the first attempt is shown'}; ${sum(r.usage.cost_usd(cfg.model) or 0 for r in runs):.3f}]", file=sys.stderr)

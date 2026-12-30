"""Command line: python -m sdk_harness run "task" --workspace path/to/project

Credentials come from the environment the way the SDK resolves them (ANTHROPIC_API_KEY, or a
profile from `ant auth login`); this program never reads or stores a key itself.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .config import EFFORT_LEVELS, HarnessConfig
from .loop import run_agent
from .providers import PROVIDERS
from .trace import Trace


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="sdk_harness", description="A small, readable agent harness on the Anthropic Python SDK.")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="run one task")
    run.add_argument("task", nargs="?", help="the task text; omit or pass - to read it from standard input")
    run.add_argument("--task-file", type=Path, help="read the task text from a file")
    run.add_argument("--workspace", type=Path, default=Path.cwd(), help="project directory the agent works in (default: current directory)")
    run.add_argument("--harness-dir", type=Path, help="directory with the harness components; omit for the bare loop")
    run.add_argument("--model", default=HarnessConfig.model)
    run.add_argument("--effort", default=HarnessConfig.effort, choices=EFFORT_LEVELS)
    run.add_argument("--provider", default=HarnessConfig.provider, choices=PROVIDERS)
    run.add_argument("--max-iterations", type=int, default=HarnessConfig.max_iterations, help="backstop on model calls; reaching it is recorded as 'capped'")
    run.add_argument("--wall-clock", type=float, default=HarnessConfig.wall_clock_s, metavar="SECONDS")
    run.add_argument("--bash-timeout", type=float, default=HarnessConfig.bash_timeout_s, metavar="SECONDS")
    run.add_argument("--permission-mode", default=HarnessConfig.permission_mode, choices=("workspace", "readonly", "ask"))
    run.add_argument("--interactive", action="store_true", help="a person is present: with --permission-mode ask, approve each write and command")
    run.add_argument("--no-subagents", action="store_true", help="do not offer the delegate tool")
    run.add_argument("--no-fallback", action="store_true", help="let a refusal through instead of re-running it on a fallback model")
    run.add_argument("--no-cache", action="store_true", help="switch prompt caching off (to see what it saves)")
    run.add_argument("--compaction", action="store_true", help="let the API summarize old context in very long runs (beta)")
    run.add_argument("--trace", type=Path, help="write every model call, tool call and result to this JSONL file")
    run.add_argument("--json", action="store_true", help="print the result as one JSON object")
    return parser


def _ask(what: str) -> bool:
    answer = input(f"\nAllow? {what}\n[y/N] ").strip().lower()
    return answer in ("y", "yes")


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.task_file:
        task = args.task_file.read_text(encoding="utf-8")
    elif args.task in (None, "-"):
        task = sys.stdin.read()
    else:
        task = args.task
    if not task.strip():
        print("error: the task is empty", file=sys.stderr)
        return 2

    cfg = HarnessConfig(
        workspace=args.workspace,
        harness_dir=args.harness_dir,
        model=args.model,
        effort=args.effort,
        provider=args.provider,
        max_iterations=args.max_iterations,
        wall_clock_s=args.wall_clock,
        bash_timeout_s=args.bash_timeout,
        permission_mode=args.permission_mode,
        unattended=not args.interactive,
        subagent_depth=0 if args.no_subagents else HarnessConfig.subagent_depth,
        refusal_fallback="off" if args.no_fallback else "default",
        cache=not args.no_cache,
        compaction=args.compaction,
    )
    if not cfg.workspace.is_dir():
        print(f"error: workspace {cfg.workspace} is not a directory", file=sys.stderr)
        return 2

    trace = Trace(args.trace)
    try:
        result = run_agent(task, cfg, trace=trace, approver=_ask if args.interactive else None)
    finally:
        trace.close()

    summary = result.to_dict(cfg)
    if args.json:
        print(json.dumps(summary, ensure_ascii=False))
    else:
        if result.text:
            print(result.text)
        cost = summary["cost_usd"]
        print(
            f"\n[{result.status}] {result.model_calls} model calls, {result.tool_calls} tool calls, "
            f"{result.usage.total_input_tokens} input tokens ({result.usage.cache_read_input_tokens} from cache), "
            f"{result.usage.output_tokens} output tokens, "
            f"{'cost not priced' if cost is None else f'${cost:.4f}'}, {result.duration_s:.1f}s"
            + (f"\n{result.error}" if result.error else ""),
            file=sys.stderr,
        )
    return 0 if result.status == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())

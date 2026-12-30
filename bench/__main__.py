"""python -m bench <command>

    selfcheck   prove the task suite is sound (free: no model is called)
    run         run tasks through one harness, stock ("baseline") or with the harness tree ("v1", "v2", ...)
    report      summarise the result files
    wiring      check that each harness really loads the harness tree and that the guard fires
    overhead    measure what each harness sends before it has done anything

`run`, `wiring` and `overhead` call the Claude API and cost money. They read the key from
ANTHROPIC_API_KEY and hand the harness a placeholder; see bench/wiretap.py.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .adapters import ADAPTERS, REPO

DEFAULT_MODEL = "claude-sonnet-5-6"
DEFAULT_EFFORT = "medium"


def _harness_list(value: str) -> list[str]:
    names = list(ADAPTERS) if value == "all" else [n.strip() for n in value.split(",") if n.strip()]
    unknown = [n for n in names if n not in ADAPTERS]
    if unknown:
        raise argparse.ArgumentTypeError(f"unknown harness {unknown}; choose from {', '.join(ADAPTERS)} or 'all'")
    return names


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m bench", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser("selfcheck", help="prove the task suite is sound (free)")
    check.add_argument("only", nargs="*", help="task ids or tags (default: all)")

    def common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--model", default=DEFAULT_MODEL)
        p.add_argument("--effort", default=DEFAULT_EFFORT, help="sent identically to every harness (default: medium)")
        p.add_argument("--harness-dir", type=Path, default=REPO / "harness", help="the harness tree to install (default: harness/)")
        p.add_argument("--keep", action="store_true", help="keep each trial's scratch directory (workspace, raw output, request bodies)")

    run = sub.add_parser("run", help="run tasks through one harness")
    run.add_argument("--harness", required=True, type=_harness_list, help=f"{', '.join(ADAPTERS)}, a comma-separated list, or all")
    run.add_argument("--variant", default="baseline", help="baseline = the harness as shipped; v1, v2, ... = with the harness tree installed")
    run.add_argument("--tasks", nargs="*", help="task ids or tags (default: all)")
    run.add_argument("--reps", type=int, default=1, help="repetitions per task (default 1)")
    run.add_argument("--jobs", type=int, default=2, help="trials running at once (default 2)")
    run.add_argument("--timeout", type=float, default=0, help="seconds per trial (default: each task's own limit)")
    run.add_argument("--out", type=Path, default=REPO / "bench" / "runs")
    run.add_argument("--tasks-dir", type=Path, help="a directory of tasks other than bench/tasks")
    run.add_argument("--upstream", default="https://api.anthropic.com", help="the Claude API, or a gateway that speaks it")
    run.add_argument("--capture-wire", action="store_true", help="with --keep: save every request body (they can hold file contents; keep them local)")
    common(run)

    report = sub.add_parser("report", help="summarise the result files")
    report.add_argument("--out", type=Path, default=REPO / "bench" / "runs")
    report.add_argument("--markdown", action="store_true")

    for name, text in (("wiring", "check that each harness loads the harness tree and that the guard fires"), ("overhead", "measure the first request of each harness, stock and with the tree")):
        probe = sub.add_parser(name, help=text)
        probe.add_argument("--harness", default="all", type=_harness_list)
        probe.add_argument("--json", type=Path, help="also write the observations to this file")
        common(probe)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "selfcheck":
        from . import selfcheck

        return selfcheck.main(args.only)
    if args.command == "report":
        from .report import render

        print(render(args.out, args.markdown))
        return 0
    if args.command == "run":
        from .run import run

        status = 0
        for harness in args.harness:
            status |= run(
                harness, args.variant, tasks=args.tasks or None, reps=args.reps, model=args.model, effort=args.effort,
                harness_dir=args.harness_dir.resolve(), out=args.out, jobs=args.jobs, timeout_s=args.timeout, capture_wire=args.capture_wire, keep=args.keep,
                tasks_dir=args.tasks_dir, upstream=args.upstream,
            )  # fmt: skip
        return status
    from . import probe

    runner = probe.run_wiring if args.command == "wiring" else probe.run_overhead
    status, results = runner(args.harness, model=args.model, effort=args.effort, source=args.harness_dir.resolve(), keep=args.keep)
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps({"model": args.model, "effort": args.effort, "results": results}, indent=1) + "\n", encoding="utf-8")
    return status


if __name__ == "__main__":
    sys.exit(main())

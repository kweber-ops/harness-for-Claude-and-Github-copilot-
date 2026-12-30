"""Read the result files and say what they support, and no more.

    python -m bench report                  # every harness and variant under bench/runs
    python -m bench report --markdown       # the same as Markdown tables

Three views:

  summary   one line per harness and variant: how often it passed, what it cost, how long it took
  tasks     one line per task: passes out of trials, per harness and variant
  change    per harness, baseline against each v<N> on the trials both have: which tasks moved

A pass rate from a handful of trials is a wide range, not a number, so the summary prints the
range (a 95% Wilson interval) next to it. Two ranges that overlap are not a measured difference.
"""

from __future__ import annotations

import json
import math
import statistics
from pathlib import Path

from . import task as T
from .run import read_rows, tree_digest


def wilson(passes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% interval for a pass rate from n trials. Behaves at 0/n and n/n, unlike the textbook one."""
    if n == 0:
        return 0.0, 1.0
    p = passes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def load(out: Path, tasks_dir: Path | None = None) -> dict[tuple[str, str], dict]:
    """(harness, variant) -> {"rows": [...], "errors": [...], "stale": n, "run": {...}}

    Two kinds of lines are left out, and counted: rows measured on an older version of a task (the
    task's files changed since; comparing them with new rows would compare two different tasks),
    and errors of a trial that a later run completed.
    """
    found: dict[tuple[str, str], dict] = {}
    if not out.is_dir():
        return found
    current = {task.id: tree_digest(task.root) for task in T.list_tasks(tasks_dir or T.TASKS_DIR)}
    for flow in sorted(p for p in out.iterdir() if p.is_dir() and not p.name.startswith("_")):
        for variant in sorted(p for p in flow.iterdir() if p.is_dir()):
            every = read_rows(variant / "results.jsonl")
            rows = [r for r in every if r["prompt_id"] not in current or r.get("meta", {}).get("task_digest") in (None, current[r["prompt_id"]])]
            latest = {(r["prompt_id"], r["rep"]): r for r in rows}  # a repeated trial: the last row wins
            rows = list(latest.values())
            errors = [e for e in read_rows(variant / "errors.jsonl") if (e["prompt_id"], e["rep"]) not in latest]
            if not every and not errors:
                continue
            info = {}
            if (variant / "run.json").is_file():
                info = json.loads((variant / "run.json").read_text(encoding="utf-8"))
            found[(flow.name, variant.name)] = {"rows": rows, "errors": errors, "stale": len(every) - len(rows), "run": info}
    return found


def _mean(values: list[float]) -> float | None:
    return statistics.fmean(values) if values else None


def summarise(rows: list[dict]) -> dict:
    n = len(rows)
    passes = sum(1 for r in rows if r["grade"].get("pass") == 1)
    costs = [r["cost_usd"] for r in rows if r.get("cost_usd") is not None]
    low, high = wilson(passes, n)
    return {
        "n": n,
        "passes": passes,
        "low": low,
        "high": high,
        "finished": sum(1 for r in rows if r["grade"].get("completed") == 1),
        "cost_total": sum(costs) if costs else None,
        "cost_mean": _mean(costs),
        "cost_unknown": n - len(costs),
        "time_median": statistics.median([r["latency_s"] for r in rows]) if rows else None,
        "startup_median": statistics.median(starts) if (starts := [r["startup_s"] for r in rows if r.get("startup_s") is not None]) else None,
        "calls_mean": _mean([r["model_calls"] for r in rows]),
        "in_mean": _mean([r["in_tokens"] for r in rows]),
        "out_mean": _mean([r["out_tokens"] for r in rows]),
    }


def compare(base: list[dict], other: list[dict]) -> dict:
    """Baseline against a variant, on the (task, rep) pairs both have."""
    b = {(r["prompt_id"], r["rep"]): r for r in base}
    o = {(r["prompt_id"], r["rep"]): r for r in other}
    shared = sorted(set(b) & set(o))
    per_task: dict[str, list[int]] = {}
    for task, rep in shared:
        per_task.setdefault(task, [0, 0])
        per_task[task][0] += b[(task, rep)]["grade"].get("pass") == 1
        per_task[task][1] += o[(task, rep)]["grade"].get("pass") == 1
    priced = [k for k in shared if b[k].get("cost_usd") is not None and o[k].get("cost_usd") is not None]
    base_cost = sum(b[k]["cost_usd"] for k in priced)
    return {
        "shared": len(shared),
        "better": sorted(t for t, (x, y) in per_task.items() if y > x),
        "worse": sorted(t for t, (x, y) in per_task.items() if y < x),
        "same": sum(1 for x, y in per_task.values() if x == y),
        "base_passes": sum(x for x, _ in per_task.values()),
        "other_passes": sum(y for _, y in per_task.values()),
        "cost_ratio": (sum(o[k]["cost_usd"] for k in priced) / base_cost) if priced and base_cost else None,
        "time_ratio": (sum(o[k]["latency_s"] for k in shared) / sum(b[k]["latency_s"] for k in shared)) if shared and sum(b[k]["latency_s"] for k in shared) else None,
    }


def _money(value: float | None) -> str:
    return "n/a" if value is None else f"${value:.3f}"


def _num(value: float | None, digits: int = 0) -> str:
    return "n/a" if value is None else f"{value:,.{digits}f}"


def _table(header: list[str], rows: list[list[str]], markdown: bool) -> str:
    if markdown:
        lines = ["| " + " | ".join(header) + " |", "|" + "|".join(" --- " for _ in header) + "|"]
        lines += ["| " + " | ".join(row) + " |" for row in rows]
        return "\n".join(lines)
    widths = [max(len(str(cell)) for cell in column) for column in zip(header, *rows)]
    fmt = lambda row: "  ".join(str(cell).ljust(width) for cell, width in zip(row, widths)).rstrip()  # noqa: E731
    return "\n".join([fmt(header), fmt(["-" * w for w in widths]), *[fmt(row) for row in rows]])


def render(out: Path, markdown: bool = False, tasks_dir: Path | None = None) -> str:
    data = load(out, tasks_dir)
    if not data:
        return f"No results under {out}. Run: python -m bench run --harness sdk --variant baseline"
    parts: list[str] = []
    heading = (lambda text: f"### {text}") if markdown else (lambda text: f"\n{text}\n{'=' * len(text)}")

    # summary
    rows = []
    for (harness, variant), entry in data.items():
        s = summarise(entry["rows"])
        version = entry["run"].get("version", "")
        rows.append([
            harness, variant, version,
            f"{s['passes']}/{s['n']}", f"{s['low']:.0%}-{s['high']:.0%}" if s["n"] else "-", f"{s['finished']}/{s['n']}",
            _money(s["cost_mean"]) + ("*" if s["cost_unknown"] else ""), _money(s["cost_total"]),
            _num(s["time_median"]) + "s" if s["time_median"] is not None else "n/a",
            _num(s["startup_median"], 1) + "s" if s["startup_median"] is not None else "n/a",
            _num(s["calls_mean"], 1), _num(s["in_mean"]), _num(s["out_mean"]), str(len(entry["errors"])),
        ])  # fmt: skip
    parts.append(heading("Summary"))
    parts.append(_table(["harness", "variant", "version", "passed", "95% range", "finished", "cost/trial", "cost total", "median time", "median startup", "model calls", "input tok", "output tok", "errors"], rows, markdown))
    parts.append("passed = hidden checks pass on the end state. finished = the harness exited cleanly inside the time limit. startup = from starting the harness to its first request reaching the API (part of time). errors = trials that broke before they could be graded and have not been completed since (kept in errors.jsonl, not counted as failures). * = some trials used a model with no price entry.")
    stale = sum(entry["stale"] for entry in data.values())
    if stale:
        parts.append(f"{stale} older row(s) are left out: their task changed after they were measured, or the trial was repeated.")

    # secondary metrics
    extra = sorted({k for entry in data.values() for r in entry["rows"] for k in r["grade"]} - {"pass", "completed"})
    if extra:
        rows = []
        for metric in extra:
            line = [metric]
            for entry in data.values():
                values = [r["grade"][metric] for r in entry["rows"] if metric in r["grade"]]
                line.append(f"{statistics.fmean(values):.2f} (n={len(values)})" if values else "-")
            rows.append(line)
        parts.append(heading("Other checks (mean; only tasks that report the check)"))
        parts.append(_table(["check", *[f"{h} {v}" for h, v in data]], rows, markdown))

    # tasks
    task_ids = sorted({r["prompt_id"] for entry in data.values() for r in entry["rows"]})
    rows = []
    for task in task_ids:
        line = [task]
        for entry in data.values():
            mine = [r for r in entry["rows"] if r["prompt_id"] == task]
            line.append(f"{sum(1 for r in mine if r['grade'].get('pass') == 1)}/{len(mine)}" if mine else "-")
        rows.append(line)
    parts.append(heading("Passes per task"))
    parts.append(_table(["task", *[f"{h} {v}" for h, v in data]], rows, markdown))

    # cost per task: where a pass rate cannot tell two variants apart, what they spent to pass can
    rows = []
    for task in task_ids:
        line = [task]
        for entry in data.values():
            costs = [r["cost_usd"] for r in entry["rows"] if r["prompt_id"] == task and r.get("cost_usd") is not None]
            calls = [r["model_calls"] for r in entry["rows"] if r["prompt_id"] == task]
            line.append(f"{_money(_mean(costs))} / {_num(_mean(calls), 1)}" if calls else "-")
        rows.append(line)
    parts.append(heading("Mean cost and model calls per task"))
    parts.append(_table(["task", *[f"{h} {v}" for h, v in data]], rows, markdown))

    # change
    lines = []
    for harness in sorted({h for h, _ in data}):
        if (harness, "baseline") not in data:
            continue
        for (h, variant), entry in data.items():
            if h != harness or variant == "baseline":
                continue
            c = compare(data[(harness, "baseline")]["rows"], entry["rows"])
            if not c["shared"]:
                continue
            cost = "cost n/a" if c["cost_ratio"] is None else f"cost x{c['cost_ratio']:.2f}"
            time = "time n/a" if c["time_ratio"] is None else f"time x{c['time_ratio']:.2f}"
            moved = f"better on {', '.join(c['better']) or 'none'}; worse on {', '.join(c['worse']) or 'none'}; same on {c['same']} task(s)"
            lines.append(f"{'- ' if markdown else ''}{harness}: baseline {c['base_passes']}/{c['shared']} -> {variant} {c['other_passes']}/{c['shared']}; {moved}; {cost}, {time}")
    if lines:
        parts.append(heading("What the harness tree changed (same tasks and repetitions)"))
        parts.append("\n".join(lines))
    return "\n\n".join(parts) if markdown else "\n".join(parts)

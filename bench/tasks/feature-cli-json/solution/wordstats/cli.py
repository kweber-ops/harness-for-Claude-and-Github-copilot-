"""Command line: python3 -m wordstats [--json] FILE..."""

from __future__ import annotations

import argparse
import json
import sys

from .counting import Counts, count_text
from .table import render_table

PROG = "wordstats"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=PROG,
        description="Count lines, words and characters in text files.",
    )
    parser.add_argument("--json", action="store_true", help="print one JSON document instead of the table")
    parser.add_argument("files", nargs="+", metavar="FILE", help="file to read, or - for standard input")
    return parser


def read_text(name: str) -> str:
    """The decoded content of one FILE argument; '-' is standard input."""
    if name == "-":
        data = sys.stdin.buffer.read()
    else:
        with open(name, "rb") as handle:
            data = handle.read()
    return data.decode("utf-8", errors="replace")


def render_json(rows: list[tuple[str, Counts]]) -> str:
    """The JSON document of docs/SPEC.md, section 5: one line, ending with a newline.

    Unlike the table, the document always carries the totals, also for one file or none.
    """
    total = Counts(0, 0, 0)
    files = []
    for name, counts in rows:
        total = total + counts
        files.append({"file": name, "lines": counts.lines, "words": counts.words, "chars": counts.chars})
    document = {
        "files": files,
        "total": {"lines": total.lines, "words": total.words, "chars": total.chars},
    }
    return json.dumps(document) + "\n"


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    rows: list[tuple[str, Counts]] = []
    unreadable = False
    for name in args.files:
        try:
            text = read_text(name)
        except OSError as exc:
            print(f"{PROG}: {name}: {exc.strerror}", file=sys.stderr)
            unreadable = True
            continue
        rows.append((name, count_text(text)))

    sys.stdout.write(render_json(rows) if args.json else render_table(rows))
    return 1 if unreadable else 0

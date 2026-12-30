"""Command line: python3 -m wordstats FILE..."""

from __future__ import annotations

import argparse
import sys

from .counting import Counts, count_text
from .table import render_table

PROG = "wordstats"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=PROG,
        description="Count lines, words and characters in text files.",
    )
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

    sys.stdout.write(render_table(rows))
    return 1 if unreadable else 0

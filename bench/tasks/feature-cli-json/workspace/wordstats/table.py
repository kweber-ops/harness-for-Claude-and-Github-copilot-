"""The plain-text table (docs/SPEC.md, section 4)."""

from __future__ import annotations

from .counting import Counts

HEADERS = ("lines", "words", "chars")
SEPARATOR = "  "


def render_table(rows: list[tuple[str, Counts]]) -> str:
    """Render one row per (file name, counts) pair, plus a total row when there are several.

    Returns the whole table as one string; every line ends with a newline.
    """
    body = [(name, (counts.lines, counts.words, counts.chars)) for name, counts in rows]
    if len(rows) > 1:
        total = rows[0][1]
        for _, counts in rows[1:]:
            total = total + counts
        body.append(("total", (total.lines, total.words, total.chars)))

    widths = [
        max([len(header)] + [len(str(numbers[column])) for _, numbers in body])
        for column, header in enumerate(HEADERS)
    ]
    lines = [SEPARATOR.join([h.rjust(w) for h, w in zip(HEADERS, widths)] + ["file"])]
    for name, numbers in body:
        lines.append(SEPARATOR.join([str(n).rjust(w) for n, w in zip(numbers, widths)] + [name]))
    return "".join(line + "\n" for line in lines)

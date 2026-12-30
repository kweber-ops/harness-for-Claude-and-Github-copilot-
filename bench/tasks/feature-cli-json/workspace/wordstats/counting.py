"""The counting rules (docs/SPEC.md, section 2)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Counts:
    lines: int
    words: int
    chars: int

    def __add__(self, other: Counts) -> Counts:
        return Counts(self.lines + other.lines, self.words + other.words, self.chars + other.chars)


def count_text(text: str) -> Counts:
    """Count lines, words and characters of an already decoded text."""
    lines = text.count("\n")
    if text and not text.endswith("\n"):
        lines += 1
    return Counts(lines=lines, words=len(text.split()), chars=len(text))

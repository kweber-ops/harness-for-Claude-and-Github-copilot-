"""Booking windows as (start, end) pairs of minutes since midnight, half-open."""

from __future__ import annotations

Window = tuple[int, int]


def merge_windows(windows: list[Window]) -> list[Window]:
    """Merge windows that overlap or touch.

    The input may be in any order. The result is sorted by start, and no two windows in it
    overlap or touch. The input list is not modified.
    """
    merged: list[Window] = []
    for start, end in sorted(windows):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def total_minutes(windows: list[Window]) -> int:
    """Minutes covered by at least one window."""
    return sum(end - start for start, end in merge_windows(windows))

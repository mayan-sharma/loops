"""Closed-interval helpers.

An interval is a ``(start, end)`` pair of numbers with ``start <= end``. Intervals are
closed: both endpoints belong to the interval, so ``(1, 3)`` and ``(3, 5)`` overlap (they
share the point 3) while ``(1, 2)`` and ``(3, 4)`` do not.
"""

from __future__ import annotations

from typing import Iterable, Sequence

Interval = tuple


def _check(interval) -> tuple:
    start, end = interval
    if start > end:
        raise ValueError(f"interval start {start!r} is after its end {end!r}")
    return (start, end)


def overlaps(a: Sequence, b: Sequence) -> bool:
    """True if the closed intervals a and b share at least one point."""
    return a[0] <= b[1] and b[0] <= a[1]


def merge_intervals(intervals: Iterable[Sequence]) -> list[tuple]:
    """Merge overlapping (or touching) intervals.

    Returns a new list of disjoint ``(start, end)`` tuples sorted by start. The input
    may be in any order and may contain duplicates; it is not modified. Raises
    ValueError for an interval whose start is after its end.

    >>> merge_intervals([(5, 8), (1, 3), (2, 4), (8, 9)])
    [(1, 4), (5, 9)]
    """
    blocks: list[tuple] = []
    for start, end in (_check(iv) for iv in intervals):
        # Absorb every existing block that overlaps the new interval.
        kept = []
        for block in blocks:
            if overlaps(block, (start, end)):
                start, end = min(start, block[0]), max(end, block[1])
            else:
                kept.append(block)
        kept.append((start, end))
        blocks = kept
    return sorted(blocks)


def find_overlaps(a: Sequence[Sequence], b: Sequence[Sequence]) -> list[tuple[int, int]]:
    """Every pair of indexes ``(i, j)`` such that ``a[i]`` overlaps ``b[j]``.

    The result is sorted by ``i``, then ``j``. Neither input needs to be sorted.
    Raises ValueError for an interval whose start is after its end.

    >>> find_overlaps([(0, 2), (10, 12)], [(2, 3), (4, 5), (11, 11)])
    [(0, 0), (1, 2)]
    """
    a = [_check(iv) for iv in a]
    b = [_check(iv) for iv in b]
    pairs = []
    for i, x in enumerate(a):
        for j, y in enumerate(b):
            if overlaps(x, y):
                pairs.append((i, j))
    return pairs


def total_covered(intervals: Iterable[Sequence]) -> float:
    """Total length covered by the union of the intervals."""
    return sum(end - start for start, end in merge_intervals(intervals))

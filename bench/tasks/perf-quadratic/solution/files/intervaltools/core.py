"""Closed-interval helpers.

An interval is a ``(start, end)`` pair of numbers with ``start <= end``. Intervals are
closed: both endpoints belong to the interval, so ``(1, 3)`` and ``(3, 5)`` overlap (they
share the point 3) while ``(1, 2)`` and ``(3, 4)`` do not.
"""

from __future__ import annotations

import heapq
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
    items = sorted(_check(iv) for iv in intervals)
    blocks: list[tuple] = []
    for start, end in items:
        if blocks and start <= blocks[-1][1]:
            if end > blocks[-1][1]:
                blocks[-1] = (blocks[-1][0], end)
        else:
            blocks.append((start, end))
    return blocks


def find_overlaps(a: Sequence[Sequence], b: Sequence[Sequence]) -> list[tuple[int, int]]:
    """Every pair of indexes ``(i, j)`` such that ``a[i]`` overlaps ``b[j]``.

    The result is sorted by ``i``, then ``j``. Neither input needs to be sorted.
    Raises ValueError for an interval whose start is after its end.

    >>> find_overlaps([(0, 2), (10, 12)], [(2, 3), (4, 5), (11, 11)])
    [(0, 0), (1, 2)]
    """
    a = [_check(iv) for iv in a]
    b = [_check(iv) for iv in b]
    # Sweep over start points. When an interval starts, it overlaps exactly the
    # intervals of the other list that started earlier and have not ended yet.
    events = sorted(
        [(s, 0, i, e) for i, (s, e) in enumerate(a)]
        + [(s, 1, j, e) for j, (s, e) in enumerate(b)]
    )
    active = ({}, {})  # side -> {index: end}
    expiry = ([], [])  # side -> heap of (end, index)
    pairs = []
    for start, side, idx, end in events:
        other = 1 - side
        heap, live = expiry[other], active[other]
        while heap and heap[0][0] < start:
            _, gone = heapq.heappop(heap)
            del live[gone]
        if side == 0:
            pairs.extend((idx, j) for j in live)
        else:
            pairs.extend((i, idx) for i in live)
        active[side][idx] = end
        heapq.heappush(expiry[side], (end, idx))
    pairs.sort()
    return pairs


def total_covered(intervals: Iterable[Sequence]) -> float:
    """Total length covered by the union of the intervals."""
    return sum(end - start for start, end in merge_intervals(intervals))

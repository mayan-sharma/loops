# intervaltools

Helpers for closed intervals, used by the scheduling team's nightly batch job
(`python -m intervaltools.batch`), which merges room reservations into busy windows and
flags reservations that clash with maintenance slots.

- `merge_intervals(intervals)`: union of overlapping/touching intervals.
- `find_overlaps(a, b)`: every `(i, j)` with `a[i]` overlapping `b[j]`.

Tests: `python -m pytest`.

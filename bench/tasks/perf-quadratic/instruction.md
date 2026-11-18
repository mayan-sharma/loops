The scheduling team's nightly batch job (`python -m intervaltools.batch`, repo in `/app`)
never finishes any more. Their exports grew to about 200,000 reservations and 200,000
maintenance slots per night (integer epoch-second intervals, most of them short and few
of them overlapping), and the job was still running the next morning.

Profiling points at the two helpers in `intervaltools/core.py`:

- `merge_intervals(intervals)`
- `find_overlaps(a, b)`

Both are correct; they're just quadratic. Please make them fast enough that each one
handles 200,000 intervals (and `find_overlaps` 200,000 x 200,000) in a few seconds at
most.

The results must stay identical to what the current code returns for every input: same
values, same order, same types (lists of tuples), the same closed-interval semantics
(intervals sharing just an endpoint overlap / merge; `(1, 2)` and `(3, 4)` do not), and
the same `ValueError` for an interval whose start is after its end. Inputs can be empty,
unsorted, contain duplicates or zero-length intervals, and `merge_intervals` accepts any
iterable. Keep the function names and signatures, and standard library only.

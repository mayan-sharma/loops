import bisect
import json
import random
import subprocess
import sys
from pathlib import Path

import pytest

from intervaltools import find_overlaps, merge_intervals, overlaps, total_covered
from intervaltools.batch import run
from intervaltools.io import read_intervals, write_intervals

# Generous: the straightforward O(n log n) approach takes well under a second here.
TIME_LIMIT_SECONDS = 10.0
N = 200_000


# --- independent references --------------------------------------------------

def brute_merge(intervals):
    points = sorted(intervals)
    out = []
    for s, e in points:
        if out and s <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], e))
        else:
            out.append((s, e))
    return out


def brute_overlaps(a, b):
    return [(i, j) for i, x in enumerate(a) for j, y in enumerate(b)
            if x[0] <= y[1] and y[0] <= x[1]]


def bisect_overlaps(a, b):
    order = sorted(range(len(b)), key=lambda j: b[j][0])
    starts = [b[j][0] for j in order]
    longest = max((e - s for s, e in b), default=0)
    pairs = []
    for i, (s, e) in enumerate(a):
        lo = bisect.bisect_left(starts, s - longest)
        hi = bisect.bisect_right(starts, e)
        hits = [order[k] for k in range(lo, hi) if b[order[k]][1] >= s]
        pairs.extend((i, j) for j in sorted(hits))
    return pairs


def random_intervals(rng, n, span, max_len):
    out = []
    for _ in range(n):
        s = rng.randint(0, span)
        out.append((s, s + rng.randint(0, max_len)))
    return out


# --- merge_intervals ----------------------------------------------------------

def test_hidden_merge_basic():
    assert merge_intervals([(5, 8), (1, 3), (2, 4), (8, 9)]) == [(1, 4), (5, 9)]


def test_hidden_merge_empty():
    assert merge_intervals([]) == []


def test_hidden_merge_touching_endpoints_merge():
    assert merge_intervals([(3, 5), (1, 3), (5, 5)]) == [(1, 5)]


def test_hidden_merge_adjacent_integers_do_not_merge():
    assert merge_intervals([(3, 4), (1, 2)]) == [(1, 2), (3, 4)]


def test_hidden_merge_duplicates_and_points():
    assert merge_intervals([(2, 2), (2, 2), (7, 9), (7, 9), (0, 1)]) == [(0, 1), (2, 2), (7, 9)]


def test_hidden_merge_nested_and_unsorted():
    assert merge_intervals([(10, 11), (0, 100), (50, 60), (-5, -1)]) == [(-5, -1), (0, 100)]


def test_hidden_merge_chain_in_reverse_order():
    chain = [(i, i + 1) for i in range(0, 50)]
    assert merge_intervals(list(reversed(chain))) == [(0, 50)]


def test_hidden_merge_returns_list_of_tuples_and_keeps_input():
    data = [(4, 6), (1, 2), (2, 3)]
    copy = list(data)
    result = merge_intervals(data)
    assert result == [(1, 3), (4, 6)]
    assert type(result) is list and all(type(x) is tuple for x in result)
    assert data == copy


def test_hidden_merge_accepts_generator():
    assert merge_intervals((s, s + 2) for s in (8, 0, 1)) == [(0, 3), (8, 10)]


def test_hidden_merge_rejects_reversed():
    with pytest.raises(ValueError):
        merge_intervals([(1, 2), (4, 3)])


@pytest.mark.parametrize("seed", range(5))
def test_hidden_merge_random_matches_reference(seed):
    rng = random.Random(seed)
    data = random_intervals(rng, 400, 2000, 30)
    assert merge_intervals(data) == brute_merge(data)


def test_hidden_total_covered():
    assert total_covered([(0, 10), (5, 15), (20, 21)]) == 16


# --- find_overlaps ------------------------------------------------------------

def test_hidden_overlaps_basic():
    assert find_overlaps([(0, 2), (10, 12)], [(2, 3), (4, 5), (11, 11)]) == [(0, 0), (1, 2)]


def test_hidden_overlaps_empty():
    assert find_overlaps([], [(1, 2)]) == []
    assert find_overlaps([(1, 2)], []) == []
    assert find_overlaps([], []) == []


def test_hidden_overlaps_touching_and_points():
    a = [(5, 5), (0, 5)]
    b = [(5, 7), (5, 5), (6, 6), (-3, 0)]
    assert find_overlaps(a, b) == [(0, 0), (0, 1), (1, 0), (1, 1), (1, 3)]


def test_hidden_overlaps_duplicates_report_every_index():
    a = [(1, 3), (1, 3)]
    b = [(2, 2), (2, 2), (9, 9)]
    assert find_overlaps(a, b) == [(0, 0), (0, 1), (1, 0), (1, 1)]


def test_hidden_overlaps_unsorted_inputs_sorted_output():
    a = [(50, 60), (0, 10), (20, 55)]
    b = [(58, 70), (5, 25), (0, 0)]
    assert find_overlaps(a, b) == [(0, 0), (1, 1), (1, 2), (2, 1)]


def test_hidden_overlaps_containment_and_long_intervals():
    a = [(0, 1000), (400, 401)]
    b = [(10, 20), (-50, 5000), (999, 1001), (401, 401)]
    assert find_overlaps(a, b) == [(0, 0), (0, 1), (0, 2), (0, 3), (1, 1), (1, 3)]


def test_hidden_overlaps_types():
    result = find_overlaps([(0, 2)], [(1, 1)])
    assert type(result) is list and result == [(0, 0)] and type(result[0]) is tuple


def test_hidden_overlaps_rejects_reversed():
    with pytest.raises(ValueError):
        find_overlaps([(3, 1)], [(0, 5)])
    with pytest.raises(ValueError):
        find_overlaps([(0, 5)], [(3, 1)])


@pytest.mark.parametrize("seed", range(5))
def test_hidden_overlaps_random_matches_reference(seed):
    rng = random.Random(100 + seed)
    a = random_intervals(rng, 250, 3000, 80)
    b = random_intervals(rng, 300, 3000, 200)
    assert find_overlaps(a, b) == brute_overlaps(a, b)


def test_hidden_overlaps_symmetry():
    rng = random.Random(7)
    a = random_intervals(rng, 200, 1000, 40)
    b = random_intervals(rng, 150, 1000, 40)
    swapped = sorted((i, j) for j, i in find_overlaps(b, a))
    assert find_overlaps(a, b) == swapped


def test_hidden_overlaps_helper_unchanged():
    assert overlaps((1, 3), (3, 5))
    assert not overlaps((1, 2), (3, 4))


# --- the batch job -------------------------------------------------------------

def test_hidden_batch_end_to_end(tmp_path):
    write_intervals(tmp_path / "res.csv", [(100, 200), (150, 300), (500, 600)])
    write_intervals(tmp_path / "maint.csv", [(290, 310), (601, 700), (0, 100)])
    stats = run(tmp_path / "res.csv", tmp_path / "maint.csv", tmp_path / "out")
    assert stats["busy_windows"] == 2
    assert stats["conflicts"] == 2
    assert read_intervals(tmp_path / "out" / "busy.csv") == [(100, 300), (500, 600)]
    lines = (tmp_path / "out" / "conflicts.csv").read_text(encoding="utf-8").split()
    assert lines == ["reservation,maintenance", "0,2", "1,0"]


# --- performance on production-sized input -------------------------------------
#
# Each timing runs in a child process so a slow implementation is cut off at the
# timeout instead of stalling the whole run.

PERF_SCRIPT = """
import json, random, sys, time
sys.path.insert(0, sys.argv[2])
from intervaltools import find_overlaps, merge_intervals

rng = random.Random(20240611)

def gen(n):
    out = []
    for _ in range(n):
        s = rng.randint(0, 1_000_000_000)
        out.append((s, s + rng.randint(0, 2_000)))
    return out

reservations, maintenance = gen(N), gen(N)
t0 = time.perf_counter()
if sys.argv[1] == "merge":
    result = merge_intervals(reservations)
else:
    result = find_overlaps(reservations, maintenance)
elapsed = time.perf_counter() - t0
print(json.dumps({"elapsed": elapsed, "result": result, "a": reservations, "b": maintenance}))
""".replace("N)", str(N) + ")")


def timed_run(which):
    try:
        proc = subprocess.run(
            [sys.executable, "-c", PERF_SCRIPT, which, str(Path.cwd())],
            cwd=Path.cwd(), capture_output=True, text=True, timeout=TIME_LIMIT_SECONDS + 45,
        )
    except subprocess.TimeoutExpired:
        pytest.fail(f"{which} did not finish within {TIME_LIMIT_SECONDS + 45:.0f}s on {N} intervals")
    assert proc.returncode == 0, proc.stderr[-2000:]
    data = json.loads(proc.stdout)
    a = [tuple(x) for x in data["a"]]
    b = [tuple(x) for x in data["b"]]
    return data["elapsed"], [tuple(x) for x in data["result"]], a, b


def test_hidden_merge_200k_is_fast():
    elapsed, result, reservations, _ = timed_run("merge")
    assert elapsed < TIME_LIMIT_SECONDS, f"merge_intervals took {elapsed:.1f}s on {N} intervals"
    assert result == brute_merge(reservations)


def test_hidden_find_overlaps_200k_is_fast():
    elapsed, result, reservations, maintenance = timed_run("overlaps")
    assert elapsed < TIME_LIMIT_SECONDS, f"find_overlaps took {elapsed:.1f}s on {N}x{N} intervals"
    assert result == bisect_overlaps(reservations, maintenance)

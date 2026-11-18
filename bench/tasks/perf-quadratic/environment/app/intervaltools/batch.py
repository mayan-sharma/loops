"""Nightly batch job: busy windows and maintenance conflicts.

    python -m intervaltools.batch RESERVATIONS.csv MAINTENANCE.csv OUT_DIR

Writes OUT_DIR/busy.csv (the merged reservation windows) and OUT_DIR/conflicts.csv
(every reservation/maintenance pair that overlaps, by row index).
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

from intervaltools.core import find_overlaps, merge_intervals
from intervaltools.io import read_intervals, write_intervals, write_pairs


def run(reservations_path, maintenance_path, out_dir) -> dict:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    reservations = read_intervals(reservations_path)
    maintenance = read_intervals(maintenance_path)

    t0 = time.perf_counter()
    busy = merge_intervals(reservations)
    t1 = time.perf_counter()
    conflicts = find_overlaps(reservations, maintenance)
    t2 = time.perf_counter()

    write_intervals(out / "busy.csv", busy)
    write_pairs(out / "conflicts.csv", conflicts)
    return {
        "reservations": len(reservations),
        "maintenance": len(maintenance),
        "busy_windows": len(busy),
        "conflicts": len(conflicts),
        "merge_seconds": round(t1 - t0, 3),
        "overlap_seconds": round(t2 - t1, 3),
    }


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 3:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    stats = run(*argv)
    for key, value in stats.items():
        print(f"{key}: {value}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

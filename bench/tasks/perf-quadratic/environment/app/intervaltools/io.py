"""Reading and writing interval files.

The files are CSV with a header row and ``start,end`` columns holding integers
(epoch seconds in the scheduling exports). Extra columns are ignored.
"""

from __future__ import annotations

import csv
from pathlib import Path


def read_intervals(path) -> list[tuple[int, int]]:
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames or not {"start", "end"} <= set(reader.fieldnames):
            raise ValueError(f"{path}: expected 'start' and 'end' columns")
        return [(int(row["start"]), int(row["end"])) for row in reader]


def write_intervals(path, intervals) -> None:
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["start", "end"])
        writer.writerows(intervals)


def write_pairs(path, pairs) -> None:
    with open(Path(path), "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["reservation", "maintenance"])
        writer.writerows(pairs)

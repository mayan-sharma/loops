#!/bin/bash
set -euo pipefail; cd "${APP_DIR:-/app}"
SOLUTION_DIR="${SOLUTION_DIR:-/solution}"
# Sort-and-sweep versions of merge_intervals and find_overlaps (O(n log n + k)).
cp "$SOLUTION_DIR/files/intervaltools/core.py" intervaltools/core.py

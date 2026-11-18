#!/bin/bash
set -euo pipefail; cd "${APP_DIR:-/app}"
SOLUTION_DIR="${SOLUTION_DIR:-/solution}"
# Three leaks: lru_cache on PriceBook.price keyed every book (and kept it alive, and
# shared results between equal books); the bus held bound-method subscribers strongly;
# and every published event went into an unbounded module-level list.
cp "$SOLUTION_DIR/files/pulse/bus.py" pulse/bus.py
cp "$SOLUTION_DIR/files/pulse/pricing.py" pulse/pricing.py

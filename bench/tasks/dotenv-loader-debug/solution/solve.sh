#!/bin/bash
set -euo pipefail; cd "${APP_DIR:-/app}"
SOLUTION_DIR="${SOLUTION_DIR:-/solution}"
# The loader only skipped lines that start with '#' at column 0, did not know the
# `export` prefix, cut values at the first '#' even inside quotes or URLs, and
# applied double-quote escapes to single-quoted values too.
cp "$SOLUTION_DIR/files/notifier/dotenv.py" notifier/dotenv.py

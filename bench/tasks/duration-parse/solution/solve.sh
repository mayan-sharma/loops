#!/bin/bash
set -euo pipefail; cd "${APP_DIR:-/app}"
for f in __init__.py duration.py settings.py; do
  cp "${SOLUTION_DIR:-/solution}/$f" "knobs/$f"
done

#!/bin/bash
set -euo pipefail; cd "${APP_DIR:-/app}"
for f in schema.py errors.py loader.py __init__.py; do
  cp "${SOLUTION_DIR:-/solution}/$f" "cfgkit/$f"
done

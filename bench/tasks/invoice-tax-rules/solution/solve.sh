#!/bin/bash
set -euo pipefail; cd "${APP_DIR:-/app}"
for f in tax.py render.py __init__.py; do
  cp "${SOLUTION_DIR:-/solution}/$f" "invoicer/$f"
done

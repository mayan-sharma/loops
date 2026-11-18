#!/bin/bash
set -euo pipefail; cd "${APP_DIR:-/app}"
for f in __init__.py errors.py spec.py cli.py; do
  cp "${SOLUTION_DIR:-/solution}/$f" "taskrun/$f"
done

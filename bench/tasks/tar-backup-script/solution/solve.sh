#!/bin/bash
set -euo pipefail; cd "${APP_DIR:-/app}"
SOLUTION_DIR="${SOLUTION_DIR:-/solution}"
PY="${PYTHON:-}"
if [ -z "$PY" ]; then
  if python3 -c 'import sys' >/dev/null 2>&1; then PY=python3; else PY=python; fi
fi
cp "$SOLUTION_DIR/backup.py" backup.py
mkdir -p backups
"$PY" backup.py create site backups/site.tar.gz --exclude '*.tmp' --exclude cache
"$PY" backup.py verify backups/site.tar.gz

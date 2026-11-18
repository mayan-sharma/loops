#!/bin/bash
set -euo pipefail; cd "${APP_DIR:-/app}"
SOLUTION_DIR="${SOLUTION_DIR:-/solution}"
PY="${PYTHON:-}"
if [ -z "$PY" ]; then
  if python3 -c 'import sys' >/dev/null 2>&1; then PY=python3; else PY=python; fi
fi
# decode_bytes read everything as Latin-1 (mojibake for UTF-8, a BOM glued to the first
# header so the shop export lost every row); the writer escaped non-ASCII characters.
cp "$SOLUTION_DIR/files/importer/reader.py" importer/reader.py
cp "$SOLUTION_DIR/files/importer/__main__.py" importer/__main__.py
PYTHONDONTWRITEBYTECODE=1 "$PY" -m importer incoming out/customers.json

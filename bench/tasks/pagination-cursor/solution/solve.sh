#!/bin/bash
set -euo pipefail; cd "${APP_DIR:-/app}"
cp "${SOLUTION_DIR:-/solution}/cursor.py" auditlog/cursor.py
cp "${SOLUTION_DIR:-/solution}/store.py" auditlog/store.py

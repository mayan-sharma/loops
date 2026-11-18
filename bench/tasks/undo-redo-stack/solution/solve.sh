#!/bin/bash
set -euo pipefail; cd "${APP_DIR:-/app}"
cp "${SOLUTION_DIR:-/solution}/history.py" editbuf/history.py
cp "${SOLUTION_DIR:-/solution}/buffer.py" editbuf/buffer.py

#!/bin/bash
set -euo pipefail; cd "${APP_DIR:-/app}"
cp "${SOLUTION_DIR:-/solution}/window.py" throttle/window.py
cp "${SOLUTION_DIR:-/solution}/limiter.py" throttle/limiter.py

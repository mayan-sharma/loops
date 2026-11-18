#!/bin/bash
set -euo pipefail; cd "${APP_DIR:-/app}"
cp "${SOLUTION_DIR:-/solution}/markup.py" minitpl/markup.py
cp "${SOLUTION_DIR:-/solution}/engine.py" minitpl/engine.py

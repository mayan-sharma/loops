#!/bin/bash
set -euo pipefail; cd "${APP_DIR:-/app}"
SOL="${SOLUTION_DIR:-/solution}"
cp "$SOL/blocks.py" sitegen/blocks.py
cp "$SOL/render.py" sitegen/render.py
cp "$SOL/toc.py" sitegen/toc.py

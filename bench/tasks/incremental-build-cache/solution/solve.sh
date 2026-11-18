#!/bin/bash
set -euo pipefail; cd "${APP_DIR:-/app}"
SOLUTION_DIR="${SOLUTION_DIR:-/solution}"
# Cache keys cover the command and every input (dependency outputs included), keys are
# computed once dependencies are up to date, a missing output forces a rebuild, and
# status treats targets with stale dependencies as stale.
cp "$SOLUTION_DIR/files/minibuild/hashing.py" minibuild/hashing.py
cp "$SOLUTION_DIR/files/minibuild/builder.py" minibuild/builder.py

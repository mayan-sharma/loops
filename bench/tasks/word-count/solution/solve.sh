#!/bin/bash
set -euo pipefail; cd "${APP_DIR:-/app}"
cp "${SOLUTION_DIR:-/solution}/word_count.py" .

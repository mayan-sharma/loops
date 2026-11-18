#!/bin/bash
set -euo pipefail; cd "${APP_DIR:-/app}"
SOLUTION_DIR="${SOLUTION_DIR:-/solution}"
# Day-of-week accepts 7 (Sunday, normalised to 0), N-M/S ranges include M, and a day
# matches when either day field matches if both are restricted.
cp "$SOLUTION_DIR/files/cronsched/fields.py" cronsched/fields.py
cp "$SOLUTION_DIR/files/cronsched/expression.py" cronsched/expression.py

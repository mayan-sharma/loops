#!/bin/bash
set -euo pipefail; cd "${APP_DIR:-/app}"
SOLUTION_DIR="${SOLUTION_DIR:-/solution}"
# Shared state that leaked between tests: mutable defaults in make_event and Digest,
# a template cache keyed without the locale, a class-level filter list on Pipeline,
# and a module-level handler registry behind every Dispatcher.
for f in events templates pipeline dispatcher digest; do
  cp "$SOLUTION_DIR/files/alertflow/$f.py" "alertflow/$f.py"
done

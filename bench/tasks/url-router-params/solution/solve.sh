#!/bin/bash
set -euo pipefail; cd "${APP_DIR:-/app}"
cp "${SOLUTION_DIR:-/solution}/routing.py" minirouter/routing.py
cp "${SOLUTION_DIR:-/solution}/converters.py" minirouter/converters.py

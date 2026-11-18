#!/bin/bash
set -euo pipefail; cd "${APP_DIR:-/app}"
cp "${SOLUTION_DIR:-/solution}/merge.py" minivcs/merge.py
cp "${SOLUTION_DIR:-/solution}/__init__.py" minivcs/__init__.py

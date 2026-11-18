#!/bin/bash
set -euo pipefail; cd "${APP_DIR:-/app}"
cp "${SOLUTION_DIR:-/solution}/pricing.py" inventory/pricing.py

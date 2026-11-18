#!/bin/bash
set -euo pipefail; cd "${APP_DIR:-/app}"
cp "${SOLUTION_DIR:-/solution}/backoff.py" parcelapi/backoff.py
cp "${SOLUTION_DIR:-/solution}/client.py" parcelapi/client.py

#!/bin/bash
set -euo pipefail; cd "${APP_DIR:-/app}"
cp "${SOLUTION_DIR:-/solution}/money.py" billsplit/money.py
cp "${SOLUTION_DIR:-/solution}/allocate.py" billsplit/allocate.py

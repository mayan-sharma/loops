#!/bin/bash
set -euo pipefail; cd "${APP_DIR:-/app}"
SOLUTION_DIR="${SOLUTION_DIR:-/solution}"
# Break the accounts <-> transactions import cycle and point the two stale
# imports at the module's new home (ledgerlite/reports/formatting.py).
cp "$SOLUTION_DIR/files/ledgerlite/transactions.py" ledgerlite/transactions.py
cp "$SOLUTION_DIR/files/ledgerlite/reports/statement.py" ledgerlite/reports/statement.py
cp "$SOLUTION_DIR/files/ledgerlite/importers/csv_bank.py" ledgerlite/importers/csv_bank.py

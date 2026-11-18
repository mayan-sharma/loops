#!/bin/bash
set -euo pipefail; cd "${APP_DIR:-/app}"
SOLUTION_DIR="${SOLUTION_DIR:-/solution}"
# 1. Prorate partial months by the actual number of days in the billing month.
# 2. Drop the legacy BILL-311 adjustment that applied the loyalty discount a second time
#    on couponed invoices (the pricing pipeline already applies it).
for f in \
  billkit/billing/proration.py \
  billkit/billing/__init__.py \
  billkit/invoicing/adjustments.py; do
  cp "$SOLUTION_DIR/files/$f" "$f"
done

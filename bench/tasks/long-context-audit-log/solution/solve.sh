#!/bin/bash
set -euo pipefail; cd "${APP_DIR:-/app}"
SOLUTION_DIR="${SOLUTION_DIR:-/solution}"
# Audit trail: an AuditLog writer, a record() helper on the context, and one call after
# every successful write in the services (items, locations, stock, moves, imports,
# reservations).
for f in \
  stockroom/audit.py \
  stockroom/context.py \
  stockroom/services/item_service.py \
  stockroom/services/location_service.py \
  stockroom/services/stock_service.py \
  stockroom/services/transfer_service.py \
  stockroom/services/import_service.py \
  stockroom/services/reservation_service.py; do
  cp "$SOLUTION_DIR/files/$f" "$f"
done

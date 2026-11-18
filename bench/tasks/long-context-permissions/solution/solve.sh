#!/bin/bash
set -euo pipefail; cd "${APP_DIR:-/app}"
SOLUTION_DIR="${SOLUTION_DIR:-/solution}"
# Role-based permissions: PermissionDenied in deskq.errors, the reviewed matrix in
# deskq.policies, a require() call at the top of every service operation, and exit
# status 3 in the CLI.
for f in \
  deskq/errors.py \
  deskq/policies/__init__.py \
  deskq/policies/permissions.py \
  deskq/services/ticket_service.py \
  deskq/services/comment_service.py \
  deskq/services/assignment_service.py \
  deskq/services/user_service.py \
  deskq/services/search_service.py \
  deskq/services/report_service.py \
  deskq/services/maintenance_service.py \
  deskq/services/export_service.py \
  deskq/cli/main.py; do
  cp "$SOLUTION_DIR/files/$f" "$f"
done

#!/bin/bash
set -euo pipefail; cd "${APP_DIR:-/app}"
SOLUTION_DIR="${SOLUTION_DIR:-/solution}"
# --currency for `report`: a rates repository, a symbol parameter on format_money,
# and the currency threaded from the report command into both report renderers.
for f in \
  spendwise/utils/config.py \
  spendwise/repositories/rate_repository.py \
  spendwise/formatters/money.py \
  spendwise/formatters/text_report.py \
  spendwise/formatters/markdown_report.py \
  spendwise/cli/context.py \
  spendwise/cli/commands/report.py; do
  cp "$SOLUTION_DIR/files/$f" "$f"
done

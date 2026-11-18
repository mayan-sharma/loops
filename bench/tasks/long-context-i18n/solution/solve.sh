#!/bin/bash
set -euo pipefail; cd "${APP_DIR:-/app}"
SOLUTION_DIR="${SOLUTION_DIR:-/solution}"
# Message catalogs (shelfmate/locales/{en,de}.json), a Translator chosen from --lang /
# $SHELFMATE_LANG, errors that carry a message id, and every listed string routed
# through the translator (formatters, command confirmations, the CLI error line).
cp -r "$SOLUTION_DIR/files/shelfmate/." shelfmate/

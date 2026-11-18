#!/bin/bash
set -euo pipefail; cd "${APP_DIR:-/app}"
SOLUTION_DIR="${SOLUTION_DIR:-/solution}"
# Every recursive traversal replaced by an explicit stack (same order, same output).
for f in \
  outliner/model.py \
  outliner/traversal.py \
  outliner/anchors.py \
  outliner/numbering.py \
  outliner/parser.py \
  outliner/stats.py \
  outliner/transform.py \
  outliner/render/html.py \
  outliner/render/toc.py \
  outliner/render/outline.py; do
  cp "$SOLUTION_DIR/files/$f" "$f"
done

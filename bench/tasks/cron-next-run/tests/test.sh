#!/bin/bash
cd /app
if PYTHONPATH=/app python -m pytest /tests -p no:cacheprovider --import-mode=importlib \
     -rA --junitxml=/logs/verifier/junit.xml; then
  echo 1 > /logs/verifier/reward.txt
else
  echo 0 > /logs/verifier/reward.txt
fi

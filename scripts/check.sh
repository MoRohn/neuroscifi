#!/usr/bin/env bash
# One-command quality gate. Exits nonzero on the first failure.
set -euo pipefail
cd "$(dirname "$0")/.."
PY="${PYTHON:-}"
if [ -z "$PY" ]; then
  if [ -x .venv/bin/python ]; then PY=.venv/bin/python; else PY=python; fi
fi
echo "== ruff"; "$PY" -m ruff check .
# CI runs these tests as jobs side by side (scripts/ci_shards.py) and sets NSF_CHECK_NO_PYTEST for the rest of the gate.
if [ -z "${NSF_CHECK_NO_PYTEST:-}" ]; then
  echo "== pytest"; "$PY" -m pytest -q --ignore=tests/e2e
else
  echo "== pytest: not here (NSF_CHECK_NO_PYTEST is set; scripts/ci_shards.py lists the jobs that run it)"
fi
echo "== node"
for f in tests/js/*.mjs; do echo "-- $f"; node "$f"; done
echo "== reproduce"; "$PY" scripts/reproduce.py
echo "ALL CHECKS PASSED"

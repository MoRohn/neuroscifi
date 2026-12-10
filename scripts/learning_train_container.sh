#!/usr/bin/env bash
# The optional adapter's run on this machine (RECURSIVE R7-A; spec section 9; ADR-121): stages `train`, `reload` and
# `tests`, each a throwaway container from the image already here (never pulled), no network, docker's own memory
# limit (10g), the repository and the model mounted read-only. Material: generated practice decisions only.
#
#   scripts/learning_train_container.sh                       run every stage, write docs/quality/evidence/learning_adapter_run.json
#   scripts/learning_train_container.sh --stages train,reload  some stages only
#   scripts/learning_train_container.sh --cpu                  no GPU
#   scripts/learning_train_container.sh stop --scratch DIR     ask the running stage to stop (DIR: the scratch folder the run printed)
#
# Everything is in src/neuroscifi/learning/adapter/runner.py; this only starts it with the repository's Python.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="${NSF_PYTHON:-$HERE/.venv/bin/python}"
[ -x "$PY" ] || PY="$(command -v python3)"
PYTHONPATH="$HERE/src${PYTHONPATH:+:$PYTHONPATH}" exec "$PY" -m neuroscifi.learning.adapter.runner "$@"

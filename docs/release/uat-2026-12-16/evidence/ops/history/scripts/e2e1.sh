#!/bin/bash
# one e2e test run from the worktree (read-only use), own HOME/TMPDIR, chromium, nospeech plugin
D=/tmp/claude-1000/uat/ops/hist
cd /home/rohn/neuroscifi/.claude/worktrees/uat
env HOME=$D/h XDG_CONFIG_HOME=$D/h/c XDG_DATA_HOME=$D/h/d XDG_STATE_HOME=$D/h/s XDG_CACHE_HOME=$D/h/k TMPDIR=$D/t \
  PYTHONDONTWRITEBYTECODE=1 PLAYWRIGHT_BROWSERS_PATH=/home/rohn/.cache/ms-playwright NSF_E2E_BROWSERS=chromium \
  PYTHONPATH=/home/rohn/neuroscifi/.claude/worktrees/uat/src:/home/rohn/neuroscifi/.omc/bin/nospeech \
  CAP=3G /home/rohn/neuroscifi/.omc/bin/capped /home/rohn/neuroscifi/.venv/bin/python -m pytest -x -q -p no:cacheprovider -p nsf_nospeech "$@" 2>&1

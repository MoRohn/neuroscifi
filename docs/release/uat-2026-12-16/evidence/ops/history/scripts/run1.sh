#!/bin/bash
H=/tmp/claude-1000/uat/ops/hist/h
cd /tmp/claude-1000/uat/ops/hist/c
env HOME=$H XDG_CONFIG_HOME=$H/c XDG_DATA_HOME=$H/d XDG_STATE_HOME=$H/s XDG_CACHE_HOME=$H/k TMPDIR=/tmp/claude-1000/uat/ops/hist/t PYTHONPATH=${PP:-/home/rohn/neuroscifi/.claude/worktrees/uat/src} CAP=3G /home/rohn/neuroscifi/.omc/bin/capped /home/rohn/neuroscifi/.venv/bin/python -m pytest -x -q -p no:cacheprovider "$@" 2>&1 | tail -${TAILN:-4}

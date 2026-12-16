#!/bin/bash
# One scenario run inside its own network namespace (called as: unshare -rn bash -c 'ip link set lo up; capped run.sh').
set -u
export B=/tmp/claude-1000/uat/security/web/bx
export W=/home/rohn/neuroscifi/.claude/worktrees/uat
export HOME=$B/home XDG_CONFIG_HOME=$B/home/.config XDG_DATA_HOME=$B/home/.local/share XDG_STATE_HOME=$B/home/.local/state \
       XDG_CACHE_HOME=$B/home/.cache TMPDIR=$B/tmp PLAYWRIGHT_BROWSERS_PATH=/home/rohn/.cache/ms-playwright
export PYTHONPATH=$W/src:$W/tests/e2e
export PY=/home/rohn/neuroscifi/.venv/bin/python
mkdir -p $HOME $TMPDIR $B/out
# proof that this namespace has no outside network
$PY -c "import socket;s=socket.socket();s.settimeout(2)
try: s.connect(('1.1.1.1',443)); print('NET: REACHABLE')
except OSError as e: print('NET:', e)" > $B/out/netcheck.txt 2>&1
exec $PY $B/driver.py "$@"

# usage: . env.sh NAME   -> scratch individual environment under /tmp/claude-1000/uat/ops/i/NAME
export UATI=/tmp/claude-1000/uat/ops/i/${1:-a}
mkdir -p $UATI/home $UATI/tmp
export HOME=$UATI/home XDG_CONFIG_HOME=$UATI/home/.config XDG_DATA_HOME=$UATI/home/.local/share \
  XDG_STATE_HOME=$UATI/home/.local/state XDG_CACHE_HOME=$UATI/home/.cache TMPDIR=$UATI/tmp
export PYTHONPATH=/home/rohn/neuroscifi/.claude/worktrees/uat/src:/tmp/claude-1000/uat/ops/hook
export UAT_WEB_PORT=${UAT_WEB_PORT:-27307}
export PY=/home/rohn/neuroscifi/.venv/bin/python
nsf() { $PY -m neuroscifi.cli "$@"; }
unset NSF_DB DISPLAY WAYLAND_DISPLAY
export PLAYWRIGHT_BROWSERS_PATH=/home/rohn/.cache/ms-playwright

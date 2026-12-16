# source me: scratch HOME for connectome map helper A (never the real user's data)
export HA=/tmp/claude-1000/uat/connectome/map/ha
export HOME=$HA XDG_CONFIG_HOME=$HA/.config XDG_DATA_HOME=$HA/.local/share \
  XDG_STATE_HOME=$HA/.local/state XDG_CACHE_HOME=$HA/.cache TMPDIR=$HA/tmp
export PYTHONPATH=/home/rohn/neuroscifi/.claude/worktrees/uat/src
export PY=/home/rohn/neuroscifi/.venv/bin/python
unset NSF_DB
mkdir -p $HOME $XDG_CONFIG_HOME $XDG_DATA_HOME $XDG_STATE_HOME $XDG_CACHE_HOME $TMPDIR

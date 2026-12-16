# source me: scratch HOME for connectome map helper B (never the real user's data)
export HB=/tmp/claude-1000/uat/connectome/map/hb
export HOME=$HB/home XDG_CONFIG_HOME=$HB/home/.config XDG_DATA_HOME=$HB/home/.local/share \
  XDG_STATE_HOME=$HB/home/.local/state XDG_CACHE_HOME=$HB/home/.cache TMPDIR=$HB/home/tmp
export PYTHONPATH=/home/rohn/neuroscifi/.claude/worktrees/uat/src
export PY=/home/rohn/neuroscifi/.venv/bin/python
unset NSF_DB
mkdir -p $HOME $XDG_CONFIG_HOME $XDG_DATA_HOME $XDG_STATE_HOME $XDG_CACHE_HOME $TMPDIR

# source me: scratch HOME for MAP lane D (never the real user's data)
export D=/tmp/claude-1000/uat/connectome/map/hd
export HOME=$D/home XDG_CONFIG_HOME=$D/home/.config XDG_DATA_HOME=$D/home/.local/share \
  XDG_STATE_HOME=$D/home/.local/state XDG_CACHE_HOME=$D/home/.cache TMPDIR=$D/home/tmp
export PYTHONPATH=/home/rohn/neuroscifi/.claude/worktrees/uat/src
export PY=/home/rohn/neuroscifi/.venv/bin/python
unset NSF_DB
mkdir -p $HOME $XDG_CONFIG_HOME $XDG_DATA_HOME $XDG_STATE_HOME $XDG_CACHE_HOME $TMPDIR

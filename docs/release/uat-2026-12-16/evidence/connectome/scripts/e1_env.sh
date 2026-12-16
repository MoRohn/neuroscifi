# source me: scratch HOME for lane connectome E1 (never the real user's data)
export E1=/tmp/claude-1000/uat/connectome/e1
export HOME=$E1/home XDG_CONFIG_HOME=$E1/home/.config XDG_DATA_HOME=$E1/home/.local/share \
  XDG_STATE_HOME=$E1/home/.local/state XDG_CACHE_HOME=$E1/home/.cache TMPDIR=$E1/home/tmp
export PYTHONPATH=/home/rohn/neuroscifi/.claude/worktrees/uat/src
export PY=/home/rohn/neuroscifi/.venv/bin/python
unset NSF_DB
mkdir -p $HOME $XDG_CONFIG_HOME $XDG_DATA_HOME $XDG_STATE_HOME $XDG_CACHE_HOME $TMPDIR

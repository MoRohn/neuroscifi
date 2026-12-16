# source me: scratch HOME for lane connectome AUTONOMY_24H (never the real user's data)
export AU=/tmp/claude-1000/uat/connectome/auto
export HOME=$AU/h XDG_CONFIG_HOME=$AU/h/.config XDG_DATA_HOME=$AU/h/.local/share \
  XDG_STATE_HOME=$AU/h/.local/state XDG_CACHE_HOME=$AU/h/.cache TMPDIR=$AU/h/tmp
export PYTHONPATH=/home/rohn/neuroscifi/.claude/worktrees/uat/src
export PY=/home/rohn/neuroscifi/.venv/bin/python
unset NSF_DB
mkdir -p $HOME $XDG_CONFIG_HOME $XDG_DATA_HOME $XDG_STATE_HOME $XDG_CACHE_HOME $TMPDIR

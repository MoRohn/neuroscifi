export S=/tmp/claude-1000/uat/security
export W=/home/rohn/neuroscifi/.claude/worktrees/uat
export HOME=$S/home XDG_CONFIG_HOME=$S/home/.config XDG_DATA_HOME=$S/home/.local/share XDG_STATE_HOME=$S/home/.local/state XDG_CACHE_HOME=$S/home/.cache TMPDIR=$S/tmp
export PYTHONPATH=$W/src
export PY=/home/rohn/neuroscifi/.venv/bin/python
nsf() { $PY -m neuroscifi.cli "$@"; }

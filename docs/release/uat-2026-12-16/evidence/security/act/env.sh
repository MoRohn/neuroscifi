# Scratch environment for the act sub-lane (source it). Everything lives under $A; nothing touches the owner's data.
export A=/tmp/claude-1000/uat/security/act
export W=/home/rohn/neuroscifi/.claude/worktrees/uat
export E=$W/docs/release/uat-2026-12-16/evidence/security/act
export HOME=$A/h XDG_CONFIG_HOME=$A/h/.config XDG_DATA_HOME=$A/h/.local/share XDG_STATE_HOME=$A/h/.local/state XDG_CACHE_HOME=$A/h/.cache TMPDIR=$A/t
export PYTHONPATH=$W/src
export PY=/home/rohn/neuroscifi/.venv/bin/python
export NSF_DB=$A/ind/n.sqlite
mkdir -p $HOME $TMPDIR $A/ind

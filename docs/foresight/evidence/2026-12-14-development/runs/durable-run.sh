#!/bin/sh
W=/home/rohn/neuroscifi/.claude/worktrees/pl-eval; R=/home/rohn/neuroscifi/.omc/handoffs/predictive/runs/confirmation; D=/home/rohn/neuroscifi/.omc/handoffs/predictive/runs/confirmation/durable
one() { cd "$W" && PYTHONPATH="$W/src" /home/rohn/neuroscifi/.omc/bin/capped /home/rohn/neuroscifi/.venv/bin/python -m neuroscifi.acceptance.foresight.durable --source "$R/full" --run-dir "$D/$1" --state "$1" > "$D/$1.out" 2> "$D/$1.err"; echo "$1 exit $?" >> "$D/exits.txt"; }
( one kept; one reversed ) &
( one removed ) &
wait
echo done >> "$D/exits.txt"

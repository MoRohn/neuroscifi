#!/bin/sh
# The ONE confirmation run of PREDICTIVE (docs/foresight/PREREGISTRATION.md): seeds 4-7, two arms at a time.
# Worktree /home/rohn/neuroscifi/.claude/worktrees/pl-eval at 35faa8da6a79147b67116bfb8261ff4071bc450c.
W=/home/rohn/neuroscifi/.claude/worktrees/pl-eval
R=/home/rohn/neuroscifi/.omc/handoffs/predictive/runs/confirmation
PY=/home/rohn/neuroscifi/.venv/bin/python
CAPPED=/home/rohn/neuroscifi/.omc/bin/capped
one() {  # arm, then --foresight value or nothing
  arm=$1; shift
  cd "$W" && PYTHONPATH="$W/src" "$CAPPED" "$PY" -m neuroscifi.acceptance.foresight.encounters \
    --run-dir "$R/$arm" --arms full_owner_yes --seeds 4,5,6,7 "$@" > "$R/$arm.out" 2> "$R/$arm.err"
  echo "$arm exit $?" >> "$R/exits.txt"
}
( one current; one deliberation --foresight deliberation; one full --foresight full ) &
( one instincts_fixed --foresight instincts_fixed; one intuition --foresight intuition ) &
wait
echo done >> "$R/exits.txt"

#!/bin/sh
# The second confirmation of PREDICTIVE, a second look after the amendment of 2026-12-14 at the end of
# docs/foresight/PREREGISTRATION.md: fresh development seeds 8-11, run once, every arm of round 2 (fixed_all included).
# One arm at a time, each through capped. Worktree /home/rohn/neuroscifi/.claude/worktrees/pl-fix at the commit in
# head.txt (the amendment's commit; no code change between it and this run).
W=/home/rohn/neuroscifi/.claude/worktrees/pl-fix
R=/home/rohn/neuroscifi/.omc/handoffs/predictive/runs/confirmation2
PY=/home/rohn/neuroscifi/.venv/bin/python
CAPPED=/home/rohn/neuroscifi/.omc/bin/capped
git -C "$W" rev-parse HEAD > "$R/head.txt"
git -C "$W" status --short > "$R/status.txt"
one() {  # arm, then --foresight value or nothing
  arm=$1; shift
  cd "$W" && PYTHONPATH="$W/src" "$CAPPED" "$PY" -m neuroscifi.acceptance.foresight.encounters \
    --run-dir "$R/$arm" --arms full_owner_yes --seeds 8,9,10,11 --repeat-old 0.5 "$@" > "$R/$arm.out" 2> "$R/$arm.err"
  echo "$arm exit $?" >> "$R/exits.txt"
}
one current
one instincts_fixed --foresight instincts_fixed
one deliberation --foresight deliberation
one intuition --foresight intuition
one fixed_all --foresight fixed_all
one full --foresight full
echo done >> "$R/exits.txt"

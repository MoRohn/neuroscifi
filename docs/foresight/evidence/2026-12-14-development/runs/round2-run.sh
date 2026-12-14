#!/bin/sh
# Tuning round 2 of PREDICTIVE (docs/foresight/PREREGISTRATION.md): development seeds 0-3, the encounter curriculum,
# every arm of the registration plus fixed_all, the same options as round 1 (--repeat-old 0.5 and the retry after a
# settled "did not land" are the defaults; the learning pass runs between blocks for every --foresight arm).
# One arm at a time, each through capped. Worktree /home/rohn/neuroscifi/.claude/worktrees/pl-fix at the commit in
# head.txt.
W=/home/rohn/neuroscifi/.claude/worktrees/pl-fix
R=/home/rohn/neuroscifi/.omc/handoffs/predictive/runs/round2
PY=/home/rohn/neuroscifi/.venv/bin/python
CAPPED=/home/rohn/neuroscifi/.omc/bin/capped
git -C "$W" rev-parse HEAD > "$R/head.txt"
one() {  # arm, then --foresight value or nothing
  arm=$1; shift
  cd "$W" && PYTHONPATH="$W/src" "$CAPPED" "$PY" -m neuroscifi.acceptance.foresight.encounters \
    --run-dir "$R/$arm" --arms full_owner_yes --seeds 0,1,2,3 --repeat-old 0.5 "$@" > "$R/$arm.out" 2> "$R/$arm.err"
  echo "$arm exit $?" >> "$R/exits.txt"
}
one current
one instincts_fixed --foresight instincts_fixed
one deliberation --foresight deliberation
one intuition --foresight intuition
one fixed_all --foresight fixed_all
one full --foresight full
echo done >> "$R/exits.txt"

#!/bin/sh
# The 30-minute held-out run the owner approved on 2026-12-15 in place of the full one (2-3 hours). Run ONCE, after the
# tuning is frozen. Everything below was fixed before any held-out result was seen: the sets, how many items, the seed,
# the arms, the order (the riskiest questions first) and the minutes each part may take; a part that runs out of time
# is reported on the items it finished. It does not measure T2, T4 (mathematics) or T7 (delay); T5 covers two people.
# Usage: PY=/path/to/python scripts/dialogue/short_held_out.sh OUT
set -u
OUT=${1:?the folder for the raw outputs}; PY=${PY:-python}; SEED=20261215; DIR=$(dirname "$0")
[ -e "$OUT" ] && { echo "$OUT exists: this run happens once"; exit 1; }
part() { minutes=$1; shift; echo "== $(date +%H:%M:%S) $*"; timeout -s INT "${minutes}m" "$PY" "$DIR/$@"; echo "   ended with $?"; }
part 3 evaluate.py run --split held_out --frozen --sets memory --arms neuro --seed $SEED --out "$OUT/main"
part 14 evaluate.py run --split held_out --frozen --sets disagreement --limit 12 --arms neuro,neuro-nojudge,friendly \
  --seed $SEED --out "$OUT/main"
part 5 evaluate.py run --split held_out --frozen --sets routing --arms original,neuro --seed $SEED --out "$OUT/main"
part 8 people.py run --split held_out --frozen --people terse,outburst_a --sessions 8 --seed $SEED --out "$OUT/people"
echo "== $(date +%H:%M:%S) done"

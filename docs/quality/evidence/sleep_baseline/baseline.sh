#!/bin/sh
# Versioned cognitive baseline for the sleep programme: the tree a9e03be, before any sleep code.
# The run of 2026-12-07 used bc for the timer; bc is not installed, so every wall was recorded as 0.0 and
# runs.tsv was rebuilt from file times. The timer line below is the repaired one (awk); nothing else changed.
# Start it under the memory cap: .omc/bin/capped sh baseline.sh
# Method as docs/mcs/BASELINE.md: detached worktree, PYTHONPATH to its src, nice, scratch XDG/HOME, outputs outside the tree.
set -u
# REPO is the main checkout (its .venv is used); W is a detached worktree of a9e03be made with: git worktree add --detach $W a9e03be
REPO=${REPO:-$(git rev-parse --show-toplevel)}
W=/tmp/claude-1000/sb; OUT=/tmp/claude-1000/sbo
PY=$REPO/.venv/bin/python
for v in $(env | grep -o '^NSF_[A-Za-z0-9_]*'); do unset "$v"; done
mkdir -p $OUT/x/c $OUT/x/d $OUT/x/s $OUT/t
export PYTHONPATH=$W/src HOME=/tmp/claude-1000/sbh TMPDIR=$OUT/t
export XDG_CONFIG_HOME=$OUT/x/c XDG_DATA_HOME=$OUT/x/d XDG_STATE_HOME=$OUT/x/s
cd $W
: > $OUT/runs.tsv
run() { n=$1; shift; s=$(date +%s.%N); nice -n 10 "$@" > $OUT/$n.stdout 2> $OUT/$n.stderr; e=$?
  w=$(awk -v a="$s" -v b="$(date +%s.%N)" 'BEGIN{print b-a}'); printf '%s\texit=%s\twall=%.1fs\t%s\n' "$n" "$e" "$w" "$*" >> $OUT/runs.tsv; }
run smoke $PY -c 'import neuroscifi;print(neuroscifi.__file__)'
run head git rev-parse HEAD
run cognition_dev $PY scripts/bench_cognition.py run --split development --out $OUT/cognition_development.json
run cognition_ho $PY scripts/bench_cognition.py run --split held_out --out $OUT/cognition_held_out.json
run cycles_dev $PY scripts/bench_learning_cycles.py run --split development --full-history --out $OUT/cycles_development.json
run cycles_ho $PY scripts/bench_learning_cycles.py run --split held_out --full-history --out $OUT/cycles_held_out.json
run cycles_idle_dev $PY scripts/bench_learning_cycles.py run --split development --idle --full-history --out $OUT/cycles_idle_development.json
run cycles_idle_ho $PY scripts/bench_learning_cycles.py run --split held_out --idle --full-history --out $OUT/cycles_idle_held_out.json
run sources_dev $PY scripts/bench_sources.py run --split development --out $OUT/sources_development.json
run sources_ho $PY scripts/bench_sources.py run --split held_out --out $OUT/sources_held_out.json
run knowledge_dev $PY scripts/bench_genesis_knowledge.py --split development --out $OUT/knowledge_development.json
run knowledge_ho $PY scripts/bench_genesis_knowledge.py --split held_out --out $OUT/knowledge_held_out.json
run integration_dev $PY scripts/bench_wave2_integration.py run --split development --out $OUT/integration_development.json
run integration_ho $PY scripts/bench_wave2_integration.py run --split held_out --out $OUT/integration_held_out.json
run calibration_select $PY scripts/bench_calibration.py --out $OUT/calibration_select.json select
run memory_lexical $PY scripts/bench_memory.py --label lexical --out $OUT/memory_lexical.json
run offline_defaults $PY scripts/bench_wave1.py offline --regime defaults --out $OUT/offline_defaults.json --deterministic-out $OUT/offline_defaults_deterministic.json
run offline_all_off $PY scripts/bench_wave1.py offline --regime all_off --out $OUT/offline_all_off.json --deterministic-out $OUT/offline_all_off_deterministic.json
run acceptance $PY -m neuroscifi.cli acceptance --all --out $OUT/acceptance.json
run soak7 $PY scripts/soak_sim.py --days 7 --out $OUT/soak7.json --db-dir $OUT/t/soak
run nsf_bench $PY -m neuroscifi.cli bench --events 500
run guard_compare $PY scripts/guard_differential.py compare
run two_account $PY scripts/two_account_check.py --json $OUT/two_account.json
run belief_read_default $PY scripts/bench_consolidation.py $OUT/t/consolidation-work
echo DONE >> $OUT/runs.tsv

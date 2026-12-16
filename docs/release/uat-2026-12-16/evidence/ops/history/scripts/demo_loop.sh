#!/bin/bash
# N full Part 1 --quick runs of scripts/sleep_demo.py (as tests/sleep/test_sleep_demo.py runs it), optional CPU pin
D=/tmp/claude-1000/uat/ops/hist
for i in $(seq 1 $1); do
  rm -rf $D/t/sd; out=$(env HOME=$D/h TMPDIR=$D/t PYTHONPATH=/home/rohn/neuroscifi/.claude/worktrees/uat/src CAP=3G $PIN /home/rohn/neuroscifi/.omc/bin/capped /home/rohn/neuroscifi/.venv/bin/python /home/rohn/neuroscifi/.claude/worktrees/uat/scripts/sleep_demo.py --part 1 --quick --out $D/demo$i.json --scratch $D/t/sd 2>&1)
  echo "run $i: $(echo "$out" | tail -1)"; echo "$out" | grep FAIL
done

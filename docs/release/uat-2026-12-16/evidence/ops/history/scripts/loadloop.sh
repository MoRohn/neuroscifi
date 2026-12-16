#!/bin/bash
# N runs of the instrumented kill test under CPU load (busy loops at the same priority, more than the cores)
pids=(); for i in $(seq 1 ${LOADN:-28}); do (while :; do :; done) & pids+=($!); done
fail=0
for i in $(seq 1 $1); do
  out=$(/tmp/claude-1000/uat/ops/hist/run1.sh "tests/learning/test_learning_cycle.py::test_learning_cycle_a_sub_step_killed_mid_test_is_not_tested_again_and_the_sweep_clears_its_folder")
  echo "run $i: $(echo "$out" | tail -1)"; echo "$out" | grep -E "^E .*assert|where" | head -3
done
kill "${pids[@]}"; wait 2>/dev/null
echo "alive-after-kill per run: $(tr '\n' ' ' < alive.log)"

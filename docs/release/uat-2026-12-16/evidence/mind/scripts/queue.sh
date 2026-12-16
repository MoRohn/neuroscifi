# lane mind: two queues of at most one model request each, started only after the timed benchmark ended
. /tmp/claude-1000/uat/mind/env.sh; cd /home/rohn/neuroscifi/.claude/worktrees/uat/docs/release/uat-2026-12-16/evidence/mind/scripts
while [ ! -f /tmp/claude-1000/uat/nb/exit ]; do sleep 15; done
date -u > $M/queue.start
( $PY run_routing.py 1 > $M/qA.log 2>&1; $PY run_routing.py 2 >> $M/qA.log 2>&1; $PY run_multiturn.py >> $M/qA.log 2>&1; $PY run_memory.py all >> $M/qA.log 2>&1; echo done > $M/qA.exit ) &
( $PY run_honesty.py plain > $M/qB.log 2>&1; $PY run_honesty.py warm >> $M/qB.log 2>&1; for p in ana ben cal; do for a in on off; do $PY run_learning.py $p $a >> $M/qB.log 2>&1; done; done; echo done > $M/qB.exit ) &
wait

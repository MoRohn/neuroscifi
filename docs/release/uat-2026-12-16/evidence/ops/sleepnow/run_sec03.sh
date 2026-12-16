#!/bin/bash
# Runs sec03_like.sh inside a fresh network namespace, as the security lane did, and collects the compact results.
# usage: run_sec03.sh RUN STDIN YES [LIMIT]
D=/home/rohn/neuroscifi/.claude/worktrees/uat/docs/release/uat-2026-12-16/evidence/ops/sleepnow
unshare -rn bash -c "ip link set lo up; $D/sec03_like.sh $*"
R=/tmp/claude-1000/uat/ops/i/$1/r; O=$D/out/$1; mkdir -p $O
cp $R/steps.tsv $R/runs.tsv $R/after.txt $O/ 2>/dev/null; cp $R/sleepnow.err $O/sleepnow.err 2>/dev/null; cp $R/sleepnow.out $O/sleepnow.out 2>/dev/null
[ -f $R/sleepnow.diag ] && cp $R/sleepnow.diag $O/
echo "== $1"; cat $O/runs.tsv; cat $O/after.txt

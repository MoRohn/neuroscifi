#!/bin/bash
# the one live run of D-V5 (lane m1): the 2026-12-11 long run's command, unchanged, on the release candidate's tree;
# started as ONE capped command (`capped bash long.sh`), one request in flight at a time; wall time and the server's request counters around it
. /tmp/claude-1000/m1/env.sh          # scratch HOME, XDG folders, TMPDIR, PYTHONPATH (this worktree's src), PY, CAPPED
cd /home/rohn/neuroscifi/.claude/worktrees/v1-m1
curl -s -m 5 http://127.0.0.1:8811/metrics | grep -E '^vllm:(request_success|prompt_tokens|generation_tokens)_total' \
    > $S/metrics.before
date -u +%s.%N > $S/wall.start
$PY -m neuroscifi.acceptance.nervous.run --run-dir $S/live --model live --i-have-the-owners-word \
    --model-db $S/ind/live.db --arms learning_off,full_owner_yes --families B,C --seeds 0,1 >> $S/live.log 2>&1
echo "exit $?" > $S/exit
date -u +%s.%N > $S/wall.end
curl -s -m 5 http://127.0.0.1:8811/metrics | grep -E '^vllm:(request_success|prompt_tokens|generation_tokens)_total' \
    > $S/metrics.after

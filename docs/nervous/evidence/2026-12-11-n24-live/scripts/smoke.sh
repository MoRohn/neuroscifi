#!/bin/bash
# one smoke round: V1's 20 development tasks on the owner's model through the product gateway (one request at a time);
# the plans the model answered are written to r$ROUND.plans.jsonl by the scratch wrapper (no request added)
. /tmp/claude-1000/s/744151788793/scratchpad/n24/env.sh
ROUND=$1
cd /home/rohn/neuroscifi/.claude/worktrees/agent-ad7b211ecbf6b77af
export N24_PLANS=$S/r$ROUND.plans.jsonl
exec $CAPPED $PY $S/smoke_wrap.py --run-dir $S/r$ROUND --model live --i-have-the-owners-word \
    --model-db $S/ind/live.db --arms learning_off --families B,C --seeds 0 --limit 10 > $S/r$ROUND.log 2>&1

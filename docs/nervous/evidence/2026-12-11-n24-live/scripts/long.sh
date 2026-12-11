#!/bin/bash
# the longer live run: one capped command, resumable (run it again with the same run dir to continue)
. /tmp/claude-1000/s/744151788793/scratchpad/n24/env.sh
cd /home/rohn/neuroscifi/.claude/worktrees/agent-ad7b211ecbf6b77af
exec $CAPPED $PY -m neuroscifi.acceptance.nervous.run --run-dir $S/live --model live --i-have-the-owners-word \
    --model-db $S/ind/live.db --arms learning_off,full_owner_yes --families B,C --seeds 0,1 >> $S/live.log 2>&1

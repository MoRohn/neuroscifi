. /tmp/claude-1000/uat/env.sh; cd /home/rohn/neuroscifi/.claude/worktrees/uat
while [ ! -f /tmp/claude-1000/uat/nb/exit ]; do sleep 20; done
for a in plain shell; do $PY docs/release/uat-2026-12-16/evidence/live/scripts/plain_loop.py /tmp/claude-1000/uat/pl/$a.jsonl $a 0,1; done
echo done > /tmp/claude-1000/uat/pl/exit

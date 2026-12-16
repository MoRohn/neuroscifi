. /tmp/claude-1000/uat/env.sh; S=/tmp/claude-1000/uat/nb; cd /home/rohn/neuroscifi/.claude/worktrees/uat
m(){ curl -s -m 5 http://127.0.0.1:8811/metrics | grep -E '^vllm:(request_success|prompt_tokens|generation_tokens)_total'; }
m > $S/metrics.before; date -u +%s > $S/wall.start
$PY -m neuroscifi.acceptance.nervous.run --run-dir $S/live --model live --i-have-the-owners-word --model-db $S/live.db --arms learning_off,full_owner_yes --families B,C --seeds 0,1 >> $S/live.log 2>&1
echo "exit $?" > $S/exit; date -u +%s > $S/wall.end; m > $S/metrics.after

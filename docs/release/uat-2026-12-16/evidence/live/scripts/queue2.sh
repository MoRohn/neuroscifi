. /tmp/claude-1000/uat/env.sh; S=/home/rohn/neuroscifi/.claude/worktrees/uat/docs/release/uat-2026-12-16/evidence/live/scripts; cd $S
while [ ! -f /tmp/claude-1000/uat/nb/exit ]; do sleep 20; done
mkdir -p /tmp/claude-1000/uat/ft; export DB=/tmp/claude-1000/uat/ft/p.db
$PY -m neuroscifi.cli init --db $DB; $PY -m neuroscifi.cli llm config --db $DB --url http://127.0.0.1:18911/v1 --model qwen3-30b-a3b-instruct-2507-fp8 --key-file $KEY
$PY -m neuroscifi.cli web config --help > /tmp/claude-1000/uat/ft/cfg.txt 2>&1
$PY fresh_tasks.py product /tmp/claude-1000/uat/ft/product.jsonl 0,1
$PY fresh_tasks.py plain /tmp/claude-1000/uat/ft/plain.jsonl 0,1
$PY fresh_tasks.py shell /tmp/claude-1000/uat/ft/shell.jsonl 0
echo done > /tmp/claude-1000/uat/ft/exit

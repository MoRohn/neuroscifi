#!/bin/bash
set -u
SS=/tmp/claude-1000/uat/security/ssrf; P=$SS/p; OUT=$1
export PYTHONPATH=/home/rohn/neuroscifi/.claude/worktrees/uat/src PY=/home/rohn/neuroscifi/.venv/bin/python S=$SS
export HOME=$SS/home XDG_CONFIG_HOME=$SS/home/.config XDG_DATA_HOME=$SS/home/.local/share XDG_STATE_HOME=$SS/home/.local/state XDG_CACHE_HOME=$SS/home/.cache TMPDIR=$SS/tmp
DB=$SS/ind/a.sqlite; rm -rf $SS/ind/a.* $SS/run/console.url
nsf() { $PY -m neuroscifi.cli "$@"; }
echo '{"default": "Alright.", "read": "casual few"}' > $SS/run/script.json
LOG=$OUT/model.jsonl SCRIPT=$SS/run/script.json $PY $P/standin_model.py 18990 & M=$!
sleep 1
{
nsf init --db $DB >/dev/null
nsf llm config --db $DB --url http://127.0.0.1:18990/v1 --reasoning >/dev/null 2>&1
nsf web config --db $DB --enable --set 'providers=[]' >/dev/null
nsf nervous grant http 127.0.0.1 --loopback --up-to outward --db $DB
nsf nervous grant http api.ssrf-stub.net --up-to outward --db $DB
nsf nervous grant http localhost --loopback --up-to outward --db $DB
nsf nervous grants --db $DB
} > $OUT/setup.txt 2>&1
nsf console --db $DB --port 18901 --url-file $SS/run/console.url > $OUT/console.out 2>&1 & C=$!
for i in $(seq 1 30); do [ -s $SS/run/console.url ] && break; sleep 0.5; done
$PY $P/drive_http_action.py $OUT > $OUT/drive_stdout.txt 2>&1
kill $C $M

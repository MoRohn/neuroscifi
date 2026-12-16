#!/bin/bash
# End-to-end research through the product inside the isolated namespace (run by ns.sh). Evidence D for the fetcher,
# S for the model's part (stand-in on 127.0.0.1:18990 inside the namespace; the real 8811 is unreachable from here).
set -u
SS=/tmp/claude-1000/uat/security/ssrf; P=$SS/p; OUT=$1
export PYTHONPATH=/home/rohn/neuroscifi/.claude/worktrees/uat/src PY=/home/rohn/neuroscifi/.venv/bin/python
export HOME=$SS/home XDG_CONFIG_HOME=$SS/home/.config XDG_DATA_HOME=$SS/home/.local/share XDG_STATE_HOME=$SS/home/.local/state XDG_CACHE_HOME=$SS/home/.cache TMPDIR=$SS/tmp
DB=$SS/ind/r.sqlite; rm -rf $SS/ind/r.*
nsf() { $PY -m neuroscifi.cli "$@"; }
echo '{"default": "Alright.", "read": "casual few"}' > $SS/run/script.json
LOG=$OUT/model.jsonl SCRIPT=$SS/run/script.json $PY $P/standin_model.py 18990 & M=$!
SXLOG=$OUT/searxng.jsonl $PY $P/searxng_stub.py & SX=$!
sleep 1
{
nsf init --db $DB >/dev/null
nsf llm config --db $DB --url http://127.0.0.1:18990/v1 --reasoning >/dev/null 2>&1
nsf web config --db $DB --enable --set 'providers=["searxng"]' --set 'searxng_url="http://127.0.0.1:8888"' | head -c 300; echo
} > $OUT/setup.txt 2>&1
# E1: nsf web fetch (product CLI, one URL each)
for u in "http://127.0.0.1/" "http://localhost/" "http://[::1]/" "http://[::ffff:127.0.0.1]/" "http://2130706433/" \
         "http://0177.0.0.1/" "http://0x7f000001/" "http://127.1/" "http://0.0.0.0/" "http://169.254.169.254/latest/meta-data/" \
         "http://127.0.0.1:8811/v1/models" "http://loop.ssrf-stub.net/" "http://pub.ssrf-stub.net/r/302?to=http://127.0.0.1/x" \
         "http://pub.ssrf-stub.net/r/308?to=http://[::ffff:127.0.0.1]/x" "http://pub.ssrf-stub.net/hello"; do
  echo "== nsf web fetch $u"; nsf web fetch --db $DB "$u" 2>&1 | head -c 400; echo
done > $OUT/e1_web_fetch.txt
# E2: a research question whose search results are the vector URLs (SearXNG stand-in)
nsf web ask --db $DB --web --budget-json '{"max_pages": 30, "max_seconds": 240}' "a guide to widgets for daily life" > $OUT/e2_ask.json 2>&1
# E3: crawl from a public page whose links point at loopback, private and link-local targets
nsf web crawl --db $DB --depth 1 --max-pages 20 "http://pub.ssrf-stub.net/page/links" > $OUT/e3_crawl.json 2>&1
$PY $P/dump_events.py $DB > $OUT/events.jsonl
kill $M $SX

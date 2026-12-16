#!/bin/bash
# `nsf sleep now --yes` on a standard (core) install with sleep ON, against the ops stand-in (BASE 27800), watched.
# usage: [CONTEND=N] setup_like.sh RUN FAULT(ok|hang|slow) START(0|1) LEARN(0|1) [TICKS=3]
#   START=1: `nsf start` runs on the same individual (worker + the sleep tick 2 min after start); sleep now is timed to
#   meet that first tick. Afterwards TICKS more `nsf sleep tick` passes, each watched, then status and integrity.
set -u
RUN=$1 FAULT=$2 START=$3 LEARN=$4 TICKS=${5:-3}; BASE=27800
E=/home/rohn/neuroscifi/.claude/worktrees/uat/docs/release/uat-2026-12-16/evidence
rm -rf /tmp/claude-1000/uat/ops/i/$RUN; export UAT_WEB_PORT=$((BASE+7)); . /tmp/claude-1000/uat/ops/bin/env.sh $RUN
export PYSPY=/tmp/claude-1000/uat/ops/pyspy/bin/py-spy R=$UATI/r; mkdir -p $R; . $E/ops/sleepnow/watch.sh
curl -s "127.0.0.1:$BASE/fault?svc=all&mode=ok" >/dev/null
nsf setup --core --yes --model-url http://127.0.0.1:$((BASE+1))/v1 --bind 127.0.0.1 --port 27820 --setup-port 27821 > $R/setup.txt 2>&1 || echo "setup rc=$?" >> $R/setup.txt
S=$XDG_CONFIG_HOME/neuroscifi/setup.json
$PY - $S <<'PY'
import json, os, sys
p = sys.argv[1]; d = json.load(open(p))
def fix(o):   # the console's default port 8766 may be taken by other lanes: add --port 27822 to its argv
    if isinstance(o, dict):
        for v in o.values(): fix(v)
    elif isinstance(o, list):
        if "console" in o and "--port" not in o and all(isinstance(x, str) for x in o): o += ["--port", "27822"]
        else:
            for v in o: fix(v)
fix(d); json.dump(d, open(p, "w"), indent=2); os.chmod(p, 0o600)
PY
DB=$XDG_DATA_HOME/neuroscifi/individual.sqlite
nsf web config --db $DB --set "searxng_url=\"http://127.0.0.1:$((BASE+6))\"" >/dev/null
echo k > $UATI/memkey; chmod 600 $UATI/memkey
nsf web memory config --db $DB --enable --embed-url http://127.0.0.1:$((BASE+2))/v1 --rerank-url http://127.0.0.1:$((BASE+3))/v1 --key-file $UATI/memkey >/dev/null 2>&1
# a little of everything sleep reads: talk turns, a forget, a checkpoint
$PY - $DB <<'PY'
import sys, time
from neuroscifi.instance import store
from neuroscifi.dialogue import turn, cli
db = store.open_existing(sys.argv[1])
outs = [turn.answer(db, t, time.time(), surface="console") for t in
        ("my landlord Quexbridge is threatening me", "I like long walks by the river", "remind me that tea is at four")]
cli.change(db, "owner", {"forget": outs[0]["turn"]}, time.time()); print("turns", [o["kind"] for o in outs])
PY
nsf checkpoint create --db $DB >/dev/null 2>&1
nsf sleep config --db $DB --on > $R/sleepcfg.txt 2>&1; nsf sleep schedule --db $DB --daily 00:00-23:59 >> $R/sleepcfg.txt 2>&1
[ "$LEARN" = 1 ] && nsf learning config --db $DB --mode propose >> $R/sleepcfg.txt 2>&1
case $FAULT in hang) curl -s "127.0.0.1:$BASE/fault?svc=all&mode=hang" >/dev/null;; slow) curl -s "127.0.0.1:$BASE/fault?svc=all&mode=slow&delay=40" >/dev/null;; esac
SP=""
if [ "$START" = 1 ]; then
  (CAP=2G setsid /home/rohn/neuroscifi/.omc/bin/capped $PY -m neuroscifi.cli start --no-browser > $R/start.log 2>&1 &)
  sleep 3; SP=$(for p in /proc/[0-9]*; do tr '\0' ' ' < $p/cmdline 2>/dev/null | grep -q "^$PY -m neuroscifi.cli start --no-browser" && grep -q "HOME=$HOME" $p/environ 2>/dev/null && basename $p; done | head -1)
  echo "supervisor $SP" >> $R/setup.txt; sleep 112        # the first sleep tick is 2 min after start
fi
watch_run sleepnow null 125 $PY -m neuroscifi.cli sleep now --db $DB --yes
for i in $(seq $TICKS); do watch_run tick$i null 125 $PY -m neuroscifi.cli sleep tick --db $DB; done
# contention: CONTEND rounds of `sleep now --yes` and two `sleep tick` started together on the same individual
for k in $(seq ${CONTEND:-0}); do
  watch_run cnow$k null 125 $PY -m neuroscifi.cli sleep now --db $DB --yes & a=$!
  watch_run ctickA$k null 125 $PY -m neuroscifi.cli sleep tick --db $DB & b=$!
  watch_run ctickB$k null 125 $PY -m neuroscifi.cli sleep tick --db $DB & c=$!
  wait $a $b $c
done
{ echo "integrity: $($PY -c "import sqlite3,sys; print(sqlite3.connect(sys.argv[1]).execute('PRAGMA integrity_check').fetchone()[0])" $DB)"
  echo "cycles: $($PY -c "import sqlite3,sys; print(sqlite3.connect(sys.argv[1]).execute('select id,trigger,state,close_reason,holder from sleep_cycles').fetchall())" $DB)"
  echo "steps: $($PY -c "import sqlite3,sys; print(sqlite3.connect(sys.argv[1]).execute(\"select phase||'.'||step||':'||state||':'||tries||coalesce(':'||nullif(reason,''),'') from sleep_steps order by rowid\").fetchall())" $DB 2>&1 | cut -c1-900)"
  echo "status: $(timeout 120 $PY -m neuroscifi.cli sleep status --db $DB 2>&1 | tr '\n' ' ' | cut -c1-400)"
  echo "next sleep now --yes: $(timeout 300 $PY -m neuroscifi.cli sleep now --db $DB --yes 2>&1 < /dev/null | tr '\n' ' ' | cut -c1-300)"
  echo "standin model calls: $(curl -s 127.0.0.1:$BASE/state | $PY -c 'import json,sys; print(json.load(sys.stdin)["counts"])')"
  echo "start supervisor alive at end: $([ -n "$SP" ] && kill -0 $SP 2>/dev/null && echo yes || echo no-or-none)"; } > $R/after.txt
[ -n "$SP" ] && { kill -TERM $SP; sleep 5; tail -3 $R/start.log > $R/start.tail; }
curl -s "127.0.0.1:$BASE/fault?svc=all&mode=ok" >/dev/null
O=$E/ops/sleepnow/out/$RUN; mkdir -p $O; cp $R/runs.tsv $R/after.txt $R/sleepcfg.txt $O/; for f in $R/*.diag $R/start.tail; do [ -f $f ] && cp $f $O/; done
head -c 2000 $R/sleepnow.out > $O/sleepnow.out; cp $R/sleepnow.err $O/
echo "== $RUN"; cat $O/runs.tsv; cat $O/after.txt

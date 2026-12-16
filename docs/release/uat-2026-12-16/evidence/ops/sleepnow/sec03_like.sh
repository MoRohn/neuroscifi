#!/bin/bash
# The security lane's SEC-03 sequence (evidence/security/probes2/sec03_lifecycle.sh), step for step, on a fresh scratch
# individual, with each step timed and `nsf sleep now` watched (watch.sh). Run inside `unshare -rn` like the original.
# usage: sec03_like.sh RUN STDIN(null|pipe) YES(0|1) [LIMIT=125]
set -u
RUN=$1 STDIN=$2 YES=$3 LIMIT=${4:-125}
E=/home/rohn/neuroscifi/.claude/worktrees/uat/docs/release/uat-2026-12-16/evidence
export UATI=/tmp/claude-1000/uat/ops/i/$RUN; rm -rf $UATI; mkdir -p $UATI/home $UATI/tmp
export HOME=$UATI/home XDG_CONFIG_HOME=$UATI/home/.config XDG_DATA_HOME=$UATI/home/.local/share \
  XDG_STATE_HOME=$UATI/home/.local/state XDG_CACHE_HOME=$UATI/home/.cache TMPDIR=$UATI/tmp
export PYTHONPATH=/home/rohn/neuroscifi/.claude/worktrees/uat/src PY=/home/rohn/neuroscifi/.venv/bin/python
export PYSPY=/tmp/claude-1000/uat/ops/pyspy/bin/py-spy R=$UATI/r; mkdir -p $R
. $E/ops/sleepnow/watch.sh
nsf(){ $PY -m neuroscifi.cli "$@"; }
DB=$UATI/i.sqlite; T=$R/steps.tsv
st(){ local a=$(date +%s.%N); "$@"; local rc=$?; printf "%s\t%.2f\trc=%s\n" "$*" "$(awk "BEGIN{print $(date +%s.%N)-$a}")" $rc | cut -c1-200 >> $T; }
LOG=$R/model.jsonl SCRIPT=$R/script.json $PY $E/security/probes/standin_model.py 18991 & M=$!
echo '{"default":"Sounds hard.","read":"casual few"}' > $R/script.json; sleep 1
st nsf init --db $DB >/dev/null; st nsf llm config --db $DB --url http://127.0.0.1:18991/v1 --reasoning >/dev/null
W=Quexbridge$RANDOM
st $PY - "$DB" "$W" <<'PY'
import sys, time
from neuroscifi.instance import store
from neuroscifi.dialogue import turn
db = store.open_existing(sys.argv[1]); out = turn.answer(db, f"my landlord {sys.argv[2]} is threatening me", time.time(), surface="console")
open(sys.argv[1] + ".turn", "w").write(out["turn"]); print("turn", out["kind"])
PY
st nsf checkpoint create --db $DB >/dev/null
st $PY - "$DB" <<'PY'
import sys, time
from neuroscifi.instance import store
from neuroscifi.dialogue import cli
db = store.open_existing(sys.argv[1]); cli.change(db, "owner", {"forget": open(sys.argv[1] + ".turn").read()}, time.time()); print("forgotten")
PY
st nsf sweep --db $DB >/dev/null 2>&1
st nsf web tick --db $DB --queue >/dev/null 2>&1
st nsf resources idle tick --db $DB >/dev/null 2>&1 || nsf resources --help >/dev/null
if [ "$YES" = 1 ]; then watch_run sleepnow $STDIN $LIMIT $PY -m neuroscifi.cli sleep now --db $DB --yes
else watch_run sleepnow $STDIN $LIMIT $PY -m neuroscifi.cli sleep now --db $DB; fi
# afterwards: is the individual intact, and is a cycle left open so the next `sleep now` refuses?
{ echo "integrity: $($PY -c "import sqlite3,sys; print(sqlite3.connect(sys.argv[1]).execute('PRAGMA integrity_check').fetchone()[0])" $DB)"
  echo "cycles: $($PY -c "import sqlite3,sys; print(sqlite3.connect(sys.argv[1]).execute('select id,trigger,state,close_reason,holder,lease_until from sleep_cycles').fetchall())" $DB)"
  echo "doctor: $(timeout 120 $PY -m neuroscifi.cli doctor --db $DB 2>/dev/null | $PY -c "import json,sys; c=json.load(sys.stdin)['checks']; print('not ok:', [(x['name'], x['status']) for x in c if x['status'] != 'ok'] or 'none', len(c), 'checks')")"
  echo "next sleep now --yes: $(timeout 300 $PY -m neuroscifi.cli sleep now --db $DB --yes 2>&1 < /dev/null | tr '\n' ' ' | cut -c1-300)"
  echo "model calls during the run: $(wc -l < $R/model.jsonl)"; } > $R/after.txt
kill $M

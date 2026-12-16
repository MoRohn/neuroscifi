#!/bin/bash
# SEC-03 follow-up (D): after a conversation forget, which passes rewrite or remove the stale archive by themselves?
# Runs with no network (unshare -rn); stand-in model on loopback inside the namespace.
. /tmp/claude-1000/uat/security/env.sh; set -u
R=$S/sec03; rm -rf $R; mkdir -p $R; DB=$R/i.sqlite
nsf(){ $PY -m neuroscifi.cli "$@"; }
LOG=$R/model.jsonl SCRIPT=$R/script.json $PY $S/standin_model.py 18991 & M=$!
echo '{"default":"Sounds hard.","read":"casual few"}' > $R/script.json; sleep 1
nsf init --db $DB >/dev/null; nsf llm config --db $DB --url http://127.0.0.1:18991/v1 --reasoning >/dev/null
W=Quexbridge$RANDOM
$PY - "$DB" "$W" <<'PY'
import sys, time
from neuroscifi.instance import store
from neuroscifi.dialogue import turn
db = store.open_existing(sys.argv[1]); out = turn.answer(db, f"my landlord {sys.argv[2]} is threatening me", time.time(), surface="console")
open(sys.argv[1] + ".turn", "w").write(out["turn"]); print("turn", out["kind"])
PY
nsf checkpoint create --db $DB >/dev/null
$PY - "$DB" <<'PY'
import sys, time
from neuroscifi.instance import store
from neuroscifi.dialogue import cli
db = store.open_existing(sys.argv[1]); cli.change(db, "owner", {"forget": open(sys.argv[1] + ".turn").read()}, time.time()); print("forgotten")
PY
check(){ A=$(ls $R/i.checkpoints/*.nsfa 2>/dev/null); n=0; for a in $A; do nsf archive unpack $a $R/u.bin >/dev/null 2>&1; n=$((n+$(grep -c -a $W $R/u.bin))); rm -f $R/u.bin; done
  echo "$1: archives=$(echo $A | wc -w) status=$(nsf checkpoint list --db $DB 2>/dev/null | grep -o '"status": "[a-z]*"' | tr '\n' ' ') word_hits=$n"; }
check "after Forget this"
nsf sweep --db $DB >/dev/null 2>&1; check "after nsf sweep (nightly unit's first step)"
nsf web tick --db $DB --queue >/dev/null 2>&1; check "after nsf web tick --queue (nsf start's 15-min pass)"
nsf resources idle tick --db $DB >/dev/null 2>&1 || nsf resources --help >/dev/null; check "after idle tick attempt"
nsf sleep now --db $DB >/dev/null 2>&1; check "after nsf sleep now"
nsf checkpoint rebuild --db $DB --policy cold >/dev/null 2>&1; check "after nsf checkpoint rebuild (nightly unit, deploy/install.sh only)"
kill $M

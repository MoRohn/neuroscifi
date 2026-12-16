#!/bin/bash
# Stop `nsf sleep now --yes` part-way (SIGINT = Ctrl-C, SIGTERM) at several moments on a sleep-on individual made by
# setup_like.sh; after each: what it said, the cycle row, integrity, and whether the next tick / sleep now refuses.
# usage: kill_mid.sh RUN   (RUN = an individual setup_like.sh made)
set -u; RUN=$1; . /tmp/claude-1000/uat/ops/bin/env.sh $RUN; DB=$XDG_DATA_HOME/neuroscifi/individual.sqlite
q(){ $PY -c "import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); print(c.execute('PRAGMA integrity_check').fetchone()[0], c.execute('select state,close_reason,holder<>\'\',round(lease_until-strftime(\'%s\',\'now\')) from sleep_cycles order by opened_at desc limit 1').fetchall())" $DB; }
for sig in INT TERM; do for d in ${DELAYS:-0.5 0.6 0.7 0.8 0.9}; do
  env --default-signal=INT $PY -m neuroscifi.cli sleep now --db $DB --yes < /dev/null > /tmp/claude-1000/uat/ops/i/$RUN/km.out 2> /tmp/claude-1000/uat/ops/i/$RUN/km.err & P=$!
  sleep $d; kill -$sig $P 2>/dev/null; wait $P; rc=$?
  said=$(tail -1 /tmp/claude-1000/uat/ops/i/$RUN/km.err | cut -c1-90); out=$(tr '\n' ' ' < /tmp/claude-1000/uat/ops/i/$RUN/km.out | cut -c1-60)
  after=$(q); t=$($PY -m neuroscifi.cli sleep tick --db $DB 2>&1 | tr '\n' ' ' | cut -c1-110)
  n=$($PY -m neuroscifi.cli sleep now --db $DB --yes < /dev/null 2>&1 | tr '\n' ' ' | cut -c1-110)
  printf "SIG%s at %ss: rc=%s out=[%s] err=[%s] after=%s | tick: %s | next now: %s | final=%s\n" $sig $d $rc "$out" "$said" "$after" "$t" "$n" "$(q)"
done; done

cd /tmp/claude-1000/uat/ops/data; bash reset1.sh; . ./ctl.sh data1; D=$HOME/.local/share/neuroscifi; DB=$D/individual.sqlite
nstart >/dev/null; for m in walmarkone walmarktwo walmarkthree; do api POST /api/web/tasks "{\"objective\": \"Note $m please\"}" > /dev/null; done
kill -9 $(npids | awk '{print $1}'); sleep 1; ls -la $DB-wal | awk '{print "wal bytes", $5}'
echo "turns in main+wal: $(sqlite3 "file:$DB?mode=ro" 'select count(*) from dialogue_turns' 2>&1)"
cp $DB-wal $UATI/saved.wal; rm -f $DB-wal $DB-shm
echo "turns after WAL deleted: $(sqlite3 "file:$DB?mode=ro" 'select count(*) from dialogue_turns' 2>&1)  integrity: $(sqlite3 "file:$DB?mode=ro" 'pragma integrity_check' 2>&1 | head -3 | tr '\n' ' ')"
$PY -m neuroscifi.cli doctor --db $DB 2>&1 | grep -B2 '"fail"' | grep detail | cut -c1-200
nstart; sleep 2; grep -v "^\[pocket\]" $UATI/start.log | grep -i "lost\|wal\|crash\|interrupt\|damag\|error" | cut -c1-200 | head; echo "self: $(curl -s -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $T" 127.0.0.1:27612/api/self)"
for w in walmarkone walmarktwo walmarkthree; do echo "$w: $(sqlite3 "file:$DB?mode=ro" "select count(*) from dialogue_turns where said like '%$w%'")"; done
nstop

cd /tmp/claude-1000/uat/ops/data; bash reset1.sh; . ./ctl.sh data1; D=$HOME/.local/share/neuroscifi
chmod a-w $D/individual.sqlite $D/individual.sqlite-wal $D/individual.sqlite-shm 2>/dev/null; chmod a-w $D; ls -ld $D
echo "== doctor"; $PY -m neuroscifi.cli doctor --db $D/individual.sqlite 2>&1 | grep -B2 '"fail"\|"warn"' | grep detail | cut -c1-250
echo "== start"; nstart; sleep 3; grep -v "^\[console\]   \|^\[pocket\]  \|^\[research\]   \|^ *\^" $UATI/start.log | cut -c1-250 | head -20
echo "-- self"; curl -s -m 10 -o /dev/null -w "%{http_code}\n" -H "Authorization: Bearer $T" 127.0.0.1:27612/api/self
echo "-- remark"; TMO=30 api POST /api/web/tasks '{"objective": "Hello read only"}' | head -c 300; echo
echo "-- memory"; timeout 30 $PY -m neuroscifi.cli memory evidence 2>&1 | head -c 200; echo
nstop; chmod u+w $D $D/individual.sqlite*; 

# usage: bash damage.sh SCENARIO   (resets data1 home from home.good, damages, starts, probes, stops)
cd /tmp/claude-1000/uat/ops/data; . ./ctl.sh data1
S=$1; D=$HOME/.local/share/neuroscifi; DB=$D/individual.sqlite; OUT=dmg_$S.txt
rm -rf $HOME; cp -a $UATI/home.good $HOME; rm -f $HOME/.local/share/neuroscifi/restored.sqlite
case $S in
  truncate) truncate -s 1000000 $DB ;;
  flipmid)  $PY -c "import sys;f=open('$DB','r+b');f.seek(1200000);b=bytearray(f.read(4096));f.seek(1200000);f.write(bytes(x^0xA5 for x in b))" ;;
  fliphdr)  $PY -c "f=open('$DB','r+b');f.seek(16);f.write(b'\xff\xff\xee\xee')" ;;
  flipschema) $PY -c "f=open('$DB','r+b');f.seek(4096+200);b=bytearray(f.read(1500));f.seek(4096+200);f.write(bytes(x^0x5A for x in b))" ;;
  deldb)    rm -f $DB $DB-wal $DB-shm ;;
  zero)     : > $DB ;;
esac
{ echo "== scenario $S"; ls -la $D | grep individual.sqlite; 
  echo "== doctor"; timeout 60 $PY -m neuroscifi.cli doctor --db $DB 2>&1 | head -c 1500; echo
  echo "== start"; nstart; sleep 3; echo "-- start.log"; head -c 2500 $UATI/start.log; echo
  echo "-- processes"; npids | cut -c1-90
  echo "-- console /api/self"; curl -s -m 10 -o /dev/null -w "%{http_code}\n" -H "Authorization: Bearer $T" 127.0.0.1:27612/api/self
  echo "-- remark"; TMO=30 api POST /api/web/tasks '{"objective": "Hello after damage"}' | head -c 300; echo
  echo "-- nsf web tasks"; timeout 30 $PY -m neuroscifi.cli web tasks 2>&1 | head -c 400; echo
  nstop; } > $OUT 2>&1
echo done $S

# run inside: unshare -rm sh diskfull.sh   (tmpfs of 70 MiB holding a copy of data1's individual, filled to ~1 MiB free)
T=/tmp/claude-1000/uat/ops/i/tiny; mkdir -p $T; mount -t tmpfs -o size=70m tmpfs $T
cd /tmp/claude-1000/uat/ops/data; . ./ctl.sh data1
G=$UATI/home.good/.local/share/neuroscifi; mkdir -p $T/d; cp $G/individual.sqlite $G/individual.sqlite.spark-key $T/d/; chmod 700 $T/d
DB=$T/d/individual.sqlite; export NSF_DB=$DB
fill() { rm -f $T/filler; dd if=/dev/zero of=$T/filler bs=1M count=200 2>/dev/null; df -k $T | tail -1; }
run() { echo "-- $*"; timeout 60 $PY -m neuroscifi.cli "$@" > /tmp/claude-1000/uat/ops/i/df.out 2>&1; echo "rc=$?"; head -c 400 /tmp/claude-1000/uat/ops/i/df.out | tr '\n' ' '; echo; }
for free_kb in 1024 0; do
  fill; [ $free_kb -gt 0 ] && { rm -f $T/filler; dd if=/dev/zero of=$T/filler bs=1K count=$(( $(df -k $T | tail -1 | awk '{print $4}') - free_kb )) 2>/dev/null; }; df -k $T | tail -1
  run knowledge assert "Disk test statement $free_kb with a long tail $(head -c 3000 /dev/zero | tr '\0' x)"
  run observe ep1 dfobs$free_kb camera 1 1 cam-a
  run talk "A remark while the disk is nearly full $free_kb"
  run checkpoint create --policy fast
  run forget knowledge 2
done
echo "== space returns"; rm -f $T/filler; df -k $T | tail -1
sqlite3 $DB "pragma integrity_check" ; run knowledge assert "After space returned"; run doctor --db $DB
$PY -I snap.py $DB | $PY -c "import json,sys; d=json.load(sys.stdin); print({k:d[k][0] for k in ('web_knowledge','evidence','dialogue_turns','checkpoints')}, d['_integrity'])"

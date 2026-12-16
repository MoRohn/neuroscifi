cd /tmp/claude-1000/uat/ops/data
ARCH=/tmp/claude-1000/uat/ops/i/data1/home.good/.local/share/neuroscifi/individual.checkpoints/checkpoint-20261216T182653Z-63.nsfa
mkdir -p /tmp/claude-1000/uat/ops/i/data2/carry; cp $ARCH /tmp/claude-1000/uat/ops/i/data2/carry/
. ./mk.sh data2 > /dev/null
. ./ctl.sh data2; D=$HOME/.local/share/neuroscifi
echo "== try checkpoint restore of a foreign archive by path"; nsf checkpoint restore /tmp/claude-1000/uat/ops/i/data2/carry/*.nsfa $D/r.sqlite 2>&1 | head -c 300; echo
echo "== unpack over the fresh individual"; mv $D/individual.sqlite $D/fresh.sqlite; rm -f $D/individual.sqlite-wal $D/individual.sqlite-shm
nsf archive unpack /tmp/claude-1000/uat/ops/i/data2/carry/*.nsfa $D/individual.sqlite; echo "rc=$?"; ls -la $D/individual.sqlite
$PY -I snap.py $D/individual.sqlite > s_newmachine.json
python3 cmp.py s_live_after_forget.json s_newmachine.json belief_revisions,web_knowledge,web_tasks,evidence,dialogue_turns,epochs,_integrity
nstart; sleep 3; grep -v "^\[pocket\]" $UATI/start.log | head -12 | cut -c1-200
echo "-- self"; api GET /api/self | head -c 150; echo
echo "-- tasks"; api GET /api/web/tasks | $PY -c "import json,sys; d=json.load(sys.stdin); t=d if isinstance(d,list) else d.get('tasks',d.get('items',[])); print(len(t), [x.get('status') for x in t][:6])"
echo "-- knowledge"; nsf web knowledge | $PY -c "import json,sys; print(json.load(sys.stdin)['count'])"
echo "-- remark"; api POST /api/web/tasks '{"objective": "Hello on the new machine"}' | head -c 120; echo
echo "-- checkpoint list (registry from archive)"; nsf checkpoint list | $PY -c "import json,sys; print([(c['id'],c['status'],c['path'][-40:]) for c in json.load(sys.stdin)])"
echo "-- new checkpoint"; nsf checkpoint create --policy fast | $PY -c "import json,sys; d=json.load(sys.stdin); print(d['id'], d['status'])"
echo "-- web/memory/voice settings carried?"; nsf web status 2>&1 | head -c 300; echo
nstop

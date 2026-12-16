# whole-machine clock jump while a research task runs (all processes read UAT_CLOCK_FILE). usage: bash midtask_jump.sh NAME
E=$(dirname $0); . $E/ctl.sh $1; unset UAT_CLOCK_OFFSET UAT_CLOCK_ONLY; export UAT_CLOCK_FILE=$UATI/off; echo 0 > $UATI/off
nstart > /dev/null; export T; D="$PY -I $E/drv.py"
for j in 86400 -86400 -31536000 17280000; do
  echo 0 > $UATI/off; sleep 1
  id=$($D ask "What is the melting point of metal $j?" | $PY -c 'import json,sys;print(json.load(sys.stdin)["id"])'); sleep 0.4; echo $j > $UATI/off
  $D wait $id 60 > /dev/null; sleep 2
  echo "== jump $j s 0.4 s after asking: $($PY -I -c "
import sqlite3,sys,time;d=sqlite3.connect('file:'+sys.argv[1]+'?mode=ro',uri=True);n=time.time()
r=d.execute('select status, substr(error,1,150), started_at-created_at, finished_at-started_at, lease_holder from web_tasks where id=?',(sys.argv[2],)).fetchone();print([round(x) if isinstance(x,float) else x for x in r])
print('   events:', [r[0] for r in d.execute('select kind from web_events where task_id=? order by id',(sys.argv[2],))][:40])" $DB $id)"
done
echo "processes alive: $(npids | wc -l)"; grep -ci traceback $UATI/start.log; nstop > /dev/null

# worker-only clock skew: console + Pocket at true time, `web work` offset. usage: bash skew.sh NAME OFFSET...
E=$(dirname $0); . $E/ctl.sh $1; shift; D="$PY -I $E/drv.py"
for off in "$@"; do
  export UAT_CLOCK_ONLY="web work" UAT_CLOCK_OFFSET=$off; nstart >/dev/null; export T
  id=$($D ask "What is the area of country number $off?" | $PY -c 'import json,sys;print(json.load(sys.stdin)["id"])')
  $D wait $id 40 > /dev/null; sleep 12
  echo "== worker offset $off s: task [status, error, created-now, started-created, finished-started, updated-now, lease_expires-now]"
  $PY -I -c "
import sqlite3,sys,time;d=sqlite3.connect('file:'+sys.argv[1]+'?mode=ro',uri=True);n=time.time()
r=d.execute('select status, error, created_at-?, started_at-created_at, finished_at-started_at, updated_at-?, lease_expires_at-? from web_tasks where id=?',(n,n,n,sys.argv[2])).fetchone();print('  ',[round(x) if isinstance(x,float) else x for x in r])" $DB $id
  $D raw /api/web/status 1000000 | $PY -c 'import json,sys;w=json.load(sys.stdin).get("worker");import time;print("   /api/web/status worker:", {k:(round(v-time.time()) if k=="beat_at" and v else v) for k,v in w.items()})'
  $D raw /api/web/resume 1000000 | $PY -c 'import json,sys;r=json.load(sys.stdin);print("   resume task:", r.get("task_id"), "kind", r.get("kind"))'
  echo "   newest task in /api/web/tasks: $($D raw /api/web/tasks 1000000 | $PY -c 'import json,sys;print(json.load(sys.stdin)[0]["objective"])')"
  nstop >/dev/null
done

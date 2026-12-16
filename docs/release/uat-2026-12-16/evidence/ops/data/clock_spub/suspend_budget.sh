# a forward clock step of J s (as a suspend/resume or NTP step) 0.4 s into a research task, then two more questions
# at the new time. usage: bash suspend_budget.sh NAME J
E=$(dirname $0); . $E/ctl.sh $1; unset UAT_CLOCK_OFFSET UAT_CLOCK_ONLY; export UAT_CLOCK_FILE=$UATI/off; echo 0 > $UATI/off
nstart > /dev/null; export T; D="$PY -I $E/drv.py"
id=$($D ask "What is the melting point of iron?" | $PY -c 'import json,sys;print(json.load(sys.stdin)["id"])'); sleep 0.4; echo $2 > $UATI/off
$D wait $id 60 | $PY -c 'import json,sys;l=sys.stdin.read();t=json.loads(l.split(":",1)[1]);print("task:",t["status"],"usage.seconds",t["usage"]["seconds"],"pages",t["usage"]["pages"])'
$D ask "What is the melting point of copper?" | cut -c1-200
$D ask "What is the melting point of gold?" | cut -c1-200
$PY -m neuroscifi.cli web budget --db $DB 2>&1 | grep -i -m6 "second\|active\|used" ; nstop > /dev/null

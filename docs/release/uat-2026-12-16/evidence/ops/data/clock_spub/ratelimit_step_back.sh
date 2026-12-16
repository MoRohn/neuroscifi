# whole-machine clock stepped back J s after a research task: the next questions' reads fail "rate_limited" until the
# worker restarts. usage: bash ratelimit_step_back.sh NAME J   (NAME made by mk.sh)
E=$(dirname $0); . $E/ctl.sh $1; unset UAT_CLOCK_OFFSET UAT_CLOCK_ONLY; export UAT_CLOCK_FILE=$UATI/off; echo 0 > $UATI/off
D="$PY -I $E/drv.py"
q() { id=$($D ask "$1" | $PY -c 'import json,sys;print(json.load(sys.stdin)["id"])'); $D wait $id 60 > /dev/null
  echo "  [clock $(cat $UATI/off) s] $1 -> $($PY -I -c "import sqlite3,sys;print(sqlite3.connect(sys.argv[1]).execute('select status, error from web_tasks where id=?',(sys.argv[2],)).fetchone())" $DB $id)"; }
nstart > /dev/null; export T
q "What is the population of Oslo?"; q "What is the population of Bergen?"
echo $2 > $UATI/off; sleep 1; q "What is the population of Narvik?"; q "What is the population of Bodo?"
echo "  -- restart nsf start (clock still $2 s)"; nstop > /dev/null; nstart > /dev/null; q "What is the population of Alta?"
nstop > /dev/null

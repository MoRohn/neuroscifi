# item 6a: S-pub 1.0.0 opens an individual made and used by S-main (schema 39). usage: bash spub_open_newer.sh NAME
E=$(dirname $0); . $E/ctl.sh $1 /tmp/claude-1000/uat/ops/i/spub/src; unset UAT_CLOCK_FILE UAT_CLOCK_OFFSET UAT_CLOCK_ONLY
$PY -c "import neuroscifi;print('software', neuroscifi.__version__, neuroscifi.__file__)"
run() { echo "\$ nsf $*"; timeout 60 $PY -m neuroscifi.cli "$@" > $UATI/o.txt 2>&1; rc=$?; head -c 700 $UATI/o.txt; echo; echo "rc=$rc"; }
run doctor --db $DB
run birth --db $DB
run memory evidence --db $DB
run checkpoint list --db $DB
run web tasks --db $DB
run knowledge list --db $DB
run sweep --db $DB
run web work --db $DB --once
echo "\$ nsf start (S-pub, 20 s)"; (CAP=2G setsid /home/rohn/neuroscifi/.omc/bin/capped $PY -m neuroscifi.cli start --no-browser > $UATI/start_spub.log 2>&1 &); sleep 20
echo "processes:"; npids | cut -c1-110; echo "console http: $(curl -s -o /dev/null -w '%{http_code}' -m 3 127.0.0.1:27672/)"; head -c 1500 $UATI/start_spub.log; echo; nstop

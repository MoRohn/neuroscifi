cd /tmp/claude-1000/uat/ops/data; bash reset1.sh; . ./ctl.sh data1
L() { nsf checkpoint list | python3 -c "import json,sys; print([(c['id'], c['status']) for c in json.load(sys.stdin)])"; }
nsf checkpoint rebuild --policy fast > /dev/null 2>&1; L
echo "-- forget one turn via CLI talk"; nsf talk --help | grep -i -A1 forget | head -4
nsf talk --forget 2>&1 | head -c 200; echo; L
echo "-- rewrite"; nsf checkpoint rewrite 2>&1 | head -c 500; echo; L

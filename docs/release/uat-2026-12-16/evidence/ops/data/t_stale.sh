cd /tmp/claude-1000/uat/ops/data; bash reset1.sh; . ./ctl.sh data1
L() { nsf checkpoint list | python3 -c "import json,sys; print([(c['id'], c['status']) for c in json.load(sys.stdin)])"; }
nsf checkpoint rebuild --policy fast 2>&1 | head -c 300; echo; L
echo "-- forget epoch ep1"; nsf forget epoch ep1 2>&1 | python3 -c "import json,sys; d=json.load(sys.stdin); print({k:v for k,v in d.items() if k!='effects'}, d['effects'].get('checkpoints_stale'))"; L
echo "-- talk forget via CLI"; nsf talk --forget 2>&1 | head -c 400; echo; L

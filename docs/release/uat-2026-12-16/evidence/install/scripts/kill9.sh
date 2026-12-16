# kill -9 an S-main command while it upgrades an S-pub individual (schema 38 -> 39), several times, then let it finish
OLD=~/spub/.venv/bin/nsf; NEW=~/.local/share/neuroscifi/app/.venv/bin/nsf; PY=~/.local/share/neuroscifi/app/.venv/bin/python
rm -rf /tmp/k /tmp/tpl; mkdir -p /tmp/k /tmp/tpl; cd /tmp/k
$OLD init --db /tmp/tpl/ind.sqlite >/dev/null 2>&1
for i in 1 2 3; do $OLD knowledge assert --db /tmp/tpl/ind.sqlite "Fact number $i of the kill test." >/dev/null 2>&1; done
$OLD config --db /tmp/tpl/ind.sqlite --artifact-max-mib 512 >/dev/null 2>&1
for n in 1 2 3; do head -c 120000000 /dev/urandom > /tmp/big$n.bin; $OLD artifact add --db /tmp/tpl/ind.sqlite /tmp/big$n.bin >/dev/null 2>&1; rm /tmp/big$n.bin; done
$PY -I /tmp/dbstat.py /tmp/tpl/ind.sqlite > /tmp/tpl/before.json
du -sh /tmp/tpl; head -c 120 /tmp/tpl/before.json; echo
for delay in 0.3 0.8 1.5 2.5 4; do
  rm -rf /tmp/k; cp -a /tmp/tpl /tmp/k
  $NEW knowledge evolution --db /tmp/k/ind.sqlite >/tmp/k/out.txt 2>&1 & P=$!
  sleep $delay; kill -9 $P 2>/dev/null; wait $P 2>/dev/null
  V=$($PY -I -c "import sqlite3;print(sqlite3.connect('file:/tmp/k/ind.sqlite?mode=ro',uri=True).execute('pragma user_version').fetchone()[0])")
  echo "delay $delay: killed; schema $V; checkpoint files: $(ls /tmp/k/ind.checkpoints 2>/dev/null | tr '\n' ' ')"
  # kill again during the next run, then finish
  $NEW knowledge evolution --db /tmp/k/ind.sqlite >/tmp/k/out2.txt 2>&1 & P=$!; sleep $delay; kill -9 $P 2>/dev/null; wait $P 2>/dev/null
  $NEW knowledge evolution --db /tmp/k/ind.sqlite >/tmp/k/out3.txt 2>&1; rc=$?
  $PY -I /tmp/dbstat.py /tmp/k/ind.sqlite > /tmp/k/after.json
  $PY -I - <<'PY'
import json
a=json.load(open('/tmp/tpl/before.json')); b=json.load(open('/tmp/k/after.json'))
lost={t:(a['tables'][t],b['tables'].get(t)) for t in a['tables'] if a['tables'][t]!=b['tables'].get(t)}
print('   final schema', b['user_version'], 'integrity', b['integrity'], 'changed counts', lost)
PY
  echo "   final rc=$rc; checkpoints: $(ls -la /tmp/k/ind.checkpoints 2>/dev/null | awk 'NR>3{print $5, $9}' | tr '\n' ' ')"
  grep -hE 'Safety|Upgrading|unfinished|left' /tmp/k/out.txt /tmp/k/out2.txt /tmp/k/out3.txt | cut -c1-160 | sort | uniq -c
done

T=/tmp/claude-1000/uat/head; O=/tmp/claude-1000/uat/suite; H=/tmp/claude-1000/h9; mkdir -p $O $H /tmp/claude-1000/t9; cd $T; PY=/home/rohn/neuroscifi/.venv/bin/python
run(){ n=$1; shift; s=$(date +%s); env HOME=$H XDG_CONFIG_HOME=$H/c XDG_DATA_HOME=$H/d XDG_STATE_HOME=$H/s XDG_CACHE_HOME=$H/k TMPDIR=/tmp/claude-1000/t9 PYTHONPATH=$T/src timeout 3600 $PY -m pytest "$@" -q -rfE --basetemp=/tmp/claude-1000/b9 -p no:cacheprovider > $O/$n.log 2>&1; echo "$n :: $(tail -1 $O/$n.log) :: $(( $(date +%s)-s ))s" >> $O/summary; rm -rf /tmp/claude-1000/b9; }
run top tests/test_*.py
for d in tests/*/; do n=$(basename $d); case $n in e2e|js|__pycache__|data|fixtures) continue;; acceptance) run acceptance $d --ignore=tests/acceptance/test_mcs_final.py;; *) run $n $d;; esac; done
for f in tests/js/*.mjs; do node $f >/dev/null 2>&1 && echo "js ok $f" >> $O/js || echo "JS FAILED $f" >> $O/summary; done
$PY -m ruff check . > $O/ruff.log 2>&1; echo "ruff $?" >> $O/summary; echo done >> $O/summary

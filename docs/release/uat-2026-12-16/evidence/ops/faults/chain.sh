#!/bin/bash
cd /tmp/claude-1000/uat/ops/i/fault1/bin; P=/home/rohn/neuroscifi/.venv/bin/python
while pgrep -f "startup_all.sh" >/dev/null; do sleep 5; done
./net_all.sh > ../out/m_net.log 2>&1
UAT_Q= timeout 300 $P startup.py ../out/m_restart.jsonl web ok >> ../out/m_net.log 2>&1
for c in "model refuse" "model hang" "model 500" "search refuse" "search hang" "search garbage" "memory refuse" "memory hang" "voice refuse" "voice hang"; do
  set -- $c; for s in $( [ $1 = memory ] && echo embed rerank || ([ $1 = voice ] && echo asr tts || echo $1) ); do curl -s "127.0.0.1:27500/fault?svc=$s&mode=$2" >/dev/null; done
  LINES_MAX=400 ./diag.sh > ../out/diag_$1_$2.txt 2>&1
  for s in model search embed rerank asr tts; do curl -s "127.0.0.1:27500/fault?svc=$s&mode=ok" >/dev/null; done
done
echo diag done >> ../out/m_net.log
for c in "model hang" "search hang"; do set -- $c
  for s in $1; do curl -s "127.0.0.1:27500/fault?svc=$s&mode=$2" >/dev/null; done
  CAP=2G /home/rohn/neuroscifi/.omc/bin/capped $P page.py "$1/$2" ../out/pages.jsonl "fixture pages" > /dev/null 2>&1
  curl -s "127.0.0.1:27500/fault?svc=$1&mode=ok" >/dev/null
done
echo all done >> ../out/m_net.log

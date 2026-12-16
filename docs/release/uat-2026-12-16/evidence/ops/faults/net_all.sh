#!/bin/bash
# Task B: network conditions (UAT_NET exported before nsf start) and a search result that never ends
cd /tmp/claude-1000/uat/ops/i/fault1/bin
P=/home/rohn/neuroscifi/.venv/bin/python
SP=$(pgrep -f "standin.py 27500"); [ -n "$SP" ] && kill $SP; sleep 1
(setsid $P -I standin_ops.py 27500 > ../standin_ops.out 2>&1 &); sleep 2
Q1="Which colour is the sky over the test field according to the pages?"
UAT_Q="$Q1" timeout 400 $P startup.py ../out/m_net.jsonl web ok offline
UAT_Q="$Q1" timeout 400 $P startup.py ../out/m_net.jsonl web refuse offline
UAT_Q="$Q1" timeout 400 $P startup.py ../out/m_net.jsonl web ok dnsfail
UAT_Q="$Q1" timeout 400 $P startup.py ../out/m_net.jsonl web garbage portal
UAT_Q="What is the neverends value reported by the pages?" timeout 400 $P startup.py ../out/m_net.jsonl web ok ""
UAT_Q="What is the neverends value reported by the pages?" timeout 400 $P startup.py ../out/m_net.jsonl web ok offline

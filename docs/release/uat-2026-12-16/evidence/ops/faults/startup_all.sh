#!/bin/bash
cd /tmp/claude-1000/uat/ops/i/fault1/bin
for c in "model refuse" "model hang" "search refuse" "search hang" "memory refuse" "memory hang" "voice refuse" "voice hang" "model 500" "search garbage"; do
  timeout 400 /home/rohn/neuroscifi/.venv/bin/python startup.py ../out/m_startup.jsonl $c
done

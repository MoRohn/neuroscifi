#!/bin/bash
# Machine facts from read-only commands (lane m1, D-V8). Usage: facts.sh OUT_FILE
{
  echo "## date (UTC)"; date -u +%Y-%m-%dT%H:%M:%SZ
  echo "## uname -srvmo"; uname -srvmo
  echo "## /etc/os-release"; grep -E '^(NAME|VERSION|ID|PRETTY_NAME)=' /etc/os-release
  echo "## lscpu"; lscpu | grep -E '^(Architecture|CPU\(s\)|Model name|Vendor ID|Thread|Core|Socket|CPU max MHz)'
  echo "## /proc/meminfo"; grep -E '^(MemTotal|MemAvailable|SwapTotal|SwapFree):' /proc/meminfo
  echo "## nvidia-smi"; nvidia-smi --query-gpu=name,driver_version,memory.total,temperature.gpu,power.draw,utilization.gpu \
      --format=csv 2>&1
  echo "## df -h (the scratch filesystem and the worktree's)"; df -h /tmp/claude-1000 /home/rohn/neuroscifi | sed 1d
  echo "## docker (the product's running containers: name, image, status)"; docker ps --filter name=neuroscifi- --format '{{.Names}}\t{{.Image}}\t{{.Status}}'
  echo "## the model server's model list (the key file is read by Python, never printed)"; python3 -I -c '
import json, pathlib, urllib.request
key = pathlib.Path("/home/rohn/.config/neuroscifi/inference/api_key").read_text().strip()
req = urllib.request.Request("http://127.0.0.1:8811/v1/models", headers={"Authorization": "Bearer " + key})
for m in json.load(urllib.request.urlopen(req, timeout=5))["data"]:
    print(m["id"], "max_model_len", m.get("max_model_len"))'
  echo "## python"; /home/rohn/neuroscifi/.venv/bin/python --version
  echo "## tree"; git -C /home/rohn/neuroscifi/.claude/worktrees/v1-m1 rev-parse HEAD
} > "$1" 2>&1

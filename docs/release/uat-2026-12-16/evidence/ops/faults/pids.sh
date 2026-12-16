#!/bin/bash
# list PIDs of processes belonging to a scratch individual (by HOME in environ or path in cmdline)
I=${1:-/tmp/claude-1000/uat/ops/i/fault1}
for p in /proc/[0-9]*; do pid=${p#/proc/}
  c=$(tr '\0' ' ' < $p/cmdline 2>/dev/null) || continue
  e=$(tr 2>/dev/null '\0' '\n' < $p/environ 2>/dev/null | grep -x "HOME=$I/home") 2>/dev/null
  if [[ -n "$e" || "$c" == *"$I/"* ]] && [[ "$c" == *neuroscifi* || "$c" == *capped* || "$c" == *chrom* ]]; then echo "$pid ${c:0:110}"; fi
done

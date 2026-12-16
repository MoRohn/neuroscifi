#!/bin/bash
# run the diagnostics an owner would run, each with a 90 s cap; prints command, exit code, seconds, output (cut)
export UAT_WEB_PORT=27507; . /tmp/claude-1000/uat/ops/bin/env.sh fault1; cd /tmp/claude-1000/uat/ops/i/fault1
DB=$XDG_DATA_HOME/neuroscifi/individual.sqlite
run() { local t0=$EPOCHREALTIME; out=$(timeout 90 $PY -m neuroscifi.cli "$@" 2>&1); rc=$?; local t1=$EPOCHREALTIME
  printf '### nsf %s  (exit %s, %.1f s)\n%s\n' "$*" "$rc" "$(awk "BEGIN{print $t1-$t0}")" "$(echo "$out" | cut -c1-220 | head -${LINES_MAX:-40})"; }
run doctor --db $DB
run check --no-ask
run services status
run llm status
run web memory status
run voice health

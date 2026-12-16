# Sourced helper. watch_run LABEL STDIN(null|pipe) LIMIT cmd... : runs cmd (capped, under timeout 1200) in the
# background, polls; past LIMIT s it captures where the process is (py-spy dump, wchan, task states, fds, sockets,
# locks), then tries SIGINT (15 s), SIGTERM (15 s), SIGKILL, and records what happened. Writes $R/LABEL.{out,err,diag}
# and appends one line to $R/runs.tsv. Needs R, PYSPY.
watch_run() {
  local label=$1 stdin=$2 limit=$3; shift 3
  local t0=$(date +%s.%N) P HOLD="" kid="" stop="none" rc
  if [ "$stdin" = pipe ]; then
    rm -f $R/$label.fifo; mkfifo $R/$label.fifo; sleep 100000 > $R/$label.fifo & HOLD=$!   # a writer that never writes
    CAP=2G /home/rohn/neuroscifi/.omc/bin/capped timeout 1200 "$@" < $R/$label.fifo > $R/$label.out 2> $R/$label.err &
    P=$!
  else
    CAP=2G /home/rohn/neuroscifi/.omc/bin/capped timeout 1200 "$@" < /dev/null > $R/$label.out 2> $R/$label.err &
    P=$!
  fi
  sleep 0.5
  kid=$(cat /proc/$P/task/$P/children 2>/dev/null | awk '{print $1}')
  while kill -0 $P 2>/dev/null; do
    local el=$(awk "BEGIN{print $(date +%s.%N)-$t0}")
    if awk "BEGIN{exit !($el > $limit)}"; then
      kid=$(cat /proc/$P/task/$P/children 2>/dev/null | awk '{print $1}')
      { echo "== over ${limit}s at ${el}s; timeout pid $P, python pid $kid"; echo "-- py-spy dump"; $PYSPY dump --pid $kid 2>&1
        echo "-- wchan: $(cat /proc/$kid/wchan 2>&1)"; echo "-- task states"; for t in /proc/$kid/task/*; do awk '{print $1,$2,$3}' $t/stat; echo "  wchan $(cat $t/wchan)"; done
        echo "-- fds"; ls -l /proc/$kid/fd 2>&1 | awk '{print $9,$10,$11}'; echo "-- sockets"; ss -tanp 2>/dev/null | grep "pid=$kid," ; echo "-- locks"; cat /proc/locks
        echo "-- stdin"; ls -l /proc/$kid/fd/0 | awk '{print $11}'; } > $R/$label.diag 2>&1
      kill -INT $kid; stop="SIGINT"; for i in $(seq 30); do kill -0 $kid 2>/dev/null || break; sleep 0.5; done
      if kill -0 $kid 2>/dev/null; then kill -TERM $kid; stop="SIGINT+SIGTERM"; for i in $(seq 30); do kill -0 $kid 2>/dev/null || break; sleep 0.5; done; fi
      if kill -0 $kid 2>/dev/null; then kill -KILL $kid; stop="SIGINT+SIGTERM+SIGKILL"; fi
      break
    fi
    sleep 1
  done
  wait $P; rc=$?
  [ -n "$HOLD" ] && kill $HOLD 2>/dev/null
  rm -f $R/$label.fifo
  local el=$(awk "BEGIN{print $(date +%s.%N)-$t0}")
  printf "%s\t%s\t%.1f\trc=%s\tstop=%s\terr=%s\n" "$label" "$stdin" "$el" "$rc" "$stop" "$(tr '\n' ' ' < $R/$label.err | cut -c1-220)" >> $R/runs.tsv
}

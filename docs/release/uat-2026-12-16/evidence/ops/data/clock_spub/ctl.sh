# usage: . ctl.sh NAME [SRC]; nstart / nstop / npids / api METHOD PATH [JSON]   (ports 27670-27672; clock shim on path)
. /tmp/claude-1000/uat/ops/bin/env.sh $1
export UAT_WEB_PORT=27607
export PYTHONPATH=${2:-/home/rohn/neuroscifi/.claude/worktrees/uat/src}:/tmp/claude-1000/uat/ops/i/clkhook:/tmp/claude-1000/uat/ops/hook
npids() { for p in /proc/[0-9]*; do c=$(tr '\0' ' ' < $p/cmdline 2>/dev/null); case "$c" in *neuroscifi.cli*) grep -qz "^HOME=$UATI/home$" $p/environ 2>/dev/null && echo "${p#/proc/} $c" | cut -c1-140;; esac; done 2>/dev/null; }
nstart() { (CAP=2G setsid /home/rohn/neuroscifi/.omc/bin/capped $PY -m neuroscifi.cli start --no-browser > $UATI/start.log 2>&1 &); for i in $(seq 60); do sleep 1; [ -s $HOME/.local/share/neuroscifi/individual.console.url ] && curl -s -o /dev/null -m 2 127.0.0.1:27672/ && break; done; T=$(sed -n 's/.*#token=//p' $HOME/.local/share/neuroscifi/individual.console.url); export T; echo "started after ${i}s"; }
nstop() { local sup=$(npids | awk '/cli start/{print $1}'); for p in $sup; do kill -TERM $p; done; for i in $(seq 30); do [ -z "$(npids)" ] && break; sleep 1; done; local left=$(npids | awk '{print $1}'); [ -n "$left" ] && { echo "killing leftovers $left"; kill $left; sleep 2; }; echo "stopped"; }
api() { curl -s -m ${TMO:-60} -X $1 -H "Authorization: Bearer $T" -H "Content-Type: application/json" ${3:+-d "$3"} http://127.0.0.1:27672$2; }
DB=$HOME/.local/share/neuroscifi/individual.sqlite

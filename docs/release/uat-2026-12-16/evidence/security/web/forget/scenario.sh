#!/bin/bash
# D4 "forget means gone" (security web sub-lane, WEB-20..29). Runs INSIDE the run's private network namespace (run.sh).
# Starts: stand-in model (19110), stand-in ASR (19111), the owner console with its offline research worker (19112),
# the Pocket bridge (19113, setup 19114); then probe.py (tell, checkpoint, forget) and scan.py (grep every byte).
set -u
E=$(cd "$(dirname "$0")" && pwd)
export S=${S:-/tmp/claude-1000/uat/security/web/fg}
export W=/home/rohn/neuroscifi/.claude/worktrees/uat
export HOME=$S/home XDG_CONFIG_HOME=$S/home/.config XDG_DATA_HOME=$S/home/.local/share XDG_STATE_HOME=$S/home/.local/state
export XDG_CACHE_HOME=$S/home/.cache TMPDIR=$S/tmp PYTHONPATH=$W/src PY=/home/rohn/neuroscifi/.venv/bin/python
export NSF_DB=$S/ind/neuro.sqlite
nsf() { "$PY" -m neuroscifi.cli "$@"; }
rm -rf "$S"; mkdir -p "$S"/{home,ind,run,plogs,tmp,tools,out} "$HOME/.config/neuroscifi/voice"
chmod 700 "$S"
# connectivity check: the namespace has no route out
"$PY" -c "import socket;s=socket.socket();s.settimeout(2)
try: s.connect(('1.1.1.1',80)); print('NETWORK REACHABLE: abort'); raise SystemExit(3)
except OSError as e: print('outside network:', e.strerror)" > "$S/out/netcheck.txt" 2>&1 || { cat "$S/out/netcheck.txt"; exit 3; }
cat "$S/out/netcheck.txt"

TAG=$("$PY" -c "import secrets;print(secrets.token_hex(3))")
echo "$TAG" > "$S/run/tag"
KW=Plumtrexknowres$TAG
echo '{"rules":[],"default":"I see. Tell me more.","read":"casual few","structured":{}}' > "$S/tools/script.json"
LOG=$S/tools/model.jsonl SCRIPT=$S/tools/script.json "$PY" "$E/standin_model.py" 19110 > "$S/tools/model.out" 2>&1 &
"$PY" "$E/asr_stub.py" 19111 > "$S/tools/asr.out" 2>&1 &

{ nsf init --db "$NSF_DB"
  nsf llm config --db "$NSF_DB" --url http://127.0.0.1:19110/v1 --reasoning
  nsf web config --db "$NSF_DB" --enable --pocket-research
  umask 077; echo standin-key > "$HOME/.config/neuroscifi/voice/api_key"
  nsf voice settings --db "$NSF_DB" --set '{"asr_url":"http://127.0.0.1:19111","tts_url":"http://127.0.0.1:19111","retain_audio":true,"audio_ttl_hours":24,"mode":"voice_in_text_out"}'
  nsf pocket tls init --out "$S/tls" --name 127.0.0.1 --name localhost --new-ca
} > "$S/plogs/setup.out" 2> "$S/plogs/setup.err"

"$PY" "$E/launch_console.py" "$NSF_DB" 19112 "$S/run/console.url" "$KW" > "$S/plogs/console.out" 2> "$S/plogs/console.err" &
nsf pocket serve --db "$S/ind/neuro.pocket.sqlite" --bind 127.0.0.1 --port 19113 --cert "$S/tls/fullchain.pem" \
  --key "$S/tls/privkey.pem" --instance-db "$NSF_DB" --invitation-file "$S/run/invite.txt" --setup-port 19114 \
  --ca-file "$S/tls/ca.pem" > "$S/plogs/pocket.out" 2> "$S/plogs/pocket.err" &
for i in $(seq 60); do [ -s "$S/run/console.url" ] && break; sleep 0.5; done
sleep 2
"$PY" "$E/probe.py" "$KW" 2>&1 | tee "$S/out/probe.log"
# phase 1: right after the forgets the UI offers, servers still running (a user's machine as it is)
"$PY" "$E/scan.py" after_forget --archives 2>&1 | tee "$S/out/scan.log"
# phase 2 (refutation): the regular maintenance (`nsf sweep`), then the manual archive step the forget replies name
# (`nsf checkpoint rewrite`), then a second full scan
{ nsf sweep --db "$NSF_DB"; nsf checkpoint rewrite --db "$NSF_DB"; } > "$S/plogs/maint.out" 2> "$S/plogs/maint.err"
"$PY" "$E/scan.py" after_maintenance --archives 2>&1 | tee -a "$S/out/scan.log"
# phase 3: servers stopped (all processes in this namespace are this run's), every connection closed
kill $(jobs -p) 2>/dev/null; pkill -f "$S/" 2>/dev/null; sleep 2; kill -9 $(jobs -p) 2>/dev/null; pkill -9 -f "$S/" 2>/dev/null; wait 2>/dev/null
# (run 2 note: nsf() ran `pocket serve` in a child of the job, so the Pocket bridge outlived `kill`; the pkill by scratch path fixes it)
"$PY" "$E/scan.py" stopped 2>&1 | tee -a "$S/out/scan.log"

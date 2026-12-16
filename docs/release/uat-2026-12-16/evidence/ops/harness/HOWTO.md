# Ops lane harness (shared by the ops sub-agents)

Read first: /home/rohn/neuroscifi/.omc/handoffs/uat/BRIEF.md (hard rules) and
/home/rohn/neuroscifi/.claude/worktrees/uat/docs/release/uat-2026-12-16/ACCEPTANCE_CRITERIA.md (frozen; never edit).
Product source (READ ONLY): /home/rohn/neuroscifi/.claude/worktrees/uat/src/neuroscifi (candidate S-main = ba24db97).

## Hard rules (summary; BRIEF.md wins)
- Never touch ~/.local/share/neuroscifi or ~/.config/neuroscifi of the real user; never run nsf without the scratch env below.
- NO MODEL: never call 127.0.0.1:8811 (the real local model) nor 18431/18432/1844x (real voice/memory). Use the stand-ins.
- Never stop/restart any container, systemd unit, or process that is not yours. Do not touch the running soak:
  individual /tmp/claude-1000/uat/ops/i/soak (ports 27300-27312) and its driver. Never kill by pattern that could match it
  (no `pkill -f neuroscifi`); kill by PID or by your own individual's path.
- Heavy commands through `CAP=2G /home/rohn/neuroscifi/.omc/bin/capped <cmd>` (outermost). At most one browser at a time.
- No git commits, no pushes. Write evidence only under your evidence folder (given in your task). No file > 1 MB.
- Clean up your processes and big scratch files when done.

## Stand-in services (bin/standin.py)
`/home/rohn/neuroscifi/.venv/bin/python -I /tmp/claude-1000/uat/ops/bin/standin.py BASE` (run it detached with setsid; it
prints its ports). Ports: BASE control, BASE+1 model (OpenAI /v1), +2 embed (/v1), +3 rerank (/v1), +4 asr, +5 tts,
+6 search (SearXNG-like), +7 fixture web (pages for *.uat.test hosts; /never-ends is a page that never ends).
Faults: `curl -s "127.0.0.1:BASE/fault?svc=model&mode=hang"`; svc in model embed rerank asr tts search web all;
mode in ok refuse(listener closed: connection refused) hang(never answers until mode changes) slow(&delay=S)
500 garbage(random bytes; search/web: captive-portal HTML) cut(half the body, or half a stream, then close).
`/state` counts, `/log?n=50` recent requests (schema name of structured calls in "x"). `/token_delay?s=0.02`.
The model answers schema-shaped JSON for response_format calls and routes a "what/when/who/which/where/how many ...?"
question to research (nsf_dialogue_read), anything else to talk. It is a STAND-IN: evidence kind S, never L.

## Scratch individual
```
export UAT_WEB_PORT=$((BASE+7)); . /tmp/claude-1000/uat/ops/bin/env.sh NAME    # sets HOME/XDG/TMPDIR under /tmp/claude-1000/uat/ops/i/NAME, PYTHONPATH, $PY, nsf()
nsf setup --core --yes --model-url http://127.0.0.1:$((BASE+1))/v1 --bind 127.0.0.1 --port PPORT --setup-port SPORT
nsf web config --set "searxng_url=\"http://127.0.0.1:$((BASE+6))\""
echo k > $UATI/memkey; chmod 600 $UATI/memkey
nsf web memory config --enable --embed-url http://127.0.0.1:$((BASE+2))/v1 --rerank-url http://127.0.0.1:$((BASE+3))/v1 --key-file $UATI/memkey
mkdir -p ~/.config/neuroscifi/voice && echo k > ~/.config/neuroscifi/voice/api_key && chmod 600 ~/.config/neuroscifi/voice/api_key
nsf voice settings --set "{\"asr_url\":\"http://127.0.0.1:$((BASE+4))\",\"tts_url\":\"http://127.0.0.1:$((BASE+5))\"}"
```
The console's default port 8766 may be taken by other lanes: add `--port CPORT` to the console argv in
`$XDG_CONFIG_HOME/neuroscifi/setup.json` (keep the file 0600; say in the report you did this).
The hook /tmp/claude-1000/uat/ops/hook/sitecustomize.py (on PYTHONPATH via env.sh) makes *.uat.test hosts reach the
fixture web through the product's own SafeFetcher policy; `UAT_NET=offline|dnsfail|portal` (exported before nsf start)
simulates no network / failing DNS / a captive portal for every other host. It is a test hook, not product code.
Start: `(CAP=2G setsid /home/rohn/neuroscifi/.omc/bin/capped $PY -m neuroscifi.cli start --no-browser > $UATI/start.log 2>&1 &)`
Processes: the supervisor (`neuroscifi.cli start`), children `web work` (research worker), `console`, `pocket serve`,
each in its own session with PDEATHSIG=SIGTERM; timer passes (`web tick`, `sleep tick`, `resources tick`) every 15 min /
2 min after start. Find PIDs by your individual's path in /proc/*/cmdline.
Note: start_cli.py:478-483 — when one child exits, nsf start stops all the others and exits 1 (no restart).

## Console API (token in ~/.local/share/neuroscifi/individual.console.url, after #token=)
`curl -H "Authorization: Bearer $T" -H "Content-Type: application/json" http://127.0.0.1:CPORT/api/...`
POST /api/web/tasks {"objective": "..."}: a remark returns {"kind":"talk","said":...} synchronously; a question queues a
research task {"id",...,"status":"queued"}; add "route":"research" to force research. GET /api/web/tasks, /api/web/tasks/ID,
POST /api/web/tasks/ID/cancel {}, GET /api/web/resume (the "pick up where we stopped" offer), GET /api/inventory?measure=1,
GET /api/self, GET /api/llm/status, GET /api/presence, POST /api/checkpoints {}, GET /api/checkpoints, POST /api/forget.
Route table: src/neuroscifi/console/server.py:908. CLI: `nsf --help`, `nsf doctor --db DB`, `nsf check`, `nsf services status`,
`nsf checkpoint --help`, `nsf forget --help`, `nsf web tasks`.
A headless browser on the console: Playwright from $PY with PLAYWRIGHT_BROWSERS_PATH (set by env.sh) and
`chromium.launch(channel="chromium")` (the headless shell crashes on the Pocket page; known host artefact, tests/e2e/conftest.py:296).
Example driver: /tmp/claude-1000/uat/ops/bin/soak.py (API calls, Pocket pairing in a browser, process sampling).

## Finding format (REPORT drafts you return)
`### OPS-xx short title` then: Severity P0-P3 · Class · Subject S-main · Criterion id · Journey · Reproduce (exact commands) ·
Expected / Actual · Root cause with file:line, PROVEN or HYPOTHESIS (+ what would prove it) · Fix · Done when · Regression risk.
Try to refute each finding before keeping it. "Works, here is the proof" is equally valuable. Evidence kinds: D, S, H.

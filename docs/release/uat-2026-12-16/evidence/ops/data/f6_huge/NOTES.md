# Ops sub-lane: F6 mechanics and the huge individual (item 7)

Subject S-main (worktree src, ba24db97). Stand-in model at 27600 (kind **S**: mechanics only, never L). Individuals
under /tmp/claude-1000/uat/ops/i/: `f6` (Pocket 27660, setup 27661, console 27662), `empty` and `huge` (27650/27651/27652,
run one at a time). Built with `mk.sh` (the HOWTO recipe; it adds `--port CPORT` to the console argv in setup.json, kept
0600). `f6` also got `nsf web config --set pocket_research=true` (to test the Pocket ask). Helpers: `ctl.sh` (nstart/nstop
by the process's HOME, api). The stand-in's global `token_delay` was set to 0.1 for 18 s (13:44:22-13:44:40) and set
back to 0.02. Every process started here was stopped by PID; the `huge` folder was deleted afterwards.

## F6: 5 remarks + 3 research questions at once (f6_load.py)

`python -I f6_load.py 27662 <datadir> ROUNDS NREMARK NRESEARCH OUT.json` fires the batch behind a barrier
(POST /api/web/tasks), waits for every task to reach a terminal state, then checks the STORED rows: the API's `turn` id
row in dialogue_turns carries its own marker (said) and no other marker (said/reply), the API's `said` equals the stored
reply, each web_tasks objective/result/error has its own marker and no other, and no marker occurs in more than one turn.

| run | requests | codes | remark latency p50 / p95 / max | research | cross-talk |
|---|---|---|---|---|---|
| f6_run1.json: 10 rounds x (5+3), token_delay 0.02 | 80 | 80 x 200 | 1.29 / 1.48 / 1.65 s (0 > 10 s) | 30/30 completed, last done 29 s after the last round, created->finished p50 14.9 s, max 30.4 s; 30/30 results carry their own marker | 0 problems |
| f6_slow.json: 3 rounds, token_delay 0.1 | 24 | 24 x 200 | 3.47 / 3.57 / 3.69 s | 9/9 completed | 0 |
| f6_limit_20remarks.json: 20 remarks at once | 20 | 20 x 200 | 2.89 / 3.10 / 3.17 s | - | 0 |
| f6_limit_30research.json: 30 questions at once | 30 | 28 x 200, **2 connection reset** | - | 28/28 completed in 45 s (max 47 s) | 0 |
| f6_limit_30r30q.json: 30 remarks + 30 questions | 60 | 45 x 200, **11 connection reset, 4 x 503 "instance busy; retry"** | 5.64 / 7.59 / 7.71 s | 22/22 completed | 0 |

Every failed request (reset or 503) left nothing stored (checked by marker in dialogue_turns and web_tasks): a clean
refusal, not a half-write. Every remark was routed to talk and every question to research (no kind mismatch).

Three surfaces at once (three_surfaces.py, one Chromium: two console tabs in one context + a paired Pocket page,
390x844): a remark and then a question typed into each and sent within a few ms. All 6 landed: each stored row has its
own marker and the right surface (`console`/`pocket`, origin `console`/`pocket`); no page showed another page's marker;
both research tasks and the Pocket one completed; no page errors. Screenshots three_*.png. Harness notes: the response
listener of tab 1 captured nothing (the DB row is there), and Pocket's bubble showed the reply with the user's line
scrolled out (own marker not in innerText); both are harness/visual limits, not mix-ups.

Limits found in the code: no queue cap for owner research (30 at once accepted; one worker; `max_open_web_questions`=10
applies to device/autonomy proposals only, webcortex/config.py:160, scheduler.py:103-105); console write-lock wait
POST_BUSY_MS=2000 -> 503 (console/server.py:41, 1166-1167), GET sweep 200 ms (server.py:40); Pocket per family and hour:
10 research submissions, 20 refusals, 30 answers, 60 talk replies (pocket/server.py:77-82), 429 with an empty body
(pocket/server.py:448, 467, 981) - the Pocket limits were not pushed here.

Design note (not a defect, matters for the L run of F6): all remarks of the one owner go into ONE dialogue thread
(dialogue/store.py:18, 37-41, THREAD_GAP 3 h, across surfaces), so "5 conversations at once" are one interleaved
conversation; each reply's prompt includes the last turns (store.turns limit 8), i.e. the other concurrent remarks.
With the stand-in this cannot show as mixed-up content; a live-model F6 run should check replies for borrowed subjects.

## Item 7: empty vs huge (fill_huge.py, measure.py, measure.sh)

`huge` = an individual made with mk.sh, seeded through the product (10 remarks, 6 research tasks), stopped, then
110,000 rows each inserted with sqlite3 into evidence (2 epochs, 60 days), web_tasks (templates = its own completed rows;
80 % completed, 8 % partial, 6 % failed, 6 % cancelled; result kept, checkpoint kept on 10 %) and dialogue_turns (a new
thread every 12 turns, examined=1). DB 784 MB. Then `bash measure.sh empty|huge` (n=20 per endpoint, page n=5).

| | empty (2.2 MB) | huge (784 MB) | ratio |
|---|---|---|---|
| nsf start -> console answers / Pocket answers | 0.96 / 1.00 s | 0.87 / 1.03 s | ~1 |
| GET /api/inventory?measure=1 p50 / p95 | 0.052 / 0.066 | 0.090 / 0.096 | 1.7 |
| GET /api/self | 0.080 / 0.092 | **3.51 / 3.67** (rerun 3.3-3.8) | 44 |
| GET /api/web/tasks | 0.051 / 0.060 | **0.507 / 0.524** | 10 |
| GET /api/web/resume | 0.050 / 0.059 | **0.568 / 0.585** | 11 |
| GET /api/presence | 0.060 / 0.074 | **0.633 / 0.654** | 10 |
| POST /api/web/tasks (remark) | 0.598 / 0.624 | 0.606 / 1.236 | 1-2 |
| console page: load / ask box visible p50 | 0.215 / 0.327 s | 0.242 / 0.348 s | ~1 |
| console RSS start -> after API -> after 5 pages | 79 -> 104 -> 126 MB | 78 -> 112 -> 133 MB | ~1 |
| nsf doctor --db | 0.41 s rc 0 | 1.45 s rc 0 | |
| nsf checkpoint create --policy fast | 0.56 s rc 0 | 3.24 s rc 0 (75 MB archive) | |
| stop (SIGTERM to supervisor -> all gone) | 8.7 s | 9.3 s | |

No timeouts, no errors, all 200. `networkidle` is never reached on the console (it polls), so the page is timed to the
load event and to the ask box being visible. Raw: m_empty/, m_huge/ (latency.json, summary.txt, rss_end.txt, doctor.txt).

## Findings (drafts)

### OPS-F6-01 Console reads slow down linearly with the number of research tasks (no time index on web_tasks)
**Severity** P2 · **Class** implementation · **Subject** S-main · **Criterion** item 7 (scale), F6 · **Journey** a long-lived individual opens the console.
**Reproduce** build `huge` as above (`fill_huge.py DB 110000` on a stopped individual), start it, then
`curl -H "Authorization: Bearer $T" 127.0.0.1:27652/api/self` (and /api/presence, /api/web/tasks, /api/web/resume);
in-process: `python profile_handlers.py DB` (profile_huge.txt).
**Expected** reads that show the latest few items stay near-constant. **Actual** at 110k tasks: /api/self 3.5 s (44x),
/api/presence 0.63 s, /api/web/tasks 0.5 s, /api/web/resume 0.57 s (10x each); presence is polled by every open page.
**Root cause** PROVEN: web_tasks has only `(status, updated_at)` and `(family, created_at)` indexes
(instance/schema.py:2082-2083, 3376-3377); the listing queries order by created_at / updated_at / finished_at over the
whole table: `SCAN web_tasks / USE TEMP B-TREE FOR ORDER BY` (orchestrator.py:833 for /api/web/tasks, webcortex/resume.py:79-80,
presence/aggregator.py:189 `status NOT IN (...)`), and readiness.py:189-192 runs one sort per mode (10 modes, ~0.19 s each)
ordered by `coalesce(finished_at, updated_at)`. Adding indexes on created_at, (updated_at, created_at), finished_at to the
copy took /api/web/tasks 0.205 -> 0.002 s and resume 0.535 -> 0.002 s (profile_huge_with_probe_indexes.txt); /api/self
stayed 2.8 s because of the readiness per-mode sort (needs an index on (mode, coalesce(finished_at, updated_at)) or a
bounded query). Rows are ~5-12 KB (result + checkpoint in-row), so each scan reads hundreds of MB.
**Fix** time indexes (+ an expression index for readiness) in the schema migration; or keep result/checkpoint out of
the hot row. **Done when** the four endpoints stay < 0.15 s p95 at 110k tasks. **Regression risk** write cost of 3-4
extra indexes; migration on large DBs; tests/test_readiness.py counts.

### OPS-F6-02 A burst of simultaneous requests gets "connection reset" (listen backlog 5)
**Severity** P3 · **Class** implementation · **Subject** S-main · **Criterion** F6 (limits) · **Journey** several clients at once.
**Reproduce** `python -I f6_load.py 27662 <datadir> 1 0 30 out.json` (2/30 reset) or `... 1 30 30 out.json` (11/60 reset);
mechanism: `python -I backlog_probe.py 60 0.5` -> default backlog 27-35/60 ConnectionResetError, request_queue_size=128: 60/60 ok (backlog_probe.txt, two runs).
**Expected** requests queue or get a plain "busy" answer. **Actual** TCP reset; nothing stored (clean). A browser would
show "Server stopped. Restart `nsf console` and open the new URL it prints." (console/web/console.js:271-276, 294), which is false.
**Root cause** PROVEN: ConsoleServer (console/server.py:1208) inherits socketserver's `request_queue_size = 5`;
compare nervous/mesh/home.py:386 (16). A browser caps 6 connections per host, so mostly API/MCP clients reach it.
**Fix** `request_queue_size = 64` or more on ConsoleServer (and the Pocket server if it has none). **Done when** 60
simultaneous POSTs give 0 resets. **Regression risk** none known.

### OPS-F6-03 The busy answer is not in plain words
**Severity** P3 · **Class** interface · **Subject** S-main · **Criterion** F6 (limits).
**Reproduce** `f6_load.py ... 1 30 30` -> 4/60 HTTP 503 `{"error": "instance busy; retry"}` after ~5 s.
**Actual** the console shows the server's words (`ApiError(status, data.error)`, console.js:283-285; ask-console.mjs:51-55);
Pocket's own limits answer 429 with an empty body (pocket/server.py:448, 467, 981). **Root cause** PROVEN for the API text
(console/server.py:1166-1167); how the page words it is HYPOTHESIS (not seen in a browser; a forced-busy browser run would prove it).
**Fix** a plain sentence ("Your machine is busy with another request; try again in a moment") and an automatic retry honouring Retry-After.

## Not checked
Live model (F6 needs L/H for the 10 s bar: here only S); pushing the Pocket hourly limits; web_events/web_sources/claims
at scale (only the three named tables were scaled); memory growth over hours (the soak lane covers it).

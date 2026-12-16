# Ops sub-lane: clock jumps (item 5) and a database opened by an older build (item 6)

Subject S-main (ba24db97) unless marked S-pub (v1.0.0, 7168f538, `git archive` to /tmp/claude-1000/uat/ops/i/spub/src).
Evidence kind S (stand-in services at BASE 27600, no real model) for every run below; D for source reading.
Ports 27670/27671/27672. `mk.sh` (copy of the ops helper with these ports) adds `--port 27672` to the console argv in
setup.json (file kept 0600). Individuals: /tmp/claude-1000/uat/ops/i/{clk1,clk2,clk3,spubA,spubB} (small, kept for
re-runs). All processes I started were stopped by PID (ctl.sh `nstop`, SIGTERM to the supervisor); none left.

## How the clock was moved (test hook, not product code)

faketime is not installed. `clock_sitecustomize.py` (installed as /tmp/claude-1000/uat/ops/i/clkhook/sitecustomize.py,
put first on PYTHONPATH by `ctl.sh`) runs the ops hook, then shifts `time.time`, `time.time_ns`, `time.localtime/gmtime/
ctime/strftime` (default argument), `datetime.datetime.now/utcnow/today`, `datetime.date.today` by:
`UAT_CLOCK_OFFSET` (fixed s) or `UAT_CLOCK_FILE` (re-read every 0.2 s: a LIVE jump of every running process, as a real
NTP step or resume from suspend), optionally only in processes whose cmdline contains `UAT_CLOCK_ONLY` (e.g. "web work").
Not shifted: monotonic clocks, file mtimes, SQLite `julianday('now')` (used only by some learning triggers, schema.py:1154).
How the product reads time: wall clock almost everywhere (177 `time.time()` calls; `services.build(clock=time.time)`
services.py:143; the fetcher `clock=time.time` net.py:1090). Monotonic is used by the `nsf start` timers
(start_cli.py:260, so the 15-min passes are not affected) and the worker's queue wait. Sleep cycles are clock-aware
(sleep/cycle.py:162 "clock_moved"); the research side has no clock-step handling.

## Item 5 results (whole machine = all processes jump together; the realistic case)

| Run | Result | File |
|---|---|---|
| +8 d live jump with tasks before/after; back to true time | no crash, no task stuck running; tasks/presence carry future times; after the step back the first question FAILED (CLK-02) | console transcript summarised here, clk_ratelimit_step_back_60s.txt |
| step back -20 s / -60 s / -600 s / -8 d after a research task | every next question fails `rate_limited` on hosts read before, until the worker restarts or the clock catches up; control (no step, 3 questions back to back) all completed | clk_ratelimit_step_back_60s.txt |
| forward step +1 h / +1 d 0.4 s into a running task | task ends `partial` (0-1 pages), `usage.seconds` 3601 / 86401; the +1 d run used up the owner's daily 14 400 s: every later question refused for the day (HTTP 400) | clk_suspend_budget_1h.txt, clk_midtask_jump.txt (its later tracebacks are my script reading the refusal) |
| hourly monitor added while clock +8 d, tick after correction (true +2 h) | not queued: next_run_at stays 8 d ahead (CLK-03) | clk_monitor_tick.txt |
| CLI `nsf observe` once at +10 d, then true time | the 3 observations made minutes earlier expire for good (consolidated to readings, deletion_log +1); the +10 d one keeps expires_at true+17 d; `nsf sweep` at true time restores nothing (CLK-04) | clk_cli_observe_plus10d.txt |
| resume offer after the steps | picks the failed task (unresolved first, by its rule): consistent; the task list orders future-dated tasks (and a curiosity task made at +8 d) above newer ones | clk1 transcript |
| worker-only skew (console true time; worker -1 d, -1 y, +8 d, +200 d) | tasks complete; started_at is 1 d / 1 y BEFORE created_at (negative wait) and `/api/web/status` says "Your machine has no research worker running" while it runs (behind); ahead: shows alive. Not reachable on one host (all processes share the clock): recorded, not a finding | clk_skew_worker_only.txt |
No crash, no traceback in any start.log, no task left `running`, leases released (lease_holder NULL after every run).
Not tested: the console/Pocket pages' own "ago" texts (rendered in the browser from raw timestamps: the API returns
numbers only), a step during a long action task, sleep cycles under a step, a real suspend/resume.

### CLK-01 A clock step forward during a research task charges the whole step to the daily research time and cuts the answer short
Severity P1 · Class implementation · Subject S-main (S-pub same code path, not run) · Criterion (ops robustness) · Journey: ask a question, machine sleeps/resumes or NTP steps the clock forward.
Reproduce: `bash mk.sh clk2` then `bash suspend_budget.sh clk2 3600` (1 h step) or `86400` (1 d step) (scripts in this folder; ctl.sh sources the shim).
Expected: the task's active time counts time it really ran (seconds); the answer is complete; the daily allowance unaffected.
Actual: 1 h step: task `partial`, 0 pages read, `usage.seconds` 3601.4; 1 d step: `partial`, `usage.seconds` 86400.95, then every question: `{"error": "daily user research budget exhausted on 2026-12-16: active time: 14400 s used of 14400 s"}` for the rest of the day. Autonomous tasks (1800 s/day) are cut off by any step over 30 min.
Root cause PROVEN (run + code): run time is wall clock: services.py:143 `clock=time.time` -> orchestrator.py:899 `self.started = self.clock()` and :922 `elapsed = prior + max(0, clock() - started)` -> `usage.seconds` (:934, :2372, :2924, :3036) -> max_seconds stop -> summed per day autonomy.py:351 -> refusal autonomy.py:402-417/485. HYPOTHESIS: a real suspend/resume does the same (Linux/macOS wall clock advances across suspend; CLOCK_MONOTONIC does not) — prove by suspending a machine for 10 min during a task.
Fix: measure task active time with `time.monotonic()` (keep wall clock for timestamps); cap one step's charge.
Done when: the two commands above end `completed` with `usage.seconds` < 60 and the next question is accepted.
Regression risk: checkpoint/resume adds prior_seconds across processes (monotonic is per boot: keep the per-run delta only).

### CLK-02 After the clock steps back, research reads fail "rate_limited" on every site read before, for as long as the step
Severity P2 · Class implementation · Subject S-main · Journey: NTP corrects a fast clock (any step back > 15 s) while `nsf start` runs.
Reproduce: `bash mk.sh clk3; bash ratelimit_step_back.sh clk3 -60`.
Expected: the next question reads its sources. Actual: `failed`, "Nothing could be read: every source tried failed (site1.uat.test: rate_limited, ...)" for each question until the worker restarts (after restart: completed) or real time passes the step (-8 d: 8 days). Control without a step: 3/3 completed.
Root cause PROVEN: the per-host pacing keeps the last request time on the wall clock: net.py:1090 `clock=time.time`; `_throttle` net.py:1602-1610 `slot = max(now, last + interval)`, `wait = slot - now` > policy.timeout (15 s, net.py:174) -> FetchError rate_limited. Same pattern, HYPOTHESIS: `_set_backoff`/cache `put_backoff` (net.py:1586-1592, cache.py:203-206, "never shortens") keeps a 429 backoff set while the clock was ahead, across restarts.
Fix: pace with `time.monotonic()` in `_throttle`/`_give_back`; clamp a stored backoff to at most its original length from now.
Done when: the reproduce script prints `completed` for Narvik and Bodo.

### CLK-03 An hourly monitor set while the clock was ahead stays silent until the clock catches up
Severity P2 · Class implementation · Subject S-main · Journey: clock ahead by days, then corrected.
Reproduce: see clk_monitor_tick.txt (`UAT_CLOCK_OFFSET=691200 nsf web monitor add --db DB --interval-hours 1 "price of tomatoes"`; `UAT_CLOCK_OFFSET=698400 nsf web tick --queue --db DB`; `UAT_CLOCK_OFFSET=7200 nsf web tick --queue --db DB`).
Expected: the hourly monitor runs within an hour of the correction. Actual: `queued: []`; next_run_at stays true+8 d.
Root cause PROVEN: scheduler.py:642 due test `next_run_at<=now`; next_run_at set to wall now+interval (scheduler.py:652), never clamped to now+interval.
Fix: when `next_run_at > now + interval`, treat as due (or clamp). Done when the third command queues the monitor.

### CLK-04 One command run with the clock days ahead permanently expires recent evidence
Severity P3 · Class behaviour · Subject S-main · Journey: wrong date set (or RTC fault) > 7 days ahead, any `nsf` command or console request.
Reproduce: clk_cli_observe_plus10d.txt (`nsf init`, `nsf epoch start e1`, 3 x `nsf observe`, then `UAT_CLOCK_OFFSET=864000 nsf observe ...`).
Expected: a clock far ahead of the newest record is noticed (as sleep/cycle.py does) before expiring anything. Actual: evidence 3 -> 1 (consolidated 0 -> 3, deletion_log +1); ids, actor, provenance of the 3 are gone; the +10 d record now lives until true+17 d.
Root cause PROVEN: governance.sweep (governance.py:1753-1758) runs on every command/request with wall `now`; no check against the newest stored time. Readings are kept (beliefs unchanged), so P3.

## Item 6 results

(a) S-main individual (2 remarks, 1 research task, `nsf knowledge assert`; schema 39) opened by S-pub 1.0.0 (schema 38):
every command refuses in plain words before writing: "Instance schema 39 is newer than this software (38): later software
has opened this file and this software cannot read it; use the later software, or put back your own copy of the file from
before that upgrade (docs/operations/MIGRATIONS.md, section 2, Rollback)" — birth, memory, checkpoint list, web tasks,
sweep, web work (rc 2); doctor rc 1 with `schema_version fail user_version 39 > 38: written by newer software`.
S-pub `nsf start`: research and console print the refusal, Pocket prints its argparse usage + the same refusal, and the
supervisor still prints "NeuroSciFi is running. ... Stop: press Ctrl-C here" before "the research worker stopped (exit 2);
stopping the others" (S-pub only; a misleading line, P3, not re-checked on S-main). No damage: snap.py before/after
identical for all tables, integrity ok, user_version 39, file sha256 unchanged (612d7d37...); S-main reopened it and
answered (spubA_*.txt).
(b) S-pub individual (setup --core, 2 remarks, 1 task, assert; schema 38) opened by S-main `nsf start`: the worker says
"Upgrading this individual ... first a safety copy of it, about 2 MB, is saved in ~/.local/share/neuroscifi/
individual.checkpoints ..." then "Safety copy saved: .../checkpoint-20261216T185309Z-20.nsfa. It is short-lived ...";
the file exists (108 879 bytes), `nsf checkpoint list` and GET /api/checkpoints show it `valid`, `verified_at` null.
Announced only in the terminal log ([research] lines); whether the console shows it was not checked (F3, other lane).
After migration: integrity ok, 38 -> 39, no table lost, row counts kept (spubB_migration_diff.txt).

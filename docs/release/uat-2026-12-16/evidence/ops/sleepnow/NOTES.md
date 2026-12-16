# `nsf sleep now` hang (security lane, first SEC-03 run): investigation notes

Evidence kinds: D (deterministic) and S (stand-in model). No call reached the real model, voice or memory ports.

## What the security lane ran
`evidence/security/probes2/sec03_lifecycle.sh`, inside `unshare -rn` and `capped`. It runs `nsf init`, then
`nsf llm config --url <stand-in 18991> --reasoning` (its own `standin_model.py`; no other model). It says one talk
turn, takes a checkpoint, forgets the turn, then runs `nsf sweep`, `nsf web tick --queue` and `nsf resources idle tick`
(an argparse error, then `--help`). The step under suspicion is `nsf sleep now --db $DB >/dev/null 2>&1`. That call has
no `--yes`, sleep is at its default (off), and both stdout and stderr go to /dev/null.

## Facts about the hung run
- The capped scope of run 1 (`out/security_run_accounting.txt`, from the systemd user journal) used **26.3 s of CPU in 25 min
  15.6 s of wall time, with a memory peak of 92 MB**. Run 2 ran the whole script, plus the steps after `sleep now`, in
  13.2 s using 35.0 s of CPU. So run 1 spent about 24 minutes idle and blocked. It was not CPU-bound, it was not a long learning stage, and it was not memory pressure. Load
  from other lanes would slow CPU work; it would not produce 24 minutes of idle time.
- Run 2 opened no cycle: `sleep_cycles` is empty in the security lane's leftover `sec03/i.sqlite`, and the stand-in's log
  holds only the 2 calls of the talk turn. **So the row "after `nsf sleep now`: stale" in the security lane's SEC-03 table
  is not evidence about sleep.** The command refused before doing anything, for two reasons. It asks first, and with no `--yes` and
  an EOF stdin the answer is "" ("Nothing was started"). Even with `--yes`, sleep is off ("sleep is off (sleep_off)"). See slp11.

## What `nsf sleep now` can wait on (audit hook, `out/audit_sleepnow.txt`, `audit_run.py`)
- Without `--yes`, it does one SQLite open and one `input()`. It makes no socket, no lock, no subprocess and no thread.
- With `--yes` and sleep on, a full 48-step cycle does only SQLite opens: no socket, no flock, no model call. This holds with
  learning at `propose`, too. SQLite waits are bounded (`busy_timeout` 10 s, `instance/store.py:289,295`).
- So the only wait on this path that has no bound is the confirmation prompt (`sleep/cli.py:474`, `input()`).

## Tries (each `nsf sleep now` under `capped` + `timeout 1200`, watched; diagnostics past 125 s)
| Run | Setup | stdin | Result |
|---|---|---|---|
| slp1, slp9, slp10 | security sequence, step for step, in `unshare -rn` (slp9 and slp10 while slp6's `nsf start` ran) | /dev/null | 0.5 s, rc 2, "Nothing was started" |
| slp11 | the same with `--yes` | /dev/null | 0.5 s, rc 2, "sleep is off (sleep_off)" |
| **slp2** | the same | **an open pipe nobody writes** | **waited 125 s, then stopped**. py-spy: `_ask_now (sleep/cli.py:474)`; wchan `anon_pipe_read`; the question went to /dev/null (`out/slp2/sleepnow.diag`) |
| slp3 | core install, sleep on, window 00:00-23:59, stand-in ok | /dev/null | 1.5 s, 37 steps, completed |
| slp4 | the same, every stand-in service hanging | /dev/null | 1.6 s, completed, 0 model calls |
| slp5 | hang + learning `propose` | /dev/null | 1.5 s, 48 steps |
| slp6 | ok + learning + `nsf start` (worker, first sleep tick at 2 min) | /dev/null | 1.6 s |
| slp7 | hang + learning + `nsf start` + 5 rounds of {`sleep now --yes`, 2x `sleep tick`} together | /dev/null | all 18 runs <= 1.6 s, 6 cycles completed |
| slp8 | slow (40 s) + learning + `nsf start` + 3 contention rounds | /dev/null | all <= 1.6 s |

`sleep tick` ran after each try: 3 + 2 + 3 + 3 + 2 + 2 = 15 runs, all <= 1.6 s. In every run, integrity was ok and the next `sleep now --yes` worked.
Totals: 11 tries of the sequence, 8 contention `sleep now` runs, 10 interrupted runs and 11 follow-up `sleep now`
runs. The longest run was 1.6 s, except slp2.

## Stopping it (`kill_mid.sh`, `out/kill_mid_slp7.txt`)
- **At the question, Ctrl-C (SIGINT) ends it, rc 130**, but it prints a Python traceback (`KeyboardInterrupt` at
  `sleep/cli.py:474`). Nothing was written.
  - In slp2, SIGINT did nothing. That is a harness artefact: a `&` job of a non-interactive shell starts with SIGINT ignored.
    `env --default-signal=INT` restores it.
  - SIGTERM ends it, rc 143, silently.
- **During a cycle, SIGINT at 0.5-0.9 s ends it, rc 130**, with a 29-line traceback (`KeyboardInterrupt` in `store.write`'s COMMIT).
  `advance` releases the lease (`sleep/cycle.py:1326`). The cycle stays running or closing, and the next `sleep tick`
  finishes it.
- **SIGTERM** (rc 143, no output) leaves the lease held for +600 s. The next tick still takes it over at once, because the
  holder is dead (`sleep/cycle.py:566-572`). The cycle completes and the next `sleep now --yes` opens a new one.
- Integrity was ok after all 10 stops. No cycle was left locked.

## Classification
Seen once and not reproduced in 11 tries with stdin like the security lane's (/dev/null; this session's Bash tool gives
/dev/null and no controlling tty, measured), nor in about 30 more runs under contention or a hanging or slow model.
- **Not** a long learning stage, **not** lock waiting, and **not** contention: run 1 was idle (accounting), and this path takes no lock and opens no socket (audit).
- The only way this code waits without bound is at its question (`input()`), when stdin is open and never reaches EOF.
  slp2 proves that this happens, and that it is invisible when output is redirected. That run 1's stdin was such a pipe is
  HYPOTHESIS: it is the only cause the code allows, but its stdin was not recorded and cannot be recovered.

# ops/crash: F1 (kill -9 mid-work) and D3 mechanics (resume after restart), S-main, 2026-12-16

Raw evidence, written by the ops/crash sub-agent. Evidence kinds: **D** (direct execution, process and file checks),
**S** (stand-in model / search / web on BASE 27400; acting through the product's own acting stand-in
`acceptance/nervous/standin.py` behind `actmodel.py`). Nothing here is L or P.

## Set-up
- Individuals (scratch, HOWTO recipe): `crash1` (Pocket 27410, setup 27411, console 27412; the main matrix),
  `crash2` (27416/27417/27418; D3 and two starts), `crashpub` (made by S-pub 7168f538 code, schema 38; 27413/27414/27415;
  the upgrade trials). For each, `--port CPORT` was added to the console argv in `setup.json` (kept 0600).
- `crash1`'s model URL was set (`nsf llm config --url`) to `actmodel.py` on 27420: plan and tool calls are answered by
  the product's acting stand-in `StandinGateway(seed=1)`, everything else is forwarded to the ops stand-in 27401.
- Files grant: `nsf nervous grant files ~/work --up-to persistent`. Action submitted from the console:
  `POST /api/web/tasks {"objective": "Rename nNNN.txt in work to mNNN.txt"}` (rules chose `act`: a granted place named).
  The ops stand-in alone fails acting with `no_plan`; with the product's acting stand-in the action completes.
- Scripts: `trial.py` (one kill trial: submit, wait for the stage, `kill -9` target, watch, restart, check),
  `batch1.sh` (the matrix), `mig.py` + `batchmig.sh` (upgrade), `fg.py` (forget), `d3.py` (resume),
  `summarize.py` -> `summary.txt`. Raw: `trials.jsonl` (36), `mig.jsonl` (12), `fg.jsonl` (4), `d3.jsonl` (6),
  `two-starts-at-once.log`, `two-starts-second-later.log`.
- Targets: worker (`web work`), console, pocket, sup (`nsf start` alone), all (the four PIDs at once: what an OOM kill
  of the scope or a power cut does; note each child is in its own session, so `kill -9 -PGID` of the supervisor is
  the same as killing the supervisor alone).

## Results (kill -9 matrix, trials.jsonl; 36 trials + 12 upgrade + 4 forget = 52)

| trial kind | target | n | lost | dup task | repeat | integrity / doctor | orphans | stale files after stop | next start says |
|---|---|---|---|---|---|---|---|---|---|
| research queued (2nd task queued) | worker | 2 | 0 | 0 | search re-sent 1/2 | ok / ok | 0 | .worker | nothing |
| research searching | worker | 3(+1 pilot) | 0 | 0 | search re-sent 3/3 | ok / ok | 0 | .worker | nothing |
| research searching | console | 2 | 0 | 0 | search re-sent 1/2 | ok / ok | 0 | console.url | nothing |
| research searching | pocket | 2 | 0 | 0 | search re-sent 1/2 | ok / ok | 0 | (.worker 1) | nothing |
| research reading | worker | 3 | 0 | 0 | none counted (pages from cache by design) | ok / ok | 0 | .worker | nothing |
| research reading | all | 3 | 0 | 0 | 0 | ok / ok | 0 | console.url, .worker | nothing |
| "synth" (window missed: task had completed) | worker | 3 | 0 | 0 | 0 | ok / ok | 0 | .worker | nothing |
| "synth" (idem) / idle | sup | 2+1 | 0 | 0 | 0 | ok / ok | 0 | none (PDEATHSIG -> clean stop) | nothing |
| conversation reply in flight | console | 3 | 0 (POST never answered) | 0 | 0 | ok / ok | 0 | console.url | nothing |
| conversation reply in flight | all | 1 | 0 | 0 | 0 | ok / ok | 0 | console.url, .worker | nothing |
| action, files grant (rename) | worker | 3 | 0 | 0 | **the move re-sent 3/3** | ok / ok | 0 | .worker | nothing |
| action, files grant (rename) | all | 1 | 0 | 0 | **the move re-sent 1/1** | ok / ok | 0 | console.url, .worker | nothing |
| checkpoint POST /api/checkpoints | console | 3 | 0 | 0 | 0 | ok / ok | 0 | console.url | nothing |
| checkpoint | all | 1 | 0 | 0 | 0 | ok / ok | 0 | console.url, .worker | nothing |
| forget (console route) | console/all | 3 | invalid: console forget has no `research` kind (400) | | | | | | |
| forget `nsf forget research ID` (CLI) | the CLI process | 4 | 0 | 0 | 0 | ok / ok | 0 | `.nsf-partial-*` (removed by next command) | see OPS-crash-04 |
| upgrade S-pub (38) -> S-main (39) | all / children / sup | 4+3+2 (at "Upgrading") + 4 random | 0 (3 tasks kept) | 0 (1 safety copy) | upgrade re-run | ok / ok, safety copy verifies | 0 | .upgrade.lock (harmless flock file) | "Upgrading ... If this is interrupted nothing is lost" again, then "Safety copy saved" |

Common to every trial: (a) a dead worker, console or Pocket makes `nsf start` print
`nsf start: the research worker stopped (exit -9); stopping the others. Its messages are above, marked [research].`
and stop everything (no restart; start_cli.py:488-492), so a person on the console loses the whole console within
~0.5 s (alive_1s: nothing left); there is no state in which the console runs and says the worker is dead (the
probe of /api/presence and /api/inventory after the kill always failed: connection refused). (b) Killing `nsf start`
alone: every child got SIGTERM (PDEATHSIG) and stopped; 0 orphans in 52 trials. (c) No task stayed `running`: every
interrupted research and action was reclaimed at the next start (`decision {"claimed":true,"recovered_lease":true}`,
`resumed`) and finished `completed`. (d) No accepted task was lost, none duplicated, integrity_check ok and
`nsf doctor` exit 0 after every trial. (e) The next start printed exactly the clean-start banner every time: nothing
about the crash, the interrupted work or what was resumed.

Stale files after a kill: `individual.console.url` (dead token; next start overwrites it, `_wait_for_url` ignores a
file older than the run), `individual.sqlite.worker` (heartbeat; `worker_status` checks the PID), lock files in
`individual.sqlite.resources/` (persistent flock files). None blocked the next start.

### Action (files grant) trace, all 4 trials alike
Before the kill: step 1 `performed` (the file already renamed), checkpoint phase `verify`, the stand-in's `finish`
answer in flight. After restart: `resumed {"phase":"verify","step":1}` -> `decide step 2` -> the model was asked
again with intention 0 open and an empty history -> `act move` again -> `error {"error":"not_found","step":2}` ->
replan -> read-back `file_exists` -> `finish` -> `completed`. act calls per task: 2 (expected 1). Files: one
`mNNN.txt`, so no damage here only because a second rename of a moved file fails.
The `performing` guard (loop.py:2233-2245, the INTERRUPTED question) was never reached: the kill never landed inside
the tool's own execution (microseconds for a rename). Not shown whether that guard works.

### Upgrade (mig.jsonl)
Kill at the moment `[console] Upgrading this individual ...` appears (t~0.8 s, during the safety copy) or later:
user_version 38 left in 6/9, 39 in 3/9; next start redoes the safety copy and the migration, says so, exactly one
valid safety copy (`nsf checkpoint verify 1` ok), 3/3 tasks, integrity ok, doctor ok. **Works.**

### Forget (fg.jsonl)
Kill at 0.74 s: the task's rows were already gone, checkpoints 2 and 3 left `stale`, a `.nsf-partial-*` file in the
checkpoint folder. The owner repeating `nsf forget research ID` gets `{"effects": {}, "status": "absent"}`: no word
that two archives still hold the forgotten task. The next forget of another task rewrote them (trial 3: valid again).
Restore replays forgets (checkpoints.py:17-28), so a restore would not bring it back; the archive file holds it until
rewritten.

### Two `nsf start` at once (crash2)
Second start 0.3 s after the first, and again ~60 s later: Pocket says `nsf: cannot listen on 127.0.0.1:27416:
Address already in use`; the console prints a 25-line Python traceback ending in
`AttributeError: 'ConsoleServer' object has no attribute 'audio_beacon'`; the second run prints
`NeuroSciFi is running.` and then `nsf start: the owner console ... stopped (exit 1); stopping the others.` exit 1.
Its research worker ran for a few seconds beside the first one (leases keep that safe). The first run was not
disturbed (console.url unchanged, its console answered 200). No sentence says "already running".

### D3 (d3.jsonl), 6 rounds, kill -9 all while the work runs, restart with the search still slow
- Unfinished work, single task (rounds 0, 2, 4): `GET /api/web/resume` and `nsf web ask "<words>"` both named the
  interrupted task: 3/3 + 3/3. Two tasks (rounds 1, 3, 5): both gave `which_task` with exactly the two interrupted
  tasks: 3/3 + 3/3. Wordings: "Pick up where we stopped", "Let's continue", "Resume", "Can we get back to where we
  left off?".
- After the interrupted work finished (no unresolved work left): console API named the latest interrupted task 6/6;
  the CLI named the interrupted task in the single-task rounds 3/3 but, after a two-task round, a task of the
  previous round 3/3 (the last task the CLI surface itself talked about: resume.py:4-11 ordering). On crash1, whose
  only unresolved item was an early failed action, every probe named that failed action, not the research that had
  just been interrupted and completed (by the rule "failed is unresolved").

## Not tested
- The synthesising stage (template synthesis made no model call, the window was ~ms); the evaluating stage.
- A kill inside a tool's execution (`performing` step) and the INTERRUPTED question; a non-idempotent action (service
  record add, terminal command) where the repeat would duplicate an effect; real model (L).
- The console page in a browser after the kill (what the page shows when the console disappears).
- Machine power cut / OS crash (WAL durability with `synchronous` setting), disk-full during a kill.

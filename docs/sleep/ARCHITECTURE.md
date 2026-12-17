# Sleep: architecture

A sleep cycle is a persisted, resumable pass over six phases (A reflect, B consolidate, C discover, D synthesise, E
improve, F validate and close). It runs inside a window the owner set (default 23:00 to 06:00 local time) or after the
owner's "sleep now", within fixed budgets, and gives way to the owner. It is an orchestrator: every phase calls a
module that already exists. It owns its schedule, its cycle and step records, a research agenda, dated snapshots of
numbers the existing builders compute, and a report. It owns no knowledge, no evidence and no authority, and it is
driven by the existing tick. With its defaults a cycle changes no rule by which the individual learns: its research is
what the existing admission rule admits, in that rule's order, charged to the existing daily allowance. Any other way
of choosing, ordering, stopping or allocating is a candidate policy, measured in the benchmark harness first and
switched on only by the owner. Section 1 was written at `a9e03be`, before any of it was built, from specification
version 2 with its binding sections 16 and 17 (`.omc/autopilot/spec-sleep.md`). Sections 2 onward describe the code on
branch `cognitive-sleep` at `1931f1b` (the product code of `src/neuroscifi/sleep/` is the same as at `f54fcb3`, where
they were first written). The development run's results are in [RESULTS.md](RESULTS.md). What was not built, was
reduced, or is not verified is in [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md); how to run it is in
[OPERATIONS.md](OPERATIONS.md).

## 1. What is reused, extended, connected, improved, and new

Classes: **reuse** = called as it is; **extend** = the existing module gets a new entry, path, section or row;
**connect** = read through a named read-only hook, from a module sleep may not otherwise touch; **improve** = an
existing check or behaviour is made better for the whole product, not only for sleep; **new** = does not exist today.
Paths are under `src/neuroscifi/` unless they start with `deploy/` or `tests/`; each was checked to exist at `a9e03be`
(except the new ones). Facts come from the four audits in `.omc/handoffs/sleep/` (CORE, RUNTIME, EVALUATION, UI) and
the specification's sections.

| Capability | Existing module (path) | Class | What changes | Reason |
|---|---|---|---|---|
| The tick | `webcortex/scheduler.py` (`tick`, l.580) | extend | `sleep.cycle.advance(db, now)` becomes the first line of `tick`, before its web-access check (spec 6) | One attachment point and no second timer or daemon (RUNTIME §9); the local phases must run when web access is off (spec 15, B8) |
| Scheduler 1: the systemd tick timer | `deploy/systemd/neuroscifi-webcortex-tick.timer` | reuse | Nothing; it is installed disabled, and `nsf sleep status` says what to enable (spec 12) | No new unit (RUNTIME §9: a new unit "should be avoided") |
| Scheduler 2: `nsf start` | `start_cli.py` (`_Ticks`, l.229) | extend | `nsf start` always schedules `nsf sleep tick` every 900 s; the job reads the `sleep` setting each time it runs (spec 16.5) | On the Mac and on hosts without the timer, `nsf start` is the only scheduler (RUNTIME §8) |
| The research worker and its stop check | `webcortex/scheduler.py` (worker, `AUTONOMOUS_DEFER` l.67), `webcortex/orchestrator.py` (`_Run.check`, l.813) | extend | Tasks linked to a cycle ask `admit.task_may_run(db, task_id, now)` at the existing stop check; after the window, or while the cycle is paused or closing, that reads as a cancel request. Unlinked tasks are not affected (spec 5) | Nothing suspends a running background task today (RUNTIME §1); work outside the window must stop within one stop-check interval |
| The lease pattern | `webcortex/orchestrator.py` (`LEASE_SECONDS` = 600, l.98; holder = host digest + pid + process start; fenced writes) | reuse | The same pattern on `sleep_cycles` (`holder`, `lease_until`), held only during a slice (spec 16.4) | No second lease or checkpoint scheme (RUNTIME §9) |
| Admission and its paths | `webcortex/autonomy.py` (`admission`, l.871; `decision_inputs`, l.986) | extend | A new path `sleep` with the same rules (lineage, minimum gain, cooldown, daily budget) in the same order as the tick and idle paths; phase C writes the decision event with `decision_inputs`, so the existing cooldown is the only one (spec 7, 16.1) | One admission rule (ADR-050); no second curiosity ranking |
| Curiosity's ranking | `webcortex/curiosity.py` (`rank`, l.257; futility, l.98) | reuse | Nothing. Package S1-B checks whether a task cancelled at window end counts as a futile investigation; if it does, the window-end stop uses an ending that is not counted as futile (spec 16.6) | Sleep must not change the ranking by the way its tasks end |
| Re-verification | `webcortex/recheck.py` | reuse | Offered only if the owner's `idle_recheck` is on, in the owner's `recheck_order` (spec 7) | The owner's setting decides; no order of sleep's own (spec 16.2) |
| The daily and rolling budgets | `webcortex/autonomy.py` (`DEFAULTS`, l.62; `admit`, l.463), `webcortex/scheduler.py` (`_over_cap`, l.477), `webcortex/config.py` (rolling 24 h caps) | reuse | Sleep's research is charged to them unchanged. A sleep cap can only be at or below them; the per-cycle table lives in `sleep/config.py` (spec 6) | No second web budget or ledger (RUNTIME §9) |
| The orchestrator's submit and its idempotency tag | `webcortex/orchestrator.py` (`submit`, l.384, argument `request`) | reuse | Each submission is `submit(..., origin="curiosity", request=f"{cycle_id}:{step}", mode=<admission's mode>)`; on resume the task is looked up by that tag whatever its state (spec 16.3, 16.7) | Every list that treats research as autonomous applies unchanged (spec 15, B1); no hidden model call through `kind_choice` |
| The resource gate | `resources/policy.py` (`background_gate`, l.202) | reuse | Called by `admit` with `record=True`; stubbed in the harness, which has no real clock or memory reading (spec 6, 10) | One admission function for background work |
| Reflection's report | `webcortex/reflection.py` (`report`, l.61) | reuse | Phase A reads the report only; `reflect` (l.190) and its actions are never called (spec 7) | Deterministic, every line cites record ids (RUNTIME §4) |
| The governance sweep | `instance/governance.py` (`sweep`, l.1724) | reuse | Phase B calls it as a `safe` step | It is safe to run twice and is the only consolidation that exists (CORE §1, ADR-044) |
| Competence registry, calibration, retention | `mcs/competence.py` (`registry` l.90, `calibration` l.124, `retention` l.163) | connect | Read-only by phase A and the snapshots; `sleep/` is added to the folders the MCS boundary test scans, with these named hooks (spec 3) | The evidence-backed model of capability exists (CORE §3); ADR-084: MCS is read, never driven |
| The prediction ledger | `mcs/ledger.py` | connect | Read only through `competence`; when the owner's `mcs_observe` is off, phase A writes the fixed word `not_observed` | Writes need `mcs_observe` (EVALUATION §7) |
| The sentinel's check | `mcs/sentinel.py` (`check`, l.217) | connect | Read-only by phases E and F; `sentinel.enforce` is never called | The sentinel can only suspend; sleep must not act through it (CORE §7) |
| M1's standing | `mcs/status.py` | connect | Phase E reads it and reports it | Report only; `mcs.session.once` is not called (spec 15, B5) |
| The improvement ledger | table `improvement_ledger` in `instance/schema.py` (l.1533), written by `webcortex/strategies.py` (`record`, l.135) | reuse | Not written in the first run; sleep calls no `strategies.record`. Phase E reads verdicts from `sleep/data/policy_verdicts.json`, generated from committed harness evidence (spec 16) | Verdicts come only from the harness; a later wave after D-S1 would use this ledger, not a second one (CORE §6) |
| Self-description | `self_description.py` (`build`, l.681) | extend | A `sleep` section, only while sleep is on (spec 11); the snapshots copy numbers it returns | One status record; ADR-084 rejects a second one beside it (CORE §6) |
| The inference ledger | `inference/ledger.py` | reuse | Phase A reads model-call latency from it | Telemetry that already exists (RUNTIME §7) |
| Schema and migration | `instance/schema.py` (`MIGRATIONS`; `SCHEMA_VERSION` 26) | extend | Migration 27 adds the four `sleep_*` tables (spec 4) | Migrations are append-only; only the owning module writes its tables (CORE §1) |
| The safety copy before a migration | `instance/store.py` (`_checkpoint_before_mcs`, l.919) | extend | A new constant `SAFETY_COPY_LAST = 27` drives it and both of its version checks; `MCS_LAST_VERSION` stays 26; a file going from 26 to 27 gets exactly one copy (spec 4, 16) | Going back to an older build needs the copy: a file at 27 is refused by older software |
| Checkpoints and restore | `instance/checkpoints.py` (`create` l.102, `restore` l.232, `CARRIED_ROWS` l.306) | extend | The `sleep` meta row is added to `CARRIED_ROWS`, so the setting survives a restore | Settings carried through restore are part of "production-grade" (spec, Assumptions (d)) |
| Forget rules | `instance/forget_rules.py` (`RULES`), `docs/mcs/FORGET_RULES.md` | extend | One rule per `sleep_*` table: agenda rows whose `ref` is forgotten are deleted; forgotten ids are scrubbed from step results, reports and snapshots (spec 4) | ADR-091: every table has a forget rule; the test fails without one (CORE §5) |
| The quiet switch and background activities | `background.py` (`ACTIVITIES` l.50, `allowed` l.218), `instance/store.py` (`quiet`, l.103) | extend | Two activities: `sleep.cycle` (kind `cognition`, held by quiet) and `sleep.close` (kind `maintenance`, exempt from quiet and the window, as the nightly sweep is) (spec 5) | Quiet already is the stop for everything done unasked; no second stop (RUNTIME §9) |
| The MCS boundary scan | `tests/mcs/test_boundaries.py` | improve | `sleep/` joins the scanned folders and may read MCS only through its named hooks (spec 3) | The scan has a blind spot today: a new package importing MCS would pass unchecked (CORE §8) |
| The command line | `cli.py` (`COMMAND_MODULES`, l.7) | extend | `sleep/cli.py` is registered: `nsf sleep` with `status`, `now`, `wake`, `pause`, `resume`, `cancel`, `tick`, `schedule`, `config`, `report`, `history`, `agenda` (spec 11) | Every console control has a CLI twin (row U-18) |
| The MCP tool set | `webcortex/mcp.py` | reuse | Nothing: sleep adds no tool; `tests/webcortex/test_mcp.py` (tool names at l.89) must pass unchanged (spec 17.6) | ADR-093 rejects a seventh MCP tool (UI audit, opening paragraph) |
| The console's Growth view | `console/web/console.js` (`VIEWS` l.9-10, `loadGrowth` in `LOADERS` l.3323, `meter()` l.2518), `console/server.py` (`ROUTES`, l.698), `presence/web/destinations.mjs` (`growth`, l.54) | extend | A first card "Sleep" in Mind › Growth, in its own lazily loaded module; `GET /api/sleep` and `POST /api/sleep/{now,wake,pause,resume,cancel,config}`; the Autonomy view's meters reused for budgets (spec 11) | Growth is where development is shown (UI audit §1); the label change and the trends chart wait for the owner (D-S9) |
| The Presence aggregator | `presence/aggregator.py` (`ACTIVITIES`, l.35) | extend | One source `sleep` mapped to existing activities: asleep = `resting`, B = `consolidating`, E and F = `analyzing`; C is already shown by the research path (spec 11) | No new Presence word (ADR-093; UI audit §5) |
| The sleep package | `sleep/` (not in `a9e03be`) | new | `window.py`, `config.py`, `cycle.py`, `admit.py`, `foreground.py`, `agenda.py`, `snapshot.py`, `phases.py`, `report.py`, `cli.py`, `data/policy_verdicts.json` (spec 3, 16) | Nothing today holds a local-time window, a per-cycle budget for non-web work, a cycle lifecycle or a persistent agenda (RUNTIME §9) |
| Table `sleep_cycles` | `instance/schema.py`, migration 27 (new) | new | One row per cycle: window, trigger, state, phase, owner request, budget, spent, lease, close reason, report (spec 4) | The cycle's state must survive restarts; nothing in memory |
| Table `sleep_steps` | migration 27 (new) | new | One row per cycle, phase and step: state, reason, tries, times, result (spec 4) | Two-phase steps and resume with no second write (spec 5) |
| Table `sleep_agenda` | migration 27 (new) | new | Questions, re-checks and hypotheses with their `ref`, status, attempts, parent and `task_id`; no question text (spec 4) | No agenda table exists; the de facto agenda is spread over five places (RUNTIME §4) |
| Table `sleep_snapshots` | migration 27 (new) | new | One dated row a day of numbers `self_description.build`, `competence.registry` and the cycle's counters returned (spec 4) | The registry is recomputed on read, so a 7, 14 or 30-day report needs dated copies (EVALUATION §7) |

Where the code differs from this table: the package has two more modules than the last rows name, `refs.py` (the
words a record may hold) and `view.py` (the console's record); the Presence mapping has no `resting` (section 9); and
the curiosity question of the "Curiosity's ranking" row was answered by keeping the ending `cancelled`, which the
futility count does not read (section 7, phase C).

## 2. What sleep is and is not

Sleep is an orchestrator. It is the package `src/neuroscifi/sleep/`, outside the cognitive core (`mcs/`), and every
phase calls a module that existed before it. It holds:

- a **schedule** (one window per weekday, in a time zone) and an **intensity** that picks a fixed budget;
- a **cycle** record and a **step ledger**, so a cycle survives restarts and never does a step twice;
- a **research agenda**: what it asked, what came of it, what it led to;
- one **dated snapshot** a day of numbers the existing builders return;
- a **wake report** per cycle, in fixed words with record ids.

It is not:

- **a model user.** No step calls a model, at any intensity; the budget table has 0 model calls in every row.
- **a writer of knowledge or evidence.** It adds no support row, no knowledge record, no claim, no hypothesis of its
  own. Its research is ordinary `curiosity` research tasks that the existing pipeline runs and stores.
- **a source of change to itself.** Nothing it finds applies itself. A different way of choosing, ordering, stopping or
  allocating research is a *candidate policy*: it lives in the benchmark harness, is measured there, and could be
  switched on only by the owner. No candidate is switched on, and none has a verdict (all read `not_run`).
- **enabled by a missing setting.** Setup explicitly saves an enabled row for new individuals. With sleep off, a pass of the tick does nothing sleep
  related, and the individual is the same with or without that pass
  (`tests/sleep/test_sleep_wiring.py::test_with_sleep_off_an_individual_is_the_same_with_or_without_advance`).
- **a second scheduler.** It is driven by the passes that already run: the tick timer and `nsf start` (section 5).

With its defaults a cycle changes no rule by which the individual learns. It can differ from the system without sleep
only in three ways, all in phase C: a linked task stops when its cycle ends, a cycle has a task cap, and an unfinished
item is deferred (spec 16.6).

## 3. The package

| Module | Lines | What it does |
|---|---|---|
| `window.py` | 333 | Windows from the schedule in a time zone: the open window, the next one, missed ones; nonexistent and repeated local times; the zone fallback words |
| `config.py` | 360 | The `sleep` setting (on/off, schedule, zone, intensity, duration, money cap) with its validation; the fixed budget table `BUDGETS` |
| `cycle.py` | 1372 | The lifecycle: `advance(db, now)`, `start_now`, owner requests, the lease, the step kinds, the closing steps, missed windows, what a cycle has spent and has left |
| `admit.py` | 127 | `admit()`, the one check before any work, and `task_may_run()`, the stop check of a linked research task |
| `foreground.py` | 109 | Whether the owner is active: an owner task running or asked in the last 5 minutes, a voice session, a model answer in the last 2 minutes |
| `refs.py` | 715 | The allowlist of words and references a sleep record may hold (`checked(strict=True)`) |
| `phases.py` | 1290 | The working steps of phases A to E and the validation and reporting steps of closing |
| `agenda.py` | 264 | The agenda's rows, statuses, follow-up guard and subject digest |
| `snapshot.py` | 224 | The day's snapshot: numbers copied from `self_description.build` and `competence.registry`, file size, 400 days kept |
| `report.py` | 283 | The wake report (lines of phase, line word, count, fixed word, references) and the shipped verdict file |
| `view.py` | 198 | The console's record (`GET /api/sleep`) |
| `cli.py` | 742 | `nsf sleep` and its plain words |
| `data/policy_verdicts.json` | | The candidate policies and their verdicts: evidence `none`, every verdict `not_run`, `model_weights` `[]` |

Lines are counted at `1931f1b`. Outside the package sleep changed: `webcortex/scheduler.py` (`tick` calls
`sleep.cycle.advance` first; the worker's stop check asks `admit.task_may_run`), `webcortex/autonomy.py` (the path
`sleep` of `admission`), `start_cli.py` (the 15-minute sleep pass), `background.py` (two activities),
`instance/schema.py` (migration 27), `instance/store.py` (the safety copy up to 27), `instance/checkpoints.py` (the
setting carried through a restore), `instance/governance.py` and `instance/forget_rules.py` (forget),
`self_description.py`, `presence/aggregator.py`, `console/server.py` and `console/web/sleep.mjs`.

```
   tick timer (installed disabled)        nsf start (always, every 900 s)        nsf sleep now / wake / tick
   nsf web tick                           nsf sleep tick                          (the owner, once)
        |                                      |                                        |
        +--------------------------------------+----------------------------------------+
                                               |
                                   sleep.cycle.advance(db, now)        one bounded pass (at most 60 s)
                                               |
                 +-----------------------------+------------------------------+
                 |                             |                              |
          admit.admit()                 lease on the cycle row          the next step row
       (window, quiet, owner,        (held only during the pass,     (pure / own / safe / probed)
        voice, model, pressure,        fenced writes)                         |
        writes paused, budget)                                                |
                                                 +-----------------+-----------+----------------+
                                                 |                 |                            |
                                          existing modules   orchestrator.submit          sleep's own tables
                                          read: reflection,  (origin curiosity, the        sleep_cycles, sleep_steps,
                                          competence, sweep, admission's mode, the         sleep_agenda,
                                          sentinel.check,    cycle's request tag)          sleep_snapshots
                                          self_description          |
                                                                    v
                                                           the research worker (unchanged)
                                                           stop check: admit.task_may_run
```

## 4. Data

Migration 27 adds four tables (`src/neuroscifi/instance/schema.py`). `MCS_LAST_VERSION` stays 26.

| Table | One row per | Holds | Kept |
|---|---|---|---|
| `sleep_cycles` | cycle, or missed window | window, trigger (`schedule` or `manual`), state, phase, the owner's request (word, by, at), intensity, budget, spent, lease (holder, until), closed at, close reason, report | for ever |
| `sleep_steps` | cycle, phase and step | state (`started`, `done`, `skipped`, `refused`, `failed`), reason word, tries, times, result | for ever (deleted with its cycle) |
| `sleep_agenda` | question, re-check or hypothesis | kind, `ref` (a whole reference `<kind>:<id>`), subject digest, status, attempts, created and last cycle, parent, research task id | until its reference or task is forgotten |
| `sleep_snapshots` | day | the cycle that wrote it, a record of numbers, counts and ids | the newest 400 days |

What the schema guarantees, by constraints, indexes and triggers:

- **One open cycle** (a partial unique index over the open states) and **one row per scheduled window** (a partial
  unique index on `window_start` for trigger `schedule`).
- **A cycle's budget is fixed when it opens** (a trigger refuses any change).
- **No row is replaced or renamed** (`INSERT OR REPLACE` and a change of key are refused by triggers).
- **Times only move forward** on a row; a closed cycle holds no lease; a `missed` row has no phase, holder or report.
- **No free text.** Every JSON column is an object of bounded size (64 KiB, reports and snapshots 256 KiB) and the
  agenda stores no question text: it is rebuilt from `ref`.

**The safety copy.** `instance/store.py` takes one copy of the file before it migrates a file at 26 to 27
(`SAFETY_COPY_LAST = 27`); a file older than 26 gets one copy in all; a file already at 27, or a file only just
created, gets none. If the copy cannot be saved (the folder is not writable, or free space is less than the file's
size plus the minimum free space), the open is refused and the file stays at 26. Software of schema 26 refuses a
file at 27. The copy is short-lived (section 2 of `docs/operations/MIGRATIONS.md`); [OPERATIONS.md](OPERATIONS.md)
section 9 says how to keep a way back.

## 5. Lifecycle

`advance(db, now)` is the whole engine. It does one bounded **pass**: it opens a cycle when a window is open and
`admit` passes, records missed windows, applies a pending owner request, runs steps until the pass has used 60 s of
wall time, the process's resident memory passes 2 GiB at a step boundary, or there is nothing to do, and returns a
small record. Nothing lives in memory between passes. Three things call it: the tick (`webcortex/scheduler.tick`, as
its first line, before the web-access check, so a failure of sleep is one line of the tick's report), the pass of
`nsf start` (`nsf sleep tick` every 900 s, always scheduled), and the owner's `nsf sleep now`, `wake` and `tick`.

```
                 window open, admit passes; or "sleep now"
   (none) ---------------------------------------------> running <-----------------+
     |                                                  |   |  ^                    |
     | a whole window passed while on                    |   |  | admit passes       | resume
     v                                                  |   v  |                    |
   missed                                    admit refuses  yielding        pause   |
                                                        |                  -------> paused
                                                        |
        window end, duration cap, budget spent, wake, work done, a step out of tries,
        a pause that reached window end, a pass that stopped part-way (interrupted),
        the clock set back (clock_moved)
                                                        |
                                                        v
                                                     closing ----- closing steps done ----> completed
   any open state --- cancel (or the setting off or damaged at a step boundary) ---> cancelled
```

**States**: `running`, `paused`, `yielding`, `closing` (open); `completed`, `cancelled`, `missed` (closed). The legal
moves are `cycle.MOVES`; any other move is refused
(`tests/sleep/test_sleep_cycle.py::test_move_makes_each_legal_move_and_refuses_every_other`).

**Close reasons**: `work_done`, `window_end`, `duration_cap`, `budget_spent`, `wake`, `step_failed`, `pause_ended`,
`interrupted`, `clock_moved`, `cancelled`, `missed`. Every cycle ends by its window's end or by its opening plus its
duration cap, the earlier: a standard cycle lasts at most 90 minutes even in a 7-hour window. A cycle found open
after that end closes `interrupted` when nothing was seen working near the end (its last step boundary and the last
sign of life of any research task both more than 30 minutes before the end, or its lease taken over after the end);
otherwise `window_end`, `duration_cap` or `pause_ended`. A cycle opened more than 30 minutes after the current clock
closes `clock_moved`.

**Missed windows.** A window that passed while sleep was on, with no cycle, is one `missed` row, at most the last 7
after downtime, and only since the setting was last saved on. A window refused from start to end is also `missed`.
Nothing catches up.

**Owner commands are requests.** `pause`, `resume`, `wake` and `cancel` write the request, who made it and when, in
one short transaction. With no pass holding the cycle the command applies it at once; otherwise the pass applies it
at its next step boundary, or right after it releases the lease. A pending `cancel` is never replaced. A `pause` of a
waiting (`yielding`) cycle, and a `resume` that `admit` refuses, wait until they can apply. Turning sleep off, or a
setting that cannot be read, is a cancel; saving the setting and requesting the cancel are one transaction.

**Cancel** requests the cancel of the cycle's unfinished research tasks, marks its open agenda items `deferred`,
releases the lease and ends there: no other closing step, no snapshot, no wake report. **Wake** moves the cycle to
`closing`, so the closing steps run.

**The lease** follows the research tasks' pattern: the holder names the host (a digest), process, thread and process
start; the lease lasts 600 s; it is held only during a pass and released when the pass returns, also on an error.
Every write of a pass is fenced on the holder; a pass whose fence fails stops (`lost`). A lease past its expiry, or
held by a process of this machine that is gone, is taken over. Opening a cycle is `BEGIN IMMEDIATE` plus the unique
index, so two starters at once make one cycle
(`tests/sleep/test_sleep_race.py::test_two_real_processes_racing_to_open_make_exactly_one_cycle`).

**Step kinds.** A step's row is its checkpoint; a crash at any boundary resumes with no second row and no second
effect.

| Kind | How it runs | Used by |
|---|---|---|
| `pure` | Reads under a read transaction (a snapshot, no write lock) that is always rolled back; a write is refused by an authorizer and fails the try (`pure_wrote`); its `done` row is written in a short write afterwards | reading steps of A, B, C, D, E, F |
| `own` | One write transaction, interrupted at 5 s; may return `Wait` to be tried again at the next pass | harvest, follow-ups, closing writes |
| `safe` | Calls a function that is safe to run twice | the sweep; the cancel of linked tasks |
| `probed` | Writes a `started` row, probes for an earlier effect (a task with the cycle's request tag), then calls and writes `done` | submissions and re-checks |

Local steps have a 5 s deadline (`deadline`), except `reflect.competence`, `close.validate.mcs` and
`close.snapshot.read`, whose reads of the measurement ledger grow with it (KNOWN_LIMITATIONS.md section 4). A step
has 3 tries. A working step out of tries closes the cycle `step_failed`; a closing step out of tries is recorded
`failed` and closing goes on.

**Closing** is the maintenance activity `sleep.close`, which quiet and the window do not stop (as the nightly sweep);
the working steps are the cognition activity `sleep.cycle`, which quiet holds. Closing runs: cancel the unfinished
linked tasks, defer their open items, total what was spent, settle outcomes, validate, read the shipped verdicts,
read and write the day's snapshot, write the wake report, release.

## 6. Admission and budgets

**`admit()`** is the one check before any work (`sleep/admit.py`). It refuses, in this order: `sleep_off`,
`no_window` or `window_over`, `quiet`, `owner_task`, `owner_task_recent` (an owner task asked in the last 5
minutes), `voice_session` (updated in the last 10 minutes), `model_call` (the local model answered the owner in the
last 2 minutes), `audio`, `pressure` (the existing `background_gate`), `writes_paused`, `budget_spent`, and
`admit_error` when the check itself fails. A manual start is not refused for `owner_task_recent` or `model_call`.
A refusal of an open cycle moves it to `yielding`, never closes it.

**The budget table** is fixed (`config.BUDGETS`, read-only, its digest pinned by
`tests/sleep/test_sleep_config.py::test_the_budget_table_digest_is_pinned`):

| Intensity | Longest cycle | Research tasks | Requests | Bytes | Model calls | Money |
|---|---|---|---|---|---|---|
| light | 30 min | 4 | 200 | 20 MB | 0 | $0.00 |
| standard (default) | 90 min | 8 | 400 | 40 MB | 0 | $0.00 |
| deep | 240 min | 12 | 400 | 80 MB | 0 | the owner's money cap (default $0.00, at most $1000) |

The owner may set a longest cycle from 1 to 1440 minutes in place of the intensity's. A cycle's budget is copied into
its row when it opens and cannot change.

**What a cycle has spent and has left.** "Minutes of work" (`spent.seconds`) is the wall time of passes while the
cycle is `running`: not paused, waiting or between passes, and not the research worker's time. Requests and bytes are
summed over the linked tasks' usage once each task has saved it. What a cycle has left (`cycle.left_now`) is its caps
less what it has spent and less the budgets its unfinished linked tasks hold, so tasks queued together fit the caps
(`tests/sleep/test_sleep_phases_review.py::test_tasks_submitted_together_never_hold_more_than_the_cycles_caps`). A task
whose usage cannot be read counts with no traffic (`usage_unreadable`).

**Research goes through existing admission only.** Phase C asks `autonomy.admission(path="sleep")`: the same rules
(lineage, minimum gain, cooldown, daily allowance) in the same order as the idle path, placed behind the day's
allowance. Each task is queued through the orchestrator with origin `curiosity`, the admission's mode, and a request
tag of the cycle and step. The daily allowance and the rolling caps are charged as for any `curiosity` task; a sleep
cap only lowers them. Re-verification is offered only while the owner's `idle_recheck` is on, in the owner's
`recheck_order`.

## 7. The six phases as built

The plan has 26 working steps and 10 closing steps (`sleep/phases.py`, `sleep/cycle.py`). "Can it move a measured
quantity by construction" refers to the quantities of `BASELINE.md` (accuracy and coverage, catch lag, retention,
calibration, false support, own output, resources).

| Phase | Step (kind) | Reads | Writes | Can it move a measured quantity? |
|---|---|---|---|---|
| A reflect | `report` (pure) | `reflection.report` since the last cycle; counts five deficiency words (`prediction_failed`, `sentences_refused`, `changed_nothing`, `unsettled_past_due`, `mode_underperformed`) | its step row | No |
| | `competence` (pure, no local deadline) | competence registry and calibration (the system's own settlements apart), or `not_observed` while `mcs_observe` is off | its step row | No |
| | `operations` (pure) | research tasks by state, refusals, verified items per task, model calls and latency (inference ledger, read only) | its step row | No |
| B consolidate | `sweep` (safe) | | whatever `governance.sweep` writes (expiry, consolidation, imagined records) | Rows and file bytes, only by running the existing sweep earlier; no support or knowledge change |
| | `lists` (pure) | duplicate and contradiction links, open hypotheses, contested knowledge | its step row | No |
| | `growth` (pure) | file bytes and rows against the last snapshot; above 256 MB or 250,000 rows ends phase C (`growth_bound`) | its step row | Fewer tasks, when the bound is passed |
| C discover | `gate` (pure) | web access, a fresh research-worker heartbeat (`no_worker`), the growth bound | its step row | No |
| | `recheck.1` to `recheck.3` (probed) | only while `idle_recheck` is on: `recheck.select` in the owner's order; the whole task budget must fit | a re-verification task, an agenda row | Yes, as the owner's re-verification does |
| | `submit.1` to `submit.12` (probed) | `autonomy.admission(path="sleep")`: the first of the top 5 admitted subjects not handled in this cycle | a `curiosity` task, its decision event, its agenda row, in one transaction | Yes: a task changes what is known. With the defaults, only through the three differences of section 2 |
| | `harvest` (own) | the linked tasks; waits while one runs | agenda outcomes `kept_provisional`, `disputed`, `unresolved` | No |
| D synthesise | `read` (pure) | hypotheses and contradictions this cycle's tasks produced (kind, reference, parent) | its step row | No |
| | `write` (own) | | follow-up agenda items with their parent: at most 2 per parent, none of a follow-up in the same cycle; bookkeeping only, it never refuses a submission | No |
| E improve | `read` (pure) | `sentinel.check` (or `not_observed`), M1's standing | its step row | No; it sets nothing and never calls `sentinel.enforce` |
| close | `cancel_tasks` (safe), `defer_items` (own), `spent` (own) | the linked tasks | cancel requests; `deferred` items; the cycle's `spent` | The cancel of unfinished tasks is the window-end difference of phase C |
| | `outcomes` (own) | tasks that finished before closing | agenda outcomes | No |
| F validate | `validate.records` (pure) | the cycle's tasks by state, own output admitted (`webcortex.emitted.stored`), knowledge stale or disputed since the last cycle, growth | its step row | No |
| | `validate.mcs` (pure, no local deadline) | retention between the last two snapshots, sentinel findings | its step row | No |
| | `policies` (pure) | the shipped verdict file; reported under E | its step row | No |
| | `snapshot.read` (pure, no local deadline), `snapshot.write` (own) | `self_description.build`, `competence.registry`, file size | the day's `sleep_snapshots` row (a second cycle that day refreshes it) | No |
| | `report` (own) | the step rows | the wake report in the cycle's row | No |

Rules that cut across phases:

- **Skips are words, not failures.** A service that cannot be reached gives `skipped: unavailable` and the cycle goes
  on. A step whose gate did not open gives `gate_closed`.
- **A window that ends during the harvest** goes to closing: synthesise and improve do not run, and the wake report
  writes a `not_run` line for each.
- **An allowance refusal** places nothing: a submission refused because the day's allowance is spent writes no
  agenda row (`allowance_spent`); a re-check refused for it settles its row `dropped`.
- **A forget during a cycle**: when a record a submission stood on is forgotten, the rest of that cycle submits
  nothing (`forgotten`).
- **A task stopped at window end** ends `cancelled`, never consolidates, and is not counted as futile by curiosity
  (`tests/webcortex/test_sleep_stop_check.py`). Its agenda item becomes `deferred`; sleep keeps no order of its own,
  so it goes back to admission like any other subject (spec 16.2). The existing 24-hour cooldown is the only one.

## 8. The words

Every sleep record (step results, reports, snapshots, the agenda's `ref`) passes `refs.checked(strict=True)` before
it is written. It accepts only: fixed keys and values from the allowlists in `refs.py`; whole references
`<kind>:<id>` to the tables sleep may name; sleep's own ids (`slc_`, `sla_`); 16-hex digests; dates `YYYY-MM-DD`;
`owner:<word>`; `sleep:setting_off`; and numbers. It refuses a bare id, an id-shaped string inside other text, and a
list of plain numbers. No free text from a page, a model or the owner can reach a sleep record
(`tests/sleep/test_sleep_phases.py::test_injected_page_text_never_reaches_a_report`).

**Forget reaches everything.** `governance.purge_sleep` runs inside every forget cascade (and in the replay into
restored copies). It deletes agenda rows whose reference or task is gone (after requesting the cancel of an
unfinished task) and scrubs the forgotten ids from step results, cycle reports and snapshots. An SQL prefilter keeps
it to the rows that could hold a reference; it never fails a forget (a fault returns an empty result). The agenda's
`subject_digest` is `sha256("<instance id>:sleep_subject:<key>")` cut to 16 hex; a partner forget does not reach it
(`docs/mcs/FORGET_RULES.md`, gap `relabels_confirmable_by_guess`).

## 9. Interface

**Command line.** `nsf sleep` with `status`, `now`, `wake`, `pause`, `resume`, `cancel`, `tick`, `schedule`, `config`,
`history`, `report` and `agenda`; every command takes `--json`. Exit 0 when done, 2 when refused, with a plain
sentence and the fixed word in parentheses on stderr. [OPERATIONS.md](OPERATIONS.md) section 6 lists each.

**Console.** `GET /api/sleep` returns `view.record(db, now)`: on/off, state, the open cycle, the window, settings,
budget and the budget table, spent, whether a scheduler runs, the last refusal, whether research on its own is
enabled, history, the last report with its steps, the agenda, the policies and the plain words. `POST
/api/sleep/{now,wake,pause,resume,cancel,config}` record the owner's request as `owner:console`; a refusal is 409
with its fixed word, a bad setting 400. The routes never run a pass: after Wake the cycle stays `closing` until the
next pass of a scheduler. The card is `console/web/sleep.mjs`, the first card in Mind › Growth; schedule, intensity,
duration and per-step detail sit behind disclosure. Parity row `console.growth.sleep` in
`docs/ui/FEATURE_PARITY.md`.

**Presence.** `presence/aggregator.py` maps the open cycle's phase to existing activities: consolidate to
`consolidating`; reflect, synthesise, improve, validate and close to `analyzing`; discover to none (the research path
shows its tasks). The source counts only while sleep is on, the cycle is `running` or `closing` and a pass holds a
live lease; it has background priority, below every other background source, and is never shown in family scope. A
paused or waiting cycle, and the time between passes, show nothing: the specification's "asleep = resting" was not
built. Each activity carries a detail sentence ("Sleep: tidying the records ...").

**Self-description.** `self_description.build` has a `sleep` section only in owner scope and only while sleep is on:
intensity, the open cycle, the next window, the last closed cycle, agenda counts. With sleep off the record is
byte-equal to one without sleep.

## 10. Evaluation

The evaluation vehicle is in `src/neuroscifi/acceptance/cognition/` (`sleep_bench.py`, `sleep_arms.py`,
`sleep_worlds.py`, `sleep_splits.py`, and `cycles.py`, where the sleep step runs after the day's queued research and
before scoring), driven by `scripts/bench_sleep.py`; `scripts/sleep_longitudinal.py` builds the 7, 14 and 30-day
report from `sleep_snapshots`. The product cannot import `neuroscifi.acceptance`
(`tests/sleep/test_sleep_scans.py`). The arms are E (the existing system), K and N (comparators), S0 (sleep with
defaults), one S+ arm per candidate policy plus all four together and a no-op, R (the blind rotation) and O, and the
planted controls (good, bad, cheater). The hypotheses, margins and verdict rule are frozen in
[PREREGISTRATION.md](PREREGISTRATION.md) and `docs/quality/evidence/sleep_thresholds.json`. The development run
(60 instances, 14 cycles) and its registered words are in [RESULTS.md](RESULTS.md); what they mean for the limits of
sleep, and that no held-out look was made, is in [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md) section 1.

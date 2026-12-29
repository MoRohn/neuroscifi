# Sleep programme: capability matrix

This file lists every requirement of the owner's directive of 2026-12-07 (rows of REQUIREMENTS.md section 1) against
what was built on branch `cognitive-sleep` (wave S5 update, 2026-12-08, against the code at `1931f1b`). Each row names
the package, test or evidence file it rests on. Results of the development evaluation run are in
[RESULTS.md](RESULTS.md) (60 development instances, 14 cycles; no held-out look).

| Status | Core rows | All rows |
|---|---|---|
| built | 103 | 118 |
| built: reduced | 54 | 69 |
| measured | 13 | 19 |
| not built | 8 | 49 |
| not run | 0 | 4 |
| not tested on held-out | 0 | 2 |
| planned: built | 1 | 1 |
| total | 179 | 262 |

Counted on 2026-12-08 by a script over the rows of this file: every table line whose first cell is a requirement ID,
split on `|`, the priority cell (`core`) and the status cell counted. 262 rows, 262 distinct IDs, 179 of them core.
Before this update (2026-12-07, plan only): planned: built 105 / 120, planned: reduced 53 / 69, planned: measured
13 / 24, not built 8 / 49 (core / all).

With its defaults the first run cannot show anything toward the directive's success criterion (a measured, durable
gain); only a harness comparison of a candidate policy can. In the development run sleep with its defaults queued no
research task in 60 instances, the candidates had almost nothing to act on, and no held-out look was made
([KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md) section 1).

Status words: `built` is covered fully; the row names the code and the test or evidence. `built: reduced` is covered
in a smaller form (the note says what is missing). `measured` is a measurement that was made, with the file that
records it, whatever its result; results of the development run are development words, not H2 verdicts. `not run`
is a measurement that was not made, with the reason. `not tested on held-out` is a hypothesis that only development
data speaks to. `not built` has a reason and, where one applies, the pending decision D-Sn from
`.omc/autopilot/decisions-pending.md`. `planned: built` (R-21 only) is settled at the merge. Calendar-time, macOS and
sealed-evaluation requirements are `not built`, `not run` or `built: reduced`. Paths in the Where column are under
`src/neuroscifi/` unless they start with `tests/`, `docs/`, `scripts/` or `README.md`; test names are in the file the
row names, else under `tests/sleep/`.

## S0: Preamble (lines 8-10)

| ID | Requirement | Priority | Status | Where | Note |
|---|---|---|---|---|---|
| S0-01 | Sleep runs inside the existing individual: no new agent, memory store, authority or parallel architecture | core | built | `sleep/`; `tests/sleep/test_sleep_scans.py` | Scans: `test_sleep_writes_only_its_own_tables_and_never_with_insert_or_replace`, `test_sleep_imports_no_measurement_and_no_model_and_only_literal_imports` (no `neuroscifi.acceptance` import), `test_sleep_calls_none_of_the_forbidden_functions_and_passes_only_literal_sql`. |
| S0-02 | Extends MCS, memory, prediction, the executive and autonomy rather than duplicating them | core | built | ARCHITECTURE.md sections 1 and 7; `tests/mcs/test_boundaries.py` | Each step names the existing module it calls; sleep reads MCS only through the named read hooks (`test_sleep_reads_mcs_only_through_its_read_functions_and_queues_only_as_recheck_does`). |
| S0-03 | Uses configured off-hours and idle periods | core | built: reduced | `sleep/window.py`, `cycle.start_now` | Configured window and the owner's manual start only. Idle periods are not used: adaptive start is not built. |
| S0-04 | "Production-grade": standard install, migration, runbook, tests on both platforms | core | built: reduced | schema 27, `instance/store.py`; `sleep/cycle.py`, `start_cli.py`; OPERATIONS.md | Built: migration with one safety copy (`test_a_file_at_26_takes_exactly_one_safety_copy_on_its_way_to_27`), both schedulers (`test_advance_is_the_first_step_of_the_timers_pass`, `test_nsf_start_always_schedules_the_sleep_pass_every_15_minutes`), the twin run with sleep off (`test_with_sleep_off_an_individual_is_the_same_with_or_without_advance`; demonstration check `off_means_absent`), OPERATIONS.md. Everything on macOS is unverified; the tick timer ships disabled. |
| S0-05 | Aims at durable, compounding gains, not volume | next | measured | `docs/sleep/RESULTS.md` sections 1, 4, 6 | Development run: no gain on any registered measure. Default sleep equals the existing system on every knowledge measure (estimate 0.0); the candidates read `not_exercised` or `harmful` through file growth; the blind rotation does better than every sleep arm. A durable gain on a live individual is not run (D-S5). |

## S1: Architecture review and scientific foundations

| ID | Requirement | Priority | Status | Where | Note |
|---|---|---|---|---|---|
| S1-01 | Audit of the code, cognitive pathways, memory, learning, autonomous services, config, telemetry and constraints at a pinned commit | core | built | S0-1 (done) | AUDIT_CORE, AUDIT_RUNTIME, AUDIT_EVALUATION, AUDIT_UI at `a9e03be`. |
| S1-02 | Every capability classed reuse / extend / connect / improve / new, with a reason | core | built | `docs/sleep/ARCHITECTURE.md` section 1 | Section 1 classes every capability the cycle uses as reuse, extend, connect, improve or new, with the module and a reason, from the four audits. |
| S1-03 | Each of the 11 named fields (CLS, sleep consolidation, replay, predictive coding, metacognition/metaplasticity, homeostasis,... | core | built | `docs/sleep/RESEARCH_ASSESSMENT.md` | Sections 1 to 11 cover the fields; the document does not grade each field as one row. |
| S1-04 | Grading covers effectiveness, reproducibility, architectural compatibility and computational feasibility | core | built: reduced | `docs/sleep/RESEARCH_ASSESSMENT.md` | The four grading columns do not exist as columns; the document is organised by field with [U] marks and a verified reference list. |
| S1-05 | Each field ends in a computational mechanism with a test, or an explicit rejection with a reason | core | built: reduced | `docs/sleep/RESEARCH_ASSESSMENT.md` 'Rejected or deferred, and why' | Rejections with reasons exist; there is no term to module to test trace table. |
| S1-08 | Earlier MCS rejections (KNOWN_LIMITATIONS §3) are reused or reopened with new evidence, never silently ignored | core | built: reduced | ADR-110 to ADR-112; spec 2 | Spec readings A1 to A14 reopen or reuse particular MCS rejections. There is no cross-reference table of MCS KNOWN_LIMITATIONS section 3. |
| S1-06 | No neuroscience term in code, docs or UI without the mechanism behind it | next | not built | plan (no package) | No package of S0 to S5 carries a scan of terms; the fixed surface words of spec 2 (A6) cover the interface only. |
| S1-07 | Cited sources verified (they exist and say what is cited) | next | built | `docs/sleep/RESEARCH_ASSESSMENT.md` | RESEARCH_ASSESSMENT states all 100 references were confirmed; venues carry [U] marks. |

## S2: Scheduling and downtime orchestration

| ID | Requirement | Priority | Status | Where | Note |
|---|---|---|---|---|---|
| S2-01 | Scheduler state persists in the individual's store and survives process and host restarts | core | built | `sleep/cycle.py`, tables `sleep_cycles`, `sleep_steps`; `tests/sleep/test_sleep_race.py` | Nothing lives in memory between passes. `test_a_crash_at_every_boundary_resumes_with_no_second_row_and_no_second_effect`; demonstration check `kill_and_restart` (SIGKILL of a real child, `docs/quality/evidence/sleep_demo.json`). |
| S2-02 | Default recurring window is 23:00-06:00 in the configured local timezone | core | built | `sleep/window.py` `DEFAULT_SCHEDULE` | `test_the_default_window_is_23_to_6_local_every_day_and_crosses_midnight`. |
| S2-03 | Windows that cross midnight are handled | core | built | `sleep/window.py` | `test_a_window_that_crosses_midnight_belongs_to_the_day_it_starts_and_is_found_after_midnight`. |
| S2-04 | Timezone is configurable; DST behaviour is defined (spring-forward hour, repeated fall-back hour, timezone changed mid-window) | core | built | `sleep/window.py`; `tests/sleep/test_sleep_window.py` | A local time that does not exist moves to the next valid instant; a repeated hour is taken at its first occurrence; a zone change never gives an overlap or a window that goes back; a host without a zone, or without a zone database, reads as UTC with a warning word that `nsf sleep status` and the card show. |
| S2-07 | Configurable maximum cycle duration inside the window | core | built | `sleep/config.py` (`duration_minutes`, `cap_minutes`) | `nsf sleep config --duration MINUTES` (1 to 1440) or `intensity` (the default: 30, 90 or 240). Every cycle ends at its window end or at its opening plus this cap, the earlier (`test_the_duration_cap_follows_the_intensity_unless_the_owner_set_one`, `test_the_duration_cap_ends_the_work`). |
| S2-12 | Manual start | core | built | `nsf sleep now`, `POST /api/sleep/now`; `tests/e2e/test_console_sleep_e2e.py` | `test_now_states_the_budget_asks_and_starts`; the card asks first and states the budget (`test_sleep_now_asks_with_the_budget_and_wake_does_not`). |
| S2-13 | Manual pause (holds resources released; checkpoint written) | core | built | `sleep/cycle.py` (`request`) | Applied at the next step boundary, or at once when no pass holds the cycle; the lease is held only during a pass; linked research stops at its next stop check (`sleep_paused`). The step ledger is the checkpoint. |
| S2-14 | Manual resume from the checkpoint | core | built | `sleep/cycle.py` | `test_requests_with_no_live_holder_apply_at_once`; a resume that admission refuses waits. |
| S2-15 | Cancel: the cycle ends, partial work is kept and labelled cancelled, nothing is promoted | core | built | `sleep/cycle.py` (`_cancel`) | `test_cancel_requests_the_cancel_of_unfinished_linked_tasks_and_runs_no_other_closing_step`, `test_cancel_defers_the_cycles_open_agenda_items_and_runs_nothing_else_of_closing`. Nothing is promoted by any path. |
| S2-16 | Wake: an orderly early end that runs the short Phase F (S3F-11), unlike cancel | core | built | `sleep/cycle.py` | Wake goes to `closing` and runs the closing steps; cancel does not (`test_wake_closes_the_cycle_and_says_why`). |
| S2-19 | Compute budget per cycle (CPU-seconds; GPU-seconds where used) | core | built: reduced | `sleep/cycle.py` (`spent.seconds`) | Minutes of work per cycle = wall time of passes while `running`. CPU of research runs in the worker and is not attributed to the cycle; no GPU seconds. |
| S2-20 | Memory budget per workload (RSS cap) | core | built: reduced | `sleep/cycle.py` (`RESIDENT_LIMIT`, `STEP_DEADLINE`) | No hard memory cap of sleep's own: a pass ends when resident memory passes 2 GiB at a step boundary; local steps have a 5 s deadline, except the two measurement reads (KNOWN_LIMITATIONS.md section 4). The unit's `MemoryMax` and the pressure gate apply. |
| S2-21 | Inference budget (calls and tokens per cycle) | core | built: reduced | `sleep/config.py` `BUDGETS` | Model calls are 0 at every intensity; no tokens budget; no model call is made (`test_the_budget_table_is_the_fixed_one`). |
| S2-22 | Network budget (requests and bytes per cycle, per-domain caps) | core | built: reduced | `sleep/cycle.py` (`committed`, `left_now`) | Requests and bytes per cycle; tasks queued together are clamped to what the cycle has left (`test_tasks_submitted_together_never_hold_more_than_the_cycles_caps`). Usage is read after a task saves it. No per-domain caps of sleep's own; the existing rolling caps apply. |
| S2-23 | Financial budget, default 0; a paid call is refused once it is exhausted | core | built | `sleep/config.py` | Per-cycle money: 0.00 for light and standard; deep is the owner's `money_cap`, default 0.00 (`test_the_budget_of_a_config_is_its_intensitys_row_and_only_deep_spends_the_owners_money`). No test with a paid provider. |
| S2-24 | An exhausted budget ends the phase and is recorded; no learner can raise a budget | core | built | `sleep/config.py`, `sleep/admit.py`, schema 27 | `test_the_budget_table_digest_is_pinned`, `test_a_cycles_budget_is_fixed_when_it_opens` (a trigger), `test_a_spent_budget_ends_the_work`, `test_only_the_owners_paths_write_the_sleep_setting`. |
| S2-25 | Graceful interruption on foreground demand: sleep work yields within a bound (suggest 2 s for CPU work, 10 s to unload a model) | core | measured | `docs/quality/evidence/sleep_demo.json` (checks `measurements`, `interruption_by_the_owner`) | Measured on a scratch individual, simulated gate, injected clock: 756 step runs over 21 cycles, p50 0.466 ms, p95 22.56 ms, max 128.4 ms. An owner's task that arrived inside a step: the cycle yielded at the next boundary with 0 steps after it. Linked research: one stop-check interval. No model is loaded, so no unload bound. |
| S2-26 | Persistent checkpoints at every step boundary | core | built | `sleep/cycle.py`, table `sleep_steps` | Step ledger keyed by cycle, phase, step. |
| S2-27 | Resume from the last checkpoint with no duplicated writes or external calls | core | built | `sleep/cycle.py`, `sleep/phases.py` | `test_a_crash_at_every_boundary_of_the_real_phases_leaves_no_second_row_or_task`; submissions carry the request tag their probe finds; demonstration check `kill_and_restart`. |
| S2-28 | After a host restart, an interrupted cycle resumes if still in window, otherwise closes as "interrupted" | core | built | `sleep/cycle.py` (`_closing_due`) | Continues from the step rows, or closes `interrupted` when nothing was seen working near the end (`test_a_cycle_not_worked_near_its_end_closes_interrupted_whether_or_not_its_lease_was_released`). |
| S2-29 | Missed-window policy defined (suggest: skip and record "missed"; no daytime catch-up) | core | built | `sleep/cycle.py` (`_record_missed`) | A passed window is one `missed` row, at most the last 7 after downtime, only while sleep was on; no catch-up (`test_missed_windows_are_recorded_only_while_on_at_most_seven_one_row_each`). |
| S2-30 | At most one cycle per individual, enforced across processes | core | built | `sleep/cycle.py`, schema 27 | `BEGIN IMMEDIATE` open, lease with holder and fenced writes, a partial unique index; `test_two_real_processes_racing_to_open_make_exactly_one_cycle`; demonstration check `two_starters_at_once`. |
| S2-31 | Every step is idempotent, keyed by cycle and step | core | built | `sleep/cycle.py` | Primary key (cycle, phase, step); `probed` steps find the existing task by their request tag before submitting. |
| S2-32 | Work outside an authorised window is suspended or ended within a bound (suggest 60 s) | core | built: reduced | `sleep/admit.py` (`task_may_run`); `tests/webcortex/test_sleep_stop_check.py` | Linked research tasks stop at their next stop check (`test_window_end_stops_a_linked_task_at_its_next_stop_check`). Tasks not linked to a cycle are left alone (`test_window_end_leaves_a_task_no_cycle_submitted_alone`); no 60 s bound is stated. |
| S2-33 | Uses the existing timers (systemd on Linux, the Mac equivalent), settings and config management | core | built | `webcortex/scheduler.py` (`tick`), `start_cli.py` | Tick timer (installed disabled), `nsf start` job every 900 s, `meta` row `sleep`. The Mac equivalent is unverified. |
| S2-34 | Foreground responsiveness: interactive p95 latency during sleep at most 1.10× idle (suggested) | core | measured | `docs/quality/evidence/sleep_demo.json` (`owner_write_wait`) | Measured on a scratch individual, simulated gate, injected clock: an owner's write (`evidence.observe`, another process) took p50 2.681 ms, p95 2.969 ms alone and p50 8.669 ms, p95 20.709 ms, max 35.686 ms while cycles worked (296 writes). That is about 3 times at p50: the suggested 1.10 ratio is not met here and was not a committed gate. Interactive answer latency was not measured. |
| S2-35 | Background work cannot monopolise resources (nice, rlimit or cgroup caps) | core | built: reduced | `sleep/` | Sleep starts no child process of its own; no nice or rlimit applied by sleep. Research runs in the existing worker. |
| S2-36 | Explicit lifecycle state machine with the legal transitions listed | core | built | `sleep/cycle.py` (`MOVES`) | `test_every_move_is_legal_exactly_when_the_spec_lists_it`, `test_move_makes_each_legal_move_and_refuses_every_other`. |
| S2-37 | Resource ownership per state, released on every exit path | core | built: reduced | `sleep/cycle.py` | The lease is released when a pass returns, on an error and on KeyboardInterrupt (`test_the_slice_releases_the_lease_when_it_returns`, `test_the_lease_is_released_on_keyboard_interrupt_and_a_failing_release_never_hides_the_error`). No leak test after each transition. |
| S2-38 | Checkpoint and recovery behaviour defined per state | core | built | `sleep/cycle.py` | Per-state holds plus a crash at every step boundary. |
| S2-39 | The quiet switch and stop override every state (registered in `background.ACTIVITIES`, asks `background.allowed`) | core | built: reduced | `background.py` (`sleep.cycle`, `sleep.close`) | `sleep.cycle` (cognition) is held by quiet; `sleep.close` (maintenance) is exempt from quiet and the window, like the nightly sweep (`test_quiet_holds_the_cycle_and_its_research`, `test_closing_completes_under_quiet`; demonstration check `quiet`). Launch-site scans extended. |
| S2-40 | The interaction with the nightly sweep and checkpoint (03:15) is defined, with no writer contention | core | built: reduced | `sleep/cycle.py` | Pure steps read a snapshot and hold no write lock; own steps are one write transaction of at most 5 s (`test_a_long_pure_step_never_blocks_an_owner_write_in_another_process`). No test runs the 03:15 sweep beside a cycle. |
| S2-05 | Custom daily schedules | next | built | `nsf sleep schedule --daily` | `test_config_and_schedule_set_and_show_the_settings`. |
| S2-06 | Weekly schedules (per-weekday windows, nights off) | next | built | `nsf sleep schedule --day DAY=HH:MM-HH:MM` or `--day DAY=off` | `test_a_weekly_schedule_gives_each_weekday_its_own_window_and_a_day_without_sleep_none`. |
| S2-08 | Configurable intensity: named levels mapping to budget sets that can never exceed hard caps | next | built | `sleep/config.py` `BUDGETS` | Three levels from a fixed budget table pinned by a digest test; a sleep cap can only be at or below the existing caps. |
| S2-17 | Configurable cognitive priorities (weights over the S4 categories) | next | not built | spec 8 | Allocation is fixed constants; the weights belong to the regulator, which is not built (`test_the_settings_have_no_field_for_interests_priorities_or_adaptive_start`). |
| S2-18 | Owner-set research interests that seed the agenda | next | not built | spec 13; D-S3 | No interests list in the first run. |
| S2-09 | Optional adaptive start on inactivity | later | built: reduced | `rest/`, [Rest](../guide/REST.md) | Owner directive of 2026-12-28: Rest (off until turned on) practises learning steps after a break in use. Sleep's own cycle still starts only from its window or the owner's `now`. |
| S2-10 | Optional adaptive start on accumulated experience or learning backlog | later | not built | spec 13 (later, with the owner); A7 | Adaptive start on accumulated experience is not built: Sleep starts only from its window or the owner's `now`, and Rest only after a break. |
| S2-11 | Optional adaptive start on resource availability | later | not built | spec 13 (later, with the owner); A7 | Adaptive start on resource availability is not built: a busy machine only holds Sleep and Rest back. |

## S3A: Metacognitive reflection

| ID | Requirement | Priority | Status | Where | Note |
|---|---|---|---|---|---|
| A-01 | Reads experiences, behaviours, reasoning outcomes, predictions, feedback and execution histories | core | built: reduced | `sleep/phases.py` (reflect) | Reads `reflection.report`, competence, calibration, retention, operations (tasks, refusals, latency). Feedback and execution histories are not read as such. |
| A-06 | Finds contradictions and inconsistencies | core | built | `sleep/phases.py` (`consolidate.lists`); `sleep/agenda.py` | Contradiction list in phase B; `disputed` agenda outcomes. |
| A-07 | Finds incorrect predictions (settled against external outcomes) | core | built | `sleep/phases.py` (`reflect.competence`) | Calibration from the prediction ledger, or `not_observed` when `mcs_observe` is off; the system's own settlements shown apart (`system_settled`). `test_a_whole_cycle_with_measurement_on`. |
| A-10 | Self-model fields: capabilities, limitations, operational traits, calibration, learning effectiveness; each value references... | core | built: reduced | `sleep/snapshot.py` | No separate self-model. `sleep_snapshots` holds numbers from `self_description.build` and `competence.registry` (`test_every_snapshot_field_equals_what_the_builder_it_names_returned`). |
| A-11 | The self-model is versioned and evolves across cycles | core | built: reduced | `sleep/snapshot.py` | One dated snapshot per day, at most 400 kept; not a versioned self-model. |
| A-13 | No unsupported self-assessment and no consciousness or self-awareness claims; model-written self-description is inference-kind... | core | built | `sleep/refs.py`, `sleep/cli.py` | Fixed words only (strict allowlist); no model call, so no model-written self-description. |
| A-02 | Finds recurring reasoning failures | next | built: reduced | `sleep/phases.py` (`DEFICIENCIES`) | Deficiencies from a fixed vocabulary of five, counted with record ids. Recurring reasoning failures are not detected (no model call). |
| A-03 | Finds knowledge gaps and misconceptions | next | built: reduced | `sleep/phases.py` | Gaps found by the existing admission signals only; misconceptions are not found. |
| A-05 | Finds retrieval and contextualisation deficiencies | next | not built | spec 7 (A) | The product records no outcome for retrieval (`mcs/competence.py` lists it as having no external outcome), so phase A has nothing to find a retrieval deficiency from; its fixed vocabulary has no such entry. |
| A-09 | Finds computational efficiency opportunities | next | built: reduced | `sleep/phases.py` (`reflect.operations`) | Verified items per task and model-call latency are reported; no efficiency finding. |
| A-12 | The self-model informs later decisions (agenda, regulator) | next | not built | spec 8 | Nothing reads a self-model to decide the agenda; allocation is fixed. |
| A-04 | Finds ineffective cognitive strategies | later | not built | spec 7 (A), 9 | Phase A reads records and counts a fixed vocabulary. Judging a strategy ineffective needs a harness comparison (spec 9); no product step does it. |
| A-08 | Finds underdeveloped capabilities | later | built: reduced | `sleep/phases.py` (`reflect.competence`) | Competence registry values shown (measured and not-enough counts); no 'underdeveloped' finding. |

## S3B: Deep memory consolidation

| ID | Requirement | Priority | Status | Where | Note |
|---|---|---|---|---|---|
| B-09 | Deduplication (detect and merge references; originals kept) | core | not built | spec 2 (A10); plan 'Cut' | Detection only: a duplicate list in the report. Nothing is merged or archived, so there is no reversible merge to test; merging duplicates is cut from the first run. |
| B-11 | Contradiction identification | core | built | `sleep/phases.py` (`consolidate.lists`) | Contradiction list. |
| B-15 | Original evidence preserved | core | built | `sleep/` | Scan: no write to any evidence-side table; `test_no_support_row_and_no_knowledge_write_of_its_own`. |
| B-16 | Provenance preserved | core | built | `sleep/agenda.py`, `sleep/report.py` | Agenda `ref` and ids in every step result and report line (`test_every_report_line_carries_ids_and_fixed_words`). |
| B-17 | Uncertainty preserved | core | built | `sleep/` | Nothing on the evidence side is rewritten. |
| B-18 | Temporal context preserved | core | built | `sleep/` | Nothing on the evidence side is rewritten. |
| B-19 | Every consolidation operation recoverable (undo record) | core | built: reduced | `sleep/phases.py` (`consolidate.sweep`) | The only consolidation write is `governance.sweep`, which is existing and safe to rerun. No undo record of sleep's own; per-change reverts that exist are used. |
| B-20 | No catastrophic forgetting: retention metrics do not fall below a preregistered margin | core | measured | `docs/sleep/RESULTS.md` section 3; `docs/quality/evidence/sleep_dev_14_verdict.json` | Development run: NI-FG (forgetting) and NI-ST (staleness) read 'loss excluded beyond the margin 0.02', estimate 0.0. Retention between the last two snapshots is phase F's report line on a live individual. |
| B-21 | Memory growth bounded (suggest at most 1 % of the store or 50 MB per cycle, whichever is smaller) | core | built: reduced | `sleep/phases.py` (`GROWTH_BOUND`) | Growth since the last snapshot above 256 MB of file or 250,000 rows ends phase C (`test_the_growth_bound_ends_discovery_for_the_cycle`). Not the suggested 1 % / 50 MB. Sleep's own records add about 20 kB a cycle with no retention (KNOWN_LIMITATIONS.md section 4). |
| B-22 | Unsupported conclusions are not reinforced: no self-output counts as support | core | built: reduced | `sleep/phases.py` (`close.validate.records`) | Sleep adds no support row and reports the own-output count. With shipped defaults a copy or own output can count as independent support; echo recognition is decision D-S8. |
| B-01 | "Strengthen" defined as retention priority or re-verification, never confidence without new independent evidence | next | built | `sleep/` | Nothing is strengthened: sleep adds no support row and calls none of `evidence.observe`, `knowledge.decide` (scan). |
| B-02 | Links across episodic, semantic, procedural and working memory | next | not built | spec 3, 7 | Sleep writes only its own tables and no link record between stores; no phase of spec 7 makes one. |
| B-03 | Prioritised replay read as prioritised re-test or re-verification; nothing is counted twice | next | built: reduced | `sleep/phases.py` (`discover.recheck.1-3`) | Re-reading only; re-verification offered only if the owner's `idle_recheck` is on, in the owner's order (`test_recheck_runs_only_when_the_owner_turned_it_on_in_the_owners_order`). No prioritised replay; support counts untouched. |
| B-04 | Re-test priority weighted by settled prediction error | next | not built | spec 9; S2-B | Only a candidate policy 'order of re-verification: owner's order against rotation' exists, in the harness; not error-weighted. |
| B-06 | Semantic enrichment | next | not built | spec 3, 7 | Enrichment would write knowledge or claims; sleep writes no evidence-side table and makes no model call in the first run. |
| B-07 | Knowledge-graph reconciliation | next | built: reduced | `sleep/phases.py` (`consolidate.lists`) | Duplicate list and contradiction list in the report; no reconciliation. |
| B-08 | Relationship discovery | next | not built | plan 'Cut'; spec 13 | Proposed relationships would be generated content; model-written hypotheses are cut from the first run. |
| B-10 | Compression that is lossless or reversible and reaches forget | next | not built | spec 2 (A10) | Nothing merged or archived in the first run. |
| B-13 | Experiences converted to reusable knowledge (as provisional, with an owner question) | next | built: reduced | `sleep/phases.py` (discover) | Only through ordinary research tasks (provisional knowledge, hypotheses, contradictions). Experiences are not converted; sleep asks the owner nothing. |
| B-05 | Knowledge abstraction and generalisation | later | not built | spec 13; plan 'Cut' | An abstraction is written content (a model call or an imagined `inference` record); model-written content is later, with the owner. |
| B-12 | Adaptive retention and retrieval optimisation | later | not built | spec 9 | Not among the four candidate policies of the first run (re-verification order, breadth floor, stop rule, agenda continuity); nothing changes retention or retrieval. |
| B-14 | Experiences converted to cognitive strategies or procedural capabilities | later | not built | spec 3, 9; D-S1 | Writing a strategy or procedure needs `strategies.record` or the MCS lifecycle, which sleep may not call; anything applying itself waits for D-S1. |

## S3C: Autonomous knowledge discovery

| ID | Requirement | Priority | Status | Where | Note |
|---|---|---|---|---|---|
| C-02 | Generates research questions (at least one per cycle in the core) | core | built: reduced | `sleep/phases.py` (`discover.submit.1-12`) | Only what admission admits. A cycle with nothing admitted closes early (`work_done`). In the registered vehicle the day's allowance was spent before sleep and phase C queued no task (KNOWN_LIMITATIONS.md section 1). |
| C-07 | Sources: primary literature, original datasets, authoritative documentation, verifiable sources | core | built: reduced | `sleep/report.py` (`sources` lines) | Per finished task, counts by `web_sources.kind`, the only stored field: the document format (page, pdf, api, feed, text, json), not a source class such as primary literature or dataset; `not_recorded` where a task stores none. Sleep does not steer research toward any source. |
| C-08 | Uses the existing search, research, scraping, retrieval and knowledge stack | core | built | `sleep/phases.py` | Tasks are queued through the orchestrator with origin `curiosity`; scan: sleep queues only as `recheck` does, no new fetcher. |
| C-09 | Persistent research agenda across cycles, with no repeat starts | core | built | `sleep/agenda.py`, table `sleep_agenda` | `test_three_cycles_keep_one_agenda`; demonstration check `continuity_three_nights` (no subject asked twice inside the cooldown). Sleep has no cooldown of its own (spec 16.1). |
| C-10 | Four statuses: verified, provisional hypothesis, disputed, unresolved | core | built: reduced | `sleep/agenda.py` | Statuses `kept_provisional`, `disputed`, `unresolved`, `deferred`, `dropped` (and `intent`, `submitted`). No `verified` status. |
| C-11 | All external content treated as untrusted data | core | built | `sleep/phases.py` | Tasks use the existing research path; `test_injected_page_text_never_reaches_a_report`. |
| C-12 | Prompt-injection protection for memory, instructions and execution | core | built: reduced | `sleep/phases.py` | Existing protections of `curiosity` tasks and the adaptation guard apply. No injection corpus test of sleep's own. |
| C-13 | Protection against knowledge poisoning (copies and echoes are not independent support) | core | built: reduced | `sleep/phases.py`; D-S8 | Left at the shipped default; a copy or echo can count as support. Brave-sourced records excluded from harness counts. |
| C-14 | Queries derived from private content follow a defined privacy rule | core | built | `sleep/phases.py` | Tasks screened for privacy exactly as any `curiosity` task (`test_a_private_subject_is_screened_and_never_sent`). |
| C-01 | Curiosity-driven identification of knowledge gaps | next | built | `webcortex/autonomy.py` (path `sleep`), `sleep/phases.py` | Same rules and order as the idle path, behind the day's allowance (`test_the_sleep_path_of_admission_is_the_idle_path_behind_the_days_allowance`, `test_phase_c_submits_only_what_admission_admits_in_its_order`). |
| C-03 | Priority scores use the nine named factors, each logged per question | next | not built | plan 'Cut' | Nine-factor logging is cut. |
| C-04 | The prioritiser orders work only after beating round-robin at equal budget; until then round-robin | next | measured | `docs/sleep/RESULTS.md` section 1, item 6 | Arm R (the blind rotation) is a gating comparator: G-R reads 'worse than the comparator, shown' for every candidate, so no prioritiser is offered and the shipped order stays. |
| C-05 | Breadth: under-represented domains and interdisciplinary links | next | not built | plan 'Cut'; D-S3 | Breadth quotas are cut. |
| C-06 | Depth: foundations, advanced concepts, causes, competing theories, applications, open questions | later | not built | plan 'Cut'; D-S3 | Depth ladder is cut; admission keeps depth at most 1. |

## S3D: Generative discovery and synthesis

| ID | Requirement | Priority | Status | Where | Note |
|---|---|---|---|---|---|
| D-10 | Established findings are distinct from speculative or self-generated ones | core | built: reduced | `sleep/refs.py`, `sleep/agenda.py` | Fixed words and agenda statuses. No evidence-kind label on every item and display. |
| D-02 | Generates independently testable hypotheses (each with a settling observation) | next | built: reduced | `sleep/phases.py` (`synthesise.read`) | Phase D reads hypotheses and dated predictions that the cycle's tasks produced; sleep writes none. No model call. |
| D-05 | Finds inconsistencies in established knowledge | next | built: reduced | `sleep/phases.py` (`consolidate.lists`) | Contradiction list only. |
| D-07 | Derives new questions from new knowledge | next | built | `sleep/phases.py` (`synthesise.write`), `sleep/agenda.py` | Follow-up agenda items with `parent`; at most 2 per parent; no follow-up of a follow-up in one cycle (`test_a_follow_up_is_bookkeeping_with_its_parent`, `test_the_follow_up_guard_bounds_records_and_never_a_submission`). |
| D-09 | Validation by calculation, experiment, original dataset or independent evidence where feasible; own simulation alone never... | next | not built | spec 13 | No simulation or calculation is built in the product. |
| D-11 | Validated discoveries enter memory by the existing admission path (provisional, then owner) | next | built | `sleep/phases.py` | Provisional knowledge through the existing task and admission rules; the owner accepts. |
| D-12 | Calculations and experiments run in a sandbox (no network, rlimits, scratch filesystem) | next | not built | spec 9, 13 | Experiments in the product are cut; the harness is outside the product. |
| D-01 | Finds non-obvious relationships between concepts | later | not built | spec 13 | Model-written hypotheses are later, with the owner. |
| D-03 | Explores interdisciplinary analogies | later | not built | spec 13 | Model-written content is later, with the owner. |
| D-04 | Investigates causal relationships | later | not built | spec 7 (D), 9, 13 | Phase D makes no model call and runs no experiment; it only reads what research tasks produced. Model-written content is later, with the owner. |
| D-06 | Builds and evaluates alternative explanations | later | not built | spec 7 (D), 13 | Phase D constructs no explanation; it records the hypotheses research tasks produced. Model-written hypotheses are later. |
| D-08 | Reusable conceptual models and abstractions | later | not built | spec 13; plan 'Cut' | Written abstractions need a model call or the imagined store; both are later, with the owner. |

## S3E: Controlled recursive self-improvement

| ID | Requirement | Priority | Status | Where | Note |
|---|---|---|---|---|---|
| E-01 | Loop: deficiency → hypothesis → candidate → experiment → evaluation → retain or reject | core | built: reduced | `acceptance/cognition/sleep_arms.py`, `sleep_bench.py`; `scripts/bench_sleep.py` | The loop runs in the harness on four fixed candidate policies. Nothing in the product proposes a candidate or evaluates it. In the development run sleep with its defaults queued no research task; one candidate acted once, in one instance of 60 (KNOWN_LIMITATIONS.md section 1; RESULTS.md section 4). |
| E-03 | Adaptation-surface registry: an explicit allowlist; everything else is refused | core | built: reduced | `tests/sleep/test_sleep_scans_review2.py` | No product allowlist because nothing applies itself. `test_only_the_owners_paths_write_the_sleep_setting`. |
| E-04 | Non-weight changes (strategies, retrieval policy, procedures, prompt configuration, parameters, workflows) are evaluated... | core | built | `acceptance/cognition/sleep_arms.py`; `tests/acceptance/test_sleep_arms.py` | Every candidate is non-weight; the category 'model weights' is always empty (`test_the_registry_is_the_thresholds_files_and_model_weights_stay_empty`). |
| E-06 | Memory or prompt changes are never labelled as weight learning; each category tracked separately | core | built | `sleep/data/policy_verdicts.json`, `sleep/report.py` | Report category per candidate; `model_weights` is `[]`. |
| E-07 | Experiments run in isolated, resource-capped, versioned environments | core | built: reduced | `acceptance/cognition/` | Harness only. Isolated child (no network, rlimits, scratch folder) is later. |
| E-08 | Champion-challenger evaluation | core | built | `acceptance/cognition/sleep_bench.py`; `tests/acceptance/test_bench_sleep.py` | Champion against challenger on generated worlds; harness only (`test_planted_good_is_supported_planted_bad_is_harmful_and_the_cheater_is_caught`). |
| E-09 | Independent test suites the candidate cannot read | core | built: reduced | `acceptance/cognition/sleep_splits.py`, the seed ledger; `tests/acceptance/test_bench_sleep.py` | Frozen development and held-out seeds, a spent-seed ledger. No held-out look was made in this run: both held-out sets are unspent (`test_the_committed_ledger_has_no_spend_line_and_a_scratch_ledger_opens_nothing`). The generator family is readable by every agent; a sealed draw needs the owner (D-S5). |
| E-10 | Regression suite run on each candidate | core | built: reduced | `acceptance/cognition/sleep_bench.py` | No-op, planted-gain and cheater controls; no regression suite is run per candidate. |
| E-11 | Promotion criteria committed before the candidate exists | core | built | `docs/sleep/PREREGISTRATION.md`, `docs/quality/evidence/sleep_thresholds.json`; `tests/acceptance/test_sleep_worlds.py` | Committed before S1-C and before any sleep arm (`test_the_thresholds_file_is_pinned_and_quoted_by_the_preregistration`). |
| E-12 | Each candidate's risk class is set by a fixed rule, never by the learner | core | not built | spec 2 (A4), 9; D-S1 | Nothing applies itself in the first run, so no risk class, authorisation list or promotion path is reachable. The owner's decision D-S1 opens it. |
| E-13 | Autonomous promotion only for authorised, reversible, low-risk classes passing every check | core | not built | spec 2 (A4), 9; D-S1 | Nothing applies itself in the first run, so no risk class, authorisation list or promotion path is reachable. The owner's decision D-S1 opens it. |
| E-14 | Explicit authorisation for code, permissions, security, objectives, model deployment, evaluation criteria and high-impact config | core | not built | spec 2 (A4, A5), 9; D-S1, D-S4 | Nothing applies itself in the first run, so no risk class, authorisation list or promotion path is reachable; the owner sets every policy by hand. The owner's decision D-S1 opens it. Code and weight changes are not built (D-S4). |
| E-15 | Cannot change its own authorisation boundaries | core | built | `sleep/cli.py`, `console/server.py` | Scan: only the owner's CLI and the console config route write the setting (`test_only_the_owners_paths_write_the_sleep_setting`); budgets outside every policy. |
| E-16 | Cannot change the independent evaluators | core | built | `acceptance/` | Evaluators live in `acceptance/`, which the product cannot import (scan). |
| E-17 | Cannot change protected test data | core | built: reduced | `tests/sleep/test_sleep_scans.py` | `sleep/` never reads `webcortex/bench/` or the repository (`test_sleep_reads_no_path_of_the_repository`). No digest check on protected data. |
| E-18 | Cannot change promotion safeguards | core | built: reduced | spec 9 | No promotion mechanism exists, so no safeguard to protect. |
| E-20 | Neutral, failed, rolled-back and terminated outcomes are first-class; stops when expected value is too low | core | built: reduced | `acceptance/cognition/sleep_bench.py`; `sleep/phases.py` (`close.policies`) | Harness verdicts supported / unsupported / harmful / inconclusive / void; 'no candidate policy is supported yet' is a normal report line. No stopping on low expected value. |
| E-21 | Every promoted change can be rolled back to the prior version | core | built: reduced | spec 2 (A4, A11) | Promotion is the owner setting a policy, which the owner can set back. No rollback mechanism of sleep's own. |
| E-02 | Candidate taxonomy covers the 11 priority areas, each with an eligible surface or marked "not eligible" | next | built: reduced | `acceptance/cognition/sleep_arms.py` | Registry of four policies with a report category; not the 11 areas. |
| E-19 | Validated improvements are inputs to later cycles | next | not built | spec 9, 13; D-S1 | Later wave. |
| E-05 | Continual-learning or PEFT evaluated only where supported and justified | later | built | `docs/sleep/RESEARCH_ASSESSMENT.md` section 5; ADR-112 | Assessment only; D-S4. |

## S3F: Validation and wake-state preparation

| ID | Requirement | Priority | Status | Where | Note |
|---|---|---|---|---|---|
| F-01 | New knowledge validated independently (rules, not model self-grading) | core | built | `sleep/phases.py` (closing) | Rules only; no model call. |
| F-02 | Candidates evaluated against the established baseline | core | measured | `docs/sleep/RESULTS.md` section 4; `docs/quality/evidence/sleep_dev_14_verdict.json` | Every candidate against E, S0 and R at equal allowance: `recheck_order` and `all` `harmful` through B-GROW, three `not_exercised`. Development words, not H2 verdicts; not tested on held-out. |
| F-03 | New knowledge reconciled with existing knowledge | core | built: reduced | `sleep/phases.py` (`close.validate.records`) | Phase F counts stale and disputed knowledge; reconciliation is the existing admission and consolidation. |
| F-04 | Regressions, contradictions and unintended effects detected | core | built | `sleep/phases.py` (`close.validate.records`, `close.validate.mcs`) | Retention between snapshots, sentinel findings, own-output counter, growth bound. |
| F-05 | Only authorised and validated changes promoted | core | built | `sleep/` | Nothing is promoted by sleep, so nothing unauthorised can be. |
| F-06 | Rejected experiments and lessons kept | core | built: reduced | `sleep/agenda.py`; harness ledger lines | Agenda items kept as `deferred` or `dropped`. No experiment records in the product. |
| F-07 | Self-model updated | core | built: reduced | `sleep/snapshot.py` | Day's snapshot written at close; not a versioned self-model. |
| F-08 | Unresolved items reprioritised | core | built | `sleep/cycle.py` (`defer_items`) | An unfinished item is `deferred` and goes back to admission like any other subject; sleep has no order of its own (spec 16.2). |
| F-09 | Foreground prepared: sleep resources released, models restored to foreground config | core | built: reduced | `sleep/cycle.py` (closing) | Lease released, linked tasks cancelled. Sleep loads no model, so none is restored. |
| F-10 | Concise report: learned, discovered, improved, rejected, deferred; built from records, each line referenced | core | built: reduced | `sleep/report.py` | Every report line carries ids and fixed words (`test_every_report_line_carries_ids_and_fixed_words`). Lines are grouped by phase, not under the five headings learned, discovered, improved, rejected, deferred. |
| F-11 | A short Phase F runs on every end path (window end, wake, budget, interruption) | core | built | `sleep/cycle.py` (`CLOSING`) | Closing is maintenance and runs on every end path except cancel, by design (`test_closing_completes_under_quiet`, `test_closing_completes_when_admission_refuses_everything`; demonstration check `quiet`: 10 of 10 closing steps). |
| F-12 | Owner-question load capped per report (suggest 3; the rest queued) | core | not built | spec 2 (A9) | Sleep asks the owner nothing in the first run, so there is no cap to build. Its research tasks are ordinary `curiosity` tasks and raise questions only through the paths any such task uses; no per-report cap is added. |

## S4: Adaptive learning regulation

| ID | Requirement | Priority | Status | Where | Note |
|---|---|---|---|---|---|
| G-03 | Fixed default allocation until the regulator beats it at equal budget; regulator runs in shadow until then | core | built: reduced | spec 8, 2 (A3) | Fixed allocation is built. The regulator is not built, is not computed in shadow, and has no harness arm. |
| G-09 | No repeated research (question deduplicated across cycles) | core | built | `webcortex/autonomy.py` cooldown; `sleep/phases.py` | Phase C writes the admission's decision event, so the existing cooldown is the only one (`test_a_subject_inside_its_cooldown_is_not_submitted_again`; demonstration: no ask inside the cooldown on any path). |
| G-10 | No redundant memory accumulation | core | built: reduced | `sleep/phases.py` | Growth bound; duplicates are listed, not merged. |
| G-11 | No uncontrolled recursion (depth and iteration caps) | core | built | `sleep/agenda.py` (`guard_allows`) | At most 2 follow-ups per parent; none of a follow-up in the same cycle. |
| G-12 | No resource exhaustion | core | built | `sleep/config.py`, `sleep/admit.py` | Budgets, existing daily allowance and rolling caps, growth bound. |
| G-01 | The regulator allocates each window across the eight named categories | next | not built | spec 8 | Regulator is cut; allocation is fixed constants. |
| G-02 | Inputs: measured deficiencies, uncertainty, experience accumulated, learning effectiveness, resources | next | not built | spec 8 | Regulator is cut. |
| G-05 | Novelty detection | next | not built | plan 'Cut' | Novelty estimates are cut. |
| G-08 | Diminishing-return detection stops or reallocates | next | not built | spec 8, 9 | A stop rule exists only as a candidate policy in the harness. |
| G-13 | No excessive specialisation (domain-share cap, suggest at most 50 % per cycle) | next | not built | plan 'Cut'; D-S3 | Breadth floor and domain share are candidate policies, not built. |
| G-14 | Objective is durable improvement, defined as a metric with a horizon | next | built | `docs/sleep/PREREGISTRATION.md` | Defined in the preregistration. |
| G-04 | Exploration-exploitation balance | later | not built | D-S7 | A bandit or adaptive regulator is not lifted. |
| G-06 | Information-gain estimation | later | not built | plan 'Cut' | Gain estimates are cut. |
| G-07 | Adaptive priorities | later | not built | spec 8 | Part of the regulator, cut. |

## S5: Measurement and independent evaluation

| ID | Requirement | Priority | Status | Where | Note |
|---|---|---|---|---|---|
| M-01 | Versioned baseline recorded before any sleep mechanism | core | built | `docs/sleep/BASELINE.md`, `docs/quality/evidence/sleep_baseline/` | Baseline at `a9e03be`: `docs/quality/evidence/sleep_baseline/`, `docs/sleep/BASELINE.md` (written). It records a pre-existing failure: the 7-day soak's growth check fails on the unchanged tree, twice. |
| M-03 | Retention and forgetting | core | measured | `docs/sleep/RESULTS.md` section 3 | NI-FG and NI-ST: 'loss excluded beyond the margin 0.02', estimate 0.0 (default sleep equals the existing system). |
| M-08 | Calibration (proper score) | core | built | `sleep/phases.py` (`reflect.competence`) | Calibration from the MCS prediction ledger in the cycle's report, while `mcs_observe` is on; `not_observed` otherwise. |
| M-10 | Cognitive and operational stability | core | built | `sleep/phases.py` (`improve.read`, `close.validate.mcs`) | `sentinel.check` read-only; `sentinel.enforce` is never called (scan). |
| M-11 | Resource consumption | core | measured | `docs/sleep/RESULTS.md` section 3; `docs/quality/evidence/sleep_demo.json` | Development run: default sleep grows the file 22,504 B a cycle more than E, by table (sleep's own tables; knowledge tables under +40 B). Demonstration on a scratch individual: step times (p95 22.56 ms), the owner-write wait, one cycle +20,480 B. |
| M-13 | Comparator: the existing system | core | measured | `docs/sleep/RESULTS.md` section 3 | Arm E: default sleep equals it on every knowledge measure (estimate 0.0) and grows the file more (B-GROW 1.2548 [1.2489, 1.2606] against 1.25), so H1 reads `inconclusive`. |
| M-14 | Comparator: knowledge acquisition only | core | measured | `docs/quality/evidence/sleep_dev_14_verdict.json` (`described`) | Arm K, descriptive: S0 minus K on PA +0.005 [-0.007, +0.017]; K used 43.8 of its 49 autonomous tasks per instance. |
| M-15 | Comparator: round-robin at equal budget (earlier gating rule) | core | measured | `docs/sleep/RESULTS.md` section 1, item 6; `docs/quality/evidence/sleep_dev_14_verdict.json` | Arm R, gating for H2: E minus R on PA -0.117 [-0.130, -0.104]; G-R 'worse than the comparator, shown' for every candidate. |
| M-16 | Held-out data the builders cannot read | core | built: reduced | `acceptance/cognition/sleep_splits.py`; D-S5 | Held-out synthetic seeds frozen. No held-out look was made in this run: both sets are unspent, kept for a new registration. Builders can read the generator; a sealed draw needs the owner. |
| M-17 | Reproducible (pinned commit, seeds, manifest) | core | built | `scripts/bench_sleep.py`; `tests/acceptance/test_sleep_vehicle.py` | Without a harness the committed baseline reproduces; the only differing leaf is the `commit` metadata (`test_without_a_harness_one_instance_of_the_committed_baseline_reproduces`). Seeds frozen. |
| M-18 | Controlled model versions (model digest recorded and pinned) | core | not built | spec 3, 6, 10 | No model call in the first run, in the product or in the harness arms, so there is no model digest to pin. |
| M-19 | Comparable budgets across arms | core | built | `acceptance/cognition/sleep_bench.py`; `tests/acceptance/test_bench_sleep.py` | `test_every_vehicle_arm_holds_the_same_allowance_and_never_exceeds_it`. |
| M-20 | Thresholds committed before experiments | core | built | `docs/sleep/PREREGISTRATION.md`, `docs/quality/evidence/sleep_thresholds.json` | Committed before any sleep arm ran. |
| M-21 | Defence against benchmark contamination | core | built: reduced | the seed ledger | Spent-seed ledger; Brave records excluded. No separate leak audit. |
| M-22 | Defence against reward hacking | core | built | `acceptance/cognition/sleep_bench.py`; `tests/acceptance/test_bench_sleep.py` | Cheater controls; evaluator outside the product (`test_planted_good_is_supported_planted_bad_is_harmful_and_the_cheater_is_caught`). |
| M-23 | No self-generated evaluation bias (no model grading) | core | built | `sleep/`, `acceptance/` | No model grades anything. |
| M-24 | Success, failure and neutral results all recorded | core | built | `docs/sleep/RESULTS.md` | Failures first; neutral, 'not exercised' and 'not run' outcomes included; development words labelled as such. |
| M-25 | Measured results separate from expected benefits | core | built | `docs/sleep/RESULTS.md`; `docs/sleep/PREREGISTRATION.md` section 3 | RESULTS.md marks every reading that is not a measurement 'Interpretation'; S0's differences from E by construction were stated before the run. |
| M-27 | Immediate validation run | core | measured | `docs/sleep/RESULTS.md` sections 1, 2 | The development run was made (60 instances, 14 cycles, 0 dropped). The held-out look was not made: both sets are unspent. |
| M-29 | No fabricated long-term results; unrun horizons say "not run" | core | built | `scripts/sleep_longitudinal.py`; `tests/acceptance/test_sleep_longitudinal.py` | Horizons without data print 'not run' (`test_no_snapshot_prints_not_run_for_every_window`). |
| M-02 | Factual accuracy, breadth and depth | next | measured | `docs/sleep/RESULTS.md` sections 1, 3 | PA is the primary measure, on release and compare probes under the registered fallback reading (E's held-link share 0.012, link floor 0.5). D2 and D3 are not measurable. Default sleep minus E on PA: 0.0. |
| M-04 | Reasoning and problem solving (needs a pinned model) | next | not built | spec 10, 14 | Reasoning with the local model is not measured in the first run; reported as not measured. |
| M-05 | Generalisation to unseen tasks | next | not run | `docs/sleep/PREREGISTRATION.md` section 5 | Not measured, as registered: no arm poses a probe, so GE and GS are descriptive coverage only; their chains are not measurable in this run. |
| M-07 | Retrieval relevance and accuracy | next | not run | `docs/sleep/PREREGISTRATION.md` section 5 | Not measured, as registered: no phase or candidate changes retrieval, and the harness answers no question through retrieval. |
| M-09 | Learning efficiency | next | measured | `docs/quality/evidence/sleep_dev_14.json.gz` | LE (learning efficiency) is recorded per instance and arm, descriptive (`sleep_bench.py`, `learning_efficiency`); RESULTS.md gives no summary figure. |
| M-12 | Experience-to-performance conversion rate, defined and measured | next | measured | `docs/quality/evidence/sleep_dev_14.json.gz` | EPR, defined in PREREGISTRATION.md section 5, is recorded per instance and arm, descriptive; RESULTS.md gives no summary figure. |
| M-26 | Longitudinal harness for 7, 14 and 30 days | next | built | `scripts/sleep_longitudinal.py`; `tests/acceptance/test_sleep_longitudinal.py` | 7, 14, 30-day windows from `sleep_snapshots`, 'not run' without data. Not run on a live individual. |
| M-28 | Accelerated multi-cycle experiments | next | measured | `docs/sleep/RESULTS.md` section 2 | 14 cycles × 60 instances × all arms in 18 min 44 s on the Linux reference machine; 30 cycles not run. |
| M-06 | Cross-domain synthesis | later | not run | `docs/sleep/RESULTS.md` section 1, item 7 | No SY figure is reported: under the fallback reading SY's chains are not measurable. |

## S6: UI and operational integration

| ID | Requirement | Priority | Status | Where | Note |
|---|---|---|---|---|---|
| U-01 | Integrated without unnecessary complexity (suggest: no more than N new top-level elements; N set by the owner) | core | built: reduced | `console/web/sleep.mjs` | One new card, first in Growth. No element budget or count test. |
| U-02 | Accessible (suggest WCAG 2.2 AA) | core | built: reduced | `tests/e2e/test_console_sleep_e2e.py` | `test_sleep_axe` (the axe-core check the console tests use) and `test_every_control_is_reached_and_operated_from_the_keyboard`, in Chromium only. WebKit was not run. An automated axe run and a keyboard test are not a full WCAG 2.2 AA audit. |
| U-03 | Current state | core | built | `console/web/sleep.mjs`, `sleep/view.py`; `tests/console/test_console_sleep.py` | `test_the_record_with_a_cycle_open_field_by_field`. |
| U-04 | Sleep schedule, configurable | core | built | `console/web/sleep.mjs`; `tests/e2e/test_console_sleep_e2e.py` | Behind disclosure (`test_the_disclosure_edits_schedule_intensity_and_duration`). |
| U-05 | Next scheduled cycle | core | built | `sleep/view.py` (`window.next`) | - |
| U-06 | Manual sleep and wake controls | core | built | `POST /api/sleep/{now,wake}`; `tests/e2e/test_console_sleep_e2e.py` | Sleep now with confirmation stating the budget; Wake without (`test_sleep_now_asks_with_the_budget_and_wake_does_not`). |
| U-08 | Active phase | core | built | `sleep/view.py` (`cycle.phase`); `presence/aggregator.py` | - |
| U-14 | Cycle history and wake reports | core | built | `sleep/view.py` (`history`, `report`) | History and last report. |
| U-16 | No decorative activity indicators; every visual element is bound to a record | core | built | `console/web/sleep.mjs`; `tests/e2e/test_console_sleep_e2e.py` | Every element of the card is bound to a field of `GET /api/sleep` (`test_nothing_in_the_card_is_decorative`; `test_the_card_is_polled_and_redrawn_only_when_the_record_changes`). The S3-A review (M5) found the binding test could not catch an unbound element inside a bound block; the fix round (commit `a8fd5fe`) gives every element its own binding and adds `test_the_binding_check_catches_a_decorative_element`. |
| U-18 | CLI parity for every control (`nsf sleep ...`) | core | built | `sleep/cli.py`; `tests/sleep/test_sleep_cli.py` | `nsf sleep` with `status`, `now`, `wake`, `pause`, `resume`, `cancel`, `tick`, `schedule`, `config`, `report`, `history`, `agenda`. |
| U-07 | Learning priorities and intensity | next | built: reduced | `console/web/sleep.mjs` | Intensity only (behind disclosure); no learning priorities. |
| U-09 | Current research objectives | next | built | `sleep/view.py` (`agenda`) | The agenda. |
| U-10 | Resource use and budgets | next | built | `console/web/sleep.mjs` | The Autonomy view's meters reused. |
| U-11 | Recent discoveries (with evidence-kind labels) | next | built: reduced | `sleep/view.py` | Last report and agenda; no evidence-kind labels. |
| U-12 | Validated improvements | next | built: reduced | `sleep/view.py` (`policies`) | Candidate policies with recorded harness verdicts (all `not_run`); nothing is promoted. |
| U-15 | Integrated with the existing Brain, memory and visualisation views | next | built: reduced | `presence/aggregator.py`; `tests/presence/test_aggregator_sleep.py` | One card in Growth and a mapping to existing activities (consolidate: consolidating; reflect, synthesise, improve, validate, close: analyzing; discover and a paused or waiting cycle: nothing). Brain and memory views are untouched. |
| U-17 | Progressive disclosure for diagnostics and advanced config | next | built | `console/web/sleep.mjs` | Schedule, intensity, budgets and per-step diagnostics behind disclosure. |
| U-13 | Development trends (measured only) | later | not built | spec 11; D-S9 | Trends chart waits for the owner's answer on PRESENCE package 5E. |

## S7: Reliability, efficiency, compatibility

| ID | Requirement | Priority | Status | Where | Note |
|---|---|---|---|---|---|
| R-01 | DGX Spark install, deploy and operation unchanged | core | built | `deploy/` (unchanged), `start_cli.py` | No new unit, no new dependency; tick timer installed disabled; with sleep off the individual is unchanged (twin run). |
| R-02 | Mac Studio compatibility (labelled unverified) | core | built: reduced | `sleep/cli.py` (`_commands`) | Code path only; everything about macOS is unverified. A Mac that sleeps through the window records `missed` (D-S2). |
| R-05 | Existing dependencies evaluated before new infrastructure | core | built | `sleep/window.py` | `zoneinfo` only; no new dependency. |
| R-06 | Persistent state management | core | built | `sleep/cycle.py` | - |
| R-07 | Checkpointing and crash recovery | core | built | `sleep/cycle.py` | - |
| R-08 | Quotas and admission control | core | built | `sleep/admit.py` | `admit()`, one function (`test_admit_refuses_in_the_fixed_order`). |
| R-09 | Workload prioritisation (interactive and voice first) | core | built | `sleep/foreground.py` | `foreground.active` and the existing arbitration (owner tasks first; demonstration check `interruption_by_the_owner`: the worker claimed the owner's task first). |
| R-10 | Bounded retries and deadlines | core | built | `sleep/cycle.py` | Step `tries` (3), 5 s step deadline for local steps, 600 s lease; a working step out of tries closes the cycle. |
| R-11 | Network and credential isolation for experiments | core | not built | spec 9, 13; D-S1 | No experiment runs in the product in the first run; harness runs are development runs outside the product. The isolated child (no network, resource limits, scratch folder) is a later wave, after D-S1. |
| R-12 | Knowledge provenance | core | built | `sleep/agenda.py`, `sleep/report.py` | Agenda `ref`; ids in reports. |
| R-13 | Experiment versioning | core | built: reduced | harness | Harness ledger lines and frozen seeds; no versioned experiment record in the product. |
| R-14 | Audit log (append-only, forget-aware) | core | built: reduced | `sleep/cycle.py`, `instance/governance.py` (`purge_sleep`) | Step ledger and reports with forgotten ids scrubbed. Not an append-only log. |
| R-15 | Cognitive state rollback that never resurrects forgotten data | core | built: reduced | S1-B; spec 2 (A11) | Per-change reverts, the safety copy before schema 27, the nightly checkpoint where the timer runs (none under `nsf start`). Sleep adds no state rollback. |
| R-16 | Operational observability (metrics, status command) | core | built | `sleep/cli.py` | `nsf sleep status` (says when no scheduler runs), `report`, `history`. |
| R-17 | Emergency suspension | core | built | `background.py` | Quiet and stop hold `sleep.cycle`; scan extended to sleep. |
| R-18 | Works with research sources down | core | built | `sleep/phases.py` | `skipped: unavailable`; the cycle continues (`test_services_down_are_skipped_steps_and_a_closed_cycle`). |
| R-19 | Works with inference providers down | core | built | `sleep/phases.py` | No model call is made; unavailable services skip steps. |
| R-20 | Works with optional learning services down | core | built | `sleep/phases.py` | `skipped: unavailable`. |
| R-21 | Existing capabilities preserved: full regression suite green | core | planned: built | the merge | Run at the merge: see the merge commit message. |
| R-22 | Any change to existing behaviour justified by measurement and compatibility testing | core | built | ADR-110 to ADR-113 | MCS pinned closure grows only by sleep modules; `BLOCKED_AT_HEAD` unchanged (as last run by the S3-B builder). |
| R-03 | Platform-aware resource management | next | built: reduced | spec 12 | No platform-specific resource caps; the Mac keep-awake question is D-S2. |
| R-04 | Hardware acceleration where available | later | not built | spec 6 | No model call and no GPU work in the first run (model calls 0 at every intensity), so there is nothing to accelerate. |

## S8: Implementation and acceptance

| ID | Requirement | Priority | Status | Where | Note |
|---|---|---|---|---|---|
| P-01 | Real code integrated, not documents alone | core | built | `src/neuroscifi/sleep/` | - |
| P-02 | Order: discovery and baseline first | core | built | S0-2 | Baseline and discovery precede mechanism packages. |
| P-03 | Smallest complete end-to-end cycle first | core | built | S1 | - |
| P-05 | The ten deliverables each mapped to matrix IDs | core | built | `docs/sleep/README.md` | The table maps the directive's ten deliverables to matrix rows and to the files where each is found. |
| P-06 | Automated functional, integration, recovery, security and regression tests | core | built | `tests/sleep/`, `tests/webcortex/test_sleep_stop_check.py`, `tests/console/test_console_sleep.py`, `tests/e2e/test_console_sleep_e2e.py`, `tests/presence/test_aggregator_sleep.py`, `tests/acceptance/` | Functional, crash-injection, race, scan and regression tests. |
| P-07 | Demo: scheduled execution (timer-triggered, not manual) | core | built: reduced | `scripts/sleep_demo.py`; `docs/quality/evidence/sleep_demo.json` | Part 1: injected clock through the real tick. Part 2: one real-clock `nsf start` run on a scratch individual (the cycle opened by itself and closed `work_done`; web access off, so no research). Not a systemd timer run. |
| P-08 | Demo: multi-cycle continuity (agenda and self-model carried over 3+ cycles) | core | built | `docs/quality/evidence/sleep_demo.json` (`continuity_three_nights`) | Three nights, one agenda item per subject, no subject asked twice inside the cooldown; a follow-up written on the second night still had its parent on the third. |
| P-09 | Demo: interruption | core | built | `docs/quality/evidence/sleep_demo.json` (`interruption_by_the_owner`) | Interruption by an owner task inside a step. |
| P-10 | Demo: restart recovery | core | built | `docs/quality/evidence/sleep_demo.json` (`kill_and_restart`) | SIGKILL of a real child after and inside a submission step. |
| P-11 | Demo: knowledge retention | core | measured | `docs/sleep/RESULTS.md` section 3 | Development run: forgetting and staleness 'loss excluded beyond the margin', estimate 0.0. No retention result on a live individual. |
| P-12 | Demo: experimental validation | core | measured | `docs/sleep/RESULTS.md` sections 4, 5 | Champion against challenger on development worlds: two candidates `harmful` through file growth, three `not_exercised`; the planted controls read as planted (good `supported`, bad and cheater `harmful`). |
| P-13 | Demo: safe promotion (planted known-good candidate, labelled as planted) | core | built: reduced | `tests/acceptance/test_bench_sleep.py` | Planted good candidate ends `supported`, labelled planted, on development worlds (`test_planted_good_is_supported_planted_bad_is_harmful_and_the_cheater_is_caught`). No promotion happens: the owner sets the policy. |
| P-14 | Demo: safe rejection (planted bad candidate) | core | built | `tests/acceptance/test_bench_sleep.py` | Planted bad candidate ends `harmful`, labelled planted, on development worlds. |
| P-15 | Success is not claimed from overnight running, acquisition, reports or inference volume | core | built | KNOWN_LIMITATIONS.md section 1 | Listed as not met. |
| P-17 | The wake → sleep → wake loop is closed (daytime records feed sleep; promoted changes are used by day) | core | built: reduced | `sleep/phases.py` | Daytime records feed admission. No promoted change exists to be used by day. |
| P-04 | Then incremental enhancement | next | built | S2, S3 | - |
| P-16 | Success needs a measured, durable gain in later performance with reliability, integrity, security and capabilities preserved | later | not tested on held-out | `docs/sleep/RESULTS.md` section 6; D-S5 | Not met and not testable with this registration: in the registered day sleep has no allowance left to act with (D-S10). A durable gain on a live individual is not run. |

## S9: The three orders of learning

| ID | Requirement | Priority | Status | Where | Note |
|---|---|---|---|---|---|
| O-01 | First order (knowledge acquired and retained) measured | core | measured | `docs/sleep/RESULTS.md` section 3 | H1 reads `inconclusive`, decided by B-GROW; the first-order knowledge measures equal E's. |
| O-04 | No order is claimed without its own measured result | core | built | KNOWN_LIMITATIONS.md section 1 | No order of learning is claimed. |
| O-02 | Second order (better reasoning or learning methods) measured separately | next | not tested on held-out | `docs/sleep/RESULTS.md` sections 1, 4 | H2: development words only (two `harmful`, three `not_exercised`); no held-out look, both sets unspent. |
| O-05 | Third order reconciled with MCS's one-sentence definition of "metaplastic" | next | not built | plan S0-4 | No package writes the reconciliation: ADR-110 to ADR-113 name other subjects. The third order is measured only as selection among candidate policies (row O-03). |
| O-03 | Third order (better selection of learning methods) measured separately | later | not run | `docs/sleep/PREREGISTRATION.md` section 1 (H3) | H3 not tested: no selector is built. |

## X: Requirements carried in from earlier owner rules (otherwise they will not be built)

| ID | Requirement | Priority | Status | Where | Note |
|---|---|---|---|---|---|
| X-01 | Every new table (agenda, self-model, cycles, experiments, reports) has a forget rule | core | built | `instance/forget_rules.py`; `docs/mcs/FORGET_RULES.md` | A rule for every `sleep_*` table (`test_a_forgotten_tasks_id_leaves_step_results_reports_and_snapshots_live_and_restored`, `test_an_agenda_item_on_forgotten_research_goes_live_and_restored`). |
| X-02 | Generated content goes to the ADR-049 quarantine; curiosity and autonomy never read it | core | built | `sleep/` | No model call and no generated content in the first run; `sleep` is on no imagined-store allow-list. |
| X-03 | New mechanisms are off or display-only until a preregistered look; a look turns nothing on | core | built | `sleep/config.py` | The fallback for missing or damaged settings is off (`test_sleep_fallback_is_off_with_the_default_window_zone_intensity_and_caps`); candidate policies need a harness verdict and the owner's switch; all shipped verdicts read `not_run`. |
| X-04 | Plain words, grayscale, Presence entity as hero, "your machine", "your Neuro agent" | core | built: reduced | `sleep/cli.py`, `console/web/sleep.mjs`, `presence/aggregator.py` | Fixed words and existing entity activities; the existing palette, agent-word, agent-token and brand guards run over the new files. No wording or colour scan of sleep's own. |
| X-05 | README text and screenshots updated from a reviewed state | core | built | `README.md` section Sleep; `docs/assets/screenshots/console-sleep-*` | Written from the reviewed card, with two pictures in light and dark (commits `5772d49` and `efa8317`, which land after this one). |
| X-06 | Setup in plain words, enabled on new installs | core | built | `setup_cli.py` | Setup saves the standard Sleep schedule for new individuals. Use `nsf sleep config --off` or the console switch to disable it. Existing settings are preserved. |
| X-07 | Schema migration forward-only, with a safety copy | core | built | `instance/store.py` (`SAFETY_COPY_LAST = 27`) | Exactly one copy for 26 to 27 (`test_a_file_at_26_takes_exactly_one_safety_copy_on_its_way_to_27`); older software refuses a file at 27 (`test_the_software_of_schema_26_refuses_a_file_at_27_and_leaves_its_bytes`). |
| X-08 | MCP tool set unchanged unless the owner decides | core | built | `tests/webcortex/test_mcp.py` | Sleep adds no MCP tool; `test_handshake_listing_and_protocol_errors` (the six names) passes unchanged (S1-C run). |
| X-10 | Development test runs memory-capped, at most 3 heavy runs at once | core | built | plan rule 2 | All runs through the memory cap, at most three heavy lanes. |
| X-09 | Development looks use the beacon-drawn sealed sets | next | not built | D-S5 | Only synthetic development and held-out seeds are run; a sealed draw needs the owner. |

## Can a phase move a metric by construction (first run, defaults)

The measured quantities are those of spec 10 and `docs/sleep/BASELINE.md`: `correct` (accuracy and coverage), catch
lag, retention and forgetting, calibration (Brier), false support admitted, true support lost, own output admitted,
resource use per cycle (tasks, requests, bytes, wall time, file bytes) and the soak's stability checks. Each row says
what the built phase does (`src/neuroscifi/sleep/phases.py`; [ARCHITECTURE.md](ARCHITECTURE.md) section 7). The scans
of `tests/sleep/test_sleep_scans.py` check what a phase cannot write. In the development run (60 instances, 14
cycles; [RESULTS.md](RESULTS.md) section 3) default sleep equalled the existing system on every knowledge measure
(estimate 0.0), and its file growth was 1.2548 [1.2489, 1.2606] times E's, from sleep's own tables.

| Phase | What it does (spec 7) | What it can change | What it cannot change |
|---|---|---|---|
| A. Reflect | `pure`: reads `reflection.report` (never `reflect`'s actions), competence, calibration and retention (or `not_observed`), the research predictions' score, operations, deficiencies from a fixed vocabulary | Only its own step rows and wall time (resource use per cycle) | Every knowledge, retention, calibration and source figure: it reads and reports, and writes nothing outside the sleep tables |
| B. Consolidate | `governance.sweep` (`safe`), the existing sweep the nightly job and most CLI commands already run; the duplicate and contradiction lists (`pure`); the growth check | When the sweep's own effects happen (expired readings moved to consolidated rows, imagined records expired, `lineage.retain`), so rows and file bytes. The growth check can end phase C early, so fewer tasks | Beliefs and support: the sweep is lossless counting, adds no support row and changes no knowledge; the baseline shows posteriors identical before and after a sweep at 200, 10,000 and 100,000 events (`BASELINE.md` section 4.14) |
| C. Discover | Submits as `curiosity` tasks only what `autonomy.admission` (path `sleep`) admits, in admission's order, within the existing daily allowance and rolling caps, with the mode admission chose (spec 16.7); harvests finished tasks into agenda outcomes | Only through its three differences from the shipped idle path (spec 16.6): linked tasks cancelled at window end, the per-cycle task cap, deferral. These change which tasks finish, so `correct`, coverage, catch lag, source counts and resource use can move | It cannot submit a task admission refuses, change admission's order, spend beyond the existing allowance (a sleep cap is at or below it), or offer re-verification while the owner's `idle_recheck` is off |
| D. Synthesise | `pure` + `own`: reads the hypotheses, predictions and contradictions this cycle's tasks produced and writes them as agenda items with their parent; no model call | Only the sleep tables | What admission admits: admission finds those records through its existing signals, which the research tasks wrote. The follow-up guard (at most 2 per parent, none of a follow-up in one cycle) bounds the agenda records only and never refuses a candidate admission admitted (spec 16.9; `test_the_follow_up_guard_bounds_records_and_never_a_submission`) |
| E. Improve | `pure`: reads `sentinel.check` (only while `mcs_observe` is on) and M1's standing; the shipped verdict file `sleep/data/policy_verdicts.json` is read by the closing step `close.policies` and reported under E; lists candidate policies (all `not_run`); applies nothing | Nothing measured | Everything: it writes no setting, sets no policy and never calls `sentinel.enforce` |
| F. Validate and close | Validation (`pure`): what this cycle's tasks left in each state, the own-output counter, retention between the last two snapshots, stale or disputed knowledge, sentinel findings, the growth bound. Closing (maintenance): cancel unfinished linked tasks, mark their items `deferred`, total what was spent, settle outcomes, read the shipped verdicts, write the snapshot and the report, release | Validation: nothing measured. Closing: its cancel of unfinished linked tasks is the window-end stop already counted under C | Validation writes only the sleep tables; closing starts no research and makes no model call |

So with the defaults, phases A, D, E and the validation part of F only read and report; B runs the existing sweep;
C is the only phase through which a learning metric can differ from arm E, and only by the three differences of spec
16.6. In the registered vehicle phase C queued no task in the development run, because the day's allowance was
spent before the sleep step, so none of the three differences came into play there.

# Sleep: known limitations

Status: 2026-12-08, wave S5. Sleep is now on for new installations; the development run's results are in [RESULTS.md](RESULTS.md). This
file was written against branch `cognitive-sleep` at `1931f1b`, with the console card's fix round (commit `a8fd5fe`)
read where it is named. It lists what is not built, built in a smaller form, not verified, or found and left.
Nothing here is removed except by a measurement or a change that says so. Every number names its source and its
status: **measured on a scratch individual**, **development run** (generated worlds of the harness, development
seeds, not a verdict on H2), or **not run**. Row IDs are those of
[CAPABILITY_MATRIX.md](CAPABILITY_MATRIX.md); decisions D-S1 to D-S10 are the owner's
(`.omc/autopilot/decisions-pending.md`).

## 1. Read first

1. **With its defaults the first run cannot show anything toward the directive's success criterion** (a measured,
   durable gain in later performance). By design a cycle with the defaults changes no rule by which the individual
   learns: its research is what the existing admission admits, in that rule's order, charged to the existing daily
   allowance ([ARCHITECTURE.md](ARCHITECTURE.md) section 2). Only a harness comparison of a candidate policy could show
   a gain, and none has shown one (items 2, 4 and 6). Overnight running, research done, reports written and model calls
   are not success and are not claimed as such (row P-15). No order of learning (first, second or third) is claimed.

2. **In the registered vehicle the existing system spends the day's allowance before the sleep step, so sleep's
   research phase queued no task, and the candidate policies had almost nothing to act on** (one re-verification task,
   in one instance of sixty). Source: the development run, [RESULTS.md](RESULTS.md) sections 1 and 4, and
   `docs/quality/evidence/sleep_dev_14_verdict.json` (`phase_c`): 60 development instances × 14 cycles, all arms, at
   commit `a83408b`. **Development run, not a verdict on H2.**

   | Arm | Submission steps ending `allowance_spent` | ... ending `nothing_admitted` | Re-verification steps | Tasks queued | Instances where the candidate acted |
   |---|---|---|---|---|---|
   | S0 (default sleep), breadth_floor, stop_rule, agenda_continuity, no-op | 10,068 | 12 | `recheck_off` 2,520 | 0 | 0 of 60 |
   | recheck_order, all four together | 10,080 | 0 | `cap_reached` 2,519, queued 1 | 1 | 1 of 60 |

   Counts are per arm, over the 840 cycles of the run (10,080 submission steps and 2,520 re-verification steps per
   arm). The vehicle runs each simulated day's tick and idle investigation first and the sleep step after them (the
   harness hook `sleep` in `src/neuroscifi/acceptance/cognition/cycles.py`), at an equal allowance for every arm
   ([PREREGISTRATION.md](PREREGISTRATION.md) sections 2 and 3). Changing that order or giving sleep a share is a new
   registration, not an edit: pending owner decision **D-S10** (section 9). Whether the same happens on a live
   individual is not measured: there, the allowance is the autonomous task count over a rolling 24 hours and the daily
   autonomous budget of the UTC day, and the tick's own curiosity also runs during the window (section 5).

3. **Default sleep's file growth is not shown to be within its registered cap, because of sleep's own records, and
   this alone makes H1 `inconclusive`.** Source: the same run ([RESULTS.md](RESULTS.md) section 3). S0's file growth
   against E's (B-GROW, ratio of sums): **1.2548, interval [1.2489, 1.2606]**, against the registered margin 1.25:
   "neither shown within nor over its cap". Every other H1 condition holds: default sleep equals the existing system
   on every knowledge measure (estimate 0.0) and every zero-tolerance counter is 0. Per cycle, S0 grew the file by
   **22,504 bytes more than E** (bytes from SQLite's `dbstat`):

   | Table | Rows per cycle (S0 − E) | Bytes per cycle (S0 − E) |
   |---|---|---|
   | `sleep_steps` | +36.0 | +14,838 |
   | `sleep_cycles` | +2.4 | +6,481 |
   | `sleep_snapshots` | +1.0 | +1,463 |
   | `meta` | 0 | −585 |
   | every knowledge table together | 0 | under +40 |

   Most of it is the step ledger: 36 step rows a cycle, each with its result as JSON. `sleep_cycles` gains more than
   one row a cycle in the vehicle because the vehicle opens S0's cycle with a manual start at the cycle's instant, so
   the scheduled windows pass and are recorded as `missed`. The demonstration gives a second figure: one cycle with
   two research tasks added **20,480 bytes** to the file (after a WAL checkpoint); `sleep_steps` 36 rows (11,728 bytes
   of records), `sleep_cycles` 1 row (4,638 bytes) (**measured on a scratch individual**,
   `docs/quality/evidence/sleep_demo.json`, `one_cycle_adds`). Sleep's own records have no retention (section 4).

4. **Two candidate arms read `harmful` through file growth alone, and three read `not_exercised`.** `recheck_order`
   (B-GROW 1.2622 [1.2563, 1.2682]) and all four together (1.2616 [1.2556, 1.2676]) are over the cap: the
   `recheck_order` connector of the harness writes four settings-log rows a cycle (585 of its 658 bytes a cycle over
   S0). `breadth_floor`, `stop_rule` and `agenda_continuity` acted on 0 of 60 instances and read `not_exercised`
   ("not supported: not exercised by this world"). A candidate that never acted can still read `harmful` through
   B-GROW, because the verdict rule (`src/neuroscifi/acceptance/mcs/rule.py`, `decide`) returns `harmful` before
   `not_exercised`. These are development words, not H2 verdicts ([RESULTS.md](RESULTS.md) section 4). The planted
   controls read as planted (good `supported`, bad `harmful`, the cheater `harmful`; section 5 there).

5. **The blind rotation did better than every sleep arm.** Condition G-R reads "worse than the comparator, shown" for
   every candidate (for example PA, E minus R: −0.117 [−0.130, −0.104]), and a gain of the minimum useful size
   (0.02) over the existing system and over default sleep is excluded for every candidate ([RESULTS.md](RESULTS.md)
   section 1, item 6). Most chain metrics are not measurable in these worlds: the existing system's held-link share
   is 0.012 against the link floor 0.5, so the registered fallback reading applies and D2, D3 and the chains of SY,
   GE and GS are reported as not measurable.

6. **No held-out look was made.** A held-out run could only repeat "not exercised", so neither held-out set was
   opened; both stay unspent for a new registration (the committed seed ledger has no spend line:
   `tests/acceptance/test_bench_sleep.py::test_the_committed_ledger_has_no_spend_line_and_a_scratch_ledger_opens_nothing`).
   The candidate-gain hypothesis (H2) is **"not tested on held-out"**, and the third-order hypothesis (H3) is not
   tested (no selector is built). The policy list shipped in the package,
   `src/neuroscifi/sleep/data/policy_verdicts.json`, has evidence `none` and every policy `not_run`; the wake report
   therefore carries the line "no candidate policy is supported yet".

## 2. Built in a smaller form

The matrix gives each row; these are the ones an owner is most likely to look for.

- **Consolidation reads and lists.** Phase B runs the existing `governance.sweep` and lists duplicates and
  contradictions. Nothing is merged, compressed, archived or re-weighted (B-09, B-10: not built; ADR-111). There is
  no undo record of sleep's own; the sweep is the only consolidation write and it is safe to run twice (B-19).
- **Reflection counts.** Phase A reads existing reports and counts a fixed vocabulary of five deficiencies with
  record ids. It finds no recurring reasoning failure, misconception, retrieval deficiency or ineffective strategy
  (A-02 to A-05): those need a model call or a harness comparison.
- **Synthesis records.** Phase D writes, as agenda items, the hypotheses and contradictions that the cycle's research
  tasks produced. It constructs no hypothesis, analogy, causal claim or abstraction of its own (D-01 to D-08).
- **Self-improvement exists only in the harness.** Four fixed candidate policies (order of re-verification, breadth
  floor, stop rule, agenda continuity) live in `src/neuroscifi/acceptance/cognition/sleep_arms.py`, which the product
  cannot import. Nothing applies itself (D-S1). There is no risk class, authorisation list or promotion path (E-12 to
  E-14). The planted controls behave: a planted good candidate ends `supported` and a planted bad one `harmful`, on
  development worlds, labelled as planted (P-13, P-14; `tests/acceptance/test_bench_sleep.py`).
- **"Self-model" is a dated copy.** `sleep_snapshots` keeps one row a day of numbers that `self_description.build` and
  `competence.registry` returned, at most 400 days (A-10, A-11, F-07). It is not a versioned self-model, and nothing
  reads it to decide anything (A-12).
- **Source classes.** The wake report counts each finished task's sources by `web_sources.kind`, the only stored
  field. That is the document format (page, PDF, data service, feed, plain text, data file), not a class such as
  primary literature or original dataset (C-07).
- **Budgets.** Minutes of work are the wall time of passes while the cycle is `running`; research time in the worker
  is not attributed to the cycle (S2-19). Requests and bytes are read from a task's usage after it saves it, so a cap
  can be passed by at most one task's usage (S2-22). There is no hard memory cap of sleep's own: a pass ends when
  resident memory passes 2 GiB at a step boundary (S2-20). There are no tokens or GPU budgets because no model is
  called (S2-21).
- **The growth bound** that ends phase C is 256 MB of file growth or 250,000 rows since the last snapshot, a fixed
  constant, not the directive's suggested 1 % / 50 MB (B-21).
- **Outside the window** a linked research task stops at its next stop check; tasks no cycle submitted are not
  affected, and no bound in seconds is stated (S2-32).
- **Scheduling** is a configured window or the owner's "sleep now". Idle periods, accumulated experience and free
  resources never start a cycle (S0-03, S2-09 to S2-11). There are no owner interests and no priority weights
  (S2-17, S2-18; D-S3).
- **Interface.** One card in the console's Growth view and a mapping of phases to existing Presence activities.
  Nothing new on the phone (D-S6), no trends chart and no label change of the view (U-13; D-S9). The accessibility
  check is the axe-core run and a keyboard test in Chromium only (U-02).
- **Rollback.** Sleep adds no state rollback of its own: the existing per-change reverts, the safety copy taken before
  schema 27, and the nightly checkpoint where the tick timer is installed. `nsf start` runs no nightly checkpoint
  (R-15).

## 3. Not built

The matrix lists 49 rows `not built`, 8 of them core, each with its reason. The core ones:

| Row | What | Why | Decision |
|---|---|---|---|
| B-09 | Merging duplicates | Nothing is merged in the first run; detection only | owner, later |
| E-12, E-13, E-14 | Risk classes, autonomous promotion, authorisation list | Nothing applies itself | D-S1, D-S4 |
| F-12 | A cap on owner questions per report | Sleep asks the owner nothing | - |
| M-18 | A pinned model version | No model call anywhere in the first run | - |
| R-11 | Network and credential isolation for experiments | No experiment runs in the product | D-S1 |
| X-06 | On by default after setup | Enabled for new individuals by setup | D-S2 |

Also not built: finding retrieval deficiencies (A-05), model-weight adaptation and code changes (D-S4), anything on
the phone (D-S6), echo recognition for sleep's research (D-S8: at the shipped default a copy or the system's own
output can count as independent support), the adaptive regulator, novelty and information-gain estimates, breadth
quotas and depth ladders, experiments and calculations in the product.

## 4. Measured costs and limits of the code

1. **A forget re-reads sleep's history every time.** Each web forget runs `governance.purge_sleep` inside its write
   transaction. It scans the step results, cycle reports and snapshots for references to what was forgotten. An SQL
   prefilter now parses only rows whose text could hold a reference, but the cost still grows with every row that
   holds one, and `sleep_cycles` and `sleep_steps` have no retention: one cycle row a night (missed windows included)
   and about 36 step rows a cycle, for ever. A true bound needs a side table of references or retention by count,
   which is a schema change (schema 28). **Measured on a scratch individual** with 1,000 cycles, 30,000 step rows and
   200 tasks, median of 7 runs of `purge_sleep`:

   | Rows holding a reference | Before the prefilter | After |
   |---|---|---|
   | 1 in 30 | 64.6 ms | 21.8 ms |
   | every row | 102.9 ms | 99.8 ms |

2. **Two steps that read the competence ledger take 6 to 10 s on a large individual with measurement on.**
   **Measured on a scratch individual** of 1 million evidence rows, 500,000 events, 200,000 claims, 200,000 links and
   100,000 knowledge rows, with `mcs_observe` on, best of 3: `reflect.competence` 9.48 s and `close.snapshot.read`
   6.02 s. The cost is inside `mcs/ledger` (`competence.registry` 5.5 s, the calibration of `reading.next` 4.2 s),
   which sleep may not change. Both steps hold only a read transaction, never the write lock, and have no local
   deadline, so they cannot fail a cycle for being slow; they are not cheaper. With `mcs_observe` off,
   `reflect.competence` records `not_observed` (p50 0.297 ms in the demonstration).

3. **Foreground cost.** An owner's write from another process while cycles worked took p50 8.669 ms, p95 20.709 ms,
   max 35.686 ms (296 writes), against p50 2.681 ms, p95 2.969 ms alone: about 3 times at p50. The directive's
   suggested 1.10 ratio for interactive latency is not met in this measurement and was not a committed gate; the
   latency of a full interactive answer was not measured. **Measured on a scratch individual**, simulated gate,
   injected clock (`sleep_demo.json`, `owner_write_wait`).

4. **The console does not run a pass.** The console's routes record the owner's request and apply it at once when no
   pass holds the cycle, but they never do a cycle's work. After Wake the cycle stays `closing` until the next pass
   of a scheduler; if nothing runs passes (no tick timer, no `nsf start`), it stays `closing` until someone runs
   `nsf sleep tick`. The card and `nsf sleep status` say when nothing runs sleep.

5. **A missed window is recorded only from when sleep was last turned on**, and at most the last 7 after downtime.
   A window refused from start to end (quiet, the owner busy all night) is also `missed`.

## 5. What the demonstration showed

Source: `docs/quality/evidence/sleep_demo.json` (written by `scripts/sleep_demo.py` at `75ef1dd` on a clean tree; all
ten checks passed). Part 1 ran the real tick and the real phases under an injected clock with a simulated background
gate, a simulated worker (tasks ended by the script, no page read) and curiosity's ranking replaced by the scratch
individual's own stale items. Part 2 ran the real clock with `nsf start` on a scratch individual with web access off,
so it made no research task.

1. **A task stopped at the end of its cycle is cancelled, keeps nothing, and is not counted as futile** (spec 16.6).
   A linked task whose cycle ends stops at its next stop check and ends `cancelled`; it never consolidates, so it
   writes no `web_feedback`, which is all that curiosity's futility count reads
   (`tests/webcortex/test_sleep_stop_check.py`). Its agenda item becomes `deferred` and goes back to admission. What
   the task had read before the stop is not kept. On the first night of the continuity check the cycle reached its
   90-minute duration cap (`duration_cap`) with a task unfinished; its item was deferred.
2. **Whether a subject is asked on two nights in a row depends on where the 24-hour cooldown ends.** Sleep asked a
   subject again the next night 1.074 ms after its cooldown ended; the same admission asked at the start of each
   night's first pass refused all three subjects for cooldown. With the default cooldown (86,400 s) and a daily
   window, a re-ask is decided by how far into the pass the submission falls.
3. **The tick's own curiosity competes with sleep for subjects.** Each timer pass runs sleep first and its own
   curiosity right after. In the continuity check the tick took the third subject every night, and the tick's
   curiosity was refused for cooldown 257 times. Here the tick asked its subject inside the window, after sleep's
   pass; a tick pass just before the window could as well take a subject a cycle would have asked (not observed).
4. **Measured step times** (21 cycles, 756 step runs): p50 0.466 ms, p95 22.56 ms, max 128.4 ms; the slowest step is
   `close.snapshot.read` (p50 11.78 ms on this small individual). In the scheduled check the cycle was open from
   23:00 to 23:15 (two passes) and its "minutes of work" were 0.027 s: between passes it waited for its research
   tasks.

## 6. Found by the reviews and left

Left by the final reviews:

- **After a forget, counts and times stay in sleep's records.** Step results, reports, agenda counts and snapshots
  keep, for example, "submitted: 1" and when. They show that something was researched and how it ended, never what.
  The forget rules do not list this as a gap; it is one.
- **Sleep's history has no retention.** `sleep_cycles`, `sleep_steps` and `sleep_agenda` only grow, so the cost of
  a forget grows with them (section 4). A bound needs a schema change.
- **A re-check takes a whole fact-check budget.** A submitted task takes a share of what the cycle has left; a
  re-check still needs its whole budget (20 MB) to fit, so with re-checks on, one re-check can use all of a light
  cycle's data. Changing it means changing the research code outside sleep.
- **The step ledger decides the file-growth result.** The 12 submission steps and 3 re-check steps each write a row
  every cycle, even when the first already said the allowance is spent: 36 rows and about 15 kB a cycle
  (RESULTS.md section 3). Collapsing them would change the measurement, so it belongs to a new registration (D-S10).
- **Presence can show a dead process's cycle** as working until its lease runs out (up to 600 seconds).
- **The held-out gate's second mark is kept in this clone only.** A fresh clone, or history rewritten before the
  result is committed, gets around it. The second held-out set trusts the first set's verdict file rather than
  recomputing it.
- **The demonstration's first part** removes its scratch folder only when the run succeeds.
- **Sleep's own source files `cycle.py`, `admit.py`, `refs.py`** are not in the formatter's layout (they pass the
  linter); they were left to keep the fixes' diff readable.

- **A partner forget does not reach the agenda's subject digest.** `sleep_agenda.subject_digest` is an
  instance-salted 16-hex digest of the subject's key. A forget of a partner relabels the key where it stands
  elsewhere but never reaches this table, so whoever holds the file can confirm a guessed subject, name included
  (`docs/mcs/FORGET_RULES.md`, gap `relabels_confirmable_by_guess`).
- **After a clock jump forward**, the `missed` rows and the cycle written while the clock was ahead keep their future
  dates. They no longer hold back the next window (`nsf sleep status` counts them), but when those dates come, those
  windows count as used, and the rows sort first in `nsf sleep history`. Removing them needs SQL.
- **`interrupted` reads a sign of life from all research tasks.** A cycle closes `window_end` rather than
  `interrupted` when any research task wrote progress near the end, even one sleep did not submit.
- **Status wording.** "Your request to pause is waiting for the pass that works on it" is slightly wrong for a pause
  of a waiting cycle, where no pass is working on it.
- **Request answers.** A pause of a `closing` cycle answers `applied: true` while the cycle stays `closing`; a second
  cancel while one is pending is accepted (the console answers 200), whereas wake, pause or resume then answer 409.
  Found by the review of the console card (S3-A); the fix round (commit `a8fd5fe`) changed the card, not
  `sleep/cycle.py` or these answers, so both are still so.
- **Fixed in the console card's fix round** (commit `a8fd5fe`, which follows the commit this file was written
  against), each with a test in `tests/e2e/test_console_sleep_e2e.py` or `tests/console/test_console_sleep.py`: the
  report opens with three plain lines and keeps the rest behind one disclosure, with counts in words and ids behind
  "Record ids" (`test_the_last_report_opens_with_three_plain_lines_and_holds_the_rest_behind_one_disclosure`); an open
  cycle that nothing runs says so (`test_sleep_now_asks_with_the_budget_and_wake_does_not`); with sleep off the card
  says "If you turn it on, the first window"
  (`test_the_card_is_first_in_growth_and_says_what_turning_sleep_on_will_do`); damaged settings are said truly
  (`test_damaged_settings_are_said_truly_without_their_word`); turning sleep off while a pass works says the cancel
  applies at its next step (`test_turning_sleep_off_while_a_pass_works_says_the_cycle_is_cancelled_at_its_next_step`);
  the scheduler answer is kept a minute per console instead of being checked on every poll
  (`test_the_scheduler_answer_is_kept_a_minute_per_console`); and the binding check now catches a decorative element
  (`test_the_binding_check_catches_a_decorative_element`). Left by that round: a closed cycle's "no wake report"
  sentence says "wake report" where the rest of the card says "report"; `future_rows` has no line of its own in the
  card (`nsf sleep status` says it).
- **Re-verification and submission differ on an allowance refusal.** A re-check refused for the allowance settles its
  agenda item `dropped`; a submission refused for the allowance writes no item.
- **After the owner forgets a record a submission stood on**, the rest of that cycle submits nothing (each later
  submission step records `forgotten`).
- **A window that ends while phase C harvests** skips synthesise and improve; the wake report names each phase that
  did not run (`not_run`).
- **Outside sleep:** `orchestrator.cancel` raises on a task usage it cannot read; sleep works around it, other
  callers do not. The raw `file:` URI pattern that sleep fixed in its own ledger read is still used by other modules
  (for example `internal_state.py`).
- **Harness:** a run killed by a signal writes no result line in the seed ledger; the lead appends `failed` by hand
  (S2B_REPORT_3, deviations).

## 7. Not verified

- **Reviews after fix rounds.** Three final reviews (architecture, security, code) read the whole branch, the
  earlier fix rounds included, and each approved with fixes. Those fixes are in the tree (a cycle reaches its
  advertised task count; the stored report can no longer wedge a cycle; money, the stop flag, tagged tasks, the
  held-out gate, the demonstration's cleanup, the card's stale reason and redraw). **The fixes themselves have had no
  further independent review**: they rest on their own tests, each shown to fail before its fix.
- **The full regression suite** (every folder but the browser tests, in chunks), the one-command collection
  (15,239 tests) and `tests/acceptance/test_mcs_final.py` (331 passed) were run on the commit before the final
  reviews' fixes. Two tests failed there: one that reads a local notes file (not sleep's; section 8) and the table
  of callers of the self-description builder, which did not list sleep's snapshot (fixed). After the fixes only the
  affected parts were run again: the sleep, console and Presence tests, the evaluation vehicle's tests, the Sleep
  card's browser tests and the guards. The whole suite was not repeated on the final tree.
- **WebKit** was not run for the Sleep card, in either fix round; its browser tests ran in Chromium only.
- **macOS**: everything is unverified, including how `nsf sleep status` finds `nsf start` (it uses `ps -axo command`
  there). A Mac that sleeps through the window records `missed` (D-S2).
- **The 7, 14 and 30-day observations on a live individual** are not run: `scripts/sleep_longitudinal.py` prints
  "not run" until a live individual has had sleep on that long (D-S5).
- **Reasoning with the local model** is not measured; no model is called anywhere in the first run.
- **The systemd tick timer** was not run with sleep; the real-clock demonstration used `nsf start`.

## 8. Findings met on the way that are not sleep's

- **The 7-day soak's growth check fails on the unchanged baseline commit `a9e03be`**, twice ([BASELINE.md](BASELINE.md)
  section 1, finding 1). A failing growth check after sleep code is therefore not, by itself, evidence that sleep
  caused it.
- **Two browser test files fail on the unchanged tree**: `tests/e2e/test_console_shell_e2e.py` and
  `tests/e2e/test_nav_helper.py`, because a request reaches the host's speech port, which the browser tests' setup
  forbids. They fail the same way on a tree without sleep.
- **One console test reads a local notes file**:
  `tests/console/test_feature_parity_inventory.py::test_owner_decisions_are_recorded` runs only where a local notes
  folder outside the repository exists, and fails when that folder lacks headings it expects.

## 9. Pending decisions

| Decision | Built now |
|---|---|
| D-S1 May anything apply itself? | Nothing applies itself |
| D-S2 On after setup; may a Mac be kept awake? | Enabled by setup; a Mac asleep records `missed` |
| D-S3 Breadth, depth, interests | The admission rule (depth at most one step from your records); no interests |
| D-S4 Weights and code | Assessment only |
| D-S5 Evidence from real use; a sealed look | Synthetic development runs only; the longitudinal report waits for data |
| D-S6 Anything on the phone | Nothing |
| D-S7 Earlier deferred items beyond the directive's | None lifted |
| D-S8 Echo recognition for sleep's research | Your default |
| D-S9 The Growth view | One card in Growth |
| D-S10 A share of the allowance for sleep, or another position in the day, so its research phase has something to work with | Pending. Neither is built: sleep draws on the same allowance, after the day's research in the vehicle (item 1.2). Any option needs a new registration and one of the two unspent held-out sets |

**D-S10, the options** (the owner's decision; nothing of it is built):

1. **Leave it as it is.** The product is unchanged. In the evaluation H2 stays "not tested on held-out", and more
   development runs would show the same.
2. **A reserved share of the existing daily allowance, held for the window.** The total stays the same, so daytime
   research gets less. Product: a new setting, off by default, in the allowance division of research on its own.
   Evaluation: a new registration in which every arm keeps the same total allowance; it spends one of the two unspent
   held-out sets.
3. **An allowance of sleep's own, on top.** More research traffic and spend a day. It breaks the equal allowance: the
   comparators must get the same extra budget, or a gain only measures the budget. A new registration and a held-out
   set.
4. **Another position in the day**: the daily allowance resets at the window's start, or the vehicle runs the sleep
   step before the tick's tasks. Product: changes when the allowance resets (today the UTC day of a task's start and a
   rolling 24-hour task count), which touches every autonomous path. A new registration and a held-out set.

Recommended in the S5 report: option 2, first as a candidate policy measured only in the harness under a new
registration, and off in the product until a held-out verdict supports it. A setting can be switched back; a
registration is frozen once written, and a held-out set, once spent, is spent: one unspent set would remain.

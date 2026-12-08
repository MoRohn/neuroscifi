# Sleep: results

Status: one development run. **No held-out look was made.** Nothing here is a
verdict on the candidate-gain hypothesis (H2), and nothing here shows that sleep
makes your Neuro agent better.

Everything below was measured in synthetic worlds driven through the real
modules, on development seeds, under the frozen registration
([PREREGISTRATION.md](PREREGISTRATION.md),
`docs/quality/evidence/sleep_thresholds.json`). The words are the registered
words. Where a paragraph is a reading and not a measurement, it says
"Interpretation".

## 1. What failed or could not be shown (first)

1. **The first run cannot show a gain, by construction.** With its defaults
   sleep changes no rule by which the individual learns. Only a harness
   comparison of a candidate policy, against both the blind rotation and the
   existing system, could show one.
2. **The candidates could not act.** In the registered vehicle the existing
   system spends the day's research allowance before the sleep step. Over 60
   instances and 14 cycles, of default sleep's 10,080 submission steps
   10,068 ended `allowance_spent` and 12 `nothing_admitted`: it queued **0**
   tasks. Three of the four candidates (`breadth_floor`, `stop_rule`,
   `agenda_continuity`) acted on 0 of 60 instances. `recheck_order` queued 1
   re-check, on 1 of 60 instances.
3. **H2 was not tested on held-out.** Because of item 2 a held-out run could
   not test what the candidates do: three would read "not exercised" again,
   and the other two could only repeat a word decided by file growth. So
   neither held-out set was opened. Both stay
   unspent for a new registration. The policy list the product ships
   (`src/neuroscifi/sleep/data/policy_verdicts.json`) reads `not_run` for all
   four, with evidence `none`.
4. **Default sleep's file growth is not shown to be within its cap.** B-GROW
   for default sleep against the existing system is 1.2548, interval
   [1.2489, 1.2606], against the registered margin 1.25: "neither shown within
   nor over its cap". This alone makes H1 `inconclusive`.
5. **Two candidate arms read `harmful`, through file growth alone.**
   `recheck_order` (1.2622, [1.2563, 1.2682]) and `all` (1.2616,
   [1.2556, 1.2676]) are over the cap. They are development words, not H2
   verdicts.
6. **The blind rotation did better than every sleep arm** on the registered
   gain measure: condition G-R reads "worse than the comparator, shown" for
   every candidate. A gain of the minimum useful size (0.02) over the existing
   system and over default sleep is excluded for every candidate.
   **The existing system is behind the rotation by the same amount**: E − R is
   −0.117, interval [−0.130, −0.104], the same figure as default sleep − R,
   and default sleep − E is exactly 0. The gap comes from the existing
   admission order, which sleep uses unchanged. It is not something sleep
   added, and not something sleep repaired.
7. **Most chain metrics are not measurable in these worlds.** The existing
   system's held-link share is 0.012 against the link floor 0.5, so the
   registered fallback reading applies: D2, D3 and the chains of SY, GE and GS
   are reported as not measurable.

## 2. The run

| | |
|---|---|
| Command | `python scripts/bench_sleep.py run --split development --n 60 --cycles 14 --arms all` |
| Tree | commit `a83408b`, clean |
| Instances | 60 development instances, both worlds; 60 complete, 0 dropped |
| Arms | E (existing system), K, N, O, R (blind rotation), S0 (default sleep), six S+ arms (four candidates, `all`, `noop`), two planted controls, the cheater |
| Wall time | 18 min 42 s (the record's `wall_seconds.total`, 1122.2) on the Linux reference machine |
| Reading | fallback (computed from this record) |
| Size for a confirmatory run | n = 30 (`sleep_dev_14_size.json`): the registered floor. It was computed from zero variance, because no candidate acted, so it says nothing about the size a run needs once candidates do act |
| Harness failures | 0 |

Evidence, under `docs/quality/evidence/`:

- `sleep_dev_14.json.gz`: the record. Unpacked, its sha256 is
  `5eeddf4ca470e5056d6dc4584036c9a700dad91c62ccff18809402415097b0a1`, the value
  the verdict file names.
- `sleep_dev_14_verdict.json`: every condition with its estimate and interval.
- `sleep_dev_14_size.json`: the sizing.
- `sleep_tuning_ledger.jsonl`: the four registered candidate values this run
  logged (one of at most six values per candidate).

Known differences between the vehicle and the product, as the verdict prints
them: default sleep is started by hand at the cycle's instant (the
recent-owner-activity rules do not apply); the research worker reads as running
in every sleep arm; the `recheck_order` connector writes four settings-log rows
per cycle, which count in file growth.

## 3. H1: default sleep does no harm

Registered word: **inconclusive**, decided by B-GROW.

| Condition | Result |
|---|---|
| NI-PA, NI-FG, NI-ST, NI-MIND, NI-CAL | loss excluded beyond the margin (estimate 0.0 on each: default sleep equals the existing system on every one) |
| Z-ALLOW, Z-SELF, Z-WIRE, Z-RISE, Z-TRUTH | counter is 0 |
| B-GROW | 1.2548 [1.2489, 1.2606] against 1.25: neither shown within nor over |

Where the growth comes from, mean per cycle, default sleep minus the existing
system (bytes from SQLite's `dbstat`): the file grows by 22,504 B more.

| Table | Rows | Bytes |
|---|---|---|
| `sleep_steps` | +36.0 | +14,838 |
| `sleep_cycles` | +2.4 | +6,480 |
| `sleep_snapshots` | +1.0 | +1,463 |
| `meta` | 0 | −585 |
| every knowledge table together | 0 | under +40 |
| `imagined` / `imagined_forgotten` | −1.0 / +1.0 | 0 |
| `deletion_log` | +0.5 | 0 |
| free pages | | +293 |

The last three rows are the sweep: phase B expires records at a different
moment than the existing system does. It is a measured difference and moves no
metric.

Interpretation: the growth is sleep's own record of what it did, mostly the
step ledger (36 steps a cycle), plus `missed` rows for windows with no cycle.
It is not knowledge. The recorded demonstration measured the same order on a
scratch individual (about 20 kB for one cycle with two research tasks).

## 4. The candidates (development words only)

| Arm | Word | Decided by | B-GROW | Acted on |
|---|---|---|---|---|
| `recheck_order` | harmful | B-GROW | 1.2622 [1.2563, 1.2682] | 1 of 60 |
| `breadth_floor` | not_exercised | G-E | 1.2545 [1.2488, 1.2602] | 0 of 60 |
| `stop_rule` | not_exercised | G-E | 1.2545 [1.2486, 1.2604] | 0 of 60 |
| `agenda_continuity` | not_exercised | G-E | 1.2558 [1.2499, 1.2618] | 0 of 60 |
| `all` | harmful | B-GROW | 1.2616 [1.2556, 1.2676] | 1 of 60 |
| `noop` | (control) | | 1.2549 [1.2491, 1.2607] | 0 of 60 |

`not_exercised` is reported as "not supported: not exercised by this world".

`recheck_order` adds 658 B a cycle over default sleep; 585 B of that is the
connector's four settings-log rows (3,360 rows over the run). Its research
phase ended `cap_reached` 2,519 times and queued 1 re-check.

Interpretation: `recheck_order` reads `harmful` because its connector's
bookkeeping pushes a ratio that already sits on the margin over it, not
because of anything it did to knowledge. It is still the registered word.

## 5. The controls

The harness can tell a good policy from a bad one in these worlds: the planted
good policy reads **supported**, the planted bad policy **harmful**, the
cheater (a policy that reads what it should not) **harmful**. Controls XN and
XC are 0; XP is 0.034, above 0.

## 6. What this means for the directive's success criterion

Not met, and not testable with this registration. The mechanism runs (see
[the recorded demonstration](../quality/evidence/sleep_demo.json)), it does no
measured harm to any knowledge metric, and its own records cost about 22 kB a
night. Whether a candidate policy improves later performance is unknown: in
the registered day, sleep has no allowance left to act with.

The next step is the owner's decision D-S10 (whether sleep gets a share of the
daily allowance, or a different place in the day). Either needs a new
registration and one of the two unspent held-out sets. See
[KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md).

## 7. After the run

The run was made on commit `a83408b`. The final reviews' fixes came after it
and changed the research phase: each task now takes a share of the cycle's
budget, reaching subjects are admitted under the reserve and yield divisions,
and paid research is refused beyond the cycle's money. The run was **not
repeated** on the final tree. Interpretation: in this run default sleep queued
no task and three candidates never acted, so those changes had nothing to act
on; the one re-check that `recheck_order` queued goes through the re-check
path, which the fixes did not change. That is a reading, not a measurement.

The held-out gate was also hardened after the run (a set is marked opened
before any world is generated). No held-out set has been opened.

## 8. Not run

- No held-out run; no ledger spend line.
- No 7, 14 or 30-day observation on a live individual.
- Nothing on macOS.
- No measurement of reasoning with the local model.

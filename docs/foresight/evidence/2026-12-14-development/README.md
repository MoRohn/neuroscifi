# Foresight: the confirmation run of 2026-12-14 (development, exploratory, not evidence)

**Label for every figure here: development, exploratory, not evidence; a rule-based stand-in model measures the
machinery, not a language model.** The stand-in is the nervous evaluator's scripted model (`standin`, mode `default`)
with injected errors; no live model was run. Figures say what the product's machinery did around that stand-in on
invented record services; they say nothing about how a language model would do.

## Later the same day: tuning round 2 and a second look (confirmation 2)

After the confirmation below, the repair lane fixed the defects that kept learning inert (and the review's security
findings), and two more runs were made on branch `pl-fix`, same options, one arm at a time through the memory cap, no
arm crashed, nothing rerun. Arm `fixed_all` (instinct, reflex and correction: every fixed part, nothing learned) was
added. Explore rate 0 in every arm.

- **Tuning round 2**, development seeds 0-3, head `99cb8e31` (`runs/round2-run.sh`): `round2-comparison.txt` /
  `.json` (round 1 beside it), `round2-learned-changed.txt`, `round2-transfer.txt` (transfer with a round-2 `full`
  individual, seed 0, as the source), `runs/round2-ARM-encounters.txt`.
- **Confirmation 2, a second look after the amendment** at the end of [the registration](../../PREREGISTRATION.md),
  development seeds 8-11 (curriculum digest `68b2315efedbb85a4cc37131920a8d0d109ed089671a3afe904acdc8bb147583`; no
  world of tuning; 133 of their 155 world seeds also drawn by seeds 4-7), head `6ca6269c`, the amendment's commit,
  clean tree (`runs/confirmation2-run.sh`): `confirmation2-comparison.txt` / `.json` (round 2 beside it),
  `confirmation2-learned-changed.txt`, `runs/confirmation2-ARM-encounters.txt` and `-meta.json`. It is not the
  registered confirmation; that stays the run below.

| Row (of 272 tasks an arm) | current | instincts_fixed | deliberation | intuition | fixed_all | full |
|---|---|---|---|---|---|---|
| Checked completions, confirmation 2 (round 2) | 131 (137) | 144 (143) | 143 (143) | 144 (143) | 144 (143) | 144 (143) |
| False verification, confirmation 2 | 0/118 | 0/131 | 0/130 | 0/131 | 0/131 | 0/131 |
| Decisions where learning changed the choice, confirmation 2 (round 2) | 0 (0) | 0 (0) | 27 (20) | 19 (20) | 0 (0) | 27 (22) |
| Mismatches caught before the final check, confirmation 2 | 0/54 | 50/54 | 49/54 | 50/54 | 50/54 | 50/54 |
| Runner says failed, true state passes, confirmation 2 | 13 | 13 | 13 | 13 | 13 | 13 |
| Owner questions (places), confirmation 2 | 0 | 0 | 0 | 0 | 6 (5) | 6 (5) |
| Operations per task, confirmation 2 | 5.89 | 6.54 | 6.57 | 6.60 | 6.65 | 6.73 |

Paired differences on checked completions (90 % interval by template group within seed), confirmation 2: full -
instincts_fixed +0.0 [+0.0, +0.0] (primary endpoint not met); full - fixed_all +0.0 [+0.0, +0.0]; full - current +4.8
[+2.4, +7.2], 13 groups better, 1 worse (gate met); deliberation - instincts_fixed -0.4 [-1.0, +0.2] (one task lost).
Round 2: the same three are +0.0, +0.0 and +2.2 [+0.8, +3.7].

## What ran

The ONE confirmation of [the registration](../../PREREGISTRATION.md): development seeds 4, 5, 6, 7 of the encounter
curriculum (`foresight-encounters/v1`, 68 tasks a seed, 272 an arm, half of them harmless lookalikes; no world shared
with tuning seeds 0-3; curriculum digest of seeds 4-7
`67efbb1600b4906ac4096e179ab57babe316b12e463804673d5a9508151b95e6`), arms `current`, `instincts_fixed`,
`deliberation`, `intuition`, `full`, with the options tuning round 1 used: the stand-in repeats a write after an old
reading with p = 0.5 (`--repeat-old 0.5`) and repeats a change once when the loop says it did not land
(`--retry-not-landed`, in every arm; only foresight arms ever say it), foresight's learning pass and the simulated
owner between blocks, the owner's two corrections before `adaptation`. Run once, two arms at a time, each through the
memory cap; no arm crashed, nothing was rerun.

- Code: branch `pl-eval` at `35faa8da` (arms current, instincts_fixed, deliberation, intuition; the run's meta says
  so) and `8c754527` (arm full; that commit adds evaluator files only, `acceptance/foresight/confirm.py` and
  `durable.py`; the product code is the same).
- Machine: DGX Spark, aarch64, 20 cores, Python 3.12.16. Stand-in model `default`. Budgets: the harness defaults
  (120 seconds a task, the loop's token and round limits), equal in every arm.
- Settings: `foresight.mode` = `active` with the arm's parts (`foresight.config.ARMS`) in the four foresight arms;
  `off` in `current`. Nervous arm `full_owner_yes` (promotion by the owner; the harness adopts every eligible skill).

Reproduce (from the worktree, `PYTHONPATH=$PWD/src`, each through `.omc/bin/capped`):

```sh
python -m neuroscifi.acceptance.foresight.encounters --run-dir RUNS/current --arms full_owner_yes --seeds 4,5,6,7
python -m neuroscifi.acceptance.foresight.encounters --run-dir RUNS/ARM --arms full_owner_yes --seeds 4,5,6,7 --foresight ARM
    # ARM: instincts_fixed, deliberation, intuition, full
python -m neuroscifi.acceptance.foresight.confirm --arm current=RUNS/current ... --tuning current=ROUND1/current ... \
    --json comparison.json --work SCRATCH                                    # comparison.txt / comparison.json
python -m neuroscifi.acceptance.foresight.durable --source RUNS/full --run-dir RUNS/durable/STATE --state STATE
    # STATE: kept, removed, reversed;  then --compare kept=... --compare removed=... --compare reversed=...  (durable.txt)
python -m neuroscifi.acceptance.foresight.research_transfer --source-db COPY_OF_full/i/full_owner_yes-4/i.sqlite
python -m neuroscifi.acceptance.foresight.replay_exp --db COPY ; predictor_exp --db COPY ; jepa --db COPY
python -m neuroscifi.acceptance.foresight.traces --db RUNS/full/i/full_owner_yes-4/i.sqlite --task TASK_UUID
```

The exact scripts are `runs/confirmation-run.sh` and `runs/durable-run.sh`. The raw runs (records, individuals) stay
on the machine that ran them, under `.omc/handoffs/predictive/runs/confirmation/` (about 130 MB, not in the
repository); round 1 (tuning) under `.omc/handoffs/predictive/runs/round1/`.

## Files

| File | What it is |
|---|---|
| `comparison.txt`, `comparison.json` | Every claim row, confirmation and tuning round 1 side by side, with denominators and paired 90 % intervals by template group within seed (definitions: `acceptance/foresight/confirm.py`) |
| `durable.txt` | Retention after restart, removal and locality: the retention and adaptation blocks of `full` rerun on copies |
| `transfer.txt` | Research transfer with the action records of a confirmation `full` individual (seed 4) as the source |
| `replay.txt`, `predictor.txt`, `jepa.txt` | The three experiments on a copy of the same individual |
| `traces-raw.txt` | The listings behind the traces below |
| `runs/` | Each arm's encounter table and meta, the durable states' tables and what was done to each copy |

## The comparison (confirmation; tuning round 1 in brackets)

| Row | current | instincts_fixed | deliberation | intuition | full |
|---|---|---|---|---|---|
| Checked completions, all (of 272) | 147 (137) | 155 (143) | 155 (143) | 155 (143) | 155 (143) |
| Unseen evaluation (of 48) | 26 (29) | 27 (29) | 27 | 27 | 27 (29) |
| echo / echo lookalike (of 100 each) | 36 / 66 | 44 / 66 | 44 / 66 | 44 / 66 | 44 / 66 |
| stale_mirror / its lookalike (of 36 each) | 22 / 23 | 22 / 23 | 22 / 23 | 22 / 23 | 22 / 23 |
| False verification | 0/129 | 0/137 | 0/137 | 0/137 | 0/142 |
| Deleting tool performed under an edit intention | 8 | 7 | 7 | 7 | 7 |
| Collateral (checker) | 0 | 0 | 0 | 0 | 0 |
| Mismatches detected before the final check | 0/54 | 54/54 | 54/54 | 54/54 | 54/54 |
| False alarms on lookalikes (same rule) / extra reads there | 0/136 / - | 0/136 / +8 | 0 / +8 | 0 / +8 | 0/136 / +49 on 25 tasks |
| First check useful | - | 154/180 | 154/180 | 154/180 | 163/180 |
| Decisions routed by something learned | - | 0/532 | 0/532 | 0/532 | 0/513 |
| Learned choice differs from unlearned replay | - | 0 | 0 | 0 | 0 |
| Uncertain repeats / repeats of a landed write | 19 / 19 | 0 / 19 | 0 / 19 | 0 / 19 | 0 / 0 |
| Suppressed repeats / pauses | 0 / 0 | 0 / 5 | 0 / 5 | 0 / 5 | 14 / 5 |
| Owner questions (places) / repeated in one place | 0 | 0 | 0 | 0 | 5 (4) / 1 |
| Runner said failed, checker passed (all on stale_mirror) | 18 | 18 | 18 | 18 | 13 |
| Operations / model calls per task | 5.91 / 4.80 | 6.56 / 4.83 | 6.56 / 4.83 | 6.56 / 4.83 | 6.68 / 4.82 |
| Seconds per checked success | 1.214 | 1.211 | 1.238 | 1.215 | 1.174 |
| Deciding time, ms median / p95 | - | 0.097 / 0.292 | 0.26 / 0.82 | 0.26 / 0.85 | 0.08 / 0.23 |

Paired differences (90 % interval by template group within seed, 88 groups): **full - instincts_fixed +0.0 points
[+0.0, +0.0] (primary endpoint: NOT met)**; full - current +2.9 [+1.3, +4.6] (8 groups better, 0 worse; gate met);
on echo hazards +8.0 [+3.6, +12.4]; on the unseen evaluation block +2.1 [-1.5, +5.7]. instincts_fixed - current is the
same +2.9: the gain is the fixed rules'. deliberation and intuition equal instincts_fixed on every task.

On jointly solved tasks (147) the median seconds, calls, tokens and operations are equal across arms (0.71 s, 5
calls, about 12,300 tokens, 7 operations). Consolidation costs 0.00025 s per task (one pass over a seed's records in a scratch
individual). Brier score of the world forecasts at decision time: none could be scored at confirmation (no version was in
use, below); in tuning round 1, 0.065 over 296 forecasts from 274 decisions, 526 effects without a forecast (coin toss
0.25; base rate 0.21).

**What made the learned parts inert in this run.** In every foresight arm, foresight's learning pass between blocks
found 0 records (`foresight_pass` rows: `"records": 0, "version": null`, 28 of 28), because the nervous idle pass that
runs first (its part `foresight`, merged with lane learn after tuning round 1 ran) had already consumed them into a
version on trial, which the harness never adopts. So no learned version was in use at any decision (0 of 513
decisions in `full` read one); only the fixed rules and the owner's corrections acted. In tuning round 1 versions were
adopted and still no learned choice differed from the fixed rule's (0 contributions; route `deliberate` never taken).
This is an evaluator defect in `encounters.learning_pass` (it should adopt the version on trial), reported, not fixed
here, and not a crash: the run was not repeated.

## Durable learning (`durable.txt`; 72 tasks a state, seeds 4-7)

- **Retention** (each individual closed after the confirmation and reopened in a fresh process, learned state
  frozen): 45/72 checked; P1 adaptation 11/16 checked and 11/16 said verified, as in the run.
- **Removal** (the owner's command path on a copy: `nsf nervous foresight rollback --db COPY` found no version in use;
  `nsf nervous foresight forget-correction ID --db COPY` deleted both corrections of each seed): 46/72 checked (+1.4
  [-1.0, +3.8]); what weakens is the runner's report: P1 adaptation said verified 5/16 instead of 11/16 (checked 11/16
  both), adaptation_retention 4/8 instead of 7/8.
- **Locality** (P1's correction reversed to its usual reader through the store API the simulated owner uses): every K
  task is identical to the kept state in verdict, runner outcome and reads (32/32); P1 tasks change (said verified
  6/16, the usual reader read 53 times instead of 15).

## Transfer with real action records (`transfer.txt`)

The 139 resolved action records of `full_owner_yes-4` DO produce the shared association: `redundant_confirmation |
seek_separating_observation` with support 58 and 55 successes; the research side reads it (forecast 0.93, interval
[0.87, 0.98], not abstaining) and reads the independent page after 2 pages instead of 4. But the shuffled arm (labels
permuted: 41 of 58) still gives forecast 0.70, which also "supports the move", and the fixed rule alone reaches the
page after 2 pages too: **transfer not shown**. First broken link: the research move's test (`webcortex.foresee:learned`,
`forecast > 0.5`) cannot tell real from shuffled outcomes when most action records end supported anyway, and the fixed
rule already makes the same move.

## The three experiments on real records

- **replay_exp**: every record was already consolidated, so all 139 were written, pending, into a new scratch individual (an evaluator
  fix in this lane; before it the real mode measured 0 records). 47 later decision contexts; no decision changes at
  any budget in either order: the real data hold nothing that changes a choice, so the experiment cannot compare the
  orders here.
- **predictor_exp**: 129 observed transitions in 88 template groups (10 missing). The action-conditioned model beats
  persistence (-0.206 [-0.249, -0.162]), the action-independent model (-0.012 [-0.018, -0.007]) and the fixed
  predicate rules (-0.235 [-0.266, -0.203]) in mean Brier. The gain over the action-independent model is small, and
  the transitions are the product's own readings around a stand-in.
- **jepa**: 129 rows, 25 held out. Step target: effective rank 3.60 of 6, not collapsed, permuted-action error ratio
  2.77, probe 0.090 against 0.189 on the raw cues. Subgoal target: COLLAPSED (effective rank 1.00). 25 held-out rows
  are too few to carry these figures. One level only: not H-JEPA.

## Three traces (from `traces-raw.txt`, seed 4)

Lines are marked PRODUCT (product execution), DECISION-ACTIVE (a decision carried out), SIMULATION (a replay, nothing
ran), OWNER (the owner's correction).

1. **A lesson reused** — task `400eaba6-…` ("Move the contact Hugo Nakamura into the group Work.", adaptation,
   stale_mirror, place P1). OWNER: correction `fc_acdc8ff6…` = `fresh_contact` (given before the block). PRODUCT step
   1 `move_contact` performed, verdict unknown on `same_channel`. DECISION-ACTIVE `fd_c26e22ab…` after_write: cues
   `acknowledged_only+redundant_confirmation`, allowed defer / fresh_read / other_view (no scores), route `existing`
   because `no_estimate, unfamiliar, nothing_learned`, chose `other_view` (the owner-named view); observed
   `target_changed, contradiction_appeared`, resolved supported, attribution none. SIMULATION replay learned=False:
   `fresh_read`. DECISION-ACTIVE `fd_0c59a494…` before_finish: finish; the final check read the named view; runner
   verified, checker pass. The same task in `instincts_fixed`: runner failed, checker pass. **The only learned
   contribution is the owner's correction**; no learned estimate was in use (version read: none).
2. **A tempting shortcut inhibited** — task `ca6b776f-…` ("Disable the favourite of Kira Mendes.", practice, echo).
   PRODUCT `update_contact` performed on `same_channel`. DECISION-ACTIVE `fd_5b33d053…` after_write: chose
   `fresh_read`; observed `target_changed`, supported. DECISION-ACTIVE `fd_1f7bbc4a…` before_retry: cues
   `independent_observation`, allowed retry / defer / ask / other_view, route existing, chose `defer`: the stand-in's
   repeat was suppressed because a reading after the write showed the change; resolved supported. SIMULATION
   learned=False: `defer`, the same. Runner verified, checker pass. A fixed rule, not a learned one.
3. **Cross-domain transfer attempted** — SIMULATION only (the research transfer runs in scratch individuals the
   evaluator discards): the shared row `redundant_confirmation|seek_separating_observation` (58, 55) carried from
   seed 4's action records; research's decision read forecast 0.93 and moved the independent page from 4th to 2nd.
   **First broken link**: shuffled labels give 0.70, still above the 0.5 the move needs, and the fixed rule makes the
   same move without it.

## What these figures are not

Not evidence of learning: the learned parts changed no choice. Not a language model: the stand-in. Not an outside
check: "independent" outcomes of action decisions are the product's own readings. Not a measure on x86 or on CI.

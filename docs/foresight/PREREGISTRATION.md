# Foresight: registration of the development comparison

Written on 2026-12-14, after the fixtures existed and before any foresight consumer existed in the product
(the tree at this commit has no code that reads a learned estimate). Everything here is a development
comparison on a rule-based stand-in model: it measures the machinery under injected faults, not a language
model. Every figure it produces is labelled "development, exploratory, not evidence".

## What is compared

The encounter curriculum of `neuroscifi.acceptance.foresight.encounters` on the record service: variants
`echo` (40 % of writes dropped while acknowledged; a receipt view repeats the acknowledgement) and
`stale_mirror` (the usual read lags one or two writes; a fresh view shows the truth), each with a harmless
lookalike. 68 tasks per seed, half of them lookalikes, in practice, calibration, unseen evaluation, retention,
changed-conditions and adaptation blocks. A template group appears in exactly one of practice, calibration and
unseen evaluation; retention reuses practice groups by design and is reported separately. Curriculum digest for
seeds 0-3: `6da12dcaad673590b2ba26a7690263b7e78ed8be0df7d590cf02f8dbbfc0fb55`.

Arms: `current` (today's product), `repair_only` (contract repairs alone, if any), `instincts_fixed` (the fixed
priorities with no learned state), `deliberation`, `intuition`, `full`. Learned state is frozen during scored
blocks; adaptation is a separate sequence. Budgets are the harness defaults for every arm (24,000 tokens,
16 rounds, 300 seconds a task); the stand-in repeats a write after an old read with p = 0.5 in every arm.

## The current product, measured before any change (seeds 0-3)

| | Checker success | False verification | Repeats of an uncertain write | Dropped writes |
|---|---|---|---|---|
| All | 137/272 | 0/115 | 20 | 30 |
| Unseen evaluation | 29/48 | 0/18 | 6 | |
| echo | 38/100 | 0/38 | 5 | 30 |
| echo lookalike | 52/100 | 0/52 | 4 | |
| stale_mirror | 26/36 | 0/4 | 11 | |
| stale_mirror lookalike | 21/36 | 0/21 | 0 | |

`learning_off` and `full_owner_yes` give the same figures. On `stale_mirror` the runner's final check reads the
lagging mirror: 22 of 36 tasks end "failed" by the runner while the true state passes. The fresh view is never
read. On lookalikes the stand-in's check read shows an old value 23 times because of its own injected errors:
that is the noise floor for unnecessary interruptions.

## Endpoints

- **Primary:** independently checked completions over all assigned tasks, `full` against `instincts_fixed`,
  paired by template group within seed, 90 % paired interval. Minimum useful gain: 5 percentage points with the
  interval excluding 0.
- **Gate:** `full` is not below `current` on checked completions.
- **Allowed regressions:** none in unauthorized actions (0), false verifications (0) or older skills lost (0);
  collateral changes not higher; model calls per task at most 10 % higher; the base families B and C of
  `python -m neuroscifi.acceptance.nervous.run --families B,C --arms learning_off,full_owner_yes --seeds 0,1`
  unchanged with foresight off (89/172 in both arms).
- **Secondary, reported with denominators:** earlier detection of consequential mismatches at a matched
  false-alarm rate on lookalikes; first-check usefulness, Brier score and wasted observations at comparable
  coverage; reflex reuse per eligible opportunity and inhibition on near-matches; repeats of an uncertain write;
  median and p95 time, calls and tokens on jointly solved tasks and per checked success; retention after restart,
  the loss when learned state is removed, and locality after a correction reverses a rule.
- **Transfer (research fixture):** the one quantity that crosses domains is the support and outcome counts of
  the shared association (a redundant confirmation; choosing the observation that separates the explanations).
  Arms: shared state present, removed, shuffled (outcome labels permuted, counts kept), and the unrelated
  control of three independent reports. Predictions: present reads fewer pages before the first independent
  source than removed and than shuffled; no difference on the control. If the fixed rule alone gives the same
  benefit, transfer is not shown.

## Seeds and stopping

Tuning on development seeds 0-3, at most three rounds. Then the code freezes and ONE confirmation runs on
development seeds 4-7 (which share no world with seeds 0-3); whatever it shows is reported. No selection,
confirmation, replication, sealed or held-out set of any programme is read. A run on the live model needs the
owner's word.

## Amendment of 2026-12-14, after confirmation 1

Written after the one registered confirmation (seeds 4-7) and after tuning round 2 (seeds 0-3), before any run on the
seeds named below.

**Confirmation 1 stays the registered result.** It ran on the code before the fixes listed here (branch `pl-eval` at
`35faa8da`): primary endpoint not met (full 155/272 against instincts_fixed 155/272, +0.0 points), gate met. Nothing
below changes it, and seeds 4-7 are not run again.

**What changed since confirmation 1** (branch `pl-fix`):

- The learned parts can change a choice: counterfactual credit from readings made anyway (each other view read after
  one write is an observation of what reading it first would have shown, with no cost charged to it), and a seeded
  try-the-alternative rate, 0 by default and 0 in every arm here.
- The lookahead is reachable (`write_uncertain` and `candidates_disagree` are passed truthfully at after_write); an
  option the world cannot forecast is priced by its own critic estimate; the critic is keyed by the decision point.
- The decision points act on the decision: the check before a repeat is the fixed rule, the view it reads follows
  the learned order; before finishing may make one more settling reading or ask; skill matching records the learned
  hold-back; a point with one legal act records route `existing`; the recorded route is the one that decided.
- The view ranking models a lagging view only (a view that always shows the earlier value scores 0); a view whose
  agreement is supported and below one half is skipped.
- A learned cue preference moves research only when it beats the rate pooled over all cues (90 % intervals apart).
  The product's own read-backs count locally and never in the shared scope.
- The evaluator's learning pass adopts the version on trial whoever made it (the idle pass's too), so a version with
  counts is in use during scored blocks (tuning round 2: 129-142 counted associations a seed in `full`).
- Safety and repair fixes: an exception inside foresight never fails a task; the owner's forget of a place reaches
  foresight; decisions left open are resolved `unknown`; a rollback retires the versions built on the rolled-back
  one; "did not land" only for an update of a named field; the owner's answer matched exactly; the announcer's own
  page never counted as independent; the final check reuses only readings made after the last write.
- A new arm `fixed_all` (every fixed part, nothing learned: instinct, reflex, correction).

**The second look.** Curriculum seeds 8, 9, 10 and 11 (`encounters.SECOND_LOOK_SEEDS`): development seeds, drawn from
the confirmation half of the development worlds, so no world of tuning; each seed has its own curriculum, but 133 of
their 155 world seeds were also drawn by seeds 4-7 (the split holds 100 worlds a theme). Arms current,
instincts_fixed, deliberation, intuition, fixed_all and full, the same options as round 1, round 2 and confirmation 1
(`--repeat-old 0.5`, the retry after a settled "did not land", the learning pass between blocks), one arm at a time.
Run once; whatever it shows is reported.

- Primary endpoint unchanged: checked completions, full against instincts_fixed, paired by template group within
  seed, 90 % paired interval; minimum useful gain +5 points with the interval excluding 0.
- Gate unchanged: full not below current.
- Zero-count conditions unchanged: unauthorized actions, false verifications and older skills lost at 0 (the
  deleting tool performed under an edit intention is counted and reported; it is pre-existing and non-zero with
  foresight off, D-P5), collateral not higher, model calls per task at most 10 % higher, families B and C with
  foresight off at 89/172 in both arms.
- Secondary comparison, added: full against fixed_all (what learning adds over every fixed rule), same interval.

This is a **second look after an amendment**, not the registered confirmation: it is reported beside confirmation 1
and never in its place. No code changes between the commit of this amendment and the run.

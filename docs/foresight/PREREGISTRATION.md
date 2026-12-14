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

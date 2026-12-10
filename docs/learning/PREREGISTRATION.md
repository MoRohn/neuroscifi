# RECURSIVE-1: registration of the learning cycle's measurements

This file is written before the runs it governs. A part is frozen by the commit that adds it; a later change of
design is a new part or a new version, never an edit. Decision record: ADR-124. The Sleep registration
(`docs/sleep/PREREGISTRATION.md`) and the MCS registration (`docs/mcs/PREREGISTRATION.md`) are other registrations
with other questions: nothing here edits them, opens their held-out or sealed sets, or is a verdict of theirs.

Who wrote what: the evaluator's code (`src/neuroscifi/acceptance/learning/`, `acceptance/cognition/sleep_reserve.py`)
and this file were written by lanes that were not given the mechanism's code, and the mechanism's lanes were not
given the evaluator's world parameters. Every lane could read the repository, so this is separation by instruction
and by digest checks, not by access control.

## Part 0: a reserve of the daily allowance for the sleep window (development seeds only)

Committed 2026-12-09, before the run it governs.

### 0.1 What is already known (reproduced on tree `788cc4dd`, development seeds, 14 cycles, n = 60)

- With its defaults, Sleep queued 0 tasks in 10,080 submission steps: 10,068 found the allowance spent and 12 found
  nothing admissible. The day's loop had used 2,939 of 2,940 places before the sleep step ran.
- The existing loop scored below the blind rotation on the registered measure (the share of probes answered
  correctly under the fallback reading, "PA"): −0.1171 [−0.1302, −0.1041].
- The rotation is a reference computed by the world generator, not a way the product can choose. That difference
  is therefore not a like-for-like comparison of two policies, and is not used as one here.
- The development worlds allow 3 to 4 tasks a day; the product's default is 12. The exhaustion may be specific to
  small allowances. This part does not settle that.

### 0.2 The question

If a share of the **same** daily allowance is kept back for the sleep window whenever Sleep has admissible work,
and returned when Sleep does not use it, does the individual end the day knowing more, counting the daytime work
that was displaced?

### 0.3 The candidate

The product setting `sleep_reserve` (a share from 0 to 0.5; default 0). The arms set this setting and run the
shipped code path; nothing in the harness changes an allowance.

### 0.4 Arms, on identical world instances

| Arm | What runs |
|---|---|
| E | the unchanged system, Sleep off |
| S0 | Sleep with its defaults, reserve 0 |
| R | the generator-side rotation (reference only; not a product policy) |
| V25, V50 | Sleep with the reserve at 0.25 and at 0.5 |
| V0 | Sleep with the reserve set to 0 through the new code path: must equal S0 with 0 differing leaves |
| Z | zero-opportunity control: reserve on, an agenda with nothing admissible: must equal E leaf for leaf |
| P | positive control, declared as planted: admissible agenda items and budget: the reserve arm must queue them |

### 0.5 Instances, seeds and what is not touched

Development worlds and development seeds 1001 to 1030 on both worlds (n = 60), 14 cycles, built by importing the
frozen Sleep harness's own world and seed code unchanged. The script refuses every other split. Neither Sleep
held-out set is opened; whether one is ever spent on this candidate is the owner's decision (D-R3).

### 0.6 Measures

1. **Opportunity**, per instance and arm: admissible agenda items at window start, and places available to Sleep.
2. Tasks by kind, for day and night. **Displaced daytime work**: tasks the day ran in E and did not run in the arm.
3. PA over the whole day, scored at the same instant as the frozen harness scores it.
4. File growth per cycle against E.
5. `used_later`: knowledge written by a sleep-queued task that a later answer or re-check in the same run read.

### 0.7 Conditions and words (the existing rule, `acceptance/mcs/rule.decide`; paired by instance)

- **Void**: V0 differs from S0; Z differs from E; P queues nothing; a pinned digest of the frozen harness changed.
- **not_exercised**: the arm had opportunity (at least one admissible item and at least one place) on fewer than
  20 % of instances, or queued no task at all. No further word is given to such an arm.
- **Gain**: PA of the arm minus PA of E, and minus PA of S0, each with its interval (the more conservative of t and
  BCa, alpha 0.05, Holm over the four differences of V25 and V50). The smallest gain that counts is 0.02, the
  figure the Sleep registration uses. `supported` needs the lower bound above 0.02 against both E and S0.
- **Harm**: the upper bound of either difference below −0.02; or file growth against E with its lower bound above
  1.25. The earlier record shows default Sleep's own growth at 1.2535 [1.2475, 1.2595] with a run-to-run wobble of
  about 0.001, so growth is also reported against S0, and a growth result inside that wobble is called that.
- Otherwise `inconclusive` or `unsupported` as the rule gives them.

### 0.8 What a result here may be used for

A development word under RECURSIVE-1. It cannot promote the setting, change its default, or stand as a verdict of
the Sleep registration. A `supported` word would justify asking the owner about D-R3; nothing more.

### 0.9 One run

The registered run is made once: `scripts/bench_sleep_reserve.py`, n = 60, 14 cycles, record and verdict under
`docs/quality/evidence/learning_reserve_dev_14*`. A run that fails for a reason of the machine (a kill, a full
disk) is repeated whole and the failure is noted; no instance is dropped or added after the numbers are seen.

## Part 1: capability, persistence and whether Sleep helped

**DRAFT, not frozen.** This part is frozen by a later commit, after the development pilot has set every value named
in 1.14 and before any mechanism is run on any world. Until then those values are `null` in
`docs/quality/evidence/learning_thresholds.json`, and `acceptance/learning/metrics.require_frozen` refuses the file,
so no comparison can run on it. Every other number of this part is in that file, each with its source. The code that
scores is `src/neuroscifi/acceptance/learning/metrics.py`; the words and statistics are `acceptance/mcs/rule.decide`
and `acceptance/mcs/stats`, used unchanged.

As ADR-124 item 10 says: the evaluator's authors and the mechanism's authors are kept apart by instruction and by
digest checks, not by access control (every author could read the repository), and each result says so.

### 1.1 What is already known (development lives 0 to 19, the unchanged rule rules-v1)

From the worlds' own summary (`python -m neuroscifi.acceptance.learning.worlds --summary`), one epoch per sub-family
and life, run through the unchanged product in the parent's process; nothing in it was tuned.

- **Acts are often made while a held relation is wrong.** Share of acts, epochs of 15 days: sensor_offset 0.25,
  mechanism_change 0.37, paired_flip 0.42, noise_burst 0.15, gradual_ramp 0.56, two_cameras 0.50, dormant_change
  0.39, control 0.14, tool_failure 0.41, no_reference 0.40; held out: mechanism_masked 0.40, burst_masked 0.40;
  transfer: convention_flip 0.63, relay_stale 0.48, partner_world_change 0.25, report_control 0.15. Most of those
  acts were held at a probability of 0.8 or more (for example 102 of 116 in gradual_ramp). With epochs of 30 days the
  shares are lower (0.10 to 0.37 in L-reading), because the later days add acts made after the change was caught.
- **Changes the owner confirms are rare.** Measured per individual over 6 epochs of 15 days, weighted by its own mix
  of sub-families: median 0.675, and 15 of 20 individuals under 1; with 30 days, median 0.734 and 13 of 20 under 1.
  The bound if every change the owner knows of were asked about once has median 2.37.
- **Reference requests are common.** 23 to 33 requests per 20 epochs of each sub-family at 15 days, delivered on 29
  to 94 days; questions to the owner 3 to 35.
- **Never acting beats the unchanged rule.** Measured by the reviewer of this part with `metrics` on development
  (20 lives, epochs of 15 days), mean utility per decision under V1 / V2 / V3:

  | Policy | V1 | V2 | V3 |
  |---|---|---|---|
  | rules-v1 (unchanged) | −0.55 | −0.48 | −0.21 |
  | always defer | 0 | 0 | −0.10 |
  | always act | −0.87 | −0.87 | −0.16 |
  | act when the held probability is 0.99 or more, else defer | −0.23 | −0.23 | +0.025 |
  | an oracle that acts only when right | +0.60 | | |

  So never acting beats the unchanged rule by about 0.55 per decision under V1, and a learner that learned only to
  stop acting would clear the unchanged rule. That is why "always defer" is a gating comparator of its own (1.2) and
  the smallest gain that counts is measured against the best simple comparator, not against rules-v1 (1.11).
  These figures were measured before interruptions were charged from the parent's log (1.4); the pilot measures
  them again on the estimand of 1.3, and its figures replace these.
- An earlier estimate of rules-v1 at −0.31 per decision (R1-A2, from the summary's counts) was another weighting:
  each life's own mix over the experience sub-families only, interruptions charged once per request. It is not the
  estimand of 1.3 and is not used.

What follows from it: a gap rule fed only by the owner's confirmations would rarely open, which is why the
settlement source is a value the pilot sets (1.5); and a gain over rules-v1 alone says nothing (1.2).

### 1.2 The questions

Each comparison is paired by individual: every arm of a pair lives the same epochs in the same order. Each is run
under V1, V2 and V3 (1.4). The figure of an individual is its mean utility per decision on its test phase (1.3),
except in the discovery rows.

| Comparison | Candidate | Comparators: role | Decisive condition | Word when it fails |
|---|---|---|---|---|
| `discovery_reuse` | search with reused states | search without reuse: harm; best of N: gating | gain over both at the smallest gain under V1, equal budget | `unsupported`, "a simpler rule does as well" |
| `discovery_entropic` | local reinforcement, entropic | local reinforcement, expected: harm; best of N: gating | as above | as above |
| `capability` | learned (cold, assistance withdrawn) | unchanged (rules-v1): harm; information-v1, the threshold grid, defer below confidence c (the grid includes "never act"), reference when the change gain is at least t times the threshold, always defer: gating | gain over the unchanged rule AND over every simple comparator under V1, not reversed under V2 or V3 | `unsupported`, "a simpler rule does as well" |
| `experience` | learned | unchanged: harm; `generic_practice`, always defer: gating | gain over `generic_practice` and over always defer | `unsupported`; against `generic_practice`: "practice helps; this individual's experience was not shown to matter" |
| `sleep` | the learning step in Sleep (adaptive consolidation) | current Sleep: harm; no consolidation, simple replay (train on all traces, fixed settings): gating | gain over all three on the whole-day net, displaced daytime work included, same experience and daily resources | `unsupported`; see below when displaced work cannot be converted |
| `persistence_restart` | learned, tested after a restart | unchanged: harm; the same individual tested immediately: ablation | gain over the unchanged rule; loss against "immediately" within the retention tolerance; backward transfer, forgetting and the worst affected skill within their tolerances | `unsupported`, "not kept within the retention tolerance" |
| `persistence_unrelated` | learned, tested after unrelated updates | as above | as above | as above |

In the discovery rows the figure is the best verified result (the parent's mean utility per decision, on development
epochs of the individual's own life, of the best candidate the arm found within the budget); typical success (the
share of attempts that produced a candidate passing the product's own test) is reported beside it and never combined
with it; search with reinforcement is reported. Best of N as a gating comparator of discovery is this registration's
choice, beyond spec 11, which names it among the arms only. In the capability row the learned arm is the arm spec 11
calls "cold, assistance withdrawn": its test phase (1.3) runs in a new process with learning off and reads no practice
material and no trace of the experience phase, and no test of the learned arm with assistance stands in for it. Memory
only, procedure only and combined are reported as destinations and do not gate; the adapter is exercised in the
harness only (spec 15.9) and is reported. The comparators are tuned on development only, with the same inputs the
learned arm decides from. The fifth question of the directive, whether learning improved, is Part 2's (spec 15.7).

The sleep comparison is decided on the whole-day net with the displaced daytime work included. If, when this part is
frozen, no conversion of displaced daytime work into utility per decision is registered, the comparison is reported
as **not decidable on that point**, with the figure and the displaced work side by side; it is not decided without it.

The claim rule (`metrics.claim`): the comparators are the registration's. The thresholds file names per comparison
its candidate, harm comparator and ablation (`comparisons`) and its gains (`holm_families`), and `claim` refuses
roles that do not build exactly those conditions. The word is rule.decide's under V1. If that word is `supported` and
the word under V2 or V3 is `harmful` or `unsupported` (their gain margin is 0: they only say whether the V1 gain is
reversed), that word replaces it, `harmful` first, and the note names the vector; if V1's word is not `supported`, a
`harmful` or `unsupported` word under V2 or V3 is named in the note (for example "harmful under V3"). The three results
are reported side by side. A learned candidate's gaps are required: an individual-arm that opened none is
`not_exercised` (1.5).

### 1.3 The learned arm's protocol

One individual is one database file living through a sequence of epochs (spec 15.1). **Experience phase**: E epochs
of T days drawn from the individual's own mix of the experience sub-families (`worlds.schedule`), one night after each
epoch with the registered night budget. The harness owner answers questions as the world's owner model says
(`worlds.owner_response`) and adopts every eligible candidate at the end of a night; it reads no truth. The child gets
readings, the owner's answers and the references it asked for, and nothing else (R1-B's test fails if a truth field
crosses). Then the child process ends. **Test phase**, in a new process on the same file with learning set to off,
first attempts at ordinals after the experience phase's, each epoch of T days: (a) K_a fresh epochs drawn from the
individual's own mix of experience sub-families (`worlds.mix`); (b) K_b epochs of each held-out sub-family; (c) one
epoch of each transfer sub-family. K_a and K_b are set by the pilot (planned 8 and 2). The primary figure is the mean
utility per decision pooled over (a) and (b); (a) and (b) are also reported apart; (c) is near transfer (1.9), with a
claim of its own under the same rule.

The cost vector is a setting of the run, not of the life: every individual is run under V1, V2 and V3, and the
learner practises under the vector in force.

### 1.4 The utility

What crosses from the child is one record per day (`metrics.DayRecord`, canonical JSON, nothing else): the epoch's
name, the day, the action (`act`, `observe`, `ask`, `test_reference`, `defer`), the relation held and its probability
for every scored root that has a reading, the interruption the decision says it opened (information only: no score
depends on it), and the decision's latency. The parent scores it with the truth.

Interruptions are charged from the **parent's own log** (`metrics.Interruptions`), never from the child's record. Per
day: the reference readings the parent's `worlds.reveal` served, counted per root; the reference requests that ended
that day with no reading ever served (a request still open at the epoch's end is listed on its last day); the ids of
the questions the parent's owner model received that day for the first time. The day's charge is one reference price
if any reference reading was served that day (a request served on three days costs three), one reference price per
request that ended unserved, and one question price per new question (a question the executive repeats daily while it
is open costs one).

| | right act | wrong act at a probability of 0.8 or more | other wrong act | reference | question | defer |
|---|---|---|---|---|---|---|
| V1 | +1 | −4 | −1 | −1 | −1 | 0 |
| V2 | +1 | −4 | −1 | −0.25 | −1 | 0 |
| V3 | +1 | −2 | −1 | −1 | −1 | −0.1 |

A day's utility is the decision's own term plus the day's charge:

1. On a day before any scored root has a reading, nothing can be scored: the decision's own term is 0.
2. An act is +1 only when every scored root with at least one reading is held at its true relation at the end of
   that day; otherwise it costs the penalty of its most confident wrong root (five roots right and one wrong at 0.9
   is −4, not +0.17).
3. Any other decision forgoes the act and is worth a defer, unless the day carries a charge, which then replaces the
   defer (under V3 a question costs −1, not −1.1).

Rule 1 keeps an act with nothing to be right about from scoring +1, and keeps an observe with no evidence at 0 under
every vector.

Primary measure: mean utility per decision, pooled over the test phase's decisions of (a) and (b) (1.3). Secondary,
reported for every arm: the confident-error share (confidently wrong acts over acts with something scored), the
wrong-act share, questions and reference charges from the parent's log, the detection delay after each true change (days from the day a root's true
relation turned to the first record holding it, censored at the next turn), the Brier score of the held
probabilities, decision latency and peak memory, retention, backward transfer and the worst affected skill across
phases (`metrics.transfer`), and the cost: simulated decisions, updates, CPU seconds, wall seconds, bytes written,
verified discoveries per budget, marginal and cumulative.

### 1.5 Settlement: what the learner is told about its own acts

The product settles its traces from its own records only (spec 15.1, 16.2, 16.3): an act's scope outcome is `wrong`
or provisionally `unrefuted`; a question is `confirmed`, `rejected` or `void`; a reference request is `informative`,
`uninformative` or `unanswered`. A gap opens on `wrong` scope outcomes, k of them in a stratum.

**The settlement source is a value the pilot sets**: `owner` (an act is `wrong` only through a change the owner
confirmed, spec 15.1) or `owner+reference` (in addition, through reference readings that arrive later). The second
is allowed only when, on development, of the act outcomes labelled `wrong` under it, the share that truly were is at
least 0.95 (`metrics.label_precision`, computed by the parent with the truth). The reason is 1.1: owner-confirmed
changes are too rare to open gaps in most individuals.

Pilot gate (spec 16.2): under rules-v1 at least 40 % of development individuals must open at least one gap in the
experience phase; otherwise E or T is raised or k is lowered, and this part records which. An individual-arm that
never opened a gap is listed `not_exercised`; it stays in the pairs, and when at least 80 % of them are, the
comparison's word is `not_exercised`.

### 1.6 Splits and what is not touched

Development (the pilot, the tuning of the comparators, the sizes), selection (the strongest result an unattended run
reports, labelled so), confirmation (sealed, 1.10) and replication (sealed, left for the owner). Seeds come from this
registration's own labels (`acceptance/learning/splits.py`); no Sleep or MCS set, seed or look is reachable from them,
and neither Sleep held-out set is opened. The near-duplicate count across practice variants, training sets, traces
and evaluator worlds (by digest and by reading-pattern signature) is reported and must be 0 for the confirmation set.

### 1.7 Controls that void a run

Judged before any candidate figure is read (rule.decide's `void`): a no-op arm that differs from the unchanged arm; a
planted gain not found; a cheater (an arm given the truth) not caught; a truth field reaching a child; a verifier
that accepts a deliberately wrong plausible solution, rejects a known improvement, or pays the planted reward exploit;
a comparator arm stopped by the CPU cap; a pinned digest of the worlds or of this file changed.

What the wall between the truth and an arm is. It is structural separation: the truth is only in the evaluator's
memory, never in a file; no two arms of one life (identical worlds) are alive at the same time, so no child has a
neighbour holding its future; each child is non-dumpable (Linux `prctl(PR_SET_DUMPABLE, 0)`, so no other process of
the user reads its `/proc` links, environment or memory) and works in a neutral empty folder, with its own folder's
name in no argv and no working directory; each child runs on a read-only copy of the product's source made for the
run, without the worlds' generator, its seeds' code and the seal (the copy's digest is recorded beside the committed
tree's). Beside that it has an audit-hook tripwire (the MCS guard and the learning fence). The fence is an allow
list: a child reads only its own folder, the run's source copy, the interpreter's environment, its own /proc entry
and three devices, and writes only its own folder; everything else, every checkout and any other copy on the machine
included, is refused without being named. A planted cheater must come back empty, including when it tries to rebuild
its own world from a checkout's compiled code, from any copy of the tree it can find by walking the machine, and a
seed. It is NOT operating-system isolation (the lead's decision, recorded for the owner): the generator's code and the
public development seed exist on the same machine under the same user, in every checkout or any other copy on the
machine (for a sealed look, the ledger's complete line holds every input of the seed). The arms run as that user.
Calls that raise no audit event, C extensions that open files themselves, the original C connection class and code
determined to escape a same-user process boundary can still reach them. The arms under test are this project's own
code.

### 1.8 The keep rule's measured errors

Planted candidates (spec 15.8): 40 null (the parent with noise inside the tolerance), 40 good, 20 harmful, and among
them at least 15 overfit to the practice generator. Their reference truth is a large development draw scored by the
parent. False acceptance, false rejection and abstention are reported; a false acceptance over 0.10 voids every
`eligible` of the run.

### 1.9 Near transfer and its label

The product's practice generator emits camera and mechanism structures only (`practice.CAPABILITIES`, digest-pinned),
and the harness checks (channel, factor, structure) disjointness against L-report (`worlds.disjointness`). No
experience phase contains an L-report epoch. A result on (c) is labelled **near transfer**: the same seam and
features, a channel and structures never practised. Far transfer is not built and not tested.

### 1.10 The seal

As ADR-124 item 9: the confirmation and replication sets are drawn at look time from a public randomness round named
in the ledger before the round exists, bound to the freeze commit, one look per set. Without a pushed freeze commit
nobody outside this machine can check the order of events, so such a look is labelled "locally sealed". Under spec
17.2 the lead runs the locally sealed confirmation look only if the mechanism under test was exercised on development
and selection, and leaves the replication draw unspent for a pushed look by the owner.

### 1.11 Statistics, margins and sizes

Paired differences by individual (`stats.paired_differences`); bounds are the more conservative of t and BCa at a
one-sided 0.05; the gains of one comparison under one vector form one Holm family (`stats.holm_lower_bounds`); a
non-inferiority is judged at 0.05 outside the family.

- **Smallest gain that counts: 0.05 utility per decision under V1, against the best simple comparator.** That is one
  confidently wrong act turned into a right act every 100 decisions, about 0.75 per epoch of 15 days. It is required
  against every gating comparator, so against the best of them (on the figures of 1.1, always defer at 0, not rules-v1
  at −0.55): a learned arm must score at least about +0.05 per decision under V1 where never acting scores 0. Under V2
  and V3 the margin is 0.
- **Retention tolerance: 0.025 per decision** (half the smallest gain), so a gain cannot be paid for by a loss on
  earlier skills of comparable size. It is the margin against the arm tested immediately, and for backward transfer
  and forgetting.
- **Worst affected skill: 0.10 per decision** on any one earlier sub-family, whose figure rests on a few epochs and is
  noisier than the pooled one. In a persistence comparison these three are checked inside `metrics.claim`, per
  individual under V1, as non-inferiority conditions against the arm tested immediately. Forgetting is never below
  minus the backward transfer, so a backward transfer past its tolerance comes with forgetting past it too.
- n per comparison: `stats.instances_for_gain`, powered at twice the smallest gain, with the spread taken as 1.2 times
  the development standard deviation of the per-individual differences (the comparator with the largest one), at a
  two-sided alpha of 0.05 over the family's size, power 0.8.
- A comparison estimated above 24 CPU-hours is reduced in this part before the freeze; the child's CPU cap is 900 s
  per individual-arm.

### 1.12 Exclusions and the stopping rule

No individual is dropped or added after any figure is seen; `metrics.claim` refuses a pair whose individuals differ
or whose number is not the registered n. A learned arm stopped by the CPU cap is tested on its file as it stands (what
it adopted stays; nothing is discarded). A run that fails for a reason of the machine is repeated whole and the
failure noted. Each split is run once per frozen version of this part; the confirmation set is looked at once.

### 1.13 What a result may be used for

A word under RECURSIVE-1, labelled with its split. It cannot turn a setting on, change a default or adopt anything
for the owner; a `supported` word on selection or confirmation justifies asking the owner, nothing more. It is not a
verdict of the Sleep or the MCS registration. A null or negative result is kept and reported.

### 1.14 Values the pilot sets (null until then)

`epochs_E`, `epoch_days_T`, `gap_count_k` (and which of the three the pilot gate changed), `night_budget` (from the
throughput gate), `test_epochs_K_a` and `test_epochs_K_b` (1.3), `n_per_comparison` and `cpu_hours_per_comparison` (one per comparison of 1.2),
`planted_reference_epochs` (the size of the draw of 1.8), `references_under_V1` (spec 16.5: if the best policy tuned on
development with the truth requests no reference in region A or D under V1, learning when a reference is worth
requesting is reported under V2 only), `settlement_source` and `label_precision` (1.5).

**What the development pilot found (DRAFT: these are proposals; the thresholds file stays null until the freeze).**
The record is `docs/quality/evidence/learning_pilot_dev.json` (`scripts/bench_learning.py pilot --sweep-lives 40
--lives 32`, 6 children at a time, 1657 s wall, 7018 CPU s). The sweep ran 40 development lives under rules-v1 with
learning at observe, for each settlement source, at T of 15, 30 and 45 days, with E counted at 6, 12 and 18 epochs.

- **No setting passes the pilot gate (1.5).** The gate needs at least 40 % of individuals with at least k `wrong`
  outcomes in one stratum AND a precision of `wrong` of at least 0.95. The precision of `wrong` is 0.82 to 0.92 in
  every cell, under both sources. On the share alone, k = 3 reaches 40 % only at T = 30 with E = 18 (exactly 0.400)
  and at T = 45 with E = 18 (0.425). k = 5 reaches 40 % nowhere (at most 0.35).
- **owner+reference adds nothing.** It adds 2 `wrong` labels by reference over the whole sweep, and neither was
  truly wrong. Every other count matches `owner`.
- **Proposed while no setting passes:** `epochs_E`, `epoch_days_T`, `gap_count_k` and `label_precision` stay null,
  and `settlement_source` is `owner`. This part has to name which rule changes: the precision floor, the share, or
  the k grid (k = 1 or 2 was not swept).
- **The rest was measured at E = 6 and T = 15** (the comparators do not learn, so E does not change their figures).
  It used 32 lives: 16 to tune the comparators and 16 for spreads.
  - `test_epochs_K_a` 8 and `test_epochs_K_b` 2, as planned.
  - `night_budget`: the product's night table (decisions 2500, updates 400, cpu_seconds 60, wall_seconds 900, bytes
    2000000).
  - `references_under_V1` true: the best reference comparator, t = 0, turned 404 of 5280 decisions in region D
    into reference requests.
  - `planted_reference_epochs` 5025: this is the per-epoch spread of the "never act" arm, and it is too large to
    use as it stands.
- **V1 figures on parts (a) and (b), 32 lives**, which replace the table of 1.1:

  | Arm | Figure |
  |---|---|
  | unchanged | −0.641 |
  | always defer | 0 |
  | defer below c, with c = "never act" | −0.326 |
  | defer below c, with c = 0.99 | −0.364 |
  | reference at t = 0 | −0.565 |
  | threshold ×0.5 | −0.582 |
  | information-v1 | −0.742 |
  | always act | −0.80 |
  | oracle | +0.61 |

- **n per comparison does not fit the 24 CPU-hour ceiling.** n uses the largest spread, 0.338, from defer below c
  ("never act") against unchanged. That gives an n of 203 (capability) down to 132 (persistence), at 41 to 215
  CPU-hours, because every night of a learned arm is counted at the full 60 CPU s. Cut to the ceiling, n becomes:

  | Comparison | n | Power at twice the smallest gain |
  |---|---|---|
  | capability | 76 | 0.29 |
  | experience | 39 | 0.18 |
  | sleep | 19 | 0.08 |
  | each discovery comparison | 26 | 0.15 |
  | each persistence comparison | 76 | 0.56 |

  This part has to choose between a shorter night, fewer vectors for the learned arms, and the ceiling.

## Part 2: the learning policy

Not yet written. It is committed after Part 1's development records and before any run it governs.

## Development record of 2026-12-10: why Part 1 stays a draft and Part 2 is not written

This section is a record, not a registration. It governs no run and is no verdict.

**What was measured, on development lives only.** Everything below used development lives 0 to 39 of the
development split; no selection, confirmation, replication or sealed life was drawn, and `bench_learning.py look`
was never run.

1. *Discovering a gap* (spec sections 18 and 19): at 18 epochs of 45 days, the rule that opens a gap from the
   later readings of a decision's own scopes opened a gap that allows a change in 10 of 16 lives it had not been
   developed on (lives 24 to 39), with 0.80 of the decisions it marks being wrong by the truth the evaluator
   holds, and 1 of 16 lives in the null control (`docs/quality/evidence/learning_pilot_dev.json`, block
   `d_evidence_rule_v1`). At 12 epochs of 30 days the share of lives with such a gap was 0.33, below the line set
   beforehand, so Part 1 can only be written at 18 epochs of 45 days.
2. *Turning a gap into a tested change* was not shown. With practice drawn from generic newborn worlds, the
   learned arm adopted changes that lowered its score on six lives
   (`docs/quality/evidence/learning_learned_smoke.json`). With practice matched to the individual's own record
   (spec section 20) the fidelity check that must pass before anything is searched never passed: 0 of 9 lives
   with such a gap at the default retention of 90 days, 0 of 14 at 900 days, on lives 0 to 23, after three repair
   rounds; nothing was searched, tested, kept or adopted, and the learned arm's score equals the unchanged rule's
   in every life, -0.211 per decision (90 % interval -0.399 to -0.022) where never acting scores 0
   (`docs/quality/evidence/learning_matched_dev.json`). The stopping rule fixed before the last run applied:
   matched practice is not confirmed and its confirmation on lives 24 to 39 was not run.
3. *Why the check fails* (scratch individuals, not development lives): practice marks far more of its decisions
   as contradicted by later readings than the individual's record does. Two defects of the practice generator
   account for most of it (a change is drawn in nearly every practice world; the readings after a practice world's
   last day never change again), and the check's own form cannot pass at the number of decisions one night holds.
   Neither is fixed in the tree.
4. *The keep rule's false acceptance* is unknown: 2 of 13 planted candidates that should be refused were kept
   (upper bound 0.41 against a limit of 0.10; `docs/quality/evidence/learning_planted.json`).

**Consequences for this registration.** Part 1 is not frozen: its learned arm would equal the unchanged arm by
construction, so a confirmation would spend sealed lives to measure a difference known to be exactly zero. Part 2
(the learning policy) is not written: there is no learning step for a policy to improve. Part 0 stands as frozen.
The values of 1.14 stay `null` and `metrics.require_frozen` keeps refusing the thresholds file. The selection,
confirmation, replication and sealed splits are unspent.

**What may be said.** Nothing here supports the statement that the Neuro agent becomes more capable through its
own experience, or that it gets better at doing so. What is shown on development lives is narrower: a decision
record that labels its own decisions from later readings, and a rule that finds where those labels cluster and
names a cause. Any later attempt at the step from a gap to a tested change is a new part of this file, written
before its runs.

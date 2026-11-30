# Pre-registration: MCS mechanism M1, part 1

This file is written and committed **before any MCS mechanism code exists**, before any development run of a
mechanism, and before any look. Its commit hash and time are the audit trail. Nothing below may be changed after
results are seen. A correction is appended under "Corrections", dated, with the original sentence kept.

It has two parts. **Part 1 (this text)** fixes the hypotheses, the outcomes, the comparators, the world families
and their meta-ranges, the look protocol, the verdict, and every threshold that can be a number today. **Part 2**
will be appended to this file, with `docs/quality/evidence/mcs_thresholds.json`, and committed alone **before any
confirmation or sealed run**: it fixes the numbers listed in section 8 by the procedures written there, from the
data named there, and nothing else. A look made under part 2 keeps that part 2.

Definitions are in [EVALUATION_PLAN.md](EVALUATION_PLAN.md) ("Plan") and [ARCHITECTURE.md](ARCHITECTURE.md)
("Architecture"), same commit. Where this file and either of them differ, this file governs.

A miss is reported as a miss. Negative and void results are published as such. No look turns a mechanism on.

## 1. What is tested

**M1: per-scope selection of an observation-noise parameter by predictive score.** For each camera root or word
partner of an epoch (a scope), the reading error used by the belief model is chosen from the fixed grid
{0.05, 0.10, 0.15, 0.20, 0.30} (shipped value 0.10) as follows (Architecture 7, which is part of this
registration):

1. **Data:** the two counts (a, b) of the scope's corrected readings since its last confirmed change, in its own
   epoch. No change-rate term exists.
2. **Score:** ℓ(i) = ln 1/2 + ln[(1 - e_i)^a e_i^b + (1 - e_i)^b e_i^a], the cumulative one-step-ahead log score
   of grid value e_i under the model the product applies.
3. **Prior:** 1/2 on the value in force, 1/8 on each other value, multiplied by exp(w [Λ(i) - max Λ]), where Λ(i)
   is the sum of ℓ over the individual's other scopes and w = min(1, m0 / their total readings), 0 without any.
4. **Deficiency (the gate, a score gap):** posterior odds against the value in force at least 4.
5. **Candidate:** the posterior leader, at most `step` grid indices from the value in force, named and fixed when
   the deficiency opens.
6. **Experiment:** the forward log score F of the named candidate minus that of the value in force, on the
   scope's readings after the naming: `supported` at ln 5 or more, `unsupported` at -ln 5 or less.
   - Readings that arrive while the scope is suspected of a change or has an open question are not counted in F,
     and no outcome is issued in that time. F is accumulated from one pass of the lifecycle to the next, and a
     stretch is counted only if the scope was clear at both ends.
   - After `unsupported`, the refuted to-index is excluded for the segment; the next candidate is the most
     probable grid value whose projection is not excluded. The same exclusion follows the owner's rejection or
     rollback of a value, and a second regret rollback of it.
7. **Authorization:** the owner's approval (mode `propose`); at apply time the forward score is recomputed and no
   question may be open in the epoch.
8. **After apply:** rolled back to the shipped value when later readings favour it at odds of 8.

**The route for sparse scopes, named as it is:** safe defaults, with borrowing for the estimate. A scope with few
readings keeps the shipped value; what the individual's other scopes show moves its estimate and can open its
deficiency early; no value is ever applied without the scope's own later readings. Scopes with a handful of
readings are **not expected to be adapted**.

**The identity claim, with its scope.** With no revision in force for any scope of an epoch, the belief arithmetic
is today's, bit for bit: `compute`, `detect_change`, `match_epochs`, and `explain` apart from `mcs:profile` rows.
After an apply, a rollback or a reset the individual's record is not what it would have been: the executive's
question history differs by the questions closed by model change and by any question or decision recorded while
the profile was in force, and the revision rows remain.

The look tests M1 through the product path (the belief hook, the stored deficiency, the forward test, a simulated
owner, the apply-time checks, the regret check) in temporary individuals. **The claim covers mode `propose`
only.**

## 2. Hypotheses

- **H-M1.** On B-mixed worlds at 100 cycles, the mean excess log loss per reading of next-reading prediction is
  lower for M1 than for each gating comparator: the unchanged system (C1); the best single global grid value
  (C3); the same per-scope plug-in under M1's envelope (P2); M1's rule fed another scope's counts (W); and the
  plug-in with no envelope (P1) when P1 is admissible (section 4). **Null:** not lower than at least one of them.
- **H-S** (tested only if M1's verdict is "supported"; same level; fixed sequence). On B-sparse worlds at 100
  cycles, the same outcome is lower for M1 than for C1. **Null:** not lower.

**The pre-data expectation.** Recomputed by the plan's author on 2026-11-30, after the rulings of section 5.1,
from the worlds as then built, before any mechanism code and before any result; expected-score arithmetic on the
readings scopes really get (Plan 5: no reading is simulated; "own evidence only / a pool that agrees"):

- The record's prior is against H-M1 (every earlier mechanism of this project: "no measured gain").
- On B-mixed at 100 cycles M1 can touch 34 % / 49 % of the scored readings (37 % / 52 % in stable scopes, 28 % /
  45 % in changing ones), mostly in the dense fifth of the scopes. Its expected gain over C1 is 0.023 / 0.029
  nats per reading; over C3 (one global value of 0.15, itself 0.011 over C1) 0.012 / 0.018; over W 0.017 / 0.020.
  Each is above δ = 0.005.
- Against the plug-in the arithmetic has no firm figure. A rough guide puts a plug-in applied on every read
  0.002 to 0.008 ahead of M1, because it reaches the right value in a dense scope long before M1's two gates and
  the owner allow a move; for the plug-in under the envelope (P2) there is no figure.
- **The expected verdict of a look is "unsupported" or "inconclusive"**, most likely on the plug-in comparators
  (an admissible P1, or P2) or on a downstream condition left unresolved (there are now about three abrupt
  changes per instance for the detection and recovery conditions).
- **Whether a look opens** depends on its cost. By the sample-size rule of section 8 and the spreads of Plan 5.4
  (lower bounds), n is 90 to 100 for C1, 90 to 110 for C3 and 110 for W, so a look needs about 110 instances per
  primary family, more if the true spreads are larger. The cap is the compute budget of section 8 (40 CPU-hours,
  at most 400); by the plan's cost guess that is 270 to 400, so a look is expected to open, but the guess is
  good only to a factor of three either way.
- In sparse worlds M1 touches 1 % to 5 % of scored readings; the expected gain is 0.001 to 0.004 against
  δ_sparse = 0.002, so H-S is expected to end "no gain shown".
- Neither δ nor any margin is changed to answer any of this.

Before the rulings (the same day, on the worlds as first built) the expectation was: 25 % to 42 % of B-mixed
readings touched, all in stable scopes; a gain over C1 of 0.017 to 0.036; a margin over C3 between -0.002 and
+0.016 depending on the single noise shape a look drew; the expected verdict "unsupported" or "inconclusive",
most likely on G-C3; and no look, because of the C1 spread. **Two of the three rulings (R-A and R-B) move the
expectation towards the mechanism**; section 5.1 says how, and Plan 5.5 gives the arithmetic.

## 3. Outcomes

**Primary:** mean excess log loss per reading [nats], KL(Bern(θ_t) ‖ Bern(q_t)) averaged over an instance's scored
readings in cycles 1 to 100, θ_t the generator's true probability, q_t the arm's exact predictive probability
clipped to [0.001, 0.999]; paired difference per instance, comparator minus M1. Reference roots are not scored.

**Gating (each a condition of the verdict, section 7):** the primary outcome on B-sparse (SP), stream-weighted
(SW), on B-correct (MC), on B-homogeneous (HOM), on the nine 10-instance families pooled (MIS), on outlier scopes
against the same rule without the pool (I1), on late-born scopes (T), and over cycles 51 to 100 (P); false alarms
(FA); detection delay (DD); recovery time (REC); owner questions (Q); confidently wrong beliefs (CW); retention
(R1); squared distance to the true probability (CAL); the share of scopes ever revised on B-correct (FM);
proposed revisions, reversals and proposals shown (S1, PROP); belief-read cost (K1) and the caps (K2); per-family
harm (FAMH); the exact counters (E1, RB). Definitions: Plan 7.

- Detection delay and recovery are ratios of sums over true changes with instances as clusters; an instance with
  no abrupt change contributes nothing.
- P and CAL follow from the primary outcome when it passes; they guard against a reversal and are not offered as
  separate evidence of persistence or calibration.

**Descriptive (reported with intervals, no verdict word):** everything else in Plan 7.5, including every figure
at 14 and 30 cycles, per family, per regime and per grid-range stratum, the ablations A1 and A2, the standalone
heuristics, learning-efficiency growth across cohorts, the realised log loss, and the count of rollbacks.

No weighted or aggregate score is computed.

## 4. Comparators and equal budget

Arms as defined in Plan 3.1: C0 (scale), **C1, C3, P2, W (gating)**, **P1 (gating when admissible)**, O (the
oracle: positive control and headroom), M1, A1 and A2 (ablations), H (descriptive), X (controls). All gating arms
act inside product arithmetic, in their own temporary individuals, on the same readings (digest-checked), with
the same simulated owner.

- **P1's admissibility.** G-P1 gates only if P1, against C1 at the margins and levels of section 7, meets FA, DD,
  REC, Q, CW, R1, SP, MC, HOM, T, MIS and FAMH: the outcome conditions. FM, S1, PROP and RB do not apply to an arm
  with no envelope and no owner. This is decided after the non-candidate arms and before the `valid` line, inside
  the one verdict implementation, and is written in that line. The go or no-go and n (section 8) use the same
  gating set, decided the same way on their own data. If P1 is admissible and M1 does not beat it, M1 is
  "unsupported": the simpler mechanism wins. If P1 is not admissible, its difference from M1 is reported as the
  cost of governance, with the conditions P1 failed, and the claim of section 12 says so.
- **W.** Its deficiency, forward test and regret check all use the permuted counts.
- **P2.** Its proposals under the cap of 2 awaiting at once are taken in order of the largest distance between
  the plug-in's value and the value in force, then by scope order.
- **O** uses the scope's error in force at each reading; for B-asymmetric and B-action, the rate that applies to
  that reading.
- **Tuning:** at most six evaluated configurations per arm, on the same development and selection instances, by
  the primary outcome, logged before each evaluation in `docs/quality/evidence/mcs_tuning_ledger.jsonl`.

## 5. Worlds: families and meta-ranges

Generated by the committed generator (`acceptance/mcs/worlds/`, built from this file and the plan by a lane that
did not read the mechanism's design); one instance is one individual with one epoch; one cycle is one simulated
day; the driver's order within a cycle is Plan 4.1. Families and their instance counts in a look (Plan 4.4):

| Family | Instances |
|---|---|
| B-mixed (primary) | n_M: at least 40, at most the cap of section 8 **[part 2]** |
| B-sparse (primary regime: even instance numbers all-sparse, odd ones sparse beside established scopes) | n_S: at least 40, at most the cap of section 8 **[part 2]** |
| B-correct | 40 |
| B-homogeneous | 20 |
| B-abrupt, B-recurring, B-gradual, B-burst, B-asymmetric, B-autocorrelated, B-informative, B-action, B-readhazard | 10 each |

B-correct, B-homogeneous and the nine 10-instance families draw reading rates as B-mixed. B-readhazard is
B-mixed on the first-registered clock: a change hazard per reading (section 5.1, R-A).

Meta-ranges, committed here. Every instance draws its own ranges inside them, from the set's seed (section 5.1,
R-B):

| Quantity | Meta-range |
|---|---|
| Reading error: lower bound; upper bound | [0.01, 0.04]; [0.30, 0.40] |
| Reading error: shape | log-uniform and uniform mixed with a weight in [0, 1] |
| Spread between scopes of one instance (logit units) | uniform in [0, σ_max], σ_max in [0.6, 1.4]; exactly 0 in B-homogeneous |
| Camera-partner offset | present with probability in [0, 0.5]; up to 0.8 logit |
| Reading rate per scope per cycle, sparse | lower bound in [0.03, 0.05], upper bound in [0.4, 0.6] |
| Reading rate, upper bound in B-mixed | [6, 10] |
| Scopes | 2 to 6 camera roots, 1 to 4 partners, 0 to 3 reference roots; share present at cycle 0 in [0.5, 0.8] |
| Regime mix in B-mixed | stable share in [0.5, 0.8]; the rest split among abrupt, gradual, recurring |
| Change hazard **per cycle** (every family but B-readhazard) | inside [0.003581, 0.09549], log scale: the per-reading range first registered, [1/400, 1/15], times K = 1.4323 readings per alive cycle |
| Change hazard per reading (B-readhazard only) | inside [1/400, 1/15], log scale, as first registered |
| Bursts | rate per reading in [0.002, 0.05], length 2 to 8 |
| Asymmetry ratio; action ratio | [1.5, 4] each |
| Lag-one error correlation | [0.2, 0.7] |
| Sampling boost after a disagreeing reading | [2, 6] |
| Owner: answers; truthful; delay | [0.3, 1.0]; [0.85, 1.0]; 0 to 3 cycles |
| Owner: refuses a proposal; delay | [0, 0.2]; 0 to 3 cycles |

**The weights of the estimand (R-B).** Each instance draws its own ranges. Every quantity above is uniform on
its meta-range in its registered scale (the hazards on a log scale); a single value is one such draw; a
sub-range is the sorted pair of two such draws; the owner's delays are whole cycles. Within a family the draws
are stratified in blocks of ten consecutive instances (a Latin hypercube: one draw of each quantity in every
tenth of its range per block), so a set of n instances has exactly n/10 draws in each tenth, and an instance's
ranges do not depend on the size of the set. A look estimates the mean over the meta-ranges under these
weights.

B-correct is fixed, not drawn, in its errors: every scope's reading error exactly 0.10, stable, no drift,
reference error 0.10 and flip 0.15.

**Choices this file left open, resolved by the generator and registered here as part of the specification**
(the exact definitions are the generator's, `acceptance/mcs/worlds/draws.py`, whose files' hashes every open
line records):

1. **Drift.** Each profiled scope drifts with the drift share, drawn per instance in [0, 0.5]: its error moves
   linearly on the logit scale from its starting value to a second value drawn from the same noise law, over 100
   cycles from its birth, then holds. None in B-correct and B-homogeneous.
2. **Paired changes.** Half of the abrupt scopes are paired: after each first change a second follows 1.396 to
   11.17 cycles later (2 to 16 readings divided by K; in B-readhazard, 2 to 16 of the scope's readings).
3. **Recurring** is the same process as abrupt, never paired: a scope's relation is one bit, so every change is a
   return to the earlier relation. There is one epoch per instance and no return to an earlier setup.
4. **Ramps** (gradual) start at the change hazard when none is running, last 6.982 to 139.6 cycles (10 to 200
   readings divided by K; in B-readhazard, 10 to 200 readings), move linearly in time, and the relation counts
   as changed at the ramp's middle.
5. **Births.** A scope not present from cycle 1 is born at a cycle uniform in 2 to 100, whatever the horizon
   (the 14- and 30-cycle worlds are prefixes of the 100-cycle world).
6. **Established scopes** of B-sparse are present from cycle 1 with a rate log-uniform between the sparse upper
   bound and the B-mixed upper bound; its sparse scopes beside them are all late-born. Established scopes are
   not scored.
7. **Reference roots** draw their error from the scope noise law (the instance's centre and spread, no offset)
   and their fixture flip uniformly in [0, 0.35]; they have no regime, no drift and no family feature, and are
   not scored.
8. **B-correct** still draws scope counts, births, dormancy, reading rates and the owner.
9. **Asymmetric and action-dependent rates** keep the scope's mean error: two rates with the drawn ratio whose
   mean is the scope's error (the larger can reach 0.64); which is the larger is drawn with equal chance.
10. **B-informative.** The boost multiplies the scope's rate for the whole next cycle after a cycle in which one
    of its readings disagreed with the truth.
11. **The leak audit's change label** is the drawn change hazard among changing scopes, on its own clock (per
    cycle, or per reading in B-readhazard), not the count of change points.
12. **Kind and noise.** Within an instance the kind (camera root or partner) predicts the noise where the offset
    is present, by design; its sign is drawn with equal chance, so over instances it carries nothing.

Also as built: the regime mix applies to B-mixed, B-sparse and the six small families that are not a regime
family (B-abrupt, B-recurring and B-gradual put every profiled scope in their regime; B-correct and B-homogeneous
are stable); a dormant stretch starts at a cycle uniform between the scope's birth and 100; a burst is pure
noise or inverted with equal chance; each changing scope's hazard is log-uniform inside its instance's hazard
range; changes are a Poisson process in event time; nothing changes before a scope's birth; a setup keeps
changing while its scope is dormant; and the first reading after a change that happened unread is drawn from
the setup then in force.

**Realised reading counts.** The rates give 3 to 60 readings per sparse scope if it were present and awake for
100 cycles; late birth and dormancy make the realised counts lower. Over 200 development instances at 100
cycles a B-sparse scored scope has a median of 9 readings (mean 12, 90th percentile 28, 6.2 % none) and a B-mixed
one a median of 39 (mean 122, 90th percentile 394, 2.1 % none); at 14 cycles 60 % and 36 % have none. A B-mixed
instance has 4.3 change points on average. The table is in Plan 5.2. The exposure arithmetic and every
expectation in this file use the realised counts.

### 5.1 Three rulings on the worlds, made after the generator was built

After the generator's first figures were known (Plan 5.5 keeps them), the plan's author put four findings about
the worlds to the lead. The lead proposed three rulings; an independent critic, noting that the lead has an
interest in the programme having a result and that the rulings move the result, revised them; the lead adopted
the critic's version in full; and the worlds lane, which has not read the mechanism's design, implemented the
two that concern the generator from the meta-ranges alone. All of this happened on 2026-11-30, **after the
generator was built and its summary figures seen, before any mechanism code and before any result of any arm.**
The expected direction of each ruling's effect on M1 is the critic's; the author's own recomputation is in Plan
5.5 and agrees in direction.

- **R-A. The change hazard is per cycle, not per reading.** *Why:* a setup changes in time, not because it was
  read; under the per-reading clock a scope read eight times a day changed every three days.
  *What is fixed:* the per-cycle meta-range is K × [1/400, 1/15] = [0.003581, 0.09549], K = 1.4323 readings per
  alive cycle at the centre of the meta-ranges, chosen so that the expected number of change onsets per instance
  there is unchanged (3.471 before and after; a Monte Carlo check gave 3.34 ± 0.15 against 3.24 ± 0.08 for a
  frozen copy of the old logic). Changes are a Poisson process in event time; one clock serves pair gaps (1.396
  to 11.17 cycles) and ramps (6.982 to 139.6 cycles, linear in time). Away from the centre the two clocks differ:
  with every range at its lower end an instance goes from 0.653 to 0.873 changes, with every range at its upper
  end from 14.00 to 11.17, and a changing B-sparse scope at the centre from 0.185 to 1.526 (8.2 times more). The
  old clock is kept exactly as the small family B-readhazard, inside the harm families and the pooled condition.
  *Expected direction: towards M1.* M1 neither opens a deficiency nor applies while a change is suspected, and
  its forward test pauses then, so dense changing scopes go from paused to adaptable: roughly 0.12 more of the
  readings can be acted on (on top of 0.31), the gain over C1 goes from about 0.026 to 0.036, and the margin over
  C3 at the first development shape from about 0.0055 to 0.008. It helps M1 against P1, P2 and C3 and lowers the
  C1 spread. *Against M1:* there are fewer change events for the detection-delay and recovery conditions, so
  their bounds are wider, and sparse changing scopes now change far more often.
- **R-B. Ranges are drawn per instance, not once per set**, with the weights stated above, registered as the
  estimand's weights. *Why:* with one draw per set the verdict against C3 depended mainly on a single draw of the
  noise shape. *Consequence for the claim:* its scope is the meta-range under these weights. The earlier
  statement that a look's ranges were ones "nobody had seen" is withdrawn: the distribution is public and is what
  is estimated; what nobody has seen before a look is its instances. *Expected direction: mildly towards M1*, as
  a side effect of removing the single-draw lottery (the critic put the chance of passing the C3 condition at
  roughly 0.6 before and 0.77 after), while removing C3's misfit to the look's own draw pushes the other way; the
  spread, and therefore n, grow.
- **R-C. One sample-size formula** (section 8): each gating comparator is powered at the larger of 2δ and its
  registered planning effect; C1's planning effect is fixed now at 3δ = 0.015, below the 0.017 floor of the first
  pre-data range; the other comparators' is 2δ; no confirmation estimate enters n; the C1 condition of the
  verdict is unchanged; the second look uses the same formula. *Why:* powered at 2δ, the C1 comparison, the
  easiest to decide, would have blocked every look at the spread expected for it. The lead's own first proposal,
  a power check from the confirmation estimate, was rejected by the critic as observed power. *Expected
  direction:* none on the result; it makes a look possible at a larger C1 spread (0.036 where the cap is 100).
- **R-D. The cap on n is a compute budget, not a constant** (section 8). *Decided* by the lead, the same day,
  after the author's finding that the formula as adopted probably opened no look (W at 109 against a cap of
  100), and **before any mechanism code or result existed**. *Why:* 100 was a guess at what the host can afford,
  made before any harness existed. *What is not touched:* the formula, δ, every margin, every planning effect,
  every gate. *Effect:* a larger n changes power, not the estimand and not any threshold. It makes a look more
  likely to **open**, not more likely to succeed.
- **Kept: late birth uniform over cycles 2 to 100** (resolved choice 5): a constant birth rate in time.
- **Kept: the first look is on M1**, behind the go or no-go of section 8 (the smallest confirmation gain at
  least δ/2).

**The scope of any claim is this family under these weights**: belief-stream worlds from this generator, with
every range drawn inside these meta-ranges as R-B registers. The generator and that distribution are public and
may be drawn from without limit during development, so a result says nothing about worlds built any other way
or weighted any other way.

## 6. What may be chosen on development data, and what may not

May be chosen, each once, through the harness, logged:

| Choice | Options (all listed now) | Data | Rule |
|---|---|---|---|
| M1's variant | V1: m0 = 16, step 2, pool of all scopes, reading-weighted. V2: m0 = 8. V3: m0 = 32. V4: step 1. V5: pool within the scope's own kind. V6: the pool equal-weighted (each pool scope counts at most m0 / \|pool\| readings). (V2 to V6 differ from V1 only in the item named.) | selection split | the lowest primary outcome on B-mixed among variants whose estimate on B-sparse is not worse than C1's; ties go to V1 |
| The plug-in's pseudo-count | 0, 1, 2, 4, 8, 16 | selection split | lowest primary outcome on B-mixed; used in both P1 and P2 |
| C3's value | the five grid values | development split | lowest primary outcome on B-mixed |
| The planted-gain blend factor | a real number in (0, 1) | development split | the value giving an expected gain of 2δ over C1 |

**Nothing else of M1 is chosen on data.** Every implementation choice not fixed here is fixed in the code at the
commit that adds the mechanism, before its first development run, and listed in part 2. Development runs of M1
after that commit are for finding faults; a change of behaviour made after one is listed in part 2 with the run
that prompted it.

May not be chosen or changed after this commit: the grid; the score; the prior mass 1/2; the odds 4, 5 and 8; the
dwell, cooldown and budgets of Architecture 7.9; the metrics; the comparators; the families; the meta-ranges; the
margins of section 7; the levels; the rule.

## 7. Thresholds fixed now

| Symbol | Value | Unit | Used in |
|---|---|---|---|
| δ | 0.005 | nats per reading | minimum useful gain against every gating comparator (H-M1) |
| δ_sparse | 0.002 | nats per reading | minimum useful gain against C1 on B-sparse (H-S) |
| μ_SP, μ_SW, μ_MC, μ_HOM, μ_T, μ_P | 0.002 each | nats per reading | non-inferiority to C1 on B-sparse; stream-weighted; B-correct; B-homogeneous (also against C3); late-born scopes; cycles 51 to 100 |
| μ_I | 0.005 | nats per reading | outlier scopes, M1 against A1 |
| MIS | 0.005 | nats per reading | the nine 10-instance families pooled (90 instances), non-inferiority to C1, one-sided 0.05 |
| μ_FA | 1.0 | false alarms per 1,000 change-free readings | against C1 |
| μ_DD | 6 | readings (restricted mean, cap 64) | detection delay against C1 |
| μ_REC | 8 | readings (restricted mean, cap 128) | recovery time against C1 |
| μ_Q | 1.0 | questions per instance per 100 cycles | against C1 |
| μ_CW | 2.0 | per 1,000 probes | confidently wrong beliefs against C1 |
| μ_R | 0.01 | share | retention against C1 |
| μ_Cal | 0.002 | squared probability | distance to the true probability against C1 |
| FM | 0.05 | share of scopes | upper bound of the share ever revised on B-correct |
| μ_fam | 0.01 | nats per reading | per-family harm in each of the nine 10-instance families (Holm-adjusted lower bound above it, in any family, is harm) |
| S1 | 3 proposed revisions in any 64 readings; 1 reversal in any 128 readings, a sentinel rollback not counting as the first of a pair | per scope | exact, every instance; rollbacks are counted and reported, never refused |
| PROP | 6 per 30 cycles; 2 at once | proposals per individual | exact, every instance |
| K1 | 1.05 | ratio of p95 CPU time | belief read against C1 at 200 and at 10,000 readings |
| Exact counters | 0 | - | MCS rows in an evidence-side table; model calls; non-loopback connections; inexact rollbacks; belief movement with no new reading and no revision |
| Outlier scope | 2 | factor in the odds of error from the instance's centre | condition I1 |
| Headroom needed | 2δ = 0.010 | nats per reading | control V4; the go or no-go |
| Power | 0.8 at each gating comparator's powered effect: the larger of 2δ and its planning effect; C1's planning effect 3δ = 0.015, the others' 2δ = 0.010; spread factor 1.2 | - | n (section 8) |
| Look budget | 40 CPU-hours for one full look on this host; a ceiling of 400 instances per primary family | - | the cap on n (section 8) |
| Not exercised | 0.8 | share of B-mixed instances in which M1 applied no revision | verdict |
| Levels | 0.05 programme; 0.0125 per mechanism; 0.01 first look; 0.0025 second look; 0.05 replication (primary gains); 0.05 one-sided for every non-inferiority and budget bound | - | section 9 |
| Horizon | 100 cycles primary; 14 and 30 read from the same run | cycles | - |
| Envelope constants | as Architecture 7.9: open odds 4, forward odds 5, regret odds 8, dwell 8, cooldown 32 after a regret rollback, a value twice rolled back excluded for the segment, at most 3 proposed revisions per 64, a second reversal within 128 refused, retained after 64 (all in readings); proposals 2 at once and 6 per 30 days; expiry 30 days | - | the mechanism |
| Beacon and seal | drand chain `8990e7a9aaed2ffed73dbd7092123d6f289930540d7651336225dc172e51b2ce`, genesis 1595431050, period 30 s; margin 3,600 s exactly; two pinned relays, `api.drand.sh` and `drand.cloudflare.com`; the open line's push witnessed no later than 60 s before the committed round's time; abandoned 7 days after the round | - | section 11 |

These margins are judgements of what is tolerable, in each metric's own units, made before any data (the reasons
are in Plan 9.2). None is a function of a pilot result, so none can be moved by one. **Every one of them gates
at whatever n results**; none can be set aside in part 2.

## 8. Numbers still open, and who fixes each, when and from what

Each is fixed once, in part 2, before the confirmation run, by the named procedure. Nobody may use confirmation or
sealed data for any of them.

| Open number | Fixed by | Procedure | Data it may use |
|---|---|---|---|
| M1's variant, the plug-in's pseudo-count, C3's value, the planted-gain blend | the mechanism lane (variant) and the harness lane (the rest), through the harness | section 6 | selection split (variant, pseudo-count); development split (the rest) |
| n_M | the main session | the largest, over the gating gain comparisons, of the instances needed for (that comparator's powered effect) / (1.2 σ_d) at two-sided 0.01 with power 0.8, the powered effect being the larger of 2δ and the comparator's planning effect (3δ = 0.015 for C1; 2δ for C3, P2, W and an admissible P1); rounded up to a multiple of 10; at least 40; at most the cap (next row). σ_d is the standard deviation of the per-instance paired differences of the frozen candidate against that comparator. No estimate of a gain enters n. If the formula asks for more than the cap for any gating comparator, no look is opened, no alpha is spent, and the finding is recorded as development evidence ("not testable within this budget on this host"). Every non-inferiority and budget condition gates whatever n results; part 2 reports each one's projected power and H-S's | development and selection splits together |
| The cap on n | the harness lane measures; the main session computes | **The cap is a compute budget, not a constant.** (1) A cost pilot, run by the harness lane on the development split, measures the CPU time of one complete instance of each primary family at 100 cycles with every gating arm; it is timing only, and no arm's score is read for it. (2) The cap is the largest multiple of 10 such that a full look (both primary families at that n, the nine small families at 10 each, B-correct and B-homogeneous at their sizes, every gating arm, the controls included) fits in 40 CPU-hours on this host, and never more than 400 instances per primary family. (3) It is fixed as a number in part 2, before any confirmation, held-out or sealed data is scored | timings from the development split only; no arm's score |
| n_S | the main session | the instances needed for 2δ_sparse / (1.2 σ_d) against C1 on B-sparse, at two-sided 0.01; rounded up to a multiple of 10; at least 40; at most the cap (if more are needed, n_S is the cap and H-S's projected power is reported) | development and selection splits together |
| Caps: peak memory, storage growth per cycle, CPU per run | the harness lane | the unchanged arm's 99th percentile times 1.25 | development split |
| Leak-audit tolerances | the generator lane; **now fixed** | in the generator's commit, before any mechanism code: tolerance = 0.02 + 4 × max(0.25 √(1/n1 + 1/n0), the standard error of the balanced accuracy with instances as clusters). A skill past it is a leak; a test whose tolerance exceeds 0.25 is "not testable"; a set with no testable scope label is refused (Plan 4.6) | no mechanism data |
| Whether a look is opened at all | the main session, by formula | on the confirmation split: every control passes, the oracle's headroom has a lower bound (one-sided 0.05) of at least 2δ, and the frozen candidate's smallest estimated gain over the gating comparators (P1 among them only if admissible on that split) is at least δ/2. Otherwise: "no look: no change is justified (development evidence)" | confirmation split, once |
| n of a second look | the main session, by formula | the same formula at two-sided 0.0025, with the first look's standard deviation of paired differences against each gating comparator; at least the first look's n; at most the cap. The formula uses the variance only, never the first look's mean. The second look tests the same frozen mechanism; a changed mechanism is a new mechanism with its own preregistration | the first look's published summary |
| The ranges used in a look | nobody | drawn per instance from the look's seed inside the meta-ranges of section 5, with the registered weights | - |

What the n formula gives (`stats.instances_needed`, before rounding and the minimum of 40):

| σ_d (nats per reading) | 0.020 | 0.024 | 0.025 | 0.030 | 0.033 | 0.0355 | 0.040 | 0.050 | 0.060 | 0.070 |
|---|---|---|---|---|---|---|---|---|---|---|
| C1, powered at 0.015: first look | 34 | 47 | 51 | 71 | 85 | 98 | 123 | 191 | 273 | 370 |
| C3, P2, W, P1, powered at 0.010: first look | 71 | 101 | 109 | 155 | 187 | 216 | 273 | 424: over the ceiling | - | - |
| C1: second look (0.0025) | 43 | 60 | 65 | 91 | 109 | 126 | 158 | 244 | 349 | 474: over the ceiling |
| the others: second look | 91 | 129 | 140 | 199 | 239 | 276 | 349 | 543: over the ceiling | - | - |

A larger n changes the power of the look and nothing else: not the estimand, not δ, not a margin, not a gate.
The cap makes a look more or less likely to open, never more likely to succeed.

- At the ceiling of 400 a first look can open while the C1 spread is at most 0.0728 and every other gating
  comparator's at most 0.0486 (0.0643 and 0.0429 for a second look). At a cap of 200 the limits are 0.0513 and
  0.0342; at 100, 0.036 and 0.0239.
- By the pre-data arithmetic (Plan 5.4; spreads that leave out the noise of the readings and are therefore lower
  bounds) the C1 spread is 0.033 to 0.0355, C3's 0.023 to 0.024 and W's 0.025: 85 to 98 for C1, 90 to 101 for C3
  and 109 for W, so n_M of about 110.
- A look of n per primary family has 2n + 150 instances. By the plan's cost guess (Plan 11: 8 to 13 CPU-hours for
  the 230 instances of n = 40, good to a factor of three either way) 40 CPU-hours buys a cap of about 270 to 400,
  and 110 would cost 13 to 21 CPU-hours. If the cost is three times the guess the cap is 40 to 110, at or below
  what the formula asks, and no look opens. The pilot decides; nothing here does.

## 9. Analysis

Paired differences per instance; instances are the only independent units. Bounds: the paired-t bound and the BCa
bootstrap bound (10,000 resamples of instances); **the verdict uses the more conservative** in each direction.
Rates from counts: ratio of sums, paired cluster bootstrap over instances. Exact counters are exact.

- Gain bounds at two-sided level a are one-sided bounds at a/2.
- The bootstrap seed is the first 8 bytes, big-endian, of SHA-256(look seed || 'bootstrap').
- "Unchanged" for not_exercised means M1 applied no revision in the instance.

Multiplicity: 0.05 for the programme's four confirmatory claims; 0.0125 for M1; 0.01 for its first look and
0.0025 for its single second look, never pooled. Inside a look every condition must hold (a conjunction), so each
is tested at its own level with no further correction; the gating comparators of H-M1 are likewise a conjunction.
H-S is tested only after H-M1 holds, at the look's level. The nine harm families are Holm-adjusted. **Every
open line spends its level** (the rule's alpha function counts open lines, not scored ones), whether its result
is reported, abandoned or void.

A second look is permitted only after a first look that was inconclusive or void.

Replication: after a "supported" look, one further look on a fresh draw with the same n, the same frozen
mechanism, rule and thresholds; the primary gains against the same gating comparators at two-sided 0.05 (lower
bound above 0 and estimate at least δ); every other condition as in the look. It cannot make a first verdict
"supported"; it can only confirm one or fail to. The replication's result line reads "supported" when it confirms
and "not_replicated" otherwise.

## 10. Verdicts, controls, exclusions

**One implementation:** `src/neuroscifi/acceptance/mcs/rule.py`, pinned by hash at the freeze. In its order:

- **void**: a control failed; the candidate's results are not read. Never reported as "unsupported".
- **harmful**: a zero-tolerance counter above 0; or a condition that names no comparator (a budget, an exact
  counter, a share) past its margin on the wrong side; or a condition against C1 past its margin on the wrong
  side, the gain included (its upper bound below 0).
- **not_exercised**: M1 applied no revision in at least 80 % of the B-mixed instances.
- **unsupported**: a useful gain is excluded (some gating gain's upper bound is below δ); or any condition
  against a comparator other than C1 fails on the wrong side: a gain against C3, P1, P2 or W with its upper bound
  below 0, or a non-inferiority loss such as HOM against C3 or I1 against A1 (a simpler or placebo arm does
  better; this is never "harmful"); or the candidate faulted. A
  candidate that crashes, breaks a budget or beats the oracle where the oracle is optimal is a candidate failure,
  never a void.
- **supported**: for each gating comparator (C1, C3, P2, W, and P1 when admissible) the lower bound of the gain is
  above 0 and the estimate is at least δ; **and** every condition of section 7 holds.
- **inconclusive**: none of the above.

"Supported" makes M1 eligible for the replication look. "Supported" and replicated makes it eligible for the
owner's decision, and nothing more. Every other verdict leaves it off.

**Order inside a look** (Plan 9.4): refusals; the completing line; the draw and its leak audit; the controls and
every non-candidate arm, twice; the checks on those arms, P1's admissibility among them; a ledger line `valid` or
`void`; only then the candidate and its ablations; the rule; the result line.

**Controls that must pass before the candidate is scored:** the pinned baseline's figures reproduce; the belief
arithmetic is identical in every state of Architecture 13 and an injected regression is caught; a planted gain of
2δ is detected; the oracle beats C1 and C3 on B-mixed with headroom of at least 2δ; a no-op arm and a
placebo-grid arm each differ from C1 by exactly 0; no non-candidate arm beats the oracle on stable scopes of
B-correct and B-homogeneous; no canary leaks and the cheater arms were caught at rehearsal; evidence digests are
equal across arms and the tuning ledger holds; the leak audit passes on the drawn set; the tree is the freeze
plus ledger lines.

**Exclusions.** No instance is excluded after scoring. An instance is invalid only for an arm-independent reason
found by the generator's own checks (leak audit, prefix property, digest mismatch across arms); it is then
replaced by the next instance of the same family drawn from the same seed, and counted. A comparator that fails
on an instance is rerun once and otherwise voids the look. Instances where M1 changed nothing are kept at a
difference of 0. No outlier is removed. No metric is redefined after a look; an arguable ground truth is counted
as generated.

## 11. The look protocol and the ledger

Sealed by construction (Architecture 16, part of this registration). No sealed set exists before its look; agents
and people may read every file at all times.

1. **Freeze** F: the mechanism, both parts of this file, the rule, the thresholds file, the generator and the
   drivers, committed. A full rehearsal on the public rehearsal seed of F has run to a result. F is pushed.
2. **Open line**, appended to `docs/quality/evidence/mcs_final_uses.jsonl` by
   `python -m neuroscifi.acceptance.mcs.seal open`, committed alone and **pushed before its round is published**.
   Fields, as the tool writes them: `event`, `look`, `mechanism`, `freeze_commit`, `repository`, `remote_url`,
   `branch`, `remote_head`, `preregistration`, `preregistration_sha256`, `generator` (path to SHA-256 for every
   file of the generator package at F), `numpy`, `chain_hash`, `round`, `round_at`, `at`, `margin_seconds`,
   `push_by`, `note`, `digest`. The round is R = ceil((t + 3600 - 1595431050) / 30) + 1 for a line written at Unix
   time t; round r is published at 1595431050 + (r - 1) × 30. The tool refuses a dirty tree, a preregistration
   that is not the one committed in F, a blank note, a look name already used, a look opened while another is
   still open, a margin other than 3,600 s (it is a constant, not an argument), a look name outside the list
   below, a ledger other than `docs/quality/evidence/mcs_final_uses.jsonl`, a remote whose hosting service gives
   no push record, and a freeze not shown on `origin` by `git ls-remote` (never by a local ref).
3. **Completing line** at look time (`seal complete`). Fields, as the tool writes them: `event`, `look`, `opens`,
   `round`, `round_at`, `randomness`, `signature`, `previous_signature`, `chain_hash`, `relays`, `witness`
   (`service`, `repository`, `ref`, `line_commit`, `activity_id`, `activity_type`, `before`, `after`,
   `timestamp`), `seed`, `numpy`, `at`, `digest`. **The tool refuses, before any seed is derived or anything is
   drawn**, unless all of these hold:
   - the hosting service's own repository activity record, read through its API, shows that a push brought a
     commit holding exactly this open line to the branch no later than 60 s before the committed round's time
     (`push_by`), and `git ls-remote` shows that commit still on the branch of `origin`;
   - two pinned relays operated by different organisations, `api.drand.sh` and `drand.cloudflare.com`, return
     the same round, randomness, signature and previous signature, and the randomness is the SHA-256 of the
     signature;
   - the running numpy is the version the open line recorded (the tool compares with the line; it does not read
     `pyproject.toml`), the tree is exactly the freeze, and the generator's files hash as the line says.

   Without any of them the tool refuses; the open line is then closed by an `abandon` line (fields: `event`,
   `look`, `opens`, `note`, `at`, `digest`) and spends its level. There is no unwitnessed look. The beacon's BLS
   signature is recorded so that any third party can verify it with a drand client; the tool itself does not
   verify the pairing (no pairing library is a dependency).
4. **Seed** = SHA-256 over five fields, each preceded by its length as 8 big-endian bytes: the domain
   `neuroscifi/mcs/seal/v1`, the freeze commit, the preregistration's SHA-256, the look's name, the round's
   randomness (`seal.derive_seed`). From it, through named sub-streams: each instance with its own ranges inside
   the meta-ranges of section 5, and its control material. The generator reaches a sealed draw only through
   `Domain.sealed(open_digest)`, which takes its seed from `seal.seed_of`, that is from the ledger's completing
   line, and from nowhere else; stream names are prefixed `sealed:` for a look and `public:` for a public split
   or a rehearsal, so the same bytes cannot give the same worlds in both. A public split's seed is the SHA-256
   of the fixed label `neuroscifi/mcs/worlds/<split>`.
5. **`valid` or `void` line**, written by the look tool after the controls and every non-candidate arm and before
   the candidate (it records P1's admissibility); then the candidate; then the **result line**: `opens`, `look`,
   `mechanism`, `mode` "propose", `verdict`, `decided_by`, every condition's estimate, bounds and margin, `n`,
   `alpha`, `pins`, `scope_of_claim`, `replicates` (a replication only), and the SHA-256 of the output. Every
   line carries its own `digest`.
6. **Verify**, afterwards, by a separate session or the owner on a fresh clone (`seal verify`; it writes nothing
   to the ledger): for every look, re-fetch the round from the two pinned relays and compare; ask the hosting
   service for the push record again; recompute every line's digest and the seed; re-check the preregistered
   name, the round arithmetic, the preregistration and the generator's hashes at the freeze. It prints "holds"
   or exactly what does not. Regenerating the drawn set and comparing its digest with the `valid` line is to be
   added (below). Its report is committed beside the result.

The preregistered look names, read by the tool from this block (no other name can be opened):

### Look names

```
M1-L1
M1-L2
M1-L1-R1
M1-L2-R1
```

`M1-L1` is the first look and `M1-L2` the second; a name ending in `-R1` is the replication of the look it
repeats.

**Not yet built, and required before the first look.** The seal's `open`, `complete`, `abandon` and `verify` exist
as described above. These do not: the look tool `final.py`, which writes the `valid` and `result` lines and
carries the word "not_replicated" for a replication's result (the verdict rule has no such word); the re-drawing
of the set inside `verify`, which today re-checks the round, the push record, the seed, the preregistration and
the generator's hashes but does not regenerate the set; and the statistics this plan names that `stats.py` lacks
(the Holm adjustment, the ratio-of-sums cluster bootstrap, the excess log loss). No look is opened until they are
in the freeze, with tests.

**What the seal trusts**, stated plainly: the hosting service's record of the push and its clock; the two relays
(and through them the drand network), since the tool does not verify the signature itself; and that the branch
is protected against force pushes and deletion. The tool cannot detect a force push or the deletion and
re-creation of the branch: it sees only that the line's commit is on the branch now and what the activity record
says. Branch protection is set by the owner on the hosting service (**needs the owner**). If the repository is
private, only those with access can check the push record; the owner is then the verifier.

Rules: one look per open line, and **every open line is a look that spends its level**, whether it is completed,
scored, reported or not. At most two looks at M1 and one replication of a supported look; a void look is one of
the two. An open line with no result within 7 days of its round is closed as abandoned and counts as
"unsupported". Nothing changes between the freeze and the look except ledger lines. After a look the drawn set is
public development material; a second look needs a new round and so a fresh draw, with the mechanism's files
unchanged.

## 12. Reporting commitments

- Every look is reported in full, whatever it shows, failures first. **Negative results are published as
  negative, void as void, abandoned as abandoned.** "Supported" is written only with every condition's figure,
  the cost, and the words "not yet replicated" until it is.
- **No mechanism is turned on by a look.** A look changes no setting. Promotion needs the supported line, the
  replication line and the owner's command; use needs the owner's setting as well.
- **Wording.** The mechanism is "per-scope selection of an observation-noise parameter by predictive score". It
  is called metaplastic only with that definition beside it. A positive result is stated in this form and no
  wider: "On synthetic belief-stream worlds of the committed family under its registered weights, driven through
  the real modules in mode `propose`, choosing each scope's reading error from its own prediction record
  predicted later readings better
  than the shipped constant, the best single global value, a per-scope plug-in with and without the same limits,
  and a wrong-scope control, by X nats per reading (interval), with alarms, recovery, owner questions and
  confident errors inside their margins. No effect on the owner's decisions was shown. Whether real individuals
  hold enough readings per scope for it to act is not known." When P1 did not gate, "with and without the same
  limits" becomes "under the same limits", and this sentence is added: "A plug-in without limits was not a gating
  comparator: it failed <conditions>; against it the difference was Y nats per reading (the cost of governance)."
  Never: "learns how to learn", "cognitive development", "self-improving".
- **What the owner is told about a scope without enough readings.** Wherever a scope's value is shown to the
  owner, a scope with too few readings is described in plain words, with the numbers from the table of
  Architecture 7.7. Proposed wording (**to be confirmed by the owner**): "Not enough readings yet to tune this
  one: NeuroSciFi uses its standard setting until it has seen more. (12 readings so far; a change is rarely
  suggested before about 20, and often needs a few hundred.)" The other two states and the line for a whole
  individual are in Architecture 7.14.
- The bounds of Architecture 7.7 are reported as what they are: bounds under the model, per named candidate. With
  a pool that disagrees with a scope, the share of such scopes moved wrongly is several times the no-pool rate;
  outside the model no bound holds. The measured shares are published.
- Every figure names its split, its n, its interval and "synthetic worlds through the real modules". Development,
  selection and confirmation figures are labelled as such and are never claims. The gap between the selection
  score and the sealed score is published for the candidate and for every searched baseline.
- What was not run or not met is said: no human-authored material (the owner's answer of 2026-11-30: not now;
  the directive's item is unmet); no live model; no GPU; no real device; no real individual's readings; each
  condition's projected power, and any that ended inconclusive for want of it.
- Any run outside the harness, any rule changed after the fact and any departure from this file is disclosed with
  the result.
- No claim is made of consciousness, general intelligence, accelerating or unbounded improvement.

## 13. What this file does not register

The source relation, re-testing, change sensitivity (M2) and the integrated system: each gets its own
pre-registration before its code. The instrument checks of the ledger and the registries are controls, not
hypotheses of gain (Plan 14). Mode `apply` (standing authorization) is outside this claim. An individual-level
variant of the sparse route (one shared value for an individual's sparse scopes, tested on their pooled later
readings) is future work and is not part of M1.

## Part 2

(To be appended and committed alone before any confirmation or sealed run: the chosen variant, pseudo-count, C3
value and blend factor with their evidence; n_M and n_S with the spreads they came from; each condition's
projected power; the cost pilot's timings and the cap on n computed from them; the caps on memory, storage and
CPU per run; the implementation choices fixed in the mechanism's commit; the hash of `mcs_thresholds.json`.)

## Implementation notes

(Appended later without changing a line above: the pinned baseline commit, each freeze commit, each look's ledger
lines.)

## Corrections

(None.)

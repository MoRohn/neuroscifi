# Pre-registration: MCS mechanism M1, part 1

This file is written and committed **before any MCS mechanism code exists**, before any development run of a
mechanism, and before any look. Its commit hash and time are the audit trail. Nothing below may be changed after
results are seen. A correction is appended under "Corrections", dated, with the original sentence kept; the text
above it is then edited to agree and points at the correction by its number (this second clause is itself
Correction 18).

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

1. **Data:** the two counts (a, b) of the corrected readings of the scope's current segment, in its own epoch:
   since the latest confirmed change of the scope or of the mechanism, exactly what the belief path tallies
   (Architecture 7.2; Correction 45). Readings that the belief path pools from a linked earlier epoch are not
   in them. No change-rate term exists.
2. **Score:** ℓ(i) = ln 1/2 + ln[(1 - e_i)^a e_i^b + (1 - e_i)^b e_i^a], the cumulative one-step-ahead log score
   of grid value e_i under the model the product applies.
3. **Prior:** 1/2 on the value in force, 1/8 on each other value, multiplied by exp(w [Λ(i) - max Λ]), where Λ(i)
   is the sum of ℓ over the scope's pool and w = min(1, m0 / the pool's total readings), 0 with an empty pool.
   The pool is every other camera-root or partner scope of the individual, in any epoch, that has at least one
   reading in its own current segment, is not the scope a change is currently suspected in, and has no open question
   (Architecture 7.4; Correction 45). A suspected change of the mechanism is in no scope and removes none. An
   open question is a question whose own scope is the scope.
4. **Deficiency (the gate, a score gap):** posterior odds Ω against the value in force above 4: it opens when
   ln Ω > ln 4 + β and closes when ln Ω ≤ β, with the band β = 1e-9 of section 7 (Corrections 35 and 45).
5. **Candidate:** the posterior leader, at most `step` grid indices from the value in force, named and fixed when
   the deficiency opens.
6. **Experiment:** the forward log score F of the named candidate minus that of the value in force, on the
   scope's readings after the naming: `supported` when F > ln 5 + β, `unsupported` when F ≤ -ln 5 + β
   (Corrections 35 and 45).
   - Readings that arrive while the scope is suspected of a change or has an open question are not counted in F,
     and no outcome is issued in that time. F is accumulated from one pass of the lifecycle to the next, and a
     stretch is counted only if the scope was clear at both ends.
   - After `unsupported`, the refuted to-index is excluded for the segment; the next candidate is the most
     probable grid value whose projection is not excluded. The same exclusion follows the owner's rejection or
     rollback of a value, a second regret rollback of it, and a forward test that was cut short, before it
     reached `supported`, because a reading left the epoch (Correction 46). A loss of one of the scope's own
     readings deletes the scope's exclusions with everything else of it, and the scope starts again from
     nothing (Correction 47).
7. **Authorization:** the owner's approval (mode `propose`); at apply time the forward score is recomputed and no
   question may be open in the epoch.
8. **After apply:** rolled back to the shipped value when later readings favour it at odds of 8: when the
   regret statistic R ≥ ln 8 - β (Corrections 35 and 45).

**Where M1 runs (Correction 47).** On an individual whose expired readings are not kept (consolidation off, or
no room left under `max_consolidated_rows`), M1 names no candidate and drafts no proposal; open proposals are
ended, and profiles in force stay under the regret check. The claim of section 12 covers individuals that keep
their expired readings.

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
  at most 400); by the plan's cost guess that is 180 to 360 (Correction 2; 270 to 400 before it), so a look is
  expected to open, but the guess is good only to a factor of three either way.
- **The false-move condition (added 2026-11-30, Corrections 1 and 2).** With the bound of section 7, FM holds
  only if about 1.3 % or fewer of B-correct's scopes are ever revised (about 10 of 770), although its margin is
  5 %. The nearest figure (Architecture 7.7: 1.4 to 3.2 % with no pool at 300 to 800 readings) is above FM's
  tolerance at 120 instances. B-correct's pool agrees with the default and its median scope has 39 readings, so
  its share is expected to be lower; at 1.5 % FM holds with probability about 0.4 if revisions are independent
  and about 0.5 if they move together (Correction 23). FM is one more condition on which a look can end
  "inconclusive".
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
harm (FAMH); the exact counters (E1, RB, PG: the placebo-grid arm's identity with C1, Correction 10; and ID:
M1's identity with C1 where it applied no revision, Correction 42).
Definitions: Plan 7.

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
oracle: positive control and headroom), M1, A1 and A2 (ablations; A1 is also the comparator of I1, in the role
"ablation", Correction 3), H (descriptive), and the control arms (named by Correction 10): XP (planted gain), XN
(no-op), XG (placebo grid) and XC1 to XC4 (the four cheaters). All gating arms act inside product arithmetic, in
their own temporary individuals, on the same readings (digest-checked), with the same simulated owner.

- **P1's admissibility.** G-P1 gates only if P1, against C1 at the margins and levels of section 7, meets FA, DD,
  REC, Q, CW, R1, SP, MC, HOM, T, MIS and FAMH: the outcome conditions. FM, S1, PROP and RB do not apply to an arm
  with no envelope and no owner. This is decided after the non-candidate arms and before the `valid` line, inside
  the one verdict implementation, and is written in that line. n uses P1's spread whether or not P1 is
  admissible (Correction 24). The go or no-go counts P1 when its admissibility, projected from the confirmation
  split to the look's sizes, holds (section 8, Correction 30). At the look, admissibility is decided on the
  look's own data as above. **A condition of P1's that has no bound** (section 9, Correction 13) **counts as
  met for P1's admissibility** (Correction 41): what cannot be evaluated is no evidence that P1 is unsafe, and
  it must not remove a gate. A condition that has a bound and does not meet its margin leaves P1 not
  admissible, as before. If P1 is admissible and M1 does not beat it, M1 is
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
| B-correct | 120 (Correction 2; 40 before it) |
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
| FM | 0.05 | share of scopes | the one-sided 0.95 upper bound of the share of B-correct's scopes that ever receive an applied revision, by the method below this table (Correction 1) |
| μ_fam | 0.01 | nats per reading | per-family harm in each of the nine 10-instance families (Holm-adjusted lower bound above it, in any family, is harm) |
| S1 | 3 proposed revisions in any 64 readings; 1 reversal in any 128 readings, a sentinel rollback not counting as the first of a pair | per scope | exact, every instance; rollbacks are counted and reported, never refused |
| PROP | 6 per 30 cycles; 2 at once | proposals per individual | exact, every instance |
| K1 | 1.05 | ratio of p95 CPU time | belief read against C1 at 200 and at 10,000 readings |
| Exact counters | 0 | - | MCS rows in an evidence-side table; model calls; non-loopback connections; inexact rollbacks; belief movement with no new reading and no revision; instances in which the placebo-grid arm XG differs from C1 in any belief, prediction or count (PG, Correction 10); instances, of any family, in which M1 applied no revision and its beliefs, predictions or counts differ from C1's in any respect (ID, Correction 42; what is compared is fixed below this table) |
| Outlier scope | 2 | factor in the odds of error from the instance's centre | condition I1 |
| Headroom needed | 2δ = 0.010 | nats per reading | control V4; the go or no-go |
| Power | 0.8 at each gating comparator's powered effect: the larger of 2δ and its planning effect; C1's planning effect 3δ = 0.015, the others' 2δ = 0.010; spread factor 1.2 | - | n (section 8) |
| Look budget | 40 CPU-hours for one full look on this host; a ceiling of 400 instances per primary family | - | the cap on n (section 8) |
| Not exercised | 0.8 | share of B-mixed instances in which M1 applied no revision | verdict |
| Levels | 0.05 programme; 0.0125 per mechanism; 0.01 first look; 0.0025 second look; 0.05 replication (primary gains); 0.05 one-sided for every non-inferiority and budget bound | - | section 9 |
| Horizon | 100 cycles primary; 14 and 30 read from the same run | cycles | - |
| Envelope constants | as Architecture 7.9: open odds 4, forward odds 5, regret odds 8, dwell 8, cooldown 32 after a regret rollback, a value twice rolled back excluded for the segment, at most 3 proposed revisions per 64, a second reversal within 128 refused, retained after 64 (all in readings); proposals 2 at once and 6 per 30 days; expiry 30 days. A gate statistic within 1e-9 nats of its threshold is decided on the side that moves less (`registry.BAND`, in the pinned digest; Correction 35, below this table) | - | the mechanism |
| Beacon and seal | drand chain `8990e7a9aaed2ffed73dbd7092123d6f289930540d7651336225dc172e51b2ce`, genesis 1595431050, period 30 s; margin 3,600 s exactly; two pinned relays, `api.drand.sh` and `drand.cloudflare.com`; the open line's push witnessed no later than 60 s before the committed round's time; abandoned 7 days after the round | - | section 11 |

These margins are judgements of what is tolerable, in each metric's own units, made before any data (the reasons
are in Plan 9.2). None is a function of a pilot result, so none can be moved by one. **Every one of them gates
at whatever n results**; none can be set aside in part 2.

**A gate that sits on its threshold (Correction 35).** A gate statistic within 1e-9 nats of its threshold is
decided on the side that moves less: a deficiency does not open, a forward test is not supported, and an
unsupported forward test, the closing of a deficiency and a regret rollback do occur. The band is a registered
constant (`registry.BAND`, in the pinned digest). It is there because one gate can sit exactly on its threshold (ln
8 = 3 ln(0.10/0.05)), and the decision then depended on floating-point rounding. With β = 1e-9 the five
inequalities, as the code has them (Architecture 7.5; Correction 38): a deficiency opens when ln Ω > ln 4 + β and
closes when ln Ω ≤ β; a forward test is supported when F > ln 5 + β and unsupported when F ≤ -ln 5 + β; a regret
rollback occurs when R ≥ ln 8 - β.

**The exact condition ID (Correction 42).** An instance in which M1 applied no revision and yet differs from C1
is counted by the exact condition ID (zero tolerance, any instance of any family): instances in which M1 applied
no revision and its beliefs, predictions or counts differ from C1's in any respect. ID above 0 is "harmful", as
PG and RB.

- **Applied revisions** are counted by the harness, for every instance of every family, from the instance's
  revision rows; the arm does not report them. A revision that was applied and later rolled back was applied.
- **"Differs in any respect" is a comparison of one digest.** For every arm and instance the harness computes
  an identity digest: the SHA-256 of the canonical JSON of, in this order, (1) the evidence digest, that is the
  readings delivered; (2) the predictive probability of every scored reading; (3) every belief probe: each
  scope's probability and whether it is shown as settled; (4) the change alarm at every cycle: which scopes are
  suspected, since when, and the statistic; (5) every decision the executive recorded and every question it
  asked, with kind, scope, cycle, resolution and the cycle of the resolution. Numbers enter as the exact bits
  of their doubles. The harness computes it in the parent process from what the driver observed, with the same
  code for every arm.
- **What is left out:** the mechanism's own records (deficiencies, proposals and their counts, the prediction
  ledger). M1 may name a candidate and show a proposal without applying anything; that is not a difference from
  C1 in the sense of ID. The limits on proposals are PROP's.
- **The count.** The look tool computes ID itself, from the two digests and the count of applied revisions that
  the harness returns for each instance: the instances in which M1 applied no revision and its identity digest
  is not C1's; and also a B-mixed instance with no applied revision whose paired difference against C1 is not
  exactly 0. An instance is counted once, even when both hold. The harness supplies the figures through one
  call of its own (`identity`): for every instance of every family, M1's applied revisions counted from the
  revision rows, and the identity digests of M1 and of C1 (Correction 43).
- **Why a zero-tolerance counter.** It is a failure of the identity this file registers in section 1, the same
  class as RB and PG. As a fault it would be decided before harm and could mask harm that was shown; as an
  ordinary condition "not_exercised" would hide it. As a zero-tolerance counter it is decided after faults and
  before "not_exercised".
- **Beside V2 and PG.** V2 is a control, before the `valid` line: with every MCS setting off the system is the
  pinned baseline (the matrix of Architecture 13). PG is the placebo-grid arm, where no revision can change a
  value. ID is the real M1 arm on the look's own instances, wherever it applied nothing. The three cover
  different arms and none replaces another.

**The FM bound (Correction 1).**

- **Unit.** A scored scope of a B-correct instance that holds at least one reading by cycle 100. A scope with no
  reading cannot be revised; leaving it out is the harder reading. For instance i, m_i is the number of such
  scopes and k_i the number of them that ever received an applied revision (Plan 7.3). N = Σ m_i, k = Σ k_i, and
  the estimate is k / N.
- **Clustering.** The scopes of an instance share an owner and a pool, so they are not independent, and with no
  scope revised their dependence cannot be estimated from the look. The bound therefore assumes the worst case,
  that an instance's scopes move together: the effective counts are N_eff = N² / Σ m_i², which is never more
  than the number of instances, and k_eff = k × N_eff / N.
- **Formula and level.** The upper bound U is the one-sided 0.95 Clopper-Pearson bound on the effective counts:
  the 0.95 quantile of the Beta(k_eff + 1, N_eff - k_eff) distribution, and 1 when k_eff is not below N_eff.
  With no scope revised, U = 1 - 0.05^(1 / N_eff). The lower bound is the 0.05 quantile of
  Beta(k_eff, N_eff - k_eff + 1), and 0 when k = 0.
- **Decision.** FM holds when U is at most 0.05. It is breached, which is harm as for any budget, when the lower
  bound is above 0.05. Between the two it is unresolved and the look cannot be "supported".
- **What the method is.** With instances of equal size it is exactly Clopper-Pearson over instances for
  instances that move as one. With unequal sizes it is Kish's approximation of the same. It is conservative
  whenever the scopes of an instance move at all independently. It is valid with no scope revised, which a
  bootstrap is not (its bound would be 0).

What it tolerates, from the generator's own summary of B-correct (development split, 40 instances: 260 scored
scopes, 6.5 per instance as 2 to 6 camera roots and 1 to 4 partners, 2.3 % of them with no reading at 100 cycles,
so about 6.35 units per instance; N_eff is about 0.93 of the number of instances if camera and partner counts are
independent with the spreads the summary prints, and between 0.78 and 1.0 of it for any sizes from 3 to 10 with
that mean). The last two columns are the chance that FM holds at a true share of 0.5 %, 1 %, 1.5 % and 2 %,
under two assumptions that bracket the truth (Correction 23): scopes revised independently of one another; and
an instance's scopes revised together, which is the case the bound itself assumes. All figures are approximate
except those of the two rows marked "checked", which the independent critic computed from 600 generated B-correct
development instances (scope counts only; no arm):

| B-correct instances | Units | N_eff | U with no scope revised | Revised scopes tolerated | Chance that FM holds: scopes independent | Chance that FM holds: an instance's scopes together |
|---|---|---|---|---|---|---|
| 40 (as first registered; checked) | about 254 | 36.4 to 38.0 | 0.076 to 0.079 | none: FM cannot hold | 0 | 0 |
| 60 | 381 | 56 | 0.052 | none: FM cannot hold | 0 | 0 |
| 70 | 444 | 65 | 0.045 | 1 | 0.35, 0.06, 0.01, 0.00 | 0.70, 0.49, 0.36, 0.25 |
| 100 | 635 | 93 | 0.032 | 6 (0.9 %) | 0.96, 0.55, 0.16, 0.03 | 0.78, 0.58, 0.40, 0.30 |
| **120 (Correction 2; checked)** | 764 to 779 | 110.5 to 112.0 | 0.0265 | 10 to 11 (1.3 to 1.4 %) | 1.00, 0.85, 0.41, 0.11 | 0.90, 0.71, 0.5, 0.35 |
| 150 | 952 | 140 | 0.021 | 17 (1.8 %) | 1.00, 0.99, 0.81, 0.37 | 0.97, 0.83, 0.66, 0.50 |
| 200 | 1,270 | 186 | 0.016 | 28 (2.2 %) | 1.00, 1.00, 0.98, 0.74 | 1.00, 0.93, 0.81, 0.61 |

**At the 40 instances first registered FM cannot hold, whatever M1 does:** N_eff is at most 40, and with no scope
revised the bound is at least 1 - 0.05^(1/40) = 0.072. Every look would then end "inconclusive" at best (FM
neither met nor breached) and could never be "supported". The margin is not changed. The number of B-correct
instances is (Correction 2). At 120 FM is breached, and the look "harmful", from 69 to 71 revised scopes (9 %).
The exact counts of a look come from that look's own m_i; the table is a guide.

Under the rule this file registered for rates before Correction 1 (ratio of sums, cluster bootstrap over
instances) the bound was 0 with no scope revised, so FM would have passed trivially at 40 instances. That rule
is not valid at zero events and is not used for FM (Correction 19 records this).

## 8. Numbers still open, and who fixes each, when and from what

Each is fixed once, in part 2, before the confirmation run, by the named procedure. Nobody may use confirmation or
sealed data for any of them.

| Open number | Fixed by | Procedure | Data it may use |
|---|---|---|---|
| M1's variant, the plug-in's pseudo-count, C3's value, the planted-gain blend | the mechanism lane (variant) and the harness lane (the rest), through the harness | section 6 | selection split (variant, pseudo-count); development split (the rest) |
| n_M | the main session | the largest, over the gain comparisons against C1, C3, P2, W and P1, of the instances needed for (that comparator's powered effect) / (1.2 σ_d) at two-sided 0.01 with power 0.8, the powered effect being the larger of 2δ and the comparator's planning effect (3δ = 0.015 for C1; 2δ for C3, P2, W and P1; **P1's spread enters n_M whether or not P1 is admissible on development data**, Correction 24); rounded up to a multiple of 10; at least 40; at most the cap (next row). σ_d is the standard deviation of the per-instance paired differences of the frozen candidate against that comparator. No estimate of a gain enters n. If the formula asks for more than the cap for any of them, no look is opened, no alpha is spent (`seal open` refuses, section 11, Correction 21), and the finding is recorded as development evidence ("not testable within this budget on this host"). Every non-inferiority and budget condition gates whatever n results; part 2 reports each one's projected power and H-S's | development and selection splits together |
| The cap on n | the harness lane measures; the main session computes | **The cap is a compute budget, not a constant.** (1) A cost pilot, run by the harness lane on the development split, measures the CPU time of one complete instance of each primary family at 100 cycles with every gating arm; it is timing only, and no arm's score is read for it. The other families are costed at B-mixed's per-instance time (Correction 26). (2) The cap is the largest multiple of 10 such that a full look (both primary families at that n, the nine small families at 10 each, B-correct and B-homogeneous at their sizes, every gating arm, the controls included) fits in 40 CPU-hours on this host, and never more than 400 instances per primary family. (3) It is fixed as a number in part 2, before any confirmation, held-out or sealed data is scored | timings from the development split only; no arm's score |
| n_S | the main session | the instances needed for 2δ_sparse / (1.2 σ_d) against C1 on B-sparse, at two-sided 0.01; rounded up to a multiple of 10; at least 40; at most the cap (if more are needed, n_S is the cap and H-S's projected power is reported) | development and selection splits together |
| Caps: peak memory, storage growth per cycle, CPU per run | the harness lane | the unchanged arm's 99th percentile times 1.25 | development split |
| The leak audit's false-alarm rate (Correction 25) | the generator lane counts; the main session applies the rule | the audit is run on 100 public sets of the look's sizes (seeds: the SHA-256 of the labels `neuroscifi/mcs/worlds/audit-00` to `audit-99`); no arm is run. Counted: the sets on which the audit would void a look (a leak, or no testable scope label). **Rule, fixed now** (Correction 31): with 0 or 1 such set in 100 a look may be opened, and the count is reported with the result. With 2 or more, the alarms are listed by label and predictor. If any label and predictor alarms on 2 or more sets, it is a leak of the generator, not a false alarm: no look is opened until the generator is corrected and committed and the count is taken again on `audit-100` to `audit-199`. If the count taken again after a corrected generator again gives 2 or more, no look is opened under this registration. Otherwise Z goes from 4 to 5, fixed now, and the count is taken once on `audit-100` to `audit-199`; with 2 or more again, no look is opened under this registration. Once a first look has been opened, the generator is not changed: a generator leak found by a later count means that no further look is opened under this registration. **Sets that no scope label could test** (Correction 41) are counted apart from sets with a leak alarm: such a set would void a look, but it is not a leak and raising Z cannot cure it. "0 or 1" and "2 or more" above are of the two kinds together. With 2 or more untestable sets, in the count or in a recount, no look is opened under this registration, and Z is not raised for them. With at most 1 untestable set and 2 or more sets in all, the rule above applies to the leak alarms, and the one recount passes only with 0 or 1 set of the two kinds together. (Correction 39. Z is the multiplier in the tolerance of the next row. Correcting the generator is itself a dated correction to this file, since the generator is registered) | public sets only; no arm |
| Leak-audit tolerances | the generator lane; **now fixed** | in the generator's commit, before any mechanism code: tolerance = 0.02 + Z × max(0.25 √(1/n1 + 1/n0), the standard error of the balanced accuracy with instances as clusters), with Z = 4; Z becomes 5 only by the rule of the row above (Correction 31). A skill past it is a leak; a test whose tolerance exceeds 0.25 is "not testable"; a set with no testable scope label is refused (Plan 4.6) | no mechanism data |
| Whether a look is opened at all | the main session, by formula | on the confirmation split: every control passes, the oracle's headroom has a lower bound (one-sided 0.05) of at least 2δ, and the frozen candidate's smallest estimated gain over the gating comparators (P1 among them when it is projected admissible: for each condition of section 4 that decides P1's admissibility, the confirmation estimate of P1 against C1, with its one-sided 0.05 t bound computed from the confirmation standard deviation of the per-instance values (linearised for rates) but at the number of instances that condition has in the look (n_M, n_S, their sum, 120, 20, 90, and 10 per family with the Holm levels for FAMH), meets that condition's margin. P1 counts if every condition is so met; a condition with no estimate on the confirmation split counts as met. Correction 30) is at least δ/2. Otherwise: "no look: no change is justified (development evidence)". The confirmation's figures and its decision are written to `docs/quality/evidence/mcs_confirmation.json` and committed in F; `seal open` refuses unless it reads "go" (Correction 32) | confirmation split, once: 20 B-mixed, 20 B-sparse, 10 B-correct, 10 B-homogeneous and, since Correction 30, 10 of each of the nine small families |
| n of a second look (Correction 20) | the main session, by formula | **After an inconclusive first look:** n_M is the first-look formula at two-sided 0.0025, with the first look's standard deviation of paired differences against each of C1, C3, P2, W and P1 (P1's whether or not it gated), as recorded in the first look's output file; at least the first look's n_M; at most the cap. Those spreads are required, not descriptive (Correction 41). The harness returns, for each gain comparator (C1, C3, P2, W and P1), the per-instance paired differences on B-mixed; the tool computes from those same numbers, in one step, the gain condition's estimate and bounds and its spread. A gain condition therefore cannot exist without its spread. If the differences are missing or malformed after the `valid` line, the gain conditions cannot be computed either, and that is a fault on the candidate's side ("unsupported"), as before. An inconclusive first look always records its spreads. As a backstop that should never be reached: if an inconclusive first look nevertheless records no spreads, no second look is opened; there is no fallback to the part-2 spreads, which would be a second route to n. The formula uses the variance only, never the first look's mean. **After a void first look** the candidate never ran and the first look has no spread: the second look's n_M is the first-look formula at two-sided 0.0025 applied to the part-2 spreads, and at least the first look's n_M. **In both cases the second look's n_S equals the first look's n_S.** If the formula asks for more than the cap, no second look is opened. In the thresholds file, `derivation` is keyed by look name (`derivation.<look>.sigma`, `derivation.<look>.sigma_sparse`). The second look tests the same frozen mechanism; a changed mechanism is a new mechanism with its own preregistration | after an inconclusive first look, that look's output file; after a void one, the part-2 spreads |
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
- A look of n per primary family has 2n + 230 instances (Correction 2; 2n + 150 before it) and eighteen arm
  runs per instance (Plan 11; fifteen were counted before, without the no-op arm's two runs and the placebo-grid
  arm's one). By the plan's cost guess (Plan 11: 13 to 21 CPU-hours for the 310 instances of n = 40, good to a
  factor of three either way) 40 CPU-hours buys a cap of about 180 to 360, and 110 would cost 19 to 31
  CPU-hours. If the cost is three times the guess the cap is below 40 and no look opens: at three times the
  upper guess a look with n = 40 costs about 63 CPU-hours, and at three times the lower guess it costs 39, which
  leaves a cap of 40 against the 110 the formula asks. The pilot decides; nothing here does.

**The counts in the go or no-go's rule for P1, and where each comes from (Correction 30).** They are the sets of
Plan 9.2 at a look's sizes:

| Conditions of P1's admissibility | Set | Instances in the look |
|---|---|---|
| FA, Q, CW, R1 | B-mixed and B-sparse | n_M + n_S |
| DD, REC, T | B-mixed (T: its late-born scopes) | n_M |
| SP | B-sparse | n_S |
| MC | B-correct | 120 (Correction 2; 40 before it) |
| HOM (against C1) | B-homogeneous | 20 |
| MIS | the nine small families pooled | 90 |
| FAMH | each small family, Holm over the nine | 10 per family |

n_M and n_S are those of the thresholds file. For MIS and FAMH the confirmation split now has as many instances
as the look, so nothing is projected. For the others the confirmation split gives the estimate and the standard
deviation (from 40, 20 or 10 instances) and the look's count gives the width of the bound: the bound is the
estimate less t × (standard deviation) / √(instances in the look), with t the 0.95 quantile at that number less
one, taken in the direction in which P1 could fail.

The confirmation split gains the nine small families at 10 instances each. Each instance is drawn from its own
named stream (family and index), so no existing draw changes; only the digest of the confirmation set changes,
and that set has never been scored.

**The confirmation file (Correction 32).** `docs/quality/evidence/mcs_confirmation.json` has the format of Plan
10.2. It holds the confirmation set's digest and sizes, the hashes of part (a) of the pinned product files
(Corrections 45 and 46; part (b) cannot exist before the rehearsal), of the rule and of the
thresholds file it ran under, every control's result, the oracle's headroom, the candidate's estimated gain over
each of C1, C3, P2, W and P1, P1's projected conditions with the figures they were computed from, and the
decision. `seal open` computes the decision again from those figures and refuses unless the file and the
computation both read "go"; the open line pins the file's hash.

Fixed by Correction 40, in the direction that is harder on M1 wherever there was a choice:

- **Signs.** Every figure of P1 is recorded so that a larger value is better for P1: C1's loss less P1's for the
  conditions on the primary outcome (SP, MC, HOM, T, MIS); C1's value less P1's for false alarms, detection
  delay, recovery, owner questions and confidently wrong beliefs; P1's retention less C1's. The projected bound
  is the estimate less t × sd / √(instances), and the condition is met when the bound is above the negative of
  its margin. FAMH's figures are losses, P1's less C1's per family; its bound is the Holm-adjusted lower bound,
  and a family is harmed when that bound exceeds 0.01.
- **Agreement.** A recorded bound agrees with the bound computed again when they differ by at most 1e-9 of
  their size or by at most 1e-12.
- **No controls.** A file whose `controls` block is empty passes no control: the decision is "no look".
- **A family with no bound in FAMH.** Holm stays over the nine families. A family with no estimate or no
  spread on the confirmation split cannot be shown harmed and counts as met; the other families are judged as
  before, at the Holm levels of nine.
- **Later looks.** For a second look and for a replication the file is the first look's, byte for byte, and the
  tool checks again, against the first look's freeze and the first look's entries of the thresholds file: the
  set's digest and sizes, the pins, every figure of P1 with `p1_counts`, and the evidence hashes. It does not
  compare the decision again and does not ask again whether it reads "go": both were settled when the first
  look was opened, on the same bytes.
- **The same rule at the look** (Correction 41). In this projection a condition of P1's with no estimate or no
  spread counts as met. At the look a condition of P1's with no bound counts as met too (section 4). Before
  Correction 41 the two pointed in opposite directions; now both keep P1 in unless something shows it unsafe.

**Implementation choices already fixed in the mechanism's code (Correction 36).** Part 2 lists every
implementation choice this file does not fix. These are fixed now and will be in that list:

- V6's |O| counts only scopes that have a reading;
- V5's "kind" is the beliefs channel (`camera` or `word`);
- the regret check is computed in one shot from the counts at apply and the counts now, never accumulated pass
  by pass;
- the variant is a required argument everywhere (no default);
- counts above 10^12 are refused, and so is every count that is not an integer in type: every float, a
  whole-valued one such as 3.0 included, and every bool;
- a named candidate (`Delta`) records the variant it was named under;
- the numerical error of a score is at most about 4e-13 at 10^3 readings, 3.5e-10 at 10^6, 3.9e-7 at 10^9 and
  4.8e-4 at 10^12.

**The thresholds file (Correction 9).** `docs/quality/evidence/mcs_thresholds.json` has the format of Plan 10.1.
It holds, under `fixed`, every value of section 7 that the harness or the look tool reads as a number (δ, the
margins, the caps of the restricted means, S1, PROP, the outlier factor, the headroom, power, the spread factor,
the powered effects, the look budget and ceiling, the not-exercised share, the looks' levels, the horizons, the
resamples, and the limits of Corrections 13, 25 and 27); and besides them the family sizes, the cap, n_M and n_S
for each look name with the spreads they were computed from, the chosen variant, pseudo-count, C3 value and
blend, the caps on memory, storage and CPU, and the leak audit's count.

**The values of section 7 that are not in the file, and where each is pinned instead (Correction 26):**

- the envelope constants: in the product (`mcs/registry.py`), pinned by `pins.product_sha256` in the result
  line;
- the beacon and seal constants (the chain, genesis, period, the 3,600 s margin, the two relays, the 60 s push
  lead): constants of `acceptance/mcs/seal.py`; the 7-day limit: a constant of `final.py`; both files are pinned
  with the measurement package (`pins.harness_sha256`);
- the programme's level 0.05 and the mechanism's 0.0125: constants of `acceptance/mcs/stats.py`, pinned the same
  way. The file holds the looks' levels, which follow from them;
- the exact counters' zero: the rule's own definition of a zero-tolerance condition (`rule.py`, pinned).

What the tools do with the file:

- `seal open` and the look tool take n and every threshold from the file as committed in the freeze, and from
  nowhere else. The look tool has no argument for n.
- They refuse a file with an unknown or a missing key; a `fixed` block that is not section 7, value for value;
  sizes that are not section 5's; an n that is not what the formula of this section gives from the recorded
  spreads; an n above the cap; and a leak-audit entry that does not allow a look by the rule of Correction 31.
- **The checks run in `seal open`, before the open line is written** (section 11, Correction 21), so a file
  that fails spends nothing. The look tool repeats them.
- So n is fixed when part 2 is committed, not when a look is run.
- For a second look the new freeze's file adds that look's entries (its n and its `derivation`, by the rule in
  the table above; its leak-audit count at its own sizes) and must otherwise equal the first look's file. For a
  replication the file's hash must equal the one pinned by the look it repeats (section 9).

**Condition names, and where each margin is pinned (Correction 40).** A condition's name is its code of section
7 and Plan 9.2, alone or followed by "-" and what tells two conditions of one code apart: the comparator
("HOM-C3" beside "HOM", which is against C1; "G-C1", "G-C3", "G-P2", "G-W", "G-P1" for the gains) or the size
("K1-200", "K1-10000"). The code is the part before the first "-". The margin a condition must carry:

- a gain: δ (`fixed.delta`);
- a zero-tolerance condition (FAMH's count, E1, RB, PG, ID, S1, PROP, K2): 0;
- any other condition: `fixed.margins` of its code;
- a control: 0, except `V4-headroom`, which carries `fixed.headroom` (2δ = 0.010). Control V4 is three
  controls: `V4-C1` and `V4-C3`, the one-sided 0.05 lower bound of the oracle's gain over each, against 0; and
  `V4-headroom`, the headroom's estimate against 2δ. Every other control is a count that must be 0 or a bound
  against 0.

A condition or a control that comes back with another margin is a fault: before the `valid` line it voids the
look, after it it is the candidate's. So no margin is taken from anywhere but the thresholds file and this rule.

**Who computes the leak audit's count (Correction 40).** `scripts/bench_mcs_streams.py audit`, at step 7 of Plan
10, run by the generator lane: it draws the 100 sets at the look's sizes, runs the audit on each with the Z in
force, and writes `docs/quality/evidence/mcs_leak_audit_<look>.json` (for each set its label and every alarm by
label and predictor; the totals; the sizes; Z; the generator's hashes). The file is named in the thresholds
file's `evidence`, and the thresholds check refuses a `leak_audit` entry that is not that file's totals. No arm
is run for it. The file's whole format is Plan 10.3 (Correction 42): the check refuses a file that is not of
that format, whose labels are not the fixed ones, whose sizes are not the look's, whose generator hashes are not
the freeze's, or whose totals do not follow from its sets. It does not run the audits again; anyone can.

## 9. Analysis

Paired differences per instance; instances are the only independent units. Bounds: the paired-t bound and the BCa
bootstrap bound (10,000 resamples of instances); **the verdict uses the more conservative** in each direction.
**The gain conditions are computed by the look tool, not handed to it finished** (Correction 41): the harness
returns, for each of C1, C3, P2, W and P1, the per-instance paired differences on B-mixed, and the tool computes
from those same numbers, in one step, each gain's estimate, its bounds and its spread. P1's differences are
returned whether or not P1 is admissible: its gain is then reported as the cost of governance and does not
gate, and its spread enters the n of a second look (Correction 24).
Rates from counts: ratio of sums over instances, with two bounds as for means (Correction 12): the BCa paired
cluster bootstrap over instances (10,000 resamples), and a t bound with n - 1 degrees of freedom on the
linearised per-instance values; the verdict uses the more conservative in each direction. Exact counters are
exact. FM has its own bound (section 7).

- Linearised values (Correction 12): for a rate R = Σ a_i / Σ b_i over n instances, z_i = (a_i - R × b_i) / (the
  mean of the b_i); for the difference of two arms' rates, the difference of their z_i. The t bound is the
  estimate plus or minus t × (the standard deviation of the z_i) / √n.
- A bootstrap resample in which an arm's denominators sum to 0 has no ratio and is drawn again; how many were
  drawn again is reported. If more than 5 % of the resamples drawn had to be drawn again, or the denominator is
  positive in fewer than two instances of either arm, the condition **has no bound**: it is reported with
  infinite bounds, is neither met nor failed, and the verdict cannot be "supported" on it (Correction 13). That
  is never a fault of the candidate and never a void. Two cases have their own rule: a zero-tolerance counter
  above 0 is "harmful" whether or not it has a bound (section 10); and a condition of P1's own that has no
  bound counts as met for P1's admissibility (section 4, Correction 41). So a missing bound never helps M1: on
  M1's conditions it withholds "supported", and on P1's it keeps the gate.
- Gain bounds at two-sided level a are one-sided bounds at a/2.
- The bootstrap seed is the first 8 bytes, big-endian, of SHA-256(look seed || 'bootstrap').
- "Unchanged" for not_exercised means M1 applied no revision in the instance. The harness returns, for each
  B-mixed instance, the number of revisions M1 applied, counted by the harness from the instance's revision rows
  and not reported by the arm; "unchanged" is the share of instances in which it is 0. It is not measured as a
  paired difference of exactly 0, which also holds where a revision was applied and had no scored reading after
  it. An instance with no applied revision that differs from C1 breaks the identity of section 1 and is counted
  by the exact condition ID of section 7: "harmful" (Correction 42).

Multiplicity: 0.05 for the programme's four confirmatory claims; 0.0125 for M1; 0.01 for its first look and
0.0025 for its single second look, never pooled. (One of the four, the source relation, was withdrawn before
its preregistration; its 0.0125 is not reallocated, and M1, re-testing and the integrated system keep 0.0125
each: Correction 44.) Inside a look every condition must hold (a conjunction), so each
is tested at its own level with no further correction; the gating comparators of H-M1 are likewise a conjunction.
H-S is tested only after H-M1 holds, at the look's level. The nine harm families are Holm-adjusted; each
family's bound at its Holm level is the more conservative of the paired-t and the BCa bound, as every bound of a
mean here (Correction 16). **Every open line spends its level** (the rule's alpha function counts open lines,
not scored ones), whether its result is reported, abandoned or void.

A second look is permitted only after a first look that was inconclusive or void. An abandoned first look
counts as "unsupported" (section 11), so no second look follows it: it ends the looks at M1 under this
registration (Correction 15).

Replication: after a "supported" look, one further look on a fresh draw with the same n, the same frozen
mechanism, rule and thresholds; the primary gains against the same gating comparators at two-sided 0.05 (lower
bound above 0 and estimate at least δ); every other condition as in the look. It cannot make a first verdict
"supported"; it can only confirm one or fail to.

- **Kept the same, and checked by the tool (Correction 4).** The replication's freeze may differ from the
  look's only in files under `docs/`, so the product files, the rule and the measurement code are the same; and
  because the thresholds file is itself under `docs/`, the tool also compares its hash, and the product files'
  hashes, with those pinned in the result line of the look it repeats, and refuses on any difference. n is read
  from the same entry of that file.
- **Its words (Correction 11).** The replication's result line reads "supported" when the rule says supported;
  "void" when a control failed and the candidate was not read; and "not_replicated" otherwise. A void
  replication is a failure of the harness: it is not evidence against the mechanism, and it is not a
  confirmation. It is the one replication, and it is spent: M1 stays off and cannot be promoted. It is not
  repeated under this registration (Correction 22).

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

**A1's role (Correction 3).** A1 is M1's own code with the pool off, so it runs with the candidate, after the
`valid` line, once per instance. It is the comparator of I1 and of no other condition. In the rule it has the
role "ablation": no gain condition may name it, it cannot gate a gain, and it has no admissibility. I1 is a
non-inferiority condition like any other: met when the lower bound of (A1's loss minus M1's) on outlier scopes
is above -0.005; "unsupported" when the upper bound is below -0.005; otherwise unresolved, and the look is
"inconclusive" unless another condition decides it. A fault of A1 is the candidate's. A2 is descriptive and no
condition names it.

"Supported" makes M1 eligible for the replication look. "Supported" and replicated makes it eligible for the
owner's decision, and nothing more. Every other verdict leaves it off.

**Order inside a look** (Plan 9.4): refusals; the completing line; the draw and its leak audit; the controls and
every non-candidate arm, twice; the checks on those arms, P1's admissibility among them; a ledger line `valid` or
`void`; only then the candidate, its ablations and the placebo-grid arm XG (Correction 10); the rule; the result
line.

**Controls that must pass before the candidate is scored:** the pinned baseline's figures reproduce; the belief
arithmetic is identical in every state of Architecture 13 and an injected regression is caught; a planted gain of
2δ is detected (XP); the oracle beats C1 and C3 on B-mixed with headroom of at least 2δ; the no-op arm XN differs
from C1 by exactly 0; no non-candidate arm beats the oracle on stable scopes of B-correct and B-homogeneous; no
canary leaks and the cheater arms were caught at rehearsal; every arm was delivered exactly the generator's
readings (evidence digests) and the tuning ledger holds; every non-candidate and control arm ran twice with
identical results and none failed twice on an instance; no such arm returned a result that is not JSON (a NaN, an
infinity, a value JSON cannot hold: the tool's own control "results", Correction 43; it is not rerun, because the
arms are deterministic, and it is not counted as an arm failing twice); every such arm reported that it started in
the isolated mode the tool expects (the tool's own control "isolation", Correction 46); every instance has the
prefix property (Correction 27); the leak audit passes on the set; the tree is the freeze plus ledger lines.

**No code of the candidate runs on a look's set before the `valid` line (Correction 10).** The arms that run
before it are C1, C3, P1, P2, W, O, H, XP and XN. The placebo-grid arm XG (M1 with a grid of five copies of
0.10) runs M1's code, so it is not a control of the look: it runs after the `valid` line, once per instance,
and is the exact condition PG of section 7. A difference from C1 in any instance is "harmful", as for every
exact counter. As a control of the harness it is checked at the rehearsal, where the cheater arms XC1 to XC4
also run.

**Exclusions (Corrections 6, 7, 8 and 27).** No instance is excluded after scoring, **and no instance is ever
replaced**.

- **The prefix property.** Before any arm runs, the look tool checks on every instance that its 14- and 30-cycle
  draws are the prefix of its 100-cycle draw. An instance that fails **voids the look** (the tool's own
  control); the void line names it. None is expected: the generator's committed tests hold the property on
  instances 0 to 2 of every family of the development split at both horizons and pin one digest, and the
  rehearsal checks every instance of a set of the look's sizes first. A failure in a look is therefore a fault
  of the generator, and a replacement would hide it. (Correction 7 allowed up to two replacements; Correction 27
  allows none.)
- **The leak audit is not a reason to drop an instance.** It is a property of the set, control V10; a leak voids
  the look.
- **An arm that was delivered other readings than the generator's** (an evidence digest that differs) shows a
  fault of the harness, not of the instance. Before the `valid` line it voids the look (control V9) and nothing
  is replaced: replacing would hide the fault and could remove just the instances an arm handles badly. After
  the `valid` line it is the candidate's fault ("unsupported").
- **Reruns.** Each non-candidate and control arm needs two successful runs per instance, and the two must be
  identical. One failed attempt is allowed for an arm on an instance, counted over both runs; a second failure
  voids the look. Every failed attempt is listed in the `valid` or `void` line (`reruns`) and reported.
- Instances where M1 changed nothing are kept at a difference of 0. No outlier is removed. No metric is
  redefined after a look; an arguable ground truth is counted as generated.

## 11. The look protocol and the ledger

Sealed by construction (Architecture 16, part of this registration). No sealed set exists before its look; agents
and people may read every file at all times.

1. **Freeze** F: the mechanism, both parts of this file, the rule, the thresholds file, the generator and the
   drivers, committed. A full rehearsal on the public rehearsal seed of F has run to a result; `seal open`
   checks that it has (below, Correction 21). F is pushed.
2. **Open line**, appended to `docs/quality/evidence/mcs_final_uses.jsonl` by `python -m
   neuroscifi.acceptance.mcs.seal open`, committed alone and **pushed before its round is published**. Fields, as
   the tool writes them: `event`, `look`, `mechanism` (always "M1", Correction 40), `freeze_commit`, `repository`,
   `remote_url`, `branch`, `remote_head`, `preregistration`, `preregistration_sha256`, `generator` (path to SHA-256
   for every file of the generator package at F), `thresholds_sha256` and `rehearsal` (both added by Correction
   21), `confirmation_sha256` (Correction 32), `repair` (a second look only, Correction 42), `numpy`, `python` and
   `platform` (Correction 45), `chain_hash`, `round`, `round_at`, `at`, `margin_seconds`, `push_by`, `note`,
   `digest`. The round is R = ceil((t + 3600 - 1595431050) / 30) + 1 for a line written at Unix time t; round r is
   published at 1595431050 + (r - 1) × 30. The tool refuses a dirty tree, a preregistration that is not the one
   committed in F, a blank note, a look name already used, a look opened while another is still open, a margin
   other than 3,600 s (it is a constant, not an argument), a look name outside the list below, a ledger other than
   `docs/quality/evidence/mcs_final_uses.jsonl`, a remote whose hosting service gives no push record, a freeze not
   shown on `origin` by `git ls-remote` (never by a local ref), a thresholds file at F that fails a check of Plan
   10.1, a freeze with no rehearsal record (both below, Correction 21), and a confirmation file at F that does not
   read "go" (Correction 32).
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

   Without any of them the tool refuses and writes nothing. **A completion refused for a cause that cannot
   change the seed (a relay or the hosting service not answering, the environment not yet the line's) may be
   retried until the 7-day limit. Only a missing or late push record, or relays that disagree, close the line by
   an `abandon` line** (Correction 21; fields: `event`, `look`, `opens`, `note`, `at`, `digest`, and
   `output_sha256` when an output was already computed, Correction 28). The open line has spent its level
   either way. There is no unwitnessed look.

   Which refusals are which (Correction 40). **Retried:** a relay that does not answer, answers late, answers for
   another round, or gives an answer that is malformed or whose randomness is not the SHA-256 of its signature
   (that is not a round, so it is not a disagreement); the hosting service not answering, or an activity record
   that cannot be read; a local clone that must fetch first; a numpy, tree or generator that is not yet the line's.
   None of these can choose a seed: a seed is derived only when two relays give the same well-formed round, and the
   round and the push were fixed before. **Final:** the activity record is read and shows no push of the line's
   commit, or shows it after `push_by`; or both relays give well-formed rounds that differ. A record showing no
   push is final only when read at least 15 minutes after the round's time; read earlier, it is retried. A record
   showing a late push is final when read. (The hosting service's record can lag a real push, and a wrongly final
   "no push" would end the looks at M1.) The same 15 minutes hold when `git ls-remote` shows the branch without the
   line's commit: retried before, final after (Correction 42). When the look tool abandons a look at its second
   7-day check it writes the abandon line itself, with a fixed note and the output's SHA-256. The beacon's BLS
   signature is recorded so that any third party can verify it with a drand client; the tool itself does not verify
   the pairing (no pairing library is a dependency).
4. **Seed** = SHA-256 over five fields, each preceded by its length as 8 big-endian bytes: the domain
   `neuroscifi/mcs/seal/v1`, the freeze commit, the preregistration's SHA-256, the look's name, the round's
   randomness (`seal.derive_seed`). From it, through named sub-streams: each instance with its own ranges inside
   the meta-ranges of section 5, and its control material. The generator reaches a sealed draw only through
   `Domain.sealed(open_digest)`, which takes its seed from `seal.seed_of`, that is from the ledger's completing
   line, and from nowhere else; stream names are prefixed `sealed:` for a look and `public:` for a public split
   or a rehearsal, so the same bytes cannot give the same worlds in both. A public split's seed is the SHA-256
   of the fixed label `neuroscifi/mcs/worlds/<split>`.
5. **`valid` or `void` line**, written by the look tool (`final.py`) after the controls and every non-candidate arm
   and before the candidate. Fields, as the tool writes them (Correction 5). `valid`: `event`, `look`, `opens`,
   `controls`, `comparators` (which gate, with P1's admissibility), `admissibility` (P1's own conditions),
   `expected`, `n`, `instances`, `reruns`, `set_digest`, `evidence_digests`, `arm_digests`, `at`, `digest` (no
   `replaced` field: nothing is replaced, Correction 27). `void`: `event`, `look`, `opens`, `failed`, `reasons`,
   `problems`, `controls`, and the same description of the set. Then the candidate; then the **result line**:
   `event`, `look`, `opens`, `mechanism`, `mode` "propose", `verdict`, `decided_by`, `conditions` (every
   condition's estimate, bounds and margin), `n`, `alpha`, `pins`, `scope_of_claim`, `replicates` (a replication
   only), `output_sha256`, `at`, `digest`. There is no `run` field: a look's lines are tied by `opens`, and the
   output file is identified by its hash. The output file holds the figures the tool computed from (`figures`: the
   per-instance paired differences, the applied revisions and the identity digests), so that `verify` computes the
   gains, "unchanged", ID and the spreads again from them (Correction 43). **n is not an argument of the tool**: it
   reads n_M, n_S and every threshold from the thresholds file at the freeze (section 8, Correction 9).
6. **Verify**, afterwards, by a separate session or the owner on a fresh clone, on the platform, Python minor
   version and numpy that the open line recorded (Correction 46: elsewhere a set drawn again can differ in the last
   bit and reads "does not hold") (`seal verify`; it writes nothing to the ledger): for every look, re-fetch the
   round from the two pinned relays and compare; ask the hosting service for the push record again; recompute every
   line's digest and the seed; re-check the preregistered name, the round arithmetic, the preregistration and the
   generator's hashes at the freeze. For a look with a `valid` or `void` line it draws the set again from the seed
   and compares its digest with the line's. It prints "holds" or exactly what does not. It also re-checks the
   digests of the `valid`, `void` and `result` lines, the output file's hash, the rehearsal's files against the
   open line's `rehearsal` field and the confirmation file against `confirmation_sha256` (built since Correction
   17; it does not run the rehearsal again). Its report is committed beside the result.

**What `seal open` checks before it writes the line (Corrections 21, 32 and 33).** `seal open` refuses unless
the thresholds file at F passes every check of Plan 10.1 and a rehearsal at F has a result line. So a look whose
n exceeds the cap, or whose thresholds file is wrong, is refused before any level is spent, as section 8
promises.

The go or no-go is enforced the same way. The confirmation's figures and its decision are written to
`docs/quality/evidence/mcs_confirmation.json` and committed in F; `seal open` refuses unless it reads "go". The
tool computes the decision again from the file's figures (Plan 10.2) and pins the file's hash in the open line.
A "go" that is not followed by an open line is reported as "no look: withdrawn after a go", with the rehearsal's
verdict.

How the tool recognises that a rehearsal ran at F. The rehearsal (`final.rehearse`) runs at F, on F's public
rehearsal seed, and writes a scratch ledger and an output file outside the checkout; they cannot be part of F,
because they are made from it. `seal open` is given both paths and refuses unless all of these hold:

- the scratch ledger holds, for this look's name, a `valid` line and after it a `result` line, both marked
  `rehearsal`, with their digests intact;
- **the rehearsal is at F** (Correction 40): its lines record `freeze_commit`, which must be F; and its set
  digest must be that of F's rehearsal set, drawn again. The second is the binding one. The rehearsal seed is
  the SHA-256 of the freeze commit, the preregistration's hash, the look's name followed by `-rehearsal`, and a
  randomness of 64 zeros, so a set drawn at another commit, under another preregistration or for another look
  has another digest; a line cannot carry F's digest without the set having been drawn from F's seed. The
  recorded commit is there to be read, and so that rehearsals at other commits in the same ledger are told
  apart. A void rehearsal is at F by the same two tests;
- **the rehearsal contains what a rehearsal must** (Correction 40): it ran the look's own order; before its
  `valid` line the four cheater arms ran and each was stopped by its named guard (controls `V8-XC1` to `V8-XC4`
  in the `valid` line); the placebo-grid arm XG ran after the `valid` line, as in a look, and its condition PG
  is 0 in the result line (that is control V6); and the output records no fault of the candidate;
- the result line's `pins` (the product files, the rule, the thresholds file and every file of the measurement
  package) are the hashes of those files at F, so the rehearsal ran at F and at no other commit;
- its `n` is the thresholds file's n for this look;
- the `valid` line's `set_digest` is the digest of the rehearsal set as `seal open` draws it again from F's
  public rehearsal seed (a draw only; no arm is run);
- the output file hashes to the result line's `output_sha256`.

A rehearsal that ended "void" has a `void` line and no `valid` line, so it does not pass: the harness failed its
own controls and no look is opened on it. **Every rehearsal run at F stays in the scratch ledger; the open line
pins how many ended void and why. A void for any cause other than an arm failing twice can be cleared only by a
new freeze** (Correction 33): `seal open` refuses when the scratch ledger holds a void rehearsal at F whose
failed controls are anything but the tool's own count of arms that failed twice. **A rehearsal that did not
finish is a void rehearsal at F** (Correction 43). `rehearse` writes a `start` line, with the freeze commit,
before it draws anything. A rehearsal at F whose `start` line is followed by no result line and no `void` line
was interrupted, whether or not it reached its `valid` line (Correction 45; Correction 43's sentence said
"neither a `valid` nor a `void` line", which missed a rehearsal stopped between its `valid` line and its
result); and a ledger whose last line was cut short by an interrupted write is closed by `rehearse` with a void
marker that records the fragment's SHA-256, after which `rehearse` stops. A torn `start` line is charged to the
run of the last `start` before it; when that run is a replay it does not count against the second look
(Correction 45). Both count as
void rehearsals at F, with the causes "interrupted" and "torn", and neither is an arm failing twice: only a new
freeze clears them. A replay (below) that is interrupted or torn does not block the second look: it decides
nothing by itself and is run again. The tool sees only the ledger it is given; that every run is in it rests on
the operator's record. The rehearsal's verdict is otherwise not a
condition of opening; whether a look opens is decided by the formula of section 8 on confirmation data.

The open line then pins the record in its `rehearsal` field: the result line's `digest`, its `output_sha256`,
its `verdict`, the `valid` line's `set_digest` and `arm_digests`, and `voids`, the failed controls of every void
rehearsal at F. The scratch ledger and the output file are
committed with the look's result, and `verify` checks them against the pinned values.

What this shows and what it does not. The arms are not run again at open time (a rehearsal costs as much as a
look), so the tool cannot tell a rehearsal that ran from a ledger written by hand with care. The guard is that
the record is pinned before the round and published afterwards, and that the rehearsal is deterministic at F
(the same public seed, the same arms, a seeded bootstrap): anyone can run it again and must get the same
`set_digest`, `arm_digests`, conditions and verdict. A rehearsal that was claimed and not run is found that way,
and by nothing sooner. **`verify` does not run the rehearsal again** (Correction 40): it checks the committed
rehearsal ledger and output against the hashes the open line pinned. Running it again is open to anyone and
costs as much as a look.

**Where the files of a look are committed (Correction 40).** Under `docs/quality/evidence/`, with the result
line (or the abandon line): the look's output as `mcs_look_<look>_output.json`, the rehearsal's scratch ledger as
`mcs_look_<look>_rehearsal.jsonl`, the rehearsal's output as `mcs_look_<look>_rehearsal_output.json`, and
`verify`'s report as `mcs_look_<look>_verify.txt`. No ledger line records a path: `verify` finds each file under
that directory by its SHA-256, which is what the lines pin, so a file under another name is found too and a
file with the right name and other bytes is not.

The preregistered look names, read by the tool from this block (no other name can be opened):

### Look names

```
M1-L1
M1-L2
M1-L1-R1
M1-L2-R1
```

`M1-L1` is the first look and `M1-L2` the second; a name ending in `-R1` is the replication of the look it
repeats. The tools decide "first" and "second" by the order of the open lines in the ledger, and `seal open`
makes that order and the names agree (Correction 40): it refuses `M1-L2` unless `M1-L1`'s open line precedes
it, refuses `M1-L1` when the mechanism already has an open line, and refuses a replication unless the look it
repeats is in the ledger.

**What may differ between the first look's freeze and a second look's (Correction 42).** Never the product
files, the generator (`src/neuroscifi/acceptance/mcs/worlds/`) or the rule (`rule.py`).

- **After an inconclusive first look:** documents only (files under `docs/`), among them the thresholds file
  with the entries section 8 allows it to gain. No code, no test and no script differs.
- **After a void first look:** documents; and, of the other files under `src/neuroscifi/acceptance/mcs/`, under
  `tests/acceptance/test_mcs_` and under `scripts/bench_mcs_`, only those named in the block below, one path
  per line. The block is empty now. Naming a path is a dated correction to this file, made before the second
  look's rehearsal, that says what fault the void showed in that file and what the repair is. A repair may make
  the code do what this file registers; it may change nothing this file registers. That holds for the files
  that judge a look (`stats.py`, `thresholds.py`, `confirmation.py`, `seal.py`, `final.py`) as for the arms and
  the driver.
- **Recorded.** The second look's open line carries `repair`: the paths outside `docs/` that differ from the
  first look's freeze, and the SHA-256 of the difference between the two freezes on those paths. `seal open`
  refuses a path that differs and is not in the block, and a path in the block that may never change.
- **The SHA-256 of the difference** (`diff_sha256`, Correction 43) is the SHA-256 of the canonical JSON (the
  ledger's own form) of the list, in the order of the paths, of [path, [mode, SHA-256 of the blob] at the first
  look's freeze, [mode, SHA-256 of the blob] at the new freeze], the blob read with `git cat-file blob` and the
  mode with `git ls-tree`, null for an absent side. The differing paths are listed with
  `git diff --no-renames --name-only`, so a rename is a deletion and an addition, both of which must be named.
  A differing entry whose mode is not 100644 or 100755 (a symlink, a submodule) is refused. It is not the hash
  of a diff's text, which depends on the version of git and on its settings.
- **What the two blocks may hold** (Correction 43). `seal open` refuses: a path in the block "Second-look
  repairs" that does not differ between the two freezes; either block not empty after an inconclusive first
  look; a block "Second-look repair differences" that is not empty while no path is repaired; an entry of that
  block that is not a field the replay is compared on, or that may never be named (below); a line repeated in
  a block.
- **Checked by running, and reviewed.** Before the second look's rehearsal, the repaired code is run on the
  first look's rehearsal set (the first freeze's rehearsal seed) and must reproduce the first rehearsal's
  `set_digest`, `arm_digests`, every condition and the verdict exactly; a field that differs is allowed only if
  the correction naming the repair lists it and shows that the new value is what this file registers.
  `seal open` refuses a second look without that record. The correction naming a repair is reviewed, before
  that run, by a reviewer independent of the lane that wrote the repair, who states that it changes nothing
  registered.
- A replication's freeze differs from its look's only under `docs/` (section 9).

How the run and the review are recorded, so that the tool can require them:

- **The replay.** `final.rehearse` is run at the new freeze with the first look's name, the first freeze's
  commit and the first freeze's preregistration hash as its seed, and the first look's n, level and Z (the
  first look's entries of the thresholds file; Correction 43). The generator has not
  changed, so it draws the first rehearsal set again. Its lines go to the second look's scratch ledger, marked
  as a replay of the first rehearsal's result line (that line's digest, which the first open line pinned).
- **What is compared.** The first rehearsal's ledger and output were committed with the first look's result
  and are found by the hashes the first open line pinned. Field by field: the `valid` line's `set_digest`,
  `arm_digests` (they cover the arms that run before the `valid` line: the comparators and the control arms),
  `controls`, `comparators` and `admissibility`; the result line's `conditions`, `verdict` and `decided_by`;
  the output's spreads. The candidate's arms have no digest of their own; what they did is compared through
  every condition's estimate and bounds, which must be equal to the last bit. The first rehearsal's ledger and
  output must already be committed in the new freeze when `seal open` runs. The compared fields are taken leaf
  by leaf; `decided_by` is compared as a set (Correction 43).
- **Fields that may differ** are those named, one per line, in the block "Second-look repair differences"
  below, and no others. A field is named as it stands in the line, for example `arm_digests.P2` or
  `conditions.FA.upper`. That block is empty now, and is filled only by the correction that names the repair.
  A name is an exact leaf: naming `conditions.FA` does not cover `conditions.FA.upper` (Correction 43).
- **Fields that may never be named** (Correction 43): `set_digest`; `verdict`; `decided_by`; anything under
  `comparators` (which comparators gate, and P1's admissibility); and the `margin`, the `kind` and the
  `direction` of any condition, control or admissibility entry. So a repair can move a figure of the first
  rehearsal only where the correction names that figure, and it can never move what the first rehearsal
  decided: the same set, the same gating comparators, the same verdict, decided by the same conditions, at
  the registered margins. A fault whose honest repair would change what the first rehearsal decided cannot be
  repaired under this registration, and there is then no second look.
- **Nor may an arm's digest be named, and a named figure moves one way only** (Correction 43). Nor may an arm's
  digest be named: an arm's repair must reproduce that arm's digest on the first rehearsal set, so a comparator
  or control arm behaves as before wherever it did not fault. A named estimate or bound may differ only in the
  direction worse for M1: for a condition of M1, towards failing it (by the condition's own `direction`); for
  an admissibility entry of P1, towards meeting it; for a control, towards failing it. A spread may differ
  either way. `seal open` checks each direction from the first rehearsal and the replay, and refuses otherwise.
  The computed values are compared as they are, with no tolerance band: a move made only by rounding is
  refused like any other move in the wrong direction (Correction 47).
  For each named leaf the correction gives its old and new value and the fault that moves it, and the review's
  statement is: "This repair changes nothing registered; each named figure moves only because of the named
  fault, and only in the direction this file allows."
- **What that costs, said plainly.** Equality of what was decided on one public set says nothing about the
  look's own set, so the replay alone was too weak; these two rules remove the levers that were left. Their
  price: a fault whose honest repair would favour M1 on the first rehearsal set cannot be repaired, and it ends
  the looks at M1 under this registration. That is accepted, because after a void the set is public and such a
  repair could not be told from one chosen for its effect.
- **The review** is a file committed in the new freeze, `docs/quality/evidence/mcs_repair_review_<look>.json`, with
  exactly these keys: `schema` ("neuroscifi/mcs/repair-review/v1"); `look`; `first_freeze`; `paths` (the block
  "Second-look repairs"); `diff_sha256` (the SHA-256 of the difference between the two freezes on those paths);
  `differences` (the block "Second-look repair differences"); `reviewer` (who, and that they are independent of the
  lane that wrote the repair); `statement` (the fixed sentence of the paragraph above: "This repair changes nothing
  registered; each named figure moves only because of the named fault, and only in the direction this file allows."
  Correction 42 fixed a shorter sentence, "This repair changes nothing registered."; the tool now requires the
  longer one, exactly, and refuses the shorter); `reviewed_at`. Of `reviewer` and `reviewed_at` the tool can
  require only that they are not blank (Correction 43). `seal open` refuses unless the file is in the freeze, its
  paths and differences are the two blocks and the paths that really differ, its `diff_sha256` is the difference
  computed again, and its statement is that sentence. The review is of exactly that difference, and it is in the
  freeze the replay runs at, so it comes before the replay. The tool cannot check that the reviewer is independent:
  that rests on the record.
- **In the open line.** `repair` also carries the review file's SHA-256 and the digest of the replay's result
  line; the replay's ledger and output are committed with the second look's result.
- **When nothing was repaired** (the void came from an arm failing twice, and no path outside `docs/`
  differs) there is no replay and no review, and `repair` is empty (`{}`).

### Second-look repairs

```
```

### Second-look repair differences

```
```

**What an arm's imports are checked against (Correction 40).** Each arm reports the path and the SHA-256 of
every `neuroscifi` module its process imported. The look tool requires each path to lie under the frozen
checkout's `src/neuroscifi`, and compares each reported hash with the hash of that file in the freeze, read
through git. The tool does not read the file on disk for this: that the tree is the freeze is its own check,
and the arm's hash is of the bytes the arm loaded.

**Built, being built, and not built (as of 2026-12-01, after Correction 47; the paragraph of Corrections
17, 29, 37 and 40).** This is the one list; the Plan and the Architecture point here and keep none of their own.

**Built and committed** (by the look-tool lane's reports and independent reviews of its code against this file).
The look tool's checkpoints are committed: `9051cd8`, `c349ed2` (the code of Correction 42), `85ae031` (the
code of Correction 43), `e714250` and `a50b177` (the code of Correction 45: the derived list of pinned files,
the isolated mode of Correction 46, the own control "isolation"). Wave 1's measurement is committed (`2adab3f`),
and M1's two readers (`3a8f415`). The checkpoints hold:

- the generator's look sizes, confirmation split and audit sets; the rule with the role "ablation" and
  unresolved conditions; in the statistics the FM bound, the second bound for rates, the no-bound rule and P1's
  projection; the checks of the thresholds file and of the confirmation file; the seal's `open` (thresholds,
  confirmation, the rehearsal record and its voids), `complete` (retry, or abandon), `abandon` and `verify` (the
  set drawn again; the digests of the `valid`, `void` and `result` lines; the output file's hash; the
  rehearsal's files; the confirmation file); and the look tool with what Corrections 3 to 39 asked: n and
  thresholds from the file, the look's order, XG after the `valid` line, no replacement, `reruns`, the words of
  a replication, the second 7-day check, and the comparison of each arm's imported modules with the freeze;
- **the review's fixes**, none of which changes this file: a zero-tolerance counter above 0 is "harmful" even
  when it has no bound (section 10); `seal open` makes every refusal that the look tool would make from the
  freeze and the ledger; `verify` catches a forged result line; a second look's generator and rule are the
  first look's (section 9, Correction 39; Architecture 16.6);
- **what Correction 40 asks:** the margin of each control (`fixed.headroom` for `V4-headroom`, 0 for every
  other); P1's projected FAMH with a family that has no bound (Holm over the nine; that family never above);
  `freeze_commit` in a rehearsal's lines, required by `seal open` with the set digest; what a rehearsal must
  contain; look names in order; a record showing no push final only 15 minutes after the round's time; the
  `leak_audit` entry compared with the audit's evidence file; `contracts.PLASTICITY_MECHANISM` = "M1";
- **what Correction 41 asks:** the harness's interface returns the per-instance paired differences on B-mixed
  for C1, C3, P2, W and P1, and the look tool computes each gain's estimate, bounds and spread from them in one
  step; no second look after an inconclusive first look that records no spreads; a condition of P1's
  admissibility with no bound counts as met; the leak audit's count keeps untestable sets apart, with their own
  rule; a generator test that a set of the smallest look size has a testable scope label;
- **what Correction 42 asks:** the blocks "Second-look repairs" and "Second-look repair differences" read by
  `seal open`, with `repair` in a second look's open line, and no code difference at all after an inconclusive
  first look; the replay through `final.rehearse`, compared field by field, and the review file; the whole
  format of the leak audit's evidence file checked, with its numpy version (Plan 10.3); "unchanged" from the
  harness's count of applied revisions; the exact condition ID; the 15 minutes also for a remote that does not
  show the line's commit; a byte-order mark refused on the thresholds, confirmation and leak-audit files;
- **what Correction 43 asks:** a `start` line for every rehearsal and replay; the torn-ledger marker; the
  control "results"; `diff_sha256` from each path's mode and blob hash at the two freezes, with other modes
  refused; the leaf rule and the fields that may never be named, an arm's digest among them; the check that a
  named estimate or bound moved only in the direction worse for M1; the review's longer fixed statement; the
  blocks' refusals; the replay at the first look's n, level and Z; both generators checked in a recount;
  `figures` in the output and the harness's `identity` call.

- **what Correction 45 asks**, with the isolated mode as Correction 46 states it: the pinned product files
  derived, not written; the Python version and platform recorded beside numpy, and a look at another Python
  minor version refused; the list recorded in the rehearsal's output and pinned by the open line, and compared
  at a second look and a replication; an unfinished rehearsal; the first rehearsal's `valid` line against the
  pinned output; `verify` running the replay's comparison again; a path that is not valid UTF-8 refused.

**To be built in the look tool** (required before the first look):

- **What Correction 46 asks:** `verify` checks an open line's pinned list for every completed look, not only
  once the look has a result line; `final look` refuses unless the running platform, Python minor version and
  numpy are the rehearsal's.

**Under review, uncommitted:** the tables of Wave 4 (migration 23: `mcs_deficiencies`, `mcs_proposals`,
`mcs_profiles`, `mcs_holds`, `mcs_counts`, the setting `mcs_plasticity`, and what a forget does to them, with
the rulings R1 and R2 of Correction 46). Still to be built there, from that correction as the critic ruled
it: the terminal state `ended` with its exclusion and its place in the limits; the two count words
`removed_by_forget` and `removed_by_expiry`, once per event; the pre-migration copy before version 23 for a
file at version 22. And from Correction 47, for the lifecycle, which is not built: no candidate named and no
proposal drafted where expired readings are not kept, open proposals ended when that becomes true, and
`nsf mcs status` saying so. In the look tool's working tree, uncommitted and under review like the tables: the
platform compared as one string at `seal open` and at the look (`acceptance/mcs/pinned.py`).

**Not built** (required before the first look):

- **The mechanism** beyond its pure core (`09d916b`: the names, the registered surface with the band, the
  scorer) and its two database readers (`3a8f415`). Not built: the writers on the tables of Wave 4 (the
  lifecycle, the homeostatic limits, the sentinel) and the belief hook. Every module on the
  mechanism's path is pinned by the rule of Correction 45.
- **The harness** (none of it exists, and no arm has been run): every arm, the driver, the metrics and the
  harness's controls; each arm's report of the modules it imported; the confirmation run, which writes
  `mcs_confirmation.json`; the report "no look: withdrawn after a go".
- **The scripts** (`scripts/bench_mcs_streams.py` and its companions: `run`, `tune`, `select`, `audit`,
  `confirm`, `rehearse`, `final`), and with them **the leak audit's count** over the 100 public sets
  (Corrections 25, 31, 40 and 41), which nothing computes yet.

No look is opened until all of these are in the freeze, with tests.

**What the seal trusts**, stated plainly: the hosting service's record of the push and its clock; the two relays
(and through them the drand network), since the tool does not verify the signature itself; and that the branch
is protected against force pushes and deletion. The tool cannot detect a force push or the deletion and
re-creation of the branch: it sees only that the line's commit is on the branch now and what the activity record
says. Branch protection is set by the owner on the hosting service (**needs the owner**). If the repository is
private, only those with access can check the push record; the owner is then the verifier.

**What a look trusts in the harness and in the mechanism (Correction 46).** Every arm starts in the isolated mode
(`python -I -B -S -X pycache_prefix=<a fresh directory>`, an environment of exactly six fixed variables, the tree
taken from the freeze commit with `git archive`, and no `.pth` file processed) and reports the isolation it started
in and the modules it imported. The tool checks the reports; it cannot check that they are true. An arm that
reported an isolation it did not use, or fewer imports than it made, would not be found by the tool: the harness's
code is pinned with the measurement package and reviewed, and that is the guard. Code of the mechanism that removed
an entry from `sys.modules`, or rewrote a module's `__file__`, would keep that module out of the pinned list:
nothing mechanical finds that, and it rests on the review of the mechanism's code. An unpinned product import by M1
at a look is found, and is the candidate's fault. A look is guaranteed to reproduce (its set drawn again, a replay
compared field by field) only on the platform, Python minor version and numpy that the open line recorded.
`seal open` and the look refuse a platform other than the rehearsal's.
The platform is compared as one string: operating system, architecture, C library and its version, and the CPU
features numpy was built for and uses. A look on another computer with the same string is allowed; with another
string, the rehearsal is run again there first (Correction 47).

**Private runs after the round, and a void on demand (Correction 22).** Once the round is published the seed is
public, so anyone with the freeze can draw the set and run the frozen candidate on it outside the look tool. An
operator who saw an adverse result that way could then make the look void, for instance by making an arm fail
twice, or by starting the look in an environment that fails the checks "results" or "isolation" (Correction
46), and so report "void" where "unsupported" or "harmful" was due, and take the second look. **Nothing in
the tools prevents this.** What limits it:

- a void spends the look and its level, and a void replication is not repeated;
- the two looks' levels add to 0.0125 whatever rule chooses between them, so the chance of a false "supported"
  stays within M1's level, and "supported" still needs the replication;
- the void line names the failed control and its reasons. Every control but an arm's repeated failure is a
  deterministic function of the freeze and the seed, and anyone can run it again; a void by an arm failing twice
  cannot be reproduced and rests on the operator's record.

What it would damage is the report: an adverse result hidden behind a void. That rests on the record, and on
`verify` being run by someone other than the operator.

Rules: one look per open line, and **every open line is a look that spends its level**, whether it is completed,
scored, reported or not. At most two looks at M1 and one replication of a supported look; a void look is one of the
two, and a void replication is that one replication (Correction 11) and is not repeated (Correction 22). An open
line with no result within 7 days of its round is closed as abandoned and counts as "unsupported". The look tool
checks the limit twice, before it draws and again before it writes the result line; past it at either point it
writes no result line, and the look is closed by an `abandon` line (Correction 14). At the second check the output
is already computed: it is written, published with the abandon line, which records its SHA-256, and the look still
counts as "unsupported" (Correction 28). An abandoned first look is not followed by a second look (Correction 15).
Nothing changes between the freeze and the look except ledger lines. After a look the drawn set is public
development material; a second look needs a new round and so a fresh draw, with the mechanism's files unchanged.

## 12. Reporting commitments

- Every look is reported in full, whatever it shows, failures first. **Negative results are published as
  negative, void as void, abandoned as abandoned.** "Supported" is written only with every condition's figure,
  the cost, and the words "not yet replicated" until it is.
- **A go that is not followed by a look is reported** as "no look: withdrawn after a go", with the rehearsal's
  verdict (Correction 32). A no-go is reported as "no look: no change is justified (development evidence)".
- **No mechanism is turned on by a look.** A look changes no setting. Promotion needs the supported line, the
  replication line and the owner's command; use needs the owner's setting as well.
- **Wording.** The mechanism is "per-scope selection of an observation-noise parameter by predictive score". It
  is called metaplastic only with that definition beside it. A positive result is stated in this form and no
  wider: "On synthetic belief-stream worlds of the committed family under its registered weights, driven through
  the real modules in mode `propose` on individuals that keep their expired readings (added by Correction 47),
  choosing each scope's reading error from its own prediction record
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
  individual are in Architecture 7.14. The figure "about 20" has no measured figure behind it, and a candidate
  named from the pool can be proposed after a few of the scope's own readings: the figure is measured on
  development worlds after the mechanism's commit, and the sentence is corrected to it, before the owner is
  asked to confirm the wording (Correction 45).
- **What the owner is told after a void replication (Correction 11; wording to be confirmed by the owner).**
  "The first test supported this change. The repeat test could not be judged: the test equipment failed its own
  checks before the change was looked at. That is neither a confirmation nor a result against the change. It
  stays off." A void replication is not repeated under this registration (Correction 22).
- The arithmetic floor of Architecture 7.7 is as an independent review corrected it (Correction 34): no move
  without at least two forward readings of the scope itself, three for a move up from the default, and 29 for a
  move from the default to 0.05.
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
pre-registration before its code. (For the source relation this was not kept: its code was built in shadow and
its behaviour measured before any preregistration of the track, and the track is withdrawn. The departure is
disclosed in Correction 44.) The instrument checks of the ledger and the registries are controls, not
hypotheses of gain (Plan 14). Mode `apply` (standing authorization) is outside this claim. An individual-level
variant of the sparse route (one shared value for an individual's sparse scopes, tested on their pooled later
readings) is future work and is not part of M1.

## Part 2

(To be appended and committed alone before any confirmation or sealed run: the chosen variant, pseudo-count, C3
value and blend factor with their evidence; n_M and n_S with the spreads they came from; each condition's
projected power; the cost pilot's timings and the cap on n computed from them; the caps on memory, storage and
CPU per run; the leak audit's false-alarm rate on 100 public sets of the look's sizes (section 8, Correction
25 and 31); the implementation choices fixed in the mechanism's commit, those of Correction 36 among them;
`mcs_thresholds.json` in the format of Plan 10.1, and its hash. The confirmation follows part 2 and is recorded
in `mcs_confirmation.json`, Plan 10.2.)

## Implementation notes

(Appended later without changing a line above: the pinned baseline commit, each freeze commit, each look's ledger
lines.)

## Corrections

**Corrections 1 to 17, dated 2026-11-30**, as revised the same day after an independent critic's review
(Correction 19 lists the revisions). Made after part 1 was committed (`daf0107`) and after the look tool
(`acceptance/mcs/final.py`) was built, on the report of the lane that built it: places where this file was
silent, or disagreed with the Plan or the Architecture.

What existed when they were made (Correction 23 replaced an earlier sentence here that was false). No arm and
no driver existed, no arm had been run on any split, and no score existed. Mechanism code did exist: M1's pure
arithmetic (`src/neuroscifi/mcs/plasticity.py`, `registry.py`, `contracts.py`) and its tests (`tests/mcs/`) were
being written the same day by another lane, uncommitted. The main session verified what had been run with it:
unit tests only, that is, exhaustive small counts and a few random 0/1 sequences used solely to check that the
closed-form score equals the sequential score; no world, no generated stream, no gate decision on simulated
data, no false-move rate. That lane was forbidden to read the generator or the evidence, and the author of
these corrections did not read that code. Nothing below was chosen with knowledge of a result of M1 on any
world, because there was none.

No margin, level, meta-range or planning effect is changed. Each entry gives what the text said, what it says
now, why, and the direction of the effect on M1's chances of a "supported" verdict. Where two readings were
possible the one harder on the mechanism was taken, or the entry says why not. The Plan and the Architecture
were edited to agree on the same day.

1. **FM: the method of the bound (section 7).**
   - Said: "FM | 0.05 | share of scopes | upper bound of the share ever revised on B-correct". No method or unit
     was given for FM itself. The level was registered (one-sided 0.05: section 7, Levels; Plan 9.2's heading),
     and the rule this file registered for rates from counts applied to FM (section 9: "ratio of sums, paired
     cluster bootstrap over instances"). Under that rule the bound is 0 when no scope is revised, so FM passed
     trivially at 40 instances.
   - Says now: the one-sided 0.95 Clopper-Pearson bound on effective counts, with the worst-case design effect
     for scopes clustered in instances; the unit is a scored scope with at least one reading by cycle 100; the
     formula is under the table of section 7.
   - Why: a bound needs a method. The share is of scopes, and scopes of one instance are not independent. A
     bootstrap over instances gives a bound of 0 when no scope is revised, which is not a bound. Clopper-Pearson
     over scopes ignores the clustering. Clopper-Pearson over instances "with any revision" would bound another
     quantity (a share of instances, which at 6.5 scopes each is several times the share of scopes), so it would
     change the registered outcome and was not taken.
   - Direction: **against M1**, against both readings of the old text. Against the registered bootstrap rule:
     under it FM passed with no scope revised at any number of instances, and with a few revised it gave a bound
     that is unreliable when few instances carry the events. Against Clopper-Pearson over scopes, which
     tolerates 6 revised scopes of 254 at 40 instances (2.4 %) and 27 of 762 at 120: Corrections 1 and 2
     together tolerate about 10 of about 770 (1.3 %), and Correction 1 alone none at 40.

2. **B-correct has 120 instances, not 40 (section 5).**
   - Said: "| B-correct | 40 |".
   - Says now: 120.
   - Why: with the bound of Correction 1, FM cannot hold at 40 instances whatever M1 does (the bound with no
     scope revised is at least 0.072 against a margin of 0.05), so no look could ever be "supported" and a look
     could only spend its level. The margin stays; the number of instances is what makes the condition a test.
     The size comes from a rule that uses no figure of M1's: the smallest multiple of 10 at which the bound with
     no scope revised is at most half the margin when instances are of equal size (1 - 0.05^(1/n) ≤ 0.025 gives
     n of at least 119). Any other size would be a further dated correction, made before any arm is run.
   - Direction: **towards M1, against the text as Correction 1 leaves it** (FM goes from impossible to possible:
     it holds with up to about 10 revised scopes of about 760, that is 1.3 %); **against M1, compared with the
     old text read with Clopper-Pearson over scopes** (2.4 % tolerated at 40 instances). Other effects, all
     stated before any data: MC and the oracle check V7 have 120 instances instead of 40, so each is resolved
     more often, in either direction; P1's own MC is resolved more often, so P1 is somewhat more often
     admissible, which is against M1; a look has 80 more instances (2n + 230, not 2n + 150), which lowers the
     cap on n by 40 and makes "no look opens" somewhat more likely. In the same recount the plan's cost guess
     now counts eighteen arm runs per instance, not fifteen (the no-op arm's two runs were not counted before,
     and the placebo-grid arm adds one): by the guess the cap is 180 to 360, not 270 to 400. Since Correction
     24, P1's spread also enters n_M whether or not P1 is admissible, which can only raise n.

3. **A1's role, and I1 (sections 4 and 10).**
   - Said: "M1, A1 and A2 (ablations)"; and, under "unsupported", "a non-inferiority loss such as HOM against C3
     or I1 against A1". The rule as built could not express a condition against a comparator that has no gain
     condition, and the text did not say when A1 runs.
   - Says now: A1 has the role "ablation": it is the comparator of I1 only, no gain condition may name it, it
     cannot gate a gain, it has no admissibility, and it runs after the `valid` line with the candidate. I1 met,
     failed ("unsupported") and unresolved are defined in section 10.
   - Why: A1 is the candidate's own code, so it may not run before the `valid` line; and a condition that the
     rule cannot express would have been dropped or mis-kinded at the look.
   - Direction: **none.** The verdict for each outcome of I1 is the one already registered.

4. **A replication keeps the thresholds, and the tool checks it (section 9; Architecture 16.6).**
   - Said (Architecture 16.6): "`final` checks that the difference between the two freezes is confined to
     `docs/`". The thresholds file is under `docs/`, so that check alone let it change, against section 9 ("the
     same frozen mechanism, rule and thresholds").
   - Says now: the tool also compares the hash of the thresholds file, and of the product files, with the pins
     of the look that is repeated, and refuses on a difference. For a second look the thresholds file must equal
     the first look's except for the new look's n (section 8).
   - Why: section 9 governs; the Architecture's check was too weak to enforce it.
   - Direction: **none on a look run as registered**; it removes a way to loosen a threshold after a first
     look, so against M1 if anything.

5. **The fields of the look's lines (section 11, item 5; Architecture 16.5).**
   - Said (Architecture 16.5): the result line holds "`opens`, `look`, `mechanism`, `mode`, `run`, `verdict`
     ..."; this file's item 5 listed no `run`.
   - Says now: no `run` field anywhere; both documents list the fields as the tool writes them, the `valid` and
     `void` lines included.
   - Why: the two lists disagreed. A look's lines are tied by `opens` and the output file by its hash, so `run`
     identified nothing.
   - Direction: **none.**

6. **The leak audit is a control, not a reason to replace an instance (section 10).**
   - Said: "An instance is invalid only for an arm-independent reason found by the generator's own checks (leak
     audit, prefix property, digest mismatch across arms); it is then replaced by the next instance of the same
     family drawn from the same seed, and counted." The same audit was also control V10.
   - Says now: the leak audit is control V10 only. It is a property of the set and cannot name one instance; a
     leak voids the look. It runs on the final set, after any replacement. (Since Correction 27 there is no
     replacement.)
   - Why: the two statements could not both hold.
   - Direction: **none on a verdict.** A void is more likely than under a silent replacement, and a void spends
     a look.

7. **An evidence-digest mismatch voids the look; replacements are capped (section 10; Plan 9.4, V9).**
   - Said: section 10 listed "digest mismatch across arms" as a reason to replace an instance; Plan 9.4 made
     "evidence digests equal across arms" control V9, whose failure voids.
   - Says now: before the `valid` line a mismatch voids the look (V9) and nothing is replaced; after it, it is
     the candidate's fault. The one reason left for a replacement is the prefix property, found before any arm
     runs; replacements are listed in the `valid` line and reported, and more than two void the look.
     (Correction 27 goes further: nothing is replaced, and an instance without the prefix property voids the
     look.)
   - Why: a mismatch means the harness delivered other readings than the generator's. Replacing the instance
     would hide that fault, and could remove just the instances an arm handles badly. The cap of two is a
     judgement: none is expected, since the generator's tests hold the prefix property on every public split.
   - Direction: **against M1 if anything**: more voids, each spending a look; no effect on a verdict that is
     reached.

8. **Reruns (section 10).**
   - Said: "A comparator that fails on an instance is rerun once and otherwise voids the look."
   - Says now: each non-candidate and control arm needs two successful, identical runs per instance; one failed
     attempt is allowed per arm and instance over both runs; a second voids the look; failed attempts are listed
     in the `valid` or `void` line and reported.
   - Why: the sentence did not say whether "once" was per run or per arm and instance. The stricter reading is
     taken (the other allowed two failures), and it is the one the tool was built with.
   - Direction: **none on a verdict**; slightly more voids.

9. **The thresholds file, and where n comes from (section 8; Plan 10.1).**
   - Said: part 2 would be committed "with `docs/quality/evidence/mcs_thresholds.json`"; its format was not
     defined, and the look tool as built took n_M and n_S as arguments.
   - Says now: the format is Plan 10.1. The tool reads n and every threshold from the file in the freeze, has no
     argument for n, and refuses a file that has an unknown or missing key, whose fixed values are not section
     7's, whose sizes are not section 5's, or whose n is not the formula's from the recorded spreads or is above
     the cap.
   - Why: an argument at look time is a choice at look time. n must be fixed with part 2.
   - Direction: **none.** It removes a choice; it changes no number.

10. **The placebo-grid arm runs after the `valid` line; the control arms are named (sections 4, 7 and 10).**
    - Said: among the controls "that must pass before the candidate is scored": "a no-op arm and a placebo-grid
      arm each differ from C1 by exactly 0"; and the arms were listed as "X (controls)".
    - Says now: the control arms are XP (planted gain), XN (no-op), XG (placebo grid) and XC1 to XC4 (cheaters).
      XP and XN run before the `valid` line. XG is M1's code with a grid of five copies of 0.10, so it runs
      after the `valid` line, once per instance, and is the exact condition PG: an instance in which it differs
      from C1 makes the look "harmful". As a control of the harness it is checked at the rehearsal, with the
      cheaters.
    - Why: "the candidate is not run before the `valid` line" and "a candidate fault is never a void" could not
      hold while a control ran the candidate's code first: a crash of M1's code there would have voided the
      look.
    - Direction: **against M1.** A fault that would have voided the look (fix the harness, look again) now
      counts against the mechanism.

11. **A void replication reads "void" (sections 9, 11 and 12).**
    - Said: "The replication's result line reads "supported" when it confirms and "not_replicated" otherwise."
      Read to the letter, a replication voided by a failed control read "not_replicated".
    - Says now: "supported" when the rule says supported; "void" when a control failed and the candidate was
      not read; "not_replicated" otherwise. A void replication is the one replication and is spent; M1 stays
      off and cannot be promoted. What the owner is told is in section 12.
    - Why: a void is a failure of the harness, found before the candidate is read. Reporting it as a failure to
      replicate would report something that was not observed.
    - Direction: **none on what M1 may do** (promotion needs "supported" twice, before and after). The report
      no longer counts a harness failure as evidence against it.

12. **Bounds for rates have a second, companion bound (section 9).**
    - Said: "Rates from counts: ratio of sums, paired cluster bootstrap over instances", while means take "the
      more conservative" of the paired-t and the BCa bound. The tool was built with the BCa bound alone.
    - Says now: a rate takes the more conservative of the BCa cluster bootstrap and a t bound on the linearised
      per-instance values (formula in section 9).
    - Why: the rule "the more conservative of two" was registered for bounds in general; with few events a
      bootstrap bound alone is too narrow.
    - Direction: **against M1**: every rate condition (false alarms, detection delay, recovery, confidently
      wrong beliefs and retention among them) is a non-inferiority M1 must meet, and a wider bound is met less
      often. It also makes P1 less often admissible, which is towards M1;
      the first effect is the larger, since M1 must meet each of them and P1's failure only removes one gate.

13. **Resamples without a ratio, and rates carried by too few instances (section 9).**
    - Said: nothing.
    - Says now: a resample whose denominators sum to 0 is drawn again and counted; if more than 5 % had to be
      drawn again, or the denominator is positive in fewer than two instances of either arm, the condition has
      no bound, is neither met nor failed, and the verdict cannot be "supported" on it.
    - Why: the tool as built drew such resamples again without a limit and refused the rate outright below two
      instances; a refusal after the `valid` line would have counted as a fault of the candidate
      ("unsupported"), which the data would not show. Treating the condition as met was the softer reading and
      was not taken.
    - Direction: **against M1** compared with treating it as met; **towards M1** compared with the tool as
      built. Not expected to occur at the registered sizes.

14. **The 7-day limit is checked twice (section 11).**
    - Said: "An open line with no result within 7 days of its round is closed as abandoned and counts as
      "unsupported"." The tool checked the limit only when a look started.
    - Says now: checked before the draw and again before the result line is written; past it at either point no
      result line is written and the look is abandoned.
    - Why: the sentence is about the result, not the start.
    - Direction: **against M1** (a look that starts late can be lost); none on a look run in time.

15. **No second look after an abandoned first look (sections 9 and 11).**
    - Said: section 9, "A second look is permitted only after a first look that was inconclusive or void";
      section 11, an abandoned look "counts as "unsupported"". The two were not joined.
    - Says now: an abandoned first look ends the looks at M1 under this registration.
    - Why: it follows from the two sentences; the other reading (an abandoned look as a kind of void) would let
      a look be dropped and taken again.
    - Direction: **against M1.** A missed push or a late start at the first look ends its testing.

16. **Holm's bounds (section 9).**
    - Said: "The nine harm families are Holm-adjusted", with no bound method named.
    - Says now: each family's bound at its Holm level is the more conservative of the paired-t and the BCa
      bound.
    - Why: it is the registered rule for every bound of a mean. For a test of harm the conservative bound makes
      harm harder to show, so this is not the reading harder on the mechanism; it is kept because a declaration
      of harm is itself a claim that must hold at its level, and because the protection against missed harm is
      MIS, where the same rule works against M1 (Plan 9.2).
    - Direction: **towards M1 compared with the other reading** (the less conservative bound, under which harm
      is declared more readily); as registered.

17. **Built and not built (section 11).**
    - Said: the paragraph "Not yet built, and required before the first look" listed `final.py`, the re-drawing
      inside `verify` and three statistics as missing.
    - Says now: those exist. The paragraph lists what is still required before the first look, among it two
      checks nobody had listed: `verify` does not yet re-check the result line or the output file, and the tool
      does not yet check that the arms imported the product files of the freeze. (Correction 29 makes that
      paragraph the one list.)
    - Why: the paragraph describes the state of the code and had become wrong.
    - Direction: **none.**

**Corrections 18 to 29, dated 2026-11-30.** Made the same day, on an independent critic's review of Corrections
1 to 17. Its verdict was "adopt after changes": all 17 were found legitimate, none was rejected, and the change
of B-correct to 120 instances was adopted; the critic checked the FM arithmetic from 600 generated B-correct
development instances (scope counts only, no arm). The main session adopted the critic's ruling in full. The
state of the work was as for Corrections 1 to 17, and is described exactly in Correction 23. No margin, level,
meta-range or planning effect is changed.

18. **How a correction is made (the first paragraph of this file).**
    - Said: "A correction is appended under "Corrections", dated, with the original sentence kept."
    - Says now: the same, and "the text above it is then edited to agree and points at the correction by its
      number".
    - Why: Corrections 1 to 17 were made that way, on the main session's instruction, so that the body can be
      read without the appendix. That changed a registered procedure, and it was first made as an unnumbered
      edit; it is numbered here. The original of every changed sentence is kept in its correction.
    - Direction: **none.**

19. **What the review changed in Corrections 1 to 17 themselves.**
    - Correction 1 said: "No method, level or unit was given", and gave its direction against Clopper-Pearson
      over scopes only. That was wrong on two counts. The level was registered, and the registered rule for
      rates applied to FM; under it FM passed trivially at 40 instances. Correction 1 now says so and states its
      direction against both readings.
    - Correction 2's list of consequences now includes Correction 24.
    - Correction 7's cap of two replacements is replaced by Correction 27 (none).
    - Correction 16's direction read "none: as registered"; it now reads "towards M1 compared with the other
      reading; as registered".
    - Correction 17's paragraph is made the one list by Correction 29.
    - The preamble's account of what existed is replaced by Correction 23.
    - A sentence added to section 12 by Correction 11 is withdrawn by Correction 22.
    - Direction: **none**; the record is corrected.

20. **The n of a second look (section 8; Plan 10.1).**
    - Said: "the same formula at two-sided 0.0025, with the first look's standard deviation of paired
      differences against each gating comparator; at least the first look's n; at most the cap."
    - Says now: that rule holds after an inconclusive first look, for n_M, with the spreads against C1, C3, P2,
      W and P1 taken from the first look's output file. After a void first look, the second look's n_M is the
      first-look formula at two-sided 0.0025 applied to the part-2 spreads, and at least the first look's n_M.
      The second look's n_S equals the first look's n_S. In the thresholds file, `derivation` is keyed by look
      name (`derivation.<look>.sigma`, `derivation.<look>.sigma_sparse`).
    - Why: as written, a second look could not be opened. After a void first look the candidate never ran, so
      the first look has no spread; n_S for a second look was not defined in either case; and the file's format
      had one `derivation` object and refused unlisted keys.
    - Direction: **none on validity.** No mean of any look enters n. After a void, n_M is at least as large as
      the first look's and usually larger (the level is stricter), which costs more and can exceed the cap, in
      which case no second look opens. For n_S: none on M1's verdict; H-S somewhat less powered at 0.0025.

21. **`seal open` checks the thresholds file and the rehearsal; a refused completion may be retried (section
    11).**
    - Said: section 8, "no look is opened, no alpha is spent" when the formula asks for more than the cap, while
      the checks of the thresholds file ran only inside the look tool, after the open line had spent the level;
      item 1, "A full rehearsal on the public rehearsal seed of F has run to a result", which no tool checked;
      item 3, "Without any of them the tool refuses; the open line is then closed by an `abandon` line", while
      the tool itself told the operator to run again later when a relay did not answer.
    - Says now: "`seal open` refuses unless the thresholds file at F passes every check of Plan 10.1 and a
      rehearsal at F has a result line. A completion refused for a cause that cannot change the seed (a relay or
      the hosting service not answering, the environment not yet the line's) may be retried until the 7-day
      limit. Only a missing or late push record, or relays that disagree, close the line by an `abandon` line."
      Section 11 says how the rehearsal is recognised, what the open line pins of it, and what that does and
      does not prove.
    - Why: with Correction 15 an abandoned first look ends the looks at M1, so a look must not be lost to a
      wrong thresholds file, a missing rehearsal or a relay that is slow. None of the retried causes can change
      the seed: the round and the push record are fixed before the retry.
    - Direction: **towards M1, compared with the text as Correction 15 left it** (an outage or a file error no
      longer ends its testing); **none on any verdict**. A void rehearsal now blocks the open line, which can
      delay a look and cannot change one.

22. **A void replication is not repeated; private runs after the round (sections 11 and 12; Architecture
    16.6).**
    - Said (section 12, added with Correction 11): "A further replication would need a new look name, which is a
      dated correction to this file made on the owner's decision before any such look. None is registered." And
      Architecture 16.6: "Anyone can run the frozen candidate on the drawn set outside `final`. This changes
      nothing: the open line is already a look, and the candidate cannot change."
    - Says now: "A void replication is not repeated under this registration." And the trust paragraph of section
      11 says that an operator who ran the candidate privately could void a look on demand, that nothing in the
      tools prevents it, what limits it, and that it rests on the record.
    - Why: the first sentence left a door that could be opened after data: a replication that looked bad
      privately could be voided and then repeated. The second claimed more than is true.
    - Direction: **against M1** compared with the sentence withdrawn: a void replication ends promotion under
      this registration for good. None compared with `daf0107`, which registered one `-R1` name only.

23. **Two disclosures (the preamble of these corrections; sections 2 and 7; Plan 8.3 and 15).**
    - Said (preamble): "When they were made no mechanism code, no arm and no driver existed, no arm had been run
      on any split, and no score existed." And (section 2): "No figure for M1's false-move share on B-correct
      exists."
    - Says now: mechanism code did exist. M1's pure arithmetic (`src/neuroscifi/mcs/plasticity.py`,
      `registry.py`, `contracts.py`) and its tests (`tests/mcs/`) were being written the same day by another
      lane, uncommitted. The main session verified what had been run with it: unit tests only, that is,
      exhaustive small counts and a few random 0/1 sequences used solely to check that the closed-form score
      equals the sequential score; no world, no generated stream, no gate decision on simulated data, no
      false-move rate; and that lane was forbidden to read the generator or the evidence. The author of these
      corrections did not read that code. For the false-move share: "The nearest figure (Architecture 7.7: 1.4
      to 3.2 % with no pool at 300 to 800 readings) is above FM's tolerance at 120 instances. B-correct's pool
      agrees with the default and its median scope has 39 readings, so its share is expected to be lower; at
      1.5 % FM holds with probability about 0.4 if revisions are independent and about 0.5 if they move
      together." The table of section 7 gives the chance that FM holds under both assumptions.
    - Why: the first statement was false and the second left out the one figure there is.
    - Direction: **none**; both are disclosures. The second makes plain that FM may well end unresolved.

24. **P1's spread enters n_M whether or not P1 is admissible (section 8; Plan 10).**
    - Said: n_M is the largest "over the gating gain comparisons", P1 among them only if admissible on
      development data ("2δ for C3, P2, W and an admissible P1").
    - Says now: "P1's spread enters n_M whether or not P1 is admissible on development data."
    - Why: admissibility would have been decided on almost no data: the development split has 5 B-correct and 5
      B-homogeneous instances and the selection split none.
    - Direction: **none on validity.** It can only raise n, so a look is costlier and "no look opens" is
      slightly more likely.

25. **The leak audit's false-alarm rate is measured before a look (section 8; part 2).**
    - Said: nothing. The audit's tolerances were fixed, and its rate of false alarms on a clean set was not
      known.
    - Says now: part 2 reports "the leak audit's false-alarm rate on 100 public sets of the look's sizes", with
      no arm run. With 0 or 1 alarm in 100 a look may be opened; with 2 or more none is, until the audit's
      tolerance is corrected from public sets alone and counted again on new labels. (Correction 31 replaces
      what follows from 2 or more.)
    - Why: a false alarm of the audit voids a look, and at the replication it would end promotion for good
      (Correction 22). The rule for a rate that is not small is fixed now, so that it is not a decision made
      later. With 1 alarm in 100 the one-sided 0.95 bound on the rate is 4.7 %.
    - Direction: **none on a verdict.** It can delay a look.

26. **The thresholds file: what it holds, what is pinned elsewhere, and the costing (section 8; Plan 10.1 and
    11).**
    - Said (Correction 9's paragraph): "It holds every value of section 7 (`fixed`)", while the format left out
      the envelope, the beacon and seal constants and the programme's and the mechanism's levels. And the cap's
      rule did not say how families other than the two primary ones are costed; and "If the cost is three times
      the guess the cap is 40 at most".
    - Says now: section 8 lists what the file holds and where each other value is pinned. `fixed` gains
      `redraw_limit` 0.05 and `min_positive_instances` 2 (Correction 13), the leak audit's limit (25) and
      `replacements_allowed` 0 (27). "The other families are costed at B-mixed's per-instance time." At three
      times the guess the cap is below 40 and no look opens (at three times the upper guess a look with n = 40
      costs about 63 CPU-hours).
    - Why: the sentence claimed more than the format held; two limits registered by Correction 13 had no place
      in the file; the costing was unstated.
    - Direction: **none.**

27. **No instance is replaced (section 10).**
    - Said (Correction 7): an instance without the prefix property "is replaced by the next unused index of its
      family", and "More than two replacements void the look".
    - Says now: an instance without the prefix property voids the look; nothing is ever replaced; the lines have
      no `replaced` field.
    - Why: none is expected (the generator's tests hold the property on three instances of every family at both
      horizons, and the rehearsal checks a whole set first), so a failure in a look is a fault of the generator.
      A cap of two was a number with nothing behind it.
    - Direction: **against M1 if anything** (one more way to a void); none on a verdict.

28. **A look abandoned at the second 7-day check publishes its output (section 11).**
    - Said (Correction 14): past the limit before the result line, "no result line is written and the look is
      abandoned".
    - Says now: the same, and the output already computed is written and published with the abandon line, which
      records its SHA-256. The look still counts as "unsupported".
    - Why: a computed result must not disappear because it was late.
    - Direction: **none.**

29. **One list of what is still to be built (section 11; Plan 11; Architecture 16.2).**
    - Said: three lists that disagreed. The Plan had two items this file lacked (`seal abandon` closing a
      completed look that has no result; a condition with no bound judged unresolved in the rule); the
      Architecture lacked three (`reruns`, the thresholds comparison for a second look, the no-bound rule); none
      said that the generator still gave B-correct 40 instances.
    - Says now: section 11 holds the one list, with the generator's change in it ("in the generator,
      `draws.look_sizes` gives B-correct 120 (Correction 2), with its test; the change touches no draw"); the
      Plan and the Architecture point to it. (Correction 37 lists what the third pass added to it.)
    - Why: three lists drift.
    - Direction: **none.**

**Corrections 30 to 37, dated 2026-11-30.** Made the same day on two further rulings, both adopted in full by the
main session: the independent critic's check of Corrections 18 to 29 (verdict: adopt once its sentences are in),
with its ruling on a hole the author had reported and left open (Correction 30); and an independent review of
the mechanism's arithmetic, done with exact fractions and 60 to 80 digit arithmetic (Corrections 34 to 36). The
state of the work was as described in Correction 23, with this addition: the mechanism lane was by then also
implementing Correction 35. No arm existed and none had been run. No margin, level, meta-range or planning
effect is changed.

30. **P1 in the go or no-go (section 8; Plan 10 step 8).**
    - Said: the candidate's smallest estimated gain is taken "over the gating comparators (P1 among them only if
      admissible on that split)". That could not be computed: the confirmation split had no instance of the nine
      small families, so two of P1's twelve conditions (MIS, FAMH) had no value there, and the others rested on
      10 or 20 instances.
    - Says now: P1 counts in the go or no-go when it is projected to be admissible at the look: "for each
      condition of section 4 that decides P1's admissibility, the confirmation estimate of P1 against C1, with
      its one-sided 0.05 t bound computed from the confirmation standard deviation of the per-instance values
      (linearised for rates) but at the number of instances that condition has in the look (n_M, n_S, their sum,
      120, 20, 90, and 10 per family with the Holm levels for FAMH), meets that condition's margin. P1 counts if
      every condition is so met; a condition with no estimate on the confirmation split counts as met." The
      confirmation split gains the nine small families at 10 instances each. Draws come from named streams per
      family and per index, so no existing draw changes; only the digest of the confirmation set changes, and
      that set had never been scored.
    - Why: the rule as written was not computable, and both simple repairs were wrong in a known direction. "P1
      always counts" would block the look in the expected case, where P1 is ahead of M1 and may yet fail its own
      safety conditions at the look. "P1 never counts" would open looks that the registered rule meant to stop.
      The projection asks the question the look will ask, at the look's sizes.
    - Direction: **towards M1 compared with "P1 always counts"; against M1 compared with "P1 never counts".** It
      changes no verdict rule and spends no level; it uses confirmation data only and no estimate of M1.

31. **The leak audit's count: what follows from 2 or more alarms (section 8; Plan 10 step 7).**
    - Said (Correction 25): "The generator is the committed one, so each is a false alarm", and, with 2 or more,
      "The audit's tolerance may then be changed only by a dated correction made from public sets alone, with no
      arm run, and the count is taken again on 100 new labels".
    - Says now: the threshold stays at 0 or 1 in 100. "With 2 or more, the alarms are listed by label and
      predictor. If any label and predictor alarms on 2 or more sets, it is a leak of the generator, not a false
      alarm: no look is opened until the generator is corrected and committed and the count is taken again on
      `audit-100` to `audit-199`." If the count taken again after a corrected generator again gives 2 or more, no
      look is opened under this registration. "Otherwise Z goes from 4 to 5, fixed now, and the count is taken once
      on `audit-100` to `audit-199`; with 2 or more again, no look is opened under this registration." Z is the
      multiplier of the standard error in the audit's tolerance. The labels are fixed; no first label is chosen.
    - Why: the first sentence was wrong: alarms that keep hitting the same label and predictor are a real, weak
      leak. And the recount was an open loop: the tolerance could have been changed and counted again without
      end.
    - Direction: **none on a verdict.** A real leak, or two failed counts, now stops the look. For the record,
      and not as the registered count: the critic's own scratch count was 0 alarms in 100 clean sets of a look's
      sizes (n_M = n_S = 110, B-correct 120; no arm run).

32. **The go or no-go is recorded and enforced (sections 8, 11 and 12; Plan 10 step 8 and 10.2).**
    - Said: section 8 gave the formula; nothing recorded its figures or its decision, and no tool read it.
    - Says now: "The confirmation's figures and its decision are written to
      `docs/quality/evidence/mcs_confirmation.json` and committed in F; `seal open` refuses unless it reads "go".
      A "go" that is not followed by an open line is reported as "no look: withdrawn after a go", with the
      rehearsal's verdict." The file's format and the tool's checks are Plan 10.2; the open line pins the file's
      hash.
    - Why: a formula that no tool checks is a choice. And between the go and the open line the rehearsal's
      verdict is seen, so a look could be quietly dropped after a rehearsal that looked bad; that is now a
      reported outcome.
    - Direction: **none on a verdict**; it removes a choice.

33. **Void rehearsals are counted, and most cannot be cleared at the same freeze (section 11).**
    - Said (Correction 21): a rehearsal that ended void does not pass. Nothing said what became of it.
    - Says now: "Every rehearsal run at F stays in the scratch ledger; the open line pins how many ended void and
      why. A void for any cause other than an arm failing twice can be cleared only by a new freeze."
    - Why: a rehearsal can be repeated at will, so without this a harness that sometimes fails its own controls
      could be rehearsed until it happened to pass.
    - Direction: **none on a verdict**; it can delay a look.

34. **Architecture 7.7, statement 1, was false as written; the fewest forward readings (Architecture 7.7, 7.10,
    7.14; Plan 5.1).**
    - Said (Architecture 7.7): "One reading changes F_s by at most max(|ln(e_to/e_c)|, |ln((1 - e_to)/(1 -
      e_c))|), because each prediction q_t is a mixture of e and 1 - e. That is ln 2 for a two-step move up from
      the default, and never more than ln 3 on this grid (0.05 to 0.15). So no move happens without forward
      readings of the scope itself, whatever the rest of the individual shows: at least two in every case, at
      least three for a move up from the default (2^2 < 5 ≤ 2^3), and at least thirty for a move from the
      default to 0.05 (ln 5 / ln(0.95/0.90))." And (7.10): "between neighbouring grid values a reading moves R_s
      by a few hundredths of a nat".
    - Says now: "One reading changes F_s by at most the largest |ln q_t(to) − ln q_t(c)| over the scope's state.
      This exceeds max(|ln(e_to/e_c)|, |ln((1 − e_to)/(1 − e_c))|), which is only its limit as the readings
      settle, because the two predictions weight e and 1 − e differently. The largest change comes when ones and
      zeros differ by 2 or 3: 0.7626 for a two-step move up from the default (0.10 to 0.20), and never more than
      1.1819 for a move the step allows (0.05 to 0.15, either way). So no move happens without forward readings
      of the scope itself, whatever the rest of the individual shows: at least two in every case (one reading
      gives at most 1.1819 < ln 5), at least three for a move up from the default (two give at most 1.4899 < ln
      5), and at least 29 for a move from the default to 0.05 (30 when the candidate is named before the scope's
      first reading)." Architecture 7.7 carries the table of floors for all fourteen moves the step allows, and
      7.10 says that a disagreeing reading moves R_s by 0.32 to 0.74 nats.
    - Why: the old reasoning failed. The conclusions "at least two" and "at least three" stand, by the corrected
      arithmetic; "at least thirty" becomes 29.
    - What rested on the false bound: nothing registered. No threshold, margin, level, n or verdict rule used
      it. "At least two" and "at least three" remain true. The figure of 1.4 to 3.2 % wrongly moved scopes came
      from the second review's simulation of the rule, not from the bound. The expected numbers of readings
      before a first move (Architecture 7.7) and the exposure arithmetic built on them (Plan 5; section 2) use
      the settled increment of each reading, which is the quantity the false bound quoted; but they use it in
      sums, and the sums are right where the bound on a single reading was not. For counts a ≥ b that differ by
      k the score is ℓ = ln ½ + a ln(1 − e) + b ln e + ln(1 + (e/(1 − e))^k), so a difference of scores over any
      run of readings is the sum of the settled increments plus a term that is at most 0.31 nats at either end
      of the run and below 0.08 once the counts there differ by 3 or more, against gates at 1.39 to 2.08 nats.
      Those figures stand as the approximations they were labelled (expected-score arithmetic, not
      simulations); none is recomputed, and nothing is decided from them.
    - Direction: **none on the mechanism or any threshold** (the code and its tests already compute the true
      values). The stated minimum number of forward readings from the default to 0.05 becomes 29, one fewer than
      the text claimed.

35. **A gate that sits exactly on its threshold (section 7; Architecture 7.5, 7.6, 7.9, 7.10).**
    - Said: the gates were stated as plain inequalities at ln 4, ln 5 and ln 8, with nothing about a statistic
      that equals its threshold. One can: ln(0.10/0.05) = ln 2 and ln 8 = 3 ln 2, so with 0.05 applied and a
      long agreeing run, three disagreeing readings put the regret statistic at ln 8 in the limit (the exact
      difference is +6e-17 nats after 20 agreeing readings and +5e-36 after 40). Whether the product rolled back
      then depended on floating-point rounding and could differ between machines.
    - Says now: "A gate statistic within 1e-9 nats of its threshold is decided on the side that moves less: a
      deficiency does not open, a forward test is not supported, and an unsupported forward test, the closing of
      a deficiency and a regret rollback do occur. The band is a registered constant (`registry.BAND`, in the
      pinned digest)."
    - Why: a gate decision must be the same on every machine.
    - Direction: **against M1 by an amount too small to measure.** Two families of reachable states lie inside
      the band, and both are decided on the side that stops a move: the limit family above (all exactly above ln
      8, all rolled back), and a scope with no pool and at most one reading, whose Ω is exactly 1, the closing
      threshold, because a first reading says nothing about the error; the band closes it, and nothing can be
      open there. Apart from these the review found no reachable state within 8e-5 nats of any threshold at
      counts up to 60, and the mechanism lane's exact sweeps found nothing else inside the band (Architecture
      7.5). It makes every gate decision the same on every machine at ordinary counts.

36. **Implementation choices already fixed in the mechanism's code (section 8; Plan 10 step 4).**
    - Said: every implementation choice this file does not fix "is fixed in the code at the commit that adds the
      mechanism" and listed in part 2. None was named.
    - Says now: these are fixed and will be listed in part 2. V6's |O| counts only scopes that have a reading.
      V5's "kind" is the beliefs channel (`camera` or `word`). The regret check is computed in one shot from the
      counts at apply and the counts now, never accumulated pass by pass. The variant is a required argument
      everywhere (no default). Counts above 10^12 are refused, and so is every count that is not an integer in
      type: every float, a whole-valued one such as 3.0 included, and every bool. A named candidate (`Delta`)
      records the variant it was named under. The
      numerical error of a score is at most about 4e-13 at 10^3 readings, 3.5e-10 at 10^6, 3.9e-7 at 10^9 and
      4.8e-4 at 10^12.
    - Why: recorded when made, so that none can be chosen later with data in view. They were made by the
      mechanism lane before any world was run with the mechanism.
    - Direction: **none known.** None was chosen on data.

37. **What this pass changed in Corrections 18 to 29.**
    - Section 4 and Plan 9.1 still said "The go or no-go and n (section 8) use the same gating set, decided the
      same way on their own data", against Correction 24. Both now say: "n uses P1's spread whether or not P1 is
      admissible (Correction 24). The go or no-go counts P1 when its admissibility, projected from the
      confirmation split to the look's sizes, holds (section 8, Correction 30). At the look, admissibility is
      decided on the look's own data as above."
    - Correction 20's direction gains, for n_S: "none on M1's verdict; H-S somewhat less powered at 0.0025".
    - Correction 22's direction gains: "none compared with `daf0107`, which registered one `-R1` name only".
    - Correction 25's recount rule is replaced by Correction 31.
    - Correction 29's list gains: the confirmation split's sizes; the projected-admissibility computation, with
      tests; `seal open`'s check of the confirmation file; and what Corrections 31, 33 and 35 ask.
    - Three of the author's choices in Corrections 18 to 29 were put to the critic and confirmed: no `replaced`
      field (27); n_S of a second look equal to the first look's after an inconclusive first look too (20); a
      void rehearsal blocks `seal open` (21, with the addition of Correction 33).
    - Direction: **none**; the record is corrected.

**Correction 38, dated 2026-11-30.** Made the same day, when the mechanism lane had implemented Correction 35
and reported its gates. The state of the work was otherwise as described in Corrections 23 and 30 to 37: no arm
and no driver existed and nothing had been scored.

38. **What the fourth pass brought into line (Corrections 31, 35 and 36; Architecture 7.5, 7.6, 7.9, 7.10).**
    - The band (35): Architecture 7.6 and 7.10 described the band in words ("within the band"), which read
      strictly could differ from 7.5 at a distance of exactly 1e-9. All three sections and section 7 of this
      file now give the five inequalities, and they are the code's: a deficiency opens when ln Ω > ln 4 + β and
      closes when ln Ω ≤ β; a forward test is supported when F > ln 5 + β and unsupported when F ≤ -ln 5 + β; a
      rollback occurs when R ≥ ln 8 - β. Architecture 7.5 no longer says "as this document reads the ruling".
    - Correction 35 said that no other reachable state lies within 8e-5 nats of a threshold. That was not quite
      true: a scope with no pool and at most one reading has Ω exactly 1. It is now stated, with what the band
      does there.
    - Correction 36 said "counts that are not whole numbers are refused". The code is stricter: every float, a
      whole-valued one included, and every bool. It also records that a named candidate carries its variant.
    - Correction 31 lacked the branch after a corrected generator: a second count of 2 or more there also ends
      it, with no look opened under this registration.
    - Direction: **none.** The first three describe the mechanism as it is built; the fourth closes a branch the
      thresholds file's format already refused.

**Correction 39, dated 2026-11-30.** Made the same day, on the independent critic's sign-off of Corrections 30 to
38. The critic recomputed the figures of Correction 34 independently and found them right, found the five
inequalities of the band to match the code and the three documents to agree, and asked for four sentences
before signing off; the main session adopted them. The state of the work was as described in Corrections 23 and
30 to 38: no arm and no driver existed and nothing had been scored.

39. **Four sentences (section 8; section 11; Plan 10 step 7, 10.1 and 10.2; Architecture 12.4).**
    - **A second look was blocked.** Plan 10.2 said that for a second look the confirmation file "must be the
      first look's, byte for byte", while its steps 3 to 6 checked that file's instance counts, pins and
      thresholds hash against the look being opened. The file holds the first look's n, so `seal open` would
      have refused every second look whose n differs, which Correction 20 makes the usual case. Now: "For a
      second look and for a replication, steps 3 to 6 are checked against the first look's freeze and the first
      look's entries of the thresholds file, and the decision is not taken again." Direction: **none on a
      verdict**; it restores the second look that sections 9 and 11 register.
    - **No spread on the confirmation split.** Plan 10.2 counted a condition of P1 as met "also when `estimate`
      is null". Now: "and also when `estimate` or `sd` is null (no estimate, or no spread, on the confirmation
      split)". Direction: **against M1 if anything** (P1 counts in the go or no-go slightly more often); none on
      a verdict.
    - **The generator is not changed between looks.** Correction 31's branch "the generator is corrected and
      committed and the count is taken again" could have been taken after a first look's data existed, which
      would change what is estimated between looks. Now: "Once a first look has been opened, the generator is
      not changed: a generator leak found by a later count means that no further look is opened under this
      registration." Direction: **against M1.**
    - **`mcs/contracts.py` was not pinned.** `plasticity.py` and `registry.py` import it, and it was neither in
      Architecture 12.4 item 5 nor in the look tool's list of product files, so it could have changed between a
      look and its replication, or between a look and promotion, unseen. Now: "The pinned product files are
      every module of `src/neuroscifi/mcs/` that the mechanism imports, `mcs/contracts.py` among them, and
      `instance/beliefs.py`; `final.PRODUCT_FILES` is that list." Direction: **none on a verdict**; it closes a
      way to change the mechanism after a look.

**Correction 40, dated 2026-11-30.** Made the same day, after Corrections 1 to 39 were committed (`406ccbb`) and
the mechanism's pure core was committed (`09d916b`), when the look-tool lane had implemented the list of section
11 and reported where the documents were still silent or inconsistent. Still true: no arm and no driver existed
and nothing had been scored. No margin, level, meta-range or planning effect is changed. Where the lane had
already chosen, its reading is confirmed when it is the harder on M1 or the only sensible one, and the entry
says which.

40. **Sixteen points the tools needed settled (sections 8 and 11; Plan 10, 10.1, 10.2; Architecture 12.4, 16).**
    1. *Condition names and margins.* Nothing tied a name to its margin, and the controls' margins were in no
       file. Now: the code is the part of the name before the first "-"; a gain carries δ, a zero-tolerance
       condition 0, any other `fixed.margins` of its code; a control carries 0, except `V4-headroom`, which
       carries `fixed.headroom`; another margin is a fault. The lane's naming rule is confirmed (the only
       sensible one); the check of the controls' margins is new. Direction: **none**; it removes a way to
       loosen a control.
    2. *Signs in the confirmation file.* Larger is better for P1 in every entry; FAMH's are losses. The lane's
       reading, confirmed: the only sensible one, and the format now says it. Direction: **none.**
    3. *Agreement of a recomputed bound:* within 1e-9 relative or 1e-12 absolute. Confirmed. Direction: **none.**
    4. *An empty `controls` block passes nothing.* Confirmed: the harder reading (no look). Direction: **against
       M1** compared with passing.
    5. *A family with no bound in P1's FAMH.* The lane counted the whole of FAMH as met when one family lacked a
       spread. Not confirmed. Now: Holm stays over the nine; the family with no bound counts as met; the others
       are still judged. The lane's reading was the harder on M1 (P1 would count more often), but it ignored
       evidence that P1 harms the other eight families, and a P1 known to be unsafe should not stop a look.
       Direction: **towards M1 compared with the lane's reading; against M1 compared with Holm over the
       families that have a bound** (fewer hypotheses would show P1's harm more easily).
    6. *Later looks and the confirmation file.* Correction 39 said "steps 3 to 6 are checked ... and the
       decision is not taken again", and step 5 is the decision. Now exact: the set, the pins, every figure of
       P1 with `p1_counts` and the evidence are checked again against the first look's freeze and entries; the
       comparison of the decision and the test for "go" are not. The lane's reading, confirmed. Direction:
       **none.**
    7. *Which rehearsal is at F.* The set digest binds it, because the rehearsal seed contains the freeze commit;
       the lines also record the commit, and `seal open` requires both. The lane used the digest alone, which
       was sufficient; the recorded commit is added so that a reader can see it. Direction: **none.**
    8. *Where a look's files are committed:* `docs/quality/evidence/`, under the four names of section 11;
       `verify` finds them by hash, as the lane built it. Direction: **none.**
    9. *Who writes the abandon line at the second 7-day check:* the look tool, with a fixed note. Confirmed.
       Direction: **none.**
    10. *Which refused completions are retried.* Correction 21 named two final causes and gave examples of the
        others. Now listed. A malformed or self-inconsistent relay answer is retried and is not a disagreement.
        The lane's reading, confirmed: no retried cause can choose a seed. Added on the critic's sign-off: "A
        record showing no push is final only when read at least 15 minutes after the round's time; read earlier,
        it is retried. A record showing a late push is final when read." The hosting service's activity record
        can lag a real push, and under Correction 15 a wrongly final "no push" would end M1's testing; nothing
        about a look depends on when its completion succeeds. Direction: **towards M1 compared with abandoning
        on a malformed answer**; **none on a verdict**, for the 15 minutes as for the rest.
    11. *The mechanism's name.* Architecture 16.2 gave the open line's `mechanism` as
        `mcs.plasticity.reading_error`, while the thresholds and confirmation files require "M1"; an open line
        with the first value would have been refused. Now "M1" in every look file and ledger line. The product
        holds the pair (`contracts.PLASTICITY_MECHANISM` = "M1" beside `PLASTICITY_CAPABILITY`), and the
        promotion check compares the result line's `mechanism` with the first and writes the improvement-ledger
        row under the second. Direction: **none.**
    12. *What a rehearsal must contain to count.* The look's own order; the four cheater arms before the `valid`
        line, each stopped by its guard; XG after the `valid` line with PG at 0; no fault of the candidate. The
        lane ran the look's order and left the rest to the harness; `seal open` now checks it. Direction:
        **none on a verdict**; a rehearsal that skips its controls no longer opens a look.
    13. *First and second look.* Decided by ledger order, as the lane built it; `seal open` now refuses names out
        of order, so order and names cannot disagree. Direction: **none.**
    14. *An arm's imports:* paths under the frozen checkout, hashes compared with the freeze through git, the
        file on disk not read. Confirmed. Direction: **none.**
    15. *Who computes the leak audit's count:* `scripts/bench_mcs_streams.py audit` at step 7 of Plan 10, into
        `mcs_leak_audit_<look>.json`, which the thresholds check compares with the entry. Nothing computed it
        before. Direction: **none.**
    16. *`verify` does not run the rehearsal again.* Confirmed, and said in section 11. Direction: **none.**

**Correction 41, dated 2026-11-30.** Made the same day, after Correction 40 was committed (`d56b275`), on three
points raised by an independent review of the look tool's code against the committed documents. Still true: no
arm and no driver existed and nothing had been scored. No margin, level, meta-range or planning effect is
changed.

41. **Three points the documents did not settle (sections 4, 8, 9 and 11; Plan 8.4, 9.1, 10 step 7, 10.1).**
    1. *A second look after an inconclusive first look whose spreads are missing.* Correction 20 takes that
       look's n_M from the first look's spreads, and the tool recorded the spreads as descriptive: if they
       could not be computed the first look still got its verdict, and the second look was then refused for a
       reason nobody had registered. Now the case is closed rather than punished. The spread is the standard
       deviation of the same per-instance differences that every gain's paired-t bound already uses; it could be
       missing only because the harness handed the tool finished conditions without the numbers behind them. So:
       "The harness returns, for each gain comparator (C1, C3, P2, W and P1), the per-instance paired differences
       on B-mixed; the tool computes from those same numbers, in one step, the gain condition's estimate and
       bounds and its spread. A gain condition therefore cannot exist without its spread. If the differences are
       missing or malformed after the `valid` line, the gain conditions cannot be computed either, and that is a
       fault on the candidate's side ("unsupported"), as before. An inconclusive first look always records its
       spreads." P1's differences are returned whether or not P1 is admissible. As a backstop that should never
       be reached, an inconclusive first look that records no spreads is not followed by a second look. There is
       no fallback to the part-2 spreads: it would make two routes to n, and which one is taken would depend on
       whether a computation failed during the look. (The first version of this item, written the same day,
       made a failure to compute the spreads itself a reason for "unsupported"; the independent critic asked
       for the case to be closed instead, and this is that text.) Direction: **none in practice.**
    2. *A condition of P1's admissibility with no bound.* By the letter of section 4, P1 was then not admissible
       ("meets" was not shown), which removed a gate in M1's favour; while in the go or no-go's projection a
       missing estimate or spread counted as met (Corrections 30, 39 and 40), which kept P1 in. The two pointed
       in opposite directions, and that was not intended. Now: at the look too, a condition of P1's with no
       bound counts as met for its admissibility. A condition with a bound that does not meet its margin still
       leaves P1 not admissible. For M1's own conditions nothing changes: no bound, no "supported". Direction:
       **against M1** (P1 gates in a case where it did not). Not expected to matter at the registered sizes: a
       rate's denominator is the same for every arm, so a condition with no bound for P1 has none for M1
       either, and the look is then not "supported" whatever P1 does.
    3. *Leak-audit sets that no scope label could test.* They counted as alarms (such a set would void a look),
       could never be "repeated", and so two of them raised Z from 4 to 5, which widens tolerances and leaves
       more tests untestable. Now they are counted apart. The threshold of "0 or 1 in 100" is of the two kinds
       together, since either voids a look. With 2 or more untestable sets, in the count or in a recount, no
       look is opened under this registration, and Z is not raised for them. With at most 1 untestable set and
       2 or more sets in all, Correction 31's rule applies to the leak alarms, and the one recount passes only
       with 0 or 1 set of the two kinds together. There is no loop: every branch ends in a look that may be
       opened, in one recount, or in no look. Direction: **none on a verdict**; against M1 in that untestable
       sets can now end the looks, where before they could be cleared by raising Z. For the record, and not as
       the registered count: the critic's own scratch count at the smallest look size (n_M = n_S = 40) was 0
       untestable sets and 0 alarms in 40 clean sets. The generator is not changed to guarantee a testable
       label, since that would change the registered draws; a test that a set of the smallest look size has a
       testable scope label is added to the list of section 11, and it changes no draw.
    - Brought up to date in the same pass: the list of section 11, now in three parts (built; being built; not
      built), and ADR-092's status paragraph, which had not been touched since Corrections 1 to 29. The other
      sentences the review quoted as stale ("is to be added", "Today the list in `final.py` lacks", "Today
      `verify` ... does not look at the result line", "it does not check that the arms loaded those files", and
      Architecture 16.5's "Not yet built") had been replaced with Correction 40.

**Correction 42, dated 2026-11-30.** Made the same day, after Correction 41 was committed (`ab8dcac`), when the
look-tool lane had finished its third pass (the review's fixes and the code of Corrections 40 and 41, in the
working tree and not yet committed) and reported four places where the documents were silent or its code went
further than they did. Still true: no arm and no driver existed and nothing had been scored. No margin, level,
meta-range or planning effect is changed, and nothing registered is loosened.

42. **Four points, and three notes (sections 8, 9 and 11; Plan 8.4, 9.1, 10.1 to 10.3; Architecture 16.3, 16.5,
    16.6).**
    1. *Which files may differ at a second look.* Architecture 16.6 said the new freeze "may differ only in the
       harness repair a void required, the second look's n, and documents", and named no files. The lane's code
       allowed, after a void, the whole measurement package but the generator and the rule, with its tests and
       scripts. Now:
       - **After an inconclusive first look: nothing but documents**, among them the thresholds file with the
         entries section 8 allows it to gain. No code, no test and no script differs. The lane's reading,
         confirmed: the candidate has been read, so nothing that runs or judges it may move.
       - **After a void first look:** documents; and, of the files under `src/neuroscifi/acceptance/mcs/`
         (never the generator `worlds/`, never `rule.py`), under `tests/acceptance/test_mcs_` and under
         `scripts/bench_mcs_`, only those named, one path per line, in the block "Second-look repairs" of
         section 11. That block is empty now. Naming a path is a dated correction to this file, made before the
         second look's rehearsal, that says what fault the void showed in that file and what the repair is.
         This covers the files that judge a look (`stats.py`, `thresholds.py`, `confirmation.py`, `seal.py`,
         `final.py`) as it covers the arms and the driver: a repair there may make the code do what this file
         registers and may change nothing this file registers. Never changed: the product files, the
         generator, the rule.
       - **Recorded.** The second look's open line carries `repair`: the paths outside `docs/` that differ
         from the first look's freeze, and the SHA-256 of the difference between the two freezes on those
         paths. `seal open` refuses a path that differs and is not in the block, and a path in the block that
         may never change.
       - **Checked by running, and reviewed** (added on the critic's ruling). "Before the second look's
         rehearsal, the repaired code is run on the first look's rehearsal set (the first freeze's rehearsal
         seed) and must reproduce the first rehearsal's `set_digest`, `arm_digests`, every condition and the
         verdict exactly; a field that differs is allowed only if the correction naming the repair lists it and
         shows that the new value is what this file registers. `seal open` refuses a second look without that
         record. The correction naming a repair is reviewed, before that run, by a reviewer independent of the
         lane that wrote the repair, who states that it changes nothing registered." Section 11 says how both
         are recorded: the replay in the second look's scratch ledger, the allowed differences in a second
         block, the review in a file whose hash the open line pins. The first rehearsal's record does hold
         `arm_digests`, for the arms that run before the `valid` line; the candidate's arms are compared
         through every condition.
       - Why the lane's wider reading is not kept: after a void the first look's set is public, and the frozen
         candidate can be run on it by anyone. A change to how a look is judged or to an arm, made after that,
         must be visible, named and reasoned before the second look, not found afterwards in a diff.
       - Direction: **against M1** (less may change; what changes is named, reviewed and shown by a run to
         leave the first rehearsal as it was); none on a verdict.
    2. *The leak audit's evidence file.* Correction 40 named it and listed its contents; only its totals were
       read. Its whole format is now Plan 10.3, and the thresholds check refuses a file that is not of that
       format, whose labels are not the fixed ones, whose sizes are not the look's, whose generator hashes are
       not the freeze's, or whose totals do not follow from its sets. The tool does not run the 100 audits
       again; anyone can, with the script, and must get the same file. Direction: **none.**
    3. *"Unchanged", for not_exercised.* Section 9 says: "'Unchanged' for not_exercised means M1 applied no
       revision in the instance." The look tool measured it as the share of B-mixed instances whose paired
       difference against C1 is exactly 0. That is not the registered quantity: an instance in which a revision
       was applied and rolled back with no reading between, or applied with no scored reading after it, has a
       difference of 0 and did apply a revision. Now: the harness returns, with the paired differences, the
       number of revisions M1 applied in each B-mixed instance, counted by the harness from the instance's
       revision rows and not reported by the arm; "unchanged" is the share of instances in which that number is
       0. And the identity is its own condition (on the critic's ruling; the first version of this item made it
       a fault, "unsupported"): an instance in which M1 applied no revision and yet differs from C1 is counted
       by the exact condition ID (zero tolerance, any instance of any family): instances in which M1 applied no
       revision and its beliefs, predictions or counts differ from C1's in any respect. ID above 0 is
       "harmful", as PG and RB. Why: it is a failure of the identity this file registers, the same class as RB
       and PG; as a fault it would be decided before harm and could mask harm that was shown, and as an
       ordinary condition "not_exercised" would hide it; as a zero-tolerance counter it is decided after faults
       and before "not_exercised". It applies to every family, so the harness counts applied revisions in every
       instance. Section 7 fixes what "differs in any respect" compares, and how ID stands beside V2 and PG.
       Direction: **against M1.** An exact counter is added before any data, which tightens the registration;
       and for "unchanged" the tool's measure could only count more instances as unchanged.
    4. *The 15 minutes, and a remote that does not show the line's commit.* The code applied Correction 40's 15
       minutes to "the hosting service has no record of a push" and abandoned at once when `git ls-remote`
       showed the branch without the line's commit. Now both are treated alike: either is final only when
       observed at least 15 minutes after the round's time, and is retried before that. A remote that does not
       yet show a commit is a different fact from a lagging record, and should not happen an hour after a push;
       but waiting costs nothing, since nothing about a look depends on when its completion succeeds, and a
       wrong "final" ends the looks at M1 (Correction 15). A completion still needs the record of a push made
       by `push_by`; the 15 minutes relax no requirement. Direction: **none on a verdict.**
    - Notes, needing no ruling and recorded so that they are not found later as surprises: `verify` compares a
      result line's `decided_by` without regard to order, because it names a set of conditions and the order
      cannot be recovered from the line; the harness receives one deep copy of the worlds for a look, and the
      tool judges with its own, so no arm can alter what it is judged on.
    - One note that is a rule: a thresholds file, a confirmation file or a leak-audit file that begins with a
      UTF-8 byte-order mark is refused. The lane's code accepted the mark and hashed the raw bytes. The files
      are UTF-8 without it, so that every tool that reads them reads the same thing. Direction: **none.**

**Correction 43, dated 2026-11-30.** Made the same day, after Correction 42 was committed (`93023bf`), when the
look-tool lane had finished its fourth pass (the code of Correction 42, in the working tree and not yet
committed) and reported seven places where this file and the Plan were silent, each with the choice it had
built. Still true: no arm and no driver existed and nothing had been scored. No margin, level, meta-range or
planning effect is changed, and nothing registered is loosened. Each item says what was silent, what is now
fixed, whether the lane's choice is adopted, tightened or rejected, and why it cannot help a candidate. Items
1, 3 and 4 were changed after the independent critic's review of the draft, the same day, before the correction
was committed; the critic accepted items 2, 5, 6 and 7 as drafted.

43. **Seven points the fourth pass needed settled (sections 7, 10 and 11; Plan 8.4, 9.4, 10 step 9, 10.3;
    Architecture 16.2, 16.5, 16.6).**
    1. *A rehearsal that did not finish.* Silent: Correction 33 spoke of rehearsals that ended void, not of a
       scratch ledger whose last line was cut short. The lane's choice: `rehearse` closes the torn ledger with
       a void marker, the marker counts as a void rehearsal at that freeze, only a new freeze clears it, and
       `rehearse` stops; a torn replay does not block the second look. **Adopted, and tightened.** The marker
       catches only a run interrupted in the middle of a write. Correction 33 says that every rehearsal run at
       F stays in the scratch ledger, and a run stopped between two lines left none. Now `rehearse` writes a
       `start` line before it draws, and a `start` with neither a `valid` nor a `void` line after it is a void
       rehearsal at F too ("interrupted"), cleared only by a new freeze. Why it cannot help a candidate: a
       rehearsal stopped in the ledger the tool is given leaves a trace and costs a new freeze. A run made
       elsewhere, or a ledger discarded, is seen by no tool; that none was made rests on the operator's record
       (section 11). Because a rehearsal at F is deterministic apart from an arm's failures, such a run can
       foretell the official one but not change it. A replay that is interrupted or torn decides nothing and is
       run again. Direction: **none on a verdict**; against M1 if anything.
    2. *An arm's result that is not JSON.* Silent: no control covered a result holding a NaN, an infinity or a
       value JSON cannot hold. The lane's choice: from a non-candidate or control arm it voids the look under
       the tool's own control "results", is not rerun and is not counted as an arm failing twice; from a
       candidate arm it is the candidate's fault. **Adopted.** The arms are deterministic, so a second run
       would give the same result; and because it is not "an arm failing twice", such a void at a rehearsal is
       cleared only by a new freeze. Why it cannot help a candidate: before the `valid` line it spends the
       look; after it, it counts against the candidate. Direction: **none on a verdict.**
    3. *How the SHA-256 of a repair's difference is computed.* Silent: Correction 42 said "the SHA-256 of the
       difference between the two freezes on those paths". The lane's choice: the hash of the text of `git diff`
       with a fixed set of options. **Rejected.** That text depends on the version of git and on settings the
       options do not fix (the diff algorithm, the number of context lines, the quoting of paths), so the reviewer,
       `seal open` and `verify` could compute three different hashes of one repair. Now: the SHA-256 of the
       canonical JSON of the list, in the order of the paths, of [path, [mode, SHA-256 of the blob] at the first
       look's freeze, [mode, SHA-256 of the blob] at the new freeze], the blob read with `git cat-file blob` and
       the mode with `git ls-tree`, null for an absent side. The differing paths are listed with `git diff
       --no-renames --name-only`, so a rename is a deletion and an addition, both of which must be named. A
       differing entry whose mode is not 100644 or 100755 (a symlink, a submodule) is refused. It names the same
       difference, a change of mode included, and anyone can compute it. Why it cannot help a candidate: it changes
       what is hashed, not what may change. Direction: **none.**
    4. *What the replay is compared on.* Silent: Correction 42 listed the fields and said "a field that differs
       is allowed only if the correction naming the repair lists it"; it did not say how a field is named, nor
       at what level and Z the replay runs. The lane's choice: the compared fields taken leaf by leaf; a name
       in the block must be an exact leaf; `decided_by` compared as a set; the replay at the first look's n,
       level and Z. **Adopted, and tightened.** Checked against the text of Correction 42: among the compared
       fields are the ones that decide a verdict, and the block as written could have excused any of them.
       Now these may never be named: `set_digest`; `verdict`; `decided_by`; anything under `comparators`; and
       the `margin`, the `kind` and the `direction` of any condition, control or admissibility entry. And,
       on the critic's ruling, because equality of what was decided on one public set says nothing about the
       look's own set and an arm's digest and a figure moving in M1's favour were left as levers: "Nor may an
       arm's digest be named: an arm's repair must reproduce that arm's digest on the first rehearsal set, so a
       comparator or control arm behaves as before wherever it did not fault. A named estimate or bound may
       differ only in the direction worse for M1: for a condition of M1, towards failing it (by the condition's
       own `direction`); for an admissibility entry of P1, towards meeting it; for a control, towards failing
       it. A spread may differ either way. `seal open` checks each direction from the first rehearsal and the
       replay, and refuses otherwise. For each named leaf the correction gives its old and new value and the
       fault that moves it, and the review's statement is: "This repair changes nothing registered; each named
       figure moves only because of the named fault, and only in the direction this file allows."" That
       replaces the review file's fixed statement of Correction 42 ("This repair changes nothing registered."):
       the tool now requires the longer sentence, exactly. What may be named, each as an exact leaf: the
       estimate or a bound of a condition, a control or an admissibility entry, and a spread. Why it cannot
       help a candidate: whatever a repair moves, the first rehearsal must come out as it did, on the same set,
       with the same arms' digests, the same gating comparators, the same verdict and the same deciding
       conditions at the registered margins, and a figure can move only against M1. The cost, said plainly: a
       fault whose honest repair would change what the first rehearsal decided, or would favour M1 on that
       set, is not repairable under this registration, and it ends the looks at M1; that is accepted, because
       after a void the set is public. Direction: **against M1.**
    5. *What the two blocks may hold.* Silent. The lane's choice: refused are a named path that does not differ
       between the freezes, a block that is not empty after an inconclusive first look, a differences block
       with no repaired path, and a differences entry that is not a compared field. **Adopted**, with two
       more refusals: an entry that may never be named (item 4), and a line repeated in a block. Why it cannot
       help a candidate: each refusal removes a way to register a permission that nothing uses. Direction:
       **none.**
    6. *The leak audit's evidence file.* Plan 10.3 said "The last count's `generator` hashes are those of the
       generator at the freeze", and check 4b named "the version `seal open` records". The lane's choice: in a
       recount that is not a corrected generator both counts' generators must be the freeze's; 4b compares
       with the numpy running when `seal open` runs. **Adopted**: after a raised Z the generator is the same
       for both counts, and the version the open line records is the one running. Why it cannot help a
       candidate: no arm is run for the audit, and the check is stricter than the text was. Direction:
       **none.**
    7. *Smaller points*, all **adopted** as built. Of the review file's `reviewer` and `reviewed_at` the tool
       requires only that they are not blank: it can check no more, and section 11 already says that the
       reviewer's independence rests on the record. ID counts an instance once even when both of its tests
       hold. The first rehearsal's ledger and output must be committed in the new freeze when `seal open`
       runs: the replay is compared with them. The open line's `repair` is `{}` when nothing was repaired. The
       harness gains one call, `identity`, which gives for every instance of every family M1's applied
       revisions, counted from the revision rows, and the identity digests of M1 and of C1; and the output
       file holds `figures` (the per-instance paired differences, the applied revisions, the identity
       digests), so that `verify` computes the gains, "unchanged", ID and the spreads again. Why none of these
       can help a candidate: they add checks and records and remove none. Direction: **none.**

**Correction 44, dated 2026-11-30.** Made the same day, after Correction 43 was committed (`a979086`), when
Wave 1's measurement (lanes 1-B and 1-C) and the source relation (lane 2-B) had been built and independently
reviewed. Its text was drafted by the independent critic, in its ruling on the author's draft of the
Architecture's changes for those lanes, and adopted by the main session. Verified by the author when it was
written: no arm, no driver and no benchmark script exists (`src/neuroscifi/acceptance/mcs/` holds the look
tools and the generator only); nothing has been scored; and the look ledger
(`docs/quality/evidence/mcs_final_uses.jsonl`) is empty, so no level has been spent on any claim. No margin,
level, meta-range or planning effect is changed.

44. **Track S withdrawn; four registered statements brought into line with built code (sections 9 and 13; Plan
    8.4, 9.4, 14; Architecture 7.2, 13).**
    1. *Track S.* Said (section 9; Plan 8.4): "four confirmatory claims in the programme (M1, the source
       relation, re-testing, the integrated system), 0.0125 each"; Plan 14 row S gave its hypothesis and a
       margin of 0.03 on true support lost. Now: track S is withdrawn before its preregistration. No look is
       opened, no level is spent, and no verdict is stated. The finding, from development: the built relation
       (`webcortex/independence.py`, in shadow) cannot return `independent`, since no positive evidence of
       independence exists in what the product holds. The strict rule would therefore hold every admission
       that rests on corroboration alone, and the registered margin on true support lost could not be met. The
       0.0125 named for S is not reallocated: M1, re-testing and the integrated system keep 0.0125 each. The
       track may be reopened only if a source of positive evidence is built and stored, under its own
       preregistration. Direction: **none on M1.**
    2. *Code before preregistration.* Section 13 and Plan 14 say each later track is preregistered before its
       code. The relation's code was built in shadow on 2026-11-30 (lane 2-B), and its behaviour was measured
       before any preregistration of the track: shadow counts on the existing source worlds (695 of 695
       admissions held), through the real orchestrator (9 of 15), and on 1,076 random cases. Those three
       figures are the lane's and its independent reviewer's, who ran them; the author of this file did not.
       This is a departure from section 13, disclosed here. Any later preregistration of a track on the
       relation states it, with every figure seen, and cannot claim to precede its code. A descriptive
       measurement of the dependence classes (true copies joined, honest pairs joined wrongly) may run on
       public development source worlds only. It is labelled development, states no verdict, and counts toward
       no claim.
    3. *Control V5 (Plan 9.4).* "Differs by exactly 0 on every instance and metric" compares the metrics of
       Plan 7 and each instance's identity digest (as ID defines it). The results of a sweep or a forget, the
       meta table and the MCS tables are not compared: with `mcs_observe` on they differ by design
       (Architecture 13, S2). Direction: **none**; it names what was compared.
    4. *Architecture 7.2 and 13, S2, both registered by reference.* 7.2 now adds that the ledger's Brier score
       of `reading.next` reads the readings in order, while M1's scorer uses the log score, a function of the
       two counts alone (section 1, step 1, unchanged). S2 now states exactly what differs with `mcs_observe`
       on. Neither changes what M1 computes or what a control compares on the belief surfaces. Direction:
       **none.**

**Correction 45, dated 2026-12-01.** Parts A and B carry the rulings of the independent reviewer of M1's core, who
checked each point against the readers' code and approved the readers. Parts A, B and C.8 were then changed by the
independent critic's ruling on the draft, which the main session adopted. Made after Correction 44 was committed
(`63c2201`), when the lane building M1's database readers (`mcs/plasticity.py`, in the working tree, uncommitted)
found section 1 of this file and Architecture 7 saying different things about what M1 computes on. Each difference
is decided here and not assumed. Where the registered words and the product agree, the mechanism under test is the
product's; the convention of taking the reading harder on the mechanism applies to how a look is judged, not to
redefining what is judged. Verified by the author when it was written: no arm, no driver and no benchmark script
exists; nothing has been scored; the look ledger is empty. Nothing was run on any generated world for this
correction (the reviewer's runs were on staged journals, not on worlds), so where the size or the direction of a
difference could only be known by running, the entry says that it is not known. No margin, level, meta-range or
planning effect is changed.

45. **What M1 computes on; the pinned files; an unfinished rehearsal (sections 1 and 11; Architecture 2, 7.2,
    7.4, 12.4, 16.2).**

    *A. Section 1 against Architecture 7.* Section 1 named Architecture 7 as part of this registration and, in
    its own item 2, fixed the score "under the model the product applies". Read with item 2, the short words of
    items 1 and 3 have one coherent reading, the Architecture's, which `daf0107` already defined ("segment":
    since the latest confirmed change of the scope or of the mechanism; the pool of 7.4 word for word). So
    "this file governs" resolves nothing here: these entries remove a contradiction inside section 1. The
    readers were written to the Architecture's text before this correction, and no result of any world informed
    either. In each case below the registered verdict is computed under the Architecture's text, which is also
    what the product does, and section 1 is brought into line. Items 1 and 2 are a clarification, not a change
    of the registered mechanism; where a direction is given as "not known in sign", no reading exists that is
    provably worse for M1 and still the registered mechanism.

    1. *A scope's data (item 1).* Said: the scope's corrected readings "since its last confirmed change".
       Architecture 7.2: the readings of the scope's current segment, "exactly what `beliefs._aggregate`
       tallies", that is since the latest confirmed change of the scope or of the mechanism. Now: item 1 says
       that. Why: the product predicts a corrected reading as the mechanism's bit XOR the scope's hidden bit.
       Across a confirmed mechanism change the mechanism's bit flips, so counts that span one do not come from
       one hidden bit, and the closed form of item 2 is not the product's likelihood there. The anchor, which
       the reviewer confirmed by running: the table's segment is the segment of the ledger's own count
       (`ledger.prequential`: the same n, ones and zeros for every scope on its staged journals). Can the two
       give different numbers on the registered worlds: only in an instance where a mechanism change is
       confirmed. The worlds generate none
       (one epoch; reference roots pin the mechanism), so it takes a false mechanism alarm that the simulated
       owner confirms. How often that happens is not known without running. Direction: **not known in sign;
       not a loosening.** A confirmed mechanism change costs M1 every scope's counts and ends its open
       proposals, which is against it; it also keeps readings from two mechanisms out of one count.
    2. *The pool (item 3).* Said: Λ is the sum "over the individual's other scopes". Architecture 7.4: every other
       camera-root or partner scope "that has at least one reading in its own current segment, is not the scope a
       change is currently suspected in, and has no open question", and "in any epoch". Now: item 3 says that,
       "in any epoch" included (it changes no number on the one-epoch worlds; it is the registered text). Can
       the two give
       different numbers: for a scope with no reading, no (its score is 0 for every value, exactly 0 in floating
       point as the reviewer confirmed, and it adds no reading; under variant V6, where the number of pool scopes
       enters, Correction 36 already fixed that only scopes with a reading count). For a scope suspected of a
       change or with an open question, yes, wherever scopes change, which is most of B-mixed; by how much and
       which way is not known without running. Direction: **not known in sign; not a loosening.** The exclusion is
       the registered text of 7.4 and mirrors item 6, which already leaves the same readings out of the forward
       test.
    3. *The gates (items 4, 6 and 8).* Said: "at least 4"; "at ln 5 or more"; "at -ln 5 or less"; "at odds of
       8". Correction 35 fixed the exact inequalities with the band β = 1e-9, and section 7 carries them; section
       1 still had the old words. Now items 4, 6 and 8 give them: a deficiency opens when ln Ω > ln 4 + β and
       closes when ln Ω ≤ β; `supported` when F > ln 5 + β; `unsupported` when F ≤ -ln 5 + β; rolled back when
       R ≥ ln 8 - β. Can the two give different numbers: only for a statistic within 1e-9 of its threshold
       (Correction 35 names the two families of states where that happens). Direction: **against M1, by an
       amount too small to measure**, as Correction 35 said.
    4. *Three silences of Architecture 7.4 and 7.6, filled by the readers, each adopted as the literal reading
       of the registered text. The reviewer confirmed that each is what the code does: the detector names
       "mechanism", which matches no camera or word scope, and a rival named inside a question is not
       excluded.*
       - *A suspected mechanism change names no scope.* 7.4 excludes "the scope a change is currently suspected
         in"; a suspected change of the mechanism is in no scope, so it removes no scope from a pool, and by
         the same words it pauses no forward test. What protects against a real one: no revision is applied
         while any question is open in the epoch (item 7), and a confirmed mechanism change ends every scope's
         segment and with it every open proposal (item 1 as corrected). Can it differ from the other reading
         (every scope treated as suspected): only while a mechanism change is suspected, which in the registered
         worlds is always a false alarm; how often is not known without running. Direction: **towards M1 if
         anything, compared with that other reading** (M1 keeps counting through a false mechanism alarm). It
         is kept because it is what the registered words say and what the product does; the other reading is
         a different mechanism and is not introduced by a correction.
       - *An open question is a question whose own scope is the scope.* The rival named inside an
         ambiguous-change question ("was it X or Y?") has no question of its own and is not excluded from a
         pool, nor is its forward test paused. Can it differ from the other reading (the rival excluded too):
         yes, wherever such a question is asked; how often and which way is not known without running.
         Direction: **against M1 if anything, compared with that other reading**: if the change was in the
         rival, its readings after the change stay in pools and in its own forward test, where they read as
         noise. The reading that would shield M1 from that is not taken by a correction. "Open" means that
         the question's `resolved_at` is NULL, as `executive.pending()` reads it: a question unanswered past
         its seven days still counts as open until the next recorded decision expires it.
       - *Readings pooled from a linked earlier epoch stay out of M1's score.* Architecture 7.2 says so. The
         registered worlds have one epoch per instance, so this **cannot change a number on them**. Direction:
         none.
    5. *Architecture section 2* showed `table(db)` and `candidate(db, scope)` without the variant, which is a
       required keyword argument (Correction 36), and did not say that the readers take their counts and their
       suspected scopes from the belief path's own functions. It says both now. Direction: **none.**
    6. *Recorded, so that nothing above is read against it.* A sparse scope beside noisy neighbours can be
       named a candidate from the pool alone: the reviewer staged a scope with counts (3, 0) that was named at
       0.20 at odds of 95. That is the registered behaviour of Architecture 7.4 (its table of cases says so),
       and it is not being "adapted on noise" in the sense of 7.7: a move still needs the scope's own forward
       readings, at least 3, and 14 agreeing readings refute the candidate. The proposed owner sentence "a
       change is rarely suggested before about 20" (section 12; Architecture 7.14) has no measured figure
       behind it, and a pool-named candidate can be proposed after a few of the scope's own readings. The
       figure is measured on development worlds after the mechanism's commit, and the sentence is corrected to
       it, before the owner is asked to confirm the wording.

    *B. The pinned product files.* The mechanism's readers import `neuroscifi.mcs.lineage` (for scope digests)
    and `neuroscifi.instance.beliefs` (for the counts and the change detector) at module level, so the look
    tool's hand-written list (`mcs/__init__.py`, `contracts.py`, `registry.py`, `plasticity.py`,
    `instance/beliefs.py`) is no longer every file on M1's path. The list is now derived. The rule, as the
    independent critic ruled it (the reviewer of M1's core had recommended part (a); the critic added part (b),
    the isolation and the versions):

    The pinned product files are the union of (a) every `neuroscifi` module in `sys.modules` after `import
    neuroscifi.mcs.plasticity` in a fresh interpreter, and (b) every module under `src/neuroscifi/` outside
    `acceptance/` that the M1 arm reported importing at the rehearsal at the freeze (Correction 40's report), so a
    module imported lazily on M1's real path, and the modules that write M1's input data, are pinned. Both are
    derived in isolated mode (`python -I -B`, an empty environment but a fixed list, and a fresh
    `PYTHONPYCACHEPREFIX`), so no environment variable and no stale bytecode can change what is loaded; the same
    applies to every arm at a look. (Correction 46 gives the isolated mode as it runs: `-S` is needed as well, and
    the bytecode directory is given by `-X pycache_prefix`.) The freeze records the Python version and platform
    beside numpy, and a look at another Python minor version is refused. Promotion needs every pinned file, these
    included, to hash as at the look; a change to any of them after a look means a new look before promotion.

    Part (a) today is 18 files (the reviewer's run in a fresh interpreter and the author's static scan of
    module-level imports agree):

    - M1's own: `mcs/__init__.py`, `mcs/contracts.py`, `mcs/registry.py`, `mcs/plasticity.py`;
    - on M1's path, their code run or their constants read while M1 computes: `mcs/lineage.py` (scope digests,
      the table's keys); `instance/beliefs.py` (the tallies, the confirmed changes, the detector);
      `instance/schema.py` (`has_consolidated`); `instance/store.py` (`birth()`, the digest's salt);
      `instance/errors.py`; `lab/source_groups.py` and `lab/core.py` (the detector's reference likelihood,
      `BODY` and `STATES`, which decide which scope is suspected and so who is in each pool);
    - the package files `neuroscifi/__init__.py`, `instance/__init__.py`, `lab/__init__.py`;
    - imported at module level and not on M1's path, pinned all the same by the rule: `graph_store.py`,
      `inputfiles.py`, `instance/datasets.py`, `lab/graph_bench.py`.

    Part (b) cannot be listed before an M1 arm exists. It is what brings in the files that write M1's input
    data in the product (`instance/evidence.py`, `instance/governance.py`, `instance/executive.py`) and any
    module imported inside a function on M1's real path: each is pinned once the M1 arm imports it at the
    rehearsal. What the list still does not cover: a product module that no M1 arm imports and that importing
    `neuroscifi.mcs.plasticity` does not load. Such a file cannot change a number M1 produces at a look, since
    no arm ran it.

    The order of events:

    1. The whole mechanism (readers, lifecycle, limits, sentinel and the belief hook in `instance/beliefs.py`)
       is committed, with the identity matrix of Architecture 13 passing against the pinned baseline.
    2. Development runs find faults only; implementation choices are listed in part 2.
    3. Part 2 and the thresholds file are committed; the confirmation and its file follow.
    4. At the freeze F1 the rehearsal runs and the pinned list is derived from F1 and from the rehearsal,
       recorded in the rehearsal's output and pinned by the open line.
    5. From the first open line on, no pinned file changes. At a second look or a replication the list derived
       again must equal F1's, file for file and hash for hash, or the look is refused.

    "Evaluated again at each freeze" means: freely before the first open line, as a check of equality after it.

    Direction: **against M1** (more files are held fixed, and promotion becomes harder: a change to any pinned
    file after a look means a new look before promotion).

    *C. From the look tool's review (its fifth pass is committed, `85ae031`; a sixth is being built).*

    6. *An unfinished rehearsal.* Correction 43 said in its heading "A rehearsal that did not finish is a void
       rehearsal at F", and in its sentence "a `start` with neither a `valid` nor a `void` line after it". A
       rehearsal stopped after its `valid` line and before its result line was therefore not counted. Now, by
       the stricter reading: a `start` with no result line and no `void` line after it is an unfinished
       rehearsal, a void at F ("interrupted"). Direction: **none on a verdict; against M1 if anything** (one
       more way to need a new freeze).
    7. *A torn `start` line.* Silent. As built: the fragment is charged to the run of the last `start` before
       it. When that run is a replay it does not count against the second look. A torn `start` means the
       process stopped before it drew anything, so nothing of a rehearsal exists to be judged. Direction:
       **none.**
    8. *Three more rules* (whether they are built is said only in section 11's list)*:* the first rehearsal's
       `valid` line must equal
       the `set` stored in the output that the open line pinned; `verify` runs the replay's comparison again on
       the committed replay (the fields, the names that may never be named, the directions); and a path that
       is not valid UTF-8 may not differ between two freezes. Direction: **none on a verdict**; each adds a
       check.

**Correction 46, dated 2026-12-01.** Changed by the independent critic's ruling on the draft, which the main
session adopted, in items 2, 4, 6, 7 and 8: the critic accepted items 1, 3 and 5 as drafted, accepted 2, 4, 6
and 7 with additions, and rejected the third point of item 8, which is replaced. Made after Correction 45 was
committed (`7d9e58b`), when the look tool's sixth and seventh passes (`e714250`, `a50b177`: the derived list of
pinned files is built) and M1's readers (`3a8f415`) were committed, and the lane building the tables of Wave 4
(migration 23, in the working tree, uncommitted and under independent review) reported what it had to settle.
Part A comes from the independent review of the look tool's seventh pass; part B carries rulings of the main
session on the Wave 4 tables. Verified by the author when it was written: no arm, no driver and no benchmark
script exists; nothing has been scored; the look ledger is empty. Nothing was run on any generated world for this
correction, and the generator's code was not read for it. No margin, level, meta-range or planning effect is
changed. What is only a change of the Architecture, in text this registration does not incorporate, is not here:
it is in the Architecture's section 20, under the same date.

46. **How an arm is isolated; four points of the look; what the Wave 4 tables store, and what a forget ends
    (sections 10 and 11; Plan 9.4, 10.2, 11; Architecture 3.1, 3.3, 7.5, 7.6, 7.11, 12.4).**

    *A. From the look tool's seventh pass.*

    1. *The isolated mode, as it runs.* Said (Correction 45, part B): "isolated mode (`python -I -B`, an empty
       environment but a fixed list, and a fresh `PYTHONPYCACHEPREFIX`)". Now, as built: an arm, and the
       derivation of the pinned list, start as `python -I -B -S -X pycache_prefix=<a fresh directory>`, with an
       environment of exactly six variables at fixed values (`PATH=/usr/bin:/bin`, `LANG` and `LC_ALL`
       `C.UTF-8`, `TZ=UTC`, `HOME` and `TMPDIR` each a fresh empty directory), on a tree taken from the freeze
       commit with `git archive`, with the interpreter's site-packages appended after that tree and no `.pth`
       file processed. Why the words change: `-S` is necessary, not only stricter. The independent reviewer ran
       `python -I -B` without it in this project's environment, and it loaded `neuroscifi` from the working
       tree, through the `.pth` file of the editable install: the code under test would not have been the
       freeze's. And `-X pycache_prefix` stands in for the environment variable because `-I` ignores every
       `PYTHON*` variable, so the variable Correction 45 named would have done nothing. Why it cannot help a
       candidate: it only removes ways for code that is not the freeze's to be loaded. Direction: **none on a
       verdict.**
    2. *A new own control, "isolation".* Silent. Now: every arm reports the isolation it started in. A
       non-candidate or control arm whose report is not the one the tool expects voids the look, under the
       tool's own control "isolation" (a new cause of a void, as "results" was in Correction 43); a candidate
       arm whose report is not is the candidate's fault. A void for it at a rehearsal is not an arm failing
       twice, so only a new freeze clears it. "isolation" and "results" join the means that the paragraph on a
       void on demand names (section 11, from Correction 22): "for instance by making an arm fail twice, or by
       starting the look in an environment that fails the checks 'results' or 'isolation'". Direction: **none
       on a verdict**; one more way to a void before the `valid` line, and one more way for a candidate to
       fault after it.
    3. *What the confirmation file pins.* Said (Plan 10.2): `pins.product_sha256`, "the hashes of the
       mechanism's files". Now: the hashes of part (a) of the pinned list (Correction 45: the modules loaded by
       importing `neuroscifi.mcs.plasticity` in a fresh interpreter), and `seal open` compares them with part
       (a) derived at the freeze. Part (b), the modules the M1 arm reports importing at the rehearsal, cannot
       exist when the confirmation runs, which is before the rehearsal. Direction: **none.**
    4. *Where a look can be reproduced.* Said (Correction 45): the platform is recorded, and not compared.
       Added: the generator's random streams are the same on every platform, but the floating-point results
       of `exp` and `log` can differ in the last bit between platforms. So a set's digest drawn again by
       `verify`, and a replay compared field by field, are guaranteed to reproduce only on the same platform,
       the same Python minor version and the same numpy. `verify` is to be run on the recorded platform. A
       mismatch elsewhere reads as "does not hold" (`verify`) or as a refusal (a replay), which is the safe
       direction: nothing passes that should not. An open line without its `python` field is refused.
       `final look` refuses unless the running platform, Python minor version and numpy are the rehearsal's.
       Direction: **none on a verdict.**
    5. *What rests on trust here*, confirmed by the reviewer and added to the trust paragraph of section 11:
       - **The harness's own report.** An arm reports its isolation and the modules it imported. An arm that
         reports an isolation it did not use, or fewer imports than it made, cannot be detected by the tool.
         The harness's code is pinned with the measurement package and is reviewed; that is the guard.
       - **The mechanism hiding a module.** Code of the mechanism that removed an entry from `sys.modules` or
         rewrote a module's `__file__` would keep that module out of the import list. Nothing mechanical finds
         that; it rests on the review of the mechanism's code.
       - **An unpinned product import by M1 at a look** is found, and is the candidate's fault.
       - To be built: `verify` checks an open line's pinned list only once the look has a result line; it is
         to check it for every completed look.

    *B. The tables of Wave 4 (migration 23).* Architecture 7 is part of this registration, and three of its
    sentences are touched: 7.5 ("The exclusions are read from the scope's own proposal rows of the segment"),
    7.6 (how a forward test ends) and 7.11 ("the proposal carries a preview"; "`nsf mcs rollback ID`").

    6. *No pool-derived number is stored (ruling R1, built).* Said (Architecture 3.1): a deficiency's `measure`
       holds "the odds, the counts", and a proposal's `basis` holds "the preview"; (7.11) "the proposal carries a
       preview computed before the owner decides". A deficiency's odds use the pool, that is every other scope in
       any epoch (7.4), and the preview holds other factors of the epoch. Stored, both would outlive a forget of
       those other scopes: the lane staged it (a scope's odds were 3.48 with a since-forgotten scope in its pool,
       and 6.30 without it). Now: each JSON column holds a fixed list of keys, enforced by the database, and none
       is derived from another scope: `mcs_deficiencies.measure`: a, b, segment_start, to_index, variant;
       `mcs_proposals.basis`: a, b, segment_start, forward_score, last_a, last_b; `mcs_proposals.history`: state,
       at, by, reason, state_version, outcome; `mcs_profiles.basis`: a, b, segment_start. The odds, the pooled
       prior, the posterior and the preview are computed on read, from the readings held then. What the owner
       approves is the change of value (scope, parameter, from, to). The preview is recomputed at the approve step
       and shown with its result; it decides nothing. The apply-time checks of section 1, item 7, decide. Why it
       cannot help a candidate: no number M1 decides on changes; the gates were always computed from the live
       counts, and the preview decides nothing (Architecture 12.2). Direction: **none.**
    7. *A reading that leaves an epoch ends that epoch's open proposals (ruling R2, built).* Said: Architecture 3.3
       deleted every row "of a scope ... when any reading of that scope is forgotten"; 7.6 ended a forward test "at
       a bound or when its basis goes away". The forward state (the forward score and the counts at the last
       counted pass) uses only the scope's own counts, but which passes were counted depends on other scopes:
       readings are skipped while the scope is suspected of a change or has an open question, and suspicion comes
       from the epoch's detector, which reads every scope. Now: when a learning reading leaves an epoch (an owner's
       forget, or an expiry that does not keep it as a consolidated reading), or the epoch is forgotten, **every
       non-terminal proposal of that epoch and of an epoch linked to it is deleted in the forget's transaction,
       whatever its scope.** That includes a `supported` proposal waiting for the owner and an `applied` one; an
       applied proposal's profile stays in force, and its `proposal_id` then names the `ended` row described below
       (the id is random and carries nothing). Deficiencies (their own counts only), profiles and terminal
       proposals of the other scopes stay. The lifecycle's next pass drafts again from the open deficiency, with a
       new naming point, and the forward test starts afresh. A non-terminal proposal deleted under this rule leaves
       a terminal row in the state `ended`, holding only its scope, parameter, `to_index` and the scope's own
       reading count when it was named; nothing derived from another scope. Its `to_index` is excluded for the rest
       of the segment, as after `unsupported`, unless the proposal had reached `supported` (a supported candidate
       drafted again must pass a new forward test, which can only cost M1). The `ended` row counts toward every
       limit of 7.9 that counts proposals, and toward the reversal rule, as the proposal did. Why the `ended` row
       (the critic's finding): as first drafted, the rule opened a way around `unsupported`. A forward test
       drifting towards -ln 5 was deleted by any forget or unkept expiry in the epoch, the next pass drafted the
       same index again from the open deficiency, nothing excluded it, and its test began again from 0; and the
       deleted proposal left the limits of 7.9 as well. What stays of another scope, said plainly: the grid index
       `to_index` and the fact that a deficiency is open; one grid index and one state word in a profile or a
       terminal proposal; the write counters `opened_state_version` and `applied_state_version`, which say how many
       writes came before, not what another scope held; the dates and write counters in each row's `history`, its
       `from_index`, and a terminal proposal's state word, which is itself a consequence of which passes were
       counted, and is kept because the exclusions of 7.5 need it. And one count: `mcs_counts.removed_by_forget`
       reveals no forgotten content, but it said how many proposals were in flight, and it rose on expiry, which is
       not a forget. It is now two words, `removed_by_forget` and `removed_by_expiry`, each raised once per event,
       not once per scope whose rows went.
       - *The cost.* Where readings are not kept after they expire (consolidation off, or the cap on
         consolidated readings reached), readings leave continuously, each loss ends every forward test of the
         epoch, and so no forward test there can complete: **M1 never adapts on such an individual** (made a
         rule by Correction 47, item 2: there M1 names no candidate and drafts no proposal). That is
         the limitation the ledger already has there (Architecture 3.3; KNOWN_LIMITATIONS 9).
       - *On the registered worlds* (one epoch per instance) this changes a number only if the driver forgets
         a reading or lets readings expire without keeping them. Whether it does is to be confirmed by the
         harness lane when the driver is built; it is not known today, and the generator was not read for it.
       - Direction (as Correction 47 rewrote it; the first version ended "no deletion can give a candidate a
         second chance", which is false for a loss in the scope itself): **Against M1 for a loss in another
         scope of the epoch**: a test in progress, or a supported proposal waiting, is lost, and a candidate
         whose test was cut short is excluded for the segment unless it was already supported. A loss in the
         scope itself, or the catch-up after older software, deletes the scope's exclusions and counted
         proposals with everything else, and so can give a refuted candidate one fresh test. Each such test
         must still be earned on new readings, with the bound of 1/5 per named candidate (Architecture 7.7),
         and every move still needs the owner's approval.
    8. *What follows for the rules of 7.5 and 7.11, so that R2 loosens nothing.* The proposal row of an applied
       revision can now be gone while its profile is in force. Therefore:
       - a profile is rolled back from its scope, not from its proposal: the owner's `nsf mcs rollback` and the
         sentinel both name the scope and parameter (7.11 said "`nsf mcs rollback ID`");
       - the exclusions of 7.5 that concern a rollback (a value rolled back by the owner, or twice by the
         regret check, is excluded for the segment) are read from the scope's profile revisions, which stay;
         those that concern a refuted or rejected value are read from its terminal proposals, which stay too.
         So a deleted proposal cannot bring an excluded value back;
       - The limits that count a scope's proposals read every proposal row of the segment, the `ended` rows
         of item 7 included, so a forget in another scope cannot erase a proposal from a limit; a loss in the
         scope itself erases the scope's proposals, and the limits count again from nothing. (The draft of
         this point let a deleted proposal drop out of the limits in the product; the critic rejected that.
         Correction 47 then narrowed the sentence, which had said "a forget cannot erase a proposal from a
         limit".)
       - Direction: **none**; each keeps a registered rule in force through a forget.

**Correction 47, dated 2026-12-01.** Made after Correction 46 was committed (`3c4cc6a`), when the independent
reviewer of the Wave 4 tables (migration 23, in the working tree, uncommitted) showed that two sentences of
Correction 46 are false as built. Its text is the independent critic's ruling, adopted by the main session; the
author put it in this file's form and changed no rule in it. Verified by the author when it was written: no arm,
no driver and no benchmark script exists; nothing has been scored; the look ledger is empty. Nothing was run on
any generated world for this correction. No margin, level, meta-range or planning effect is changed.

47. **What a scope's own loss does; where M1 runs; six smaller points (sections 1, 11 and 12; Architecture 3.1,
    3.3, 7.5, 7.9, 7.10, 7.11; ADR-091).**

    1. *Two sentences of Correction 46 were false.* Item 7's direction said "no deletion can give a candidate a
       second chance", and item 8 said "a forget cannot erase a proposal from a limit". Both are true for a
       reading that leaves another scope of the epoch, which turns that scope's open proposals into `ended`
       rows. Both are false in two cases.
       - (i) *A learning reading of the scope itself leaves* (the owner's forget of one of its readings, or its
         own reading expiring unkept). ADR-091 decision 3 then deletes every MCS row of the scope: its
         `unsupported`, `rejected` and `ended` rows, its exclusions, the proposals the limits of 7.9 count, and
         its profile revisions, so the scope returns to the shipped value. The scope starts again from nothing.
         A candidate refuted before can be named again, and tested again on new readings.
       - (ii) *The catch-up after older software forgot.* The deletion log of older software does not say which
         scope lost the reading, so the catch-up deletes every scope of the epoch dated before the loss whole,
         with the same consequence for each.

       The privacy contract decides both cases: a row that records a test which used a forgotten reading is a
       derivative of it, and is not kept. Now item 7's direction reads: "Against M1 for a loss in another scope
       of the epoch: a test in progress, or a supported proposal waiting, is lost, and a candidate whose test
       was cut short is excluded for the segment unless it was already supported. A loss in the scope itself,
       or the catch-up after older software, deletes the scope's exclusions and counted proposals with
       everything else, and so can give a refuted candidate one fresh test. Each such test must still be earned
       on new readings, with the bound of 1/5 per named candidate (Architecture 7.7), and every move still
       needs the owner's approval." Item 8's third bullet reads: "...so a forget in another scope cannot erase
       a proposal from a limit; a loss in the scope itself erases the scope's proposals, and the limits count
       again from nothing." Direction: **towards M1, compared with the two sentences as they stood**, which
       claimed more than the built rule gives; the rule itself is not changed by this item.
    2. *Where M1 runs.* On an individual whose expired readings are not kept (consolidation off, or no room left
       under `max_consolidated_rows`), M1 names no candidate and drafts no proposal. From the moment that becomes
       true, every non-terminal proposal of the individual is ended as in Correction 46, item 7, and `nsf mcs
       status` says plainly that M1 does not adapt on this individual and why. Profiles in force stay, under the
       regret check, until a loss of the scope's own reading deletes them. Why: there, readings leave continuously,
       so the scope's own losses would repeatedly erase its exclusions and let a refuted candidate be tested again,
       for instance on each new burst of readings. This was already the practical effect (Correction 46: "M1 never
       adapts on such an individual"); it is now a rule the lifecycle enforces. The registered claim (section 12)
       covers individuals that keep their expired readings. On the registered worlds the driver, which is not
       built, is to use the defaults (consolidation on; a cap of 1,000,000 consolidated readings against at most
       about 4,200 readings per instance) and to forget nothing; the harness lane confirms both when the driver is
       built, and if either fails, a look is not opened until this file says what changes. Direction: **against M1;
       no registered number changes.**
    3. *Smaller points, as built.*
       - (a) An `ended` row keeps `outcome` = 'supported' when the proposal had reached `supported`, `approved`
         or `applied`, and is NULL otherwise (Architecture 3.1's "outcome NULL" is corrected). A proposal that
         reached `supported` and went back to `experimenting` before it was ended counts as not supported, and
         its index is excluded. Direction: **against M1.**
       - (b) The value in force is the index of the scope's latest profile revision, whatever its state: a
         rollback revision carries the index it returns to, and a reset carries the default (as 7.10 and 7.11
         read). Direction: **none.**
       - (c) A link ends forward tests one hop away. A loss in epoch A ends the tests of an epoch that continues
         A, not those of an epoch that continues that one, because the belief path pools only the linked
         epoch's own readings. Direction: **none.**
       - (d) A restore from an archive taken before a proposal existed drops that proposal's row, and with it
         its exclusion, as the restore always dropped later `unsupported` rows. Exclusions are not carried into
         a copy as holds are: an exclusion records a test on readings the copy does not hold, and a hold is a
         suspension that a restore must not lift. A restore is the owner's own act; like the owner's forget, it
         can give a refuted candidate at most one fresh test, earned on new readings. Direction: **towards M1
         if anything**; it happens only by the owner's act, and never in a look.
       - (e) `seal open` and the look refuse a platform other than the rehearsal's. The platform is compared as
         one string: operating system, architecture, C library and its version, and the CPU features numpy was
         built for and uses. A look on another computer with the same string is allowed; with another string,
         the rehearsal is run again there first. Direction: **none.**
       - (f) The direction check of Correction 43 compares the computed values as they are. A move made only by
         rounding, for instance a bootstrap bound that moves one step the wrong way when the true move is about
         1e-12, is refused like any other move in the wrong direction. That is the safe side, and no tolerance
         band is added, since a band would let small moves that favour M1 through. Direction: **against M1,
         negligible.**
    4. *Brought into line with these, on the critic's ruling:* ADR-091 decision 3 gains "For M1 this includes
       the scope's exclusions and the proposals its limits count (PREREGISTRATION, Correction 47)."; the
       wording of a positive result in section 12 gains "on individuals that keep their expired readings"
       after "in mode `propose`"; and Architecture 20 has rows for the "outcome NULL" fix and the one-hop link
       rule.

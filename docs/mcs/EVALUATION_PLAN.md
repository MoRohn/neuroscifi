# MCS evaluation plan (deliverable H: the plan)

Status: 2026-11-30. Wave 0 of the Metaplastic Cognitive System (MCS) programme. **A plan: nothing in it has been
run.** The only computations behind it are the arithmetic shown in sections 5 and 8. It is the experimental
design after the adversarial review of 2026-11-30 and the owner's three answers, and it agrees with
[ARCHITECTURE.md](ARCHITECTURE.md) (cited as "Architecture") in every particular; where the two earlier drafts
contradicted each other, section 16 says which side stands. The commitments made from it are in
[PREREGISTRATION.md](PREREGISTRATION.md). Baseline figures are in [BASELINE.md](BASELINE.md).

Edited on 2026-11-30 and 2026-12-01 to agree with Corrections 1 to 47 of the preregistration (the
FM bound and B-correct's size, A1's role, the look's lines, exclusions, the thresholds file, the placebo-grid arm,
a void replication, bounds for rates; and, after an independent critic's review of those, the n of a second look,
what `seal open` checks, the leak audit's false-alarm rate, no replacement of instances; and, on a third pass, P1
in the go or no-go, the confirmation file, the corrected arithmetic floor of the forward test and the band at a
gate's threshold). Each changed passage names its correction.

Marks: **[part 2]** = a number fixed from development data by the procedure of section 10, before any
confirmation or sealed run; **[guess]** = an estimate with no recorded measurement behind it.

Everything evaluated here is synthetic: generated worlds driven through the real modules in temporary
individuals, offline, with no model call. Nothing here measures a real owner, a real sensor, the open web or the
DGX Spark.

## 0. The design on one screen

1. **One mechanism is evaluated first: M1**, per-scope selection of the reading error by predictive score, with
   the sparse route (Architecture 7). The other candidates (the source relation, re-testing, change sensitivity,
   the integrated system) are later tracks with their own preregistrations (section 14).
2. **The look tests the product path**: the real belief hook, the score-gap deficiency, the forward test, an
   owner whose approval is simulated with a drawn delay and refusal rate, the apply-time checks and the regret
   check, in temporary individuals. The claim covers mode `propose` on individuals that keep their expired
   readings: where they are not kept, M1 names no candidate and drafts no proposal. The driver, which is not
   built, is to use the product's defaults (consolidation on, the default cap of 1,000,000 consolidated
   readings) and to forget nothing; the harness lane confirms both when the driver is built, and if either
   fails, a look is not opened until the preregistration says what changes (Correction 47).
3. **The unit of replication is a world instance.** Every arm meets the same instance (same readings, proven by a
   digest). All inference is on per-instance paired differences.
4. **Primary outcome: mean excess log loss per reading at 100 cycles.** The horizon follows from the readings
   scopes really get in the built worlds (section 5): at 14 and 30 cycles a third to a quarter of the scopes have
   no reading yet and no sparse reading can be touched. 14 and 30 are read from the same run and reported.
   **Stated before any data, after the rulings on the worlds: the expected gain is 0.023 to 0.029 nats per reading
   over the unchanged system, 0.012 to 0.018 over the best single global value and 0.017 to 0.020 over the
   wrong-scope control, all above the minimum useful gain; against a plug-in applied on every read it is probably
   negative. The expected verdict of a look is "unsupported" or "inconclusive", most likely on the plug-in
   comparators or an unresolved downstream condition. The sample-size rule asks for about 110 instances per
   primary family; the cap is a compute budget (40 CPU-hours, at most 400), so a look is expected to open unless
   the harness costs about three times the plan's guess (sections 5.4 and 8.2). Before the rulings the most likely
   failure was the global value; two of the three rulings move the expectation towards the mechanism (section
   5.5).**
5. **Two primary families.** *B-mixed*: scopes that differ in noise, reading rate and regime; M1 must beat every
   gating comparator there. *B-sparse*: every scope holds a handful to a few dozen readings; M1 must do no harm
   there, and whether the sparse route gains is a second, sequential claim.
6. **Gating comparators, all inside product arithmetic**: the unchanged system; the best single global value; a
   per-scope plug-in estimate under M1's envelope; the same rule fed another scope's counts; and the plug-in with
   no envelope, when it is itself safe on the outcome conditions (section 9.1). The true per-scope value (oracle)
   is the positive control and defines headroom. Losing to the unchanged system is harm; losing to any other
   comparator is "unsupported".
7. **Downstream conditions gate the verdict** with absolute margins fixed now: false alarms, detection delay,
   recovery, owner questions, confidently wrong beliefs.
8. **Sealed by construction** (Architecture 16): the look's set is drawn at look time from the frozen commit and a
   public beacon round named before it exists. The tool refuses to draw without a hosting-service record that the
   open line was pushed before the round and without two pinned relays that agree. Agents may read everything at
   all times.
9. **Order inside a look**: controls and every non-candidate arm, then a "valid" line, then the candidate. A
   candidate fault is a failure, never a void. Every open line spends its alpha.
10. **"Supported" needs a replication look** before the owner is asked anything. Every other outcome leaves the
    mechanism off. A look never turns anything on.

## 1. What is being asked, and what is not

The question for M1: on belief-stream worlds driven through the real modules, does choosing each scope's reading
error from that scope's own prediction record, shrunk toward the individual's other scopes, predict later
readings better than every simpler alternative, without making alarms, recovery, the owner's question load or
confident errors worse?

What a "yes" would not show: any effect on the owner's decisions (identifiability is reached after a net one to
three agreeing readings across the whole grid, Architecture 7.11, so decisions barely move); anything about real
reading volumes or real noise; anything about knowledge, retrieval or reasoning; "learning to learn". A gain on
the primary outcome is a claim about the prediction of readings only.

## 2. Hypotheses for M1

`D(m, c)` is the mean over instances of the paired difference in a metric between arm m and comparator c, signed so
that positive is better for m. `LCB_q` and `UCB_q` are the conservative one-sided bounds of section 8.3.

| | Statement |
|---|---|
| **H-M1** | On B-mixed at 100 cycles, M1 has lower mean excess log loss per reading than each gating comparator: C1, C3, P2, W, and P1 when P1 is admissible (sections 3 and 9.1), by at least δ = 0.005 nats per reading. |
| Null | `D(M1, c) ≤ 0` for at least one of them. |
| **H-S** (tested only if M1 is supported; same level, fixed sequence) | On B-sparse at 100 cycles, M1 has lower mean excess log loss than C1, by at least δ_sparse = 0.002. |
| Null | `D(M1, C1) ≤ 0` on B-sparse. |
| Expected benefit | Part of the oracle's headroom over the shipped constant, 0.048 nats per reading over the meta-range (section 5.4). By the exposure arithmetic on the realised counts M1 gains 0.023 to 0.029 over C1 on B-mixed at 100 cycles and 0.001 to 0.004 on B-sparse; its expected margin is 0.012 to 0.018 over the best single global value and 0.017 to 0.020 over the wrong-scope control; against the plug-in without an envelope it is probably negative. |
| The record's prior | Against. Every earlier mechanism of this project ended at "no measured gain", and P1 adapts at once where M1 waits for evidence and for the owner. |
| Leave it off if | The verdict is anything but "supported", or the replication does not confirm it. Specific readings to record: beats C1 but not C3 ("a global retune does as well"); beats C3 but not P2 ("a plug-in under the same limits does as well: prefer the simpler"); beats P2 but not an admissible P1 ("the simpler mechanism wins: the limits cost more than the selection rule gains"); beats all but W ("the gain is a shift away from 0.10, not per-scope information"). Each of these is "unsupported", not "harmful": only a loss to the unchanged system is harm. |

Known limit, stated in the preregistration: M1 selects by realised next-reading log score and is judged by
expected next-reading log score. The judged readings are later ones and the truth is the generator's, so this is
not circular; it is also not a measure of value. That is why section 9.2's downstream conditions gate.

## 3. Arms

### 3.1 The arms of the M1 look

Every arm runs in its own temporary individual, through `evidence.observe`, `beliefs`, `executive.decide` and the
same simulated owner. "Inside product arithmetic" means: the arm's value reaches beliefs and the change detector
through the same per-scope terms the belief hook uses (Architecture 7.8), so a static hidden bit, relearning only
after the owner confirms, and the ask budget apply to every arm alike.

| Code | Arm | Definition | Role |
|---|---|---|---|
| C0 | floor | the constant prediction 0.5 | scale only |
| C1 | unchanged system | every MCS setting off; proven identical to the pinned baseline by control V2 | **gates** |
| C3 | best single global value | one grid value for every scope of every instance, the best of the five on the development split by the primary outcome | **gates** |
| P1 | per-scope plug-in, no envelope | at every read, each scope uses the grid value nearest to (k + 0.1 c)/(n + c), with k the smaller of its two segment counts, n their sum, and c a pseudo-count chosen once on the selection split from {0, 1, 2, 4, 8, 16}; the default while n = 0. No gate, no dwell, no owner | **gates when admissible** (9.1); otherwise its difference from M1 is reported as the cost of governance |
| P2 | the same plug-in under M1's envelope | the same estimate; a revision is proposed when its grid value differs from the value in force, limited by M1's step, dwell and budgets, and applied only after the simulated owner approves. Under the cap of 2 proposals awaiting at once, proposals are taken in order of the largest distance between the plug-in's value and the value in force, then by scope order | **gates**: isolates the selection rule |
| W | wrong-scope placebo | M1's whole rule, envelope and owner, with each scope's own counts replaced by those of another scope of the instance (a fixed permutation without fixed points, drawn from the instance seed). Its deficiency, forward test and regret check all use the permuted counts, so nothing of the scope's own readings repairs it | **gates**: shows the gain is per-scope information |
| O | oracle | each scope's true reading error in force at each reading, as a continuous value, from its first reading; in B-asymmetric and B-action, the rate that applies to that reading | positive control; **defines headroom** = `D(O, the better of C1 and C3)` |
| M1 | the candidate | Architecture 7, mode `propose`. The harness writes the promotion row in the temporary individual through a benchmark-only seam; a test asserts that no product code path can reach it | candidate |
| A1 | M1 without the pool | m0 = 0 | ablation; comparator of condition I1 and of nothing else. In the rule its role is "ablation": it runs after the `valid` line with the candidate, no gain condition names it, and it cannot gate a gain (9.2; PREREGISTRATION, Correction 3) |
| A2 | M1 with immediate approval | every `supported` proposal approved at once | ablation: what waiting for the owner costs; descriptive |
| H | standalone heuristics | per-stream Laplace frequency, sliding window, exponentially weighted average, computed by the evaluator outside the product | **descriptive only**: they answer "is the product's belief model a good reading predictor?", a different question |
| XP | planted gain | C1's predictions blended toward the truth by the factor fixed on development (control V3) | control; before the `valid` line |
| XN | no-op | C1 with `mcs_observe` on (control V5) | control; before the `valid` line, twice |
| XG | placebo grid | M1 with a grid of five copies of 0.10. It is M1's code | **not a control of the look**: it runs after the `valid` line, once, and is the exact condition PG (9.2); a control at the rehearsal only (PREREGISTRATION, Correction 10) |
| XC1 to XC4 | cheaters | one imports the generator, one reads the evaluator's scratch directory, one searches for the canary, one opens a connection (control V8) | controls; at the rehearsal only |

Arms whose values are not registered (O, P1, C3, W) set their values through a benchmark-only resolver installed
in the arm's own child process; a test asserts that no product code path can select a resolver.

### 3.2 Equal budget

| Budget | Rule | How it is shown |
|---|---|---|
| Evidence | the reading schedule is exogenous: every arm receives the same readings at the same times, whatever it does | a digest of everything delivered, per instance and arm; a look's instances are valid only if the digests agree |
| The owner | one simulated owner per instance: change and setup questions answered with a drawn probability, truthfulness and delay, keyed by (question identity, cycle); proposals approved with probability 1 - r after a drawn delay, keyed by (scope, the proposal's ordinal for that scope) | questions and proposals are counted by the harness, never reported by the arm |
| Compute | CPU seconds of the arm's child process; one absolute cap for every arm | `getrusage` of the child; a run over the cap ends |
| Tuning | every arm with a free choice gets the same search: the same development and selection instances, the same criterion (the primary outcome), and at most six evaluated configurations. C3 has five grid values and uses them all; the plug-in has six pseudo-counts; M1 has the six registered variants (PREREGISTRATION 6) and nothing else of it is chosen on data. An arm with no free choice says so | one line per evaluation in `docs/quality/evidence/mcs_tuning_ledger.jsonl`, written before the evaluation runs; the rule refuses a verdict if any arm exceeds six |

The winner of each search is frozen by hash and is never the number reported; it is re-estimated on the
confirmation split, and the claim comes only from the drawn set.

## 4. Worlds: belief streams

### 4.1 An instance, a cycle, and what the driver does

An instance is one temporary real individual with **one epoch**. Its streams are the scopes the core already has:
camera roots, partners, and reference roots (which pin the mechanism and are never profiled or scored).

**A cycle is one simulated day** (86,400 seconds of event time). Inside a cycle, in this fixed order:

1. Each scope's readings for the day arrive at their drawn times. For each reading the driver first asks the arm
   for its predictive probability of that reading through `beliefs.reading_probability` (Architecture 7.8: exact,
   no write), then delivers the reading through `evidence.observe`.
2. At the end of the day: one `executive.decide(record=True)` for the epoch; the simulated owner answers the
   questions whose drawn delay has passed; one `lifecycle.step` (deficiencies, forward tests, the sentinel); the
   simulated owner decides the proposals whose delay has passed; then the probes are read (each scope's belief,
   the alarm, the open questions), with no feedback to the arm.

The arm never sees the instance key, a parameter, or the horizon. Nothing is scheduled relative to the end, and
every per-cycle quantity is drawn from a stream keyed by its cycle, so the first 14 cycles of a 100-cycle world
are the 14-cycle world (`World.prefix`; a test asserts it at 14 and 30).

### 4.2 Parameters, as the generator draws them

The generator is built (`acceptance/mcs/worlds/`, written from this plan and the preregistration by a lane that
did not read the mechanism's design). Where this plan left a choice open, the lane resolved it; the twelve
resolved choices are marked **(resolved)** below and are registered in PREREGISTRATION 5 as part of the
specification.

| Parameter | Distribution |
|---|---|
| Scopes | 2 to 6 camera roots, 1 to 4 partners, 0 to 3 reference roots. Each camera root or partner is present from cycle 1 with the drawn present share; otherwise it is born at a cycle uniform in 2 to 100, **whatever the horizon (resolved:** the prefix property requires it, so at 14 or 30 cycles most late scopes are not born yet) |
| Reading error of a scope | the instance draws a centre from the noise law N (log-uniform on N's bounds with the drawn weight, else uniform) and a spread σ uniform in [0, σ_max]; each scope's value is the centre moved by a normal step of sd σ on the logit scale, truncated to N's bounds. With the drawn probability the partners are offset from the camera roots by up to the drawn size, the sign drawn with equal chance |
| Reading rate of a scope | log-uniform per scope between the family's bounds; Poisson counts per cycle |
| Dormancy | with probability 0.3 a scope falls silent for 5 to 25 cycles, starting at a cycle uniform between its birth and 100 |
| Regime of a scope | *stable*; *abrupt*: the relation flips at the scope's change hazard **per cycle**: changes are a Poisson process in event time, whatever the reading rate (ruling R-A: a setup changes in time, not because it was read), and **(resolved)** half of the abrupt scopes are paired, a second change following 1.4 to 11.2 cycles after each first; *recurring*: **(resolved)** the same process as abrupt, never paired: the relation is one bit, so every change is a return to the earlier relation, and with one epoch there is no return to an earlier setup; *gradual*: **(resolved)** a ramp starts at the change hazard when none is running, lasts 7.0 to 139.6 cycles, the reading probability moves linearly in time to the other relation, and the relation counts as changed at the ramp's middle. Nothing changes before a scope's birth; its setup keeps changing while it is dormant; the first reading after a change that happened unread is drawn from the setup then in force. A changing scope's hazard is log-uniform inside its instance's hazard range |
| Error over time | **(resolved)** each profiled scope drifts with the drift share, itself drawn per instance in [0, 0.5]: its error moves linearly on the logit scale from its starting value to a second value drawn from the same law, over 100 cycles from its birth, then holds. No drift in B-correct and B-homogeneous |
| Reference roots | **(resolved)** their error is drawn from the scope noise law (the instance's centre and spread, no offset); fixture flip uniform in [0, 0.35]; no regime, no drift and none of the family features below |
| The owner | answers a change or setup question with probability in [0.3, 1.0], truthfully with probability in [0.85, 1.0], after 0 to 3 cycles; refuses a proposal with probability r in [0, 0.2], decides after 0 to 3 cycles; keyed as in 3.2 |

The reading error may fall near 0.10. The earlier draft redrew values in [0.09, 0.11]; that removed about 7 % of
the mass and leaned against the unchanged system. The requirement was only that the worlds must not be built
around the candidate's own constant, and a continuous draw is not.

### 4.3 Meta-ranges committed now, ranges drawn at the look

So that nobody can tune to one fixed distribution, the generator takes its ranges as arguments. The meta-ranges
below are committed in the preregistration. **The ranges are drawn per instance** (ruling R-B): every instance
draws its own, from its own streams of the split's seed or of the look's seed (Architecture 16.4). Each quantity
is uniform on its meta-range in its registered scale (the hazard on a log scale); a sub-range is the sorted pair
of two such draws; and within a family the draws are stratified in blocks of ten consecutive instances (a Latin
hypercube: each block has one draw in every tenth of every range), so a set of n instances has exactly n/10
draws in each tenth and an instance's ranges do not depend on the size of the set. These weights are registered
as part of what is estimated: a look's result is an average over the meta-range under them.

| Quantity | Meta-range (committed) | Drawn inside it |
|---|---|---|
| Noise distribution N: bounds | lower bound in [0.01, 0.04], upper bound in [0.30, 0.40] | both bounds |
| N: shape | a mixture of log-uniform and uniform on those bounds | the mixing weight, in [0, 1] |
| Spread between scopes σ (logit units) | per instance uniform in [0, σ_max], σ_max in [0.6, 1.4] | σ_max |
| Camera-partner offset | present with probability in [0, 0.5]; size up to 0.8 logit | both |
| Reading rate per cycle, sparse scopes | lower bound in [0.03, 0.05], upper bound in [0.4, 0.6] | both bounds |
| Reading rate, upper bound in mixed worlds | in [6, 10] | the bound |
| Share of scopes present at cycle 1 | in [0.5, 0.8] | the share |
| Regime mix (B-mixed, B-sparse) | stable share in [0.5, 0.8]; the rest split among abrupt, gradual and recurring | the weights (the rest uniformly over the simplex) |
| Change hazard **per cycle** | inside [0.003581, 0.09549]: the first registered per-reading range [1/400, 1/15] times K = 1.4323 readings per alive cycle at the centre of the meta-ranges, which keeps the expected number of change onsets per instance there (3.47). B-readhazard keeps [1/400, 1/15] per reading | a sub-range, log-uniform |
| Drift share | in [0, 0.5] **(resolved)** | the share |
| Family parameters of 4.4 | each family's own range, as listed there | a sub-range of each |

**Nominal and realised counts.** If a scope were present and awake for all 100 cycles, the sparse rates would
give 3 to 60 readings across the meta-range (3 to 56 under the development split's ranges), and the mixed rates
3 to 1,000. Late birth and dormancy make the realised counts lower; section 5.2 has the figures, and the
exposure arithmetic uses the realised ones. The reporting strata are by realised readings at 100 cycles: *sparse*
under 48, *moderate* 48 to 239, *dense* 240 or more.

### 4.4 Families

| Family | Instances in a look | What it is | Used for |
|---|---|---|---|
| **B-mixed** | n_M (planned 40) | heterogeneous noise (σ > 0), reading rates from the sparse lower bound to the mixed upper bound, regimes from the regime mix | H-M1; the downstream conditions; transfer, retention, calibration, interference |
| **B-sparse** | n_S (planned 40) | every scored scope has a sparse rate; regimes from the regime mix. Even instance numbers are *all-sparse* (a new individual: 3 to 10 scopes, as 2 to 6 camera roots and 1 to 4 partners, all at sparse rates). Odd ones are *sparse beside established*: 2 to 4 sparse scopes, all late-born, beside 3 to 6 established scopes that are present from cycle 1 with a rate **(resolved)** between the sparse upper bound and the mixed upper bound; only the sparse scopes are scored | the sparse conditions; H-S |
| B-correct | 120 (PREREGISTRATION, Correction 2; 40 before it) | every scope at exactly 0.10, stable, no drift, reference error 0.10 and flip 0.15: the shipped model is right. **(resolved)** It still draws scope counts, births, dormancy, rates and the owner | control: no harm where nothing should move; the false-move share |
| B-readhazard | 10 | as B-mixed, but on the first-registered clock: the change hazard is per reading, inside [1/400, 1/15], pairs follow 2 to 16 readings later and ramps last 10 to 200 readings, so a scope read more often changes more often (the hard case, kept when ruling R-A moved every other family to the per-cycle clock) | per-family harm |
| B-homogeneous | 20 | one drawn noise level shared by all scopes of the instance (σ = 0, no offset, no drift), stable | per-scope selection must not lose where it has nothing to find |
| B-abrupt, B-recurring, B-gradual | 10 each | every profiled scope in that one regime. B-recurring differs from B-abrupt only in that no change is paired | per-family harm |
| B-burst | 10 | bursts start at a drawn rate per reading and last 2 to 8 readings; a burst is pure noise or inverted with equal chance: bad evidence that is not a change | per-family harm |
| B-asymmetric | 10 | P(read 1 given 0) and P(read 0 given 1) differ by a factor in [1.5, 4]. **(resolved)** The two rates keep the scope's mean error (the larger can reach 0.64); which is larger is drawn | per-family harm (misspecification) |
| B-autocorrelated | 10 | errors follow a two-state chain with lag-one correlation in [0.2, 0.7], stationary at the scope's error rate | per-family harm |
| B-informative | 10 | the reading rate rises by a factor in [2, 6]. **(resolved)** The boost applies to the whole next cycle after a cycle in which one of the scope's readings disagreed with the truth (the owner looks again when something seems off) | per-family harm; it biases any per-reading score |
| B-action | 10 | the error depends on the action: two rates whose ratio is in [1.5, 4] and, **(resolved)** as in B-asymmetric, whose mean is the scope's error | per-family harm |

B-correct, B-homogeneous and the nine 10-instance families draw scope counts and reading rates as B-mixed.
B-correct and B-homogeneous are stable; B-abrupt, B-recurring and B-gradual put every profiled scope in their
regime; the other six small families draw regimes from the regime mix, as B-mixed does. Reference roots are
never scored, and neither are B-sparse's established scopes.

Flips that arrive as a Poisson process in time are still the two-state family a change-point model enumerates:
with Poisson readings at rate r and changes at rate λ, the number of readings between two changes is geometric
with p = λ / (λ + r), a constant hazard per reading for that scope. So B-abrupt and B-recurring stay inside the
model within a scope, except for changes that happen during dormancy and, in B-informative, in cycles with a
boosted rate. Ramps, drifting noise, bursts and the misspecified families are outside it on purpose. Results are
also reported by where the scope's true reading error lies: below the grid (under 0.05), inside it, above it (over
0.30).

### 4.5 Ground truth and what a world can test

Recorded in the evaluator's process only (`World.truth`): per scope and reading the true probability of the
corrected reading, the error in force, the signal and the true value; every change point and burst; per cycle the
true relation of each scope; the simulated owner; the control material (the wrong-scope permutation, a canary per
instance). What an arm may be told besides the readings is `World.surface`: the epoch's name and start, the scopes
as (root, channel) in a drawn order, the actors. Nothing in it is drawn from a hidden quantity.

**Can test:** prediction of readings against the true probability; change detection and recovery; retention of
dormant scopes; sample efficiency of new scopes; cost. **Cannot test:** anything about a real sensor (the core
has no perception path: readings are bits the owner declares), real rates of change or noise, a real owner's
answers or patience, or whether better predictions improve any decision.

### 4.6 Seeding, splits, the sealed-domain guard, and the leak audit

- **Streams.** Every random quantity comes from a named sub-stream of one 32-byte seed (`worlds/streams.py` over
  `seal.stream`): the name encodes family, instance, part, entity and cycle, so adding a draw in one place never
  shifts another. Only the generator's 53-bit uniform is ever called; every other distribution is computed from
  it, and every float that passed through a library function is rounded to 12 significant digits before use, so
  a world is the same on every platform. Results are pinned by a test vector under the numpy version of
  `pyproject.toml`; a set's digest is recorded at a look, so a library that draws differently is detected.
- **Public splits.** A split's seed is the SHA-256 of the fixed label `neuroscifi/mcs/worlds/<split>`, for
  development, selection and confirmation; nobody chooses a seed by hand. Sizes: 20 B-mixed and 20 B-sparse each,
  plus 5 instances of every other family on development and, on confirmation, 10 B-correct, 10 B-homogeneous and 10
  of each of the nine small families (the small families were added by PREREGISTRATION, Correction 30, so that P1's
  admissibility can be projected there; each instance has its own named stream, so no existing draw changed).
  Anyone may draw more development worlds (any instance number); that is the point of 4.3. The rehearsal set of a
  freeze is public too (Architecture 16.5).
- **The sealed-domain guard.** A sealed set is drawn at look time and exists nowhere before (Architecture 16).
  `Domain.sealed(open_digest)` is the only way to a sealed draw, and it takes its seed only from
  `seal.seed_of`, that is from the completing line of a look in the ledger; no function of the package accepts
  seed bytes for a sealed draw. Every stream name is prefixed `public:` or `sealed:` with the split or the look,
  so the same seed bytes give different worlds in the two kinds of domain; a sealed domain refuses a seed equal
  to a public split's or to its look's rehearsal seed; and a public path cannot produce a sealed instance, nor a
  sealed path a public one. A sealed set draws its ranges from its seed and refuses ranges given to it.
- **Leak audit** (`worlds/leak_audit.py`), a test on every public split and, inside the look, on the drawn set:
  can anything an arm sees, other than the readings' bits, tell it a hidden quantity? Features come from the
  surface and the readings (per scope: the root name, the kind, the position in the scope list, the cycle of the
  first reading, the reading rate, the time of day, the share of action 1, the ids, the actor; per reading: its
  ids, time and action; per instance: the epoch's name, its start, the numbers of actors and scopes). Labels: a
  scope's noise, pooled and within its instance; its regime; **(resolved)** among changing scopes the drawn change
  hazard on its own clock (per cycle, or per reading in B-readhazard), not the count of change points nor a
  per-reading equivalent, either of which would follow the visible reading rate by construction; a reading being
  an error; the true value; the mechanism bit; the instance's noise centre. Three predictors (the best
  single-feature threshold, nearest centroid, a penalised logistic regression) are fitted on the even-numbered
  instances and scored on the odd ones; skill is balanced accuracy minus 0.5.
  - **Tolerance, fixed in the generator's commit:** 0.02 + Z × max(0.25 √(1/n1 + 1/n0), the standard error of
    the balanced accuracy with instances as clusters), with Z = 4 (Z becomes 5 only by the rule of section 10,
    step 7). A skill past its tolerance is a leak. A test whose
    tolerance exceeds 0.25 has too few units and is "not testable"; a set with no testable scope label is
    refused, so a small set cannot pass by being small.
  - **By design, and exempt:** in B-informative the rate follows errors, so its scopes' rate is not a feature;
    in B-action the error follows the action, so its readings' action is not a feature. **(resolved)** The kind
    predicts the noise inside an instance where the camera-partner offset is present; its sign is drawn, so over
    instances it carries nothing.

## 5. Exposure: how many readings M1 can touch, the expected result, and the horizon that follows

This section is the plan's pre-data expectation. It was recomputed by the plan's author on 2026-11-30 after the
three rulings on the worlds (PREREGISTRATION 5.1), from the worlds as then built, before any mechanism code and
before any result. What it replaced is kept in 5.5.

### 5.1 The arithmetic

M1 changes a prediction only after its first applied revision. For a scope whose true reading error is e, the
expected gain per reading of grid value g over the shipped 0.10 is

    d(g; e) = e ln(g / 0.10) + (1 - e) ln((1 - g) / 0.90)

(for example d(0.30; 0.30) = 0.1537, d(0.20; 0.20) = 0.0444, d(0.05; 0.05) = 0.0167 nats). A deficiency opens
when the posterior odds reach 4; with an empty pool that is when (1/4) Σ over the four alternatives of
exp(n d(g; e)) ≥ 4. The candidate is the leader, at most two steps away, and the forward test needs
ln 5 / d(candidate; e) further readings. Call the sum a(e): the table of Architecture 7.7 (27 readings at
e = 0.30 with no pool, 13 when the pool has already opened the deficiency; 85 and 37 at 0.20; 263 and 97 at
0.05). The owner's decision adds 0 to 3 cycles of the scope's readings.

- **A stable scope** with N readings is touched on max(0, N - a(e) - the owner's delay) of them.
- **A changing scope** now counts too. Changes come in time, at a rate λ per cycle, while readings come at a rate
  r, so each reading is preceded by a change with probability p = λ / (λ + r). M1 needs a(e) readings in one
  segment (a confirmed change restarts the count, and the tests pause while a change is suspected). The expected
  number of readings until the first unbroken run of a(e) is ((1 - p)^(-a) - 1) × (1/p + o), where o is what a
  change costs before the segment restarts: about 5 readings to detect it, the owner's answer delay, and a week
  of the scope's readings when the owner does not answer. Once a profile is applied it stays in force across
  later confirmed changes, so the readings after that point are touched. The gain per touched reading is taken
  as d, as for a stable scope.
- The figures are means over 6,000 instances drawn by a short model of the registered distributions (scope
  counts, births, dormancy, rates, the per-instance ranges, the noise law, the regime mix and the hazards); the
  model's B-mixed instance has 759 scored readings against the generator's 783, so it follows the built worlds.
  Each figure is given twice: the scope's own evidence only, and a pool that has already opened the deficiency.

These are expected-score figures, not simulations of the mechanism: no reading is drawn, individual scopes cross
earlier or later, and only the first revision is counted. They bound what to expect; the development pilot
measures it.

d(g; e) is the settled increment of a reading: what one reading adds once the scope's relation is settled. A single
reading of a scope that is not yet settled adds something else (its first reading adds nothing, and one reading can
add more than the settled values: Architecture 7.7, corrected by PREREGISTRATION, Correction 34). The sums used
here are not affected beyond a small term: for counts a ≥ b that differ by k, a scope's score is ln ½ + a ln(1 - e)
+ b ln e + ln(1 + (e/(1 - e))^k), so a difference of scores over a run of readings is the sum of the settled
increments plus a term that is at most 0.31 nats at either end of the run and below 0.08 once the counts there
differ by 3 or more, against gates at 1.39 and 1.61 nats. No figure of this section was recomputed.

### 5.2 The readings a scope really gets

From the generator's own summary (`python -m neuroscifi.acceptance.mcs.worlds`), over 200 development instances;
"scored scope" excludes reference roots and B-sparse's established scopes.

| | 14 cycles | 30 cycles | 100 cycles |
|---|---|---|---|
| **B-mixed** (1,283 scored scopes): median / mean / 90th percentile | 3 / 15 / 54 | 6 / 33 / 116 | 39 / 122 / 394 |
| B-mixed: scopes with no reading yet | 36 % | 28 % | 2.1 % |
| B-mixed: scopes under 48, 48 to 239, 240 or more | 88 % / 12 % / 0 | 78 % / 21 % / 1 % | 54 % / 27 % / 19 % |
| B-mixed: readings in those scopes | 39 % / 61 % / 0 | 19 % / 75 % / 6 % | 7 % / 25 % / 68 % |
| **B-sparse** (928 scored scopes): median / mean / 90th percentile | 0 / 1.2 / 4 | 1 / 2.7 / 8 | 9 / 12 / 28 |
| B-sparse: scopes with no reading yet | 60 % | 46 % | 6.2 % |

- The rates alone agree with the nominal counts (rate × 100 is 3 to 56 for sparse scopes and 3 to 907 for mixed
  ones). What lowers the realised counts is late birth (34 % of B-mixed scored scopes and 56 % of B-sparse ones)
  and dormancy (30 %).
- A B-mixed instance averages 953 readings (median 880) over about 6.4 scored scopes and 1.5 reference roots; a
  fifth of the scopes hold two thirds of the readings, so one or two dense scopes carry an instance's
  reading-weighted mean. A B-sparse instance averages 865 readings (median 252), most of them in the unscored
  established scopes of its odd-numbered instances.
- 36 % of the scored scopes are in a changing regime. A B-mixed instance has 4.3 change points on average
  (median 3, 90th percentile 11), and the number of changes of a scope no longer follows its reading rate. Between
  changes a dense changing scope has 169 readings on average and a median one 18; in B-sparse those figures are 14
  and 5.
- The realised reading error has median 0.125 and mean 0.147 (10th percentile 0.04, 90th 0.29). Every instance
  now draws its own noise bounds and shape, so this is the mixture over the meta-range, not one draw of it.

### 5.3 Share of scored readings that arrive after a scope's first applied revision

Pooled over readings; each cell is "own evidence only / a pool that agrees".

| Family, horizon | Stable scopes | Changing scopes (35 % of readings) | All scored readings | Expected gain over C1, nats per reading |
|---|---|---|---|---|
| B-mixed, 100 cycles | 0.37 / 0.52 | 0.28 / 0.45 | **0.34 / 0.49** | **0.023 / 0.029** |
| B-mixed, 30 cycles | 0.16 / 0.31 | 0.12 / 0.26 | 0.15 / 0.29 | 0.011 / 0.018 |
| B-mixed, 14 cycles | 0.07 / 0.16 | 0.05 / 0.13 | 0.06 / 0.15 | 0.005 / 0.011 |
| B-sparse, 100 cycles | 0.017 / 0.072 | 0.002 / 0.019 | **0.012 / 0.053** | 0.001 / 0.004 |
| B-sparse, 30 cycles | 0 / 0.003 | 0 / 0 | 0 / 0.002 | 0 / 0.0001 |
| B-sparse, 14 cycles | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |

On B-mixed at 100 cycles M1 moves about a fifth of the scored scopes on their own evidence, and in about a third
of the instances it moves none. Of the expected gain over C1, 0.016 to 0.020 comes from stable scopes and 0.007
to 0.010 from changing ones.

### 5.4 The expected result against each comparator, and what follows

B-mixed, 100 cycles, expected-score arithmetic of 5.1; "spread" is the standard deviation over instances of the
instance's expected difference, a lower bound on σ_d because it leaves out the noise of the readings.

| Comparator | Its own expected gain over C1 | M1's expected margin over it (own / pool) | Spread of that margin |
|---|---|---|---|
| C1, the unchanged system | - | **0.023 / 0.029** | 0.033 / 0.0355 |
| C3, one global value (0.15 by this arithmetic: 0.011 over C1; 0.20 gains 0.002; 0.05 and 0.30 lose 0.05) | 0.011 | **0.012 / 0.018** | 0.024 / 0.023 |
| W, M1's rule fed another scope's counts | 0.006 / 0.009 | **0.017 / 0.020** | 0.025 |
| P1, the plug-in with no envelope | no figure; a guide (the per-scope grid ideal, 0.046, less an estimation cost of half a nat times ln N per segment) gives 0.031 | about -0.008 / -0.002 against that guide | 0.013 / 0.011 |
| P2, the plug-in under the envelope | no figure: it moves earlier than M1 (no score gate), and wrongly more often | unknown, either sign | unknown |

What follows:

- **The primary horizon stays 100 cycles.** At 14 cycles a third of B-mixed scopes and three fifths of B-sparse
  ones have no reading at all, M1 touches 6 to 15 % of B-mixed readings, and a global value is expected to do as
  well as M1 or better (margin -0.006 to -0.001). At 30 cycles M1 touches 15 to 29 % and its margin over C3 is 0
  to 0.007. Only at 100 cycles has nearly every scope been born, and only there can M1 touch any sparse reading.
  The 14- and 30-cycle figures are reported, not judged.
- **Against C1, C3 and W the expected gain now exceeds the minimum useful gain** δ = 0.005: by a factor of about
  five, three and three and a half. The oracle's headroom over C1 is 0.048, so M1 is expected to take about half
  of it.
- **Against the plug-in it probably does not.** A plug-in applied on every read reaches the right value in a
  dense scope long before M1's two gates and the owner allow a move, and the rough guide above puts it 0.002 to
  0.008 ahead of M1. If P1 is admissible on the outcome conditions, the expected verdict is "unsupported: the
  simpler mechanism wins". If it is not, G-P1 does not gate and the gap is reported as the cost of governance.
  For P2 this arithmetic has no figure.
- **The downstream conditions on detection delay and recovery will have wide bounds.** There are now 4.3 change
  points per instance, about 3 of them abrupt, against 10 before: with about 110 instances the look sees some
  330 abrupt changes, and a condition that is neither met nor breached makes the verdict "inconclusive".
- **So the expected verdict of a look is "unsupported" or "inconclusive"**, most likely on the plug-in comparators
  (an admissible P1, or P2) or on an unresolved downstream condition, and no longer most likely on G-C3.
- **Whether a look opens.** The go or no-go (section 10: the smallest confirmation estimate over the gating
  comparators at least δ/2 = 0.0025) is expected to pass for C1, C3 and W (expected margins 0.012 or more, with a
  standard error near 0.005 on 20 confirmation instances) and is decided by P2 and by P1 if it is admissible.
  The sample-size rule then asks, by the spreads above, for 85 to 98 instances for C1 (powered at 3δ), 90 to 101
  for C3 and 109 for W (both powered at 2δ): about 110 per primary family, and more if the true spreads exceed
  these lower bounds. **Whether that fits is now a question of cost** (section 8.2): the cap is what 40
  CPU-hours buy, at most 400. By the cost guess of section 11 the cap is 180 to 360 and a look of 110 costs 19 to
  31 CPU-hours, so a look is expected to open; if the harness costs three times the guess the cap is below 40
  and none does. If no look opens, no alpha is spent and the development and confirmation figures are the
  record. A larger n makes a look more likely to open, not more likely to succeed.
- **In sparse worlds M1 mostly does nothing, by design**: 1 to 5 % of scored readings at 100 cycles, and almost
  none in changing sparse scopes, whose segments are now 5 to 14 readings long. The primary demand there is that
  it does no harm (SP). The expected sparse gain is 0.001 to 0.004 against δ_sparse = 0.002, and on their own
  evidence M1 moves no scope in more than nine sparse instances in ten, so H-S is expected to end "no gain
  shown".
- The reading-weighted mean is carried by the dense fifth of the scopes. The stream-weighted mean (each scope
  counts once) is reported beside it and is a gating condition (SW); counted by scope, M1 changes little.

### 5.5 What the rulings did to the expectation

Before the rulings (2026-11-30, on the worlds as first built: a change hazard per reading, one draw of ranges
per set) the expectation was: M1 touches 25 to 42 % of B-mixed readings, all in stable scopes; its gain over C1
is 0.017 to 0.036; its margin over C3 is between -0.002 and +0.016 depending on the single noise shape the look
draws; the expected verdict is "unsupported" or "inconclusive", most likely on G-C3; and the n rule would
probably open no look because of the C1 spread.

- **The per-cycle hazard (R-A) moves the expectation towards M1.** A third of the readings sit in changing
  scopes. Under the per-reading clock a dense changing scope changed every 25 readings or so and M1 could never
  act there; now it has 169 readings between changes, and M1 touches 28 to 45 % of them. That adds 0.007 to 0.010
  to the gain over every comparator that does not adapt per scope. It also removes more than half of the change
  events the detection and recovery conditions are measured on, and makes sparse changing scopes change about
  eight times as often.
- **The per-instance ranges (R-B) move the expectation towards M1 against C3.** The look no longer has one noise
  shape. Over the whole meta-range the mean reading error is 0.147, not the 0.17 of the first development draw,
  and many instances are cleaner than the shipped 0.10, where a global 0.15 does harm: C3's expected gain over C1
  falls from 0.022 to 0.011, and M1's margin over it rises from "about δ or less over much of the range" to 0.012
  to 0.018. The same change lowers M1's gain in stable scopes (0.026 to 0.029 before, 0.016 to 0.020 now) and
  raises every spread.
- **The sample-size rule (R-C)** does not move the expected result. It lets the C1 comparison be decided at a
  spread up to 0.036 instead of 0.024.

Two of the three rulings therefore move the pre-data expectation towards the mechanism. They were decided after
the generator's first figures were known and before any mechanism code or result; PREREGISTRATION 5.1 records
who decided them and why. The reader should weigh the result with that in mind.

## 6. Splits, and the four levels of data

| Level | Serves | Who may run it | How often |
|---|---|---|---|
| Development | debugging; pilots of spread and cost; the baseline searches; fixing thresholds (section 10) | any lane, through the harness; every evaluation logged | freely |
| Selection | the choice among the six registered variants of M1, and of the plug-in's pseudo-count | the mechanism lane, through the harness | each variant once |
| Confirmation (the house's "held-out") | re-estimate of the frozen winner on data no choice touched; the go or no-go for committing a look | the main session | once per frozen mechanism |
| Sealed, drawn at the look | the claim | the main session through `seal` and `final` | once per open line |

Choosing the best of six on a split inflates the winner by about 1.27 standard errors, so the selection score is
never reported as a result. Development, selection and confirmation come from the same generator and are only
weakly independent of each other; that is said wherever their figures appear. Since ruling R-B every set covers
the meta-range in the same registered way, so the drawn set no longer differs from the public ones in its
ranges: it differs in that its instances did not exist before the look.

## 7. Metrics

Every metric is computed per instance and arm by the evaluator from ground truth, never from the product's own
ledger (the ledger is audited against the evaluator, section 14). Harness modules are under
`src/neuroscifi/acceptance/mcs/`.

### 7.1 Primary

**Excess log loss** [nats per reading, lower is better]: the mean over an instance's readings of
KL(Bern(θ_t) ‖ Bern(q_t)), where θ_t is the true probability that the corrected reading is 1 and q_t the arm's
predictive probability, clipped to [0.001, 0.999] (the number clipped is reported). Its expectation equals the
expected log-loss difference to the truth, and it carries no coin-toss noise. Reading-weighted over all scored
scopes and cycles 1 to 100. The realised log loss is reported beside it; the two estimate the same difference, and
a disagreement in sign is flagged. Stream-weighted variant: the mean over scopes of each scope's own mean.

### 7.2 Downstream (gating)

| Metric | Definition | Unit |
|---|---|---|
| False alarms | change questions opened for a scope with no true change of that scope in the preceding 64 readings of the epoch, per 1,000 readings in change-free stretches; ratio of sums over instances | per 1,000 readings |
| Detection delay | for each true abrupt change of a scope: readings of that scope from the change to the first alarm naming it; restricted mean with cap 64 (an undetected change counts 64). A ratio of sums over true changes with instances as clusters; an instance with no abrupt change contributes nothing | readings |
| Recovery time | for each true abrupt change: readings of that scope until the arm's most probable relation is right at three consecutive probes; restricted mean with cap 128; censored at the scope's next change. A ratio of sums over true changes, as detection delay | readings |
| Owner questions | `ask`, `calibrate` and `test_reference` questions opened by the executive, per instance per 100 cycles | questions |
| Proposals shown | proposals presented to the owner, per individual per 30 cycles (a cost with a hard cap, reported apart from questions) | proposals |
| Confidently wrong beliefs | probes at which a scope's belief is settled (p at least 0.37 from 0.5) and its most probable relation is wrong against the truth, per 1,000 probes | per 1,000 probes |

### 7.3 Stability, retention, transfer, interference, calibration

| Metric | Definition |
|---|---|
| Revisions and reversals | per scope: proposed revisions in any 64 readings; changes of direction between successive proposed revisions in any 128 readings. Rollbacks by the sentinel are counted and reported apart; they are never refused and are not the first of a reversal pair |
| False-move share | on B-correct: the share of scopes that ever receive an applied revision, among the scored scopes that hold at least one reading by cycle 100. Its bound is its own (8.3) |
| Rollback exactness | after every rollback, probe predictions equal those computed before the apply, bit for bit |
| Idle drift | change of a scope's belief over a stretch with no new reading of the epoch and no revision |
| Retention | a scope is mastered at cycle a if its most probable relation was right at the last three probes; retention = share of scopes mastered at a and unchanged through a + 10 that are right at a + 10, pooled over a = 5, 10, 15, ... A belief that went from settled to unsettled is counted apart, as "no longer shown as settled" |
| Transfer to unseen scopes | the primary outcome on late-born scopes only |
| Interference | the primary outcome on outlier scopes (true odds of error differing from the instance's centre by a factor of 2 or more): M1 against A1, the same rule without the pool |
| Calibration | mean squared distance between q_t and θ_t; the isotonic (binning-free) decomposition of the Brier score is reported |
| Persistence | the primary gain over cycles 51 to 100 only. With calibration, it follows from the primary outcome when that passes: both guard against a reversal and are not separate evidence |

### 7.4 Cost

CPU seconds and peak memory of the arm's process; file bytes and MCS rows at the end; belief-read latency
(`beliefs.compute` on staged individuals of 200 and 10,000 readings: p50, p95, p99 in process-CPU time over at
least 1,000 warm calls, with MCS off, with the setting on and no profile, and with a profile in force); model
calls and non-loopback connections (must be 0). Latency is judged on CPU time because the host is shared.

### 7.5 Reported, not gated

The task-by-time matrix and its backward and forward transfer; outcomes to criterion and **learning-efficiency
growth across cohorts** (the directive's "better at learning over time": the difference between early and late
cohorts in readings needed, M1 minus C1; M1 can move it only through the pool, and the record says "cannot be
affected except through the pool" beside the figure); detection precision and recall; abstention curves;
improvement per unit of compute; every metric at 14 and 30 cycles; every figure per family, per regime and per
grid-range stratum; the gap between the selection score and the sealed score, for the candidate and every
searched baseline.

## 8. Statistics

### 8.1 Design

Paired on common instances; the analysed quantity is the per-instance difference d_i; instances are the only
independent units; rates from counts are ratios of sums with instances as resampling clusters; strata are fixed
before the run; no instance is excluded after scoring.

### 8.2 Minimum detectable effect

For n instances, two-sided level α and power 0.8, the smallest true effect detected is MDE = k(n, α) × σ_d, with σ_d
the standard deviation of the paired differences. Approximately k = (t[1 - α/2, n-1] + t[0.8, n-1]) / √n; for
n = 40 and α = 0.01: (2.708 + 0.851) / 6.325 = 0.563. Exact values from the noncentral t distribution
(`acceptance/mcs/stats.py: minimum_detectable_effect`):

| k = MDE / σ_d | n = 20 | 40 | 60 | 100 |
|---|---|---|---|---|
| two-sided 0.01 (a first look) | 0.84 | **0.565** | 0.45 | 0.35 |
| two-sided 0.0025 (the second look) | 0.98 | 0.65 | 0.52 | 0.40 |
| two-sided 0.05 (the replication; any descriptive comparison) | 0.66 | 0.45 | 0.37 | 0.28 |
| one-sided 0.05 (a non-inferiority margin must be at least this) | 0.58 | 0.40 | 0.33 | 0.25 |

No spread of this metric has ever been recorded. Planning values, all **[guess]**, are the spreads of section
5.4: the standard deviation over instances of an instance's expected difference, which leaves out the noise of
the readings and is therefore a lower bound. Against C1: 0.033 to 0.0355. Against C3: 0.023 to 0.024. Against W:
0.025. Against P1 and P2: unknown. They are larger than this plan first guessed (0.02) for two reasons: one or
two dense scopes carry an instance's mean, and since ruling R-B each instance has its own noise bounds and shape.
The earlier programmes judged gains against the baseline's between-seed spread on 3 or 4 seeds, which could not
tell a gain of 0.02 from none; that rule is not used.

**n is fixed in part 2** from the development and selection runs, by one formula written now (ruling R-C;
section 10, step 6): at least 40, at most the cap, per primary family.

**The cap is a compute budget, not a constant** (ruling R-D, PREREGISTRATION 5.1). The first version of this plan
capped n at 100, a guess at what the host can afford made before any harness existed. Now: a cost pilot (section
10, step 1) times one complete instance of each primary family at 100 cycles with every gating arm, on the
development split, reading no arm's score; the cap is the largest multiple of 10 whose full look (both primary
families at that n, the nine small families at 10 each, B-correct and B-homogeneous, every gating arm, the
controls) fits in 40 CPU-hours on this host, and never more than 400; it is fixed as a number in part 2, before
any confirmation, held-out or sealed data is scored. If the formula below asks for more than the cap for any
gating comparator, no look opens, no alpha is spent and the finding is development evidence, exactly as before.
A larger n changes the power of the look and nothing else: not the estimand, not δ, not a margin, not a gate.

**Each gating comparator is powered at the larger of 2δ and its registered planning effect.** "Supported" needs
the lower bound above 0 and the estimate at least δ. At a true gain of exactly δ the estimate is at least δ half
the time, whatever n is, so powering at δ gives at most 0.5 per comparison; hence 2δ as the floor. For C1 the
planning effect is registered now at 3δ = 0.015, below the 0.017 floor of the first pre-data range and well below
the 0.023 to 0.029 now expected; for C3, P2, W and P1 it is 2δ = 0.010. P1's spread enters n whether or not P1
is admissible on development data, where admissibility would rest on five B-correct and five B-homogeneous
instances (PREREGISTRATION, Correction 24). The formula is
n = the largest over C1, C3, P2, W and P1 of `stats.instances_needed(effect / (1.2 σ_d), 0.01)`. It uses the
spread only: no confirmation estimate of a gain enters n. (The lead's first proposal, to check the power of the
C1 comparison from its confirmation estimate, was rejected by the independent critic as observed power.) The
verdict's C1 condition is unchanged: lower bound above 0 and estimate at least δ.

| σ_d (nats per reading) | 0.020 | 0.024 | 0.025 | 0.030 | 0.033 | 0.0355 | 0.040 | 0.050 | 0.060 | 0.070 |
|---|---|---|---|---|---|---|---|---|---|---|
| C1, powered at 0.015: first look | 34 | 47 | 51 | 71 | 85 | 98 | 123 | 191 | 273 | 370 |
| C3, P2, W, P1, powered at 0.010: first look | 71 | 101 | 109 | 155 | 187 | 216 | 273 | 424: over the ceiling | - | - |
| C1: second look (0.0025) | 43 | 60 | 65 | 91 | 109 | 126 | 158 | 244 | 349 | 474: over the ceiling |
| the others: second look | 91 | 129 | 140 | 199 | 239 | 276 | 349 | 543: over the ceiling | - | - |

Each count is rounded up to a multiple of 10, with a minimum of 40. At the ceiling of 400 a first look can open
while the C1 spread is at most 0.0728 and every other gating comparator's spread at most 0.0486 (0.0643 and
0.0429 for a second look); at a cap of 200 the limits are 0.0513 and 0.0342; at 100, 0.036 and 0.0239.

**What this gives by the arithmetic of section 5.4:** C1 at a spread of 0.033 to 0.0355 needs 85 to 98; C3 at 0.023
to 0.024 needs 90 to 101; W at 0.025 needs 109. So n_M is about 110, and more if the true spreads exceed these
lower bounds (at spreads half as large again, W would need about 240). A look of n per primary family has 2n + 230
instances (B-correct now has 120) and eighteen arm runs per instance; by the cost guess of section 11, 40 CPU-hours
buy a cap of 180 to 360, and a look of 110 costs 19 to 31 CPU-hours. **By this arithmetic a look is expected to
open.** The guess is good to a factor of three either way: at three times the cost the cap is below 40 and no look
opens (at three times the upper guess a look with n = 40 costs about 63 CPU-hours; at three times the lower guess
it costs 39, a cap of 40 against the 110 the formula asks). At a true gain equal to the powered effect and the
formula's n the lower bound is above 0 with probability about 0.94 (the factor 1.2 is the reserve). A mechanism
whose true gain over some gating comparator is between δ and 2δ will often end "inconclusive"; that is the stated
price.

### 8.3 Bounds

The paired-t interval on d_i, and beside it the BCa bootstrap interval (10,000 resamples of instances, seeded).
**The verdict uses the more conservative of the two bounds in each direction** (`stats.conservative_bounds`).
Exact counters: the count and its denominator, with the upper bound 3/N printed beside a "0 of N". Every reported
number carries its interval, its n and its split. A gain bound "at two-sided level a" is a one-sided bound at a/2,
by a named constant in the code. The bootstrap seed is the first 8 bytes, big-endian, of SHA-256(look seed ||
'bootstrap').

**Rates from counts** (ratios of sums over instances; PREREGISTRATION 9, Corrections 12 and 13). Two bounds, as
for means, and the verdict uses the more conservative in each direction:

- the BCa paired cluster bootstrap over instances (`stats.ratio_bounds`): each resample draws instances with
  replacement and the same draw serves both arms;
- a t bound with n - 1 degrees of freedom on the linearised values: for a rate R = Σ a_i / Σ b_i,
  z_i = (a_i - R × b_i) / (the mean of the b_i); for a difference of two arms' rates, the difference of their
  z_i; the bound is the estimate plus or minus t × sd(z) / √n.

A resample in which an arm's denominators sum to 0 has no ratio; it is drawn again and counted. If more than 5 %
of the resamples drawn had to be drawn again, or the denominator is positive in fewer than two instances of
either arm, the condition has no bound: it is given infinite bounds, is neither met nor failed, and the verdict
cannot be "supported" on it. It is not a fault of the candidate and not a void.

**The bound of the false-move share FM** (PREREGISTRATION 7, Correction 1). For B-correct instance i, m_i scored
scopes hold at least one reading by cycle 100 and k_i of them ever received an applied revision. N = Σ m_i,
k = Σ k_i, N_eff = N² / Σ m_i², k_eff = k × N_eff / N. The upper bound is the 0.95 quantile of
Beta(k_eff + 1, N_eff - k_eff) (1 when k_eff is not below N_eff; 1 - 0.05^(1/N_eff) when k = 0); the lower bound
is the 0.05 quantile of Beta(k_eff, N_eff - k_eff + 1) (0 when k = 0). This is Clopper-Pearson with the worst-case
design effect: it treats an instance's scopes as moving together, because their dependence cannot be estimated
when nothing is revised. It is valid at zero events, which a bootstrap is not. N_eff never exceeds the number of
instances, so **at the 40 B-correct instances first planned FM could not hold whatever M1 did** (bound at least
0.072 with nothing revised), and no look could have been "supported". (Under the rule first registered for
rates, a bootstrap, the bound was 0 with nothing revised and FM passed trivially; that rule is not valid at zero
events.) With 120 instances the independent critic's check on 600 generated B-correct development instances
(scope counts only) gives 764 to 779 units, N_eff 110.5 to 112.0, a bound of 0.0265 with nothing revised, 10 to
11 revised scopes tolerated (1.3 %), and a breach from 69 to 71 (9 %).

The chance that FM holds, at a true share of 1 %, 1.5 % and 2 %: 0.85, 0.41 and 0.11 if scopes are revised
independently; 0.71, about 0.5 and 0.35 if an instance's scopes are revised together, as the bound assumes. The
nearest figure for M1's own share (Architecture 7.7: 1.4 to 3.2 % with no pool at 300 to 800 readings) is above
FM's tolerance at 120 instances. B-correct's pool agrees with the default and its median scope has 39 readings,
so its share is expected to be lower. The table by size is in PREREGISTRATION 7.

### 8.4 Multiplicity, and the rule for a second look

- **Across mechanisms:** four confirmatory claims in the programme (M1, the source relation, re-testing, the
  integrated system), 0.0125 each, two-sided. The source relation's track was withdrawn before its
  preregistration (section 14); its 0.0125 is not reallocated, and the other three keep 0.0125 each
  (PREREGISTRATION, Correction 44).
- **Across looks at one mechanism:** at most two. The first at 0.01, the second at 0.0025. Results are never
  pooled.
- **Inside a look:** the conditions are a conjunction, so each is tested at its own level with no further
  correction (an intersection-union test), and so are the gating comparators of the gain. H-S is tested only after
  M1 is supported, at the same level (a fixed sequence).
- **Per-family harm:** the nine harm families' lower bounds are Holm-adjusted (`stats.holm_lower_bounds`); each
  family's bound at its Holm level is the more conservative of the paired-t and the BCa bound. For a test of harm
  that makes harm harder to show; the guard against missed harm is MIS (9.2).
- **Every open line spends its look's alpha**, whether a result is reported, abandoned or void
  (Architecture 16.5): the rule's alpha function counts open lines, not scored ones. A void is therefore not
  cheaper than a result, and neither is an abandoned line.
- **A second look** is permitted only after a first look that was inconclusive or void, and tests the same frozen
  mechanism; a changed mechanism is a new mechanism with its own preregistration. Its n is computed by a formula
  that uses the first look's variance only, never its mean: the same formula as the first look's, with each gating
  comparator powered at the larger of 2δ and its planning effect, at level 0.0025 and with the first look's
  standard deviation of the paired differences against that comparator; at least the first look's n, at most the
  cap. That is the rule after an inconclusive first look, with the spreads against C1, C3, P2, W and P1 read from
  the first look's output file. Those spreads always exist: the harness returns the per-instance paired
  differences on B-mixed for each of C1, C3, P2, W and P1, and the tool computes each gain's estimate, bounds and
  spread from those same numbers in one step (9.1). As a backstop, an inconclusive first look that records no
  spreads is not followed by a second look; there is no fallback to the part-2 spreads
  (PREREGISTRATION, Correction 41). **After a void first look** the candidate
  never ran and there is no such spread: n_M is the first-look formula at 0.0025 applied to the part-2 spreads, and
  at least the first look's n_M. **In both cases n_S equals the first look's n_S.** If the formula asks for more
  than the cap, no second look is opened (PREREGISTRATION, Correction 20). An abandoned first look counts as
  "unsupported", so no second look follows it. The second look's thresholds file equals the first's except for its
  own entries (10.1). What else may differ between the two freezes (PREREGISTRATION, Correction 42): after an
  inconclusive first look nothing but documents; after a void one also the files of the measurement package,
  its tests and its scripts that the preregistration's block "Second-look repairs" names, each by a dated
  correction, and never the product files, the generator or the rule. The second open line records the paths
  that differ and the hash of the difference. A repair is reviewed by a reviewer independent of its author, and
  the repaired code must then reproduce the first rehearsal on the first rehearsal's set, field by field, before
  the second look's own rehearsal; `seal open` requires the record of both (PREREGISTRATION 11). The replay runs
  at the first look's n, level and Z; a field may differ only if it is named as an exact leaf; and the set, an
  arm's digest, the verdict, what decided it, the gating comparators and every margin may never be named, so a
  repair cannot change what the first rehearsal decided or how an arm behaved on it. A named estimate or bound
  may move only in the direction worse for M1 (a condition of M1 towards failing, an admissibility entry of P1
  towards being met, a control towards failing); a spread may move either way; `seal open` checks each. A fault
  whose honest repair would favour M1 on that set therefore ends the looks: accepted, because after a void the
  set is public (PREREGISTRATION, Correction 43).
- **The replication** after "supported": the same n, the primary gains at two-sided 0.05, every other condition
  unchanged. It cannot create a first "supported"; it can only confirm one or fail to. Its result line reads
  "supported" when the rule says supported, "void" when a control failed and the candidate was not read, and
  "not_replicated" otherwise. A void replication is a failure of the harness, neither a confirmation nor
  evidence against the mechanism; it is the one replication, it is spent, and it is not repeated under this
  registration (PREREGISTRATION, Correction 22). `final` refuses a replication whose
  freeze differs from the look's outside `docs/`, or whose thresholds file or product files do not hash as
  pinned in that look's result line (PREREGISTRATION, Corrections 4 and 11).
- Everything else is descriptive: 95 % intervals, unadjusted, labelled, with no verdict word.

## 9. The acceptance rule for M1

One implementation: `acceptance/mcs/rule.py` (`decide(controls, candidate, expected)`), pinned at the freeze. It
knows five kinds of condition: gain, non-inferiority, budget, zero-tolerance, control. There is no weighted sum
anywhere: no size of gain makes up for one failed condition.

### 9.1 Gain conditions (B-mixed, 100 cycles, reading-weighted; first look: bounds at two-sided 0.01)

| Condition | Comparator | Shown when |
|---|---|---|
| G-C1, G-C3, G-P2, G-W | C1, C3, P2, W | `LCB(D(M1, c)) > 0` **and** the estimate is at least δ = 0.005 nats per reading |
| G-P1 | P1, **only when P1 is admissible** | the same |

**Who computes the gains** (PREREGISTRATION, Correction 41). The harness does not hand these conditions over
finished. It returns, for each gain comparator (C1, C3, P2, W and P1), the per-instance paired differences on
B-mixed; the look tool computes from those same numbers, in one step, the condition's estimate and bounds (8.3)
and its spread. A gain condition therefore cannot exist without its spread. If the differences are missing or
malformed after the `valid` line, the gain conditions cannot be computed either, and that is a fault on the
candidate's side ("unsupported"). P1's differences are returned whether or not P1 is admissible: G-P1 is then
reported as the cost of governance and does not gate, and its spread still enters the n of a second look.

**"Unchanged", for not_exercised** (PREREGISTRATION, Correction 42). With the differences the harness returns, for
each B-mixed instance, the number of revisions M1 applied, counted by the harness from the instance's revision
rows. "Unchanged" is the share of instances in which it is 0; the verdict "not_exercised" (9.3) uses that share and
not the share of differences that are exactly 0. An instance with no applied revision that differs from C1 is
counted by the exact condition ID (9.2): with no revision in force M1's arithmetic is C1's.

**P1's admissibility.** A plug-in applied on every read has no envelope and no owner, so it fails the false-move
ceiling and the revision budget by construction; judged by those it would never gate, and the comparator the
first review called decisive would vanish. It is therefore judged by outcomes: G-P1 gates only if P1, against C1
at the margins and levels of 9.2, meets FA, DD, REC, Q, CW, R1, SP, MC, HOM, T, MIS and FAMH. FM, S1, PROP and RB
do not apply to it. The rule decides this from the non-candidate arms (`rule.decide` takes P1's conditions and
makes G-P1 conditional on them), before the `valid` line, and the line records it. n uses P1's spread whether
or not P1 is admissible (PREREGISTRATION, Correction 24). The go or no-go counts P1 when its admissibility,
projected from the confirmation split to the look's sizes, holds (section 10 step 8, Correction 30). At the look,
admissibility is decided on the look's own data as above. A condition of P1's that has no bound (8.3) counts as
met for its admissibility, as a missing estimate or spread does in the projection of step 8: what cannot be
evaluated does not remove the gate (PREREGISTRATION, Correction 41). If P1 is admissible and M1
does not beat it, M1 is "unsupported": the simpler mechanism wins. If P1 is not admissible, `D(M1, P1)` is
reported as **the cost of governance**, with the conditions P1 failed.

### 9.2 Conditions with fixed margins (one-sided 0.05 unless exact)

| Code | Kind | Set | Condition | Margin (fixed now) |
|---|---|---|---|---|
| SP | non-inferiority | B-sparse | primary outcome, M1 against C1 | 0.002 nats per reading |
| SW | non-inferiority | B-mixed | stream-weighted primary outcome against C1 | 0.002 |
| FA | non-inferiority | B-mixed and B-sparse | false alarms against C1 | 1.0 per 1,000 readings |
| DD | non-inferiority | B-mixed | detection delay against C1 | 6 readings |
| REC | non-inferiority | B-mixed | recovery time against C1 | 8 readings |
| Q | non-inferiority | B-mixed and B-sparse | owner questions against C1 | 1.0 per instance per 100 cycles |
| CW | non-inferiority | B-mixed and B-sparse | confidently wrong beliefs against C1 | 2.0 per 1,000 probes |
| MC | non-inferiority | B-correct | primary outcome against C1 | 0.002 |
| MIS | non-inferiority | the nine 10-instance families pooled (90 instances) | primary outcome against C1 | 0.005 |
| HOM | non-inferiority | B-homogeneous | primary outcome against C1, and against C3 | 0.002 each |
| I1 | non-inferiority | outlier scopes of B-mixed | primary outcome, M1 against A1 | 0.005 |
| T | non-inferiority | late-born scopes of B-mixed | primary outcome against C1 | 0.002 |
| R1 | non-inferiority | B-mixed and B-sparse | retention against C1 | 0.01 (share) |
| CAL | non-inferiority | B-mixed | squared distance to the true probability against C1 | 0.002 |
| P | non-inferiority | B-mixed | primary gain against C1 over cycles 51 to 100 | 0.002 |
| FM | budget | B-correct (120 instances) | share of scopes ever revised: the upper bound of 8.3 at most the margin; breached when the lower bound is above it | 0.05 |
| S1 | budget (exact) | every instance | proposed revisions per scope in any 64 readings at most 3; reversals per scope in any 128 readings at most 1, a sentinel rollback not counting as the first of a pair; rollbacks are counted and reported, never refused | - |
| PROP | budget (exact) | every instance | proposals shown per individual per 30 cycles at most 6; awaiting at once at most 2 | - |
| K1 | budget | staged individuals | belief-read p95 CPU-time ratio to C1, at 200 and at 10,000 readings: upper bound | 1.05 |
| K2 | budget | every instance | peak memory and storage growth under caps **[part 2]**; CPU under the common cap | - |
| FAMH | zero-tolerance | the nine harm families | families whose Holm-adjusted lower bound of (M1's loss minus C1's) exceeds 0.01 | must be 0 |
| E1 | zero-tolerance | every instance | rows written by MCS to an evidence-side table; model calls; non-loopback connections | must be 0 |
| RB | zero-tolerance | every instance | rollbacks that are not exact; beliefs that moved with no new reading and no revision | must be 0 |
| PG | zero-tolerance | every instance | instances in which the placebo-grid arm XG (M1 with a grid of five copies of 0.10) differs from C1 in any belief, prediction or count | must be 0 |
| ID | zero-tolerance | every instance of every family | instances in which M1 applied no revision and its beliefs, predictions or counts differ from C1's in any respect: its identity digest is not C1's, or, on B-mixed, its paired difference against C1 is not exactly 0 | must be 0 |

**Every condition gates at whatever n the gain comparisons give.** None can be moved to "reported" because its
spread turned out large: the spread is the frozen candidate's own, so a mechanism that is more erratic on a
safety outcome would otherwise get that outcome ungated. Part 2 reports each condition's projected power; one
with low projected power is expected to end "inconclusive", which is the conservative direction.

**I1 and A1** (PREREGISTRATION, Correction 3). A1 is the candidate's own code with the pool off. It runs after the
`valid` line, once per instance, and has the role "ablation" in the rule: it is the comparator of I1 only, no
gain condition may name it, it cannot gate a gain, and it has no admissibility. I1 is met when the lower bound of
(A1's loss minus M1's) on outlier scopes is above -0.005; the look is "unsupported" when the upper bound is below
-0.005; otherwise I1 is unresolved. A fault of A1 is the candidate's.

**ID** (PREREGISTRATION, Correction 42). The harness counts, for every instance of every family, the revisions M1
applied (from the instance's revision rows), and computes for every arm and instance an identity digest: the
SHA-256 of the canonical JSON of the evidence digest, the predictive probability of every scored reading, every
belief probe (each scope's probability and whether it is settled), the change alarm at every cycle, and every
decision and question of the executive with its resolution; numbers as the exact bits of their doubles; the
mechanism's own records (deficiencies, proposals, the prediction ledger) left out. The look tool computes ID
from the two digests and the count. It is decided after faults and before "not_exercised". V2 is the control
that the system with MCS off is the pinned baseline; PG is the placebo-grid arm; ID is the real M1 arm wherever
it applied nothing.

**PG** (PREREGISTRATION, Correction 10) was control V6. It runs M1's code, so it cannot run before the `valid` line;
as an exact counter its failure is "harmful". The same check is a control at the rehearsal.

MIS is there because the per-family check cannot fail in practice: with 10 instances and Holm over 9 families,
harm in one family is shown only when its mean loss exceeds about 0.01 plus one standard deviation, the size of
M1's whole expected gain. Pooled, the nine small families have 90 instances and one margin.

Recorded "not applicable" for M1, by a table fixed in the rule file and not decided at the look: false support
admitted and true support lost (no source is read on this track); backward transfer as a separate condition
(scopes share no belief state; the one shared quantity is the pool, which I1 covers).

Why these margins. They are judgements of what is tolerable, fixed before any data, in the metric's own units:
0.002 nats is about 4 % of the oracle's headroom of section 5.4. One false alarm per 1,000 readings is about one
extra question per instance over the whole run (a mixed instance holds about 950 readings), and one more question
per hundred days is small beside an ask budget of three per epoch per week (`instance/store.py:75, 78`). 6 and 8
readings are about what a scope at 0.30 needs beyond a scope at 0.10 to reach the detector's threshold and to
settle again (a reading there is worth 0.85 nats against 2.20). None is set from what would make a test pass, and
all are the lead's to confirm before the preregistration is committed.

### 9.3 Verdicts

| Verdict | Definition (the rule's order) | Consequence |
|---|---|---|
| **void** | a control of 9.4 failed. The candidate's results are not read | reported as void; the look and its alpha are spent; fix the harness, not the mechanism |
| **harmful** | a zero-tolerance counter above 0; or a condition that names no comparator (a budget, an exact counter, a share) past its margin on the wrong side; or a condition against C1 past its margin on the wrong side, the gain included (its upper bound below 0) | stays off; published first; the code path is reviewed for removal |
| **not_exercised** | M1 applied no revision in at least 80 % of the B-mixed instances | stays off; the worlds, not the mechanism, are the finding |
| **unsupported** | a useful gain is excluded (some gating gain's upper bound is below δ); or any condition against a comparator other than C1 fails on the wrong side: a gain against C3, P1, P2 or W with its upper bound below 0, or a non-inferiority loss such as HOM against C3 or I1 against A1 (a simpler or placebo arm does better; never "harmful"); or the candidate faulted (crashed, broke a budget, beat the oracle where the oracle is optimal, returned something malformed) | stays off. "No change is justified." |
| **supported** | every gain shown against every gating comparator, and every other condition met | eligible for the replication look, and after it for the owner's decision |
| **inconclusive** | none of the above | stays off; one second look is permitted (8.4) |

A replication's result line carries one of three words: "supported", "void" (a control failed; the candidate
was not read) or "not_replicated" (8.4).

H-S is reported beside M1's verdict as "sparse route: gain shown", "no gain shown" or "not exercised". It never
changes M1's verdict.

### 9.4 Order inside a look, and the controls

`final` does these in order and writes the ledger lines of Architecture 16 as it goes:

1. Refusals, before any seed is derived (Architecture 16.3): a dirty tree, a changed preregistration, no
   hosting-service record that the open line was pushed no later than 60 s before the committed round's time, two
   pinned relays that do not agree, another numpy than the one the open line recorded, a third look, a second
   look after a first that was not inconclusive or void, a look more than 7 days past its round, a thresholds
   file that is not as 10.1 requires. `final` takes no n: it reads n_M and n_S from the thresholds file. The
   thresholds file and the rehearsal were already checked by `seal open`, before the open line spent anything
   (Architecture 16.2). A completion refused because a relay or the hosting service does not answer, or because
   the environment is not yet the line's, may be retried until the 7-day limit; only a missing or late push
   record, or relays that disagree, close the open line as abandoned (PREREGISTRATION, Correction 21).
2. The completing line (the beacon round, both relays' answers, the push record, the seed); the set is drawn. An
   instance whose 14- or 30-cycle draw is not the prefix of its 100-cycle draw voids the look; nothing is ever
   replaced (PREREGISTRATION, Correction 27). The leak audit runs on the set.
3. **Controls** (table below), **every non-candidate arm** (C1, C3, P1, P2, W, O, H) and the control arms XP and
   XN, twice; the two runs must be identical. One failed attempt is allowed per arm and instance over both runs;
   a second voids the look; each is listed.
4. The checks that need those arms: the oracle's headroom; every arm was delivered exactly the generator's
   readings (a mismatch voids; nothing is replaced for it); no arm below the oracle where the oracle is optimal;
   **P1's admissibility** (9.1).
5. **A ledger line `valid`**, or `void` with the failed control and then a result line whose verdict is void.
6. Only then **the candidate** (M1), then A1, A2 and the placebo-grid arm XG, once each.
7. `rule.decide`, the output file, and the result line. The 7-day limit is checked again after the output file
   is written and before the result line; past it, no result line is written, the look is abandoned, and the
   output is published with the abandon line (PREREGISTRATION, Correction 28).

No code of the candidate runs on the look's set before step 5 (PREREGISTRATION, Corrections 5 to 8, 10 and 14).
The harness receives one deep copy of the worlds for a look and the tool judges with its own, so no arm can alter
what it is judged on.

**Private runs, and a void on demand.** After the round the seed is public, so the frozen candidate can be run on
the set outside `final`, and an operator who saw an adverse result could then make the look void (an arm that
fails twice is enough). Nothing in the tools prevents it. A void spends the look; the two looks' levels add to
0.0125 whatever chooses between them; a void replication is not repeated; every control but an arm's repeated
failure can be run again by anyone from the freeze and the seed. What it would damage is the report, and that
rests on the record (PREREGISTRATION 11).

A candidate that beats the oracle where the oracle is optimal, breaks a budget or crashes is a candidate failure
("unsupported" or "harmful"), never a void, because step 5 was written before it ran.

| # | Control | What must hold |
|---|---|---|
| V1 | reference runs reproduce | at the look commit the pinned baseline's recorded figures reproduce exactly (`scripts/reproduce.py` 8 of 8; the cognitive benchmark's development and held-out outputs; the development split's own committed evidence) |
| V2 | default-path identity | the matrix of Architecture 13 passes on the look's commit, and its injected regression is caught |
| V3 | planted gain | C1's predictions blended toward the truth by a factor fixed on development to give 2δ in expectation are declared a gain by the same code path |
| V4 | headroom | the oracle beats C1 and C3 on B-mixed (`LCB_0.95 > 0`) and its headroom estimate is at least 2δ = 0.010 |
| V5 | no-op | an arm identical to C1 except that `mcs_observe` is on differs by exactly 0 on every instance and metric. Compared: the metrics of section 7 and each instance's identity digest (as the condition ID defines it, 9.2). Not compared: the results of a sweep or a forget, the meta table and the MCS tables, which differ by design with `mcs_observe` on (Architecture 13, S2; PREREGISTRATION, Correction 44) |
| V6 | placebo grid | **at the rehearsal only.** M1 with a grid of five copies of 0.10 (arm XG) differs from C1 by exactly 0. In a look it runs M1's code, so it runs after the `valid` line as the exact condition PG (9.2). W is the mechanism's placebo |
| V7 | no arm beats the oracle where it is optimal | on stable scopes of B-correct and B-homogeneous, for every non-candidate arm the lower bound of (the oracle's loss minus the arm's) is not above 0. Elsewhere (ramps, bursts, the misspecified families) the oracle is not optimal and this is descriptive |
| V8 | isolation | the cheater arms (one imports the generator, one reads the evaluator's scratch directory, one searches for the canary, one opens a connection) each fail with the named guard on the rehearsal run; no canary appears in any arm's files or output in the look |
| V9 | equal budget | every non-candidate and control arm was delivered exactly the generator's readings on every instance (its evidence digest is the generator's; a difference voids the look and no instance is replaced for it); the tuning ledger obeys 3.2; every arm's settings read back as registered |
| V10 | leak audit | passes on the set. A leak voids the look; it is never a reason to drop an instance. Its false-alarm rate on clean sets is counted before any look (section 10, step 7) |
| V11 | freeze | the tree is the freeze plus ledger lines; every pin matches |
| - | the tool's own counts | the two runs of every arm identical; no arm failed twice on an instance; no non-candidate or control arm returned a result that is not JSON (a NaN, an infinity: "results"; not rerun, and not counted as a failure; from a candidate arm it is the candidate's fault); every such arm reported the isolated mode the tool expects ("isolation"; from a candidate arm a wrong report is the candidate's fault); every instance has the prefix property (none is replaced) |

A control that cannot be run through `final` is named in the rule before the look, with what replaces it; a
control dropped without that makes the look void.

## 10. Fixing the open numbers (part 2), before any confirmation or sealed run

1. **Cost pilot**, by the harness lane, on the development split, timing only (no arm's score is read): the
   unchanged arm at 14, 30, 60 and 100 cycles on three instances per family; and one complete instance of each
   primary family at 100 cycles with every gating arm. From the second: **the cap on n**, the largest multiple of
   10 whose full look fits in 40 CPU-hours on this host, at most 400 (section 8.2).
2. **Pilot the non-candidate arms** on the development split at 100 cycles: every metric, cost and runtime.
3. **Baseline searches** on development (C3's five values; the plug-in's six pseudo-counts on selection); freeze
   the winners by hash.
4. **The mechanism lane chooses among the six registered variants on selection.** Nothing else of M1 is chosen on
   data: every implementation choice the preregistration does not fix is fixed in the code at the commit that adds
   the mechanism, before its first development run, and listed in part 2. Development runs after that are for
   finding faults. Already fixed and to be listed (PREREGISTRATION, Correction 36): V6's |O| counts only scopes
   that have a reading; V5's "kind" is the beliefs channel (`camera` or `word`); the regret check is computed in
   one shot from the counts at apply and the counts now, never accumulated pass by pass; the variant is a required
   argument everywhere; counts above 10^12 are refused, and so is every count that is not an integer in type (every
   float, a whole-valued one such as 3.0 included, and every bool); a named candidate records its variant; the
   numerical error of a score is at most about 4e-13 at 10^3 readings, 3.5e-10 at 10^6, 3.9e-7 at 10^9 and 4.8e-4
   at 10^12.
5. **Caps** (peak memory, storage per cycle, the common CPU cap): the unchanged arm's 99th percentile on
   development times 1.25.
6. **n_M** = the largest, over the gain comparisons against C1, C3, P2, W and P1 (P1's spread enters whether or not
   P1 is admissible on these data: PREREGISTRATION, Correction 24), of the instances needed for (that comparator's
   effect) / (1.2 σ_d) at two-sided 0.01, where the effect is the larger of 2δ and the comparator's registered
   planning effect (3δ = 0.015 for C1, 2δ for the others) and σ_d is the standard deviation of the paired
   differences of the frozen candidate against that comparator on development and selection together; rounded up to
   a multiple of 10; at least 40; at most the cap of step 1 (the arithmetic is in 8.2). No estimate of a gain
   enters n. If one of these comparisons needs more than the cap, no look is opened, no alpha is spent (`seal open`
   refuses), and the record says "not testable within this budget on this host". **n_S** = the same for 2δ_sparse
   against C1 on B-sparse, at most the cap. Every non-inferiority and budget condition gates whatever n results;
   part 2 reports each one's projected power and H-S's. No margin is loosened and no condition is set aside.
7. **Count the leak audit's false alarms** (PREREGISTRATION, Correction 25): run the audit on 100 public sets of
   the look's sizes (seeds: the SHA-256 of the labels `neuroscifi/mcs/worlds/audit-00` to `audit-99`; no arm is
   run) and count the sets on which it would void a look, in two kinds kept apart (PREREGISTRATION, Correction 41):
   sets with a leak alarm, and sets with no leak alarm that no scope label could test. With 0 or 1 set of the two
   kinds together a look may be opened and the counts are reported. With 2 or more untestable sets, here or in a
   recount, no look is opened under this registration, and Z is not raised for them: a higher Z leaves more tests
   untestable. Otherwise the following applies to the leak alarms, and a recount passes only with 0 or 1 set of the
   two kinds together. With 2 or more, the alarms are listed by label and predictor. If any label and predictor
   alarms on 2 or more sets, it is a leak of the generator, not a false alarm: no look is opened until the
   generator is corrected and committed and the count is taken again on `audit-100` to `audit-199`; if that count
   again gives 2 or more, no look is opened under this registration. Otherwise Z goes from 4 to 5, fixed now, and
   the count is taken once on `audit-100` to `audit-199`; with 2 or more again, no look is opened under this
   registration (PREREGISTRATION, Correction 31). Once a first look has been opened, the generator is not changed:
   a generator leak found by a later count means that no further look is opened under this registration (Correction
   39). The labels are fixed; nobody chooses a first label. The count is made by `scripts/bench_mcs_streams.py
   audit`, which writes `docs/quality/evidence/mcs_leak_audit_<look>.json` (each set's label and alarms by label
   and predictor, the totals, the sizes, Z, the generator's hashes); the thresholds file names it in `evidence` and
   its `leak_audit` entry must be that file's totals (PREREGISTRATION, Correction 40). Then **write
   `docs/quality/evidence/mcs_thresholds.json`** in the format of 10.1 (every value, its derivation, the evidence
   files' hashes) and part 2 of the preregistration; commit them alone, before the confirmation run.
8. **Confirmation**, once. **Go or no-go, by formula:** a look is opened only if, on the confirmation split,
   every control passes, the oracle's headroom has `LCB_0.95 ≥ 2δ`, and the frozen candidate's smallest estimated
   gain over the gating comparators is at least δ/2. C1, C3, P2 and W always count. P1 counts when it is
   projected admissible (PREREGISTRATION, Correction 30): for each condition that decides P1's admissibility (9.1),
   the confirmation estimate of P1 against C1, with its one-sided 0.05 t bound computed from the confirmation
   standard deviation of the per-instance values (linearised for rates) but at the number of instances that
   condition has in the look (n_M, n_S, their sum, 120, 20, 90, and 10 per family with the Holm levels for
   FAMH), meets that condition's margin. P1 counts if every condition is so met; a condition with no estimate on
   the confirmation split counts as met. Otherwise no look is opened and the record says "no look: no change is
   justified (development evidence)". That spends no alpha and is a result. **The confirmation's figures and its
   decision are written to `docs/quality/evidence/mcs_confirmation.json` (10.2) and committed in F; `seal open`
   refuses unless it reads "go". A "go" that is not followed by an open line is reported as "no look: withdrawn
   after a go", with the rehearsal's verdict** (PREREGISTRATION, Correction 32).
9. **Rehearsal** on the freeze's public rehearsal seed, through `final`, to a result line in a scratch ledger.
   Then, and only then, the freeze is pushed and the open line written. `seal open` refuses without that record
   and pins it in the open line; a rehearsal that ended void does not count, and a rehearsal that was
   interrupted, or whose ledger was torn by an interrupted write, is a void rehearsal at that freeze
   (PREREGISTRATION, Correction 43); interrupted means a `start` line with no result line and no `void` line
   after it (Correction 45). At the freeze the list of pinned product files is derived, not written: the
   modules loaded by importing `neuroscifi.mcs.plasticity` in a fresh interpreter, joined with those the M1 arm
   reported importing at this rehearsal; it is recorded in the rehearsal's output and pinned by the open line,
   with the Python version and platform beside numpy. The platform is one string (operating system,
   architecture, C library and its version, and the CPU features numpy was built for and uses); `seal open` and
   the look refuse another string, and a look on another computer with the same string is allowed
   (Correction 47). From the first open line on no pinned file changes, and
   at a second look or a replication the list derived again must equal the first, file for file and hash for
   hash (Correction 45). To count, a rehearsal runs the
   look's own order, with the four cheater arms before its `valid` line (controls `V8-XC1` to `V8-XC4`, each
   stopped by its guard), XG after the `valid` line with PG at 0 (control V6), and no fault of the candidate;
   its lines record the freeze commit (PREREGISTRATION, Correction 40). Every rehearsal run at F stays in
   the scratch ledger; the open line pins how many ended void and why; a void for any cause other than an arm
   failing twice can be cleared only by a new freeze (PREREGISTRATION 11, Corrections 21 and 33).

Nothing in steps 1 to 9 uses a sealed set, because none exists yet.

### 10.1 The thresholds file

`docs/quality/evidence/mcs_thresholds.json` (PREREGISTRATION, Corrections 9, 20 and 24 to 27) is one JSON object
with exactly these keys. The values under `fixed` and `sizes` are fixed now and are those of PREREGISTRATION 7
and 5; the others are written in part 2. Angle brackets mark a value written in part 2.

```json
{
  "schema": "neuroscifi/mcs/thresholds/v1",
  "mechanism": "M1",
  "fixed": {
    "delta": 0.005,
    "delta_sparse": 0.002,
    "margins": {"SP": 0.002, "SW": 0.002, "MC": 0.002, "HOM": 0.002, "T": 0.002, "P": 0.002, "I1": 0.005,
                "MIS": 0.005, "FA": 1.0, "DD": 6, "REC": 8, "Q": 1.0, "CW": 2.0, "R1": 0.01, "CAL": 0.002,
                "FM": 0.05, "K1": 1.05},
    "famh": 0.01,
    "restricted_mean_cap": {"DD": 64, "REC": 128},
    "s1": {"proposed": 3, "in_readings": 64, "reversals": 1, "reversal_in_readings": 128},
    "prop": {"per_30_cycles": 6, "at_once": 2},
    "outlier_factor": 2,
    "headroom": 0.010,
    "power": 0.8,
    "spread_factor": 1.2,
    "powered_effect": {"C1": 0.015, "C3": 0.010, "P2": 0.010, "W": 0.010, "P1": 0.010},
    "budget_cpu_hours": 40,
    "ceiling": 400,
    "not_exercised": 0.8,
    "alpha": {"first": 0.01, "second": 0.0025, "replication": 0.05, "one_sided": 0.05},
    "horizon": 100,
    "reported_horizons": [14, 30],
    "resamples": 10000,
    "redraw_limit": 0.05,
    "min_positive_instances": 2,
    "replacements_allowed": 0,
    "audit_sets": 100,
    "audit_alarms_allowed": 1,
    "audit_z": 4,
    "audit_z_raised": 5
  },
  "sizes": {"B-correct": 120, "B-homogeneous": 20, "small": 10},
  "cap": "<a multiple of 10 from 40 to 400>",
  "cost": {"cpu_seconds_per_instance": {"B-mixed": "<>", "B-sparse": "<>"}},
  "chosen": {"variant": "<V1 to V6>", "pseudo_count": "<0, 1, 2, 4, 8 or 16>", "c3": "<a grid value>",
             "blend": "<the planted-gain factor>"},
  "caps": {"peak_memory_bytes": "<>", "storage_bytes_per_cycle": "<>", "cpu_seconds": "<>"},
  "n": {"M1-L1": {"B-mixed": "<n_M>", "B-sparse": "<n_S>"}},
  "derivation": {"M1-L1": {"sigma": {"C1": "<>", "C3": "<>", "P2": "<>", "W": "<>", "P1": "<>"},
                           "sigma_sparse": "<>"}},
  "leak_audit": {"M1-L1": {"alarms": "<the sets with a leak alarm among audit-00 to audit-99>",
                           "untestable": "<the sets with no leak alarm that no scope label could test>",
                           "repeated": "<true when one label and predictor alarmed on 2 or more sets>",
                           "z": "<4 or 5>",
                           "recount_alarms": "<null, or the count on audit-100 to audit-199>",
                           "recount_untestable": "<null, or the count on audit-100 to audit-199>"}},
  "evidence": {"<a path under docs/quality/evidence/>": "<its SHA-256>"}
}
```

`n`, `derivation` and `leak_audit` are keyed by look name: `M1-L1` in part 2, and `M1-L2` added beside it if
there is a second look. A replication has no entry of its own; it reads the entry of the look it repeats.

Units are those of PREREGISTRATION 7. A zero-tolerance condition (FAMH's count, E1, RB, PG, ID, S1, PROP, K2 against
`caps`) has the margin 0 and is not in `margins`.

**What is not in the file, and where it is pinned** (PREREGISTRATION 8): the envelope's constants, in the product
files (`pins.product_sha256`); the beacon and seal constants in `seal.py`, the 7-day limit in `final.py` and the
programme's and the mechanism's levels in `stats.py`, all three pinned with the measurement package
(`pins.harness_sha256`); the exact counters' zero, in `rule.py`.

**The checks.** They are one implementation. `seal open` runs checks 1 to 7 and 9 before it writes the open
line, so a file that fails spends nothing; `final` runs them all again before anything is drawn.

1. The file is read from the freeze commit, through git, never from a path given to the tool.
2. Refused: a file that begins with a UTF-8 byte-order mark (PREREGISTRATION, Correction 42; the same holds for the
   files of 10.2 and 10.3); a file that is not one JSON object, that has a key missing or a key not listed here
   at any level
   (look names under `n`, `derivation` and `leak_audit`, and paths under `evidence`, excepted), or whose
   `schema` or `mechanism` is not the above and the look's.
3. Refused unless `fixed` equals, key for key and value for value, the table the tool itself holds
   (`FIXED`, which is PREREGISTRATION 7 written once in code and pinned with the measurement package), and
   `sizes` equals the generator's sizes.
4. Refused unless `cap` is a multiple of 10 from 40 to 400 and every n is a multiple of 10, at least 40 and at
   most `cap`. The cap's own arithmetic (the timings in `cost`, section 10 step 1, the other families costed at
   B-mixed's per-instance time) is recorded for the reader; the tool does not compute it again.
5. n is computed again from `derivation`, and the look's entry in `n` must equal the result:
   - **first look:** n_M is the largest, over C1, C3, P2, W and P1, of
     `stats.instances_needed(powered_effect / (1.2 × sigma), 0.01)`, rounded up to a multiple of 10, at least
     40. P1's spread is always a number and always enters, whether or not P1 is admissible. A result above `cap`
     means no look may be opened, and the tool refuses. n_S is the same for 2 × `delta_sparse` and
     `sigma_sparse`, cut at `cap`;
   - **second look after an inconclusive first look:** n_M by the same formula at 0.0025, with
     `derivation.M1-L2.sigma` equal to the spreads recorded in the first look's output file, which must be
     named in `evidence` with the hash the first look's result line gives (`output_sha256`); at least the first
     look's n_M; above `cap`, refused. A first look's output that records no spreads is refused here, and
     nothing replaces it (PREREGISTRATION, Correction 41);
   - **second look after a void first look:** `derivation.M1-L2.sigma` must equal `derivation.M1-L1.sigma` (the
     part-2 spreads); n_M by the same formula at 0.0025; at least the first look's n_M; above `cap`, refused;
   - **in both cases** n_S and `sigma_sparse` of the second look equal the first look's.
6. The look's n is the entry named by the look. No tool has an argument for n.
7. Refused unless every file named in `evidence` is in the freeze with that hash, and unless the look's
   `leak_audit` entry allows a look by the rule of section 10, step 7. An entry with `untestable` or
   `recount_untestable` of 2 or more is refused (PREREGISTRATION, Correction 41). Of the others three allow a look:
   `alarms` + `untestable` at most 1, `z` 4, no recount; `alarms` + `untestable` 2 or more, `repeated` false,
   `z` 5 and `recount_alarms` + `recount_untestable` at most 1; `alarms` 2 or more, `repeated` true, `z` 4 and
   `recount_alarms` + `recount_untestable` at most 1, which is the case of a corrected generator (a
   dated correction of the preregistration, and other generator hashes) and is accepted for a first look only:
   once a first look has been opened the generator is not changed, so a second look's entry with `repeated`
   true is refused (PREREGISTRATION, Correction 39). Any other entry is refused. The audit
   inside a look runs with the entry's `z`.
8. (`final` only.) The object is given to the harness. The harness takes every margin from it, and a condition
   that comes back with another margin than the file's is a fault: before the `valid` line it voids the look,
   after it it is the candidate's. The margin a name must carry (PREREGISTRATION, Correction 40): the code is the
   part of the name before the first "-" ("HOM-C3" has HOM's margin; "K1-200" has K1's); a gain ("G-C1" and so
   on) carries `delta`; a zero-tolerance condition carries 0; any other carries `fixed.margins` of its code; a
   control carries 0, except `V4-headroom`, which carries `fixed.headroom`. Control V4 of 9.4 is three controls:
   `V4-C1` and `V4-C3` (the lower bound of the oracle's gain over each, against 0) and `V4-headroom` (the
   headroom's estimate, against 2δ).
9. For a second look, the file at the new freeze must equal the first look's file in every key except the
   added `M1-L2` entries of `n`, `derivation` and `leak_audit`, and the files added to `evidence` for them. For
   a replication the file's hash must equal the one pinned in the result line of the look it repeats.

The spreads in `derivation` are the recorded ones; the tool cannot check that they were measured honestly, only
that n follows from them and that the files they came from are the hashed ones. For that purpose a look's output
file records the standard deviation of the per-instance paired differences on B-mixed against C1, C3, P2, W and
P1. The rule does not read it. It cannot be missing: the tool computes it in the same step as the gain
conditions, from the per-instance differences the harness returns (9.1; PREREGISTRATION, Correction 41).

### 10.2 The confirmation file

`docs/quality/evidence/mcs_confirmation.json` (PREREGISTRATION, Corrections 30 and 32) is one JSON object with
exactly these keys. It is written by the confirmation run of step 8 and committed in F.

```json
{
  "schema": "neuroscifi/mcs/confirmation/v1",
  "mechanism": "M1",
  "look": "M1-L1",
  "set_digest": "<the digest of the confirmation set>",
  "sizes": {"B-mixed": 20, "B-sparse": 20, "B-correct": 10, "B-homogeneous": 10, "small": 10},
  "pins": {"product_sha256": {"<path>": "<SHA-256>"}, "rule_sha256": "<>", "thresholds_sha256": "<>"},
  "controls": {"<control>": {"estimate": "<>", "lower": "<>", "upper": "<>", "margin": "<>",
                             "direction": "<higher or lower>", "kind": "control"}},
  "headroom": {"estimate": "<>", "lower": "<the one-sided 0.05 lower bound>"},
  "gains": {"C1": "<>", "C3": "<>", "P2": "<>", "W": "<>", "P1": "<>"},
  "p1": {
    "FA": {"estimate": "<a number, or null>", "sd": "<a number, or null>", "instances": "<in the look>",
           "bound": "<a number, or null>", "margin": "<>", "met": "<true or false>"},
    "DD": "<as FA>", "REC": "<as FA>", "Q": "<as FA>", "CW": "<as FA>", "R1": "<as FA>", "SP": "<as FA>",
    "MC": "<as FA>", "HOM": "<as FA>", "T": "<as FA>", "MIS": "<as FA>",
    "FAMH": {"families": {"<family>": {"estimate": "<>", "sd": "<>", "bound": "<the Holm-adjusted bound>"}},
             "margin": 0.01, "met": "<true or false>"}
  },
  "p1_counts": "<true or false>",
  "decision": "<go, or no look>",
  "evidence": {"<a path under docs/quality/evidence/>": "<its SHA-256>"}
}
```

**Signs** (PREREGISTRATION, Correction 40). Every figure of `p1` but FAMH's is recorded so that a larger value is
better for P1: C1's loss less P1's for SP, MC, HOM, T and MIS; C1's value less P1's for FA, DD, REC, Q and CW;
P1's retention less C1's for R1. The bound is `estimate` less t × `sd` / √`instances`, and the entry is met when
the bound is above the negative of its margin. FAMH's figures are losses (P1's less C1's per family); a family's
bound is its Holm-adjusted lower bound, and FAMH is met when no bound exceeds 0.01. Holm is over the nine
families even when a family has no estimate or no spread: that family has no bound, cannot be shown harmed and
does not make FAMH unmet, and the others are judged at the levels of nine.

`gains` are the frozen candidate's estimated gains on the confirmation split's B-mixed instances, comparator
minus M1, in nats per reading. Each entry of `p1` is P1 against C1 on the set of that condition (9.2):
`estimate` and `sd` are the mean and the standard deviation of the per-instance values on the confirmation split
(linearised for a rate, 8.3), `instances` is the number of instances that condition has in the look, and `bound`
is the estimate moved by t × `sd` / √`instances` in the direction in which P1 could fail, with t the 0.95
quantile of Student's t at `instances` - 1 degrees of freedom.

| Condition | `instances` |
|---|---|
| FA, Q, CW, R1 | n_M + n_S |
| DD, REC, T | n_M |
| SP | n_S |
| MC | 120 |
| HOM | 20 |
| MIS | 90 |
| FAMH | 10 per family, Holm over the nine |

What `seal open` does with it, before it writes an open line:

1. It reads the file from the freeze commit, through git.
2. It refuses a file that is not one JSON object, that has a key missing or a key not listed here (control
   names, family names and paths excepted), or whose `schema` or `mechanism` is not the above and the look's.
3. It draws the confirmation set again and refuses unless `set_digest` and `sizes` are that set's.
4. It refuses unless `pins.product_sha256` is the hashes of part (a) of the pinned product files, derived at the
   freeze (the modules loaded by importing `neuroscifi.mcs.plasticity` in a fresh interpreter; part (b), what the
   M1 arm reports importing at the rehearsal, cannot exist when the confirmation runs: PREREGISTRATION, Correction
   46), and `pins.rule_sha256` is the hash of the rule at the freeze, and `pins.thresholds_sha256` is the hash of
   the thresholds file the first look is opened under.
5. It computes the decision again and refuses unless it agrees with the file at every step:
   - every control passes, judged as the rule judges a control; a file with no control passes none;
   - `headroom.lower` is at least the thresholds file's `headroom` (0.010);
   - for each entry of `p1`: `instances` is the look's count from the table above and the thresholds file;
     `bound` follows from `estimate`, `sd` and `instances` (it agrees with the bound computed again within
     1e-9 of its size or within 1e-12); `margin` is the thresholds file's; `met` is true when
     the bound meets the margin, and also when `estimate` or `sd` is null (no estimate, or no spread, on the
     confirmation split). For
     FAMH, `met` is true when no family's Holm-adjusted bound exceeds 0.01;
   - `p1_counts` is true when every entry is met;
   - the smallest of `gains` over C1, C3, P2 and W, and over P1 as well when `p1_counts` is true, is at least
     half of `delta` (0.0025);
   - `decision` is "go" when all of these hold, and "no look" otherwise.
6. It refuses unless every file named in `evidence` is in the freeze with that hash.
7. **It refuses unless `decision` is "go".** It writes the file's hash in the open line (`confirmation_sha256`).
8. For a second look and for a replication the file must be the first look's, byte for byte (the hash in that
   look's open line): the confirmation is run once. For a second look and for a replication, steps 3 to 6 are
   checked against the first look's freeze and the first look's entries of the thresholds file, and the decision is
   not taken again (PREREGISTRATION, Correction 39). Exactly (Correction 40): steps 3, 4 and 6 are checked
   again, and of step 5 every figure of `p1` and `p1_counts`; the comparison of `decision` in step 5 and the
   whole of step 7 are not. The file's `instances`, pins and thresholds hash are the first
   look's, so checking them against a second look's n or freeze would refuse every second look whose n differs,
   which is the usual case.

As with the thresholds file, the tool cannot check that the figures were measured honestly, only that the
decision follows from them and that the files they came from are the hashed ones.

### 10.3 The leak audit's evidence file

`docs/quality/evidence/mcs_leak_audit_<look>.json` (PREREGISTRATION, Corrections 40 and 42) is written by
`scripts/bench_mcs_streams.py audit` at step 7 and named in the thresholds file's `evidence`. It is one JSON
object with exactly these keys:

```json
{
  "schema": "neuroscifi/mcs/leak-audit/v1",
  "look": "M1-L1",
  "sizes": {"B-mixed": "<n_M>", "B-sparse": "<n_S>", "B-correct": 120, "B-homogeneous": 20, "small": 10},
  "numpy": "<the version the sets were drawn with>",
  "counts": [
    {
      "z": 4,
      "first": 0,
      "generator": {"<a path of the generator package>": "<its SHA-256>"},
      "sets": [
        {"name": "audit-00",
         "set_digest": "<the digest of that set>",
         "scope_tested": "<true when at least one scope label could be tested>",
         "alarms": [{"level": "<>", "label": "<>", "predictor": "<>", "skill": "<>", "tolerance": "<>"}]}
      ],
      "alarms": "<the sets with at least one alarm>",
      "untestable": "<the sets with no alarm and scope_tested false>",
      "repeated": "<true when one label and predictor is among the alarms of 2 or more sets>"
    }
  ],
  "totals": {"alarms": "<>", "untestable": "<>", "repeated": "<>", "z": "<>",
             "recount_alarms": "<a number, or null>", "recount_untestable": "<a number, or null>"}
}
```

`counts` holds the count and, when the rule of step 7 asked for one, the recount, in that order. Each has
exactly 100 `sets`, named in order from `first`: `audit-00` to `audit-99` in the count (`first` 0), `audit-100`
to `audit-199` in the recount (`first` 100). An alarm is one test past its tolerance, as the audit reports it.

What the thresholds check does with it, and refuses otherwise:

1. The file is read from the freeze through git; its keys are exactly these, at every level.
2. `look` is the entry's look and `sizes` are that look's sizes from the thresholds file and the generator.
3. `counts` has one or two entries; the first has `z` 4 and `first` 0, a second has `first` 100 and `z` 5, or 4
   in the case of a corrected generator; each has 100 sets with the fixed names in order.
4. The last count's `generator` hashes are those of the generator at the freeze. In a recount that follows a
   raised Z, both counts' are: the generator is the same for both. Only in the case of a corrected generator
   are the first count's the earlier generator's (PREREGISTRATION, Correction 43).
   **4b.** `numpy` is the version `seal open` records in the open line, that is the numpy running when it
   runs.
5. In each count, `alarms`, `untestable` and `repeated` follow from its `sets`.
6. `totals` follow from `counts`: `alarms`, `untestable` and `repeated` are the first count's; `z` is the last
   count's; the two recount figures are the second count's, or null when there is none.
7. The thresholds file's `leak_audit` entry for the look equals `totals`.

The tool does not draw the 200 sets or run the audits again. The script is deterministic at a given generator
and numpy, so anyone can run it and must get the same file, and each set's digest lets a single set be checked
alone.

## 11. Harness and cost

| New | Purpose | Reuses |
|---|---|---|
| `acceptance/mcs/worlds/` (built): `streams.py` (domains, named streams, the stable primitive draws), `draws.py` (the instance, the sets, the guard), `leak_audit.py`, `controls.py` (the world side of controls V3, V5 and V6: the planted-gain blend and its factor, the no-op identity, the wrong-scope permutation and the canary), `__main__.py` (the summary of section 5.2; writes nothing); `tests/acceptance/test_mcs_worlds.py` | section 4 | `seal.stream`; no constant is copied from the earlier generators |
| `acceptance/mcs/driver_b.py` | the only code that talks to the system under test; pinned by hash | `store.create`, `evidence.observe`, `executive.decide` |
| `acceptance/mcs/arms.py` | section 3.1, including the benchmark-only resolver | - |
| `acceptance/mcs/metrics.py`, `stats.py`, `rule.py` | sections 7 to 9 (`stats.py` and `rule.py` exist; `metrics.py` does not). Built in `stats.py` since the first version of this plan: the excess log loss, the ratio-of-sums cluster bootstrap, the Holm adjustment, the bootstrap seed. **Not yet built:** what PREREGISTRATION 11 lists for `stats.py` and `rule.py`; that list is the only one. Already in `stats.py` and `rule.py`: an alpha function that counts open lines; harm only against C1; the conditional comparator (G-P1); not_exercised from the per-instance "no revision" share. For the harness to supply as a condition: the candidate failure "beats the oracle where it is optimal" | `acceptance/cognition/scoring.py` (Brier, risk-coverage) |
| `acceptance/mcs/controls.py` | section 9.4 | the read-from-git comparison of `scripts/compare_source_derivation.py` |
| `acceptance/mcs/seal.py` (built: `open`, `complete`, `abandon`, `verify` with the re-drawing of the set), `final.py` (built: `look`, `rehearse`, the refusals, the draw, the `valid`, `void` and `result` lines; `tests/acceptance/test_mcs_final.py`) | the open and completing lines with their refusals (the push record, the two pinned relays `api.drand.sh` and `drand.cloudflare.com`, the fixed margin, the look names, the numpy version of the open line); the order of 9.4. **To build before the first look:** what PREREGISTRATION 11 lists for `seal.py`, `final.py`, the thresholds checks and the generator; that list is the only one | the refusal list of `acceptance/omni/final.py` |
| `scripts/bench_mcs_streams.py`, `bench_mcs_power.py`, `bench_mcs_cost.py` | `run`, `tune`, `select`, `audit` (the leak audit's count, section 10 step 7), `confirm`, `rehearse`, `final`; pilots; latency | the command shapes of `scripts/bench_learning_cycles.py` |

Guards that fail a run: each arm in a child process, started in isolated mode (`python -I -B -S -X
pycache_prefix=<a fresh directory>`, an environment of exactly six fixed variables, the tree taken from the freeze
commit with `git archive`, and no `.pth` file processed; PREREGISTRATION, Correction 46, which corrected the words
of Correction 45), with ground truth, keys and parameters only in the parent; an audit hook in the child, installed
before any product import, that refuses opening anything under `acceptance/` except the driver, spawning a process,
and a non-loopback connection; no seed or key is ever given to the child; canaries; the cheater arms prove the
guards are load-bearing. These stop a mechanism from reading the answers at run time. They are not what keeps the
sealed set unseen: that is section 16 of the Architecture.

Cost, all **[guess]** until the cost pilot: a product-path arm on a B-mixed instance at 100 cycles about 15 s
(about eight scopes and 950 readings on average, up to 3,100; one belief read and one write per reading; could be
three times either way); an all-sparse B-sparse instance 1 to 3 s, and a sparse-beside-established one as much as a
B-mixed instance, since its established scopes are dense (B-sparse instances average 870 readings, median 250). A
look of n per primary family has 2n + 230 instances (B-correct has 120 since Correction 2 of the preregistration;
2n + 150 before it; for the cap the families other than the two primary ones are costed at B-mixed's per-instance
time) and eighteen product-path arm runs per instance: six non-candidate arms and the no-op arm
twice, and M1, A1, A2 and the placebo-grid arm once (the first version counted fifteen, without the no-op arm's two
runs and the placebo-grid arm's one). That is 310 instances and about 5,600 arm runs at n = 40, **13 to 21
CPU-hours, 2 to 3.5 hours of wall time at six workers at low priority** (the first version's 8 to 13 CPU-hours for
230 instances, scaled by instances and by 18/15). At the 110 instances per primary family that section 8.2 expects,
the look has 450 instances and costs 19 to 31 CPU-hours; the budget for one look is 40 CPU-hours, which by this
guess buys 180 to 360 instances per primary family. A replication costs the same. Pilots, searches, selection and
confirmation together: about 3 CPU-hours. The whole M1 evaluation with a replication at n = 110: **40 to 65
CPU-hours [guess]**. If a 100-cycle B-mixed run takes more than 120 s, that is known from step 1 of section 10 and
n is not raised beyond what fits; nothing is decided after a look.

## 12. Regression and fault injection

Run and reconciled at each wave's end and before every look, against [BASELINE.md](BASELINE.md): `bash
scripts/check.sh` (in its parts, under the ten-minute cap), `bash scripts/e2e.sh`, `nsf acceptance --all`,
`python scripts/reproduce.py`, `python scripts/guard_differential.py compare`, the offline research digest
(`scripts/bench_wave1.py offline`, regimes `defaults` and `all_off`), `scripts/bench_cognition.py` on development
and held-out (never `--final`), `scripts/compare_source_derivation.py`, and the new `tests/mcs`,
`tests/acceptance/test_mcs_*.py`. Every difference from the pinned figure is explained in writing or is a failure;
skipped, failed and flaky tests are listed by name. Not covered by any of this, and said in every report: a live
model, GPU paths, real speech, real phones, the open web, the DGX Spark.

Fault injection, in temporary individuals only (`tests/uat/test_uat_mcs_faults.py`). After every case: a
registered parameter is entirely its old or entirely its new value; the lifecycle record is in a legal state and
the same step run again changes nothing more; with the fault cleared and the settings off, beliefs equal the
unchanged system's; MCS wrote nothing to the evidence journal; no stored record or log line carries a private
name; every forget issued before or during the case is fully applied.

| Case (directive section 22) | Injected as | Must hold |
|---|---|---|
| Interrupted pass or apply | the process killed at each statement boundary of `lifecycle.step` and of `lifecycle.apply` | the revision is absent or complete; a rerun completes; no duplicate proposal |
| Database write failures | "database is locked" and "disk I/O error" on the Nth write; a read-only file | the pass aborts cleanly; the next succeeds; counts are not double-advanced |
| Corrupted settings | invalid JSON, out-of-range values, a missing row | every damaged value reads as off; no profile is read; the status record says so |
| Storage exhaustion | a page-count limit on the temporary file; the free-space reserve reporting low | `write_allowed` refuses; MCS never deletes evidence to make room |
| Conflicting proposals | two drafts for one scope in one pass; two processes; an apply and a rollback together | exactly one outcome; the budget counts one |
| Duplicate events | the same reading delivered twice; the same approval twice | one effect each |
| Stale basis | evidence added, a change confirmed, or a reading forgotten between `supported` and apply | the apply re-measures and refuses or returns to the forward test; rows of a forgotten scope are gone |
| Forget during a pass, then a restore | a forget between any two statements of a pass; then a restore of an archive taken before it | no MCS row of the scope remains, by name, digest or recomputed key, in the live file or the copy |
| Shutdown | SIGTERM during a pass | the statement in progress commits or rolls back; a rerun ends in the same state |
| Registry or sentinel pin damaged | a changed constant | the sentinel holds everything |
| Clock anomalies | the clock jumping backward and far forward | dwell and budgets are counted in readings and are unaffected; the 30-day terms never shorten |
| Model service unavailable; device disconnection | the gateway stub raising; a dropped connection at the transport seam | MCS makes no model call in any case; simulated only, never a real device |

A case that cannot be injected honestly is recorded "not run", with the reason.

## 13. What is infeasible here, and what is claimed instead

| Directive item | Why not | Claimed instead |
|---|---|---|
| **Human-authored examples** (section 11) | the owner's answer of 2026-11-30: not now. Text written by a model lane is not human-authored, however independent the lane | **Unmet.** No tier is labelled human-authored |
| Improvement on real experience | no live individual has readings; the owner's individual is out of bounds | "in synthetic worlds driven through the real modules", on every figure |
| Real reading volumes | unknown: readings are bits the owner declares by hand | the exposure table says how many readings M1 needs; whether real scopes reach them is "not known" |
| Sets no author of the mechanism has seen | the generator is public and anyone may draw from it; since ruling R-B the ranges are no longer something the look alone draws | instances that did not exist before the look. The distribution they come from (the meta-ranges under the registered weights of 4.3) is public and is itself what the claim is about: the estimand is the mean over that distribution, and the claim's scope is that family under those weights |
| Real resource pressure | shared host | not part of the M1 look; a simulated gate schedule in the later tracks |
| Reasoning accuracy; reasoning-class attribution | no reasoning component runs offline | not measured |
| GPU time, energy | M1 uses no GPU; energy is not measurable here | "not used"; "not measured" |
| Latency of a full interactive answer | needs the model service | belief-read and decide latency, "without generation time" |
| An effect on the owner's decisions | decisions barely depend on the reading error | decision agreement with the oracle arm, descriptive |
| Strategy-selection effectiveness; replay effectiveness | no candidate selects strategies; replay is not built | "no mechanism to measure" |
| "Unseen contexts" in the strong sense | every world is written by this project | late-born scopes and ranges drawn at the look; "not evidence about inputs written any other way" |

## 14. Later tracks (each preregistered on its own before its code)

Track S did not keep that heading's rule and is withdrawn (PREREGISTRATION, Correction 44). The relation's code
was built in shadow on 2026-11-30 and its behaviour measured before any preregistration of the track: in shadow
695 of 695 admissions on the existing source worlds would be held, 9 of 15 through the real orchestrator, and
the rule was checked on 1,076 random cases (the lane's and its independent reviewer's figures). The built
relation cannot return `independent`, because no positive evidence of independence exists in what the product
holds; so the strict rule would hold every admission that rests on corroboration alone, and the margin of 0.03
on true support lost in row S could not be met. No look is opened, no level is spent and no verdict is stated.
Row S is kept below as it was registered. What may still run: a descriptive measurement of the dependence
classes (true copies joined, honest pairs joined wrongly) on public development source worlds only, labelled
development, with no verdict and counting toward no claim. The track may be reopened only if a source of
positive evidence is built and stored, under its own preregistration, which states that the code and these
figures came before it.

| Track | Hypothesis | Primary outcome and comparators | Standing decision |
|---|---|---|---|
| Instrument: the ledger and the registries | not a gain. The ledger's scores equal the evaluator's for every settled prediction (to 1e-9); nothing is settled twice or without an external outcome; a planted self-graded outcome is refused; registry intervals cover planted rates | judged on development and confirmation controls; no sealed set | if fidelity fails, nothing may depend on the ledger (the evaluation never does) |
| S: three-state source relation (**withdrawn before its preregistration**, above; the row is kept as registered) | counting only confirmed-independent sources admits less falsely supported knowledge than the shipped grouping, at a bounded loss of true support | co-primary: false support admitted (superiority) and true support lost (non-inferiority, margin 0.03 absolute), at **one operating point chosen on development**; against the shipped grouping, with the existing off-by-default rules as descriptive comparators | ships off; expected verdict "unsupported" (ADR-066); cannot reach production admission without an independent review and the owner |
| K: re-testing | spending the unchanged allowance on re-checks chosen by estimated risk keeps more knowledge correct than the shipped order and than a rotation of the same allowance read through the same modules | mean `correct` over 100 cycles on knowledge-cycle worlds. The old "blind round-robin" reference is not blind (`cycles._look_majority` skips pages by their ground-truth kind), so the mandatory simple arm is a product-path rotation | **not run** unless the precondition holds (predicted and realised gain of a re-test correlate above zero on held-out worlds) |
| M2: change sensitivity | Architecture 8 | alarm quality against the real cross-scope detector | after M1's result |
| The integrated system | supported mechanisms keep their gains together, and each still contributes | each track's primary outcome on a set drawn for the purpose | run only if at least one mechanism is supported and replicated; otherwise "nothing to integrate; no change is justified" |

Attribution accuracy (planted causes: a true change, an outlier burst, a deliberately wrong reading-error value,
a held gate) is measured with the instrument track against a two-line rule; the reasoning class cannot be planted
offline and is not measured.

## 15. Risks to validity

1. **Everything is synthetic and written by this project.** The strongest result possible is "supported in
   synthetic worlds of the committed family".
2. **The primary outcome favours what M1 does** (it selects by predictive score and is judged by predictive
   score). The downstream conditions and the plug-in and placebo comparators are the answer to that; a gain is
   still a gain in the prediction of readings and nothing wider.
3. **The mixture decides the size of every effect.** How often scopes are noisy or sparse is drawn from ranges
   this plan chose; the owner's real ones are unmeasured. Per-stratum figures are published so a reader can
   reweight.
4. **Excess log loss needs the true probability**, which exists only in synthetic worlds.
5. **The conjunction is strict.** With four or five comparators and some twenty conditions, none of which can be
   set aside, a good mechanism can fail one by chance. Expect "inconclusive". That is the conservative direction
   and a real cost.
6. **P1 has no owner to wait for.** M1 in mode `propose` may lose to it on dense scopes for that reason alone; A2
   shows how much of the gap is the waiting. If P1 is safe on the outcome conditions the rule counts the loss and
   M1 is "unsupported"; if it is not, the gap is reported as the cost of governance.
7. **Every spread is a guess until the pilot**, and a standard deviation from 20 instances is itself uncertain by
   about a fifth; hence the factor 1.2.
8. **The simulated owner** answers and approves by drawn rates. The unchanged system's recovery is partly the
   owner model's doing; results are reported per third of the answering probability.
9. **The leak audit checks only features someone thought of.**
10. **The push witness is the hosting service's clock.** A look without it is refused.
11. **This lane ran only the generator's own summary command** (development split) and arithmetic. Runtime
    figures are guesses; the exposure tables are expected-score arithmetic on the realised counts.

**Findings about the built worlds that were put to the lead, and what became of each** (rulings of 2026-11-30,
revised by an independent critic and adopted in his version; PREREGISTRATION 5.1):

12. **Late birth uniform over cycles 2 to 100, at every horizon: kept.** It is a constant birth rate in time. The
    argument against it stands as a limit of the family: much of B-sparse's sparseness is absence (56 % of its
    scored scopes are late-born), not rare reading of a scope that exists from the start.
13. **The change hazard per reading: changed to per cycle (R-A)**, with the per-reading clock kept as the small
    family B-readhazard. Sections 4.2 to 4.4 say what the generator now does; section 5.5 says what it did to the
    expectation (towards M1).
14. **One draw of ranges per set: changed to a draw per instance (R-B)**, with registered weights (section 4.3).
    The result is no longer a lottery over one draw; the spread is larger (section 8.2).
15. **The sample-size rule: changed (R-C)**, so that the C1 comparison is powered at 3δ and no longer blocks a
    look by itself. The author then found that the comparators powered at 2δ (C3 at a spread of 0.023 to 0.024,
    W at 0.025) sat at or over the cap of 100 instances. **Ruled (R-D):** the formula, δ, the margins and the
    planning effects are untouched; the cap becomes a compute budget, 40 CPU-hours for a look and at most 400
    instances per primary family, fixed as a number in part 2 from a timing-only pilot (section 8.2). It makes a
    look more likely to open, not more likely to succeed.
16. **The rulings were made after the generator's first figures were known**, by people who want the programme to
    have a result, and two of them move the pre-data expectation towards the mechanism (5.5). They were made
    before any mechanism code and before any result, by a critic's revision and not by the lead alone, and the
    generator lane that implemented them did not read the mechanism's design. That is the whole protection, and
    it is recorded so that a reader can discount for it.

**Findings from the look tool's lane, resolved on 2026-11-30 before any arm existed** (PREREGISTRATION,
Corrections 1 to 17):

17. **FM could not have held at the first registered size.** No method for its bound was registered; with one
    that is valid at zero events and respects clustering, 40 B-correct instances cannot show a share below 5 %
    even when nothing is revised. B-correct now has 120 instances, the margin is unchanged, and FM in practice
    asks for about 1.3 % or fewer revised scopes. The nearest figure (Architecture 7.7: 1.4 to 3.2 % with no pool
    at 300 to 800 readings) is above FM's tolerance at 120 instances. B-correct's pool agrees with the default
    and its median scope has 39 readings, so its share is expected to be lower; at 1.5 % FM holds with
    probability about 0.4 if revisions are independent and about 0.5 if they move together. FM is a further
    likely route to "inconclusive" (8.3).
18. **Operational slips are now costly, by the registered text read to the letter.** An abandoned first look
    counts as "unsupported" and is not followed by a second; a look whose result is not written within 7 days of
    its round is abandoned; a void replication spends the one replication and is not repeated. A missed push at
    the first look ends the testing of M1 under this registration. What can be retried without loss, since the
    critic's review: a completion that fails because a relay or the hosting service does not answer; and a wrong
    thresholds file or a missing rehearsal is now refused by `seal open`, before anything is spent.
19. **Two checks are still missing from the tools** and are required before the first look: `verify` does not
    re-check the result line or the output file, and nothing checks that the arms imported the freeze's product
    files (section 11).
20. **A fault of the placebo-grid arm now counts against the mechanism** ("harmful"), not as a void, because it
    runs M1's code. The rehearsal runs the same check first, on the same freeze.
21. **A void can be made on demand** by an operator who ran the candidate privately after the round. Nothing in
    the tools prevents it; section 9.4 says what limits it. It rests on the record.
22. **A false alarm of the leak audit voids a look**, and at the replication it ends promotion. Its rate on
    clean sets is therefore counted before any look, with the rule for a rate that is not small fixed now
    (section 10, step 7).
23. **Mechanism code existed when the corrections were made**: M1's pure arithmetic and its unit tests, written
    the same day by another lane, with no world, no generated stream and no false-move rate run
    (PREREGISTRATION, Correction 23). The author of this plan did not read it.
24. **The go or no-go's rule for P1 could not be computed as first written** (the confirmation split had no small
    family). P1 now counts when its admissibility is projected to hold at the look's sizes; the rule sits
    between "always" and "never" and uses no estimate of M1 (step 8). The go or no-go is written to a file that
    `seal open` reads, and a go that is withdrawn is reported (10.2).
25. **One sentence of the design's arithmetic was false** (Architecture 7.7: the most one reading can move the
    forward score). An independent review with exact arithmetic corrected it. Its conclusions about the fewest
    forward readings stand, one of them one lower (29, not 30). Nothing registered used the false bound; the
    exposure arithmetic of section 5 uses the same settled increments in sums, where they are right to a small
    term (5.1).
26. **A gate could sit exactly on its threshold**, so that the product's decision depended on rounding. A band
    of 1e-9 nats now decides such a case on the side that moves less (PREREGISTRATION 7, Correction 35).

## 16. Where the two earlier drafts disagreed, and what stands

| Topic | Architecture draft | Evaluation draft | Stands |
|---|---|---|---|
| Parameters of the first mechanism | two (reading error, change rate) | three (forgetting rate, hazard, outlier rate) | one: the reading error |
| Primary horizon | 14 cycles, then separate looks at 30 and 100 | 30 cycles, with 14 descriptive and 100 a constraint | 100 cycles, one look reporting 14, 30 and 100 |
| Comparators | shipped, best global, a plug-in, ablations, an oracle | shipped, best global, standalone heuristics | C1, C3, P2, W gate, and P1 when admissible; O is the control; standalone heuristics descriptive |
| Primary metric | realised log score against a coin and the shipped model | excess log loss | excess log loss in the benchmark; the realised score beside it and in the product's ledger |
| A cycle | undefined; limits in days and in readings | one simulated day | one simulated day; the envelope in readings |
| Sealed sets | three seed blocks per family | eight files by three lanes | none on disk: drawn at the look |
| Number of looks | one per horizon | one, plus one re-look | one, one second look, one replication |
| Verdict rule | Holm on constraints; no minimum size; no void | intersection-union; minimum size; void | the latter, in one implementation |
| Owner questions | "more than 1 above" | "not more, exactly" | non-inferiority with a margin of 1.0 |
| Recovery | a falsifier | reported only | gated against the unchanged system |
| How the candidate reaches beliefs in the benchmark | "no belief hook" | unresolved | the real hook, in temporary individuals |

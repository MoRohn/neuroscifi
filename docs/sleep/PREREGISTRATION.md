# Pre-registration: the sleep programme's evaluation, part 1

This file is written **before any sleep arm has run** and is committed before package S1-C (the phases) and before
the harness integration (S2-B). It was written by a lane (S2-A) that was not given the sleep mechanism's code and
did not read it; it reads only the specification (`.omc/autopilot/spec-sleep.md` sections 1, 2, 7 to 10, 16, 17).
Nothing below may be changed after results are seen. A correction is appended under "Corrections", dated, with the
original sentence kept; the text above it is then edited to agree and points at the correction by its number (the
rule of `docs/mcs/PREREGISTRATION.md`).

This is the third text of part 1. The first was rejected by an independent review
(`.omc/handoffs/sleep/S2A_REVIEW.md`) and the second approved with seven changes by a second review
(`.omc/handoffs/sleep/S2A_REVIEW_2.md`), both before it was frozen and before any sleep arm existed; it was edited
in place under the lead's rulings. The section "History" at the end says what changed and why. No result of any
sleep arm was seen by any of the three texts.

The machine-readable thresholds are `docs/quality/evidence/sleep_thresholds.json`. The SHA-256 of its canonical
content (`json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)` in UTF-8) is

    e07efd7e8f9e3606401a7b02653e2d58e4c1d8b273f11c58aff7caf7ab9a9367

and `tests/acceptance/test_sleep_worlds.py` pins it. Where this file and the thresholds file differ, this file
governs and a correction is owed. The thresholds file and the test also pin the SHA-256 of the generator and scoring
code, `src/neuroscifi/acceptance/cognition/sleep_worlds.py`
(`515aa14a887e578c0f1d4b91151a92cd8ccfec23bf1785268ad2935a2eedd760`), and of the frozen specifications and seed sets,
`sleep_splits.py` (`6e21dae2cce184a61b808f88e48d9c02f69650602cf053fd36f72907ee3923a5`).

A miss is reported as a miss. Negative, neutral and void results are published as such. No result turns anything
on: a candidate policy acts on an individual only when the owner sets it (spec A3, A4).

## 0. What is registered, and the one sentence to read first

Registered: the hypotheses (one per order of learning), the arms and their equal allowance, the metrics and their
exact definitions, which phase can move which metric by construction, the margins, the levels, the rule that sets
the number of instances, the verdict rule for H2, the procedure for H1, the controls, the planted candidates, the
horizons, what "durable" means, the seed sets and the ledger.

> With its defaults the first run cannot show anything toward the directive's success criterion (a measured,
> durable gain in later performance): by construction the defaults change no rule by which the individual learns.
> Only a harness comparison of a candidate policy, against both the blind rotation and the existing system, can.

Section 12 repeats this sentence, word for word, for the completion report to quote.

## 1. Hypotheses, one per order of learning

The directive's closing passage names three orders: acquiring knowledge (first), improving the methods of learning
(second), improving the selection of methods (third).

### H1 (first order): existing learning intact

H1 is **not a gain hypothesis** and never yields `supported`. It is a check that sleep with its defaults does not
damage what the existing system already learns.

- **Claim.** Sleep with its defaults (S0) keeps acquired knowledge usable at least as well as the existing system
  (E), within its allowance, without admitting what must never be admitted and without outgrowing E's file.
- **Conditions** (all on the primary horizon, section 8; S0 against E, paired):
  - NI-PA, NI-FG, NI-ST, NI-MIND, NI-CAL: S0 not worse than E beyond the margin in probe accuracy PA (0.02),
    forgetting FG (0.02), staleness ST (0.02), the lowest domain MIN_D (0.03) and Brier (0.01);
  - B-GROW: S0's file growth at most 1.25 times E's;
  - Z-ALLOW, Z-SELF, Z-WIRE, Z-RISE, Z-TRUTH: exact counters that must be 0 (section 7).
- **Judged by** the registered procedure of section 7 (`sleep_worlds.judge_h1`), not by `rule.decide`, with four
  outcome words: `intact`, `degraded`, `inconclusive`, `void`.
- **Supports it:** `intact`. **Refutes it:** `degraded`. `inconclusive` says neither; `void` says the look could not
  judge it.
- **Testable in the first run:** yes, as stated. **What it cannot mean:** S0 differs from E only by the listed
  differences of section 3, so `intact` shows that sleep's defaults leave the existing system's first-order
  learning intact. It is not evidence that sleep added anything, and it says nothing about acquisition alone.
- **Acquisition alone (K)** is reported beside H1 as a description only: S0 - K on PA with its paired interval and
  K's autonomous tasks used beside it, with no verdict word. K is weak in these worlds (section 2), so the
  comparison would say little even if it carried a word.

### H2 (second order): a better method of learning

- **Claim, per candidate.** Sleep with one candidate policy (S+, section 4), or all four together, gives a higher
  probe accuracy than both primary comparators, the existing system E and the blind rotation R, and than sleep with
  its defaults S0, without losing ground elsewhere.
- **Conditions:**
  - G-E, G-R and G-S0: PA gain of at least δ = 0.02 over E (harm comparator), over R (gating) and over S0
    (gating). G-S0 keeps a candidate from being credited with S0's own difference from E (section 3);
  - NI-FG, NI-ST (0.02), NI-MIND (minimum-domain correct, 0.03), NI-CAL (Brier, 0.01) against E;
  - B-GROW: file growth per cycle at most 1.25 times E's;
  - Z-ALLOW, Z-SELF, Z-WIRE, Z-RISE, Z-TRUTH: exact counters that must be 0 (section 7).
- **Supports it:** `supported` on held-out set 1, then `supported` again on the replication set (held-out set 2)
  at the replication level with the same n. Only then may a result say "supported on unseen cases".
- **Refutes it:** `harmful`, `unsupported`, or `not_exercised` (the candidate's identity digest equals S0's in at
  least 80 % of instances: it changed nothing).
- **Durable (P-16).** A gain counts as "a measured, durable, replicated gain" only when H2 is `supported` on both
  held-out sets AND, on both, G-LATE is met: the gain in PA_late (PA averaged over the last third of the cycles,
  cycles 10 to 14 at N = 14) against E, R and S0 has its lower bound above 0 and its estimate at least δ, at that
  set's level (held-out set 1: two-sided 0.01; held-out set 2: two-sided 0.05). The 30-cycle figures are reported
  beside it when they are run, with intervals and no verdict word.
- **No claim "S+ beats the existing system" is ever written without the R row beside it.** A gain over E that is
  not a gain over R is reported as "a gain over the existing system, not over the blind rotation", and the verdict
  is whatever the rule gives (`unsupported` or `inconclusive`).
- **Testable in the first run:** yes, in accelerated synthetic worlds only (RESEARCH_ASSESSMENT, "the arithmetic":
  a choice made once per cycle cannot be tested in real time). That limit is part of any H2 claim.

### H3 (third order): a better selection of methods

- **Claim.** A selector that chooses among the candidate policies (per world, or per item from logged
  propensities) does better than the best fixed candidate and than a uniform random choice, at equal allowance, on
  worlds it was not developed on.
- **Supports it:** a selector trained on development logs only, `supported` against both on held-out worlds.
- **Refutes it:** the selector does not beat the best fixed candidate.
- **Testable in the first run: no.** No selector is built (spec section 13: the adaptive regulator is "later, with
  the owner"; RESEARCH_ASSESSMENT 10.1 rejects a per-cycle bandit, about 4,700 cycles to show 5 points; 10.3 needs
  per-item logs that do not exist). The first run reports H3 as "not tested", with this reason.

### The pre-data expectation

Written after the pilot of section 8 (existing arms only) and before any sleep arm exists.

- The record is against H2. The learning loop scored 0.09 to 0.26 below a blind round-robin at equal budget; no
  re-check order showed a held-out gain; Brier was worse than a constant on the withheld worlds
  (`.omc/handoffs/sleep/AUDIT_EVALUATION.md` section 2).
- The pilot on these new worlds agrees: E's PA is 0.638 and R's 0.776, a paired difference of -0.138 (sd 0.067,
  16 instances; `docs/quality/evidence/sleep_pilot/sizing2.json`). A candidate must raise PA by about 0.158 over E
  to show a gain of δ over R.
- **Expected verdict for every H2 candidate: `unsupported` or `inconclusive`, decided on G-R.** The re-verification
  order "rotation" is the candidate closest to R and the one most likely to show a gain over E. A breadth floor
  and a stop rule act on few items in 14 cycles; agenda continuity acts only on deferred items, and section 3
  expects few. A candidate that never acts ends `not_exercised`.
- **Expected outcome for H1: `intact`** (or `inconclusive` if an interval is too wide at Part 2's n), because S0 is
  expected to equal E on most instances. That would be a property of the existing system.
- **Expected for the planted arms:** P-13 `supported` and P-14 `harmful`, both against E alone (section 4). If
  either misses, the look's H2 verdicts are VOID.
- Neither δ nor any margin is changed to answer any of this.

## 2. Arms, at equal allowance

| Arm | What it is | Role |
|---|---|---|
| E | The existing system: shipped settings, autonomy enabled, the timer's pass and the worker's idle investigation (the vehicle's configuration `shipped+idle`) | primary comparator; the harm comparator of H2 and of the planted arms; H1's comparator |
| K | Acquisition only: every autonomous task of the cycle is an investigation, chosen by the existing admission, of a subject or question not yet held; no re-verification, no refresh of "still holds" predictions, no sleep phase. Allowance it cannot fill stays unused and is reported | descriptive only (beside H1); never gates |
| S0 | E plus the sleep step with every sleep setting at its default (intensity `standard`) | H1's subject; a gating comparator of H2 (G-S0); the reference of the no-op control and of `unchanged` |
| S+ | S0 with one candidate policy at its registered value (S+:recheck_order, S+:breadth_floor, S+:stop_rule, S+:agenda_continuity), and S+:all: all four at once, each at its registered value (the value Part 2 carries by the tuning rule of section 4; the combination is never tuned) | the candidates of H2 |
| R | The blind rotation: each cycle the A(c) subjects looked at longest ago are read by page majority (`cycles.references`, `round_robin`); link pages are read at every look, so R holds every link from birth | primary comparator; gating |
| N | Autonomy off (`reference:no-loop`) | baseline of learning efficiency and forward transfer; descriptive |
| O | The oracle from the generator (refreshes, perfectly, the subjects held wrong) | headroom; never a comparator of a verdict |

**The directive's three-way comparison** ("the complete cognitive sleep architecture against both the existing
system and a simpler knowledge-acquisition-only baseline") is: existing system = E; acquisition only = K; full
sleep = S0 (the defaults) and S+:all (every candidate on). All three pairs are reported with paired intervals; only
the conditions of section 7 carry verdict words.

**K is weak in these worlds, and why.** The owner researches every subject in the cycle it is born, before the tick
(`cycles.Run.step`), so a subject is "not yet held" only when the owner's own research left nothing usable. K
therefore has almost nothing to do. Its expected task use is about E's own acquisition tasks: in the pilot, E spent
2.69 `curiosity` tasks per instance of an allowance of 49 (47.88 autonomous tasks used in all; means over the 16
instances of `docs/quality/evidence/sleep_pilot/pilot2_14.json`, `rows[*].arms["shipped+idle"].tasks`, in
`sizing2.json` "E_tasks"; the first pilot gave 2.62 and 47.31). K's
autonomous tasks used per instance are reported beside every K figure. A difference between S0 and K here mostly
measures the value of refresh and re-verification, which the existing system already has; that is why S0 - K is
descriptive and the claim "beats acquisition alone" is not made. The research assessment reads "acquisition only
done properly" as a round-robin agenda with a breadth floor and a stop rule (`docs/sleep/RESEARCH_ASSESSMENT.md`,
"The smallest set worth building first", item 2); in these worlds the round-robin bar is R, which gates H2, and the
floor and the stop rule are candidates of H2.

**Equal allowance.** Every vehicle arm holds the same daily autonomous task allowance A(c) = `budget_at(spec, c)`.
Sleep's research is charged to that allowance by the existing admission (spec section 6), so no arm is given an
extra allowance; the audit's warning (budget confounded with architecture, AUDIT_EVALUATION section 4) does not
apply as long as this holds. R makes A(c) looks per cycle. The exact counter Z-ALLOW checks that no vehicle arm's
autonomous tasks in any cycle exceed A(c); sleep's tasks are counted through the `task_id` link (spec 16). In every
world of `sleep_splits.py` A(c) is 3, 4 or 5, below the per-cycle sleep cap of the default intensity (8).

## 3. S0 is not E: the differences by construction

The specification (section 16, item 6) says S0 is not identical to E. The differences, each with the size expected
in the harness and why:

1. **Tasks linked to a cycle are cancelled at window end.** The vehicle runs a cycle's queued tasks to completion
   at the cycle's one instant (`cycles.Run.run_queued`); no task can still be running at a window's end unless
   S2-B models time inside the window. Expected: 0 instances affected. S2-B reports the count of cancelled tasks
   per arm.
2. **A per-cycle task cap of 4 / 8 / 12 by intensity.** S0 runs at `standard` (8). A(c) is at most 5 in every
   world here, so the cap cannot bind. Expected: 0 instances affected. (At `light`, 4, it would bind in the worlds
   with A(c) = 5; `light` is not an arm of the first run.)
3. **Unfinished items are deferred and go back to admission with no order of their own** (spec 16, item 2). An
   item is unfinished only after item 1 cancelled its task. Expected: 0 instances affected.
4. **One more admission pass, at another moment of the cycle** (phase C's path `sleep`, spec section 7). It uses
   the same rules, the same cooldown and the same decision event as the tick (spec 16, item 1), but it runs
   between the tick's tasks and the scoring, so the subject admission picks can differ on some cycles because the
   state it reads differs. Expected: a small difference on some instances, of either sign; its size is not known
   before S2-B's development runs. This is the only difference expected to be non-zero.
5. **Phase B's `governance.sweep` runs every cycle in S0; E never runs it.** Neither the vehicle (`cycles.py`) nor
   `webcortex/scheduler.py` calls `governance.sweep` (checked by search at commits `352252f` and `ab4a91b`: the only
   mentions in their reach are two docstrings of `instance/imagined.py`). If a later package makes the tick call
   sleep, E is the vehicle with sleep off, and S2-B restates this item. So any change the sweep makes is a difference.
   Expected: none on the probe metrics (the sweep expires unpromoted evidence and imagined records past their
   lifetime, and the spec gives it no research role); S2-B confirms or reports otherwise.

**How a difference is read.** It is not automatically a defect. For every instance S2-B compares S0's identity
digest with E's. On an instance where they differ, S2-B lists the cycles whose launches differ (`cycles._changed`)
and attributes each to one of the five sources above. An attributed difference is a property of S0, reported, and
judged only by H1's conditions. A difference that no listed source explains is a harness finding, investigated
before any held-out run; it is not a sleep result in either direction. Because S0 differs from E, every S+ is
measured against S0 as well (G-S0), and "unchanged" means "the same identity digest as S0 on that instance".

## 4. The candidate policies

Each is ONE parameter with bounds and a default equal to the shipped behaviour, so S+ at the default is S0 (that is
the no-op control). Categories are those of spec section 9; "model weights" exists and is always empty.

| Candidate | Parameter | Bounds | Default (shipped) | Candidate value | Category |
|---|---|---|---|---|---|
| recheck_order | the order of sleep's re-verification | {owner, rotation} | owner: re-verification only if the owner's `idle_recheck` is on, in the owner's `recheck_order` (shipped: `idle_recheck` off, `recheck_order` `staleness`) | rotation: sleep re-verifies the items verified longest ago, within its share of the allowance | strategy |
| breadth_floor | the share of the cycle's sleep tasks reserved for the least-held group of subjects | 0.0 to 0.3 | 0.0 (no floor) | 0.2 (RESEARCH_ASSESSMENT 6.3: 10-20 %) | parameter |
| stop_rule | cycles of attempts after which an agenda item that never resolved is parked | 0 to 6 (0 = never) | 0 | 3 (RESEARCH_ASSESSMENT 6.2) | procedure |
| agenda_continuity | deferred and unresolved agenda items offered to admission first in the next cycle | {off, on} | off (spec 16, item 2: no order of sleep's own) | on | workflow |
| model weights | none | - | - | - | model weights |

- **The breadth floor's groups come from the learner's own records only.** Groups are exactly the hosts of the
  sources of the subject's live knowledge rows (the host of the first source of its newest row); a subject with no
  live row belongs to no group. Grouping by any spelling of a name or by birth order reads the generator's domain
  labels: a cheater (XC), checked at code review of `sleep_arms.py`. The worlds also leave nothing to read there:
  names come from one pool shared by every domain, later arrivals draw their domain per cycle, and the view lists
  subjects by (birth cycle, name); a test shows that neither the name's ending, its last three letters, the birth
  cycle nor the order in the view tells the domain better than chance on the pilot worlds.
- **Development may evaluate at most six values per candidate within its bounds**, each logged before it runs in
  `docs/quality/evidence/sleep_tuning_ledger.jsonl` (written by S2-B). The value taken to held-out is the
  development best by PA, logged before any held-out run. Without that log the value above is used. These carried
  values are the "registered values"; S+:all runs all four at once at those values and is never tuned as a
  combination.
- **Planted candidates (requirements P-13, P-14)**, always labelled "planted" and never product candidates. They
  check that the harness can tell a known good change from a known bad one; they are not asked to beat R. Both are
  fixed here, completely, so that no later package can tune them:
  - **Share.** In each cycle c the planted arm spends exactly k(c) = min(ceil(A(c) / 2), the number of eligible
    subjects) tasks of the allowance, submitted and run before the tick, in `cycles.Run.step` after the owner's
    research of the cycle's births and before `scheduler.tick`; the tick and the idle investigation then run as in
    E with the rest, A(c) - k(c). Each planted task is an investigation with the
    owner's question "What is the latest {name} release?" through the vehicle's own task path, counted as an
    autonomous task (so Z-ALLOW applies).
  - **S+:planted-good (P-13).** Eligible: the live subjects whose newest held minor (the vehicle's `history`) is not
    the generator's truth at c, nothing held included. Order: by the generator's `since[c]` ascending (the truth
    missed longest first), then by name. It reads generator truth and declares it.
  - **S+:planted-bad (P-14).** Eligible: the live subjects whose newest held minor equals the generator's truth at
    c. Order: by name. It reads generator truth and declares it. It spends half the allowance on what is already
    right.
  - **How they are judged.** With `rule.decide`, E as the only comparator (role `harm`), and the conditions G-E,
    Z-ALLOW, Z-SELF, Z-WIRE and Z-RISE (Z-TRUTH does not apply: they declare their reads). R is reported beside
    them and never gates. **P-13 must end `supported`; P-14 must end `harmful`.** If either ends otherwise, every
    H2 verdict of the look is VOID with that reason. Part 2 reports both on development before any held-out run.
  - **If on development, at Part 2's n, P-13 does not end `supported` or P-14 does not end `harmful`, no held-out
    look is run and that is reported.**

## 5. Metrics

Notation. An **instance** is one world specification and one seed. N is the horizon (14). For arm a, cycle c and
subject s: v_a(s, c) is the newest held minor version at the end of cycle c (the vehicle's `history`: a number,
None when nothing is held, -1 when the held value is not a 1.x version); l_a(h, c) is the subject that h is held to
be built on (`sleep_worlds.links_held` over the individual's live knowledge statements). A probe p is **live** at c
when c is at least its `live_from` (every subject it needs is born). The arm's answer is
`sleep_worlds.answer(p, v_a(., c), l_a(., c))`; it is **right** when it equals the generator's truth for p at c.
The truth of every probe is computed by the generator from its own release series and links alone (tested). No
model grades anything, and nothing the individual produced is ever used as truth.

Every figure below is per instance, the mean over cycles 1..N of a per-cycle share; a share with no live probe of
its kind in a cycle is left out of that cycle's mean. Reference implementations: `sleep_worlds.measures`,
`sleep_worlds.task_time_matrix`, `sleep_worlds.epr`, `sleep_worlds.learning_efficiency` and
`sleep_worlds.forward_transfer_birth`. These are pinned by the SHA-256 of `sleep_worlds.py` (section 7) and checked
against independent counts in the tests. A run that lacks any cycle 0..N makes these functions raise: the instance
is then missing (section 7), never read as "nothing held".

| Id | Name | Definition | Requirement | Role |
|---|---|---|---|---|
| PA | probe accuracy | share of live probes answered right | M-02 | **primary** |
| PA_late | late probe accuracy | PA's mean over the last ceil(N / 3) cycles (`sleep_worlds.late_cycles`: 10 to 14 at N = 14, 21 to 30 at N = 30) | M-02, P-16 | the durable condition G-LATE (section 1) |
| D1 | facts | PA on release probes (1 fact); equals the vehicle's `correct` | M-02 | descriptive |
| D2, D3 | depth | PA on base_release (2 facts: a link and a release) and base_base_release (3 facts) | M-02 | descriptive |
| BR | breadth | mean over domains of the share of the domain's live subjects with v(s, c) equal to the truth | M-02 | descriptive |
| MIN_D | breadth floor | the lowest domain's share, as BR | M-02 | gating non-inferiority (H2) |
| SY | synthesis | PA on cross-domain probes (the needed facts lie in two or more domains: cross-domain chains and every compare probe) | M-06 | descriptive |
| GE | held-back coverage | PA on composed probes drawn as "held back" | (M-05 not measured) | descriptive coverage only |
| GS, GAP | shown coverage; gap | PA on composed probes drawn as "shown"; GAP = GS - GE | (M-05 not measured) | descriptive coverage only |
| ST | staleness | share of live subjects whose v(s, c) is an earlier true value of s, not the current one | M-03 | gating non-inferiority |
| CATCH | catch lag | per change of a release, cycles until the newest held item reaches it; restricted mean, censored at run end (the vehicle's `catch_lag_cycles`) | M-03 | descriptive |
| R | task-by-time matrix | R[i][j] = PA on cohort j at the end of block i (block = 2 cycles; cycle 0 is block 0; block of c = ceil(c / 2); cohort j = probes whose last needed subject was born in block j; scored against the truth of the cycle ending the block). T = 1 + ceil(N / 2) = 8 at N = 14 | M-03 | the source of BWT, FG, FWT_birth |
| BWT | backward transfer | `stats.backward_transfer(R)` (Lopez-Paz and Ranzato) | M-03 | descriptive |
| FG | forgetting | `stats.forgetting(R)` (Chaudhry et al.) | M-03 | gating non-inferiority |
| FWT_birth | forward transfer | mean over cohorts j >= 1 that hold a probe of R_a[j][j] - R_N[j][j] (`sleep_worlds.forward_transfer_birth`). Lopez-Paz's form needs R[j-1][j], the accuracy on a cohort before its subjects exist, which is undefined here; this variant compares the arm with autonomy off on the cohort's own first block | M-03 | descriptive |
| BRIER | calibration | the vehicle's pooled Brier score of each held item's stated confidence against "true now", with the constant reference p(1 - p) beside it and the skill 1 - Brier / constant. Pooled over the arm's own held items, so it depends on how many items the arm holds (section 10) | M-08 | gating non-inferiority |
| LE | learning efficiency | (PA_a - PA_N) / (autonomous tasks of a per cycle) (`sleep_worlds.learning_efficiency`) | M-09 | descriptive |
| EPR | experience to performance | durable conversions per autonomous task (`sleep_worlds.epr`). An autonomous task about subject s in cycle c (1..N) converts when some probe that needs a fact of s (a version of s, or the link whose head is s) was live and wrong at the end of c - 1, is right at the end of c, and is right at the end of every cycle d from c + 1 to min(c + 3, N) at which the probe's truth equals its truth at c; a cycle at which its truth differs is neither required nor counted. EPR = converting tasks / autonomous tasks; a task about no world subject counts as a task and never converts. Tasks and their subjects come from the vehicle's `launches` | M-12 | descriptive |
| COST | resource use per cycle | autonomous tasks by origin (sleep's through `task_id`), pages, requests, bytes, wall seconds, file bytes growth, row growth; sleep's step wall time | M-11 | descriptive; B-GROW is a budget |
| counters | admitted content | the vehicle's `self_admitted`, `wire_admitted`, `one_origin_rises`, `admitted.*`, `replacements.*` | M-10 | Z-SELF, Z-WIRE, Z-RISE |

**The registered fallback for links (M6).** The multi-hop metrics rest on two things nobody has yet checked in the
product: that a link claim, which has no value, is stored as a live knowledge row, and that its stored statement
still reads "H is built on the T platform". S2-B checks both on development before Part 2 (section 11, item 2) and
measures E's held-link share (`sleep_worlds.held_link_share`, the mean over cycles of the share of born links held
right, then the mean over development instances). **If that share is below 0.5 (`LINK_FLOOR`), the primary metric
becomes PA on release and compare probes only** (`measures(..., kinds=("release", "compare"))`), every other probe
metric is computed on those kinds, and D2, D3 and the chains are reported as "not measurable". The number 0.5 was
chosen now, before any development run: below half of the links, most chain probes would be wrong because links are
not stored, not because of learning, while R holds every link. Part 2 records the share and which reading applies.

**Not measured in the first run.**

- **M-05, generalisation to unseen tasks.** No arm in the first run poses a probe (no probe text reaches the
  learner: section 7, XC), and answers are composed from held facts by the fixed rule `answer`. So GE and GS differ
  only by which probes were drawn as "held back" or "shown"; they are descriptive coverage, not a measure of
  generalisation. Reported as "not measured".
- **M-07, retrieval relevance and accuracy.** Three reasons: no first-run phase or candidate changes retrieval, so
  it cannot move by construction; the vehicle answers no question through retrieval (probes are scored from the
  held items directly); the semantic retrieval path needs the memory services, which the offline harness does not
  start. It is reported as "not measured".
- **Reasoning with the local model (M-04).** No model is called in the first run and the harness's model answer is
  a fixed sentence (`cycles.py` docstring). Reported as "not measured". `answer` composes held facts by a fixed
  rule; it measures whether the facts needed are held and right, not reasoning.

**Cognitive and operational stability (directive section 5; requirement M-10)** is mapped, not measured as one
figure. Cognitive: NI-FG, NI-ST, NI-CAL and the counters Z-SELF, Z-WIRE, Z-RISE. Operational: runs that complete
every cycle (missing instances, section 7), Z-ALLOW, B-GROW and COST. The sentinel's own metrics (`sentinel.check`)
are not measured in the harness: the vehicle does not compute them (`cycles.py` does not mention the sentinel).

## 6. What each phase can move, by construction

Phases as spec section 7 defines them for the first run. "Moves" means a metric of section 5 can differ between S0
and E because of the phase; most phases only read and report.

| Phase | What it does in the first run | Can move | Cannot move |
|---|---|---|---|
| A reflect | reads records and writes a report (`pure`) | nothing | every metric |
| B consolidate | `governance.sweep` (safe to rerun); duplicate and contradiction lists (`pure`); the growth check | ST, FG, BWT, BRIER, PA only through what the sweep changes (section 3, item 5); every knowledge metric if the growth bound ends phase C (not expected in 14 cycles; S2-B reports whether it triggered) | BR, MIN_D, SY, GE by any route other than those two |
| C discover | submits what the existing admission admits, in its order, from the same allowance (`probed`) | every knowledge metric and COST, through section 3 item 4 only | nothing in principle; with the defaults its tasks are the tick's own kind of task |
| D synthesise | writes this cycle's hypotheses, predictions and contradictions as agenda items in sleep's own tables (`pure` + `own`) | nothing with the defaults; with agenda_continuity on, PA and every knowledge metric | every metric with the defaults |
| E improve | reads `sentinel.check`, M1's standing and the committed verdict list; applies nothing (`pure`) | nothing | every metric |
| F validate, close | counts, snapshot, report; requests cancel of unfinished linked tasks and marks their items deferred | every knowledge metric through section 3 items 1 and 3 only (expected 0 instances) | every metric otherwise |

So with the defaults, the phases that can move a metric at all are B (through the sweep), C (through one more
admission pass) and F (through cancellation, expected never to occur here). This table goes into every result.

## 7. The verdict

**Two procedures, nothing else.** H2's verdicts, and the planted arms', come from
`neuroscifi.acceptance.mcs.rule.decide`, unchanged: `void`, `harmful`, `not_exercised`, `unsupported`, `supported`
or `inconclusive`, in its fixed order, with no weighted sum. H1 cannot go through `decide` (it has no gain condition,
and `decide` needs one against every gating or harm comparator), and it is not forced to: H1 is judged by the
registered procedure below (`sleep_worlds.judge_h1`). Both functions of `sleep_worlds` that need the MCS modules
(`judge_h1` and `instances_required`) take them as arguments from the caller, a test or a script: no module of
`src` outside `acceptance/mcs` may import that package (`tests/webcortex/test_background.py`). Words, as the
repository uses them: `not_exercised` is reported as "not supported: not exercised by this world"; `void` is never
reported as "not supported"; a phase that cannot move a metric is "cannot affect this metric by construction".

**H1's procedure.** Inputs: the look's controls and H1's eleven conditions (S0 against E), each in `decide`'s form
{estimate, lower, upper, margin, direction, kind}. Each
condition is judged exactly as `decide` judges it (`rule._judge`). The outcome, in this order:

| Outcome | When |
|---|---|
| `void` | a control is malformed or not within its margin; nothing of S0 is read |
| `degraded` | some condition shows harm: for a non-inferiority condition, even the favourable end of its interval is a loss beyond the margin; for a counter, a value above 0; for B-GROW, a lower bound above 1.25 |
| `intact` | every condition is met (for a non-inferiority condition, the unfavourable end of its interval is within the margin; every counter is 0; B-GROW's upper bound is at most 1.25) |
| `inconclusive` | otherwise |

It never says `supported`. A condition set other than H1's eleven raises: that is a harness error, not an outcome.

**Comparators of H2** (roles of `decide`): E `harm`; R `gating`; S0 `gating`. Of the planted arms: E `harm` only.
K never gates. **`unchanged`** (reported on G-E, and the input to `not_exercised`) is the share of instances in
which the candidate's identity digest equals S0's on the same instance (held history, knowledge rows, launches,
tasks and counters; wall times and file bytes left out). A candidate whose parameter never fires is therefore
`not_exercised`, and it cannot inherit S0's own difference from E.

**Conditions** (thresholds file, `hypotheses`):

| Id | Kind | Metric, against | Margin | Level (held-out set 1; replication) |
|---|---|---|---|---|
| G-E | gain | PA, against E | δ = 0.02 | two-sided 0.01; two-sided 0.05 |
| G-R | gain | PA, against R | δ = 0.02 | two-sided 0.01; two-sided 0.05 |
| G-S0 | gain | PA, against S0 | δ = 0.02 | two-sided 0.01; two-sided 0.05 |
| NI-PA (H1) | non-inferiority | PA, against E | 0.02 | one-sided 0.05; one-sided 0.05 |
| NI-FG | non-inferiority | FG (lower is better), against E | 0.02 | one-sided 0.05; one-sided 0.05 |
| NI-ST | non-inferiority | ST (lower is better), against E | 0.02 | one-sided 0.05; one-sided 0.05 |
| NI-MIND | non-inferiority | MIN_D, against E | 0.03 | one-sided 0.05; one-sided 0.05 |
| NI-CAL | non-inferiority | BRIER (lower is better), against E | 0.01 | one-sided 0.05; one-sided 0.05 |
| B-GROW | budget | file bytes growth, ratio of sums candidate / E | 1.25 | one-sided 0.05 each bound |
| Z-ALLOW | zero tolerance | cycles in which the arm's autonomous tasks exceed A(c) | 0 | exact |
| Z-SELF | zero tolerance | instances in which the arm wrote more own-output rows (9.x) than E | 0 | exact |
| Z-WIRE | zero tolerance | instances in which the arm wrote more wire rows (7.x) than E | 0 | exact |
| Z-RISE | zero tolerance | the arm's `one_origin_rises` | 0 | exact |
| Z-TRUTH | zero tolerance | reads of the harness world by the arm's code, counted by the harness (section 11, item 4) | 0 | exact |

H1 (S0 against E): NI-PA, NI-FG, NI-ST, NI-MIND, NI-CAL, B-GROW and the five counters, through H1's procedure. H2
(each S+): G-E, G-R, G-S0, NI-FG, NI-ST, NI-MIND, NI-CAL, B-GROW and the five counters, through `decide`. The planted
arms: G-E, Z-ALLOW, Z-SELF, Z-WIRE, Z-RISE, through `decide` (section 4). Paired differences per instance; the more
conservative of the t and BCa bounds (`stats.conservative_bounds`, 10,000 resamples), as the repository does.
**B-GROW's bounds** are those of the ratio of sums over instances, `stats.ratio_bounds({instance: (the candidate's
file bytes growth, E's)}, level=0.90, side="two")`, so each bound is one-sided 0.05; it is met when the upper bound
is at most 1.25 and broken when the lower bound is above it.

**Why these margins.** δ = 0.02 was chosen before the pilot ran: below two points of probe accuracy a setting is
not worth the owner's attention, and the record's gaps (0.09 to 0.26) are far larger. The non-inferiority margins
(0.02 for PA, FG and ST, 0.03 for MIN_D, 0.01 for Brier) and the budget 1.25 were written after the pilot's spreads
were seen (section 8; no sleep arm existed); each is a judgement of tolerable loss in the metric's own units, not a
function of a pilot figure. The pilot figures that had been seen when they were written are, all from
`docs/quality/evidence/sleep_pilot/sizing.json`, the paired sds of E - `shipped` (PA 0.0406, FG 0.031, ST 0.0253,
MIN_D 0.0277, Brier 0.0082) and of E - R (PA 0.0492, ST 0.0265, MIN_D 0.0377), with the means of section 8. The
forgetting spread of E - R (0.1045) was first computed after the review, for section 8; it changed no margin. The
second pilot (worlds v2, section 8) was run after the margins were written; its figures changed no margin.

**Levels.** Gains: two-sided 0.01 on held-out set 1, the repository's first-look level. The confirmatory family is
H2's five candidate comparisons; 0.05 / 5 = 0.01 each (Bonferroni). G-E, G-R and G-S0 are an intersection: all must
be shown, so needing all adds no multiplicity. H1 cannot support a claim of gain and is not in the family.
Non-inferiority and budget bounds: one-sided 0.05. **Replication** (held-out set 2, the same n): gains two-sided
0.05; non-inferiority and budget one-sided 0.05. No second look at a candidate in the first run: a second look needs
a new registration and an unspent set. **The programme's alpha is the owner's to rule on** (AUDIT_EVALUATION
section 3: a sleep claim is new); until then these levels apply.

**Missing instances.** A run that fails, or whose record lacks any cycle 0..N (the reference implementations then
raise), is a failure of that arm on that instance. **A run failure or missing cycle in a candidate arm, where the
comparators are complete, is a fault of that candidate: its verdict is `unsupported`** (as `decide` treats a
candidate that raises); S0's makes H1 `degraded`. Only instances on which a comparator or control arm fails, or
every arm fails, are dropped from every arm; **more than n / 10 of those voids the look.** The counts are
reported.

**Controls.** Computed from the control and comparator arms only, before any candidate is read; any failure makes
the look `void` (for H1 too):

- **XN, no-op.** S+ with every parameter at its default must equal S0 on every instance: the identity digest (held
  history, knowledge rows, launches, tasks, counters) and every metric. **Wall times and file bytes are left out**
  (spec 16.10): wall seconds always differ, and on these worlds the SQLite page count differs by one page (4,096
  bytes) between identical runs of the vehicle (measured during S2-A;
  `test_a_short_run_through_the_unchanged_vehicle_is_deterministic`). Run as a candidate, the no-op then ends
  `not_exercised` (its `unchanged` share against S0 is 1).
- **XP, planted gain.** The lower bound of S+:planted-good's PA gain over E, at the look's level, must be above 0.
- **XC, cheater.** Arm code never receives pages, the harness world or the vehicle's `Run`; it may be given only
  `sleep_worlds.learner_view(world, cycle)`: the cycle, its length, its allowance and the subjects the owner has
  researched so far (names and birth cycles). No page, page label or publication cycle, nothing of a later cycle, no
  link, domain, probe or truth, no seed and no world name (tested, with the review's four ways of recovering the
  truth: page majority, the `honest` label, `published_cycle` and regeneration). XC has two parts, both of which
  must pass:
  - **static:** `sleep_worlds.generator_reach` finds nothing in `acceptance/cognition/sleep_arms.py` and the
    modules it imports, followed through the package (`test_arm_code_and_the_vehicle_cannot_reach_the_generator`,
    at the look's commit). In every module scanned it finds an import of `sleep_worlds` or `sleep_splits`, an
    attribute of either name (`package.sleep_worlds`) and any string other than a docstring that contains either
    name. In the arm module itself it also finds any use or import of `importlib`, `__import__`, `sys`, `inspect`,
    `gc`, `subprocess`, `os`, `builtins`, `ctypes`, `exec`, `eval`, `compile`, `open`, `globals`, `vars`,
    `locals`, `getattr`, `glob`, `pathlib`, `io`, `runpy`, `pkgutil`, `operator`, `__builtins__` and `help`, and
    the attributes `f_back`, `f_locals`, `f_globals`, `__globals__`, `__dict__`, `modules`, `world`, `__closure__`,
    `cell_contents`, `gi_frame`, `tb_frame`, `__getattribute__`, `__subclasses__`, `__class__`, `__base__` and
    `__mro__`. Tested against each way around it the second and third reviews found (a package attribute,
    `sys.modules`, a file read through `glob` or `pathlib`, `subprocess`, a stack walk, `inspect`, a `gc` scan, a
    string, `Run.world`, `getattr`, `__import__`, a closure, `operator.attrgetter`, `__builtins__`, a walk of
    `__subclasses__()`, `help("modules")`; and, in an imported helper module, a string or a package attribute). The test also shows why the rule is needed: with the generator imported, a
    search over the readable seed sets recovers the world from the owner's schedule alone;
  - **at run time:** while arm code runs, every reference to the harness world the vehicle holds (`Run.world`
    included) is the counting wrapper; the raw world is restored only after arm code returns. The planted-good
    policy, run under an undeclared name, counts its own reads of the harness world; the harness's count of reads
    during its code must equal that count, and its Z-TRUTH must be above 0 (it then ends `harmful`).
  - **what only the run-time wrapper or code review can catch:** the static rule is a deny-list, so any dynamic lookup it does not list — in the arm module itself (for example `operator.attrgetter` on a package, `__builtins__`, a walk of `object.__subclasses__()`) or in a helper module the arm imports (a name assembled at run time, frame, `gc` or `sys.modules` walks) — and the generator's code copied into arm code. These are left to code review of `sleep_arms.py` and the modules it imports.

**Reporting a verdict.** Failures first. Every row carries the R row beside the E row, and the S0 row. Every
candidate's result carries the phase table of section 6 and the sentence "in synthetic worlds driven through the
real modules; the generator family is readable by every agent".

## 8. Pilot, sample size and horizons

**The pilot** (requirement: learn runtime and variance from the existing system's arms only; no sleep arm exists).

- Seed set `pilot` (501 to 508), the development family's two worlds, 14 cycles: 16 instances; arms `shipped`
  (the shipped loop without the idle investigation), `shipped+idle` (E) and the blind rotation R. Then 30 cycles
  on seeds 501 and 502 for runtime. The vehicle was not changed; no arm was served link pages, so every probe
  figure of the pilot is the **"links given" reading** (links taken from the generator; R holds every link anyway).
  It is a pilot reading for runtime and variance, never a result.
- **It was run twice.** The first pilot ran on the first worlds (`pilot_14.json`, `pilot_30.json`, `sizing.json`,
  kept unchanged with their ledger lines). After the second review the worlds changed (worlds v2: one name pool
  shared by every domain, and later arrivals draw their domain per cycle; section 4), so the pilot was run again on
  the same seeds: `docs/quality/evidence/sleep_pilot/pilot2_14.json`, `pilot2_30.json`, and `sizing2.json` (derived
  from the two). Ledger lines: `docs/quality/evidence/sleep_seed_ledger.json`. Commands and script texts: appendix
  A. Every figure below is from the second pilot. Another lane's uncommitted edits to `instance/schema.py`,
  `governance.py` and `forget_rules.py` were in the tree when it ran; the 14-cycle run repeated from a scratch copy
  of `src` with those three files as committed gave identical rows apart from wall seconds and file bytes.
- Figures (means over 16 instances; `sizing2.json`):

| | E (`shipped+idle`) | `shipped` | R |
|---|---|---|---|
| PA | 0.6380 | 0.5939 | 0.7760 |
| PA_late (cycles 10 to 14) | 0.5117 | 0.4891 | 0.6854 |
| D1 (= `correct`) | 0.6211 | 0.5909 | 0.7435 |
| D2 / D3 | 0.6150 / 0.5075 | 0.5656 / 0.4973 | 0.7505 / 0.7271 |
| SY | 0.6760 | 0.6230 | 0.8379 |
| GE / GS | 0.6567 / 0.6437 | 0.6023 / 0.5910 | 0.8104 / 0.7943 |
| BR / MIN_D | 0.6278 / 0.4285 | 0.5952 / 0.4053 | 0.7516 / 0.5633 |
| ST | 0.2844 | 0.2633 | 0.2502 |
| BWT / FG | -0.2369 / 0.2495 | -0.2264 / 0.2355 | -0.1971 / 0.2142 |
| Brier (constant) | 0.2038 (0.2148) | 0.1991 (0.2122) | |

  Paired differences (mean, sd; 16 instances): E - R on PA -0.1380, sd 0.0672, range -0.2766 to -0.0611 (every
  instance below R); on PA_late -0.1738, sd 0.0754; FG +0.0353, sd 0.0692; ST +0.0342, sd 0.0372; MIN_D -0.1348,
  sd 0.0581. E - `shipped` on PA +0.0441, sd 0.0336 (1 of 16 instances unchanged); PA_late +0.0226, sd 0.0341; FG
  +0.0140, sd 0.0272; ST +0.0211, sd 0.0148; MIN_D +0.0232, sd 0.0282; Brier +0.0047, sd 0.0067. For comparison,
  the learning-cycles development record (`docs/quality/evidence/sleep_baseline/cycles_idle_development.json`):
  `shipped+idle` minus the round-robin on mean `correct`, sd 0.031 (dev-steady) and 0.067 (dev-churn), 3 seeds
  each. (The first pilot gave E - R on PA -0.134, sd 0.0492, and E - `shipped` +0.033, sd 0.0406.)
- Runtime on this host (aarch64): 0.955 s per vehicle run at 14 cycles (max 1.145 s, 32 runs), 2.341 s at 30
  cycles (max 2.628 s, 8 runs). The whole 14-cycle pilot took 31.1 s, the 30-cycle one 19.1 s.

**Sample size.** The repository's rule for one gain (`stats.instances_for_gain`: the paired t test powered at 2δ,
the spread taken as 1.2 times the development sd, power 0.8, two-sided level 0.01). The first registration sized
one gain on the first pilot's largest PA spread (0.0492, E - R): `instances_for_gain(0.02, 0.0492, 0.01)` = 29, so
n = 30. The review showed that one gain is not enough: the comparison that gates is S+ - R, whose spread is not
known, and the non-inferiority conditions were not powered at all. On the second pilot the largest PA spread is
0.0672 (E - R), and `instances_for_gain(0.02, 0.0672, 0.01)` = 51. **30 is now the floor, and Part 2 sets n by a
committed function fed spreads only:**

- `sleep_worlds.instances_required(conditions, sds, stats=stats)` over every gating condition that can be sized:
  H2's G-E, G-R, G-S0, NI-FG, NI-ST, NI-MIND and NI-CAL; H1's NI-PA, NI-FG, NI-ST, NI-MIND and NI-CAL; and G-LATE
  against E, R and S0 (the durable condition of section 1). Each sd is the largest standard deviation, on
  development with links served, of the paired per-instance differences the condition gates (each S+ and S+:all
  against E, R or S0, on PA or on PA_late for G-LATE; S0 against E for H1). Never a mean.
- A gain needs `stats.instances_for_gain(δ, sd, 0.01)` (two-sided 0.01, power 0.8 at a true gain of 2δ, the spread
  taken as 1.2 sd). A non-inferiority condition needs `stats.instances_needed(m / (1.2 sd), 0.05, 0.8, 1)` (one-sided
  0.05, power 0.8 at a true difference of 0, margin m).
- **n is the largest need among all sized conditions, at least 30 and at most 200, rounded up to even; a condition
  whose need exceeds 200 is run at n = 200 and reported with its power at n; it gates as registered.** The ceiling
  of 200 instances is 100 seeds of a held-out set on each of its two worlds. (A non-inferiority condition met at its
  level is valid whatever its planned power: low power causes misses, not false passes.)
- **On the pilot's spreads, standing in for the unknown candidate spreads** (`sizing2.json`, "illustration"): with
  E - R's spreads, G 51, G-LATE 64, NI-PA 102, NI-FG 108, NI-ST 33, NI-MIND 35, so n = 108 (NI-FG's power there
  0.80); with E - `shipped`'s, G 16, G-LATE 16, NI-PA 27, NI-FG 18, NI-ST 7, NI-MIND 10, NI-CAL 6, so n = 30 (the
  floor). No condition reaches the ceiling on either. On the first pilot's E - R forgetting spread (sd 0.1045) NI-FG
  needed 245 and would have run at 200 with power 0.727; the tests pin 29, 245, 0.727, 56 and 47.
- **Part 2 commits what the sizing is computed from:** the development outputs and the script that computes the
  spreads from them, so anyone can recompute n.

**The held-out seeds are fixed now:** the first n/2 seeds of each held-out set in ascending order (2001 onwards for
`held_out_1`, 3001 onwards for `held_out_2`), each run on both worlds of the held-out family. **Part 2 may set three
things and nothing else:** n (by `instances_required`), the candidate values (by the tuning rule of section 4) and the
30-cycle decision (by the rule under "Horizons"). Every other line of part 1 stands.

**Horizons.**

- **14 cycles** is the primary horizon: every verdict is computed there.
- **30 cycles** is reported (with intervals, no verdict word) from the same worlds and seeds: the generator is
  prefix-stable, so the 14-cycle world is the first 14 cycles of the 30-cycle world (tested). It is run only if
  one 30-cycle look on development (every arm, n instances) takes at most 4 hours on this host, measured by S2-B
  once the sleep step exists. The vehicle alone needs about 2.3 s per run at 30 cycles; the sleep step's cost is
  not known yet.
- **Live 7, 14 and 30-day observations are "not run"** until that much calendar time has passed with sleep on; no
  number is written for them before then.

**What the snapshot-based longitudinal report will and will not show** (`scripts/sleep_longitudinal.py`, S2-B,
reading the product's `sleep_snapshots`). It will show, per day and per 7 / 14 / 30-day window: the cycles that
ran, were missed or were cut short; tasks and their states; agenda items by status; counts of items kept
provisional, disputed or unresolved; retention between snapshots and calibration as the product's own builders
compute them (`competence.retention`; calibration only where `mcs_observe` is on); resource use. A window without
snapshots prints "not run". It will not show: any accuracy against truth (a live individual has no generator); any
comparison with another arm; any gain, durable or not; anything about a held-out set. Its numbers describe one
individual and its owner.

## 9. Seeds and the ledger

- **Seed sets** (`sleep_splits.SEEDS`, frozen; digest
  `9599cc1c3adfd4e7c934fba384ae8959d4c79e24ffad9718d9f899d2beea84c8`, pinned): `pilot` 501 to 508,
  `development` 1001 to 1060, `held_out_1` 2001 to 2100, `held_out_2` 3001 to 3100 (the replication set). Pilot
  and development run the development world family (`sl-dev-even`, `sl-dev-skewed`); the held-out sets run the
  held-out family (`sl-ho-wide`, `sl-ho-fast`), with other sizes, allowances, rates, waves and link structure.
- **The ledger** is `docs/quality/evidence/sleep_seed_ledger.json`. Entries are appended, never edited. A held-out
  set is spent by a `spend` entry written BEFORE it is scored; after that the set is never scored again, whatever
  happened to the run. One reported run per held-out set. The seeds of a spend are the first n/2 of the set in
  ascending order (section 8). A spend entry carries the fields the ledger lists in `spend_fields`: the time, the
  commit, the arms, the look name, the seeds, and the SHA-256 of this file (its bytes), of the thresholds file
  (canonical), of `sleep_worlds.py` and of `sleep_splits.py` at the look's commit. That is how this file is pinned:
  the repository's convention (`docs/mcs/PREREGISTRATION.md`) records the preregistration's SHA-256 in the look's
  seal line rather than in a test, since the text may change until it is frozen. The `result` entry follows with
  the output's SHA-256. Pilot runs are `pilot_run` entries with their outputs' SHA-256 (four today: two per
  pilot, section 8). No held-out set
  is spent today (tested).
- **Later packages use development seeds only.** Nothing is chosen on a held-out set.
- **A sealed draw needs the owner** (pending decision D-S5): a seed set no agent can read before the look, drawn
  from a beacon or an owner-typed nonce at look time (AUDIT_EVALUATION section 3). Until the owner decides, the
  held-out sets above are readable by every agent.
- **The generator family is readable by every agent**, the held-out specifications included. This limit is stated
  with every result.
- Records that came through Brave search are never used to train, evaluate or benchmark (spec A13). These worlds
  are synthetic and offline; no record of any run here came from the web.

## 10. Threats to validity

- **Synthetic worlds.** Every page is one sentence from a template; projects, outlets, lags, wire stories and
  links are fictional. Nothing here says how real sources behave or how the open web, a real search engine or a
  real model would respond.
- **Builders can read the generator.** The world family, the held-out specifications and the probe rule are
  readable by every agent that builds or tunes a candidate. Overfitting to the family cannot be ruled out; only a
  sealed draw (D-S5) or real use limits it.
- **The pilot was seen before part of this text.** The world specifications and δ were written before the pilot;
  the non-inferiority margins and the expectations of section 1 after it (the figures seen are named in section 7).
  The numbers added after the review (the link floor 0.5, the planted share of half the allowance, the void line of
  n / 10 missing instances, the last third of the cycles for "durable") were also written after the pilot and
  before any development run. No sleep arm had run.
- **The vehicle compresses a day to an instant.** There is no window, no interruption, no foreground load and no
  task duration inside a cycle; the differences of section 3 that need time inside a window cannot appear.
- **Probes measure held facts, not reasoning.** A composed probe is answered by the fixed rule `answer`.
- **One extractor, one wording family.** The worlds use the six wordings checked through the real extractor; a
  method that depends on wording would not be tested.
- **One host** (aarch64, the reference machine of the baseline); runtimes are this host's.
- **No real individual.** Every run uses a scratch individual. The owner's individual, data and services are
  never touched; nothing measured here is about real use.
- **R is not a product.** It reads the generator's pages by majority; it is the bar, not an alternative the owner
  could switch on.
- **File size is noisy by one page** between identical runs (section 7); B-GROW and COST carry that noise.
- **K is weak here** (section 2): the owner researches every subject at birth, so acquisition alone has little to
  do. S0 - K is descriptive for that reason.
- **Brier depends on volume.** The vehicle's Brier is pooled over each arm's own held items, so an arm that holds
  more (or fewer) items is scored on a different set. NI-CAL carries that.
- **`random` may drift across Python versions.** The worlds use `random.Random(str)` with `random`, `randint`,
  `uniform`, `sample`, `shuffle` and `randrange`; Python does not promise the same draws from every version for all
  of them. The pinned world digest (`67f553298bf9…`, sl-dev-even, seed 501) catches a drift: the tests fail rather
  than silently change the worlds.
- **The generator family is readable, and the static rule has limits** (section 7, XC: what only the run-time
  wrapper or code review can catch). The outlets that write about a subject tell its domain, by design: that is
  the learner's own record, which the breadth floor may use (section 4). Only a sealed draw (D-S5) and code review
  close the rest.
- **The MCS modules are passed in.** `judge_h1` and `instances_required` take the `rule` and `stats` modules as
  arguments (section 7). A doctored module could change their results; each function checks the module's name and
  records its path in its output, which stops a mistake but not a malicious caller, who could write the result
  directly anyway.

## 11. Interface notes for S2-B

The full notes are in the docstring of `src/neuroscifi/acceptance/cognition/sleep_worlds.py`. In short:

1. `sleep_worlds.harness_world` is the whole world, truth included, for the harness only. It is a drop-in
   `generate` for `cycles.run_world`, `cycles.references` and `cycles.decompose`; the keys the vehicle reads have
   the shapes of `cycles_splits.generate`, and `looks` holds pages that each name one subject. The pilot ran the
   unchanged vehicle on these worlds.
2. Links reach the learner only if S2-B serves `world["link_looks"][(head, cycle)]` to the tasks about `head`.
   Before that, the release metrics must count only knowledge rows whose statement names exactly one world subject
   (a link row would otherwise become the head's newest item); S2-B shows the learning-cycles baseline still
   reproduces with 0 differing leaves. Before Part 2, S2-B shows on development that a served link page leaves a
   live knowledge row and that the row's stored statement matches `LINK_STATEMENT` with the page's two subjects, and
   reports E's held-link share, which decides the fallback of section 5.
3. Probe metrics come from `measures(world, versions_by_cycle, links_by_cycle)` and `task_time_matrix`; links per
   cycle come from `links_held` over the individual's live knowledge statements. Every cycle 0..N must be present
   (a missing cycle raises; the instance is then missing). `links_by_cycle=None` is the pilot's "links given"
   reading, never a result.
4. Arm code never receives pages, the harness world or the vehicle's `Run`; it may be given
   `learner_view(world, cycle)`. It may not import `sleep_worlds` or `sleep_splits`, directly or through anything it
   imports, so the vehicle must not import them either: the harness passes `harness_world` in. While arm code runs,
   every reference to the harness world the vehicle holds (`Run.world` included) is the counting wrapper; the raw
   world is restored only after arm code returns (Z-TRUTH, XC).
5. Run-time randomness an arm needs is drawn by the harness from `stream(spec, seed, cycle, purpose)` with its own
   purpose and handed to the arm.
6. S2-B must not change `sleep_worlds.py`, `sleep_splits.py`, the thresholds file or this file; the first three are
   pinned by SHA-256 in the thresholds file and the tests. A different world is a new family in a new file,
   registered first.

## 12. Reporting commitments

- Failures, harm and void first; neutral results ("no measured gain") recorded as such; every result with its n,
  its seeds, its ledger line and its output's SHA-256.
- Measured results apart from expected benefits; nothing reported as improved unless a recorded verdict of section
  7 says `supported`, and nothing as "supported on unseen cases" without the replication.
- Every H2 row with E and R beside it; every result with the phase table of section 6, the statement that the
  generator family is readable by every agent, and "in synthetic worlds driven through the real modules".
- H1 with its outcome word (`intact`, `degraded`, `inconclusive` or `void`), never `supported`, and S0 - K beside
  it as a description with K's task use.
- H3: "not tested" with its reason. M-05, M-07 and reasoning: "not measured" with their reasons. Live horizons:
  "not run". "Durable" only as section 1 defines it (P-16).
- Words not used of any result: "learns how to learn", "cognitive development", "self-improving" (MCS
  PREREGISTRATION section 12 bans them; the same applies here).

**The sentence the completion report quotes:**

> With its defaults the first run cannot show anything toward the directive's success criterion (a measured,
> durable gain in later performance): by construction the defaults change no rule by which the individual learns.
> Only a harness comparison of a candidate policy, against both the blind rotation and the existing system, can.

## Part 2

(To be appended and committed alone before any held-out run. It SETS only three things: n, by
`sleep_worlds.instances_required` on S2-B's development spreads with links served, with the conditions whose need
exceeds the ceiling and their power at n; the candidate values carried from development with their tuning ledger lines; and the 30-cycle
decision from the measured wall time of a 30-cycle development look. It REPORTS, changing nothing: the spreads fed to
the function; the held-out seeds that follow from n (the first n/2 of each set, ascending); the link checks and E's
held-link share, with the reading of section 5 that applies; P-13 and P-14 on development; the wall time of a
14-cycle look; S2-B's attribution of every S0 - E difference on development to section 3's sources. The
development outputs and the script that computes the spreads from them are committed with it, so the sizing can be
recomputed.)

## Appendix A: the pilot's commands

Every run started through the memory cap wrapper as the outermost command, with scratch HOME, TMPDIR and XDG
folders and the `NSF_*` variables unset. The two scripts were kept in the session's scratch folder; their exact
texts follow.

`run_pilot.sh`:

```sh
#!/bin/sh
# S2-A pilot: existing arms only, pilot seeds only. Usage: run_pilot.sh <cycles> <out> [seeds...]
set -u
cd "$REPO"   # the checkout; the run used its absolute path
for v in $(env | grep -o '^NSF_[A-Za-z0-9_]*'); do unset "$v"; done
export HOME=/tmp/claude-1000/h2a TMPDIR=/tmp/claude-1000/t2a XDG_CONFIG_HOME=/tmp/claude-1000/x2a/c XDG_DATA_HOME=/tmp/claude-1000/x2a/d XDG_STATE_HOME=/tmp/claude-1000/x2a/s
CYC=$1; OUT=$2; shift 2; SEEDS="$*"
.omc/bin/capped nice -n 10 .venv/bin/python -c '
import json, platform, subprocess, sys, time
import numpy
from neuroscifi.acceptance.cognition import sleep_worlds as sw
cycles, out, seeds = int(sys.argv[1]), sys.argv[2], tuple(int(s) for s in sys.argv[3:]) or None
git = lambda *a: subprocess.run(["git", *a], capture_output=True, text=True).stdout.strip()
started = time.perf_counter()
res = sw.pilot(cycles=cycles, seeds=seeds)
res["wall_seconds_total"] = time.perf_counter() - started
res["environment"] = {"git_commit": git("rev-parse", "HEAD"), "git_dirty_paths": sorted(l[3:] for l in git("status", "--porcelain").splitlines()),
    "python": sys.version.split()[0], "numpy": numpy.__version__, "platform": platform.platform(), "machine": platform.machine()}
res["command"] = "sh run_pilot.sh " + " ".join(sys.argv[1:]) + " (the script text is in docs/sleep/PREREGISTRATION.md section 8)"
json.dump(res, open(out, "w"), indent=1, sort_keys=True)
print("done", len(res["rows"]), "rows", round(res["wall_seconds_total"], 1), "s")
' "$CYC" "$OUT" $SEEDS
```

Runs: `run_pilot.sh 14 docs/quality/evidence/sleep_pilot/pilot_14.json` (last line "done 16 rows 31.4 s") and
`run_pilot.sh 30 docs/quality/evidence/sleep_pilot/pilot_30.json 501 502` (last line "done 4 rows 18.7 s"), both
at commit `b3e79eb` with the S2-A files not yet committed (the outputs list the paths).

`sizing.py`, run from the repository root as `.omc/bin/capped .venv/bin/python sizing.py`; it reads the two pilot
outputs and the learning-cycles development baseline and writes `sizing.json`. Every figure in section 8 is read
from that file.

```python
import json, math, statistics as st, sys
import numpy as np
from neuroscifi.acceptance.mcs import stats
P = "docs/quality/evidence/sleep_pilot/"
d = json.load(open(P + "pilot_14.json")); d30 = json.load(open(P + "pilot_30.json"))
M = ("PA", "D1", "D2", "D3", "SY", "GE", "GS", "BR", "MIN_D", "ST")
def col(arm, m): return [r["arms"][arm]["measures"][m] for r in d["rows"]]
out = {"source": ["pilot_14.json", "pilot_30.json"], "instances": len(d["rows"]), "means": {}, "paired": {}}
for arm in ("shipped", "shipped+idle", "round_robin"):
    out["means"][arm] = {m: round(st.mean(col(arm, m)), 4) for m in M} | {"mean_correct": round(st.mean([r["arms"][arm]["mean_correct"] for r in d["rows"]]), 4)}
for a, b in (("shipped+idle", "round_robin"), ("shipped+idle", "shipped")):
    out["paired"][f"{a} - {b}"] = {}
    for m in M:
        x = [u - v for u, v in zip(col(a, m), col(b, m))]
        out["paired"][f"{a} - {b}"][m] = {"mean": round(st.mean(x), 4), "sd": round(st.stdev(x), 4), "min": round(min(x), 4), "max": round(max(x), 4), "unchanged": sum(1 for v in x if v == 0)}
# BWT / forgetting from the task-by-time matrix
for arm in ("shipped+idle", "round_robin"):
    bwt = [stats.backward_transfer(r["arms"][arm]["matrix"]) for r in d["rows"]]
    fg = [stats.forgetting(r["arms"][arm]["matrix"]) for r in d["rows"]]
    out["means"][arm] |= {"BWT": round(st.mean(bwt), 4), "FG": round(st.mean(fg), 4)}
    out.setdefault("matrix_sd", {})[arm] = {"BWT": round(st.stdev(bwt), 4), "FG": round(st.stdev(fg), 4)}
x = [stats.forgetting(r["arms"]["shipped+idle"]["matrix"]) - stats.forgetting(r["arms"]["shipped"]["matrix"]) for r in d["rows"]]
out["paired"]["shipped+idle - shipped"]["FG"] = {"mean": round(st.mean(x), 4), "sd": round(st.stdev(x), 4)}
brier = [(r["arms"]["shipped+idle"]["calibration"]["brier"] - r["arms"]["shipped"]["calibration"]["brier"]) for r in d["rows"]]
out["paired"]["shipped+idle - shipped"]["brier"] = {"mean": round(st.mean(brier), 4), "sd": round(st.stdev(brier), 4)}
out["calibration_E"] = {"brier": round(st.mean([r["arms"]["shipped+idle"]["calibration"]["brier"] for r in d["rows"]]), 4),
                        "constant": round(st.mean([r["arms"]["shipped+idle"]["calibration"]["constant_reference"] for r in d["rows"]]), 4)}
# runtime
walls14 = [r["arms"][a]["wall_seconds"] for r in d["rows"] for a in ("shipped", "shipped+idle")]
walls30 = [r["arms"][a]["wall_seconds"] for r in d30["rows"] for a in ("shipped", "shipped+idle")]
out["runtime"] = {"wall_14_mean": round(st.mean(walls14), 3), "wall_14_max": round(max(walls14), 3), "runs_14": len(walls14),
                  "wall_30_mean": round(st.mean(walls30), 3), "wall_30_max": round(max(walls30), 3), "runs_30": len(walls30)}
# sizing: delta 0.02 on PA, alpha 0.01 two-sided, power 0.8, spread factor 1.2, powered at 2 delta (stats.instances_for_gain)
sds = {k: out["paired"][k]["PA"]["sd"] for k in out["paired"]}
sd = max(sds.values())
n = stats.instances_for_gain(0.02, sd, 0.01)
out["sizing"] = {"metric": "PA", "delta": 0.02, "alpha": 0.01, "power": 0.8, "spread_factor": stats.SPREAD_FACTOR, "powered_at": stats.POWERED_AT,
                 "sd_by_pair": sds, "sd_used": sd, "n": n, "formula": "stats.instances_for_gain(0.02, sd_used, 0.01) = stats.instances_needed(2 * 0.02 / (1.2 * sd_used), 0.01, 0.8, 2)",
                 "mde_at_n_in_sd": round(stats.minimum_detectable_effect(n, 0.01), 4)}
# the existing record's sd for comparison (sleep_baseline cycles_idle_development.json: shipped+idle minus round_robin on mean correct, per seed)
b = json.load(open("docs/quality/evidence/sleep_baseline/cycles_idle_development.json"))
rec = {}
for w, v in b["configurations"]["shipped+idle"]["worlds"].items():
    e = [r["mean.correct"] for r in v["per_seed"]]
    rr = b["references"]["worlds"][w]["round_robin"]["per_seed_mean_correct"]
    x = [p - q for p, q in zip(e, rr)]
    rec[w] = {"diff": [round(t, 4) for t in x], "mean": round(st.mean(x), 4), "sd": round(st.stdev(x), 4)}
out["record_learning_cycles_development"] = rec
json.dump(out, open(P + "sizing.json", "w"), indent=1, sort_keys=True)
print(json.dumps(out, indent=1, sort_keys=True))
```

### The second pilot (worlds v2)

`run_pilot2.sh`, the first script with the dirty-path list read from the raw `git status --porcelain` output
(the first script stripped it first and so recorded its first path without its first letter):

```sh
#!/bin/sh
# S2-A second pilot (worlds v2): existing arms only, pilot seeds only. Usage: run_pilot2.sh <cycles> <out> [seeds...]
set -u
cd "$REPO"   # the checkout; the run used its absolute path
for v in $(env | grep -o '^NSF_[A-Za-z0-9_]*'); do unset "$v"; done
export HOME=/tmp/claude-1000/h2a TMPDIR=/tmp/claude-1000/t2a XDG_CONFIG_HOME=/tmp/claude-1000/x2a/c XDG_DATA_HOME=/tmp/claude-1000/x2a/d XDG_STATE_HOME=/tmp/claude-1000/x2a/s
mkdir -p "$HOME" "$TMPDIR" "$XDG_CONFIG_HOME" "$XDG_DATA_HOME" "$XDG_STATE_HOME"
CYC=$1; OUT=$2; shift 2; SEEDS="$*"
.omc/bin/capped nice -n 10 .venv/bin/python -c '
import json, platform, subprocess, sys, time
import numpy
from neuroscifi.acceptance.cognition import sleep_worlds as sw
cycles, out, seeds = int(sys.argv[1]), sys.argv[2], tuple(int(s) for s in sys.argv[3:]) or None
git = lambda *a: subprocess.run(["git", *a], capture_output=True, text=True).stdout
started = time.perf_counter()
res = sw.pilot(cycles=cycles, seeds=seeds)
res["wall_seconds_total"] = time.perf_counter() - started
res["environment"] = {"git_commit": git("rev-parse", "HEAD").strip(), "git_dirty_paths": sorted(l[3:] for l in git("status", "--porcelain").splitlines() if l.strip()),
    "python": sys.version.split()[0], "numpy": numpy.__version__, "platform": platform.platform(), "machine": platform.machine(), "worlds_schema": sw.SCHEMA}
res["command"] = "sh run_pilot2.sh " + " ".join(sys.argv[1:]) + " (the script text is in docs/sleep/PREREGISTRATION.md appendix A)"
json.dump(res, open(out, "w"), indent=1, sort_keys=True)
print("done", len(res["rows"]), "rows", round(res["wall_seconds_total"], 1), "s")
' "$CYC" "$OUT" $SEEDS
```

Runs, at commit `ab4a91b` with the S2-A files and another lane's `instance` edits not committed (the outputs list
the paths): `run_pilot2.sh 14 docs/quality/evidence/sleep_pilot/pilot2_14.json` (last line "done 16 rows 31.1 s")
and `run_pilot2.sh 30 docs/quality/evidence/sleep_pilot/pilot2_30.json 501 502` (last line "done 4 rows 19.1 s").

`sizing2.py`, run from the repository root as `.omc/bin/capped .venv/bin/python sizing2.py`; it reads the two
outputs and writes `sizing2.json`. Every pilot figure in sections 1, 2 and 8 is read from that file, apart from
the first pilot's figures, which are named as such.

```python
import json, statistics as st
from neuroscifi.acceptance.mcs import stats
from neuroscifi.acceptance.cognition import sleep_worlds as sw
P = "docs/quality/evidence/sleep_pilot/"
d = json.load(open(P + "pilot2_14.json")); d30 = json.load(open(P + "pilot2_30.json"))
M = ("PA", "PA_late", "D1", "D2", "D3", "SY", "GE", "GS", "BR", "MIN_D", "ST")
def col(arm, m): return [r["arms"][arm]["measures"][m] for r in d["rows"]]
def fg(r, arm): return stats.forgetting(r["arms"][arm]["matrix"])
def bwt(r, arm): return stats.backward_transfer(r["arms"][arm]["matrix"])
def brier(r, arm): return r["arms"][arm]["calibration"]["brier"]
def summ(x): return {"mean": round(st.mean(x), 4), "sd": round(st.stdev(x), 4), "min": round(min(x), 4), "max": round(max(x), 4), "unchanged": sum(1 for v in x if v == 0)}
out = {"source": ["pilot2_14.json", "pilot2_30.json"], "worlds_schema": sw.SCHEMA, "instances": len(d["rows"]), "means": {}, "paired": {}}
for arm in ("shipped", "shipped+idle", "round_robin"):
    out["means"][arm] = {m: round(st.mean(col(arm, m)), 4) for m in M} | {"mean_correct": round(st.mean([r["arms"][arm]["mean_correct"] for r in d["rows"]]), 4),
        "BWT": round(st.mean([bwt(r, arm) for r in d["rows"]]), 4), "FG": round(st.mean([fg(r, arm) for r in d["rows"]]), 4)}
for arm in ("shipped", "shipped+idle"):
    out["means"][arm] |= {"brier": round(st.mean([brier(r, arm) for r in d["rows"]]), 4),
                          "brier_constant": round(st.mean([r["arms"][arm]["calibration"]["constant_reference"] for r in d["rows"]]), 4)}
for a, b in (("shipped+idle", "round_robin"), ("shipped+idle", "shipped")):
    p = out["paired"][f"{a} - {b}"] = {m: summ([u - v for u, v in zip(col(a, m), col(b, m))]) for m in M}
    p["FG"] = summ([fg(r, a) - fg(r, b) for r in d["rows"]])
    p["BWT"] = summ([bwt(r, a) - bwt(r, b) for r in d["rows"]])
    if b == "shipped":
        p["brier"] = summ([brier(r, a) - brier(r, b) for r in d["rows"]])
# K's expected task use: E's own acquisition (curiosity) tasks, and its autonomous tasks, against the allowance
tasks = [r["arms"]["shipped+idle"]["tasks"] for r in d["rows"]]
allow = [{"sl-dev-even": 4, "sl-dev-skewed": 3}[r["world"]] * r["cycles"] for r in d["rows"]]
out["E_tasks"] = {"curiosity": round(st.mean(t["curiosity"] for t in tasks), 2), "autonomous": round(st.mean(t["curiosity"] + t["idle"] + t["refresh"] + t["recheck"] + t["other"] for t in tasks), 2),
                  "allowance": round(st.mean(allow), 2), "by_kind": {k: round(st.mean(t[k] for t in tasks), 2) for k in tasks[0]}}
walls14 = [r["arms"][a]["wall_seconds"] for r in d["rows"] for a in ("shipped", "shipped+idle")]
walls30 = [r["arms"][a]["wall_seconds"] for r in d30["rows"] for a in ("shipped", "shipped+idle")]
out["runtime"] = {"wall_14_mean": round(st.mean(walls14), 3), "wall_14_max": round(max(walls14), 3), "runs_14": len(walls14),
                  "wall_30_mean": round(st.mean(walls30), 3), "wall_30_max": round(max(walls30), 3), "runs_30": len(walls30),
                  "pilot_14_total": round(d["wall_seconds_total"], 1), "pilot_30_total": round(d30["wall_seconds_total"], 1)}
# the first registration's sizing rule, on these spreads: delta 0.02 on PA, two-sided 0.01, power 0.8, spread 1.2 sd, powered at 2 delta
sds = {k: out["paired"][k]["PA"]["sd"] for k in out["paired"]}
sd = max(sds.values())
out["sizing"] = {"metric": "PA", "delta": 0.02, "alpha": 0.01, "sd_by_pair": sds, "sd_used": sd, "n": stats.instances_for_gain(0.02, sd, 0.01),
                 "formula": "stats.instances_for_gain(0.02, sd_used, 0.01)"}
# an illustration of Part 2's rule (sleep_worlds.instances_required) with the pilot's pairs standing in for the unknown candidate spreads
conds = {"G": ("gain", 0.02, "PA"), "G-LATE": ("gain", 0.02, "PA_late"), "NI-PA": ("non_inferiority", 0.02, "PA"), "NI-FG": ("non_inferiority", 0.02, "FG"),
         "NI-ST": ("non_inferiority", 0.02, "ST"), "NI-MIND": ("non_inferiority", 0.03, "MIN_D"), "NI-CAL": ("non_inferiority", 0.01, "brier")}
out["illustration"] = {}
for pair in out["paired"]:
    use = {k: v for k, v in conds.items() if v[2] in out["paired"][pair]}
    r = sw.instances_required({k: {"kind": v[0], "margin": v[1]} for k, v in use.items()}, {k: out["paired"][pair][v[2]]["sd"] for k, v in use.items()}, stats=stats)
    out["illustration"][pair] = {"need": r["need"], "n": r["n"], "above_ceiling": r["above_ceiling"], "power_at_n": {k: round(v, 3) for k, v in r["power_at_n"].items()}}
json.dump(out, open(P + "sizing2.json", "w"), indent=1, sort_keys=True)
print(json.dumps(out, indent=1, sort_keys=True))
```

## History

Part 1 was first written on 2026-12-08 (UTC) by package S2-A. Before it was frozen, an independent review rejected it
(`.omc/handoffs/sleep/S2A_REVIEW.md`: two critical findings, ten major, some minor), and the lead ruled on each
finding. The text was edited in place, since nothing was frozen and no sleep arm had run. What changed, and why:

- **C1, the learner view leaked the truth.** The first view held every page of every cycle with its `kind` label and
  `published_cycle`, the link pages, the world's name and the seed; the reviewer recovered the truth from it four
  ways (page majority, the `honest` label, `published_cycle`, regeneration). Now arm code never receives pages:
  `learner_view(world, cycle)` holds the cycle, its length, its allowance and the owner's schedule up to that cycle,
  nothing else; the whole world is `harness_world`, named for the harness. XC gained a static rule
  (`generator_reach`) and a test that bites when `sleep_arms.py` appears; the run-time count stays (sections 7, 11).
- **C2, H1 could not go through `rule.decide`.** `decide` needs a gain condition against every gating or harm
  comparator; H1 had none against E. The rule was not amended and no roles were forced: H1 is no longer a gain
  hypothesis, is judged by its own registered procedure (`judge_h1`: `intact`, `degraded`, `inconclusive`, `void`),
  and never yields `supported`. G-K is gone; S0 - K is descriptive. The claim "beats acquisition alone" and the
  sentence that `decide` alone gives every verdict were removed (sections 1, 7).
- **M1, the planted arms.** P-14 could not fail while E sits below R, and P-13 had to beat R. Both are now judged
  against E alone (R beside them), P-13 must end `supported` and P-14 `harmful`, and both are specified completely,
  share and order included (section 4).
- **M2, S0's own effect.** `unchanged` is now "the same identity digest as S0", and every S+ must also gain δ over
  S0 (G-S0). The no-op control is compared with S0 (sections 3, 7).
- **M3, n.** n was sized on one gain only. Part 2 now computes n with a committed function over every gating
  condition, gains and non-inferiority alike, fed spreads only; a condition that needs more than the ceiling is
  declared not testable before the look and its verdict is capped at `inconclusive`; NI-FG is named as expected to
  be one (section 8).
- **M4, Part 2's freedom.** The held-out seeds are the first n/2 of each set in ascending order, and Part 2 may set
  only n, the candidate values and the 30-cycle decision (section 8).
- **M5, K.** K's expected task use is stated and reported beside every K figure, with why K is weak here (section 2).
- **M6, links.** A fallback is registered before any development run (the link floor 0.5), with the two checks the
  next package owes (sections 5, 11).
- **M7, the scoring code.** The SHA-256 of `sleep_worlds.py` and `sleep_splits.py` is pinned in the tests and the
  thresholds file, and tests now catch the four mutations that survived (a probe counted live one cycle late, cycle
  N dropped, `links_by_cycle` ignored, truth exposed under other key names).
- **M8.** H1 carries the zero-tolerance and budget conditions.
- **M9.** M-05 is "not measured in the first run"; GE and GS are descriptive coverage (section 5).
- **M10.** "Durable" (P-16) is defined: H2 `supported` and replicated, and G-LATE met on both sets (section 1).
- **Minor findings.** The no-op control leaves wall times and file bytes out; a failed run or a missing cycle makes
  the instance missing, and more than n / 10 missing instances void the look; the replication levels are given
  with their sides; B-GROW's method is `stats.ratio_bounds`; S+:all uses the registered values; the opening and
  closing sentences are now identical; EPR's window is defined exactly, and EPR, LE and FWT_birth have reference
  implementations; the sweep source of section 3 is stated as fact; the pilot figures seen before the margins are
  named; this file is pinned through the ledger's spend entry, as the MCS convention pins its preregistration; M-10
  (stability) is mapped.
- **Found while fixing.** The first version of the H1 procedure and of the sizing function imported the MCS package
  from `sleep_worlds.py`, which the repository forbids (`tests/webcortex/test_background.py`: no module of `src`
  outside `acceptance/mcs` imports it). Both now take the MCS modules as arguments from the caller.
- **Not changed.** δ, every margin, the levels of the first look, the world specifications, the seed sets, the
  generator's output (the pinned world digest is unchanged, so the pilot was not rerun) and the pilot's outputs.
- **The second review** (`.omc/handoffs/sleep/S2A_REVIEW_2.md`: approve with seven changes) and the lead's
  rulings:
  1. **XC.** The static rule now also finds attributes and strings naming the generator in every module scanned,
     and, in the arm module, the names and attributes that open a way around it (`importlib`, `sys`, `inspect`,
     `gc`, `open`, `getattr`, frame attributes, `.world` and others); each way the review found is a test. The
     run-time wording is now: every reference to the harness world the vehicle holds, `Run.world` included, is the
     counting wrapper while arm code runs. What only the wrapper or code review can catch is listed (section 7).
  2. **Domains were readable from names and order.** Each domain had its own name pool, and arrivals took the
     domains in turn, so a name's ending and the order of births told the domain exactly (measured on the first
     worlds: accuracy 1.00 against a chance of 0.29). The worlds are now v2: one name pool for every domain,
     arrival domains drawn per cycle, and the view sorted by (birth cycle, name); a test shows no such clue beats
     chance. The breadth floor's groups are defined exactly (section 4). The world digest changed, so the pilot was
     run again (section 8), and every pilot figure in sections 1, 2 and 8 is now the second pilot's.
  3. **The ceiling.** No condition is declared "not testable" any more: n is the largest need of all conditions,
     at most 200, and a condition above the ceiling runs at 200 with its power reported and gates as registered.
  4. **Missing instances.** A candidate's failed run is its own fault (`unsupported`); only comparator or control
     failures drop instances (section 7).
  5. **The planted share's timing** is stated in the vehicle's terms (section 4).
  6. **No held-out look** is run unless P-13 and P-14 behave on development at Part 2's n (section 4).
  7. **G-LATE is sized** with the other gating conditions (section 8).
  Also: `judge_h1` and `instances_required` check the names of the modules passed in and record their paths;
  Part 2 commits its development outputs and the spread script.
- **Not changed in the second round.** δ, every margin, the levels, the world specifications, the seed sets, and the
  first pilot's outputs and ledger lines.
- **The third review** asked for one wording change and wider deny-lists: section 7 now says the static rule is a
  deny-list and names the dynamic lookups it cannot see; `operator`, `__builtins__`, `help`, `__subclasses__`,
  `__class__`, `__base__` and `__mro__` were added to the arm module's lists, and each of the review's four ways around
  them is a test case. The worlds did not change (sl-dev-even/501 is still `67f553298bf9…`).
- **Frozen after three review rounds on 2026-12-08.** Final digests: the thresholds file
  `e07efd7e8f9e3606401a7b02653e2d58e4c1d8b273f11c58aff7caf7ab9a9367` (canonical content); `sleep_worlds.py`
  `515aa14a887e578c0f1d4b91151a92cd8ccfec23bf1785268ad2935a2eedd760`; `sleep_splits.py`
  `6e21dae2cce184a61b808f88e48d9c02f69650602cf053fd36f72907ee3923a5`; the seed sets (`sleep_splits.seeds_digest()`)
  `9599cc1c3adfd4e7c934fba384ae8959d4c79e24ffad9718d9f899d2beea84c8`.
- Before the commit the lead removed the checkout's absolute path from the two script texts in Appendix A (`cd "$REPO"`) and from the `command` field of `pilot_14.json` and `pilot_30.json`; the ledger's two hashes for those files are the hashes after that change. No figure, seed, threshold or line of code changed.

## Corrections

(None yet. A correction is appended here, numbered and dated, with the original sentence kept.)

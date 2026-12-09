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

Not yet written. It is committed after the development pilot of the evaluator's worlds (which sets sizes and the
gap rule's count) and before any mechanism is run on any world.

## Part 2: the learning policy

Not yet written. It is committed after Part 1's development records and before any run it governs.

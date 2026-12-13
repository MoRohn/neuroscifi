# The learning cycle (RECURSIVE): where it stands

Written 2026-12-10 on `recursive-learning`, before the merge into `main`. The registration and its development
record are in `docs/learning/PREREGISTRATION.md`; the records named below are under `docs/quality/evidence/`.

## The question, and the answer so far

The owner's directive of 2026-12-09 set one criterion: can the Neuro agent become more capable through its own
experience, and can it become progressively better at the process of becoming more capable?

**Neither is shown.** On generated development lives the agent's decision record finds where its decisions go
wrong and names a cause. The step after that, turning such a gap into a change that was tested and kept, never
produced a change that passed its own checks. Nothing in this repository supports the statement that the agent
learned or got better. No selection, confirmation, replication or sealed life was drawn.

## Added for the v1 release candidate (2026-12-13, lane L)

Measured and reported only. No change was made to the practice generator, the fidelity checks, the keep rule's
checks or thresholds, a cost vector, a default, a preregistration or a sealed or held-out set; no registered run
was made. No learning gain is shown, now as before.

1. **A candidate that only defers passes the keep rule on practice data.** At change share 0.6, on 36 practice
   variants (seeds 1000 to 1035, 453 days), the keep rule judges learned-v1 holding `DEFER_EVERYTHING` against
   rules-v1 `eligible` (gain 0.473, lower bound 0.225). It gave up all 198 of the days on which rules-v1 acted
   and acted right, by the variants' truth. Counted by `tests/learning/test_learning_deferral.py`, which recounts
   the right acts from the truth independently of the product's own count.
2. **Unnecessary deferral was not measured before this change.** Every search's and test's record, and the
   candidate's training and test figures, now carry `defer`: the candidate's share of deferred decisions, the
   parent's, and the right acts the parent took on days the candidate deferred. The comparison harness has the
   same measure (`acceptance/learning/metrics.deferral`). The keep rule does not read it: a test runs the keep
   rule on the same inputs with and without these figures and gets the same answer.
3. **Rollback left residue; repaired.** After `nsf learning rollback`, the rolled-back candidate's reference
   requests still counted against the ask budget (on the audit's case, three requests with a budget of 3, the
   next decision found 3 asks used where a never-adopted copy found 0), its open request stayed open after the
   rollback, and restoring the parent wrote "adopted by you" to the ledger. Now only the active candidate's
   requests count, a rollback closes its open requests with the reason, and restoring the parent has its own
   ledger words. On 30 generated lives (the MCS public development draws; learning's check and confirmation lives
   were not used), adopted on day 3 and rolled back on day 9, days 10 to 15 decide, ask and leave requests open
   exactly as a copy that never adopted (`tests/learning/test_learning_rollback_residue.py`).
4. **Smaller repairs in the same lane.** Sleep's stop (the owner's activity, a cancel) is now asked between the
   variants of the night's `sets` stage, not only in the test stage: a stopped stage is charged what it lived and
   drawn again the next night, ending in the same record as a night that was not stopped
   (`tests/sleep/test_learning_sleep_step.py`). The wake report is read under four headings (what was reviewed,
   what changed, what needs your approval, what is still uncertain). The demonstration's claim was rewritten to
   what it shows on this tree (the table below).

The repairs that would change what learning does wait for the owner: the generator's change share and tail, a
fidelity check (F3) that can pass and fail at a night's sizes, and any keep-rule check against deferral (D-R11,
confirmed by the owner 2026-12-13: a separately registered amendment, or learning stays at `observe`).

## What is in the tree

Everything is opt-in and off after setup (`nsf learning config`; the setting `learning` is `off`, `observe` or
`propose`). Nothing changes a decision unless the owner adopts a change (`nsf learning adopt`).

| Part | Built | Run on development lives | Reviewed by a separate pass | Result that may be cited | On by default |
|---|---|---|---|---|---|
| Decision record: traces, settlement by the owner's confirmations and by references (`learning/trace.py`, `record.py`) | yes | yes | yes | labels from confirmations are right but rare (about 2 per individual in 810 days) | no |
| Labels from a decision's own later readings, and the gap rule with causes (`learning/estimate.py`, `diagnose.py`) | yes | yes, on 16 lives it was not developed on | yes | a gap that allows a change in 10 of 16 lives; 0.80 of the marked decisions wrong by the evaluator's truth; null control 1 of 16 (`learning_pilot_dev.json`, block `d_evidence_rule_v1`) | no |
| Explanations and experiments before a search (`learning/hypotheses.py`, `search.py`, `local_rl.py`) | yes | on practice worlds | yes | no cause shown to beat deferring on practice (`learning_discovery_dev.json`) | no |
| Practice, candidate search, the test in a fresh process, the keep rule (`learning/practice.py`, `candidate.py`, `cycle.py`) | yes | yes | yes | with generic practice, adopted changes lowered the score on six lives (`learning_learned_smoke.json`); the keep rule's false acceptance is unknown, 2 of 13 planted bad candidates kept (`learning_planted.json`) | no |
| Practice matched to the individual's own record, with a fidelity check before any search | yes | yes, 24 lives | yes | the check never passed: 0 of 9 lives at 90 days of traces, 0 of 14 at 900 days; nothing searched or adopted (`learning_matched_dev.json`) | no |
| The rule a learned change would use (`learned-v1`, adopted by the owner) | yes | only inside the evaluator's arms | yes | none | no |
| The optional adapter on the 0.6B model, generated practice only, in a throwaway container (`learning/adapter/`) | yes | one run | yes | a run record, no capability result (`learning_adapter_run.json`) | no |
| A reserve of Sleep's daily allowance (a setting at 0; registration Part 0) | yes | development seeds | yes | development words only (`learning_reserve_dev_14_verdict.json`) | no |
| Teaching from the decision that mattered; persistence and regression watch | no | | | | |
| Improving how the agent learns (the learning policy; registration Part 2) | no | | | | |
| The evaluator: splits, worlds, arms, the wall between truth and the arms, planted cheaters, the seal (`acceptance/learning/`) | yes | development split only | yes, four rounds on the wall | Part 1 is a draft; no comparison can run on it | not part of the product |
| The demonstration (`scripts/learning_demo.py`) | yes | yes | yes for its first version; the v1 rewrite of its claim was not reviewed apart | on this tree no candidate is reached: its planted record (13 traces) is below `match_min` (60), so every night says "Practice cannot match yet" and nothing is searched; links 1 to 3 are not reached, link 4 is not built; it exits 0 because that is what it now claims to show (`learning_demo/`, regenerated 2026-12-13). Before spec 20 link 1 passed and links 2 and 3 failed | |
| Console card, README section | no | | | | |

## Known defects left in the tree

- The practice generator at `practice = own` draws a change in nearly every practice world
  (`practice._design`: the change share saturates) and its readings after the last day never change again
  (`practice._tail`). Both make practice mark more decisions as contradicted than the individual's record does.
- The fidelity check's third measure cannot pass at the number of labelled decisions one night holds (it needs
  about 500 on each side). At `propose` a night with a gap therefore spends its practice lives and proposes
  nothing. `observe` is the mode that does what it says.
- The keep rule has no check against a candidate that merely defers.
- Two of the evaluator's wall tests were sensitive to load before 3aa8ee24; the change that settled them
  (`arms._links_and_attach` treats a thread of the parent as the parent) has not had its own review.

## Decisions that wait for the owner

1. D-R1: whether a learning policy may advance by itself (nothing is built that would).
2. D-R2: an adapter trained on the owner's own records (built: never).
3. D-R3: spending one of Sleep's held-out sets on the allowance reserve (built: no).
4. D-R4: how a sealed confirmation would be made checkable (nothing to confirm now).
5. D-R5: adoption stays with the owner (built: yes).
6. D-R6: real weights on the answer model (built: the 0.6B model in a container only).
7. D-R7: the next place a learned change may act (built: the executive only).
8. D-R8: operating-system isolation for the evaluator's children (built: stated, not namespaced).
9. D-R9: the probability an act held as a feature of `learned-v1` (built: not a feature).
10. D-R10: how long decision traces are kept (default 90 days; the setting allows up to 3,650).
11. D-R11: reopen matched practice as a separately registered amendment (fix the two generator defects, a
    fidelity check that can pass and fail at a night's sizes, kill lines stated first, then one confirmation on
    the 16 unspent development lives), or leave learning at `observe`.

## Not checked

The branch was never pushed before this merge, so it has not met CI (x86; this host is ARM). The whole
non-browser suite was not run in one pass on the merged tree; the folders the programme touches were
(`tests/learning`, `tests/acceptance/test_learning_*.py`, `tests/instance`, `tests/mcs`, `tests/sleep`, the
top-level launch and name tests). No browser test and no macOS run was made; the programme changes no page.
The final validation reviews (architecture, security, code) of the whole programme were not run; each package
had its own review.

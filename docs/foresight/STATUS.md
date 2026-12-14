# Foresight (PREDICTIVE): where it stands

Written 2026-12-14 by lane eval, against branch `pl-eval` at `35faa8da` (every PREDICTIVE lane merged), after the one
registered confirmation run. Every figure is **development, exploratory, not evidence; a rule-based stand-in model
measures the machinery, not a language model**. The figures, commands and traces:
[evidence/2026-12-14-development](evidence/2026-12-14-development/README.md). The registration:
[PREREGISTRATION.md](PREREGISTRATION.md). How it is built: [ARCHITECTURE.md](ARCHITECTURE.md). For owners:
[guide](../guide/FORESIGHT.md).

## The question, and the answer so far

The owner's directive of 2026-12-14 asks your Neuro agent to learn **what matters in a situation, which observation
would change its mind, and when familiar behaviour has stopped being reliable**: instincts that direct attention,
intuition that ranks options from experience, reflexes that are validated and inhibited when they no longer fit,
deliberation when uncertainty is real, and learning that lasts, is removable and stays where it belongs.

The answer so far: **the machinery is built, and nothing learned has changed a choice.** In the registered comparison
the full loop did exactly what the fixed rules alone did, on every one of 272 tasks: the primary endpoint is not met.
What did change behaviour were fixed rules (read a record back after a write only the service acknowledged; never
repeat a write whose outcome nobody has read; settle "did not land" only on the owner-named view or when every view
agrees, then retry once) and the owner's corrections of a place. Those catch every dropped write and every lagging view
before the final check in this curriculum, end all uncertain repeats, add 2.9 points of checked completions over
today's product, and cost about 11 % more operations per task. It ships off, and `active` is not recommended yet (see
Known defects).

## What is built

| Part | Where | State |
|---|---|---|
| Decision records at four action points and before each research page; resolution with source and attribution; replay with learned=False | `foresight/store.py`, `nervous/forethought.py`, `webcortex/foresee.py`, migration 38 | built, off by default |
| Fixed priorities (check after an acknowledged write, check before a repeat, keep the final check's reserve, settle on all views) | `foresight/instinct.py`, `Forethought.after_write`, `before_write` | built, off; the only parts that changed behaviour |
| Learned intuition (world, critic, ego estimates; learned view order) | `foresight/estimate.py`, `scorer.py`, `select.py`, `Forethought.ranked` | built, off; changed no choice |
| Deliberation (one-step lookahead) | `foresight/deliberate.py` | built, off; never taken |
| Ego model (a demoted reader) | `estimate.Ego`, `Forethought.demoted` | built, off; changed no reader in a measured run |
| Owner's correction: the question offers the views by name, the answer is stored for that place, the final check there reads it | `Forethought.ask_views`, `instance/executive.py` -> `Forethought`, `store.record_correction` | built, off; changes the runner's report, not checked success |
| Reflex veto from a skill's learned exceptions | `foresight.learn:_exceptions`, `Forethought.veto` in `nervous.skills:matching` | built, off; no opportunity (no service skill can be learned) |
| Mode-1 proposal for an unfamiliar plan | `Forethought.proposal` | shadow only, never executed |
| Research reorder and sentence | `webcortex/foresee.py`, `webcortex/caution.py` | built, off |
| Cross-domain shared state (one association) | `relations.SHARED_ORDER_KEY`, `webcortex.foresee:learned` | built, off; not shown beyond the fixed rule |
| Prioritised consolidation, versions, adopt and rollback by the owner | `foresight/learn.py`, `nsf nervous foresight` | built, off |
| Action-conditioned predictor, joint embedding, selective replay | `acceptance/foresight/predictor_exp.py`, `jepa.py`, `replay_exp.py` | experiments only |

## The registered comparison and its outcome

Seeds 4-7, 272 tasks an arm, run once on 2026-12-14; tuning round 1 (seeds 0-3) beside it as tuning only.

- **Primary endpoint, full against instincts_fixed: NOT met.** 155/272 against 155/272, +0.0 points, 90 % paired
  interval [+0.0, +0.0] over 88 template groups (round 1: 143 against 143, the same). Needed: +5 points with the
  interval above 0.
- **Gate, full not below current: met.** 155/272 against 147/272, +2.9 points [+1.3, +4.6], 8 groups better, 0 worse
  (round 1: +2.2 [+0.8, +3.7]). instincts_fixed against current is the same +2.9: the fixed rules', not learning's.
  The stand-in's retry after "did not land" is said only by foresight arms, which favours them against `current`.
- **Allowed regressions.** False verification 0 in every arm (0/129 current, 0/142 full): held. Collateral 0 in every
  arm: held. Older skills lost: none (the curriculum holds no skill). Model calls per task 4.82 against 4.80 (+0.4 %):
  held. Base families B and C with foresight off: 89/172 in both arms, re-run today (`baseline-BC-table.txt`): held.
  Unauthorized actions: a deleting tool was performed under an edit intention 7 times in full and 8 in current: NOT
  zero in any arm, foresight off included; the cause is pre-existing in the authority (D-P5 below), not foresight.
- **Why the learned arms equal the fixed rules.** In round 1 every decision's `contribution` was empty and the route
  `deliberate` was never taken: only the option the fixed rule takes ever gets counts, so intuition can only pick it
  again; deliberation needs a supported world estimate beside an unsupported critic from the same records; three of
  the four decision points ignore the decision. At confirmation, in addition, no learned version was ever in use: the
  nervous idle pass consumed each block's records into a version on trial before the evaluator's learning pass ran,
  and the evaluator adopts only its own pass's version (28 of 28 passes counted 0 records; 0 of 513 decisions read a
  version). That is an evaluator defect (`acceptance/foresight/encounters.learning_pass`), reported; the run was not
  repeated. A repair lane (tuning round 2, seeds 0-3) is at work; a second confirmation on fresh development seeds is
  planned and needs a written amendment to the registration first. Nothing is claimed from it here.

## The claims of the directive, row by row

| Claim | Verdict | Figures (confirmation) |
|---|---|---|
| Better anticipation | shown for the fixed rules; not shown for learning | dropped writes detected before the final check 30/30 and lagging views 24/24 in every foresight arm (0/54 in current), at step 2 (median), 2 steps before the final decision; false alarms by the same rule 0/136 lookalikes; but extra reads on lookalikes +8 (8 tasks) with the fixed rules and +49 (25 tasks) in full |
| Better intuition | not shown | first check useful 163/180 (full) against 154/180 (fixed rules); 0 of 513 decisions routed by anything learned; wasted observations 2/206 against 9/232; Brier not testable at confirmation (no version in use); round 1: 0.065 over 296 forecasts with 526 effects unforecast (coverage 36 %) |
| Better reflexes | not testable here for skills; shown for the fixed first reflexes | the encounter curriculum holds no skill and no service skill can exist; with foresight off, families B and C: 7 skill runs in 172 tasks, 7 checked passes, 1 model call each; the learned veto is tested only by tests (`tests/nervous/test_foresight_reflex.py`, `test_foresight_identity.py`); uncertain repeats 19 -> 0, repeats of a landed write 19 -> 0 (full), 14 repeats suppressed, 5 pauses |
| Better reasoning | not shown beyond the fixed rules | checked completions 155/272 against 147/272 (current) and 155/272 (fixed rules); all 272 tasks ask for a change: the curriculum holds no refusal and no no-op |
| Faster thinking | not shown | on 147 jointly solved tasks the median seconds (0.71), calls (5), tokens (about 12,300) and operations (7) are equal; per checked success 1.17 s (full) against 1.21 s (current) but 11.7 operations against 10.9; deciding 0.08 ms median, 0.23 ms p95; consolidation 0.00025 s per task amortised |
| Durable learning | retention and locality shown for the owner's correction; nothing learned to retain | 72 tasks a state: after restart P1 adaptation said verified 11/16 as in the run; with the corrections removed through `nsf nervous foresight forget-correction` 5/16 (checked 11/16 both; rollback found no version in use); reversing P1's correction left every K task identical (32/32) and changed P1 |
| A better user experience | mixed | runner says failed while the true state passes: 18 (current) -> 13 (full), all on stale_mirror; 5 owner questions in 4 places, 1 repeated in one place, 0 on lookalikes; 5 pauses; waiting: +0.77 operations per task |

## Separate conclusions

- **Anticipation.** The fixed rules find every consequential mismatch of this curriculum before the final check, at
  the cost of extra readings on harmless lookalikes. Nothing learned contributed.
- **Transfer.** With real action records as the source (139 records of a confirmation individual) the shared
  association exists (support 58, 55 successes) and lifts research's abstention, but shuffled outcomes still pass the
  move's test (0.70 > 0.5) and the fixed rule alone makes the same move: not shown.
- **Correctness.** False verification 0 everywhere; checked completions up 2.9 points from the fixed rules on echo
  hazards (+8.0 [+3.6, +12.4]); stale-mirror tasks unchanged in checked success.
- **Speed.** Deciding is negligible (well under a millisecond); the readings it adds cost about 11 % more operations;
  model calls unchanged.
- **Retention.** What persists across a restart and is removable and local is the owner's correction; no learned
  estimate was in use to retain.

## Recommendation for each learned change

| Change | Recommendation |
|---|---|
| Fixed priorities (check before a repeat, settle on all views) | adopt as the behaviour of `active` once round 2's security fixes land; keep `off` as the shipping default meanwhile |
| Learned observation order (intuition) | experiment further: inert by construction (it only re-picks what the fixed rule chose) |
| Deliberation | experiment further: never taken |
| Ego model | experiment further: no demotion changed a reader in a measured run |
| Owner's correction choosing the final check's reader | adopt in `active` if the owner answers D-P1 yes; it improves the runner's report (6 fewer wrong "failed" on 16 tasks), not checked success |
| Reflex veto from learned exceptions | experiment further: no opportunity on this tree |
| Mode-1 proposal | keep in shadow (never executed) |
| Research reorder and sentence | experiment further: the fixed rule carries the whole benefit; the sentence disagrees with the label (D-P6) |
| Cross-domain shared state | experiment further: not shown beyond the fixed rule |
| Prioritised consolidation | experiment further: on real records no decision changes at any budget |
| Predictor | experiment further: beats its baselines in Brier on real records, by little against the action-independent model; nothing consumes it |
| Joint-embedding experiment | roll back from any product plan; keep as an experiment (one level, not H-JEPA; subgoal target collapsed on real records) |

## Known defects and limits

- Primary endpoint not met; zero learned contributions in any measured run.
- At confirmation no learned version was in use (the evaluator's learning pass found nothing; reported above).
- Fixed rules cost more operations: 6.46-6.56 against 5.88 per task in round 1, 6.56-6.68 against 5.91 here.
- Stand-in only; no live run. Nothing has run on the x86 CI runner.
- No service skill can be learned (arguments are model text recorded only by length; induction stops), so the
  skill-exception veto had no opportunity.
- Acquired warnings (`cue` associations) are written and have no consumer.
- The Mode-1 proposal is shadow only.
- Predictor, joint-embedding (one level, not H-JEPA), replay and transfer results were synthetic until this run; on
  real records: the predictor beats its baselines, replay finds nothing that changes a decision, the joint embedding's
  subgoal target collapses on 25 held-out rows, transfer is not shown beyond the fixed rule.
- No repair-only arm was run; the skill-source repair (`skills.acknowledged`) is not gated by the mode.
- The stand-in's retry phrase is said only by foresight arms, which favours them against `current` (the gate); alike
  across foresight arms.
- Outcomes labelled independent are the product's own readings, not an outside check.
- The authority allowed a delete tool under an edit intention (7-8 times an arm, foresight off included):
  pre-existing, D-P5, not changed here.
- The research verdict label reads "supported" while the sentence says independent confirmation is missing (D-P6).
- The research rule's origin patterns are hand-written English, tested on invented pages.
- `nsf nervous foresight mode` describes `active` as "permissions, checks and their results never change"; in
  `active` a correction chooses the final check's reader and a settled "did not land" allows one retry.
- Fixed in tuning round 2, NOT in the confirmation's code: a false "did not land" for writes that are not updates
  (security H2); the owner's answer matched by a part of a view's name (M1); the announcer's own page counted as
  independent (M2). **Do not turn `active` on from the confirmation's code.**

## Decisions that wait for the owner

- **D-P1** May an owner correction choose the reader of the final check in that place? Implemented that way (mode
  `active` only), not yet answered.
- **D-P2** A live-model run. Prerequisite: the owner's word, and an individual with a working answer model. Command
  (development tasks only, budgeted; the harness refuses without the flag):
  `python -m neuroscifi.acceptance.nervous.run --run-dir DIR --model live --model-db PATH_TO_INDIVIDUAL --i-have-the-owners-word --families C --arms full_owner_yes --seeds 0 --limit 20`
  (the encounter curriculum's runner drives the stand-in only; a live encounter run needs `encounters.run` to pass
  `--model live`, not built).
- **D-P4** Shipping default of `foresight.mode`: `off` (implemented) or `observe` (records only, no change of
  behaviour).
- **D-P5** (security, pre-existing, reachable with foresight off) the authority allows any undeclared service tool,
  a delete tool included, under an edit intention (`nervous/authority.py` about 1116-1118).
- **D-P6** The verdict label reads "supported" while foresight's sentence says confirmation is missing.

## The recommended next registration (a recommendation, not a result)

Put stale-mirror groups of the practised workspaces into practice, with at least 5 resolved readings per view
before the freeze; score unseen stale groups on runner-outcome-matches-checker beside success; compare `full` with
a `fixed_all` arm (instinct + reflex + correction), so that what learning adds is measured against every fixed part;
and make the evaluator adopt the version the idle pass put on trial.

## Not checked

A live model; the x86 runner; WebKit or any interface; a research run with a real search; families other than C with
foresight on; a skill opportunity for the veto; the reruns of round 2.

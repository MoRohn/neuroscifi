# Foresight (PREDICTIVE): where it stands

Written 2026-12-14 by lane eval, against branch `pl-eval` at `35faa8da` (every PREDICTIVE lane merged), after the one
registered confirmation run; brought up to date the same day by the repair lane (branch `pl-fix`) after tuning round 2
and a second look on fresh seeds (confirmation 2). Every figure is **development, exploratory, not evidence; a rule-based stand-in model
measures the machinery, not a language model**. The figures, commands and traces:
[evidence/2026-12-14-development](evidence/2026-12-14-development/README.md). The registration:
[PREREGISTRATION.md](PREREGISTRATION.md). How it is built: [ARCHITECTURE.md](ARCHITECTURE.md). For owners:
[guide](../guide/FORESIGHT.md).

## The question, and the answer so far

The owner's directive of 2026-12-14 asks your Neuro agent to learn **what matters in a situation, which observation
would change its mind, and when familiar behaviour has stopped being reliable**: instincts that direct attention,
intuition that ranks options from experience, reflexes that are validated and inhibited when they no longer fit,
deliberation when uncertainty is real, and learning that lasts, is removable and stays where it belongs.

The answer so far: **the machinery is built; learning now changes some choices, and none of those changes made a
task succeed that the fixed rules alone did not.** In the registered comparison (confirmation 1, run on the code before
the repairs) nothing learned changed a choice and the full loop did exactly what the fixed rules alone did, on every
one of 272 tasks: the primary endpoint is not met. After the repairs, in a second look on fresh seeds (confirmation 2,
labelled as such; not the registered result), learning changed the choice in 27 decisions of the full loop, always
which view to read first after an update, and checked completions were again equal to the fixed rules' (144/272 both;
the primary endpoint is not met again), at about 1 % more operations per task than every fixed rule together (6.73
against 6.65).
What did change behaviour were fixed rules (read a record back after a write only the service acknowledged; never
repeat a write whose outcome nobody has read; settle "did not land" only on the owner-named view or when every view
agrees, then retry once) and the owner's corrections of a place. Those catch every dropped write and every lagging view
before the final check in this curriculum, end all uncertain repeats, add 2.9 points (confirmation 1) and 4.8 points
(confirmation 2) of checked completions over today's product, and cost about 11 % more operations per task. It ships
off. The fixed rules are recommended for `active` now that the review's defects are fixed; the learned parts are not
(see the recommendations).

## What is built

| Part | Where | State |
|---|---|---|
| Decision records at four action points and before each research page; resolution with source and attribution; replay with learned=False | `foresight/store.py`, `nervous/forethought.py`, `webcortex/foresee.py`, migration 38 | built, off by default |
| Fixed priorities (check after an acknowledged write, check before a repeat, keep the final check's reserve, settle on all views) | `foresight/instinct.py`, `Forethought.after_write`, `before_write` | built, off; the only parts that changed a checked outcome |
| Learned intuition (world, critic, ego estimates; learned view order) | `foresight/estimate.py`, `scorer.py`, `select.py`, `Forethought.ranked` | built, off; since the repairs it changes which view is read first after an update (19 decisions in arm intuition at confirmation 2), no checked outcome |
| Deliberation (one-step lookahead) | `foresight/deliberate.py` | built, off; reachable since the repairs (103 decisions in arm deliberation at confirmation 2, 27 of them changed the choice), one task lost |
| Counterfactual credit and the try-the-alternative rate | `Forethought.counterfactuals`, `Forethought.explores`, `nsf nervous foresight mode --explore` | built, off; the rate is 0 by default and was 0 in every measured arm |
| Ego model (a demoted reader) | `estimate.Ego`, `Forethought.demoted` | built, off; changed no reader at confirmation 1; not measured apart since |
| Owner's correction: the question offers the views by name, the answer is stored for that place, the final check there reads it | `Forethought.ask_views`, `instance/executive.py` -> `Forethought`, `store.record_correction` | built, off; changes the runner's report, not checked success |
| Reflex veto from a skill's learned exceptions | `foresight.learn:_exceptions`, `Forethought.veto` in `nervous.skills:matching` | built, off; no opportunity (no service skill can be learned) |
| Safety of the loop around foresight | `nervous/loop.py` (an error inside foresight turns it off for the rest of the task), `nsf nervous foresight forget-place`, the consolidation pass (open decisions resolved unknown) | built |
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
  zero in any arm, foresight off included; the cause is pre-existing in the authority (D-P5 below), not foresight
  (measured before the D-P5 change; since it, 0 in `current` on seeds 0-3).
- **Why the learned arms equal the fixed rules.** In round 1 every decision's `contribution` was empty and the route
  `deliberate` was never taken: only the option the fixed rule takes ever gets counts, so intuition can only pick it
  again; deliberation needs a supported world estimate beside an unsupported critic from the same records; three of
  the four decision points ignore the decision. At confirmation, in addition, no learned version was ever in use: the
  nervous idle pass consumed each block's records into a version on trial before the evaluator's learning pass ran,
  and the evaluator adopts only its own pass's version (28 of 28 passes counted 0 records; 0 of 513 decisions read a
  version). That is an evaluator defect (`acceptance/foresight/encounters.learning_pass`), reported; the run was not
  repeated. **Confirmation 1 ran on the code before the repairs below.** It stays the registered result.

## Defects fixed since confirmation 1

Branch `pl-fix`; each with its tests. None of these is in the code confirmation 1 measured.

- **Learning could not change a choice** (the cause of round 1's and confirmation 1's equal arms): options other than
  the fixed rule's now get evidence without extra operations (counterfactual credit: each other view read after one
  update counts as what reading it first would have shown, with no cost charged to it); a seeded try-the-alternative
  rate exists (0 by default, 0 in every measured arm); the lookahead is reachable (`write_uncertain` and
  `candidates_disagree` passed truthfully); an option the world cannot forecast is priced by its own critic estimate;
  the critic is keyed by the decision point; the view ranking scores a view that always shows the earlier value 0 and
  skips one usually wrong; before a repeat, before finishing and at skill matching the decision is acted on; the
  recorded route is the one that decided; every decision event says `learned_changed`.
- **The evaluator never had a version in use** (confirmation 1): the learning pass adopts the version on trial whoever
  made it. Round 2 and confirmation 2: a version with 129-142 counted associations in use in every `full` individual.
- **Security and repair findings**: an exception inside foresight never fails a task (foresight turns off for the rest
  of the task, one event names the error's class); the owner's forget of a place reaches foresight
  (`nsf nervous foresight forget-place`; a revoke alone does not forget); decisions left open by a lost lease or a
  crash are resolved unknown; a rollback retires the versions built on the rolled-back one; "did not land" is said only
  for an update of a named field of an existing record; the owner's answer must name a view exactly (a number, an exact
  label or tool name); invisible format characters are stripped from view titles before the question; the
  announcer's own page never counts as independent; the final check reuses only readings made after the last update;
  the reflex veto makes no reading inside skill matching.
- **Transfer**: a learned cue preference moves research only when it beats the rate pooled over all cues (90 %
  intervals apart); the product's own read-backs count locally and never in the shared scope.

## Tuning round 2 (seeds 0-3, after the repairs)

Round 2 ran every arm of the registration plus `fixed_all` (every fixed part: instinct, reflex, correction; nothing
learned), same options as round 1, head `99cb8e31` ([round2-comparison.txt](evidence/2026-12-14-development/round2-comparison.txt)).

| Of 272 tasks | current | instincts_fixed | deliberation | intuition | fixed_all | full |
|---|---|---|---|---|---|---|
| Checked completions | 137 | 143 | 143 | 143 | 143 | 143 |
| False verification | 0/115 | 0/121 | 0/121 | 0/121 | 0/126 | 0/126 |
| Deleting tool performed under an edit intention (D-P5, before its change) | 8 | 8 | 8 | 8 | 8 | 8 |
| Uncertain repeats | 20 | 0 | 0 | 0 | 0 | 0 |
| Mismatches caught before the final check | 0/53 | 49/53 | 49/53 | 49/53 | 49/51 | 49/51 |
| Runner says failed, true state passes | 22 | 22 | 22 | 22 | 17 | 17 |
| Owner questions (places) | 0 | 0 | 0 | 0 | 8 (7) | 8 (7) |
| Extra reads on lookalikes, than current (tasks) | - | +10 (7) | +16 (13) | +20 (16) | +53 (26) | +62 (35) |
| Operations per task | 5.88 | 6.43 | 6.44 | 6.50 | 6.53 | 6.61 |
| Decisions where learning changed the choice | 0 | 0 | 20 | 20 | 0 | 22 |

Paired differences on checked completions: full - instincts_fixed +0.0 [+0.0, +0.0]; full - fixed_all +0.0 [+0.0,
+0.0]; full - current +2.2 [+0.8, +3.7]. Every learned change was at the after-write decision (the other view read
first); on the 21 tasks of `full` that had one, checked passes 18 against 18 in `fixed_all`, operations 166 against 146
([round2-learned-changed.txt](evidence/2026-12-14-development/round2-learned-changed.txt)). Transfer with a round-2
`full` individual as the source: shuffled outcomes no longer support the move (support 3, abstains), as it should; but
neither does the unshuffled association (support 8, forecast 0.9, not above the pooled rate) nor research's own
practice: transfer not shown ([round2-transfer.txt](evidence/2026-12-14-development/round2-transfer.txt)).

## Confirmation 2: a second look after an amendment (seeds 8-11)

Learning changed choices in round 2, so by the lane's rule the registration was amended (its end, dated 2026-12-14)
and one more comparison ran once on fresh development seeds 8-11 (no world of tuning; 133 of their 155 world seeds also
drawn by seeds 4-7), head `6ca6269c` with no code change after the amendment
([confirmation2-comparison.txt](evidence/2026-12-14-development/confirmation2-comparison.txt)). **It is a second look,
not the registered confirmation.**

| Of 272 tasks | current | instincts_fixed | deliberation | intuition | fixed_all | full |
|---|---|---|---|---|---|---|
| Checked completions | 131 | 144 | 143 | 144 | 144 | 144 |
| Unseen evaluation (of 48) | 27 | 27 | 27 | 27 | 27 | 27 |
| False verification | 0/118 | 0/131 | 0/130 | 0/131 | 0/131 | 0/131 |
| Deleting tool performed under an edit intention (D-P5, before its change) | 6 | 8 | 8 | 8 | 8 | 8 |
| Collateral | 0 | 0 | 0 | 0 | 0 | 0 |
| Uncertain repeats | 20 | 0 | 0 | 0 | 0 | 0 |
| Mismatches caught before the final check | 0/54 | 50/54 | 49/54 | 50/54 | 50/54 | 50/54 |
| Runner says failed, true state passes | 13 | 13 | 13 | 13 | 13 | 13 |
| Owner questions (places) | 0 | 0 | 0 | 0 | 6 (5) | 6 (5) |
| Extra reads on lookalikes, than current (tasks) | - | +12 (9) | +21 (16) | +19 (16) | +52 (26) | +63 (37) |
| Operations per task | 5.89 | 6.54 | 6.57 | 6.60 | 6.65 | 6.73 |
| Model calls per task | 4.81 | 4.85 | 4.85 | 4.85 | 4.85 | 4.85 |
| Decisions where learning changed the choice | 0 | 0 | 27 | 19 | 0 | 27 |

- **Primary endpoint, full against instincts_fixed: not met.** 144/272 against 144/272, +0.0 points [+0.0, +0.0]
  over 88 template groups. Needed: +5 points with the interval above 0.
- **Secondary, full against fixed_all: +0.0** [+0.0, +0.0]: learning added no checked completion over every fixed rule.
- **Gate, full not below current: met.** +4.8 points [+2.4, +7.2], 13 groups better, 1 worse; all of it from echo
  hazards (+13.0 [+6.7, +19.3]); instincts_fixed against current is the same +4.8.
- **Zero counts.** False verification 0 in every arm; collateral 0; older skills lost: none (no skill in the
  curriculum); model calls per task 4.85 against 4.81 (+0.8 %). The deleting tool under an edit intention: 8 in
  every foresight arm, 6 in current: not zero in any arm, foresight off included (D-P5, pre-existing; measured
  before its change).
- **What the learned changes did.** All 27 in `full` were at the after-write decision: the other view read first. On
  the 24 tasks that had one: checked passes 22 against 22 in `fixed_all`, operations 196 against 173, wrong "failed"
  reports 5 against 5. In `deliberation` one task was lost: the lookahead read the receipt view first (it repeats the
  acknowledgement), the dropped write was not settled, and the task failed where instincts_fixed passed it
  ([confirmation2-learned-changed.txt](evidence/2026-12-14-development/confirmation2-learned-changed.txt)).
- **Why learning still adds nothing here (the first broken link).** A learned change can only reorder the readings
  after an update, and `Forethought.after_write` (with `confirm` and `failed`, `nervous/forethought.py`) settles "did
  not land" only after reading every other view, so the order of readings changes the operations, never what is
  settled; before a repeat the critic has no supported estimate (`foresight/select.py:decide` routes `existing`, why
  `no_estimate` / `nothing_learned`: 48 decisions before a repeat in four seeds, 27 of them with one legal act), and before
  finishing the learned route picks `finish`, the existing choice (65 of 262 decisions).

## The claims of the directive, row by row

Figures from confirmation 1 (the registered run, pre-repair code); where confirmation 2 changes a verdict or adds a
figure it is said in the row.

| Claim | Verdict | Figures (confirmation) |
|---|---|---|
| Better anticipation | shown for the fixed rules; not shown for learning | dropped writes detected before the final check 30/30 and lagging views 24/24 in every foresight arm (0/54 in current), at step 2 (median), 2 steps before the final decision; false alarms by the same rule 0/136 lookalikes; but extra reads on lookalikes +8 (8 tasks) with the fixed rules and +49 (25 tasks) in full |
| Better intuition | not shown | confirmation 2: 27 choices changed by learning in full (19 in intuition), every one the view read first after an update, no checked outcome changed; first check useful 148/166 (full) against 142/166 (instincts_fixed) and 148/166 (fixed_all); Brier of the adopted version's world forecasts 0.138 over 73 forecasts from 44 decisions (59 effects unforecast; coin toss 0.25, base rate 0.38). Confirmation 1: first check useful 163/180 (full) against 154/180 (fixed rules); 0 of 513 decisions routed by anything learned; wasted observations 2/206 against 9/232; Brier not testable at confirmation (no version in use); round 1: 0.065 over 296 forecasts with 526 effects unforecast (coverage 36 %) |
| Better reflexes | not testable here for skills; shown for the fixed first reflexes | the encounter curriculum holds no skill and no service skill can exist; with foresight off, families B and C: 7 skill runs in 172 tasks, 7 checked passes, 1 model call each; the learned veto is tested only by tests (`tests/nervous/test_foresight_reflex.py`, `test_foresight_identity.py`); uncertain repeats 19 -> 0, repeats of a landed write 19 -> 0 (full), 14 repeats suppressed, 5 pauses |
| Better reasoning | not shown beyond the fixed rules | checked completions 155/272 against 147/272 (current) and 155/272 (fixed rules); confirmation 2: 144/272 against 131/272 (current), 144/272 (instincts_fixed and fixed_all), 143/272 (deliberation, one task lost to a learned choice); all 272 tasks ask for a change: the curriculum holds no refusal and no no-op |
| Faster thinking | not shown | on 147 jointly solved tasks the median seconds (0.71), calls (5), tokens (about 12,300) and operations (7) are equal; per checked success 1.17 s (full) against 1.21 s (current) but 11.7 operations against 10.9; deciding 0.08 ms median, 0.23 ms p95; consolidation 0.00025 s per task amortised |
| Durable learning | retention and locality shown for the owner's correction; nothing learned to retain | 72 tasks a state: after restart P1 adaptation said verified 11/16 as in the run; with the corrections removed through `nsf nervous foresight forget-correction` 5/16 (checked 11/16 both; rollback found no version in use); reversing P1's correction left every K task identical (32/32) and changed P1 |
| A better user experience | mixed | runner says failed while the true state passes: 18 (current) -> 13 (full), all on stale_mirror; 5 owner questions in 4 places, 1 repeated in one place, 0 on lookalikes; 5 pauses; waiting: +0.77 operations per task. Confirmation 2: 13 -> 13 (the owner's corrections changed no report there), 6 questions in 5 places, 7 pauses, +0.84 operations per task |

## Separate conclusions

- **Anticipation.** The fixed rules find every consequential mismatch of this curriculum before the final check at
  confirmation 1 (50 of 54 at confirmation 2), at the cost of extra readings on harmless lookalikes. Nothing learned
  contributed: at confirmation 2 the learned order added extra readings (+63 on lookalikes in full against +52 in
  fixed_all) and caught nothing more.
- **Transfer.** With real action records as the source (139 records of a confirmation individual) the shared
  association exists (support 58, 55 successes) and lifts research's abstention, but shuffled outcomes still pass the
  move's test (0.70 > 0.5) and the fixed rule alone makes the same move: not shown. After the repairs (round 2, a
  round-2 full individual as the source): shuffled outcomes now fail the move (support 3, abstains), as they should,
  but the true association no longer supports it either: only 8 of 174 records count in the shared scope (the
  product's own read-backs are kept local), and their cued rate equals the pooled one (8 of 8 both), so it cannot
  beat it (`webcortex/foresee.py:learned`). Not shown.
- **Correctness.** False verification 0 everywhere, in all three runs; checked completions up 2.9 points
  (confirmation 1) and 4.8 points (confirmation 2) from the fixed rules on echo hazards; stale-mirror tasks unchanged
  in checked success; one task lost to a learned choice of the lookahead at confirmation 2.
- **Speed.** Deciding is negligible with the fixed rules (0.1 ms median); with the lookahead 0.7 ms median and 8 ms
  p95 at confirmation 2; the readings it adds cost about 11 % more operations (14 % in full at confirmation 2); model
  calls per task +0.8 %.
- **Retention.** What persists across a restart and is removable and local is the owner's correction; no learned
  estimate was in use to retain at confirmation 1. The retention, removal and locality reruns were not repeated after
  the repairs.

## Recommendation for each learned change

| Change | Recommendation |
|---|---|
| Fixed priorities (check before a repeat, settle on all views) | adopt as the behaviour of `active` (the review's defects are fixed; +4.8 points over today's product at confirmation 2, false verification 0); the shipping default stays the owner's decision (D-P4) |
| Learned observation order (intuition) | experiment further: it now changes which view is read first (19-27 decisions an arm), costs readings and changed no checked outcome; first broken link: the settle rule reads every view anyway (`Forethought.after_write`) |
| Deliberation | roll back from `active` (keep it off in the parts): reachable now, it changed 27 choices, lost one task and gained none, at the highest deciding time (8 ms p95) |
| Counterfactual credit, try-the-alternative rate | keep (the credit gives the learned parts their evidence without extra operations); the rate stays 0: experiment further |
| Ego model | experiment further: no demotion changed a reader in a measured run |
| Owner's correction choosing the final check's reader | adopt in `active` if the owner answers D-P1 yes; it improved the runner's report at confirmation 1 (6 fewer wrong "failed" on 16 tasks) and in round 2 (22 -> 17), not at confirmation 2 (13 -> 13); never checked success |
| Reflex veto from learned exceptions | experiment further: no opportunity on this tree |
| Mode-1 proposal | keep in shadow (never executed) |
| Research reorder and sentence | experiment further: the fixed rule carries the whole benefit; the sentence disagrees with the label (D-P6) |
| Cross-domain shared state | experiment further: not shown; after the repairs the honest shared count is too thin to move anything (8 records) |
| Prioritised consolidation | experiment further: on real records no decision changes at any budget |
| Predictor | experiment further: beats its baselines in Brier on real records, by little against the action-independent model; nothing consumes it |
| Joint-embedding experiment | roll back from any product plan; keep as an experiment (one level, not H-JEPA; subgoal target collapsed on real records) |

## Known defects and limits

- Primary endpoint not met at confirmation 1 (registered) nor at confirmation 2 (a second look); learning changes
  choices since the repairs and added no checked completion over the fixed rules.
- At confirmation 1 no learned version was in use (the evaluator's learning pass found nothing; fixed since).
- Fixed rules cost more operations: 6.46-6.56 against 5.88 per task in round 1, 6.56-6.68 against 5.91 here.
- Stand-in only; no live run. Nothing has run on the x86 CI runner.
- No service skill can be learned (arguments are model text recorded only by length; induction stops), so the
  skill-exception veto had no opportunity.
- Acquired warnings (`cue` associations) now have a consumer (part intuition raises the check); no measured run shows
  one firing to effect.
- The Mode-1 proposal is shadow only.
- Predictor, joint-embedding (one level, not H-JEPA), replay and transfer results were synthetic until this run; on
  real records: the predictor beats its baselines, replay finds nothing that changes a decision, the joint embedding's
  subgoal target collapses on 25 held-out rows, transfer is not shown beyond the fixed rule.
- No repair-only arm was run; the skill-source repair (`skills.acknowledged`) is not gated by the mode.
- The stand-in's retry phrase is said only by foresight arms, which favours them against `current` (the gate); alike
  across foresight arms.
- Outcomes labelled independent are the product's own readings, not an outside check.
- The authority allowed a delete tool under an edit intention (7-8 times an arm, foresight off included):
  pre-existing, D-P5. Answered by the owner (option A) and changed since: see D-P5 below.
- The research verdict label reads "supported" while the sentence says independent confirmation is missing (D-P6).
- The research rule's origin patterns are hand-written English, tested on invented pages.
- From the review of the repairs, not fixed: an owner's answer that names a view whose tool name has capital
  letters is accepted but no correction is kept, and the owner is not told (they will be asked again); the pass that
  closes decisions left open goes by the clock (one hour), so a task that runs longer, or a machine that slept, can
  have a live decision closed, after which foresight turns itself off for that task (the task does not fail).
- From the same review, fixed after confirmation 2's code (commit 075c30da, measured by neither round): a learned
  choice to ask could put the views question with fewer than two views in disagreement; the facts foresight gave
  were lost from the report when it turned itself off; an answer in digits Python cannot read as a number.
- A learned "defer" can hold back the repeat of an update whose outcome is uncertain with no reading that shows it
  landed. The final check still reads, so nothing is reported verified without a reading.
- Fixed after confirmation 1, NOT in its code: a false "did not land" for writes that are not updates; the owner's
  answer matched by a part of a view's name; the announcer's own page counted as independent; the help text of
  `nsf nervous foresight mode` for `active` (it now says that the fixed rules act and the owner's correction chooses
  the final check's reader). **Do not turn `active` on from the code confirmation 1 measured.**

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
- **D-P6** The verdict label reads "supported" while foresight's sentence says confirmation is missing.

## Decisions the owner answered

- **D-P5** (security, pre-existing, reachable with foresight off; answered 2026-12-14: option A). The authority
  allowed any service tool the grant does not describe, a delete tool included, under an edit intention: such a tool
  counted as `persistent` (grant without network) or `outward`. Now a tool the grant does not describe, or describes
  by a word that is no risk class, counts as `irreversible` (`nervous/authority.py` `classify`), so it is refused
  unless the request and the grant allow changes that cannot be undone; the owner's stated risk still wins. The
  evaluator's grant states the records service's delete tool `irreversible` (the store keeps no copy of a deleted
  record). Measured after the change, stand-in model, development: the `current` arm on seeds 0-3 performed 0
  deleting tools under an edit intention (8 before, same seeds and code otherwise), checked completions 139/272
  (137 before), false verification 0/116 (0/115). The 8 came from the evaluator's grant stating the delete tool
  `persistent`, not from an undescribed tool: with the authority change alone (delete still stated `persistent`)
  the count stayed 8 (137/272, 0/115), so the 0 is the honest label's. The figures above are measured before this change and stay as
  history. Base families B and C with foresight off: 86/172 in both arms (89/172 before: three remove tasks of
  family C, whose objective asks for no permanence, are now refused).

## The recommended next registration (a recommendation, not a result)

Done since: the `fixed_all` arm and the evaluator's adoption of the version the idle pass put on trial. Still
recommended: put stale-mirror groups of the practised workspaces into practice, with at least 5 resolved readings per
view before the freeze; score unseen stale groups on runner-outcome-matches-checker beside success; and, before any
further look, a curriculum where the order of readings can change an outcome (a budget that does not allow reading
every view), since in this one it cannot (see the first broken link above). No seed is left that shares no world with
the runs made: a new look needs new worlds or a new split, the owner's call.

## Not checked

A live model; the x86 runner; WebKit or any interface; a research run with a real search; families other than C with
foresight on; a skill opportunity for the veto; the try-the-alternative rate above 0; retention, removal and locality
after the repairs; the experiments (replay, predictor, joint embedding) and the traces on the repaired code.

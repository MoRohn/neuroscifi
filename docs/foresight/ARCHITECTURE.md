# Foresight: architecture

`src/neuroscifi/foresight/` carries experience between decisions: it records each meaningful decision with what it
expected, resolves the record once from a later observation, consolidates resolved records into versioned
associations, and reads them back as estimates that rank observations, choose a route and bound a deliberation. It
ships off (`foresight.mode` = `off`); nothing outside the package writes its tables or settings.

For the owner, in plain words: [Foresight](../guide/FORESIGHT.md). Where it stands, with its figures:
[status](STATUS.md). The decision to build it this way: ADR-147 in
[Architectural decisions](../architecture/ARCHITECTURAL_DECISIONS.md).

## The owner's picture

The programme's architecture picture (`.omc/handoffs/predictive/architecture.png`), redrawn with the same boxes and
arrows. Executive selection is drawn dashed, as in the picture.

```mermaid
flowchart TD
    LEARN["Learning and sleep consolidation"]
    PERC["Perception and experience"]
    MEM["Associative and episodic memory"]
    STATE["Shared cognitive state"]
    INST["Instincts"]
    INTU["Intuition"]
    REFL["Learned reflexes"]
    EXEC["Executive selection"]
    RAPID["Rapid response"]
    DELIB["Predictive deliberation"]
    INVEST["Investigate uncertainty"]
    ACT["Action and observation"]
    VERIFY["Verification and prediction error"]

    LEARN --> MEM
    LEARN --> STATE
    PERC --> STATE
    MEM <--> STATE
    STATE --> INST
    STATE --> INTU
    STATE --> REFL
    INST --> EXEC
    INTU --> EXEC
    REFL --> EXEC
    EXEC --> RAPID
    EXEC --> DELIB
    EXEC --> INVEST
    RAPID --> ACT
    DELIB --> ACT
    INVEST --> ACT
    ACT --> VERIFY
    VERIFY --> LEARN

    style EXEC stroke-dasharray: 5 5
```

## Each box in the code today

State words: **on** (on in the standard install, or once you allow a place); **built, off by default** (runs only
while `foresight.mode` is not `off`; the owner turns it on with `nsf nervous foresight mode`); **experiment only**
(code under `acceptance/foresight/`, run by hand, never by the product); **not built**.

| Box | Code that implements it | State |
|---|---|---|
| Learning and sleep consolidation | `foresight.learn:consolidate` (priority or uniform order, decay, contradiction retirement, contrast for a skill's exceptions, the noise stop), run by `foresight.learn:consolidation_pass` from the nervous idle pass (`nervous.consolidate:_Pass._foresight`, part `foresight`) and by `foresight.learn:sleep_step` from Sleep's step `foresight.consolidate` (`sleep.phases:_foresight`) | built, off by default; it makes a version and puts it on trial, never adopts it |
| Perception and experience | the existing percepts (nervous loop, Web Cortex reading: on); turned into relation words by `nervous.foresee:cues`, `shows`, `settle` (action) and `webcortex.foresee:classify`, `Adapter.after_read` (research), through `foresight.relations:cues` | percepts on; the relation words built, off by default |
| Associative and episodic memory | `foresight_assoc` (written by `foresight.store:put_assoc` inside a candidate version, read by `foresight.store:estimators`); `foresight_decisions` (`foresight.store:commit`, `resolve`); the existing episodes (`nervous_episodes`) stay where they are | episodes on; the foresight tables built, off by default |
| Shared cognitive state | the `Cues` of a decision (`foresight.relations:Cues`) and the decision record's context; the abstract scope `shared` (`relations.SHARED_SCOPE`), which holds fixed words and counts only, and its one association that crosses domains (`relations.SHARED_ORDER_KEY`) | built, off by default; no separate state object exists beyond these |
| Instincts | `foresight.instinct:recommend` (`preserve_work`, `resolve_uncertainty`, `keep_reserve`), applied by `foresight.select:decide` and by `nervous.forethought:Forethought.instinct`; the deterministic permission, evidence and stop rules stay outside foresight (`nervous/authority.py`, `nervous/verify.py`) | the fixed priorities built, off by default (mode `active`, part `instinct`); permission and evidence rules on |
| Intuition | `foresight.estimate:World`, `Critic`, `Ego` (smoothed decayed counts, abstention); `foresight.scorer:rank`; the `intuition` route of `foresight.select:decide`; the learned view order `nervous.forethought:Forethought.ranked`; research `webcortex.foresee:learned` | built, off by default; uses only the adopted version, in mode `active`, part `intuition` |
| Learned reflexes | LEARNED: the existing skills and reflexes (`nervous/skills.py`, `nervous.reflex:run`; on once you promote a skill), and a skill's learned exception (`foresight.learn:_exceptions`) read as a veto by `Forethought.veto` inside `nervous.skills:matching` (never exercised in a measured run: no service skill can be learned and the encounter curriculum holds no skill). FIXED, not learned: foresight's first reflexes in `nervous.forethought:Forethought.before_write` (check the state before a repeat, suppress a repeat after a read-back that showed the change, pause when two views disagree, re-read when the target's identity shifted) | skills on once promoted; foresight's parts built, off by default (part `reflex`) |
| Executive selection | `foresight.select:choose` and `decide`, called at four action decision points by `nervous.forethought:Forethought.decide`; a fixed rule over support and triggers, not a learned module | built, off by default. The older epoch executive (`instance/executive.py`) is a different thing and does not choose here |
| Rapid response | the `reflex` and `intuition` routes of `foresight.select:choose`; a promoted skill run without a model call (`nervous.reflex:run`) | skills on once promoted; the foresight routes built, off by default |
| Predictive deliberation | `foresight.deliberate:deliberate` (one-step lookahead over at most six allowed options, world model for the next state, critic for the cost beyond it, added once); `foresight/predictor.py` (action-conditioned predictor) | the lookahead built, off by default (part `deliberation`); the predictor experiment only (`acceptance/foresight/predictor_exp.py`) |
| Investigate uncertainty | the one discriminating reading after a write only the service acknowledged (`nervous.forethought:Forethought.after_write`, through `Loop.call_reader`, decided by the one authority check); the owner question when two views disagree (`Forethought.ask_views`); research reading order (`webcortex.foresee:Adapter._decide`) | built, off by default |
| Action and observation | the nervous loop (`nervous.loop:Loop.attempt`, `read_records`, `call_reader`) and Web Cortex reading (`webcortex.orchestrator`) | on (acting: once you allow a place) |
| Verification and prediction error | the product's verification (`nervous/verify.py`, the final check; Web Cortex claim states): on; each foresight decision resolved once as supported, contradicted or unknown with its source and attribution (`nervous.forethought:Forethought.close` and its `resolve_*`; `webcortex.foresee:Adapter.close`; `foresight.store:resolve`); a version checked against later decisions (`foresight.learn:shadow_report`) | verification on; the foresight resolution built, off by default |

Fixed, learned, exercised (the confirmation run of 2026-12-14, [status](STATUS.md)): the boxes Instincts,
Executive selection and Investigate uncertainty, and foresight's first reflexes, are FIXED rules; they and the owner's
correction are what changed behaviour in the measured runs. Intuition, Predictive deliberation, the ego model's
demotion, the skill veto, the shared association and Learning and sleep consolidation are LEARNED: in tuning round 1
versions were adopted and read, at the confirmation none was in use, and no learned estimate changed a choice (every decision's `contribution` is
empty, the route `deliberate` was never taken). After the repairs of the same day (counterfactual credit, a reachable
lookahead, decision points that act on the decision, the evaluator adopting the version on trial), intuition and
deliberation change which view is read first after an update (27 decisions in arm full at the second look, seeds
8-11) and nothing else: no checked outcome improved, one was lost to the lookahead. The `cue` associations (acquired
warnings) are read by part intuition to raise the check; no measured run shows that changing an outcome.

Not in the picture and not built: a learned configurator, a learned representation of the situation, a hierarchy of
predictions. The joint-embedding work is an experiment only (`acceptance/foresight/jepa.py`), as is selective
against uniform replay (`acceptance/foresight/replay_exp.py`).

## Where each signal is produced, who reads it, what changes

A signal with no reader changes nothing; the last two rows are such signals, kept for evaluation.

| Signal | Produced by | Read by | Decision that changes (mode `active` unless said) |
|---|---|---|---|
| A service write acknowledged only by the service (`acknowledged_only`: the step verdict rests on `same_channel` and no reading has shown the record) | `nervous/verify.py` (the channel), `nervous.foresee:cues` | `foresight.instinct:resolve_uncertainty`, `preserve_work` through `Forethought.after_write` and `before_write` | one reading of the record after the write, before the step is resolved; before an identical repeat: check the state first; a repeat of a write whose outcome is uncertain is inhibited |
| A reading after the write showed the change | `Forethought.read`, `nervous.foresee:shows`, `settle` | `Forethought.before_write` (part `reflex`) | an identical repeat is not made |
| Two views of one record disagree (`contradiction`) | `nervous.foresee:settle` | `Forethought.before_write`, `ask_views` | the repeat is held and the task's one question asks which view is right for this place, offering the views by name; the owner's answer naming one of them is stored as the place's correction (`instance/executive.py` -> `Forethought` -> `store.record_correction`) |
| A reading showed the earlier value after an acknowledged write | `Forethought.after_write`, `nervous.foresee:settle` | `Forethought.before_write` | settled as "did not land" only on the owner-named view or when every view the ego model does not demote agrees (the settle rule); the step's answer then carries NOT_LANDED and one repeat goes the normal attempt path |
| The target's identity shifted (`identity_shifted`: the record a title names is not the one read before the acts, or two records carry it) | `nervous.foresee:identities`, `cues` | `Forethought.before_write`, `Forethought.veto` | the shortcut is inhibited (no suppression, no retry after a settled failure, no skill) and the record is read again before acting |
| A reader later contradicted by what the readings settled (resolution `contradicted`, attribution `observation_error`) | `Forethought.resolve_observation` | `foresight.learn:consolidate` (`ego` counts), then `foresight.estimate:Ego` | which view foresight reads for its extra observation (`Forethought.demoted`, `ranked`, `pick`); never the final check's reader |
| The owner's statement of the authoritative view of a place | `foresight.store:record_correction` | `Forethought.authoritative`, `final_view` | the view the final check reads the goal through, in that place only (part `correction`); later outcomes counted against it (`count_correction`) |
| A reflex surprise (a promoted skill stopped at a step that did not pass) | `nervous.reflex` (`_fail`) calling `Forethought.skill_surprise` | the same episode's veto; `foresight.learn:_exceptions` (at least 3 supported and 3 contradicted uses) | the skill is revoked for the rest of the episode; once a version holding the exception is adopted, `nervous.skills:matching` holds the skill back in that place under those cues |
| Supporting pages that share one origin (`common_origin`, and `redundant_confirmation` when nothing independent was read) | `webcortex.foresee` (page classes, cues) | `webcortex.foresee:Adapter._decide`; `foresee.sentence` through `webcortex.caution:for_report` | a candidate page from another origin is read sooner (reorder only, no new query); the report says where the accounts come from |
| The shared association (support and outcome counts of "seek the separating observation" under `redundant_confirmation`) | `foresight.learn:consolidate` from records of either domain | `webcortex.foresee:learned` | the research reorder when the fixed rule is not in use and the learned estimate is supported; otherwise the static order stands |
| Measured later cost (goal unresolved, repeats, seconds of readings that showed nothing) | `foresight.store:resolve` (`consequence`) | `foresight.estimate:Critic`; `foresight.learn:priority` | the `intuition` and `deliberate` routes of `select.decide`; what consolidation counts first |
| Time spent deciding (ms) and estimator reads | `Forethought.decide`, written in the loop's `decision` event of phase `foresight` | the evaluator only | none |
| A first-choice proposal for an unfamiliar plan (mode `shadow` only) | `Forethought.proposal` | `foresight.learn:shadow_report` | none: recorded, never executed, resolved unknown so nothing learns from it |

## The decision record

One row of `foresight_decisions` per decision (schema 38; `foresight/store.py` is its only writer). It holds fixed
words, numbers, digests and ids, never content (schema triggers refuse anything else).

| Field group | Fields | Producer | Reader | Lifetime and deletion |
|---|---|---|---|---|
| Identity and scope | `id`, `domain` (`action`/`research`), `scope` (HMAC of the place under the individual's salt, or the project), `point`, `step`; references in `foresight_refs` (task, episode, source) | `store.commit`, called by `Forethought.commit` and `webcortex.foresee:Adapter._commit` | consolidation, `store.replay`, `learn.shadow_report`, the forget triggers | not deleted by age; goes when the task, episode or source it names is forgotten (triggers, live and in a restored copy), or with its scope's forget |
| Before choosing | `goal_digest`, `subgoal_digest`, `observations` (percept digests, source ids), `cues`, `allowed`, `scores`, `context` (the existing policy's choice, the flags `select.decide` reads, remaining budget, verification reserve, channel, environment class, skill) | `store.commit` | `store.replay`, consolidation | written once, never rewritten (schema trigger) |
| The prediction, before the result is observed | `chosen`, `route`, `why`, `horizon`, `expected` effects, `estimated_cost`, `policy_version`, `evidence` (association ids read), `mode` (`observe`/`shadow`/`active`), `committed_at` | `store.commit` | consolidation, `learn.shadow_report`, the evaluator | written once, never rewritten |
| The resolution, once | `resolution` (`supported`/`contradicted`/`unknown`), `outcome_source` (external, internal or `missing`), `attribution` (`observation_error`, `action_failure`, `poor_strategy`, `environment_change`, `none`), `observed` effects, `consequence` (unresolved, retries, seconds), `resolved_at` | `store.resolve`, from `Forethought.close` and `Adapter.close` | consolidation (internal and missing outcomes kept apart, never counted as evidence) | a second resolve is refused |
| The learned contribution, once | `contribution`: the version and associations that changed the choice, `product` or `shadow`, and the choice without them | `store.contribution` | explanation, the evaluator | with the record |
| Consumption | `consolidated_in`: the version that counted it | `store.mark_consolidated` | the next consolidation (skips it) | with the record; a retired candidate releases its records |

The associations are numbers under fixed words; a forgotten record's counts stay and decay, and a retired version's
associations are deleted. The forget rules of every table are in `instance/forget_rules.py` and
[FORGET_RULES](../mcs/FORGET_RULES.md).

## The four decision points

`select.decide` is called at exactly these four action decision points (`relations.ACTION_POINTS`), each writing one
record with its route and why. Research has one more point of its own, `reading_order`, before each page it reads.

1. **After a performed write** (`after_write`, `Forethought.after_write`): read the record back once, or not.
2. **Before a retry rung** (`before_retry`, `Forethought.before_write` and `retry_rung`): repeat, check first,
   suppress, or pause and ask.
3. **At skill matching** (`skill_match`, `Forethought.skill_match`): use the matched skill, or hold it back.
4. **Before finishing** (`before_finish`, `Forethought.before_finish`): finish or ask; the final check itself stays
   the product's own.

## Turning a learned contribution off, and replaying a decision

- **Everything:** `nsf nervous foresight mode off` (no record, nothing used) or `observe` (records only, nothing
  learned is used). In `shadow` the version on trial notes what it would have chosen and nothing changes.
- **One version:** `nsf nervous foresight rollback` stops using the version in use and returns to the one it
  replaced (none: nothing learned is used). Only `nsf nervous foresight adopt VERSION` puts a version in use.
- **One part:** the mode row may carry `parts` (`instinct`, `intuition`, `deliberation`, `reflex`, `ego`,
  `correction`); the evaluator's arms use it (`foresight.config:ARMS`). There is no owner command for parts.
- **One correction:** `nsf nervous foresight forget-correction ID`.
- **One decision:** `foresight.store:replay(db, decision_id, learned=False)` re-runs a stored action decision with
  no learned state, and with `learned=True` under the version it read; the difference is what learning contributed
  (`tests/foresight/test_foresight_store.py::test_replay_with_the_learned_contribution_disabled_reproduces_the_unlearned_choice`).
  It is a function, not a command.
- **One place:** `foresight.store:forget_scope` deletes a place's corrections, records and local associations. Only
  the evaluator and the tests call it; no owner command reaches it yet.

## Modules

Pure core (standard library and NumPy only; no database; deterministic):

| module | role |
|---|---|
| `relations.py` | the shared vocabulary: relation and cue words, choices, effects, decision points, outcome sources, `Cues` (a frozen sorted tuple of words) and association keys |
| `scorer.py` | `rank`: expected reduction in decision error per unit of cost, in exact fractions; an observation whose outcome is equally likely under every hypothesis scores 0; abstains on thin or rule-only likelihoods |
| `estimate.py` | three separate estimators over one machinery (Beta(1,1)-smoothed decayed counts, 90 % interval, abstention below 5 outcomes or a wider interval than 0.5): `World` P(effect given cues and choice), `Critic` later measured cost, `Ego` P(a channel agrees with the later authoritative reading); calibration scores |
| `predictor.py` | action-conditioned logistic predictor of the three effects, against persistence, action-independent and predicate baselines; refused and missing outcomes are their own classes |
| `instinct.py` | fixed priorities outside any score: preserve work, resolve consequential uncertainty, keep the verify reserve |
| `deliberate.py` | one-step lookahead over at most six allowed options (ask and defer always): world model for the next state, critic for the cost beyond it, added once |
| `select.py` | `choose`: route `reflex`, `intuition`, `deliberate` or `existing`, with why; `decide` applies the priorities, then the route |

Store side (`config.py`, `store.py`, `learn.py`): the mode and the salt of scope digests; the decision record,
associations, versions and corrections; selective consolidation (priority against uniform order, decay,
contradiction retirement, internal outcomes apart, contrast for a skill's exceptions, the irreducible-noise stop; the
formulas are in `learn.py`'s docstring).

## Tables (migration 38)

| table | holds | producer | reader | lifetime and deletion |
|---|---|---|---|---|
| `foresight_decisions` | fixed words, numbers, digests and ids of one decision: point, cues, allowed choices, scores, route and why, choice, expected effects and cost, version and evidence read; the resolution (once), its source, attribution, observed effects and measured cost; the learned contribution (once); the version that consumed it | `store.commit`, `store.resolve`, `store.contribution`, `learn.consolidate` | consolidation, replay, reports | goes with the task, episode or source it names (triggers through `foresight_refs`), live and in a restored copy; with its scope on the owner's forget |
| `foresight_refs` | (decision, kind `task`/`episode`/`source`, id); only ids this individual holds | `store.commit` | the forget triggers | with its decision |
| `foresight_assoc` | per (version, scope, kind, key) decayed counts `n s ss hi`, missing and internal counts, contradictions, state; `shared` holds fixed words only (CHECK) | `learn.consolidate` | `store.estimators` (adopted or shadow version only) | numbers: a forgotten record's counts stay and decay; deleted with a retired version or the owner's forget of the scope |
| `foresight_versions` | id, parent, replaced, generation, state `candidate`/`shadow`/`adopted`/`superseded`/`rolled_back`/`retired`, decided by, times, summary | consolidation, owner command (`to_shadow`, `adopt`, `rollback`, `retire`) | every reader | audit; a restore keeps the live file's states |
| `foresight_corrections` | the owner's answer in one scope: rule word, view name, time, later support and contradiction counts, state | `store.record_correction` | the action consumer | owner command or scope forget; a restore keeps the live file's rows |

Settings: `foresight.mode` (carried into a restored copy), `foresight.salt` (kept with the archive). The rules are
in `instance/forget_rules.py` and `docs/mcs/FORGET_RULES.md`.

## Mapping to LeCun (2022), Figure 2

| Figure 2 | here |
|---|---|
| intrinsic cost | `instinct.py` (fixed priorities) plus the deterministic permission, privacy, evidence and stop rules that stay outside foresight |
| trainable critic | `estimate.Critic`, trained only on measured later costs |
| world model | `estimate.World` (counts) in the product; `predictor.py` (action-conditioned) in an experiment only |
| actor, Mode 1 | the `reflex` and `intuition` routes of `select.py` |
| actor, Mode 2 | `deliberate.py` |
| configurator | `select.choose` (the route and why) |
| short-term memory | `foresight_decisions` |
| perception | not here: cues come from the consumers' percepts as relation words |

## Departures from the paper

The mapping above is an engineering hypothesis of this programme, not a claim that the paper's architecture is
implemented. Where this code departs from it:

- **Tabular smoothed estimates, not learned energy models.** There is no learned representation and no energy
  minimisation: cues are fixed relation words, and every estimate is a Beta(1,1)-smoothed, decayed count (or, in the
  predictor experiment, a small logistic model), so it can abstain below its support floor and can be audited row by
  row.
- **A scalar critic trained on measured later costs only.** The critic predicts one later cost per (cues, choice)
  from consequences that were observed after the decision (goal unresolved, repeats, seconds of readings that showed
  nothing), not a value over latent states. Missing and internal outcomes (self-generated, replays, internal
  read-backs) are counted apart and never train it.
- **One-step lookahead, not gradient-based planning.** Deliberation looks one step ahead over at most six allowed
  options with the world model, and adds the critic once for the cost beyond that step; it does not optimise a
  sequence of actions over a latent trajectory.
- **No learned configurator.** `select.choose` is a fixed rule over support, triggers and the verification reserve;
  nothing learns how to configure the other modules.
- **The ego model is separate.** Following §4.8 in spirit, the estimate of a reading channel's reliability (`Ego`) is
  kept apart from the world model, rather than being part of it.
- **The joint-embedding work is a small experiment, not H-JEPA.** `acceptance/foresight/jepa.py` is one level of a
  NumPy joint-embedding predictor on decision episodes (context encoders, an EMA target encoder kept detached, a
  predictor from context and action, separate step and subgoal targets), run on synthetic episodes; no product code
  reads it and no learned hierarchy exists, so no H-JEPA claim is made.
- **Relation words in place of learned perception.** Cues are computed by hand-written adapters (`nervous/foresee.py`,
  `webcortex/foresee.py`); the research adapter's common-origin rule is a set of English patterns tested on invented
  pages.

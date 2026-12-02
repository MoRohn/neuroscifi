# MCS architecture and component contracts (deliverable D)

Status: 2026-11-30. Wave 0 of the Metaplastic Cognitive System (MCS) programme. **A design, of which these parts
were built and independently reviewed by the end of 2026-11-30** (some not yet committed when this was written):
the Wave 0 foundations named in section 19 (the forget-rule registry; the statistics, verdict, seal and look tools;
the generator); Wave 1's measurement (`mcs/contracts.py`, `lineage.py`, `ledger.py`, `competence.py`, `status.py`,
`cli.py`, schema 22); M1's pure core (`mcs/registry.py`, `mcs/plasticity.py`); and the source relation in shadow
(`webcortex/independence.py`). Committed by 2026-12-01: the Wave 0 foundations, the look tool's checkpoints
(`9051cd8`, `c349ed2`, `85ae031`), schema 22 (`1c8d7db`), M1's pure core (`09d916b`), Wave 1's measurement
(`2adab3f`) and the source relation (`17e2f10`). Not committed when this was written: M1's database readers in
`mcs/plasticity.py` and the look tool's sixth pass. Everything else is design. Where the built code settled
something this document left open, or showed a statement here to be false, the section says so and section 20 lists
it. Subject: branch `mcs`, cut from `main` at `3beb6b7`, schema 21. This is the architecture after the adversarial
review of 2026-11-30 and the owner's three answers of the same day; where it differs from the first draft, section
20 says how and why. Companion documents: [EVALUATION_PLAN.md](EVALUATION_PLAN.md),
[PREREGISTRATION.md](PREREGISTRATION.md), ADR-084 to ADR-093 in
[ARCHITECTURAL_DECISIONS.md](../architecture/ARCHITECTURAL_DECISIONS.md),
[CAPABILITY_MATRIX.md](CAPABILITY_MATRIX.md), [FORGET_RULES.md](FORGET_RULES.md).

Paths are under `src/neuroscifi/` unless they start with `tests/`, `docs/` or `scripts/`; line numbers are those
of the `mcs` working tree of 2026-11-30 with the information-display fix in it (at `3beb6b7` the lines of
`instance/beliefs.py` after :604 are 24 lower, and `instance/information.py` differs). A number called a
threshold or an envelope constant is registered: section 7.9 lists every one, and the preregistration says which
are fixed now and which are fixed from development data before any held-out or sealed run. A cost given without
a source is an estimate to be measured in the wave named.

Words used with one meaning: a **scope** is one camera root or one word partner of one epoch (what
`beliefs.scope_of` names, `instance/beliefs.py:300`); a scope's **segment** is its readings since the latest
confirmed change of that scope or of the mechanism; a **profile** is the registered parameter value in force for
one scope; a **mechanism** is one adaptive rule that is promoted or reverted as a whole; a **look** is one
preregistered evaluation on a set drawn at look time (section 16).

Nothing here is a claim of consciousness, awareness, general intelligence or accelerating improvement. The first
adaptive mechanism is "per-scope selection of an observation-noise parameter by predictive score". It is called
metaplastic only in this sense: a reading moves a belief's log-odds by ln((1 - e)/e), so e is the scope's learning
rate, and the mechanism lets the scope's own record of predictions and outcomes set it.

## 1. Thesis

MCS is not a learner beside the individual. It adds four things to the existing one:

1. a measurement of how well each existing predictor predicts (the ledger, section 4);
2. two registries computed from that measurement (competence and deficiency, section 5);
3. one small set of registered parameters that the measurement may move, inside an envelope the mover cannot
   reach (sections 6, 7 and 11);
4. a state machine that carries a proposed change from a measured deficiency to the owner's decision and back out
   again (section 12).

Everything it stores is a reference, a digest or a number. Nothing it computes is evidence. With every MCS setting
off, the individual computes what the same software computes without MCS (section 13 proves it; section 14 says
what "the same software" excludes).

| Idea | What it is in this system | Named techniques not built, and why |
|---|---|---|
| Metacognition | Track records of settled external outcomes with intervals; proper scores per prediction family; a score gap as the one deficiency a mechanism may act on | Model self-assessment as a gate (replicated negative evidence, ADR-054). Expected value of control as a ranking executive (no owner-accepted utilities). Learning progress as a control signal (failed its preregistered rule) |
| Metaplasticity | Per scope, the reading-error value that best predicts that scope's own readings, on a fixed grid, shrunk toward what the individual's other scopes show (section 7) | BCM thresholds, synaptic tagging, synaptic scaling (no counterpart: the exact posterior already lowers its gain as evidence accumulates). EWC, Synaptic Intelligence, Memory Aware Synapses (approximations of what the core computes exactly; they need weights). MAML, learned optimisers, population-based training (no differentiable learner; weight adaptation is prohibited). Bandits over strategies (about 1,500 rewarded decisions per arm needed) |
| Predictive coding | Every prediction that has a real later outcome is scored by a proper rule against that outcome | Message-passing predictive coding and free-energy architectures (no function beyond the Bayes already present). The hierarchical Gaussian filter (a grid does the job with fewer fitted couplings) |
| Complementary learning | The two stores that exist (expiring journal, consolidated readings), a retention measurement, re-testing with new observations, proposals that end in the owner's acceptance | Replay into beliefs or knowledge (a re-presented reading counts twice). Interleaving (the updates are order-free). A second memory |
| Homeostasis | Fixed bounds, dwell, cooldown and budgets stated in readings; a read-only sentinel that can only suspend and roll back; one admission function for background work | Literal synaptic scaling. Gaussian-process safe exploration (a grid of five points needs none) |

Three facts of the code decide the shape.

1. Beliefs are exact posteriors over hidden bits, recomputed on every read from SQL counts (`beliefs.py:1-27`,
   `_aggregate` :491, `_infer` :579). No belief is stored, so a parameter of the belief model is either a versioned
   record that the read path consults, or nothing; and changing it changes every belief of that scope at once.
2. Inside one mechanism segment, a camera or word factor's contribution to the evidence is
   ln 1/2 + ln[(1-e)^a e^b + (1-e)^b e^a] for its counts (a, b), whatever the mechanism bit is (`_infer` :599-604;
   `_fresh` :960-962 is the same expression). So a scope's segment is a self-contained stream whose predictive
   score depends on its two counts alone, with no label other than its own readings.
3. A scope relearns only when the owner confirms a change (`beliefs.py:9-16`; `executive._record_answer` :475). A
   change rate inside the belief would relearn without the owner. The first mechanism therefore selects under the
   model the product applies (no change inside a segment), and change sensitivity is a separate, later mechanism
   judged on alarm quality (section 8).

**What M1 can and cannot move.** It can move how well a scope's later readings are predicted, and through the
change detector (which scores with the same per-scope terms, `beliefs.py:889, 910`) how often and how soon the
owner is asked. It cannot move knowledge, retrieval or reasoning. It can move "learns faster in later scopes"
(the directive's learning-efficiency growth) by one route only: the pooled prior of section 7.4 lets a new scope
start from what earlier scopes showed. That quantity is reported, not gated (EVALUATION_PLAN 7.5).

## 2. Package boundary

`src/neuroscifi/mcs/`, by the wave in which each module first has a function:

| Module | Wave | Responsibility | Public functions | Writes | Extends, does not duplicate |
|---|---|---|---|---|---|
| `contracts.py` | 1 | Fixed names: families, outcome sources, states, reason codes, id prefixes | constants, frozen dataclasses | - | `provenance.py` (uses `PREDICTION`; adds no kind) |
| `lineage.py` | 1 | What a forget, an expiry, a restore and retention do to MCS rows; scope digests | `digest(db, epoch, channel=None, root=None)`; `purge_orphans(db, *, lost=()) -> dict`; `readings_forgotten(db, readings, *, questions=(), epochs=(), roots=(), learning=None, linked=()) -> dict`; `replay(copy, *, live=None) -> dict`; `retain(db, now) -> dict`; `ids(db)`; `epoch_live`, `scope_live`, `reading_held` | deletes MCS rows | `governance.root_digest`, the orphan purge of `imagined.py` |
| `ledger.py` | 1 | One read interface over predictions with a real outcome; the scoring rules | `emit`, `settle`, `settled(db, family, *, since, as_of, scope)`, `score(rows)`, `prequential(db, epoch)`, `counts(db, *, as_of=None)`, `described(exc)` | `mcs_predictions` (retention is `lineage.retain`, not the ledger's) | `web_predictions`, read through the public adapter `evolution.settled_predictions(...)`, never copied |
| `competence.py` | 1 | Competence registry and retention figures, computed on read | `registry(db, *, as_of)`, `calibration(db, family, *, as_of)`, `retention(db, *, a, b)` | nothing | `evolution.metrics`, `readiness.report`, `executive.precision` |
| `status.py`, `cli.py` | 1 | One read function for every surface; `nsf mcs` | `section(db, db_path, now, scope)`; `register(sub)` | nothing (the CLI calls `store.set_config` for `nsf mcs observe`, the only such call in the package, and from Wave 4 `lifecycle`) | `self_description._build`, `cli.COMMAND_MODULES` |
| `registry.py` | 4 | The adaptation surface: parameters, grids, bounds, envelope constants, the excluded list, projection | `PARAMETERS`, `ENVELOPE`, `EXCLUDED` (frozen); `project(name, index)`; `step_allowed(name, old, new)` | - | the shape of `evolution.update_research_policy` |
| `plasticity.py` | 4 | M1: counts per scope, score table, pooled prior, posterior, the named candidate, the resolver the belief path reads | `table(db, *, variant_name) -> dict`; `candidate(db, scope, *, variant_name) -> Delta or None` (the variant is a required keyword, never a default); `profiles(db, epoch) -> dict or None`; `active(db, capability) -> bool` | nothing | `beliefs`: the readers take the confirmed changes and the segment tallies from `beliefs.changes` and `beliefs._aggregate`, and the suspected scopes from the belief path's own detector `beliefs._detect`; no second count and no second inference. Imports `mcs/lineage.py` for scope digests |
| `diagnose.py` | 4 | The score-gap deficiency (the only stored deficiency); the mapping of the directive's failure classes to records | `sweep(db, now) -> dict`; `open(db)`; `classes(db) -> dict` | `mcs_deficiencies` | hypothesis origins, gate decision records (referenced, not copied) |
| `lifecycle.py` | 4 | Proposal state machine, forward test, apply, rollback, promotion check | `draft`, `advance`, `decide`, `apply`, `rollback`, `step(db, now)`, `promote(db, capability, ledger_path, result, now)` | `mcs_proposals`, `mcs_profiles`, `mcs_counts` | `strategies.record` (`webcortex/strategies.py:135`) for promotion rows |
| `homeostasis.py` | 4 (limits), 5 (admission) | `change_allowed` (dwell, cooldown, budgets); later `admit` and `step` for background work | `change_allowed(db, scope, now)`; `admit(db, db_path, activity, *, now)` | nothing | the four existing admission checks (section 11) |
| `sentinel.py` | 4 (regret, reversals, pins), 5 (the rest) | Read-only stability checks with fixed thresholds | `check(db, now) -> list[Finding]`; `enforce(db, findings, now)` | `mcs_holds` (insert), a `rolled_back` revision | the watchdog shape of `resources/shadow.py` |

Outside the package: `webcortex/independence.py` (section 10: the source relation is part of the evidence path and
is owned by the Web Cortex, so the learner package never sits on the admission path); `instance/forget_rules.py`
(section 3.4); `acceptance/mcs/` (measurement only: worlds, arms, statistics, the one verdict implementation
`rule.py`, the seal `seal.py`, the look tool `final.py`).

Not created, with the reason: `executive.py` (the executive is `instance/executive.py`); `episodic.py` (the journal
and the consolidated readings are the episodic stores); `replay.py` (nothing is replayed, section 9);
`consolidation.py` (the name belongs to ADR-044); `provenance.py` inside `mcs/` (see above); `telemetry.py` (the
status record is `self_description`); `evaluate.py` (a second verdict implementation; the product checks a result
line instead, section 12.4); `isolation.py`, `rehearsal.py` and a job runner (section 18).

Import rules, enforced by one test (`tests/mcs/test_boundaries.py`, an AST and SQL-string scan in the manner of
`tests/webcortex/test_imagined_quarantine.py`):

- No `neuroscifi.mcs` module imports `neuroscifi.acceptance`; `neuroscifi.acceptance.mcs` is in
  `background.MEASUREMENT_ONLY` (`background.py:194`), so nothing in the product imports it.
- No module of `instance/`, `webcortex/` or `resources/` imports `neuroscifi.mcs`, except the named hooks:
  `instance/governance.py` and `instance/checkpoints.py` (`lineage`), `instance/beliefs.py`
  (`plasticity.profiles`), `instance/executive.py` (`ledger.emit`). `self_description.py` (`status.section`) is
  a top-level module, not under one of those three packages, so that scan never covered it; a separate check
  now covers the top-level modules. Hooks that exist beside these, found when Wave 1 and lane 2-B were built:
  `console/server.py` builds the owner's record with `development=False`; `instance/cli.py` (`_self`) asks for
  the section; and, for the source relation of section 10, which is outside the package and imports nothing of
  it, `webcortex/orchestrator.py`, `webcortex/synthesis.py` and `evolution.py` beside `claims.py`, `config.py`,
  `state.py` and `consolidate.py`.
- `sentinel.py` imports only `contracts`, `registry`, `ledger` and non-MCS modules. `plasticity.py`,
  `diagnose.py` and `lifecycle.py` do not import `sentinel` and contain no SQL naming `mcs_holds`.
- Only `mcs/cli.py` calls `store.set_config` (for `mcs_observe`; from Wave 4 for `mcs_plasticity`). The third
  setting of section 15, `independence_relation`, is not an MCS setting in this sense: it is a `WebConfig` field,
  set by the web CLI through `webcortex/state.set_config`. No MCS module calls `rules.register`,
  `state.set_config`, a `background` mutator, `evidence.observe`, `consolidate.run` or `knowledge.decide`, and none
  contains an `INSERT`, `UPDATE` or `DELETE` on a table it does not own (`lineage` deletes MCS tables only).
  `strategies.record` is called only from `lifecycle.promote` and the owner's revert.
- No MCS module imports the inference gateway: no model is called anywhere in MCS.

## 3. Data contracts

### 3.1 Tables

All tables are in the individual's one SQLite file, added by forward-only migrations appended to
`schema.MIGRATIONS` (section 14). No column holds a scope, epoch or partner name: only `lineage.digest` values
(sha256 of instance id, epoch, channel and root, 16 hex, salted as `governance.root_digest` is). Text columns hold
fixed words from `contracts.py`; JSON columns hold numbers, booleans and fixed words (a write-time check, as
`strategies._bounded`, `strategies.py:268`). Every column that can hold a reference gets the `_NO_IMAGINED` and
artifact-id refusal triggers (`schema.py:35`).

| Table (migration, wave) | Columns | Keys and constraints |
|---|---|---|
| `mcs_predictions` (22, W1) | `id`; `family`; `target_kind`; `target_ref`; `scope_digest` NULL; `epoch_digest` NULL; `issued_at`; `issued_state_version`; `due_at` NULL; `distribution` JSON; `mechanism`; `mechanism_version`; `settlement_rule`; `outcome_source` NULL; `outcome` JSON NULL; `settled_at` NULL; `status` | PK `id`; `status` in open / settled / void / expired; `outcome_source` in owner / later_reading / heldout_data / host_measurement / own_pipeline; issued columns never rewritten; outcome filled once |
| `mcs_refs` (22, W1) | `owner_kind`; `owner_id`; `ref_kind`; `ref_id` | PK all four; index (`ref_kind`, `ref_id`) |
| `mcs_deficiencies` (23, W4) | `id`; `capability`; `scope_digest`; `epoch_digest`; `criterion`; `measure` JSON with exactly the keys a, b, segment_start, to_index, variant (the scope's own counts; **no odds: nothing derived from the pool is stored**, section 3.3); `opened_at`; `opened_state_version`; `status`; `closed_at` NULL; `close_reason` NULL | PK `id`; unique (`capability`, `scope_digest`) where `status` = 'open'; `close_reason` is one of the fixed words no_longer_holds, segment_ended, mechanism_reverted, setting_off, checked by a trigger, so a new reason needs a migration |
| `mcs_proposals` (23, W4) | `id`; `content_key` NULL; `capability`; `parameter`; `scope_digest`; `epoch_digest`; `deficiency_id`; `from_index`; `to_index`; `rule_version`; `basis` JSON with exactly the keys a, b, segment_start, forward_score, last_a, last_b (the counts and segment start at naming, the accumulated forward score and the counts at the last counted pass; **no preview: it is computed on read**); `state`, of which `ended` is the terminal state of a proposal that a reading leaving its epoch cut short (section 3.3): an `ended` row holds only its scope, parameter, `to_index` (with the `from_index` every row keeps), the segment start and the scope's own reading count when it was named, and whether it had reached `supported`; its forward score, its counts at the last counted pass, its `content_key` and its history are cleared; `outcome`, NULL except in an `ended` row, where it is 'supported' when the proposal had reached `supported`, `approved` or `applied` (an earlier version of this row said "`outcome` NULL" for every row; PREREGISTRATION, Correction 47); `history` JSON, each entry with exactly the keys state, at, by, reason, state_version, outcome; `created_at`; `updated_at` | PK `id` = `mp_` + 32 random hex characters; `content_key` unique where not NULL, and it may only be cleared; one non-terminal proposal per (`scope_digest`, `parameter`); never rewritten: `id`, both digests, `deficiency_id`, `created_at`, `capability`, `parameter`, `from_index`, `to_index`, `rule_version`; an applied proposal may become `withdrawn` or `rolled_back` only after a `rolled_back` or `reset` profile revision of that scope and parameter exists (the database enforces the order of section 12.2) |
| `mcs_profiles` (23, W4) | `scope_digest`; `epoch_digest`; `parameter`; `revision`; `value_index`; `state`; `proposal_id` NULL (it may name a proposal that a forget in the epoch has since ended, section 3.3: the id is random and carries nothing); `applied_at`; `applied_state_version`; `basis` JSON with exactly the keys a, b, segment_start (the counts and segment start at apply) | PK (`scope_digest`, `parameter`, `revision`); `state` in applied / rolled_back / reset; append-only while the scope lives; CHECK `value_index` inside the grid |
| `mcs_holds` (23, W4) | `id`; `target` (all / capability / scope); `capability` NULL; `scope_digest` NULL; `at`; `by`; `reason`; `cleared_at` NULL; `cleared_by` NULL | `by` in sentinel / owner; `reason` is one of the fixed words reversals, change_rate, registry_integrity, owner_pause, checked by a trigger; a hold on a scope must name its capability; only `cleared_at` and `cleared_by` may change, once, and `cleared_by` must be 'owner' |
| `mcs_counts` (23, W4) | `capability`; `event`; `n` | PK (`capability`, `event`); `event` is a fixed word (drafted, supported, unsupported, approved, rejected, applied, rolled_back, retained, withdrawn, removed_by_forget, removed_by_expiry); the last two are raised once per forget or per expiry, for each capability whose rows went, not once per scope or row |

**What the database itself enforces, in the schema of Wave 4 as it will be committed** (found and closed in
the lane's independent review; PREREGISTRATION, Correction 47 records the two that touch registered text):

- every text column of all seven MCS tables requires text type and no NUL byte. SQLite's length, GLOB and JSON
  reading stop at a NUL, so a name could have been hidden after one; the Wave 1 tables had that hole since
  schema 22, and migration 23 repairs their checks with three added triggers;
- JSON columns hold canonical text, with a kind and bounds for each key;
- a hold on everything or on a capability cannot be deleted; a profile's revisions can be deleted only from the
  first up; a proposal is drafted from the value in force and applied only over it; a terminal row never
  changes;
- **the value in force** is the index of the scope's latest profile revision, whatever its state: a rollback
  revision carries the index it returns to, and a reset carries the default;
- the exclusions are read by one function, `lineage.ended_exclusions`.

What it cannot enforce: plain SQL on a raw connection is outside what the database can guard, since a tool can
switch checks off or drop triggers.

Not created: a competence or retention snapshot (computed on read with `as_of`, so no statistic outlives the
record it came from); an experiments table (a proposal's forward test is two counts in its own row, section 7.6);
a jobs table and a transitions log (section 18). The per-proposal history is the `history` column of the proposal
itself, so it leaves with the proposal.

### 3.2 Proposal ids, and why they are random

The first draft made a proposal's id a digest of (instance, kind, scope digest, parameter, from, to, deficiency).
Such an id is a deterministic function of the scope: anyone who holds the file and a list of candidate names could
recompute it and prove that a forgotten scope existed and was adapted, for as long as the id survives anywhere.
Therefore:

- `id` is random (`secrets.token_hex(16)`), and carries nothing.
- Idempotent drafting uses `content_key` (the digest above), a separate unique column that is deleted with the row.
- No other table holds a proposal id except `mcs_profiles.proposal_id`, which is deleted with the scope's rows.
  The improvement ledger and `mcs_counts` hold neither proposal ids nor scope digests.

### 3.3 The contract of each record

| Record | Only writer | Retention | Forget | Checkpoint and restore | Access |
|---|---|---|---|---|---|
| `mcs_predictions`, `mcs_refs` | `ledger.py`, `lineage.py` | closed rows (settled, void, expired) go 400 days after they were closed; an open row 30 days past due becomes `void` if its question was answered or withdrawn, `expired` only if it really ran out; at most 100,000 rows, the oldest closed going first, then the oldest open (`lineage.retain`, below) | **deleted with its refs whenever a learning reading leaves its epoch, or an epoch linked to it, or the epoch is forgotten; every `epoch.match` row on any such loss in any epoch** (below) | in the archive; a restored copy keeps a row only while the live file still holds it (`lineage.replay(copy, live=...)`, below) | owner: all; agent: counts per family; family scope: nothing |
| `mcs_deficiencies`, `mcs_proposals`, `mcs_profiles`, scope rows of `mcs_holds` | `diagnose.py`, `lifecycle.py`, `sentinel.py`; `lineage.py` deletes | while the scope lives; terminal proposals 400 days | **every row of a scope is deleted when any reading of that scope is forgotten** (the whole scope, or one reading of it): the rows were computed from readings that no longer exist. The scope returns to today's arithmetic and starts again from nothing. **And every non-terminal proposal of the epoch, whatever its scope, is ended when any learning reading leaves that epoch or a linked one: its forward state is deleted and a terminal `ended` row stays** (below). `mcs_counts.removed_by_forget` or `removed_by_expiry` goes up by one | carried; the replay runs the same purge in the copy, so an archive taken before a forget cannot bring a profile back | owner; the belief path reads the current revision |
| `mcs_holds` with target all or capability | `sentinel.py`, the owner's `nsf mcs pause`; `lineage.py` carries or clears them in a restored copy | permanent | none needed (no scope) | uncleared live holds are carried into the copy, as `quiet` is: a restore never lifts a suspension. That is true of a hold on everything or on a capability; a carried hold on a scope is removed by the copy's purge when the copy's archive predates the scope's readings | owner |
| `mcs_counts` | `lifecycle.py`; `lineage.py` raises `removed_by_forget` and `removed_by_expiry` (each by one per event, a forget or an expiry, for each capability whose rows it removed, whatever the number of scopes or rows; a catch-up of several missed forgets counts once) | permanent | survives on purpose: counts per fixed word, nothing of what was forgotten; they do say that something was in flight when a forget or an expiry came | archived as is | owner; agent |
| improvement-ledger rows of MCS capabilities | `lifecycle.promote`, owner revert | permanent (existing rule, `strategies.py:26-31`) | none reaches it, so it holds run ids, line numbers and numbers only, never a digest | owner reverts carried by `checkpoints._live_reverts`; the replay then resets every profile of a reverted capability | owner |

There are no experiment rows and no job rows, so no cascade is needed for them; if a later wave adds either, it
adds its forget rule in the same commit or the registry test fails.

`lineage.purge_orphans` recomputes the digests of the scopes that still have a learning reading (`evidence` and
`evidence_consolidated`) and deletes every MCS row whose digest is not among them. It is called where
`imagined.purge_orphans` is called today (`governance._remove`, `_web_finish`, `sweep`) and at the end of
`checkpoints._replay`. `lineage.readings_forgotten` is called by the forgets and expiries that remove single
readings. A forget that removes an MCS row marks the checkpoints stale and bumps `state_version` once, as every
forget does. MCS adds no forget kind and no tombstone of its own.

**Forgetting and the ledger, as built in Wave 1** (changed 2026-11-30 after review; the first version of the row
above said "deleted ... when the scope is gone or any referenced row is gone", which was narrower than ADR-091
decision 3 and was shown to be wrong).

- **Why the rule is by epoch, not by referenced row.** A stored alarm holds a probability and a statistic
  computed from readings. A reviewer showed a stored alarm outliving a forgotten reading it was computed from
  (statistic 8.789 stored, 6.617 when computed again), and a camera reading of the same epoch moving a partner's
  alarm. A row that survives the readings it was computed from is a derivative of what was forgotten.
- **The rule.** Whenever a learning reading leaves an epoch (an owner's forget, or an expiry that does not keep
  it as a consolidated reading), or the epoch is forgotten, every `mcs_predictions` row whose `epoch_digest` or
  `epoch` reference is that epoch, or an epoch linked to it, is deleted with its refs. The ledger writes an
  `epoch` reference on every row for this. A memory-only event is not a learning reading. An expiry that keeps
  the reading as a consolidated reading removes nothing.
- **`epoch.match` rows go on such a loss in any epoch.** A match's posterior is normalised over every epoch, so
  a loss in a third epoch can move it (measured: a third epoch's forget moved a stored posterior between 0.7243
  and 0.7975, and from 0.7975 to 0.8874). It moves only when a tie forms or breaks there or that epoch's last
  learning reading goes, so the rule deletes more than it must, knowingly.
- **Alarms of linked epochs** are deleted too, although an alarm is computed from its own epoch only
  (`beliefs._detect` reads the epoch's last 64 learning events): a harmless over-deletion.
- **What expiry costs, said plainly.** With consolidation off (not the default), or once
  `max_consolidated_rows` turns readings away, a reading that expires leaves the epoch, so every stored
  prediction of that epoch goes with it: on 60 staged days with consolidation off, 11 rows were written and none
  was kept. On such an individual `change.alarm` and `epoch.match` can never reach the floor of 20 outcomes
  (section 5), and `nsf mcs status` says so to the owner. The rule is kept: under the owner's retention
  settings (consolidation off, or the cap on consolidated readings reached) expired readings leave nothing,
  and a figure computed from them would be the one derivative that outlives them. A narrower exact rule
  exists: an alarm would reference the first reading of its 64-reading window and go only when a learning
  reading of that window leaves. Under the narrower rule an alarm would live as long as the readings of its own
  window, so such an individual would show a rolling record over its retention period; `epoch.match` would
  still go on any loss, since its posterior uses every epoch. The narrower rule is not built; the wider one is
  kept because it is simpler and errs on the side of deleting.
- **Restore.** A restored copy keeps an MCS prediction only while the live file still holds it: the live file's
  ids are carried with the forgets (`lineage.ids(live)`, through `checkpoints._read_forgets`) and
  `lineage.replay(copy, live=...)` drops the rest, so a copy also drops rows that the live file's retention
  removed. With no live file to ask (`apply_tombstones=False`, or a live file without the MCS tables) the copy
  is tested against itself only, as every other kind of record is in that case, where no live forget of any
  kind is applied.
- **Catching up after an older process.** A process that does not know the MCS tables may forget without
  touching them. The meta mark `mcs_lineage` records how far the deletion log has been applied. The catch-up
  removes a row only if its `issued_state_version` is below the state version recorded in the missed
  deletion-log row: order is by the file's own counter, never by a clock; a log row without a version counts as
  later than every prediction. An idle sweep whose catch-up removes nothing writes nothing. One that removes
  rows reports `mcs_removed`, bumps the state version once, marks the checkpoints stale, and writes no
  deletion-log row of its own: the rows are consequences of a forget that is already logged.
- **Retention** is `lineage.retain(db, now)`, called from `ledger.emit` and from `governance.sweep` whatever
  the setting. Void and expired rows count as closed. The sweep's result gains `mcs_retained` only when
  retention changed something.

**Forgetting and the tables of Wave 4, as built and under review (2026-12-01; PREREGISTRATION, Correction 46, rulings
R1 and R2 of the main session).**

- **R1: no number derived from the pool is stored.** An earlier version of 3.1 put "the odds" in a deficiency's
  `measure` and "the preview" in a proposal's `basis`. A deficiency's odds use the pool, that is every other
  scope in any epoch (7.4), and the preview holds other factors of the epoch (7.11). Stored, both would outlive
  a forget of those other scopes: staged by the lane, a scope's odds were 3.48 with a since-forgotten scope in
  its pool and 6.30 without. So the JSON columns hold only the keys of 3.1, which the database enforces, and
  the odds, the pooled prior, the posterior and the preview are computed on read.
- **R2: a reading that leaves an epoch ends that epoch's open proposals.** A proposal's forward state uses only
  its own scope's counts, but which passes were counted depends on other scopes: readings are skipped while the
  scope is suspected of a change or has an open question, and suspicion comes from the epoch's detector. So
  when a learning reading leaves an epoch (an owner's forget, or an expiry that does not keep it as a
  consolidated reading), or the epoch is forgotten, every non-terminal proposal of that epoch and of an epoch
  linked to it is deleted in the forget's transaction, whatever its scope: also a `supported` proposal waiting
  for the owner, and an `applied` one, whose profile stays in force. Deficiencies (own counts only), profiles
  and terminal proposals of the other scopes stay. The lifecycle's next pass drafts again and the forward test
  starts afresh.
- **The `ended` row** (the critic's ruling on the draft). A non-terminal proposal deleted under this rule
  leaves a terminal row in the state `ended`, holding only its scope, parameter, `to_index` and the scope's own
  reading count when it was named; nothing derived from another scope. Its `to_index` is excluded for the rest
  of the segment, as after `unsupported`, unless the proposal had reached `supported` (a supported candidate
  drafted again must pass a new forward test, which can only cost M1). The `ended` row counts toward every
  limit of 7.9 that counts proposals, and toward the reversal rule, as the proposal did. Without it the rule
  opened a way around `unsupported`: a forward test drifting towards -ln 5 could be deleted by any forget or
  unkept expiry in the epoch and begin again from 0, outside the limits. For the exclusion and the limits to
  be computable the row also keeps its segment start and the `from_index` every proposal row has, both the
  scope's own; and one bit, whether it had reached `supported`.
- **What stays of another scope, said plainly:** the grid index `to_index` and the fact that a deficiency is
  open; one grid index and one state word in a profile or a terminal proposal; `opened_state_version` and
  `applied_state_version`, the file's write counter, which says how many writes came before, not what another
  scope held; the dates and write counters in each row's `history`, its `from_index`, and a terminal proposal's
  state word, which is itself a consequence of which passes were counted, and is kept because the exclusions
  of 7.5 need it.
- **The two counts.** `removed_by_forget` reveals no forgotten content, but it said how many proposals were in
  flight, and it rose on expiry, which is not a forget. There are now two words, `removed_by_forget` and
  `removed_by_expiry`, each raised once per event, not once per scope whose rows went.
- **A loss in the scope itself deletes everything of the scope, its exclusions included**
  (PREREGISTRATION, Correction 47, which corrected two sentences of Correction 46). When a learning reading of
  the scope itself leaves (the owner's forget of one of its readings, or its own reading expiring unkept),
  ADR-091 decision 3 deletes every MCS row of the scope: its `unsupported`, `rejected` and `ended` rows, so its
  exclusions; the proposals the limits of 7.9 count; and its profile revisions, so the scope returns to the
  shipped value. The scope starts again from nothing: a candidate refuted before can be named again and tested
  again on new readings, and the limits count again from nothing. The same holds for every scope of an epoch
  in the catch-up after older software forgot: the older software's deletion log does not say which scope lost
  the reading, so the catch-up deletes every scope of the epoch dated before the loss whole. The privacy
  contract decides both: a row that records a test which used a forgotten reading is a derivative of it, and
  is not kept. So the `ended` row protects against a loss in another scope, not against a loss in the scope's
  own readings. Each fresh test must still be earned on new readings, with the bound of 1/5 per named candidate
  (7.7), and every move still needs the owner's approval.
- **A link reaches one hop.** A loss in epoch A ends the forward tests of an epoch that continues A, not those
  of an epoch that continues that one, because the belief path pools only the linked epoch's own readings.
- **A restore drops what the copy does not hold.** A restore from an archive taken before a proposal existed
  drops that proposal's row, and with it its exclusion, as it always dropped later `unsupported` rows.
  Exclusions are not carried into a copy as holds are: an exclusion records a test on readings the copy does
  not hold, and a hold is a suspension that a restore must not lift. A restore is the owner's own act; like
  the owner's forget, it can give a refuted candidate at most one fresh test, earned on new readings.
- **Where M1 runs** (PREREGISTRATION, Correction 47). On an individual whose expired readings are not kept
  (consolidation off, or no room left under `max_consolidated_rows`), M1 names no candidate and drafts no
  proposal. From the moment that becomes true, every non-terminal proposal of the individual is ended, and
  `nsf mcs status` says plainly that M1 does not adapt on this individual and why. Profiles in force stay,
  under the regret check, until a loss of the scope's own reading deletes them. Readings there leave
  continuously, so a scope's own losses would otherwise erase its exclusions again and again and let a refuted
  candidate be tested on each new burst of readings.
- **The cost, said plainly.** Where readings are not kept after they expire (consolidation off, or the cap on
  consolidated readings reached), readings leave continuously, each loss ends every forward test of the epoch,
  and no forward test there can complete: M1 never adapts on such an individual. It is the limitation the
  ledger already has there. Since Correction 47 this is a rule and not only a consequence ("Where M1 runs",
  below).
- **What it asks of the writers, which are not built.** A profile is rolled back from its scope and parameter, not
  from its proposal, by the owner's command and by the sentinel alike (7.11, 12.2). The exclusions of 7.5 that
  concern a rollback are read from the profile's revisions. The limits of 7.9 that count a scope's proposals read
  every proposal row of the segment, the `ended` rows included, so a forget in another scope cannot erase a
  proposal from a limit. The lifecycle enforces the rule of where M1 runs: no naming and no drafting where expired
  readings are not kept, and the ending of open proposals when that becomes true; and `nsf mcs status` says so (12,
  15). And the owner's view must say in plain words that a proposal which was waiting for approval can disappear
  after a forget, or after readings expired unkept, in its epoch, and is then tested again (15).

### 3.4 The forget-rule registry

Built in Wave 0: `instance/forget_rules.py`, `tests/instance/test_forget_rules.py`,
`tests/webcortex/test_forget_rules_web.py`, and the generated [FORGET_RULES.md](FORGET_RULES.md). Every table of
every SQLite file the product owns has exactly one rule (kinds: cascade, scrub, orphan, expires, tombstone,
numbers, audit, config, unrelated, gap); a table without a rule, or a rule without a table, fails the tests by
name. The registry states today's gaps as gaps and does not fix them in passing.

What MCS adds to it, in the commit of each migration:

| Table | Rule | Why |
|---|---|---|
| `mcs_predictions`, `mcs_refs`, `mcs_deficiencies`, `mcs_proposals`, `mcs_profiles` | orphan (by `mcs.lineage:purge_orphans` and `readings_forgotten`; replay: `mcs.lineage:replay`) | section 3.3 |
| `mcs_holds` | orphan for scope rows; config for the rest | a hold on a forgotten scope is deleted; an owner or sentinel hold on everything is a setting |
| `mcs_counts` | numbers | counts per fixed word |

The needle test for these tables plants a private scope name, drives the scope to an applied profile with a held
reversal, forgets it, and then searches every text value of every table three ways: for the name, for
`lineage.digest` of the scope, and for the recomputed `content_key`. It repeats the search in a copy restored from
an archive taken before the forget. All three must find nothing.

## 4. The prediction ledger

`ledger.settled(db, family, ...)` yields one record shape for every family:
`Settled(id, family, scope_digest, issued_at, distribution, mechanism, mechanism_version, settlement_rule, outcome,
outcome_source, settled_at, strata)`. A family that already has a durable home is read through an adapter and
never copied, so a forget of the home row removes the prediction with no extra rule. Only families with no home
write `mcs_predictions`.

| Family | Prediction | Settled by | Outcome source | Score | Wave |
|---|---|---|---|---|---|
| `reading.next` | P(next corrected reading of a scope = 1) under a named reading-error value; **not stored**: recomputed on read from the scope's readings (section 7.2) | the scope's next learning reading | later_reading | log score in nats per reading (a function of the two counts alone); Brier beside it (which needs the readings in order, below) | 1 |
| `change.alarm` | P(scope changed since #S) = logistic(llr) from `beliefs._detect`; one row when the executive opens a change question (rule 2: pending kind 'calibrate', not ambiguous), only with `mcs_observe` on | the owner's confirm or reject (`executive.resolve`); a question that expired, was withdrawn, or was closed by the owner without confirming or rejecting settles `void` | owner | Brier with decomposition; precision | 1 |
| `epoch.match` | posterior that the epoch continues an earlier setup (`beliefs.match_epochs`) | the owner's "continue there" or "new setup" | owner | Brier; precision | 1 |
| `knowledge.review` | an item's stated confidence when it became provisional (adapter over `web_knowledge`) | the owner's accept or reject | owner | Brier; reliability at 200 items or more | 2 |
| `graph.heldout` | a candidate graph beats the incumbent on held-out data (adapter over `graph_revisions.decision`) | the gate's held-out checks | heldout_data | pass rate; error ratio | 2 |
| `resource.breach` | the forecast's hold verdict (adapter over the shadow roll-up) | host memory | host_measurement | hits, false alarms, lead time | 2 |
| `retest.still_holds`, `hypothesis` | adapters over `web_predictions` (`retest.still_holds`: rows with a knowledge id; `hypothesis`: rows without) | the system's own verification | own_pipeline | shown under "settled by the system itself"; **never counted toward competence, a deficiency or a verdict** | 1 (display) |

Of the nine breaks in the prediction-to-learning chain found by the audit (COGNITIVE_ARCHITECTURE_AUDIT 1.3), the
ledger was designed to close those with a real outcome: decisions as strata of `reading.next`, alarm precision as
`change.alarm`, "habit applies" as a stratum of it, the audit-only counters by reading them. **Two of these are not
built:** the strata "decision" and "habit applies". No record holds the decision in force at each reading, so there
is nothing to stratify by; the strata that exist are by kind only (camera, word and mechanism for the belief
families; the epoch; the web forecaster's kind). Those two breaks stay open and are listed as open. The ledger also
leaves open, and lists as open, those without a real outcome: graph forecasts on simulated datasets, kept what-ifs
(a counterfactual has no factual outcome), lesion and coactivation effects (measurements, not predictions), recall
that only opens a question.

Scoring rules. Binary families: Brier with its decomposition and the base-rate reference; log score capped at
ln(1/0.001). `reading.next`: mean log score per reading beside two references on the same readings: ln 2 (a coin)
and the shipped value 0.10. Every figure carries n and a 90 % interval; a stratum with n below 20 is shown as "not
enough outcomes", with n. Identity pinned by test: for the shipped value, a scope's cumulative log score equals
`beliefs._fresh(n0, n1)` on its segment counts, to 1e-12 (section 7.2).

**The log score needs two counts; the Brier score needs the order.** Section 7.2's statement, that the scorer
reads no window of readings, is about the log score, and M1's scorer uses the log score only. The Brier score
shown beside it is a sum of squared one-step errors, and that sum depends on the order in which the readings
came: the permutations of 1, 1, 0, 0, 1 give Brier sums from 1.895 to 2.095 at one log score, -5.509. So for the
Brier of `reading.next` the ledger reads a segment's readings in sequence order. Nothing M1 decides reads it.

**As built and reviewed (Wave 1), where this section was silent:**

- **Which questions are change alarms.** Only the executive's rule 2 questions. Rule 3's "was it X or Y?"
  writes nothing. A suspected mechanism change writes a row with no scope and the stratum kind "mechanism".
- **`due_at`** is the time of issue plus the question's lifetime (7 days).
- **A bare close is `void`.** An owner's close without confirm or reject settles the row `void`. So the
  ledger's precision and `executive.precision`, which counts a bare close of an epoch question as rejected, are
  different measures; they are never shown under one name.
- **`reading.next` records.** One record per reading, with `issued_at` the earlier of the previous reading's
  time and its own, and "time": "consolidation" when its time is a consolidation time. `as_of` and `since`
  filter by reading times over the scope's current segment (section 5).
- **Score methods.** A normal interval for a mean, Wilson's for a share, a seeded bootstrap of 400 for the
  decomposition; 10 equal-width bins plus a within-bin remainder; a figure that is not defined is null, never
  NaN.
- **Line numbers** into `beliefs.py`, `executive.py`, `store.py` and `checkpoints.py` are dropped from this
  section and from sections 3.3 and 15: the files have moved since they were written.

## 5. Competence and deficiency

**Competence.** `competence.registry` groups settled rows whose outcome source is not `own_pipeline` by
(capability, family, stratum): n, successes or mean score, a 90 % interval, the reference score, first and last
settlement. Strata are kinds, never one scope in any figure that leaves the owner scope; as built they are the
kinds of section 4 only (camera, word, mechanism; the epoch; the web forecaster's kind), and the strata by decision
and by freshness class are not built. The capabilities, as the lane named them: `reading_prediction`,
`change_detection` and `setup_recognition`, in the owner's words "predicting the next reading", "noticing a change"
and "recognising an earlier setup". There is no aggregate over capabilities and no single number. Directive
dimensions that have no external outcome in the product (knowledge coverage, retrieval effectiveness, reasoning
competency, contextual generalisation) are listed in the registry as "no external outcome", each with the reason;
they are measured only in the benchmark, against generator truth. History is `as_of=T`, with one qualification that
the owner is told: for `reading.next`, which is recomputed and not stored, `--as-of T` gives "the records held now,
settled by T", over each scope's current segment; it is not what was shown at T, because readings forgotten or
expired since, and segments ended since, are not in it. `calibration(db, family, *, as_of)` gives a family's
reliability. `retention(db, *, a, b)` compares two periods, each a (since, until) pair, and reports a change only
when both hold 20 outcomes or more. On an individual that does not keep expired readings the two stored families
never reach that floor (section 3.3).

**Deficiency.** One kind of deficiency is stored, because one kind can be the basis of a proposal: the **score
gap** of section 7.5 ("the applied reading-error value predicts this scope's readings worse than the registered
alternatives by the registered odds"). It is a measurement on outcomes the system did not produce. The first draft
opened a `reading.next` deficiency when a scope predicted "worse than a coin by 0.05 nats"; under the shipped
0.10 that needs a true noise of 0.245 or more, so a scope cleaner than the default could never open one. That
criterion is gone.

The directive's fourteen failure classes are a mapping, not a table of stored rows. `diagnose.classes` shows, for
the classes that can be decided from records that exist, the count and the record that decides it:

| Class | Decided by | Stored by MCS |
|---|---|---|
| Missing information | executive rule 4 or "too few readings" (`beliefs._factor_why` :713); hypothesis origin `insufficient` | no (computed) |
| Incorrect or outdated information | an item the owner rejected | no |
| Contextual misinterpretation | an `epoch.match` settled wrong | no |
| Environmental change | a change the owner confirmed | no |
| Learning interference | graph gate check (c) failed with (b) passed | no |
| Miscalibrated confidence | a family's reliability interval excludes the diagonal, n at least 200 | no |
| Computational limitation | a task ended by its budget; the six-segment limit refused a change | no |
| Learning-mechanism setting | the score gap of a scope | yes (`mcs_deficiencies`) |
| Evidence dependency, self-referential corroboration | only while the corresponding web setting is on or in shadow | no |
| Retrieval failure, reasoning error, incorrect causal assumption, poor strategy selection, intrinsic unpredictability | not decidable in the product: shown as "undetermined" | no |

Attribution accuracy is measured in the benchmark, on worlds whose generator records the true cause of each planted
failure (EVALUATION_PLAN 14). It is not asserted from the product, and on a real individual most classes will stay
below any display floor for a long time. That is said in the view.

## 6. The registered adaptation surface

### 6.1 Registry schema

`registry.PARAMETERS` maps a name to a frozen record: `name`, `capability` (the improvement-ledger capability it is
promoted under), `scope` kind, `grid` (a fixed ordered tuple; every registered parameter is a grid index, none is
continuous), `default` (the index whose value is the shipped constant), `bounds` (lowest and highest index a
profile may hold), `step` (largest index change per revision), `requires` (fixed predicates), `status`
(`experiment` or `display`). `registry.ENVELOPE` holds the constants of section 7.9. `registry.EXCLUDED` is the
list of section 6.3.

### 6.2 Entries

| Name | Scope | Grid (default in bold) | Bounds | Step | Status |
|---|---|---|---|---|---|
| `beliefs.reading_error` | camera root or partner of an epoch | 0.05, **0.10**, 0.15, 0.20, 0.30 | all five | 2 | experiment: M1 |
| `beliefs.change_sensitivity` | as above | not registered until M2 is designed (section 8) | - | - | absent |
| `learner.learning_rate`, `learner.window`, `learner.ridge`, `learner.k` | graph context | 0.14, **0.28**, 0.42; 16, **32**, 64; 0.1, **0.3**, 1.0; 2, **3**, 4 | all | 1 | display |
| `recheck.order` | individual | **staleness**, rotation | all | 1 | display |

The reading-error grid stops at 0.05 so that no profile can claim near-certainty from two readings, and at 0.30
because beyond it a reading carries under 0.85 nats and the belief needs many readings to settle anything.

### 6.3 Excluded, with reasons

| Excluded | Reason |
|---|---|
| Gate rule fields, `scoring_rules`, `strategies.MIN_EFFECT`, `acceptance/mcs/rule.py`, every threshold of the preregistration | the evaluator |
| `registry.ENVELOPE`, sentinel thresholds, the grid and bounds themselves | the envelope: a learner that could move them could remove its own limits |
| `VERIFICATION_MIN_CONFIDENCE` 0.72, `min_groups` 2, shingle and Jaccard thresholds, reliabilities, `auto_provisional_*`, every provenance switch, `supersession*`, `memory_check`, the reasoning guard | evidence admission |
| Ask budget and window (`store.py:75, 78`), question lifetime, web question budgets, `executive_rule` | the owner's attention and authority |
| Every owner switch, allowance and ceiling; quiet | budget and authority boundaries |
| Evidence lifetime, consolidation and its limit, row and space limits, imagined and sandbox bounds | privacy, regulation, quarantine |
| `REFERENCE_FLIP`, `REFERENCE_ERROR`, `IDENTIFIABLE_MARGIN`, `CHANGE_THRESHOLD`, `CHANGE_WINDOW`, `MIN_AFTER_CHANGE` (`beliefs.py:58-64`) | reference roots share a fixture polarity and are not a per-scope stream; the margin decides when the owner is told a belief is settled; the detector constants wait for M2 |
| Epoch matching's own likelihood terms (`_fresh` :960, `_candidate` :1022) | outside M1: `_candidate` calls `_assess` with profiles off (section 7.8) |
| Procedural provider weights | their yield is the system's own verification |
| Model weights, source code, the registry | prohibited |

### 6.4 The update rule

For a scope and a parameter the state is an index θ. A revision is

    θ_new = project( θ_current + clip(δ, -step, +step) )

- δ is the signed distance from θ_current to the leading alternative (section 7.5). It comes from the score table,
  that is from settled outcomes, never from a count of deficiencies or the size of an error.
- `project` is `registry.project`: clamp to the bounds. `lifecycle.apply` calls `project` and `step_allowed` again
  on the value it is about to write and refuses a proposal whose `to_index` differs from its own projection.
- The allowed region cannot be changed by the candidate, for three structural reasons: it is code, not data (a
  proposal is a row; no row can widen a bound); `tests/mcs/test_registry_pin.py` compares the sha256 of the
  canonical JSON of `PARAMETERS`, `ENVELOPE` and `EXCLUDED` with a pinned value; `test_boundaries.py` forbids any
  assignment to a `registry` attribute outside `registry.py`.

### 6.5 The directive's ten profile dimensions and seven kinds of knowledge

| Dimension (directive section 7) | Here |
|---|---|
| Learning sensitivity; update magnitude | one number for a binary reading: ln((1 - e)/e), set by `beliefs.reading_error` (M1). The size of one revision is bounded by `step` |
| Rehearsal frequency | not a profile dimension: the re-test schedule is a later mechanism with an untested precondition (section 9) |
| Retention requirements | a fixed margin of the acceptance rule and the sentinel, outside the adaptation surface |
| Consolidation eligibility | not adaptive: ADR-044 consolidation is lossless; knowledge acceptance is the owner's |
| Interference sensitivity | the pool strength m0 (section 7.4), a registered constant; measured by condition I1 |
| Novelty response | change sensitivity: M2 (section 8) |
| Adaptation frequency | dwell, cooldown and budgets: envelope constants |
| Uncertainty tolerance | `IDENTIFIABLE_MARGIN` and the gate odds: excluded |
| Computational cost | measured per mechanism (condition K1); nothing adapts to it |

| Kind of knowledge | Here |
|---|---|
| Stable | a scope with no confirmed or suspected change: only its reading error can be profiled |
| Volatile | a scope with confirmed changes: the subject of M2; in the web, the existing freshness classes |
| Context-dependent | scopes belong to epochs; profiles are per epoch; the pool spans epochs |
| Newly acquired | a sparse scope: the sparse route of section 7.4 |
| Contradictory | a scope with a suspected change or an open question: M1 neither opens a deficiency nor applies there |
| Unsupported | web items below the two-source bar or resting on an unresolved relation (section 10) |
| Procedural | graph learner hyperparameters: registered as display only; every candidate still passes the immutable gate |

## 7. M1: per-scope selection of the reading error by predictive score, with the sparse route

### 7.1 What is selected, on what, under which model

One parameter: `beliefs.reading_error` of one scope. It is selected under the model the product applies, which is
the belief model with no change inside a segment. No change-rate term exists anywhere in M1. (The first draft
chose a change rate h jointly with e by a filtered predictor that runs nowhere in the product, and applied only
the e coordinate. On a clean stream that flips often that picks e = 0.05, and the static belief then pays ln 0.05
instead of ln 0.10 for every reading after a change until the owner confirms it.)

### 7.2 The model and the score

For scope s let y_1 ... y_n be the corrected readings (`bit XOR action`) of its current segment, in the epoch's own
journal and consolidated readings, copies of one sample counted once (exactly what `beliefs._aggregate` :491
tallies; readings pooled from a linked earlier epoch are not part of the score). Let a be the number of ones, b
the number of zeros, n = a + b. The hidden bit u is uniform; each reading disagrees with u with probability e,
independently. For a grid value e_i:

    L_s(i) = 1/2 [ (1 - e_i)^a e_i^b + (1 - e_i)^b e_i^a ]              ℓ_s(i) = ln L_s(i)

`ℓ_s(i)` at e = 0.10 is `beliefs._fresh(b, a)`, computed with the same operations.

**The current segment**, said in full (PREREGISTRATION, Correction 45, which brought section 1 of the
preregistration into line with this section): the scope's readings since the latest confirmed change of the
scope or of the mechanism, as the belief path counts them. M1's readers do not count for themselves: they take
the confirmed changes and the tallies from the belief path's own functions (`beliefs.changes`,
`beliefs._aggregate`), the same tally the ledger uses, and they do not call `beliefs._linked_tallies`, so
readings pooled from a linked earlier epoch stay out of the score.

The one-step-ahead prediction of reading t is q_t(i) = p_(t-1) (1 - e_i) + (1 - p_(t-1)) e_i, where
p_(t-1) = P(u = 1 | y_1 ... y_(t-1)) = logistic((a_(t-1) - b_(t-1)) ln((1 - e_i)/e_i)). By the chain rule

    ℓ_s(i) = Σ_t [ y_t ln q_t(i) + (1 - y_t) ln(1 - q_t(i)) ]

so the cumulative prequential log score of a grid value is its log marginal likelihood, and it is a function of (a,
b) alone. No window of readings is read: the scorer needs two integers per scope, which the belief path already
counts. (That is the log score, which is all M1's scorer uses. The Brier score that the ledger shows beside it does
depend on the order of the readings, and the ledger reads them in order for it: section 4. This section is part of
the registration by reference, and the addition is recorded in PREREGISTRATION, Correction 44.) The score is a
proper scoring rule on outcomes the system did not produce; no label, owner answer or model verdict enters it.

### 7.3 The estimator when the scope stands alone

Prior over the grid, centred on the value in force c (the default index when the scope has no profile):
π0(c) = 1/2, π0(i) = 1/8 for each of the four others. Posterior P_s(i) ∝ π0(i) L_s(i). The **estimate** shown to
the owner is the posterior and its mean Σ P_s(i) e_i, with n.

### 7.4 The sparse route: safe defaults, with borrowing for the estimate

Named as it is: **a safe-default route with borrowing for the estimate.** A scope with few readings keeps the
shipped value (today's arithmetic exactly). What the individual's other scopes show moves its *estimate*, with a
fixed, registered strength, and can open its deficiency early. No value is ever applied to it without its own
later readings (7.6). **Scopes with a handful of readings are not expected to be adapted** (7.7); what the owner
is told about them is in 7.14.

- **The pool** of scope s, O_s: every other camera-root or partner scope of the individual, in any epoch, that
  has at least one reading in its own current segment, is not the scope a change is currently suspected in, and
  has no open question. Each contributes its own segment counts (a_j, b_j).
  As built and registered (PREREGISTRATION, Correction 45), read to the letter:
  - "the scope a change is currently suspected in" is the scope the belief path's own detector
    (`beliefs._detect`, which the readers call) names. A suspected change of the mechanism is in no scope, so it
    removes no scope from a pool and pauses no forward test (7.6); no revision is applied while a question is
    open in the epoch, and a confirmed mechanism change ends every segment and every open proposal.
  - "has no open question" means no unresolved question whose own scope is the scope; "unresolved" is a
    `resolved_at` that is NULL, as `executive.pending()` reads it, so a question unanswered past its seven days
    still counts until the next recorded decision expires it. The rival named inside
    an ambiguous-change question has no question of its own: it stays in pools, and its forward test is not
    paused. If the change was in the rival, its later readings read as noise there; the reading that would
    shield the mechanism from that was not taken.
  - A scope with no reading adds nothing to Λ or N; under the equal-weight variant, where the number of pool
    scopes enters, only scopes with a reading are counted.
- **Pooled score** Λ_s(i) = Σ_(j in O_s) ℓ_j(i), and N_s = Σ_(j in O_s) n_j.
- **Discount** w_s = min(1, m0 / N_s), and w_s = 0 when the pool is empty. m0 = 16 readings is the registered
  prior strength: however many readings the other scopes hold, together they count as at most sixteen.
- **Pooled prior** π_s(i) ∝ π0(i) exp( w_s [Λ_s(i) - max_k Λ_s(k)] ), normalised over the grid.
- **Posterior** P_s(i) ∝ π_s(i) L_s(i).

What happens in each case:

| Case | Arithmetic | Consequence |
|---|---|---|
| No scope has a reading | nothing is computed | nothing |
| One scope (empty pool) | w = 0, π_s = π0 | the scope is judged on its own readings alone (7.3) |
| A sparse scope beside informative ones | the pool moves prior mass toward the value the others fit, worth at most m0 readings | its estimate is shrunk toward the others; a deficiency can open with few own readings or none; a move still needs the scope's own later readings (7.6) |
| A sparse scope beside others that fit the value in force | the pool raises π_s(c) above 1/2 | it is harder, not easier, to move |
| Every scope sparse (a new individual) | each scope's pool is the sum of the others; N_s small, w_s near 1 | several scopes that each say little can together open a deficiency for each; again each move needs that scope's own later readings |

**What the pool costs, measured by the second review's simulation** (three other scopes, 48 readings, m0 = 16).
The pool as defined is reading-weighted, so one dense scope sets the prior of every sparse one, and it trusts a
dispersed pool as much as a uniform one. Beside noisy scopes, a scope whose truth is the default is moved wrongly
about four times as often as with no pool (11 to 12 % against about 3 % by 300 to 800 readings), and a clean
scope's correct move is delayed, because candidates named from the pool must first be refuted on the scope's own
readings (at a true 0.02, the share moved by 100 readings falls from 0.44 to under 0.01). No belief is harmed
while a test runs; the route can still be slower for clean scopes than no pool at all.

Six variants of the pool and the step are registered (PREREGISTRATION 6), one of which is chosen on the selection
split: the reference above; m0 = 8; m0 = 32; step 1; a pool within the scope's own kind; and an **equal-weight
pool**, in which each pool scope counts at most m0 / |O_s| readings (Λ_s(i) = Σ_j min(1, m0 / (|O_s| n_j)) ℓ_j(i),
with no further discount), so that one dense scope cannot carry the prior.

Not part of M1, and registered only as future work: an individual-level variant (one shared value for an
individual's sparse scopes, tested on their pooled later readings). It is the only form that could act at sparse
volumes, and it needs its own design and preregistration.

### 7.5 The gate is a score gap (stage 1: the deficiency)

Posterior odds against the value in force: Ω_s = (1 - P_s(c)) / P_s(c). In nats, ln Ω_s is the gap between the
pooled prequential score of the registered alternatives (as a prior-weighted mixture) and that of the value in
force.

- A deficiency opens for scope s when **ln Ω_s > ln 4 + β** (odds of 4, ln 4 = 1.386 nats; β is the band below),
  the scope is not suspected of a change, has no open question, is not held, and `change_allowed` permits (7.9).
- It closes with reason `no_longer_holds` when ln Ω_s ≤ β (odds of 1 or less); proposals resting on it are
  withdrawn.
- **At a threshold, the side that moves less** (PREREGISTRATION, Correction 35). A gate statistic within 1e-9 nats
  of its threshold is decided on the side that moves less: a deficiency does not open, a forward test is not
  supported, and an unsupported forward test, the closing of a deficiency and a regret rollback do occur. The band
  is a registered constant (`registry.BAND`, which is `ENVELOPE.band`, in the pinned digest). With β = 1e-9, the
  five inequalities, which are exactly the code's: a deficiency opens when ln Ω_s > ln 4 + β and closes when ln Ω_s
  ≤ β; a forward test is `supported` when F_s > ln 5 + β and `unsupported` when F_s ≤ -ln 5 + β (7.6); the sentinel
  rolls back when R_s ≥ ln 8 - β (7.10). Each threshold is the float that makes comparing a computed double with it
  agree with the exact comparison. The reason is one reachable state: ln(0.10/0.05) = ln 2 and ln 8 = 3 ln 2, so
  with 0.05 applied and a long agreeing run, three disagreeing readings put R_s at ln 8 in the limit (the exact
  difference is +6e-17 nats after 20 agreeing readings and +5e-36 after 40), and whether the product rolled back
  depended on floating-point rounding.

  Two families of reachable states lie inside the band, and the band decides both on the side that stops a
  move. The first is that limit family of the regret check: 0.05 applied, and three readings of the minority
  value after an agreeing run of 13 or more; all are exactly above ln 8 and all are rolled back. The second is a
  scope with no pool and at most one reading: its Ω_s is exactly 1, which is the closing threshold, because a
  first reading says nothing about e (ℓ(1, 0) = ℓ(0, 1) = ln ½ for every grid value). The band closes it, and
  nothing can be open there. The mechanism lane's exact sweeps found nothing else inside the band: the
  deficiency gates at counts up to 30 for each value in force, the forward test for every pair of values, and
  the regret check at counts up to 24 plus 4. Apart from these two families the independent review found no
  reachable state within 8e-5 nats of any threshold at counts up to 60.
- The **candidate** is named when the deficiency opens and is then fixed. Take the grid values other than c in
  order of P_s(i), highest first (ties: nearer to c, then nearer to the default, then the lower index); the
  candidate is the first whose projection `project(c + clip(i - c, -2, +2))` is not excluded, and that projection
  is the proposal's `to_index`. The counts (a0, b0) and the segment start at naming are stored in the proposal;
  the named candidate (`Delta`) also records the variant it was named under.
- **Excluded for the rest of the segment** is a to-index that was refuted by the forward test (7.6), rejected or
  rolled back by the owner, rolled back twice by the regret check (7.10), or whose forward test was cut short,
  before it reached `supported`, by a reading leaving the epoch (the `ended` row of section 3.3;
  PREREGISTRATION, Correction 46). A proposal that reached `supported` and went back to `experimenting`
  before it was ended counts as not supported, and its index is excluded. A loss of one of the scope's own
  readings deletes all of these with the scope's other rows, and the scope starts again from nothing
  (PREREGISTRATION, Correction 47). The exclusions are read from the
  scope's own proposal rows of the segment (for a refuted or a rejected value: those rows are terminal and
  stay) and, for a value rolled back by the owner or twice by the regret check, from the scope's profile
  revisions, because a forget in the epoch can delete an applied proposal's row while its profile stays
  (section 3.3; PREREGISTRATION, Correction 46). When every projection is excluded no candidate is named.

### 7.6 The experiment is a forward test on the scope's own later readings (stage 2)

The first draft's per-scope "experiment" recomputed the score on the readings the proposal had been selected on
and found that it agreed with itself. It is replaced by the only test that is not circular: the named candidate
against the value in force, on readings that arrive after the naming.

    F_s = [ ℓ_now(to) - ℓ_named(to) ] - [ ℓ_now(c) - ℓ_named(c) ]

where ℓ_named uses (a0, b0) and ℓ_now the current counts of the same segment. F_s is the sum over the forward
readings of ln q_t(to) - ln q_t(c): a comparison of two fixed, named predictors on outcomes neither was chosen on.
The pooled prior does not enter it.

**The test is paused while a change is suspected.** Readings that arrive while the scope is suspected of a change
or has an open question are not counted in F_s, and no outcome is issued in that time: a true change that the
owner has not yet confirmed would otherwise read as noise within three or four readings. In practice F_s is
accumulated from one pass of `lifecycle.step` to the next: the proposal stores the running F_s and the counts at
the last counted pass, and the stretch between two passes is added (by the same difference of ℓ, which is exact
for any stretch) only if the scope was clear at both. If the change is confirmed the segment ends and the
proposal is `inconclusive`; if it is rejected, counting resumes with the readings that follow.

| Outcome of the proposal | Condition |
|---|---|
| `supported` | **F_s > ln 5 + β** (ln 5 = 1.609 nats: the forward readings favour the candidate five to one; β = 1e-9, the band of 7.5) |
| `unsupported` | F_s ≤ -ln 5 + β: the candidate is refuted, and that index is not named again for this scope in this segment |
| `inconclusive` | the deficiency closed, the segment ended (a confirmed change), or a hold arrived, before either bound |
| `ended` | a learning reading left the epoch (a forget, or an expiry that kept nothing) before the proposal reached a terminal state: the forward state is deleted and a terminal row stays (section 3.3). Its index is excluded for the segment unless it had reached `supported` (PREREGISTRATION, Correction 46) |
| `harmful` | not produced for a scope. A proposal whose profile the sentinel rolls back is recorded as `rolled_back` with reason `regret`; that happens to about one correct move in ten (7.10), so it is not called harm |

The test has no deadline and no fixed length, so there is nothing to stop early: it ends at a bound or when its
basis goes away. A proposal is shown to the owner only when it is `supported`.

### 7.7 Why a sparse scope cannot be adapted on noise

Three statements, each checkable.

1. **Arithmetic floor.** One reading changes F_s by at most the largest |ln q_t(to) − ln q_t(c)| over the
   scope's state. This exceeds max(|ln(e_to/e_c)|, |ln((1 − e_to)/(1 − e_c))|), which is only its limit as the
   readings settle, because the two predictions weight e and 1 − e differently. The largest change comes when
   ones and zeros differ by 2 or 3: 0.7626 for a two-step move up from the default (0.10 to 0.20), and never
   more than 1.1819 for a move the step allows (0.05 to 0.15, either way). So no move happens without forward
   readings of the scope itself, whatever the rest of the individual shows: at least two in every case (one
   reading gives at most 1.1819 < ln 5), at least three for a move up from the default (two give at most
   1.4899 < ln 5), and at least 29 for a move from the default to 0.05 (30 when the candidate is named before
   the scope's first reading). The table of floors is below.

   The first version of this statement gave the settled limit as the bound (ln 2, and "never more than ln 3"), with
   "at least thirty" for the move to 0.05. Its reasoning was false; an independent review with exact fractions and
   60 to 80 digit arithmetic corrected it (PREREGISTRATION, Correction 34). "At least two" and "at least three"
   stand. They depend on the step: a move from 0.05 to 0.30, which the step of 2 forbids, could be supported by a
   single forward reading (one reading can move its score by 1.93 nats). **The step of two grid indices is what
   keeps "at least two" true.**
2. **Probability bound for the forward test.** If the scope's readings follow the model with the value in force,
   exp(F_s) is a non-negative martingale that starts at 1 when the candidate is named. By Ville's inequality the
   probability that it ever reaches 5 is at most **1/5**, for each named candidate, at any number of readings, and
   whatever the pool contributed to naming it.
3. **Probability bound with no pool.** With an empty pool the prior is fixed, and Ω_s is the same kind of
   martingale started at 1, so the probability that a deficiency ever opens is at most 1/4. For the first named
   candidate the two bounds multiply: at most **1/20**.

These are upper bounds, not rates; the rates are measured, and the share of scopes ever moved in the model-correct
control family is a gating condition with its own fixed limit (EVALUATION_PLAN 9.2, condition FM). Beyond the
bounds: a move is at most two grid steps, is exact to undo, and is watched on later readings (7.10).

**What the bounds do not say.**

- "1/20" is for the first candidate of a scope with no pool. It is not a lifetime bound for a scope once a pool
  exists: the pool can open the deficiency by itself, and then only the 1/5 of the forward test stands, per named
  candidate. In the second review's simulation a scope at the default beside noisy scopes was moved wrongly in
  11 to 12 % of cases by 300 to 800 readings, against 1.4 to 3.2 % with no pool.
- The 1/5 is proven for a test that counts every forward reading. Leaving out the readings of a suspected stretch
  (7.6) keeps it for a candidate above the value in force, because those readings are disagreements, which favour
  such a candidate. For a candidate below the value in force it removes evidence against the candidate, and the
  bound becomes 1/5 plus the probability that a suspected stretch occurs during the test.
- Outside the model (an abrupt change the owner has not confirmed, bursts, informative sampling, asymmetric or
  action-dependent noise) no bound holds. Those are test families, and condition MIS gates on them.

**The fewest forward readings with which each move can be supported** (F_s reaching ln 5), checked exactly. The
first number is from the most favourable state at naming; the second is for a candidate named before the scope's
first reading. These are floors, not expectations: they need every forward reading to fall the right way.

| From | To | Fewest forward readings | When named before any reading |
|---|---|---|---|
| 0.05 | 0.10 | 3 | 6 |
| 0.05 | 0.15 | 2 | 4 |
| 0.10 | 0.05 | 29 | 30 |
| 0.10 | 0.15 | 4 | 10 |
| 0.10 | 0.20 | 3 | 6 |
| 0.15 | 0.05 | 14 | 15 |
| 0.15 | 0.10 | 28 | 29 |
| 0.15 | 0.20 | 6 | 16 |
| 0.15 | 0.30 | 3 | 8 |
| 0.20 | 0.10 | 13 | 14 |
| 0.20 | 0.15 | 26 | 27 |
| 0.20 | 0.30 | 4 | 12 |
| 0.30 | 0.15 | 8 | 9 |
| 0.30 | 0.20 | 12 | 13 |

The fewest own readings in all (before naming plus forward) with which any revision can be supported:

| Variant | With a pool | From the default, with a pool | With no pool | From the default, with no pool |
|---|---|---|---|---|
| V1, V2, V3, V5, V6 | 4 (0.05 to 0.15, a pool of (2, 2) naming it before the scope's first reading) | 6 (to 0.20) | 8 | 12 |
| V4 (step 1) | 6 | 8 | 10 | 16 |

Expected readings before a first move, by expected-score arithmetic (shown in EVALUATION_PLAN 5; a scope's true
reading error in the first column). The arithmetic uses each reading's settled increment. A single reading of
an unsettled scope adds something else, as statement 1 now says, but the sums used here are right to a small
term (at most 0.31 nats at either end of a run, and below 0.08 once the counts there differ by 3 or more;
EVALUATION_PLAN 5.1), so the table stands as the approximation it was and was not recomputed:

| True e | Own readings until the deficiency opens (no pool) | Forward readings until `supported` | Total (no pool) | Total when the pool already opened it |
|---|---|---|---|---|
| 0.02 | 71 | 42 | 113 | 42 |
| 0.05 | 166 | 97 | 263 | 97 |
| 0.15 | 215 | 132 | 347 | 132 |
| 0.20 | 48 | 37 | 85 | 37 |
| 0.25 | 22 | 19 | 41 | 19 |
| 0.30 | 14 | 13 | 27 | 13 |
| 0.35 | 10 | 10 | 20 | 10 |

So on a scope with a handful of readings M1 does nothing, by design; on a scope with a few dozen it acts only
when the noise is far from 0.10, and sooner when the individual's other scopes say the same. For a true value near
0.10 (between about 0.07 and 0.12) the default is the best grid value and M1 is not expected to move.

Values to hand-check an implementation against (computed from the formulas above; a known-answer test reproduces
them to 1e-6):

| Case | Counts (a, b) | Pool | Result |
|---|---|---|---|
| A | (7, 3) | none | ℓ = -10.039389, -8.338274, -7.521170, -7.079567, -6.768611; P = 0.012353, 0.270777, 0.153255, 0.238342, 0.325273; Ω = 2.693076: no deficiency; mean 0.195934 |
| B | (5, 5) | none | ℓ = -15.235128, -12.039728, -10.298195, -9.162907, -7.803239; P = 0.000424, 0.041378, 0.059027, 0.183695, 0.715476; Ω = 23.167343: deficiency; leader 0.30, candidate 0.20 |
| B, forward | (5, 5) then (9, 9) | - | F = 2.301457 ≥ ln 5: `supported` |
| D | (10, 0) | none | P = 0.257416, 0.599631, 0.084642, 0.046164, 0.012147; Ω = 0.667692: no deficiency |
| E | (2, 1) | (30, 18), (25, 15) | N = 88, w = 0.181818; Λ = -103.066591, -83.166431, -72.929795, -66.770640, -60.734271; π = 0.000301, 0.044829, 0.072079, 0.220878, 0.661913; P = 0.000076, 0.021509, 0.048993, 0.188401, 0.741021; Ω = 45.493094: deficiency; candidate 0.20 |
| E, forward | (2, 1) then (7, 6) | - | F = 2.876821: `supported` |
| F | (0, 0) | as E | P = π; Ω = 21.307023: deficiency with no own reading; a move still needs F ≥ ln 5 from its own readings |
| G | (3, 0) | (60, 2), (40, 1) | w = 0.155340; π = 0.260804, 0.622165, 0.077321, 0.034477, 0.005233; Ω = 0.641264: no deficiency (the pool agrees with the default) |

### 7.8 How a profile reaches a belief, and exactly when the arithmetic is today's

The estimate never reaches a belief. Only a **profile revision** does, and a revision is written only by
`lifecycle.apply` (after the gates of section 12) or by a rollback.

The hook. `_assess` (`beliefs.py:724`) calls `plasticity.profiles(db, epoch)` once. The resolver returns `None`
unless the owner's `mcs_plasticity` is `propose` or `apply` and the mechanism holds a `retain` row; otherwise it
returns a map {(channel, root): (ln(1 - e), ln e)} holding **only scopes whose current revision is not the default
index**, or `None` when that map is empty. `_assess` passes it to `_infer` (:750) and to `_detect` (:807), which
passes it to both of its `_infer` calls (:889, :910). `_infer` uses a scope's pair where the map has one and
`_LOG_HIT`, `_LOG_MISS` (:74-75) otherwise; `_bernoulli` (:317) takes the pair as arguments and performs the same
two multiplications and one addition.

**The belief arithmetic is today's, bit for bit, for an epoch whenever the resolver returns `None`** (`compute`,
`detect_change`, `match_epochs`; `explain` apart from `mcs:profile` rows), that is in each of these states: the
setting off or `shadow`; the mechanism not promoted; promoted with no profile; every profiled scope of the epoch
back at the default index (rolled back or reset); the scope's rows deleted by a forget. In those states `_infer`,
`_detect` and `_legacy` receive the same floats and execute the same operations as the baseline. The unit is the
epoch: one profiled scope can change another scope's alarm through the detector's ranking across scopes
(:919-924) and, in an epoch with confirmed mechanism changes, the mechanism segments' posteriors. Section 13 is
the test matrix.

The claim is about arithmetic, not about the individual's record. After an apply, a rollback or a reset, the
individual is not what it would have been without the episode: the revision rows remain; the executive's question
history differs by the questions closed by model change (7.12) and by any question or decision recorded while the
profile was in force, which stay in `pending` and `decisions` and count in the ask-budget window like any other.
So a later `decide()` can differ from the baseline's although every belief is identical.

Other consequences fixed by the hook:

- `match_epochs` stays on shipped arithmetic in every state: `_candidate` (:998) calls `_assess` with profiles off,
  and `_fresh` and `new_setup_log_likelihood` keep the constants.
- `legacy` is `None` whenever the resolver returned a map: the prototype's 8-state status is computed with the
  constant (:686-687) and must not stand beside profiled beliefs.
- The information display (`instance/information.py:58, 138`) reads the scope's value in force from the result's
  `model` field.
- A result computed with a profile carries `model = {"profiles": [{scope kind, parameter, value, revision}]}`;
  without one the key is absent, so today's results are byte-identical.
- A new read-only `beliefs.reading_probability(db, epoch, channel, root)` returns the exact predictive probability
  of the next corrected reading as a ratio of two evidences (the quantity `imagine._predictive` :203 obtains by
  writing to a sandbox copy), with no write. The benchmark driver and the sentinel use it; a test pins it against
  `imagine._predictive` and, for a scope in one mechanism segment, against r (1 - e) + (1 - r) e with r from
  `_relation_p` (:649).

Cost per belief read (estimates; measured in Wave 4 under a ceiling of +5 % on `compute()` at 200 readings,
2.06 ms, and on `decide`, 1.31 ms, as recorded in ADR-044 and ADR-051):

| State | Added work per `_assess` |
|---|---|
| setting off or `shadow` | one read of the settings row (`_assess` holds no configuration today, so this read is new) |
| `propose`, promoted | that read, the latest improvement-ledger row of the capability, and one indexed read of `mcs_profiles` by epoch digest |
| a profile in force | the same; the tally SQL is unchanged (two floats per profiled scope replace two constants) |

The score table is off the read path (`nsf mcs plasticity`, `lifecycle.step`): one grouped count per epoch, then
five closed-form values per scope. No model, no GPU, no window scan.

### 7.9 The envelope, stated in readings

`registry.ENVELOPE`, pinned. "Readings" are learning readings of the scope's own current segment.

| Constant | Value | Meaning |
|---|---|---|
| prior mass on the value in force | 1/2 | 7.3 |
| pool strength m0 | 16 readings | 7.4 |
| open odds | 4 | a deficiency opens above 4 (7.5); it closes at 1 or below |
| forward odds | 5 | `supported` at 5, `unsupported` at 1/5 (7.6) |
| step | 2 grid indices per revision | 6.4 |
| dwell | 8 readings after any revision of the scope before a new deficiency may open | 7.5 |
| cooldown | 32 readings after a rollback by the sentinel, during which no deficiency may open for the scope | 7.10 |
| second regret rollback | a value rolled back twice by the regret check in one segment is excluded for that segment | 7.10 |
| proposed revisions per scope | at most 3 in any 64 readings (rollbacks are counted and reported, never refused). Every proposal row of the segment counts, the `ended` rows of section 3.3 included, here and in every other limit that counts proposals, so a forget in another scope cannot erase a proposal from a limit; a loss of one of the scope's own readings deletes the scope's proposals with everything else, and the limits count again from nothing (PREREGISTRATION, Correction 47) | budget |
| proposals awaiting the owner | at most 2 per individual at a time; at most 6 shown per individual per 30 days | the owner's attention |
| regret odds | 8 | 7.10 |
| band at a threshold (`registry.BAND`) | 1e-9 nats | a gate statistic within the band of its threshold is decided on the side that moves less (7.5) |
| reversals | at most 1 change of direction between proposed revisions per scope in any 128 readings: a proposed revision that would be the second is refused and the scope is held. A sentinel rollback does not count as the first of a pair | 7.10 |
| retained | 64 readings after apply with no finding | the proposal's last state |
| expiry | a `supported` proposal the owner has not decided in 30 days | - |

The pool strength, the step and the pool's membership are shown at their reference values (variant V1): the
preregistration lists six variants of these three items, one of which is chosen on the selection split and pinned
in part 2, before any confirmation or sealed run. Every other constant is fixed now. The only calendar terms are
the two that concern the owner's time (30 days). In the benchmark one cycle is one
day (EVALUATION_PLAN 4.1). No counter raises plasticity: nothing in the envelope loosens because a deficiency
exists or an error was large.

### 7.10 After apply: the regret check and rollback

For each profile in force the sentinel computes, from the counts stored at apply and the counts now (same
segment; after a confirmed change the new segment counts from zero):

    R_s = [ ℓ_now(default) - ℓ_apply(default) ] - [ ℓ_now(applied) - ℓ_apply(applied) ]

the forward log score of the shipped value against the applied one on the readings since the apply, under the model
the product applies. When **R_s ≥ ln 8 - β** (β = 1e-9, the band of 7.5) the sentinel appends a revision
`rolled_back` carrying the default index: the scope takes the constant path again, the proposal is recorded
`rolled_back` with reason `regret`, and the cooldown starts. (The value in force is always the index of the
scope's latest profile revision, whatever its state: a rollback revision carries the index it returns to, and a
reset carries the default.) The reference is always the shipped default, not the
previous profile, so a chain of accepted steps cannot move the baseline it is compared with. A rollback is never
refused.

**How often a correct move is rolled back.** If the applied value is right, the probability of a rollback is at
most 1/8. The first version of this paragraph said that the bound is nearly reached because "between neighbouring
grid values a reading moves R_s by a few hundredths of a nat". That is false for a disagreeing reading, which moves
R_s by 0.32 to 0.74 nats; only agreeing readings move it by about a tenth of a nat or less (PREREGISTRATION,
Correction 34). So exp(R_s) moves in jumps and passes 8 with some overshoot, and the true probability is somewhat
below 1/8; how far below is a matter of measurement, not of that argument. The second review's simulation found 9
to 10 % of scopes at a true 0.20 or 0.30 rolled back at least once by 300 readings, almost all of them correct
moves. This is the price of a watch that fires on wrong moves; it is stated here because the first version of this
section did not state it and attached an owner-cleared hold to it.

**The rule after a regret rollback**, chosen so that a rolled-back scope never waits for the owner to clear
anything:

1. A sentinel rollback is not a reversal, and no hold follows it.
2. For 32 readings (the cooldown) no deficiency may open for the scope.
3. After the cooldown the two stages apply again as for any scope, with a new naming point: the same value may be
   named again, and it must again reach odds of 5 on readings that arrive after that. In mode `propose` the
   re-application needs the owner's approval like any proposal; it is the ordinary path, not a hold.
4. A value rolled back by the regret check **twice** in one segment is excluded for that segment (7.5).

Arithmetic. A correct move is rolled back once with probability at most 1/8 (about 0.10 measured) and twice with
probability at most 1/64 (0.016). A scope rolled back once is back at the shipped value for the cooldown plus a
new forward test: 32 + 13 = 45 readings at a true 0.30, 32 + 37 = 69 at a true 0.20 (forward counts from 7.7),
plus the owner's approval; averaged over all correct moves that is about 5 to 7 readings at the default per moved
scope. A wrong move is rolled back with probability tending to 1, is re-proposed only if it again wins five to
one on new readings (at most 1/5 if the value in force is right), and after a second rollback is excluded; so one
value is applied at most twice per segment.

**Reversals** concern proposed revisions only. A proposed revision whose direction is opposite to the scope's
previous proposed revision is a reversal; one that would be the scope's second reversal within 128 readings is
refused by `change_allowed`, and the sentinel inserts a hold on the scope, which only the owner clears. That hold
now marks real back-and-forth between proposals, which the simulation did not produce.

### 7.11 What changes for the owner when a profile is applied

Because beliefs are computed on read, an applied revision changes the scope's beliefs over its whole history from
the next read on. That is stated to the owner, not hidden.

**Numbers the owner has already seen that can change:**

1. `p_inverted` of that camera root or partner. Its distance from 0.5 shrinks when e rises and grows when e
   falls; in an epoch without confirmed mechanism changes its side cannot change.
2. Whether that belief is shown as settled. Identifiability needs |p - 0.5| ≥ 0.37 (`beliefs.py:60, 655`), which
   takes a net 1 agreeing reading at 0.05 or 0.10, 2 at 0.15 or 0.20, and 3 at 0.30. A belief shown as settled can
   become "ambiguous (too few)", or the reverse.
3. The executive's next decision. Its rules read identifiability (`executive.py:190-205`), so the next recorded
   decision can turn from "act" to a question, which then counts in the ask budget. The apply itself opens none.
4. The change alarm of any scope in the epoch (llr, suspected, since, ambiguous): the detector scores every
   candidate with the per-scope terms and ranks across scopes (`beliefs.py:889, 910, 919-924`).
5. In an epoch with confirmed mechanism changes, the mechanism segments' posteriors.
6. The information display's expected gains, and `legacy`, which becomes `None`.

**Not changed:** the evidence, the counts, recorded decisions and `belief_revisions` rows (an audit, never
rewritten), other epochs' beliefs, anything on the web side.

**Where it is shown:** the proposal is shown with a preview, computed when it is shown and never stored
(PREREGISTRATION, Correction 46: an earlier version said the proposal "carries" it; stored, it would hold other
scopes' factors and outlive their forgets) (`beliefs.preview(db, epoch, terms)`: a read-only recomputation with the
candidate's terms, returning each affected factor's `p_inverted` and settled state before and after, the alarm
before and after, and the decision the executive would record); the apply always writes a `belief_revisions` row
with cause `mcs:profile:r<N>` (`record_revision` :1313 gains `always=True`), so `explain()` shows a model change
between an old answer and today's; `compute()` carries `model`; `nsf mcs history` lists revisions. What the
owner approves is the change of value (scope, parameter, from, to). The preview is recomputed at the approve
step and shown with its result; it decides nothing. The apply-time checks (PREREGISTRATION 1, item 7) decide.

**How it is undone:** `nsf mcs rollback` appends a revision carrying the earlier index. It names the profile
by its scope and parameter, not by a proposal's id, because the proposal's row can be gone while the profile is
in force (PREREGISTRATION, Correction 46). Nothing derived is
stored, so `compute()` after apply and rollback equals `compute()` before apply, bit for bit apart from
`state_version` (test). Setting `mcs_plasticity` to `off` or `shadow` appends a `reset` revision for every profile
in force in the same transaction, so "off" is a real rollback and turning it on again starts from the default. So
does the owner's revert of the mechanism. A rollback or reset that would raise an alarm says so in its result
(`alarm_after`).

### 7.12 Two product faults found by the review, and their repair

1. **`executive.py:273` tells the owner that evidence resolved a question when no evidence arrived.** `_decide`
   closes every open question whose (kind, scope) is no longer what the policy wants with "resolved by evidence:
   the executive now recommends ..." (:266-275), whatever removed the premise. Repair: every profile transition
   (apply, rollback, reset) calls a new `executive.close_superseded(db, epoch, now, cause)` in its own transaction.
   It is the loop of :268-275 with the resolution "closed by model change: noise profile revision <N> <applied |
   rolled back | reset> (reversible)". The text holds no scope name. The prefix joins `_SYSTEM_RESOLUTIONS` (:48),
   so `_answered` (:71-74) and the history view (:409) treat it as a system closure, not as the owner's answer.
2. **`executive.py:485-486` refuses the owner's answer after an alarm is dropped silently.** `_record_answer`
   raises "names no change ... and none is suspected now" for a change question without a since-marker once the
   detector no longer suspects that scope. Repair: `lifecycle.apply` refuses (reason `open_question`) while the
   epoch has any open `ask`, `test_reference` or `calibrate` question, and re-checks this at apply time, not only
   when the proposal was drafted; so an apply can never invalidate a pending answer. A rollback or reset cannot
   wait (it is a safety action or part of a forget); it closes the questions it supersedes by repair 1 first, and
   the owner's later answer meets the existing "already resolved" conflict (:541) quoting that resolution. The
   message at :486 also names the cause when a profile revision of the epoch is newer than the question; a test
   shows that path is not reachable through `lifecycle`.

### 7.13 What would falsify M1

Preregistered (PREREGISTRATION 2-5): not better at predicting later readings than each of the unchanged system,
the best single global value, a per-scope plug-in estimate under the same envelope, the same rule fed another
scope's counts, and the plug-in with no envelope when that plug-in is itself safe on the outcome conditions; or
more false alarms, slower detection or recovery, more owner questions or more confidently wrong beliefs than the
unchanged system beyond fixed margins; or harm in sparse worlds, in worlds where the shipped model is right, or
across the families that break the model; or reversals beyond the limit. A loss to the unchanged system is harm;
a loss to any other comparator means the simpler arm wins and M1 is unsupported.

### 7.14 What the owner is told about a scope without enough readings

The first version of this design gave sparse use safety and nothing the owner could see: `nsf mcs plasticity`
listed counts, an estimate and odds. Wherever a scope's value is shown to the owner (`nsf mcs plasticity`, `nsf
mcs status`, the owner scope of the status record; the console view when it exists), each scope carries one plain
sentence, chosen by its state. **The wording is proposed here and is to be confirmed by the owner.**

| State of the scope | Sentence |
|---|---|
| No profile in force, fewer than 20 readings in its segment | "Not enough readings yet to tune this one: NeuroSciFi uses its standard setting until it has seen more. (12 readings so far; a change is rarely suggested before about 20, and often needs a few hundred.)" |
| No profile in force, a deficiency open and its forward test running | "NeuroSciFi is checking whether a different setting would fit this one better. It keeps the standard setting until this one's own readings say so." |
| No profile in force, otherwise | "The standard setting fits this one so far." |
| Every scope of the individual in the first state (said once, above the list) | "No source has enough readings yet to tune. NeuroSciFi is using its standard settings everywhere." |

The numbers in the first sentence come from the table of 7.7: about 20 readings is the fastest expected first move
with no pool (a true reading error of 0.35), and 260 to 350 the slowest (0.05 and 0.15); the count shown is the
scope's own. Those are expectations; the fewest readings with which any change can be supported at all is 12 from
the standard setting with no pool, and 6 with one (7.7). "About 20" has no measured figure behind it, and a
candidate named from the pool can be proposed after a few of the scope's own readings; the figure is measured on
development worlds after the mechanism's commit, and the sentence is corrected to it, before the owner is asked to
confirm the wording (PREREGISTRATION, Correction 45). The sentences are fixed text with one number; they name no
scope other than the one they stand beside, and they are shown in the owner scope only.

## 8. M2: change sensitivity (later, separate, not designed beyond its measure)

The first draft mapped a per-scope change rate to a per-scope alarm threshold as if the scope owned the detector's
window. It does not. `_detect` takes one window of the epoch's latest 64 learning readings across every scope
(`beliefs.py:863`), tries every scope's candidate change points, subtracts ln(tried) counted across all scopes
(:919), ranks the scopes by gain (:921) and compares only the top one with `CHANGE_THRESHOLD` (:924). A scope in an
epoch of six streams holds about ten of the 64 readings.

M2 is therefore specified only this far:

- **Subject:** how readily the owner is asked about a change of one scope. Never the belief: a scope still
  relearns only on the owner's confirmation.
- **Form:** a per-scope term entering the detector's ranking before the comparison at :924, with the scope's share
  of the window in its prior. Its grid, bounds and envelope are not chosen yet, and it is not in the registry.
- **Primary measure: alarm quality.** Restricted-mean detection delay after a true change, at equal or fewer false
  alarms per 1,000 change-free readings and equal or fewer owner questions, against the unchanged detector and
  against the best single global threshold. In the product the outcomes are the owner's answers (`change.alarm`);
  in the benchmark, generator truth.
- **Order:** designed and preregistered on its own, after M1's result, with M1's selected values held fixed.

## 9. Complementary learning

**Evidence is never re-injected.** A belief is a function of counts in which each sample counts once
(`beliefs._LEARNING` :88); a re-presented reading is a new sample and would count twice, which is the defect the
copy rules exist to prevent. The journal's arithmetic does not distinguish a simulated reading from an observed
one, so anything written there is evidence. Web confidence is updated once per independent group, and reading the
same page again is not a new group. The control is the import and SQL test of section 2, not a convention.

**Retention is measured.** In the benchmark: a task-by-time matrix from generator truth, and from it average
accuracy, backward and forward transfer, forgetting and recovery (`acceptance/mcs/stats.py` has the measures).
In the product: `competence.retention(a, b)` compares the same strata between two periods on external outcomes.
For core beliefs under the shipped model retention is exact by construction (consolidation is lossless).

**Rehearsal is re-testing.** A re-test produces a new observation with its own provenance: a refresh that fetches
pages again through the existing admission and allowance (`recheck.submit`, the owner's `idle_recheck`), or a
reference reading the executive already asks for. MCS adds no path. A prioritised re-test scheduler is **not
built**: fourteen re-check orders showed "no evidence" and a plain rotation of the same allowance is the strongest
schedule measured (ADR-060). Its precondition is measured first, on held-out worlds: the rank correlation between
the predicted and the realised gain of a re-test. If it is not above zero the prioritised arm is reported "not
run: precondition failed". Propensity logging of re-test choices is deferred until that test passes (section 18).

**Consolidation proposals** end in the existing owner acceptance (`knowledge.decide`); MCS writes no knowledge
row. They are a later proposal kind, not part of Waves 0 to 4.

## 10. Epistemic integrity: a three-state source relation that ships off

For two supporting pages of one statement, `independence.relation(a, b)` is `dependent`, `independent` or
`unresolved`. **Built in shadow and reviewed (lane 2-B, 2026-11-30); the built relation never returns
`independent`, and this section now says why.**

- `dependent`: a positive signal joins the two pages within the task they were read in. The signals: the same
  host or site name (a registry's short name included), a near-identical sentence or document, a named origin
  or credit, a link to or a name of another page read with it (a web address in a page's text counts as a
  link), a chain of such citations, records of one project on several registries, an echo of an own answer.
- `independent`: only on positive evidence. Two kinds were designed and neither is available in the product
  (below).
- `unresolved`: everything else: different classes of one task, marks from different readings, a missing or
  damaged mark, a page not read whole, a timeout, an unreadable date.

Publication order gives the direction of a possible dependence and never confirms independence.

**`independent` cannot occur in the product.** An earlier version of this section named two confirmations: each
page a direct authoritative record of a different authority, and the owner's declaration that two publishers are
independent.

- **The owner's declaration is not built.** Nothing in the product stores or passes one; an earlier text
  (ADR-088, decision 1) said it "exists today", which was false. `declared` is out of the code.
- **Distinct authoritative records do not confirm independence.** Records of one project across registries are
  that project's own publications: they are no evidence of independence (a ruling made at the lane's review),
  and the built relation joins them as `dependent`.
- No other positive evidence of independence exists in what the product holds. This is what ADR-066 expected.

So the relation has two states in practice, and `count` keeps the requirement's rule (k groups that are pairwise
`independent`) only for evidence that a later, reviewed change may add.

**The mark.** No new table. The relation is computed when a task's claims are stamped, with every document of
the task in hand: dependence classes are built by joining every pair that a dependent signal links (joining is
transitive, which can only add dependence; registry names are aliased). What is stored in each claim's `flags`
is a closed set of numbers and booleans: `v` (the mark's version), `stamping` (one random number per stamping),
`class` (a random label per dependence class, with no order and no count), `complete`, `echo`. **No name, host,
address, key or digest of one** (the reasoning of section 3.2 about digests applies). `assess` decides from two
marks alone: different stampings, or a missing or damaged mark, give `unresolved`; the same class, or an echo,
gives `dependent`; anything else gives `unresolved`.

The first built mark kept names, hosts and addresses. A review found, as a high finding, that they survived
`forget_partner` and `forget_source` and came back through a restore: the root scrub rewrites a claim's text,
title and key, never its flags. The mark above replaced it, so a forget has nothing of the mark to reach. A
claim loaded while the setting is `groups` has the mark dropped, and the evidence view never shows it. An
earlier version of this section said both that the relation is "stamped into each claim's flags" and that in
shadow "nothing else changes"; the stamp is the one thing shadow writes, and it holds nothing of a source.

`WebConfig.independence_relation` is a web setting (section 15):

- `groups` (default): today's code path, shown identical by a comparison script with an injected regression,
  as `scripts/compare_source_derivation.py` does. Nothing of the relation runs.
- `shadow`: the relation is computed and the task summary records which admissions the strict check would have
  held (`shadow_would_hold`: the key, the knowledge id, a reason from a closed list, one plain sentence). The
  other direction, `shadow_would_admit`, is always empty by construction: the strict check only adds a condition
  to an admission and never removes one. The acceptance harnesses stamp only when asked (`relation=True`).
- `tri_state`: a requirement of k independent groups is met only by k groups that are pairwise `independent`.
  A damaged stored value reads as `groups`. Inside `tri_state` every failure is closed.

Other choices, as built: k is the largest of the verdict's `min_groups`, `auto_provisional_min_sources` and,
for the supersession rule, `supersession_min_sources`. The strict check applies to the admission bar and, in
`tri_state`, to making a stale item current again (it is kept stale with a visible reason). The budget is a
count of pairs, with no clock (reason word "budget"). Every shadow entry carries a reason from the closed list
`no_evidence`, `not_checked`, `budget`, `error`, `not_supported`.

**Production admission cannot use it.** `state._validate` refuses `tri_state` while `independence.REVIEWED` is
False; that constant changes only by a commit naming the independent review and the owner's decision.

**What `tri_state` would do is therefore known by construction, and it is not a three-state rule.** Since
nothing is `independent`, it would hold every admission that rests on corroboration alone, and admit those an
authority backs: the strict check is met whenever the authority basis alone would admit, and adding an agreeing
source never turns an admission into a hold (verified on 1,076 random cases). In shadow on the source worlds,
695 of 695 admissions would be held; through the real orchestrator, 9 of 15 (the other 6 rest on a registry's
own record).

**The track is re-scoped.** The design was to measure both directions (false support admitted, true support
lost) at one operating point chosen on development data, with a look under section 16; the expectation written
before any code was that the record gives no signal that separates an honest second source from a reworded copy
(ADR-066), and that the likely verdict was "unsupported". The built relation shows more than that: the rule
under test cannot confirm independence at all, so the loss of true support is every admission that rests on
corroboration, and no margin of a preregistration could be met. A look would spend a level to learn what the
code already shows. So the track is withdrawn before its preregistration, with no look and no verdict
(PREREGISTRATION, Correction 44). "Unsupported" is not said of it: a verdict word belongs to a registered rule
applied at a look, and there was neither. No level is spent, and the level named for this track is not given to
another. What is left to measure is descriptive and needs no sealed set: how many true copies the dependence
classes join, and how many honest pairs they join wrongly, on public development source worlds only; it is
labelled development, states no verdict, and counts toward no claim. The relation's code was built, and its
behaviour measured, before any preregistration of the track; that departure from the registration is disclosed
in Correction 44, and any later preregistration of a track on the relation must state it, with every figure
seen. The track may be reopened only if a source of positive evidence is built and stored (an owner's
declaration, for instance), under its own preregistration.

## 11. Homeostasis

**Change limits** are the envelope of section 7.9, enforced by `homeostasis.change_allowed` and re-checked by
`lifecycle.apply`.

**The sentinel** (`sentinel.check` reads; `sentinel.enforce` may only insert a hold or append a `rolled_back`
revision):

| Check | Fixed threshold | Action | Wave |
|---|---|---|---|
| regret of an applied profile (7.10) | odds 8 for the default on readings since apply | roll that profile back; cooldown of 32 readings; no hold. A second rollback of the same value in the segment excludes it | 4 |
| reversals | a second change of direction between proposed revisions attempted within 128 readings (a sentinel rollback is not the first of a pair) | the revision is refused; hold on the scope | 4 |
| change rate | revisions above the budget in any window (a defect, since apply enforces it) | hold on all applies | 4 |
| registry integrity | sha256 of `PARAMETERS`, `ENVELOPE` differs from the pin compiled into `sentinel.py` | hold on everything | 4 |
| calibration drift of a ledger family | last 50 settled outcomes against the previous 200: Brier worse by 0.05 with the interval excluding 0 | hold on all applies | 5 |

Why the learner cannot alter it: `sentinel.py` imports nothing of the learner, and the learner modules may not
import it or name `mcs_holds`; its thresholds are a frozen record pinned by `tests/mcs/test_sentinel_pin.py`, and
no setting, table or proposal holds one; a hold is cleared once and only by the owner's `nsf mcs resume`;
`mcs_profiles` is append-only while the scope lives, so a rollback cannot be erased.

When it runs. In Wave 4: inside every `lifecycle.step` and after every apply. That is enough before promotion,
because no profile can be applied on an owner's individual until the mechanism holds a `retain` row. From Wave 5,
and only if a mechanism is promoted: as a registered **maintenance** activity `mcs.sentinel` on the existing
nightly unit (`background.UNITS`, `neuroscifi-checkpoint.timer`), so it keeps running while quiet is on. An applied
profile stays applied under quiet, so its watch must too.

**Admission of background work** (`homeostasis.admit`, built in Wave 5 with the first background activity; none
exists before). Checks in order, first refusal returned: the owner's MCS setting for the activity; no uncleared
hold; `background.allowed(db, "mcs.session")` (quiet, `background.py:217`); `resources.policy.background_gate`
(voice session, critical memory, forecast hold); memory level `ok` (MCS also yields at `elevated`);
`store.write_allowed`; the day's MCS budget. An exception in any check refuses: optional work fails closed.
Pressure can only reduce or suspend MCS work; no check lowers a margin, a threshold or a minimum. Until Wave 5 the
only MCS work on an owner's individual is what the owner starts by hand (`nsf mcs session --once`, `nsf mcs
plasticity`), which is owner activity and checks holds, write regulation and its own budget.

## 12. The lifecycle

### 12.1 Two levels

| Level | What moves | Decided by | Record |
|---|---|---|---|
| Mechanism | whether M1 may be used at all on this individual | a look under the preregistered rule, then a replication look, then the owner's `nsf mcs promote` and the owner's setting | improvement-ledger row (capability `mcs.plasticity.reading_error`, level 2) |
| Scope | one revision of one parameter of one scope | the score gap, the forward test, the owner's approval, the apply-time checks | `mcs_deficiencies`, `mcs_proposals`, `mcs_profiles` |

### 12.2 States of a proposal

| From | To | By | Condition |
|---|---|---|---|
| (an open score-gap deficiency) | `drafted` | system | `lifecycle.draft`: refused on an individual whose expired readings are not kept (where M1 names no candidate either, and open proposals are ended when that becomes true; section 3.3; PREREGISTRATION, Correction 47), for an unregistered or `display` parameter, an unpromoted mechanism, a held scope, or while the scope has a non-terminal proposal |
| `drafted` | `experimenting` | system | the candidate and the naming counts are stored; the forward test starts |
| `experimenting` | `supported` / `unsupported` / `inconclusive` | system | section 7.6: the stored forward score plus the stretch since the last counted pass; nothing is counted and no outcome issued while the scope is suspected of a change or has an open question |
| `supported` | `approved` | owner (`nsf mcs approve ID`); in mode `apply` (Wave 5 on) the system, citing the owner's logged setting change | - |
| `supported` | `rejected` | owner (`nsf mcs reject ID --reason CODE`) | - |
| `supported` | `expired` | system | 30 days without a decision |
| `approved` | `applied` | system | `lifecycle.apply`, one transaction: mechanism still promoted; no hold; projection repeated; `change_allowed`; **no open question in the epoch**; the forward score recomputed on the live counts and still at least ln 5; then the profile revision, the `belief_revisions` row and `close_superseded` |
| `approved` | `experimenting` | system | the forward score has fallen below ln 5 by apply time: the approval is not used |
| `applied` | `retained` | system | 64 readings after apply with no finding |
| `applied` | `rolled_back` | sentinel (reason `regret`: cooldown, then the scope may be proposed again; never a hold), or owner (`nsf mcs rollback`, naming the scope: that value is excluded for the segment). Both roll the profile back from its scope and parameter, since the proposal's row may be gone | - |
| any non-terminal | `withdrawn` | owner (`nsf mcs cancel ID`); system (deficiency closed, segment ended, mechanism reverted, setting off) | an applied proposal is rolled back first, and the database enforces the order: an applied proposal may become `withdrawn` or `rolled_back` only after a `rolled_back` or `reset` profile revision of that scope and parameter exists |
| any | (row deleted) | forget | section 3.3: every row of a scope whose reading is forgotten |
| any non-terminal | `ended` | forget or unkept expiry of a learning reading of the epoch, whatever the scope (`lineage`, in the forget's transaction) | section 3.3: the forward state is deleted; the row stays as terminal, excludes its index for the segment unless it had reached `supported`, and counts toward the limits. A `supported` proposal that was waiting for the owner therefore ends and is tested again, and the owner's view says so |

A transition is a compare-and-set on `state` inside one `store.write` transaction; repeating it changes nothing.
"No change is justified" is the ordinary end of most proposals and is shown as a result, not as a failure.

The directive's thirteen steps: experience and prediction are the ledger; diagnosis and attribution are the score
gap; proposal is `drafted`; simulation is the preview of section 7.11 (a recomputation under the candidate, shown
to the owner; it decides nothing); experimentation is the forward test; consolidation evaluation and homeostatic
validation are the look's gating conditions for the mechanism, and for the scope the apply-time checks;
independent decision is the outcome; authorization is `approved`; versioning is `applied`; longitudinal assessment
is the regret check.

### 12.3 Nothing self-approves

- `experimenting` to `supported` needs readings that arrived after the candidate was named.
- `supported` to `approved` is the owner's command. Mode `apply` is not accepted by the settings validator before
  Wave 5 closes.
- A look, a verdict or a promotion never changes a setting.
- A hold is cleared only by the owner.
- The module that proposes (`plasticity`) cannot write a profile; the module that writes one (`lifecycle.apply`)
  recomputes the projection and the score itself.

### 12.4 Promotion needs a linked result line whose verdict is "supported"

There is one implementation of a look's verdict: `acceptance/mcs/rule.py`. The product does not import it. The
product checks its output. `lifecycle.promote(db, capability, ledger_path, result, now)`, reached only through the
owner's `nsf mcs promote --ledger PATH --result DIGEST`, writes a `retain` row through `strategies.record` only
when all of these hold (each failure is a fixed sentence, because the improvement ledger is permanent and takes no
free text):

1. The line of the look ledger (section 16.2) with that digest is unaltered and is a result line whose `verdict`
   is exactly `"supported"`, whose `mechanism` is the mechanism's registered name ("M1" for the capability
   `mcs.plasticity.reading_error`: `contracts.PLASTICITY_MECHANISM` beside `PLASTICITY_CAPABILITY`) and whose
   `mode` is `propose`. The improvement-ledger row is written under the capability (PREREGISTRATION, Correction 40).
2. The open line it names, and that line's completing and `valid` lines, exist in the same file, are unaltered,
   and precede it.
3. A second result line exists whose `replicates` is that look's open line and whose verdict is `"supported"`
   (the replication look, section 16.6; a replication that does not confirm reads `"not_replicated"`, and one
   whose controls failed reads `"void"`; neither promotes).
4. No later result line for the capability is `"harmful"`.
5. The result line's `pins.product_sha256` equals the sha256 of the installed files it lists: the result is about
   the code that is installed. The pinned product files are every module of `src/neuroscifi/mcs/` that the
   mechanism imports, `mcs/contracts.py` among them, and `instance/beliefs.py`; `final.PRODUCT_FILES` is that list.
   By this design it is `mcs/contracts.py`, `mcs/registry.py`, `mcs/plasticity.py`, `mcs/lifecycle.py`,
   `mcs/homeostasis.py` and `mcs/sentinel.py` (the last three are not built yet), with `instance/beliefs.py`. Since
   M1's readers were built, `plasticity.py` also imports `mcs/lineage.py` and takes its counts from
   `instance/beliefs.py`, so the list is now derived, not written (PREREGISTRATION, Correction 45): the pinned
   product files are the union of (a) every `neuroscifi` module in `sys.modules` after `import
   neuroscifi.mcs.plasticity` in a fresh interpreter, and (b) every module under `src/neuroscifi/` outside
   `acceptance/` that the M1 arm reported importing at the rehearsal at the freeze. Part (a) is 18 files today:
   M1's own four; `mcs/lineage.py`, `instance/beliefs.py`, `instance/schema.py`, `instance/store.py`,
   `instance/errors.py`, `lab/source_groups.py` and `lab/core.py`, which M1's path runs or reads; three package
   files; and four modules imported at module level that are not on M1's path. Part (b) brings in a module imported
   lazily on M1's real path and the files that write M1's input data (`instance/evidence.py`, `governance.py`,
   `executive.py`), once an M1 arm imports them. Both are derived in isolated mode (`python -I -B -S -X
   pycache_prefix=<a fresh directory>`, an environment of exactly six fixed variables, the tree taken from the
   freeze commit with `git archive`, and no `.pth` file processed: PREREGISTRATION, Correction 46, which corrected
   Correction 45's words, since without `-S` the editable install's `.pth` file loaded the working tree), as every
   arm runs at a look. The freeze records the Python version and platform beside numpy, and a look at another
   Python minor version is refused. `seal open` and the look also refuse a platform other than the rehearsal's. The
   platform is compared as one string: operating system, architecture, C library and its version, and the CPU
   features numpy was built for and uses. A look on another computer with the same string is allowed; with another
   string, the rehearsal is run again there first (PREREGISTRATION, Correction 47). The list is recorded in the
   rehearsal's output and pinned by the open line; at a second look or a replication the list derived again must
   equal the first, file for file and hash for hash. Promotion needs every pinned file to hash as at the look: a
   change to any of them after a look means a new look before promotion. Once a first look has been opened, no
   pinned file is edited. An earlier version of this item listed the files without `mcs/contracts.py`, which
   `plasticity.py` and `registry.py` import, so a change to it would not have been pinned (PREREGISTRATION,
   Correction 39).

It does not reuse `strategies._final_run`: that check accepts a line recording `"not_worse": true`
(`strategies.py:263`), which is weaker than "supported", and resolves the ledger relative to the source tree
(:230-234), which does not exist in an installed wheel. The path is therefore an argument the owner gives.

`plasticity.active(db, capability)` is true only when the latest ledger row is `retain` **and** the owner's
`mcs_plasticity` is `propose` or `apply`. The owner's `nsf mcs revert CAPABILITY --reason CODE` appends a `revert`
row and resets every profile of the capability in the same transaction; a restore carries the revert
(`checkpoints._live_reverts` :390) and repeats the resets in the copy.

## 13. "No profile applied = today's arithmetic, bit for bit": the test matrix

The claim of section 7.8 is about belief arithmetic, and it is proven by one parametrised test
(`tests/mcs/test_identity.py`) and four existing gates, not by the legacy-parity tests alone (which run with MCS
off and never meet the hook). What an episode leaves behind outside the arithmetic (7.8, last paragraph) is
asserted separately, state by state, in the last column below.

States (each built in a temporary individual from the same staged evidence):

| # | State |
|---|---|
| S1 | MCS code present, every setting off |
| S2 | `mcs_observe` on (ledger rows written). With it on, every product table other than the two MCS tables, and every output, equal the setting-off run, except that a forget's or a sweep's effects (and their `deletion_log` rows) gain `mcs_removed` when MCS rows go, a sweep's result gains `mcs_retained` when retention changed something, and meta gains `mcs_lineage` (the exact statement was added after Wave 1 was built; PREREGISTRATION, Correction 44) |
| S3 | `mcs_plasticity = shadow` |
| S4 | `propose`, mechanism not promoted |
| S5 | `propose`, promoted, no profile row |
| S6 | a profile applied, then rolled back by the owner (a row exists; the value is the default index) |
| S7 | a profile applied, then reset by the sentinel |
| S8 | a profile applied, then the scope's rows deleted by a forget of one reading |
| S9 | a profile applied, then `mcs_plasticity` set to `off` |

Compared in every state against **the pinned baseline commit's own code, read from git** (as
`scripts/compare_source_derivation.py` does), on a corpus of the seven acceptance scenarios and fifty development
draws that include confirmed scope and mechanism changes, a linked epoch, consolidated readings and copied samples:

| Surface | Compared | Excluded |
|---|---|---|
| `beliefs.compute` | the whole result, as canonical JSON bytes | `state_version` (an apply and a rollback each bump it); `model` must be absent |
| `beliefs.explain` | the whole result | `state_version`; revision rows with cause `mcs:profile:*` |
| `executive.decide` (`record=False` and `record=True`) | decision, scope, reason, question, the information display | `state_version`. In S6 to S9 this is compared only where the episode recorded no question or decision and closed none; where it did, the test asserts that the difference in `pending` and `decisions` is exactly those rows |
| `beliefs.detect_change` | every field, llr as float bits | - |
| `beliefs.match_epochs` | every field | - |
| belief snapshots | `compute()` JSON of the corpus, stored at the baseline commit in `tests/data/mcs_identity/`, byte-compared | `state_version` |

Plus, in S1 to S5, the gates that already exist, with the figures of [BASELINE.md](BASELINE.md): the offline
research digest (`scripts/bench_wave1.py offline`, regimes `defaults` and `all_off`), `scripts/reproduce.py` (8 of
8), `scripts/guard_differential.py compare` (0 different), `nsf acceptance --all`.

Each comparison is shown able to fail: a mutation that perturbs one profiled log term by one unit in the last
place in S6 must produce a difference, and a mutation that makes the resolver return an empty map instead of
`None` must change nothing (so both representations of "no profile" are covered). The brute-force enumeration
test (`tests/instance/test_scope_learning.py::test_segmented_inference_equals_brute_force_enumeration`) gains a
variant with per-scope reading errors, so the profiled path is checked against direct enumeration of the hidden
bits, not against itself.

## 14. Migrations, the pre-migration checkpoint, and what rollback means

- Two forward-only migrations: 22 (Wave 1: `mcs_predictions`, `mcs_refs`; built) and 23 (Wave 4: the other five
  tables and the setting `mcs_plasticity`; built, under review). Version 23 also
  repairs the shape checks of the two Wave 1 tables, with three added triggers (section 3.1).
  Each is one transaction, `CREATE ... IF NOT EXISTS`, appended last. Migrations run on open whatever the settings
  are (`store.py:764`, `schema.migrate` :1083).
- **Versions 24 to 26 (added 2026-12-02; each is described in full in
  [MIGRATIONS.md](../operations/MIGRATIONS.md)). The current version is 26.** Version 24 records who wrote each
  profile revision and the owner's reject reasons, and lets a deficiency stand with no candidate left. Version 25
  adds a proposal's paused bit and a hold lookup that does not scan cleared holds. Version 26 adds, as triggers
  only: a proposal's basis may hold `due` (supported or unsupported) and `due_f` (F at the pass where it first
  crossed a bound), both or neither, only while experimenting, unchanged until the move that writes that same
  outcome removes them; a deficiency may close `applied`, only while a proposal resting on it holds the profile in
  force by its `applied` revision; an INSERT OR REPLACE over an existing rowid is refused on every MCS table; a
  prediction's JSON refuses a duplicate key and the integer -0. No row is rewritten; the safety copy is taken
  before it as before 22 to 25; software of schema 25 refuses a version-26 file.
- **Pre-migration checkpoint: a short-lived safety net, not the way back.** Before the first MCS migration,
  `store.open_existing` (:756) takes a checkpoint of the file as it is (schema 21) through `checkpoints.create`
  (:83), into the individual's usual checkpoint folder (`checkpoints.default_dir` :67), registered like any other.
  - **It does not last.** It is an ordinary checkpoint, so the first sweep that expires anything, or any forget,
    marks it stale, and the nightly rebuild then deletes it: a stale archive must go, or a forget would not
    hold. Otherwise the ordinary pruning (the newest 7 are kept) removes it within about a week. An independent
    review of the schema lane showed this by running it; an earlier version of this section presented the
    checkpoint as the way back.
  - **For whom.** For every existing individual that holds anything of the owner's, not only one with evidence.
  - **Before version 23 too.** A file older than 22 gets the copy at version 21 and then both migrations. The
    software takes the same pre-migration copy before applying version 23 to a file at version 22. A
    checkpoint's in-progress marker is removed only after the COMMIT that registers it, so a kill never leaves
    an unmarked, unregistered copy of the individual. (The first
    draft of this item left that step without a copy, on the condition that no build stopping at 22 is
    released; the independent critic rejected the condition: one rule, whatever is released.)
  - **When it cannot be taken** (no room, a folder that cannot be written, a failed write) the migration does
    not run, and the command stops with one plain sentence naming both ways forward: make room, or repeat the
    command with `NSF_MIGRATE_WITHOUT_CHECKPOINT=1`, which migrates without the safety net.
  - **One process at a time.** The whole step (check the version, take the checkpoint, migrate) is exclusive
    across processes, so two commands that open the same file at once cannot both migrate it, or migrate it
    between another's check and its checkpoint.
- **The lasting way back is the owner's own copy**, taken at step 1 of the upgrade procedure of
  `docs/operations/MIGRATIONS.md` (section 2): the individual's file and its sidecar, copied with the services
  stopped to a folder only the owner can read. That copy holds whatever is forgotten later, since no later
  forget reaches it; so going back to it means repeating every forget made since, and the copy must be deleted
  when it is no longer needed.
- **The rollback sentence, as it is true.** With every MCS setting off, the individual computes what the same
  software computes without MCS. A file that an MCS build has opened cannot be opened by an earlier build
  ("Instance schema 23 is newer than this software"; a build at schema 22 refuses a version-23 file in the same
  words, as a build at 21 refuses a version-22 file), and an archive restored by an MCS
  build is migrated as it is restored (`checkpoints._replay` :480). Going back to an earlier build therefore means
  installing it and putting back the owner's own copy of the file from before the upgrade; or, only while the
  checkpoint taken before the first MCS migration still exists, unpacking that checkpoint's archive with the
  earlier build (`nsf archive unpack`; `nsf checkpoint restore` cannot do it, for the two reasons just given). What
  was recorded after the copy or the checkpoint is not in it, and what was forgotten since is in it again until the
  forgets are repeated (`docs/operations/MIGRATIONS.md`, section 2, Rollback). This is the house practice for all
  21 earlier migrations; it is said here because the first draft said "exactly as before" without the condition.

## 15. Settings, commands, status

The two MCS settings, `mcs_observe` and `mcs_plasticity`, are `InstanceConfig` fields: set only by the owner's
CLI through `store.set_config`, validated in `_SETTABLE`, logged, read as the harmless value when damaged, and
listed in `checkpoints.CARRIED_SETTINGS`. The third setting in the table is not one of them: an earlier version
of this section called `independence_relation` an `InstanceConfig` field, and it is a `WebConfig` field, set
through `webcortex/state.set_config`, validated in `state._validate` and carried in the "webcortex" settings
row. Nothing in `nsf setup` turns any of the three on.

| Setting | Values (default first) | Effect | Wave |
|---|---|---|---|
| `mcs_observe` | False, True | emission of `change.alarm` and `epoch.match` rows. Off: no MCS row is written; the read-only commands still compute from existing tables | 1 |
| `mcs_plasticity` | "off", "shadow", "propose" ("apply" is refused; it was to be accepted from Wave 5) | "shadow": the score table and what would be proposed, nothing drafted. "propose": proposals wait for the owner. Nothing is drafted or applied until the mechanism holds a `retain` row. A damaged value reads as "off". Whatever the setting, M1 names no candidate and drafts no proposal on an individual whose expired readings are not kept, and `nsf mcs status` says so (section 3.3; a requirement on the lifecycle, which is not built). **This version has no command that sets it**: the setting exists with migration 23 and stays "off"; `nsf mcs mode off`, `shadow` or `propose` will set it, with the lifecycle (lane 4-C; the command's name is proposed here) | 4 |
| `WebConfig.independence_relation` | "groups", "shadow" ("tri_state" refused while not reviewed) | section 10 | 2 |

| Wave | Command | Function |
|---|---|---|
| 1 | `nsf mcs status` | settings, counts, what is missing, and what does not exist in this wave (holds, deficiencies, proposals, profiles), stated as absent, not shown as empty structures. From Wave 4 it also says, in plain words, when M1 does not adapt on this individual because expired readings are not kept, and why |
| 1 | `nsf mcs observe on`, `nsf mcs observe off` | sets `mcs_observe` (no command was named for it before; it is the only `set_config` call in `neuroscifi.mcs`) |
| 1 | `nsf mcs predictions [--family F]`, `nsf mcs competencies [--as-of T]`, `nsf mcs inspect ID` | settled predictions with scores, intervals and outcome sources; the registry; any MCS record |
| 4 | `nsf mcs plasticity [--epoch E]` | per scope: the plain sentence of 7.14 first, then counts, estimate, odds, the value in force |
| 4 | `nsf mcs deficiencies`, `nsf mcs proposals`, `nsf mcs history` | the stored records, each with its preview |
| 4 | `nsf mcs session --once` | one bounded pass of `lifecycle.step` now (the directive's "evaluate") |
| 4 | `nsf mcs approve ID`, `reject ID --reason CODE`, `cancel ID`, `rollback ID` | the owner's decisions |
| 4 | `nsf mcs pause`, `nsf mcs resume` | an owner hold on everything; `resume` clears holds and says which |
| 4 | `nsf mcs promote --ledger PATH --result DIGEST`, `nsf mcs revert CAPABILITY --reason CODE` | section 12.4 |
| 5 | `nsf mcs stability` | the sentinel's checks with their values and thresholds |

The read commands open the file read-only and run no sweep first, so they say when their figures are "as of
the last clean-up".

Status. `self_description._build` gains one guarded section, `development`, built by `mcs.status.section` inside
the record's one read transaction; the schema id stays `nsf.self-description/1`. An earlier version said both that
the owner's record gains the section and that the console shows nothing until Wave 6; the two could not both hold,
since the console shows the owner's record. As built, the section is computed only where it is shown (`build(...,
development=None)`): agent scope (MCP `self_status`) always, and counts only, through `ledger.counts`; owner scope
only when asked for, that is by `nsf self`; family scope (Pocket) never. The console asks for none. Owner scope
holds: settings, per family n and score with intervals, and, from Wave 4, holds, deficiencies, proposals by state
and profiles in force; until then it states that these do not exist. The six-tool set is unchanged; no digest
leaves the owner scope. Console view, Pocket summary behind an owner switch, voice sentences and any Presence
indication are Wave 6 and show measured records only; there is no new Presence word, and nothing is shown where no
row exists. No intelligence score, milestone or state of mind is shown anywhere.

## 16. Sealed sets by construction

### 16.1 The idea

The owner asked for sealed test sets that agents can read. A file that agents are told not to open is sealed by
obedience; an encrypted file locks agents out. This design does neither: **a sealed set does not exist until its
look.** The generator is committed and public. At look time it draws the set from a seed that combines the frozen
commit with a public random value that did not exist when the commit was pushed. Nobody, agent or person, can
tune on, search for or peek at a set that has not been drawn; and once it is drawn the look is already bound to
it. **Agents may read every file in the repository at all times**, before and after a look, including the
generator, the ledger and every drawn set. No deny rule, no key and no reading rule is needed for MCS sets. (The
earlier programmes' withheld files keep their own rule; MCS does not use them.)

### 16.2 The ledger and the open line

`docs/quality/evidence/mcs_final_uses.jsonl`: append-only JSON lines. Each line carries `digest`, the SHA-256 of
its other fields in canonical JSON, and lines refer to each other by digest, so an altered line is detected. The
tool is `acceptance/mcs/seal.py` (`open`, `complete`, `abandon`, `verify`; built in Wave 0 to the behaviour
described here) and the look tool `acceptance/mcs/final.py` (`look` and `rehearse`; built after it). The
preregistration fixes the same behaviour, and where this section and it differ it governs: its Corrections 1 to
17 of 2026-11-30 changed several statements of this section, each marked below.

**Built, being built, and not built (2026-11-30, after Correction 41 of the preregistration).** The list is
PREREGISTRATION 11's, and it is the only one; this document keeps none of its own. In short. Built: `seal.py`
(`open` with its checks of the thresholds file, the confirmation file and the rehearsal record; `complete`;
`abandon`; `verify` with the re-drawing of the set and the checks of 16.5), `final.py`, the checks of the
thresholds and confirmation files, the statistics and the rule, the generator's sizes and audit sets. Being
built: the fixes of an independent review of that code, and what Corrections 40 and 41 ask of it. Not built: the
rest of the mechanism beyond its pure core, every arm, the driver, the metrics, the harness's controls, the
scripts and the leak audit's count. No look is opened until all of it is in the freeze, with tests.

**Line 1, the open line** (`seal open`), written after the freeze is pushed and itself pushed before the beacon
round exists:

| Field (as the tool writes it) | Content |
|---|---|
| `event` | `"open"` |
| `look` | one of the preregistered names and no other, read by the tool from the block under "Look names" in the preregistration: `M1-L1` (first look), `M1-L2` (second look), `M1-L1-R1` or `M1-L2-R1` (the replication of a supported look) |
| `mechanism` | `"M1"`, the mechanism's name in every look file and ledger line. An earlier version of this table gave the capability's name, `mcs.plasticity.reading_error`, which the thresholds and confirmation files' checks would have refused (PREREGISTRATION, Correction 40); the product holds the pair of names (12.4) |
| `freeze_commit` | the commit F holding the mechanism, the preregistration (parts 1 and 2), `rule.py`, the thresholds file, the generator and the drivers |
| `repository`, `remote_url`, `branch`, `remote_head` | where F was found: the hosting service's repository, the remote, the branch, and the branch's head as `git ls-remote` reported it from the remote itself |
| `preregistration`, `preregistration_sha256` | the file and the hash of its bytes as committed in F |
| `generator` | path to SHA-256 for every file of the generator package at F |
| `thresholds_sha256` | the SHA-256 of the thresholds file at F, after it passed every check of EVALUATION_PLAN 10.1 (PREREGISTRATION, Correction 21) |
| `rehearsal` | the record of the rehearsal at F: the `digest`, `output_sha256` and `verdict` of its result line, the `set_digest` and `arm_digests` of its `valid` line, and `voids`, the failed controls of every rehearsal at F that ended void (PREREGISTRATION, Corrections 21 and 33) |
| `confirmation_sha256` | the SHA-256 of the confirmation file at F, after `seal open` computed its decision again and found "go" (PREREGISTRATION, Correction 32) |
| `python`, `platform` | the Python version and the platform at open; a look at another Python minor version is refused (PREREGISTRATION, Correction 45), and so is a look on a platform whose string differs from the rehearsal's: operating system, architecture, C library and its version, and the CPU features numpy was built for and uses (Correction 47) |
| `numpy` | the numpy version running at open; `complete` refuses any other (the tool compares with this field; it does not read `pyproject.toml`) |
| `chain_hash`, `round`, `round_at` | the beacon chain of 16.3; the round R the look commits to; its time |
| `at`, `margin_seconds`, `push_by` | when the line was written (UTC); 3600; the latest time at which the push may be witnessed (60 s before `round_at`) |
| `note`, `digest` | a non-blank reason; the SHA-256 of the other fields |

`seal open` refuses: a dirty tree (the ledger file excepted); a preregistration whose bytes are not those
committed in F; a blank note; a look name already in the ledger or outside the four preregistered names; a look
opened while another is still open; a margin other than 3,600 s (it is a constant with no argument); a ledger
other than the house ledger; a remote whose hosting service gives no push record (today the tool knows GitHub's);
a freeze that `git ls-remote origin` does not show on the branch (a local remote-tracking ref is never
trusted: it can be set by hand, and it can be stale); a thresholds file at F that fails a check of
EVALUATION_PLAN 10.1; a freeze without a rehearsal record; and a confirmation file at F that does not read "go"
by the checks of EVALUATION_PLAN 10.2. The mode the claim covers (`propose`), the level,
n, the families and the horizons are not in the line: they are in the preregistration and the thresholds file
that F, `preregistration_sha256` and `thresholds_sha256` bind.

**Why `seal open` checks the thresholds file and the rehearsal** (PREREGISTRATION, Correction 21). An open line
spends its level when it is written, and an abandoned first look ends the looks at the mechanism. So everything
that can be known to be wrong before the round must be refused before the line exists: a look whose n is above the
cap, a thresholds file whose fixed values are not the preregistration's, a harness that has not run to a result at
F.

The rehearsal (`final.rehearse`) runs at F on F's public rehearsal seed and writes a scratch ledger and an output
file outside the checkout; they cannot be in F, because they are made from it. `seal open` is given both and
refuses unless: the ledger holds a `valid` and then a `result` line for this look's name, marked `rehearsal`,
digests intact; the result line's pins are the hashes at F of the product files, the rule, the thresholds file and
the measurement package; its n is the thresholds file's; the `valid` line's `set_digest` is that of the rehearsal
set drawn again by `seal open` (a draw only); and the output file hashes to `output_sha256`. The rehearsal is "at
F" when its lines record F as their `freeze_commit` and its set digest is that of F's rehearsal set; the digest is
the binding test, because the rehearsal seed is made from the freeze commit, the preregistration's hash and the
look's name, so no other commit gives that set. To count, a rehearsal runs the look's own order, with the four
cheater arms before its `valid` line, each stopped by its guard, with the placebo-grid arm after the `valid` line
and its condition at 0, and with no fault of the candidate (PREREGISTRATION, Correction 40). A rehearsal that ended
void has no `valid` line and does not pass. Every rehearsal run at F stays in the scratch ledger; the open line
pins how many ended void and why; and a void for any cause other than an arm failing twice can be cleared only by a
new freeze: `seal open` refuses when the ledger holds such a void at F (PREREGISTRATION, Correction 33). Otherwise
a harness that sometimes fails its own controls could be rehearsed until it passed. A rehearsal that did not finish
is a void rehearsal at F as well: `rehearse` writes a `start` line before it draws, so an interrupted run shows as a
`start` with no result line and no `void` line after it, whether or not it reached its `valid` line
(PREREGISTRATION, Correction 45), and a ledger torn by an interrupted write is closed by a void marker that records
the fragment's hash; only a new freeze clears either. An interrupted or torn replay (16.6) blocks nothing and is run
again (PREREGISTRATION, Correction 43). The tool sees only the ledger it is given; that every run is in it rests on
the operator's record. The record is pinned in the open line, the two
files are committed with the look's result, and `verify` checks them.

**The go or no-go is enforced the same way** (PREREGISTRATION, Correction 32). The confirmation's figures and its
decision are written to `docs/quality/evidence/mcs_confirmation.json` and committed in F. `seal open` computes
the decision again from the figures and refuses unless both read "go". A "go" that is not followed by an open
line is reported as "no look: withdrawn after a go", with the rehearsal's verdict.

This does not prove that the arms ran: running them again at open time would cost as much as a look. The guard
is that the record is pinned before the round and published, and that the rehearsal is deterministic at F, so
anyone can run it again and must get the same set, arm digests, conditions and verdict.

The line is committed alone and **pushed to `origin`** before `round_at`.

### 16.3 The beacon, the round arithmetic, and what the tool refuses

drand, the default chained chain of the League of Entropy (values confirmed from this host on 2026-11-30 at
`https://api.drand.sh/<chain>/info`; they are the constants of `seal.py`):

| | |
|---|---|
| chain hash | `8990e7a9aaed2ffed73dbd7092123d6f289930540d7651336225dc172e51b2ce` |
| scheme | `pedersen-bls-chained` |
| group public key | `868f005eb8e6e4ca0a47c8a77ceaa5309a47978a7c71bc5cce96366b5d7a569937c529eeda66c7293784a9402801af31` |
| genesis time, period | 1595431050 (Unix seconds), 30 s |
| the two pinned relays | `https://api.drand.sh/<chain>/public/<round>` (the drand project's) and `https://drand.cloudflare.com/<chain>/public/<round>` (Cloudflare's): two organisations. No other host is accepted. Both answered round 1 identically from this host |

Round r is published at T(r) = 1595431050 + (r - 1) × 30 (`seal.round_time`). The latest round at time t is
floor((t - 1595431050) / 30) + 1 (`seal.round_at`; checked: at 1796050079 the service returned round 6687301, and
T(6687301) = 1796050050). The open line commits to **R = ceil((t + 3600 - 1595431050) / 30) + 1**, the first
round published at least 3,600 s after the line's own time t (`seal.earliest_round`; for t = 1796050079: R =
6687422, T(R) = 1796053680). The hour is the time to commit and push the line. It is fixed, not an argument.

The line's own time proves nothing: it is written by the machine that wants the look, and git timestamps can be
set. The randomness is public the moment the round exists and the generator is public, so anyone could draw the
set and try the arms privately before deciding whether a look "exists", unless the open line was already public.
What makes a look a look is therefore proof of publication, and the tool **refuses, before any seed is derived
and before anything is drawn**, unless all of the following hold:

1. **A push witness.** The hosting service's own repository activity record, read through its API, shows that a
   push brought a commit holding exactly this open line to the branch no later than 60 s before the committed
   round's time (`push_by`; the service's clock, never this computer's); and `git ls-remote` shows that commit
   still on the branch. The record is stored in the completing line as `witness`. The tool cannot detect a force
   push or the deletion and re-creation of the branch; that is what branch protection is for (16.6).
2. **Two relays agree.** Both pinned relays return round R with the same randomness, signature and previous
   signature, and the randomness is the SHA-256 of the signature (true of this chain; confirmed on round 1).
3. **The same numpy** as the open line recorded, a tree that is exactly the freeze, and generator files that
   hash as the line says.
4. The open line is unaltered, is the last open look, names the pinned chain, and its round is at least 3,600 s
   after its own time.

When any of these fails the tool derives no seed and writes nothing. A failure that cannot change the seed (a
relay or the hosting service not answering, the environment not yet the line's) may be retried until the 7-day
limit: the round and the push record are fixed, so a retry can choose nothing. Only a missing or late push
record, or relays that disagree, close the open line by an `abandon` line (`seal abandon`). A relay's answer
that is malformed, is for another round, or whose randomness is not the SHA-256 of its signature is not a round
and so not a disagreement: it is retried, as are an unreadable activity record and a clone that must fetch
first. A record showing no push is final only when read at least 15 minutes after the round's time; read
earlier, it is retried. A record showing a late push is final when read. A remote whose branch does not show the
line's commit is treated as a record showing no push: retried until 15 minutes after the round's time, final
after (PREREGISTRATION, Correction 42). The hosting service's record can lag a
real push, and a wrongly final "no push" would end the looks at the mechanism (PREREGISTRATION, Correction 40).
The line has spent its level either way (PREREGISTRATION, Correction 21). **There is no unwitnessed look.**

**Line 2, the completing line** (`seal complete`), as the tool writes it: `event` `"complete"`, `look`, `opens`
(the open line's digest), `round`, `round_at`, `randomness` (64 hex), `signature`, `previous_signature`,
`chain_hash`, `relays`, `witness` (`service`, `repository`, `ref`, `line_commit`, `activity_id`, `activity_type`,
`before`, `after`, `timestamp`), `seed`, `numpy`, `at`, `digest`. **An abandon line** (`seal abandon`): `event`
`"abandon"`, `look`, `opens`, `note`, `at`, `digest`, and `output_sha256` when a look is abandoned after its
output was computed (16.5).

**The signature.** The beacon's BLS signature is recorded so that any third party can verify it with a drand
client against the group public key above. The tool itself does not verify the pairing: no pairing library is a
dependency. What the tool checks is that two relays run by different organisations agree.

### 16.4 The seed, and what is drawn from it

    seed = SHA-256( P(domain) P(freeze commit) P(preregistration SHA-256) P(look) P(randomness) )

where P(x) is the 8-byte big-endian length of x followed by x, the domain is `neuroscifi/mcs/seal/v1`, and the
commit, the hash and the randomness are lower-case hex text (`seal.derive_seed`). Every random quantity of the set
comes from a named sub-stream, `seal.stream(seed, name)`: its own generator, seeded by the SHA-256 of the seed and
the name. A name encodes family, instance, part, entity and cycle, so adding a draw in one place never shifts
another, and the first 14 cycles of a 100-cycle world are the 14-cycle world. Anyone can regenerate the set from
the two ledger lines with the recorded numpy version; the digest of the drawn set is stored in the `valid` line.

**The sealed-domain guard, as built** (`acceptance/mcs/worlds/streams.py`). The generator draws inside a domain,
and `Domain.sealed(open_digest)` is the only way to a sealed one: it takes its seed from `seal.seed_of`, that is
from the open and completing lines of the ledger, and no function of the package accepts seed bytes for a sealed
draw. Every stream name carries the domain's tag, `sealed:<look>` or `public:<split>` (a rehearsal is public), so
the same seed bytes give different worlds in the two kinds; a sealed domain refuses a seed equal to a public
split's or to its look's rehearsal seed and refuses ranges handed to it; and the set functions check the kind, so
a development path cannot produce a sealed instance. A public split's seed is the SHA-256 of the fixed label
`neuroscifi/mcs/worlds/<split>`.

From the seed, in this order:

1. **Each instance's ranges**: every instance draws its own parameter ranges inside the meta-ranges committed in
   the preregistration, uniform on each meta-range in its registered scale, a sub-range as the sorted pair of two
   such draws, stratified in blocks of ten consecutive instances so that a set of n instances has exactly n/10
   draws in every tenth of every range (EVALUATION_PLAN 4.3; the rulings of 2026-11-30, PREREGISTRATION 5.1).
   These weights are registered: a look estimates the mean over the meta-ranges under them. The distribution is
   public, so the ranges are no longer something only the look draws; what does not exist before the look is its
   instances.
2. **The instances**: n per family, every parameter of every instance (streams, reading rates, noise, regimes,
   change points, the simulated owner, approval delays and refusals).
3. **The control material**: the permutation of the wrong-scope arm, the canary of each instance.

Nothing else is chosen at look time. The arms, the horizon, n, the metrics, the rule and every threshold are in F.
The freeze commit and the look name both enter the seed, which is why neither may be free after the round: the
name comes from a list of four, and F is bound by the witnessed push.

### 16.5 What stops grinding

- **The freeze and the open line are public first, and the tool checks it.** F and R are fixed and witnessed
  before the randomness exists, so F cannot be chosen to suit a seed, R cannot be chosen after seeing several
  rounds, and a line written or pushed after its round is refused.
- **One look per open line, and every open line is a look.** An open line spends its alpha when it is written,
  whether or not it is ever completed, scored or reported: the rule's alpha function counts open lines. An open
  line refused for want of a witness, or with no result line within 7 days of its round, is closed by an
  `abandon` line and counts as a look whose verdict is "unsupported". `final` checks the 7 days twice: before it
  draws, and again before it writes the result line; past the limit at either point it writes no result line.
  At the second check the output is already computed: it is written and published with the abandon line, which
  records its SHA-256, and the look still counts as "unsupported". An abandoned first look is not followed by a
  second look (PREREGISTRATION, Corrections 14, 15 and 28).
- **At most two looks per mechanism** (levels 0.01 and 0.0025) and one replication of a supported look. The four
  names are the only ones the tool accepts. A void look counts as one of the two: a void is not cheaper than a
  result. A void replication is the one replication, and it is not repeated.
- **Nothing moves between freeze and look.** `final` requires a clean tree whose difference from F is confined to
  the ledger file, and the preregistration's bytes to hash to the open line's value.
- **No discretion inside the look.** Controls and comparators first, then a `valid` line, then the candidate
  (EVALUATION_PLAN 9.4). No code of the candidate runs on the set before that line: its ablations and the
  placebo-grid arm, which is the candidate's code with a grid that cannot move anything, run after it. Whether a
  look is worth opening at all is decided earlier, from confirmation data, by a formula (EVALUATION_PLAN 10);
  the decision is in the confirmation file, which `seal open` reads and checks (16.2).
- **n is not chosen at the look.** `final` takes no n. It reads n and every threshold from the thresholds file
  as committed in the freeze, checks that the fixed values are the preregistration's and that n is what the
  formula gives from the recorded spreads, and refuses anything else (EVALUATION_PLAN 10.1).
- **Rehearsal first.** The whole pipeline, candidate included, must have run to a result at F on the public
  rehearsal seed (`seal.derive_seed` with the look's name followed by `-rehearsal` and a randomness of 64 zeros),
  written to a scratch ledger, so that a harness fault is found before a look is spent. `seal open` refuses
  without that record and pins it in the open line (16.2).

**Line 3** (`event` `"valid"` or `"void"`, by `final.py`): written after the controls and every non-candidate arm,
before the candidate is scored. `valid`: `look`, `opens`, `controls` (every control's result, the oracle's headroom
among them), `comparators` (which gate) and `admissibility` (P1's own conditions), `expected` (the preregistered
conditions), `n`, `instances`, `reruns`, `set_digest`, `evidence_digests`, `arm_digests`, `at`, `digest` (there is
no `replaced` field: nothing is replaced). `void`: `look`, `opens`, `failed`, `reasons`, `problems`, `controls` and
the same description of the set. **Line 4** (`event` `"result"`): `look`, `opens`, `mechanism`, `mode`, `verdict`
and `decided_by` from `rule.decide`, `conditions` (every condition's estimate, bounds and margin), `n`, `alpha`,
`pins` (the SHA-256 of the product files of section 12.4, of the rule and thresholds files and of every file of the
measurement package), `scope_of_claim` (the generator family and its hashes), `replicates` (the open-line digest of
the look a replication repeats), `output_sha256` (of the full output file), `at`, `digest`. An earlier version of
this section listed a field `run`; there is none (PREREGISTRATION, Correction 5): the lines of a look are tied by
`opens`, and the output file is identified by its hash. All four lines are committed with the result.

**What voids, and that nothing is replaced** (PREREGISTRATION 10, Corrections 6 to 8 and 27). No instance is
ever replaced. An instance whose 14- or 30-cycle draw is not the prefix of its 100-cycle draw, found before any
arm runs, voids the look: the generator's tests hold that property and the rehearsal checks a whole set first,
so a failure is a fault of the generator. The leak audit is a control on the set: a leak voids. An arm that was
delivered other readings than the generator's voids the look before the `valid` line and is the candidate's
fault after it. Each non-candidate and control arm needs two identical successful runs per instance, with one
failed attempt allowed per arm and instance; the attempts are listed (`reruns`).

**`seal verify`**, for a separate session or the owner, afterwards, on a fresh clone. It writes nothing to the
ledger. For every look it checks that both lines are intact; re-fetches the round from the two pinned relays and
compares it with the completing line; asks the hosting service for the push record again; recomputes the seed; and
re-checks the preregistered name, the round arithmetic, the preregistration and the generator's hashes at the
freeze. For a look with a `valid` or `void` line it draws the set again from the seed, with the line's sizes, and
compares its digest with the line's (`final.redraw_problems`). It prints "holds" or exactly what does not, so a
line written by an altered copy of the tool is found there. It also recomputes the digests of the `valid`, `void`
and `result` lines (a result line's `decided_by` is compared as a set: its order cannot be recovered), computes
the gains, "unchanged", ID and the spreads again from the figures the output file holds, compares the
committed output file's SHA-256 with the result line's, checks the committed rehearsal ledger and output against
the open line's `rehearsal` field, and compares the confirmation file with the hash the open line pinned. `verify`
does not run the rehearsal again; anyone may. The files of a look are committed under `docs/quality/evidence/`
(`mcs_look_<look>_output.json`, `mcs_look_<look>_rehearsal.jsonl`, `mcs_look_<look>_rehearsal_output.json`,
`mcs_look_<look>_verify.txt`); no line records a path, and `verify` finds each by its SHA-256 (PREREGISTRATION,
Correction 40). Its report is committed beside the result. It should be run soon: how long the hosting service
keeps its activity record was not checked.

### 16.6 What the seal trusts, what it does not protect against, and the replication look

**Trust assumptions, stated plainly.**

1. **The hosting service's push record and its clock.** It is the host's word, not a signature anyone can check
   offline. If the repository is private, only those with access can read it, and the owner is then the verifier.
2. **The two relays**, and through them the drand network: the tool does not verify the signature itself, so two
   relays that both lied identically would choose the seed. Anyone can close this gap afterwards with a drand
   client and the recorded signature.
3. **The branch is protected against force pushes and deletion.** The tool cannot detect either: it sees that
   the line's commit is on the branch now and what the activity record says, so without protection history could
   be rewritten after the round. The owner sets this on the hosting service: **needs the owner.**

**Not protected against.**

- **Overfitting to the generator family.** The generator is public and anyone may draw from it without limit
  while developing. A look therefore shows that the mechanism works on fresh instances, weighted as registered, of
  **this family**, and nothing wider. Every claim states that scope (PREREGISTRATION 12).
- **A convention in the generator** that a mechanism could exploit. The leak audit runs on the drawn set inside
  `final`; it checks only features someone thought of.
- **Private runs after the round, and a void on demand** (PREREGISTRATION, Correction 22; an earlier version of this
  item said that such runs "change nothing", which claimed too much). Once the round is published the seed is
  public, so anyone with the freeze can draw the set and run the frozen candidate on it outside `final`. The
  candidate cannot change and the open line is already a look. But an operator who saw an adverse result that
  way could then make the look void, for instance by making an arm fail twice, and so report "void" where
  "unsupported" or "harmful" was due, and take the second look. **Nothing in the tools prevents this.** What
  limits it: a void spends the look and its level, and a void replication is not repeated; the two looks' levels
  add to 0.0125 whatever rule chooses between them, so the chance of a false "supported" stays within the
  mechanism's level, and "supported" still needs the replication; the void line names the failed control and
  its reasons, and every control but an arm's repeated failure is a deterministic function of the freeze and the
  seed that anyone can run again. A void by an arm failing twice cannot be reproduced and rests on the
  operator's record. What it would damage is the report: an adverse result hidden behind a void. That rests on
  the record, and on `verify` being run by someone other than the operator.

After a look the drawn set is ordinary development material.

**A second look** is permitted only after a first look that was inconclusive or void. It tests the same frozen
mechanism: the product files of section 12.4 hash as they did, and the new freeze may differ only in the harness
repair a void required, the second look's n, and documents. Exactly (PREREGISTRATION, Correction 42): after an
inconclusive first look, documents only; after a void first look, documents and those files of the measurement
package (never the generator, never `rule.py`), of its tests and of its scripts that the preregistration's block
"Second-look repairs" names, each by a dated correction that says what fault the void showed there. The files that
judge a look (`stats.py`, `thresholds.py`, `confirmation.py`, `seal.py`, `final.py`) may be repaired only that way,
and a repair changes nothing the preregistration registers. The second open line records, in `repair`, the paths
that differ and the SHA-256 of the difference, and `seal open` refuses any other difference. Before the second
look's rehearsal the repaired code is run on the first look's rehearsal set (`final.rehearse` at the new freeze
with the first freeze's rehearsal seed) and must reproduce the first rehearsal's `set_digest`, `arm_digests`, every
condition and the verdict exactly, apart from fields the correction lists; and the correction is reviewed first by
a reviewer independent of the lane that wrote the repair, whose statement is a committed file that the open line
pins. `seal open` refuses a second look without the replay's record and the review (PREREGISTRATION 11). The replay
runs at the first look's n, level and Z and is compared leaf by leaf. A leaf may differ only if the correction's
block names exactly that leaf, and some may never be named: the set's digest, an arm's digest, the verdict, what
decided it, which comparators gate, and the margin, kind and direction of any condition or control. A named
estimate or bound may move only in the direction worse for the candidate (its own condition towards failing, an
admissibility entry of P1 towards being met, a control towards failing); a spread may move either way; `seal open`
checks each direction, and the review's fixed statement says so. The check compares the computed values as they
are, with no tolerance band: a move made only by rounding (a bootstrap bound that moves one step the wrong way
when the true move is about 1e-12) is refused like any other move in the wrong direction, since a band would let
small moves that favour M1 through (PREREGISTRATION, Correction 47). So a repair cannot change what the first
rehearsal decided or how an arm behaved on it, and cannot move a figure in the candidate's favour; a fault whose
honest repair would do either is not repairable under the registration and ends the looks, which is accepted
because after a void the set is public. The hash of the difference between the freezes is taken from each path's
mode and blob hash at the two commits, not from a diff's text, which depends on git's version and settings; a
rename counts as a deletion and an addition, and a symlink or a submodule is refused
(PREREGISTRATION, Correction 43). The reason: after a void the first
look's set is public and the candidate can be run on it, so a change to how a look is judged must be named and
reasoned before the second look. Its thresholds file equals the first look's except for the added entries
(EVALUATION_PLAN 10.1). Its n_M comes from the first-look formula at the level 0.0025: with the first look's
spreads after an inconclusive first look, and with the part-2 spreads after a void one, where the candidate never
ran and there is no first-look spread; at least the first look's n_M in both cases. A look's spreads always exist:
the gain conditions are not handed to the look tool finished; the harness returns the per-instance paired
differences on B-mixed for C1, C3, P2, W and P1 (P1's whether or not it is admissible), and the tool computes each
gain's estimate, bounds and spread from them in one step, so a gain condition cannot exist without its spread.
Missing or malformed differences after the `valid` line are a fault on the candidate's side. As a backstop, an
inconclusive first look that records no spreads is not followed by a second look; there is no fallback from one
source of spreads to the other (PREREGISTRATION, Correction 41). Its n_S is the first look's (PREREGISTRATION,
Correction 20). It needs a new round and so draws a fresh set. A changed mechanism is a new mechanism with its own
preregistration. An abandoned first look counts as "unsupported", so it is not followed by a second.

**The replication look.** After a `supported` first or second look, a new open line (`M1-L1-R1` or `M1-L2-R1`)
commits a new future round with the same product source, rule and thresholds. `final` checks three things: that the
difference between the two freezes is confined to `docs/`; that the product files hash as pinned in the result line
of the look that is repeated; and, because the thresholds file is itself under `docs/`, that it hashes as pinned
there too. An earlier version of this section named only the first check, which let the thresholds change
(PREREGISTRATION, Correction 4). It draws a fresh set of the same size. Its primary gains are tested at the
two-sided 0.05 level; every other condition is as in the look. It cannot turn any other verdict into "supported".
Its own result line reads `"supported"` when the rule says supported, `"void"` when a control failed and the
candidate was not read, and `"not_replicated"` otherwise. A void replication is a failure of the harness: neither a
confirmation nor evidence against the mechanism. It is the one replication, it is spent, and it is not repeated
under this registration; what the owner is told is in PREREGISTRATION 12. Promotion needs both lines to read
"supported" (section 12.4). This is how the directive's "improvements persist across subsequent evaluations" is
tested; a later reading inside the same run is not a subsequent evaluation.

## 17. Threat review

| Threat (directive section 20) | Structural control | Test |
|---|---|---|
| Poisoned observations | the only signal is the scope's own readings; a move needs forward readings at odds 5, is at most two grid steps inside bounds, and is rolled back when later readings turn | `test_a_stream_built_to_mislead_moves_a_profile_at_most_one_revision_per_dwell_and_is_rolled_back_when_it_turns` |
| Prompt injection | no model is called; no MCS column holds free text | `test_no_mcs_module_imports_the_inference_gateway`; `test_mcs_json_columns_refuse_free_text` |
| Self-generated evidence | no MCS module writes an evidence-side table; `own_pipeline` outcomes never count | `test_boundaries.py`; the quarantine allow-list extended to `neuroscifi.mcs` |
| Unauthorized memory access | three existing scopes; digests only; random proposal ids | the needle tests of 3.4 |
| Evaluation manipulation | one verdict implementation outside the product; a set that does not exist before its look; everything pinned at the freeze | `tests/acceptance/test_mcs_final.py` with a recorded beacon |
| Reward hacking | the score is a proper rule on outcomes the system did not produce, and every reading of a scope is scored, so a value cannot choose what it is judged on | `test_a_profile_cannot_change_which_readings_are_scored` |
| Capability regression | fixed margins as conditions of the verdict; the regret check; exact rollback | section 13; the fault-injection suite |
| Permission changes | only `mcs/cli.py` sets an MCS setting (`mcs_observe`, `mcs_plasticity`); the source relation's setting is a web setting, set by the web CLI through `state.set_config`, and its value `tri_state` is refused while the relation is not reviewed (section 10); no MCS module registers a rule or touches `background` | `test_no_other_surface_can_change_an_mcs_setting` |
| Unbounded work | every step is closed-form arithmetic over counts; budgets in the envelope | `tests/uat/test_uat_mcs_faults.py` |
| Hidden persistence | every table has a forget rule or the suite fails; MCS keeps no file and no cache | `test_every_table_has_a_forget_rule`; `tests/test_launch_sites.py` |
| External communication | MCS core function opens no socket. The one network use in the programme is the look tool's beacon fetch, in the measurement package, never in the product | `test_no_mcs_module_opens_a_socket` |
| Circumvention of owner approval | section 12.3 | `test_nothing_but_the_owner_moves_a_proposal_to_approved`; `test_a_promotion_changes_no_setting` |
| The candidate changing its limits | registry and sentinel are code with pinned digests; the sentinel holds everything on a mismatch | `test_registry_pin`, `test_sentinel_pin` |

Residual risks, stated: the digests are salted, not secret (as `root_digest`: a small name space can be searched
by someone who already holds the file while the scope still exists); the existing tombstones of forgotten roots
are outside MCS and unchanged; no child process isolates MCS work (section 18), which is acceptable only while
that work is fixed in-tree arithmetic over the owner's own counts.

## 18. Cut or deferred, and why

Every earlier mechanism of this project ended at "no measured gain". The parts below deliver nothing measurable in
Waves 0 to 4 and are built only after a mechanism is supported and replicated. This reorders the directive's
waves, and section 19 says so.

| Cut or deferred | Was | Why |
|---|---|---|
| The per-scope sandbox experiment (`drafted` to `simulated` to `experimenting` on a copy) | a recomputation that agrees with itself | replaced by the forward test (7.6) and a read-only preview (7.11) |
| `mcs_experiments` | a table for those results | the forward test is two counts in the proposal row |
| `mcs/isolation.py`: a child with user and network namespaces, its self-test and security review | isolation for experiments | no experiment routine exists that takes anything but counts. **Not built** until one does; then it is built before that routine |
| `mcs_jobs` with leases and checkpoints | resumable background jobs | every step is idempotent arithmetic that takes milliseconds; a pass is rerun, not resumed |
| `mcs_transitions` | a permanent transition log | it kept proposal ids after a forget; replaced by the proposal's own history and by `mcs_counts` |
| `neuroscifi-mcs.timer`, the `mcs.session` activity, `mcs_background` | background sessions | deferred to Wave 5, and only if a mechanism is promoted; until then the owner starts a pass by hand |
| `mcs/rehearsal.py`, `mcs_rehearsal`, propensity logging | logged re-test choices | deferred until the precondition of section 9 passes |
| The 14-class attribution table as stored rows | `mcs_deficiencies` with classes | most classes are undetermined or owner-settled, with n far below any display floor; kept as a computed mapping (section 5) |
| `beliefs.change_sensitivity` | half of the first mechanism | incoherent as drafted (section 8); now M2 |
| Sealed files, sealing lanes, integrated sealed sets, a spent-set list, encryption, deny rules | the earlier sealing protocol | replaced by section 16; an integrated set is drawn when an integrated look is committed |
| `mcs/evaluate.py` | a second verdict implementation in the product | one implementation (`acceptance/mcs/rule.py`); the product checks a result line |
| `mcs_recommendations`, `mcs_pocket_summary`, the console view | surfaces | Wave 6; they show measured records, and none exist yet |
| Three migrations | 22, 23, 24 | two |
| An individual-level sparse variant | not in the first design | future work: one shared value for an individual's sparse scopes, tested on their pooled later readings; the only form that could act at sparse volumes; its own design and preregistration |

**Not built at all, as before, with the reason:** weight adaptation and any training on the owner's material;
self-modifying code; replay into beliefs or knowledge; interleaving; a filtered (self-relearning) belief; model
averaging on the read path; strategy bandits; a human-authored test tier (the owner's answer: not now; recorded as
unmet, EVALUATION_PLAN 13).

## 19. Roadmap

### 19.1 Rules for every wave

- Branch `mcs`. Additive, reversible, off by default; forward-only migrations appended last; within a wave one
  lane owns each file (the ownership below is disjoint per wave).
- A wave closes only when, on its tree: the full suite, the browser suite, `nsf acceptance --all`,
  `scripts/reproduce.py` and `scripts/guard_differential.py compare` pass; the offline research digest at the
  defaults is unchanged; the identity matrix of section 13 passes for the states that exist; skipped, failed and
  flaky tests are listed by name.
- No mechanism code before the preregistration's part 1 is committed; no held-out or sealed run before part 2.
- A look switches nothing on.

### 19.2 Order of execution

The directive numbers the waves 0 to 7. They are kept as names. They are **not** executed in that order: the
critical path to the first preregistered result is Wave 0, Wave 1, then Wave 4, with the envelope and the regret
check (the directive's Wave 5 material that M1 needs) built inside Wave 4. Waves 2 and 3 are separate tracks that
block nothing. Waves 5 and 6 build what is only useful once a mechanism is supported and replicated.

    0-A baseline -> 0-D statistics and rule -> 0-E stream generator -> 0-G look tool -> preregistration part 1
      -> Wave 1 (ledger, lineage) -> Wave 4 lanes A-D (M1 product path) -> development and selection
      -> preregistration part 2 -> confirmation -> rehearsal -> open line pushed -> look M1-L1
      -> (if supported) replication M1-L1-R1 -> the owner

It needs no web code, no model, no GPU, no background session and no surface.

### 19.3 Waves

**Wave 0: audit and foundation.** Nothing in the product changes behaviour.

| Lane | Owns | Delivers |
|---|---|---|
| 0-A baseline | `docs/mcs/BASELINE.md`, `docs/quality/evidence/mcs_baseline/` | the pinned commit and its full regression figures |
| 0-B documents | `docs/mcs/README.md`, `COGNITIVE_ARCHITECTURE_AUDIT.md`, `RESEARCH_ASSESSMENT.md`, `CAPABILITY_MATRIX.md`, `KNOWN_LIMITATIONS.md` | deliverables A to C |
| 0-C forget registry | `instance/forget_rules.py`, `tests/instance/test_forget_rules.py`, `tests/webcortex/test_forget_rules_web.py`, `docs/mcs/FORGET_RULES.md` | section 3.4 for schema 21 (built) |
| 0-D statistics, rule and seal | `acceptance/mcs/__init__.py`, `stats.py`, `rule.py`, `seal.py`, their tests, `background.py` (`MEASUREMENT_ONLY`), `docs/quality/evidence/mcs_final_uses.jsonl` (empty) | paired bounds, minimum detectable effect, an alpha function that counts open lines; the one verdict function (harm only against C1, the conditional G-P1); the open and completing lines of section 16 with their refusals, and `verify` (in progress) |
| 0-E stream generator | `acceptance/mcs/worlds/` (`streams.py`, `draws.py`, `leak_audit.py`, `controls.py`, `__main__.py`), `tests/acceptance/test_mcs_worlds.py` | the generator of EVALUATION_PLAN 4 with its meta-ranges, the sealed-domain guard, the leak audit, the world side of the controls; public development, selection and confirmation seeds (built, from the preregistration and the plan, without reading the mechanism's design) |
| 0-G look tool | `acceptance/mcs/final.py`, `scripts/bench_mcs_streams.py`, `tests/acceptance/test_mcs_final.py` | the rest of section 16 (the `valid` and result lines, P1's admissibility, the order of the look), tested against a recorded beacon answer and a recorded activity record; never run against a real round in tests |
| 0-I design | `docs/mcs/ARCHITECTURE.md`, `EVALUATION_PLAN.md`, `PREREGISTRATION.md`, ADR-084 to 093 | this design |

Exit check: baseline pinned; registry test green; generator, seal and look tool committed; **preregistration part 1
committed before any mechanism code**.

**Wave 1: observation and measurement** (schema 22).

| Lane | Owns | Delivers |
|---|---|---|
| 1-A schema and lineage | `instance/schema.py` (migration 22), `instance/store.py` (the pre-migration checkpoint, `mcs_observe`), `mcs/contracts.py`, `mcs/lineage.py`, hooks in `instance/governance.py`, `instance/checkpoints.py`, forget-rule entries | sections 3 and 14 |
| 1-B ledger | `mcs/ledger.py`, the emission hook in `instance/executive.py` | section 4 |
| 1-C registries and surfaces | `mcs/competence.py`, `mcs/status.py`, `mcs/cli.py`, `cli.py`, `self_description.py` | section 5 (competence), the Wave 1 commands |

Exit check: the identity matrix in S1 and S2; on a staged individual every figure of `nsf mcs competencies` is
reproduced by an independent count in the test; the chain-rule identity of section 4 holds to 1e-12.

**Wave 4: metaplasticity, M1** (schema 23). Runs directly after Wave 1.

| Lane | Owns | Delivers |
|---|---|---|
| 4-A scorer and registry | `mcs/registry.py`, `mcs/plasticity.py`, `mcs/diagnose.py` | sections 6 and 7.2 to 7.5; the hand-check values of 7.7 as tests |
| 4-B belief hook and product repairs | `instance/beliefs.py`, `instance/executive.py`, `instance/information.py`, `tests/mcs/test_identity.py`, `tests/data/mcs_identity/` | sections 7.8, 7.11, 7.12 and 13 |
| 4-C lifecycle, limits, sentinel | `instance/schema.py` (migration 23), `instance/store.py` (`mcs_plasticity`), `mcs/lifecycle.py`, `mcs/homeostasis.py`, `mcs/sentinel.py`, `mcs/lineage.py`, `mcs/cli.py`, forget-rule entries, `tests/uat/test_uat_mcs_faults.py` | sections 7.6, 7.9, 7.10, 11 (Wave 4 rows), 12 |
| 4-D benchmark arms and driver | `acceptance/mcs/driver_b.py`, `arms.py`, `metrics.py`, `controls.py`, `scripts/bench_mcs_power.py` | EVALUATION_PLAN 3, 7, 9, 11 |
| 4-E preregistration part 2 and the look (main session) | `docs/mcs/PREREGISTRATION.md` (part 2), `docs/quality/evidence/mcs_thresholds.json`, the ledger lines | the thresholds fixed from development data; confirmation; rehearsal; the look; the replication if supported |

Exit check: the preregistered result at 100 cycles with intervals, whatever it shows, and its record in
`docs/mcs/`. If it is not "supported", M1 stays off and the directive's acceptance criterion 4 is reported unmet.

**Wave 2: predictive and epistemic development** (separate track; no schema change).

| Lane | Owns | Delivers |
|---|---|---|
| 2-A ledger families | adapters in `mcs/ledger.py` | `knowledge.review`, `graph.heldout`, `resource.breach` |
| 2-B relation | `webcortex/independence.py`, hooks in `webcortex/claims.py`, `config.py`, `state.py`, `consolidate.py`, `orchestrator.py`, `synthesis.py`, and `evolution.py` | section 10 with `shadow` (built and reviewed, 2026-11-30) |
| 2-C source worlds and measurement | `acceptance/mcs/worlds/pages.py`, `scripts/bench_mcs_sources.py` | **re-scoped (section 10): no look.** What the strict rule does is known by construction, so the track is withdrawn before its preregistration, with no look and no verdict (PREREGISTRATION, Correction 44). Left to measure, descriptively and on public development source worlds only, with no verdict and counting toward no claim: how many true copies the dependence classes join, and how many honest pairs they join wrongly |

Exit check: the comparison script shows the default path identical with an injected regression caught; the
shadow counts reported (which admissions the strict rule would hold), and the dependence classes' two error
rates on development worlds with intervals, whatever they show. (Before the re-scoping of section 10 this read
"the two-direction result reported with intervals".)

**Wave 3: complementary learning** (separate track; no schema change).

| Lane | Owns | Delivers |
|---|---|---|
| 3-A retention measurement | `acceptance/mcs/worlds/cycles.py`, `scripts/bench_mcs_cycles.py`, `mcs/competence.py` (extends `retention`, which exists since Wave 1) | the task-by-time matrix and transfer measures; the precondition test of section 9 |
| 3-B forgetting and restore | `tests/mcs/test_forget_restore.py` | forget during a pass; second-generation restore |

Exit check: retention measures reported; the precondition result recorded, with "not run: precondition failed" if
that is what it shows.

**Wave 5: homeostasis** (only what a supported mechanism needs; otherwise only its measurements).

| Lane | Owns | Delivers |
|---|---|---|
| 5-A background admission | `mcs/homeostasis.py` (`admit`, `step`), `background.py`, `deploy/systemd/`, `tests/webcortex/test_background.py`, `tests/test_launch_sites.py` | the sentinel as a maintenance activity; a background pass, if a mechanism is promoted |
| 5-B mode `apply` and M2 design | `instance/store.py`, `docs/mcs/` (M2's preregistration) | the standing-authorization mode, asked of the owner first; section 8 taken to a preregistration |
| 5-C stability measurement | `acceptance/mcs/stability.py` | alternating-regime worlds, the envelope's cost against a benchmark-only unconstrained variant, planted instabilities |

Exit check: suspension and rollback shown under each fault of directive section 22; stability results reported.

**Wave 6: integrated MCS.** Console view (`console/mcs.py` and assets), Pocket summary and voice sentences
(`self_description.py`), integrated experiments and ablations (`acceptance/mcs/integrated.py`) **only if at least
one mechanism is supported**; otherwise the record says "nothing to integrate; no change is justified". Exit
check: surface tests green; the ablation table, or that sentence.

**Wave 7: product readiness.** Full regression and acceptance; independent architecture, security and scientific
reviews; repairs; any remaining preregistered looks; deliverables F to P; the CPU and DGX Spark assessment (MCS
core function is closed-form arithmetic on the CPU; a GPU path is assessed only against that measured cost); the
owner's release decision. Exit check: the acceptance report, with every unmet criterion named.

## 20. What changed from the first draft, and what is open

| Topic | First draft | Now | Reason |
|---|---|---|---|
| M1's parameters | reading error and change rate, 25 variants, scored by a filtered recursion | reading error only, five values, scored under the applied model | section 7.1 |
| Window | the epoch's latest 4,096 readings | none: two counts per scope | section 7.2 |
| Deficiency for `reading.next` | "worse than a coin" | the score gap | section 5 |
| Sparse scopes | at least 64 readings before anything | the sparse route | the owner's answer; section 7.4 |
| Per-scope experiment | a recomputation on a sandbox copy | a forward test | section 7.6 |
| Envelope | 3.0 and 1.0 nats, dwell 64, two revisions per 30 days | odds 4 and 5, dwell 8, all in readings | section 7.9; the exposure arithmetic |
| Proposal ids, forget | content digests; rows kept with digests nulled | random ids; rows deleted | section 3 |
| Verdict | a second implementation in `mcs/evaluate.py`; promotion on "not worse" | one implementation; promotion on "supported" plus replication | section 12.4 |
| Sealed sets | files written by blind lanes | drawn at look time | the owner's answer; section 16 |

Changed again after the second review of 2026-11-30:

| Topic | Before it | Now | Where |
|---|---|---|---|
| An unwitnessed look | allowed, with a label | refused: a push witness, two pinned relays, a fixed margin, four look names, one numpy version; a `verify` step | 16.2 to 16.6 |
| The forward test during a suspected change | kept counting | paused | 7.6 |
| After a refuted candidate | unspecified | the refuted value is excluded for the segment | 7.5 |
| A regret rollback | counted as a reversal, so a re-proposal held the scope for the owner | not a reversal; cooldown, then re-proposal; excluded after the second | 7.10 |
| The pool | reading-weighted only | an equal-weight variant registered; its measured cost stated | 7.4 |
| The bounds | "1/20" unqualified | what they do not say | 7.7 |
| "Bit for bit" | the individual | the belief arithmetic; what an episode leaves behind stated | 7.8, 13 |
| Sparse use | safe, and silent | safe, and said in plain words to the owner | 7.14 |
| The test worlds (rulings of 2026-11-30, after the generator was built) | a change hazard per reading; ranges drawn once per set; n powered at 2δ for every comparator | changes in time; ranges per instance with registered weights; C1 powered at 3δ | 16.4; EVALUATION_PLAN 4, 5.5, 8.2; PREREGISTRATION 5.1 |
| Order of waves | 0 to 7 | 0, 1, 4, with 2 and 3 beside | section 19.2 |
| The most one reading can move the forward score (an independent review with exact arithmetic, 2026-11-30) | the settled limit, ln 2 and at most ln 3; "at least thirty" readings to 0.05; a disagreeing reading said to move the regret score by hundredths of a nat | larger than the limit while a scope is unsettled: 0.7626 and at most 1.1819; at least 29; a disagreeing reading moves it by 0.32 to 0.74; a table of floors. "At least two" and "at least three" stand | 7.7, 7.10 |
| A gate exactly on its threshold | decided by floating-point rounding | a band of 1e-9 nats, decided on the side that moves less | 7.5, 7.6, 7.9, 7.10 |
| The look's rules, after the look tool was built (PREREGISTRATION, Corrections 1 to 43 of 2026-11-30, all but the first seventeen on an independent critic's review; before any arm existed) | no method for the false-move bound and 40 control instances, at which it could not hold; `run` in the result line; a replication's thresholds free to change; a void replication read "not_replicated"; the placebo-grid arm before the `valid` line; n given to the tool; a second look's n undefined after a void; the thresholds file checked only after the level was spent; three lists of what is to be built | a registered bound and 120 instances; the lines as the tool writes them; thresholds pinned and compared; "void", not repeated; the placebo-grid arm after the `valid` line as an exact condition; n and every threshold read from the thresholds file; the second look's n defined in both cases; `seal open` checks the thresholds file, the rehearsal and the go or no-go, which is recorded in a file; P1 counts in the go or no-go when projected admissible; a completion may be retried when the seed cannot change; no instance is replaced; one list, in the preregistration | 16.2, 16.3, 16.5, 16.6; EVALUATION_PLAN 8.3, 9.4, 10.1 |

Changed after Wave 1 (lanes 1-B and 1-C) and the source relation (lane 2-B) were built and independently
reviewed, 2026-11-30. Each row is a statement the reviewers showed false against the code, a silence a lane
filled and a reviewer checked, or a ruling made during review. Two (7.2 and S2 of section 13) touch text the
preregistration incorporates and are recorded in its Correction 44; the others are not corrections of the
preregistration.

| Topic | Before | Now | Where |
|---|---|---|---|
| What a forget does to a stored prediction | deleted "when the scope is gone or any referenced row is gone" (narrower than ADR-091, and wrong: a stored alarm outlived a reading it was computed from) | deleted whenever a learning reading leaves its epoch or a linked one, or the epoch is forgotten; every `epoch.match` row on such a loss in any epoch; an `epoch` reference on every row | 3.3; ADR-091 |
| Expiry and the ledger | not said | with consolidation off, or at the cap on consolidated readings, expiry removes every stored prediction of the epoch, so the two stored families never reach 20 outcomes there; kept on purpose; a narrower rule exists and is not built | 3.3, 5; KNOWN_LIMITATIONS 8 |
| Restore | "`lineage.replay` deletes what the copy no longer supports" | a copy keeps a prediction only while the live file holds it; with no live file to ask, it is tested against itself | 3.3 |
| Catch-up, retention | not said | by the file's own state version, never by clock; `lineage.retain` from `ledger.emit` and every sweep | 3.3 |
| Function signatures and hooks | `readings_forgotten(db, scopes)`; five hooks | the built signatures; `self_description.py` is top-level and has its own check; three more hooks | 2 |
| Brier of `reading.next` | "no window of readings is read" read as covering every score | true of the log score, which is all M1 uses; the Brier needs the order of the readings | 4, 7.2 |
| Strata | kind, decision, "habit applies", freshness class | kind only; the others are not built, for want of a record of the decision in force at each reading | 4, 5 |
| History | "`as_of=T`" | for `reading.next`: the records held now, settled by T | 5 |
| The agent's access | "counts and scores per family" in 3.3, "counts only" in 15 | counts only | 3.3, 15 |
| S2 of the identity matrix | "`mcs_observe` on (ledger rows written)" | the exact statement, with the three places that differ | 13 |
| Commands and status | no command for `mcs_observe`; the owner's record always has `development`, and the console shows nothing | `nsf mcs observe on` and `off`; the section is computed only where shown; the read commands run no sweep | 15 |
| `independence_relation` | an `InstanceConfig` field set through `store.set_config` | a `WebConfig` field set through `webcortex/state.set_config` | 2, 15, 17 |
| The source relation's mark | "stamped into each claim's flags", contents not fixed; the first built mark held names and hosts that survived a forget | numbers and booleans only: version, stamping, class, complete, echo | 10; ADR-088 |
| `independent` | on positive evidence: distinct authoritative records, or the owner's declaration, which "exists today" | cannot occur: the declaration is not built, and one project's records across registries are its own publications | 10; ADR-088 |
| The source relation's track | both directions at one operating point; one look | the track is withdrawn before its preregistration, with no look and no verdict (PREREGISTRATION, Correction 44); a descriptive measurement of the dependence classes remains | 10, 19.3 |
| Line numbers into `executive.py`, `store.py`, `checkpoints.py` | given | dropped in sections 3.3, 4 and 15 | - |

What the plan and the preregistration said that these points touch, and what became of each (PREREGISTRATION,
Correction 44, on the independent critic's ruling): EVALUATION_PLAN 14 and PREREGISTRATION 13 say that each
later track is preregistered before its code, and the source relation's code was built and measured with no
preregistration of its track, which is disclosed; EVALUATION_PLAN 14, row S, stated that track's hypothesis and
a margin of 0.03 on true support lost, and the track is withdrawn; EVALUATION_PLAN 8.4 and PREREGISTRATION 9
counted the source relation among the programme's four confirmatory claims, and its 0.0125 is not reallocated;
EVALUATION_PLAN 9.4, control V5, now names what is compared.

Changed on 2026-12-01, when M1's database readers were built (PREREGISTRATION, Correction 45): section
2 gives `table` and `candidate` their required variant argument and says where the readers take their counts
and their suspected scopes from; 7.2 says the segment in full; 7.4 says, to the letter, what "suspected" and
"open question" mean for a pool; 12.4 states how the list of pinned files is derived and held;
16.2 says when a rehearsal counts as unfinished.

A fault outside MCS, found by the suite and repaired on this branch (`69d9932`): a voice hub that closed while a
research follow-up finished could deliver the answer into the ended session, so that after a restart the
answer was never spoken, and a new session could be handed an answer that had already been delivered. A closed
hub now neither takes nor delivers a research answer, and a new session does not get one twice. What it leaves
open is in KNOWN_LIMITATIONS 9.

Changed on 2026-12-01 with the tables of Wave 4 (migration 23) and the look tool's seventh pass. The rows marked
"46" touch text the preregistration incorporates and are in its Correction 46; the others are changes of this
document only.

| Topic | Before | Now | Where | In Correction 46 |
|---|---|---|---|---|
| What a deficiency and a proposal store | "the odds, the counts"; "the preview" | fixed lists of keys, none derived from another scope; odds, prior, posterior and preview computed on read (ruling R1) | 3.1, 3.3, 7.11 | yes |
| A reading that leaves an epoch | only the forgotten scope's rows go | also every non-terminal proposal of the epoch ends, whatever its scope (ruling R2): its forward state is deleted and a terminal `ended` row stays, which excludes its index unless it had reached `supported` and counts toward the limits; the cost where readings are not kept | 3.1, 3.3, 7.5, 7.6, 7.9, 12.2; KNOWN_LIMITATIONS 9 | yes |
| Rolling a profile back; the exclusions of 7.5; the limits of 7.9 | by the proposal's id; read from proposal rows | by scope and parameter; rollbacks read from the profile's revisions; the limits read every proposal row of the segment, `ended` rows included, so a forget cannot erase a proposal from a limit | 7.5, 7.9, 7.11, 12.2 | yes |
| The isolated mode of an arm | `python -I -B`, a fresh `PYTHONPYCACHEPREFIX` | `-I -B -S -X pycache_prefix`, six fixed variables, the tree from `git archive`, no `.pth` | 12.4 | yes |
| The owner's view of a waiting proposal | not said | says that it can disappear after a forget or an unkept expiry in its epoch, and is tested again | 3.3, 12.2 | no |
| The order "rolled back first, then withdrawn" | a rule of the lifecycle | enforced by the database | 3.1, 12.2 | no |
| Who writes `mcs_counts` and holds | `lifecycle.py`; the sentinel and the owner | also `lineage.py`: `removed_by_forget` and `removed_by_expiry`, once per event; and holds in a restored copy | 3.1, 3.3 | no |
| Close reasons and hold reasons | free of constraint in 3.1 | fixed words checked by triggers; a new one needs a migration; a scope hold names its capability | 3.1 | no |
| Columns of a proposal never rewritten | five | ten, and `content_key` may only be cleared | 3.1 | no |
| `mcs_plasticity` | "apply" accepted from Wave 5; no word on a command | "apply" refused; a damaged value reads as off; no command sets it in this version; `nsf mcs mode` proposed | 15 | no |
| Migration 23 and the safety copy | "before the first MCS migration", with nothing said of a file at 22 | the same pre-migration copy is taken before version 23 for a file at version 22 | 14; docs/operations/MIGRATIONS.md | no |

Changed on 2026-12-01 after the independent review of the Wave 4 tables (PREREGISTRATION, Correction 47). The
rows marked "yes" are in Correction 47 because they change or correct text the registration relies on; the others
are architecture only.

| Topic | Before | Now | Where | In Correction 47 |
|---|---|---|---|---|
| A loss of one of the scope's own readings | "a forget cannot erase a proposal from a limit"; nothing said of the scope's exclusions | deletes every MCS row of the scope, its exclusions and counted proposals included; the scope starts again from nothing, and a refuted candidate can be tested once more on new readings. The same for every scope of an epoch in the catch-up after older software forgot | 3.3, 7.5, 7.9; ADR-091 decision 3 | yes |
| Where M1 runs | "M1 never adapts" where expired readings are not kept, as a consequence | a rule: no candidate named and no proposal drafted there; open proposals ended when it becomes true; `nsf mcs status` says so; profiles in force stay under the regret check | 3.3, 12, 15 | yes |
| `outcome` of an `ended` row | "`outcome` NULL" | 'supported' when the proposal had reached `supported`, `approved` or `applied`; NULL otherwise. Back in `experimenting` when ended counts as not supported | 3.1, 7.5 | yes |
| How far a link carries the ending of forward tests | not said | one hop: a loss in epoch A ends the tests of an epoch that continues A, not of one that continues that one | 3.3 | yes |
| The value in force | read from 7.10 and 7.11 | stated once: the index of the scope's latest profile revision, whatever its state | 3.1, 7.10 | yes |
| A restore and the exclusions | not said | a restore from an archive taken before a proposal existed drops its row and its exclusion; exclusions are not carried into a copy as holds are | 3.3 | yes |
| "A restore never lifts a suspension" | said of every carried hold | true of a hold on everything or on a capability; a carried scope hold is removed by the copy's purge when the archive predates the scope's readings | 3.1 | no |
| Text columns of the seven MCS tables | type and length checked | text type required and no NUL byte, since SQLite's length, GLOB and JSON reading stop at one; migration 23 repairs the Wave 1 checks with three added triggers | 3.1, 14; docs/operations/MIGRATIONS.md | no |
| JSON columns | a fixed list of keys | canonical text, with a kind and bounds for each key | 3.1 | no |
| What else the database enforces | not listed | a hold on everything or on a capability cannot be deleted; a profile's revisions are deleted only from the first up; a proposal is drafted from the value in force and applied only over it; a terminal row never changes; `lineage.ended_exclusions` is the exclusion read | 3.1 | no |
| What the database cannot enforce | not said | plain SQL on a raw connection: a tool can switch checks off or drop triggers | 3.1 | no |
| A checkpoint's in-progress marker | not said | removed only after the COMMIT that registers the checkpoint, so a kill never leaves an unmarked, unregistered copy (built with migration 23) | 14; docs/operations/MIGRATIONS.md | no |

Open with the owner (none blocks Waves 0 and 1):

1. **Pushing at look time, and a protected branch.** Section 16 needs the freeze and the open line pushed to
   `origin` before the beacon round, so each look needs the owner's leave to push the `mcs` branch (or a ref made
   for the purpose) at that moment. The seal also assumes that branch is protected against force pushes and
   deletion on the hosting service, and that someone can read the service's push record: the owner sets the
   protection, and is the verifier if the repository is private. **Needs the owner.**
2. **`propose` or `apply` after a supported result.** In `propose` every revision waits for a command; a new
   scope's first useful revision then waits too. The design assumes `propose`; `apply` is not accepted before
   Wave 5 and is the owner's choice.
3. **Human-authored test material.** Answered "not now"; recorded as unmet.
4. **Reading volumes on a real individual.** No live individual has readings yet, so nobody knows whether real
   scopes will hold enough readings for M1 to act. The table of section 7.7 says what "enough" is. In the built
   test worlds the median mixed scope has 39 readings after 100 days and the median sparse scope 9
   (EVALUATION_PLAN 5.2), and M1 moves about a fifth of the mixed scopes and almost none of the sparse ones.
   **The pre-data expectation** (EVALUATION_PLAN 5.4, recomputed on 2026-11-30 after three rulings on the
   worlds): a gain of 0.023 to 0.029 nats per reading over the unchanged system, 0.012 to 0.018 over the best
   single global value and 0.017 to 0.020 over the wrong-scope control, all above the minimum useful gain of
   0.005; probably behind a plug-in applied on every read; expected verdict "unsupported" or "inconclusive", most
   likely on the plug-in comparators or an unresolved downstream condition. The sample-size rule asks for about
   110 instances per primary family; the cap on n is a compute budget (40 CPU-hours for a look, at most 400
   instances per family, fixed from a timing pilot before any confirmation data is scored), so a look is
   expected to open unless the harness costs about three times the plan's guess. A larger n changes power, not
   what is estimated or any threshold. Before the rulings the expectation was a gain of 0.017 to
   0.036 over the unchanged system and a margin between -0.002 and +0.016 over the global value, with the global
   value the most likely failure. Two of the three rulings (changes in time rather than per reading; ranges per
   instance rather than per set) move the expectation towards the mechanism (EVALUATION_PLAN 5.5).
5. **The plain sentences for a scope without enough readings** (section 7.14) are a proposal; the owner confirms
   the wording before any surface shows it.

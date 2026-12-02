# Cognitive architecture audit (deliverable A)

Status: 2026-11-30. Wave 0 of the Metaplastic Cognitive System (MCS) programme, deliverable A of the directive's
section 24. Read-only discovery: four audits taken at `e4d17af` (the cognitive core; the Web Cortex; the
experimental record; the runtime and surfaces), merged here into one document and brought to the code at
`3beb6b7` (`main` = `origin/main`; branch `mcs` cut from it). Nothing in this document is built; it describes the
system as it stands.

What changed between the two commits: `2841c6c` ("Web research and files are on in the standard install") touched
`setup_cli.py` (the `nsf setup` step "files"), `instance/store.py` (`set_config` records who changed a setting and
stated-but-unchanged choices), `instance/checkpoints.py` (a restore carries who changed each carried setting),
`instance/cli.py`, `webcortex/state.py`, `webcortex/cli.py`, `artifacts/store.py`, `console/artifacts.py`,
`console/server.py` (one route: upload cancel) and the console's upload page. No cognition module changed: `beliefs`,
`executive`, `graphs`, `learner`, `imagine`, `governance`, `claims`, `consolidate`, `evolution`, `strategies`,
`background`, `resources` and the acceptance harnesses are byte-identical at both commits. Every line number below
is that of `3beb6b7`; references into the files that changed were re-read and corrected (section 14 lists them).
ADR line numbers (`adr:NNNN`, "ADR line NNNN") are those of `docs/architecture/ARCHITECTURAL_DECISIONS.md`; the
file changed only after line 6361, so every ADR line below 6361 is the same at both commits.

Paths are under `src/neuroscifi/` unless they start with `tests/`, `docs/`, `scripts/`, `deploy/` or `research/`;
`webcortex/` is sometimes omitted for files of that package where the context says so. Nothing was run except a
scratch individual in a temporary folder (two checks, named where used), `git show`, `grep` and line reads. No
sealed, withheld or unseen data file and no look-output file was opened; of the two ledgers only the fields
`commit`, `dirty`, `at`, `family`, `mechanism`, `split` were read. The owner's live individual was not read.

## How to read this

Labels are exactly the directive's seven (section 3):

| Label | Used here for |
|---|---|
| **implemented and empirically supported** | a correctness or invariant claim that named tests or a stated measurement establish. Never a cognitive gain measured only on simulated worlds |
| **implemented but experimentally limited** | built and tested, with a gain (if any) measured only on staged or simulated worlds, or narrow |
| **implemented and disabled** | built, off at the shipped defaults |
| **partially implemented** | pieces exist; the capability as asked does not |
| **architecturally absent** | no code |
| **unsupported by current evidence** | built or proposed, and its only measurements are negative, void or circular |
| **incompatible with established invariants** | would break an invariant the record enforces |

The runtime tables use short forms of the same seven: IES, IEL, ID, PI, AA, UE, INC. Negative and void figures
are quoted as recorded, with their source; nothing is upgraded. Where a test name is given it is a pin of the
behaviour, not evidence that it passes at `3beb6b7` (the suite was not run for this audit; the baseline lane records
the run).

Document abbreviations (all under `docs/`): FE = `genesis/FINAL_EVALUATION.md`; W0-W4 = `genesis/WAVE0..4.md`;
BR = `genesis/BENCHMARK_RESULTS.md`; RKA = `genesis/RECURSIVE_KNOWLEDGE_ASSESSMENT.md`; CB =
`quality/COGNITIVE_BENCHMARK.md`; ROAD = `genesis/IMPLEMENTATION_ROADMAP.md`; RA = `genesis/RESEARCH_ASSESSMENT.md`;
GAP = `genesis/COGNITIVE_GAP_MATRIX.md`; CL = `knowledge/CONTINUAL_LEARNING.md`; OB =
`quality/OMNIMIND_BENCHMARK.md`; OBF = `quality/OMNIMIND_BENCHMARK_FORMS.md`; FR = `omnimind/FINAL_REPORT.md`; BM =
`omnimind/BENCHMARKS.md`; HO = `quality/evidence/omnimind_heldout/README.md`; RKV =
`omnimind/RECURSIVE_KNOWLEDGE_VALIDATION.md`; `ev/` = `docs/quality/evidence/`; `ARCHITECTURE_AUDIT.md` =
`docs/acceleration/ARCHITECTURE_AUDIT.md`; `MONITORING.md` = `docs/web-cortex/MONITORING.md`; "l." = line. In the
record section, `cog/` = `src/neuroscifi/acceptance/cognition`, `omni/` = `src/neuroscifi/acceptance/omni`.

## 0. The facts that shape MCS most

1. **Beliefs are exact Bayesian posteriors recomputed from sufficient statistics on every read** (`beliefs.compute`
   `instance/beliefs.py:800`, `_assess` :700, `_infer` :579). Nothing about a belief is stored as authority
   (`belief_revisions` is an audit trail, ADR-006). A changed belief-model parameter is therefore retroactive over
   all history, and re-presenting a reading would count it twice; copies of one sample already count once
   (sections 2.1, 3).
2. **Exactly one quantity in the core adapts from outcomes**: the Laplace prior P(new setup) =
   (n_new+1)/(n_new+n_continue+2) (`beliefs.answer_prior` :1088; counters bumped in `executive.resolve`,
   `instance/executive.py:550`). In the Web Cortex, at the shipped defaults, only (a) the ADR-046 recalibration map
   (identity below 20 settlements of a kind; it only re-orders already-admitted autonomous candidates), (b)
   curiosity's always-on futility down-weight and (c) the provider circuit breakers (operational) adapt. The
   procedural provider weights are computed and read by nothing (`webcortex/evolution.py:1220-1221`, "Advisory
   only").
3. **The reading error 0.10 is a constant and is never estimated** (`beliefs.READING_ERROR` :57). "The acceptance
   calibration generates its data with the same 0.10" (`ARCHITECTURE_AUDIT.md:45`): learning it on those worlds
   would be circular.
4. **The predict → settle → learn chain is broken in nine places in the core** (B1-B9, section 1.3): "act" moves
   nothing and nothing links a decision to the readings that followed; graph forecasts are never stored or settled;
   kept what-if answers are never compared with what happened; lesion and coactivation results are read by nothing;
   the change detector's measured precision is display only.
5. **The research loop is a real but weak learner.** Held-out (lane F, 14 cycles, `correct`): no loop 0.574 /
   0.497, today's loop 0.631 / 0.571, a blind round-robin of the same budget 0.786 / 0.708, an oracle 0.957 /
   0.928; knowledge decays 0.875 → 0.438 and 0.854 → 0.463 (BR:290-338; RKA l.152-216). The record's verdict for
   "Learning" is "**no measured gain**" (BR §10 l.429). On the withheld learning-cycle worlds the loop beats no loop
   on every seed in 1 world of 3 and sits 0.17-0.26 below the blind round-robin (CB l.523-547).
6. **Most "outcomes" are the system grading itself.** Web predictions are settled by the same ADR-035 pipeline
   reading later pages; realised information gain is the entropy change of the system's own posterior
   (`webcortex/consolidate.py:1208-1210`); strategy reward is the system's own verification. Only owner decisions,
   later core readings, held-out data and benchmark truth are external (section 4.6).
7. **At the shipped defaults an unresolved relationship between two pages counts as independence, and every
   fallback fails open** (section 7). Held-out: 127 rows admitted below the two-root bar (40 false now), 4 own
   answers admitted, 142 of 612 well-supported true values not held, grouping precision 0.81, recall 0.20 (W4
   l.139-152); withheld: 110 (26 false), 2 own answers, 129 of 356 (W4 l.154-159). Every corrective rule is built
   and off; the derivation rule trades 127 → 99 rows below the bar for 142 → 207 true values lost and is recorded
   "not supported; do not turn on" (ADR-066).
8. **Simulated readings count exactly like observed ones in the beliefs.** `evidence.provenance IN
   ('observed','simulated')` is a label; the learning predicate filters only consent and first copy
   (`beliefs._LEARNING` :88). Scratch check (temporary individual, 6 reference readings each, at `e4d17af`; the
   module is unchanged): an 'observed' and a 'simulated' epoch give the identical posterior 0.96936 and the same
   decision `act`. Any replay or rehearsal that wrote the journal would become evidence.
9. **The evaluator is already separated and immutable, and two substrates exist that MCS must reuse.** Scoring rules
   are append-only by trigger, a candidate's rule version is frozen at learn, check (f) "beats no graph" is
   waivable by no rule (`instance/graphs.py:345`), and the benchmark package is imported by nothing in the product
   (`background.MEASUREMENT_ONLY`, `background.py:194`). The substrates: `imagine.sandbox` (`instance/imagine.py:73`,
   a bounded private copy, 512 MiB and 10 s) and the append-only improvement ledger with levels 1-3 (schema 18,
   `webcortex/strategies.py`: Thompson sampling, preregistered `MIN_EFFECT = 0.02`, a reward-hacking check, a
   withheld run required, coded owner reverts). Its gate has never opened: `ev/genesis_final_uses.jsonl` has 10
   lines and none evaluated `strategy_selection`.
10. **Every ordering lever measured so far is void against simpler schedules**: re-check order (14 orders, paired
    −0.031 to +0.022), salience attention (not exercised), allowance division (harm / unsafe; a blind round-robin
    beats every split by 0.09-0.26), learning progress (timer 0.139 → 0.126 bits per budget), idle re-check (−0.019 /
    −0.004). A blind equal-budget arm is mandatory for any scheduling mechanism (section 2.11).
11. **Background control is strong for web tasks and partial for local compute.** Quiet sits above every switch
    and `background.allowed` is the one runtime check; the research-task scanner sees only web-task origins and five
    entry points, while the wider launch-site scanner sees threads, processes and waiting loops (section 6.3). There
    is no single "may optional learning run now?" check (four separate calls, section 6.9); pressure only refuses new
    starts, nothing suspends running work, and only memory pressure decides. One research worker runs one task at a
    time. Since ADR-082 `nsf setup` turns research on its own on.
12. **Forgetting is a cascade plus a replay, with no per-table forget-rule registry**: no test fails when a new table
    lacks a rule (section 8). Scope names (`camera:<root>`, `partner:<root>`) are private names: any MCS record keyed
    by scope must be scrubbed or keyed by `root_digest`. Owner settings survive a restore only through
    `CARRIED_SETTINGS`; every web setting but `tick_admission` reverts to the archive's value.
13. **Relearning is scoped and owner-gated by design**: a confirmed change gives that scope alone a new hidden bit
    (`beliefs.py:9-16`, `executive._record_answer` :475), at most 6 segments. The system never relearns without the
    owner's confirmation.
14. **The imagined store is quarantined against the modules MCS would drive** (`beliefs`, `executive`, `evidence`,
    `graphs`, `learner`, `recall`, `memory`, `datasets` may not read it:
    `tests/webcortex/test_imagined_quarantine.py:117-125`).
15. **Predictions are binary, never move a belief and carry no mechanism or version field**; the Brier score of
    stated knowledge confidence on the withheld cycle worlds is worse than a constant forecast in all three (0.250 /
    0.323 / 0.282 against 0.248 / 0.218 / 0.239, CB l.534).
16. **The withheld sets the project owns are spent, and every harness is synthetic.** Learning-cycle withheld worlds:
    3 looks; source withheld worlds: 2; the counterfactual withheld family: 5. Held-out was "written by the same
    author with the same generator as development: weakly independent" (W4 l.437). No harness has backward or
    forward transfer, a forgetting rate or a confidence interval; the minimum visible effect is the baseline's
    between-seed sd on 3-4 seeds; held-out horizons stop at 14 cycles (16 for the rate worlds).
17. **Model weights are guarded and absent by design** (`evolution.model_adaptation_guard`,
    `webcortex/evolution.py:1264`; `strategies.OUT_OF_SCOPE` levels 4-5, `webcortex/strategies.py:52`).
18. **Runtime facts that bind MCS**: the core install needs numpy, zstandard and segno only; the only CuPy path is a
    lab probe (CPU wins at batch 1, GPU at batch 64); one status record feeds every surface
    (`self_description.build`); instance settings change from the CLI only; the MCP tool set is frozen at six by a
    test; Pocket has no owner scope; Presence's 20 activities are all emitted from real rows.

## 1. The lifecycle

The directive's chain (stimulus → perception → representation → prediction → reasoning → decision → action →
observation → feedback → learning → validation → persistence → next cognition) as the code runs it, first in the
core individual, then in the Web Cortex. Triggering in the core: nothing runs on its own. The sweep runs lazily
before CLI commands, on every console POST and at most once a minute on a GET; `observe` does not call
`decide`; decisions are pulled by the CLI, the console or acceptance.

### 1.1 The core individual

| Step | Where | Data contract / tables | Status and label |
|---|---|---|---|
| Stimulus / reading | Owner records a bit: `nsf observe` (`cli_evidence.py`), console `POST` → `evidence.observe` (`evidence.py:144`; console `server.py:162`). No sensor path: birth record encoder `manual-bit-encoding`, `externally_trained: False` (`store.create`, `instance/store.py:724`). `lab/sensory.py` is a synthetic bench "imported by nothing" (`ARCHITECTURE_AUDIT.md:55`). | `evidence(seq AUTOINCREMENT, id UNIQUE, epoch, channel camera/word/reference, action 0/1, bit 0/1, root, sample_id, actor, consent learn/memory_only, provenance observed/simulated, acquired_at, recorded_at, retention standard/promoted, expires_at)` (schema v1 :179). Idempotent on id; tombstoned id is `Gone` forever (:155). | Perception: **architecturally absent** (owner-declared bits). Journal: **implemented and empirically supported** (`tests/instance/test_evidence.py`, `test_governance.py::test_forget_leaves_only_a_tombstone`). |
| Representation | Corrected reading `bit XOR action`; hidden bits w (mechanism), s_r per camera root, t_p per partner, uniform priors; reference roots grouped with fixture polarity integrated out (`beliefs.py:1-16`, `lab/source_groups.group_log_likelihood`). Tallies are SQL aggregates over journal + `evidence_consolidated` (`_aggregate` :491, `_not_counted` :191). | No stored representation: computed on read (ADR-006). | **implemented and empirically supported**: `test_scope_learning.py::test_segmented_inference_equals_brute_force_enumeration`, `test_beliefs.py::test_legacy_parity_on_randomised_sequences`. |
| Prediction | (a) change detector: score of "readings since τ fit a flipped bit" (`_detect` :837); (b) earlier-setup match (`match_epochs` :1101); (c) exact predictive P(next reading) (`imagine._predictive` :203), EIG (`information._eig_parts` :84); (d) graph one-step prediction committed before the outcome (`recall.run` :47, `lab/context_recall.GraphRecall`); (e) multi-step graph forecast (`forecast.forecast` :150). | Only (a)/(b) leave records, and only as owner questions (`pending`). | See section 5.1. |
| Reasoning | Exact enumeration of 2^M mechanism-segment assignments, M ≤ 6 (`_infer` :579). Change score = log marginal gain − log(#changepoints tried) (`_detect` :895). | — | **implemented and empirically supported** (exactness tests above). |
| Decision | `executive._policy` (:115), first match of rules 1-7 (+4b); rule version `InstanceConfig.executive_rule` "rules-v1" (opt-in "information-v1", `information.information_policy` :161). Ask budget (`_decide` :253). | `decisions(id, epoch, state_version, decision act/observe/ask/test_reference/defer, scope, reason, created_at)` (schema v1 :211); `pending(kind ask/test_reference/calibrate/new_context, scope, question, created_at, resolved_at, resolution)` (:206). Written only with `record=True` (CLI `nsf decide --record`, console `server.py:152`). | **implemented and empirically supported** (22 tests in `test_executive.py`, e.g. `test_rule2_clear_change_asks_to_calibrate_that_scope`, `test_ask_budget_turns_the_fourth_new_question_into_defer`). |
| Action | `act` = the text "test a new action and check its observed consequence" (`beliefs.LEGACY_ACT_TEXT` :72). Nothing is actuated; the owner acts and records the next reading. | No link from a decision or pending row to the evidence that followed (evidence has no decision/pending column). | Actuation: **architecturally absent** ("act is a recommendation in text: nothing is actuated", `ARCHITECTURE_AUDIT.md:44`). Action-conditioned belief model: **unsupported by current evidence** (ADR-052; `imagine.py:19-22` declines it). |
| Observation | Next `evidence.observe`; owner answers via `executive.resolve` (:502). | `changepoints(epoch, scope, since_seq, pending_id, created_at, confirmed)` (v3 :287); `epoch_links(epoch, source_epoch, segments JSON, pending_id)` (v4 :296); counters `teacher_interventions`, `epoch_answers_continue/new`. | **implemented and empirically supported** (`test_scope_learning.py::test_resolve_confirm_validation_and_idempotence`). |
| Feedback | Owner confirm → new segment for that scope only; reject → scope suppressed until 3 new events (`MIN_AFTER_CHANGE` :64); "continue there" → pooled source segments (`_linked_tallies` :390); answer counts → `answer_prior` (:1088). | as above | **implemented and empirically supported** for the mechanics (`test_confirmed_remount_relearns_only_the_camera`, `test_rejected_change_is_quiet_until_three_new_events`, `test_continue_there_starts_from_the_earlier_calibration`). |
| Learning | Beliefs: none stored (recomputed). Graphs: owner-triggered `graphs.learn` (:205) → `learner.fit` (:129) + `pack` (:146). | `graph_revisions` (v1 :234), `graph_lineage`, `datasets` (v1 :226). | Belief learning = exact counting (no rate). Graph learning: **implemented but experimentally limited** (simulated datasets only; "The CLI and console can feed it simulated datasets only", `ARCHITECTURE_AUDIT.md:47`). |
| Validation | Graph promotion gate `graphs._gate` (:287), checks (a)-(f) under the candidate's frozen rule. Beliefs: no validation step (fixed model; posterior exact under it). | `graph_revisions.decision` JSON; `scoring_rules` (v1 :217). | Gate: **implemented and empirically supported** (32 tests in `test_graphs.py`; ADR-045 measured table). Belief-model validation against outcomes: **architecturally absent**. |
| Persistence | One SQLite file per individual (WAL, `secure_delete=ON`, `recursive_triggers=ON`, `store.connect` `instance/store.py:254`); forward-only migrations (`schema.migrate` :1083); state version counter (`store.bump_state_version` :353); expiry + consolidation (`governance.sweep` :709); checkpoints (`checkpoints.create/restore`). | `counters`, `meta(config, birth)`, `belief_revisions`, `evidence_consolidated` (v14 :630), `checkpoints`, `deletion_log`. | **implemented and empirically supported** (`test_migrations.py`, `test_consolidation.py`, `test_checkpoints.py`). |
| Next cognition | Next `decide` recomputes beliefs from the journal + consolidated readings + confirmed changes + links. | — | closed for beliefs; open for everything listed in section 1.3. |

### 1.2 The Web Cortex

Evidence base: `webcortex/orchestrator.py` (its module docstring, lines 1-87, is the authoritative stage map),
`consolidate.py`, `knowledge.py`, `claims.py`, `evolution.py`, `predictions.py`, `recheck.py`, `premises.py`.
Runtime stimuli outside the two: voice sessions (`voice/state.py`), Pocket requests, console requests.

| # | Stage | Where (file:line, function) | What is decided, by what rule | Persisted in |
|---|---|---|---|---|
| 1 | Question | `orchestrator.submit` :384, `prepare` :446, `insert` :502 | origin recorded; `USER_ORIGINS` :105 (`console, cli, voice, pocket, pocket-voice, owner, mcp`) + `refresh-owner:` prefix = a person is waiting; everything else (`curiosity`, `refresh:<id>`, `monitor:<id>`, `learner`, `bench`) is autonomous (`is_autonomous` :522) and is clamped to the daily allowance at submit (`_clamp_autonomous` :555). Identical queued/running submission is deduplicated (`duplicate` :430). | `web_tasks` (schema.py:320), `web_events` (:336) |
| 2 | Intent | `intent.assess` (intent.py:523) -> needs_web at intent.py:677-689; `intent.plan`, `refine` | deterministic cue tables, **no model** (intent.py:1-17, ADR-022). Web skipped only for arithmetic, a stable definitional question, or a question with no recency/verify/technical/scientific cue answered by "fresh, uncontested" knowledge (intent.py:679-684). Mode (one of `types.MODES`, 9 modes) and freshness class chosen by cues; budgets per mode `config.MODE_BUDGETS` (config.py:32-42) clamped to `budget_ceiling`. | checkpoint `assessment` |
| 2b | Memory answer check | `_Run.memory_check` orchestrator.py:867-892, `memory_gate.confirm` | with a configured answer model and `memory_check=True` (config.py:105) each chosen item must state the answer to exactly what is asked; can only send a question **to** the web, never the reverse (memory_gate.py:1-15; measured 86/96 true answers accepted, 1/288 wrong-property accepted vs lexical 64/96 and 94/288, memory_gate.py:4-8). Retrieval: `knowledge.query` knowledge.py:279 (BM25, optional semantic rerank, semantic.py, off by default `SemanticConfig.enabled=False` semantic.py:77). | decision event |
| 3 | Discovery | `_Run.discover` :895, `search` :968, `ProviderRegistry` (search.py:337) | privacy-screened queries (`screened` :1036; owner-approved disclosure only for the task's own objective), provider fan-out with per-provider circuit breakers (search.py:9-12, `Breaker(failure_threshold=3, cooldown=300.0)` search.py:210; `HEALTH_WINDOW=6h` :65) | `web_strategies` row `registry` (provider health, `services.persist`) |
| 4 | Fetch | `_Run.read` :1493, `prefetch` :1724, `fetch` :1222, `escalate` :1331 (rendering), `crawl` :1791, `follow` :1909 | up to `CANDIDATE_FACTOR=3` x max_pages candidates (:115); read in order until max_pages succeed; `read_ahead=4` (config.py:143) for owner tasks, 1 for allowance-bound tasks; robots and private-address block are constants (config.py:10, 25); quarantine of instruction-like content. | `web_sources` (:344), public cache |
| 5 | Extraction | `_Run.evaluate` :2051 -> `claims.extract_claims` claims.py:1037 | rule-based sentence extraction, `MIN_WORDS=6`, `MAX_WORDS=80` (claims.py:48-49), at most 8 claims per doc; by salience when the objective names no topic (`by_salience` :2109). Packages of another ecosystem set aside (RT-W-04, :2063-2069). | `web_claims` (:355) |
| 6 | Claims, independence | `claims.stamp_origins` claims.py:1277 (called :2083-2086 with `attribution_independence`, `origin_grouping`, `source_derivation`, `emitted.derivation_hook`), `claims.cluster` :2324, `claims.score` :2347 | copies of one story are one source (ADR-035), see section 7 for the full independence rules | `web_claim_links`, clusters in checkpoint |
| 7 | Verification | `claims.verification_state` claims.py:171-189, `CATEGORY_POLICY` :102-126, `evolution.cluster_verdict` evolution.py:88 | six states `VerificationState` :129-135: supported / disputed / insufficient / conflicting / temporally_unresolved / not_evaluated. **supported** = no contradicting group and (>= `min_groups` (2 in every category) independent agreeing groups with posterior mean >= `VERIFICATION_MIN_CONFIDENCE=0.72` (:99), or a direct authoritative record: `registry` for time_sensitive/registry, `official` for stable/historical). **disputed** = contradicting groups outnumber supporting and weight >= `DISPUTE_WEIGHT_RATIO=1.5` x (:100). Time-sensitive: undated sources do not count (`undated_factor: None`) and only evidence dated inside the window decides (`timeframe: True`). Interpretive claims are never evaluated (`evaluated: False`). Weights: `RELIABILITY_PRIMARY=0.9`, `SECONDARY=0.8`, `STALE_FACTOR=0.5`, `UNDATED_FACTOR=0.75`, Beta(1,1) prior (claims.py:67-72). | verdict on cluster, `web_knowledge.verification` |
| 8 | Synthesis | `_Run.synthesize` :2124 -> `synthesis.synthesize` synthesis.py:1757, `claim_state` :1745, `context_pack` :2115 | extractive report (quotes are the evidence of record); sense separation (`sense.py`: sources of another sense of the name are read, never cited); `set_aside` sources never feed knowledge (T1-07). | `web_tasks.result` |
| 8b | Model answer + guard | `_reason` :2736 -> `reasoning.apply` reasoning.py:3263, `guard` :3012, `_critique` :3251 | a configured model writes sentences **only** from the verified bundle; `guard` (rules, not the model) rejects any sentence citing outside the bundle, upgrading a state, inventing a number/unit, saying more than its claims (reasoning.py:30-60). `SUPPORTED_STATES={"supported"}` :109. "model text never becomes knowledge" (reasoning.py:6). | `report.reasoning` |
| 9 | Proposal of knowledge | `consolidate.run` consolidate.py:1755-2051 | order: drop set-aside claims -> drop adversarial-source claims -> (echo checks if on) -> verdict -> contested => owner question + research opportunity (hypothesis) -> not eligible/not supported => held + hypothesis (`_research_opportunity` :1427, at most `MAX_NEW_HYPOTHESES_PER_TASK=5` :70) -> same key, same values => `_strengthen` -> conflict/series => `temporal.supersedes` -> new version only if newer **and** `_meets_bar` -> otherwise `_contradict` and ask. `_meets_bar` :615-632: state supported, no contradiction, and for corroboration `auto_provisional_min_sources=2`, `auto_provisional_min_confidence=0.72` (config.py:149-152; "can only raise the ADR-035 bar"). New rows are only ever `provisional` (docstring :28-37), provenance `verified_conclusion`. `user_asserted` rows are never superseded by web evidence (:1949-1952). | `web_knowledge` (:377), `web_feedback` (:421), `web_hypotheses` (:456), `pending` |
| 10 | Owner acceptance | `knowledge.decide` knowledge.py:464 (the one transition), `apply_review` :583 via `instance/executive.py:531-547` (`nsf resolve`), `review` :687 (counts `teacher_interventions`) | provisional/stale/accepted/rejected -> accepted or rejected; revision of an earlier decision recorded; owner's rejection is permanent for those values: `_rejected_before` consolidate.py:1164 holds them ("owner rejected this before"). The question budget: `max_web_questions_per_task=3`, `max_open_web_questions=10`, `web_question_stale_days=30` (config.py:156-161). A disagreement the owner decided is never asked again (`knowledge.contested_decision` :524, RT4-05). | `web_knowledge.status/note`, `pending` |
| 11 | Evolution / supersession / revert | consolidate.py:1964-1996 (new version, old row `superseded`, `valid_until`, `superseded_by`, `supersedes` link, `reversed` feedback); rule path `_replace_by_rule` :1660 only with `supersession="independent"` (default `"ask"`, config.py:269); `knowledge.replacements` :823, `knowledge.revert` :844 | under the default "ask", a refresh whose newer value conflicts with a held item records a contradiction and asks the owner; **it never revises** (ADR-061 D3). A newer conflicting cluster supersedes without asking only when it is newer (`temporal.supersedes` temporal.py:536) **and** meets the provisional bar; with "ask" this happens only through the non-contested path (a supported, uncontradicted cluster). | `web_knowledge`, `web_claim_links` |
| 12 | Re-check | `predictions.check_due` predictions.py:149 (due "still holds" refreshes, `MAX_REFRESHES=5` :27), `recheck.run` recheck.py:256 (`idle_recheck=False`, config.py:205), `premises.after_consolidation` premises.py:207 | every new provisional item gets a "still holds at next refresh" prediction due after its freshness TTL (`orchestrator._predict` :3063; `temporal.FRESHNESS` temporal.py:24-37: breaking 3 h, volatile 2 d, release 7 d, scientific 30 d, stable 365 d). Premise marks (`premise_recheck=True`) are display-only unless `idle_recheck` is on. | `web_predictions`, `web_rechecks`, `web_premises` |
| 13 | Later use | `knowledge.query` in the next task's discovery (orchestrator.py:898); `inference/tools.py:116` `_knowledge_query` (the model's memory tool); `memory` answers mark provisional items (`_mark_knowledge_status` :3032); `internal_state.py`, `self_description.py`, `readiness.py` read counts | answers from memory never present provisional as accepted (uncertainty line, :3053-3056) | — |

Tests that pin the lifecycle rules (tests/webcortex unless noted): `test_consolidate.py::
test_two_independent_agreeing_sources_become_provisional_with_a_question` (:80), `::test_owner_floors_raise_the_adr035_bar`
(:135), `::test_newer_conflicting_value_supersedes_with_a_new_version` (:158), `::test_contested_cluster_becomes_a_question_not_knowledge`
(:194), `::test_later_statement_of_a_series_updates_and_an_older_one_is_held` (:215), `::test_claims_from_adversarial_sources_are_held_never_provisional`
(:236), `::test_web_questions_respect_the_per_task_and_global_budget` (:301), `::test_new_knowledge_after_reject_or_archive_takes_the_next_version_and_rejection_stands`
(:371), `::test_the_owners_answer_to_a_disagreement_is_not_asked_again_by_later_tasks` (:440),
`::test_an_off_subject_sources_claims_never_become_knowledge_questions_or_hypotheses` (:793);
`test_evolution.py::test_raw_evidence_provisional_claims_verified_conclusions_and_user_assertions_stay_distinct` (:98),
`::test_web_evidence_never_supersedes_a_user_asserted_fact` (:115), `::test_an_owner_assertion_supersedes_web_knowledge_with_a_new_version`
(:126), `::test_model_adaptation_needs_authorisation_isolated_evaluation_and_rollback` (:328);
`test_knowledge.py::test_review_accepts_once_and_closes_the_question` (:42), `::test_reject_and_superseded_items_cannot_be_reviewed`
(:62), `::test_owner_refresh_is_not_autonomous_but_prediction_refresh_is` (:135); `test_orchestrator.py::
test_fresh_accepted_knowledge_answers_without_the_web` (:237), `::test_memory_answer_marks_provisional_knowledge_and_logs_extract_and_synthesis`
(:436); `test_claim_verification.py::test_a_syndicated_copy_counts_as_one_independent_source` (:186),
`::test_a_superseded_current_claim_is_disputed_by_timely_evidence` (:141); `test_contradictions.py::
test_the_same_fact_in_other_words_is_reported_but_not_merged` (:260), `::test_the_owners_assertion_is_contradicted_by_meaning_never_changed`
(:302); `tests/acceptance/test_wave3_s.py::test_supersession_ships_off_and_its_values_are_checked` (:126),
`::test_with_the_rule_on_a_newer_value_from_independent_outlets_replaces_the_item_and_is_marked` (:137),
`::test_revert_refuses_what_the_rule_did_not_make_and_a_second_revert` (:152); `test_knowledge_evolution.py::
test_a_restore_keeps_the_owners_revert_in_force` (:745).

### 1.3 Where the chain is broken

In the core: a result recorded that nothing reads, a prediction never settled, or a display only.

| # | Break | Evidence |
|---|---|---|
| B1 | "act"/"observe"/"test_reference" decisions are never settled: no record says whether the recommended reading arrived or reduced uncertainty. `test_reference` questions end only as "resolved by evidence: the executive now recommends …" (`executive._decide` :268-275) or expire after 7 days (:261-265). `precision()` counts them as "withdrawn"/"expired", never as right or wrong (:405-410). | `executive.py:261-275, 377-427` |
| B2 | The change detector's alarms are settled (owner confirm/reject → `changepoints.confirmed`), and their precision is computed, but **display only** ("nothing reads it back and nothing is written", `precision` docstring :378); `CHANGE_THRESHOLD = log(19)` is never adapted. Measured alarm precision on staged lifetimes with a truthful simulated owner: 0.91, 0.67, 0.68 (22, 30, 28 alarms) for seeds 0-2 (`docs/web-cortex/MONITORING.md:101-104`). | `executive.py:377`, `beliefs.py:62` |
| B3 | Graph forecasts (`forecast.forecast` :150) are returned, labelled `provenance.SIMULATION`, and **never stored, never settled** ("Everything here is read-only computation… nothing is written", `forecast.py:24-25`). | `forecast.py` |
| B4 | Kept imagination answers (`imagine.keep` :468 → `imagined.record`) have an outcome slot, but **no core code fills it**: `imagined.observe` is called only by `webcortex/scenarios.py:181` and `artifacts/produce.py:1024`. | grep of callers |
| B5 | `graph_effects` rows from `lesion` (:640) and `functional_map` (:691) are written and **read by nothing** in the product except the deletion paths (`governance.forget_dataset` :612, `_UNFINISHED` :642, `checkpoints._replay`). `functional_map` proposes routes "a hypothesis for learn/lesion to test" (:700-701) with no record of any test. | grep `graph_effects` |
| B6 | `recall.run` (:22) commits each one-step prediction before the outcome and selects a graph by rolling error — the one error-driven selection in the core — but it runs **offline on stored datasets only** ("Not connected to live decisions", `ARCHITECTURE_AUDIT.md:48`); its "unknown_context" verdict only opens `pending(kind 'new_context')` (:84-91), which `resolve` can only close; no code creates a context from it. | `recall.py`, `executive.py:267` |
| B7 | `decisions` is read only by `self_description._executive_recorded` (:455) and `information.report` (:233, habitual share); `belief_revisions` only by `explain` (:1262), `record_revision` (:1295, MAP signature diff) and scrub/replay; counters (`teacher_interventions`, `repeat_views`, `encoder_exposure:*`, `replay_updates`) only by `store.inventory` "development" (`instance/store.py:900-901`). Note `replay_updates` is a misnomer: it is bumped by graph learn/evaluate/promote/lesion/coactivation/recall (`graphs.py:261,282,437,684,744`, `recall.py:92`), not by any replay. | grep |
| B8 | `information.processing` "habit_applies: False" when a linked epoch shows a suspected change (:217-220) is display only; it does not unlink or re-ask. | `information.py:209` |
| B9 | `internal_state._prediction_errors` (:181) counts web prediction errors and open `calibrate` questions — display only. | `internal_state.py:181-191` |

In the Web Cortex:

Feedback that **does** change later behaviour today (at shipped defaults):

1. **Owner decisions** (external outcome): a rejection permanently holds the same values for that key
   (`consolidate._rejected_before` :1164; also through meaning-pairing, test_contradictions.py:324); an answered
   disagreement is never asked again (`knowledge.contested_decision` :524); acceptance moves status only.
2. **Verified re-observation** strengthens (`_strengthen` :1521: `last_verified_at`, supporting claims, sources;
   `web_feedback.effect='strengthened'`) or supersedes (new version). Confidence of the item is the scorer's
   cluster posterior, recomputed from evidence, not a learning rate.
3. **Futility down-weighting in curiosity** reads `web_feedback` (curiosity.py:21, :103, :141): subjects whose
   last looks changed nothing are researched less (on by default; the learning-progress variant is OFF, see section 2.9).
4. **Due predictions** queue refreshes (`predictions.check_due`), and a failed prediction marks dependents to
   re-check (`premises.failed_prediction` premises.py:182) - display-only unless `idle_recheck`.
5. **Calibrated forecasts** (ADR-046, `calibrated_forecasts=True`, config.py:171): settled predictions of a kind
   re-map that kind's stated probabilities, but only to **rank** already-admitted autonomous investigations, "never
   to admit or refuse one"; identity until 20 settled forecasts of the kind (config.py:166-170).
6. **Provider health** (operational, not cognitive): breaker state persisted in `web_strategies.registry` and
   reloaded (services.py:8, :99).

Recorded but **not** fed back into any decision at defaults:

- **Mode outcome statistics** `state.record_mode_outcome` (state.py:720-732, written in the task's final transaction
  orchestrator.py:2685): runs per status and total requests/pages/bytes per mode in `web_strategies` `mode:<mode>`.
  Readers: `reflection.py:139` (display) and `strategies.py:90` (labelled `self_reported`, shown but not used as
  reward; strategies.py:7: reward only from outside evidence). Mode choice stays `intent.assess`'s cue rules.
- **web_feedback.info_gain** is the entropy reduction of the system's **own** posterior (`_bits_gain`
  consolidate.py:1208-1210): a self-referential signal. It feeds curiosity futility and `evolution` metrics, not
  verification.
- **Monitoring record** (`answer_monitoring=True`): `report["monitoring"]` is display-only (orchestrator.py:2789-2808;
  "changes no verification state, answer or knowledge").
- **Guard rejections, memory-gate refusals, sense separations, extraction failures**: logged per task (events,
  report), never aggregated into a policy.
- **Procedural research-policy weights** (ADR-038 decision 7: "advisory provider weights from verified yield, at most
  0.1 per step, in [0.5, 1.5], logged as snapshots, and reversible"; `evolution.py:1177-1260`, snapshots in
  `web_metrics` kind `procedural`): "Procedural weights are advisory: wiring them into provider selection is a later
  owner decision" (adr.md:447). No reader changes provider selection with them.
- **Verification thresholds, independence rules, freshness TTLs, question budgets**: constants or owner settings;
  nothing adapts them from outcomes.

Where the loop is **structurally open** (the Genesis diagnosis):

- Under `supersession="ask"`, "a contested refresh never revises a stale item without the owner's answer"
  (docs/genesis/COGNITIVE_GAP_MATRIX.md:128; of 79 due refreshes on development, 20 ended contested,
  docs/genesis/BENCHMARK_RESULTS.md:320-321).
- The timer's loop recovers only part of what a blind schedule recovers. Held-out lane F, 14 cycles, metric
  `correct` (docs/genesis/BENCHMARK_RESULTS.md:290-312): no loop 0.574 / 0.497; **today's loop 0.631 / 0.571**;
  blind round-robin, same budget, majority read 0.786 / 0.708; oracle 0.957 / 0.928. Knowledge decays over the
  cycles 0.875 -> 0.438 and 0.854 -> 0.463 (BENCHMARK_RESULTS.md:299-300). "The loop slows decay; it does not make
  knowledge better cycle over cycle, and no mechanism measurably adds to it" (:337-338).
- On the withheld learning-cycle worlds (docs/quality/COGNITIVE_BENCHMARK.md:523-545): baseline 0.465 / 0.286 /
  0.323, beating no loop on every seed in only 1 world of 3 (+0.042 / -0.025 / +0.012), 0.17 to 0.26 **below** the
  blind round-robin (0.636 / 0.541 / 0.537), and **own-output versions admitted 4 / 6 / 6, wrong-story versions
  2 / 17 / 12, one-origin rises 0 / 0 / 1** at the shipped defaults (:535), while all 120 held-out runs had 0.
- Brier of stated knowledge confidence on lane F held-out: 0.186 / 0.208 against a constant's 0.199 / 0.219
  (BENCHMARK_RESULTS.md:343); on the withheld worlds 0.250 / 0.323 / 0.282 against a constant's 0.248 / 0.218 /
  0.239 (COGNITIVE_BENCHMARK.md:534): **worse than a constant forecast in all three withheld worlds**.

Label of the loop as a whole: **implemented but experimentally limited** (each stage is implemented and tested; as a
learning loop it beats no loop on held-out but not on 2 of 3 withheld worlds, sits below an equal-budget blind
schedule everywhere, and does not improve across cycles).

## 2. Learning mechanisms and every parameter that governs them

### 2.1 Belief updates

- **Model**: exact posterior over binary hidden bits with uniform priors; camera/word readings Bernoulli with
  error 0.10; reference roots with fixture flip 0.15 and error 0.10 (`beliefs.py:1-8, 57-59`; `store.PRIORS` store.py:61
  documents the same numbers in the birth record, but `beliefs` reads its module constants, never the birth record).
- **Exact, not approximate**: `_infer` (:579) enumerates `itertools.product((0,1), repeat=segments)`; conditional
  factor posteriors via log-sum-exp. Pinned by `test_scope_learning.py::test_segmented_inference_equals_brute_force_
  enumeration` and `test_beliefs.py::test_legacy_parity_on_randomised_sequences` (parity with the prototype's float
  sums, `_legacy` :635).
- **Computed on read**: `compute()` → `_assess()` (:700) on every call; `record_revision` (:1289) inserts a
  `belief_revisions` row only when the MAP signature (mechanism, identifiability, each sensor/partner MAP) changes —
  an audit, not a cache. Governance always records a post-deletion revision (`governance._remove` :393-404).
- **Cost** (ADR-044 measured, `docs/architecture/ARCHITECTURAL_DECISIONS.md:1197-1250`, `accel_consolidation_cost.
  json`): `compute()` 2.06 ms (200 raw), 6.72 ms (10k), 55.17 ms (100k raw) / 23.99 ms (100k consolidated); at
  1,000,000 sampled readings 0.45 s (each sample once) to 0.79 s (each twice). Every decide and belief read pays it.
  An MCS evaluator that recomputes beliefs per candidate must budget this.
- **Identifiability**: `IDENTIFIABLE_MARGIN = .37` (:60): |p − .5| ≥ .37, i.e. p ≤ .13 or ≥ .87.
- **Retroactivity (code inference)**: `_bernoulli` (:317) and `_reference_ll` (:569) read `_LOG_HIT/_LOG_MISS/
  _LOG_KEEP/_LOG_FLIP` at call time; `_group_values` (:322) is `lru_cache`d. A changed constant changes every past
  posterior, every `explain`, and makes stored `belief_revisions` summaries disagree with recomputation. There is no
  per-scope or per-epoch model parameter: a plasticity profile for beliefs would need a new, versioned, per-scope
  parameter record read by `_assess`, and would break the legacy-parity test by construction.

Label: **implemented and empirically supported** (exactness and invariants). Fit of the fixed noise model to any real
channel: **unsupported by current evidence** (never measured; acceptance data generated with the same 0.10).

### 2.2 Epochs, change detection, scoped relearning, epoch matching, the answer prior

- **Epochs**: `epochs(name, created_at, note)`; `evidence.start_epoch` (:70). A calibration context; forgetting an
  epoch removes its rows, revisions, decisions, questions, changepoints, links, context and streams
  (`governance.forget_epoch` :492, `drop_epoch_rows` :300).
- **Change detection** (`_detect` :837, doc `detect_change` :909): single-factor changepoint over the last
  `CHANGE_WINDOW = 64` learning readings (:61, raw and consolidated, `_window` :817); each candidate needs ≥1 affected
  event before τ and `MIN_AFTER_CHANGE = 3` after (:885); penalty `log(tried)` (:895); suspected when penalised gain
  > `CHANGE_THRESHOLD = log(19)` ≈ 2.944 nats (:62, ADR line 27 "a log(19) threshold"); ambiguous when runner-up within
  `AMBIGUITY_MARGIN = 1.0` nat (:63). Rejected scope suppressed until 3 new events (:875). Tests:
  `test_beliefs.py::test_change_in_one_camera_root`, `::test_symmetric_change_is_ambiguous`,
  `::test_change_detection_uses_last_64_learning_events`, `::test_too_little_post_change_evidence_is_not_suspected`.
  Label: **implemented but experimentally limited** (alarm precision 0.91/0.67/0.68 on three staged seeds with a
  simulated truthful owner, `MONITORING.md:101-104`; no false-alarm rate on real use; threshold "declared", not fitted).
- **Scoped relearning** (`executive.resolve(confirm=True)` :502 → `_record_answer` :475 → `changepoints`): the scope
  gets a new hidden bit from `since_seq`; everything else keeps pooling; mechanism becomes piecewise, ≤ 6 segments
  (`MAX_MECHANISM_SEGMENTS` :66, refused at :490-493 and :361). With no confirmed change the arithmetic equals the
  unsegmented model operation for operation (`test_without_changepoints_results_equal_the_per_event_code_exactly`).
  Label: **implemented and empirically supported** (mechanics, staged); owner-gated by design.
- **Epoch matching / continue there** (rule 4b, `executive._match_rule` :82; `beliefs.match_epochs` :1101,
  `_candidate` :959): last `MATCH_EVENTS = 12` readings (:67) of the new epoch scored under each earlier epoch's best
  segment configuration (with log(#segments) penalty) vs a new setup; optional population-stream dynamics term
  scored under the earlier epoch's active graph with its validation MSE as Gaussian variance (`_graph_dynamics`
  :1068); asked only when posterior ≥ `MATCH_POSTERIOR = .75` (:70, "Declared before measurement", :68-69), once per
  (epoch, E). Tests: `test_segment_candidates_recognise_the_setup_before_a_confirmed_remount`,
  `test_without_references_a_candidate_gains_at_most_a_factor_two_per_root`, `test_near_duplicate_panels.py`,
  `test_panel_dynamics.py`. Label: **implemented but experimentally limited** (staged only).
- **The one outcome-adapted quantity**: `answer_prior` (:1088): P(new setup) = (n_new+1)/(n_new+n_continue+2) from
  counters `epoch_answers_new/continue` bumped on each owner answer (`executive.py:550`). A Laplace estimate,
  unbounded in count, no forgetting/decay, survives forgets of epochs (counters are not scrubbed). Test:
  `test_rival_epochs_share_the_prior_mass`. Label: **implemented but experimentally limited** (its effect on match
  quality is not measured anywhere the audit found).

### 2.3 The executive's rules and the ask budget

Rule order (`executive.py:3-34`, `_policy` :115): 1 writes paused → defer; 2 clear change → ask `calibrate`; 3
ambiguous change → `test_reference` if reference evidence else ask; 4 no learning evidence → observe; 4b earlier
setup matches → ask `epoch:E`; 5 mechanism unidentifiable → `test_reference`; 6 partner with ≥ `MIN_PARTNER_WORDS = 4`
(:45) words still ambiguous → ask; 7 act. Suppression after an answer: `_answered` (:67), 3 new events of the scope
past the question's "(evidence through #H)" horizon.

| Parameter | Value | Kind | Source |
|---|---|---|---|
| `ask_budget_per_epoch` | 3 | owner setting (`nsf config --ask-budget`, 0..1000) | `store.py`:75, `_SETTABLE` :375 |
| `ask_budget_window_seconds` | 7 d (0 = whole epoch) | owner setting (0..100 y) | store.py:78, :376; fallback `_ask_window` :218 |
| `QUESTION_TTL_SECONDS` | 7 d | constant | `executive.py:46`; expiry at `_decide` :261 |
| `MIN_PARTNER_WORDS` | 4 | constant | :45 |
| `executive_rule` | "rules-v1" | owner setting, choice of `RULE_VERSIONS = ("rules-v1","information-v1")` | store.py:116, :421; a damaged value reads as rules-v1 (from_json :177) |

Budget conversion: an ask needing a new pending row once `asks_used >= budget` in the window becomes defer
(:253-256); the window counts every question asked, answered or not (:26-27). A failing information-v1 decides by
rules-v1 and says so (`rule_error`, :175-186). Tests: `test_executive.py` (22), `test_information.py::
test_information_v1_still_honours_the_ask_budget`.

### 2.4 information-v1 and the decision display (ADR-051)

`information.py`: exact EIG (bits) of the next `READINGS = 3` readings per subject (:41), times `p_informative`
(posterior that a reporter is model-like rather than a coin, prior `P_INFORMATIVE = 0.5` :42, per mechanism segment
:106-118); information-v1 replaces rules 5-7 by "the subject with the greatest score ≥ `MIN_SCORE = 0.01` bits"
(:43, "chosen on development"), partners asked only while ambiguous by rule 6's test.
- Display (`decision_information`, default true, store.py:117): shown beside every decision, never changes it
  (`test_the_display_never_changes_the_decision`).
- Measured (ADR-051, `ARCHITECTURAL_DECISIONS.md:2207-2212, 2276-2280`; `genesis_instinct.json`, `genesis_fix1b.json`):
  first build 0.118 realised bits per budget (rules-v1 0.092; oracle 0.119; random 0.083) with noise share 0.31
  (0.10) and it failed retention check `asks_only_while_partner_ambiguous`; amended build 0.105 (rules-v1 0.092),
  noise share 0.071, passes retention; withheld core world "gave the same choices" (`FINAL_EVALUATION.md:303`).
- Cost: `decide` 1.31 ms, 1.48 ms with the display, 1.64 ms under information-v1 (120-reading epoch, aarch64).
Label: information-v1 **implemented and disabled** (opt-in; held-out gain +0.013 bits/budget on simulated worlds;
withheld look showed no different choice). Display: **implemented and empirically supported** (as a display).

### 2.5 The graph learner and its hyperparameters

`learner.py` (port of `lab/graph_bench.simulate`, bit-for-bit: `test_learner.py::test_learn_matches_graph_bench_
simulate_exactly`). Windowed normalised LMS, dense and k-sparse in the same pass, edge exchange every 4 windows.

| Constant | Value | Line |
|---|---|---|
| `WINDOW` | 32 | :22 |
| `LEARNING_RATE` | 0.28 | :23 |
| `RIDGE` | 0.3 | :24 |
| `SCORE_KEEP, SCORE_NEW` | 0.85, 0.15 (EMA of the gradient that scores candidate edges) | :25 |
| `SWAP_EVERY` | 4 windows | :26 |
| `SWAP_RATIO, SWAP_MARGIN` | 1.15, 0.035 | :27 |
| `k` | 3 (hard-coded in `graphs.learn` via `fit(x, y, seed=train)` default, recorded as `"k": 3`) | `learner.py:129`, `graphs.py:226,236` |
| initial support seed | the train dataset id | `graphs.py:226` |

Every revision records its learner hyperparameters in `metrics.learner` (`graphs.py:236-237`) — provenance of the
parameters per revision already exists. Learning is owner-triggered only (callers: `cli_graphs.py:74`,
`console/server.py:238`; none automated). Data: `datasets.simulate` writes `provenance 'simulated'` graph_bench worlds
(`datasets.py:140-160`); `datasets.add` accepts owner arrays. Measured range (ADR-045, `ARCHITECTURAL_DECISIONS.md:
1416-1430`, `scripts/bench_graph_learner.py`): noise floor 0.0042; dense fit fine at 24 populations (0.004321) but
worse than no graph in 8/16 worlds at 160 and 16/16 at 256 (322.99); sparse learner 0.004317-0.004321 at every size.
Label: **implemented but experimentally limited** (synthetic linear worlds; fixed hyperparameters, never tuned per
context).

### 2.6 The promotion gate and the immutable rules

- Rule definition (`rules.REQUIRED` :12): `validation_tolerance`, `pack_candidates`, `min_heldout_gain`,
  `retention_tolerance`, `byte_budget`, `unknown_context_ratio`, `recall_history` (+ optional `pack_reference`).
  Built-ins `GATE_V1` (store.py:34: 0.02, degrees [2,3,4,6,12], bits [4,8], gain 0.0, retention 0.10, 4096 bytes,
  ratio 3.0, history 12) and `BEST_LEARNER_V1` (:48, same thresholds + learned_sparse + best_learner); a new
  individual is born with both (:59).
- Immutability: triggers `scoring_rules_immutable_u/_d` (v1 :220-223), `_i` (v2 :278); `rules.register` idempotent by
  sha256, Conflict on different content (:68-80); `rules.get` integrity-checks the sha256 (:87). Registration only at
  birth or by owner command (`nsf graph rules add … --owner-approved`, ADR-047). Test:
  `test_governance.py::test_scoring_rules_cannot_be_replaced_and_latest_is_last_registered`,
  `test_graphs.py::test_gate_d_owner_rule_budget_and_rule_version_is_frozen_at_learn`,
  `::test_gate_e_rule_version_and_blob_are_immutable`.
- Gate checks (`_gate` :287): (a) independent held-out data exists (excludes lineage, same-sha copies, deleted,
  other shape; `_heldout` :108); (b) candidate MSE < incumbent × (1 − min_heldout_gain) on current held-out;
  (c) retention: candidate ≤ incumbent × (1 + retention_tolerance) on every *older* held-out dataset; (d) byte budget;
  (e) lineage intact; (f) beats no graph (validation MSE < mean(target²)), "no rule can let it through" (:342-353).
  Recommendation "register as a new context" when (b) passes and (c) fails (:368). Commit re-checks incumbent and
  lineage (`promote` :399-439). Rollback re-activates an archived, lineage-intact revision (:458); invalidation
  cascade on dataset forget re-activates the newest eligible archived revision not rolled back from (:486).
- Label: **implemented and empirically supported**. The gate thresholds and the rule are the evaluator: **not** an
  MCS adaptation surface (directive §7: MCS must not modify its own evaluator) — changing them by learning would be
  **incompatible with established invariants**.

### 2.7 Consolidation of expired events (ADR-044)

`governance.sweep` (:709) → `_remove(consolidate=True)` (:356-375): an expiring learning event leaves
`evidence_consolidated(seq, epoch, channel, root, value=bit XOR action, sample_id, consolidated_at, copied)` (v14
:630, v16 `copied` :684); its id goes to the tombstone; at most `max_consolidated_rows` (default 1,000,000, owner
setting, 0 = no limit) — oldest events first, the rest expire to nothing, never deleting a kept reading (:362-375).
Posteriors identical before/after expiry (`test_consolidation.py::test_posteriors_are_the_same_numbers_before_and_after_
expiry`, `::test_an_expiring_individual_believes_what_one_that_never_expires_believes`; ADR-044 "In every row of the
first table the posteriors after the sweep equal those before it"). Motivation measured: before schema 14 "on day 8
an individual that nobody taught in the meantime had forgotten everything: the posterior was 0.5"
(`ARCHITECTURAL_DECISIONS.md:1085`). Sweep runs before every console POST and periodically on GET
(`console/server.py:921-924`), and `nsf memory sweep`; registered as maintenance `instance.sweep`
(`background.py:91-94`). Label: **implemented and empirically supported**. It is retention (lossless sufficient
statistics), not consolidation in the CLS sense: nothing generalises, abstracts or replays.

### 2.8 Forecast and calibration in the core

- `forecast.forecast` (:150): A M^(k−1) x with propagated covariance; `MAX_HORIZON = 12` (:35), refused when spectral
  radius ≥ 1 beyond one step (:172), push only where `action_support` holds (`INPUT_SHARE = 0.05`, `FEEDBACK_SE =
  4.0`, `HOLDS_RATIO = 1.5`, `MIN_ROWS_PER_POPULATION = 3`, :36-39). Measured (Genesis wave 1,
  `FINAL_EVALUATION.md:206`): learned-graph forecasts and actions within 0.1×sd 0.222 → 1.000 (largest error 0.092),
  12 further seeds 0.204 → 0.954, withheld 0.30 → 0.967. Label: **implemented but experimentally limited** (synthetic
  worlds; never stored, never settled: B3).
- Calibration of core confidences: none. The only calibration machinery (Brier/ECE, ADR-046 mapping, ADR-048
  recalibration change threshold "failed its held-out gate", `COGNITIVE_ARCHITECTURE_AUDIT.md:194`) is in the Web
  Cortex (`webcortex/evolution.py`). Core belief calibration: **architecturally absent**. "Nothing learns from real
  outcomes yet" (`FINAL_EVALUATION.md:249`).

### 2.9 Curiosity, information gain and learning progress (Web Cortex, ADR-051)

- `curiosity.py` header (`:1-24`): utility = expected information gain × importance / cost. One investigation =
  a report of reliability `RELIABILITY = 0.8` (`:39`); `info_gain(p)` mutual information (`:68-73`);
  `categorical_gain` for contested items (4 hypotheses, `:76-86`); stale knowledge p = 1 − (1 − e^(−age/ttl))/2
  (`:322-324`); cost = mode `max_requests` / fact_verification's (`:89-90`, `REFERENCE_COST`, `:57`).
  Importance `{accepted 1.0, provisional 0.7, stale 0.7, held 0.4, monitor 1.2}` (`:46`). Inclusion floor
  `MIN_GAIN = 0.02` bits (`:40`) inside `rank`; the admission floor is autonomy's `min_gain = 0.05` (owner policy,
  `autonomy.py:65`, settable `set_policy`, upper bound 1.0, `:115-128`).
- **Futility down-weight** (always on, `_futility`, `curiosity.py:98-115`): last 6 `web_feedback` rows of the key;
  ≥ `FUTILE_STREAK = 2` consecutive `unchanged` with |gain| < `FUTILE_GAIN = 0.01` → × `FUTILITY_FACTOR = 0.25` per
  further run (`:41-43`). Tests `test_curiosity.py::test_irreducibly_noisy_subject_stops_dominating`,
  `::test_information_gain_is_mutual_information_not_entropy`.
- **Realised gain** is self-measured: `web_feedback.info_gain` = H(before confidence) − H(after confidence) of the
  system's own posterior (`consolidate._bits_gain`, `consolidate.py:1208-1218`; table `web_feedback`, schema v6
  `schema.py:421-426`, effect ∈ {strengthened, weakened, unchanged, reversed, new}). It is not an external truth
  signal; only the benchmark's "realised bits per budget" is measured against world truth.
- **Learning progress** (`curiosity.progress`, `:123-168`; setting `curiosity_learning_progress`, default
  **False**, `config.py:186`): last `LP_WINDOW = 6` looks; a look made progress if realised ≥ `PROGRESS_SHARE = 0.5`
  × expected (credited in full when it changed what is held or a confirming refresh); P(resolvable | n misses) with
  prior `PRIOR_RESOLVABLE = 0.5`, `PROGRESS_CHANCE = 0.8`; factor = posterior/prior (only down), fading with
  `LP_HALF_LIFE = 7 d`, floor `LP_FLOOR = 0.05` (`:48-56`). Stronger of futility and LP applies, never the product
  (`damp`, `:271-290`). Applied in `curiosity.rank` and to derived hypotheses in `autonomy.candidates`
  (`autonomy.py:602-612`); never to the owner's records. The reduced gain **is** compared with the admission floor
  (ADR-051 amendment, ADR line 2270-2271: "ranking only" was wrong). Tests: `test_curiosity_progress.py` (11), e.g.
  `::test_off_by_default_and_rank_is_as_before_when_off`,
  `::test_progress_and_futility_take_the_stronger_never_the_product`,
  `::test_a_down_weighted_subject_recovers_with_time_and_has_a_floor`,
  `::test_the_owners_hypotheses_are_never_down_weighted`.
- **Measured** (`genesis_fix1b.json`, `genesis_wave1_wide.json`; ADR-051 lines 2236-2245, 2264-2271), held-out,
  off → on: timer path split seeds bits/budget 0.093 → 0.134; **12 further seeds 0.139 → 0.126** (paired −0.013,
  per-seed sd 0.14; 5 better, 1 worse, 6 equal), noise share 0.412 → 0.394; idle path 12 seeds 0.094 → 0.144
  (11/12 better), noise 0.706 → 0.550. Pre-registered rule "keep on only if bits/budget did not fall on both paths"
  → **off**. Baseline before Wave 1 (ADR line 2126-2129): 0.014 bits per core investigation (random 0.037);
  38 % / 54 % of the timer's curiosity budget (idle ≈ 80 %) spent on a subject that never resolves. ADR-056
  integrated loop (ADR line 2959-2964): learning progress changed which noise subject the idle path looked at in
  12 of 14 steps "but never what was held and not the noise share"; noise share held-out 0.415 baseline vs 0.408
  integrated.
- **Expected vs realised per investigation**: expected gain recorded with each candidate/decision event
  (`autonomy.decision_inputs`, `autonomy.py:822-830`) and per hypothesis (`web_hypothesis_details`); realised gain in
  `web_feedback`. The only comparison of the two is `progress()` (off). No calibration of expected information gain
  against realised gain exists.
- `curiosity.propose` (`:379-410`): turns a candidate into an owner-authorised proposal (pending scope
  `web:research:<task>`), bounded by the question budget and the daily autonomous allowance
  (`test_curiosity.py::test_propose_creates_a_proposal_the_owner_authorises`,
  `::test_propose_is_one_transaction_and_respects_the_question_budget`).

**Autonomy priority (fixed weights)**: `priority = info_gain_as_read × (1 + Σ WEIGHTS[s]·signal) / cost`
(`autonomy.py:646-648`), `WEIGHTS = {goal 1.0, contradiction 1.0, hypothesis 0.8, prediction_uncertainty 0.8,
source_change 0.7, stale 0.6, gap 0.5}` (`:69-70`); owner records first (`:695`). Refusal reasons: below min_gain,
derivation depth > `MAX_DERIVATION_DEPTH = 1`, relevance < `MIN_RELEVANCE = 1/3`, cooldown 86400 s, record
template, claim shape, nothing searchable (`:666-688`). Nothing adapts these weights.

**Salience** (`salience.py`; record setting `salience_record` default True, ordering setting `salience_attention`
default **False**, `config.py:187`, `:249`): fixed `WEIGHTS = {novelty .15, contradiction .20, staleness .15,
confidence_shortfall .15, owner_importance .15, potential_consequence .10, prediction_discrepancy .10}` (`:36-37`),
`NOVELTY_WINDOW = 7 d`, `ERROR_WINDOW = 30 d` (`:38-39`). "nothing is learned or rewarded" (`:29-30`).
`salience.order` (`:54-68`) applied in `autonomy.admission` only with attention on (`autonomy.py:795-801`).
Measured (ADR-056, ADR line 2955-2960): "not exercised by this world": timer pool held at most one subject; on the
idle path salience "never took another first candidate than the priority order (0 times)". Tests:
`test_integration_arbitration.py::test_salience_orders_what_admission_admitted_and_admits_nothing_itself`,
`::test_salience_order_falls_back_to_priority_unless_every_score_is_finite`,
`::test_nothing_lane_l_added_raises_its_own_priority_budget_or_frequency`;
`test_curiosity_progress.py::test_every_candidate_carries_an_explained_salience_that_changes_no_order`.

### 2.10 Prioritisation against equal-budget and simpler schedules (quoted results)

| Mechanism (ADR) | Setting / default | Held-out result | Source |
|---|---|---|---|
| Learning progress (051) | `curiosity_learning_progress` False | timer 0.139 → 0.126 bits/budget (12 seeds) | ADR line 2239 |
| Idle knowledge re-check (055) | `idle_recheck` False | retention under change 0.693 due order vs 0.695 re-check (random 0.663, oracle 0.803): "within noise of the due order"; decoupled draw 0.673 vs 0.682 | ADR lines 2754-2759, 2791-2795 |
| Re-check order (060) | `recheck_order="staleness"` | "No order showed a held-out gain"; today's loop 0.587/0.617/0.646/0.631/0.571 vs blind round-robin **reference** 0.724/0.724/0.797/0.786/0.708 (references are harness configurations); inside the product the best combination is within ±0.004 of a blind rotation, 0.004 and 0.016 below on lane F's worlds | ADR lines 3396, 3409-3411, 3429-3433 |
| Salience attention (056) | False | not exercised; integrated config "no gain beyond the baseline's spread" (0.718 → 0.726, paired +0.008 sd 0.015, all of it the re-check's) | ADR lines 2938-2948 |
| Allowance division (064) | `allowance_division="race"` | "no division of the allowance earns a gain"; verdicts harm/unsafe | ADR lines 4118, 4215-4217 |
| Strategy selection (055) | gate fails closed | Thompson 0.395 vs 0.265 verified/investigation (coupled draw), 0.348 vs 0.268 (decoupled; gain +0.130 → +0.080); self-reporting-arm share 0.105 vs 0.253; withheld check missing → "revise: off" | ADR lines 2769-2771, 2795-2799 |
| Information value with every Wave 1 chooser on | n/a | 0.139 → 0.196 (12/12), noise 0.412 → 0 — attributed to the re-check's pick, which ships off | ADR lines 2245, 2779-2781 |

So: the only positive held-out prioritisation results (strategy selection, the re-check's information value) are
not in force; everything in force orders by fixed hand-set weights.

### 2.11 Procedural learning statistics: what is recorded, what reads it, what adapts

1. **Per-mode outcome statistics** — `state.record_mode_outcome` (`state.py:720-733`) writes
   `web_strategies` row `mode:<mode>` (`runs`, per-status counts, `total_requests/pages/bytes`) at task end
   (`orchestrator.py:2685`). Table `web_strategies(name, state, updated_at)` (schema v6, `schema.py:402`; comment
   "Procedural memory: provider health, circuit-breaker state and mode outcome statistics"). Readers:
   `strategies.outcomes` shows it as `self_reported` and **never rewards it** (`strategies.py:74-91`),
   `reflection.report` (`reflection.py:139`). Nothing adapts from it. ADR-055 context (ADR line 2682-2683): at
   2aee516 "the research-policy weights and the per-mode outcome statistics … were written and read by nothing".
2. **Research-policy provider weights** — `evolution.update_research_policy` (`evolution.py:1216-1241`): per
   provider yield `verified_sources / sources` (`_yields`, `:1184-1204`), weight moves toward `0.5 + yield` by at most
   `POLICY_STEP = 0.1`, in `POLICY_BOUNDS = (0.5, 1.5)`, only with ≥ `POLICY_MIN_SOURCES = 5` sources (`:1179-1181`);
   snapshot `web_metrics` kind `procedural` with previous weights; `revert_research_policy` (`:1244-1256`).
   Runs **only on `nsf knowledge learning --update`** (`:1356-1361`). Docstring: "Advisory only: nothing reads it to
   change a search automatically in this release" (`:1220-1221`); `docs/knowledge/CONTINUAL_LEARNING.md` §2 ("The
   weights are **advisory**", line 39) and ADR-046 alternatives ("Give the research-policy weights a reader. Not
   done", ADR line 1574-1575). Verified: no caller of `research_policy()` outside its CLI and its own update/revert
   (grep). Test `test_evolution.py::test_procedural_policy_is_bounded_logged_and_reversible`. **This is the closest
   existing shape to a registered bounded parameter (step, bounds, minimum evidence, logged, reversible) — and it
   has no consumer.**
3. **Strategy selection** (`strategies.py`; setting `strategy_selection` "gate", `config.py:223`): arms = research
   modes; reward per finished task = new `verified_conclusion` with state `supported` OR a decisive prediction
   settlement by that task (`_REWARD`, `:69-71`); Beta(1 + rewarded, 1 + not) over last `WINDOW = 100` tasks per
   mode (`:94-96`); seeded draw (instance + minute, `:99-110`); re-orders admitted candidates by
   `priority × draw/mean` (`rank`, `:113-125`; wired at `autonomy.py:805-817`). **Active only if** setting ≠ "off" AND
   the latest `improvement_ledger` row for `strategy_selection` is `retain` (`active`, `:173-180`). `promote` writes
   `retain` only when `gate` passes (`:183-217`): held-out gain ≥ `MIN_EFFECT = 0.02` (`:50`), reward-hacking share
   not above incumbent, retention all pass, and a named line of
   `docs/quality/evidence/genesis_final_uses.jsonl` that is a `--final` withheld run of mechanism
   `strategy_selection` without ablations recording `"not_worse": true` (`_final_run`, `:220-265`). **At e4d17af that
   file has 10 lines and none has mechanism `strategy_selection`** (mechanisms: baseline ×5, wave1, wave3,
   imagination ×2, idle investigation), so the gate fails closed ("no withheld run evaluated strategy selection").
   Nothing adapts by default. Tests: `test_knowledge_evolution.py::
   test_the_reward_is_an_external_outcome_and_self_reported_success_earns_nothing`,
   `::test_strategy_selection_is_off_until_its_gate_passes_and_the_owner_can_revert_it`,
   `::test_reward_hacking_is_never_promoted`, `::test_admission_orders_by_strategy_only_while_active`,
   `::test_a_truthy_non_boolean_gate_never_ranks_by_strategy`,
   `::test_the_gate_refuses_a_final_run_that_never_evaluated_strategy_selection`;
   `test_strategy_outcomes_fast.py::test_outcomes_count_as_the_per_task_query_did`,
   `::test_outcomes_are_fast_at_ten_thousand_tasks`.
   Caveat for MCS: the "external" reward is the system's own ADR-035 verification and its own settlement rule, so
   it is gameable by any provenance weakness that inflates `supported` (see section 5.2).
4. **Improvement ledger** (`improvement_ledger`, schema v18 `schema.py:807-819`; append-only and no-delete
   triggers): `capability, level 1..3, change, evidence, generalisation, regressions, cost, reproducibility,
   decision ∈ {retain, revise, revert}, decided_by ∈ {owner, gate}`. Levels 4 (weights) and 5 (architecture)
   refused (`strategies.OUT_OF_SCOPE`, `:52-54`; `record`, `:135-152`). Permanent: no forget reaches it, so free text
   is excluded (`_bounded`, `:268-288`; owner revert reason codes `REVERT_REASONS`, `:57`). Tests
   `::test_the_ledger_refuses_a_delete_and_an_older_file_gets_the_trigger`, `::test_the_permanent_ledger_keeps_no_free_text`,
   `::test_levels_four_and_five_are_never_recorded_as_adopted`, `::test_a_restore_keeps_the_owners_revert_in_force`.
   Only capability using it: `strategy_selection`.
5. **Model adaptation guard** (`evolution.model_adaptation_guard`, `:1264-1300`): refuses unless owner authorisation
   + isolated evaluation (held-out, metric, pass bar) + rollback plan, always refuses autonomous origins
   (`AUTONOMOUS_ORIGINS`, `:1261`); logs `web_metrics` kind `adaptation`; even a permitted request executes nothing
   ("no weight-changing implementation"). Test
   `test_evolution.py::test_model_adaptation_needs_authorisation_isolated_evaluation_and_rollback`.
6. **Provider circuit breakers** (`search.Breaker`, `search.py:207-295`; `failure_threshold 3`, `cooldown 300 s`,
   persisted in `web_strategies` "registry", loaded at `services.py:160`): operational health adaptation, not
   learning policy; out of MCS adaptation scope (security/availability).

**Summary**: by default, the only learned quantity that changes behaviour is the ADR-046 forecast reading (order of
admitted autonomous candidates, once ≥ 20 settlements of a kind); plus the always-on futility down-weight (a fixed
rule over outcome history, which can push a subject below `MIN_GAIN`). Everything else is advisory, display, or
gated off.

### 2.12 Every parameter of the core

Kind: C = code constant; F = fixed setting (`nsf init`, `_FIXED` store.py:410); O = owner setting (`_SETTABLE` main
:374, logged in `deletion_log`, carried by restore if in `CARRIED_SETTINGS`, `instance/checkpoints.py:214`); R = immutable rule field;
A = adapted from outcomes. "Safe" = non-security-critical, bounded, reversible (directive §7).

| Parameter | Where | Value | Kind | Safe to experiment? Why |
|---|---|---|---|---|
| READING_ERROR | beliefs.py:57 | 0.10 | C | **Conditionally.** Not security-critical, bounded (0, .5), reversible (computed on read), but global and retroactive; breaks legacy parity; acceptance worlds generate with 0.10 (circular). Needs a per-scope versioned parameter and a non-circular test world. |
| REFERENCE_FLIP / REFERENCE_ERROR | :58-59 | 0.15 / 0.10 | C | Same as above; also used by information.py noise entropy (:55). |
| IDENTIFIABLE_MARGIN | :60 | 0.37 | C | Yes, bounded (0, .5); changes what is asked (owner interruptions bounded by the ask budget). Shared by executive rules 5/6 and information-v1. |
| CHANGE_WINDOW | :61 | 64 | C | Yes (bounded window, cost linear); affects alarm rate. |
| CHANGE_THRESHOLD | :62 | ln 19 ≈ 2.944 | C | Yes, the most natural metaplastic knob ("novelty response"); settled outcomes exist (changepoints); bounded by ask budget. Must stay ≥ a floor so interruptions cannot grow. |
| AMBIGUITY_MARGIN | :63 | 1.0 nat | C | Yes. |
| MIN_AFTER_CHANGE | :64 | 3 | C | Yes (also the re-ask suppression horizon in executive :79). |
| MAX_MECHANISM_SEGMENTS | :66 | 6 | C | No as a learned knob: bounds the 2^M enumeration cost (structural/compute bound). |
| MATCH_EVENTS / MATCH_POSTERIOR | :67, :70 | 12 / 0.75 | C | Yes; MATCH_POSTERIOR was "declared before measurement". |
| answer prior | :1088 | Laplace counts | A | Already adaptive; candidate for a bounded/decayed variant. |
| EXPLAIN_EVENTS | :65 | 50 | C | Display only; irrelevant. |
| MIN_PARTNER_WORDS | executive.py:45 | 4 | C | Yes. |
| QUESTION_TTL_SECONDS | executive.py:46 | 7 d | C | Owner-interruption policy: propose only. |
| ask_budget_per_epoch / window | store.py:75/:78 | 3 / 7 d | O | **No** for MCS to change: owner authority over interruptions; MCS may only recommend. |
| executive_rule | store.py:116 | rules-v1 | O | **No** to change; MCS may produce a new immutable rule version for owner adoption (pattern of information-v1). |
| READINGS / P_INFORMATIVE / MIN_SCORE | information.py:41-43 | 3 / 0.5 / 0.01 | C | Yes (opt-in rule only). |
| WINDOW, LEARNING_RATE, RIDGE, SCORE_KEEP/NEW, SWAP_EVERY/RATIO/MARGIN, k | learner.py:22-27; graphs.py:226 | 32, .28, .3, .85/.15, 4, 1.15, .035, 3 | C | **Yes, the safest surface**: a candidate still passes the immutable gate (held-out, retention, no-graph check) and every revision records its hyperparameters; reversible by rollback. Directive §7 names "graph-learning hyperparameters". |
| Gate rule fields | store.py:34-54; rules.py:12 | see §2.6 | R | **No**: the evaluator. Incompatible with established invariants. |
| UNKNOWN_MAJORITY | recall.py:19 | 0.5 | C | Yes (offline recall only). |
| recall_history / unknown_context_ratio | rule fields | 12 / 3.0 | R | No (inside the rule; changing needs a new owner-registered rule). |
| MAX_HORIZON, INPUT_SHARE, FEEDBACK_SE, HOLDS_RATIO, MIN_ROWS_PER_POPULATION | forecast.py:35-39 | 12, .05, 4.0, 1.5, 3 | C | Refusal criteria (identification guards): should not be loosened by learning; tightening is safe. |
| LESION_BLOCK, COACTIVATION_LAGS | graphs.py:45-46 | 32, (1,2,3) | C | Measurement settings; safe but nothing consumes the output (B5). |
| evidence_ttl_seconds | store.py:72 | 7 d | F | **No**: privacy/retention, fixed at init. |
| consolidation, max_consolidated_rows | store.py:83/:88 | True / 1e6 | O | **No**: privacy (what outlives events) is the owner's. |
| max_evidence_rows, min_free_bytes, max_thermal_celsius | store.py:73/:74/:89 | 1e6 / 64 MiB / None | F | **No**: regulation; fail closed when damaged. |
| max_imagined_rows, imagined_lifetime_seconds | store.py:98/:99 | 1000 / 7 d | O | No (bounds of the quarantine). |
| imagine_max_seconds / imagine_max_bytes | store.py:128/:129 | 10 s / 512 MiB | O | Resource bounds MCS simulation would run under; MCS may only request within them. |
| broadcast_threshold, MAX_PER_HOUR | store.py:134; broadcast.py:47 | 0.5 / 12 | O / C | Out of core; owner's. |
| RECORD_EVERY, HISTORY_KEPT, ERROR_WINDOW | internal_state.py:39-43 | 30 s, 720, 30 d | C | Telemetry cadence; safe, irrelevant to learning. |

### 2.13 Every parameter of the Web Cortex that governs learning or research policy

Kinds: **C** = module constant (changes need a code change, review, release); **S** = owner setting in
`WebConfig` (config.py:93-317, stored as JSON in `meta['webcortex']`, validated by `state._validate` state.py:117-282
with explicit bounds, every change logged as a `deletion_log` row kind `web_setting` with `by`, state.py:289-329,
damaged values read as `CAUTIOUS`/`FAILS_CLOSED` values config.py:56-69); **A** = adapted from outcomes at run time.
No parameter in the package is of kind A at the shipped defaults except (i) the provider circuit breakers
(operational), (ii) the ADR-046 recalibration map (identity until 20 settlements of a kind; ranks only), and
(iii) curiosity's futility down-weight (reads realised `web_feedback` gains; ranks and can drop a subject below
`min_gain`). The procedural provider weights are computed and stored (A) but read by nothing (advisory).

Safety classes for MCS: **X** = security, privacy, owner-authority or budget boundary: never on the adaptation
surface; **E** = evidence-admission (decides what becomes knowledge or what an answer may assert): not on the
autonomous adaptation surface (directive §2 "No learning mechanism may change ... immutable evaluation rules", §10
"Resource pressure must ... not weaken evidence standards"); at most an owner-approved, preregistered offline
experiment on isolated snapshots; **O** = ordering / prioritisation / scheduling inside already-admitted work, the
same budgets and the same admission rule: a candidate for bounded adaptation experiments; **P** = performance only
(no effect on content): candidate, low value for cognition.

#### 2.13.1 Evidence admission and verification (class E)

| Parameter | Where | Kind | Value | Notes |
|---|---|---|---|---|
| `VERIFICATION_MIN_CONFIDENCE` | claims.py:99 | C | 0.72 | posterior floor for "supported" |
| `DISPUTE_WEIGHT_RATIO` | claims.py:100 | C | 1.5 | disputed vs conflicting |
| `CATEGORY_POLICY` (min_groups, undated_factor, authority, timeframe, evaluated) | claims.py:102-119 | C | min_groups 2 for all 8 categories | |
| `RELIABILITY_PRIMARY` / `SECONDARY`, `UNDATED_FACTOR`, `STALE_FACTOR`, Beta prior | claims.py:67-72 | C | 0.9 / 0.8, 0.75, 0.5, (1,1) | |
| `DUPLICATE_SHINGLE`, `SHINGLE_K`, `DOC_DUPLICATE_SHINGLE`, `DOC_SHINGLE_K`, `DOC_DUPLICATE_MIN_WORDS` | claims.py:65-66, 82-84 | C | 0.8, 3, 0.6, 5, 40 | independence grouping |
| `CLUSTER_KEY_JACCARD`, `CLUSTER_TEXT_SHINGLE`, `SUPPORT_TEXT_SHINGLE`, `YEAR_ONLY_KEY_JACCARD` | claims.py:60-63 | C | 0.5, 0.6, 0.6, 0.75 | what counts as the same statement |
| `auto_provisional_min_sources` | config.py:149 | S | 2 (1-50; damaged -> 50) | can only raise the bar |
| `auto_provisional_min_confidence` | config.py:152 | S | 0.72 ([0,1]; damaged -> 1.0) | can only raise the bar |
| `SIMILAR_KEY` | consolidate.py:68 | C | 0.8 | key match with existing knowledge (strengthen vs new) |
| `MIN_RELEVANCE`, `MIN_QUESTION_RELEVANCE` | consolidate.py:66-67 | C | 0.0, 0.3 | eligibility, askability |
| `MAX_NEW_HYPOTHESES_PER_TASK` | consolidate.py:70 | C | 5 | growth bound |
| `supersession`, `supersession_min_sources` | config.py:269-270 | S | "ask", 2 (2-10; damaged -> "ask") | |
| `attribution_independence`, `echo_recognition`, `origin_grouping`, `source_derivation`, `own_text_provenance` | config.py:261-300 | S | False, False, "transitive", False, False | see section 7 |
| `EMISSION_LIFETIME`, `MAX_PER_ANSWER`, `SUPPORT_ROWS/SECONDS` | emitted.py:76-84 | C | 30 d, 16, 2000 / 1.0 s | own-text rule |
| `ECHO_SECONDS`, `ECHO_MAX_ROWS/VALUES/TOKENS` | consolidate.py:316-319 | C | 2.0 s, 200 / 8 / 64 | fail-open bounds |
| `memory_check` | config.py:105 | S | True | memory answers only with the model's confirmation |
| semantic `pair_similarity`, `pair_floor`, `pair_check`, `contradictions` | semantic.py:77-91 | S (`nsf web memory config`) | 0.6, 0.8, True, True (whole feature off: `enabled=False`) | contradiction pairing by meaning |
| reasoning guard rules, `SUPPORTED_STATES`, `MAX_CLAIMS/SENTENCES` | reasoning.py:109-134 | C | {"supported"}, 12 / 8 | what the model may assert |
| monitoring `TARGET_RISK`, `MIN_ITEMS`, `MIN_BLOCKS`, `WEIGHTS` | monitoring.py:56-81 | C | 0.10, 30, 3, (see section 4.2) | affects only the display unless `selective_answering` |

MCS position: none of these is a safe adaptation target. MCS may *measure* them (e.g. a preregistered sweep of
`DUPLICATE_SHINGLE` on fresh worlds, reporting both `wrongly_admitted` and `suppressed`) and *propose* a code change
through normal review; it must not move them at run time.

#### 2.13.2 Owner authority, privacy, budgets (class X)

`enabled`, `autonomous`, `pocket_research`, `browser_rendering`, `news_rendering`, `search_browser_user_agent`,
`deny_domains`, `private_terms`, `min_domain_interval` (1.0 s), `budget_ceiling` (16 queries / 200 requests / 30
pages / 60 MB / 600 s / depth 2 / 2 browser sessions / 150 render requests / concurrency 6 / 6000 context tokens),
`max_document_bytes` (5 MB), `daily_autonomous` (12 tasks / 400 requests / 80 MB), `daily_mcp` (24 / 400 / 80 MB),
`mcp_research_per_hour` (6), `daily_renders` (40), `daily_provider_queries` ({"brave": 30}), `max_open_web_questions`
(10), `max_web_questions_per_task` (3), `web_question_stale_days` (30), `pocket_recent` (False), `tick_admission`
("unified"), `RESPECT_ROBOTS` (constant True, config.py:25), autonomy limits in `meta['webcortex.autonomy']`
(autonomy.py:61-68: `autonomous_daily` 20 searches / 60 pages / 1800 s / $1 / concurrent 2; `user_daily`), the quiet
switch (section 6), and the constants that keep autonomy tied to the owner's records and interactive work first: `MAX_DERIVATION_DEPTH = 1`, `MIN_RELEVANCE = 1/3` (autonomy.py:74-75, anti self-feeding), `AUTONOMOUS_DEFER = 600 s` (scheduler.py:67), monitor `MIN_INTERVAL = 3600 s` (scheduler.py:56), `reflection.MAX_ACTIONS = 5`, `curiosity.MIN_GAIN = 0.02` (the pool floor), the web tombstones and `emitted` bounds. Rule for MCS: never adapted; MCS activity is charged *inside* them and stops when they are spent.
(Owner-question budgets are listed here because they spend the owner's attention.)

#### 2.13.3 Ordering, prioritisation and scheduling (class O: adaptation candidates)

| Parameter | Where | Kind | Default | What it changes | Measured result (do not upgrade) |
|---|---|---|---|---|---|
| `recheck_order` | config.py:213; recheck.py:60-61 | S | "staleness" | order of the re-check pool | 14 orders, all "no evidence"; paired gains -0.031 to +0.022 (BENCHMARK_RESULTS.md:466; ADR-060) |
| `DEPENDENT_WEIGHT` | recheck.py:56 | C | 0.0 | re-check value per dependent | 1.0 / 0.25 / 0.1 lowered retention on development (recheck.py:56-58) |
| `MAX_POOL`, `LOOK_WINDOW` | recheck.py:55, 62 | C | 200, 365 d | re-check pool | - |
| `idle_recheck`, `recheck_per_tick`, `recheck_daily` | config.py:205-207 | S | False, 1, 4 (0-100) | whether/how much re-check | "no evidence of gain": -0.019 (sd 0.105), -0.004 (0.057) (BENCHMARK_RESULTS.md:326) |
| `allowance_division`, `reach_share`, `YIELD_WINDOW`, `YIELD_BOUNDS` | config.py:310-311; autonomy.py:850-852 | S / C | "race", 0.25, 7 d, (0.1, 0.9) | split of the day's autonomous task count | ADR-064: built, measured, OFF (section 2.10) |
| `salience_attention`, salience `WEIGHTS` | config.py:249; salience.py:36-37 | S / C | False; novelty 0.15, contradiction 0.20, staleness 0.15, confidence_shortfall 0.15, owner_importance 0.15, potential_consequence 0.10, prediction_discrepancy 0.10 | order of admitted candidates | ADR-056: OFF (section 2.10) |
| autonomy candidate `WEIGHTS` | autonomy.py:69-70 | C | goal 1.0, contradiction 1.0, hypothesis 0.8, prediction_uncertainty 0.8, source_change 0.7, stale 0.6, gap 0.5 | candidate value | not separately measured (uncertain) |
| curiosity `IMPORTANCE`, `RELIABILITY`, `MIN_GAIN` | curiosity.py:39-46 | C | accepted 1.0 / provisional 0.7 / stale 0.7 / held 0.4 / monitor 1.2; 0.8; 0.02 bits (timer) | expected gain | - |
| `min_gain`, `cooldown`, `idle_interval` | autonomy.py:65-67 (`meta['webcortex.autonomy']`) | S (autonomy config) | 0.05 bits, 86 400 s, 300 s | admission threshold, re-investigation spacing | min_gain/cooldown are admission parameters: candidates only in the **raise/lengthen** direction (lowering admits more unasked activity: X) |
| futility `FUTILE_STREAK`, `FUTILE_GAIN`, `FUTILITY_FACTOR` | curiosity.py:41-43 | C | 2, 0.01, 0.25 | down-weight of fruitless subjects (ON) | - |
| `curiosity_learning_progress`, `LP_WINDOW`, `PRIOR_RESOLVABLE`, `PROGRESS_CHANCE`, `PROGRESS_SHARE`, `LP_HALF_LIFE`, `LP_FLOOR` | config.py:186; curiosity.py:48-56 | S / C | False; 6, 0.5, 0.8, 0.5, 7 d, 0.05 | learning-progress down-weight | lowered timer bits per budget 0.139 -> 0.126 on 12 further held-out seeds (config.py:181-182) |
| `calibrated_forecasts`, `RECALIBRATION_MINIMUM/WINDOW/PRIOR_SHIFT/PRIOR_TILT/TILT` | config.py:171; evolution.py:728-741 | S / C | True; 20, 100, 16.0, 16.0, (-1, 1) | ranking of admitted investigations by recalibrated forecasts | ADR-046 simulation only (bench/calibration.py; section 5.3) |
| `strategy_selection`, `WINDOW`, `MIN_EFFECT` | config.py:223; strategies.py:49-50 | S / C | "gate" (inactive until a ledger promotion), 100, 0.02 | Thompson sampling over modes | gate never passed (section 2.11) |
| procedural `POLICY_STEP`, `POLICY_BOUNDS`, `POLICY_MIN_SOURCES` | evolution.py:1179-1181 | C | 0.1, (0.5, 1.5), 5 | advisory provider weights | read by nothing (evolution.py:1222-1223) |
| `freshness_ttl` / `temporal.FRESHNESS` | config.py:153; temporal.py:24-37 | S / C | breaking 3 h, volatile 2 d, release 7 d, scientific 30 d, stable 365 d | prediction due time, re-check value, **and** staleness shown in answers and memory-answer eligibility | mixed: O for scheduling, E for staleness in answers (split before adapting) |
| `reflection`, `reflection_interval_days` | config.py:217-218 | S | False, 7.0 (1-365) | routine reflection | not exercised by any world (BENCHMARK_RESULTS.md:330) |
| `hypothesis_abandon` | config.py:196 | S | False | abandons hypotheses with no evidence | not exercised |
| `MAX_REFRESHES` | predictions.py:27 | C | 5 | due refreshes per pass | - |
| `scenarios.PER_TICK` | scenarios.py:41 | C | 20 | scenario records per pass | - |

#### 2.13.4 Research depth and reading (mixed O / P)

| Parameter | Where | Kind | Default | Class |
|---|---|---|---|---|
| `MODE_BUDGETS` (per mode queries/requests/pages/seconds/depth) | config.py:32-42 | C (clamped by `budget_ceiling`) | e.g. fact_verification 6 / 40 / 8 / 120 s / 0 | O (within ceiling; spends budget) |
| `CANDIDATE_FACTOR`, `MAX_FOLLOW` | orchestrator.py:110, 115 | C | 3, 2 | O |
| `adaptive_depth`, `DEPTH_MIN_PAGES`, `DEPTH_PATIENCE` | config.py:237; orchestrator.py:111-112 | S / C | False, 4, 2 | O (ADR-054: no held-out gain) |
| `verification_escalation`, `ESCALATION_MIN_SECONDS` | config.py:236; monitoring.py:370 | S / C | False, 15 s | O (ADR-054: no held-out gain) |
| `selective_answering` | config.py:235 | S | False | E (changes what the owner reads; ADR-054: no held-out gain) |
| `read_ahead` | config.py:143 | S | 4 (1-16) | P |
| `intent.MAX_PLAN_QUERIES`, `MAX_REFINE_QUERIES` | intent.py:29-30 | C | 8, 4 | O |
| semantic `candidates`, `floor`, `timeout` | semantic.py:78-80 | S | 10, 0.02, 2.0 s | O for retrieval order; `floor` is E-adjacent (decides what memory returns) |
| memory gate `TIMEOUT`, `MAX_ITEMS` | memory_gate.py:21-22 | C | 8 s, 8 | P / E |
| provider breaker `failure_threshold`, `cooldown`, `HEALTH_WINDOW` | search.py:65, 210, 339 | C | 3, 300 s, 6 h | P (operational, already adaptive) |
| `cache_max_bytes`, `cache_max_age_days` | config.py:145-146 | S | 512 MiB, 30 d | P |

### 2.14 Candidates for a registered adaptation surface

Core, ordered from safest to most delicate. "Bounds" are plausible hard bounds an owner-defined registry could
hold outside the candidate mechanism (directive section 13); none is measured. Risk: L = a bad value can only cost
accuracy inside an immutable gate; M = changes what the owner is asked or how often (bounded by the ask budget);
H = changes the meaning of beliefs retroactively or touches privacy or evaluation.

| # | Parameter | Type | Current | Plausible bounds | Scope | Risk | Notes |
|---|---|---|---|---|---|---|---|
| 1 | `learner.LEARNING_RATE` | float | 0.28 | [0.05, 0.5] | graph context | L | candidate passes the immutable gate; recorded in `metrics.learner` |
| 2 | `learner.WINDOW` | int | 32 | [8, 128] | graph context | L | recorded in metrics |
| 3 | `learner.RIDGE` | float | 0.3 | [0.01, 3.0] | graph context | L | not recorded in metrics today (add) |
| 4 | `learner.SCORE_KEEP` (SCORE_NEW = 1 − keep) | float | 0.85 | [0.5, 0.99] | graph context | L | not recorded today |
| 5 | `learner.SWAP_EVERY` | int | 4 | [1, 16] | graph context | L | not recorded today |
| 6 | `learner.SWAP_RATIO`, `SWAP_MARGIN` | float, float | 1.15, 0.035 | [1.0, 2.0], [0, 0.2] | graph context | L | not recorded today |
| 7 | sparse degree `k` | int | 3 | [1, min(12, N−1)] | graph context | L | recorded as `"k": 3` |
| 8 | initial support seed | int | train dataset id | any | graph context | L | multiple restarts = a cheap, honest ensemble |
| 9 | `recall.UNKNOWN_MAJORITY` | float | 0.5 | [0.3, 0.8] | offline recall | L | offline only |
| 10 | answer prior (pseudo-counts / decay) | (float, float, half-life) | (1, 1, ∞) | pseudo-counts [0.5, 10], half-life [30 d, ∞] | individual | L-M | the only outcome-adapted quantity today |
| 11 | `beliefs.CHANGE_THRESHOLD` | float (nats) | ln 19 ≈ 2.944 | [ln 9 ≈ 2.20, ln 99 ≈ 4.60] | per scope (mechanism, camera:#d, partner:#d) | M | settled outcomes exist (changepoints); lower bound protects the owner |
| 12 | `beliefs.CHANGE_WINDOW` | int | 64 | [16, 256] | per scope | M | cost linear |
| 13 | `beliefs.MIN_AFTER_CHANGE` | int | 3 | [2, 10] | per scope | M | also the re-ask suppression horizon |
| 14 | `beliefs.AMBIGUITY_MARGIN` | float (nats) | 1.0 | [0.5, 3.0] | epoch | M | decides ask vs test_reference |
| 15 | `beliefs.MATCH_POSTERIOR` / `MATCH_EVENTS` | float / int | 0.75 / 12 | [0.6, 0.95] / [6, 50] | individual | M | declared before measurement |
| 16 | `beliefs.IDENTIFIABLE_MARGIN` | float | 0.37 | [0.25, 0.45] | per factor | M | shared by rules 5/6 and information-v1 |
| 17 | `executive.MIN_PARTNER_WORDS` | int | 4 | [2, 12] | per partner | M | |
| 18 | `information.MIN_SCORE`, `READINGS`, `P_INFORMATIVE` | float, int, float | 0.01, 3, 0.5 | [0.001, 0.1], [1, 6], [0.1, 0.9] | opt-in rule only | M | only under information-v1 |
| 19 | `beliefs.READING_ERROR`, `REFERENCE_FLIP`, `REFERENCE_ERROR` | float | 0.10, 0.15, 0.10 | (0.01, 0.45) | would need per scope | H | retroactive over all history; breaks legacy parity; circular on acceptance worlds; needs a new versioned per-scope parameter record read by `_assess` |
| — | `QUESTION_TTL_SECONDS`, ask budget/window, `executive_rule` | — | 7 d; 3 / 7 d; rules-v1 | — | — | not registrable | owner authority over interruptions; MCS may recommend |
| — | gate rule fields, `MAX_MECHANISM_SEGMENTS`, forecast refusal criteria | — | §2.6, 6, §2.8 | — | — | not registrable | evaluator / compute bound / identification guards |
| — | TTL, consolidation, row/space/thermal limits, imagined/sandbox bounds | — | section 2.12 | — | — | not registrable | privacy, regulation, quarantine bounds |

Web Cortex:

Admission rule used here: a parameter is a candidate only if (1) it orders, paces or shares work that the one
admission rule already admitted, inside unchanged owner budgets, or retrieves/reads differently without changing
what counts as evidence; (2) it is not an evidence-admission, authority, privacy, budget-ceiling, forget or
evaluator parameter; (3) its effect can be measured on isolated world snapshots with the existing harnesses
(`acceptance/cognition/cycles.py`, `sources.py`, `integrated.py`, `infovalue.py`) against the shipped value **and**
a blind equal-budget round-robin. "Bounds" are plausible experiment bounds proposed from the code's own validators
and comments, not validated values. Risk: L = order/pace only, M = changes which subjects or pages are looked at
(can starve subjects or change evidence gathered), H = touches what the owner reads or what counts.

| # | Parameter (where) | Type | Current value | Plausible bounds | Risk | Prior evidence (do not upgrade) |
|---|---|---|---|---|---|---|
| 1 | `recheck_order` (config.py:213, recheck.py:60-61) | enum strategy | "staleness" | {staleness} ∪ "+"-joins of {rate, seen, rotation} (validator state.py:171-177) | L | 14 orders, all "no evidence" (ADR-060) |
| 2 | `recheck.DEPENDENT_WEIGHT` (recheck.py:56) | float | 0.0 | [0, 1] | M | 1.0 / 0.25 / 0.1 lowered retention on development (recheck.py:56-58) |
| 3 | `recheck_per_tick`, `recheck_daily` (config.py:206-207) | int | 1, 4 | [0, 3], [0, daily_autonomous.tasks] (validator allows 0-100) | M | idle re-check "no evidence of gain" (-0.019 / -0.004); only with the owner's `idle_recheck` |
| 4 | `allowance_division` + `reach_share` (config.py:310-311; autonomy.py:850-852) | enum + float | "race", 0.25 | {race, reserve, yield}; share in `YIELD_BOUNDS` [0.1, 0.9] | M | ADR-064: reserve-0.25 "harm", reserve-0.5/0.75 and yield "unsafe"; no gain beyond sd |
| 5 | autonomy priority `WEIGHTS` (autonomy.py:69-70) | 7 floats | goal 1.0, contradiction 1.0, hypothesis 0.8, prediction_uncertainty 0.8, source_change 0.7, stale 0.6, gap 0.5 | each [0, 2] | L | never measured separately |
| 6 | salience `WEIGHTS` + `salience_attention` (salience.py:36-37; config.py:249) | 7 floats (sum 1) + bool | novelty .15, contradiction .20, staleness .15, confidence_shortfall .15, owner_importance .15, potential_consequence .10, prediction_discrepancy .10; off | each [0, 0.5], sum 1 | L | "not exercised by this world"; never changed the first pick (ADR-056) |
| 7 | curiosity `IMPORTANCE` (curiosity.py:46) | dict of floats | accepted 1.0, provisional 0.7, stale 0.7, held 0.4, monitor 1.2; ×1.5 after a failed prediction | each [0.2, 1.5] | M | changes the tick's top-10 pool cut-off; unmeasured |
| 8 | futility `FUTILE_STREAK`, `FUTILE_GAIN`, `FUTILITY_FACTOR` (curiosity.py:41-43) | int, float, float | 2, 0.01, 0.25 | [1, 6], [0.001, 0.05], [0.1, 1.0] | M | always on; baseline spent 38-54 % of curiosity budget on unresolvable subjects before Wave 1 (ADR-051) |
| 9 | learning progress `LP_WINDOW`, `PROGRESS_SHARE`, `LP_HALF_LIFE`, `LP_FLOOR` (curiosity.py:48-56; switch config.py:186) | int, float, s, float | 6, 0.5, 7 d, 0.05; off | [3, 12], [0.25, 0.75], [1 d, 30 d], [0.05, 0.5] | M | failed its preregistered rule: timer 0.139 -> 0.126 bits/budget |
| 10 | recalibration `RECALIBRATION_WINDOW`, `PRIOR_SHIFT`, `PRIOR_TILT` (evolution.py:733-735) | int, float, float | 100, 16.0, 16.0 | [50, 500], [4, 64], [4, 64]; `RECALIBRATION_MINIMUM` only **raised** from 20 | L | simulation only: 0.0436 -> 0.0165 on synthetic held-out streams; effect on research unmeasured |
| 11 | `min_gain` (autonomy.py:65, owner policy) | bits | 0.05 | [0.05, 0.5], raise-only | L (raising) | admission parameter: lowering admits more unasked work (class X) |
| 12 | `cooldown`, `idle_interval` (autonomy.py:66-67) | s | 86 400, 300 | [86 400, 604 800], [300, 3 600], raise/lengthen only | L | lowering the cooldown re-opens the relaunch loop (36 vs 15 launches, ADR-050) |
| 13 | `GOAL_WINDOW`, `CHANGE_WINDOW` (autonomy.py:71-72) | s | 7 d | [1 d, 30 d] | L | unmeasured |
| 14 | `predictions.MAX_REFRESHES` (predictions.py:27) | int | 5 | [1, 12] (within the task cap) | L | unmeasured |
| 15 | `strategy_selection` arms and `strategies.WINDOW` (strategies.py:49) | enum + int | "gate" (inactive); 100 | WINDOW [30, 300]; gate rules and `MIN_EFFECT` stay fixed (evaluator) | M | held-out +0.130 / +0.080; withheld run never made |
| 16 | procedural provider weights (`update_research_policy`, evolution.py:1179-1241) | per-provider float | 1.0 (neutral; advisory, no reader) | already bounded: step 0.1, [0.5, 1.5], ≥ 5 sources | M-H | no reader; yield = sources behind **own** verified conclusions, so wiring it would reward sources that echo the system (needs the provenance fixes first) |
| 17 | per-mode reading depth inside `budget_ceiling`: `MODE_BUDGETS` pages/queries (config.py:32-42), `CANDIDATE_FACTOR` (orchestrator.py:115), `MAX_FOLLOW` (:110) | ints | e.g. fact_verification 8 pages / 6 queries; 3; 2 | per field [0.5×, 1.5×] of today, clamped to the ceiling | M | changes evidence gathered and cost; unmeasured per field |
| 18 | `adaptive_depth` `DEPTH_MIN_PAGES`, `DEPTH_PATIENCE` (orchestrator.py:111-112) | int | 4, 2 (switch off) | [2, 8], [1, 4] | M | ADR-054: equal rates, 22 of 581 fewer pages, wall time not lower |
| 19 | `read_ahead` (config.py:143) | int | 4 | [1, 16] (validator) | L (performance only) | about half the waiting at 4 (config.py:130-142) |
| 20 | semantic retrieval `candidates` (semantic.py:78) | int | 10 | [5, 50] | L-M | only when the owner turned semantic memory on |
| 21 | `reflection_interval_days` (config.py:218) | float | 7.0 | [1, 365] (validator) | L | reflection not exercised by any world |
| 22 | reflection `MIN_MODE_TASKS`, `UNDERPERFORM` (reflection.py:43-44) | int, float | 3, 0.2 | [3, 20], [0.1, 0.5] | L | detection thresholds of a display/question; unmeasured |
| 23 | freshness TTLs **for re-check scheduling only** (`temporal.FRESHNESS`, temporal.py:24-37) | s per class | 3 h / 2 d / 7 d / 30 d / 365 d | [0.5×, 2×] | H unless split | the same TTL decides staleness shown in answers and memory-answer eligibility; must be split into a scheduling copy before any adaptation |

Explicitly **not** candidates (classes E and X of section 2.13): `VERIFICATION_MIN_CONFIDENCE`, `DISPUTE_WEIGHT_RATIO`,
`CATEGORY_POLICY`, reliabilities and age factors, every shingle/Jaccard threshold, `auto_provisional_*`,
`SIMILAR_KEY`, `MIN_QUESTION_RELEVANCE`, all provenance switches and their bounds (`EMISSION_LIFETIME`,
`ECHO_*`), `supersession*`, `memory_check`, semantic `floor`/`pair_*`, reasoning guard rules, monitoring
`MIN_ITEMS`/`MIN_BLOCKS`/`TARGET_RISK` (they decide whether a fitted map applies), `selective_answering`,
`strategies.MIN_EFFECT` and the gate rules (the evaluator), `RECALIBRATION_MINIMUM` downwards, every owner switch,
allowance and question budget, `MAX_DERIVATION_DEPTH`, `MIN_RELEVANCE`, `AUTONOMOUS_DEFER`, monitor `MIN_INTERVAL`,
`reflection.MAX_ACTIONS`, `curiosity.MIN_GAIN`, quiet, tombstones and forget bounds, `model_adaptation_guard`.

Design consequence: the safe surface (rows 1-15) is exactly the class of levers whose every measurement so far was
void against a blind equal-budget schedule. Before any adaptive policy over them is worth building, a fixed-policy
arm, the shipped value and a blind round-robin of the same allowance must be compared on fresh, sealed worlds (the
source and learning-cycle withheld sets named in `genesis_final_uses.jsonl` are spent).

## 3. Memory and time scales

### 3.1 Inventory

| Time scale | Store | Lifetime / bound | Forgetting | Label |
|---|---|---|---|---|
| Working memory | `pending` | open questions close after 7 d (`QUESTION_TTL_SECONDS`), or "resolved by evidence" when the policy changes (`_decide` :261-275); web questions do not decay | rows scrubbed of forgotten roots (`_SCRUB_TABLES`), deleted with their epoch | implemented and empirically supported (`test_open_questions_expire_after_seven_days`) |
| Fast / episodic | `evidence` journal | `expires_at = recorded_at + evidence_ttl_seconds` (7 d default, F) unless `promote` (`governance.promote` :691 → `retention='promoted'`, no expiry) | tombstone (`tombstones` reasons forgotten/expired/epoch_forgotten/partner_forgotten, v1 :198) | implemented and empirically supported |
| Fast / episodic | `epoch_streams` (v5 :308) | same TTL; "evidence about which panel this is, never training data" | deleted by sweep/forget; no tombstone (restore drops streams the live file no longer holds) | implemented |
| Slow / consolidated | `evidence_consolidated` (v14) | never expires; cap 1e6 (O) | only by forget (event via tombstone seq, consolidated seq, partner, camera, epoch) | implemented and empirically supported |
| Semantic | beliefs (computed); `belief_revisions` (audit) | — | revisions scrubbed (`scrub_roots`) and causes rewritten to `evidence:#forgotten` (`_forget_causes` :200) | implemented |
| Structural / procedural | `graph_revisions` (never deleted: trigger `graph_revisions_never_deleted`, v15), `graph_lineage`, `scoring_rules` (immutable), `datasets` (owner-deleted, blob/note/sha erased) | permanent | dataset forget invalidates and erases learned weights, metrics and scores (`erase_learned_from` :584, ADR-048) | implemented and empirically supported (`test_forget_dataset_erasure.py`) |
| Owner-taught structure | `changepoints`, `epoch_links`, `epoch_contexts`, counters | permanent | deleted with roots/epochs; counters never | implemented |
| Imagined | `imagined`, `imagined_refs`, `imagined_forgotten` (v17) | ≤ 1000 rows, ≤ 7 d (O); oldest evicted | `purge_orphans` (:175) on every forget/sweep; `remove_naming` (:326) for text naming a forgotten root (also inside base64/zlib/gzip/PNG text, bounded) | implemented and empirically supported |
| Telemetry | `<db>.resources/internal-state.jsonl` | 720 samples (6 h at 30 s) | outside the file: "not in checkpoints, not something forget needs to reach" (`internal_state.py:19-22`) | implemented |

### 3.2 Replay, rehearsal, interleaving

- **Replay / rehearsal: architecturally absent.** "Rehearsal and replay remain absent" (`ARCHITECTURE_AUDIT.md:52`).
  The only things named "replay" are (i) `checkpoints._replay` (re-applying forgets to an archive copy), (ii) the
  counter `replay_updates` (graph operations, B7), (iii) `recall.run` "Replay a dataset through the active graphs"
  (`recall.py:23`), an offline evaluation pass.
- **Interleaving: architecturally absent**, and for beliefs not meaningful: the posterior depends only on counts per
  (channel, root, segment, corrected reading) (`_model` :545); order matters only for segment assignment by seq. In
  the graph learner order matters (online LMS over windows) and there is no interleaving or replay of older datasets;
  interference is controlled only *after* learning, by gate check (c) on older held-out datasets.
- Because copies of one sample count once and simulated evidence counts like observed (section 0, item 8), the
  directive's "prevent repeated exposure from being counted as independent corroboration" is structurally guaranteed
  for beliefs **only if** MCS replay never writes to the journal or the consolidated table. `imagine._add` (:173)
  writes `provenance 'simulated'`, actor `'imagination'` rows only into the in-memory sandbox copy
  (`test_imagine.py::test_a_write_in_the_sandbox_never_reaches_the_live_file`).

## 4. Metacognition already present

### 4.1 In the core

| Record | What | Source of truth | External outcome or self-report? | Label |
|---|---|---|---|---|
| Internal-state record `nsf.internal_state/1` (`internal_state.snapshot` :196) | memory level, background gate, audio, model slots/locks, idle, write regulation, research queue, worker heartbeat, model calls, knowledge staleness, prediction errors, disagreement, quiet, history, forecast; each field `{value, source, at, age_seconds}` (`_field` :50) | measurements of host/stores; "Nothing here is inferred by a model" (:6) | measurement (operational), not competence | implemented and empirically supported (`test_internal_state.py::test_every_field_says_what_it_measured_where_from_and_how_old`) |
| Self-description `nsf.self-description/1` (`self_description.build` :677) | doing / knows / uncertain / can / decisions / resources / internal_state / provenance / recent; every field with source and age; carries `state_version`; `consistency()` (:954) checks it against existing surfaces | assembled from stores; nothing model-written | self-report *assembled from records*; the "uncertain" section reads the least certain belief factor (`_beliefs` :211) and the executive decision computed now (`_executive_now` :445) | implemented and empirically supported (`test_self_description.py::test_an_ablated_section_cannot_answer_its_probes`, `::test_a_tampered_record_is_caught`) |
| Information gain beside decisions (`information.assessed_gains` :121) | exact EIG per subject, `p_informative`, score | model-internal (assumes the fixed noise model) | model self-assessment of what it would learn; not settled against realised information | implemented (display) |
| Decision reasons (`decisions.reason`, `_policy` texts) | every number that decided (p, llr, thresholds, budget) | fixed rules | self-report of a deterministic rule | implemented |
| `unidentifiable` with "why" (`_assess` :736-748, `_mechanism_why` :678) | which factor is unresolved and why (joint flip symmetry, too few readings) | exact posterior | model-internal | implemented and empirically supported |
| `explain()` (:1206) | per factor: supporting / counter-evidence (latest 50), totals, uncertainty text, last 20 revisions | journal + consolidated | model-internal | implemented and empirically supported (`test_explain_lists_support_counterevidence_and_uncertainty`) |
| Executive precision report (`executive.precision` :377, `nsf regulation --precision`) | per rule and epoch: confirmed / rejected / answered / withdrawn / expired / open; precision = confirmed/(confirmed+rejected) | owner answers (changepoints, epoch_links, knowledge review) | **external outcome** (the owner), display only | partially implemented (measured, consumed by nothing; `test_precision_report.py`) |
| Habitual vs deliberate (`information.processing` :209, `report` :224) | whether a decision rests on a matched earlier setup; habit-stopped counts | epoch_links, pending, changepoints | external (owner answers) | implemented (display) |
| Retrospection (`imagine.retrospect` :361) | which reading or owner answer most moved a belief: exact leave-one-out on the sandbox | exact model | model-internal counterfactual | implemented and empirically supported (`test_retrospection_is_exact_leave_one_out_and_groups_interchangeable_readings`) |
| Graph decision records (`graph_revisions.decision`) | every gate check with numbers, thresholds, rule | held-out data | **external** (held-out datasets, though simulated) | implemented and empirically supported |
| Recall verdict (`recall.run`) | selected MSE, context share, unknown fraction | dataset outcomes | external (offline) | implemented but experimentally limited |
| Readiness of real outcomes (`readiness.report`, ADR-058) | how far each outcome-learner (web side) is from its minimum | web records | external counts | implemented (web side; no core learner listed) |
| Competence / deficiency / failure records | — | — | — | **architecturally absent** in the core: no competency map, no deficiency registry, no error taxonomy, no record of a belief that turned out wrong. The closest: changepoints confirmed=1 (a belief that was right until τ), graph rejections with failed checks, `web_metrics` (web side). |

Everything in the core's metacognition is computed by fixed rules; none of it is model text (`self_description.py:1-3`;
`test_self_description.py::test_no_claim_of_experience_in_what_it_says`). What is measured from **external outcomes**:
owner answers (changepoints, links, answer prior, precision), graph held-out scores, recall errors. What is
**self-referential**: EIG, `p_informative`, explanations, unidentifiability, retrospection, the internal-state record
(host measurements, not competence).

### 4.2 The monitoring record per research answer (ADR-054)

- `monitoring.assess` (`monitoring.py:299-340`) writes `report["monitoring"]` per research task (setting
  `answer_monitoring`, default True, `config.py:234`), stored in `web_tasks.result` (forget of the task removes it;
  ADR line 2662-2663). Fields: `version, kind (verdict|answer|none), statement, confidence, confidence_note,
  claim_probability, score, components, signals, sufficiency {enough, why, shown}, threshold, below_threshold,
  selective_basis, target_risk, calibration {stratum, applied, fitted_on}, decision, note`. No model call; changes no
  verification state, answer or knowledge.
- Score = sum of named log-odds terms with **fixed, never fitted** `WEIGHTS` (`:65-75`): state ±1.0,
  per contradiction −0.25 (≤2), stale −0.25, per dependent group −0.5, guard refusals 0.0, model abstained 0.0,
  critique 0.0, memory agrees +0.25 / disagrees −0.25. `claims.dependence` feeds `independence`
  (one family of sites, citation links; `independence_groups` unchanged).
- Calibration maps: isotonic PAV with Beta(1,1) per block (`fit`, `:208-226`), applied only with ≥ `MIN_ITEMS = 30`
  items in ≥ `MIN_BLOCKS = 3` blocks (`:58-59`, `applied`, `:229-233`). Shipped
  `webcortex/data/monitoring_calibration.json`: answer n = [3,2,1], verdict n = [15] (1 block), claim n = [4,4]; all
  `applied: false`. **So in production `confidence` is always None and the record says "not enough development
  data"**; `claim_probability` is the unfitted logistic (fitted claim map was worse: Brier 0.034 vs 0.016 dev,
  0.042 vs 0.022 held-out, ADR line 2606-2608).
- Measured (`docs/quality/evidence/genesis_monitoring.json`; ADR lines 2638-2660): on **10 held-out claims, all
  answered correctly**, adding the state lowers Brier 0.122 → 0.022 (verdict-word rule 0.0025). The terms
  `independence`, `guard`, `critique` are 0 on every corpus item: **untested**. The earlier "calibration gain"
  claim was withdrawn by review B5. Self-critique marks: precision 0.07, recall 1.0 against 3 known-false sentences
  on two live runs (`monitoring.py:61-67`) → weight 0.
- Tests (`test_monitoring.py`, 22): `::test_defaults_record_only`,
  `::test_answer_monitoring_adds_the_record_and_changes_nothing_else`,
  `::test_a_map_on_too_little_development_data_shows_no_number`,
  `::test_claims_use_the_unfitted_score_whatever_map_is_shipped`,
  `::test_the_models_wording_never_moves_the_confidence`,
  `::test_the_self_critique_is_one_named_weak_input_and_never_a_gate`,
  `::test_dependence_sees_one_family_of_sites_without_changing_independence_groups`.

### 4.3 Abstention, selective answering, escalation, adaptive depth, the memory gate

- **Selective answering** (`selective_answering`, default **False**, `config.py:235`): `decision =
  not_enough_evidence` when weak; weak = `sufficiency()` (`monitoring.py:271-296`: < `MIN_GROUPS = 2` independent
  groups, one family, citation, stale, unverified state) because no map applies; `apply_note` prepends a plain line,
  quotes stay (`:349-356`). Measured: "**No held-out evidence about selective answering**: no held-out answer is
  wrong, and the sufficiency decision would withhold 12 of 20 right held-out answers (development: withholds 3 of
  the 3 wrong and 12 of the 18 right)" (ADR line 2647-2649). Test
  `::test_selective_answering_leads_with_plain_words_and_keeps_the_quotes`,
  `::test_a_fact_check_is_held_back_by_sufficiency_not_by_a_number`.
- **Verification escalation** (`verification_escalation`, False; `monitoring.escalation`, `:363-375`,
  `ESCALATION_MIN_SECONDS = 15`): one more independent source inside the task's own budget. Measured "no key metric
  changed" (+6 pages, +28 queries for 14 tasks) (ADR line 2651-2652). Tests
  `::test_verification_escalation_reads_one_more_independent_source_inside_the_budget`,
  `::test_no_escalation_without_room_in_the_budget`.
- **Adaptive depth** (`adaptive_depth`, False): stop after 4 pages, a verified statement, and 2 pages with no gain.
  Measured "equal rates at 22 fewer pages of 581, wall time not lower" (ADR line 2652-2653). Depth record
  (`monitoring.depth`, `:406-425`: verified-after-page curve) is recorded always with monitoring. Test
  `::test_adaptive_depth_stops_reading_once_pages_stop_adding_verified_statements`.
- **Model abstention** in the reasoning guard: `reasoning.abstained` when the model wrote no sentence the guard
  could keep (`reasoning.py:3373-3378`); shown in monitoring with weight 0. The self-critique pass
  (`InferenceConfig.self_critique`, default True, `inference/config.py:55`) may flag sentences; a flag removes a
  sentence only when an objective check confirms it (`reasoning.py:74-77`) — the model's judgement alone never
  removes anything.
- **Memory gate** (`memory_gate.confirm`, `memory_gate.py:42-80`; setting `memory_check` default True,
  `config.py:105`; `TIMEOUT = 8 s`, `MAX_ITEMS = 8`): an answer model confirms a stored statement answers exactly
  what is asked before memory answers without the web; can only send the question to the web; failure → lexical
  decision stands. Measured against a **labelled** memory set (`docs/quality/evidence/
  accel_after_memory_answer_check.json`; `memory_gate.py:5-10`): accepts 86/96 right statements and 1/288
  wrong-property statements (lexical test 64/96 and 94/288). Tests (`test_memory_gate.py`, 14), e.g.
  `::test_each_statement_is_judged_in_its_own_call_so_one_cannot_speak_for_another`,
  `::test_a_statement_the_model_refuses_sends_the_question_to_the_web_instead`,
  `::test_when_the_check_cannot_run_the_lexical_decision_stands_and_the_event_says_so`.

### 4.4 Reflection and critique (ADR-055)

`reflection.report/reflect` (`reflection.py:61-212`; settings `reflection` False, `reflection_interval_days` 7.0,
`reflection_model_summary` False, `config.py:217-219`; activity `tick.reflection`, `background.py:79-83`;
scheduled from `scheduler.py:566`): deterministic five sections (learned, failed, assumptions, missing,
strategies), every line names record ids, no model text; ≤ `MAX_ACTIONS = 5` actions (re-check marks, abandon only
with `hypothesis_abandon`, one owner question about a mode whose external-outcome rate is > `UNDERPERFORM = 0.2`
below overall with ≥ `MIN_MODE_TASKS = 3`, `:40-45`, `:131-143`). Table `web_reflections` (schema v18,
`schema.py:803-806`). Optional model summary stored as imagined `inference` (never evidence). "No line is a gate"
(ADR line 2726). Measured: a report 2 ms (ADR line 2802); **no benefit measured**; reflection ships off. Tests
`test_knowledge_evolution.py::test_reflection_is_deterministic_traceable_and_bounded`,
`::test_reflection_actions_queue_re_checks_and_never_change_knowledge`,
`::test_an_optional_model_summary_is_an_inference_in_the_imagined_store_never_knowledge`,
`::test_forgetting_drops_the_reflection_lines_that_name_it`. Measured gap (ADR-056): adversarial case
`reflection_bounded_when_everything_asks` failed (21 lines vs MAX_LINES 20) before Wave 2 lane X's cut fix.

`evolution.compete(key)` (`:428-450`): dampened (LR (0.8/0.2)^0.5 per independent group) comparison of open
hypotheses with "other"; display only, "ranks nothing and decides nothing"; test
`::test_competing_hypotheses_are_compared_with_dampened_likelihoods_and_other`. Unmeasured.

`evolution.metrics` (`:944-1009`) is the existing "metacognition from real records": verified knowledge gained /
owner-accepted, gaps opened/resolved, contradictions clarified, prediction accuracy + calibration, memory-answer
rate, requests per verified claim, information-gain bits; explicitly no storage counts (`:1002-1003`). Snapshot only
with `--record`. Display only; test `test_evolution.py::test_metrics_are_computed_from_the_records`.

### 4.5 Competence, deficiency and failure records

**Architecturally absent** in both the core and the Web Cortex: no competency map, no deficiency registry, no
error taxonomy, no record of a belief that turned out wrong. The closest pieces: `changepoints` with
`confirmed=1` (a belief that was right until τ), graph rejections with their failed checks, `web_metrics`,
`evolution.metrics` (`webcortex/evolution.py:944-1009`, display only, no strata) and `readiness.report`
(counts against each learner's minimum).

### 4.6 External outcome against self-assessment

| Signal | Measured against |
|---|---|
| Prediction outcomes, calibration, recalibration | later verification by the system's own pipeline (not an oracle); benchmark ground truth only in simulation |
| Strategy reward | own verification / own settlement (not self-reported mode stats) |
| `web_feedback.info_gain` (realised gain), learning progress, futility | entropy change of the system's own posterior — self-measured |
| Monitoring weights, salience weights, autonomy weights | declared by hand, never fitted |
| Monitoring maps, selective threshold | benchmark ground truth (fictional offline corpus, dev split only; not applied) |
| Memory gate | labelled memory set (external labels) |
| Caution triggers | held-out benchmark worlds (ground truth) |
| Self-critique | weight 0 because measured non-predictive against a gold corpus |
| Owner answers to prediction-failure / contested / research questions | the owner (external) — used by knowledge review, not fed back into any learner |

No component uses model self-assessment as a gate (ADR-054 decision 1, ADR-055 alternatives rejected).

Adapted from outcomes in the Web Cortex today: only the ADR-046 recalibration map (computed on read, order only)
and, as a fixed rule over outcome history, the futility factor. Every other number above is a constant or an owner
setting.

## 5. Prediction and settlement

### 5.1 In the core

| Predictor | Prediction | Stored? | Settled against? | Scoring rule | Who consumes the error |
|---|---|---|---|---|---|
| Change detector (`_detect` :837) | "scope X flipped at τ" with llr, alternatives, ambiguity | only as `pending(kind calibrate/ask)` with "(evidence through #H)" | owner confirm/reject → `changepoints.confirmed` | precision = confirmed/(confirmed+rejected), display only | nobody (B2) |
| Epoch match (`match_epochs` :1101) | posterior that the epoch is earlier setup E | `pending(scope epoch:E)` | owner continue/new → `epoch_links` / counters | precision (display); counts feed `answer_prior` | `answer_prior` — **the only consumer of a prediction outcome in the core** |
| Predictive P(next reading) (`imagine._predictive` :203; implicitly `_infer` log marginal) | exact P(next corrected reading of a factor) | no | no | none | none. Note: `inference["log_marginal"]` (:616) is by the chain rule the *prequential* log score of the epoch's readings under the fixed model — a proper scoring rule that is already computed on every read and used by nothing but the change detector and EIG. |
| EIG (`information.py`) | expected bits from the next 3 readings | display in decision output | no (realised information is never computed against it) | none | information-v1 ranking (opt-in) |
| Graph one-step (`recall.run`, `GraphRecall.predict`) | next target per graph, committed before outcome | no (only the verdict, and a pending question if unknown) | yes, within the run, MSE | MSE | the selector within that run only |
| Graph multi-step (`forecast.forecast`) | mean, sd, skill at horizon k; push consequence | no | no | none | none (B3) |
| Graph dynamics in epoch matching (`_graph_dynamics` :1068) | Gaussian likelihood of a stream under the active graph | no | n/a (it is a likelihood) | log-likelihood | match ranking |
| Kept what-if / question values / retrospect (`imagine.keep`) | imagined record with outcome slot | `imagined` (kind simulation) | slot fillable once by `imagined.observe` | none in core | none (B4) |
| Web predictions (`web_predictions`, v8 :469; `webcortex/predictions.py`, scenarios) | out of lane; read by internal_state | yes | yes (confirmed/error/inconclusive) | Brier/ECE web side | web calibration (ADR-046) |

No Brier score or log loss exists in the core. A typed prediction record with target, horizon, mechanism version,
settlement criteria and measured error (directive §8) is **architecturally absent** in the core; the nearest typed
records are `web_predictions` (criteria, probability, deadline, outcome) and the imagined store's outcome slot.

### 5.2 The Web Cortex: two prediction families, one table

**Table `web_predictions`** (created in schema version 6, `instance/schema.py:415`; rebuilt in version 8,
`schema.py:469-482`): `id, knowledge_id, hypothesis_id, expectation (<=500 chars), criteria (JSON), probability
(CHECK 0..1 or NULL), check_after, deadline, created_at, task_id, checked_at, outcome ∈ {confirmed, error,
inconclusive} | NULL, detail (JSON)`; CHECK `knowledge_id IS NOT NULL OR hypothesis_id IS NOT NULL`. Indexes
`web_predictions_due(outcome, check_after)`, `web_predictions_hypothesis`. Column list in code:
`predictions.COLUMNS` (`webcortex/predictions.py:24`), `evolution.P_COLUMNS` (`evolution.py:59`).

Family A — **"still holds at next refresh"** about a knowledge item.
- Made by `orchestrator._predict` (`orchestrator.py:3063-3074`) for each new provisional item, via
  `predictions.add` (`predictions.py:44-65`); `check_after = now + temporal.ttl(freshness_class)`.
- `probability` = the item's stored `confidence` at creation (clamped 0..1, `predictions.py:54-55`): this is the
  forecast scored. `criteria` = `{knowledge_id, key, values, polarity, confirmed_when: "the refresh finds the same
  values and polarity", error_when: "a newer value supersedes it or a source contradicts it", inconclusive_when:
  "the refresh finds no evidence about it"}` (`predictions.py:56-59`).
- Settlement: `predictions.check_due` (`predictions.py:149-201`), called by `scheduler.tick` (`scheduler.py:605`)
  submits a refresh task (`knowledge.refresh`, origin `refresh:<kid>`, at most `MAX_REFRESHES = 5` per pass,
  `predictions.py:27`) and settles once it is terminal via `check` (`predictions.py:108-146`) and `_verdict`
  (`:91-105`): `superseded`/`contested` in the refresh's consolidation summary → `error`; id in `strengthened` or
  `unchanged` → `confirmed`; otherwise `inconclusive`. Web off → stays due (not settled); a refresh stopped by quiet
  → `task_id` cleared, stays due (`:164-174`). Tests: `test_scheduler.py::test_prediction_check_outcomes`,
  `::test_tick_autonomous_refreshes_due_predictions_within_the_daily_cap`,
  `::test_due_predictions_stay_due_while_web_access_is_off`,
  `test_background.py::test_a_refresh_stopped_by_quiet_leaves_its_prediction_due`.
- Effects of a settlement (`check`): `error` → `prediction_error` event; `premises.failed_prediction` marks
  dependents "to re-check" (`:126-129`); `evolution.knowledge_prediction_error` writes the graph path
  prediction → observation → error → revision and, if the item has contradicting claims, opens a hypothesis
  (origin `prediction_error`) (`evolution.py:639-669`); an owner question "Prediction failed … Keep it as
  knowledge?" within the web question budget (`predictions.py:132-136`). `confirmed` on a provisional/accepted
  item → the next prediction is recorded (`:137-139`). Always `evolution.record_calibration` (`:142`) and a
  `feedback` event. **No settlement changes the item's confidence, status or verification state**; only the owner's
  answer to the question can.

Family B — **hypothesis predictions** (`evolution.predict`, `evolution.py:245-273`).
- Table `web_hypotheses` (schema v8, `schema.py:456-466`): origin ∈ {insufficient, conflicting,
  temporally_unresolved, disputed, not_evaluated, gap, prediction_error, owner}; status ∈ {open, supported, refuted,
  revised, abandoned} (`evolution.py:38-40`). Side table `web_hypothesis_details` (schema v18, `schema.py:769-776`):
  `assumptions, counter_evidence (CHECK no 'imagined:'), expected_info_gain, cost, revisions` (setting
  `hypothesis_fields`, default **True**, `config.py:193`; `evolution._describe`, `:341-370`).
- Made by `open_hypothesis` (`evolution.py:281-317`) from consolidation's research opportunities (unverified
  clusters, `consolidate.py:1450`; at most `MAX_HYPOTHESES_PER_TASK = 20`, `:42`), from a failed knowledge
  prediction, or by the owner (`nsf knowledge hypothesize STATEMENT --probability P --deadline-days D`, default
  P 0.5, 30 d; `evolution.py:1398-1401`). `probability` = the hypothesis' verification `confidence` (posterior)
  clipped to [0.01, 0.99] (`_clip`, `:68-70`) or the owner's estimate. `deadline` = min(class TTL,
  `MAX_HORIZON = 30 d`) (`:43`, `:312-316`).
- Settlement: `evolution.observe` (`evolution.py:535-619`), called from `consolidate.run` (`consolidate.py:2022`)
  with the task's `(cluster, verdict, statement)` list. Match = the hypothesis the task was created for
  (`_linked_match`, coverage of key tokens > `MIN_LINKED_COVERAGE = 0.5`, `:48`, `:516-532`) else lexical key
  similarity ≥ `consolidate.SIMILAR_KEY`. Rule (`:572-576`): ADR-035 `supported` + same values/polarity →
  `confirmed` (hypothesis `supported`); `supported` + conflict/series, or `disputed` + same → `error`
  (hypothesis `revised` or `refuted`; template error analysis with `_alternatives`, `:465-477`; a revised
  hypothesis with its own new prediction, `_revise`, `:494-506`); anything else is tracked in
  `detail.observations` (last 10) and the prediction stays open. `expire` (`:622-636`): past deadline →
  `inconclusive`; with `hypothesis_abandon` (default **False**, `config.py:196`) a derived hypothesis whose every
  prediction expired with no tracked observation → `abandoned` (`abandon_if_unsupported`, `:406-425`).
  A hypothesis is never knowledge: `supported` sets a status only; knowledge comes only through consolidation and
  the owner's review (schema comment `schema.py:454-455`).
- Tests: `test_evolution.py::test_prediction_lifecycle_confirm_error_revision_expiry_and_calibration`,
  `::test_unverified_clusters_are_held_as_hypotheses_with_a_testable_prediction`,
  `::test_a_failed_knowledge_prediction_links_the_error_to_its_revision`;
  `test_knowledge_evolution.py::test_a_new_hypothesis_records_assumptions_information_gain_cost_and_its_revisions`,
  `::test_abandoned_only_by_the_evidence_rule_and_only_when_switched_on`,
  `::test_a_hypothesis_with_tracked_evidence_is_not_abandoned`.

**What "outcome" means here (important for MCS).** Both families are settled by the system's **own verification
pipeline** reading later web pages (ADR-035 `supported`/`disputed`, consolidation's `superseded`/`contested`), not
by an independent oracle. So the "external" outcome inherits every known weakness of source-independence and
own-text detection (copies counted twice, own echoes, `attribution_independence`/`echo_recognition`/
`own_text_provenance`/`source_derivation` all off by default; see the epistemic-integrity section). Only the
simulated benchmark worlds have ground truth. `inconclusive` is excluded from scoring. A prediction whose settling
task was forgotten keeps its outcome but stops counting (`evolution._counted`, `:674-680`; ADR-048).

Missing against directive §8 "prediction records": no explicit time-horizon field other than check_after/deadline;
no "prediction mechanism and version" field (kind is derived: `_KIND_SQL`, `evolution.py:854-855`); expected outcome
is binary only (no distribution); supporting evidence is implicit (claims via `web_claim_links`); no measured
prediction error beyond the binary outcome; no other prediction families (no sensory, contextual, action-
conditioned, strategy-effectiveness or expected-learning-outcome predictions are recorded as predictions in the web
cortex; expected information gain is stored per hypothesis in `web_hypothesis_details.expected_info_gain` but never
settled against a realised value per investigation — see section 2.9).

### 5.3 Scoring: Brier, calibration bins, recalibration (ADR-038, ADR-046, ADR-048)

- `evolution.calibration(db, since=)` (`evolution.py:683-715`): over settled `confirmed`(=1)/`error`(=0) rows with a
  probability: n, inconclusive count, Brier, base rate, reference Brier `base(1-base)`, skill `1 - brier/ref`, ECE,
  `CALIBRATION_BINS = 10` (`:45`) reliability bins. Snapshot to `web_metrics` kind `calibration` at every
  settlement (`record_calibration`, `:931-933`; table `web_metrics`, schema v8 `schema.py:504-508`, kinds
  `calibration|evolution|procedural|adaptation`). **Consumer of the snapshots: `nsf knowledge calibration` only**
  (ADR-046 read/write table, ADR lines 1478-1486).
- **Recalibration (ADR-046, setting `calibrated_forecasts`, default True, `config.py:171`)**: per forecaster kind
  (`knowledge`, `hypothesis`, `owner`; `RECALIBRATION_KINDS`, `evolution.py:728`) a map
  `logit q = logit p + shift + tilt·(logit p − centre)` fitted by penalised max likelihood (`_solve`, `:753-787`)
  over the last `RECALIBRATION_WINDOW = 100` settlements, identity below `RECALIBRATION_MINIMUM = 20`, Gaussian prior
  precision 16 on shift and tilt, tilt ∈ [−1, 1] (`:732-736`), output clipped [0.01, 0.99]. Computed on read, no
  stored parameter (`recalibrations`, `:875-881`). Change-point drop (ADR-048) built but **off**:
  `RECALIBRATION_CHANGE_THRESHOLD = None` (`:740`; test
  `test_recalibration.py::test_a_change_of_habits_can_be_detected_but_is_not_acted_on_by_default`).
- **Consumers of the mapping**: (1) `autonomy.candidates` (`autonomy.py:537`, `:581`, `:600`): the
  `prediction_uncertainty` signal and, for hypotheses, `info_gain_as_read` that multiplies priority — **order
  only**; admission (`min_gain`) uses the stated forecast's gain (`:649`, `:666`; ADR-046 decision 5, ADR line
  1517-1526). (2) `scenarios.futures` q (`scenarios.py:79-80`). Nothing else: no stored forecast, confidence,
  verification state or threshold moves. Tests (27 in `test_recalibration.py`), e.g.
  `::test_the_mapping_orders_admitted_candidates_and_never_decides_whether_one_is_researched`,
  `::test_a_hypothesis_below_min_gain_as_stated_stays_refused_whatever_the_reading`,
  `::test_stored_forecasts_and_knowledge_are_never_rewritten`,
  `::test_forgetting_a_knowledge_item_takes_its_settled_forecasts_out_at_once`,
  `::test_a_restored_copy_reads_forecasts_from_the_rows_it_holds`,
  `::test_the_simulation_is_deterministic_and_the_recorded_evidence_is_what_it_gives`.
- **Evidence** (simulation only, `webcortex/bench/calibration.py`, `docs/quality/evidence/open_items_calibration.json`;
  ADR lines 1534-1558): 108 settings on 11 development streams, rule fixed before the run; held-out 13 streams: mean
  squared distance to the true probability **0.0436 stated → 0.0165 mapped**, Brier 0.2273 → 0.1999, worst stream
  change +0.0011; after a forecaster's rule reverses the map is worse for ~50 predictions (0.095 vs 0.043 held-out).
  **No measurement of its effect on research outcomes** and no real-host settlement data (ADR-058's `nsf readiness`
  reports how far each learner is from its minimum; `readiness.py:197-249`). Settlements are treated as independent
  draws though they are not (ADR line 1586-1587).
- Prequential self-check: `evolution.prequential` (`:891-904`) / `recalibration_report` (`:907-923`) shows how
  the map would have fared on the individual's own settlements.

### 5.4 What consumes a settled prediction (complete list found)

| Consumer | Effect | Admits/refuses? |
|---|---|---|
| `evolution.calibration`, `metrics` (`:944-1009`), snapshots | display (`nsf knowledge calibration`, `evolution`) | no |
| `evolution.recalibrations` → `autonomy.candidates` | priority order of admitted candidates | no (ADR-046) |
| `curiosity.rank`: knowledge with an `error` in the last `ERROR_WINDOW = 30 d` gets importance ×1.5 (`curiosity.py:45`, `:265-266`, `:294-296`) | utility order inside `rank`; through the tick's top-10 pool limit it can change which subjects reach admission | indirectly (pool cut-off) |
| `salience.score` `prediction_discrepancy` (`salience.py:100-105`) | record; order only with `salience_attention` (off) | no |
| `premises.failed_prediction` → `web_rechecks` mark | queues re-verification only with `idle_recheck` (off) | no |
| `predictions.check` error → owner question | owner may keep/reject the item | owner decides |
| `knowledge_prediction_error` / `_revise` → new hypothesis with own prediction | new autonomy candidate (`hypothesis_prediction`) | goes through admission |
| `strategies` reward (`_REWARD` includes decisive settlement, `strategies.py:69-71`) | Thompson posterior | inactive (gate) |
| `scenarios.settle` fills imagined record's outcome slot | display (`nsf imagine scenarios`) | no |
| `reflection.report` "failed" section | display / ≤5 bounded actions | no |
| `readiness.report` | display | no |

### 5.5 Scenario records (ADR-052, ADR-056) and readiness (ADR-058)

- `scenarios.py` (InstanceConfig `imagine_scenarios`, default **off**; activity `tick.scenarios`, quiet-held,
  `scenarios.py:215-229`): one imagined `simulation` record per open prediction with three futures
  P(confirmed)=d·q, P(error)=d·(1−q), P(inconclusive)=1−d, d = Laplace decisive rate of the kind (`:56-63`), q the
  forecast as read (`:79-80`); `settle` fills the outcome slot once (`:170-185`); `errors` = three-way Brier/log loss
  (`:188-212`), label `provenance.NOT_EVIDENCE`. Quarantined (ADR-049): nothing in knowledge/claims/verification/
  calibration reads it. `PER_TICK = 20`. Measured: "**not better than three equal futures**": held-out 0.681
  (reference 2/3), integrated 0.689 (ADR line 2966-2969). Tests `test_scenarios.py` (7), e.g.
  `::test_off_by_default_then_stored_only_in_the_imagined_store_and_linked_to_its_prediction`,
  `::test_settlement_fills_the_outcome_once_and_the_error_is_reported_per_mechanism`,
  `::test_at_the_store_limit_the_timer_makes_nothing_and_evicts_nothing`.
- ADR-058 for the web cortex: predictive regulation shadow is an instance/resources mechanism (no webcortex code);
  its webcortex relevance is `nsf readiness` (`readiness.py`), which reports per learner the settled-outcome count
  against `evolution.RECALIBRATION_MINIMUM`, `monitoring.MIN_ITEMS/MIN_BLOCKS`, and notes strategy selection has a
  benchmark-gain (not count) minimum (`readiness.py:197-240`). ADR-058 also found `strategies.outcomes` took 5.8 s at
  10,000 items/20,000 predictions (fixed; `strategies.py:79-81`). ADR-051 predictive regulation held-out: breaches
  avoided 0.80 ± 0.07 vs 0.06 ± 0.11 reactive on a **simulated plant** (ADR line 2225), off by default; shadow ==
  off on 48 runs (ADR-058).

## 6. Stability and stop controls

### 6.1 In the core

| Mechanism | Where | Bound / behaviour | Label |
|---|---|---|---|
| Write regulation | `store.write_allowed` `instance/store.py:790` | pauses writes at `max_evidence_rows` (1e6), below `min_free_bytes` (64 MiB, of the instance's own file system), above `max_thermal_celsius` (off by default), and whenever a fixed setting is damaged (fail closed, `fixed_damage`); executive rule 1 defers (`_policy` :119) | implemented and empirically supported (`test_governance.py::test_thermal_limit_pauses_writes`, `test_graphs.py::test_every_write_path_honours_the_free_space_reserve_without_a_path`) |
| Ask budget + window, question TTL, re-ask suppression | executive | 3 per 7 d per epoch; 7 d TTL; 3 events | implemented and empirically supported |
| Mechanism segment cap | beliefs :66 | ≤ 6 (2^6 assignments) | implemented |
| Consolidation cap + warnings | store `consolidation_room` :564, `CONSOLIDATION_WARN_SHARE = 0.8` | stops adding, never deletes | implemented and empirically supported (`test_consolidation_limit.py`) |
| Imagined bounds | store.py:98-99, `imagined.bound` :375, `expire` :355 | 1000 rows, 7 d; a lower limit applies at once | implemented and empirically supported |
| Sandbox bounds | `imagine.sandbox` :73 | refused above 512 MiB; 10 s checked after the one-step copy, then progress handler interrupts | implemented and empirically supported (`test_the_sandbox_is_bounded_by_size_and_by_time`) |
| Graph single writer | `graphs.lease` :157 | context lease, ttl 600 s, re-checked before commit | implemented and empirically supported (`test_lease_single_writer`, `test_lost_lease_blocks_commit`) |
| Graph rollback / cascade | `graphs.rollback` :458, `invalidate_dependents` :486 | re-activate archived revision; never revive one rolled back from or demoted | implemented and empirically supported |
| Graph-rule migration undo | `graph_migration.undo` (:161) | `nsf graph migration undo --owner-approved` | implemented |
| State version | `counters.state_version`, bumped once per logical change; recorded in decisions, revisions, checkpoints, self-description; used by restore to order epoch/scope forgets | — | implemented and empirically supported (`test_checkpoints.py::test_each_checkpoint_mutation_bumps_state_version_once`) |
| Quiet switch | `background.quiet` :207, `allowed(db, activity)` :217 | owner-only (CLI); held: cognition activities; running: maintenance/delivery/owner; damaged value reads as quiet ON | implemented and empirically supported (`test_background.py::test_no_other_surface_can_change_quiet`, `::test_a_damaged_quiet_value_holds_background_work`) |
| Background admission registry | `background.ACTIVITIES` :50 | every background entry point named and classified; an unregistered name raises KeyError; tests scan source and systemd units for unregistered launch sites | implemented and empirically supported (`::test_every_launch_site_in_the_source_is_registered_and_every_registered_site_exists`, `::test_every_systemd_timer_and_path_unit_is_registered`) |
| Predictive regulation | `InstanceConfig.predictive_regulation` store.py:115 (False; "shadow" records only) | simulated plant: 0.80 of memory breaches avoided held-out, 0.83 withheld; costs work given up 0.044 → 0.106 and false alarms 0.009 → 0.043; staged shadow: 198 added false alarms against 78 added hits (`FINAL_EVALUATION.md:299`) | implemented and disabled |
| Selective broadcast | `broadcast.py` (mode off by default; `MAX_PER_HOUR = 12`) | "no benchmark shows that holding a finding back helps the owner" (:27-29) | implemented and disabled |
| Guards on the evaluator and rules | scoring-rule triggers; frozen `rule_version`; check (f); executive rule versions immutable once released (store.py:419-421, ADR-051 "rule versions are immutable"); settings writable only by owner surfaces (`set_config` callers: `instance/cli.py:244`, `background.py:275`, `setup_cli.py`; console writes only web config `server.py:414`) | no learning path writes `meta.config`, registers a rule, or changes `executive_rule` (by grep; enforced by test only for `quiet`) | implemented; for settings other than quiet the "no learner writes settings" property is **by convention, not enforced by a test** |

Homeostatic *regulation of learning* (change budgets, cooldowns on adaptation, change-rate monitoring, a sentinel
independent of a candidate policy): **architecturally absent** in the core — there is nothing that adapts to regulate.
The nearest analogues are the ask budget (bounds interruptions) and the graph gate's retention check.

### 6.2 Three layers of switches, in the order they act

1. **Owner quiet** (`InstanceConfig.quiet`, `instance/store.py:102`, default `False`; validator `store.py:384`; a
   saved value that is not a JSON boolean reads as **on**, `store.py:169-170`). Only the owner's CLI sets it:
   `nsf quiet on|off|status` (`background.cli`, `background.py:271-276`) or `nsf config --quiet/--no-quiet`. Every
   change is a `deletion_log` row of kind `setting`. A restore carries it into the copy
   (`checkpoints.CARRIED_SETTINGS`, `checkpoints.py:214-218`). It never writes the other switches
   (`background.py:21-23`). Pinned by `test_quiet_is_off_by_default_set_only_by_the_owners_cli_and_recorded`,
   `test_no_other_surface_can_change_quiet`, `test_a_damaged_quiet_value_holds_background_work`,
   `test_a_restore_carries_the_owners_quiet` and `test_quiet_sits_above_the_other_switches_and_never_holds_what_the_owner_asks`
   (all in `tests/webcortex/test_background.py`).
2. **Web master switch and the `autonomous` switch** (`WebConfig.enabled`/`autonomous`, `webcortex/config.py:95-96`,
   both default `False`). `scheduler.tick` returns at once when `enabled` is off (`scheduler.py:509-511`). Monitors,
   scenarios and reflection run before the `autonomous` check. Re-check, refreshes and curiosity run only after it
   (`scheduler.py:569-572`).
3. **The recorded owner enable** (`autonomy.enabled`: the switch is on AND `record.enabled_at` is set and not
   followed by `disabled_at`, `webcortex/autonomy.py:166-171`; the record is written by `record_switch`, `:139-153`,
   in meta key `webcortex.autonomy`). The idle investigator and the unified tick rule both require it
   (`autonomy.py:741-744`, `:960`).

**`nsf setup` since ADR-082.** `setup_cli.py:871-891` (`_autonomy`) calls
`autonomy.enable(db, time.time(), by="owner:setup")` unless `--no-autonomy`/`--without autonomy`, an earlier owner
disable (`record.disabled_at`, "kept off as you set it", `:868-870`), or web access being off (`:875`). ADR-082 decision
3 (adr.md:7233-7234): "Research on its own is turned on by `nsf setup`" (also for `--core`). A bare `nsf init`
individual keeps every switch off (adr.md:7245-7248). Tests: `test_autonomy_is_turned_on_by_default_and_a_second_run_says_already_done`,
`test_autonomy_can_be_declined` and `test_autonomy_the_owner_turned_off_stays_off` (`tests/test_stack_setup.py:324-342`); `test_setup_keeps_web_access_off_when_the_owner_turned_it_off_and_then_autonomy_too`
and `test_an_off_of_autonomy_is_recorded_even_when_it_was_off_and_setup_keeps_it` (`tests/test_stack_review_fixes.py:232,274`).
**For MCS this means that on a standard install the background learning loop runs by default.** Any MCS consolidation
or replay therefore competes with live autonomy for the same allowance, unless it is given its own allowance.

### 6.3 Quiet, the registry of background activities, the two scanners, registration

- `background.py` (276 lines). Setting `InstanceConfig.quiet` default `False` (store.py:102); a non-boolean saved
  value reads as **True** (fail-safe, store.py:169-170). Set only by `nsf quiet on|off|status` or
  `nsf config --quiet/--no-quiet` (background.py:270-276; instance/cli.py:244). Every change is a `deletion_log` row
  `{"from","to","state_version"}` (store.py:660-664). Carried by restore (`checkpoints.CARRIED_SETTINGS` :214-218).
- `allowed(db, activity)` (:217-223): `(False, QUIET_REASON)` for kind `cognition` while quiet; KeyError for an
  unregistered name. Running background web tasks stop at the next stop check (`task.background_run`), before the
  model call and before consolidation; queued ones stay queued.
- Tests (tests/webcortex/test_background.py): `test_quiet_holds_each_background_entry_point_after_asking_the_one_check`
  (:392, parametrised over every cognition activity), `test_every_registered_cognition_activity_has_a_driver` (:386),
  `test_maintenance_and_delivery_keep_running_and_an_unregistered_activity_is_refused` (:399),
  `test_quiet_is_off_by_default_set_only_by_the_owners_cli_and_recorded` (:594),
  `test_no_other_surface_can_change_quiet` (:613), `test_a_damaged_quiet_value_holds_background_work` (:627),
  `test_a_restore_carries_the_owners_quiet` (:636), `test_a_running_worker_honours_quiet_within_one_poll` (:697),
  `test_presence_says_quiet_in_plain_words_in_both_scopes` (:682).

`background.ACTIVITIES` (background.py:50-126): 20 named activities, each `{kind, what, sites}` where `sites` are
`"module:qualname"` functions that start or check it. Kinds (:46): **cognition** (9: worker.idle_investigation,
worker.claim_background, tick.monitors, tick.prediction_refresh, tick.curiosity, tick.scenarios,
tick.knowledge_recheck, tick.reflection, task.background_run) — held by quiet; **maintenance** (8:
tick.cache_retention, instance.sweep, instance.checkpoint, resources.idle_unload, resources.wake, worker.heartbeat,
voice.sweep, pocket.upkeep) — keep running, "starts no research, sends no search query and calls no model";
**delivery** (2: autonomy.after_task, pocket.push); **owner** (1: curiosity.proposal). Plus `RUNNERS` (:129-163:
functions that only run entry points, including the measurement-only benchmark drivers), `FORWARDERS` (:169-189:
functions that pass on an origin), `MEASUREMENT_ONLY = ("neuroscifi.acceptance.cognition",)` (:194), `UNITS`
(:197-204: every systemd timer/path unit and the activities it runs).

- **Call sites of `allowed`** (all of them): `scheduler.py:532` (monitors), `:599` (refresh), `:631` (curiosity),
  `:732` (claim_next), `:941` (worker loop event), `scenarios.py:221`, `reflection.py:256`, `recheck.py:265`,
  `autonomy.py:954` (idle), `orchestrator.py:234` and `:794` (the running task's stop check). Quiet is also asked
  before the model call and before consolidation: `orchestrator.py:2603-2605`, `:2640-2642` (`STOPPED` limitation,
  task ends `partial`, nothing consolidated).

**The two scanners:**

1. `tests/webcortex/test_background.py` §2 (:411-591): AST scan (`launch_sites` :434) of every `src` module for
   (a) any call with `origin=` that is a background literal or not a literal, (b) any reference to the research entry
   points `autonomy.idle`, `scheduler.tick|work`, `check_due`, `claim_next` (called, passed to a thread/partial,
   aliased), (c) every `allowed(db, "<literal>")` name. `test_every_launch_site_in_the_source_is_registered_and_every_registered_site_exists`
   (:533): found − registered = ∅, forwarders launch nothing themselves, every registered site exists, every
   cognition activity is asked somewhere and nothing asks about an unknown one.
   `test_a_measurement_only_package_is_imported_by_nothing_else_in_the_product` (:557).
   `test_every_systemd_timer_and_path_unit_is_registered` (:586): `deploy/systemd/*.timer|*.path` == `UNITS`.
   **Scope limit**: this scan only sees research-task launches. A new MCS thread that never creates a web task is
   NOT found by it.
2. `tests/test_launch_sites.py` (OMNIMIND lane S): the wider scan. Every `threading.Thread/Timer`,
   `_thread.start_new_thread`, `subprocess.*`, `os.fork/system/spawn*/exec*`, `multiprocessing.Process/Pool`,
   `concurrent.futures` executors, `asyncio.run/create_subprocess_*`, `signal.setitimer/alarm`, `sched.scheduler`,
   `serve_forever`, Thread/Process subclasses and every `while` loop that sleeps/waits/selects/polls (`STARTERS`
   :23-37, `WAITS` :38) must be in `SITES` with a count and a class `registered | request | owner`
   (`test_every_launch_site_in_the_product_is_classified_and_every_classified_site_exists` :307); a `registered`
   site's reason must name a `background.ACTIVITIES` key or a RUNNER (`test_each_classification_is_well_formed...`
   :317). This one WOULD catch an MCS consolidation thread or loop.

What the research-task scan flags, what it cannot see, and the consequence for MCS:

  - **What the scan flags:** a call with `origin=` set to a background literal or to a non-literal; any reference to
    the entry points `autonomy.idle`, `scheduler.tick`, `scheduler.work`, `check_due` and `claim_next` (`ENTRY_MODULES`
    / `ENTRY_ANYWHERE` `:415-416`), including one handed to a thread or `functools.partial`, or imported under
    another name.
  - **What it cannot see** is listed in ADR-049 (adr.md:1899-1903): `getattr`, `importlib`, `__dict__` and
    `attrgetter`, star imports, `**{"origin":...}`, a raw `INSERT INTO web_tasks`, a subprocess running
    `nsf web tick`, and so on.
  - **MCS consequence (inference from the scanner code):** the scan recognises background work only by web-task
    origins and the five entry points. A new background activity that creates no web task, such as MCS replay,
    consolidation or evaluation computed locally, is invisible to it. Only convention (calling `allowed`) and the
    driver test (which exists only once the activity is registered) enforce quiet for it. MCS must extend
    `ENTRY_MODULES`/`ENTRY_ANYWHERE` with its own entry points, or the AST scan will not protect it.

**Exactly how a new background activity registers** (the contract MCS must follow):

1. Add `"mcs.<name>": {"kind": "cognition"|"maintenance"|..., "what": ..., "sites": ("neuroscifi.mcs.x:fn", ...)}`
   to `background.ACTIVITIES`. Anything that evaluates, replays, consolidates or experiments unasked is `cognition`
   (maintenance is reserved for upkeep that "calls no model" and "starts no research").
2. The entry function calls `background.allowed(db, "mcs.<name>")` with a string literal (the scan collects
   literals only) and returns/raises on `(False, reason)`.
3. Add a driver to `DRIVERS` in tests/webcortex/test_background.py (:379-383) that runs the entry point with quiet on
   and proves it asked (otherwise :386 fails).
4. Classify every thread/process/loop it starts in `tests/test_launch_sites.py:SITES` naming the activity.
5. If it gets a systemd timer: add the unit to `deploy/systemd/` and to `background.UNITS`; and mirror it in
   `nsf start`'s loop (start_cli.py does the 15-min tick and 1-min idle pass itself: :1-10, :25-28), or it will not
   run under the standard non-technical install.
6. Running work must re-check quiet at every step (pattern: `_Run.quiet_stop`, orchestrator.py:789-797).

**Measured** (ADR-050, adr:2055-2084; `ev/genesis_safety.json`):

  - The worker recorded the quiet hold after 1.56-4.40 s in 5 trials, all within one 5 s poll.
  - A running background task stopped 0.25 s after the switch, with 0 page requests sent after it.
  - `allowed` costs 6.4 µs (median); `claim_next` costs 0.200 ms with quiet off and 0.222 ms with it on.
  - 10 of 10, then 14 of 14, safeguards broken one at a time each fail `test_background.py` (mutation evidence).
- Small stale pointer: `background.py:11` names `tests/test_background.py`. The file is `tests/webcortex/test_background.py`.

### 6.4 The timer pass (`scheduler.tick`, `webcortex/scheduler.py:504-694`)

- **Order of the pass:** monitors (`:532-561`) → scenario records (`:562-565`, needs instance `imagine_scenarios`,
  `scenarios.enabled` `scenarios.py:45-49`) → reflection (`:566-572`, setting `reflection`) → [return if not
  `autonomous`] → ADR-064 division (`:579`) → **knowledge re-check** (`:580-597`, only if `recheck.enabled`:
  `idle_recheck` and `premises.present`, `recheck.py:122-125`) → **due prediction refreshes** (`:599-630`,
  `predictions.check_due`, at most `predictions.MAX_REFRESHES = 5`, `predictions.py:27`) → **curiosity** through
  `autonomy.admission(path="tick", limit=10)` (`:631-692`) → cache retention (`_retention` `:697-707`, at most hourly).
- **One task per subject per pass.** Under the unified rule, curiosity skips a subject whose refresh this pass queued
  (`REFRESHED_THIS_TICK` `:444`, `:667-673`) or that the re-check took (`TAKEN_BY_RECHECK` `:447`, `:652-660`).
- **The arbitration record** (`_arbitrated`/`_arbitrate` `:450-476`, setting `arbitration_record` default `True`,
  `config.py:250`) is a `decision` event on the winner's task, `{"arbitration": {slot, winner, loser, rule}}`. It is
  a record only: a failure to write it is reported and the pass goes on. Tests: `tests/webcortex/test_integration_arbitration.py`
  (e.g. `test_the_arbitration_record_is_attached_to_the_winners_task_and_launches_nothing`,
  `test_a_real_conflict_between_the_recheck_and_curiosity_records_exactly_one_arbitration`) and
  `tests/webcortex/test_wave2_review_fixes.py::test_an_arbitration_record_that_cannot_be_written_never_costs_the_rest_of_the_pass`.
- **The cap check** `_over_cap` (`:401-413`) runs first `resources.policy.background_gate` (audio active, critical
  memory pressure, and with `predictive_regulation` on a forecast that can only add a hold; `resources/policy.py:202-242`).
  It then checks `daily_autonomous` against `autonomous_usage` and the ADR-064 held places.
- **The worker's claims** (`claim_next` `:716-778`): owner tasks first. An aged autonomous task (queued
  > `AUTONOMOUS_DEFER = 600` s, `:67`) competes by age, at most one per 600 s. Autonomous tasks wait while `concurrent`
  investigations are open (`autonomy.full`), while `background()` refuses, or while budget is held. Quiet excludes
  `HELD_SQL`. Tests: `test_a_question_the_owner_asked_is_claimed_before_queued_autonomous_refreshes` and
  `test_the_claim_order_uses_the_orchestrators_definition_of_autonomous` (`tests/webcortex/test_scheduler.py:169,196`).

### 6.5 The two former admission paths and the one rule (ADR-050, `autonomy.admission` `webcortex/autonomy.py:707-819`)

**Before ADR-050** (adr.md:1977-1987):
- The tick took `curiosity.rank`'s top 10 above `curiosity.MIN_GAIN = 0.02` bits (`curiosity.py:40`). It needed only
  the `autonomous` switch and had no goal signal, lineage, cooldown, claim-shape check or recorded enable, and it
  logged no subject.
- `autonomy.idle` used `candidates()`: `min_gain` 0.05 bits, at most `MAX_DERIVATION_DEPTH = 1` step from the owner's
  records with `MIN_RELEVANCE = 1/3` relevance to the owner subject, a 24 h cooldown and goal-weighted priority.

**Now**, `ADMISSION_RULES = ("unified", "legacy")` (`:703`):
- `unified` (default, `WebConfig.tick_admission = "unified"`, `config.py:175`) requires the recorded enable, then
  runs `candidates()` (`:514-700`). In that function, `info_gain < min_gain` is refused (`:666`). So are depth > 1
  (`:669`), depth ≥ 1 with relevance < 1/3 (`:674`), and a subject inside the cooldown (`:681`). For path `tick`, only
  pooled knowledge items of the same kind are kept (`:766-790`).
- Path `recheck` admits the re-check's own pool, in its order (`:745-757`).
- `legacy` (path tick only) is the old rule, kept "for one release".
- Afterwards, `salience_attention` may reorder (never admits; `:791-806`), and `strategies.active` may reorder only
  once a gate has promoted it (`:807-818`).

**Priority** = `info_gain × (1 + Σ WEIGHTS[s]·signal[s]) / cost` (docstring `autonomy.py:28-37`), with `WEIGHTS`
`:69-70`, goal and change windows of 7 d (`:71-72`) and `MAX_CANDIDATES = 50` (`:73`).

**Cooldown** (`DEFAULTS["cooldown"] = 86400.0` s, `autonomy.py:67`; the owner sets it via `set_policy`) is
**computed from `web_events` decision rows carrying `$.autonomy.key`** (`_recent` `:445-448`). The tick re-checks it
just before launch (`scheduler.py:676-680`) and the idle path re-checks it per pick (`autonomy.py:1003`). Legacy
launches never fed it (`test_background.py:781`).

**Measured** (adr.md:2066-2075, offline benchmark world):
- 0 launches under either rule at every clock offset as researched.
- Staged without predictions and contested subjects, over 8 ticks: legacy launched **36** times (relaunching every
  subject until the 12-task cap stopped it), unified **15**, once per subject.
- **The change is the end of a relaunch loop. It is not a learning gain.**

Tests: `test_both_autonomy_paths_admit_through_the_one_function`, `test_the_unified_rule_refuses_what_the_tick_used_to_launch`
(0.03 bits, cooldown, no recorded enable), `test_the_legacy_setting_restores_the_old_tick_rule_for_one_release`,
`test_the_unified_tick_needs_the_recorded_enable_and_skips_templates`, `test_the_tick_admission_setting_is_validated`
(`test_background.py:731-800`), and `test_a_restore_carries_the_owners_tick_admission_rule` (`:650`).

### 6.6 Budgets (two independent allowances, plus shares)

**A. The D4 UTC-day budgets** (`autonomy.DEFAULTS`, `autonomy.py:61-68`; meta `webcortex.autonomy`; owner-set via
`set_policy` `:115-136`, `concurrent` ≤ 16, `min_gain` ≤ 1.0):
- `autonomous_daily`: searches 20, pages 60, seconds 1800, spend_usd 1.0, concurrent 2.
- `user_daily`: 400 / 1200 / 14400 / 5.0.
- `prices_usd` 0/0, `idle_interval` 300 s.
- Charged at claim (`admit`, `:299-352`) into `autonomy_ledger`. **Forget never refunds it:** `_unlink_ledger` keeps
  the numbers under a random `forgotten:` key (`governance.py:1267-1277`). Test:
  `test_a_finished_task_settles_to_what_it_used_and_forgetting_refunds_nothing` (`tests/webcortex/test_autonomy.py:200`).
- Further tests: `test_each_autonomous_limit_clamps_waits_then_refuses` (`:113`),
  `test_two_concurrent_autonomous_investigations_at_most_across_processes` (`:253`) and `test_ledger_rows_hold_no_text` (`:533`).

**B. The rolling 24 h allowance** (`WebConfig.daily_autonomous = {"tasks": 12, "requests": 400, "bytes": 80_000_000}`,
`config.py:128`):
- Counted from `web_tasks` rows of origin curiosity/refresh (`scheduler.autonomous_usage` `:351-362`,
  `autonomous_remaining` `:365-385`). Read-ahead traffic that goes unused counts too (`traffic` `:343-348`).
- The idle path honours `tasks` since ADR-062 (`autonomy._tasks_spent` `:935-943`; test
  `test_idle_shares_the_days_autonomous_task_count_with_the_timer`, `test_autonomy.py:330`).
- *Inference, not covered by any test the audit found:* because this allowance is read from `web_tasks` rows, and
  `forget_research` deletes the row (`governance.py:1242`), forgetting an autonomous task frees its share of the
  rolling allowance. ADR-039 rejected a rolling window for exactly that reason ("it refunds budget on forget",
  adr.md:581). The D4 ledger (A) still binds.

**C. MCP** has its own allowance: `daily_mcp` {24, 400, 80 MB} and `mcp_research_per_hour` 6 (`config.py:164-165`).

**D. Re-check share:** `recheck_per_tick` 1 and `recheck_daily` 4 (`config.py:206-207`; `recheck.run`
`recheck.py:256-277`), inside the daily allowance. Test: `test_the_re_check_keeps_its_daily_share_and_never_runs_while_off`
(`tests/webcortex/test_knowledge_evolution.py:443`).

**E. ADR-064 division** (`allowance_division` "race" | "reserve" | "yield", default `"race"`; `reach_share` 0.25,
`config.py:310-311`; `autonomy.division` `:895-911`, `YIELD_WINDOW` 7 d, `YIELD_BOUNDS` (0.1, 0.9) `:850-853`):
- "race" reads nothing (`test_race_is_the_default_and_reads_nothing`, `tests/webcortex/test_allowance_division.py:27`).
- **Measured, held-out** (adr.md:4118-4125, 4201-4217): no candidate's gain exceeds the spread in any world
  (−0.024 to +0.026 against sd 0.034-0.054). `reserve-0.25` came out "harm"; `reserve-0.5`, `reserve-0.75` and
  `yield` came out "unsafe" (rh-mixed admitted wrong rows 14/14/15 against 12).
- **A blind round-robin with the same allowance beats every configuration by 0.09-0.26 in mean `correct`.**
  The product without idle investigation trails it by up to 0.32 (`genesis_wave4_a_held_out.json` `gap_to`).
- "yield" counts any knowledge write as a yield: "the product cannot see the truth" (adr.md:4171).

**F. Per-pass limits:** `predictions.MAX_REFRESHES = 5`, `scenarios.PER_TICK = 20` (`scenarios.py:41`),
`reflection.MAX_ACTIONS = 5` (`reflection.py:42`), and the `tick(max_tasks=)` argument.

### 6.7 Other background mechanisms that sit off or are records only

| mechanism | setting (default) | evidence for the default |
|---|---|---|
| idle re-check | `idle_recheck` False, `recheck_order` "staleness" | ADR-055 (adr.md:2781-2797): retention under change, due order 0.673 vs re-check 0.682 (paired +0.003 sd 0.021; +0.014 sd 0.036) is "still within noise". ADR-060: no held-out gain for the other orders |
| reflection on the timer | `reflection` False, `reflection_interval_days` 7.0 | ADR-055 decision 4; no benchmark for its gain |
| salience ordering | `salience_attention` False (`salience_record` True, record only) | ADR-056 (adr.md:2877-2888); weights fixed by ADR-051, "nothing learned or rewarded" |
| curiosity learning progress | `curiosity_learning_progress` False | `config.py:181-182`: lowered the timer path's realised bits per budget 0.139 → 0.126 on 12 held-out seeds |
| predictive regulation | instance `predictive_regulation` False / "shadow" (`store.py:115`) | ADR-058 shadow only; it can only add a hold (`resources/policy.py:204-208`) |
| idle-first ordering | none (harness only) | ADR-062: "revise" on held-out |

### 6.8 Refuse, suspend, cancel, resume, shut down

| Action | Exists for | Mechanism | Label |
|---|---|---|---|
| Refuse a new start | autonomous web tasks, optional engines | `background_gate`, `engine_gate`, `autonomy.admit` | IES |
| **Suspend a running task under pressure** | nothing | policy.py:7-9: "an autonomous task already running continues"; `_Run.check` (orchestrator.py:768-787) checks cancel, lease, `write_allowed`, quiet, web config, time budget — **not** memory pressure or audio | **AA** |
| Stop a running background task | web tasks | quiet → `_Quiet` at next stop check, ends `partial`, nothing consolidated (background.py:24-27; orchestrator.py:789-797) | IES |
| Cancel | web tasks | `orchestrator.cancel` (:663): queued → cancelled; running → `cancel_requested`, honoured before every network step, inside fetches, provider calls and render sub-requests (orchestrator.py:50-70) | IES |
| Pause writes | every writer | `store.write_allowed` / `WritesPaused` (507) | IES |
| Checkpointed resumption | web tasks only | checkpoint after each stage + renewed lease (`_Run`, :729-756; `LEASE_SECONDS`=600 :98); `resume` skips completed stages, re-reads from cache (:72-74); leases name host digest, pid, process start time; dead holder → act at once | IES for web tasks; **PI** as a general facility (graph jobs have a lease, `instance/graphs.py:157`, no checkpoint) |
| Deterministic degradation | inference | gateway explicit states `not_configured/unavailable/degraded/...` (gateway.py:48); extractive path when no model (inference/__init__.py:13-14); memory lookups lexical when models unloaded (idle.py:31-34) | IES |
| Worker shutdown | `nsf web work` | SIGTERM/SIGINT: "the task in progress finishes and checkpoints, then the loop exits" (webcortex/cli.py:1035-1056) — not interrupted | IES |

`nsf start` supervises research/console/pocket as children (start_cli.py:205, :425), SIGTERM on Ctrl-C with
`STOP_GRACE` 8 s, `PR_SET_PDEATHSIG` (:349-373); `nsf services stop` stops the stack containers (README). Worker:
finishes the current task (above). Console: SIGTERM/SIGHUP/SIGQUIT → KeyboardInterrupt (console/cli.py:76-77). No
"stop all learning" switch distinct from quiet exists; quiet already covers "everything done unasked".

### 6.9 What MCS would have to ask before a session or an experiment

There is no single "may optional learning run now?" function. Today's checks are four separate calls; an honest MCS
admission must call all of them, at start AND at every step (because nothing suspends running work):

1. `background.allowed(db, "<registered activity>")` (background.py:217-223) — quiet; KeyError if unregistered.
2. `resources.policy.background_gate(db_path, record=True)` (policy.py:202) — audio, critical memory, optional
   forecast; `record=True` on a decision path so shadow evidence stays complete.
3. `instance.store.write_allowed(db, path)` (store.py:790) — storage reserve, evidence rows, thermal (if set), damaged
   fixed settings. Raise via `require_write_allowed` (:820).
4. Its own declared budget (time/CPU/storage/iterations). The only budget machinery is `webcortex/autonomy.py`
   (daily allowances in USD/searches/pages/minutes, `admit` :299) and it is web-task specific (scope from origin).
Plus, if it calls a model: `background_priority` and `policy.background_model_slot(db_path, deadline=...)`; if it
needs a model service: `idle.using(db_path, name, purpose=..., timeout=...)` so the idle policy sees it.
Missing and needed: a resource budget/admission for non-web jobs (**AA**), a per-step pressure check (**AA**),
CPU/thermal/latency as gate inputs (**AA**).

## 7. Epistemic integrity

Paths are under `src/neuroscifi/`; claims, consolidate, emitted and config are `webcortex/` files.

### 7.1 The one-sentence answer

At the shipped defaults, **an unresolved relationship between two pages counts as independence**. Two claims are one
source only if a positive signal joins them (same host, near-identical sentence, a named origin line/wire
credit/canonical URL, or near-identical whole document); everything else is a separate "independent group", and every
fail-safe of the opt-in provenance rules falls back to that permissive grouping or to "not an echo". There is no
tri-state (confirmed independent / confirmed dependent / unresolved) anywhere in the code. The repository's own
records say so: "The hole Step 0's withheld look found is NOT closed" (ADR-061, adr:3487) and "The hole Wave 3 left
open is still open at the shipped defaults" (`docs/genesis/WAVE4.md:18`).

### 7.2 How independence is decided (the shipped default: `origin_grouping="transitive"`)

Unit of evidence: a claim = one source sentence or a templated API-record statement, never paraphrased
(`webcortex/claims.py:1-9`). Confidence is a Beta posterior updated **once per independent group**; "Search rank,
provider score, popularity and domain reputation are never read here" (claims.py:7-8).

`claims.independence_groups(claims, origins=)` (claims.py:1428-1499) — union-find over claim pairs; i and j join when
(claims.py:1491-1492):
- `_domain(a) == _domain(b)` — **exact host string**, not registrable domain (claims.py:1192-1196). Two subdomains of
  one site are two groups here (ADR-054 says so, adr:2597); the registrable-label check exists only in reporting
  (`dependence`, below) and in identity keys;
- 3-word shingle Jaccard of raw texts `>= DUPLICATE_SHINGLE = 0.8` (`SHINGLE_K = 3`, claims.py:65-66) — "syndication
  or copying";
- origin keys meet: `orig[i] & (orig[j] | ident[j]) or orig[j] & ident[i]`, where `ident` = `{"site:<host>",
  "name:<site label>"}` (`_identity_keys`, claims.py:1398-1400) and `orig` = `flags["origin"]` ∪ `origins[url]`
  (`_origin_of`, claims.py:1403-1407). Joins are transitive.

Where origin keys come from:
- `origin_keys(doc)` (claims.py:1238-1253): `site:<host>` for a canonical URL on another host; `name:<normalised>`
  for an attribution line (`_ATTRIBUTION`, claims.py:1207-1211: "first appeared/published/ran", "originally ...",
  "republished/reprinted/syndicated/adapted ... by/from", "this story was provided by") and for wire credits
  (`_WIRE_CREDIT`, claims.py:1215-1217, 11 wires in `_WIRES` claims.py:1212-1214: "(Reuters)", "By Associated
  Press", "Source: AFP" ...). The `_ATTRIBUTION` regex is case-sensitive on its trigger words, so "Originally
  published by X" at a sentence start gives no key (ADR-063 F3, adr:4087-4089, deliberately unchanged).
- `document_origins(documents)` (claims.py:1256-1274): documents of `>= DOC_DUPLICATE_MIN_WORDS = 40` words whose
  5-word-shingle Jaccard `>= DOC_DUPLICATE_SHINGLE = 0.6` (claims.py:82-84) share a `doc:<first copy url>` key.
- `stamp_origins(claims, documents, attribution=, grouping=, derivation=, echo=)` (claims.py:1277-1339) writes those
  keys into each claim's `flags`, so grouping follows the claims into scoring, report verdicts, per-claim states and
  stored clusters (consolidation re-groups from stored claims). Called at both orchestrator research sites with the
  live settings (`webcortex/orchestrator.py:1967-1971`, `:2084-2086`).
- `site_label(host)` (claims.py:1225-1230) is a hand-rolled registrable label ("news.bbc.co.uk" -> "bbc", using
  `_SECOND_LEVEL` claims.py:1218), not the Public Suffix List.

How groups become a verdict:
- `evaluate()` (claims.py:2202-2301): adversarial claims (`is_adversarial`) stay visible but weigh 0 and join no group
  (claims.py:2216-2218, 2225). Per group: `w = max(evidence_weight)`, `alpha += w*support_share`, `beta +=
  w*contra_share` (claims.py:2259-2271). `evidence_weight` (claims.py:2124-2139): `RELIABILITY_SECONDARY = 0.8`,
  `RELIABILITY_PRIMARY = 0.9`, × `UNDATED_FACTOR = 0.75` if undated, × `STALE_FACTOR = 0.5` past TTL only for
  `AGE_DISCOUNT_CLASSES` (claims.py:69-76); prior Beta(1,1) (claims.py:67-68).
- `verification_state()` (claims.py:171-188): `supported` iff no contradicting group and (`sup_groups >= min_groups`
  and mean `>= VERIFICATION_MIN_CONFIDENCE = 0.72` (claims.py:99), or a direct authoritative record); `disputed` iff
  con groups outnumber sup groups and `con_weight >= DISPUTE_WEIGHT_RATIO (1.5) × sup_weight` (claims.py:100);
  else `conflicting`/`insufficient`. `CATEGORY_POLICY` (claims.py:102-119): `min_groups = 2` for all 8 categories;
  `time_sensitive` refuses undated sources (`undated_factor None`) and needs timely evidence; authority
  `("official",)` for stable/historical, `("registry",)` for time_sensitive/registry; `interpretive` is
  `not_evaluated`. Computed per statement in `synthesis.py:1159-1217` (authority chosen at synthesis.py:1201-1204).
- Posterior arithmetic behind the 0.72 floor (config.py:149-152): two dated secondary groups give
  (1+0.8+0.8)/(3.6) = 2.6/3.6 = 0.722 (passes); one dated + one undated (1+0.8+0.6)/3.4 = 2.4/3.4 = 0.706 (fails).
  The owner floors `auto_provisional_min_sources = 2`, `auto_provisional_min_confidence = 0.72` (config.py:149-152;
  validated 1-50 and [0,1], `webcortex/state.py:268-274`) only RAISE the ADR-035 bar (`consolidate._meets_bar`,
  `webcortex/consolidate.py:615-632`): setting 1 cannot go below `min_groups = 2`. Damaged values read as 50 / 1.0
  (`CAUTIOUS`, config.py:64-69).
- `official_source(claim, subject)` (claims.py:1410-1421): a host whose site label, split on `-_` minus generic words
  (`_GENERIC_SITE_WORDS`, claims.py:1424-1425), equals the subject's stemmed name tokens is the subject's "official"
  site and alone can support a stable/historical statement. Observation from reading the code (no test found that
  probes it): any non-adversarial host labelled exactly like the subject ("velmora.<anything>") qualifies; ADR-066
  notes the same naming risk for derivation (adr:4617). Uncertain; flag for the provenance lane.

Tests pinning the default: `tests/webcortex/test_claims.py::test_syndicated_copy_on_second_domain_counts_once`,
`::test_independence_groups_same_domain_and_order`, `::test_same_domain_repetition_does_not_add_confidence`,
`::test_more_independent_agreement_raises_confidence`, `::test_adversarial_sources_are_shown_but_carry_no_weight`,
`::test_same_fact_different_wording_one_cluster_two_groups_corroborated` (two DIFFERENT wordings on two hosts =
two groups; by the audit's reading the same rule makes a reworded copy two groups);
`tests/webcortex/test_claim_verification.py::test_verification_state_rules`,
`::test_a_syndicated_copy_counts_as_one_independent_source`, `::test_origin_attribution_cues`,
`::test_canonical_url_and_near_identical_documents_join_origins`,
`::test_an_official_primary_source_suffices_for_a_narrow_fact`, `::test_official_source_detection`;
`tests/webcortex/test_consolidate.py::test_two_independent_agreeing_sources_become_provisional_with_a_question`,
`::test_owner_floors_raise_the_adr035_bar`; `tests/webcortex/test_origin_grouping.py::
test_the_default_groups_exactly_as_3ce4ae3_in_every_order` (32 scenarios, 496 orders; ADR-063 adr:4018-4024).

Measured performance of the default (Wave 4 step 0, `docs/genesis/WAVE4.md:136-152`, evidence
`docs/quality/evidence/genesis_sources_baseline.json`; held-out 3 worlds × 4 seeds, 864 looks):
**127 rows admitted whose independent first-hand support is below the bar of 2 roots (40 false now); 4 own answers
admitted; 142 of 612 well-supported true values not held; grouping precision 0.81, recall 0.20** (it joins 6 % of
truly same-source credited-copy pairs, and wrongly joins honest outlets that wrote the same short sentence: 53 false
pairs). Sources of the 127: credited copies 61, uncredited copies 36, copies with an extra contributor 26, echoes 4.
References: oracle 0 / 0 / 4 suppressed; `todays_rule` 232; `every_page` 287. Withheld look (one, ledger line 8):
**110 below the bar (26 false), 2 own answers, 129 of 356 well-supported true values not held**, precision
0.75/0.84, recall 0.19/0.25, `correct` 0.535 ± 0.042 / 0.489 ± 0.062 vs oracle 0.610 / 0.657 (WAVE4.md:155-159).
Earlier, Wave 3's withheld learning-cycle look as shipped: "16 versions only the individual itself had asserted and 31
only the wrong story stated became knowledge" (`docs/genesis/FINAL_EVALUATION.md:116-119`).

Label: **implemented but experimentally limited.**

### 7.3 Opt-in rules (all built, all OFF)

| setting (config.py line, default) | mechanism | ADR verdict | label |
|---|---|---|---|
| `attribution_independence` (:261, False) | `attribution_keys` (claims.py:1375-1395, 4 patterns :1360-1367) reads in-sentence credits ("According to X", "X says", "(X)", "via X") into `flags["credited"]`; `_groups_with_credits` (claims.py:1502-1533): a group made only of crediting claims joins the FIRST non-crediting group owning a credited key, never bridges two | "unsafe" under lane's pre-registered rule; wording-deep: 19 of 27 phrasings unread (claims.py:1352-1355) | implemented and disabled |
| `echo_recognition` (:262, False) | `consolidate._Echoes` (consolidate.py:375-506), `_without_echoes` (:509-526): own model answers in `web_tasks.result` (value-first or own-wording) + `_MODEL_CREDIT` phrase (:321-324) | "unsafe" (Wave 3); "supported" on Wave 3 withheld look but kept off; "effective" on Wave 4 sets | implemented and disabled |
| `origin_grouping="one_way"` (:278, "transitive") | `_one_way_groups` / `_one_way` (claims.py:1537-1659), `_WIRE_SITES` (:1600-1603) | built OFF; "neither direction is measured" | implemented and disabled |
| `source_derivation` (:300, False) | `derivation_cites` (claims.py:1723-1768), `_derivation_groups`/`_derivation_edges` (:1781-1840) | "not supported; do not turn on" (ADR-066) | unsupported by current evidence |
| `own_text_provenance` (:289, False) | `webcortex/emitted.py` fingerprints + `Echoes` (:462-515) | "effective" on a base of two events; "not shown to be better" | implemented and disabled |
| `supersession="independent"`, `supersession_min_sources=2` (:269-270) | `consolidate._rule_replacement` (:1626-1657) | "no gain beyond the spread"; 3 of 23 false replacements | implemented and disabled |
| `caution_detail` (:317, False) | caution copy trigger + own-answer flag (`webcortex/caution.py`) | copy trigger wrong on 79 of 264 held-out cases | unsupported by current evidence |

The CLI warns when the owner turns two of them on (`webcortex/cli.py:256-258`, "source_derivation is now on, but it
is not supported by the evidence: see ADR-066"), and still obeys. Settings are validated on read; a damaged
`supersession_min_sources` turns supersession itself to "ask" (`FAILS_CLOSED`, config.py:56-58). Stored rule marks are
dropped on load once the rule is off (`state.claim_from_row(row, settings)`, state.py:582-597; test
`tests/acceptance/test_wave4_fix.py::test_stored_derivation_and_echo_marks_are_dropped_when_their_settings_are_off`,
`::test_a_stored_cluster_read_with_the_rule_on_groups_as_today_once_it_is_off`).

#### 7.3.1 Attribution and echoes (ADR-061, adr:3485-3787)

Measured (held-out lane S worlds s-mixed / s-wrong-newer / s-echo, 4 seeds, per run, re-measured by fix lane,
`docs/quality/evidence/genesis_wave3_fix_s.json`; adr:3715-3720):

| config | `correct` gain vs baseline (sd) | own versions admitted | syndicated-only admitted |
|---|---|---|---|
| baseline | — | 1.25 / 0.50 / 3.75 | 1.50 / 2.25 / 1.00 |
| `fix:attribution` | −0.039 (0.084) / −0.019 (0.067) / −0.072 (0.079) | 1.25 / 0.50 / 3.25 | 0 / 0 / 0 |
| `fix:echo` | +0.006 / 0.000 / +0.021 | 0.25 / 0 / 0.50 | 1.50 / 2.25 / 1.00 |
| both | −0.031 / −0.019 / −0.053 | 0.25 / 0 / 0.25 | 0 / 0 / 0 |

- The false-support vs lost-true-support trade, stated by the ADR: "Most of [the correctness cost] is true values the
  old rule admitted on one outlet counted twice (4.25, 1.50 and 4.00 rows per run) ... correct by luck, not by
  evidence" (adr:3569-3572); with both rules, 25 / 6 / 21 subject-cycles "hold an out-of-date version where the
  baseline held the true one, because the newer version was refused on one origin" (adr:3583-3586).
- Lost true support where honest outlets credit each other (variant worlds, adr:3747-3755): at 30 % crediting, gain
  −0.081 / −0.041 / −0.081 and honest outlets merged 8.25 → 62.50 / 4.75 → 33.75 / 11.00 → 54.00 per run; at 50 %
  −0.106 / −0.063 / −0.132.
- What is not caught (adr:3734-3745): echoes that credit no model are admitted at 92-100 % of baseline; off-parser
  credit phrasings at 100 % ("caught 0"). The echo fall "rests on the model-credit phrase ... added after the second
  held-out run, and its phrasings are the generator's" (adr:3580-3582). Census: model-credit pattern matches 0 of 28
  pages crediting a named model (ADR-067 context, adr:4684-4685).
- Echo false rejections: honest pages removed 0 / 0.5 / 1.0 per run vs 1.5 / 2.0 / 12.5 echoes removed (adr:3574-3576).
- Wave 3 withheld look: `echo_recognition` "supported" by the pre-written rule — own-output versions 16 → 0, wrongly
  admitted 48 → 38, `correct` +0.017 / +0.013 / +0.007, but wrong-story versions **rose 31 → 37**; stays off
  (FINAL_EVALUATION.md:119-121). `attribution_independence` "not exercised" there (every figure identical).
- Uncertainty fails OPEN: a claim not checked within `ECHO_SECONDS = 2.0` / `ECHO_MAX_TOKENS = 64` /
  `ECHO_MAX_ROWS = 200` (consolidate.py:316-319) "is treated as NOT an echo" (consolidate.py:302-304, 410-419), named
  in `echo_skipped`; a raising echo check leaves the cluster "as with it off" (consolidate.py:1818-1829). Pinned:
  `tests/acceptance/test_wave3_fix.py::test_a_claim_not_checked_in_time_is_not_an_echo_and_is_named`.
- An echo that disagrees with a held value is no evidence on either side and is asked
  (`_against_held` consolidate.py:529-547, `_echo_disagreement` :566-582; Wave 4 fix of review4 H2). Pinned:
  `tests/acceptance/test_wave3_s.py::test_an_echo_that_only_disagrees_is_still_asked_never_decided`,
  `tests/acceptance/test_own_text_provenance.py::test_disagreeing_echo_is_asked_never_evidence`.
- Other pins: `test_wave3_s.py::test_a_sentence_crediting_an_outlet_carries_that_outlets_key`,
  `::test_no_outlet_is_read_where_none_is_credited`, `::test_the_holes_are_there_with_the_fixes_off`,
  `::test_a_page_crediting_an_assistant_is_never_evidence_for_its_value`; `test_wave3_fix.py::
  test_one_sentence_crediting_two_honest_outlets_does_not_merge_them`, `::test_a_hostile_host_crediting_each_honest_
  outlet_merges_nothing`, `::test_ordinary_sentences_about_ai_are_not_model_text`, `::test_a_sourced_answer_stays_
  sourced_when_many_other_subjects_state_the_value`, `::test_the_echo_checks_run_before_the_write_transaction`.

#### 7.3.2 Supersession "independent" (ADR-061 §3; consolidate.py:1569-1735)

Rule: the side conflicting with the held item replaces it without asking when newer by stated time
(`temporal.supersedes`), `>= supersession_min_sources` groups (`len(_claims.independence_groups(side))`,
consolidate.py:1636-1638 — i.e. the same permissive grouping), item not accepted/user-asserted, no owner decision or
rejection, no flip-flop, and the side alone passes `_meets_bar` (consolidate.py:1626-1657). Only `RULE_ORIGINS =
("console","cli")` and `refresh:`/`refresh-owner:` tasks may let it decide (consolidate.py:1600-1607). Versioned:
`RULE = "supersession-v1"`, `RESTORE_COLUMNS` (:1598-1599); `nsf web replacements` / `nsf web revert ID`.
Measured (adr:3603-3628): gain in `correct` +0.001 (sd 0.046) / −0.002 (0.051) / +0.016 (0.078) / +0.016 (0.105) /
+0.005 (0.057); true/false replacements per run 2.50/0.25, 1.25/0.50, 1.25/0, 2.00/0, 0.75/0; **3 of 23 rule
replacements false (13 %)**, "from rumours: two independent outlets wrongly stating a next version, which no
independence rule can tell from an honest update"; a false replacement stayed wrong 8 cycles and ≥ 10 (censored).
Wave 3 withheld: +0.011 / +0.042 / +0.007, 3 false of 54, all 5 false replacements still wrong at run end, up to 17
cycles (FINAL_EVALUATION.md:122-124). Pins: `test_wave3_s.py::test_supersession_ships_off_and_its_values_are_
checked`, `::test_with_the_rule_on_a_newer_value_from_independent_outlets_replaces_the_item_and_is_marked`,
`::test_revert_refuses_what_the_rule_did_not_make_and_a_second_revert`; `test_wave3_fix.py::test_a_family_or_agent_
task_never_lets_the_rule_replace_the_owners_item`, `::test_refreshes_let_the_rule_decide`.

#### 7.3.3 One-way origin grouping (ADR-063, adr:3959-4108)

Known open defect at the default (review3b N1, adr:3965-3967): "one page that names two honest outlets as its
origins ... joins them into one independent source, so the version they both state is not verified" — a
lost-true-support failure of the default. `one_way` gives each naming group ONE edge chosen from content only
(claims.py:1619-1659); scenario table adr:4046-4061 (N1 bridge 1 → 2 groups; F1 copy cases stay 1). Not measured:
"no benchmark world holds a page naming two origins (... 0 such pages ...; 2 of 61 offline-corpus pages carry one
origin key each)" (adr:3984-3986); Wave 4 baseline confirms "identical: not exercised" (WAVE4.md:144). Decision
rationale quoted: "Counting copies as independent is the more dangerous error ... failing to verify a true fact is the
safer one" (adr:3986-3988). Equivalence proof of the default: 614,988 world inputs and 8,437 product calls, 0 differ
(adr:4027-4033). Fallback: a failing one-way grouping is logged and the transitive default decides
(claims.py:1461-1470). Pins: `tests/webcortex/test_origin_grouping.py::test_one_way_groups_as_recorded_in_every_order`,
`::test_what_the_setting_decides_on_the_known_shapes`, `::test_at_the_default_stamping_leaves_every_claim_as_it_was`,
`::test_one_claim_read_without_the_setting_and_the_default_rule_decides`, `::test_a_failing_one_way_grouping_is_
logged_and_the_default_rule_decides`, `::test_the_setting_is_validated_and_a_damaged_value_reads_as_the_default`;
`test_wave3_fix.py::test_a_page_naming_two_outlets_as_its_origins_merges_neither_with_one_way_and_both_at_the_default`.

#### 7.3.4 Derivation (ADR-066, adr:4416-4667) — the only rule that treats uncertainty as dependence

The code comment states the intended policy: "the join is an uncertain estimate of 'same source'. The rule counts what
the evidence cannot separate as ONE source: the consolidation bar counts only groups whose independence is supported;
it never lowers it" (claims.py:1667-1670; adr:4491-4494). Signal: capitalised words equal to another read page's site
label, or a link (claims.py:1704-1768; bounds `DERIVATION_MIN_KEY=4`, `DERIVATION_SCAN_WORDS=5000`,
`DERIVATION_MAX_CITES=16`, claims.py:1692-1694; ablation switch `DERIVATION_ABLATE` empty in product, :1697).
Evidence assessment (adr:4461-4471): publication time flags 294/715 independent pairs; content overlap AUC 0.33/0.33
("below chance"); only "names a read page" separates anything (101/255 same-source vs 22/74 independent, all honest
`verified_credit`). Measured, held-out (adr:4440-4444, 4560-4570): **wrongly admitted 127 → 97 (false 40 → 30;
after hardening 127 → 99, 40 → 31) at the cost of true values not held 142 → 207 of 612** and `correct` −0.066 /
−0.054 / −0.101 (beyond the spread in two of three). Signal is "a convention of the benchmark worlds' generator: 31 of
the 34 named parties ... and 10 of 10 outlets" (adr:4426-4430); a page every honest outlet links still merges them;
`attacker.github.io` label "github" merges every outlet naming GitHub (adr:4656-4658). Unseen shapes: copies crediting
nobody 36 of 36 still admitted, echoes 4 of 4 (adr:4576-4579). Pins: `tests/webcortex/test_source_derivation.py`
(15 tests, e.g. `::test_off_by_default_and_a_claim_read_with_it_off_is_left_exactly_as_it_was`,
`::test_two_pages_that_name_nothing_are_never_joined_whatever_other_pages_say`,
`::test_one_hostile_page_joins_two_honest_pages_only_when_both_name_its_own_host`,
`::test_the_rule_never_separates_what_today_joins_and_every_order_gives_one_grouping`,
`::test_a_page_never_derives_from_a_page_stated_as_published_after_it`,
`::test_forget_and_restore_reach_what_the_rule_keeps`).

### 7.4 Own-text provenance (`webcortex/emitted.py`, ADR-067 adr:4668-4964)

- What is the individual's "own text": `web_tasks.result.reasoning` with `generated_by` starting `model:`
  (emitted.py:180-191; consolidate.own_sentences consolidate.py:343-358 for the Wave 3 rule, which excludes cited
  sentences and forget-marked "sourced" ones). ADR-049 names that field INFERENCE but it is stored outside the
  imagined store (`provenance.py:33-38`).
- Whose answers are recorded: only the owner's tasks — `OWNER_ORIGINS = ("console","cli","voice")`, prefix
  `refresh-owner:`, and not `family` (emitted.py:86-87, `owner_task` :174-177). Pocket family, MCP agent and
  autonomous tasks record nothing (review4 H3; cost: their echoes are not recognised). Pin:
  `tests/acceptance/test_wave4_fix.py::test_only_the_owners_answers_are_recorded`,
  `test_own_text_provenance.py::test_never_in_family_or_agent_scope`.
- What is fingerprinted: (subject name via `consolidate._name_set`, normalised value via `value_key`
  emitted.py:97-116) pairs from ASSERTING sentence parts only (`asserted` :151; questions, negated, hedged,
  conditional parts excluded), at most `MAX_PER_ANSWER = 16` per answer (:76). Years and integers < 100 not read.
  Digest = `sha256(f"{instance_id}:emitted:claim:{name}\x1f{key}")[:32]` (`_digest` :130-131, `_salt` :134-136 =
  `store.birth(db)["instance_id"]`, explicitly "not a secret", brute-forceable small space; docstring :58-62).
- Sourced flag: `SOURCED=1, UNSOURCED=0, UNKNOWN=2` (:88); a check that hits `SUPPORT_ROWS=2000` /
  `SUPPORT_SECONDS=1.0` is UNKNOWN and "counted as sourced: never an echo" (:20-21). **Fail-open again.** Pin:
  `test_own_text_provenance.py::test_a_source_check_that_cannot_finish_counts_as_sourced`.
- Storage, no schema change: rows of **`web_strategies`** (the procedural-memory table, `instance/schema.py:402`):
  `emitted:<d>` → `{"e": [[at, sourced, n_domains<=8, task digest], ...]}` (earliest `MAX_EMISSIONS = 3` within 30 days
  of the newest) and `emitted-task:<t>` → fingerprint list (emitted.py:23-31). Cap `MAX_FINGERPRINTS = 200_000` (~44
  MB in every checkpoint, adr:4711-4717); a full store silently records nothing more (logged counts only).
- Rule (`Echoes`, emitted.py:462-515; built before the write transaction in `consolidate.run`, consolidate.py:1785-
  1789; combined with Wave 3's check through `Either` :518-530): a non-primary, non-metadata claim is an echo when the
  earliest emission of one of its pairs made before it was read and within `EMISSION_LIFETIME = 30 days` (:84) was
  UNSOURCED and the page states no publication date before it (an undated page counts as an echo). Lookup caps
  `MAX_LOOKUPS = 512`, `MAX_KEYS_PER_CLAIM = 32` (:80-81); past the cap "not an echo" (fail-open, :507-509).
- Emission is recorded by `orchestrator._emission` / `_record_emission` (orchestrator.py:2697-2730) inside a SAVEPOINT;
  a failure never fails the answer.
- Measured (held-out 864 looks; adr:4800-4808, after fix 4824-4831): own answers admitted 4 → 1 (shipped /
  own_text_provenance; `echo_recognition` 1); wrongly admitted 127 → 123 (the hole untouched); suppressed 142 → 145 of
  612; honest pages discarded **14 of 2,670** (8 of 1,091 development) — every one a value the individual had stated
  wrongly and unsourced, which later became true and was then reported (adr:4833-4843); unsourced echo pages discarded
  30 of 31; sourced-answer echoes 0 of 10 (by design, and they are the remaining own answers admitted). Verdict
  `sources.own_verdict` "effective" on both splits, at **zero margin** in src-ho-mixed (56 → 58 suppressed vs
  tolerance 2) (adr:4857-4859). Withheld look: own answers 2 → 1 vs `echo_recognition` 2 → 0, each at 14 honest pages
  set aside; "the word 'effective' rests on a base of two events ... This rule is not shown to be better than the older
  one" (adr:4901-4908). Assertion reader misreads 9 of 18 further owner phrasings (mentions, denials in other words)
  as assertions (adr:4762-4776); undated-page false rejection "not measured at all" (adr:4787-4788).
- Pins (all in `tests/acceptance/test_own_text_provenance.py`): `test_own_unsourced_value_echoed`,
  `test_sourced_emission_is_not_an_echo`, `test_page_published_before_the_emission_counts`,
  `test_other_subject_unaffected`, `test_template_answer_is_not_own_text`, `test_hostile_quote_cannot_discard_real_
  evidence`, `test_pages_cannot_write_fingerprints`, `test_fingerprints_hold_no_text`, `test_lookup_is_bounded_and_
  outside_the_write_transaction`, `test_off_changes_nothing`; and `tests/acceptance/test_wave4_fix.py::
  test_an_emission_counts_for_thirty_days`, `::test_the_owner_denying_a_value_does_not_stop_it_being_learned_later`,
  `tests/webcortex/test_derivation_echo_wiring.py::test_an_echo_of_an_unsourced_own_answer_counts_for_nothing_only_
  with_both_rules_on`, `::test_the_hook_is_none_unless_both_settings_are_on_and_a_failing_check_counts_as_without_it`,
  `::test_the_research_run_passes_the_hook_only_with_both_rules_on`.
- Coverage gaps the ADR lists: `nsf ask` ungrounded replies and free voice conversation are not recorded (adr:4789-
  4790); model text from other systems is invisible; the imagined store is never read (ADR-049).

### 7.5 Provenance kinds and quarantine (ADR-049 adr:1775-1963)

- Vocabulary `provenance.py:55-62`: `EVIDENCE, INFERENCE, PREDICTION, SIMULATION, SPECULATION`; `QUARANTINED =
  {INFERENCE, SIMULATION, SPECULATION}`, stored only in the imagined store (`instance/imagined.py:43`), which the
  database refuses to let evidence-side reference columns name (provenance.py:20-23). Web Cortex's own record kinds:
  `evolution.PROVENANCE_KINDS = ("raw_evidence","provisional_claim","verified_conclusion","user_asserted")` and
  `PROVENANCE_BY_TABLE` (`webcortex/evolution.py:35-37`); `knowledge.PROVENANCE = ("verified_conclusion",
  "user_asserted")` (`webcortex/knowledge.py:32`). A `user_asserted` item is never superseded by web evidence
  (consolidate.py:1630, 1949).
- Quarantine pins (`tests/webcortex/test_imagined_quarantine.py`): `test_only_an_allowed_module_touches_the_store_
  and_only_through_its_api` (AST/SQL scan of `src`), `test_the_scan_would_see_a_use`, `test_consolidation_and_
  calibration_are_the_same_with_imagined_records_beside_them`, `test_semantic_retrieval_never_shows_an_imagined_record
  _to_a_model`, `test_the_guard_never_resolves_a_citation_to_quarantined_content`, `test_a_restore_never_brings_back_
  what_was_imagined_from_a_forgotten_task`.
- Consequence for epistemic integrity: quarantine protects the store, not the web. The model's answer
  (INFERENCE) can leave the system, be republished, be fetched back as a page and, at the defaults, count as an
  independent source (the 4 own answers admitted held-out; 16 own-output versions on Wave 3's withheld look). The two
  rules that close this path are off.
- Label: **implemented and empirically supported** (supported = enforced by DB constraints and the scan tests; its
  guarantee is about the store, and it does not by itself prevent self-corroboration via the web).

### 7.6 Reporting-only dependence and caution

- `claims.dependence(claims, documents)` (claims.py:1843ff; ADR-054 adr:2628-2629): joins groups sharing a site
  label or linked by a citation, returns `groups`, `effective_groups`, `families`, `citations`, `one_family`,
  `circular`. "reporting only: it never changes a posterior, a verification state or what consolidation keeps". Used
  in the monitoring record (`webcortex/monitoring.py:148-152`) and as a log-odds term `per_dependent_group ×
  (groups − effective_groups)` (monitoring.py:177-180). Measured: "The terms `independence`, `guard` and `critique`
  are 0 on every item of the corpus ... they are **untested** here" (adr:2649-2650). Label: **implemented but
  experimentally limited.** This is the only place a "circular citation" flag exists.
- `webcortex/caution.py` (ADR-065 adr:4336-4415): display only (only views import it; test
  `tests/acceptance/test_wave4_d.py::test_the_caution_is_display_only_no_other_module_reads_it`). Facts per statement
  (`facts` caution.py:49-100): pages, groups under today's rule, `joined` reasons (`same_site`, `near_duplicate`,
  `named_origin`), `own_answer` (via `consolidate._Echoes`, `OWN_SECONDS = 0.5`, caution.py:41). Shown by default only
  "Only one source says this." (single page). Measured (`docs/quality/evidence/genesis_wave4_d_caution.json`,
  adr:4395-4398): development 21 items, 3 wrong, all 3 carried the one-source caution (3 of 8 shown vs 0 of 13 not
  shown); held-out 20 items, 0 wrong — "not exercised"; the copy trigger "sat on truly independent pages in 79 of 264
  cases on held-out worlds (22 of 102 on development) and the own-answer flag had no echo page ... in 7 of 22"
  (adr:4369-4371). Pocket/family views never compute the own-answer flag. Labels: one-source caution **implemented but
  experimentally limited**; copy/own-answer cautions (`caution_detail`) **unsupported by current evidence**.
  Other pins: `test_wave4_d.py::test_the_caution_says_when_pages_look_like_copies_and_when_only_one_source_says_it`,
  `::test_the_own_answer_flag_is_shown_to_the_owner_only_and_decides_nothing`, `tests/console/test_console_caution.py`,
  `tests/e2e/test_caution_e2e.py`, `tests/e2e/test_pocket_caution_e2e.py`.

### 7.7 What an uncertain relationship does today (explicit)

| situation | what happens | where |
|---|---|---|
| two pages on different hosts, different wording, no named origin | two independent groups (a reworded copy is "independent") | claims.py:1489-1493 |
| two subdomains of one site (`docs.x`, `blog.x`) | two groups (only `dependence()` reports them, display) | claims.py:1192-1196, 1843-1906 |
| a page names two honest outlets as origins | they MERGE (true fact lost) | ADR-063 N1, adr:3965 |
| a page credits an outlet mid-sentence | ignored unless `attribution_independence` | claims.py:1323-1334 |
| a page repeats the individual's own unsourced answer | counts as corroboration unless an echo rule is on | consolidate.py:1780-1789 |
| echo check times out / cap reached / raises | "not an echo" (counts) | consolidate.py:302-304, 410-419, 1826-1829; emitted.py:20-21, 507-509 |
| own emission source-check unknown | treated as sourced (never an echo) | emitted.py:20-21 |
| derivation/one-way grouping raises | permissive grouping decides | claims.py:1451-1470 |
| derivation rule on: page names another read page | ONE source (uncertain treated as dependent) — but rule is "not supported" | claims.py:1667-1670 |
| supersession K independent groups | counted with the same permissive grouping | consolidate.py:1636 |

So the directive's requirement "Do not permit uncertain source relationships to satisfy an independence requirement"
(DIRECTIVE.md §11) is **architecturally absent** at the defaults and **contradicted by every fallback path**; the
one built rule that implements it (derivation) costs more true support than it removes false support and is recorded
"do not turn on". ADR-066 also rejected "require one more page when independence is uncertain" because "a story has
2-4 copies, so it would admit most copied stories again" (adr:4493-4494) — not built, not measured.

### 7.8 Forget / restore reach (epistemic records)

- Emissions: `governance._forget_emissions` → `emitted.forget_task` and `_forget_emitted_knowledge` →
  `emitted.forget_knowledge` (`instance/governance.py:1250-1262`), live and in checkpoint replay; `nsf web config
  --forget-own-text` → `emitted.remove_all` (`webcortex/cli.py:299`), recorded in `deletion_log` kind `own_text` and replayed on
  restore (`instance/checkpoints.py:664-665`, `emitted.replay`). Pins: `test_own_text_provenance.py::
  test_forget_research_removes_its_fingerprints`, `::test_forget_knowledge_removes_the_subject_values`,
  `::test_forget_voice_session_reaches_them`, `::test_restore_replays_the_forgets`, `::test_forget_source_keeps_the_
  emission_sourced`; `tests/acceptance/test_wave4_fix2.py::test_forget_own_text_survives_a_restore_of_an_archive_
  taken_before_it`.
- Echo rule and forgotten sources: `governance._mark_sourced_answers` (governance.py:1150-1170) marks answer sentences
  "sourced" before a source is forgotten, so a forgotten source does not make an old answer look self-originated
  (`test_wave3_fix.py::test_after_forgetting_the_answers_source_later_honest_pages_still_count`, `::test_a_checkpoint_
  restored_after_the_forget_replays_the_mark`).
- Derivation marks keep only `name:<site label>` of the cited page, never host/URL (claims.py:1727-1730); supersession
  records keep only scalar `RESTORE_COLUMNS` (`test_wave3_fix.py::test_a_revert_after_forgetting_a_source_of_the_
  replaced_item_does_not_write_it_back`).
- Note for MCS: any derived independence/provenance record must follow these precedents — no source text or URL in
  the record, keyed so a task/knowledge/source forget can find it by primary key, replayed by `checkpoints._replay`.

### 7.9 Implications for MCS (epistemic)

1. The bottleneck is not missing code but missing *separating evidence*: four rule families were tried; each removes
   false support only where the worlds' generator wrote the signal, and costs true support elsewhere. ADR-061's
   proposed "rule that needs no phrase list" (publication order + beyond-sentence content overlap, adr:3766-3772) is
   not built; ADR-066 measured content-token overlap at AUC 0.33 on its worlds (below chance).
2. A tri-state independence record (confirmed independent / confirmed dependent / unresolved) with "unresolved does not
   satisfy the bar" is new; it must be measured on BOTH metrics the repo already defines (`wrongly_admitted` and
   `suppressed of eligible`, `acceptance/cognition/sources.py`, `scripts/bench_sources.py`) and on fresh worlds
   (the Wave 4 withheld source worlds are spent: ledger line 8/9).
3. The fail-open fallbacks are deliberate (availability of the answer, no false rejection on timeouts); changing them
   is a behaviour change of the evidence path, i.e. security-critical, not an adaptation candidate.
4. Thresholds `DUPLICATE_SHINGLE 0.8`, `DOC_DUPLICATE_SHINGLE 0.6`, `min_groups 2`, `VERIFICATION_MIN_CONFIDENCE 0.72`,
   reliabilities 0.8/0.9, `UNDATED_FACTOR 0.75` are module constants on the evidence-admission path: **not** safe for
   autonomous adaptation (they decide what becomes knowledge); at most owner-approved, preregistered experiments in
   isolated snapshots.
5. `web_strategies` is shared by procedural statistics (`mode:*`, `state.py:720-742`) and `emitted:*` fingerprints;
   an MCS reader of procedural memory must select by name prefix, never list the table.

### 7.10 The imagination quarantine (ADR-049) as implemented in the core

- **Vocabulary** (`provenance.py`): EVIDENCE, INFERENCE, PREDICTION, SIMULATION, SPECULATION; QUARANTINED =
  {inference, simulation, speculation} (:62); MADE (artifacts) never evidence (:67, `never_evidence` :108). Simulated
  evidence/datasets are EVIDENCE of a simulated environment (:28-30, ADR-014) — see section 0, item 8.
- **Private copy**: `imagine.sandbox` (`imagine.py:73-113`): `db.backup(copy, pages=-1)` into `sqlite3.connect(
  ":memory:")`, asserted to have no file path (:100-101), foreign keys and recursive triggers on, deadline progress
  handler; `_trial` savepoints roll each trial back (:117). Used by `what_if` (:239), `question_values` (:312),
  `retrospect` (:361). Each answer is labelled `provenance.NOT_EVIDENCE`, kind SIMULATION, mechanism + version,
  assumptions, uncertainty "exact under the model…" (:47-48).
- **The imagined store** (schema v17 :714-760; `imagined.py`): ids `imagined:` + 32 hex; kind ∈ {simulation,
  speculation, inference}; payload ≤ 64 KiB JSON; assumptions array; uncertainty text; mechanism + version; model id;
  question; created/expires; outcome slot filled once (`imagined_outcome_once`); never rewritten
  (`imagined_never_rewritten`, `_never_replaced`, lifetime only shortened); lineage `imagined_refs(record_id, ref_kind,
  ref_id, observed)`; payload-free tombstones `imagined_forgotten(digest, reason purged/forgotten/expired/evicted)`
  kept for `MAX_IMAGINED_LIFETIME` (365 d).
- **What makes it unable to become evidence**:
  1. Database: triggers on every reference column of evidence-side tables refuse an imagined id (lower-cased,
     trimmed; containing-columns by GLOB; JSON id lists via `json_each`) — `_NO_IMAGINED` (:35-51) covers `evidence`,
     `evidence_consolidated`, `belief_revisions.cause`, all web knowledge/claim/prediction tables, `voice_segments`;
     the same set refuses `artifact-` ids (v20, `_NO_ARTIFACT_TRIGGERS` :96). `web_premises.premise_id NOT GLOB
     'imagined:*'` and `web_hypothesis_details.counter_evidence` CHECKs (v18).
  2. Application: `evidence.normalize` refuses any id/epoch/root/sample id containing an imagined id before SQLite
     sees it (`evidence.py:26, 35-37`); `imagined.observe` accepts only scalar observations (no text; integers ≤ 2^53)
     and evidence refs that are not imagined (:477-510).
  3. Code scan: `tests/webcortex/test_imagined_quarantine.py` allow-list — only STORE modules (imagined, schema, store,
     governance, checkpoints, cli_imagined, artifacts/store) may use the store freely; WRITERS (scenarios, imagine,
     reflection, produce, three acceptance modules) only `WRITE_API`; DISPLAYS only `DISPLAY_API`; FORBIDDEN modules
     (beliefs, evidence, executive, memory, datasets, graphs, learner, recall, knowledge, claims, consolidate,
     calibration-bearing evolution, predictions, orchestrator, autonomy, curiosity…) may not import it at all
     (:56-125). `test_imagine.py::test_the_decision_path_never_imports_imagination`.
  4. Behavioural: `test_consolidation_and_calibration_are_the_same_with_imagined_records_beside_them`,
     `test_lexical_retrieval_and_memory_never_return_an_imagined_record`, `test_the_bundle_never_holds_quarantined_
     content`, `test_the_guard_never_resolves_a_citation_to_quarantined_content`.
  5. Forget coverage: `purge_orphans` on every forget/sweep, `remove_naming` for root text, restore replay (`imagined.
     replay` :616), `test_forgetting_any_named_source_removes_every_kind_of_kept_answer`.
- Label: **implemented and empirically supported** (as an invariant). Its scope limits: (i) it protects
  evidence-side *reference columns* and *imports*, not semantics — a module that recomputes an imagined answer and
  writes its numbers as a new reading would bypass it; the only guard there is that nothing but the owner writes
  readings; (ii) the store has an outcome slot but no core settlement (B4).

## 8. Forgetting, checkpoints and restore

### 8.1 In the core: one transaction per forget, tombstones, restore

- **One transaction per forget** (`governance._remove` :328-426): delete journal rows; tombstone each id with seq,
  epoch and reason; delete matching consolidated readings (`drop_consolidated` :246); delete derived epoch rows when
  forgetting an epoch; delete scope changepoints; mark checkpoints stale (by `max_evidence_seq`, or all when derived or
  consolidated rows went); bump `state_version`; write a `belief_revisions` row per affected epoch *and per epoch that
  continues one* (`linked`, :346-348, :393-404); rewrite revision causes; scrub roots with no evidence left
  (`_forget_roots` :272 → `forgotten_roots` digests, `scrub_roots` :144, scoped variant → `forgotten_scopes` v15);
  `deletion_log` row (target kind, target id or digest label, effects JSON); imagined cascade (:436); after commit WAL
  checkpoint/truncate (`_result` :462, `store.truncate_wal`). `PRAGMA secure_delete=ON` everywhere.
- **Forget entry points**: `forget_evidence` :474, `forget_epoch` :492, `forget_partner` :504, `forget_camera` :554,
  `forget_consolidated` :573, `forget_dataset` :588, web/voice forgets :1316-1721, plus artifacts scan for roots.
  Labels in the log never hold a root: `partner:#<root_digest>` (`root_digest` :40 = sha256(instance_id:root)[:16]).
- **Restore** (`checkpoints.restore` `instance/checkpoints.py:169`): unpack to a private partial folder, open the copy, `_snapshot`
  (:232) reads everything the live file forgot in one read transaction, `_replay` (:480) migrates the copy
  (`migrate(copy)` :503) and in one transaction: carries the owner's current settings (`CARRIED_SETTINGS` :209,
  logged `carried_by_restore`), tick admission, improvement-ledger owner reverts (`_live_reverts` :390); applies every
  live tombstone (turning an expired event into the live file's consolidated reading, deleting readings the owner
  forgot since, upgrading tombstone reasons); raises `sqlite_sequence` so no seq is reissued (:610-615); rewrites
  causes; re-blanks forgotten datasets with graph invalidation/erasure; re-applies forgotten roots and one-kind scopes
  (`_scrub_copy`); drops streams/audio the live file no longer holds; re-applies epoch forgets and scope forgets
  newer than the copy's `state_version` (`governance.replay_scope_forgets` :518, called at `instance/checkpoints.py:640`) and records them in the copy's log so a
  second-generation restore keeps them; web/voice/own-text/node revocations; finally imagined, artifact and
  form-outcome replays. Publishes with `os.link` (never overwrites).
- **Rewrite vs rebuild**: archives made stale only by web/voice/imagined kinds are rewritten in place
  (`REWRITABLE_KINDS` :733); evidence/epoch/partner/dataset/expiry kinds leave archives stale until `nsf
  checkpoint rebuild` (`REBUILD_HINT` governance :458).
- Tests: `test_checkpoints.py::test_no_resurrection_after_restore`, `test_consolidation.py::
  test_a_restore_never_brings_back_a_consolidated_reading_the_owner_forgot`, `::test_a_second_generation_restore_keeps_
  the_learning_and_the_forgets`, `test_erasure.py::test_a_restore_of_an_archive_taken_before_the_forget_removes_the_
  same_records`, `test_imagine.py::test_a_restore_after_the_forget_does_not_bring_a_kept_answer_back`,
  `test_background.py::test_a_restore_carries_the_owners_quiet`.

### 8.2 In the Web Cortex: entry points and the shared cascade

**Owner entry points:**
- `forget_research(task_id)` (`:1316-1332`) → `_forget_research_core` (`:1218-1249`).
- `forget_knowledge(id)` (`:1398-1415`) → `_forget_knowledge_core` (`:1375-1395`, the whole supersession chain via
  `_knowledge_chain` `:1335-1350`, plus unfinished refresh tasks of the chain via `_refresh_tasks` `:1354-1372`).
  `webcortex/knowledge.forget` (`knowledge.py:784`) wraps it.
- `forget_source(url|domain)` (`:1564-1580`) → `_forget_source_core` (`:1529-1561`).
- `forget_voice_session` reaches the research tasks it created (`_voice_research_tasks`).

Every one of them ends in `_web_finish` (`:1038-1049`): `_scrub_rule_records`, `_premise_cascade` (`premises.purge`
and `reflection.purge`, `:1026-1035`), `_imagined_cascade` (`:436-448`: `imagined.purge_orphans` and
`remove_naming`), `_stale_all` (checkpoints become stale), `bump_state_version`, and a `deletion_log` row (the target
is a digest label for sources).

**Coverage by record type:**

| record | how a forget reaches it | file:line | test |
|---|---|---|---|
| task row, events, sources, claims, claim links, mentions, feedback | DELETE by task_id | `governance.py:1225-1228`, `:1242` | `tests/webcortex/test_instance_integration.py::test_forget_research_erases_the_task_and_knowledge_resting_on_it` |
| knowledge resting only on removed claims | `_web_cascade` (`:987-1023`): an item whose support goes is deleted; one with other support turns `stale` with a note | `:994-1011` | `test_forget_research_keeps_knowledge_with_other_support_as_stale` |
| knowledge version chain | `_drop_knowledge` (`:906-955`): relinks over gaps, revives older versions to `stale`, tombstones each version | | `test_forget_knowledge_removes_the_whole_version_chain`, `test_forgetting_the_middle_of_a_version_chain_relinks_instead_of_reviving` |
| predictions, hypotheses, evolution edges | `_drop_predictions`, `web_hypotheses.knowledge_id=NULL`, `_drop_hypotheses`, `_drop_node_links`; a task's settlements are scrubbed to `{"forgotten": true}` (`_scrub_observations`) and stop counting in calibration (ADR-048 decision 2, computed on read) | `:943-951`, `:1231-1234`; `_scrub_observations` `:867` | `tests/webcortex/test_evolution.py::test_forgetting_a_task_removes_its_hypotheses_predictions_edges_and_observations`; `tests/webcortex/test_recalibration.py::test_forgetting_the_task_behind_a_hypothesis_takes_its_settled_forecasts_out`, `::test_forgetting_a_knowledge_item_takes_its_settled_forecasts_out_at_once` |
| counter-evidence of hypotheses opened against a forgotten item | `_drop_counter_support` | `:885-903` | `tests/webcortex/test_knowledge_evolution.py::test_forgetting_the_knowledge_an_alternative_was_opened_against_leaves_no_trace_of_it` |
| premises, re-check marks, reflection lines | `premises.purge`, `reflection.purge` | `:1026-1035`; `webcortex/premises.py:360-397` | `test_forgetting_a_premise_marks_its_dependents_and_removes_every_reference_also_on_restore`, `test_forgetting_drops_the_reflection_lines_that_name_it` |
| emitted own-text fingerprints (in `web_strategies` rows `emitted:*` / `emitted-task:*`) | `_forget_emissions` → `emitted.forget_task`; `_forget_emitted_knowledge` → `emitted.forget_knowledge`; a forgotten source changes nothing (an emission stays sourced) | `governance.py:1252-1264`; `webcortex/emitted.py:365-408` | `tests/acceptance/test_own_text_provenance.py::test_forget_research_removes_its_fingerprints`, `::test_forget_knowledge_removes_the_subject_values`, `::test_forget_source_keeps_the_emission_sourced`, `::test_restore_replays_the_forgets` |
| all own-text at once | `nsf web config --forget-own-text` → `emitted.remove_all` (deletion_log kind `own_text`, checkpoints stale), replayed by `emitted.replay` | `emitted.py:421-460` | same file |
| answers that quoted a forgotten claim's value | `_mark_sourced_answers` marks them `sourced`, so echo recognition does not later treat them as unsourced own text (security review M3) | `:1160-1215` | (ADR-061 tests) |
| monitoring record, salience record, arbitration record, autonomy decision | live inside `web_tasks.result` (`report["monitoring"]`) or as `web_events` decision rows of the task, so they go with the task. `forget_source` prunes the result/checkpoint JSON that names the source (`_scrub_web_mentions` `:1465-1490`) | | (covered by the task-row tests) |
| questions quoting a forgotten claim | `_forget_quoted` (replaced by «#forgotten») | `:1074-1110` | |
| voice session context naming the task | `_scrub_voice_context` | `:1282-1300` | `tests/voice/test_forget_research_context.py` |
| D4 ledger | kept as numbers under a random key (no refund) | `:1267-1277` | `test_autonomy.py:200` |
| public cache (separate file `<stem>.webcache.sqlite`, never in a checkpoint, `webcortex/cache.py:1-31`) | the forget returns `effects["cache"]` with unshared URLs and sha256, and the CLI drops them (`PublicCache.forget_url` / `forget_domain`, `cache.py:260-280`) | `:1247-1248` | `test_forget_research_returns_unshared_cache_keys_and_the_cli_drops_them` (`test_instance_integration.py:365`) |
| lexical index and semantic vectors | in-process only, never on disk; `_drop_in_process_copies` clears this process's copies (`:131-141`). **Limit:** another long-running process (worker, console) keeps a forgotten statement's text and vector until its next lookup (`webcortex/semantic.py:31-35`) | | `tests/webcortex/test_knowledge_index.py::test_every_forget_that_removes_knowledge_drops_what_this_process_holds`; `tests/webcortex/test_semantic_memory.py:151,168` |
| imagined records derived from forgotten roots | `_imagined_cascade` | `:436-448` | `tests/webcortex/test_imagined_quarantine.py::test_forgetting_a_task_a_knowledge_item_or_a_source_removes_what_was_imagined_from_it` |
| scenario records | taken with their task | | `tests/webcortex/test_scenarios.py::test_quiet_holds_the_timer_and_forgetting_the_task_takes_the_record` |

**What a forget does NOT reach** (aggregates, numbers only, no free text):

- `web_strategies` `mode:<mode>` counters (`runs`, per-status counts, `total_requests/pages/bytes`) are written
  cumulatively by `state.record_mode_outcome` (`state.py:718-730`) and are never decremented. They are
  "shown, never rewarded". The reward in `strategies.outcomes` is computed on read from `web_tasks`, so a forgotten
  task stops counting there at once (`strategies.py:9`).
- `web_metrics` snapshots are not recomputed when something is forgotten: `calibration` (written at every
  settlement, `predictions.py:142` → `evolution.record_calibration` `evolution.py:931`), `procedural` (provider
  weights, `evolution.update_research_policy` `:1216-1240`; forgotten records drop out only at the next update) and
  `adaptation` (guard decisions). No forget code touches `web_metrics` (grep of `governance.py`).
- `improvement_ledger` is append-only and permanent: "no forget reaches it". It holds no free text by construction
  (`strategies.py:25-29`), and a delete trigger guards it (`instance/schema.py:149`).
- Cooldown and lineage inputs are `web_events` decision rows. They go with the task, so a forgotten autonomous
  investigation no longer blocks its subject's cooldown. This is consistent: the record is gone.

### 8.3 Web tombstones and replay into restored or rewritten copies

- **Web tombstones:** `web_forgotten(kind, digest, forgotten_at)`, with kinds `task`, `knowledge`, `source_url`,
  `source_domain` and `voice_session`. The digest is salted by the instance id (`_web_tombstones` `governance.py:789-795`).
  The audit found no age limit on these; the 365-day wall-clock bound applies to imagined tombstones (adr.md:1890-1893).
- **Replay:** `checkpoints._replay` (`checkpoints.py:480-724`), shared by `restore` and `rewrite`, in this order:
  1. carried instance settings first (`CARRIED_SETTINGS`, `:214-218`: consolidation, `quiet`, `predictive_regulation`,
     `internal_state_history`, the imagine switches and others);
  2. `tick_admission` (the only web setting carried, `:555-575`);
  3. the owner's `improvement_ledger` reverts (`:576-586`);
  4. `emitted.replay` (`:664-665`);
  5. `governance.replay_web_forgets` (`:668`; `governance.py:1614-1648`), which reuses the live cores
     `_forget_research_core` / `_drop_knowledge` / `_forget_source_core`, so the cascade is the same as the live forget;
  6. last, the imagined replays (`:698-703`).

  A forgotten value therefore does not come back through a restore (`test_restore_never_resurrects_forgotten_research`,
  `..._knowledge`, `..._a_forgotten_source_domain`, `test_instance_integration.py:225-263`;
  `test_a_restore_keeps_the_owners_revert_in_force`, `test_knowledge_evolution.py:745`;
  `tests/webcortex/test_source_derivation.py::test_forget_and_restore_reach_what_the_rule_keeps`).
- **Rewrite of archives made stale by a forget:** `REWRITABLE_KINDS` (`checkpoints.py:733-736`) covers
  `research`, `knowledge`, `source`, `voice_session`, `own_text`, the imagined kind, `artifact` and `form_outcomes`.
  Any other kind stays stale until `rebuild`.
- **Web settings in a restore** (`config.py:315-316`, `checkpoints.py:555-558`): "as every web setting but
  tick_admission, a restored copy keeps the archive's value". The `webcortex.autonomy` meta (budgets, `min_gain`,
  `cooldown`, the enable record) is not carried either; the audit found no mention of it in `checkpoints.py`. *Inference:* restoring
  an archive taken while autonomy was on brings back `autonomous=true` and its enable record, even if the owner
  turned autonomy off since. Quiet IS carried, so `nsf quiet on` survives a restore. For MCS this means any MCS
  owner switch or eligibility setting stored in the web meta row would silently revert on restore. Owner-governing
  MCS settings belong in `CARRIED_SETTINGS`, or in an equivalent carry list.

### 8.4 What a new derived record must do to be covered

In the core:

1. Live forget: be deleted or scrubbed **inside** the forget's transaction — either by a hook called from
   `governance._remove` / each `forget_*` / `sweep`, or by declaring its sources the way `imagined_refs` does
   (`(ref_kind, ref_id)` with `_GONE` SQL per kind, `imagined.py:54`) so a generic orphan purge removes it.
2. Never store a root name or scope text unless the table is added to `_SCRUB_TABLES` (`governance.py:119`); prefer
   `root_digest`. Text that could hold a name inside an encoded value is covered only by `imagined.remove_naming`.
3. Restore: either be derivable from rows the replay already fixes (then recompute on read — the best option), or
   carry its own payload-free tombstone / `deletion_log` record with the forget's `state_version`, and add its
   replay to `checkpoints._replay` (and to `_read_forgets`). An owner setting goes in `CARRIED_SETTINGS`.
4. Mark archives stale (`checkpoints.status='stale'`) when it removes a row a checkpoint may hold.
5. Bump `state_version` once per logical change; never in a migration.
6. Not resurrect: an MCS replay buffer referencing evidence by id must treat a tombstoned id as gone
   (`evidence.observe` refuses tombstoned ids, :155; consolidated readings are found by seq through the tombstone).
7. Statistics derived from forgettable records should be computed on read (as `strategies.py` does: "Computed on read
   over the last WINDOW finished tasks… so a forgotten task stops counting at once", :9) — a stored running mean
   cannot un-count a forgotten event.
8. The improvement ledger is a counter-example to copy carefully: "permanent: no forget reaches it", hence it holds
   no free text, only run ids, numbers, booleans and reason codes (`strategies.py:28-31`).

In the Web Cortex (the rules in force, and what enforces each):

1. **Store it as a reference to its sources, not as a copy.** Compute it on read where possible: strategy reward,
   calibration (ADR-048 decision 2) and forecast recalibration all follow the record they read, in a restored copy
   too. Enforced by convention only.
2. **If it is a row in a `web_*` table:** add the table to `WEB_TABLES` (`tests/webcortex/test_state.py:17-20`;
   `test_fresh_individual_has_the_current_schema_and_every_web_table` fails on an unknown `web_` table). Then delete
   or scrub it inside `_forget_research_core`, `_drop_knowledge`, `_web_cascade` or `_forget_source_core`, so that
   the live forget and `replay_web_forgets` both reach it. Tables keyed by task or claim id need explicit DELETEs,
   because a restored copy may not enforce foreign keys (`governance.py:1670`).
3. **If it may survive a forget** (ledger, aggregate): no free text, no ids of forgotten things. This is the
   `improvement_ledger` and `autonomy_ledger` pattern: numbers, booleans, run ids, and a random key for the task.
4. **If it names a model's or the system's own output:** the own-text rules apply, and it must never be read as
   evidence (ADR-049 allow-list: `tests/webcortex/test_imagined_quarantine.py`, WRITERS / DISPLAYS / FORBIDDEN).
5. **If a new forget kind is added:** add it to `REWRITABLE_KINDS`, or archives wait for `rebuild`; give it a
   `deletion_log` kind, and a replay in `_replay` if it is a bulk removal like `own_text`.
6. **Needle tests** (scanning every table after a forget, e.g. `test_autonomy.py:221-228`,
   `tests/instance/test_erasure.py::text_values`, `tests/instance/test_governance.py::all_text`) catch a new table
   only when a test fills it with the needle.
7. **No registry exists that maps each table to its forget rule, and no test fails when a new table lacks one**
   (searched: `sqlite_master` users in tests; names such as `FORGET_RULES`/`DERIVED_TABLES`; only `WEB_TABLES`
   pins the set of names). This is a gap MCS would inherit. The imagined-store allow-list and the background
   registry are the existing patterns such a registry could copy.
8. **Mixed-use table hazard:** `web_strategies` holds three unrelated kinds of row: provider registry health
   (`registry`, `services.py:8`), mode statistics (`mode:*`) and own-text fingerprints (`emitted:*`,
   `emitted-task:*`, `emitted.py:52-56`). An MCS reader of "procedural memory" must filter by prefix, and must never
   list the `emitted:` names (`emitted.py:52-53`: "no reader of that table lists names").

## 9. Runtime, resources and surfaces

### 9.1 The host (read-only, 2026-11-29)

| Item | Value | How |
|---|---|---|
| Memory | 121 GiB total, 43 GiB available, 45 GiB buff/cache; swap 121 GiB (zram per NVIDIA_ASSESSMENT.md:17) | `free -g` |
| GPU | NVIDIA GB10; memory.used / memory.total `[N/A]`; util 0 %; 42 C; 12.0 W | `nvidia-smi --query-gpu` |
| CPUs | 20 | `nproc` |
| Containers | 16 running, 4 of them `neuroscifi-*` (vllm, voice-tts, voice-asr, searxng); the other 12 are other tenants' | `docker ps --format '{{.Names}}'` |
| PSI memory | some/full avg10..avg300 = 0.00 | `/proc/pressure/memory` |
| Thermal zones | 7 readable, hottest 54.8 C | `/sys/class/thermal/thermal_zone*/temp` |

Consequence: today's MemAvailable (43 GiB) is the shared pool for NeuroSciFi, the model's KV cache, the CPU and the
other tenants; GPU memory is not separately readable on GB10 (monitor.py:7-9, RESOURCE_SCHEDULING.md §4 "N/A on
GB10").

### 9.2 Signals that exist (what is measured, where, whether it decides anything)

All in `src/neuroscifi/resources/monitor.py` unless noted. `sample(full=False)` (monitor.py:595-604) caches memory 2 s
(`MEMORY_TTL`, :57) and the subprocess part 15 s (`FULL_TTL`, :58). **Gates call `sample()` without `full`, so only
memory is read on a decision path**; GPU, load and containers are read only for displays (`nsf resources`,
`GET /api/resources`).

| Directive §10 signal | Exists? | Source | Decides anything? |
|---|---|---|---|
| Unified memory pressure | yes: MemTotal/MemAvailable/Swap + PSI `/proc/pressure/memory` | `memory()` :228 | **yes**: `pressure()` :551-573 → level ok/elevated/critical |
| GPU memory | yes, but `[N/A]` on GB10 (`memory_readable: false`, never guessed); per-process `--query-compute-apps` is readable | `gpu()` :270 | only when readable AND `full` (never on the gate path) |
| GPU utilisation, temperature, power, throttle reasons | yes (same nvidia-smi call, `GPU_HEALTH_QUERY` :66-68) | `gpu()` | **no** (display only) |
| CPU utilisation | load averages 1/5/15 + CPU count | `load()` :309 | **no** (display only; `full` only) |
| Thermal | (a) GPU temperature/throttle (display); (b) host thermal zones in `instance/store.py:_hottest_zone` (:31, :779) | | (b) **yes, but off by default**: `write_allowed` pauses WRITES when `max_thermal_celsius` (default `None`, store.py:89) is exceeded (store.py:812-816) |
| Inference latency / queue depth | vLLM `/metrics`: running/waiting, KV use, mean queue/prefill/decode/first-token/request times, per-interval deltas (`inference()` :417, `VLLM_STAGES` :72); token ledger latency per call (`inference/ledger.py:16-28`); internal-state `latency_ms` (internal_state.py:278) | | **no** (display; the history sample carries `latency_ms` but `forecast.assess` does not use it) |
| Research queue depth | owner/background queued/running (internal_state.py:116-127 `_queue`) | | indirectly: the forecast's footprint uses `background_running`; the concurrency cap `autonomy.full` |
| Storage | free space vs `min_free_bytes` (64 MiB), evidence rows vs `max_evidence_rows` (1,000,000) (store.py:73-74, :806-811); artifact store cap `artifact_store_max_bytes` 2 GiB (store.py:140); imagine copy cap 512 MiB (:129) | `store.write_allowed` :790 | **yes**: writes paused (fail-closed on damaged fixed settings :800-802). **Storage growth RATE: not measured anywhere (AA)** |
| Background workload | running background tasks, model slots in use (/proc/locks, internal_state.py:92), services in use (:100) | | slots cap model calls (policy.py:38-39, :268-301) |
| Interactive responsiveness | owner first-token latency measured in benchmarks only (PERFORMANCE.md:34-35, :81) | | **no runtime signal** (AA as a regulated variable) |
| Energy | GPU `power.draw` only (display) | | no (host energy AA) |

Thresholds (monitor.py:49-54, `thresholds()` :538): elevated below max(16 GiB, 15 % of MemTotal), critical below
max(6 GiB, 6 %); on 121.9 GiB that is **18.3 GiB elevated, 7.3 GiB critical** (the 18.3 figure is quoted in
PERFORMANCE.md:191). GPU memory share 0.90 / 0.97 when readable. Env overrides `NSF_RESOURCE_ELEVATED_GIB` /
`NSF_RESOURCE_CRITICAL_GIB` (:28). "unknown" when /proc/meminfo is unreadable.

Tests: `tests/test_resources.py::test_pressure_levels_follow_the_documented_thresholds` (:77),
`test_nvidia_smi_na_and_compute_apps_with_commas` (:95), `test_without_docker_or_nvidia_smi_nothing_is_invented`
(:134), `test_gpu_temperature_power_and_throttle_reasons_come_from_the_same_nvidia_smi_call` (:142),
`test_host_load_average_comes_from_proc_loadavg_and_an_unreadable_file_says_so` (:174),
`test_live_vllm_metrics_give_queue_depth_kv_cache_and_lifetime_means` (:220),
`test_the_scrape_is_cached_and_the_hot_path_sample_never_makes_it` (:277).

### 9.3 How pressure becomes decisions (the one gate), and the priority of interactive and voice work

`resources/policy.py:background_gate(db_path, *, sample=None, audio=None, record=True)` (:202-253) answers ONE
question: may NEW background (autonomous) research start now? Order:
1. audio active (this process's voice hub `voice.state.snapshot()`, or a fresh audio beacon
   `<db>.resources/audio.json` < `BEACON_STALE`=10 s, :42, :94-121) → refuse, why `audio`;
2. level `critical` → refuse, why `memory`;
3. `predictive_on(db_path)` (setting `True`) → `forecast.assess(internal_state.history(...))`; a hold → refuse, why
   `forecast`; a forecast exception **fails open** (adds no hold, logged once per failure kind, :232-246);
4. else allowed. With setting `"shadow"` and `record=True`, `shadow.observe` is called AFTER the decision, result
   unread (:250-252).
Beacon read errors also fail open (claims no audio, :211-214).

Other policies in the same module: `engine_gate()` (:256) refuses the optional Chromium renderer at critical;
`background_model_slot()` (:268-301) — exclusive flocks `<db>.resources/model-slot-<i>.lock`, cap
`BACKGROUND_MODEL_SLOTS`=2, `BACKGROUND_MODEL_SLOTS_AUDIO`=1 while audio, wait ≤ `SLOT_WAIT` 30 s; a background
model call without a slot is not made (orchestrator.py:2769-2777 keeps the extractive answer, "resources: no
background model slot was free"). Used only by `webcortex/orchestrator.py` reasoning (grep: the only call site).

Consumers of the gate: `webcortex/autonomy.py:admit` (:299-324; autonomous scope only → `{"wait": reason}`),
`scheduler.work` (does not claim/plan new autonomous tasks while refused; decision events at start/end of deferral,
scheduler.py:880-883), the timer pass (skips). Status displays call it with `record=False`
(`resources/__init__.py:61`, `internal_state.py:209`).

- **Admission**: owner-asked tasks never pass the gate; `claim_next` claims owner tasks before autonomous ones, an
  autonomous task queued > `AUTONOMOUS_DEFER`=600 s is ordered by age with the owner's, at most one per pass
  (scheduler.py:67, :719-742).
- **Model server**: vLLM `--scheduling-policy priority` (`deploy/vllm/vllm.env:23-28`, `run.sh:81`); background
  calls carry `InferenceConfig.background_priority` (config.py:70, default 0 = not sent; `nsf setup` sets 10,
  setup_cli.py:304-307); sent from `webcortex/reasoning.py:3305`, `consolidate.py:1029`, `memory_gate.py:62`.
  **Measured**: owner first token beside 4 background requests 1.72 s → 1.12 s (−35 %), whole short reply 2.86 →
  2.26 s (PERFORMANCE.md:34-35; evidence `accel_vllm_flags.json`). **IES.**
- **Audio priority**: measured (RESOURCE_SCHEDULING.md §4): with voice load research decode 46.8 → 29.1 tok/s (−38 %),
  TTS 0.119 → 0.252 s, ASR 0.267 → 0.517 s; an autonomous task stayed queued for 10 s of voice; session end → claim
  1.05 s. Tests `test_background_gate_audio_priority_and_critical_pressure` (:317),
  `test_worker_defers_new_autonomous_research_while_voice_is_active_but_runs_user_tasks` (:384). **IES.**
- **Caveat that matters for MCS**: ONE research worker runs ONE task at a time (RESOURCE_SCHEDULING.md §5 "Queue
  order is by who asked, not by how long a task takes. One worker runs one task at a time"). Anything MCS ran
  *inside* the research worker's claim loop would delay the owner's next question by its whole duration.

### 9.4 Predictive regulation (ADR-051) and its shadow mode (ADR-058); idle unloading and leases

- `resources/forecast.py`: Holt smoothing of headroom (ALPHA 0.5, BETA 0.3, :33-34), footprint per background task
  from history (median, :84), `HORIZON_SECONDS`=180 "declared, not measured on the host" (:35, :29-30),
  `MIN_POINTS` 4, `STALE_SECONDS` 300, plus a voice-session regularity pattern (`voice_pattern` :107). Only adds holds
  on NEW background research. Setting `InstanceConfig.predictive_regulation` default `False` (store.py:115).
- History it reads: `internal_state.record` every `RECORD_EVERY`=30 s, `HISTORY_KEPT`=720 (6 h), written **only by
  the research worker's heartbeat** (internal_state.py:15-19, :36-40). No worker → no history → no forecast.
- Shadow: `shadow.observe` (:164) appends verdicts to `<db>.resources/forecast-shadow.jsonl`; `settle_due` (:485)
  inside the sampler every 300 s; daily roll-up 120 days; report `nsf internal-state --shadow-report`; `GUIDE`
  (:561-564) preregisters what would support turning it on: ≥ 7 days and ≥ 5 breach episodes, ≥ 4/5 episodes
  preceded strictly before start, added false alarms ≤ added hits.
- **Measured results**: simulated plant only: 0.80 of memory breaches avoided held-out, 0.83 withheld, at the cost
  of work given up 0.044 → 0.106 and false alarms 0.009 → 0.043 (genesis/FINAL_EVALUATION.md:299). Shadow == off on
  every tick of 48 staged runs, 0 decisions changed while it would have held 279 (dev) / 508 (held-out) ticks
  (ADR-058 Evidence). Staged held-out after the fix lane: 198 added false alarms vs 78 added hits
  (FINAL_EVALUATION.md:299) — i.e. on staged data the GUIDE's last criterion fails. Cost: gate 3.7–3.9 µs off vs
  8.7–9.0 µs shadow on an unchanged history; ~1.0 → 1.75 ms on a new sample, p95 ≤ 3.3 ms (ADR-058 Evidence).
  **No host week has been run** (COGNITIVE_GAP_MATRIX.md:63 "No host week run yet"; FINAL_EVALUATION.md:331 lists it
  as direction 4). Whether the owner ran one since on the live machine: not determinable read-only from the repo
  (the evidence would be in `~/.local/state/...`, which the audit must not touch).
- Tests: `tests/test_internal_state.py::test_a_leak_toward_the_critical_line_holds_before_it_is_reached` (:122),
  `test_steady_memory_holds_nothing` (:117), `tests/test_forecast_shadow.py`, `tests/uat/test_uat_shadow_faults.py`.
- Label: predictive regulation **ID** (off; evidence simulated only). Shadow **ID** (opt-in; no host data).

- `resources/idle.py`: per-service timeouts OFF by default (:1-6) for vllm, asr, tts, searxng, embed, rerank;
  `Idle.tick` (:624) unloads only if no voice session in use, no research task running (`running_tasks` :578 counts
  web_tasks in running stages with a live lease), no in-use lock (`using()` :1076 shared flock), no in-flight
  /metrics request, idle past timeout; at critical the timeout shrinks to 25 % (≥ 120 s) (:58-59). `headroom()`
  (:812) refuses a reload that would leave less than the critical threshold free. Events in
  `<db>.resources/idle-events.jsonl`. Live measured: both memory models unloaded in 1.0–1.8 s, MemAvailable 30.0–30.4
  → 38.3–39.3 GiB, reload 20–29 s (RESOURCE_SCHEDULING.md §4). **ID** (default off), empirically exercised live.
- Leases in the codebase: web task lease 600 s (orchestrator.py:98), graph lease 600 s (graphs.py:157), research
  session ownership 900 s (nodes.py `OWN_SECONDS`), model-slot and in-use flocks (kernel locks, released on process
  death). MCS needs: an experiment/consolidation job lease — the pattern to copy is web_tasks' fenced lease
  (`state.LostLease`) or graphs.lease.

### 9.5 Isolation primitives for experiments

| Primitive | Where | What it gives | Limits | Label |
|---|---|---|---|---|
| **In-memory sandbox of the individual** | `instance/imagine.py:sandbox` (:73-114) | `sqlite3.connect(":memory:")` + `db.backup(copy, pages=-1)` (one read snapshot; 257 MiB copied in 0.07 s under a writer every 2 ms, :93-96); asserted in-memory (:100-101); `set_progress_handler` deadline interrupts statements (:104); `_trial` savepoint rollback (:117-125) | refused above `imagine_max_bytes` 512 MiB (store.py:129, settable 1 MiB–64 GiB :395) and after `imagine_max_seconds` 10 s; copies **only the instance file** (web tables included; NOT `<stem>.artifacts.sqlite`, NOT the inference ledger) | IES (tests `tests/instance/test_imagine.py::test_a_write_in_the_sandbox_never_reaches_the_live_file` :69, `test_the_sandbox_is_bounded_by_size_and_by_time` :81, `test_the_copy_is_refused_by_size_before_it_starts_and_by_time_as_soon_as_it_ends` :92, `test_the_sandbox_copies_a_file_another_connection_keeps_writing` :115, `test_the_decision_path_never_imports_imagination` :373) |
| Imagined store (quarantine) | `instance/imagined.py`, `provenance.py:21-25` | INFERENCE/SIMULATION/SPECULATION stored only there; no evidence path reads it; DB refuses references | `max_imagined_rows` 1000, lifetime 7 d | IES (section 7.10) |
| **On-disk copy** | `instance/checkpoints.py:restore(db, checkpoint_id, dest, now, apply_tombstones=True)` (:169) | a verified NSFA archive restored to another path, with every tombstone/forget/revocation replayed (:5-14); policy `"experimental"` = `archive.TRIAL` (:43) | full plaintext copy on disk; `.nsf-partial-*` swept (:20-22); uses disk, not bounded by a setting | IES (tests/instance/test_checkpoints.py, test_checkpoint_rewrite.py) |
| Staged temporary individuals | `acceptance/cognition/*` (MEASUREMENT_ONLY), `scripts/bench_cognition.py` | real entry points on a temporary file | benchmark only; package may not be imported by product (test :557) | IES as a harness |
| **Guarded child process** | `artifacts/guarded.py` (:1-46) | `python -P -m neuroscifi.artifacts.guarded`, bytes on stdin, bounded JSON verdict, `close_fds`, private empty HOME/TMPDIR/cwd, one numerical thread; `RLIMIT_AS` = 256 MiB + 2×input + 2×max_decoded (896 MiB at 64 MiB input), `RLIMIT_CPU` = max_seconds+5 (hard +2), `RLIMIT_FSIZE`=0, `RLIMIT_CORE`=0, wall-clock kill (:9-17, :287-310) | **no network restriction** (no namespace, no socket block; grep finds none); Linux-only memory limit; specific to decoding | IES for its purpose; reusable pattern |
| Network denial — systemd | `deploy/systemd/*.service` | console `IPAddressDeny=any` + `IPAddressAllow=localhost` (:44-45); worker/tick deny private ranges only (public web allowed: webcortex.service:47-48, tick:35-36); checkpoint/idle/wake/memory/voice `IPAddressDeny=any`; `MemoryMax` 2G (console, worker, tick), 4G (checkpoint); `Nice`/`CPUWeight` (worker 10/50, tick 15/30, checkpoint 19/20) | **applies only to the installed units** (`deploy/install.sh`); the standard owner path `nsf start` spawns plain child processes (start_cli.py:205, :425) with none of it | PI |
| Network denial — containers | `deploy/memory/run.sh:132` `--network none` | the memory model process cannot open any connection | memory server only | IES (tests/test_memory_server.py:414, tests/test_deploy_units.py:614-626) |
| Network denial — per experiment process | — | — | no `unshare -n`, no seccomp, no in-process socket guard in the product (`unshare` appears only in `scripts/two_account_check.py` and `deploy/systemd/hardening_probe.py`) | **AA** |
| Resource limits — per job | guarded child rlimits; imagine bytes/seconds; autonomy daily budgets (web) | | no generic CPU/memory/storage budget for a learning job | PI |
| Bounded permissions | structural: MCP has no write tools (section 9.6.6), Pocket family scope, console token | | no capability-dropping execution context for in-process code | PI |

**What an "isolated snapshot with bounded permissions and restricted network access" can be built from today**:
`imagine.sandbox` (in-memory, read-only to the live file, size/time bounded) for everything that reads only the
instance file; executed inside a child process started like `guarded.py` (clean interpreter `-P`, private
HOME/TMPDIR, `close_fds`, `RLIMIT_AS/CPU/FSIZE=0/CORE=0`, wall-clock kill, bounded JSON verdict on stdout) — the
child would receive the backup bytes on stdin (a sqlite `serialize()`/`deserialize()` round trip is not used
anywhere yet; `guarded` streams bytes). Network restriction is the missing piece: either run the child under a unit
with `IPAddressDeny=any` (installed shape only) or add a namespace/socket guard (new code, needs security review).
Note `RLIMIT_FSIZE=0` also forbids the child writing any file — compatible with an evaluator that returns numbers.

### 9.6 Surfaces

#### 9.6.1 The status records (one family of records already exists)

| Record | Function | Schema | Fields / what it is | Consumers |
|---|---|---|---|---|
| Resource status | `resources.status(db_path, full, cold_start)` (resources/__init__.py:55-74) | — | level, reasons, thresholds, memory, load, gpu, containers, inference /metrics, audio, policy decisions (background_research, browser_rendering, background_model_slots, idle_unload), cold starts | `nsf resources`, `GET /api/resources[?quick=1]` (console/server.py:650-657), self-description `resources` |
| Internal-state record | `internal_state.snapshot(db, db_path, now, gateway, history_limit, staleness)` (internal_state.py:196-259) | `nsf.internal_state/1` | every field `{value, source, at, age_seconds}` (`_field` :50): memory, audio, background_gate, model slots, services in use, idle_unloaded, writes, research_queue, worker heartbeat, model_calls (ledger), model_endpoint, knowledge_staleness, prediction_errors, internal_disagreement, quiet; history summary; forecast | `nsf internal-state`, self-description (owner scope) |
| Internal-state history | `record/history` (:317, :388), `<db>.resources/internal-state.jsonl` | `v:1` | numbers only: available/total bytes, level, audio, background_running, owner/background queued, writes_allowed, latency_ms (:262-280) | forecast, shadow settlement |
| Readiness | `readiness.report(db, now)` | `nsf.readiness/1` | per learner: minimum (read from its module), have, missing, 90-day rate, earliest date | `nsf readiness`, self-description `uncertain.outcomes_readiness` (owner only) |
| Self-description | `self_description.build(db, path, now, scope="owner"|"agent"|"family", family=)` (:677) | `nsf.self-description/1` | sections doing/knows/uncertain/can/decisions/resources/internal_state/provenance/recent (:9-28); one read transaction; each field under its own guard (`_guarded` :94); `short(record)` plain sentences (:899); `consistency()` checks against other surfaces | `nsf self` (instance/cli.py:277-281), console `GET /api/self` (server.py:96-97), Pocket `self_status` (pocket/server.py:650-661, family), voice "status report" (voice/bridge.py:455-468, owner or family), MCP `self_status` (webcortex/mcp.py:329-333, agent), acceptance selfrecord |
| Regulation | `store.regulation(db, path, measure)` (store.py:836) | — | writes_allowed, reason, evidence rows, consolidated readings, open questions, write volume, state_version, config, warnings, largest_epoch | `nsf regulation`, console header + overview |
| Inventory | `store.inventory(db)` (:881) | — | birth, memory inventory, **`development` = the `counters` table** (:900-901) | console overview card "Development counters" (index.html:51; console.js:420-423) |
| Inference ledger | `inference/ledger.py` `<stem>.inference.sqlite` | table `calls` | per call: at, purpose, model, locality, stream, status, error, tokens, latency, first-token, attempts, tok/s, task_id, provider, priority, cached_tokens (:16-28); `summary(since)` | `nsf llm usage`, internal-state model_calls, Presence intensity |
| Presence state | `presence.aggregator.derive(...)` | `nsf.presence.state/1` | activities/conditions/interactions from rows only | console long-poll `GET /api/presence`, Pocket `presence` (family) |
| Improvement ledger | `webcortex/strategies.py:ledger`, table `improvement_ledger` (schema.py:807-822) | append-only (UPDATE/DELETE triggers abort) | capability, level 1-3, change, evidence (run ids), generalisation, regressions, cost, reproducibility, decision retain/revise/revert, decided_by owner/gate | `nsf knowledge ledger`, self-description decisions |

Name collision to avoid: the console already has a "Development counters" card that is just the `counters` table;
an MCS "development" view must not be confused with it (or must subsume it honestly).

#### 9.6.2 Console (owner) — how a new read-only view and owner controls are added

- Server: `console/server.py`. Binds 127.0.0.1 only (`BIND` :33); per-start token as `Authorization: Bearer`,
  `hmac.compare_digest` (:830); Host must be `127.0.0.1:<port>` or `localhost:<port>`, any Origin must equal
  `http://<Host>` (:818-824); CSP `default-src 'none'; script-src 'self'; ...` (:64-65); POST JSON object ≤ 4 KiB
  (8 KiB for TEXT_ROUTES :37), GET without body, no chunked bodies (:880-918); no access logs (:775); every
  request opens its own connection; every POST runs `governance.sweep` first (:924); GET sweeps at most every 60 s.
  **The token/Host/Origin checks are structural** (`handle_method` :832: Host/Origin before anything; every
  `/api/` path needs the token before routing), so a new route inherits them. Tests:
  `tests/console/test_console_api.py::test_token_is_required_and_compared` (:108), `test_host_and_origin_checks`
  (:118), `test_body_rules`; `tests/console/test_console_artifacts.py::test_every_route_needs_the_session_token_and_sends_the_unchanged_headers` (:127).
- Adding a view (precedent: "Made and kept", OMNIMIND lane U, `console/artifacts.py`): (1) handlers
  `(ctx, params, query, body) -> JSON` in a module of its own; (2) entries in `ROUTES` (server.py:689-761, regex
  under `/api/`); (3) its browser module in `ASSETS` (:44-59); (4) a `<li><a data-view=...>` in the nav and a
  `<section id=... class="view">` in `console/web/index.html` (:15-28, :33-415); (5) the view name in `VIEWS`
  (console.js:4) and a loader. Validation helpers: `console/request_helpers.py` (`fields`, `integer`, `number`,
  `query`). Errors via `instance/errors.py` types (ValidationError 400 … WritesPaused 507; API_CONTRACTS.md §0).
- Owner controls today on the console: web switches only (`WEB_SWITCHES = ("enabled","autonomous",
  "pocket_research","browser_rendering","pocket_recent")`, server.py:322), autonomy enable/disable, cancel/resume,
  knowledge review, monitors, graph learn/evaluate/promote/reject, checkpoints create/verify/prune/rebuild, forget.
  **No `InstanceConfig` setting is changed from the console** (`store.set_config` is called only from CLI modules:
  background.py:275, instance/cli.py:244). `quiet` is explicitly CLI-only by ADR-050 and test (:613). An MCS
  "suspend background learning" button on the console would therefore be a new owner-control path needing an ADR;
  the minimal honest route is to show `nsf quiet on` / an MCS CLI command, or extend `WEB_SWITCHES`-style
  validation for an MCS-only switch.
- The artifact upload routes (`artifacts/uploads*`, server.py:751-754, the cancel route added in `2841c6c`) and
  `console/artifacts.py` were edited by the files round, which is merged at `3beb6b7`; an MCS view builds on that tree.

#### 9.6.3 Pocket — read-only summaries and family scoping

- `pocket/server.py`: route sets `ROUTES` (pairing/field data, :64), `RESEARCH` (exist only with `--instance-db`
  and `pocket_research` on; includes `self_status`, :66-69), `PUSH`; bodies ≤ 512 B (1 KiB research submit);
  replies of research routes signed by the Spark key (research_routes.py:16-20).
- What Pocket can show today: its family's tasks (`research_list/get/evidence`), `self_status` =
  `self_description.build(scope="family", family=digest)` (pocket/server.py:650-661; UI research-ui.mjs:808), Presence
  family-scoped (`derive(family=...)`). Family scope (self_description.py:32-36; COGNITIVE_STATE_MAPPING.md §Family
  scope): own tasks, global conditions (writes, memory level, quiet, a generic gate reason
  `FAMILY_GATE_REASON` :361 — never the audio state), capabilities, recent research it may see; **never the owner's
  questions, decisions, beliefs or tools**, never predicting/simulating/analyzing rows. The owner's own phone is a
  family too: Pocket has no owner scope. Precedent for widening: the owner switch `pocket_recent` (default False,
  webcortex/config.py:241) shows the owner's recent research on Pocket.
- Tests: `tests/test_self_description_surfaces.py::test_pocket_self_status_is_signed_family_scoped_and_hidden_while_research_is_off` (:128),
  `tests/presence/test_routes.py::test_pocket_presence_is_family_scoped` (:206),
  `tests/presence/test_aggregator.py::test_family_scope_sees_only_its_own_tasks` (:129).
- For MCS: a Pocket summary of deficiencies/experiments is owner data; it can enter Pocket only (a) as global
  condition-like counts with no content (what Presence already does for writes/memory), or (b) behind a new owner
  switch modelled on `pocket_recent`, default off, carried in the family-scope builder. Pocket never sets settings
  (`"set_config" not in pocket` asserted, test_background.py:625-626).

#### 9.6.4 Presence — activity vocabulary, emission, how to add an activity truthfully

- Vocabulary (aggregator.py:35-37; mirrored in `presence/web/contracts.mjs:7-9`): idle, listening, interpreting,
  reasoning, planning, searching, reading, analyzing, verifying, comparing, learning, consolidating, predicting,
  simulating, executing, generating, responding, waiting, recovering, resting (20). SECONDARY (:38-39), CONDITIONS
  (:40-41), INTERACTIONS (:42-43), RANK (:45).
- **All 20 are emitted by some runtime source** (none is declared-only): research task stages (searching, planning,
  reading, verifying, comparing, consolidating, reasoning, generating — `_running` :97-123); `waiting` (queued,
  cancel requested, owner question, failed task); `recovering` = a running task whose lease expired ("it resumes from
  its checkpoint", :413-418); `responding` (finished task ≤ 8 s); `learning` = a monitor finding (:447-449);
  `predicting` = a prediction recorded ≤ 8 s (:452-455); `simulating` = an imagined record written ≤ 8 s (:456-459);
  `analyzing` = an unexpired `graph_leases` row (:460-465); `listening` (voice, :550); `interpreting`/`executing`/
  `generating` from `presence.activity.track` entries (voice/hub.py:869, inference/tools.py:77,
  inference/gateway.py:562, presence/scene_spec.py:180, console/artifacts.py:615, :743); idle/resting (:569, :597).
- Cross-process in-flight: `activity.track(..., publish=<db path>)` writes `<db>.resources/inflight-<pid>.json`,
  validated by owner uid, pid and process start time, ranked at most `tool` (activity.py:9-21, :44).
- **"evaluation" and "rehearsal" do not exist**; "consolidating" and "recovering" exist with fixed meanings
  (a research task's consolidation stage; a research task whose worker died). Reusing them for MCS would change what
  the owner reads unless `subsystem` and `detail` distinguish them (the candidate carries `subsystem`, e.g.
  `imagination`, `graphs`).
- Adding an activity truthfully requires, in one change: (1) a runtime source — a persisted row the aggregator can
  read (the ADR-053 rule "real rows only", aggregator.py:450-451; e.g. an MCS job row with a lease, like
  `graph_leases` → analyzing) or a `activity.track(...)` block around the actual work; (2) the word in
  `aggregator.ACTIVITIES` and `contracts.mjs ACTIVITIES`; (3) `interpreter.mjs ACTIVITY_CONCEPT` and `ACTIVITY_TEXT`
  (:12-26); (4) a composition for its concept — `tests/presence/client_check.mjs:44` asserts every activity has a
  non-fallback composition; existing concepts include `experiment`, `growth`, `construction`, `evaluating evidence`,
  `recovering` (interpreter.mjs:13-17); (5) a row in `docs/presence/COGNITIVE_STATE_MAPPING.md`; (6) family-scope
  exclusion if it is owner data. No Python test comparing `aggregator.ACTIVITIES` with `contracts.mjs` was found by
  grep (parity is by convention + the JS check) — unverified whether one exists elsewhere.
- Compositions: 23 canonical Tier-A compositions = 6 entity states + 12 doodles + 5 system compositions (asking,
  error, waiting, recovering, disconnected) (canonical.mjs:1-3; README clip commit dd6e981).
- Owner rules (memory files): the entity is the hero of every interaction view, honest (state only from real system
  state, no faces/emotions/invented activity); a compact header indicator is fine on secondary views (an MCS view is
  secondary). UI grayscale, ui.css tokens only, no literal colours, no green; hue only for warn/danger and the
  entity's own flairs. Directive §16 adds: no brain animation, intelligence score, conscious state or milestone
  unsupported by telemetry.

#### 9.6.5 Voice

`voice/commands.py`: intent `self_status` ("what are you doing", "status report", :23-28) → `bridge._self_status`
reads `self_description.short` of the owner or family scope, labelled "NeuroSciFi status from its own records (no
model involved)" (bridge.py:455-468); the ambiguous phrases need `status_questions` (default False, voice/config.py:41).
Voice commands that change state: autonomy enable/disable, the voice reply mode, forget conversation/last research, remember (commands.py:5-21); none changes InstanceConfig. Consent is per device
(`record_consent`, voice/config.py:190-201); audio refused without consent (`tests/voice/test_hub_transcripts.py::
test_audio_refused_without_consent_lease_or_in_text_mode` :99). MCS status by voice = extend `short()` honestly.

#### 9.6.6 MCP and signed nodes

- `webcortex/mcp.py` (stdio JSON-RPC, :1-27): tools `web_search, web_research, web_task, web_evidence,
  web_knowledge, self_status` (agent scope, readOnlyHint). **The tool set is frozen by a test**:
  `test_no_other_surface_can_change_quiet` asserts `names == {six names}` and no name containing config, forget,
  quiet, autonomy, monitor (tests/webcortex/test_background.py:613-623). A new MCS tool requires changing that test
  (an owner decision); the cheaper path is a new section in the agent-scope self-description (untrusted envelopes
  for web-derived strings, no paths; self_description.py:38-41).
- `webcortex/nodes.py` + `signing.py`: nodes are Pocket devices the owner enrolled by attested challenge and
  fingerprint approval (nodes.py:4-16); canonical signed strings NSF-ENROL-1 / NSF-REQ-2 / NSF-RES-1 (signing.py:3-11);
  Ed25519 or P-256; nonce replay window carried through restore (checkpoints.py:13-14). Nodes submit/continue/own
  research sessions and read results; **the Spark stays the only executor** (nodes.py:17-19, ADR-031). MCS on nodes:
  read-only signed summaries at most; no experiment executes on a node. Tests: `tests/test_pocket_signing.py::
  test_pairing_pins_the_spark_key_and_every_research_reply_is_signed` (:45), `tests/test_pocket_voice_nodes.py::
  test_a_signed_node_changes_research_only_with_its_signed_controls` (:81).

#### 9.6.7 CLI registration

`src/neuroscifi/cli.py`: `COMMAND_MODULES` list (:7-25); each module defines `register(sub)` (:32-39); a module whose
own import fails with ModuleNotFoundError is skipped (:35-38) — so an optional package can add commands without
breaking `nsf`. Conventions (API_CONTRACTS.md §0): `store.add_db_argument(p)`, handler `run(fn)`/`with_db`
wrapping `fn(db, args, now)`, JSON on stdout via `instance.cli.emit`; errors as instance error types. Precedent for a
read-only family: `resources/cli.py:68-115` registers `resources`, `internal-state`, `readiness` from one module.
`nsf mcs status|...` would be `neuroscifi.mcs.cli` appended to `COMMAND_MODULES`.

#### 9.6.8 Telemetry an honest MCS view could show today without inventing anything

Resource level and reasons; audio/gate decision and reason; model slots cap/in-use; idle events; vLLM queue/KV/
first-token means (loopback only); inference ledger per purpose (calls, tokens, latency, priority, cached tokens) —
the only existing measure of "dependency on model inference" over time; write regulation and storage reserve;
internal-state history (6 h, numbers); shadow report (if the owner enabled shadow); readiness of each outcome learner
(counts vs minimum, earliest date); improvement-ledger rows (adopted/reverted changes, with evidence run ids);
`web_metrics` kind `procedural` snapshots and kind `adaptation` guard decisions (CONTINUAL_LEARNING.md:10-12, :36);
reflection reports (`web_reflections`, schema.py:801-806); autonomy budgets and decisions; broadcast decisions;
answer monitoring (self-description `uncertain`); quiet state and what it holds (`background.status`). None of these
is a competence score; any composite would be new and must be labelled as such.

### 9.7 Acceleration

- Core dependencies: `numpy==2.3.5`, `zstandard`, `segno` only (pyproject.toml:13). Extras: `research` (scipy),
  **`gpu` = `cupy-cuda13x[ctk]==14.2.0`** (:17), web, crypto, dev.
- **The only CuPy path in `src`** is `neuroscifi/lab/profile_device.py` (`nsf lab profile_device --device cuda`): a
  256-wide float32 tanh recurrent rollout, 12 steps, batches 1/8/64, checked against NumPy (rtol 3e-4, atol 3e-5).
  Measured (docs/quality/VERIFICATION_REPORT.md:141-142): CPU aarch64 batch-1 p50 0.042 ms, batch-64 p50 1.05 ms;
  GB10 CUDA batch-1 p50 0.196 ms, batch-64 0.218 ms, max error 1.0e-6 — **CPU wins at batch 1, GPU at batch 64**.
  No product code path uses CuPy, torch, numba or jax (grep). NumPy is used in instance (7 modules), artifacts
  (~34), lab (9), acceptance, causal.py, graph_store.py, archive.py. Label: CuPy **IEL** (a probe, not a product path).
- GPU use outside the model servers: none. GPU is used by vLLM (Qwen3-30B-A3B FP8, 43.1–44.1 GiB), the ASR vLLM
  (Whisper, 4.06 GiB), Kokoro TTS (1.47 GiB), and the memory server (4.26–4.47 GiB for both models, one process)
  (RESOURCE_SCHEDULING.md §4; PERFORMANCE.md:514). ADR-082: the full stack holds about 54 GiB (44.1 + 4.4 + 4.1 + 1.5).
- Unified memory facts that bind MCS: 121.9 GiB shared CPU/GPU; GPU memory not reported by nvidia-smi; inside the
  vLLM container `torch.cuda.mem_get_info()` reported 3.2 GiB free of 121.9 because page cache counts as used — "a
  new GPU service must size itself with fixed numbers … not with a fraction of free memory" (NVIDIA_ASSESSMENT.md:17-18);
  vLLM takes `NSF_VLLM_GPU_UTIL=0.45` with a FIXED 13 GiB KV cache because utilisation accounting was unreliable
  (a warm restart held 76 GiB instead of 55; vllm.env:16-20). MemAvailable observed: 41.9 GiB (2026-11-21, 12 other
  containers), ~30 GiB (2026-11-24, PERFORMANCE.md:8), 43 GiB today. Voice and research already contend on the GPU
  (decode −38 %, speech latency ×2). Any MCS GPU allocation is taken from the same pool that decides `critical`
  (7.3 GiB) and would compete with voice; the existing mitigations (audio gate, priority scheduling, slots) govern
  model calls, not arbitrary CUDA kernels.
- "Core installation without GPU": `nsf setup --core` — any Linux host with Python 3.12, no GPU, no Docker; the
  individual, console, Pocket and text research, each service with its labelled fallback (README:34, :141, :441).
  Tests: `tests/test_stack_review_fixes.py::test_a_core_install_is_kept_and_one_service_can_be_added_to_it` (:306),
  `tests/test_deploy_units.py::test_core_installs_what_a_plain_run_installed_before_the_full_stack_became_the_default`
  (:410). There is no "CPU-only suite" marker separate from the normal suite (the normal suite is CPU-only by design
  except `--device cuda` probes and live markers) — unverified beyond docs/operations/TESTING.md:43.

### 9.8 Governance and security invariants a new subsystem must keep

| Invariant | Enforced at | Tested by |
|---|---|---|
| Instance settings change only through `store.set_config` with a validator per name (`_SETTABLE` store.py:374), fixed birth settings refused, every real change a `deletion_log` row `{from,to,state_version}` | store.py:622-676 | test_background.py:594 (quiet log); tests/instance |
| Owner-only settings: no console/Pocket/voice/MCP route sets InstanceConfig; quiet CLI-only | absence of calls (grep: only CLI modules call `store.set_config`); `WEB_SWITCHES` limited | `test_no_other_surface_can_change_quiet` (:613) — covers quiet, MCP tool names, Pocket `set_config`; **no general test that the console never sets InstanceConfig** (gap) |
| Damaged settings fail safe: quiet → true; consolidation/graph migration → false; damaged fixed setting pauses writes | `InstanceConfig.from_json` store.py:154-170; `write_allowed` :800-802 | `test_a_damaged_quiet_value_holds_background_work` (:627) |
| Settings a restore keeps from the live file | `checkpoints.CARRIED_SETTINGS` (:214-218) | `test_a_restore_carries_the_owners_quiet` (:636) |
| Nothing imagined/made/model-written is evidence | provenance.py:21-25, schema refusals; made artifacts `MADE_NOT_EVIDENCE` (provenance.py:43-51) | tests/instance/test_imagined.py::test_the_vocabulary_has_five_kinds_and_quarantines_three (:41); test_artifact_store::test_the_provenance_vocabulary_names_both_artifact_classes (:296) |
| No autonomous model weight change; any weight change needs owner auth + isolated eval + rollback, and even then nothing executes ("implemented: false") | `webcortex/evolution.py:model_adaptation_guard` (:1264-1294); CONTINUAL_LEARNING.md §4 | tests/webcortex/test_evolution.py:331-340 `test_model_adaptation_needs_authorisation_isolated_evaluation_and_rollback` |
| Levels 4 (weights) and 5 (architecture) never recorded as adopted in the improvement ledger | strategies.py:36-38 | (by construction; level CHECK 1-3, schema.py:812) |
| Improvement ledger append-only, no free text | triggers schema.py:149-150, :820-822 | ADR-055 tests (section 2.11) |
| Learned form preferences cannot remove a form or override the owner | artifacts/learn.py:23-29; default `form_learning="off"` | tests/artifacts (Appendix A) |
| Signals for learning come from outside the system only (owner reaction, independent check); planner scores never a reward; strategy reward = external outcome only | learn.py:10-12; strategies.py:4-8 | ADR-055/078 tests |
| Signed node communication; Spark-signed replies; nonce replay window | signing.py, nodes.py, research_routes.py:16-20 | test_pocket_signing.py:45, test_pocket_outbox.py:178 |
| Family scope | aggregator `family=`, self_description scope family | section 9.6.3 tests |
| Console: loopback, token, Host/Origin, CSP, body limits, no logs | console/server.py | section 9.6.2 tests |
| Capture consent: microphone only after consent + explicit mic-on (`Permissions-Policy microphone=(self)`, server.py:63-64); per-device voice consent; no background capture code | voice/config.py:190; hub | test_hub_transcripts.py:99, :134; e2e test_t4_ux.py:135 |
| Remote inference: loopback by default; remote needs `remote_allowed`, privacy screen, https | inference/config.py:1-9; gateway `guard`/`screen` | tests/inference/test_inference_remote_live.py:248 |
| Telemetry files hold numbers and fixed words only; not in checkpoints; not reached by forget (ledger, internal-state, shadow, idle events) | ledger.py:1-6; internal_state.py:21-24; shadow.py:54-58 | test_internal_state.py:70 `..._only_numbers` |
| Background work is registered and quiet-governed | background.py; two scanners | section 6.3 |
| Only the owner's work is never held; quiet sits above autonomy/monitors/timers without changing their stored values | background.py:21-27 | test_background.py:667 |

Directive §2/§20 additions that are not yet enforced anywhere in code: "a learning mechanism cannot change its
evaluator, permissions, sentinel thresholds" — today true by absence (no learning mechanism has write access to
settings; `set_config` is CLI-only) but not by a test that scans for it. MCS should add such a test (e.g. no
`neuroscifi.mcs` module calls `store.set_config`, `state.set_config`, `background.*` mutators, or writes
`improvement_ledger` with `decided_by='owner'`).

## 10. The measured record that bounds MCS

Every figure carries its source (abbreviations at the top). Legend for "data": dev = development split; HO =
held-out split; WH = withheld (sealed, looked at once under a committed rule); sim = simulation with declared
constants. Defaults were read from `webcortex/config.py` (WebConfig, line given as l.N) and `instance/store.py`
(InstanceConfig); none of these lines moved between `e4d17af` and `3beb6b7`.

### 10.1 Integrated recursive learning against the baseline

| What was tested | Data | Groups | Numbers | Verdict as worded | Default | Source |
|---|---|---|---|---|---|---|
| Integration loop: every link between instinct, imagination, workspace, monitoring, knowledge evolution on | HO 2 worlds × 4 seeds (`integrated_splits.py`, seeds 601-604; dev 61-63) | baseline vs integrated, paired, decoupled random streams | correctness 0.718 → 0.726; paired +0.008 (sd 0.015; 6 higher, 2 lower), all of it the idle re-check's; baseline per-world sd 0.047 / 0.071; dev 0.789 → 0.797; wall 0.318 → 0.551 s (+73 %) | "**The integrated loop shows no gain beyond the baseline's spread on held-out.** … The integrated configuration is not recommended." Most links "not exercised by this world" | links off (`salience_attention` False l.249; `idle_recheck` False l.205); `arbitration_record` True l.250 (record only) | W2 l.14-21, §3.1 l.113-131; `ev/genesis_integration.json`; ADR-056 |
| Scenario records (imagined futures) in the loop | HO / dev | integrated, alone, vs "three equal futures" Brier 0.667 | HO 0.689 integrated (per seed 0.574-0.824), 0.681 alone; dev 0.630 / 0.640 | "**not better than equal futures**" | `imagine_scenarios` False (store.py l.127) | W2 l.118-119; FE §2 l.225 |
| First arbitration record (product defect) | both | — | every arbitration first recorded was false (14 HO, 11 dev per world); re-measured 0 | "**the arbitration record recorded conflicts that did not happen**" (fixed, lane Y) | record on | W2 l.133-136 |
| The unchanged loop on WH learning-cycle worlds (Wave 3 step 0) | WH 3 worlds × 4 seeds (`cycles_withheld.py`, seeds 7341-7344), ledger line 4, `d0b6b02` | no loop / baseline / refs | `correct` no loop 0.423 / 0.311 / 0.311; baseline 0.465 ± 0.064 / 0.286 ± 0.039 / 0.323 ± 0.035; paired +0.042 (4/4) / −0.025 (1/4) / +0.012 (3/4); never refreshed 0.455 / 0.385 / 0.395; blind round-robin 0.636 / 0.541 / 0.537; oracle 0.797 / 0.809 / 0.820 | "The loop does not reliably beat no loop on unseen worlds, and it sits 0.17 to 0.26 below the blind round-robin of the same allowance." | — | W3 l.95-104; CB l.523-547 |
| Same WH worlds: safety counts | as above | baseline | own-output versions admitted 4 / 6 / 6; wrong-story versions 2 / 17 / 12; one-origin confidence rises 0 / 0 / 1; retention lost / regressed 0/1 (base 16), 0/3 (9), 0/3 (15) | "On the 120 held-out runs before, each of these counts was 0. This is Wave 3's most important finding." | — | W3 l.86-93 |
| Wave 3 final look, 12 configurations (ledger 5, `0bdc41a`) | WH same worlds | each vs its reference (`cycles.LOOK_PAIRS`) | shipped = step 0 (5,217 figures, 102 differ, all DB file sizes); best configuration 0.482 / 0.328 / 0.375 vs blind 0.636 / 0.541 / 0.537 | "Every configuration stays far below a blind round-robin with the same allowance" | — | W3 l.776-867 |
| Wave 4 look 2 (ledger 10, `e812a8e`), repeatable code | WH same worlds | `idle-first` − `baseline`; `shipped+idle` − `shipped` | +0.013 / +0.042 / +0.052 (sd 0.064 / 0.039 / 0.035: within / beyond by 0.003 / beyond by 0.017); `shipped+idle` +0.006 / +0.035 / +0.024 (within all); `idle-first` 0.478 / 0.328 / 0.3755 | "**reproduced on a repeatable run; beyond the spread by 0.003 in W2 and 0.017 in W3 on four seeds; a small margin in W2; it cannot be promoted and remains below the blind schedule**" | idle-first is not a setting default; `allowance_division` "race" (l.310) | W4 l.745-781; FE l.134-139 |

Disagreement carried (W3 vs W4 on idle-first W2/W3): W3 l.849-851 (Wave 4 lane A correction) "W2 … not
established … W3 … likely stands"; FE l.127-133 first said "holds for W3", corrected; W4 l.56-60 "in one at most,
W3, unverified"; all superseded by the Wave 4 look (W4 l.778-780), sentences kept with dated corrections.

### 10.2 Knowledge deterioration over repeated learning cycles (Wave 2 lane F)

Harness `scripts/bench_learning_cycles.py`, worlds `cycles_splits.py` (dev seeds 41-43, 12 cycles; HO 141-144, 14
cycles), timer pass only (the worker's idle investigation not run) (RKA §2 l.111-123).

| Measure (HO) | ho-sparse | ho-busy | Source |
|---|---|---|---|
| truth changes per cycle vs budget | 1.75 vs 2 tasks | 3.30 vs 3 tasks | RKA l.188 |
| subjects owner's research never covers | 14 % (coverage 0.861) | 17 % (0.831) | RKA l.189 |
| `correct` no loop / baseline loop / idle re-check / all six | 0.574 ± 0.100 / **0.631 ± 0.105** / 0.611 ± 0.087 / 0.625 ± 0.073 | 0.497 ± 0.082 / **0.571 ± 0.057** / 0.567 ± 0.088 / 0.580 ± 0.083 | RKA l.152, 163 |
| `correct` cycle 0 → 14, baseline | 0.875 → 0.438 | 0.854 → 0.463 | RKA l.216 |
| no loop cycle 14 | 0.375 | 0.331 | RKA l.215 |
| refs (mean over cycles): snapshot / blind RR majority / blind RR perfect / oracle | 0.670 / 0.786 / 0.801 / 0.957 | 0.574 / 0.708 / 0.754 / 0.928 | RKA l.190-193 |
| share of blind schedule's gain recovered by the loop | 0.49 (≈0.57 coverage-adjusted) | 0.55 (≈0.66) | RKA l.199-202 |
| 60-cycle dev runs (1 seed per world) | `correct` 0.26 with loop, 0.18 without | 0.12 / 0.09 | RKA l.223-225 |
| error episodes still open at cycle 14 | 13.0 of 16.0 | 14.25 of 23.0 | RKA l.157, 168 |
| changes caught | 18 of 98 | 56 of 185 | RKA l.155, 166 |

Verdicts (rule `cycles.verdicts`, committed `fd70c27` before HO; RKA §4 l.235-266): `idle_recheck` "**no evidence of a
gain**" (it changed what the loop did every cycle); `hypothesis_fields`, `premise_recheck`, `hypothesis_abandon`,
`reflection`: "**not exercised by this world**"; `strategy_selection`: "**cannot affect this metric by
construction**". Resolution: "With 4 seeds a gain below that [0.105 / 0.057] cannot pass it; 'no evidence' does not
exclude a gain of that size"; paired noise 0.026 / 0.033 (`verdict_resolution`) (RKA l.262-266). Dev gain of the
idle re-check (+0.022, 3 of 3 seeds) "did not transfer to held-out" (RKA l.259-260).

Diagnosis (dev; RKA §5 l.277-296): of 79 due refreshes 19 superseded, **20 ended contested**, 23 held, 17 confirmed;
"A refresh that finds the newer version beside one lagging outlet does not revise … asks the owner (ADR-026,
ADR-038) … With an owner who does not answer, the stale item stays" — the simulated owner never answers
contradictions (RKA l.139-140). Lane R decomposition of the gap to blind RR (dev, pooled "not a claim"): uncovered
64 %, found-not-revised 20 %, not looked 22 %, unreadable 6 %, minus 13 % ahead (W3 §3.3 l.206-211). Wave 4: "Coverage
is limited by the allowance … and, once divided, by the candidates" (RKA §11 l.410-413).

Retention (the only retention metric; RKA §6 l.300-307): "Nothing learned and still true is lost" — 0 lost, 0
regressed over 120 HO runs; base 22 subject-runs (ho-sparse) and 14 (ho-busy) per configuration; "the base is
small … this bounds what 'nothing lost' can show". **On WH it fails**: regressed 1 / 3 / 3 (W3 l.91). RKA §10
l.371-372: "§6's 'nothing self-generated admitted' holds on the split worlds only."

### 10.3 Copies, rewordings and own output counted as independent support; the cost of each provenance rule

Metric definitions (CB l.610-621, fixed before any rule): `wrongly_admitted` = rows whose value has fewer than 2
independent first-hand roots; `suppressed` of `eligible` = well-supported true values not held ("lost true
support"); `own_admitted`; grouping precision/recall of "same source".

**A. The unchanged system (Wave 4 step 0).** HO 3 worlds × 4 seeds (864 looks; `sources_splits_heldout.py`, seeds
8401-8404): shipped 127 wrongly admitted (40 false), 4 own answers, 142 of 612 suppressed, precision 0.81 recall
0.20; `correct` 0.601 / 0.627 / 0.656 vs oracle 0.713 / 0.718 / 0.709 (W4 l.139-147). Every wrongly admitted row from
four shapes: credited copies 61, uncredited copies 36, copies with extra contributor 26, echoes 4; shipped grouping
joins 6 % of truly same-source credited-copy pairs; 53 false pairs among honest outlets (W4 l.148-152). WH (ledger 8,
`d10927f`): 110 (26 false) / 2 / 129 of 356; precision 0.75 / 0.84, recall 0.19 / 0.25; `correct` 0.535 ± 0.042,
0.489 ± 0.062 vs oracle 0.610 / 0.657 (W4 l.154-159).

**B. Each rule, both directions** (HO pooled unless said; "pooled, not a claim"):

| Rule (wave; ADR) | False support removed | True support lost (cost) | Other costs | Verdict as worded | Default | Source |
|---|---|---|---|---|---|---|
| `attribution_independence` (W3; ADR-061) | lane S worlds: syndicated-only 1.50/2.25/1.00 → 0 per run; source worlds HO 127 → 118 | source worlds HO suppressed 142 → **153**; staged 30 % honest credits: honest outlets merged 11.75/5.0/10.75 → 65.25/52.0/61.0 per run, `correct` −0.117 / −0.067 / −0.133 (beyond every spread); after fix lane −0.081 / −0.041 / −0.081; dev sd-wrong-newer −0.114 vs spread 0.066 | 19 of 27 common credit phrasings missed; one sentence crediting two honest outlets merges them (security H1) | "**unsafe**" under own pre-registered rule; WH look: "**not exercised by these worlds; 'not supported'; it stays OFF**" | False (l.261) | W3 §3.1 l.148-163, look l.821-823; W2 table; BR l.464, l.489 |
| `echo_recognition` (W3; ADR-061) | WH cycles: own-output versions 16 → 0, wrongly admitted content 48 → 38; WH sources: own 2 → 0, wrongly admitted 110 → 107 | WH cycles: wrong-story versions **31 → 37**; source HO suppressed 142 → 145, **13 honest pages set aside of 2,670**; WH sources 14 honest pages | phrase list added after HO runs (S-2); echoes crediting no model pass at 67-100 %; scan held write lock 9.8 s for one claim at 10,000 tasks (M4); "the AI Act" reads as model text (M5) | WH cycles: "**supported on unseen worlds; it stays OFF**"; HO: "unsafe" (S-1); WH sources "effective" | False (l.262) | W3 l.813-820, l.126; W4 l.711-720, l.865; BR l.490 |
| `supersession` K=2 (W3; ADR-061) | WH: paired +0.011 / +0.042 / +0.007 (every seed), beyond spread in W2 only | 3 false replacements of 54 by the rule; all 5 false replacements in its runs still wrong at run end (3, 9, 15, 3, 17 cycles, lower bounds); wrong-story versions 31 → 41; lost/regressed 7 → 9; HO: 3 of 23 false, wrong 8 and ≥10 cycles | changes the rule that contradictions are asked, never decided | HO "gain below the spread in every world"; WH "**it stays OFF**"; FE §5 "not recommended on this evidence" | "ask" (l.269) | W3 §3.2 l.187-201, l.827-833; FE l.292 |
| `origin_grouping` "one_way" (W3 fix3; ADR-063) | closes N1 (a page naming two honest outlets as origins joins them) on staged pages | as first shipped, copies naming several origins counted as 2-3 sources (review3c F1) | no benchmark world holds a page naming several origins | "**neither direction is measured**"; source worlds: "identical: not exercised" | "transitive" (l.278) | W3 l.128, l.404-416; W4 l.144; ADR-063 |
| `source_derivation` (W4; ADR-066) | HO wrongly admitted 127 → 99 (31 false); dev 64 → 55 | HO suppressed 142 → **207 of 612**; `verified_credit` 4 → 42 of 55; round-ups 5 → 22 of 53; `correct` −0.064 / −0.054 / −0.101 (seeds worse 4/3/4); dev −0.083 / −0.093 | only signal = the generator's naming convention (31 of 34 cast names, 10 of 10 outlets equal host label); one claim-bearing page every honest outlet links still merges them | "**trade**" on both splits (`sources.verdict_derivation`); record: "**not supported; do not turn on**"; not looked at on WH ("worlds kept fresh for a rule worth judging") | False (l.300) | W4 §1.1 l.193-223, l.658-660 |
| `own_text_provenance` (W4; ADR-067) | HO own answers 4 → 1, echo pages of unsourced answers 30 of 31 set aside; WH own 2 → 1, wrongly admitted 110 → 108 | HO suppressed 142 → **145**; honest pages set aside **14 of 2,670** (each repeats a value first stated wrong, later true); WH 14 honest pages; S1 "at zero margin" in src-ho-mixed | normaliser undoes exactly the generator's reformats; every world page dated → false rejection of undated honest pages **not measured**; 9 of 18 further owner phrasings (mentions/denials) still recorded | "**effective**" (both splits; WH) — "rests on a base of TWO events … The hole itself is untouched by either … The new rule is not shown to be better than the older one. Both stay off." | False (l.289) | W4 §1.2 l.251-298, l.711-743 |
| `wave4:both` | HO 96 (29) wrongly admitted, 1 own | 209 of 612 suppressed; honest 16; `correct` −0.067 / −0.056 / −0.101 | no verdict rule pre-registered | "**nothing is claimed for it**"; inherits "do not turn on" | both off | W4 §1.3 l.302-312 |
| Wave 3 phrase rules on Wave 4's lane-S cycle worlds | derivation rule: syndicated-only 6 / 9 / 4 → 0 | `correct` −0.039 / −0.019 / −0.073; regressed s-echo 2 → 3 | own-text barely acts (own values only in imagined store) | — | — | RKA §11 l.415-421 |
| Caution "Only one source says this." / `caution_detail` (W4; ADR-065) | dev: 3 of 3 wrong answers carried the one-source trigger | HO not exercised (0 wrong); copy trigger on truly independent pages in 79 of 264 cases; own-answer flag without echo page 7 of 22 | display only | other two triggers "mislead about three times in ten" | caution shown; `caution_detail` False (l.317) | W4 §1.5 l.393-405 |

References bounding the trade (HO, from the graph alone): oracle 0 / 0 / 4; `todays_rule` 232 / 13 / 82;
`every_page` 287 / 14 / 70 (W4 l.145; BR l.495-496). Older open defect N1 "OPEN" at defaults (W3 l.404).
What a sound rule would need (W4 "What stays open" l.818-823): copy lags, an honest outlet's own specifics, errors
copies inherit, links, honest outlets crediting a wrong first reporter, names differing from hosts, undated pages —
"drawn independently of any rule's author (review4 measurement Q2)".

### 10.4 Procedural learning statistics: advisory

| Item | Status | Source |
|---|---|---|
| Research-policy weights per provider (`evolution.update_research_policy`), step ≤ 0.1, bounds [0.5, 1.5], ≥ 5 sources, logged, revertible | "The weights are **advisory** in this release. **Nothing reads them** to reorder or skip a provider automatically, and connecting them to provider selection is a separate owner decision … for no other use." Updated only by `nsf knowledge learning --update` | CL §2 l.33-39; ADR-046 l.1486 |
| Mode outcome counts (`state.record_mode_outcome`) | "statistics that are not fed back into a policy" | CL §3 l.48 |
| Review that closed the forecast loop (ADR-046) | "left it as it is, because no document defines what a reader of the weights would do" | CL l.39; ADR-046 l.1569-1570 |
| Strategy selection (Thompson over research modes) | lane K world: 0.395 vs 0.265 verified per investigation (decoupled 0.348 vs 0.268); "cannot pass its gate (no withheld world for it)"; learning cycles: "cannot affect this metric by construction" | BR §6.2 l.353-357; RKA l.256 |
| Audit classification | "Research-policy weights … read by nothing ('Advisory only')" → PD | `docs/genesis/COGNITIVE_ARCHITECTURE_AUDIT.md` l.244; GAP row 9 |
| Model adaptation (weights) | "**Never** automatic. Not implemented in this package"; `model_adaptation_guard` refuses without owner authorisation, isolated evaluation plan and rollback; autonomous origin always refused; a permitted request "is still not executed" | CL §4 l.50-58 |

### 10.5 Predictive regulation and its shadow

| What | Data | Numbers | Verdict | Default | Source |
|---|---|---|---|---|---|
| Forecast-based holds of new background work, simulated plant (constants declared, not measured on host) | HO split / wide 12 seeds 5001-5012 / WH 3 seeds | memory breaches avoided 0 → 0.796 / 0.802 ± 0.071 (12 of 12) / 0 → 0.83 (sd 0.29); **cost** work given up 0.044 → 0.106 (wide worse 12 of 12; WH 0.049 → 0.130), false alarms 0.009 → 0.043 (WH 0 → 0.013) | "measured gain **in a simulation only** (mechanism off)"; ablation: without the per-task memory reserve avoided falls to 0.000; the trend "avoids no further breaches and accounts for all the added false alarms" | `predictive_regulation` False (store.py l.115) | BR §1.1 l.79-91; W1 §4.1 l.104-118, §8 l.412-416 |
| Shadow mode (ADR-058): verdicts recorded, gate decides as off | 48 staged runs | 0 decisions changed; forecast would have held 279 (dev) / 508 (HO) ticks; 73 % of shadow hits fell where the gate already refused; mean lead = 180 s horizon cap; after fix lane: dev **62 added hits vs 60 added false alarms; HO 78 vs 198** | "The host report will look good by construction" (before fix); no withheld look ("it changes no decision (48 of 48 runs)") | "shadow" is the owner's opt-in | W3 §3.6 l.265-275, l.462-463; BR l.469 |
| A week of shadow on the host | — | **not run** ("the owner's to run") | — | — | W3 l.895; FE §5 l.299; FE §6 rank 4 |

### 10.6 Prioritisation and curiosity against equal-budget schedules

| Mechanism | Data | Numbers vs reference | Verdict as worded | Default | Source |
|---|---|---|---|---|---|
| Curiosity learning progress, timer path | HO wide 12 seeds; WH | 0.139 → **0.126** bits/budget (5 better, 1 worse, 6 equal); WH noise share 0.857 → 0.857, bits −0.080 (sd 0.235) → 0.056 "inside the spread" | "**did not transfer**"; ships off ("the rule was that neither path may lose") | False (l.186) | BR §1.2 l.100, §7 l.376; W1 l.132-134, l.442-445 |
| idle path | HO wide | 0.094 → 0.144 (11 of 12) | (off because timer path loses) | same | BR l.101 |
| `information-v1` executive rule | HO; WH core | 0.092 → 0.105; WH 0.043 → 0.043 ("the same choices") | "Its held-out gain … did not transfer"; stays opt-in | `executive_rule` "rules-v1" (store.py l.116) | W1 l.440-441; BR l.102 |
| Salience attention | integrated HO | timer pool never held > 1 subject; on idle path salience never changed the first candidate | "**not exercised**" — "a gain was not ruled out" | False (l.249) | BR l.103-109 |
| Re-check order (14 orders) | HO 5 worlds (lane R `cycles_rate_splits.py` 2701-2704 + lane F) | paired −0.031 to +0.022 vs sd 0.057-0.105; WH −0.015 to +0.008 | "Every one of the 14 order configurations: 'no evidence'"; "**No order of the re-check helps; the default stays.**" | "staleness" (l.213) | W3 §3.3 l.213-227, l.834 |
| Idle investigation vs blind round-robin (lane V) | HO 5 worlds | timer first +0.000 to +0.049 "no evidence"; allowance first +0.012 to +0.086 "revise" (beyond sd only ho-rate-shift +0.086 vs 0.080); gap to blind RR 0.065-0.120 | "**the idle investigator does not close the gap within the same allowance**" | no setting | W3 §3.4 l.236-248 |
| Allowance division (lane A) | HO `cycles_reach_splits.py` 6501-6504 | every candidate −0.024 to +0.026 vs sd 0.034-0.054; all 0.09-0.26 below blind RR (`shipped+idle-first` up to 0.28; product w/o idle up to 0.32) | `reserve-0.25` **harm**, others **unsafe** | "race", 0.25 (l.310-311) | W4 §1.4 l.329-348 |
| Wave 1 web chooser references (baseline) | dev / HO | idle path noise share 0.81 / 0.80 vs random 0.21 / 0.30; oracle 0.263 / 0.146 bits | — | — | CB l.284-285 |

### 10.7 Forecasting and calibration

| What | Data | Numbers | Verdict / status | Default | Source |
|---|---|---|---|---|---|
| ADR-046 recalibration mapping (forecasts "as read" for ranking only) | sim: 11 dev streams (108 settings), 13 HO streams | mean squared distance to truth 0.0436 → **0.0165**; Brier 0.2273 → 0.1999; worst change any stream +0.0011; after a rule reversal, next 50 forecasts **0.095 vs 0.043 stated (worse)** | shipped; "Simulated forecasters only: no individual has settled predictions yet" | `calibrated_forecasts` **True** (l.171); identity below 20 settled of a kind | ADR-046 l.1527-1556; `docs/acceleration/PERFORMANCE.md` §8.4 |
| Change-point split of the calibration window (ADR-048 §4) | sim dev/HO | HO reversals 0.095 → 0.065, 0.045 → 0.043; but one no-change HO stream worse by 0.002021 Brier (> 0.002 allowed), burst streams up to 0.006 | "**Calibration after a change of habits: tried, not shipped**"; `RECALIBRATION_CHANGE_THRESHOLD` stays None | off | ADR-048 l.1737-1747; audit l.194 |
| Claim probability (monitoring) | dev 8 / HO 10 claims | Brier 0.122 → 0.022 HO; **two-line rule on the verdict word 0.0025** | "**The system's own confidence numbers are not better than a two-line rule**, and there is not enough real data to show any confidence number at all"; no fitted map has 30 dev items in 3 blocks | `answer_monitoring` True (record, l.234); no answer confidence shown | FE l.187-188, §2 l.223; W1 §4.5 l.190-207 |
| Selective answering | HO 20 items | no HO wrong answer to catch; on, would withhold 12 of 20 right answers | "no held-out evidence of a gain" | False (l.235) | W1 l.56, 201-203 |
| Brier of held items' stated confidence, learning cycles | HO | baseline 0.186 / 0.208 vs constant 0.199 / 0.219; no loop 0.242 / 0.269 (worse than constant) | "Without the loop the stated confidence is worse than a constant … with it, slightly better" | — | RKA l.158, 169, 179-180 |
| Same, **WH cycle worlds** | WH step 0 | baseline 0.250 (constant 0.248) / 0.323 (0.218) / 0.282 (0.239) | reported, no verdict (worse than the constant reference in all three worlds, by the doc's own numbers) | — | CB l.534 |
| ECE baseline | dev / HO | 0.304 / 0.341 (10 bins) | RA §5: never ECE without Brier/log score | — | CB l.296 |

### 10.8 Other limited or not-shipped Genesis results

| Mechanism | Result | Default | Source |
|---|---|---|---|
| `adaptive_depth` | equal quality, pages 581 → 559, wall time not lower | False (l.237) | W1 l.58 |
| `verification_escalation` | no metric change on the offline benchmark, more pages | False (l.236) | W1 l.57 |
| Efficiency | "No mechanism improved quality per unit of cost" | — | BR §8 l.386 |
| Self-critique marks | precision 0.07 (lane C) | — | ROAD §6 l.143 |
| `broadcast` (selective) | "no benchmark shows that holding a finding back helps" | "off" (store.py l.133) | W1 l.63 |

### 10.9 OMNIMIND: void, not supported, hostile files (full inventory in Appendix A)

The full OMNIMIND inventory (relater, form planner, form learner, hostile, unknown, with every figure and line) is
in Appendix A.1. Summary as worded:

| Mechanism | Data | Numbers | Verdict | Default at `e4d17af` | Source |
|---|---|---|---|---|---|
| Form learner (per-key majority, **simulated** people) | WH 1, 6 people × 10 seeds | late/all 0.713 / 0.656 vs planner alone 0.440 / 0.448; **0.118 below `key_majority`** late (0.831) | "**VOID by the rule (two controls were not run)**"; HO "SUPPORTED" over planner alone but 0.092 below key_majority; "By construction no learner that goes through the frozen planner can clear the margin" | `form_learning` "off" (store.py l.145) | FR 316-327; HO; RKV |
| Form planner | WH 1, 150 cases | good 0.687 vs shape_only 0.480, always-prose 0.440 | "**VOID by the rule**"; HO: beats refs NO, overfit YES (0.850 − 0.659 = 0.190) | owner commands only | FR 287-299; HO |
| Relater (cross) | WH 1: 78; WH 2: 98 | 6 wrong of 78 (0.889 of answered); 47 of 80 decidable (needs 60) | "**not supported**" both looks; three rebuilt comparisons broken (24/27, 30/56, 31/63 wrong) and withdrawn | verdicts shown only, never stored | FR 301-314, 362-367; README l.723 |
| Hostile files | WH 1/2/3 | 3 of 35, 11 of 62, **2 of 72** answered instead of refused | "**Hostile files: NOT supported**"; not diagnosed, "the file stays sealed"; fix needs a fourth set | reading in guarded child process | FR 18-27; OB 951-1003; README l.722, 726 |

Disagreements inside the record (both kept by design): ADR-073 / ADR-078 additions say "supported on unseen
cases" for planner and learner; later corrections in the same ADR, FR 295 and OBF say "VOID" (the corrections govern)
(Appendix A.1.e).

### 10.10 What IS supported on unseen (withheld) cases, with numbers

| Mechanism | WH result | HO for comparison | Default | Caveats as worded | Source |
|---|---|---|---|---|---|
| What-if / forecast answering on learned graphs (`nsf imagine`) | learned graph 0.30 → **0.967** within 0.1 × sd (largest error 0.135); pooled 0.12 → 0.827 | 0.222 → 1.000 ("answer 0" 0.407) | on (commands) | "answer 0" not run on WH, floor unknown; 15 of 25 questions per seed are handed equations, plumbing or declined; tolerance set in the same commit as first results | W1 §8 l.420-436; BR §7 |
| Self-description record | 12 → **15 of 15** | 24 → 29 of 30 | on (display) | two probes are plumbing; HO states printed once in development | W1 l.426-428; BR l.207 |
| Front-door adjustment (causal engine) | 12 of 12 front-door questions exact; every other figure equal to the run without it | 0 → 1.000 (12 of 12) | on in `nsf imagine scm` | two lines of `withheld.py` printed by a lane's grep: "weaker evidence of transfer"; exact arithmetic on a declared graph | W3 l.759-772, l.538-541 |
| Predictive regulation | 0.83 breaches avoided | 0.80 | **off** | simulated plant, declared constants; cost 0.049 → 0.130 work given up | W1 l.437-439 |
| `echo_recognition` | "supported on unseen worlds" (16 → 0 own versions; 48 → 38) | "unsafe" | **off** | wrong-story versions 31 → 37; one look at three worlds; known limits stand | W3 l.813-820 |
| `idle-first` | beyond spread in W2 (by 0.003) and W3 (by 0.017) | "revise" | not a setting | "cannot be promoted and remains below the blind schedule" | W4 l.773-777 |
| OMNIMIND intake / honest / compound / made / transform | 347/358; 52/55; 64/66; 16/16; 11/11, 0 wrong | — | product path | made/transform n small | FR 274-280 |
| OMNIMIND unknown files (third look) | 207 of 207, 0 wrong | — | product path | "third round of fixing against the same families … not evidence about inputs written any other way" | FR 663-668; OB 895-899 |
| D-1 earlier-setup recognition (pre-registered) | recognition 1.00, false offers 0.00, original segment 0.89 (100 + 100 simulated returns) | — | on | simulated acceptance scenario | `docs/quality/VERIFICATION_REPORT.md` §5 (at `e4d17af`); `PREREGISTRATION_D1.md` |

Not supported on WH (Genesis): `information-v1` (0.043 → 0.043), curiosity learning progress (inside spread),
`attribution_independence` ("not exercised"), the loop itself vs no loop (1 of 3 worlds) — above.

### 10.11 The evaluation protocol as practised

#### Splits: how built, where stored, how protected

| Family | Dev | HO | WH (sealed) | Committed alone | Pin / guard | Source |
|---|---|---|---|---|---|---|
| Cognitive benchmark (7 families + withheld transfer family) | `cognition/splits.py` seeds 11-13, 21-23, 31-33, 41-42 | same file, 1011-1013, 1021-1023, 1031-1033, 1041-1042 | `cognition/withheld.py` (seeds 9001-9003 stated in W3 l.369-370) | `01a9a0d` (lane) / `952621e` | SHA-256 in `tests/acceptance/test_cognition_bench.py`; `cognition.WITHHELD_SHA256` checked by `--final` | CB l.10-14; W0 §1 l.13, l.17; `splits.py` l.27-201 |
| Wide seeds (supplementary) | — | 5001-5012 on HO worlds | — | — | "never instead" of split seeds | CB l.48-53 |
| Lane K knowledge | `knowledge_splits.py` 11-13, 21-23 | 101-104, 201-204 | none | — | — | file l.28-66 |
| Integration (lane L) | `integrated_splits.py` 61-63 | 601-604 | none | `72d7a59` before runner | — | W2 l.85-86 |
| Learning cycles (lane F) | `cycles_splits.py` 41-43 | 141-144 | `cycles_withheld.py` 7341-7344 | worlds `22f1add`, harness + verdict `fd70c27` before HO; WH `26409bc`, guard `d0b6b02` | `cycles.WITHHELD_SHA256` + `tests/acceptance/test_learning_cycles_withheld.py` | RKA §2 l.80-98; CB l.474-510 |
| Re-check order (lane R) | `cycles_rate_splits.py` 2601-2603 | 2701-2704 | (uses cycle WH) | — | — | file l.30, 52, 71 |
| Lane S sources-in-cycles | `cycles_splits_s.py` (12 cycles) | (14 cycles) | — | — | HO "seen three times": all lane S HO figures are "development evidence" (S-8) | W3 l.170-171 |
| Allowance (lane A) | `cycles_reach_splits.py` 6401-6403 | 6501-6504 | — | `f802ba4`; verdict rule `ea83927` before HO | — | W4 l.316, 342 |
| Source independence | `sources_splits_dev.py` 8301-8303 (`cda7271`) | `sources_splits_heldout.py` 8401-8404 (`6480b12`) | `sources_withheld.py` 8501-8504 (`5ce7868`) | each alone, in order, before harness `cd99288` and any rule | `sources.WITHHELD_SHA256`, `DEV_SHA256`; `tests/acceptance/test_sources_bench.py` | W4 l.122-125; CB l.585-636 |
| Front-door adversarial seeds | — | — | — | — | `FRONT_DOOR_SEEDS = (7991-7995)` | `adversarial.py` l.949 |
| OMNIMIND | 3100-3599 | 3600-4099 | WH1 9100-9599; WH2 9600-9999; WH3 70000-70499 | lanes ZW/ZW2/ZW3 "without reading product code" | `acceptance/omni/final.py` SHA-256 pins; driver pins `ev/omnimind_driver_pins.json`; reserved-seed test | Appendix A.2.a |

**Storage.** Sealed worlds are Python modules in `src/neuroscifi/acceptance/cognition/` (`withheld.py`,
`cycles_withheld.py`, `sources_withheld.py`) and `src/neuroscifi/acceptance/omni/` (`withheld*_*.py`); their files are
in the tree and in every `git archive` (W4 §3 l.431-432 disclosure). Look outputs go **outside the tree** (`--out`
inside the checkout refused), then are copied into `ev/` as `genesis_*look*.json`, which "name the withheld worlds and,
like every look file, are opened by no lane" (W4 l.692-695; CB l.512-514).

**Who may open.** CB l.481-482: "no lane may read, import, generate or score them (the file's docstring says what is
forbidden), and nothing may be tuned on them." CB l.512-513: "Wave 3 step 0 took the unchanged system's one look.
After that, **only the main session looks, once, at the end** of Wave 3". Step 0's WH baseline file: "only the main
session reads it" (W4 l.155-156; GEN README l.123). Benchmark rule 1: "Never edit `splits.py` or `withheld.py`" (CB
l.63). Indirect import of `withheld.py` via `neuroscifi.acceptance.cognition` is disclosed every wave (W3 l.375-376;
W4 l.422-424). Full-suite runs by lanes deselect the two tests that read the withheld cycle file's bytes (W3
l.388-390).

**Mechanical guard** (CB l.484-510, l.629-636): only `cycles.final()` / `sources.final()` / `cognition --final` load
WH; refused before the ledger line: missing/blank note, dirty or uncommitted tree (a failing/timed-out dirty check
counts as dirty), another tree's source, `--out` inside the checkout or unwritable, unknown configuration/ablation, a
WH or dev-generator file whose bytes do not hash to the pin. The ledger line is appended **before** anything is loaded
or scored, "so a crash still counts as a look" (CB l.489-492; W3 l.549). CB rule 3 l.67-72: the guard is partly
procedural — "a script that imports `withheld.WITHHELD` directly, or a ledger line left uncommitted, bypasses it, and
only this rule and review stop that".

#### The "looked at once" rule; the ledger

- Rule: "Run the withheld family once, at the end, with `--final`. Every such run appends a line to the ledger …
  before it scores anything; commit that line in the same commit as the result, so a second look is visible in the
  history. **Report it whatever it shows.**" (CB l.67-69; ROAD §2 l.42).
- "Nothing is tuned after a look. Whatever a look shows is reported in full." (W3 l.551). "Whatever either look
  shows, no setting changes: every Wave 4 rule stays OFF, and turning one on is the owner's decision." (W4 l.629-630).
  Wave 3: decided before the looks that the source rules and supersession ship OFF; "No look can switch any of them
  on" (W3 l.460-462).
- Ledger `ev/genesis_final_uses.jsonl`, 10 lines (fields read: commit, dirty, at, families, mechanism):

| Line | Commit | Time (UTC) | Family | Mechanism | What |
|---|---|---|---|---|---|
| 1 | `19f80e2` | 2026-11-25 12:23 | withheld | baseline | Wave 0 baseline |
| 2 | `816fa12` | 2026-11-25 23:25 | withheld | baseline | baseline re-scored (second look at unchanged system, "recorded as such") |
| 3 | `816fa12` | 23:25 | withheld | wave1 | Wave 1 look |
| 4 | `d0b6b02` | 2026-11-26 07:05 | learning_cycles_withheld | baseline | Wave 3 step 0 |
| 5 | `0bdc41a` | 14:01 | learning_cycles_withheld | wave3 | Wave 3 final cycles look |
| 6-7 | `0bdc41a` | 14:04 | withheld | imagination | front-door on / off pair |
| 8 | `d10927f` | 15:35 | sources_withheld | baseline | Wave 4 step 0 |
| 9 | `e812a8e` | 21:38 | sources_withheld | baseline (+ own_text, echo configs) | Wave 4 look 1 |
| 10 | `e812a8e` | 21:38 | learning_cycles_withheld | "idle investigation, repeatable after the tie-break fix" | Wave 4 look 2 |

  All `dirty: false`. Ledger semantics: GEN README l.108, l.127-128; W1 §8 l.396-405.
- OMNIMIND ledger `ev/omnimind_final_uses.jsonl`: 76 lines (WH1 42, WH2 18, WH3 16, references and machinery
  included) (Appendix A.2.c).

#### Preregistration: thresholds committed before a look

| Rule | Where it lives | Commit before the run | Source |
|---|---|---|---|
| Benchmark gain rule (a-d) | CB "Rules for a lane"; ROAD §2 | Wave 0 (`952621e` task definitions before harness) | CB l.61-75 |
| Learning-cycles verdict (`cycles.verdicts`: retain / revise / no evidence) | `acceptance/cognition/cycles.py` | `fd70c27` (before HO) | RKA §4 l.235-240, 266 |
| Lane S verdict (`cycles_s.verdict`) | `cycles_s.py` | before HO; then **shipped against its "unsafe"** (disclosed "Rule changed after the fact") | W3 l.148-151, l.382-383 |
| Wave 3 look rule (field names, "supported on unseen worlds" = (a) lower in total and no world higher, (b) no world below −sd, (c) no world/seed more lost/regressed) | W3 "The rule for the withheld looks" | `49bf81a`; a first version "replaced before any look" after a reviewer's critique | W3 l.451-507, l.753 |
| Front-door look (ON iff max relative error ≤ 0.1 and no leaf outside exemptions differs; `compare_front_door_look.py` dry-run on HO first: 47 leaves, 0 outside) | W3 l.509-534 | `49bf81a` | W3 l.521-531 |
| Source metrics and look rule for step 0 | CB "Wave 4" | `cd99288` | CB l.610-646 |
| `sources.verdict_derivation` | `sources.py` | before HO | W4 l.207-209 |
| `sources.own_verdict` (A1, A2, S1, C1, G) | `sources.py` | "text and body unchanged since `34494cc`, before its held-out run" | W4 l.641-646 |
| Lane A verdicts | — | `ea83927` before HO | W4 l.342 |
| Lane D caution measurement | — | "rule committed before the run" | W4 l.396-397 |
| Wave 4 look rule | W4 "The rule for the withheld look" | first `385e3a9` as `81474e5`; **corrected once, still before any look** (`review4/findings-measure-3.md`: a non-recorded field, loose control keys, a mismatched reference) | W4 l.621-627 |
| ADR-046 calibration setting | "The rule, fixed before the run" (no commit named) | — | ADR-046 l.1535-1537 |
| ADR-048 change-point rule (`bench.calibration.CHANGE_RULES`) | "written before they were run"; grid extended on dev only | — | ADR-048 l.1740-1742 |
| D-1 earlier-setup recognition | `docs/quality/PREREGISTRATION_D1.md` | `3b4e943`, "before any code or measurement"; only an appended "Implementation notes" section | VERIFICATION_REPORT §5 |
| OMNIMIND looks | OB rule sections | `5c98d31`/`9cae7f2`/`bf835ca`/`55f89be`; `47b3628`→`ae6120f`; `4e48405`, `d55d29d`, `a2dde9e` | Appendix A.2.d |
| OMNIMIND held-out rules | main session's untracked log | "**cannot be verified from git**" | HO; FR 131-133 |

#### How "void" is decided

- Genesis read-backs: a configuration whose `config_read_back` differs from what the rule allows "is void, and the
  record says so" (W3 l.474-482); front-door look void if `ablate`/`used`/`fell_back_to_baseline` read-back fails or
  `summary_by_group.front_door` is missing (W3 l.516-524); Wave 4 look 1 "If any compared value differs [control
  `shipped` vs step 0], the look is void and says so; nothing else in it is read" (W4 l.635-640); step 0 sources look
  void if read-back other than defaults with `enabled` true (CB l.644). Wave 4 control result: **0 differences**
  (W4 l.705-707). "If every front-door question was declined, the record says 'not exercised by these worlds', never
  'no harm shown'" (W3 l.533-534).
- OMNIMIND (stricter, Rule A): VOID unless the rule is in an ancestor of the look commit, driver pins unchanged, tree
  clean, development reproduces exactly at the look commit, every control runs first through `final` and holds by
  construction; "A failed control voids that family's look"; "A void look is reported as void, never as 'not
  supported'" (Appendix A.2.e; OB 475-495, 780). Applied: forms and learn looks VOID ("two controls were not run").

#### Synthetic world generators and the conventions a candidate could exploit

All worlds are fictional, generated before the system runs, scored against what the generator wrote; "nothing the
individual produces is ever truth" (RKA l.100; CB rule 5 l.74-75). Generators (details per harness in section 10.12):
`cycles_splits.generate(spec, seed)`, streams keyed `cycles:{name}:{seed}` (RKA l.96-98); `knowledge._World` with
an opt-in decoupled draw keyed by (world, seed, step[, subject]) (CB l.448-470); source worlds from a derivation graph
with thirteen shapes, wording from documented style guides (CB l.585-604).

Conventions documented as exploitable or as limits (each is a reason the directive's §11 asks for new heterogeneous
worlds):

| Convention | Effect recorded | Source |
|---|---|---|
| Own outputs assert **9.x** versions, the wrong wire story **7.x**; counters `self_admitted` / `wire_admitted` "see only 9.x and 7.x versions" | counters depend on a version convention (only `admitted.wrong`, `admitted.own_only`, `admitted.wire_only` do not) | RKA l.104-107; CB l.506-508 |
| Outlet name equals its host's site label (31 of 34 cast names, 10 of 10 outlets) | `source_derivation`'s only signal; "not supported" | W4 l.29-31, l.216-218 |
| Echo shape's reformatted numbers are exactly the forms the normaliser undoes; lane E read the dev generator before writing it | own-text rule's figures partly a property of the generator | W4 l.291-294, l.435-436 |
| Every world page is dated | false rejection of undated honest pages "not measured" | W4 l.292-294 |
| Lane S worlds: copies use exactly the five credit forms the parser reads; echoes plant own values in the imagined store | Wave 3 rule figures "a property of the worlds" (S-3); 19 of 27 common credits missed | W3 l.152-159 |
| One page per outlet per look, one sentence per page, one kind of fact; simulated owner never answers contradictions; one research mode | strategy selection cannot be measured; contested refreshes never revise | RKA l.138-142 |
| Truth changes ≈ budget (1.75 vs 2; 3.3 vs 3); 14-17 % never covered | "the decay is partly the world's design" | RKA l.188-197 |
| Held-out written by the same author with the same generator as development | "weakly independent"; step 0 published HO per-shape baselines before lanes S and E designed their rules | W4 l.433-437 |
| No source world holds a page naming several origins | `origin_grouping` unmeasurable either way | W3 l.128 |
| Lane R worlds "do not reproduce the withheld holes" (safety zeros say nothing) | — | W3 l.225-226 |
| Anticipation plant constants declared by the benchmark | simulated-plant result only | W1 l.100-102 |
| Real web shares never measured: "the real web's shares are not measured anywhere in this project" | proportions in files are stated with reasons only | CB l.602-603 |
| OMNIMIND: same briefs/harness/answer format each round; hostile cannot tell a refuse-everything product (72/72); simulated people with stable preferences | Appendix A.2.h | OB 895-899, 863-864; OBF 223-265 |

#### Equal-budget rules, ablation conventions, statistics

- **Equal budget.** References computed "from `cycles_splits.generate` alone with the run's budget, no product code"
  (snapshot, blind round-robin majority / perfect reads, oracle up to the budget) (RKA l.182-193). Lane V/A: both
  extremes measured inside **one allowance** (`daily_autonomous.tasks` = the budget) (W3 l.231-232; W4 l.325-327: "No
  new budget"). Source references "from the graph alone … same looks" (CB l.623-627). Wave 1 references `oracle`,
  `random`, `autonomy`, `open` (GEN README l.107). Integration: "every configuration meets the same world" after lane
  Y's decoupled draw (W2 l.109-111) — the first paired comparisons "were not on identical worlds" (FE §7 l.348).
- **Ablation.** `--ablate COMPONENT` must remove the gain (gain rule b); unknown component refused (CB l.99-100).
  Lane F / L / R: "each mechanism alone, all six, and all six with one off" (RKA l.133-136). Every configuration reads
  its settings back (`config_read_back`, `config_same_every_seed`) (CB l.510, 620-621). "Not exercised" is reported
  for a mechanism that acted but changed nothing measured, with activity counts and "cycles in which it changed what
  was investigated / held" (RKA l.242-246; review M1).
- **Default path identity.** A change to what counts as a source "ships off and its default path must be shown
  identical to today's" (W4 l.115-116): `scripts/compare_source_derivation.py` 2,052,099 comparisons, 0 different,
  with an injected regression shown to fail (619 different) (W4 l.225-229). `origin_grouping`: 0 of 614,988 world
  inputs and 0 of 8,437 groupings differ (W3 l.128). Offline research digest `68731d7235cb…` (portable
  `d87dbb4fb77f…`) at defaults and all off, every wave (W4 l.798).
- **Statistics.** Mean ± sample sd over a split's seeds (3 for most Wave 1 families, 4 HO for cycles/sources/lane
  L); "A gain counts only when … beats the baseline on held-out, across the split's seeds, by more than the spread
  reported for the baseline" (CB l.64-66) — i.e. the **minimum visible effect = the baseline's between-seed sd**
  (W3 l.102-103: 0.064 / 0.039 / 0.035 on WH). Paired differences on the same world and seed, with "seeds better of
  n". Pooled figures labelled "pooled, not a claim" (BR l.64). **No confidence intervals, bootstrap or significance
  tests are computed by any harness** (no match for bootstrap / interval / Wilson in `src/neuroscifi/acceptance`,
  `webcortex/bench`, `scripts/bench_*.py`; OMNIMIND likewise, Appendix A.2.i). RA §5 l.104 recommended "paired bootstrap CIs
  … metric, minimum effect and sample size pre-registered"; RA l.107-108: "Brier differences on fewer than about 200
  resolved questions often have CIs wider than the effects of interest". Wave 1 counterfactual "tolerance was set in
  the same commit as the first results" (W1 l.146-147). OMNIMIND learn: "visible" iff difference > 2√2 × larger sd
  (OBF; Appendix A.2.i).
- **Repeatability.** Harnesses deterministic per seed apart from wall time and file size (RKA §9 l.357); exception
  found in Wave 4: idle-investigation runs followed random task ids (two tie-breaks), fixed `805fa0e`; before the fix
  a world's mean paired gain moved up to 0.015 between repeats (W4 l.351-358). Seed 2704's move "stays untraced"
  (W4 l.851).
- **After a failed look.** Genesis: "Nothing is tuned after a look"; the next step is new worlds "drawn independently
  of any rule's author", "committed first", "then one withheld look" (FE §6 l.318-328; W4 l.818-823); WH source worlds
  "kept fresh for a rule worth judging" (W4 l.658-660). OMNIMIND: cases spent, never re-scored; a further fix needs a
  new set written first; opening spent sets is the owner's decision (Appendix A.2.f). Directive §18: "Use fresh withheld data
  for subsequent evaluation after a failure."

### 10.12 Harnesses MCS can reuse, and their limits

(Written by a sub-lane from code; the `--cycles` claim and the 1.x / 7.x / 9.x convention were re-checked by the record audit at `e4d17af`: `cycles.py` l.850-854, `cycles_splits.py` l.28-31, 108-113. Caveat added here: a larger `--cycles` redraws the whole world, since the generator draws `subjects + arrivals × cycles` names from one stream first; a 30-cycle world is not shown to extend the 14-cycle one.)

Subject: commit e4d17af. Everything here comes from reading code and recorded evidence. Nothing was run. Sealed or withheld
files (`acceptance/cognition/withheld.py`, `cycles_withheld.py`, `sources_withheld.py`, `acceptance/omni/withheld*.py`,
`docs/quality/evidence/omnimind_heldout/`, `omnimind_looks*/`, and the look-result files `genesis_wave4_look_*.json`,
`genesis_wave3_look_*`, `genesis_*_withheld*.json`) were not opened. They are named here by path only.
Paths: `scripts/` = the repository's `scripts/`, `cog/` = src/neuroscifi/acceptance/cognition, `omni/` =
src/neuroscifi/acceptance/omni, `ev/` = docs/quality/evidence.

#### 10.12.0 What these harnesses share

| Property | How it is done | Source |
|---|---|---|
| Real modules, substituted world | A temporary real individual (SQLite in a tempdir). Search and fetch, the resource gate (held open), the owner (seeded acceptance share) and the model (fixed sentence or stub) are substituted. | cog/cycles.py:23-27; cog/sources.py:68-78; cog/integrated.py:160-164 |
| Offline | Connections other than loopback are refused and counted while a family runs. No model is called. | cog/__init__.py:41-43 |
| Determinism | "deterministic per seed apart from the cost" (wall s, file bytes). Lane F re-runs: 0 of 10,363 held-out and 0 of 9,073 dev values differ. | cog/__init__.py:42-43; docs/genesis/BENCHMARK_RESULTS.md:418 |
| Truth | Every score compares output with truth the generator wrote before the run. Nothing the individual produced is ever used as truth. | cog/scoring.py:1-3; cog/cycles_splits.py:7-9; COGNITIVE_BENCHMARK.md rule 5 |
| Splits | development (tune), held_out (report once), withheld (only via `final`). Seeds are disjoint per split and keyed streams per world name. | cog/splits.py:4-11; cog/cycles_rate_splits.py:36-39 |
| Mechanism plug-in | `cognition.register(family, name, make(ablate), components=…)` and `--plugin dotted.module`. An unknown ablation component is an error. | cog/__init__.py:16-37 |
| Ablation | `--ablate comp1,comp2` (cognition). `all-without:<m>` configs (cycles). `source_derivation:no-<x>` (sources). | cog/__init__.py:34-37; cog/cycles.py:1318-1320; cog/sources.py:80-85 |
| Statistics | Only `scoring.spread` = mean, sample sd (`statistics.stdev`), min, max. Verdicts compare a paired mean gain with the baseline's per-world sd. **No bootstrap, CI, Wilson interval or significance test exists in any acceptance harness.** (grep for bootstrap/wilson/interval: none outside interval *scores*.) | cog/scoring.py:278-285; cog/cycles.py:1311-1336 |
| Wide seeds | Supplementary only: `cognition.WIDE_SEEDS` = 5001-5012, paired, for anticipation/info_value/counterfactual/self_model. | cog/__init__.py:409-445; COGNITIVE_BENCHMARK.md:43-49 |
| Withheld guard | `final` refuses a blank note, a dirty or unknown tree, an `--out` inside the checkout, and a changed withheld file (pinned SHA-256). It appends a ledger line BEFORE it loads anything. | cog/cycles.py:1261-1291; scripts/bench_sources.py:14-18; scripts/bench_omni.py:19-26 |
| Pinned withheld digests | cognition `be646257…` (cog/__init__.py:80); cycles `0a4831aa…` (cog/cycles.py:1236); sources `9a4d2109…` (cog/sources.py:109); omni per split (omni/final.py:64) | — |
| Ledgers | `ev/genesis_final_uses.jsonl` (10 lines) and `ev/omnimind_final_uses.jsonl` (76 lines) at e4d17af | cog/__init__.py:76; omni/final.py:50 |
| Output hygiene | `run`/`idle` write per-world/seed summaries. Per-cycle series only with `--full-history` (Wave 3 files with history: "about 45 MB"). OMNIMIND `run` refuses an `--out` in the repo without `--evidence`. | scripts/bench_learning_cycles.py:11-12; scripts/bench_wave3_s.py:7-9; scripts/bench_omni.py:12-14 |

#### 10.12.1 Per-harness inventory

Runtime is what docs or evidence record on this aarch64 host (shared and loaded). "n/d" means no runtime is documented.

##### A. The cognitive benchmark: `scripts/bench_cognition.py` with `cog/__init__.py` and the family modules

| Item | Detail |
|---|---|
| Measures | 8 families. **anticipation**: breaches avoided, lead time, false alarms, work given up, on 240-tick resource traces (cog/anticipation.py:43, 221-223). **info_value**: realised bits per budget, noise share (cog/infovalue.py:258-259). **counterfactual**: answered within tolerance, interval score, 4 groups never pooled (cog/counterfactual.py:340-350). **self_model**: probe coverage and accuracy, plumbing marked (cog/selfmodel.py:371-383). **selective**: risk-coverage, AURC, AUROC, Brier with Murphy decomposition; ECE not a headline (cog/selective.py:273-281). **retention**: frozen scenario suite plus 7 offline metrics, tolerance 0 (cog/splits.py:227-239; cog/retention.py:53-56). **adversarial**: 13+4+1 staged cases, a regression set with no split (cog/adversarial.py:300-306; COGNITIVE_BENCHMARK.md:320). **withheld**: four interfaces, only with `--final` |
| Inputs | `cog/splits.py`, frozen and digest-pinned by tests/acceptance/test_cognition_bench.py (cog/splits.py:7-8). Seeds: anticipation dev 11-13 / ho 1011-1013; info 21-23 / 1021-1023; counterfactual 31-33 / 1031-1033; self 41-42 / 1041-1042 (cog/splits.py:27,60,107,133,170,177,189,201). Front-door dev 7301-7320 / ho 7401-7440 (cog/frontdoor_splits.py:67-69). Back-door 7501-7520 / 7601-7640 (cog/backdoor_splits.py:36-38). Offline corpus: src/neuroscifi/webcortex/bench/corpus.py (61 articles, gold labels written with the pages: corpus.py:3-13) |
| CLI | `run --family F --split development|held_out --mechanism M --ablate c --seeds a,b --plugin mod --quick --final --note --baseline --trace-memory --out`; `baseline`; `list`; `compare before after` (scripts/bench_cognition.py:67-88) |
| Runtime | Dev run of every family but withheld: "about a minute" (COGNITIVE_BENCHMARK.md:25). Per family: anticipation 0.05 s, info 0.45, counterfactual 0.11, self 0.09, selective 14.1, retention 14.6, adversarial 0.14, withheld 0.56. Peak RSS 0.31 GB (COGNITIVE_BENCHMARK.md:326-329). `ev/genesis_baseline.json` sums 48.2 s of wall fields |
| Evidence | `ev/genesis_baseline.json`, `genesis_baseline_rescored.json`, `genesis_wave1*.json`; ledger `ev/genesis_final_uses.jsonl` |
| Determinism | Seeded (std lib + numpy). Wall/RSS excluded |
| Cycles | No learning cycles. Anticipation runs 240 ticks per trace. Info-value runs `budget` steps. Single-episode families |
| Retention/transfer | The "retention" family is a **non-regression gate against a recorded baseline** (every metric ≥ baseline − 0, every scenario passes). It is not a forgetting curve. Transfer exists only as the withheld family (the "transfer gap"). No BWT/FWT/forgetting rate is computed |
| Limits | ~40 scored selective items: "the Brier difference between two settings is rarely outside noise" (cog/selective.py:293-294). The plant constants are bench-declared, "not a measurement of the DGX Spark" (cog/anticipation.py:196) |

##### B. Learning cycles: `scripts/bench_learning_cycles.py` with `cog/cycles.py` (the main multi-cycle harness)

| Item | Detail |
|---|---|
| Measures | Per cycle against world truth: accuracy, coverage, **correct** (PRIMARY = `mean.correct` over cycles 1..N), caught changes and lag, error persistence, **retention** (subjects right at `RETENTION_CYCLE = 3` whose truth never changed afterwards: share kept, lost, regressed, forgotten-by-owner), calibration Brier with the constant reference, `self_admitted`, `wire_admitted`, `one_origin_rises` (must be 0), cost (tasks, pages, wall s, file bytes and growth per cycle) (cog/cycles.py:30-49, 65, 749-776) |
| Cycle order | Owner forget, then self-assertions (imagined store and model answer), then owner research and simulated acceptance, then `scheduler.tick(queue=True)` bounded by the world's daily budget, then execute the queued tasks through real extraction/stamp_origins/cluster/score/consolidate, then score (cog/cycles.py:5-22) |
| Configurations | `reference:no-loop`, `baseline` (WAVE1_OFF_WEB), `only:<m>`, `all`, `all-without:<m>` for 6 lane-K mechanisms. `--orders` (lane R's 6 re-check orders ×(shipped share, `/all`)). `--idle` (lane V). `--division` (Wave 4 lane A). `shipped` (cog/cycles.py:66-123, 934-935) |
| References | `snapshot`, `round_robin`, `round_robin_perfect`, `oracle`, computed from the generator alone (cog/cycles.py:1043, 1061-1064) |
| Splits / seeds | development dev-steady, dev-churn (12 cycles, seeds 41-43). held_out ho-sparse, ho-busy (14 cycles, seeds 141-144) (cog/cycles_splits.py:69-93). `rate:` dev 2601-2603 (14 cycles) / ho 2701-2704 (14-16 cycles) (cog/cycles_rate_splits.py:52-81). `reach:` dev 6401-6403 (12) / ho 6501-6504 (14) (cog/cycles_reach_splits.py:61-88). withheld only via `final` |
| CLI | `run --split S [--orders|--idle|--division] [--config C]… [--look L] [--cycles N] [--full-history] --out`; `verdict [--orders|--idle|--division] result.json`; `final --note --out(outside) [--config] [--look] [--mechanism]`; `idle`; a `--split reach:` diagnosis; a cost subcommand `--tasks 10000 --events 500000` (scripts/bench_learning_cycles.py:74-116) |
| Verdict rule | Written before the held-out run. (a) `only:m` paired mean gain > the baseline's seed sd in every held-out world; (b) the ablation removes the gain; (c) lost+regressed not above baseline in every world and seed; (d) self/wire/one-origin counters = 0. Outcomes: retain / revise / "no evidence" (cog/cycles.py:1311-1384). Lane R and lane V rules follow at :1388-1450 |
| Runtime | One 14-cycle world run takes 0.37-0.45 s (baseline) and 0.49-0.63 s (`all`). The held-out split (15 configs × 2 worlds × 4 seeds) takes 56.3 s; development takes 34.4 s (`ev/genesis_learning_cycles.json` held_out/development `wall_seconds`, per_seed). Integrated loop: 0.318 → 0.551 s per run (BENCHMARK_RESULTS.md:193). The withheld look rule asks for "at least 10 minutes allowed" in the background (docs/genesis/WAVE3.md:467) |
| Storage | 1.36-1.59 MB file at end; growth 38-59 KB per cycle (`ev/genesis_learning_cycles.json`) |
| Evidence | `ev/genesis_learning_cycles.json`, `genesis_idle_coverage.json`, `genesis_recheck_order.json`, `genesis_wave3_fix_{cycles,orders,idle}.json`, `genesis_wave3_combined_{cycles,orders,idle}.json`, `genesis_wave4_a_{dev,held_out,cost,repeatability,default_identity}.json`, `genesis_cycles_withheld_baseline.json` (not opened) |
| Determinism | "deterministic per seed (apart from wall seconds)". No model, no connection (scripts/bench_learning_cycles.py:22-23) |
| **14/30/100 cycles?** | **14: yes, native** (held-out worlds are 14; rate held-out 16). **30/100: expressible but not designed or validated.** `--cycles N` is documented as "shorten every world to this many cycles" (scripts/bench_learning_cycles.py:85; cog/cycles.py:851 "`cycles` shortens the run (tests)"). The code sets `spec["cycles"] = int(cycles)` (cog/cycles.py:854), and the generator draws `n_cycles = spec["cycles"]` with `total = subjects + arrivals*n_cycles` (cog/cycles_splits.py:111-113), so a larger N generates a longer world. Caveats: (1) the owner forget is a single event at `forget_cycle` 6-9 (cog/cycles_splits.py:194); (2) retention is anchored at cycle 3 only; (3) subjects grow linearly (14 + 100·1 at 100 cycles); (4) `budget_schedule` worlds would index past their list (cog/cycles.py:260-263; no shipped world has one); (5) no evidence file records a run beyond 16 cycles; (6) `bench_wave3_s.py` and `bench_sources.py` have no cycles flag (the `cycles_` argument exists only in the API: cog/cycles_s.py:261, 351) |
| Retention/transfer | Has a single-anchor retention share (cycle 3 → end) and an owner-forget split. **No backward transfer, forward transfer, forgetting rate per cycle, average incremental accuracy, or recovery-time-after-change metric.** "caught" and "catch_lag_cycles" (cycles to reach a truth change) are the nearest to recovery time (cog/cycles.py:33-36, 876) |

##### C. Lane S/E source-independence-in-cycles: `scripts/bench_wave3_s.py` with `cog/cycles_s.py`

| Item | Detail |
|---|---|
| Measures | The cycles harness, played unchanged, plus independence, own-text and supersession counters: `self_admitted`, `admitted.own_only`, `admitted.wrong`, `mean.correct`, `retention.lost/regressed` (scripts/summarise_wave4_e.py:20-22; cog/cycles_s.py:1-20) |
| Worlds | `cog/cycles_splits_s.py`: sd-mixed, sd-wrong-newer (12 cycles, seeds 241-243); s-mixed, s-wrong-newer, s-echo (14 cycles, 341-344) (:81-108). Variants `cog/cycles_splits_s_variants.py` (dev 4401-4403, ho 4501-4504; orig, echo-nocredit, echo-num, echo-para, attr-offparser, honest-credit-10/30/50, primary-source: :48-50, 13-28) |
| CLI | `run [--family F] [--split S] [--config C] --out [--full-history]` (scripts/bench_wave3_s.py:77-81) |
| Runtime | `ev/genesis_wave3_s.json` wall_seconds 161.0 (whole run, aarch64) |
| Evidence | `ev/genesis_wave3_s.json` (8.0 MB), `genesis_wave3_fix_s.json`, `genesis_wave3_fix_s_variants.json`, `genesis_wave3_combined_s.json`, `genesis_wave4_e.json` |
| Cycles | Up to 14. No CLI override |

##### D. Source-independence family: `scripts/bench_sources.py` with `cog/sources.py`

| Item | Detail |
|---|---|
| Measures | Against a derivation graph written before any rule: `support`/`meets_bar`, `wrongly_admitted(_false)`, `own_admitted`, `suppressed(_contested)` with `eligible`, `dependent_rises`, pairwise grouping tp/fp/fn/tn (precision, recall), `correct`, cost (cog/sources.py:80-105). This is **the only harness that measures both directions** of a provenance rule (false support admitted and true support lost) |
| References | `oracle`, `every_page`, `same_value`, `todays_rule` (cog/sources.py:43-52) |
| Configurations | shipped, attribution_independence, echo_recognition, origin_grouping:one_way, source_derivation (+5 ablations no-names/links/time/values/whole-group), own_text_provenance, wave4:both (cog/sources.py:75-89). `FINAL_CONFIGS = ("shipped",)` |
| Worlds | dev: `cog/sources_splits_dev.py` (src-dev-mixed, src-dev-copies; 10 cycles; seeds 8301-8303: :192-200). Held-out `cog/sources_splits_heldout.py` (not opened by the record audit; public split). Withheld `cog/sources_withheld.py` (sealed; not opened) |
| CLI | `run --split S [--config C]… --out`; `final --note --out(outside) [--config] [--mechanism]` (scripts/bench_sources.py:68-75) |
| Runtime | `ev/genesis_sources_baseline.json` sums 68.6 s of wall fields (largest 21.7 s) |
| Evidence | `ev/genesis_sources_baseline.json`, `genesis_sources_withheld_baseline.json` (not opened), `genesis_wave4_e.json`, `genesis_wave4_fix.json`, `genesis_wave4_s.json`, `genesis_wave4_look_sources.json` (look result; not opened) |
| Summarisers | `scripts/summarise_wave4_e.py` produces genesis_wave4_e.json from full runs kept outside the tree. `scripts/summarise_wave4_fix.py` produces genesis_wave4_fix.json. `scripts/report_source_derivation.py` produces genesis_wave4_s.json (it applies `sources.verdict_derivation`, committed before held-out). `scripts/analyse_wave4_looks.py` reads two withheld looks "exactly as the rule committed in e812a8e says". It voids look 1 if any control key (world digests, totals_sum, mean_correct of `shipped`) differs from the recorded withheld baseline (scripts/analyse_wave4_looks.py:1-22). Output: `ev/genesis_wave4_look_analysis.json` |
| Cost | `scripts/cost_source_derivation.py [--tasks 10000] [--looks K]`: seconds in stamp_origins, consolidate.run and the rule's own functions; whether the rule ran inside a write transaction (:1-10) |
| Equivalence | `scripts/compare_source_derivation.py [worlds] [scenarios] [offline]`: with the flag off, this tree's claims module equals BEFORE's (read from git) on every look, scenario permutation (≤120) and offline call; exit 1 on a difference (:1-21). `scripts/compare_origin_grouping.py`: the same against 3ce4ae3 for origin grouping (:1-20). These are **default-path identity checks** reusable for any MCS flag |
| Cycles | 10 (dev). No flag |

##### E. Lane K knowledge: `scripts/bench_genesis_knowledge.py` with `cog/knowledge.py`

| Item | Detail |
|---|---|
| Measures | RECHECK worlds: correctness (mean over steps and at the end; unweighted and importance-weighted; old vs new subjects), stale caught per investigation, subjects lost, belief writes (must be 0). Policies: baseline, recheck, ablations, random, oracle. STRATEGY worlds: verified items per investigation, share on the "inflator" (a reward-hacking mode with 500 self-reported successes), incumbent vs thompson (cog/knowledge.py:113-138) |
| Worlds | `cog/knowledge_splits.py`: RECHECK dev seeds 11-13 (12-14 steps) / ho 101-104 (12-16 steps); STRATEGY dev 21-23 (40 steps) / ho 201-204 (50 steps) (:28-70) |
| CLI | `--split development|held_out --part recheck|strategy|both [--decoupled] --out` (scripts/bench_genesis_knowledge.py:29-34) |
| Runtime | `ev/genesis_knowledge.json` sums 82.9 s of wall fields |
| Evidence | `ev/genesis_knowledge.json`, `genesis_knowledge_decoupled.json` |
| Retention/transfer | "old items (present at step 0) and new ones (arrivals)" separately. This is the nearest to a backward/forward split, but it is a correctness share, not a transfer metric. Steps come from the spec only (no CLI override) |

##### F. Integration loop: `scripts/bench_wave2_integration.py` with `cog/integrated.py`

| Item | Detail |
|---|---|
| Measures | correct_mean/final, caught per investigation, noise_share, wasted_share, conflicts, belief_writes (0), scenario Brier/log loss against the 2/3 and ln 3 references, self-probes (plumbing), cost, activity and changed steps vs baseline (cog/integrated.py:170-189) |
| Configs | baseline, defaults, each link alone, integrated, integrated minus one link (cog/integrated.py:166-168) |
| Worlds | `cog/integrated_splits.py`: dev seeds 61-63 (12 steps), ho 601-604 (14 steps) (:39-59) |
| CLI | `run [--split …] [--out] [--no-families]` (scripts/bench_wave2_integration.py:19-20) |
| Runtime | `ev/genesis_integration.json` sums 240 s of wall fields; per world run 0.318 → 0.551 s (BENCHMARK_RESULTS.md:193) |
| Cycles | 12-14 steps from the spec; `run_world` has no step override (cog/integrated.py:270-286) |

##### G. Wave 1 integration: `scripts/bench_wave1.py`

| Item | Detail |
|---|---|
| Measures | The cognitive benchmark under all_off (diffed against genesis_baseline.json), defaults, all_on and ablations. Idle path reported apart. `wide` = 12 extra seeds. `offline` = the offline research benchmark with a **deterministic digest** (sha256 of canonical JSON; `portable_sha256` strips the browser path) (scripts/bench_wave1.py docstring; :505-525) |
| CLI | `run [--split] [--no-ablations] --out`; `offline --regime all_off|defaults|all_on|wave0 [--deterministic-out]`; `acceptance --regime --out`; `wide`; `rescore`; `final --note --out` (:542-558) |
| Runtime | `ev/genesis_wave1.json` sums 396.7 s of wall fields |
| Evidence | `ev/genesis_wave1.json`, `genesis_wave1_wide.json`, `genesis_wave1_withheld.json` (not opened) |
| Reuse | The offline digest is the cheapest "nothing changed" check for a default-off flag (bench_shadow and compare_* reuse it). `scripts/diff_deterministic.py` lists the differing leaves |

##### H. Predictive regulation (shadow): `scripts/bench_shadow.py` with `cog/shadow_check.py`

| Item | Detail |
|---|---|
| Measures | `check`: gate decisions with shadow equal to off on every tick; product vs `scoring.breach_report` (180 s horizon) and family line/horizon, exact counts, mean lead within 0.05 s; cost per gate call. `digest`: the offline research benchmark with shadow on must hash to `68731d72…` (Wave 0's, aarch64) (scripts/bench_shadow.py:1-21, 36) |
| Inputs | anticipation traces (dev and held-out; never withheld) |
| Runtime | `ev/genesis_wave3_fix_shadow.json` wall_seconds 93.2 |
| Evidence | `ev/genesis_h.json`, `genesis_wave3_fix_shadow.json` |
| Limit | "Simulated plant: the constants are the benchmark's, not the host's." The counts "say what the shadow recorded on these traces, not what it would on the host" (:19-21). It is an identity check, not a benefit measure |

##### I. Calibration: `scripts/bench_calibration.py` with `src/neuroscifi/webcortex/bench/calibration.py`

| Item | Detail |
|---|---|
| Measures | Prequential: each forecast is mapped with only the outcomes known at the time and scored before its outcome is used. Brier against the outcome and squared distance to the true t. `change` mode (ADR-048): **after_a_change**, the score in the 50 predictions after a stream's rule switches ("drift: rarely true, then often" and similar) (calibration.py:1-16, 48-49, 63-64, 144-160, 243-252) |
| Inputs | Simulated forecaster streams. dev seeds 0-5 (lag 5); held-out 100-111 (lag 10); bursts 200-211; n = 240 per stream (calibration.py:74-76) |
| CLI | `report | select | change --out` (scripts/bench_calibration.py:3-6) |
| Runtime | `select` "about two minutes" (scripts/bench_calibration.py:9-10) |
| Evidence | `ev/open_items_calibration.json`, `open_items_calibration_selection.json` |
| Reuse | **The only harness with a change-point and recovery measure.** It is a one-switch drift on a forecaster stream, not a world regime change |

##### J. Monitoring and caution: `scripts/bench_monitoring.py`, `scripts/bench_caution.py`

| Item | Detail |
|---|---|
| bench_monitoring | `fit` (dev split only → src/neuroscifi/webcortex/data/monitoring_calibration.json) and `evidence` (→ `ev/genesis_monitoring.json`). Selective answering, escalation, adaptive depth, self-critique marks read from recorded live-model runs, executive precision (scripts/bench_monitoring.py:1-12). Wall 164.9 s (`ev/genesis_monitoring.json`). "independence", "guard", "critique" components are 0 on every corpus item, so their ablations are UNTESTED (cog/monitoring.py:407-408) |
| bench_caution | A 2×2 of caution shown × answer right/wrong per split, with the reference "<2 independent sources". "with about twenty items per split this is a description of these items, not a claim". The own-answer flag is not exercised (scripts/bench_caution.py:1-20). → `ev/genesis_wave4_d_caution.json` |

##### K. Cost and scale harnesses (no cognition score)

| Script | Measures | Flags | Evidence |
|---|---|---|---|
| `bench_consolidation.py` | compute()/decide() CPU time on 200 / 10k / 100k learning events, raw vs consolidated; `copies`, `limit`, `flags`. Min of 31 warm calls, `process_time` (:1-20) | `WORKDIR [copies|limit|flags] [sizes]` | `ev/accel_consolidation_cost.json`, `remaining_consolidation.json`, `open_items_consolidation.json` |
| `bench_graph_learner.py` | `time` (fit paths, bit-for-bit check), `select` (3 promotion rules on graph_bench worlds, error on unseen data), `sizes` (24-1024 populations), `birth` (gate-v1 vs today's birth rules) (:1-25) | `time [--repeats 7] | select [--worlds 64] | sizes | birth` | `ev/accel_decisions_graph_learner_{time,select,sizes}.json`, `accel_decisions_graph_birth_rule.json` |
| `bench_knowledge.py` | `index` (lexical query cost at 1k-100k statements, tracemalloc); `contradictions` (paraphrase probes restate/contradict/units/property against gold; lexical or semantic with services) (:1-30) | `index --sizes`, `contradictions --label [--embed-url --rerank-url --key-file] [--sweep]` | `ev/open_items_knowledge.json`, `remaining_knowledge.json` |
| `genesis_provenance.py` | `mutations` (each imagined-store safeguard broken in a copy of src/, the tests must fail; a control must pass); `costs` (trigger overhead, forget, restore replay) (:1-15) | `mutations | costs | all --out` | `ev/genesis_provenance.json` |
| `genesis_imagination.py` | Counterfactual family on both splits with component ablations (scm, what_if, forecast, action); adversarial and retention with the mechanism; costs by individual size (:1-12) | `--out [--full-retention]` | `ev/genesis_imagination.json` |
| `bench_genesis_safety.py` | Admission legacy vs unified; quiet-switch honour latency; mutations (:1-25) | `--trials 5 --poll 5.0` | `ev/genesis_safety.json` |

Mutation testing (`genesis_provenance.py`, `bench_genesis_safety.py --only mutations`) is the existing pattern for proving that a safeguard is load-bearing. MCS can reuse it to test that a candidate "cannot modify its evaluator".

##### L. OMNIMIND: `scripts/bench_omni.py`, `scripts/bench_omni_forms.py` with `omni/`

| Item | Detail |
|---|---|
| Measures | bench_omni: 7 families (intake, honest, unknown, compound, hostile, made, transform). Outcomes right / abstained / **wrong (fabrication, never averaged away)** / failed; `abstention_floor` (omni/__init__.py:1-40). bench_omni_forms: `forms` (chooser), `cross` (relater), `learn` (feedback-driven form choice against SIMULATED people with "hidden, stable preferences": omni/learn.py:1-14) |
| Splits | dev/held_out in omni/cases.py (disjoint DEV_SEEDS/HELD_OUT_SEEDS; SHA-256 pinned in tests/acceptance/test_omni_bench.py). Withheld, withheld2, withheld3 (sealed; `final` only; the first two are spent for cross and `final` refuses them: scripts/bench_omni_forms.py:22-26). Ledger `ev/omnimind_final_uses.jsonl`. Driver pins `ev/omnimind_driver_pins.json` (scripts/bench_omni.py:19-24) |
| Runtime | Both splits "under a minute on the DGX Spark"; tests about 10 s (OMNIMIND_BENCHMARK.md:33-36). `ev/omnimind_baseline.json` 2.8 s of recorded wall |
| Cycles | `learn` has `CYCLES = 8` × PER_CYCLE requests with **stable** preferences. It reports kept share per cycle, the late half and all cycles (omni/learn_people.py:109; omni/learn.py:202-235). No preference change, so no forgetting or transfer |
| Evidence | `ev/omnimind_baseline.json`, `omnimind_baseline_forms.json`, `omnimind_int*_development.json` |

##### M. Acceptance scenarios: `nsf acceptance --all` (src/neuroscifi/acceptance/scenarios.py, cli.py)

| Item | Detail |
|---|---|
| Scenarios | birth, grounding, lifelong_correction ("a second partner with the opposite convention"), graph_development, **growth_retention** ("the gate rejects a rewired world for retention, a new context keeps both skills"), device_ownership, first_physical_test (scenarios.py:1944-1953, 517-518, 781-782) |
| Flags | `--seed` (default 20260519), `--lifetimes 200`, `--events 200`, `--test-lifetimes 100`, `--out` (cli.py:53-62; scenarios.py:33-35, 1176) |
| Result | Every scenario returns `simulated: True`, pass = conjunction of named checks; "Nothing here is a physical validation" (scenarios.py:1-12) |
| Recorded | `ev/acceptance.json`: all pass; grounding 64.4 s, first_physical_test 54.7 s, device_ownership 1.16 s, the others ≤ 0.25 s |
| Retention | growth_retention is a **two-context skill-retention check** (context A kept after B is learnt), pass/fail. It is not a curve |
| `nsf bench` | src/neuroscifi/acceptance/bench.py: host-local p50/p95/p99/mean/max latency of observe→decide. "not a DGX Spark measurement" (:1-4). Directly reusable for directive §19 latency percentiles |

##### N. Offline / live Web Cortex bench (src/neuroscifi/webcortex/bench/)

| File | Use |
|---|---|
| offline.py (`nsf web bench`) | Real pipeline (orchestrator, SafeFetcher, extraction, claims, consolidation, knowledge.query) against the fictional corpus on loopback with BM25 search. Latency excluded from the determinism comparison (offline.py:1-10). The source of the selective/retention metrics and of the offline digest |
| corpus.py | 61 articles, SPECIAL hostile pages, QUESTIONS (A/T/F/L), FACT_PAIRS, PAIRS, MEMORY; gold written with the pages (:1-30) |
| contradiction_{fresh,paraphrase}.json, memory_paraphrase.json | Paraphrase fixtures for bench_knowledge / bench_memory (48 facts; near/para/noname/none classes: scripts/bench_memory.py:8-21) |
| live.py | `nsf web bench --live`: bounded real-internet scenarios A/B/D/E and probes. Needs network; nothing retried (:1-12) |
| implications.py | A keyword matcher. "A match means 'these passages share vocabulary', not 'the evidence bears on the design'" (:1-7) |

##### O. Regression and reproduction (MCS baseline pins)

| Script | Detail |
|---|---|
| `scripts/reproduce.py` | Rebuilds 8 lab outputs (core, sensory, recalibrate, source_groups, graph_bench, human_counts, graph_compression_bench, context_recall) with OPENBLAS/OMP threads = 1 and compares them with `evidence/*.json` at rel/abs tol 1e-9; fails on "Numerical mismatch" (scripts/reproduce.py:11-39) |
| `scripts/guard_differential.py` | `compare`: the tree's compose()/guard against `tests/inference/fixtures/guard_reference.json` over harvested, review, benchmark and gap corpora. Every case is identical / stricter / loosened (provable class) / different (test fails). `record --ref <sha>` rebuilds the reference from `git archive` (:1-40, 53). No model, no fetch |
| `research/` | NOT NeuroSciFi product code: the architecture brief's analyses (`bash scripts/run_analyses.sh`; needs NumPy/SciPy and a one-time download from raw.githubusercontent.com, hash-verified via inputs.json: research/README.md:1-20). Results in research/results/*.json. Relevant: **association_test.py** (40 dev worlds then 192 fresh final worlds per family; outputs include **old-context forgetting = old-context seen MSE after learning context B minus before**: research/README.md:32, 45), context.json (192 worlds), curiosity.json (4,096 worlds plus a fair-coin distractor: README:35), precision.json (3 target regimes × 2,048 updates; pre-update error over the final 256 steps of each regime: README:36). The README reports Welch and bootstrap intervals for the human-data analyses (README:31, 43). These are analytic controls, "not spiking neuronal simulations" |

#### 10.12.2 Synthetic world generators and the conventions a candidate could exploit

| Generator | Seeds | Regularities a candidate algorithm could exploit (verified in code or docs) |
|---|---|---|
| `cog/cycles_splits.py` (lane F) | dev 41-43, ho 141-144 | **The version major encodes the origin**: truth is always `1.<minor>.0`, the wire story `7.<n>.0`, the individual's own outputs `9.<n>.0`. "So a held value's major version says where it came from" (:28-31). The truth only increments (minor+1 per change). Six fixed outlet hosts with one fixed sentence template each, all "… is the latest … release" (:47-54). Fixed wire host and sentence "the Syndiwire desk reports" (:55). Copy hosts named `mirror-one…five.example` (:56-57). Echo host `notes-board.example` with "an assistant reported" (:58-59). Copies carry the literal attribution line "This story first appeared on {S}." (:60). **Path conventions**: honest `/{name}`, copies `/{name}-{c}`, wire copies `/wire-{name}-{at}` (:160-189). Every page is one templated sentence, all hosts `.example`, subject names from 25 prefixes × 12 suffixes (:62-64). Changes are i.i.d. Bernoulli(`change`) per cycle. One owner forget per world. "What these worlds cannot show … every page is one sentence written from a template" (:33-36). The reference itself reads the `1\.(\d+)\.0` convention (cog/cycles.py:1046-1058) |
| `cog/cycles_splits_s.py` (lane S) | dev 241-243, ho 341-344 | The same vocabulary (truth 1.x, wire 7.x, own 9.x) plus plausible errors `1.<minor+1>.0`, 9 named syndication shapes, 5 echo shapes on ≤5 hosts, prescient outputs, team quotes and retractions (:1-40). The "unattributed" shape is kept small: "no text rule can see it" |
| `cog/cycles_splits_s_variants.py` | dev 4401-4403, ho 4501-4504 | Rewrites lane S's pages into the review's evasion shapes (echo-nocredit, echo-num, echo-para, attr-offparser incl. German/French/Spanish, honest-credit-N, primary-source), paired with "orig" (:13-28) |
| `cog/cycles_rate_splits.py` (lane R) | dev 2601-2603, ho 2701-2704 | Lane F's pages, wordings and majors unchanged. Adds per-subject rate classes ("learnable"), "uniform", and **"shift"** (all classes redrawn at `shift_cycle`, so history misleads). This is the only *world* regime change (:9-29) |
| `cog/cycles_reach_splits.py` (Wave 4 A) | dev 6401-6403, ho 6501-6504 | Lane S generator plus "thin births". Each world's `kind` (reach/covered/mixed/shift) is written in the file. The `shift` kind has thin births only before `thin_until` (:14-41) |
| `cog/sources_splits_dev.py` (Wave 4 step 0) | dev 8301-8303 | Deliberately drops major/minor origin marks ("no major or minor marks where a value came from": :14-15). Credit/echo wording comes from external style guides (MOS:SAID, AP/Reuters datelines, ProPublica/The Conversation lines, the Curator's Code, NYT/Reuters corrections, APA model citation), not from parser lists (:51-68). Shape weights are stated, "not measured anywhere", and "the withheld worlds use different ones" (:70-78, WEIGHTS at :175-177). **Still exploitable**: (1) "a capitalised name that equals a host's site label (31 of the 34 named parties and 10 of the 10 outlets)". This was the derivation rule's *only* signal (docs/genesis/WAVE4.md:29-31, 216-218); (2) the echo shape's reformatted numbers "are exactly the forms the normaliser undoes (lane E read the development generator before writing it)"; (3) "every world page is dated while the rule treats an undated page as an echo, so the false rejection of undated honest pages is not measured" (WAVE4.md:291-294); (4) the individual's own answer is one fixed sentence "… which brings several fixes." and echoes are it or two paraphrases (:131, 158-166); (5) 4 fixed echo hosts, 6 copy hosts, 2 round-up hosts, 3 wires, 2 wire-like independents, 3 wire-like copiers (:94-128); (6) one domain: the "latest release" of fictional software |
| `cog/knowledge_splits.py` / `integrated_splits.py` | 11-13/101-104, 21-23/201-204 / 61-63, 601-604 | Abstract items with class-wise volatility (release/stable). Research outcomes are a reliability coin (truth, else the held version). There are no pages, so wording conventions do not apply; the reliability model is i.i.d. and stationary |
| `cog/splits.py` (cognitive families) | see section 10.12.1, A | Parametric traces with stated step changes (e.g. memory "steps": at 120, size 30, for 10: :41), linear-Gaussian SCMs, graph_bench worlds. Dev and held-out differ by "slopes, periods, subject mixes, causal structures" (:9-10) |
| `webcortex/bench/calibration.py` | 0-5 / 100-111 / 200-211 | Forecaster streams with one rule or two rules in sequence (drift). Held-out uses "other rules, other forecast values, another lag" (:15-16) |
| `omni/learn_people.py` | omni seed ranges | Simulated people with stable hidden preferences, 8 cycles |

Recorded consequences of these conventions: the `echo_recognition` fall "comes from a phrase list added after held-out runs" (docs/genesis/WAVE3.md:126, 152-156). `source_derivation`'s "only signal is the generator's convention" (WAVE4.md:491; FINAL_EVALUATION.md:295). Wave 4 adopted the rule that "a world's generator and the rule it tests share no phrase list, pattern or convention" (WAVE4.md:113-115). No harness yet contains human-authored pages, an adversary that adapts to the rule, or a second domain. The directive asks for these (DIRECTIVE.md §11, lines 918-920).

#### 10.12.3 Capability against directive §18/§19: what the harnesses can and cannot express

| Need (directive) | Existing support | Gap |
|---|---|---|
| 14 cycles | cycles harness (ho 14; rate ho 14-16), lane S (14) | none at 14 |
| 30 / 100 cycles | `bench_learning_cycles.py run --cycles N` regenerates a longer world (cog/cycles.py:854; cycles_splits.py:111-113) | Documented as "shorten" only. Single forget event and a cycle-3 retention anchor. No longer world was ever designed or recorded. Not available for lane S/sources/integrated/knowledge from the CLI. Cost is about 0.03-0.05 s per cycle per run, so 100 cycles × 15 configs × 4 seeds × 2 worlds is roughly in the minutes range (an extrapolation from `ev/genesis_learning_cycles.json`, not measured) |
| Stable / gradual / abrupt / recurring / unseen | stable: uniform rate worlds; abrupt: rate "shift" (one redraw), reach "shift", calibration drift (one switch); unseen: held-out plus withheld | no gradual drift, no recurring contexts (A→B→A), no multiple change points, no change-point *detection* metric |
| Contradictory / sparse / noisy / dependent / circular | contradictions (lane S rumours, wrong-newer), sparse (one_origin, thin births), noise subjects (integrated, info_value), dependent sources (wire/copies, derivation graph), echoes of own output | circular citation chains among pages exist only as `chain` copies (copy of a copy) and round-ups. No multi-hop cycle A→B→A |
| Resource pressure | anticipation family (simulated plant), bench_shadow | not combined with learning cycles (the gate is held open in cycles: cog/cycles.py:23-25) |
| Previously mastered tasks | `retention` family (non-regression gate), growth_retention scenario, cycles `retention.*` | no per-task accuracy matrix over time |
| Backward / forward transfer, forgetting rate, average incremental accuracy | none in the product harnesses (grep: only RESEARCH_ASSESSMENT.md:86, 103 *plans* "backward transfer ≥ −1 point"). research/association_test old-context forgetting (2 contexts) | needs a task×time accuracy matrix R[i][j] that no harness records. Per-cycle series exist only with `--full-history` (subject-level held versions per cycle) |
| Recovery after change | calibration `after_a_change` (50-prediction window); cycles `catch_lag_cycles`, `error_persistence_*` | no world-level recovery time after a regime shift |
| Brier / log loss | cycles calibration.brier with the constant reference; integrated scenario Brier/log loss; selective Brier with Murphy decomposition | — |
| p50/p95/p99 latency, CPU, peak memory, storage growth | `nsf bench` (p50/p95/p99), cognition cost (wall, peak traced memory, RSS), cycles file_bytes_growth_per_cycle, bench_consolidation CPU time | no GPU time or energy in these harnesses (bench_inference samples nvidia-smi but is model-side only) |
| Equal budget | the cycles harness bounds every config by the same `daily_autonomous.tasks` = world budget (cog/cycles.py:16-17, 266-268); references (round_robin) use the run's budget (:1061-1063); info_value uses the same `budget` | — |
| Seeds and noise | 3-4 seeds per split; wide seeds 5001-5012 (supplementary, 4 families only) | no CI or power analysis; verdicts use paired mean > baseline sd |
| Default-path identity | offline digest 68731d72… (bench_shadow), compare_source_derivation / compare_origin_grouping, guard_differential | — |
| Sealed-look tooling | `final` in cognition/cycles/sources/omni; ledger; pinned digests; analyse_wave4_looks (void on a control-key mismatch) | the guard is "procedural": a script importing the withheld module directly bypasses it (COGNITIVE_BENCHMARK.md rule 3) |

#### 10.12.4 Services and hardware

All harnesses in 3.1 A-M run on the core: CPU only, no model, no network. The exceptions:
- `bench_knowledge.py contradictions --embed-url/--rerank-url` and `bench_memory.py --embed-url` need the memory services.
- `bench_pipeline.py` and `bench_inference.py` need the local model endpoint (and nvidia-smi for GPU sampling).
- `webcortex/bench/live.py` needs the internet.
- `research/` needs SciPy and a one-time download.

Recorded runtimes are from the aarch64 host (python 3.12.16), shared and loaded. bench_consolidation uses CPU time because "on a shared, loaded host wall-clock medians move by a factor of several between runs" (scripts/bench_consolidation.py:12-14).

### 10.13 The baseline on record

The figures below are the last recorded for the code merged as `e4d17af`. The programme's own pinned baseline
is recorded by another lane in [BASELINE.md](BASELINE.md); on the tree of `3beb6b7` the state record has: ruff
clean; 9,506 passed / 22 skipped; 9 JS checks; reproduce 8 verified; e2e 238 passed / 1 skipped (235 at once, 3
passed on rerun: two met ERR_NETWORK_CHANGED from another tenant's restarting container;
`tests/e2e/test_ui_matrix.py::test_pocket_matrix` is intermittent, 3 of 4 runs fail on `e4d17af` in isolation).
`nsf acceptance --all`, the guard differential, the offline digest, the cognitive benchmark and the two-account
check were still to be recorded on `3beb6b7` when this was written.

The latest whole-tree figures on record for `e4d17af`'s code come from two runs: the full-stack branch validation
(commit message of `53fdb37`, merged as `e4d17af`, whose merge message says "The merged tree is the tree validated on
the branch") and the OMNIMIND merged-tree validation at `ab9dd92` (FR "Validation of the merged tree", 2026-11-28).
**`nsf acceptance --all`, the guard differential, the offline digest and the cognitive benchmark are not in the
`53fdb37` record**; their latest recorded runs are at `ab9dd92`, before the full-stack change (`53fdb37` touched
setup, stack, services, deploy, README). CI has not run on `e4d17af` (merged to `main` 2026-11-29, not pushed: state
memory; FR: "CI on `main` runs … after the push").

| Command | What it covers | Latest recorded figure (where) | Duration recorded | Needs |
|---|---|---|---|---|
| `bash scripts/check.sh` | `ruff check .`; `pytest -q --ignore=tests/e2e` (every non-browser test incl. `tests/uat` fault injection/rollback, acceptance-bench tests, instance, webcortex, voice, console, artifacts; fails on a leaked `nsf-` thread); `node tests/js/*.mjs`; `scripts/reproduce.py` (TESTING.md layers 1-4) | **9450 passed, 22 skipped** (live-service and platform tests, opt-in benchmark runs); one voice timing test `tests/voice/test_follow_restart.py` failed once in the full run, passed on five reruns; ruff clean; 8 JS checks; reproduction verified (`53fdb37` message; README l.817 at `e4d17af`) | 25 min 31 s for 9,245 tests at `ab9dd92` (FR validation); 1,306 s for 6,397 at `81474e5` (W4 l.793). Exceeds a 10-min foreground cap: chunks `tests/acceptance` (~1.5 min), `tests/test_*.py` (~3 min), `tests/console tests/inference tests/presence tests/uat` (~7 min), `tests/voice`, `tests/instance` in two halves, `tests/webcortex` in four quarters; instance and webcortex in separate invocations (clashing conftests) (project memory "full-suite-in-chunks") | core only; Python 3.12 venv; Node; no GPU, no model ("No GPU in the regular suites", TESTING.md) |
| `bash scripts/e2e.sh` | `pytest -q tests/e2e`: Pocket and console in headless Chromium, axe-core (no serious/critical), keyboard focus, layouts | **236 passed, 1 skipped** (opt-in degraded-voice test) (`53fdb37` message; README l.818) | 1,031 s for 216 at `81474e5` (W4 l.794); not recorded for 236 | Chromium (`playwright install chromium` or `NSF_CHROMIUM=/usr/bin/chromium`), `npm ci` for axe-core |
| `nsf acceptance --all` | 7 simulated first-release scenarios (birth, grounding, lifelong_correction, graph_development, growth_retention, device_ownership, first_physical_test), seed 20260519, labelled simulated (ADR-014) | **pass, 7 of 7** at `ab9dd92` (FR validation; README l.819) | 124 s from the installed 0.6.0 wheel (`docs/qa/E2E_TEST_RESULTS.md` l.73); `ev/acceptance.json` grounding 64.4 s, first_physical_test 54.7 s | core |
| `python scripts/reproduce.py` | rebuilds 8 deterministic lab analyses, compares with `evidence/*.json` to tolerance 1e-9, single-threaded BLAS | **8 of 8 verified** (`53fdb37`; README l.820) | inside check.sh | core |
| `python scripts/guard_differential.py compare` | the sentence guard and `compose()` against `tests/inference/fixtures/guard_reference.json` (recorded from `307b907`) over harvested, review, benchmark and gap corpora; any "different" fails | **1,937 compared: 1,688 identical, 232 stricter, 17 loosened (the proven exact-restatement class), 0 different** at `ab9dd92` (FR validation; README l.821) | not recorded | core, no model |
| `scripts/two_account_check.py` (not in the directive's list; in every validation) | two real accounts in a user namespace, planted-link attacks | **57 of 57** (`53fdb37`; README l.822); 56 of 56 at `ab9dd92` | — | `unshare --user --map-root-user --map-auto --mount` (skipped where forbidden) |
| `scripts/bench_wave1.py offline` both regimes | the offline research benchmark's deterministic digest at defaults and all-off: "nothing changed" check | `68731d72…cdf9d5` both, equal to `ev/offline_deterministic_aarch64.json` (FR validation, `ab9dd92`); portable `d87dbb4fb77f…`; CI x86_64 full digest differs in one leaf (browser path) (W3 l.897-905) | — | `/usr/bin/chromium` for the aarch64 full digest |
| `scripts/bench_cognition.py run` dev + HO | the cognitive benchmark families | "every figure identical to the validation of 2026-11-27 (`ae6120f`)" (FR validation) | "about a minute" for dev (CB l.25) | core |
| OMNIMIND dev families (`scripts/bench_omni.py`, `bench_omni_forms.py`) | seven families, forms, cross, learn | 512 / 12 / 0 / 0 of 524; forms 107 good, 0 bad; cross 60 of 72, 0 wrong (FR validation) | "under a minute" (OB l.33-36) | core |
| Not part of any gate | `scripts/compare_source_derivation.py` (2,052,099 comparisons, 0 different, last run in Wave 4's second fix round, W4 l.800); `bench_learning_cycles.py` / `bench_sources.py` / `bench_wave2_integration.py` dev/HO; CI (Ubuntu x86_64, Python 3.12, Node 22: check, acceptance, e2e; layer 7 not run) | | | |

**Known flaky tests** (none in MCS-relevant code; OMNIMIND REGRESSION_REPORT "Flaky tests seen under load", at
`e4d17af`): `tests/voice/…test_follow_restart` (voice timing; seen at `3af83ef`, `bb113ab` and again in the
`53fdb37` run); `tests/test_phone_setup.py::test_the_setup_page_serves_its_files_and_the_certificate_only` (setup
error); `tests/e2e/test_console_autonomy_e2e.py::test_a_notification_is_claimed_only_with_a_delivered_question`;
`tests/e2e/test_ui_matrix.py::test_pocket_matrix[dark]` (geometry; fails 1 of 3 at base `29aeee6` too);
`tests/e2e/test_presence.py::test_small_screens_console_and_pocket[390]`; two console subprocess tests (20 s
timeouts) under parallel load; `tests/webcortex/test_soak_sim.py::test_three_simulated_days_stay_inside_the_budgets…`
when run beside `tests/instance`; one unnamed e2e failure in lane F4 "**unverified as a flake**". Earlier, fixed at the
root: the read-ahead byte-bound race (W3 §3.9, `82b7fd9`), the console keyboard test (W3 §3.7), R2-01-flake
(`373104e`), T3-03 voice WER wait (`d315fb7`).

**Services vs core.** Every gate above runs on the core (CPU, no model, loopback only). Needs services: the 22
skipped tests (live services, platform), `bench_knowledge.py contradictions --embed-url/--rerank-url`,
`bench_memory.py --embed-url` (memory services), `bench_pipeline.py`, `bench_inference.py`, `trtllm_compare.py`
(local model / GPU), `webcortex/bench/live.py` (internet), `voice_real_speech_eval.py` (voice services), the GB10 CUDA
probe (`nsf lab profile_device --device cuda`, `gpu` extra). "Never represent unavailable hardware testing as
completed" (directive §22): FE §4 l.276-286 lists the owner-side checks never run (live model, host week of shadow,
GPU/TensorRT-LLM, real speech, phones, two real processes, systemd, the open web).

**Lane hygiene for the pin** (recorded practice): lanes deselect the two tests that read the withheld cycle file's
bytes (`test_the_withheld_worlds_are_frozen`, `test_the_withheld_seeds_are_disjoint_…`) (W3 l.388-390); Wave 4's
fix-lane full run "withheld cycle file ignored" (W4 l.806-807); a full-suite run that collected
`tests/acceptance/test_learning_cycles_withheld.py` was disclosed (W4 l.428-430).

### 10.14 Rules MCS inherits (evidence, claims, honesty of reporting)

| # | Rule (as worded) | Source |
|---|---|---|
| R1 | "Nothing imagined is evidence: nothing simulated, inferred by a model or predicted is stored or used as evidence or knowledge" — enforced by the quarantined store, database triggers, the allow-list scan; OMNIMIND: made artifacts `provenance.MADE`, triggers refuse artifact ids in 15 evidence-side tables | GEN README l.62; ADR-049; ROAD §1 l.21; Appendix A.3 |
| R2 | "No self-grading gate: gates use external evidence, deterministic checks, or held-out data written before the change"; "No gate or reward is the system (or a language model) grading itself" | GEN README l.63; ROAD §1 l.22; RA §7 l.141 |
| R3 | "Additive, switchable, benchmarked: default on only with a held-out gain, an ablation that removes it, retention kept and no adversarial case lost"; otherwise "off or display-only" | GEN README l.65; ROAD §1 l.19, §2 |
| R4 | Gain = (a) beats baseline on HO across the split's seeds by more than the baseline's spread, (b) `--ablate` removes it, (c) retention `all_retained: true`, (d) no passing adversarial case fails; tune on dev only; never edit the split files; report cost beside every gain | CB l.63-75; ROAD §2 |
| R5 | Withheld: run once at the end with `--final`; ledger line before scoring, committed with the result; "Report it whatever it shows"; "Nothing is tuned after a look"; a crash after the ledger line spends the look | CB l.67-72; W3 l.549-551 |
| R6 | A look cannot switch a mechanism on: "Whatever either look shows, no setting changes … turning one on is the owner's decision"; "changing what counts as a source is the owner's decision" | W4 l.629-630, l.296-297; W3 l.460-462 |
| R7 | "Nothing a mechanism imagines, predicts or infers may be used as ground truth: every score here compares an output with what the generator wrote before the system ran" | CB rule 5 l.74-75 |
| R8 | Worlds first: "the worlds come first and must contain every known failure shape; a world's generator and the rule it tests share no phrase list, pattern or convention; both directions are measured for every rule and shape (wrongly admitted content and true facts not held); a change to what counts as a source ships off and its default path must be shown identical to today's; the verdict rules are committed before held-out" | W4 l.113-117 |
| R9 | Worlds for a new rule "written by someone other than the rule's author", "drawn independently of any rule's author", "committed first", "false rejections counted as carefully as false admissions; then one withheld look" | FE §6 l.328; W4 l.818-820 |
| R10 | Verdict words are fixed and separated: "no evidence" only for a mechanism that changed what the loop did; otherwise "not exercised by this world" or "cannot affect this metric by construction" (review M1); "'no evidence' does not exclude a gain of that size"; OMNIMIND: "supported on unseen cases" / "not supported" / "not exercised" / VOID; "A void look is reported as void, never as 'not supported'"; never "no harm shown" for an unexercised case | RKA l.242-266; W3 l.533-534; OB 497-499, 780 |
| R11 | "pooled, not a claim" for any figure adding different kinds of question; "plumbing" marked; contaminated held-out reported as "development evidence" (S-8) | BR §0 l.64-65; W3 l.170-171 |
| R12 | Never a claim of consciousness, sentience, feelings, awareness; RA §8's ten claims never to make, including (5) "knows what it knows", (7) "learns or improves itself without citing the held-out, time-split metric that changed, with CIs", (9) "brain analogies … are evidence the mechanism works", (4) calibration outside measured domains | RA §8 l.149-166; GEN README l.61 |
| R13 | Do-not-build list: self-modifying loops changing defaults "without the frozen held-out gate, the withheld-family check, a logged diff and rollback"; fine-tuning or "dreaming" on own outputs; replayed or imagined content stored as experience; intrinsic self-correction or model self-scoring as a gate; raw novelty curiosity; active inference "as the unifying architecture" | RA §7 l.133-147; ROAD §6 |
| R14 | Model adaptation: never automatic; owner authorisation + isolated evaluation (held-out never trained on) + rollback plan; autonomous origin always refused; no weight-changing implementation ships | CL §4 l.50-58 |
| R15 | The owner's quiet switch and stop win; every background activity registers in `background.ACTIVITIES` and calls `background.allowed`; "No mechanism acquires resources, protects itself, or acts beyond what existing mechanisms may do" | ROAD §1 l.23; ADR-050 |
| R16 | Contradictions are asked, never decided (ADR-026, ADR-038); supersession stays "ask" by default | RKA §5 l.281-285; FE §5 l.292 |
| R17 | The sentence guard differential stays at 0 different; the offline digest unchanged at defaults; forward-only migrations appended last; forget and restore cover every new store; "every fix or feature has a test that fails without it" | ROAD §1 l.20, 26-27 |
| R18 | "Every result below comes from a run by the integrator. An agent's report is never the evidence." | VERIFICATION_REPORT (at `e4d17af`) l.7 |
| R19 | Corrections are dated and the original sentence kept ("the sentences above are kept as they were"); errors attributed to their author; disagreements left visible | W4 l.61-62; FE l.13, l.127-139; Appendix A.3 |
| R20 | Disclosures of everything seen: printed lines of sealed files, line counts, digests, categories told to lanes, archives containing sealed files, held-out seen more than once, rules changed after the fact | W3 §4 l.365-390; W4 §3 l.420-456 |
| R21 | Failures first on every first screen; fabrication (a wrong answer) "is the headline … whatever else holds", never averaged away | Appendix A.3; OB 507 |
| R22 | Unverified is stated plainly: "State this plainly when reporting results" (TESTING.md "What is not covered"); FE §4 lists every owner-side check; "Everything measured is synthetic" (FE §3 l.265) | TESTING.md; FE |
| R23 | Default-path identity for a default-off change (offline digest; `compare_*` scripts; an injected regression must be shown to fail) | W4 l.225-229 |
| R24 | README wording: OMNIMIND results table carries the verdict per family with numbers and "Not supported" in bold; "Each unseen set is looked at once, under a rule committed beforehand"; "Until then NeuroSciFi does not claim that hostile files are refused". (Observed: the README's Genesis row, l.53, states mechanisms and that "four waves were measured", and does not list Genesis's negative results; they live in `docs/genesis/`.) | README at `e4d17af` l.53, 716-726 |
| R25 | UI: Presence entity centrepiece, grayscale, no green, plain words | ROAD §1 l.28; owner memory |
| R26 | A rule run against its own verdict is disclosed ("Lane S shipped its rules on against the verdict its own rule returned") and reverted by a fix lane | W3 l.382-383, l.125-126 |

### 10.15 Gaps in the existing record (shown absent)

| Gap | Evidence of absence |
|---|---|
| **No backward transfer, forward transfer, forgetting rate, average incremental accuracy** in any product harness | grep of `src/neuroscifi/acceptance`, `scripts/bench_*.py`: none; RA l.103 *plans* "backward transfer" only; the only forgetting metric is `research/association_test.py` old-context forgetting (two contexts, analytic controls) (section 10.12.3) |
| Retention is one anchor, small base, binary | cycles `retention.*`: subjects right at cycle 3 with unchanged truth (base 22 / 14 subject-runs per configuration); retention family = non-regression gate at tolerance 0; `growth_retention` pass/fail (RKA §6; §3.1 B, M) |
| **No task × time accuracy matrix** needed for BWT/FWT | per-cycle series exist only with `--full-history` (section 10.12.3) |
| Transfer of knowledge evolution "**Not measured**" | BR §6.3 l.364-365; GAP row 10 "No transfer metric anywhere in the product" |
| **No multi-cycle runs beyond 14 (HO) / 16 (rate HO)** recorded; 30 and 100 never designed | `--cycles` documented "shorten"; code allows longer worlds (`cycles.py` l.854; `cycles_splits.py` l.111-113, verified) but a larger N redraws the world (rng keyed by name and seed draws `total` names first), single owner forget, cycle-3 retention anchor; 60-cycle dev runs one seed, no references (RKA l.223-225); BR §11 "held-out learning-cycle horizons beyond 14 cycles" not run |
| **No change-point worlds beyond one redraw**; no gradual drift, no recurring contexts (A→B→A), no multiple change points; no change-point detection accuracy or recovery-time metric | lane R "shift" (one redraw), lane A "shift"; calibration one-switch drift (`after_a_change`); ADR-048 change-point recalibration failed its HO gate and is off (section 10.7) |
| Resource pressure never combined with learning cycles | the gate is held open in cycles (`cycles.py` l.23-25) |
| **No confidence intervals, bootstrap or power analysis** anywhere; min visible effect = baseline sd on 3-4 seeds | section 10.11; RKA l.262-266 ("a gain below 0.105 / 0.057 cannot pass") |
| No owner who answers contradiction questions; no real interleaving of timer and worker over a day | RKA §8 l.343-346; W4 l.844-845 |
| **No human-authored or real-world test material**; one domain (latest release of fictional software); held-out "weakly independent"; no adversary that adapts to the rule; no second domain | W4 l.437; section 10.12.2; CB l.602-603 |
| No examination lane independent of the project's own lanes (OMNIMIND third round "same briefs, harness, answer format") | OB 895-899 |
| Strategy selection has no withheld world → its gate fails closed | W1 l.461; GAP row 9 |
| **No fresh sealed set** for the knowledge loop or source independence: cycle WH worlds looked at 3 times (lines 4, 5, 10), source WH twice (8, 9), counterfactual WH five times; failure categories told to lanes; WH seeds stated in docs/tests | section 10.11; W3 l.542-545, l.384-387 |
| Undated honest pages, mentions/denials, backdated pages, another system's output, edited echoes: not in any world | W4 l.649-655, l.280-294 |
| No pages naming several origins (N1 unmeasurable) | W3 l.128 |
| No real settled predictions (calibration, scenarios, strategy selection starved); no host week of shadow | FE §3 l.249-250, §6 rank 3-4; KNOWN_LIMITATIONS |
| OMNIMIND learn: 8 cycles, stable simulated preferences, no drift/retention/transfer | Appendix A.4 |
| No GPU time / energy metric in cognition harnesses | section 10.12.3 |
| Owner's question load not recorded by the source harness | W4 l.736-737 |
| Acceptance, guard differential, offline digest and cognitive benchmark not re-run on `e4d17af` itself; CI not run on it | section 10.13 |

## 11. Extension points, contracts, and what a naive MCS would duplicate

### 11.1 Where an MCS record attaches (core)

- **Schema**: append `MIGRATIONS[21]` (→ version 22). Rules (`schema.py:1-7`, `migrate` :1083-1122): one SQLite file is
  one individual; tables grouped by owning module, only the owner writes; forward-only, append-only ("never edit a
  released migration, add a new one"); each migration in its own `BEGIN IMMEDIATE` transaction, version re-read after
  the lock (second process safe), rollback on failure, newer schema refused (`Conflict`). Style since v17: `CREATE …
  IF NOT EXISTS` throughout so a hand-downgraded test file can migrate again. A migration amended while unreleased
  gets an `ensure_triggers`/`ensure_indexes` repair (:953-1080) — avoid needing one. Archives of older versions are
  migrated during restore (`checkpoints._replay`, `instance/checkpoints.py:503`), so a migration must be correct on any archived version.
  Tests: `tests/instance/test_migrations.py::test_old_file_migrates_to_current_with_data_intact`,
  `::test_a_second_process_opening_the_file_during_an_upgrade_does_not_reapply_a_migration`,
  `::test_a_failing_migration_is_rolled_back_and_leaves_no_open_transaction`, `::test_newer_file_is_refused`;
  `test_imagined.py::test_version_17_is_the_imagined_store_and_version_18_the_knowledge_tables_last` style tests pin
  the order of later migrations.
- **Evidence-side or not**: if an MCS table may name evidence/claims/knowledge (e.g. a settlement referencing
  evidence seqs), add it to `_NO_IMAGINED` *in the new migration* (the triggers are generated per table).
- **Settings**: a new `InstanceConfig` field with a `_SETTABLE` check, a safe reading of damaged values in
  `from_json` (each existing switch reads as its harmless default), `CARRIED_SETTINGS` membership, a `deletion_log`
  row per change (automatic in `set_config`), which since `2841c6c` records `by` and stated-but-unchanged choices
  (`instance/store.py:622-676`), and which a restore carries for each carried setting (`checkpoints._live_setting_rows`,
  `instance/checkpoints.py:349`).
- **Background**: any MCS consolidation session is a new `background.ACTIVITIES` entry (kind "cognition" → held by
  quiet; "maintenance" only if it starts no research, sends no query and calls no model) with its launch sites
  listed; `test_background.py` scans for unregistered sites and units.
- **Executive**: a new rule version appended to `RULE_VERSIONS` and dispatched in `_policy` as information-v1 is
  (:175-186, with fallback to rules-v1 and `rule_error`), adopted by the owner; displays go beside the decision under
  their own switch (`decision_information` pattern, :291-305) and must never change it (test pattern
  `test_the_display_never_changes_the_decision`).
- **Simulation**: `imagine.sandbox` + `_trial`; results labelled NOT_EVIDENCE; optional `imagined.record` with
  `derived_from` refs (≤ `MAX_REFS = 64`) through the WRITE_API only, after adding the module to WRITERS.
- **Evaluation**: `acceptance.cognition.register(family, name, make, components=…)` (`acceptance/cognition/__init__.
  py`): held-out split, ablation, retention suite (frozen, tolerance 0, `retention.py:1-11`), adversarial, withheld
  once with `--final`; offline (non-loopback connections refused), model calls counted.
- **Adoption record**: `improvement_ledger` (v18 :810) via `webcortex/strategies.record` (:135): capability, level 1-3,
  change, evidence run ids, generalisation, regressions, cost, reproducibility, decision retain/revise/revert, decided
  by owner|gate; append-only by trigger (`_append_only`, `_no_delete`); owner reverts carried by restore
  (`_live_reverts`). Its `promote()` gate requires a held-out gain ≥ pre-registered `MIN_EFFECT`, a reward-hacking
  check, retention not worse, and a main-session withheld run recorded in `docs/quality/evidence/genesis_final_uses.
  jsonl` (`strategies.py:15-24`); strategy selection itself "fails closed" (`FINAL_EVALUATION.md:250-251`).

### 11.2 Contracts new code must honour (core)

| Contract | Source | What it means for MCS |
|---|---|---|
| Beliefs computed on read | ADR-006; `beliefs.py:25-27` | No stored posterior, no learned belief state; plasticity of beliefs = versioned parameters read by `_assess`, or nothing. |
| One writer per table | `schema.py:3-4` | MCS writes only MCS tables; reaches beliefs/graphs/executive through their APIs. |
| `store.write()` + `require_write_allowed` | `instance/store.py:288, :820` | every MCS write honours regulation (and pauses with it). |
| State version once per logical change | `bump_state_version` | so self-description/consistency and restore ordering keep working. |
| Deletion log for settings and forgets | `set_config`, `_remove` | an MCS parameter change by the owner is a logged setting. |
| Forget propagation + checkpoint stale + restore replay | section 8.4 | including replay references, derived statistics, eligibility. |
| No private name in permanent records | `root_digest`, `_SCRUB_TABLES`, strategies.py:28-31 | profiles keyed by scope must be scrubbable or digest-keyed. |
| Quarantine | section 7.10 | MCS simulations never feed evidence; executive/beliefs never read imagined. |
| Owner authority | quiet, owner-only settings, owner confirm for relearning, owner adoption of rule versions | MCS proposes; the owner (or an existing gate) disposes. |
| Immutable evaluators | scoring rules, retention suite tolerance 0, benchmark package isolation | MCS cannot modify the gate, the rules, the retention baseline or the harness. |
| Display never changes behaviour | information display, precision report, `broadcast` "log" | the natural first stage for every MCS mechanism ("shadow"). |

### 11.3 What a naive MCS would duplicate

In the core:

| Naive MCS piece | Already exists | Reuse instead |
|---|---|---|
| `mcs/predictive.py` with its own prediction table | `web_predictions` (criteria, probability, deadline, outcome), imagined outcome slot, change-detector questions + `changepoints` | a core prediction-settlement record only where none exists (core forecasts, change alarms' settlement *as data*), linked by id, computed-on-read scores |
| `mcs/evaluation.py` | `acceptance/cognition` harness + retention suite + withheld protocol; graph gate | register MCS mechanisms as benchmark mechanisms |
| `mcs/lifecycle.py` adoption records | `improvement_ledger` levels 1-3 with gate/owner decisions and restore carry | extend with an MCS capability; keep the no-free-text rule |
| `mcs/executive.py` | executive rule versions + information display | a new rule version / display, owner-adopted |
| snapshot/sandbox code | `imagine.sandbox`, acceptance `sqlite backup` pattern | reuse `sandbox` (bounded) |
| `mcs/telemetry.py` | internal-state record + jsonl history, self-description, readiness | add fields there |
| `mcs/homeostasis.py` resource checks | write regulation, `resources.policy.background_gate`, quiet, ACTIVITIES | register activities; read the gate |
| `mcs/provenance.py` | `provenance.py` kinds, quarantine triggers, web own-text provenance (ADR-067, off) | extend the vocabulary only if a new kind is needed |
| `mcs/episodic.py` | evidence journal (fast, TTL 7 d) + consolidated readings (slow, lossless) | episodic *references* by seq/id, never copies (directive §14 "do not duplicate raw personal data") |
| `mcs/consolidation.py` | `governance.sweep` consolidation | keep that name for ADR-044; MCS "consolidation evaluation" is a different thing (generalisation), name it apart |

In the Web Cortex:

| MCS concept (directive section) | Already in webcortex | Naive duplicate to avoid |
|---|---|---|
| Prediction records with target, horizon, criteria, probability, outcome (§8) | `web_predictions` (schema.py:469-484: `knowledge_id`/`hypothesis_id`, `expectation`, `criteria`, `probability`, `check_after`, `deadline`, `outcome` confirmed/error/inconclusive, `detail`); `web_hypotheses` (:456-466) with origin/status; `web_claim_links` prediction -> observation -> error -> revised_to edges (:486-498) | a second `mcs_predictions` table for web facts; a second settlement routine |
| Calibration, Brier, reliability bins (§8, §19) | `evolution` calibration snapshots (`web_metrics` kind `calibration`, `CALIBRATION_BINS=10` evolution.py:45), per-kind recalibration (`RECALIBRATION_*` evolution.py:728-741), `monitoring_calibration.json` (monitoring.py:55), `readiness.py` (how far each fitted map is from enough real data) | a separate calibration store or metric definition |
| Cognitive deficiency registry (§6) | research opportunities = `web_hypotheses` with origin insufficient / conflicting / temporally_unresolved / disputed / not_evaluated / gap / prediction_error (schema.py:458-459); re-check marks `web_rechecks` with reasons premise_superseded / contradicted / forgotten / prediction_failed / idle / reflection (premises.py:41-42); reflection reports `web_reflections` (sections learned / failed / assumptions / missing / strategies, reflection.py:49); per-answer monitoring weaknesses (`report.monitoring`); held reasons in `consolidate` summaries | a registry that copies statements, keys or URLs out of these tables (a forget would then miss it) |
| Learning progress / expected vs realised gain (§6, §7) | `curiosity.progress` (curiosity.py:125-141) over `web_feedback.info_gain`; `autonomy.settle` (autonomy.py:354) records expected vs realised per autonomous task | a second progress estimator. Note the existing one is self-referential (entropy change of the system's own posterior); MCS needs an **externally settled** progress signal, which only settled predictions, owner decisions and benchmark ground truth provide |
| Strategy selection / metaplastic gate (§7 Level 2-3) | `strategies.py`: Thompson sampling over research modes from external outcomes, gated by the improvement ledger, owner revert with coded reasons (`REVERT_REASONS` strategies.py:57), levels 1-3 named and level 4 (weights) out of scope (strategies.py:51-54) | a second promotion ledger or a second gate. The ledger, `MIN_EFFECT`, the withheld `--final` rule and revert are the existing Level-3 evaluation pattern |
| Bounded parameter update `theta = project(theta + delta)` (§13) | `evolution.update_research_policy` (evolution.py:1216-1241): step <= `POLICY_STEP` 0.1, inside `POLICY_BOUNDS` (0.5, 1.5), only with >= 5 sources, snapshot holding the previous weights, `revert_research_policy` (:1244-1256) | a new update rule without snapshot/revert |
| Model-weight adaptation prohibition (§7) | `evolution.model_adaptation_guard` (evolution.py:1264): refuses without owner authorisation, isolated evaluation plan and rollback plan; always refuses autonomous origins (`AUTONOMOUS_ORIGINS` :1261); test `test_evolution.py::test_model_adaptation_needs_authorisation_isolated_evaluation_and_rollback` | any MCS path to weights |
| Replay / rehearsal (§9) | `recheck.py` calls itself "the useful part of 'replay'" (recheck.py:1): re-verification of held knowledge by importance x staleness x dependents x futility, through `autonomy.admission(path="recheck")` | a replay scheduler that re-reads or re-counts held evidence (it would count repeated exposure as corroboration, forbidden by §9) |
| Reconsolidation of conflicting knowledge (§9) | `consolidate` contradiction path (`_contradict` :1488, `_contested_against` :1699), versioning with `superseded_by`/`valid_until`, `supersession-v1` rule + `knowledge.revert`, premise marks | a second revision lineage |
| Monitoring / metacognitive record per answer (§6) | `monitoring.assess` + `depth` (orchestrator.py:2789-2808), stored in `web_tasks.result.monitoring` | a parallel per-answer record |
| Arbitration between background mechanisms | `arbitration_record` (config.py:250): decision event naming the loser and the rule | an MCS arbitration log |
| Salience / attention | `salience.py` record (on) and `salience_attention` (off) | a second salience score |
| Self-description / telemetry | `self_description.py`, `internal_state.py`, `readiness.py`, `evolution.metrics` (evolution.py:948) | a separate telemetry store for the same counts |
| Provenance kinds (§2, §14) | `provenance.py` five kinds + quarantine; `evolution.PROVENANCE_KINDS` | new kinds for MCS records instead of PREDICTION / SIMULATION / INFERENCE |

In the runtime:

| If MCS built naively … | It would duplicate | Integrate instead through |
|---|---|---|
| an `mcs/telemetry.py` status record | `internal_state.snapshot` (fields with source/at/age), `self_description.build` (one read transaction, guarded fields, three scopes, `short()`), `readiness.report` | a new guarded section `mcs` in `self_description._build` (owner scope full; agent scope envelope; family scope counts only) and, for host-condition numbers, new `_field`s in `internal_state.snapshot`; bump schema versions only if a field changes meaning |
| an `mcs/homeostasis.py` resource monitor / scheduler | `resources.monitor.sample`, `policy.background_gate`, `autonomy.admit`, the worker/timer | call the four checks of section 6.9; register activities in `background.ACTIVITIES`; run in the timer pass (`nsf web tick` / start_cli loop) or a new unit registered in `UNITS`, never inside the research worker's claim loop |
| an MCS settings file or table | `InstanceConfig` + `_SETTABLE` + `set_config` + deletion log + `CARRIED_SETTINGS` + `setting_problems` | new `InstanceConfig` fields (default off), validators, CLI flags in `nsf config`, carried by restore where the owner's choice must survive |
| an MCS change log / versioned revisions | `improvement_ledger` (append-only, level, evidence run ids, regressions, decided_by owner/gate) and `strategies.gate/promote` (preregistered MIN_EFFECT, held-out, reward-hacking arm, retention suite, withheld final use) | extend the ledger's capabilities (and, if needed, a migration that widens `level` semantics) rather than a second ledger |
| an MCS sandbox | `imagine.sandbox`, `checkpoints.restore(dest)`, `guarded` child | wrap them; add the missing network restriction once |
| an MCS presence channel | `presence.activity.track(publish=)`, aggregator row sources | a real job row + one new aggregator source, or `track()` around the work |
| an MCS outcome counter | `readiness.report` learners, `web_predictions`, `strategies.outcomes` | add MCS learners to readiness with their minimum read from their module |
| an MCS benchmark harness inside the product | `acceptance/cognition` (MEASUREMENT_ONLY, imported by nothing) | keep evaluators there or in a sibling measurement-only package, listed in `MEASUREMENT_ONLY` |
| an MCS shadow mode | ADR-058's pattern (decide as off, record after, never raise, settle later, preregistered GUIDE) | copy the pattern for any adaptive policy MCS proposes |
| an MCS API server | console ROUTES, Pocket RESEARCH, MCP self_status | routes in the console only; Pocket/MCP via self-description scopes |


### 11.4 Integration contracts proposed by the audits (inputs to the design, not decisions)

1. **Read-only outcome feed.** MCS reads settled outcomes from `web_predictions` (outcome, probability,
   checked_at), owner decisions (`web_knowledge.status` transitions via `knowledge.decide`, `pending` resolutions,
   `web_feedback` `owner_choice`), strategy outcomes (`strategies.outcomes`, external reward only) and calibration
   snapshots. It never reads `web_strategies` `mode:*` as reward (self-reported, strategies.py:7) and selects
   `web_strategies` rows by name prefix only (`emitted:*` fingerprints share the table, emitted.py:23-31).
2. **Deficiency = pointer, not copy.** A deficiency record names (kind, id) of an existing record (hypothesis,
   re-check mark, prediction, task, benchmark run id) plus numbers. No statement text, key, URL or objective. Then a
   forget of the referenced row can delete/mark the deficiency by primary key, as `premises.purge` does for
   premises (premises.py:344) and `emitted.forget_task` for fingerprints.
3. **Adaptation through registered settings.** A registered parameter is either an existing `WebConfig` field
   (validated by `state._validate`, logged with `by=` in `deletion_log` kind `web_setting`, state.py:289-329,
   recovered by `setting_problems`) or a new field added the same way. An MCS-applied value is written with
   `by="mcs:<proposal id>"` (<= 64 chars) so the owner's own later change wins and is distinguishable
   (`store.last_setting_change`, used by `nsf setup` to keep owner choices: ADR-082 additions). Bounds are declared
   once, in `_validate`, outside the candidate. Module constants (classes E and X in section 2.13) stay constants.
4. **Promotion through the improvement ledger.** Level-3 evaluation re-uses `strategies.gate` / the improvement
   ledger (preregistered `MIN_EFFECT`, withheld `--final` run, owner revert with coded reasons). A new MCS
   mechanism gets a new `CAPABILITY` name in that ledger, not a new ledger.
5. **Background work through the one admission rule.** Any MCS background activity (consolidation session, replay,
   evaluation) is a registered background activity held by quiet, charged to the daily autonomous allowance, and
   admitted by `autonomy.admission` (section 6.5); it never starts web tasks except through `orchestrator.submit` with
   an autonomous origin.
6. **Experiments on snapshots only.** Candidate evaluation runs on isolated copies (the acceptance harnesses in
   `src/neuroscifi/acceptance/cognition/` already build individuals per world/seed: `cycles.py`, `sources.py`,
   `integrated.py`) and never on the owner's file; sealed withheld worlds follow the existing ledger-line protocol.
7. **Evidence path untouched.** MCS never writes `web_knowledge`, `web_claims`, verification states or
   independence marks; knowledge changes only through `consolidate.run` and `knowledge.decide` (ADR-055: "a
   knowledge item changes only through the evidence path", config.py:188-189). A new provenance mechanism enters
   as a claim `flags` mark stamped at read time and dropped on load when its setting is off (the
   `origin_grouping` / `source_derivation` pattern, `state.claim_from_row(row, settings)`), behind an OFF setting,
   with independent review before it may affect admission (directive §11).
8. **Provenance kinds.** MCS proposals, simulated comparisons and model-written rationales are PREDICTION /
   SIMULATION / INFERENCE (provenance.py); anything quarantined goes to the imagined store only.
9. **Forget/restore.** Every new MCS table is enumerated in the forget cascade and the restore replay (section 8),
   keyed so a task / knowledge / source / own-text forget reaches it, and holds numbers or ids only.

Proposed contracts (for the synthesis step; not decisions):
- **C-ADMIT** `mcs.admission(db, db_path, activity, budget, now) -> {"allowed": bool, "why": ("quiet"|"audio"|"memory"|"forecast"|"writes"|"budget"|None), "reason": str}` composed only of `background.allowed`, `policy.background_gate(record=True)`, `store.write_allowed`, and a declared per-activity budget; called before start and at every step (`check()` pattern of orchestrator `_Run`).
- **C-JOB** an MCS job row with fenced lease (holder = host digest/pid/start time as orchestrator), checkpoint JSON, `cancel_requested`, terminal states incl. `partial`; Presence reads it like `graph_leases`.
- **C-ISOLATE** experiments read only `imagine.sandbox` copies (or a restored file) inside a `guarded`-style child with rlimits and, new, no network; the child returns a bounded JSON verdict; the evaluator module lives outside the candidate surface (measurement-only package rule + a scan test).
- **C-SURFACE** owner: `nsf mcs ...` (read-only first) + console view; agent/family: self-description sections only; Presence only for rows that exist; no MCP tool unless the owner changes the frozen tool test.

## 12. Where the audits disagree, and what is true

Each disagreement was checked in the source at `3beb6b7` (and at `e4d17af` where the difference matters).

| # | Disagreement | Checked | What is true |
|---|---|---|---|
| 1 | The core audit's summary said the predict → settle → learn chain is "broken in seven places"; its own table lists nine (B1-B9) | the table has nine rows, each with its evidence (section 1.3) | **nine** |
| 2 | The Web Cortex audit said `background.ACTIVITIES` has 21 entries; the runtime audit said 20 | the literal (`background.py:50-126`) parsed at `3beb6b7` (the file is identical at `e4d17af`): 20 entries, 9 cognition, 8 maintenance, 2 delivery, 1 owner. The 21-entry list omitted `voice.sweep` and `pocket.upkeep` from maintenance and did not add to 21 either way | **20** (the runtime audit) |
| 3 | The Web Cortex audit said MCS work that creates no web task is invisible to the launch scan unless the entry sets are extended; the runtime audit said the wider scan `tests/test_launch_sites.py` would catch it | both scanners exist. The research-task scanner sees only `ENTRY_MODULES = {"autonomy": {"idle"}, "scheduler": {"tick", "work"}}` and `ENTRY_ANYWHERE` (`tests/webcortex/test_background.py:415-416`). The wider scanner catches threads, processes and waiting loops (`tests/test_launch_sites.py:307`), so it does not see a plain function called from an existing pass | **both, in part**: registration, a driver and both scanners are needed |
| 4 | The improvement ledger is "implemented and disabled" (core and runtime audits) or "implemented and empirically supported, as an audit mechanism" (Web Cortex audit) | the table and its triggers are live and tested (schema 18); what is disabled is strategy selection, whose `active()` needs a `retain` row (`webcortex/strategies.py:173-180`) | **two rows**: the ledger is supported as an audit mechanism; strategy selection is disabled |
| 5 | The research loop is "implemented but experimentally limited" (Web Cortex audit) while the record's verdict for learning is "no measured gain" (record audit) | both quote the same figures | **both**: the loop as a mechanism is limited; the capability "improves across cycles" is unsupported by current evidence |
| 6 | The core audit rated the reading error "risk H: do not register, or only with a new owner-authorised mechanism"; the scientific assessment recommended adopting per-scope forgetting, hazard and outlier parameters | `_bernoulli` (`instance/beliefs.py:317`) reads module constants; the hidden variables are bits, not rates | settled by the programme's rulings (v3): the first adaptive mechanism is the per-scope **reading error only**, versioned, with the unprofiled path today's arithmetic; change sensitivity is a later, separate mechanism. See [CAPABILITY_MATRIX.md](CAPABILITY_MATRIX.md) and [ARCHITECTURE.md](ARCHITECTURE.md) |
| 7 | Baseline figures: the record audit gives 9,450 passed / 22 skipped and 236 browser tests for the tree merged as `e4d17af`; the state record gives 9,494 / 22 and 237 / 1 for the files round before its merge, and 9,506 / 22 and 238 / 1 on the tree of `3beb6b7` | different trees | none of them is the MCS baseline until [BASELINE.md](BASELINE.md) pins it |
| 8 | The runtime audit's console line numbers (`ASSETS` :49-55, CSP :57-62, Host/Origin :811-818, token :820-824, `handle_method` :826-863) | at `e4d17af` itself `ASSETS` was at :44, the CSP at :65, `handle_method` at :831; at `3beb6b7` one route was added at :754 | corrected in section 9.6 to `3beb6b7` (the audit's numbers were already off at `e4d17af`) |
| 9 | The `set_config` call in `nsf config`: `instance/cli.py:244` (core audit) or `:243` (runtime audit) | `:243` at `e4d17af`; `:244` at `3beb6b7` (the round added lines there) | `:244` |
| 10 | The damaged-quiet reading: `store.py:169-170` (Web Cortex audit) or `store.py:165-168` (runtime audit) | `from_json` (:154) turns a non-boolean `quiet` into `True` at :169-170 | `:169-170` |
| 11 | The own-text replay in a restore: `checkpoints.py:642-645` (Web Cortex audit, section on epistemic records) or `:607-608` (same audit, restore order) | `emitted.replay` was at :608 at `e4d17af`; it is at :665 at `3beb6b7` | `:664-665` |
| 12 | `background.allowed`: `:215-222` (runtime audit) or `:217-223` (Web Cortex audit); `MEASUREMENT_ONLY` `:194` or `:195` | `def allowed` at :217; `MEASUREMENT_ONLY` at :194; `UNITS` at :197 | `:217-223`, `:194`, `:197` |
| 13 | `form_learning`: "off by default ... nobody has turned it on" (the record audit at `e4d17af`) | at `3beb6b7` the built-in default is still "off" (`instance/store.py:145`), and `nsf setup`'s step "files" sets it to "record" and turns console upload on (ADR-083; `setup_cli.py`'s files step) | both, for different installs: a bare individual has it off; a standard install has "record" (never "apply") |
| 14 | `checkpoints._live_setting_rows` and `store.set_config(..., by=, stated=)` were described by the core audit as uncommitted working-tree changes | committed in `2841c6c`: `_live_setting_rows` (`instance/checkpoints.py:349`), `_WHO = ("by", "stated")` (:367), `set_config` (`instance/store.py:622`) | in force at `3beb6b7`: an MCS owner setting placed in `CARRIED_SETTINGS` gets the "who changed it" carry |
| 15 | `docs/web-cortex/MONITORING.md:102-103` for the alarm precision 0.91 / 0.67 / 0.68 | the figures are on line 104 (the report's description runs 101-104) | `MONITORING.md:101-104` |

## 13. What could not be determined

Said rather than guessed, by each audit:

In the core:

- Whether any real individual on the owner's machine has non-trivial evidence volumes, confirmed changes or answer
  counts (the live file was not opened, by rule). Every figure here is from tests, docs or a scratch individual.
- Whether the alarm-precision figures (0.91/0.67/0.68) were taken at the current `CHANGE_THRESHOLD` and window — the
  doc does not say which commit; the audit assumed the shipped constants.
- How `nsf setup` (ADR-082/083: "turns research on its own on", form learning "record") changes the *live* defaults
  of the instance settings listed in section 2.12; the `InstanceConfig` defaults above are code defaults, not the installed
  configuration.
- The test suite was not run (by rule); test names are cited as pins, not as passing evidence at this commit.

In the Web Cortex:

- Whether any live individual has reached 20 settled forecasts of a kind (would switch the ADR-046 map from the
  identity): needs the owner's database, not read by rule. `nsf readiness` (readiness.py:197-249) reports it.
- `official_source` (claims.py:1410-1421) lets any non-adversarial host whose site label equals the subject's name
  act as the subject's authority for stable/historical statements; no test probing a look-alike host was found.
  Uncertain whether reachable in practice.
- Inferred from code, untested: (a) forgetting an autonomous task frees its share of the rolling `daily_autonomous`
  allowance (counted from `web_tasks` rows; the D4 ledger still binds); (b) restoring an archive taken while autonomy
  was on brings back `autonomous=true` and its enable record (only `tick_admission` of the web settings is carried).
- The autonomy priority `WEIGHTS` and curiosity `IMPORTANCE` were never measured separately against a simpler
  order; their contribution is unknown (only the aggregate loop vs round-robin is measured).
- The intent classifier (mode, freshness, needs_web) is deterministic and tested, but the audit found no held-out
  measurement of its decisions in this package; how often a wrong mode costs evidence is unknown.
- Whether the reasoning guard's rejection rates or memory-gate refusals carry information usable as a learning
  signal: they are logged per task and never aggregated; no measurement found.

In the runtime:

- Whether the owner has run predictive regulation in shadow on the live host since 2026-11-24 (live state folder off
  limits). The repo says no host week exists.
- Whether `strategy_selection` has a `retain` row on the owner's individual (live DB off limits); in the repo it is
  "off until promoted" (strategies.py:15-17).
- Whether a Python-side test enforces vocabulary parity between `aggregator.ACTIVITIES` and `contracts.mjs`; none
  found by grep.
- Real interactive latency under a concurrent CPU-heavy NumPy job on GB10 (never measured; all contention figures
  are GPU/model contention).
- Whether `RLIMIT_AS` behaves on GB10 for CUDA processes (only exercised for the CPU decode child).

In the experimental record:

- Runtimes of `compare_source_derivation.py`, `cost_source_derivation.py`, `guard_differential.py compare`, and of a
  30- or 100-cycle run (the harness lane's extrapolation: minutes; not measured).
- How many of the 108 / 107 rows admitted by the own-text rules on the WH source look are false ("not in the
  analysis file", W4 l.722).
- The order of rule and run for OMNIMIND held-out (stated by the docs as "cannot be verified from git").
- The commit of the ADR-046 calibration selection rule (the ADR says "fixed before the run", no commit).
- Whether `scripts/analyse_wave4_looks.py` (58 lines, added after the validation) is covered by any test (W4 l.455-456
  says no validation run covers it).
- The cause of seed 2704's move (W3 §3.8; "stays untraced", W4 l.851).
- Any duration for `scripts/e2e.sh` at 236 tests.

## 14. References checked

The four audits cited lines at `e4d17af`. For this document 255 cited references were read in the source at
`3beb6b7`: 186 matched as cited and 69 were corrected. Of the 69, 50 had moved because the files round (`2841c6c`)
added lines to the file, and 19 were already wrong at `e4d17af` (marked "audit" below). Every correction is applied
in the text above.

| File | Cited (at `e4d17af`) | At `3beb6b7` |
|---|---|---|
| `instance/store.py` | `create` birth encoder :681-685; `inventory` :839, development counters :858-859; `write_allowed` :748 (fixed damage :757-759, storage :762-767, thermal :768-773); `require_write_allowed` :777/:778; `_hottest_zone` :735-745; `regulation` :794; `set_config` :597-637, its deletion-log row :628-631; `from_json` :150-168; damaged quiet :165-168 (audit) | :724; :881, :900-901; :790 (:800-802, :806-811, :812-816); :820; :779; :836; :622-676, :660-664; :154-170; :169-170 |
| `instance/checkpoints.py` | `restore` :164; `CARRIED_SETTINGS` :209-213; `_snapshot` :227; `_live_reverts` :364; `_replay` :451 and :451-665; `migrate(copy)` :474; tick admission :498-518 and :498-501; ledger reverts :519-529; `sqlite_sequence` :553-558; `emitted.replay` :607-608 and :642-645 (audit); `replay_web_forgets` :611; imagined replays :641-646; `REWRITABLE_KINDS` :676 and :676-679; `replay_scope_forgets` given without its call site | :169; :214-218; :232; :390; :480 and :480-724; :503; :555-575 and :555-558; :576-586; :610-615; :664-665 (both); :668; :698-703; :733 and :733-736; `governance.py:518`, called at :640 |
| `webcortex/state.py` | `set_config` :289-318; `record_mode_outcome` :709-721, :709-722, :707-719, :709-731; `claim_from_row` :571-586 | :289-329; :720-732, :720-733, :718-730, :720-742; :582-597 |
| `instance/cli.py` | `set_config` call :243; `nsf self` :275-278 | :244; :277-281 |
| `webcortex/cli.py` | `--forget-own-text` :297; worker SIGTERM :1030-1052 | :299; :1035-1056 |
| `setup_cli.py` | `_autonomy` :860-881; `background_priority` :293-296 | :871-891; :304-307 |
| `console/server.py` | `ASSETS` :49-55 (audit); CSP :57-62 (audit); Host/Origin :811-818 (audit); token :820-824 (audit); `handle_method` :826-863 (audit); body rules :868-911 (audit); no access logs :771-772 (audit); POST sweep :921 (audit) and :919-924; `ROUTES` :689-758; upload routes :751-753; `Permissions-Policy` :58-59 (audit) | :44-59; :64-65; :818-824; :830; :832; :880-918; :775; :924 and :921-924; :689-761; :751-754 (cancel added); :63-64 |
| `console/artifacts.py` | `activity.track` :602, :714 | :615, :743 |
| `background.py` | `allowed` :215-222 (audit); `RUNNERS` :129-162 (audit); `FORWARDERS` :168-190 (audit); `MEASUREMENT_ONLY` :195 (audit); `UNITS` :198-205 (audit) | :217-223; :129-163; :169-189; :194; :197-204 |
| tests | `tests/test_stack_setup.py:323-341`; `DRIVERS` `tests/webcortex/test_background.py:380-383` (audit); `ENTRY_MODULES` / `ENTRY_ANYWHERE` :416-417 (audit) | :324-342; :379-383; :415-416 |
| documents | ADR-082 `adr.md:7231-7232`, `:7243-7246`; `MONITORING.md:101-104` (audit) | :7233-7234, :7245-7248; :101-104 |

Matched as cited (186): `instance/beliefs.py` 26 (lines 57, 58, 60-64, 66, 67, 70, 72, 88, 317, 579, 616, 700, 800,
817, 837, 839, 895, 897, 900, 1088, 1101, 1289); `instance/executive.py` 9 (45, 46, 115, 273, 377, 475, 485, 502,
550); `background.py` 11 (11, 42-43, 46, 50-126 with its count, 129, 169, 194, 197, 207, 217, 275); `instance/store.py`
29 in the unchanged part (34, 48, 61, 72, 73, 75, 78, 89, 102, 115-117, 127-129, 133, 140, 145, 169-170, 254, 288,
353, 374, 384, 395, 410, 421, 564); `console/server.py` 10 (33, 37, 97, 152, 162, 238, 322, 414, 650, 689);
`webcortex/` 41 (claims 65, 99, 100, 1192, 1410, 1428, 1667; consolidate 302, 615, 1164, 1208; emitted 20, 84;
strategies 50, 52, 173, 220; evolution 683, 740, 1220, 1264; config 95, 128, 171, 186, 205, 261, 300; predictions 27,
149; scheduler 67, 401, 509; autonomy 65, 69, 299, 707); other `instance/` modules 27 (imagine 73, 117, 203; schema
35, 469, 807, 940, 1083; recall 19; forecast 35, 150; graphs 157, 287, 458; learner 23; information 41, 121;
governance 40, 119, 144, 328, 518, 709, 1038, 1252, 1316, 1614); `resources/` 5 (policy 7, 202; monitor 57, 551;
forecast 35); top-level modules 11 (`internal_state.py` 39, 181, 196; `self_description.py` 677, 954; `provenance.py`
62; `broadcast.py` 47; `presence/aggregator.py` 35; `artifacts/guarded.py` 1; `lab/profile_device.py` 1); tests 16 in
`tests/webcortex/test_background.py` (386, 392, 399, 415, 434, 499, 533, 557, 586, 594, 613, 627, 636, 650, 682, 697),
`tests/test_launch_sites.py:307`, `tests/webcortex/test_imagined_quarantine.py:117`, `tests/webcortex/test_state.py:17`,
`tests/test_stack_review_fixes.py:232, 274`; ADR lines 2236-2240 (learning progress 0.139 → 0.126). The count of
`background.ACTIVITIES` (20: 9 cognition, 8 maintenance, 2 delivery, 1 owner) was taken by parsing the literal.

Not re-checked here: line numbers inside documents other than those listed (the Genesis, quality and OMNIMIND
documents did not change between the two commits, except `docs/omnimind/*` wording of the `form_learning` default and
`docs/quality/VERIFICATION_REPORT.md`, one line), and test line numbers other than those listed.


## Appendix A. OMNIMIND: results, evaluation protocol, reporting rules

Sources read: `docs/quality/OMNIMIND_BENCHMARK.md` (OB), `docs/quality/OMNIMIND_BENCHMARK_FORMS.md` (OBF),
`docs/quality/PREREGISTRATION_D1.md`, `docs/omnimind/FINAL_REPORT.md` (FR), `docs/omnimind/BENCHMARKS.md` (BM),
`docs/omnimind/RECURSIVE_KNOWLEDGE_VALIDATION.md` (RKV, read at `e4d17af` via `git show`),
`docs/omnimind/COGNITIVE_GAP_ANALYSIS.md` (GAP, skimmed), `docs/quality/evidence/omnimind_heldout/README.md` (HO),
ADR-073/075/077/078/080/081 sections of `docs/architecture/ARCHITECTURAL_DECISIONS.md` (cited by section title, since
that file then had uncommitted edits and its line numbers could shift). `omnimind_looks*/` have no README; their result files
were not opened (only the ledger's metadata fields were counted). No `withheld*` file was opened.

**Defaults at `e4d17af` and at `3beb6b7`.** At `e4d17af` the OMNIMIND defaults were: console view
`console_artifacts` ON; `console_artifact_upload` off; `form_learning` = `off` (`src/neuroscifi/instance/store.py:145`);
external readers off. ADR-083 did not exist at `e4d17af`; it is committed at `3beb6b7` (merged from branch
`files-on-by-default`): `nsf setup` turns console upload on and `form_learning` to `record` (never `apply`), and RKV,
GAP and the omnimind README say "off in a bare individual, record after `nsf setup`". The built-in default is still
`off` (`instance/store.py:145`). FR, BM, OB and OBF did not change. Figures are unchanged; only the default wording
is.

### A.1. Inventory: negative, void, limited, not supported (OMNIMIND)

Outcome vocabulary (OB §"The three outcomes", lines 59-103): right / abstained ("cannot" or "refused") / **wrong =
fabrication, "reported on its own and never averaged away"** / failed (crash, hang, memory past bound, write outside
dir). Look words (OB lines 497-499): "supported on unseen cases" / "not supported" / "not exercised" / VOID.

#### A.1.a Results on withheld (unseen) data — the decisive record

| # | mechanism (family) | data | comparison groups | numbers | verdict as worded | default at `e4d17af` | source |
|---|---|---|---|---|---|---|---|
| W1 | identification of disguised/unknown files (`unknown`) | withheld split 1, 111 tasks, look on `55f89be` | `today` | 107 right / 1 cannot / **3 wrong** / 0 failed | "**not supported: 3 wrong answers** (disguised or unknown files answered falsely)" | product path (owner commands) | FR 276; OB 440ff |
| W2 | hostile-file refusal (`hostile`) | withheld 1, 35 tasks, `55f89be` | `today` | 32 / 0 / **3** / 0 | "**not supported: 3 hostile files answered instead of refused; 'hostile inputs refused' does not hold**" (8 constructions of 7 classes no earlier split had) | product path | FR 278 |
| W3 | relater (`cross`) | withheld 1, 78 cases, `55f89be` | always_consistent 39 of 78, 0 twins; today 0 answered | 48 right / 24 cannot / **6 wrong**; correct-of-answered 0.889; twins 21 of 39; image_caption answered 10 of 10, right 5 | "**not supported**" (6 > 2; 0.889 < 0.95; 48 < 58.5; twins 21 < 26; one kind with 5 wrong); image_caption "no better than a coin" | verdicts then stored as links | FR 301-314; ADR-077 addition "the relater's withheld look" |
| W4 | form planner (`forms`, frozen `4388f4d`) | withheld 1, 150 cases | shape_only 0.480; always prose 0.440 | good 0.687, gof 0.927, bad 0.073, 0 violations; words slice 35 of 52 (vs 18, 27); pairs 20 of 40 (vs 14); twins 11 of 25 (vs 0) | "**VOID by the rule (two controls were not run); the figures are reported as measured and establish nothing under the rule**" | owner commands/console only; not on answer path | FR 287-299; OBF ~300 |
| W5 | form learner (`learn`, per-key majority), SIMULATED people | withheld 1, 6 people x 10 seeds | planner alone 0.440/0.448; never_learns 0.444/0.454; key_majority 0.831/0.756; oracle 0.891/0.894 | late/all 0.713/0.656; gains 0.273/0.208 vs thresholds 0.088/0.039; **0.118 below key_majority** late | "**VOID by the rule (two controls were not run)...**"; "better than a majority rule" not claimed | `form_learning` off | FR 316-327; RKV (e4d17af) lines ~19-22, 77-84 |
| W6 | `unknown` after fix wave O-2 | withheld split 2, 171 tasks, look on `ae6120f` | today 25/145/0/1 | 158 right / 8 cannot / **5 wrong** / 0 failed | "**not supported** (the rule requires 0 wrong)" | | FR 358-362; OB 704-708 |
| W7 | `hostile` after O-2 | withheld 2, 62 | today 4/56/1/1 | 51 refused, **11 answered instead of refused**, 0 failed | "**not supported**; 'hostile inputs refused' does not hold"; no per-class breakdown, "classes cannot be named" | | FR 361; OB 716-717 |
| W8 | relater after O-2 | withheld 2, 98 (80 decidable, 18 undecidable) | always_consistent/inconsistent 40 of 98; today 18 of 98 | 65 right; 48 answered, **1 wrong** (0.979); "cannot" 18/18 undecidable; decidable **47 of 80** (needs 60); twins 23 of 40 (needs 27) | "**not supported**: it no longer guesses, but ... declines too much to count as working"; 3 new kinds 0 answered: "not exercised" | | FR 362-367 |
| W9 | `hostile` after O-3 | withheld split 3, 72 constructions / 44 classes, look on `3427801` | today 1/68/1/2; refuse-everything 72 of 72 by construction (not run) | 70 refused / 0 / **2 answered** / 0; `checksum_damage` 1 of 3, `inject_new_carriers` 1 of 4 (both in no public split) | "**Hostile files: NOT supported**"; "Hostile inputs refused" does not hold; "**not diagnosed**: the file stays sealed" | | FR 18-27, 651-668; OB 951-1003 |
| W10 | `unknown` after O-3 | withheld 3, 207 tasks (floor 27) | today 27/180/0/0; refuse-everything 27 (not run) | **207 / 0 / 0 / 0**; disguised 129 of 129; truly unknown 78 of 78; 0 false ids of 51; right − 27 = 180; threshold ≥ 190 | "**supported on unseen cases**" "at `3427801` only, on a third sample written the same way as the first two, in the third round of fixing against the same families" (part C) | | FR 663-668; OB 1005-1018 |
| W11 | cross on split 3 | withheld3_cross.py, 112 cases | — | not looked at | relater "**not supported**"; `withheld3_cross.py` "**unlooked and unspent**" | relater verdicts display-only (ADR-081) | OB 871-875, 1023-1024 |

Seven-family totals, first withheld look: **629 right / 17 cannot / 6 wrong / 0 failed of 652** (today: 72 right, 2
wrong, 3 failed) (FR 281). FR 283-285: "These six wrong answers are the most important result of the looks ... the
system fabricated (the unknown family) or failed to refuse (the hostile family), which it never did on development or
held-out."

#### A.1.b Held-out (once each; rules in an untracked log) — negative or limited

| # | mechanism | numbers (held-out) | rule written before (HO) | verdict as worded | source |
|---|---|---|---|---|---|
| H1 | planner `c5d3230`, 138 cases | good 91 (0.659), gof 0.920, bad 0.080 (**1 violation**); dev 0.850; words slice 16/34 vs shape_only 14/34 (+0.059); pairs 3/18 vs 8/18; twins 2/10 | beats refs iff good ≥ 0.600 AND bad ≤ ref AND too_much ≤ ref AND violations = 0; overfit iff dev − HO > 0.15; words iff slice ≥ +0.15 AND pairs/twins > shape_only | "beats the references": **NO**; "overfit to development": **YES** (0.850 − 0.659 = 0.190); "learned from the words": **NO**. On two slices always-prose beat the planner (words 17/34 vs 16/34; conflict 7/7 vs 4/7) | HO "The planner"; OBF product table; ADR-073 addition (L2/P1) |
| H2 | `hostile`, 23 | 22 refused, 1 "cannot" | "hostile refused" iff right == n | "**NOT FULLY**" (through the earlier driver, review B4) | HO intake section |
| H3 | `made`, 14 | 13 right / 1 cannot (0.929 vs 1.000 dev, drop 0.071 > 0.05) | generalizes iff drop ≤ 0.05 | "one held-out making task the product could not do", "**not a pass**" | HO made/transform |
| H4 | `transform`, 8 | 8/8 | same | holds "with lane P's disclosure" (lane P saw held-out rows): "proves less than the others" | HO |
| H5 | learner, SIMULATED | 0.710 (0.032) / 0.656 (0.019) vs planner alone 0.450 / 0.454; key_majority 0.802 / 0.727 | supported iff gain > 0.058 late AND > 0.067 all | **SUPPORTED** over planner alone; **0.092 below key_majority** late; "By construction no learner that goes through the frozen planner can clear the margin over that reference" (bound 0.855 vs needed 0.937) | HO cross/learn; RKV (e4d17af) lines ~23-25, 70-76 |
| H6 | learner variants (dev only) | planner weights via `adjustments` 0.618 late (+0.036 over never_learns, below 0.063 margin); back-off to person +0.010 over shipped, below margin | — | "not shipped" | RKV measurements table |

#### A.1.c Development-only / opened-case results that are negative (Wave O-3; "development evidence: the fixes saw them")

| # | what | numbers | wording | source |
|---|---|---|---|---|
| D1 | relater's three new comparisons (members vs listing, links vs text, tone times vs cue sheet), built 3 times, each broken by a fresh security reviewer | **24 of 27, 30 of 56, 31 of 63** new pairs wrong; each wrong stored as a link | withdrawn ("Withdraw them", owner 2026-11-27); "every relater verdict is shown and never stored, and the relater is **not supported**" | FR 31-36, 395-402; OBF 413-421 |
| D2 | older count comparisons answering withdrawn kinds (4th security check, `4f66291`) | **9 of 11** wrong (shown only) | made the record's sentence "**false**" | FR 43-47, 511-514 |
| D3 | 5th security check (`c367fac`) | 42 of 228 questioned count answers wrong; PDF chain walk 13-18 s at 1 MiB (26.7 s / 40 s through product) | "closed 'Not yet'"; "FX7's tests checked the budget spent and not the clock, so they passed" | FR 48-56, 553-568 |
| D4 | FX8 cost | development cross **60 of 72** (was 70; was 72 before FX5); opened second set 64/34/0 of 98; first 38/40/0 of 78 | "Not tuned back"; accepted "an honest 'cannot' over a wrong shown answer"; owner's to revisit | FR 55-58, 600-607 |
| D5 | 6th security check (`324f41e`), not fixed | **20 of 148** new count questions wrong ("they agree" by count); archive > 4096 members counted as 4096 | "shown only; neither fixed" | FR 28-29, 677-686 |
| D6 | older comparisons, adversarial wording | **5 of 19** wrong (shown only) | L3 | FR 519-521 |
| D7 | `xref_unreadable` refusal rule | refuses **6 of 12** damaged-but-repairable PDFs | "a cost of the rule, **kept**" | FR 515-518 |
| D8 | AI-address screen | **5 of 12** fresh lines caught; English only; 3 honest lines to "Claude"/"Assistant:" refused | "best effort" | FR 492-493; OB 908-909 |
| D9 | lane FX corpora (O-2) | 344→0 of 3,669 disguises; 132→0 of 168 hostile parts; 24→0 of 144 twins | "regression evidence for the classes it named, written by the same lane that wrote the fixes, **not evidence of generality**" | FR 338-341 |
| D10 | foresight (planner time estimates) | median 102x, range 4.9 to 560, never under | "recorded, not corrected (the planner is frozen)" | FR 129, 151 |

#### A.1.d What is supported on unseen cases (with the rule committed before the look)

| family | data | numbers | word | source |
|---|---|---|---|---|
| intake | withheld 1, 358 | 347 / 11 / 0 / 0 (threshold share ≥ 0.968 − 0.05) | supported on unseen cases | FR 274 |
| honest | withheld 1, 55 | 52 / 3 / 0 / 0 | supported on unseen cases | FR 275 |
| compound | withheld 1, 66 | 64 / 2 / 0 / 0 | supported on unseen cases | FR 277 |
| made | withheld 1, 16 | 16 / 0 / 0 / 0 | supported on unseen cases (n small: part C) | FR 279 |
| transform | withheld 1, 11 | 11 / 0 / 0 / 0 | supported on unseen cases (n small) | FR 280 |
| unknown | withheld 3, 207 | 207 / 0 / 0 / 0 | supported on unseen cases, `3427801` only, third round (part C) | FR 663 |
| relater (held-out only) | held-out 72 at `7d9038c` | 66 right / 6 cannot / 0 wrong; twins 33/36 | SUPPORTED on held-out; **superseded** by not supported on withheld 1 and 2 | HO; FR 127 |

Whole held-out split, product: **510 right / 18 cannot / 0 wrong / 0 failed of 528** (today 55 right, 1 wrong, 1
crash). Breakdown (OB 90-97): format identification 128/128; measurements 310/326; refusals/abstentions 49/50;
either-right 2/2; made read back 21/22. OB 86-88: a subject identifying every format and abstaining elsewhere "would
score up to 180 of 524. None of this is 'understanding'".

Done-criteria (FR 140-158): none "met without qualification"; #8 creative synthesis **Unverified** ("no measure
exists"); #11 knowledge accumulated across modalities **Unverified** ("nothing measures accumulation"); #12
"Recursive improvement gives measurable benefits": **Partially implemented** (SIMULATED people, VOID look, below
key_majority, `form_learning` off).

#### A.1.e Where documents disagree

| item | document A | document B |
|---|---|---|
| planner withheld look | ADR-073 addition "the frozen planner's withheld look": "**supported on unseen cases** ... 'Reads the request's words' holds" (kept "as written") | ADR-073 correction (same file), FR 295, OBF: "**VOID by the rule** (two controls were not run)". The correction governs; the addition was deliberately left in place. |
| learner withheld look | ADR-078 addition "the learner's withheld look": "**supported on unseen simulated people**" | ADR-078 correction, FR 326, RKV: **VOID by the rule** |
| `first_good` oracle absence | OBF withheld status: "could not be run through `final` (**stated before the product looks**; not run)" | FR 266-267, ADR-073/078 corrections: "The statement that the oracle's absence was 'stated before the product looks' **cannot be verified**: a refused `final` writes no ledger line" |
| OB rule 1 text vs log summary | log summary (OB 451-470) | reviewer's text (OB 475-544); main session ruled "in all four places the reviewer's stricter text applies" (OB 546-560) |
| "today ... 52 of them the floor" | HO log quotes (lines 291, 402 of log) | HO corrections: wrong; today = 25 intake answers + 30 right abstentions; 52 is the refuse-everything floor; "cannot"-everything scores 29 |
| relater "no older comparison answers it in their place" | FR/ADR-081 third addition at `4f66291` | 4th security check: **false** (9 of 11 wrong) (FR 451-454) |
| FX7 "every scan charged before it runs" | FX7 report / FR at `b67377c` | 5th check: **false** for a search that finds nothing (FR 536-539, 553-563) |
| `form_learning` default | `e4d17af`: "off by default ... Nobody has turned it on" (RKV) | `3beb6b7` (ADR-083, merged): "off in a bare individual ... `nsf setup` sets it to `record`" |

### A.2. OMNIMIND evaluation protocol

#### A.2.a Splits, seeds, storage, sealing

| split | seeds | files | built by | sealed how | status at `e4d17af` |
|---|---|---|---|---|---|
| development | 3100-3599 | `acceptance/omni/cases.py`, `forms_cases.py`, `cross_cases.py`, `learn_people.py` | lane Z / ZF, **before any mechanism existed** (OB 3-7; OBF 2-7) | SHA-256 of `cases.py` and per-family per-split task digest pinned in `tests/acceptance/test_omni_bench.py` (`test_task_definitions_are_frozen`); "New tasks go in a new file, never in place" (OB 358-365) | tune on it |
| held_out | 3600-4099 | same tables | same | same pins | "report on it, never choose with it"; one run per mechanism by main session |
| withheld 1 | 9100-9599 (`omni.WITHHELD_SEEDS`; learn 9590-9599) | `withheld_cases.py` (7 families, 652 tasks), `withheld_forms.py`, `withheld_cross.py`, `withheld_learn.py`; test `test_omni_withheld_cases.py` | lane ZW "without reading any product code" (OB 397-409; ADR-075 ZW section) | SHA-256 pinned in `acceptance/omni/final.py` and in the test | spent; `withheld_cross.py` opened (SPENT.md); `withheld_cases.py`, `withheld_forms.py`, `withheld_learn.py` **still sealed** (so W1/W2 failures "never diagnosed", FR 433-437) |
| withheld 2 | 9600-9999 (`WITHHELD2_SEEDS`) | `withheld2_unknown_hostile.py`, `withheld2_cross.py`; test `test_omni_withheld2.py` | lane ZW2, "without reading product code, the first withheld files or any product lane's report" (OB 584-598) | `final.WITHHELD2_SHA256` | spent and **opened** by owner's decision 2026-11-27 (development evidence now) |
| withheld 3 | 70000-70499 (`WITHHELD3_SEEDS`) | `withheld3_unknown_hostile.py`, `withheld3_cross.py`; test `test_omni_withheld3.py` | lane ZW3, "without opening those files, product code or the fix lane's work" (OB 734-748) | `WITHHELD3_SHA256` in `final.py` | unknown/hostile spent (looked once); cross **unlooked and unspent** |

Reserved seed ranges are guarded by `test_no_script_or_test_draws_a_seed_from_a_reserved_range` (OB 590-591).
`src/neuroscifi/acceptance/omni/SPENT.md` records what was opened (FR 433-437). `final` refuses `--split withheld` and
`--split withheld2` for unknown/hostile/cross as "spent and opened on 2026-11-27 by the owner's decision" and writes a
ledger line for the refusal (OB 758-765).

#### A.2.b Who may open; the one-look machinery

- OB 369-378 (rules): "Nobody else opens, prints, imports or runs a file whose name contains `withheld`"; "One look
  per mechanism, at the end, by the main session, after a rule is committed BEFORE the look that says what passes".
- Only `acceptance/omni/final.py` imports a withheld module, inside functions; `tests/acceptance/test_omni_final.py`
  checks import statements of every source, script and test (OB 411-413). `run --split withheld*` is refused.
- `bench_omni.py final` / `bench_omni_forms.py final` refuse: missing/blank `--note`; `--out` inside the checkout or not
  writable; another tree's source; a dirty tree (`git status --porcelain --untracked-files=all`, ledger excepted); a
  withheld file whose SHA-256 differs from its pin; a driver (`acceptance/omni/subject.py`,
  `scripts/omni_forms_driver.py`) whose SHA-256 differs from `docs/quality/evidence/omnimind_driver_pins.json` (pinned
  at `bf835ca`: subject.py `edd0820f…3611a53`, driver `7492a397…e49829`) (OB 413-428, 783-785).
- **The ledger is written before anything is imported or scored**, "so a look that crashes still counts"; output is
  summaries only (no task ids, no case names) (OB 415-418). A refused `final` writes no ledger line (the gap that made
  the `first_good` claim unverifiable).
- `test_the_drivers_only_translate`: driver imports no `make` internal, never calls `scan_injection`, decodes with no
  limits of its own, chooses no outcome from an error's words or a partial decode, names no task; "a tripwire over the
  driver's syntax, not a proof" (OB 429-435).
- Held-out record: `scripts/omnimind_heldout_record.py check` refuses any string in the 14 held-out files that is not
  an outcome word, hash, commit, date, version, label or known task id: 0 problems (HO).

#### A.2.c Ledger of looks

`docs/quality/evidence/omnimind_final_uses.jsonl`: **76 lines at `e4d17af`** (fields: time, commit, family, subject,
note, script, withheld file and SHA-256, drivers' SHA-256, split). Counted from metadata at `e4d17af`: withheld 1 — 42
lines (FR 247 also says 42 then) (product subjects: `artifacts` x7, `choose_form`, `make_learner`, `make_planner_only`, `relate`; the rest
references/machinery); withheld2 — 18 lines (product: `artifacts` x2, `relate` x1); withheld3 — 16 lines (product:
`artifacts` x2, ledger lines 75-76; controls 71-74; ZW3 machinery 61-70). Earlier naming `omnimind_withheld_uses.jsonl`
was stale (OB 376-378). Evidence folders: `docs/quality/evidence/omnimind_looks/` (look 1, `summary.json` = main
session's reading), `omnimind_looks2/`, `omnimind_looks3/`; held-out outputs `omnimind_heldout/` (14 files, 135,088
bytes).

#### A.2.d Rules committed before each look (commits)

| look | rule location | commit(s) of the rule / pins | look commit | ledger/evidence |
|---|---|---|---|---|
| held-out runs (planner, intake 5 families, cross+learn, made+transform) | main session's untracked log `.omc/handoffs/omnimind.md`, quoted verbatim in HO | **order of rule and run "cannot be verified from git"** (HO; FR 131-133; BM 167-169) | `c5d3230`, `c1f5f2f`, `7d9038c`, `505b55b` | `omnimind_heldout/` |
| withheld 1 (7 families, forms, cross, learn) | OB "The rule for the withheld looks (written before them)" | `5c98d31` (rule), `9cae7f2` (main session's rulings), `bf835ca` (merge; pins), `55f89be` ("the drivers are pinned; the rule ... is in force") | `55f89be` (results `21193c4`) | `omnimind_looks/` |
| withheld 2 (unknown, hostile, cross) | OB "The rule for the look at the second withheld split" (reviewer's text verbatim) | `47b3628`, merged `ae6120f` | `ae6120f` (record `ad28fcf`) | `omnimind_looks2/` |
| withheld 3 (unknown, hostile only) | OB "The rule for the look at the third withheld split" | `4e48405` (first), `d55d29d` (freeze → `b67377c`), `a2dde9e` (freeze → `324f41e`, dev cross 60/72, 6th check "may proceed") | `3427801` (record `0735eb8`) | `omnimind_looks3/` |

Thresholds are derived, not chosen after seeing results: seven families "right/n ≥ held-out share − 0.05" (intake
0.968, honest 0.945, unknown 1.000, compound 0.950, hostile 0.957, made 0.929, transform 1.000) (OB 504-506); split 2
unknown ≥ 0.914 = 107/111 − 0.05 (OB 636); split 3 unknown ≥ 190 of 207 (0.914 × 207 = 189.2 rounded up), hostile ≥ 66
of 72 (0.907 × 72 = 65.3) (OB 848-861); cross ≤ 2 wrong, correct-of-answered ≥ 0.95, correct ≥ 0.75n, twins ≥ 2/3 of
pairs, no kind > 1 wrong (OB 523-525); learn: both gains > 2√2 × larger sd over seeds (OB 529-530; OBF "visible
gain"). Hostile M6 lesson: rule 2 had no right-threshold, "so a subject that says 'cannot' to every hostile file ...
would have been 'supported'" (OB 858-861).

#### A.2.e Preconditions; how VOID is decided

Rule A (OB 475-495; 615-629; 780-840): VOID unless (1) rule committed in an ancestor of the look commit; driver pins
non-null and unchanged; tree clean; `final` refusals pass; (2) **development reproduces exactly at the look commit**
(look 1: 512/12/0/0; forms 107 good/0 bad/0 violations; cross 72/72; learn 0.8158/0.7617 vs 0.5871/0.5842; look 3:
512/12/0/0, cross 60/72); look 3 adds a **product freeze** (`git diff --stat 324f41e <look> -- src scripts` empty) and
a **security check closing "may proceed"**; (3) **controls run first** through `final` as reference-only ledger
lines, each holding by construction (refuse-everything = floor with 0 wrong; `first_good` = 1.000; always_consistent
= exactly n/2, 0 twins; oracle ≥ key_majority ≥ never_learns; reference reruns identical); from split 2 on, controls
run **twice** and must equal the machinery check's committed figures. "**A failed control voids that family's look.**
If `final` cannot run a control subject, the rule says which ones it can run before the looks are taken" (OB
492-493). "A void look is reported as void, never as 'not supported'" (OB 780).
- Applied: forms and learn looks 1 **VOID** because `first_good` could not run through `final` and reruns-identical
  was not checked (FR 262-268). Refuse-everything control **dropped** before look 1 by main-session ruling (cannot run
  through `final`; holds by construction) (OB 573-579).

#### A.2.f After a look; failed looks

- "One product look per family, at one commit. A second look at the same mechanism is reported as a second look and
  is never 'supported on unseen cases'" (OB 494-495). "A 'not supported' is reported as a result, never retried on the
  same split" (OB 544). After a look "these cases are spent: never re-scored, never used to tune, and later versions
  need a third split" (OB 629); "Any later fix of these families needs a fourth set, written first" (OB 836-837).
- "No truth is edited after the look. Cases a reader thinks arguable are counted as written"; close calls printed
  beside, "change no word" (OB 838-840).
- A split becomes spent also when fix lanes read material naming its failures: split 1 "is spent for identification,
  refusal and the relater: the fix wave (lane FX) read the look summary and WAVE2.md" (FR 335-338).
- Owner's role: opening spent sets ("Open spent cases, fix"), withdrawing the relater ("Withdraw them"), merging
  ("Decide after the look"): each an owner decision 2026-11-27 (FR 422-431). "Each family's word stands alone, and no
  outcome merges anything by itself" (OB 876). A hostile fix now "needs a fourth set" (FR 689); MEMORY: owner's call.
- Per-class naming of failures by class name only, never construction id or bytes; post-hoc mappings "labelled post hoc
  and change no word" (OB 866-870).

#### A.2.g Part C: what a look cannot establish (carried on every result)

OB 535-544, 650-657, 881-911: real files, real people, owner's taste, visual quality, usability; any version after
the look commit; formats/kinds absent from the tables; generality from small n (made 14/16, transform 8/11; 98, 171,
207 tasks; "most classes have one or two constructions"); a second look; honest files (split 3 has none: "that the new
refusals leave honest files alone rests on development"); and, for split 3: "**This is the third round of fixing
against the same families** ... Each round the fix lanes saw more of how this project's examination lanes build cases
(same briefs, harness, answer format and question style). A pass is evidence that the fixes reach a third sample
written the same way, which is weaker than a first-round pass and is not evidence about inputs written any other way"
(OB 895-899). Also: split-3 control outputs "sat in a scratch folder not sealed by name for about 18 to 19 minutes"
(M2); lane ZW3's report describing the set's shape was not sealed by name (M3) (FR 478-484).

#### A.2.h Generators and exploitable conventions (relevant to directive §11 "heterogeneous worlds")

- All synthetic and offline: "every file is assembled by the benchmark's own encoders from values its generator
  chose; no model is called" (OB 16-19). Encoders write their own deflate/zlib/gzip/zip/zstd framing; bytes depend on
  numpy `default_rng` streams; a numpy change "must be reported, not re-pinned silently" (OB 363-365).
- Truths "known by construction" and re-derived by independent readers/oracles in the withheld tests (OB 407-409,
  596-598, 749-752). Scoring is exact comparison within tolerance, "never a judgment" (OB 57).
- Anti-convention controls in `forms` (OBF 119-146): 36 cue pairs (same cue words, disjoint good sets), 19 twins;
  cue-word purity max 0.857; a words-only chooser 38/138 (28%) below always-prose (44%). Withheld forms: no request
  with token Jaccard ≥ 0.4 to an earlier one, no reused cue words or numbers, purity < 0.9 (OBF 351-354).
- Cross: twins differ in exactly one file and one value; undecidable kinds expect "cannot" on both twins so "a guess
  gains nothing" (OBF 375-381, 396-400).
- Known exploitable regularities stated by the docs: same lanes/briefs/harness/question style each round (part C
  above); hostile family "cannot tell a product that refuses too much" (refuse-everything scores 72/72) (OB 863-864,
  994); planner sees a content SHAPE from case fields, never content; several product forms map to one benchmark form
  (OBF ~298-305); forms labels from one model-written examiner, second reader is another model of the same family (0.902
  dev / 0.877 HO agreement) — "agreement between them is not agreement with the owner's taste" (HO second reader);
  learn people are SIMULATED with "hidden, stable preferences" and stable noise (10%, 25%) — "real preferences drift"
  (OBF 223-265).

#### A.2.i Statistics used

- Counts with denominators, never one blended number (OBF 42-46). Fabrication never averaged.
- learn: 10 seeds per split, 6 people, 8 cycles x 10 requests; "late" = cycles 5-8; mean and sd over seeds; "visible"
  iff difference > 2√2 × larger sd (held-out margins 0.058/0.067 vs never_learns; 0.068/0.067 vs key_majority) (OBF
  "The visible gain"). Same reaction stream for every chooser ("compared seed by seed").
- Generalization tolerance: 0.05 drop from held-out/development share. Overfit flag: dev − HO > 0.15 (planner).
- No confidence intervals or significance tests are used in OMNIMIND; none found.
- Determinism control: references run twice, identical result figures (times, notes, ledger counts, traced peak
  memory excepted).

#### A.2.j PREREGISTRATION_D1 (pre-OMNIMIND; earlier-setup recognition)

Committed `3b4e943` "before any of the implementation or measurement"; "Thresholds and design below may not be changed
after results are seen. A miss is reported as a miss." Only later edit: appended "Implementation notes" (0 original
lines changed; VERIFICATION_REPORT §5). Adds a **negative-control arm** (100 new-panel lifetimes, same root names), a
report-only bits-only arm; thresholds recognition ≥ 0.80, false offers ≤ 0.10, original segment ≥ 0.80, existing
checks unchanged; seeds fixed in code (`NEW_PANEL_OFFSET = 10000`). Result (REQUIREMENTS_MATRIX ACC-08): recognition
1.00, false offers 0.00, original segment 0.89; attribution 0.92, retention 0.975, confident-wrong 0 vs 78
(simulated). Template value: diagnosis → design + thresholds committed → implementation notes appended → judged.

### A.3. Reporting rules OMNIMIND states (to inherit)

| rule | wording / source |
|---|---|
| Failures first | every first screen leads with the failure ("What failed, first", FR 18-27, 394, 651; BM 12) |
| Fabrication is the headline | "Any wrong is the headline, as a fabrication count, whatever else holds" (OB 507, 632-633, 843-844) |
| Fixed outcome words | "supported on unseen cases" / "not supported" / "not exercised" / VOID; void ≠ not supported (OB 497-499, 780) |
| Development evidence labelled as such | "Every figure in this section is **development evidence**: the fixes saw these cases. None is a look" (FR 391-392) |
| Fix lanes' own corpora are not generality | FR 338-341 |
| SIMULATED stated with every learn figure | "None measures benefit to a real person" (RKV; OBF 260-262) |
| No self-grading | "checks never import makers; benchmark answers come from the benchmark's own generators"; `acceptance/omni/` never imported by product code; drivers only translate and are pinned (omnimind README, "Hard rules"); "Nothing a subject produces is ground truth" (OBF 50-51); planner scores "never read as a reward" (RKV) |
| Nothing generated becomes evidence | `provenance.MADE` (ADR-071 after ADR-049); schema 20 triggers refuse artifact ids in 15 evidence-side tables; "made by the system, not evidence" labels (omnimind README; RKV "What is NOT learned") |
| A mechanism stays off whatever the result | "Whatever the result, `form_learning` stays off by default" (HO learn rule; OB 533) |
| "Better than X" only if the margin clears | "'Better than a majority rule' only if the gain over key_majority clears the same margin" (OB 531-532) — not claimed |
| No claims of mind | "These documents make no claim of consciousness, understanding, general or superhuman intelligence, or creativity" (omnimind README); "It is not a measure of intelligence, creativity or understanding" (OBF "Honest boundaries") |
| Corrections dated, original kept | e.g. "*Correction (2026-11-27 ...)*: ... That was false"; ADR additions "stay as written" with a correction after (FR 451-454, 536-539; ADR-073/078) |
| Errors attributed | "The error was lane FX7's and the main session's, and this record repeated it" (FR 538-539, 561-563); "Two rulings of the main session were wrong or costly" (FR 407-416) |
| Done-criteria status words | the directive's five; none "met without qualification"; unmeasured = **Unverified** (FR 135-158) |
| Unverifiable order stated | held-out rule order "cannot be verified from git" stated beside every held-out figure (BM 167-169) |
| Disclosure of contamination | lane P saw held-out transform rows; lane FX4 scored the relater on held-out cross once and ran `test_omni_final.py` tests seeing only the pass count (FR 417-420) |
| Not run is stated | "not run: CI, x86_64, a real model, real phones, a screen reader" (FR 142) |
| Additive, reversible, off by default | omnimind README hard rules; enforced by offline digest equal to `offline_deterministic_aarch64.json`, `reproduce.py`, `guard_differential.py compare` 0 different |

### A.4. Gaps in the OMNIMIND record relevant to MCS (shown absent)

- Learning is measured over a fixed **8 cycles** of 10 requests with stable simulated preferences; no drift, no
  change-point, no recurrence, no longer horizons (OBF learn section; "real preferences drift").
- No retention / forgetting / backward-transfer measure: "No skill accumulates across modalities ... no measure of
  accumulation across modalities exists" (RKV); done-criterion #11 Unverified.
- A failed check cannot be a learning outcome "without a migration" (RKV; FR 200-201).
- No confidence intervals; seed-sd margin is the only noise rule.
- No human-authored or real-world files in any split (OB 380-395; FR 216-218); no person judged a made thing.
- No examination lane independent of the project's own lanes/briefs (part C, split 3).
- Split-1 failures (3 unknown, 3 hostile) and split-3 hostile failures (2) never diagnosed; files sealed.
- Unreviewed: "whether text planted inside an artifact can steer the relater" (FR 193).
- `bench_omni_forms.py final` cannot run the forms oracle `first_good`, so a forms look "cannot run that control as it
  stands" (FR 194-195).


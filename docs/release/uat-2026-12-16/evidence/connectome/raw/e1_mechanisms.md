# E1: learning / adaptation mechanisms in a fresh standard install (UAT 2026-12-16)

Source: src/neuroscifi at the UAT worktree (read only). Setup values: raw/e1_setup_meta.json. Execution: scripts/e1_mech_exec.py,
output raw/e1_mech_exec.json (scratch copies of the freshly set-up individual; no model, no network).
"Changes behaviour by default" = its LEARNED state alters a visible output or an action in a default install.

| Mechanism | Default (code / setup) | Consumer of learned output | Changes behaviour by default? |
|---|---|---|---|
| Recursive learning cycle (learning/) | mode "off" learning/config.py:165; executive_rule "rules-v1" instance/store.py:117; setup writes neither | instance/executive.py:137-142 (learned.decide only under rule "learned-v1"); learning/trace.py:185 records only in observe/propose | no: off, and its consumer is the binary-belief executive, used only by the camera/word/reference instance |
| MCS observe + metaplasticity (mcs/) | mcs_observe False store.py:156, mcs_plasticity "off" store.py:160; setup writes false/off; "apply" refused store.py:730 | noise profiles into instance/beliefs.py _infer (plasticity.profiles, :584-596); executive hook executive.py:287/362 | no: off; even "propose" only proposes; apply refused |
| Sleep (sleep/) | enabled False sleep/config.py:119; setup writes nothing | runs nervous.*, learning, foresight, dialogue sub-steps (sleep/phases.py:1530 etc.) | no: off (PROVEN e1_mech_exec.json a.sleep_enabled=false) |
| Nervous regulation self-tuning | regulation_frozen False nervous/config.py:154; no stored row (defaults) | writes LIVE settings via config.write_regulated (regulation.py:486-490); exploration_share read by routing.choose (loop.py:1153, routing.py:143); promotion_floor by trials.py:106; retention_half_life_days by consolidate.py:398 | no by default (no grant -> inert); NOT only inside Sleep: also the background pass with Sleep OFF (scheduler.py:1116 -> consolidate.background_pass -> _regulate); no shadow mode (PROVEN) |
| Foresight fixed rules + learning (foresight/) | mode "off" (no row) foresight/config.py:38,63-77 | nervous/forethought.py:217 (None when off), webcortex/foresee.py:344/419/455 | no: off = no record, no fixed rules, no learned contribution |
| Research strategies / Thompson (webcortex/strategies.py) | strategy_selection "gate" config.py:227 (setup writes "gate") | autonomy.py:980-990 strategies.rank reorders admitted autonomous candidates only when active() | no: active() needs a ledger 'retain' row written only by promote() over benchmark evidence; ledger empty (PROVEN strategies_active=false, ledger rows 0) |
| Knowledge evolution (webcortex/evolution.py) | always on in the research pipeline (consolidate.py:1503, :2098) | hypotheses/predictions feed autonomy.candidates (autonomy.py:761-777); research_policy weights: NO consumer (evolution.py:1251 "advisory only"; update_research_policy has no caller) | latent: hypotheses become autonomous-research candidates once research has run; procedural policy never used |
| Calibration of predictions (predictions.py, calibrated_forecasts) | True config.py:175 (setup writes true); identity until RECALIBRATION_MINIMUM=20 settled forecasts per kind evolution.py:742 | autonomy.py:703,747,766 (order of autonomous candidates only; never admits, never answers) | no on a fresh install (identity, PROVEN recalibrations n=0 applied=false); later yes: reorders what autonomous research looks at first |
| Dialogue style learning (dialogue/style.py, learn.py) | DEFAULTS talk True learn True dialogue/config.py:13 | style.resolve turn.py:147 -> compose.system compose.py:123-127 (system prompt), turn.py _length (token cap / SIZE) | only with an answer model: gate turn.py:128 + _gateway turn.py:38 (and available() turn.py:43). With the model (standard install) YES: habits/evidence rewrite the prompt (PROVEN with stand-in) |
| Skills induction / trials / reflex promotion (nervous/skills.py, trials.py, reflex.py) | promotion "owner", reflexes True nervous/config.py:132-133; needs a live grant | reflex.py:118-120 (skills.applicable replaces planning by an active skill); promotion under "owner" asks the owner (consolidate.py:346) | no: no grant -> nothing induced; promotion needs the owner |
| Routing statistics (nervous/routing.py) | policy routing "learned" nervous/policy.py:29 | loop.py:1151 routing.choose (which level carries out an action) | no: action tasks need a grant; none at setup |
| Curiosity / autonomy (curiosity.py, autonomy.py) | autonomous False in code config.py:96; setup writes True (webcortex.autonomy record by owner:setup) | curiosity.rank -> autonomy.candidates/admission -> autonomous research tasks (scheduler.py:1102-1106) | YES (action) once knowledge exists: futility damping (curiosity.py:98-115, :300) and prediction-error boost are always on and change which autonomous searches run; learning-progress part off (curiosity_learning_progress False config.py:190) |
| kind_choice (webcortex/kind_choice.py) | True config.py:109 (setup writes true) | orchestrator.py:609 (kind of a question submitted without one; shown to the person) | not a learner: a per-question model call (rules fallback without a model); no learned state |
| Consolidation (webcortex/consolidate.py) | core research step, always on | knowledge items, owner questions, predictions (visible answers) | evidence aggregation, not parameter learning; yes it shapes visible knowledge by design |
| Consolidation (instance, ADR-044) | consolidation True store.py:84 (setup writes true) | expired learning events keep a reading for instance/beliefs.py | no visible effect in normal use (binary-belief instance only) |
| Nervous consolidate pass (nervous/consolidate.py) | runs hourly from the research worker idle branch when Sleep off (scheduler.py:1108-1122) | sweep/induce/trials/promote/retire/regress/routes/regulate | no: why_not = no_grant (PROVEN background_pass_fresh skipped no_grant) |
| Predictive resource regulation (resources/forecast.py) | predictive_regulation False store.py:116 (setup writes false) | resources/policy.py:204-229 background_gate (adds holds on new background research) | no: off; not learned (Holt smoothing over recent samples) |
| Graph promotion gate (`nsf graph`) | owner command only: instance/cli_graphs.py:86, console/server.py:281 -> graphs.py:399 | promoted revision becomes the instance graph | no: never automatic |
| form_learning (console artifacts) | "off" store.py:146; setup writes "record" | artifacts/learn.py:393 -> produce.py:554 only under "apply" | no: "record" stores reactions/verdicts, applies nothing |

Extra learners found (grep learn/adapt/tune/calibrat/promot/bandit/thompson/beta), each brief:
- webcortex/monitoring.py answer calibration maps: shipped maps fitted on the benchmark dev split, not on real answers (readiness.py:222-231); answer_monitoring true.
- readiness.py learners register: forecast_recalibration.*, answer_calibration, scenario_records, strategy_selection, hypothesis_settlement (all count-gated).
- dialogue/route.py intuition: earlier readings of the same person route new messages (route.py:106) - memory-based, only with a model.
- Pocket/voice not examined.

## Checks by execution (raw/e1_mech_exec.json)

(a) Nervous regulation. Fresh copy: no stored nervous row, regulation_frozen=false, promotion=owner, exploration_share=0.1,
sleep enabled=false, grants=0, why_not=no_grant, background_pass skipped no_grant, regulation.step -> not_enough_evidence.
Staged copy (1 files grant + 25 one-observation route pairs + 40 verified episodes, test-kit shapes), Sleep still OFF:
consolidate.background_pass ran parts [sweep, induce, trials, promote, retire, regress, routes, regulate]; regulation word
"changed"; exploration_share 0.1 -> 0.12, settings set_by "regulation:np_..."; nervous_policies row in_force by regulation.
=> runs outside Sleep (the worker idle branch, scheduler.py:1108-1122, hourly), writes LIVE settings, no shadow mode; the only
callers of regulation.step are consolidate._regulate (Sleep sub-step nervous.regulate, phases.py:1530, and run_pass/background_pass).
Inert by default only because setup creates no action grant.

(b) Dialogue. Fresh copy (setup --without model): talk/learn true, inference not configured, available()=false,
answer()=None (gate turn.py:128 + :38). With a scripted stand-in gateway: 6 conversations' 'feedback' evidence (length -1)
-> learn.consolidate(gateway=None) adopted a habit with NO replay (learn.py: test None -> ok); the next reply's system
prompt gained "Length: shorter than feels natural" and the size line changed (two-to-five sentences -> one or two).
With a real model the worker pass replays before adopting (learn.py:122-155). Benefit evidence: docs/dialogue/README.md
"Simulated person's manner matched better after learning: 48 % worse [-3.7, +0.26], 1 person, 8 probes; aim 25 % better: no";
"Learning is not shown to make replies fit better"; "more than two simulated people" not run; no person judged.

(c) Curiosity/autonomy. autonomous=true (setup), curiosity_learning_progress=false -> learning_progress_on()=false;
curiosity.rank and autonomy.candidates empty on a fresh individual. Futility rule is always on: 3 'unchanged' feedback rows
on a key -> factor 0.0625 (down-weights that key) with LP off. kind_choice is not used by autonomy (autonomous tasks carry
their mode); strategies inactive.

(d) strategies_active=false, improvement_ledger 0 rows; recalibrations identity (n=0, minimum 20, applied false);
research_policy neutral with no caller; nervous skills/routing inert without a grant.

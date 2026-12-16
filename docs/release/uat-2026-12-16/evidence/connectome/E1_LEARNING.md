# E1 / E2: learning mechanisms, their defaults, their evidence and their public wording

Lane `connectome`, 2026-12-16. Tree: worktree `uat` (product source unchanged since ba24db97). No model calls; no
network service contacted; nothing fixed. Evidence kinds: **D** deterministic, **S** stand-in (scripted) model,
**C** code reading only.

Criteria (ACCEPTANCE_CRITERIA.md:64-65): **E1** every public statement about learning matches what is shown; no
mechanism without shown benefit changes behaviour by default. **E2** at least one mechanism that is on improves a
measured outcome against a matched baseline on held-out cases.

"Changes behaviour by default" is read strictly: in a fresh standard install, the mechanism's *learned* state alters
an output the person sees or an action.

## How the defaults were established

- **What setup writes (D).** `scripts/e1_setup.sh` ran `nsf setup --without search --without model --without memory
  --without voice --without vision --json` in a scratch HOME. These flags skip only the service steps, so no model
  server is probed. The individual's `meta` rows afterwards are in `raw/e1_setup_meta.json`.
- **Setup changes exactly two learning-related settings from the code defaults.**
  - `webcortex.autonomous` goes from false (webcortex/config.py:96) to **true** (setup step 12, "at most 20 searches a day").
  - `form_learning` goes from "off" (instance/store.py:146) to **"record"** (setup step 13).
- **Everything else is the code default.** Setup writes no row for learning, Sleep, foresight, dialogue or nervous.
- **Setup step 6 configures the local model** whenever the model answers. That is the standard install on supported
  hardware.
- **Setup step 14 creates an action grant only if the person types a folder** in a terminal. Enter skips it.
- **Execution checks on scratch copies.** `scripts/e1_mech_exec.py` produced `raw/e1_mech_exec.json`. Its per-mechanism
  notes are in `raw/e1_mechanisms.md`. The public-wording sweep (44 sentences) is in `raw/e1_public_wording.md`.

## Mechanism table

| Mechanism | Default, standard install (source) | When on: what reads its output (consumer) | Evidence of benefit | Public wording | Match? |
|---|---|---|---|---|---|
| Recursive learning cycle (`learning/`) | **off**: mode "off", learning/config.py:165; executive_rule "rules-v1", instance/store.py:117 | learned-v1 executive, instance/executive.py:137-142 (camera/word/reference actions only) | Not shown. A defer-everything candidate is judged eligible (gain 0.473, LB 0.225), docs/learning/STATUS.md:10-13,22-26 (re-run, D) | README.md:41 "Experimental learning … is off by default"; CAPABILITIES.md:202 "A gain from learning: Not shown" | match |
| MCS observe + metaplasticity (`mcs/`) | **off**: mcs_observe false, mcs_plasticity "off" (store.py:156,160; setup writes the same); "apply" refused, store.py:730 | noise profiles to instance/beliefs.py:584-596, executive.py:287,362 | "Whether M1 helps is unknown", docs/mcs/KNOWN_LIMITATIONS.md:241-243 | site Get page and CAPABILITIES: off | match |
| Sleep (`sleep/`) | **off**: enabled False, sleep/config.py:119; setup writes nothing | sub-steps in sleep/phases.py (e.g. :1530 `nervous.regulate`) | None. "nothing here shows that sleep makes your Neuro agent better"; default sleep queued 0 tasks, docs/sleep/RESULTS.md:1-5,16-26 (re-run, D) | site/index.html:306,384 "applies nothing by itself"; docs/guide/SLEEP.md:9 "no setting changes" | **borderline**: with a grant, Sleep's `nervous.regulate` writes live settings (phases.py:1530) |
| Nervous regulation, self-tuning (`nervous/regulation.py`) | **inert in a fresh install, not off**: regulation_frozen False (nervous/config.py:154; no stored row, proven). It runs from the research worker's idle branch **with Sleep off**, hourly (webcortex/scheduler.py:1108-1122 → consolidate.background_pass → consolidate.py:473 → regulation.step). It needs a live action grant, and setup creates none unless a folder is typed | writes live config at regulation.py:490 (`config.write_regulated`); exploration_share is read by routing (nervous/loop.py:1153), promotion_floor by trials.py:106. No shadow mode | None shown (docs/nervous/STATUS.md:17-25) | CAPABILITIES.md:83 "Off (runs inside Sleep)"; README.md:41 "No … change to itself without your yes" | **MISMATCH** (F2) |
| Foresight, fixed rules + learning (`foresight/`) | **off**: foresight/config.py:38,63-77 (no row reads as "off") | nervous/forethought.py:217; webcortex/foresee.py:344,419 | Primary endpoint not met twice (full = fixed rules: 155/272 and 144/272). Fixed rules alone +2.9 and +4.8 points, stand-in model only, docs/foresight/STATUS.md:18-25,57-61,153-157 (re-run, S) | foresight guide: "not shown" | match |
| Research strategies / Thompson sampling (`webcortex/strategies.py`) | **inactive**: strategy_selection "gate" (webcortex/config.py:227; setup writes "gate"). It acts only after `promote()` writes a "retain" ledger row; the ledger is empty (proven, 0 rows) | strategies.rank in autonomy.py:980-990 | 0.348 vs 0.268 on development worlds only; it cannot pass its gate and fails closed (docs/genesis/BENCHMARK_RESULTS.md:354-357; FINAL_EVALUATION.md:251-252) | no public claim found | match |
| Knowledge evolution (`webcortex/evolution.py`) | **on**, always part of research (consolidate.py:1503,2098) | hypotheses feed autonomous candidates (autonomy.py:761-777). `research_policy` weights have no reader, and `update_research_policy` has no caller (evolution.py:1251) | "no measured gain"; the loop recovers about half of what a same-budget blind schedule does (BENCHMARK_RESULTS.md:429) | CAPABILITIES.md:27 "Hypotheses with testable predictions, calibration … On" (states existence, claims no gain) | match on state; latent E1 issue (F3) |
| Calibration of predictions (`predictions.py`, evolution.py) | **on**: calibrated_forecasts true (config.py:175; setup writes true). It is the identity until 20 settled forecasts of a kind (evolution.py:742; proven n=0) | the order of autonomous candidates, autonomy.py:703,747,766 | "calibration not a gain": Brier 0.122 → 0.022, but a rule on the verdict word scores 0.0025 (FINAL_EVALUATION.md:223); Brier worse than a constant on withheld worlds (mcs/KNOWN_LIMITATIONS.md:122) | CAPABILITIES.md:27 "calibration … On" | borderline (on without a gain; listed as a capability) |
| **Dialogue style learning** (`dialogue/style.py`, `learn.py`) | **ON wherever an answer model is set up**: talk/learn True, dialogue/config.py:13; gated by turn.py:128 + `_gateway` (turn.py:38). The standard install sets a model up (step 6) | `style.resolve` (turn.py:147) puts learned habits in the system prompt (compose.py:123-127) and sets reply length | Not shown. "Simulated person's manner matched better after learning: 48 % *worse* [-3.7, +0.26], 1 person, 8 probes; aim 25 % better: **no**" (docs/dialogue/README.md:107); "Learning is not shown to make replies fit better" (:116). No real person has judged it. The demo could not re-run here: replies need the real model (scripts/dialogue/world.py:12) | README.md:40; site/index.html:16; CAPABILITIES.md:91 | **MISMATCH** (F1, F5) |
| Skills induction / trials / reflex promotion (`nervous/skills.py`, `trials.py`, `reflex.py`) | promotion "owner", reflexes True (nervous/config.py:132-133). **Inert without a grant** (proven: background pass "no_grant") | reflex.py:118-120 (skills.applicable); owner question at consolidate.py:346 | Reflexes save model calls; checker success unchanged; "Nothing shows that your Neuro agent learned, improved…" (nervous/STATUS.md:17-25) | site/index.html:228 "Only verified outcomes become skills" | match for skills |
| Routing statistics (`nervous/routing.py`) | routing **"learned"** by default (nervous/policy.py:29). Inert without a grant | routing.choose at nervous/loop.py:1151 picks how an action task is carried out | None shown (nervous/STATUS.md:17-25) | no specific claim | match. With a grant it is a learned, unproven policy that acts by default (F2) |
| Curiosity / research on its own (`curiosity.py`, `autonomy.py`) | **ON after setup**: autonomous true (code default False, config.py:96), 20 searches a day. Learning-progress is off (config.py:190; proven `learning_progress_on()` false). Futility damping (curiosity.py:98-115,300) and the prediction-error boost are always on | curiosity.rank → autonomy.candidates → autonomous tasks (scheduler.py:1102-1106) | "no measured gain at the shipped defaults"; learning progress loses on the timer path, 0.139 → 0.126 (docs/genesis/BENCHMARK_RESULTS.md:431,100) | site and Get page: research on its own is on | match on state; E1 issue (F3) |
| kind_choice (`webcortex/kind_choice.py`) | **on**: config.py:109; setup writes true. Not a learner (one model call per question, no stored state) | orchestrator.py:609 (kind and budget of research) | 67.5 % vs 40.0 % (wording rules) on 160 held-out questions. Bar not met (`bar_met: false`); it over-sizes 12.5 % vs 5.6 % (ARCHITECTURAL_DECISIONS.md:9078-9085) | CAPABILITIES.md:26, which discloses the missed goal | match |
| Consolidation (webcortex, instance) | **on**: consolidation true (store.py:84; setup writes true). It aggregates evidence and learns no parameter | research knowledge; instance/beliefs.py | n/a (not an adaptive policy) | site/index.html:229 "Consolidation: Sleep, once you turn it on" | **borderline**: consolidation is on without Sleep |
| Predictive resource regulation (`resources/forecast.py`) | **off**: predictive_regulation false (store.py:116; setup writes false) | resources/policy.py:204-229 | none claimed | CAPABILITIES.md:33 "Off until you turn it on" | match |
| Graph promotion gate (`nsf graph`) | owner command only (cli_graphs.py:86; console/server.py:281 → graphs.py:399) | the instance graph | n/a | — | match |
| Form learning, console results (`artifacts/learn.py`) | **"record"** after setup (code "off", store.py:146). Records reactions only; "apply" is never set by setup | produce.py:554 only under "apply" | none | setup words "the results you keep are remembered" | match (records, changes nothing) |
| Others found | answer calibration maps (webcortex/monitoring.py): fitted offline on the benchmark's development split, static. Dialogue route "intuition" (dialogue/route.py:106; only with a model). Pocket and voice not examined | — | — | — | not assessed |

Summary of defaults:
- **Learned state alters what the person sees or what it does, in a fresh standard install:**
  - Dialogue style learning (wherever a model is set up).
  - Curiosity's futility damping and prediction-error boost, which choose autonomous searches once knowledge exists.
  - Calibration (after 20 settled forecasts of a kind) and evolution's hypotheses, both of which reorder or feed autonomous research.
- **Off:** learning cycle, MCS, Sleep, foresight, predictive regulation.
- **Inactive until gated evidence exists:** strategies.
- **On but inert until the person allows a folder:** regulation, routing statistics, skills and reflexes.

## Demo re-runs

All runs were in a scratch HOME. The script is `scripts/e1_demos.sh`; outputs are in `raw/e1_demo_*.txt`.

| Demo (kind) | Command | Recorded | Observed | Match? |
|---|---|---|---|---|
| Learning demo (D) | `scripts/learning_demo.py --out $D/ld --scratch $D/s` | 3 nights "Practice cannot match yet: 13 of 60"; links 1-3 not reached, link 4 not built; exit 0 (docs/learning/STATUS.md:69; evidence/learning_demo/transcript.txt) | same transcript word for word (ids differ); exit 0 | MATCH |
| Learning deferral check (D) | `candidate._child(DEFER_EVERYTHING)`, seeds 1000-1035, change share 0.6, `keep()` (as in tests/learning/test_learning_deferral.py) | eligible, gain 0.473, LB 0.225, 198 right acts given up, 453 days (STATUS.md:24) | eligible, 0.4735, 0.2249, 198, 453 | MATCH |
| Learning cycles bench (D) | `scripts/bench_learning_cycles.py run --split development` | steady 0.624 / 0.672 / +0.048; churn 0.558 / 0.645 / +0.086; round-robin 0.866 / 0.777 (docs/mcs/BASELINE.md:133-134) | identical to 3 decimals | MATCH |
| Sleep demo, part 1 (D) | `scripts/sleep_demo.py --part 1` | 9 of 9 checks; one cycle adds 20,480 B; quiet 10 of 10 (CAPABILITY_MATRIX.md:228,258; RESULTS.md:115) | 9 of 9; 20,480 B; 10 of 10 | MATCH |
| Sleep demo timings (wall clock) | same run | steps p50 0.466 / p95 22.56 / max 128.4 ms; owner write 2.68 → 8.67 ms (CAPABILITY_MATRIX.md:82,91) | 4.27 / 30.7 / 534 ms; 4.96 → 6.47 ms | DIFFER. Expected for wall clock, but the doc also disagrees with the committed `sleep_demo.json` (p95 59.59, max 1534, 13.65 ms): stale doc |
| Sleep bench, 4 of 60 instances (D) | `scripts/bench_sleep.py run --split development --n 4 --cycles 14 --arms all` | default sleep 0 tasks queued, all `allowance_spent`; default − existing = 0 (RESULTS.md:23,48) | 0 tasks; 660 `allowance_spent` + 12 `nothing_admitted`; difference 0.0000 | MATCH. File sizes differ (schema grew since a83408b); the 1.2548 growth ratio was not recomputed |
| Nervous evaluator, default stand-in (S) | `acceptance.nervous.run --arms learning_off --families B,C --seeds 0,1 --error-rate 0` | B 67/106, C 50/54, 8 out of tokens, false verification 0 (nervous/STATUS.md:69) | B 67/106, **C 44/54**, 8, 0 | DIFFER: 6 `remove` tasks (C/004, 013, 021, seeds 0-1) now refused (`risk_above_objective`), consistent with D-P5 (deletion counts as irreversible). STATUS.md:69 is stale |
| Nervous evaluator, naive stand-in (S) | same + `--standin naive` | B 4/106, C 41/54, 6, 64 refused repeatedly (n3 README:16) | B 4/106, **C 35/54**, 6, 64 | DIFFER: the same 6 tasks |
| Foresight confirmation 2 (S) | `acceptance.foresight.encounters --arms full_owner_yes --seeds 8,9,10,11 --repeat-old 0.5 [--foresight ARM]` | full 144, fixed rules 144, current 131 of 272 (foresight/STATUS.md:23,153,184) | 145, 145, 132 (repeat run identical) | DIFFER by +1 in every arm (code change since 2026-12-14); conclusions unchanged: full = fixed rules (endpoint not met), +13 over current |
| Dialogue "simulated people" | `scripts/dialogue/people.py` | 48 % worse, 1 person, 8 probes (dialogue/README.md:107) | **not run**: every reply comes from the real model (world.py:12) | unverified |
| Sleep demo, part 2 | `scripts/sleep_demo.py --part 2` | — | not run: starts a real `nsf start` process tree | unverified |

None of the re-runs shows a gain from learning, which agrees with every evidence doc.

## Findings

Each finding was tried against a refutation; the attempt is given.

**F1. Dialogue style learning changes replies by default without shown benefit. E1 violation. PROVEN (D config, S
prompt change; benefit taken from the docs).**
- **On by default.** talk/learn are True (dialogue/config.py:13). The only gate is an answer model (turn.py:128,38),
  and setup step 6 configures one in the standard install.
- **Scripted stand-in run.** Feedback over 6 conversations, then `learn.consolidate(gateway=None)`. It adopted a
  "length −1" habit. The next system prompt gained "Length: shorter than feels natural", and its size line went from
  "two to five sentences" to "one or two" (raw/e1_mech_exec.json → b_dialogue; consumer compose.py:123-127).
- **Benefit.** The only measurement is 48 % worse, with 1 simulated person over 8 probes, against an aim of 25 %
  better (dialogue/README.md:107,116).
- **Refutation tried.**
  - *Adoption with a real model needs 3 agreeing conversations plus a replay (learn.py:122-155).* True, but that is a
    consistency check on the habit, not a benefit test. That path was not run (it needs model calls).
  - *The person can refuse it in How we talk.* It is still on until they do.
  - *On a Mac with no model server, it is inert.* True, but that is not the standard Linux install.
- The finding stands.

**F2. Nervous regulation is described as "Off (runs inside Sleep)", but it also runs with Sleep off and writes live
settings with no shadow mode. Public-wording MISMATCH; dormant E1 risk. Write PROVEN (D); worker trigger C.**
- **Fresh copy.** No stored nervous row, regulation_frozen=false, Sleep off, 0 grants. The background pass is
  skipped as "no_grant".
- **Staged copy.** One files grant, 25 route pairs, 40 verified episodes; Sleep still OFF. `consolidate.background_pass`
  ran regulate, and the live `exploration_share` went 0.1 → 0.12 (set_by "regulation:np_…", a policy row in force)
  (raw/e1_mech_exec.json → a_regulation).
- **Trigger with Sleep off.** The research worker calls this pass hourly when Sleep is off
  (webcortex/scheduler.py:1108-1122, comment "NERVOUS SPEC 14.2: with sleep off, the nervous background pass").
  `regulation.step`'s only caller is consolidate.py:473.
- **Wording.** CAPABILITIES.md:83 says "Off (runs inside Sleep)". docs/nervous/STATUS.md:102 ("background pass hourly
  under a grant") and V1_RELEASE_RECORD.md:288 ("writes live settings whenever a grant is live") are right.
- **Refutation tried.** *A fresh install has no grant, so nothing changes by default.* True, and so it is not an E1
  default violation today. However, setup's own step 14 grants a folder when the person types one. From then on:
  - regulation retunes live settings without the owner's yes, contradicting README.md:41 ("No … change to itself
    without your yes");
  - routing "learned" (policy.py:29) picks actions from learned statistics with no shown benefit.
- The end-to-end worker path was not executed: C for the trigger. Owner decision D-V7 is still open.

**F3. Research on its own is on by default, and its adaptive ranking changes which searches run, with no measured
gain. E1 candidate. Switches and futility factor PROVEN (D); end-to-end change C.**
- **Switched on.** Setup turns autonomy on (20 searches a day). Learning-progress is off, but the futility damping
  (proven: 3 "unchanged" results gave a factor of 0.0625) and the prediction-error boost are always on.
- **Feeds into the ranking.** Calibration (after 20 settled forecasts of a kind, evolution.py:742) and evolution's
  hypotheses (autonomy.py:761-777) feed the same ranking.
- **Benefit.** "no measured gain at the shipped defaults" (genesis/BENCHMARK_RESULTS.md:431); "calibration not a gain"
  (FINAL_EVALUATION.md:223).
- **Refutation tried.** *A fresh individual has no candidates* (proven empty), so there is no effect on day 1. The
  effect appears once research has settled knowledge, which happens in normal use. *Is futility damping "learning"?*
  It is outcome-driven adaptation of a policy, so it is in scope.
- **Severity.** Lower than F1: the person does not see these searches directly, but they are actions under the
  person's budget.

**F4. Public wording mismatches (D, quotes in raw/e1_public_wording.md).**
- site/index.html:16 (og:description) says "…learns only what you accept". Style learning is adopted without
  acceptance, and README.md:41 itself names that exception.
- docs/CAPABILITIES.md:91 says "measured with two simulated people, not shown with real ones". This implies the
  benefit was shown in simulation. The only measure was **worse**, with 1 person (dialogue/README.md:107,156).
- README.md:40 ("It learns how you like to be talked to") is the README's lead line on learning and carries no
  "not shown" caveat. The same gap is at README.md:126 and docs/guide/CONVERSATION.md:34-53.
- CAPABILITIES.md:83: see F2.
- **Borderline wording.**
  - site/index.html:306,384 and docs/guide/SLEEP.md:9: "applies nothing by itself" / "no setting changes". Under a
    grant, Sleep's regulate step writes live settings.
  - site/index.html:229 "Consolidation: Sleep, once you turn it on". Consolidation is on without Sleep.
  - README.md:128 "has to show that it helps before it becomes part of how your Neuro agent decides". Style learning
    and futility damping are part of how it decides without having shown that.
  - Growth framing ("developing connectome", "Intelligence that evolves… sleeps on the rest", "Grow") at site:11, 24,
    66, 223, 287-288 and README.md:225, while Sleep ships off and no gain is shown.
- **Matches.** 25 of 44 sentences match, including every stated default on the site and the Get page.

**F5. Recorded numbers are partly stale; no conclusion changes (D/S, table above).**
- docs/nervous/STATUS.md:69 is stale: C 50/54 is now 44/54, after D-P5.
- foresight/STATUS.md is +1 per arm.
- CAPABILITY_MATRIX.md:82,91 timings disagree with the committed json.
- The sleep growth ratio (1.2548 against the 1.25 margin) was not recomputed after the schema grew. It is now unknown
  whether it still exceeds the margin (HYPOTHESIS).

**F6. E2: no learning mechanism that is on has shown a gain against a matched baseline on held-out cases. PROVEN from
the docs and re-runs (D/S).**
- **Learning mechanisms that are on:** style, curiosity ranking, calibration, evolution. Each one's evidence is "not
  shown", "worse" or "no measured gain".
- **Mechanisms with a positive comparison are off or gated:**
  - foresight fixed rules: +2.9/+4.8 points, stand-in model, off by default;
  - strategies: development worlds only, cannot pass the gate.
- **The one on-by-default mechanism with a held-out gain is kind_choice.** It scores 67.5 % vs 40.0 % on 160 held-out
  questions, but its bar was not met. It is a model-driven choice, not learning.
- E2 is therefore not met by learning in the deterministic evidence. Whether kind_choice counts as "a mechanism" for
  E2 is the criterion owner's reading; a live (L) check belongs to another lane.

## Files

- Scripts: `scripts/e1_env.sh` (scratch HOME), `scripts/e1_setup.sh`, `scripts/e1_mech_exec.py`, `scripts/e1_demos.sh`.
- Raw: `raw/e1_setup_meta.json`, `raw/e1_mech_exec.json`, `raw/e1_mechanisms.md`, `raw/e1_public_wording.md`,
  `raw/e1_demo_*.txt` (7 files).

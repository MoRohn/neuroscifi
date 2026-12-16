# E1: public wording about learning, checked against the evidence docs

Read-only extraction, 2026-12-16, worktree `uat` (branch uat-2026-12-16, HEAD fc87ff52). Sources: README.md,
site/index.html, site/get/index.html (scripts/site/build_site.py adds no learning wording), docs/CAPABILITIES.md,
docs/guide/{CONVERSATION,SLEEP,FORESIGHT,WEB_CORTEX}.md. Grep: learn|adapt|improv|better|sleep|style|habit|foresight|
instinct|reflex|skill|practi|calibrat|on its own|curio|remember|tune|evolv (+ autonom, by itself, developing, grow).
Setup facts used: fresh `nsf setup` = autonomy ON (20 searches/day), form_learning=record; consolidation true,
kind_choice true, strategy_selection "gate", calibrated_forecasts true, mcs_* off, predictive_regulation false,
curiosity_learning_progress false, learning "off", sleep false, foresight "off", dialogue {talk: True, learn: True}.
Purely descriptive sentences (e.g. "one file holds ... skills") are omitted unless they carry a state or benefit claim.

## A. Public sentences

| # | file:line | quote (trimmed) | mechanism | (a) default claimed | (b) benefit claimed | verdict |
|---|---|---|---|---|---|---|
| 1 | README.md:35 | "Thinking, acting, sensing and learning are one loop ... cognition → action → experience → learning → consolidation → evolution, around one developing artificial connectome." | whole loop | implied running | implied growth | BORDERLINE: every learning stage that changes decisions is off/no gain (CAPABILITIES:202) |
| 2 | README.md:40 | "It learns how you like to be talked to, not to agree with you." | dialogue style learning | on (implied) | implied fit | BORDERLINE/MISMATCH: on by default (dialogue learn=True) but "Learning is not shown to make replies fit better", 48 % worse (docs/dialogue/README.md:107,116); no caveat here |
| 3 | README.md:41 | "No knowledge, skill or change to itself without your yes ... The one thing it picks up by itself is how you like to be talked to ... Experimental learning ... is off by default." | all learning | style on, rest off | none | MATCH (research policy update is advisory only, evolution.py:1251; regulation needs Sleep on) |
| 4 | README.md:122 | "It researches on its own under a daily cap, choosing what to look into by expected information gain" (status On) | webcortex autonomy/curiosity | On | none | MATCH on state (setup turns it on); no gain at shipped defaults (genesis/BENCHMARK_RESULTS.md:431) |
| 5 | README.md:125 | "Several verified episodes of a task become a skill, tried in trials and promoted by you; a promoted skill runs without a model call." (When allowed) | nervous skills/reflex | when allowed | fewer model calls | MATCH: stand-in 28→7 calls, success unchanged (CAPABILITIES:133; nervous/STATUS.md:18-22) |
| 6 | README.md:126 | "it learns each person's preferred manner from what they say and from what recurs, never from how long they stay" | dialogue style learning | On | implied | BORDERLINE: same as #2, links dialogue/README which says not shown |
| 7 | README.md:128 | "Sleep ... Foresight: it compares what it expected with what happened, to learn which check to make first ... Each has to show that it helps before it becomes part of how your Neuro agent decides." | sleep, foresight, learning cycle, MCS | Experimental | none yet | BORDERLINE: states correct, but "has to show that it helps" is not enforced: owner can turn Sleep on (its regulation step writes live settings, sleep/phases.py:1530, nervous/regulation.py) and `nsf nervous foresight adopt` needs no proof |
| 8 | README.md:181 | alt: "research on its own (on) and Sleep (off)" | autonomy, sleep | on / off | - | MATCH |
| 9 | README.md:225 | "Predict · Calibrate · Remember · Grow" | tagline | - | implied | BORDERLINE: calibration not a gain (genesis/FINAL_EVALUATION.md:223; Brier worse than constant on withheld, mcs/KNOWN_LIMITATIONS.md:122); growth not shown |
| 10 | site/index.html:11,24,66,223 | "One developing artificial connectome." | identity | - | implied development | BORDERLINE: no development/gain shown (learning/STATUS.md:10-13) |
| 11 | site/index.html:16 | og: "... checks its own work and learns only what you accept." | all learning | - | - | MISMATCH: style learning is picked up without acceptance, on by default (README:41 itself names the exception; site:237 too) |
| 12 | site/index.html:215 | "Thinking, acting, sensing and learning are not separate tools ...; they are one loop through the same individual" | loop | implied running | - | BORDERLINE (as #1) |
| 13 | site/index.html:228 | "Learning: Only verified outcomes become skills and knowledge." | skills, knowledge | - | - | BORDERLINE: style habits come from conversation signs, not verified outcomes (dialogue/README.md:54-57) |
| 14 | site/index.html:229 | "Consolidation: Sleep, once you turn it on: a night window to look back, tidy and report." | consolidation | off (Sleep) | - | BORDERLINE: consolidation of expired events is ON by default (config consolidation=true; CAPABILITIES:84) independent of Sleep |
| 15 | site/index.html:230 | "Evolution: New capabilities arrive as proposals you accept." | knowledge evolution | - | - | MATCH (evolution policy weights advisory, evolution.py:1251) |
| 16 | site/index.html:237 | "No knowledge or skill without your yes ... Only how you like to be talked to is picked up as you talk ... refuse it or switch it off." | all | style on | - | MATCH |
| 17 | site/index.html:272-273 | "It remembers how: Several verified episodes ... can become a skill ... runs without a model call only after you promote it." | skills/reflex | owner promotion | - | MATCH (nervous/STATUS.md:20-23) |
| 18 | site/index.html:287-288 | "Intelligence that evolves" / "It remembers what it verified, and sleeps on the rest." | sleep | implies sleeping | implied | BORDERLINE: Sleep ships off (sleep false); "evolves" with no gain shown |
| 19 | site/index.html:306-307 | "Nothing it finds is applied by itself." / "Off until you turn it on" | sleep | off | none | BORDERLINE: off MATCH; but with Sleep on and a live grant, `nervous.regulate` writes live settings unless frozen (CAPABILITIES:83) |
| 20 | site/index.html:312-313 | "a learning cycle ... and a metaplastic system ... Both are kept off: each has to show that it helps first." Experimental | learning, MCS | off | none | MATCH (learning off; mcs_plasticity off; no look run, mcs/KNOWN_LIMITATIONS.md:241-243) |
| 21 | site/index.html:380-381 | "Experimental, off by default ... built and kept off. Sleep is off until you turn it on." | learning, MCS, sleep | off | - | MATCH |
| 22 | site/index.html:383 | "A change has to pass checks set beforehand, and nothing is switched on by itself" | learning keep rule | off | - | BORDERLINE: a defer-everything candidate passes the keep rule (learning/STATUS.md:22-26) |
| 23 | site/index.html:384 | "Sleep makes no model call and applies nothing by itself" | sleep | - | - | BORDERLINE (as #19) |
| 24 | site/get/index.html:196,201 | "one file ... that holds what your Neuro agent learns" / "everything it learns and remembers" stays private | storage | - | - | MATCH |
| 25 | site/get/index.html:203 | "research on its own (at most 20 searches a day) ... Off until you turn it on: sleep and push." | autonomy, sleep | on / off | - | MATCH with setup facts (style learning on, unmentioned) |
| 26 | CAPABILITIES.md:26 | "The local model chooses the kind of research (67.5 % against 40.0 % ...; it over-sizes more often, a goal it missed)" On | kind_choice | On | 67.5 vs 40 | MATCH (ADR-109, ARCHITECTURAL_DECISIONS.md:9083: bar_met false, disclosed) |
| 27 | CAPABILITIES.md:27 | "Hypotheses with testable predictions, calibration" On | calibrated_forecasts | On | implied | BORDERLINE: "calibration not a gain" (genesis/BENCHMARK_RESULTS.md:428; FINAL_EVALUATION.md:223) |
| 28 | CAPABILITIES.md:32 | "Research modes chosen by outcome statistics (Thompson sampling ...)" Gated: off until a promotion passes | strategy_selection | gate (inactive) | none | MATCH: gate cannot pass, fails closed (genesis/FINAL_EVALUATION.md:251-252) |
| 29 | CAPABILITIES.md:53 | "Discovery: research on its own, chosen by expected information gain, under a daily cap" On (standard install) | autonomy | On | none | MATCH; "Autonomy: no measured gain at the shipped defaults" (genesis/BENCHMARK_RESULTS.md:431) |
| 30 | CAPABILITIES.md:79 | "Recursive learning cycle ..." Experimental (off) "no gain is shown ... a candidate that only defers is judged eligible" | learning | off | not shown | MATCH (learning/STATUS.md:10-13,20-26) |
| 31 | CAPABILITIES.md:80-81 | "Metaplasticity ... Experimental (off; cannot be switched on before a registered look)"; "MCS observation ... Off" | MCS | off | none | MATCH (mcs/KNOWN_LIMITATIONS.md:241-243) |
| 32 | CAPABILITIES.md:82 | "Sleep ... no model call, nothing applied by itself" Off; no gain shown | sleep | off | not shown | MATCH on gain (sleep/RESULTS.md:1-5,148); BORDERLINE "nothing applied" vs row 83 |
| 33 | CAPABILITIES.md:83 | "Bounded self-tuning of the nervous system's settings, reverted on harm" Off (runs inside Sleep) "writes live settings unless you freeze it" | nervous regulation | off | none | MATCH (but contradicts row 82 / site:306 "nothing applied by itself") |
| 34 | CAPABILITIES.md:84-85 | "Consolidation ... On"; "Knowledge evolution with revert (policy updates ...)" On | consolidation, evolution | On | none | MATCH; Learning "no measured gain" (genesis/BENCHMARK_RESULTS.md:429) |
| 35 | CAPABILITIES.md:87-90 | Foresight record/fixed rules/learning/research foresight: Off / Experimental (off); "+2.9 ... +4.8 ... all of it from these fixed rules, none from learning"; "no gain shown" | foresight | off | fixed rules +2.9/+4.8 (stand-in); learning +0.0 | MATCH (foresight/STATUS.md:18-25,57-61,153-157) |
| 36 | CAPABILITIES.md:91 | "Learning how each person likes to be talked to ... On where a local answer model is set up; measured with two simulated people, not shown with real ones" | dialogue style | On | implies shown on simulated | MISMATCH: the "matched better" probe used 1 simulated person and came out 48 % worse, aim 25 % better not met (dialogue/README.md:107,116) |
| 37 | CAPABILITIES.md:92,144 | "Recursive self-improvement: Not built"; "collective learning: Not built" | - | - | - | MATCH |
| 38 | CAPABILITIES.md:109,131-133 | skills from ≥3 verified episodes (proposes only); trials, Wilson gate; reflexes "with a stand-in model 7 of 7, model calls 28 → 7, success unchanged" | skills | On / off until promoted | fewer calls, same success | MATCH (nervous/STATUS.md:18-23,160); live: owner-promoting arm 21-24/172 vs 24-27/172 learning off (CAPABILITIES:104) |
| 39 | CAPABILITIES.md:202 | "A gain from learning: Not shown. The learning cycle, MCS, Sleep and foresight stay off or experimental" | all | off | not shown | MATCH; omits the one learning that is ON (style), also not shown |
| 40 | guide/CONVERSATION.md:34-53 | "It learns how you like to be talked to ... kept only if the replies move the right way without new faults" | dialogue style | on (switch at :61) | implied | BORDERLINE: guide gives no "not shown" note; dialogue/README.md:116 does |
| 41 | guide/SLEEP.md:7-9 | "It is off until you turn it on. `nsf setup` does not turn it on." / "Nothing it finds is applied ... and no setting changes." | sleep | off | - | off MATCH; "no setting changes" BORDERLINE (regulation step, sleep/phases.py:81,1530) |
| 42 | guide/SLEEP.md:89 | "Not shown: that sleep makes your Neuro agent better." | sleep | - | not shown | MATCH |
| 43 | guide/FORESIGHT.md:10-16,154 | "what it learned changed only which view it read first ... never whether a task succeeded"; "ships off"; "What it learns has not made a task succeed." | foresight | off | not shown | MATCH |
| 44 | guide/WEB_CORTEX.md:5 | "On in the standard install: `nsf setup` turns web access on, with Pocket research and research on its own" | autonomy | on | - | MATCH |

## B. Evidence docs: benefit headline per mechanism

| Mechanism | Headline | Criterion met? | file:line |
|---|---|---|---|
| Learning cycle (RECURSIVE) | "Neither is shown" (more capable / better at becoming capable); a defer-everything candidate passes the keep rule (gain 0.473, LB 0.225) | NO | docs/learning/STATUS.md:10-13, 20-26 |
| Foresight (PREDICTIVE) | primary endpoint not met twice: 155/272 vs 155/272 and 144/272 vs 144/272 (+0.0); fixed rules +2.9 / +4.8 over current (stand-in model) | NO (gate met, fixed rules only) | docs/foresight/STATUS.md:18-25, 57-61, 153-157 |
| Sleep | "nothing here shows that sleep makes your Neuro agent better"; candidates queued 0 tasks; B-GROW 1.2548 vs 1.25 cap; criterion "Not met, and not testable" | NO | docs/sleep/RESULTS.md:1-5, 16-26, 34-37, 146-152 |
| MCS / metaplasticity (M1) | "No rehearsal and no look has been run ... Whether M1 helps is unknown"; inherited: learning loop below blind round-robin (0.631/0.571 vs 0.786/0.708); Brier worse than constant; predictive regulation fails its shadow criterion | NO look | docs/mcs/KNOWN_LIMITATIONS.md:241-243, 119-124 |
| Dialogue style learning | "Simulated person's manner matched better after learning: 48 % worse [-3.7, +0.26], 1 person, 8 probes; aim 25 % better" → "Learning is not shown to make replies fit better" | NO | docs/dialogue/README.md:107, 116-117 |
| Nervous skills/reflexes | "Nothing shows that your Neuro agent learned, improved or became more capable"; reflex saves calls, checker success unchanged; live 1 of 20 | NO (no registered run) | docs/nervous/STATUS.md:17-25, 52-58 |
| Autonomy / curiosity | "Autonomy: no measured gain at the shipped defaults"; learning progress loses on the timer path (0.139 → 0.126), so off | NO | docs/genesis/BENCHMARK_RESULTS.md:431, 100-101; FINAL_EVALUATION.md:304 |
| Knowledge evolution / "Learning" | "no measured gain": loop recovers about half of a same-budget blind schedule (0.49, 0.55) | NO | docs/genesis/BENCHMARK_RESULTS.md:429 |
| Strategy selection (Thompson) | 0.348 vs 0.268 verified per investigation on dev worlds, but "cannot pass its gate", fails closed | NOT promotable | docs/genesis/BENCHMARK_RESULTS.md:354-357; FINAL_EVALUATION.md:251-252 |
| Calibration | Brier 0.122 → 0.022 but the verdict-word rule scores 0.0025: "calibration not a gain" | NO | docs/genesis/FINAL_EVALUATION.md:223; BENCHMARK_RESULTS.md:428 |
| kind_choice (ADR-109) | 67.5 % vs 40.0 % on 160 held-out; over-spends 12.5 % vs 5.6 %; `bar_met: false`, turned on by the lead's reading | NO (bar), disclosed | docs/architecture/ARCHITECTURAL_DECISIONS.md:9078-9085 |
| Research policy update | advisory only: "nothing reads it to change a search" | n/a | src/neuroscifi/webcortex/evolution.py:1247-1251 |

## C. Counts

44 rows: MATCH 25, BORDERLINE 15, mixed 1 (#32), MISMATCH 3 (site/index.html:16; CAPABILITIES.md:91; README.md:40 borderline/mismatch).
No public page claims a measured benefit from any learning mechanism; the gaps are omissions and absolutes
("learns only what you accept", "applies nothing by itself", "has to show that it helps") and growth framing
("developing", "evolves", "Grow", "sleeps on the rest").

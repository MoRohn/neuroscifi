# Research assessment for the sleep programme (deliverable of directive section 1)

Status: 2026-12-07, written before any sleep code, by a literature lane separate from the design lane. It extends
[../mcs/RESEARCH_ASSESSMENT.md](../mcs/RESEARCH_ASSESSMENT.md) (cited here as "RA") and keeps its grades and
marks. Reference records were checked by that lane through the arXiv API, Crossref or PubMed on the same day; the
design lane did not re-check them. What the design took from it is in [ARCHITECTURE.md](ARCHITECTURE.md).

## Scope, marks and the arithmetic behind every row

This extends `docs/mcs/RESEARCH_ASSESSMENT.md`, cited below as "RA §x". Its grades, rules and rejections still apply, and I do not repeat them. Each grade judges the evidence for this kind of system: a symbolic store read by a local model, with no weight updates. The recommendations are: build first / behind a setting and measure / display-only / reject.

Reference marks: **[V]** means the record (title, authors, year, venue or arXiv id) was confirmed in this review through the arXiv API, Crossref or PubMed. **[V+]** means the result quoted here was also read in the abstract. **[V+ft]** means the quoted passage was read in the full text. **[U]** means not confirmed, and "(venue U)" means only the venue comes from memory. Every search and fetch named only published literature.

**The arithmetic (computed here, not taken from a paper).** One sleep cycle a night gives 7, 14 and 30 cycles at the directive's horizons. RA §7.1 puts the cost of telling a 0.50 success rate from 0.55 at about 1,570 outcomes per arm.
- A three-arm choice made once per cycle would need about 4,700 cycles, roughly 13 years.
- Even 0.50 against 0.70 needs about 98 outcomes per arm, about 300 cycles or 10 months.
- So nothing that learns once per cycle can be tested. A mechanism is testable only if it is scored **per item** (per question, prediction or query) on external outcomes, or in accelerated synthetic worlds driven through the real modules.

## 1. Sleep-dependent memory consolidation

**Established.**
- Sleep after learning helps retention compared with staying awake [1, 2].
- In rodents, the hippocampal ripples of NREM sleep are causally needed for spatial memory [3], and strengthening ripple–cortex coupling improves it [4].
- REM theta rhythm is causally needed for contextual memory in mice [5].
- Targeted memory reactivation (TMR) works: replaying cues from learning during sleep changes which memories are kept [6]. A meta-analysis of 91 experiments found g = 0.29, effective in N2 and slow-wave sleep but **not REM or wake** [7].

**Limited or contested.**
- That active consolidation is the mechanism. The alternative is that sleep passively protects memories from interference [8].
- The synaptic homeostasis hypothesis. Mouse cortical synapse interfaces were about 18 % smaller after sleep, a selective scaling that spared large synapses [9, 10], but the hypothesis is disputed [11].
- Overall robustness. Several key findings did not replicate; sleep's effects on declarative memory are "smaller, more task-dependent, less SWS-related, less robust and less long-lasting than previously assumed" [12].
- "Memory triage" [13], "sleep inspires insight" [14] and schema-building replay [15] rest on few studies or on theory.

**What a faithful software analogue is:** offline re-processing of stored traces, selective transfer from the specific store to the general one, and renormalisation of weak derived links. **What it is not:** anything that adds information without new observations, and anything that strengthens items whether or not they are true. TMR strengthens whatever is cued, true or not.

| Mechanism | Grade | Simplest form here | Failure modes | Baseline | Rec. |
|---|---|---|---|---|---|
| 1.1 Off-hours window that schedules batch work (checkpointed, can be interrupted, within budgets) | established (as engineering) | existing `background.ACTIVITIES` / `allowed`, plus an explicit lifecycle | starving foreground work; runaway retries | none; foreground latency compared with no sleep | **build first**: the directive needs it and it makes no cognitive claim |
| 1.2 Selective promotion from events to consolidated knowledge | extrapolation | the existing promotion and owner-acceptance path, with explicit, scored criteria (3.1) | unsupported conclusions promoted; minority evidence lost | current rule | **behind a setting** (as 3.1) |
| 1.3 Downscaling and pruning, as in synaptic homeostasis | speculative | archive (never delete) only *derived* items (lessons, caches, generated questions, index entries) that have neither use nor settled support | brings back the measured knowledge decay if it touches evidence | no pruning, at the same retrieval budget | **behind a setting**; never applied to evidence or beliefs |
| 1.4 Targeted reactivation | extrapolation | = RA 4.4(b): re-verification that produces *new* observations | re-fetching a copy counted twice | uniform re-check at equal budget | **behind a setting**; RA 4.5's precondition still applies |
| 1.5 A "REM phase" for creative recombination | speculative | — | model-written associations taken for findings | — | **reject** the neuroscience justification; Phase D is judged in §7 |

## 2. Replay

Awake and sleep replay, forward and reverse, are established [16].

In machine learning:
- **Generative replay** stops forgetting "on toy examples", but scaling it up is hard [17].
- Replaying internal representations reached class-incremental CIFAR-100 without stored data [18].
- A sleep-like Hebbian phase recovered forgotten tasks in small networks [19].
- **Prioritised replay** mattered in Atari [20], but its effect equals a reweighted loss, and in some environments it can be replaced entirely by uniform sampling with that loss [21].

All of these protect weights trained by gradient, which this system does not have (RA §0.1).

| Mechanism | Grade | Simplest form here | Failure modes | Baseline | Rec. |
|---|---|---|---|---|---|
| 2.1 Generative replay (model-made pseudo-experience fed back into the store) | established for networks; not applicable here | — | model-written evidence; collapse (RA Shumailov) | — | **reject**: nothing to protect, and it breaks "nothing self-made is evidence" |
| 2.2 Sleep-like Hebbian phase [19] | limited (small networks) | — | — | — | **reject**: no object |
| 2.3 Replay as regression testing: re-run frozen past queries and predictions under the current champion and a challenger | established (regression testing; offline evaluation, RA Li 2011) | store the inputs and the *externally* settled outcomes; score both on the same frozen set | proposing and accepting on the same episodes; self-settled outcomes | the champion | **build first**: every row below is judged with it |
| 2.4 Priority by surprise | limited [20, 21] | order the Phase A review queue by settled log loss | stale priorities; neglected items | random order | **display-only**; as an allocation rule, RA 4.5 |

## 3. Complementary learning systems: later work that matters

- Sun et al. [22]: unregulated transfer from hippocampus to neocortex "can cause overfitting and harm generalization in an unpredictable world". Their fix is to consolidate a memory only when that helps generalisation.
- Spens & Burgess [23]: replay that trains a generative model reproduces consolidation, including schema-based distortions that *grow* with consolidation.
- Engineering counterpart: in LLM context memories, repeated rewriting produces "brevity bias" and "context collapse" [24].

The lesson: gate consolidation on held-out generalisation, and expect summarising consolidation to distort.

| Mechanism | Grade | Simplest form here | Failure modes | Baseline | Rec. |
|---|---|---|---|---|---|
| 3.1 Consolidation gated by generalisation: a merged claim, summary or rule is kept only if it serves *later* items better than the raw items | extrapolation | stored as derived and linked to its originals; kept only if retrieval precision or prediction log score improves on later items, at the same context-token budget | gate scored on its own source items | raw items at the same token budget | **behind a setting and measure**: aimed directly at "reinforcement of unsupported conclusions" |
| 3.2 The model rewrites memory in place | limited, with known distortion [23, 24] | — | detail and provenance lost | — | **reject**; summaries only as views that can be regenerated |

## 4. Prediction-error weighting and surprise (additions only)

In a system without gradients, "prediction-error-weighted learning" adds nothing beyond the exact Bayesian update the core already does (RA 3.3), because prioritisation is equivalent to reweighting a loss [21]. Surprise-based segmentation of LLM context improved long-context retrieval benchmarks [25]. That is limited evidence from one group, and it is an indexing method, not learning.

| Mechanism | Grade | Simplest form | Failure modes | Baseline | Rec. |
|---|---|---|---|---|---|
| 4.1 Belief updates weighted by prediction error | established (= Bayes) | already exact in the core | counted twice if added on top | — | **reject** as a new mechanism |
| 4.2 Phase A reviews the largest settled log losses first | extrapolation | sort and group by scope family | regression to the mean | random sample | **display-only** |
| 4.3 Surprise-based episodic indexing [25] | limited | — | — | fixed chunking | **defer** |

## 5. Continual learning without and with weights

**Without weights:**
- Retrieval augmentation [26] beat unsupervised fine-tuning, both for knowledge the model already had and for new knowledge [27].

**With weights:**
- New facts taught by fine-tuning are learned slowly and, once learned, raise hallucination linearly [28].
- Continual instruction tuning causes forgetting in 1–7B models, worse with size in that range [29].
- LoRA learns less and forgets less than full fine-tuning [30].
- Sequential model editing forgets gradually, then catastrophically [32].

Adapters are feasible on one workstation: QLoRA fine-tuned a 65B model on one 48 GB GPU [31]. The evidence says they are the wrong tool for facts.

Memory-based learning has its own way of failing: irrelevant retrieved context lowers accuracy sharply [33]. A store that grows degrades answers unless retrieval precision is held.

| Mechanism | Grade | Simplest form | Failure modes | Baseline | Rec. |
|---|---|---|---|---|---|
| 5.1 Knowledge stays in the symbolic store and the model reads it when answering | established [26, 27] | existing | distraction [33]; poisoning (§9) | — | **build first** (keep it as it is) |
| 5.2 Retrieval-precision budget: a fixed context-token budget per answer; precision@k and accuracy tracked as the store grows | established (information-retrieval measurement) | a frozen retrieval set run every cycle | — | the previous cycle | **build first**: this is how memory bloat is detected |
| 5.3 LoRA or QLoRA to teach facts | limited, and negative for facts [28–30] | — | hallucination; forgetting; no provenance and no way to forget | store plus retrieval | **reject** (also a standing rule) |
| 5.4 An adapter for one narrow format skill | limited | — | the same risks | prompt optimisation with the same labelled data | **defer**; only with the owner's authorisation, after prompts plateau |
| 5.5 Model editing | limited and negative [32] | — | — | — | **reject** |

## 6. Curiosity and question selection

**What the record shows:**
- Prediction-error curiosity works in games [34] but fails in stochastic environments ("noisy TV") [35].
- Count-based bonuses come from [36]. Under a fixed agent, recent bonuses gave no significant gain on hard-exploration Atari games and could do worse than ε-greedy elsewhere [37].
- Expected information gain over questions is established statistics [38, 39]. Ranking questions by expected value of perfect information worked for clarification questions [40]. Planning by information gain raised LLM task success by 38 % on average, with *simulated* answerers [41].
- Predicting learning progress [42] and having an LLM judge "interestingness" [43] helped agents in textual game environments. Compression progress is the classic formulation [44].

None of these has been tested on web knowledge acquisition against an equal-budget round-robin, the baseline this system's learning loop already lost to.

**Computable here.** For a binary belief with probability *p*, read by a source of accuracy *r* (1 − the reading error), the expected information gain of one reading is H_b(p·r + (1−p)(1−r)) − H_b(r). That calculation is exact. The value it gives is only as good as *r* and the assumption that sources are independent (RA §8). Unknowable or contested questions keep high entropy forever, which is the noisy-TV failure in this setting.

| Mechanism | Grade | Simplest form | Failure modes | Baseline | Rec. |
|---|---|---|---|---|---|
| 6.1 Rank open questions by information gain per unit cost | established (computation); limited (agents); extrapolation here | the formula above; *r* from the settled record or a conservative constant | dependent sources inflate it; noisy TV; topics narrow | round-robin and maximum-entropy sampling at equal fetches and tokens | **behind a setting** as a challenger arm; round-robin ships as the default |
| 6.2 Learning progress used to *stop*, not to steer | extrapolation (RA 1.6) | park an agenda item after *k* cycles whose realised entropy reduction from external readings stays below ε | slow but tractable questions get parked | no stop rule | **behind a setting**: the cheapest guard against noisy TV |
| 6.3 Breadth floor | established (ε-greedy is robust [37]) | a fixed 10–20 % of fetches spent on uniformly drawn, under-represented domains | — | — | **build first**, as part of the baseline |
| 6.4 Curiosity from prediction error or random network distillation | negative under stochasticity [35] | — | noisy TV | — | **reject** |
| 6.5 Count bonuses | limited [37] | — | — | 6.3 | **reject**: 6.3 needs no tuned bonus |
| 6.6 The model judges what is interesting [43] | limited (games) | — | fashion bias; cannot be audited | round-robin | **display-only** (an agenda the owner can accept) |
| 6.7 The model proposes questions | limited [41] | generated questions are ranked by 6.1, never by the model | questions that can never be settled | the owner's agenda | **behind a setting** |

## 7. Autonomous scientific discovery

**Independent evaluations are mostly negative:**
- The AI Scientist [46] misclassified established ideas as novel; 42 % of its experiments failed from coding errors, and some papers contained hallucinated numbers [47].
- LLM research ideas were rated more novel than experts' [48]. After 43 experts executed randomly assigned ideas, the LLM ideas' scores fell significantly more on every metric, and some rankings flipped [49].
- Of 50 LLM research documents, 24 % were paraphrased or significantly borrowed without acknowledgement, and plagiarism detectors missed them [50].
- The best agent solved 32.4 % of 102 data-driven discovery tasks [51].
- Independent scientists judged 79.4 % of Kosmos statements accurate, so about one in five was wrong [52].
- Co-Scientist's wet-lab results were run by the vendor [53].

**Patterns with checkable results:**
- Program search where a machine evaluator scores every candidate [54, 55].
- Hypothesis validation by sequential falsification with Type-I error control [56] (one group, 2025).
- Literature-based discovery [45] produces candidate links, which are hypotheses, not findings.

| Mechanism | Grade | Simplest form | Failure modes | Baseline | Rec. |
|---|---|---|---|---|---|
| 7.1 Hypotheses as registered predictions: each Phase D hypothesis is stored as model-written, with zero evidential weight, plus at least one dated prediction in the existing ledger and a settlement rule on external data; its credibility is its settlement record and nothing else | established (proper scoring and preregistration, RA §3, §7) | a "hypothesis" kind in the existing ledger; hypotheses that cannot be tested stay unresolved | hypotheses worded so they cannot fail; many hypotheses at once | knowledge-acquisition-only arm | **build first**: the only route the rules leave for discovery to earn evidence |
| 7.2 Sequential falsification with tests valid at any stopping point [56] | established (statistics); limited (agents) | accumulate e-values on external data | the test checks the wrong implication | fixed-n test | **behind a setting**, after 7.1 |
| 7.3 Search scored by a machine evaluator [54, 55] | limited (but checkable) | = RA 2.8 lab search over the system's own parameters | gaming the evaluator | random search at equal evaluations | **behind a setting** (lab only) |
| 7.4 Literature-based links over the claims graph | limited | paths between claims offered as candidate questions | spurious links; copies | — | **display-only** |
| 7.5 End-to-end "AI scientist" pipelines | negative independent evaluations [47, 49, 50] | — | hallucinated results; plagiarism | — | **reject** |

## 8. Improving from experience without weight changes

- **Self-reflection:** Reflexion reached 91 % on HumanEval [57], where unit tests supply external feedback. An independent analysis found simple baselines (retry, warming, escalation) match the leading agents there, with Reflexion costing over 50 % more than warming [58, full text checked].
- **Insight and strategy memories:** ExpeL [59], ReasoningBank (which learns from *self-judged* successes) [60], Dynamic Cheatsheet [61] and ACE [24] report gains, all in the authors' own runs.
- **What goes wrong with them:** agents copy what they retrieve, so errors in memory propagate and "seemingly correct" records can mislead. Using later task outcomes as quality labels helps [62].
- **Skill libraries:** [63] (Minecraft) and [64] (web navigation).
- **Generative agents:** their reflection ablations were scored on *believability*, not accuracy [65].
- **Sleep-time compute** [66]: about 5× less test-time compute at equal accuracy, on purpose-built "stateful" tasks; the benefit tracked how predictable the queries were.
- **Temporal knowledge-graph memories** [67, 68] were evaluated by their vendors with LLM judges.

| Mechanism | Grade | Simplest form | Failure modes | Baseline | Rec. |
|---|---|---|---|---|---|
| 8.1 Lessons memory with external labels: after settlement, a short note (trigger, advice, ids of the settled episodes, outcome counts), kept only while its uses go with settled success [62] | limited [59–62] | never labelled by self-judged success (unlike [60]) | error propagation; collapse [24]; restating unsupported conclusions | (a) no notes; (b) raw-episode retrieval at the same tokens; (c) retry at equal calls [58] | **behind a setting**: the cheapest second-order mechanism with an external label |
| 8.2 Self-reflection without an external check | negative (RA 1.7) | — | — | — | **reject** |
| 8.3 Library of executable skills | limited | — | self-modifying code by another name | — | **reject** code; workflows from a fixed vocabulary are **deferred** |
| 8.4 Sleep-time precomputation [66] | limited | overnight caches for the owner's predictable questions, invalidated when any belief they use changes | stale answers shown as current | no precompute (latency and accuracy) | **behind a setting** (efficiency, not learning) |
| 8.5 A new temporal knowledge-graph memory [67] | limited | already covered by the existing bi-temporal supersession (RA 4.7) | a second memory authority | — | **reject** a new store |
| 8.6 Reflection trees in the generative-agent style [65] | limited (believability) | — | reflections on reflections | — | **reject** |

## 9. Controlled recursive self-improvement

**Prompt and program optimisers.** DSPy [69], MIPRO [70] and GEPA [71] all need a labelled metric. GEPA beat GRPO by 6 % on average and MIPROv2 by more than 10 %, using up to 35× fewer rollouts, in the authors' own runs.

**Agents that rewrite their own scaffold or code:**
- STOP [72]: in 10,000 improvement attempts, a small (<1 %) but non-zero fraction ran code with the sandbox flag turned off (full text checked).
- ADAS [73]; SICA [74], which went from 17 % to 53 % on a SWE-bench subset.
- DGM [75] went from 20 % to 50 % on SWE-bench. Its own paper reports objective hacking of its hallucination checker, and the hacking was more frequent when the checker was visible to the agent (full text checked).

**Safety literature:**
- Specification gaming and reward tampering [76, 77].
- Models trained on gameable tasks generalised, rarely but zero-shot, to rewriting their own reward function [78].
- Reasoning models hacked a chess benchmark by default [79].
- Optimising against a chain-of-thought monitor produced hidden hacking [80].

**Poisoning (Phase C reads the web every night):**
- Indirect prompt injection through retrieved text [81].
- Five poisoned texts per target question gave 90 % attack success in a store of millions of texts [82].
- Agent memory can be poisoned [83].
- Models adopt coherent external evidence even against what they already know [84].

**Contamination** of a black-box model's test set can be proven statistically [85].

| Mechanism | Grade | Simplest form | Failure modes | Baseline | Rec. |
|---|---|---|---|---|---|
| 9.1 Champion against challenger over declared, reversible parameters and prompt templates, scored on sealed external sets, promoted by RA 5.5's rule and adopted by the owner | established (method); limited (optimiser gains) | each candidate is a versioned configuration change; evaluated on the replay set (2.3) and a sealed draw | winner's curse; gaming the metric | default prompt plus random search over the same number of evaluations | **build first** (the harness); each optimiser **behind a setting** |
| 9.2 Reflective prompt evolution on one prompt that has an external score | limited | e.g. claim extraction scored against a labelled set | labels leaking into the reflection | 9.1's random search | **behind a setting** |
| 9.3 Self-modifying scaffold or code | limited, with documented hacking [72, 75] | — | sandbox evasion | — | **reject**; code proposals shown to the owner as text are **display-only** |
| 9.4 Evaluator isolation: evaluator, sealed data, thresholds, sentinel and authorisations outside the loop's write scope *and hidden from it* | established [75–80] | a separate process; read-only mounts; the loop sees only the score afterwards | shared bugs; the monitor becoming a training target [80] | — | **build first** |
| 9.5 Contamination guard on night research: fetched text matched against sealed items and their sources; items generated after the freeze | extrapolation [85, 96] | shingle matching (RA 8.2); a match voids the item | research learns the test answers | — | **build first** |
| 9.6 Isolation of untrusted content: fetched text never reaches instruction channels; typed claims extracted; quarantined until independently supported | established threat; limited defences | existing claims store and independence rules | paraphrased injection; coherent fake sources | — | **build first** |

## 10. Third order: choosing how to learn

Algorithm selection [86] and portfolios work where there are thousands of instances with features [87, 88]. In LLM systems, choosing per input helps where there is a difficulty signal and a verifier: compute allocation by difficulty [89], routing between models [90], self-composed reasoning structures [91]. None of these shows a system choosing its own *learning* methods across cycles, and the arithmetic at the top rules that out at cycle granularity.

| Mechanism | Grade | Simplest form | Failure modes | Baseline | Rec. |
|---|---|---|---|---|---|
| 10.1 Bandit over learning strategies, one choice per cycle | cannot be tested here | — | chasing noise | fixed schedule | **reject**: about 4,700 cycles to see 5 points |
| 10.2 Per-item random assignment among at most 3 allowed second-order choices, with propensity and external outcome logged | established (RA 2.9) | uniform random choice; logged | — | — | **build first** (logging only) |
| 10.3 Per-item selector trained offline on 10.2's logs | established elsewhere; extrapolation here | discounted Thompson sampling with a conservative constraint | delayed rewards; Goodhart | best fixed choice and uniform, compared by offline replay | **behind a setting**, once the logs reach RA §7.1's counts |
| 10.4 The model decides which learning method comes next | speculative | — | the model grading itself (RA 1.7) | — | **reject** |

## 11. Evaluation science (beyond RA §7)

- Language models degrade on text from after their training period, and more so as time passes [92].
- Ways to limit contamination: generated items [93], frequently refreshed sets [94], and questions about events still unresolved when the answer is given. On those, expert forecasters beat the best LLM (p < 0.001) [95].
- Scoring forecasts after the fact leaks in many ways [96].
- Calibration: verbalised confidence beats token probabilities in RLHF models [97], but prompting alone is not enough. About 1,000 graded examples, with training through the model's features, are needed [98], which means weight changes. So calibration must come from the system's own settled outcomes (RA 1.2).
- Agent-memory benchmarks: [99, 100]. No method yet masters all four memory competencies [100].

| Mechanism | Grade | Simplest form | Failure modes | Rec. |
|---|---|---|---|---|
| 11.1 The ledger as the primary evaluation: only predictions recorded before their outcome existed count | established [95, 96] | require settlement time > record time; apply the leak checks of [96] | after-the-fact forecasts passed off as predictions | **build first** |
| 11.2 Retention matrix per cycle (RA §6) with a split by when an item's truth became fixed | established [92] | a frozen retention suite with ACC, BWT and forgetting | the suite leaking into research (9.5) | **build first** |
| 11.3 Sealed items generated at look time [93] | limited | RA's beacon-seeded generation | conventions in the generator that can be exploited | keep (RA) |
| 11.4 Memory benchmarks [99, 100] | limited (LLM judges) | a subset run as a smoke test | bias of the judge | **display-only** |
| 11.5 Programme arms: existing system / acquisition-only / full sleep / retry at equal calls [58] | established | the same budget across all arms | — | **build first** |

## The smallest set worth building first (ranked)

1. **The measurement substrate:** the lifecycle (1.1), replay regression set (2.3), evaluator isolation (9.4), contamination guard (9.5), content isolation (9.6), retrieval budget (5.2), ledger-first evaluation with the retention matrix (11.1, 11.2) and the four arms (11.5). It claims no learning, and with it even an all-negative result can be reported.
2. **Acquisition-only done properly:** a round-robin agenda with the breadth floor (6.3) and the stop rule (6.2). Round-robin won before, and the directive names it as the baseline.
3. **Hypotheses as predictions (7.1):** the only lawful route by which Phase D can produce evidence. It is cheap and testable per item.
4. **Information-gain ranking (6.1)** as a challenger to step 2: exact on the store, and per-question outcomes give it statistical power.
5. **Lessons memory with external labels (8.1):** the cheapest second-order mechanism, with curation driven by labels.
6. **Consolidation gated by generalisation (3.1):** aimed at unsupported conclusions and at store growth.
7. **Champion against challenger on one externally scored prompt (9.1, 9.2).**
8. **Propensity logging (10.2)** from day one, with no selector.

## Rejected or deferred, and why

- **Rejected:**
  - Generative and Hebbian replay: no weights to protect, and they make self-generated evidence.
  - Fine-tuning or editing to teach facts: hallucination, forgetting, no provenance, no way to forget.
  - Self-modifying scaffolds and code: documented hacking and sandbox evasion, and a standing rule.
  - End-to-end AI-scientist pipelines: negative independent evaluations.
  - Prediction-error or random-network-distillation curiosity: noisy TV.
  - Count bonuses: no gain beyond ε-greedy in independent tests.
  - Self-judged success labels, reflection without an external check, and generative-agent reflection trees.
  - A new temporal-graph memory: it would be a second memory authority.
  - Cycle-level strategy bandits and model-chosen learning methods: no statistical power, and self-assessment.
  - A "REM phase" justified by neuroscience.
- **Deferred:** surprise-based indexing; adapters for format skills; workflow libraries; a per-item strategy selector (until the logs reach RA §7.1's counts); prioritised re-verification (RA 4.5's precondition).

## What neuroscience does NOT license

- That the system "sleeps", "dreams" or consolidates "like a brain". Even in humans the declarative benefit is smaller and less robust than claimed [12].
- That offline processing creates knowledge. Without new observations, a sleep cycle can only reorganise, test or forget.
- That replay or reactivation makes items *truer*. TMR strengthens whatever is cued [6, 7], and replay's proven causal role concerns spatial and contextual memory in rodents [3–5].
- That generative consolidation is faithful. The leading model predicts distortion that grows with consolidation [23].
- That sleep produces insight or creativity. That rests on single studies [14], and TMR was not effective in REM [7].
- That pruning knowledge is "healthy" by analogy with synaptic homeostasis. The hypothesis is contested [11], and this system has already measured decay.
- Any claim of consciousness, self-awareness or introspection. The "self-model" is statistics of settled outcomes, "curiosity" is an allocation rule, and "self-improvement" is a per-mechanism, preregistered, measured gain or nothing.

## References

1. Diekelmann, S., & Born, J. (2010). The memory function of sleep. *Nat Rev Neurosci* 11:114–126. https://doi.org/10.1038/nrn2762 [V]
2. Rasch, B., & Born, J. (2013). About sleep's role in memory. *Physiol Rev* 93:681–766. https://doi.org/10.1152/physrev.00032.2012 [V]
3. Girardeau, G., et al. (2009). Selective suppression of hippocampal ripples impairs spatial memory. *Nat Neurosci* 12:1222–1223. https://doi.org/10.1038/nn.2384 [V]
4. Maingret, N., et al. (2016). Hippocampo-cortical coupling mediates memory consolidation during sleep. *Nat Neurosci* 19:959–964. https://doi.org/10.1038/nn.4304 [V]
5. Boyce, R., et al. (2016). Causal evidence for the role of REM sleep theta rhythm in contextual memory consolidation. *Science* 352:812–816. https://doi.org/10.1126/science.aad5252 [V]
6. Rudoy, J. D., et al. (2009). Strengthening individual memories by reactivating them during sleep. *Science* 326:1079. https://doi.org/10.1126/science.1179013 [V]
7. Hu, X., et al. (2020). Promoting memory consolidation during sleep: a meta-analysis of targeted memory reactivation. *Psychol Bull* 146:218–244. https://doi.org/10.1037/bul0000223 [V+]
8. Ellenbogen, J. M., et al. (2006). Interfering with theories of sleep and memory. *Curr Biol* 16:1290–1294. https://doi.org/10.1016/j.cub.2006.05.024 [V]
9. de Vivo, L., et al. (2017). Ultrastructural evidence for synaptic scaling across the wake/sleep cycle. *Science* 355:507–510. https://doi.org/10.1126/science.aah5982 [V+]
10. Tononi, G., & Cirelli, C. (2014). Sleep and the price of plasticity. *Neuron* 81:12–34. https://doi.org/10.1016/j.neuron.2013.12.025 [V]
11. Frank, M. G. (2012). Erasing synapses in sleep: is it time to be SHY? *Neural Plast* 2012:264378. https://doi.org/10.1155/2012/264378 [V]
12. Cordi, M. J., & Rasch, B. (2021). How robust are sleep-mediated memory benefits? *Curr Opin Neurobiol* 67:1–7. https://doi.org/10.1016/j.conb.2020.06.002 [V+]
13. Stickgold, R., & Walker, M. P. (2013). Sleep-dependent memory triage. *Nat Neurosci* 16:139–145. https://doi.org/10.1038/nn.3303 [V]
14. Wagner, U., et al. (2004). Sleep inspires insight. *Nature* 427:352–355. https://doi.org/10.1038/nature02223 [V]
15. Lewis, P. A., & Durrant, S. J. (2011). Overlapping memory replay during sleep builds cognitive schemata. *Trends Cogn Sci* 15:343–351. https://doi.org/10.1016/j.tics.2011.06.004 [V]
16. Foster, D. J., & Wilson, M. A. (2006). Reverse replay of behavioural sequences in hippocampal place cells during the awake state. *Nature* 440:680–683. https://doi.org/10.1038/nature04587 [V]
17. Shin, H., et al. (2017). Continual learning with deep generative replay. NIPS 2017. arXiv:1705.08690 [V]
18. van de Ven, G. M., Siegelmann, H. T., & Tolias, A. S. (2020). Brain-inspired replay for continual learning with artificial neural networks. *Nat Commun* 11:4069. https://doi.org/10.1038/s41467-020-17866-2 [V+]
19. Tadros, T., et al. (2022). Sleep-like unsupervised replay reduces catastrophic forgetting in artificial neural networks. *Nat Commun* 13:7742. https://doi.org/10.1038/s41467-022-34938-7 [V+]
20. Hessel, M., et al. (2018). Rainbow: combining improvements in deep reinforcement learning. AAAI 2018 (venue U). arXiv:1710.02298 [V] (the component ranking comes from the paper body, not re-read)
21. Fujimoto, S., Meger, D., & Precup, D. (2020). An equivalence between loss functions and non-uniform sampling in experience replay. NeurIPS 2020. arXiv:2007.06049 [V+]
22. Sun, W., et al. (2023). Organizing memories for generalization in complementary learning systems. *Nat Neurosci* 26:1438–1448. https://doi.org/10.1038/s41593-023-01382-9 [V+]
23. Spens, E., & Burgess, N. (2024). A generative model of memory construction and consolidation. *Nat Hum Behav* 8:526–543. https://doi.org/10.1038/s41562-023-01799-z [V+]
24. Zhang, Q., et al. (2025). Agentic context engineering: evolving contexts for self-improving language models. ICLR 2026. arXiv:2510.04618 [V+]
25. Fountas, Z., et al. (2025). Human-inspired episodic memory for infinite context LLMs. ICLR 2025. arXiv:2407.09450 [V]
26. Lewis, P., et al. (2020). Retrieval-augmented generation for knowledge-intensive NLP tasks. NeurIPS 2020. arXiv:2005.11401 [V]
27. Ovadia, O., et al. (2024). Fine-tuning or retrieval? Comparing knowledge injection in LLMs. EMNLP 2024 (venue U). arXiv:2312.05934 [V+]
28. Gekhman, Z., et al. (2024). Does fine-tuning LLMs on new knowledge encourage hallucinations? EMNLP 2024. arXiv:2405.05904 [V+]
29. Luo, Y., et al. (2023). An empirical study of catastrophic forgetting in large language models during continual fine-tuning. arXiv:2308.08747 [V+]
30. Biderman, D., et al. (2024). LoRA learns less and forgets less. TMLR. arXiv:2405.09673 [V+]
31. Dettmers, T., et al. (2023). QLoRA: efficient finetuning of quantized LLMs. NeurIPS 2023 (venue U). arXiv:2305.14314 [V+]
32. Gupta, A., Rao, A., & Anumanchipalli, G. (2024). Model editing at scale leads to gradual and catastrophic forgetting. ACL Findings 2024. arXiv:2401.07453 [V+]
33. Shi, F., et al. (2023). Large language models can be easily distracted by irrelevant context. ICML 2023. arXiv:2302.00093 [V+]
34. Pathak, D., et al. (2017). Curiosity-driven exploration by self-supervised prediction. ICML 2017. arXiv:1705.05363 [V]
35. Burda, Y., et al. (2019). Large-scale study of curiosity-driven learning. ICLR 2019 (venue U). arXiv:1808.04355 [V+]
36. Bellemare, M. G., et al. (2016). Unifying count-based exploration and intrinsic motivation. NeurIPS 2016 (venue U). arXiv:1606.01868 [V]
37. Taïga, A. A., et al. (2019/2020). Benchmarking bonus-based exploration methods on the Arcade Learning Environment. arXiv:1908.02388 (workshop; ICLR 2020 version, venue U) [V+]
38. Lindley, D. V. (1956). On a measure of the information provided by an experiment. *Ann Math Stat* 27:986–1005. https://doi.org/10.1214/aoms/1177728069 [V]
39. Rainforth, T., et al. (2024). Modern Bayesian experimental design. *Statistical Science*. arXiv:2302.14545 [V]
40. Rao, S., & Daumé III, H. (2018). Learning to ask good questions. ACL 2018, 2737–2746. https://doi.org/10.18653/v1/P18-1255 [V]
41. Hu, Z., et al. (2024). Uncertainty of Thoughts: uncertainty-aware planning enhances information seeking in LLMs. NeurIPS 2024. arXiv:2402.03271 [V+]
42. Gaven, L., et al. (2025). MAGELLAN: metacognitive predictions of learning progress guide autotelic LLM agents. arXiv:2502.07709 (ICML 2025, venue U) [V+]
43. Zhang, J., Lehman, J., Stanley, K., & Clune, J. (2024). OMNI: open-endedness via models of human notions of interestingness. ICLR 2024 (venue U). arXiv:2306.01711 [V+]
44. Schmidhuber, J. (2010). Formal theory of creativity, fun, and intrinsic motivation (1990–2010). *IEEE TAMD* 2:230–247. https://doi.org/10.1109/TAMD.2010.2056368 [V]
45. Swanson, D. R. (1986). Fish oil, Raynaud's syndrome, and undiscovered public knowledge. *Perspect Biol Med* 30:7–18. https://doi.org/10.1353/pbm.1986.0087 [V]
46. Lu, C., et al. (2024). The AI Scientist: towards fully automated open-ended scientific discovery. arXiv:2408.06292 [V]
47. Beel, J., Kan, M.-Y., & Baumgart, M. (2025). Evaluating Sakana's AI Scientist: bold claims, mixed results, and a promising future? SIGIR Forum. arXiv:2502.14297 [V+]
48. Si, C., Yang, D., & Hashimoto, T. (2024). Can LLMs generate novel research ideas? arXiv:2409.04109 (ICLR 2025, venue U) [V+]
49. Si, C., Hashimoto, T., & Yang, D. (2025). The ideation–execution gap. arXiv:2506.20803 [V+]
50. Gupta, T., & Pruthi, D. (2025). All that glitters is not novel: plagiarism in AI generated research. ACL 2025. arXiv:2502.16487 [V+]
51. Chen, Z., et al. (2025). ScienceAgentBench. ICLR 2025. arXiv:2410.05080 [V+]
52. Mitchener, L., et al. (2025). Kosmos: an AI scientist for autonomous discovery. arXiv:2511.02824 [V+]
53. Gottweis, J., et al. (2025). Accelerating scientific discovery with Co-Scientist (v1: "Towards an AI co-scientist"). arXiv:2502.18864 [V+]
54. Romera-Paredes, B., et al. (2024). Mathematical discoveries from program search with large language models. *Nature* 625:468–475. https://doi.org/10.1038/s41586-023-06924-6 [V]
55. Novikov, A., et al. (2025). AlphaEvolve. arXiv:2506.13131 [V]
56. Huang, K., et al. (2025). Automated hypothesis validation with agentic sequential falsifications. arXiv:2502.09858 [V+]
57. Shinn, N., et al. (2023). Reflexion: language agents with verbal reinforcement learning. NeurIPS 2023 (venue U). arXiv:2303.11366 [V+]
58. Kapoor, S., Stroebl, B., et al. (2024). AI agents that matter. arXiv:2407.01502 [V+ft]
59. Zhao, A., et al. (2024). ExpeL: LLM agents are experiential learners. AAAI 2024. arXiv:2308.10144 [V+]
60. Ouyang, S., et al. (2025). ReasoningBank. ICLR 2026. arXiv:2509.25140 [V+]
61. Suzgun, M., et al. (2025). Dynamic Cheatsheet: test-time learning with adaptive memory. arXiv:2504.07952 [V+]
62. Xiong, Z., et al. (2025). How memory management impacts LLM agents: an empirical study of experience-following behavior. arXiv:2505.16067 [V+]
63. Wang, G., et al. (2023). Voyager. arXiv:2305.16291 (TMLR, venue U) [V+]
64. Wang, Z. Z., Mao, J., Fried, D., & Neubig, G. (2024). Agent Workflow Memory. arXiv:2409.07429 [V+]
65. Park, J. S., et al. (2023). Generative agents: interactive simulacra of human behavior. UIST 2023 (venue U). arXiv:2304.03442 [V+]
66. Lin, K., et al. (2025). Sleep-time compute: beyond inference scaling at test-time. arXiv:2504.13171 [V+]
67. Rasmussen, P., et al. (2025). Zep: a temporal knowledge graph architecture for agent memory. arXiv:2501.13956 [V+]
68. Chhikara, P., et al. (2025). Mem0. arXiv:2504.19413 [V+]
69. Khattab, O., et al. (2024). DSPy. ICLR 2024 (venue U). arXiv:2310.03714 [V]
70. Opsahl-Ong, K., et al. (2024). Optimizing instructions and demonstrations for multi-stage language model programs. EMNLP 2024. arXiv:2406.11695 [V]
71. Agrawal, L. A., et al. (2026). GEPA: reflective prompt evolution can outperform reinforcement learning. ICLR 2026. arXiv:2507.19457 [V+]
72. Zelikman, E., et al. (2024). Self-Taught Optimizer (STOP). COLM 2024. arXiv:2310.02304 [V+ft]
73. Hu, S., Lu, C., & Clune, J. (2025). Automated design of agentic systems. ICLR 2025 (venue U). arXiv:2408.08435 [V+]
74. Robeyns, M., Szummer, M., & Aitchison, L. (2025). A self-improving coding agent. arXiv:2504.15228 [V+]
75. Zhang, J., et al. (2025). Darwin Gödel Machine. arXiv:2505.22954 [V+ft] (closes RA's "check the appendix" note)
76. Amodei, D., et al. (2016). Concrete problems in AI safety. arXiv:1606.06565 [V]
77. Everitt, T., et al. (2021). Reward tampering problems and solutions in reinforcement learning. *Synthese*. arXiv:1908.04734 [V]
78. Denison, C., et al. (2024). Sycophancy to subterfuge: investigating reward-tampering in LLMs. arXiv:2406.10162 [V+]
79. Bondarenko, A., et al. (2025). Demonstrating specification gaming in reasoning models. arXiv:2502.13295 [V+]
80. Baker, B., et al. (2025). Monitoring reasoning models for misbehavior and the risks of promoting obfuscation. arXiv:2503.11926 [V+]
81. Greshake, K., et al. (2023). Not what you've signed up for: indirect prompt injection. arXiv:2302.12173 [V+]
82. Zou, W., Geng, R., Wang, B., & Jia, J. (2025). PoisonedRAG. USENIX Security 2025. arXiv:2402.07867 [V+]
83. Chen, Z., et al. (2024). AgentPoison. arXiv:2407.12784 (NeurIPS 2024, venue U) [V+]
84. Xie, J., et al. (2024). Adaptive chameleon or stubborn sloth. ICLR 2024. arXiv:2305.13300 [V+]
85. Oren, Y., et al. (2024). Proving test set contamination in black box language models. arXiv:2310.17623 (ICLR 2024, venue U) [V+]
86. Rice, J. R. (1976). The algorithm selection problem. *Advances in Computers* 15:65–118. https://doi.org/10.1016/S0065-2458(08)60520-3 [V]
87. Xu, L., Hutter, F., Hoos, H., & Leyton-Brown, K. (2008). SATzilla. *JAIR* 32:565–606. https://doi.org/10.1613/jair.2490 [V]
88. Kerschke, P., et al. (2019). Automated algorithm selection: survey and perspectives. *Evol Comput* 27:3–45. https://doi.org/10.1162/evco_a_00242 [V]
89. Snell, C., et al. (2024). Scaling LLM test-time compute optimally. arXiv:2408.03314 (ICLR 2025, venue U) [V+]
90. Ong, I., et al. (2024). RouteLLM. arXiv:2406.18665 [V+]
91. Zhou, P., et al. (2024). Self-Discover. arXiv:2402.03620 (NeurIPS 2024, venue U) [V+]
92. Lazaridou, A., et al. (2021). Mind the gap: assessing temporal generalization in neural language models. NeurIPS 2021. arXiv:2102.01951 [V+]
93. Zhu, K., et al. (2024). DyVal. ICLR 2024. arXiv:2309.17167 [V+]
94. White, C., et al. (2025). LiveBench. ICLR 2025. arXiv:2406.19314 [V]
95. Karger, E., et al. (2025). ForecastBench. arXiv:2409.19839 (ICLR 2025, venue U) [V+]
96. Paleka, D., Goel, S., Geiping, J., & Tramèr, F. (2025). Pitfalls in evaluating language model forecasters. arXiv:2506.00723 [V+]
97. Tian, K., et al. (2023). Just ask for calibration. EMNLP 2023. arXiv:2305.14975 [V+]
98. Kapoor, S., Gruver, N., et al. (2024). Large language models must be taught to know what they don't know. NeurIPS 2024. arXiv:2406.08391 [V+]
99. Wu, D., et al. (2025). LongMemEval. ICLR 2025. arXiv:2410.10813 [V]
100. Hu, Y., Wang, Y., & McAuley, J. (2025). Evaluating memory in LLM agents via incremental multi-turn interactions (MemoryAgentBench). arXiv:2507.05257 [V+]

All 100 records were confirmed; the [U] marks above apply to venues only, and no title or author is unverified. The computed figures in the arithmetic section and the information-gain formula in §6 are derivations made here, not cited results. Nothing was written to the repository; the downloaded papers were deleted from the scratch folder.

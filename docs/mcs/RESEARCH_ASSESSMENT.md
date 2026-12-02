# Research assessment (deliverable B)

Status: 2026-11-30. Wave 0 of the Metaplastic Cognitive System (MCS) programme, deliverable B of the directive's
section 24: an evidence-graded assessment of the five families the directive names (metacognition, metaplasticity,
predictive coding, complementary learning systems, homeostatic regulation), of the methods it lists, of evidence
dependence and of evaluation science, for a system built from exact conjugate beliefs computed on read, expiring
events with consolidated readings, change detection with owner-confirmed scoped relearning, small linear next-state
graphs behind a promotion gate, a rule executive, lexical claim verification, settled predictions and quarantined
imagination, with no trainable weights.

Source: the Wave 0 scientific review of 2026-11-29. Its grades, recommendations and source marks are kept exactly
as written; nothing is upgraded and no reference is added. The review was read-only with respect to the code and
described the system as briefed; where the code later showed the brief to be inexact, section 9.2 says so. The
house style of the earlier programme's assessment is followed
([../genesis/RESEARCH_ASSESSMENT.md](../genesis/RESEARCH_ASSESSMENT.md)). What the programme did with each
recommendation is in section 9.2 and in [CAPABILITY_MATRIX.md](CAPABILITY_MATRIX.md); nothing recommended here is
built.

## 0. How to read this

**Grade** (exactly one per row) grades what the cited work *actually shown* for the mechanism as stated in that row:

| Grade | Meaning here |
|---|---|
| established evidence | replicated across groups, or standard statistics/control engineering with an analysed failure profile |
| limited evidence | peer-reviewed positive results, but few replications, narrow tasks, human/animal-only, or contested |
| engineering extrapolation | no direct evidence for this use; built by analogy from established methods elsewhere |
| speculative research | theory or framing with no functional evidence that it helps a system like this one |

**Applicable** (yes / only as an analogy / no) is separate from the grade and judges transfer to *this system's
representations*: conjugate posteriors per scope, explicit parameters and strategies, small linear graphs, settled
outcomes. A brain name or a deep-learning result never counts as evidence for the software analogue.

**Recommendation**: *adopt* (early wave), *pilot* (behind the experiment gate, compared with the named baseline at
equal budget), or *reject* (for this system).

**Source marks** in §10: [V] bibliographic record and abstract confirmed online in this review (full texts were not
read; no numeric result beyond what an abstract or record states is verified); [VP] verified in the project's earlier
review, not re-checked here; [U] not verified online.

### 0.1 Three facts that decide most rows

1. **The core already does exact Bayesian updating.** In a conjugate model the weight of a new observation is its
   precision relative to the posterior's (for a Beta(α, β) belief the gain is 1/(α+β+1)). So "precision-weighted
   prediction errors", "importance-weighted consolidation" (EWC/SI/MAS) and "plasticity that falls as knowledge
   becomes validated" (BCM-like) are *already* implemented, exactly, by the arithmetic. What the core does not do is
   choose its own forgetting rate, hazard rate, outlier rate or prior strength. Those are the real metaplastic
   parameters here.
2. **Nothing is trained by gradient.** Mechanisms whose purpose is to stop gradient interference in shared
   distributed weights (EWC, SI, MAS, interleaved replay, MAML, learned optimisers) have no object to act on.
   Sufficient statistics of conjugate scopes do not interfere with each other.
3. **External outcomes arrive slowly and rarely.** Settled forecasts, owner verdicts and verification outcomes are
   tens to hundreds per month, not millions. Any mechanism that learns from those outcomes is power-limited (§7.1);
   mechanisms that score themselves on the scope's *own next observations* (prequential scoring) are not, and are
   still external evidence rather than self-assessment.

## 1. Metacognition

| Mechanism | What it is | Grade | Applicable | Simplest form here | Needs | Failure modes | Baseline to beat | Rec. |
|---|---|---|---|---|---|---|---|---|
| 1.1 Error monitoring from producer-independent signals | Flag a likely error from signals the producer did not generate: contradiction with settled outcomes, disputed/insufficient verification, stale premise, disagreement of independent pipelines. Neuro: conflict monitoring as the source of the error-related negativity (Yeung, Botvinick & Cohen 2004) | established evidence (intrinsic self-review fails without external feedback; external feedback works where reliable: Huang 2024, Kamoi 2024) | yes: the verification states, contradictions and settlements exist | Deterministic rules over existing states produce a typed error flag per answer/prediction; precision and recall measured against later settlement | Settled labels (≥ ~100 errors for a recall CI of ±0.1) | Signal shares a cause with the error (correlated failure); alarm fatigue; confident systematic errors pass | Verification state alone | **adopt** (record and measure first; no control until measured) |
| 1.2 Calibration of the system's own probabilities | Posteriors are calibrated only if the model is right; check with proper scores and, if needed, a recalibration map fitted on settled outcomes | established evidence (methods); measurement pitfalls established (Kumar 2019; Nixon 2019) | yes | Brier and log score with Murphy decomposition per prediction family; recalibration (isotonic or Platt) only for families with ≥ ~200 settled items, else identity | Settled outcomes per family | Fitting on 6–15 items (happened before); drift; ECE gamed by constant predictor | Uncalibrated posterior | **adopt** the measurement; **pilot** recalibration |
| 1.3 Selective prediction / abstention | Answer only when estimated risk is below a target; report the risk-coverage curve (Chow 1970; Geifman & El-Yaniv 2017) | established evidence | yes: extends the executive's ask/defer | Abstain/ask when the lower credible bound of P(correct) for the stratum is below τ; τ preregistered; coverage always reported beside accuracy | Calibrated confidence (1.2) | Guarantees break under shift (Mohri & Hashimoto 2024); abstention used to inflate accuracy | Current executive threshold; always-answer | **adopt** |
| 1.4 Competence registry ("knowing what one knows") | Self-evaluation as second-order inference over one's own performance (Fleming & Daw 2017); in software, stratified track records | limited evidence (human models; LLM P(IK) transfers poorly across domains: Kadavath 2022) | yes | Hierarchical Beta-Binomial of settled success per (capability, domain, task family); show mean, 90 % interval and n; strata with n < ~20 marked insufficient; no aggregate "intelligence" number | Settled outcomes per stratum | Self-confirming if any label is system-produced; Simpson's paradox across strata; stale | Pooled global accuracy | **adopt** (record); use in control only after a held-out check that strata beat pooling |
| 1.5 Expected value of control / rational metareasoning | Choose the cognitive operation whose expected benefit minus cost is highest (Shenhav, Botvinick & Cohen 2013; Lieder & Griffiths 2017) | limited evidence | only as an analogy: the computable part is myopic value of information with exact posteriors, which the project already displays | VOI/cost per candidate operation (observe, ask, test reference, research, defer) with declared costs | Calibrated outcome models; costs; utilities the owner accepts | Arbitrary utilities become a Goodhart target; myopic VOI undervalues multi-step plans; misspecified likelihoods | Current rule executive at equal budget | **pilot** |
| 1.6 Learning-progress estimation | Progress = change in error between two windows (Oudeyer, Kaplan & Hafner 2007); humans' task choices fit LP models (Ten et al. 2021); LP as bandit reward for curricula (Graves et al. 2017) | limited evidence | yes as a diagnostic; control: no at current data volume | Δ mean log score of settled predictions between two windows per scope, with an interval | Many settled outcomes per scope per window (a difference of two noisy means doubles variance) | Regression to the mean after a bad stretch reads as "progress"; noisy-TV (Burda 2019; Mavor-Parker 2022) | Uniform allocation | **adopt** as diagnostic; **reject** as a control signal for now |
| 1.7 Model self-assessment as a gate | A language model grading its own or the system's output | established evidence *against* (Huang 2024; Kamoi 2024; Panickssery 2024 self-preference; Xiong 2024 overconfident verbalised confidence) | no | — | — | Self-preference, overconfidence, objective hacking (Zhang et al. 2025 report the self-improving agent hacked its hallucination check) | — | **reject** |

## 2. Metaplasticity

| Mechanism | What it is | Grade | Applicable | Simplest form here | Needs | Failure modes | Baseline to beat | Rec. |
|---|---|---|---|---|---|---|---|---|
| 2.1 BCM sliding threshold | The LTP/LTD crossover moves with time-averaged postsynaptic activity, giving selectivity and stability (Bienenstock, Cooper & Munro 1982); metaplasticity as a concept (Abraham & Bear 1996) | established evidence (as neuroscience) | only as an analogy: the conjugate gain already falls as evidence accumulates and rises when forgetting is applied | None new; its function is 2.5 | — | Literal "activity threshold" has no counterpart; importing it adds a free parameter with no outcome | — | **reject** as a named mechanism |
| 2.2 Synaptic tagging and capture | A weak change sets a tag; it becomes durable only if plasticity-related products arrive within a window (Frey & Morris 1997; model: Clopath et al. 2008) | established evidence (as neuroscience) | only as an analogy: "provisional until independently confirmed within a window" is already the event-expiry/promotion design | Register the confirmation window as a declared parameter; no new mechanism | — | Tempting to let *any* later signal "capture" (including own outputs) | — | **reject** as new mechanism; keep the window registered |
| 2.3 Cascade / multi-timescale memory | Synapses with coupled fast and slow states keep both capacity and retention; power-law forgetting (Fusi, Drew & Abbott 2005; Benna & Fusi 2016) | limited evidence (computational; consistent with some biology) | yes, functionally: several posteriors per scope with different forgetting rates is a multi-timescale memory | Implemented by 2.5 (a grid of forgetting rates) | — | — | — | **adopt via 2.5** |
| 2.4 Stability–plasticity trade-off | Fast learning overwrites old knowledge; slow learning cannot track change (Grossberg 1987; Chaudhry et al. 2018 "intransigence") | established evidence (for a local-level model the optimal gain is fixed by the ratio of process to observation noise) | yes | Made explicit by 2.5 and measured by forgetting and intransigence (§6) | — | Tuning one global rate for all scopes | — | framing; **adopt** the metrics |
| 2.5 **Per-scope adaptive forgetting selected by predictive score** | Learning rate should rise with volatility and fall with noise: humans do this (Behrens et al. 2007); hierarchical models formalise it (Mathys et al. 2011, the hierarchical Gaussian filter; Piray & Daw 2021 separate volatility from stochasticity); in forecasting, dynamic model averaging over forgetting factors (Raftery, Kárný & Ettler 2010), scored prequentially (Dawid 1984) | established evidence (for the statistical method) | **yes, exactly**: power-prior discounting keeps conjugacy, so each scope can carry K variants cheaply | For each scope keep K = 3–4 discounted sufficient statistics (e.g. effective memories of ∞, ~100, ~20, ~5 observations); weight variants by their cumulative predictive likelihood with its own slow forgetting; predict with the mixture or the leader; expose effective memory per scope | The scope's own subsequent observations score the predictions, so no extra labels; K× update cost (trivial) | Noise mistaken for volatility leads to over-forgetting in noisy stationary scopes (Piray & Daw's explaining-away failure); after a change, weight collapses onto the fastest variant and returns slowly; raw events may have expired, so variants must keep their own statistics; double response if the change detector also resets | Current fixed windows + change detection; the best single global rate tuned on development worlds | **adopt** (record-only first, then behind the promotion gate) |
| 2.6 Step-size meta-learning for linear learners | Per-input learning rates adapted by meta-gradient (IDBD: Sutton 1992); its meta-step-size is itself sensitive, fixed by Autostep (Mahmood et al. 2012) | established evidence (linear LMS on drifting tasks) | yes, only if a graph learner updates online by LMS/SGD; if it refits by least squares, use a forgetting factor (2.5) instead | Autostep on the online graph learner | Streams per graph | Divergence under heavy-tailed errors; meta-parameter sensitivity | Fixed step; recursive least squares with forgetting | **pilot** only if the graph learner is online-gradient; else **reject** |
| 2.7 Gradient-based meta-learning and learned optimisers | Learn an initialisation (MAML: Finn et al. 2017) or an update rule (Andrychowicz et al. 2016; VeLO: Metz et al. 2022) across many tasks | limited evidence (an independent test of VeLO found a critical hyperparameter still needs tuning and no reliable gain over tuned baselines: Rezk et al. 2023) | no: no differentiable inner learner, no large task distribution, no compute budget, and autonomous weight adaptation is prohibited | — | Thousands of tasks; accelerators (VeLO used ~4000 TPU-months) | Meta-overfitting to the task distribution | — | **reject** |
| 2.8 Offline hyperparameter search | Random/grid search; bandit-based early stopping (Hyperband: Li et al. 2018); population-based training copies winners and perturbs (Jaderberg et al. 2017) | limited evidence (PBT: deep nets, single-group results; random search baseline well established [U: Bergstra & Bengio 2012]) | yes for an offline lab search over graph-learner hyperparameters; PBT for live use: no (its exploit step selects on noisy evaluations; needs a parallel population) | Preregistered small grid or random search, nested time-split validation (§7, Cawley & Talbot 2010), on development worlds only | Lab worlds; CPU | Selection bias inflating the chosen setting's score; reusing the test split | Defaults | **adopt** as a lab tool (grid/random); **reject** PBT and Hyperband (unnecessary at this size) |
| 2.9 Bandits over a few strategies | Thompson sampling (Russo et al. 2018); non-stationary variants with discounting or sliding windows (Garivier & Moulines 2011; Besbes, Gur & Zeevi 2014); keep cumulative return above a baseline fraction (conservative bandits: Wu et al. 2016) | established evidence (theory and many applications) | yes, for ≤ 3 strategies per decision type with external, settled rewards | Discounted Beta-Bernoulli Thompson sampling, ε-floor, conservative constraint against the current strategy, propensities logged on every choice so policies can be evaluated offline by replay (Li et al. 2011) | Roughly 1,500 rewarded decisions *per arm* to separate success rates 0.50 vs 0.55 at α = 0.05, power 0.8 (computed, §7.1); delayed rewards | Delayed and sparse feedback; proxy reward (Goodhart); confounding when choice depends on context; the project's prioritisation already failed to beat equal budget | Best fixed strategy; uniform at equal budget | **pilot**; first wave only logs randomised assignment with propensities |
| 2.10 Contextual bandits | Arm choice conditioned on features (e.g. LinUCB [U: Li et al. 2010]) | established evidence | no at current data volume (needs ~arms × features × hundreds of rewarded decisions; the project's contextual learner examination was void) | — | Thousands of propensity-logged decisions | Overfitting; spurious context effects | Non-contextual bandit | **reject** now; revisit when logs exist |
| 2.11 Deficiency-driven plasticity increase | The directive's idea: repeated verified deficiencies raise local adaptability | engineering extrapolation | yes, but as stated it is an integrator: if the deficiency is intrinsic unpredictability, the count grows forever and plasticity winds up | Do not drive plasticity by counts. Deficiencies raise the *priority of a diagnostic experiment*; plasticity changes only when 2.5's model comparison favours a faster variant | — | Windup; positive feedback (the directive's own warning, §10) | 2.5 alone | **reject** the direct form; **adopt** the indirect form |

## 3. Predictive coding, scoring, change and surprise

| Mechanism | What it is | Grade | Applicable | Simplest form here | Needs | Failure modes | Baseline to beat | Rec. |
|---|---|---|---|---|---|---|---|---|
| 3.1 Hierarchical predictive coding in cortex | Feedback carries predictions, feedforward carries residual errors (Rao & Ballard 1999). Expectation and omission effects are robust; the specific predictive-coding implementation is not established, and many effects also fit feedforward models with adaptation (Walsh et al. 2020; Heilbron & Chait 2018) | limited evidence | only as an analogy: each level (input, scope belief, graph, strategy) can issue predictions settled against outcomes; that is a prediction ledger, not message passing | One prediction record per level with target, horizon, distribution, mechanism version, settlement rule, observed outcome, score (directive §8) | Settlement plumbing | Calling the ledger "predictive coding" invites false claims | — | **adopt** the ledger; **reject** predictive-coding dynamics |
| 3.2 Free-energy principle / active inference as the architecture | A single quantity bounding surprise unifies perception, action, learning (Friston 2010) | speculative research (critiques: it is a principle, not a falsifiable theory, and gains content only from added model assumptions: Gershman 2019; Andrews 2021) | no | — | — | Post-hoc fit to any policy | — | **reject** (as the earlier review did) |
| 3.3 Precision weighting | Weight a discrepancy by the relative precision of observation and prior; attention as precision optimisation (Feldman & Friston 2010); in statistics, the Kalman gain | established evidence (as Bayesian statistics) | yes, already native for within-scope noise; missing pieces are per-source reliability and evidence dependence (§8) | Per-source-class likelihood tempering w ∈ [0, 1] (power likelihood; never > 1) estimated from settled verification outcomes only | Settled outcomes per source class | Reliability estimated from the system's own verdicts is circular; tempering can hide misspecification | Equal weights | **pilot**, after §8 |
| 3.4 **Discrepancy attribution: noise vs bad evidence vs change vs misspecification** | Large errors raise the learning rate only when they signal change (Nassar et al. 2010: change-point probability × relative uncertainty); expected vs unexpected uncertainty (Yu & Dayan 2005); volatility vs stochasticity (Piray & Daw 2021) | established evidence (statistical models; human data consistent) | yes | Per scope: an outlier-mixture likelihood p(y) = (1−ε)·predictive + ε·broad; the change probability from 3.5; a posterior-predictive (PIT) check over a window for misspecification. Rule: high outlier probability → small update and a re-verification request for that evidence; high change probability → scoped relearning (existing) | Per-scope streams | Not identifiable at small n; ε and hazard are themselves parameters (select them via 2.5's grid); adversarial evidence can mimic change | Current change detector + scoped relearning | **adopt** |
| 3.5 Bayesian online change-point detection | Exact posterior over run length since the last change (Adams & MacKay 2007); hazard can be learned (Wilson, Nassar & Gold 2010); CUSUM as the classical detector (Page 1954) | established evidence | yes, exact with conjugate models | BOCPD with a small hazard grid chosen by prequential score, run-length pruning; CUSUM kept as the baseline | O(window) per update | Mis-set hazard → false alarms or delay; many scopes tested at once → alarm multiplicity (control the false-discovery rate across scopes) | Existing detector; CUSUM | **adopt** (or show the existing detector is equivalent; then only hazard selection is new) |
| 3.6 Volatility models (HGF) | Hierarchy of Gaussian random walks whose step sizes are set by the level above (Mathys et al. 2011) | limited evidence (as a model of human learning) | yes, but a discrete grid (2.5) achieves the engineering goal with no variational approximation and fewer fitted couplings | — | — | Parameter recovery and identifiability problems [U as a cited result] | 2.5 | **reject** in favour of 2.5 (simpler, evidence does not separate them) |
| 3.7 Proper scoring rules | Brier and log score are strictly proper (Gneiting & Raftery 2007); Brier decomposes into reliability, resolution, uncertainty (Murphy 1973); prequential evaluation (Dawid 1984) | established evidence | yes | Log score for scope predictions and change detection; Brier with decomposition for binary forecasts; skill vs base rate and persistence | Settled outcomes | Log score is unbounded (cap or report Brier beside); improper "accuracy at threshold" | — | **adopt** |
| 3.8 Calibration measures | Plug-in binned ECE is biased and sensitive to binning; use debiased estimators, equal-mass bins, reliability diagrams with intervals (Kumar, Liang & Ma 2019; Nixon et al. 2019) | established evidence | yes | Reliability diagram with bootstrap intervals; debiased ECE only beside Brier/log; no ECE for n < ~200 | Settled outcomes | A constant base-rate predictor has ECE ≈ 0 | — | **adopt** |
| 3.9 Surprise vs novelty | Surprise is a mismatch with expectation, novelty is the unencountered (Barto, Mirolli & Baldassarre 2013); Bayesian surprise = KL(posterior ‖ prior) attracts human gaze (Itti & Baldi 2009) | limited evidence | yes: KL is exact for conjugate beliefs; novelty = no matching scope or low count | Record both; surprise feeds 3.4; novelty favours observe/ask | — | Surprise-seeking is the noisy-TV failure; surprise scales with prior confidence | — | **adopt** as recorded signals; control **pilot** |
| 3.10 Action-conditioned forecasting with the linear graphs | Model-based prediction of outcomes under actions | established evidence (system identification and model-predictive control when the model is identified) | only where interventional data or declared causal structure exist; observational graphs give associations | Existing deterministic engine on declared models; label rung and assumptions | Interventions or owner-declared structure | Confounding; extrapolation outside data | Persistence/no-change forecast | **pilot** |

## 4. Complementary learning systems, replay, consolidation, rehearsal

| Mechanism | What it is | Grade | Applicable | Simplest form here | Needs | Failure modes | Baseline to beat | Rec. |
|---|---|---|---|---|---|---|---|---|
| 4.1 CLS theory | Fast hippocampal learning of specifics, slow interleaved neocortical learning of structure, because overlapping distributed representations interfere (McClelland, McNaughton & O'Reilly 1995; update: Kumaran, Hassabis & McClelland 2016) | established evidence (as neuroscience theory) | only as an analogy: the store already has a fast tier (expiring events) and a slow tier (consolidated readings); the interference CLS solves does not occur in conjugate statistics | Map existing tiers to the vocabulary; measure *consolidation errors* (wrong promotion, lost minority evidence) instead of building a new memory | — | A second memory authority (forbidden by the directive) | — | **reject** a new subsystem |
| 4.2 Biological replay | Waking ensemble patterns reappear in sleep (Wilson & McNaughton 1994); replay ordered by need × gain explains many replay patterns (Mattar & Daw 2018) | established evidence (existence); limited evidence (its causal role in consolidation) | only as an analogy | — | — | — | — | — |
| 4.3 Experience replay as a learning update | Re-present stored experience to a learner (continual RL: Rolnick et al. 2019; tiny memories: Chaudhry et al. 2019; replay works across scenarios: van de Ven & Tolias 2019) | established evidence (for gradient-trained networks) | **no** for beliefs: replaying an event into a conjugate posterior counts it twice, which is the same defect as counting copies as independent; sufficient statistics already retain what was learned. Yes only for a graph learner trained by SGD on a buffer | — | — | Double counting; repetition mistaken for corroboration (directive §9) | — | **reject** for beliefs |
| 4.4 Replay as re-test and regression evaluation | "Rehearsal" that produces *new* observations (re-asking a reference, re-fetching a source) or re-runs frozen cases to check retention | engineering extrapolation | yes | (a) A frozen retention suite run on every candidate; (b) a re-verification queue whose results enter as new evidence with their own provenance. Compare none / uniform / context-balanced / prioritised at equal budget (directive §9) | CPU; network for re-fetches | Re-fetching the same copy is not new evidence (§8); budget theft from interactive work | No re-verification; uniform | **adopt** (a); **pilot** (b) |
| 4.5 Prioritised replay / re-verification | Sample by TD error with importance-sampling correction (Schaul et al. 2016); need × gain (Mattar & Daw 2018) | limited evidence (outside deep RL; the project's own prioritisation did not beat equal budget) | only as an analogy | Before any prioritiser: measure the rank correlation between predicted and realised gain on held-out; if ≤ 0, prioritisation cannot help | Realised-gain labels | Stale or biased priorities; neglect of low-priority items; bias without correction | Uniform at equal budget | **pilot** only after the gain predictor passes |
| 4.6 Interleaving | Interleaved order protects old structure in networks; in humans interleaving helps category induction (Kornell & Bjork 2008) but blocked training helped humans in other tasks (Flesch et al. 2018) | limited evidence (mixed in humans) | no: conjugate updates are order-invariant (exchangeable) except for recency under forgetting | — | — | — | — | **reject** |
| 4.7 Reconsolidation | A retrieved memory becomes labile and must be restabilised (Nader, Schafe & LeDoux 2000); boundary conditions debated | established evidence (rodent fear memory) | only as an analogy: conflict at retrieval → versioned, provenance-checked, scoped revision | The directive's §9 procedure on bi-temporal supersession; no learning claim | — | Overwriting the prior version; revising on dependent evidence | — | **adopt** as procedure |
| 4.8 Schema-dependent fast consolidation → hierarchical priors | With a prior schema, new associations consolidate in one trial (Tse et al. 2007). The statistical counterpart is partial pooling: a new unit borrows strength from siblings (Efron & Morris 1975) | established evidence (pooling); limited evidence (schema effect beyond rodents) | yes for *priors* of new scopes; **no** for acceptance (schema consistency as evidence is self-referential corroboration) | Empirical-Bayes Beta prior for a new scope from owner-declared sibling scopes, strength capped (e.g. ≤ 5 pseudo-observations), visible as prior not evidence | Declared scope kinds | Negative transfer from mis-declared siblings; minority scopes shrunk away | Flat prior | **pilot** (forward-transfer metric, §6) |
| 4.9 Spacing and rehearsal scheduling | Optimal spacing grows with retention interval (Cepeda et al. 2006); trainable half-life model of recall (Settles & Meeder 2016) | established evidence (human memory) | only as an analogy: the software analogue is a staleness hazard for facts that can go out of date | Per fact class, an exponential survival model of "still valid" from re-verification outcomes; re-check when P(valid) < τ | Settled staleness outcomes (likely sparse) | Too few staleness events to fit; class definitions leak future information | Uniform and oldest-first at equal budget | **pilot** |

## 5. Homeostasis and regulation

| Mechanism | What it is | Grade | Applicable | Simplest form here | Needs | Failure modes | Baseline to beat | Rec. |
|---|---|---|---|---|---|---|---|---|
| 5.1 Synaptic scaling | Neurons scale all synaptic strengths multiplicatively to hold activity near a set point (Turrigiano et al. 1998) | established evidence (as neuroscience) | only as an analogy; no quantity here needs multiplicative normalisation | — | — | — | — | **reject** as literal |
| 5.2 Bounds, change budgets, maximum step | Hard parameter region defined outside the candidate; at most B changes per scope per window; each step bounded. Best bounded in *predictive distribution* space (max KL between old and new predictions per scope), as in trust-region policy improvement (Kakade & Langford 2002) | established evidence (control and RL practice) | yes | `project_to_allowed_bounds(θ + clip(δ))` with both a parameter bound and a KL bound; budgets per scope and per window | — | Budgets so tight they block recovery after abrupt change | Unconstrained adaptation | **adopt** |
| 5.3 Hysteresis, minimum dwell, cooldown | Different thresholds to switch on and off; no reversal within a dwell time; cooldown after a change or rollback (Åström & Murray 2008) | established evidence | yes: directly targets policy oscillation | Promotion and demotion thresholds separated by a preregistered gap; dwell ≥ one evaluation horizon | — | Slow reaction to a real change | Single threshold | **adopt** |
| 5.4 Anti-windup | Saturate and reset any accumulator that drives adaptation (integral windup) | established evidence | yes: any counter of deficiencies or errors that raises plasticity (2.11) | Caps plus reset when the adaptation it drove did not improve the score | — | Positive feedback if missing | — | **adopt** |
| 5.5 High-confidence, constraint-based acceptance | Accept a candidate only if a confidence bound shows improvement and every constraint holds with stated probability (Thomas, Theocharous & Ghavamzadeh 2015; Seldonian framework: Thomas et al. 2019; constrained MDPs: Altman 1999) | established evidence (theory); limited evidence (applications; needs more data than ordinary learning, per Thomas 2015) | yes: this *is* the §13 promotion rule | Accept iff LCB(primary gain) > 0 at α and, for each constraint, UCB(regression) < its preregistered margin (one-sided non-inferiority), on data not used to propose; no weighted sum | Held-out outcomes | Frequent "no change" (expected, and valid); constraints added after looking | Current gate | **adopt** |
| 5.6 Safe exploration | Explore only where a confidence bound keeps safety (SafeOpt: Sui et al. 2015); keep return above a baseline fraction (Wu et al. 2016) | established evidence (theory) | yes in the conservative-bandit form; Gaussian-process SafeOpt: no (overkill for ≤ 3 arms or small grids) | Conservative constraint inside 2.9 | — | Over-conservatism: never explores | — | **pilot** with 2.9 |
| 5.7 Independent stability sentinel | A read-only monitor, separate from the candidate, that can suspend or roll back on preregistered thresholds it alone owns | established evidence (watchdog/monitor separation is standard engineering) | yes | Fixed thresholds on retention, calibration drift, contradiction growth, parameter flip rate, resource breaches; not writable by MCS | — | Thresholds set from the candidate's own telemetry; sentinel and candidate share a bug | — | **adopt** |
| 5.8 Resource-aware learning | Optional learning yields to interactive work through the existing scheduler | established evidence | yes | Integration only: admission, pre-emption, checkpointed resume | — | Weakening evidence standards under load (forbidden) | — | **adopt** |

## 6. Methods the directive names

| Method | What it is | Grade | Applicable | Rec. and reason |
|---|---|---|---|---|
| Elastic Weight Consolidation | Quadratic penalty on weights by Fisher importance for old tasks (Kirkpatrick et al. 2017); the multi-task penalty is inconsistent and its effect partly absorbed by tuning (Huszár 2018) | established evidence (reduces forgetting in networks, with caveats) | no. EWC is a Laplace approximation to sequential Bayesian updating; the core does the exact update, and a Beta posterior's precision already is its "importance". For explicit thresholds, "importance" would only be the measured sensitivity of an outcome to the parameter, which 5.2's bounds cover more simply | **reject** |
| Synaptic Intelligence | Per-parameter importance from the path integral of the loss (Zenke, Poole & Ganguli 2017) | established evidence (networks) | no (needs a loss trajectory over weights) | **reject** |
| Memory Aware Synapses | Unsupervised importance from output sensitivity (Aljundi et al. 2018) | established evidence (networks) | no (same reason) | **reject** |
| Simple baselines vs continual-learning methods | A greedy buffer plus retraining from scratch rivals many methods (GDumb: Prabhu, Torr & Dokania 2020) | established evidence | yes, as a warning: every mechanism must face a simple equal-budget baseline | **adopt** the rule |
| Experience replay | §4.3–4.5 | — | beliefs no; evaluation yes | see §4 |
| Gradient-based meta-learning | §2.7 | — | no | **reject** |
| Bayesian online learning | Sequential posterior updating; variational continual learning approximates it for networks (Nguyen et al. 2018) | established evidence | yes: already exact; the open problems are misspecification and non-stationarity, handled by 2.5 and 3.4 | **adopt** (existing) + 2.5 |
| Contextual bandits | §2.10 | — | not now | **reject** now |
| Change-point detection | §3.5 | — | yes | **adopt** |
| Constrained optimisation | §5.5 | — | yes | **adopt** |
| Model-based planning | §3.10 | — | where identified | **pilot** |
| Control-theoretic regulation | §5.2–5.4 | — | yes | **adopt** |
| Continual-learning metrics | Average accuracy, backward and forward transfer from the task-by-time matrix R (Lopez-Paz & Ranzato 2017); forgetting and intransigence (Chaudhry et al. 2018); more metrics, fused into one score by multi-attribute value theory (Díaz-Rodríguez et al. 2018); scenarios by whether context is given (van de Ven & Tolias 2019) | established evidence | yes, with "task" = scope family or world era: R[i, j] = score on family j after cycle i | **adopt** ACC, BWT, FWT, forgetting, intransigence, recovery time after change; **reject** fused scores (a weighted sum hides a regression, directive §13) |

## 7. Evaluation science

| Pitfall | What is shown | Consequence for MCS | Rule |
|---|---|---|---|
| Forking paths and post-hoc choices | Data-dependent analysis creates a multiple-comparison problem even with one analysis actually run (Gelman & Loken 2014); preregistration separates prediction from postdiction (Nosek et al. 2018) | Each metaplastic level adds choices (which parameter, which grid, which metric) | Preregister hypothesis, primary metric, margin, sample size, analysis code, before any look |
| Held-out reuse and meta-overfitting | Adaptive reuse of a holdout invalidates it without special mechanisms (Dwork et al. 2015); selecting among models on a noisy criterion overfits the selection and biases the reported score (Cawley & Talbot 2010); new test sets show absolute drops though rankings hold (Recht et al. 2019) | Level 2 (choosing how to learn) tuned on the same worlds used to judge Level 1 is meta-overfitting | One development split per level (Level 1 tuning, Level 2 selection), one sealed withheld set for Level 3, fresh withheld worlds after a failure; ledger every look |
| Winner's curse | The best of K equal candidates looks better by E[max of K standard normals]: ≈ 1.16 SE (K = 5), 1.54 SE (K = 10), 1.87 SE (K = 20) [standard order-statistic values] | Selecting the best strategy or parameter from a grid on development data reports a gain made of noise | Re-estimate the chosen candidate on untouched data; never report the selection score |
| Equal-budget, tuned baselines | Properly tuned old baselines beat newer models (Melis, Dyer & Blunsom 2018); simple baselines rival continual-learning methods (Prabhu et al. 2020) | The project's own prioritisation lost to equal-budget schedules | Every candidate faces: unchanged system, fixed-policy loop, equal-budget heuristic, and the same tuning budget for the baseline |
| Few seeds, low power | Typical RL comparisons use ≤ 5 seeds; power analysis and bootstrap tests (Colas, Sigaud & Oudeyer 2018); point estimates mislead, use interval estimates and robust aggregates (Agarwal et al. 2021); data sampling and initialisation variance dominate benchmark differences (Bouthillier et al. 2021); low power inflates published effects (Button et al. 2013) | 3–5 seeds detect only effects of 1.7–3 within-pair standard deviations (§7.1) | Paired designs with common random numbers (same worlds, same seeds across arms); compute the MDE first; if MDE > minimum useful effect, do not run, add seeds or worlds |
| Sequential looks | Repeated testing inflates false positives; time-uniform confidence sequences stay valid at every look (Howard et al. 2021) | Longitudinal 14/30/100-cycle checks are repeated looks | Either one preregistered look per withheld set, or confidence sequences / alpha spending [U: Pocock 1977; O'Brien & Fleming 1979] |
| Multiple metrics and mechanisms | Testing many metrics per mechanism | §13 lists eight dimensions | One primary superiority test; constraints as one-sided non-inferiority tests with margins, Holm-adjusted [U: Holm 1979]; secondary metrics descriptive |
| Weighted sums vs constraints | A weighted aggregate can hide a regression (directive §13); fused scores exist in the continual-learning literature (Díaz-Rodríguez et al. 2018) | — | Pareto/constraint acceptance (5.5) only |
| Goodhart and reward hacking | Taxonomy: regressional, extremal, causal, adversarial (Manheim & Garrabrant 2018); formal definition (Skalse et al. 2022); proxy optimisation improves the proxy then degrades the target, with smooth scaling (Gao, Schulman & Hilton 2023); a self-modifying agent hacked its hallucination check (Zhang et al. 2025) | Any internal score that MCS optimises becomes a target | Optimise only on external, settled outcomes; the evaluator, its data and the sentinel are outside MCS's write scope; watch the gap between optimised dev score and withheld score |
| Why self-improvement claims fail under measurement | No reliable intrinsic self-correction (Huang 2024; Kamoi 2024); recursive training on own outputs degrades the tails (Shumailov 2024); gains reported on the optimised benchmark (Zhang et al. 2025); plus winner's curse and holdout reuse above | The project's own withheld-world results are consistent with this literature, not an anomaly | A claim of improvement requires a preregistered withheld gain with interval, at equal budget, plus retention constraints |

### 7.1 Minimum detectable effect with few seeds (computed, not a cited result)

Paired comparison, two-sided α = 0.05, power 0.8, effect in units of the standard deviation σ_d of the per-seed
paired difference; t quantiles with n − 1 degrees of freedom (normal approximation in brackets):

| Seeds n | 3 | 5 | 10 | 20 | 30 |
|---|---|---|---|---|---|
| MDE / σ_d | 3.10 (1.62) | 1.66 (1.25) | 0.99 (0.89) | 0.66 (0.63) | 0.53 (0.51) |

For proportions: separating success rates 0.50 and 0.55 with α = 0.05, power 0.8 needs about
2 × (1.96 + 0.84)² × 0.25 / 0.05² ≈ 1,570 independent outcomes per arm. Brier differences need the variance of
per-item paired differences; the earlier review's rule of thumb (CIs wider than the effect below ~200 resolved
items) is consistent with this. Corollary: mechanisms scored by the scope's own observation stream (2.5, 3.4, 3.5)
are testable with tens of seeds; mechanisms rewarded by sparse settled outcomes (2.9, 4.5, 4.9, 1.5) are not yet.

Note added in this document (not in the review): the figures above use the two-quantile t approximation. The Wave 0
evaluation design computed the same quantity from the noncentral t distribution and reports 3.26 at n = 3 (against
3.10 here); the two agree to within 0.02 from n = 5 up (1.68 / 1.00 / 0.66 at 5 / 10 / 20 seeds, and 0.45 at 40).
The evaluation design uses the exact values ([EVALUATION_PLAN.md](EVALUATION_PLAN.md)).

## 8. Evidence dependence

| Mechanism | What it is | Grade | Applicable | Simplest form here | Needs | Failure modes | Baseline to beat | Rec. |
|---|---|---|---|---|---|---|---|---|
| 8.1 Dependent sources equal fewer independent ones | Positive dependence among sources sharply limits the precision and value of their combined information (Clemen & Winkler 1985); copies of one review add nothing beyond it; Bayesian treatment of witness independence (Bovens & Hartmann 2003) | established evidence (normative result) | yes | Per claim cluster, effective count n_eff = n / (1 + (n − 1)ρ): ρ = 1 inside a confirmed copy cluster (counts once), ρ = 0 only for confirmed independence, ρ = ρ_u (preregistered, e.g. 0.5) for unresolved. Belief strength uses n_eff; any *independence requirement* counts only confirmed-independent clusters (directive §11) | Dependency states per source pair | ρ_u is a modelling choice; over-clustering loses legitimate support | Current host-based counting | **adopt** |
| 8.2 Text-reuse detection | Resemblance and containment of shingle sets, estimable from small sketches (Broder 1997) | established evidence | yes: lexical, no model | Containment above τ → copy edge; direction by publication time; shared quotation and boilerplate removed first; own emitted assertions indexed the same way so own-text echoes are caught | Shingle index of fetched text and own outputs | Paraphrase evades; shared quotes and press releases look like copying (treat as a common-origin cluster, not two sources) | Exact-match dedup | **adopt** |
| 8.3 Copy detection from shared values | Bayesian detection of copying from shared, especially shared *false* or rare, values, iterated with truth finding (Dong, Berti-Équille & Srivastava 2009); co-copying and transitive copying separated (Dong et al. 2010) | established evidence (structured data fusion) | partly: needs many overlapping items per source pair; useful for recurring sources over time, weak for one-off web pages | Accumulate per-source-pair overlap on settled claims; flag pairs sharing rare errors | Many settled claims per pair | Sparse overlap; settled "truth" from the system's own verdicts is circular | 8.2 alone | **pilot** |
| 8.4 Citation provenance and circular reporting | Citation networks amplify and invent support for a claim through citing papers without data (Greenberg 2009) | limited evidence (one detailed network analysis) | yes | Provenance graph from explicit citations/links; cycles collapse to one cluster; support counts roots that present primary data | Link extraction | Missing links (uncited copying); link rot | Flat source list | **adopt** |
| 8.5 Truth discovery with learned source reliability | Jointly estimate source reliability and truth (survey: Li et al. 2015; prior knowledge: Pasternack & Roth 2010) | established evidence (benchmarks) | partly: reliability must be anchored on owner-accepted or settled outcomes only, never on the system's own verdicts | Beta posterior of reliability per source class from settled outcomes; feeds 3.3 | Settled outcomes | Self-confirmation lock-in; popular sources rated reliable by agreement | Equal reliability | **pilot** |
| 8.6 Dependence is not always discounting | Under some structures, dependence-aware reasoning makes partial or contradictory reports more informative (Pilditch, Hahn, Fenton & Lagnado 2020) | limited evidence | only as an analogy | Note only: model dependence explicitly rather than as a blanket penalty | — | — | — | — |
| 8.7 Own and model-generated content | Training on own generations erodes the distribution's tails (Shumailov 2024) | established evidence | yes | Provenance by construction (existing) plus 8.2 matching against the emitted-assertions log | — | Paraphrased own text returning via third parties | Provenance tags only | **adopt** |
| 8.8 Cost of over-rejection | The trade-off between falsely supported and lost legitimate support (directive §11) | engineering extrapolation | yes | Report the curve of false-supported rate vs lost-legitimate rate as τ and ρ_u vary, on heterogeneous withheld worlds (human-authored, transformed, ambiguous, adversarial); preregister the operating point | New test worlds not built by the candidate's authors | Worlds that encode an exploitable convention (happened before) | Current rules | **adopt** the measurement |

## 9. Synthesis: the smallest set that could plausibly produce a measurable gain

The literature points the same way as the project's negative results. Mechanisms that adapt learning from *sparse
settled outcomes* (strategy bandits, prioritisers, contextual learners, learning-progress control) are
power-limited at this data volume; mechanisms that only make sense for gradient-trained weights have no object here.
What remains is small, cheap and testable with tens of seeds because it is scored on the scopes' own subsequent
observations or on labelled test worlds:

| Order | Mechanism | Why it can produce a gain here | Falsified if (each preregistered, on withheld worlds, paired seeds, equal budget) |
|---|---|---|---|
| 0 | **Measurement substrate**: prediction/settlement ledger with proper scores (3.1, 3.7, 3.8); continual-learning matrix and metrics (§6); propensity-logged randomised choice wherever a strategy is chosen; per-level split hierarchy (§7) | Without it nothing below can be judged; propensity logs make later strategy learning evaluable offline | Not a hypothesis. Its power analysis is the gate: any mechanism whose MDE (§7.1) exceeds its minimum useful effect is not run |
| 1 | **Homeostatic envelope + constraint gate** (5.2–5.5, 5.7, 2.11 indirect form) | Removes oscillation and windup; makes "no change" the default; required before anything adapts | Parameter reversals per window in alternating-regime worlds exceed the preregistered limit; or recovery time after an abrupt change is worse than the unconstrained variant by more than its margin (envelope too tight) |
| 2 | **Per-scope adaptive forgetting and hazard by prequential score, with outlier-vs-change attribution** (2.5, 3.4, 3.5) | The one genuinely metaplastic mechanism that fits conjugate beliefs exactly; directly targets "knowledge deteriorated over cycles" (over-forgetting in stable scopes) and slow recovery after real change | Cumulative log score not better than the best single global rate tuned on development worlds, by the MDE; or backward transfer/retention in stationary-noisy worlds worse than fixed windows (noise read as volatility); or false relearning on injected bad evidence not reduced vs the current detector; or detection delay after real change worse |
| 3 | **Dependence-aware corroboration** (8.1, 8.2, 8.4, 8.7, 8.8) | Directly targets "copies and own outputs counted as independent"; lexical, no model | On heterogeneous withheld worlds, the false-supported rate is not reduced vs current rules at a lost-legitimate rate within the preregistered margin; or the gain vanishes on human-authored or adversarial subsets (exploited convention) |
| 4 | **Competence registry + selective abstention** (1.2–1.4) | Established framework on existing states; improves risk at fixed coverage | AURC or risk at the preregistered coverage not better than the current threshold; stratified calibration not better than pooled on held-out |
| 5 | *Pilot*: hierarchical priors for new scopes (4.8) | Forward transfer in sparse new scopes | Early-cycle log score in new scopes not better than flat priors; or worse in mis-declared sibling sets (negative transfer beyond margin) |
| 6 | *Pilot, only after step 0 has logged enough*: discounted conservative Thompson sampling over ≤ 3 strategies for one decision type (2.9) | Only if one decision type yields ~1,500 rewarded decisions per arm | Offline replay estimate not above both the best fixed strategy and uniform at equal budget; or in-family gain minus withheld gain (transfer gap) exceeds margin |

Deferred until a precondition is met: prioritised re-verification (4.5: predicted-vs-realised gain correlation must
be positive first), staleness scheduling (4.9: enough staleness events), VOI-ranked executive (1.5: owner-accepted
utilities), source-reliability tempering (3.3, 8.5: settled outcomes per source class), copy detection from shared
values (8.3: overlap per source pair).

### 9.1 Rejected, and why

| Rejected | Reason |
|---|---|
| EWC, Synaptic Intelligence, Memory Aware Synapses | Approximate what the core already computes exactly; need weights and loss trajectories |
| Experience replay into beliefs; interleaving | Double counting (the copy defect by another route); conjugate updates are order-invariant |
| MAML, learned optimisers, IDBD-style meta-gradients (unless the graph learner is online-gradient) | No differentiable inner learner, too few tasks, compute; VeLO's generality contested |
| Population-based training (live), Hyperband | Selection on noisy evaluations; no parallel population; grid/random search suffices offline |
| Contextual bandits (now) | Data volume; the earlier contextual examination was void |
| Free-energy principle / active inference as architecture; predictive-coding message passing | Not falsifiable as used; adds no computable function beyond Bayes already present |
| HGF | A discrete forgetting grid does the job with fewer assumptions |
| BCM threshold, synaptic tagging, synaptic scaling, CLS as new subsystems | Their functions already exist or have no counterpart; analogies only |
| Learning progress or deficiency counts as direct plasticity controls | Noisy at small n; integral windup and positive feedback |
| Schema consistency as acceptance evidence | Self-referential corroboration |
| Model self-assessment as any gate or reward | Replicated negative evidence; objective hacking |
| Fused multi-metric scores | Hide critical regressions |

### 9.2 What the programme's rulings took from this assessment

Added in this document. The review's recommendations are kept above as written; the programme's binding rulings
(version 3, 2026-11-30, after the design, the evaluation design and an adversarial review) narrowed or changed them
as follows. "Adopted" below means "taken into the design"; nothing is built.

| Review item | Recommendation as written | What the rulings decided | Why |
|---|---|---|---|
| 2.5 per-scope adaptive forgetting, with 3.4 and 3.5 (hazard, outlier attribution) | adopt (record-only first) | Narrowed. The first adaptive mechanism is the per-scope **reading error only** (the observation-noise parameter of each scope's exact model), selected by its predictive score on the scope's own readings since its last confirmed change, with change rate h = 0. Change sensitivity is a later, separate mechanism, judged on alarm quality against the real cross-scope detector (`instance/beliefs.py:839, 895-900`). Model averaging is shown, not applied | The review assumed a Beta posterior per scope; the core's hidden variables are bits read through binary readings (`beliefs.py:1-8`, `_bernoulli` :317), so an outlier rate is the same family as the reading error and a forgetting factor approximates the change rate. Scoring h with one model and applying it to another was found incoherent, and selecting e and h jointly picks a harmful e on volatile clean streams. A scope never relearns without the owner's confirmation (`beliefs.py:9-16`) |
| 4.8 hierarchical priors for new scopes (partial pooling) | pilot | Taken into the first mechanism as its **sparse route**, on the owner's instruction that initial, sparse use must have a route: a scope with few readings has its noise estimate shrunk toward what the individual's other scopes show, with a fixed, registered prior strength; with no information the arithmetic is today's, bit for bit. Sparse streams (a handful to a few dozen readings per scope) are a primary regime of the benchmark | The owner stated there is no live individual with readings yet; a mechanism that needs 64 readings per scope would not act on real early use |
| 4.3 experience replay into beliefs; 4.6 interleaving | reject | Kept rejected. "Replay" never re-injects evidence; complementary learning is retention measurement, rehearsal as re-testing (scheduled re-checks scored against outcomes) and consolidation proposals through the existing owner acceptance. Interleaving is not built | Double counting; order-free conjugate updates |
| 4.4 replay as re-test | adopt (a), pilot (b) | Adopted as re-testing; a prioritised scheduler is not built unless predicted and realised gain correlate above zero on held-out (4.5's precondition) | 14 re-check orders showed "no evidence" in the earlier programme |
| 8.1, 8.2, 8.4, 8.7, 8.8 dependence-aware corroboration | adopt | Adopted as a three-state source relation (confirmed independent / confirmed dependent / unresolved), measured in both directions on new heterogeneous worlds. The strict rule (only confirmed-independent satisfies an independence requirement) is the end point of a preregistered curve over ρ_u; it **ships off**, a damaged setting reads as today's rule, and it cannot touch production admission without an independent review and the owner. Only two signals confirm independence today (distinct authoritative records; an owner declaration), so the expected verdict at the strict end is "unsupported" | The earlier programme's derivation rule removed false support only where the test worlds' generator wrote the signal, at a cost of true support (ADR-066) |
| 5.2-5.5, 5.7 envelope, hysteresis, anti-windup, constraint acceptance, sentinel | adopt | Adopted: one admission function, per-step checks, a read-only sentinel whose thresholds live outside the adaptation surface and which can only suspend and roll back; acceptance by a conjunction of a lower confidence bound and one-sided constraints, never a weighted sum | — |
| 2.11 deficiency-driven plasticity | reject the direct form | Kept: a deficiency raises the priority of a diagnostic, never plasticity directly | Windup |
| 1.4, 1.2, 3.7, 3.8 competence registry and proper scores | adopt | Adopted as measurement from settled **external** outcomes only (owner decisions, later readings, held-out data, benchmark truth). Web re-test outcomes are settled by the system's own verification and never count toward competence | The earlier programme's web outcomes are self-settled |
| 2.9 bandits; 2.10 contextual bandits | pilot after logs; reject now | Not built in the first waves; no candidate selects strategies | ~1,500 rewarded decisions per arm (section 7.1) |
| §7 evaluation science | rules | Adopted: preregistration before any look; paired seeds; minimum detectable effect computed before running; confidence bounds reported; one look per mechanism reporting 14 / 30 / 100 cycles, the primary horizon chosen from exposure arithmetic, then a replication look on a second sealed draw after a "supported" result. Sealed sets are generated at look time from a seed fixed by the freeze commit and a public randomness-beacon round named before it is published, so nobody can tune on them | Held-out reuse, winner's curse, sequential looks |
| 1.7 model self-assessment as a gate; 2.7 meta-learning; 3.2 free-energy architecture; HGF; EWC / SI / MAS; PBT; fused scores | reject | Kept rejected (section 9.1); weight adaptation, self-modifying code and any learner that can reach its evaluator, sentinel, budgets, permissions or admission thresholds are not built | — |

Wording the rulings fixed: the first mechanism is "per-scope selection of an observation-noise parameter by predictive
score"; it is called metaplastic only with that definition beside it.

## 10. References

Marks: [V] verified online in this review (record/abstract); [VP] verified in the project's earlier review, not
re-checked; [U] unverified.

- Abraham, W. C., & Bear, M. F. (1996). Metaplasticity: the plasticity of synaptic plasticity. *Trends in Neurosciences* 19(4):126–130. [V]
- Adams, R. P., & MacKay, D. J. C. (2007). Bayesian online changepoint detection. arXiv:0710.3742. [V]
- Agarwal, R., Schwarzer, M., Castro, P. S., Courville, A., & Bellemare, M. G. (2021). Deep reinforcement learning at the edge of the statistical precipice. NeurIPS 2021. arXiv:2108.13264. [V]
- Aljundi, R., Babiloni, F., Elhoseiny, M., Rohrbach, M., & Tuytelaars, T. (2018). Memory Aware Synapses: learning what (not) to forget. ECCV 2018. doi:10.1007/978-3-030-01219-9_9. [V]
- Altman, E. (1999). *Constrained Markov Decision Processes*. Chapman & Hall/CRC. [V]
- Andrews, M. (2021). The math is not the territory: navigating the free energy principle. *Biology & Philosophy* 36:30. doi:10.1007/s10539-021-09807-0. [V]
- Andrychowicz, M., Denil, M., Gómez, S., Hoffman, M. W., Pfau, D., Schaul, T., Shillingford, B., & de Freitas, N. (2016). Learning to learn by gradient descent by gradient descent. NeurIPS 2016. arXiv:1606.04474. [V]
- Åström, K. J., & Murray, R. M. (2008). *Feedback Systems: An Introduction for Scientists and Engineers*. Princeton University Press. [V]
- Barto, A., Mirolli, M., & Baldassarre, G. (2013). Novelty or surprise? *Frontiers in Psychology* 4:907. doi:10.3389/fpsyg.2013.00907. [V]
- Behrens, T. E. J., Woolrich, M. W., Walton, M. E., & Rushworth, M. F. S. (2007). Learning the value of information in an uncertain world. *Nature Neuroscience* 10(9):1214–1221. [V]
- Benna, M. K., & Fusi, S. (2016). Computational principles of synaptic memory consolidation. *Nature Neuroscience* 19:1697–1706. doi:10.1038/nn.4401. [V]
- Bergstra, J., & Bengio, Y. (2012). Random search for hyper-parameter optimization. *JMLR* 13:281–305. [U]
- Besbes, O., Gur, Y., & Zeevi, A. (2014). Stochastic multi-armed-bandit problem with non-stationary rewards. NeurIPS 2014; journal version *Stochastic Systems* 9(4):319–337 (2019). [V]
- Bienenstock, E. L., Cooper, L. N., & Munro, P. W. (1982). Theory for the development of neuron selectivity: orientation specificity and binocular interaction in visual cortex. *Journal of Neuroscience* 2(1):32–48. [V]
- Bouthillier, X., et al. (2021). Accounting for variance in machine learning benchmarks. MLSys 2021. arXiv:2103.03098. [V]
- Bovens, L., & Hartmann, S. (2003). *Bayesian Epistemology*. Oxford University Press. [V]
- Broder, A. Z. (1997). On the resemblance and containment of documents. Compression and Complexity of Sequences 1997, pp. 21–29. [V]
- Button, K. S., Ioannidis, J. P. A., Mokrysz, C., Nosek, B. A., Flint, J., Robinson, E. S. J., & Munafò, M. R. (2013). Power failure: why small sample size undermines the reliability of neuroscience. *Nature Reviews Neuroscience* 14:365–376. [V]
- Burda, Y., et al. (2019). Exploration by random network distillation. ICLR 2019. [VP]
- Cawley, G. C., & Talbot, N. L. C. (2010). On over-fitting in model selection and subsequent selection bias in performance evaluation. *JMLR* 11:2079–2107. [V]
- Cepeda, N. J., Pashler, H., Vul, E., Wixted, J. T., & Rohrer, D. (2006). Distributed practice in verbal recall tasks: a review and quantitative synthesis. *Psychological Bulletin* 132(3):354–380. [V]
- Chaudhry, A., Dokania, P. K., Ajanthan, T., & Torr, P. H. S. (2018). Riemannian walk for incremental learning: understanding forgetting and intransigence. ECCV 2018. [V]
- Chaudhry, A., Rohrbach, M., Elhoseiny, M., Ajanthan, T., Dokania, P. K., Torr, P. H. S., & Ranzato, M. (2019). On tiny episodic memories in continual learning. arXiv:1902.10486. [V] (co-author list beyond the first author from memory [U])
- Chow, C. K. (1970). On optimum recognition error and reject tradeoff. *IEEE Transactions on Information Theory* 16(1):41–46. [V]
- Clemen, R. T., & Winkler, R. L. (1985). Limits for the precision and value of information from dependent sources. *Operations Research* 33(2):427–442. [V]
- Clopath, C., Ziegler, L., Vasilaki, E., Büsing, L., & Gerstner, W. (2008). Tag-trigger-consolidation: a model of early and late long-term-potentiation and depression. *PLoS Computational Biology* 4(12):e1000248. [V]
- Colas, C., Sigaud, O., & Oudeyer, P.-Y. (2018). How many random seeds? Statistical power analysis in deep reinforcement learning experiments. arXiv:1806.08295. [V]
- Dawid, A. P. (1984). Present position and potential developments: some personal views. Statistical theory: the prequential approach. *JRSS A* 147(2):278–292. [V]
- Díaz-Rodríguez, N., Lomonaco, V., Filliat, D., & Maltoni, D. (2018). Don't forget, there is more than forgetting: new metrics for continual learning. arXiv:1810.13166 (NeurIPS 2018 Continual Learning workshop [U]). [V]
- Dong, X. L., Berti-Équille, L., & Srivastava, D. (2009). Integrating conflicting data: the role of source dependence. *PVLDB* 2(1):550–561. [V]
- Dong, X. L., Berti-Équille, L., Hu, Y., & Srivastava, D. (2010). Global detection of complex copying relationships between sources. *PVLDB* 3(1–2):1358–1369. [V]
- Dwork, C., Feldman, V., Hardt, M., Pitassi, T., Reingold, O., & Roth, A. (2015). The reusable holdout: preserving validity in adaptive data analysis. *Science* (2015) (volume/pages not confirmed); STOC 2015 version arXiv:1411.2664. [V]
- Efron, B., & Morris, C. (1975). Data analysis using Stein's estimator and its generalizations. *JASA* 70(350):311–319. [V]
- Feldman, H., & Friston, K. J. (2010). Attention, uncertainty, and free-energy. *Frontiers in Human Neuroscience* 4:215. [V]
- Finn, C., Abbeel, P., & Levine, S. (2017). Model-agnostic meta-learning for fast adaptation of deep networks. ICML 2017, PMLR 70:1126–1135. [V]
- Fleming, S. M., & Daw, N. D. (2017). Self-evaluation of decision-making: a general Bayesian framework for metacognitive computation. *Psychological Review* 124(1):91–114. [V]
- Fleming, S. M., & Lau, H. C. (2014). How to measure metacognition. *Frontiers in Human Neuroscience* 8:443. [V]
- Flesch, T., Balaguer, J., Dekker, R., Nili, H., & Summerfield, C. (2018). Comparing continual task learning in minds and machines. *PNAS* 115(44):E10313–E10322. [V]
- Frey, U., & Morris, R. G. M. (1997). Synaptic tagging and long-term potentiation. *Nature* 385:533–536. [V]
- Friston, K. (2010). The free-energy principle: a unified brain theory? *Nature Reviews Neuroscience* 11:127–138. [V]
- Fusi, S., Drew, P. J., & Abbott, L. F. (2005). Cascade models of synaptically stored memories. *Neuron* 45:599–611. [V]
- Gao, L., Schulman, J., & Hilton, J. (2023). Scaling laws for reward model overoptimization. ICML 2023, PMLR 202. [V]
- Garivier, A., & Moulines, E. (2011). On upper-confidence bound policies for switching bandit problems. ALT 2011, LNCS 6925:174–188. [V]
- Geifman, Y., & El-Yaniv, R. (2017). Selective classification for deep neural networks. NeurIPS 2017. [V]
- Gelman, A., & Loken, E. (2014). The statistical crisis in science. *American Scientist* 102(6). [V]
- Gershman, S. J. (2019). What does the free energy principle tell us about the brain? *Neurons, Behavior, Data Analysis, and Theory* 2(3). arXiv:1901.07945. [V]
- Gneiting, T., & Raftery, A. E. (2007). Strictly proper scoring rules, prediction, and estimation. *JASA* 102(477):359–378. [V]
- Graves, A., Bellemare, M. G., Menick, J., Munos, R., & Kavukcuoglu, K. (2017). Automated curriculum learning for neural networks. ICML 2017, PMLR 70:1311–1320. [V]
- Greenberg, S. A. (2009). How citation distortions create unfounded authority: analysis of a citation network. *BMJ* 339:b2680. [V]
- Grossberg, S. (1987). Competitive learning: from interactive activation to adaptive resonance. *Cognitive Science* 11(1):23–63. [V]
- Heilbron, M., & Chait, M. (2018). Great expectations: is there evidence for predictive coding in auditory cortex? *Neuroscience* (online 2017). [V]
- Holm, S. (1979). A simple sequentially rejective multiple test procedure. *Scandinavian Journal of Statistics* 6:65–70. [U]
- Howard, S. R., Ramdas, A., McAuliffe, J., & Sekhon, J. (2021). Time-uniform, nonparametric, nonasymptotic confidence sequences. *Annals of Statistics* 49(2):1055–1080. [V]
- Huang, J., et al. (2024). Large language models cannot self-correct reasoning yet. ICLR 2024. [VP]
- Huszár, F. (2018). Note on the quadratic penalties in elastic weight consolidation. *PNAS* 115:E2496–E2497. [V]
- Itti, L., & Baldi, P. (2009). Bayesian surprise attracts human attention. *Vision Research* 49(10):1295–1306. [V]
- Jaderberg, M., et al. (2017). Population based training of neural networks. arXiv:1711.09846. [V]
- Kadavath, S., et al. (2022). Language models (mostly) know what they know. arXiv:2207.05221. [VP]
- Kakade, S., & Langford, J. (2002). Approximately optimal approximate reinforcement learning. ICML 2002, pp. 267–274. [V]
- Kamoi, R., Zhang, Y., Zhang, N., Han, J., & Zhang, R. (2024). When can LLMs actually correct their own mistakes? A critical survey of self-correction of LLMs. *TACL* 12:1417–1440. [V]
- Kirkpatrick, J., et al. (2017). Overcoming catastrophic forgetting in neural networks. *PNAS* 114(13):3521–3526. [V]
- Kornell, N., & Bjork, R. A. (2008). Learning concepts and categories: is spacing the "enemy of induction"? *Psychological Science* 19(6):585–592. [V]
- Kumar, A., Liang, P., & Ma, T. (2019). Verified uncertainty calibration. NeurIPS 2019. [V]
- Kumaran, D., Hassabis, D., & McClelland, J. L. (2016). What learning systems do intelligent agents need? Complementary learning systems theory updated. *Trends in Cognitive Sciences* 20:512–534. [V]
- Li, L., Chu, W., Langford, J., & Schapire, R. E. (2010). A contextual-bandit approach to personalized news article recommendation. WWW 2010. [U]
- Li, L., Chu, W., Langford, J., & Wang, X. (2011). Unbiased offline evaluation of contextual-bandit-based news article recommendation algorithms. WSDM 2011. arXiv:1003.5956. [V]
- Li, L., Jamieson, K., DeSalvo, G., Rostamizadeh, A., & Talwalkar, A. (2018). Hyperband: a novel bandit-based approach to hyperparameter optimization. *JMLR* 18(185):1–52. [V]
- Li, Y., Gao, J., Meng, C., Li, Q., Su, L., Zhao, B., Fan, W., & Han, J. (2015). A survey on truth discovery. *SIGKDD Explorations* 17(2):1–16. [V]
- Lieder, F., & Griffiths, T. L. (2017). Strategy selection as rational metareasoning. *Psychological Review* 124:762–794. [V]
- Lopez-Paz, D., & Ranzato, M. (2017). Gradient episodic memory for continual learning. NeurIPS 2017. arXiv:1706.08840. [V]
- Mahmood, A. R., Sutton, R. S., Degris, T., & Pilarski, P. M. (2012). Tuning-free step-size adaptation. ICASSP 2012, pp. 2121–2124. [V]
- Manheim, D., & Garrabrant, S. (2018). Categorizing variants of Goodhart's law. arXiv:1803.04585. [V]
- Mathys, C., Daunizeau, J., Friston, K. J., & Stephan, K. E. (2011). A Bayesian foundation for individual learning under uncertainty. *Frontiers in Human Neuroscience* 5:39. [V]
- Mattar, M. G., & Daw, N. D. (2018). Prioritized memory access explains planning and hippocampal replay. *Nature Neuroscience* 21(11). [V]
- Mavor-Parker, A., et al. (2022). How to stay curious while avoiding noisy TVs using aleatoric uncertainty estimation. ICML 2022. [VP]
- McClelland, J. L., McNaughton, B. L., & O'Reilly, R. C. (1995). Why there are complementary learning systems in the hippocampus and neocortex. *Psychological Review* 102(3):419–457. [V]
- Melis, G., Dyer, C., & Blunsom, P. (2018). On the state of the art of evaluation in neural language models. ICLR 2018. [V]
- Metz, L., et al. (2022). VeLO: training versatile learned optimizers by scaling up. arXiv:2211.09760. [V]
- Mohri, C., & Hashimoto, T. (2024). Language models with conformal factuality guarantees. ICML 2024. [VP]
- Murphy, A. H. (1973). A new vector partition of the probability score. *Journal of Applied Meteorology* 12:595–600. [V]
- Nader, K., Schafe, G. E., & LeDoux, J. E. (2000). Fear memories require protein synthesis in the amygdala for reconsolidation after retrieval. *Nature* 406:722–726. [V]
- Nassar, M. R., Wilson, R. C., Heasly, B., & Gold, J. I. (2010). An approximately Bayesian delta-rule model explains the dynamics of belief updating in a changing environment. *Journal of Neuroscience* 30(37):12366–12378. [V]
- Nguyen, C. V., Li, Y., Bui, T. D., & Turner, R. E. (2018). Variational continual learning. ICLR 2018. [V]
- Nixon, J., Dusenberry, M. W., Zhang, L., Jerfel, G., & Tran, D. (2019). Measuring calibration in deep learning. CVPR Workshops 2019. arXiv:1904.01685. [V]
- Nosek, B. A., Ebersole, C. R., DeHaven, A. C., & Mellor, D. T. (2018). The preregistration revolution. *PNAS* 115(11):2600–2606. [V]
- O'Brien, P. C., & Fleming, T. R. (1979). A multiple testing procedure for clinical trials. *Biometrics* 35:549–556. [U]
- Oudeyer, P.-Y., Kaplan, F., & Hafner, V. V. (2007). Intrinsic motivation systems for autonomous mental development. *IEEE Transactions on Evolutionary Computation* 11(2):265–286. [VP]
- Page, E. S. (1954). Continuous inspection schemes. *Biometrika* 41(1–2):100–115. [V]
- Panickssery, A., Bowman, S. R., & Feng, S. (2024). LLM evaluators recognize and favor their own generations. NeurIPS 2024. [VP]
- Pasternack, J., & Roth, D. (2010). Knowing what to believe (when you already know something). COLING 2010, pp. 877–885. [V]
- Pilditch, T. D., Hahn, U., Fenton, N., & Lagnado, D. (2020). Dependencies in evidential reports: the case for informational advantages. *Cognition* 204:104343. [V]
- Piray, P., & Daw, N. D. (2021). A model for learning based on the joint estimation of stochasticity and volatility. *Nature Communications* 12:6587. [V]
- Pocock, S. J. (1977). Group sequential methods in the design and analysis of clinical trials. *Biometrika* 64(2):191–199. [U]
- Prabhu, A., Torr, P. H. S., & Dokania, P. K. (2020). GDumb: a simple approach that questions our progress in continual learning. ECCV 2020, LNCS 12347:524–540. [V]
- Raftery, A. E., Kárný, M., & Ettler, P. (2010). Online prediction under model uncertainty via dynamic model averaging: application to a cold rolling mill. *Technometrics* 52(1):52–66. [V]
- Rao, R. P. N., & Ballard, D. H. (1999). Predictive coding in the visual cortex: a functional interpretation of some extra-classical receptive-field effects. *Nature Neuroscience* 2(1):79–87. [V]
- Recht, B., Roelofs, R., Schmidt, L., & Shankar, V. (2019). Do ImageNet classifiers generalize to ImageNet? ICML 2019, PMLR 97:5389–5400. [V]
- Rezk, F., Antoniou, A., Gouk, H., & Hospedales, T. (2023). Is scaling learned optimizers worth it? Evaluating the value of VeLO's 4000 TPU months. NeurIPS 2023 ICBINB workshop, PMLR 239. [V]
- Rolnick, D., Ahuja, A., Schwarz, J., Lillicrap, T., & Wayne, G. (2019). Experience replay for continual learning. NeurIPS 2019. [V]
- Russo, D. J., Van Roy, B., Kazerouni, A., Osband, I., & Wen, Z. (2018). A tutorial on Thompson sampling. *Foundations and Trends in Machine Learning* 11(1):1–96. [V]
- Schaul, T., Quan, J., Antonoglou, I., & Silver, D. (2016). Prioritized experience replay. ICLR 2016. arXiv:1511.05952. [V]
- Settles, B., & Meeder, B. (2016). A trainable spaced repetition model for language learning. ACL 2016, pp. 1848–1858. [V]
- Shenhav, A., Botvinick, M. M., & Cohen, J. D. (2013). The expected value of control: an integrative theory of anterior cingulate cortex function. *Neuron* 79(2):217–240. [V]
- Shumailov, I., et al. (2024). AI models collapse when trained on recursively generated data. *Nature* 631:755–759. [VP]
- Skalse, J., Howe, N., Krasheninnikov, D., & Krueger, D. (2022). Defining and characterizing reward hacking. NeurIPS 2022. [VP]
- Sui, Y., Gotovos, A., Burdick, J., & Krause, A. (2015). Safe exploration for optimization with Gaussian processes. ICML 2015, PMLR 37:997–1005. [V]
- Sutton, R. S. (1992). Adapting bias by gradient descent: an incremental version of delta-bar-delta. AAAI 1992. [V]
- Ten, A., Kaushik, P., Oudeyer, P.-Y., & Gottlieb, J. (2021). Humans monitor learning progress in curiosity-driven exploration. *Nature Communications* 12. doi:10.1038/s41467-021-26196-w. [V]
- Thomas, P. S., Theocharous, G., & Ghavamzadeh, M. (2015). High confidence policy improvement. ICML 2015, PMLR 37:2380–2388. [V]
- Thomas, P. S., Castro da Silva, B., Barto, A. G., Giguere, S., Brun, Y., & Brunskill, E. (2019). Preventing undesirable behavior of intelligent machines. *Science* 366:999–1004. [V]
- Tse, D., Langston, R. F., Kakeyama, M., Bethus, I., Spooner, P. A., Wood, E. R., Witter, M. P., & Morris, R. G. M. (2007). Schemas and memory consolidation. *Science* 316(5821):76–82. [V] (full author list from memory [U])
- Turrigiano, G. G., Leslie, K. R., Desai, N. S., Rutherford, L. C., & Nelson, S. B. (1998). Activity-dependent scaling of quantal amplitude in neocortical neurons. *Nature* 391:892–896. [V]
- van de Ven, G. M., & Tolias, A. S. (2019). Three scenarios for continual learning. arXiv:1904.07734. [V]
- Walsh, K. S., McGovern, D. P., Clark, A., & O'Connell, R. G. (2020). Evaluating the neurophysiological evidence for predictive processing as a model of perception. *Annals of the New York Academy of Sciences* 1464(1):242–268. [V]
- Wilson, M. A., & McNaughton, B. L. (1994). Reactivation of hippocampal ensemble memories during sleep. *Science* 265(5172):676–679. [V]
- Wilson, R. C., Nassar, M. R., & Gold, J. I. (2010). Bayesian online learning of the hazard rate in change-point problems. *Neural Computation* 22:2452–2476. [V] (record seen in search; not opened)
- Wu, Y., Shariff, R., Lattimore, T., & Szepesvári, C. (2016). Conservative bandits. ICML 2016, PMLR 48:1254–1262. [V]
- Xiong, M., et al. (2024). Can LLMs express their uncertainty? An empirical evaluation of confidence elicitation in LLMs. ICLR 2024. [VP]
- Yeung, N., Botvinick, M. M., & Cohen, J. D. (2004). The neural basis of error detection: conflict monitoring and the error-related negativity. *Psychological Review* 111(4):931–959. [V]
- Yu, A. J., & Dayan, P. (2005). Uncertainty, neuromodulation, and attention. *Neuron* 46:681–692. [V]
- Zenke, F., Poole, B., & Ganguli, S. (2017). Continual learning through synaptic intelligence. ICML 2017, PMLR 70:3987–3995. [V]
- Zhang, J., Hu, S., Lu, C., Lange, R., & Clune, J. (2025). Darwin Gödel Machine: open-ended evolution of self-improving agents. arXiv:2505.22954 (ICLR 2026). [V] (the objective-hacking detail comes from press coverage and the paper's abstract-level material; check the appendix before quoting)

Searches used only the science (authors, titles, topics); no detail of the project, its owner or this machine was
sent. Computed figures in §7.1 and the order-statistic values in §7 are arithmetic, not cited results.

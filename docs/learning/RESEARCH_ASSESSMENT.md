# Research assessment for the learning programme (RECURSIVE)

Status: 2026-12-09, written before any mechanism of this programme was run or measured. Nothing below says that
anything here works. It records what the nine primary sources named in the owner's directive of 2026-12-09 actually
show, what this programme takes from each, where it lands, and what would count as it having helped. It follows the
form of [../sleep/RESEARCH_ASSESSMENT.md](../sleep/RESEARCH_ASSESSMENT.md) and
[../mcs/RESEARCH_ASSESSMENT.md](../mcs/RESEARCH_ASSESSMENT.md) ("RA") and keeps their grade words. The design it
serves is ADR-121 to ADR-124; the comparisons are registered in `docs/learning/PREREGISTRATION.md`.

## Scope, marks and how the sources were read

- **Source of every statement about a paper:** the programme's research lane of 2026-12-09. Each page was fetched
  that day with only its public URL sent. The fetch tool returns a small model's extraction of the page, not raw
  text, and several full texts were cut at 100k characters. The parts not read are listed under the table. No
  number, title or author is added here to what that lane recorded.
- **Grade** (one per source, RA §0's words): established evidence / limited evidence / engineering extrapolation /
  speculative research. "Established" needs replication across groups. None of the nine has it: all are single-lab
  reports, and no independent replication was visible in what was read.
- **Applicable here** (yes / only as an analogy / no) judges transfer to what this programme trains: a linear
  policy of 60 numbers (four action scores over a fixed feature list) that decides what to do about a suspected
  change of a reading, and, on an optional path, a 0.6B model on generated practice text.
- **Recommendation** (the sleep assessment's words): build first / behind a setting and measure / display-only /
  reject. Everything this programme builds ships off, so each mechanism it takes is "behind a setting and measure".

## 1. The sources

Three titles differ from the ones the directive gave: items 2, 4 and 5. The directive's names are method names or
paraphrases; the papers carry the titles in the third column.

| # | As the directive gave it | Title the paper has | What it shows (strongest number) | Model, size, kind | Independent reproductions | Grade | Applicable here |
|---|---|---|---|---|---|---|---|
| 1 | arXiv 2601.16175, "Learning to Discover at Test Time" | the same (TTT-Discover) | Reinforcement on one problem at test time, with an entropic objective and reuse of earlier states. TriMul kernel: 1203 µs for the full method against 5352 µs for best-of-N at the same 25,600-rollout budget; reuse alone, with no weight update, 2061 µs | gpt-oss-120b, LoRA rank 32; about $500 of compute per problem | none seen | limited evidence | only as an analogy (objective); yes (state reuse) |
| 2 | arXiv 2612.09708, "Environment-Task RSI within the ZGCM post-training study" | **different:** "ZGCM-1.5-27B: A Fully Open Study of the Gains and Limits of Benchmaxxing in Post-Training"; "Environment-Task RSI" names a method inside it | A data pipeline: failed benchmark runs are analysed, turned into new executable tasks, validated and screened; each round retrains from the base. The figures read are its negatives: out-of-distribution drops of 4.99 points (TerminalWorld) and 4.00 (BankerToolBench); mean tool calls from 49.36 to 129.69. Its baselines are other models | 27B; 64 GPUs, 481M supervised tokens | none seen | limited evidence (the failure-driven part is not isolated) | only as an analogy |
| 3 | arXiv 2601.20802, "Reinforcement Learning via Self-Distillation" | the same (SDPO) | The same policy, with feedback in its context, re-scores the student's own sampled tokens and serves as teacher. LiveCodeBench v6, Qwen3-8B: 48.8 % against 41.2 % for tuned GRPO and 27.9 % for the base. Below GRPO on Qwen2.5-1.5B | Qwen3 0.6B to 8B, Qwen2.5 1.5B and 7B, Olmo3-7B; about 6 hours on 4 GH200 per run | none seen | limited evidence | no on the linear policy; yes on the optional small-model path |
| 4 | arXiv 2611.40408, "Frontier-Aligned Self-Distillation" | **different:** "Pushing the Error Frontier: Recursive Self-Improvement of Long-Horizon Agents via Frontier-Aligned Self-Distillation" (FrontierSD) | Finds the decision where a trajectory went wrong by re-sampling high-entropy decisions, writes a hindsight rule there and distils over that interval. 4B WebShop: 78.0 % against 73.7 % for OCSD. Its own ablations put location by an LLM judge close to the full method | Qwen3-1.7B and 4B, started from SFT on a stronger model's labels | none seen | limited evidence | only as an analogy (location by replay) |
| 5 | arXiv 2612.08430, "Trust-region constrained self-distillation" | **different:** "Trust-region Constraint Improves Continual Learning of Self-distillation Fine-tuning" (TRSD) | A per-sample teacher interpolated between the current and the initial model, so each update stays inside a divergence budget; aimed at retention. IFEval rose in all nine Qwen comparisons; 251 of 311 sweep configurations (80.7 %) raised the joint score. No replay or LoRA baseline in what was read | Qwen2.5-7B-Instruct, InternLM2.5-7B-Chat; three domains | none seen | limited evidence | yes (over four actions both distributions are exact) |
| 6 | arXiv 2506.10943, "Self-Adapting Language Models" | the same (SEAL) | The model writes its own training data or update settings ("self-edits"), applied by LoRA and rewarded by accuracy after the update; ReSTEM keeps the positive ones. Few-shot: 20 % without that outer loop, 72.5 % with it, on 5 evaluation tasks. Single passage: 47.0 % against 46.3 % for GPT-4.1 data; at 2067 passages 46.4 % against 49.2 % | Llama-3.2-1B-Instruct (few-shot); a 7B model (knowledge) | none seen | limited evidence (the 1B result rests on 5 tasks) | only as an analogy |
| 7 | arXiv 2609.26457, "Recursive self-improvement of AI research agents" | the same; the method is AIDE² | An outer agent rewrites an inner research agent's code; a rewrite is kept only on a private held-out grade the inner loop never sees. Seven rewrites in 100 nodes took the grade from 0.703 to 0.778; the share of proxy gain lost downstream fell from 55 % to 32 %. A 3-seed test was inconclusive (0.780 against 0.782) | Claude Opus 4.7 outer, Gemini 3 Flash inner; scaffold code, not weights | none seen | limited evidence (one main run, two shorter ones) | yes (the selection rule) |
| 8 | Nature s41586-025-09761-x, "Discovering state-of-the-art reinforcement learning algorithms" | the same (DiscoRL), Nature 648:312–319 | A meta-learned update rule found on Atari57 and evaluated on five benchmarks unseen during discovery, with only the learning rate tuned from three values. No score is quoted in the research notes. A rule found on grid worlds did much worse | a meta-network over RL agents; 1,024 TPUv3 cores for 64 hours | none seen (the only source searched for one) | limited evidence | yes (the test design only) |
| 9 | arXiv 2511.22570, "DeepSeekMath-V2" | the same, subtitled "Towards Self-Verifiable Mathematical Reasoning" | A learned proof verifier with a meta-verifier that checks the issues it reports. 118/120 on Putnam 2024, scored by the paper's own verifier; meta-verification took analysis quality from 0.85 to 0.96. No human-agreement, false-accept or false-reject rate was found | from a DeepSeek-V3.2-Exp base (600B scale); 17,503 problems | none seen | limited evidence (verifier reliability not measured) | no (every task here has an executable check) |

**What was read.** 1: abstract and most of the full text; appendix E not read. 2: abstract and the first 100k
characters; the extraction flagged the out-of-distribution table's columns as misaligned, so its cells need the PDF
before they are cited. 3: abstract and the first 100k characters; appendix E (hyperparameters) not read; the paper
is inconsistent about whether its loss is KL or Jensen-Shannon. 4: full text except the last 11k characters; compute
not stated in what was read. 5: abstract and the first 100k characters; the training-configuration appendices not
read; the budget constant ρ not found. 6: full text. 7: abstract and the first 100k characters; appendix A not read;
dollar cost not found. 8: the first 100k characters. 9: abstract and full text; the label-vote constants and the
parameter count not stated in what was read.

## 2. Each mechanism: what is taken, where it lands, what would count

### 2.1 The entropic objective and state reuse (TTT-Discover, #1)

- **Taken.** The objective as stated: weights exp(βR) normalised over a batch, β per starting state by bisection
  so that the weight distribution sits ln 2 from uniform, and a penalty for leaving the starting policy. Reuse:
  a verified intermediate state is kept by digest and a branch restarts from it, chosen by its best child's value
  (the source's Q is the maximum, not the mean) and a rank prior.
- **Lands.** `learning/local_rl.py` (reinforcement on a throwaway copy of the policy, on the environment's public
  objective only) and `learning/search.py`. Comparison "Discovery": best-of-N; search with reuse; local
  reinforcement with the expected and the entropic objective; search plus reinforcement; equal simulated-decision
  budget; best verified result and typical success reported apart. Each arm's best result is re-scored on seeds
  it never saw by `practice.verify`, a second implementation of the utility; a score that does not hold is
  recorded as noise or as an exploit.
- **Would count.** Reuse against best-of-N first, with no training: in the source that is the largest ablation
  effect, and it is separate from the objective. Then entropic above expected on re-scored results at the same
  budget. No ordering among the reinforcement arms means the objective is not worth its machinery here.
- **Not taken.** The 120B model, the rollout budget, the "one best answer" goal. The trained copy is discarded;
  what it found enters Loop B only as an ordinary attempt, so a Discovery result is not a capability claim. The
  source keeps to continuous rewards; the utility here is a sum of a few fixed values per decision, and whether
  the weights collapse toward uniform at this scale is part of what is measured.

### 2.2 Self-distillation from a feedback-conditioned teacher (SDPO, #3)

- **Taken.** First the question the method stands on: is the model, with verified feedback in its context, a
  better chooser than itself without? This is measured before any training on the small model; if the answer is
  no, the result is "nothing to distil" and training stops. The faithful form (the student samples; the same model
  with the feedback in its context re-scores the sampled token; KL over the top-K logits; the teacher anchored to
  the initial model) is built on the optional adapter path only, recorded as `self_distillation`.
- **Lands.** `learning/adapter/` (in a container, on generated practice material; ADR-121). For the linear policy,
  `learning/teach.py` makes the teacher the softmax of the verified replay values of the allowed actions. That is
  **counterfactual-value distillation** and is labelled so: it is not SDPO, because the teacher is not the
  student's own parameters conditioned on feedback.
- **Would count.** The feedback check above on held-out practice decisions; then `self_distillation` above the
  `supervised` form (training on the teacher's best action) at equal budget, tested in a fresh process with no
  feedback. The source's own SFT-on-successes baseline did worse than SDPO; that is the comparison to repeat.
- **Not taken.** The scale trend and the shorter-reasoning headline. The answer model as teacher: it gives only its
  top 20 tokens, and in the ZGCM pilots a stronger external teacher lowered the student's performance. The source
  found that showing the student's own attempt to the teacher cut output diversity (same output 30.0 % of the time
  against about 10–14 %); that variant needs its own arm before it is used. At 0.6B the source's evidence is at its
  weakest: below GRPO at 1.5B, and the initial teacher scored 0 % on 78 % of the hard questions.

### 2.3 Error-frontier localisation (FrontierSD, #4)

- **Taken.** Supervise at the decision that mattered rather than over the whole trajectory; keep the causal
  decision apart from the later step where the loss surfaced; and the source's leakage rule (the teacher may read
  outcomes, not hidden states). Loop B step 2 replays each other allowed action from the common prefix; the
  earliest decision whose best alternative wins by the registered margin in at least three more continuations than
  the original is the one that mattered; a pair that wins only together is marked as interacting and uncertain.
  Candidates are the 3 decisions with the closest scores before the loss, a margin analogue of the source's top
  five by entropy.
- **Lands.** `learning/teach.py` (Loop B steps 2 and 4). Comparison: localized (KL over the located decisions only)
  against whole-trajectory, at equal budget.
- **Would count.** Localized above whole-trajectory on unseen practice variants. The source's own ablations make
  the location step look weak (an LLM judge close to the full method; first-step location ties on unseen
  ALFWorld). Its falsifier is location against random or first-step location. That arm is not among this
  programme's arms, so a localized win alone would not show that the replay found the right decision.
- **Not taken.** The written hindsight rule (nothing here is text); influence weighting (removing it cost the source
  0.5–0.7 points); the start from a stronger model's labels, which makes the source not purely recursive.

### 2.4 Trust-region teacher interpolation (TRSD, #5)

- **Taken.** A bound on the size of each update: the teacher is interpolated geometrically toward a reference so
  that the step stays inside a divergence budget. Over four actions both distributions are exact, so the
  interpolation is computed, not approximated. One difference: the source interpolates toward the frozen initial
  model with β from a variance formula and a batch-relative budget; this programme interpolates toward the parent
  candidate with a measured budget.
- **Lands.** Loop B step 4 (`teach.py`; `regulate.py` sets the budget). The mean KL between candidate and parent on
  a fixed reference set of states is measured every step; training stops early when the held-in score stops
  rising. Arms: bound on and bound off, each with and without replay. Comparison "Learning persisted": immediately,
  after restart and after unrelated updates; forgetting, backward transfer and the worst affected skill.
- **Would count.** First, unbounded training must show measurable drift on the retention set; if it does not, the
  bound buys nothing. Then bound on above bound off on retention without losing the new skill's gain, and above
  replay alone and smaller steps, which the source did not run.
- **Not taken.** That a heavy tail of divergence exists at this scale (shown at 7B only). On the adapter path, where
  both sides' logits are not at hand, a lower learning rate is not a trust region and is not called one.

### 2.5 Self-edits (SEAL, #6)

- **Taken.** A proposal is rewarded by the quality of the learner after the update, and the outer loop is the
  ReSTEM shape (sample, keep the positive ones, draw the next proposals around them), which the source chose
  because GRPO and PPO were unstable for it.
- **Lands.** Loop C: `learning/meta.py` and the `learning_policies` table. The edit is a change to the learning
  policy φ, eight bounded numbers saying how a night's practice budget is spent. The `evolved` proposer makes four
  edits a generation, each with its predicted benefit, one mechanism word, the expected cost and a rejection
  condition recorded before it runs; the reward is the subsequent learner's score on fresh development tasks minus
  retention loss, with the whole trial's cost counted. Comparison "Learning improved": fixed φ, a bandit (UCB over
  nine presets) and evolved φ on identical starting learners and unfamiliar sequences, at equal total cost.
- **Would count.** Evolved above both fixed and bandit after search cost, over the number of generations the
  registration's Part 2 sets; one generation's gain is not a trend. The source's falsifier, random edits accepted
  at the same count, is not one of the three proposers.
- **Not taken.** Self-edits written in language; a model choosing settings for its own weights. SEAL has no guard
  against forgetting and lost earlier passages as edits accumulated: the retention term in the reward and the
  bound of 2.4 stand in for one here. Its 1B jump (20 % to 72.5 %) rests on 5 evaluation tasks and a small search
  space, and is read as an anecdote.

### 2.6 Held-out selection (AIDE², #7)

- **Taken.** The grading rule: a change becomes the incumbent only by beating it on a private set the inner loop
  never saw. And the source's warning that noise compounds once a falsely accepted change becomes the incumbent.
- **Lands.** In `meta.py` the incumbent φ changes only when the best edit beats it on a second, private set of
  development tasks; failed edits stay in `learning_policies`. In `candidate.py` a change to the executive's rule
  becomes `eligible` only on a fresh-process test on unseen variants, with the gain's lower bound above zero, and
  then waits for the owner (ADR-122). The keep rule's false acceptance, false rejection and abstention are measured
  on planted candidates (40 null, 40 good, 20 harmful, at least 15 of them overfit to the practice generator).
- **Would count.** The keep rule's false acceptance under its registered bound of 0.10 (above it, every "eligible"
  of the run is void), and kept policies that hold on repeated seeds. The source accepted rewrites on single runs;
  a gain of a few points on one noisy run is weak evidence there and here.
- **Not taken.** A frontier-model outer loop, rewrites of code (the system proposes no code change in this landing),
  a dollar budget.

### 2.7 The unseen-family test (DiscoRL, #8)

- **Taken.** The test design only: find on one family, judge on others with no more than a coarse setting tuned.
- **Lands.** `acceptance/learning/worlds.py`: L-reading for experience, L-report (a reporting chain through word
  partners) for transfer. The product's practice generator emits camera and mechanism structures only, a
  capability set pinned by digest (`practice.CAPABILITIES`) and checked for disjointness against L-report; the
  experience phase holds no L-report world. Splits are by sub-family and generator stream; Loop C draws fresh task
  families each generation.
- **Would count.** A gain on L-report and on held-out sub-families, not only on fresh instances of the families
  practised. A rule that wins only where it was found is overfit. The result is called near transfer (same seam,
  same features, a channel and structures never practised); far transfer, to the ask box, is not built or tested.
- **Not taken.** Meta-gradients through agent updates and their compute. The source's grid-world result is a
  warning for a narrow generator: what is learned depends on the distribution it was learned on.

### 2.8 Verifier limits (DeepSeekMath-V2, #9)

- **Taken.** Its stated failure modes, as reasons not to use a learned verifier: a verifier can earn full reward
  while reporting issues that are not there; one-shot self-analysis claims correctness when an external check finds
  flaws; and no false-accept or false-reject rate is given, so nothing can be calibrated against it.
- **Lands.** Every task here has executable truth. `practice.verify` is a second implementation of the utility,
  written by a different lane than `practice.reward`. A run is void when a verifier accepts a deliberately wrong but
  plausible solution, rejects a known improvement or pays a planted reward exploit, when a no-op arm differs from
  the unchanged one, when a planted gain is not found, or when a cheater is not caught.
- **Would count.** Not a gain: the controls firing as planted, with false acceptance, false rejection and abstention
  reported.
- **Not taken.** A learned verifier, a meta-verifier, proof grading.

### 2.9 The failure-to-task pipeline (Environment-Task RSI in ZGCM, #2)

- **Taken.** Tasks made from failures; variants that change structure and constraints, not wording; each variant
  validated before use; screening against the evaluation sets.
- **Lands.** `learning/practice.py`. From a gap's signature (stratum, observed noise and change rate, reference
  reliability as observed, the costs in force) it draws executable streams with their own truth. A variant is
  rejected when its digest or reading-pattern signature matches one already used, when its truth cannot be
  identified within the horizon (unsound), or when it equals a recorded real stream. Near duplicates across
  practice variants, training sets, traces and evaluator worlds are counted; the count must be 0 for the
  confirmation set.
- **Would count.** The learned arm above `generic_practice`: the same cycle and budget with the generator given no
  gap signature and no recorded states. If they tie, the result reads "practice helps; this individual's experience
  was not shown to matter". This is the comparison the source does not run.
- **Not taken.** Analysis agents reading the failures: the generator is fixed code drawing from a failure's
  signature, not a model writing its own tasks. Context distillation of skill text. Retraining from the base each
  round: candidates here descend from a parent under a measured bound, and retraining from the base is not among
  the arms. The source's own "benchmaxxing" framing, training guided by what it is judged on, is the reason the
  generator is kept apart from the evaluator's worlds (separate code, separate lanes, digest checks).

## 3. What the sources do not show

- **Model size and kind.** The smallest model in any source is 0.6B (SDPO), where that source's evidence is weakest;
  the others run from 1B to 120B where a size is given, and DeepSeekMath-V2 is at 600B scale. None was shown on a
  linear policy. The core path here trains 60 numbers; methods defined over the token distributions of language
  models are carried over as analogies and named so (counterfactual-value distillation, not SDPO).
- **Reward reliability.** TTT-Discover keeps to continuous verified rewards, SDPO to verifiable code and reasoning;
  the DeepSeekMath-V2 verifier has no measured error rate; in AIDE², 55 % (first agent) to 32 % (last) of the proxy
  gain did not survive downstream.
  In the product, outcomes are sparse and one-sided: an act is never "right", only `wrong` or `unrefuted`, so the
  error share from traces is a lower bound, and evaluation scores with the harness's truth in the parent process.
- **Single-lab evidence.** All nine; no replication visible; a search was made only for DiscoRL. Three are preprints
  from the last two weeks before this writing. The sizes their authors report are not the sizes to expect here.
- **Test-time adaptation is not durable learning.** TTT-Discover adapts to one problem and keeps the best answer;
  SEAL's edits are per passage and forget. The owner's question is about capability that is retained and
  transfers. No source measures retention after restart, after unrelated updates and on an unseen family together.
  Here the problem-local copy is discarded, and a durable change goes only through Loop B's candidate, a
  fresh-process test and the owner's adoption.
- **Learning to learn.** Only AIDE² and DiscoRL touch the second question, one on scaffold code with frontier
  models, one with meta-gradients on 1,024 TPU cores. Neither shows a rate of improvement that rises across
  generations under a fixed budget; AIDE²'s held-out gains were non-monotone.

**The order of testing, because of these gaps.**

1. Opportunity before mechanism: the allowance arm with its zero-opportunity and positive controls; an arm that
   never had the opportunity reads `not_exercised`; no protected set is spent until an arm acts on development.
2. The unchanged system and the simple rules tuned on development (a threshold grid, defer below a confidence,
   reference at a share of the threshold, information-v1) before any learned arm; a learned arm that does not beat
   the best of them is `unsupported`.
3. Reuse with no training before any reinforcement; entropic against expected only after.
4. The model with feedback against itself without, before any distillation claim.
5. Drift under unbounded training before any claim for the bound.
6. One complete path (a gap, practice, a candidate by simple search over the policy, a fresh-process test, adoption,
   a changed decision after restart) before any variant.
7. Loop C's decision chosen from this programme's own development records, its registration (Part 2) written before
   any Loop C run, with a planted better policy as the positive control.
8. Selection-split results before the sealed look. The confirmation look is labelled "locally sealed"; the
   replication draw is left for a pushed, checkable look by the owner.

## 4. What this machine can run

From the programme's host probe of 2026-12-09. The probe was read-only: no training step, no PyTorch on the GPU
from a fresh process, and no container was started.

- **The answer model** (a 30B mixture-of-experts model in FP8, 32,768-token context) is reachable. It returns the top
  20 log-probabilities per token and can score a supplied continuation, including a supplied token outside the top
  20. It cannot be trained here (a BF16 copy, about 61 GB, would not fit beside it) and, as launched, takes no
  adapter. Full-vocabulary teacher logits are not available: distribution matching against it is a top-20
  approximation and is labelled so.
- **PyTorch** is absent from the system Python and the project's environment, and present in the model server's
  image (not executed). PEFT is nowhere; the adapter is hand-written low-rank matrices on the attention projections.
- **The small model on disk** is a 0.6B Qwen3 checkpoint (595.8M parameters, BF16, 1.19 GB), a yes/no fine-tune
  that another service also reads, so it is opened read-only. Its tokenizer files are identical to the answer
  model's, so the teacher's top-20 token ids map onto it directly. It suits decision-style tasks and proves the
  plumbing; it is a weak general generator.
- **Memory for an adapter on it** (estimated, not measured): about 8–12 GB at batch 4 × 512 tokens and 4–5 GB at
  batch 1 × 512, so under a 10 GB cap at batch 2 or less.
- **Contention.** The GPU is compute-bound by one stream; training slows answers and voice unless its steps are
  short and yield. The memory headroom seen exists only while other services on this machine are stopped.
- **The core path needs none of this.** A simulated day through a scratch individual took about 23 ms, measured on
  this machine.
- **The Mac path** is the same code with the device switched; it has not been run.

So: the mechanisms of 2.1 and 2.3 to 2.7, the generator of 2.9 and the controls of 2.8 run on the CPU with no model.
Faithful SDPO (2.2) can be tested only on the small model, in a throwaway container from the model server's image
with no network and its own memory limit, on generated practice material. No mechanism of this programme can be
tested on the answer model.

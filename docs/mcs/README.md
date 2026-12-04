# Metaplastic Cognitive System (MCS)

Status: 2026-12-02, written when branch `mcs` was merged into `main`. **The prediction ledger and the first mechanism (M1) are built, the tools that would test M1 are only
partly built, and M1 is off on every individual and cannot be switched on.** No rehearsal and no
preregistered look has been run, the look ledger is empty, nothing is promoted, and no result of any MCS mechanism
exists. What the merge holds, what it does not, and what must happen before any rehearsal or promotion is listed
in "State at the merge" below and in [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md), section 10.

MCS is the owner's programme (directive of 2026-11-29) to find out, by measurement, whether NeuroSciFi can become
better at learning without becoming less reliable, less knowledgeable, less stable or less accountable. It follows
Project Cognitive Genesis ([../genesis/README.md](../genesis/README.md)) and Project OMNIMIND
([../omnimind/README.md](../omnimind/README.md)) and keeps their rules: additive, reversible, behind settings; negative
results stay negative.

## What MCS is, in this system's own terms

1. Every prediction the individual already makes (each scope's next reading, a change alarm, an earlier-setup match,
   a knowledge item put to the owner) is settled against what later happened and scored with a proper score.
2. What the individual is good and bad at is computed from those settled **external** outcomes only (the owner's
   answers, later readings, held-out data, benchmark truth), never from the system grading itself.
3. One small, bounded adaptation is planned first: each scope's reading error chosen from its own prediction record,
   with a route for scopes that have only a few readings. "Metaplastic" means only this: how much a new reading
   moves a belief is set by the history of how well that scope predicted its readings.
4. A fixed envelope around it: one admission check, a stop at every step, change budgets, and a read-only sentinel
   that can only suspend and roll back.
5. Inside the one individual: one memory, one authority, the existing ledger and gate; the owner adopts every change
   and the quiet switch wins over everything.

## State at the merge (2026-12-02)

| Part | State |
|---|---|
| Wave 0: audit, research assessment, design, evaluation plan, preregistration (corrections 1 to 47), baseline, forget rules | built, committed |
| Wave 1: the prediction ledger, competence, `nsf mcs status`, `predictions`, `competencies`, `observe` | built, reviewed, committed; `mcs_observe` is the owner's setting |
| Wave 4, M1's product path: the belief hook, the score table, deficiencies, proposals and their lifecycle, the limits, the sentinel, promotion, the owner's commands (`nsf mcs plasticity`, `deficiencies`, `proposals`, `history`, `approve`, `reject`, `cancel`, `rollback`, `pause`, `resume`, `mode`, `session --once`, `promote`, `revert`), schema 23 to 26 | built and independently reviewed; **off**: nothing is suggested or changed on an individual until M1 is promoted, and a promotion needs a verified, replicated look result that does not exist |
| The look tool and the seal (`acceptance/mcs/final.py`, `seal.py`, `pinned.py`) | built and reviewed as code; **never run for real** |
| The measurement harness (arms, driver, metrics, controls) | **partly built**: the comparison arms O, C1 to C3 and P1 and the driver run; the M1 arm itself and the arms XG, A1, A2, W and P2 are not built, so no rehearsal can run (KNOWN_LIMITATIONS 10.2) |
| The rehearsal, the look, its replication | not run |
| Waves 2-C, 3, 5, 6 and 7 (the source-relation track is withdrawn; background work, the console and Pocket surfaces, the later mechanisms) | not started |

No freeze is possible yet: eight product lines import in ways the pinned-files rule refuses (the list is in
KNOWN_LIMITATIONS 10.2), and two tests in `tests/acceptance/test_mcs_final.py` pin that list.

With M1 not active an individual's beliefs, decisions and tables are as before: an independent twin run against
the code before it (40 pairs, every setting of `mcs_plasticity`, individuals holding no MCS record) gave identical
results, with no MCS record written. That run was made on the tree just before four last small changes (a hint's
wording, comments, the handling of a failing benchmark resolver, a core-dump limit in the harness); the suites
were run again after them. One thing does change for every existing individual: the first command after the
upgrade takes a safety copy and moves the file to schema 26, and refuses if it cannot
([MIGRATIONS.md](../operations/MIGRATIONS.md)).

## What was done in Wave 0

| Step | State | Where |
|---|---|---|
| Discovery: four read-only audits of the system at `e4d17af` (the core, the Web Cortex, the experimental record, the runtime and surfaces), merged and brought to `3beb6b7` | done | [COGNITIVE_ARCHITECTURE_AUDIT.md](COGNITIVE_ARCHITECTURE_AUDIT.md) |
| Scientific assessment of the five families, the directive's methods and evaluation science | done | [RESEARCH_ASSESSMENT.md](RESEARCH_ASSESSMENT.md) |
| Capability and gap matrix with the directive's seven labels | done | [CAPABILITY_MATRIX.md](CAPABILITY_MATRIX.md) |
| Design: package boundary, data contracts, the first mechanism, homeostasis, lifecycle, surfaces | being written | [ARCHITECTURE.md](ARCHITECTURE.md) |
| Evaluation design and preregistration | being written | [EVALUATION_PLAN.md](EVALUATION_PLAN.md), [PREREGISTRATION.md](PREREGISTRATION.md) |
| Pinned baseline: the commit and its full regression figures | being recorded | [BASELINE.md](BASELINE.md) |
| An adversarial review of the design and the evaluation plan; the lead's rulings (version 3) and the owner's answers | done; the rulings bind every document here | summarised below and in each document |
| Foundation: a forget rule for every table, with a test that fails for a table without one | being written | [FORGET_RULES.md](FORGET_RULES.md) (generated from `instance/forget_rules.py`) |
| Known limitations | started | [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md) |

The owner's three answers that shaped Wave 0 (2026-11-30): there is no live individual with readings yet, so the
application must have a route for a user's first, sparse use; sealed test sets need a better method than files
agents are told not to open (they are now drawn at look time from a seed nobody can know in advance); human-authored
test material: not now (recorded as unmet).

## Documents

| Document | Deliverable (directive section 24) | What it holds |
|---|---|---|
| [COGNITIVE_ARCHITECTURE_AUDIT.md](COGNITIVE_ARCHITECTURE_AUDIT.md) | A | The lifecycle from stimulus to the next cognition and where it is broken (nine places in the core); every learning parameter; memory and time scales; metacognition, prediction and settlement; stability and stop controls; epistemic integrity; forgetting and restore; runtime and surfaces; the measured record; 255 source references checked |
| [RESEARCH_ASSESSMENT.md](RESEARCH_ASSESSMENT.md) | B | Mechanisms graded established / limited / extrapolation / speculative, with applicability, the simplest form, failure modes, the baseline to beat and a recommendation; what was rejected and why; evaluation science; references with their verification marks; what the rulings took from it |
| [CAPABILITY_MATRIX.md](CAPABILITY_MATRIX.md) | C | Every capability the directive asks for: what exists, label, measurement, gap, the wave that closes it or "not built" with the reason |
| [ARCHITECTURE.md](ARCHITECTURE.md) | D (with E's roadmap) | The design and its contracts (another Wave 0 lane) |
| [EVALUATION_PLAN.md](EVALUATION_PLAN.md) | H (part) | Worlds, arms, metrics, statistics, the acceptance rule (another Wave 0 lane) |
| [PREREGISTRATION.md](PREREGISTRATION.md) | H (part) | The hypotheses and thresholds, committed before any mechanism code (another Wave 0 lane) |
| [BASELINE.md](BASELINE.md) | H (part) | The pinned commit and its regression figures (another Wave 0 lane) |
| [FORGET_RULES.md](FORGET_RULES.md) | foundation | What a forget does to every table, generated from the registry (another Wave 0 lane) |
| [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md) | O (started) | What Wave 0 already knows will not be delivered or cannot be measured honestly |
| [ARCHITECTURAL_DECISIONS.md](../architecture/ARCHITECTURAL_DECISIONS.md) | E | The programme's ADRs (being written by another lane) |

Deliverables F, G and I to P (code, telemetry, longitudinal results, epistemic integrity results, security and DGX
Spark assessments, surfaces, the regression and acceptance report, the runbook) do not exist yet; each belongs to a
later wave and will be written only from what that wave measures.

## Standing rules

| Rule | What it means here |
|---|---|
| Measurement before mechanism | The prediction-and-settlement record, the statistics, the test worlds and the preregistration come before any adaptive code. A mechanism whose minimum detectable effect exceeds its minimum useful size is not run |
| External outcomes only | Competence and every verdict use the owner's answers, later readings, held-out data or benchmark truth. Outcomes the system settles with its own verification (web re-tests) are shown apart and never count |
| Nothing simulated or self-made is evidence | As ADR-049: nothing simulated, imagined, predicted or model-written is stored or used as evidence. "Replay" never re-injects evidence: a replayed reading would count twice |
| A mechanism without a preregistered gain stays off | Every mechanism is additive, behind a setting, off or display-only until its preregistered look shows a gain over every gating comparator with no regression |
| A look never turns anything on | Whatever a look shows, no setting changes; turning a mechanism on is the owner's decision. A failed look's next look draws a fresh sealed set |
| The owner's quiet switch and stop win | Every MCS background activity registers in `background.ACTIVITIES` and asks `background.allowed`; quiet holds it |
| Forget reaches every MCS record | MCS records hold references and digests, never raw private text; scope names are scrubbed or digest-keyed; a forgotten scope leaves nothing provable |
| No learner reaches its own boundary | No weight adaptation, no self-modifying code, and no learner that can change its evaluator, sentinel, budgets, permissions or admission thresholds |

## What is not claimed

- No improvement of any kind is claimed. No look has been taken, so nothing was measured about M1; every figure in
  these documents is an earlier programme's, the audits' reading of the code, or a development run that the
  preregistration does not count.
- Nothing is claimed about real use: there is no live individual with readings yet, and every planned measurement is
  "in synthetic worlds driven through the real modules".
- The earlier programmes' negative results stand: the learning loop shows "no measured gain" and sits below a blind
  round-robin of the same budget; knowledge decays over cycles; copies and the system's own outputs can count as
  independent support at the shipped defaults; the system's stated confidence is worse than a constant on the
  withheld worlds. MCS starts from them; it has not changed any of them.
- "Metaplastic" is the programme's name with the one-sentence definition above. Nothing here claims consciousness,
  sentience, understanding, general intelligence, "learning how to learn", "self-improvement" or "cognitive
  development".
- The directive's acceptance criterion of a mechanism that beats fixed-policy and equal-budget baselines may end "not
  met"; that is a reportable outcome.

# Sleep programme: capability matrix

This file lists every requirement of the owner's directive of 2026-12-07 (rows of REQUIREMENTS.md section 1) against
what the specification (version 2, with its binding sections 16 and 17) and the plan (version 2) say will exist after
the first run. Every status is a plan until the results column is filled from tests; nothing is built yet.

| Status | Core rows | All rows |
|---|---|---|
| planned: built | 105 | 120 |
| planned: reduced | 53 | 69 |
| planned: measured | 13 | 24 |
| not built | 8 | 49 |
| total | 179 | 262 |

Counted on 2026-12-07 by a script over the rows of this file: every table line whose first cell is a requirement ID,
split on `|`, the priority cell (`core`) and the status cell counted. 262 rows, 262 distinct IDs, 179 of them core.

With its defaults the first run cannot show anything toward the directive's success criterion (a measured, durable
gain); only a harness comparison of a candidate policy can.

Status words: `planned: built` is covered fully by the named package. `planned: reduced` is covered in a smaller form
(the note says what is missing). `planned: measured` is a measurement whose result is recorded whatever it is.
`not built` has a reason and, where one applies, the pending decision D-Sn from `.omc/autopilot/decisions-pending.md`.
Calendar-time, macOS and sealed-evaluation requirements are `not built` or `planned: reduced`.

## S0: Preamble (lines 8-10)

| ID | Requirement | Priority | Status | Where | Note |
|---|---|---|---|---|---|
| S0-01 | Sleep runs inside the existing individual: no new agent, memory store, authority or parallel architecture | core | planned: built | S1-B, S1-C; spec 1, 3 | Scan tests: `sleep/` writes no evidence-side table and imports no `mcs`-internal or `acceptance` module. |
| S0-02 | Extends MCS, memory, prediction, the executive and autonomy rather than duplicating them | core | planned: built | spec 1, 3, 17.1; S0 documents lane | Each phase names the module it calls. The reuse map this row is shown by (S1-02) is `docs/sleep/ARCHITECTURE.md` section 1. |
| S0-03 | Uses configured off-hours and idle periods | core | planned: reduced | S1-A; spec 5, 12 (A7) | Configured window and the owner's manual start only. Idle periods are not used: adaptive start is not built. |
| S0-04 | "Production-grade": standard install, migration, runbook, tests on both platforms | core | planned: reduced | S1-B, S1-D, S5; spec 12, Assumptions (d) | Migration with safety copy, both schedulers, twin run, regression suite and OPERATIONS.md are planned. Everything on macOS is unverified; the tick timer ships disabled. |
| S0-05 | Aims at durable, compounding gains, not volume | next | planned: measured | S2-B, S2-D; spec 10 | Gain per budget unit is measured on synthetic worlds; a durable gain on a live individual is not run (D-S5). |

## S1: Architecture review and scientific foundations

| ID | Requirement | Priority | Status | Where | Note |
|---|---|---|---|---|---|
| S1-01 | Audit of the code, cognitive pathways, memory, learning, autonomous services, config, telemetry and constraints at a pinned commit | core | planned: built | S0-1 (done) | AUDIT_CORE, AUDIT_RUNTIME, AUDIT_EVALUATION, AUDIT_UI at `a9e03be`. |
| S1-02 | Every capability classed reuse / extend / connect / improve / new, with a reason | core | planned: built | S0 documents lane; spec 17.1 | `docs/sleep/ARCHITECTURE.md` section 1 (written in S0) classes every capability the cycle uses as reuse, extend, connect, improve or new, with the module and a reason, from the four audits. |
| S1-03 | Each of the 11 named fields (CLS, sleep consolidation, replay, predictive coding, metacognition/metaplasticity, homeostasis,... | core | planned: built | S0-1 (done); `docs/sleep/RESEARCH_ASSESSMENT.md` | Sections 1 to 11 cover the fields; the plan does not say whether each field is one graded row. |
| S1-04 | Grading covers effectiveness, reproducibility, architectural compatibility and computational feasibility | core | planned: reduced | S0-1 | Spec and plan do not state that the four grading columns exist; the document is organised by field with [U] marks and a verified reference list. |
| S1-05 | Each field ends in a computational mechanism with a test, or an explicit rejection with a reason | core | planned: reduced | S0-1; RESEARCH section 'Rejected or deferred, and why' | Rejections with reasons exist; no term to module to test trace table is planned. |
| S1-08 | Earlier MCS rejections (KNOWN_LIMITATIONS §3) are reused or reopened with new evidence, never silently ignored | core | planned: reduced | S0-4 (ADR-110, 111, 112); spec 2 | Spec readings A1 to A14 reopen or reuse particular MCS rejections. No cross-reference table of KNOWN_LIMITATIONS 3 is planned. |
| S1-06 | No neuroscience term in code, docs or UI without the mechanism behind it | next | not built | plan (no package) | No package of S0 to S5 carries a scan of terms; the fixed surface words of spec 2 (A6) cover the interface only. |
| S1-07 | Cited sources verified (they exist and say what is cited) | next | planned: built | S0-1 | RESEARCH_ASSESSMENT states all 100 references were confirmed; venues carry [U] marks. |

## S2: Scheduling and downtime orchestration

| ID | Requirement | Priority | Status | Where | Note |
|---|---|---|---|---|---|
| S2-01 | Scheduler state persists in the individual's store and survives process and host restarts | core | planned: built | S1-B; spec 4, 5 | State lives in `sleep_cycles`, `sleep_steps`; kill and restart test. |
| S2-02 | Default recurring window is 23:00-06:00 in the configured local timezone | core | planned: built | S1-A; spec 1, 5 | Default window 23:00 to 06:00 local time, pure `window.py`. |
| S2-03 | Windows that cross midnight are handled | core | planned: built | S1-A | Midnight crossing is a named test. |
| S2-04 | Timezone is configurable; DST behaviour is defined (spring-forward hour, repeated fall-back hour, timezone changed mid-window) | core | planned: built | S1-A; spec 5 (Time) | Nonexistent local time moves to the next valid instant; a repeated hour is taken at its first occurrence; DST and zone-change tests; no zone database falls back to UTC with a warning. |
| S2-07 | Configurable maximum cycle duration inside the window | core | planned: reduced | S1-A, S1-B; spec 6 | The cycle cap is a fixed 'minutes of work' per intensity level (30 / 90 / 240); no free-form cap. |
| S2-12 | Manual start | core | planned: built | S1-B (CLI `now`), S3-A (console) | - |
| S2-13 | Manual pause (holds resources released; checkpoint written) | core | planned: built | S1-B; spec 5 | Request `pause`, applied at a step boundary; the step ledger is the checkpoint. |
| S2-14 | Manual resume from the checkpoint | core | planned: built | S1-B; spec 5 | - |
| S2-15 | Cancel: the cycle ends, partial work is kept and labelled cancelled, nothing is promoted | core | planned: built | S1-B; spec 5 | Linked tasks' cancel requested, lease released, report says cancelled, no other closing step. |
| S2-16 | Wake: an orderly early end that runs the short Phase F (S3F-11), unlike cancel | core | planned: built | S1-B, S1-C; spec 5 | Wake goes to `closing` and runs the closing steps; cancel does not. |
| S2-19 | Compute budget per cycle (CPU-seconds; GPU-seconds where used) | core | planned: reduced | S1-B; spec 6 | Budget is minutes of work per cycle. CPU of research runs in the worker and is not attributed to the cycle; no GPU seconds. |
| S2-20 | Memory budget per workload (RSS cap) | core | planned: reduced | S1-B; spec 6 | No hard memory cap of sleep's own: the unit's `MemoryMax`, the pressure gate, a 5 s step deadline and a resident-size check at step boundaries. |
| S2-21 | Inference budget (calls and tokens per cycle) | core | planned: reduced | S1-A; spec 6 | Model-call column exists and is 0 in the first run; no tokens budget, no model call is made. |
| S2-22 | Network budget (requests and bytes per cycle, per-domain caps) | core | planned: reduced | S1-B; spec 6 | Requests and bytes per cycle, summed over linked tasks after each finishes (a cap can be passed by one task). No per-domain caps of sleep's own; the existing rolling caps apply. |
| S2-23 | Financial budget, default 0; a paid call is refused once it is exhausted | core | planned: built | S1-A; spec 6, 2 (A13) | Per-cycle money cap, default 0.00, read against the existing price model. The plan names no stub-paid-provider test. |
| S2-24 | An exhausted budget ends the phase and is recorded; no learner can raise a budget | core | planned: built | S1-A, S1-B; spec 6 | Budget table pinned by a digest test and outside every policy; `admit` refuses on budgets; scan that `sleep/` writes no setting. |
| S2-25 | Graceful interruption on foreground demand: sleep work yields within a bound (suggest 2 s for CPU work, 10 s to unload a model) | core | planned: measured | S1-D; spec 5, 6 | p95 step time and foreground yield under a simulated gate, labelled so. The bound for linked research tasks is one stop-check interval. No model is loaded, so no unload bound. |
| S2-26 | Persistent checkpoints at every step boundary | core | planned: built | S1-B; spec 5 | Step ledger keyed by cycle, phase, step. |
| S2-27 | Resume from the last checkpoint with no duplicated writes or external calls | core | planned: built | S1-B | Crash at every step boundary, then resume with no second row or task; two-phase steps with a probe for submission. |
| S2-28 | After a host restart, an interrupted cycle resumes if still in window, otherwise closes as "interrupted" | core | planned: built | S1-B; spec 5 | Continues from the step rows, or closes `interrupted` if the window has passed. |
| S2-29 | Missed-window policy defined (suggest: skip and record "missed"; no daytime catch-up) | core | planned: built | S1-A, S1-B; spec 4 | A passed window is one `missed` row, at most the last 7 after downtime; no catch-up. |
| S2-30 | At most one cycle per individual, enforced across processes | core | planned: built | S1-B; spec 5 | `BEGIN IMMEDIATE` open, lease with holder and fenced writes; two-process race test. |
| S2-31 | Every step is idempotent, keyed by cycle and step | core | planned: built | S1-B; spec 5 | Primary key (cycle, phase, step); `probed` steps check for the existing task before submitting. |
| S2-32 | Work outside an authorised window is suspended or ended within a bound (suggest 60 s) | core | planned: reduced | S1-B; spec 5 | Linked research tasks stop at their next stop check. Tasks not linked to a cycle are left alone; no 60 s bound is stated. |
| S2-33 | Uses the existing timers (systemd on Linux, the Mac equivalent), settings and config management | core | planned: built | S1-B; spec 12 | Tick timer (installed disabled), `nsf start` job every 900 s, `meta` row `sleep`. Mac equivalent unverified. |
| S2-34 | Foreground responsiveness: interactive p95 latency during sleep at most 1.10× idle (suggested) | core | planned: measured | S1-D | Foreground latency under a simulated gate, labelled so. No real load on this shared host; the 1.10 ratio is not a committed gate. |
| S2-35 | Background work cannot monopolise resources (nice, rlimit or cgroup caps) | core | planned: reduced | S1-B; spec 6 | Sleep starts no child process of its own in the first run; no nice or rlimit applied by sleep. Research runs in the existing worker. |
| S2-36 | Explicit lifecycle state machine with the legal transitions listed | core | planned: built | S1-B; spec 5 | Table-driven test of every legal and illegal move. |
| S2-37 | Resource ownership per state, released on every exit path | core | planned: reduced | S1-B; spec 5 | The 'Holds after' column names the resource (lease). No leak test after each transition is named. |
| S2-38 | Checkpoint and recovery behaviour defined per state | core | planned: built | S1-B; spec 5 | Per-state holds plus crash at every step boundary. |
| S2-39 | The quiet switch and stop override every state (registered in `background.ACTIVITIES`, asks `background.allowed`) | core | planned: reduced | S1-B; spec 5; plan rule 6 | `sleep.cycle` (cognition) is held by quiet; `sleep.close` (maintenance) is exempt from quiet and the window, like the nightly sweep. Launch-site scans extended. |
| S2-40 | The interaction with the nightly sweep and checkpoint (03:15) is defined, with no writer contention | core | planned: reduced | S1-B; spec 5 | Every sleep write is a short transaction; a locked database is a retry at the next step. No two-writers test is named. |
| S2-05 | Custom daily schedules | next | planned: built | S1-A; spec 11 (CLI `schedule`) | - |
| S2-06 | Weekly schedules (per-weekday windows, nights off) | next | planned: built | S1-A | Weekly schedule is a named S1-A test. |
| S2-08 | Configurable intensity: named levels mapping to budget sets that can never exceed hard caps | next | planned: built | S1-A; spec 6 | Three levels from a fixed budget table pinned by a digest test; a sleep cap can only be at or below the existing caps. |
| S2-17 | Configurable cognitive priorities (weights over the S4 categories) | next | not built | spec 8 | Allocation is fixed constants; the weights belong to the regulator, which is cut from the first run. |
| S2-18 | Owner-set research interests that seed the agenda | next | not built | spec 13; D-S3 | No interests list in the first run. |
| S2-09 | Optional adaptive start on inactivity | later | not built | spec 13 (later, with the owner); A7 | Adaptive start on inactivity is not built; permission comes only from the window or the owner's `now`. |
| S2-10 | Optional adaptive start on accumulated experience or learning backlog | later | not built | spec 13 (later, with the owner); A7 | Adaptive start on accumulated experience is not built; permission comes only from the window or the owner's `now`. |
| S2-11 | Optional adaptive start on resource availability | later | not built | spec 13 (later, with the owner); A7 | Adaptive start on resource availability is not built; permission comes only from the window or the owner's `now`. |

## S3A: Metacognitive reflection

| ID | Requirement | Priority | Status | Where | Note |
|---|---|---|---|---|---|
| A-01 | Reads experiences, behaviours, reasoning outcomes, predictions, feedback and execution histories | core | planned: reduced | S1-C; spec 7 (A) | Reads `reflection.report`, competence, calibration, retention, operations (tasks, refusals, latency). Feedback and execution histories are not named. |
| A-06 | Finds contradictions and inconsistencies | core | planned: built | S1-C; spec 7 (B, C) | Contradiction list in phase B; `disputed` agenda outcomes. |
| A-07 | Finds incorrect predictions (settled against external outcomes) | core | planned: built | S1-C; spec 7 (A) | Calibration from the prediction ledger, or `not_observed` when `mcs_observe` is off. Research predictions shown apart. |
| A-10 | Self-model fields: capabilities, limitations, operational traits, calibration, learning effectiveness; each value references... | core | planned: reduced | S1-C; spec 4 | No separate self-model. `sleep_snapshots` holds numbers from `self_description.build` and `competence.registry`. |
| A-11 | The self-model is versioned and evolves across cycles | core | planned: reduced | S1-C; spec 4 | One dated snapshot per day, kept by count; not a versioned self-model. |
| A-13 | No unsupported self-assessment and no consciousness or self-awareness claims; model-written self-description is inference-kind... | core | planned: built | S1-C; spec 2 (A6) | Fixed words; banned self-description words stay banned; no model call, so no model-written self-description. |
| A-02 | Finds recurring reasoning failures | next | planned: reduced | S1-C; spec 7 (A) | Deficiencies from a fixed vocabulary, counted with record ids. Recurring reasoning failures are not detected (no model call). |
| A-03 | Finds knowledge gaps and misconceptions | next | planned: reduced | S1-C; spec 7 (C) | Gaps found by the existing admission signals only; misconceptions are not found. |
| A-05 | Finds retrieval and contextualisation deficiencies | next | not built | spec 7 (A) | The product records no outcome for retrieval (`mcs/competence.py` lists it as having no external outcome), so phase A has nothing to find a retrieval deficiency from; its fixed vocabulary has no such entry. |
| A-09 | Finds computational efficiency opportunities | next | planned: reduced | S1-C; spec 7 (A) | Verified items per task and model-call latency are reported; no efficiency finding. |
| A-12 | The self-model informs later decisions (agenda, regulator) | next | not built | spec 8 | Nothing reads a self-model to decide the agenda; allocation is fixed. |
| A-04 | Finds ineffective cognitive strategies | later | not built | spec 7 (A), 9 | Phase A reads records and counts a fixed vocabulary. Judging a strategy ineffective needs a harness comparison (spec 9); no product step does it. |
| A-08 | Finds underdeveloped capabilities | later | planned: reduced | S1-C; spec 7 (A) | Competence registry values shown; no 'underdeveloped' finding or low-n flag is named. |

## S3B: Deep memory consolidation

| ID | Requirement | Priority | Status | Where | Note |
|---|---|---|---|---|---|
| B-09 | Deduplication (detect and merge references; originals kept) | core | not built | spec 2 (A10); plan 'Cut' | Detection only: a duplicate list in the report. Nothing is merged or archived, so there is no reversible merge to test; merging duplicates is cut from the first run. |
| B-11 | Contradiction identification | core | planned: built | S1-C; spec 7 (B) | Contradiction list. |
| B-15 | Original evidence preserved | core | planned: built | S1-C; spec 3 | Scan: no write to any evidence-side table. |
| B-16 | Provenance preserved | core | planned: built | S1-C; spec 4 | Agenda `ref` and ids in every step result and report line. |
| B-17 | Uncertainty preserved | core | planned: built | S1-C; spec 3 | Nothing on the evidence side is rewritten. |
| B-18 | Temporal context preserved | core | planned: built | S1-C; spec 3 | Nothing on the evidence side is rewritten. |
| B-19 | Every consolidation operation recoverable (undo record) | core | planned: reduced | spec 2 (A11) | The only consolidation write is `governance.sweep`, which is existing and safe to rerun. No undo record of sleep's own; per-change reverts that exist are used. |
| B-20 | No catastrophic forgetting: retention metrics do not fall below a preregistered margin | core | planned: measured | S2-B, S2-D; spec 10; S1-C phase F | Task-by-time matrix (forgetting, backward transfer) and retention between the last two snapshots. |
| B-21 | Memory growth bounded (suggest at most 1 % of the store or 50 MB per cycle, whichever is smaller) | core | planned: reduced | S1-C; spec 7 (B) | Growth check of rows and file bytes against a bound ends phase C when exceeded. The bound values are not the suggested 1 % / 50 MB. |
| B-22 | Unsupported conclusions are not reinforced: no self-output counts as support | core | planned: reduced | S1-C; spec 7 (F); D-S8 | Sleep adds no support row and counts the own-output total. With shipped defaults a copy or own output can count as independent support; echo recognition is decision D-S8. |
| B-01 | "Strengthen" defined as retention priority or re-verification, never confidence without new independent evidence | next | planned: built | S1-C; spec 3 | Nothing is strengthened: sleep adds no support row and calls none of `evidence.observe`, `knowledge.decide`. |
| B-02 | Links across episodic, semantic, procedural and working memory | next | not built | spec 3, 7 | Sleep writes only its own tables and no link record between stores; no phase of spec 7 makes one. |
| B-03 | Prioritised replay read as prioritised re-test or re-verification; nothing is counted twice | next | planned: reduced | S1-C; spec 2 (A2), 7 (C) | Re-reading only; re-verification offered only if the owner's `idle_recheck` is on, in the owner's order. No prioritised replay; support counts untouched. |
| B-04 | Re-test priority weighted by settled prediction error | next | not built | spec 9; S2-B | Only a candidate policy 'order of re-verification: owner's order against rotation' exists, in the harness; not error-weighted. |
| B-06 | Semantic enrichment | next | not built | spec 3, 7 | Enrichment would write knowledge or claims; sleep writes no evidence-side table and makes no model call in the first run. |
| B-07 | Knowledge-graph reconciliation | next | planned: reduced | S1-C; spec 7 (B) | Duplicate list and contradiction list in the report; no reconciliation. |
| B-08 | Relationship discovery | next | not built | plan 'Cut'; spec 13 | Proposed relationships would be generated content; model-written hypotheses are cut from the first run. |
| B-10 | Compression that is lossless or reversible and reaches forget | next | not built | spec 2 (A10) | Nothing merged or archived in the first run. |
| B-13 | Experiences converted to reusable knowledge (as provisional, with an owner question) | next | planned: reduced | S1-C; spec 2 (A9), 7 (C) | Only through ordinary research tasks (provisional knowledge, hypotheses, contradictions). Experiences are not converted; sleep asks the owner nothing. |
| B-05 | Knowledge abstraction and generalisation | later | not built | spec 13; plan 'Cut' | An abstraction is written content (a model call or an imagined `inference` record); model-written content is later, with the owner. |
| B-12 | Adaptive retention and retrieval optimisation | later | not built | spec 9 | Not among the four candidate policies of the first run (re-verification order, breadth floor, stop rule, agenda continuity); nothing changes retention or retrieval. |
| B-14 | Experiences converted to cognitive strategies or procedural capabilities | later | not built | spec 3, 9; D-S1 | Writing a strategy or procedure needs `strategies.record` or the MCS lifecycle, which sleep may not call; anything applying itself waits for D-S1. |

## S3C: Autonomous knowledge discovery

| ID | Requirement | Priority | Status | Where | Note |
|---|---|---|---|---|---|
| C-02 | Generates research questions (at least one per cycle in the core) | core | planned: reduced | S1-C; spec 7 (C) | Only what admission admits. A cycle with nothing admitted closes early (`work_done`). |
| C-07 | Sources: primary literature, original datasets, authoritative documentation, verifiable sources | core | planned: reduced | S1-C; spec 17.2 | Phase C's harvest copies, per finished task, the counts by source class from the fields the research task already stores (no new classifier); the report shows them; `not_recorded` where a task stores none. Sleep does not steer research toward any source class. |
| C-08 | Uses the existing search, research, scraping, retrieval and knowledge stack | core | planned: built | S1-B, S1-C; spec 3 | Tasks go to `orchestrator.submit` with origin `curiosity`; scan: no new fetcher. |
| C-09 | Persistent research agenda across cycles, with no repeat starts | core | planned: built | S1-C; spec 4, 16.1 | `sleep_agenda`; three-cycle continuity test; the existing admission cooldown (sleep has none of its own, spec 16.1). |
| C-10 | Four statuses: verified, provisional hypothesis, disputed, unresolved | core | planned: reduced | S1-C; spec 4, 7 (C) | Statuses `kept_provisional`, `disputed`, `unresolved`, `deferred`, `dropped`. No `verified` status. |
| C-11 | All external content treated as untrusted data | core | planned: built | S1-C | Injected page text quarantined as for any task; tasks use the existing research path. |
| C-12 | Prompt-injection protection for memory, instructions and execution | core | planned: reduced | S1-C | Existing protections of `curiosity` tasks and the adaptation guard apply. No injection corpus test of sleep's own is named. |
| C-13 | Protection against knowledge poisoning (copies and echoes are not independent support) | core | planned: reduced | S1-C; D-S8 | Left at the shipped default; a copy or echo can count as support. Brave-sourced records excluded from harness counts. |
| C-14 | Queries derived from private content follow a defined privacy rule | core | planned: built | S1-C | Tasks screened for privacy exactly as any `curiosity` task. |
| C-01 | Curiosity-driven identification of knowledge gaps | next | planned: built | S1-C; spec 7 (C) | Through the existing `autonomy.admission` path `sleep`, same rules and order as the tick path. |
| C-03 | Priority scores use the nine named factors, each logged per question | next | not built | plan 'Cut' | Nine-factor logging is cut. |
| C-04 | The prioritiser orders work only after beating round-robin at equal budget; until then round-robin | next | planned: measured | S2-A, S2-B, S2-D; spec 8, 10 | Round-robin arm R is the primary comparator; the shipped order stays until a recorded result. |
| C-05 | Breadth: under-represented domains and interdisciplinary links | next | not built | plan 'Cut'; D-S3 | Breadth quotas are cut. |
| C-06 | Depth: foundations, advanced concepts, causes, competing theories, applications, open questions | later | not built | plan 'Cut'; D-S3 | Depth ladder is cut; admission keeps depth at most 1. |

## S3D: Generative discovery and synthesis

| ID | Requirement | Priority | Status | Where | Note |
|---|---|---|---|---|---|
| D-10 | Established findings are distinct from speculative or self-generated ones | core | planned: reduced | S1-C; spec 2 (A6), 11 | Fixed words and agenda statuses. Evidence-kind labels on every item and display are not named. |
| D-02 | Generates independently testable hypotheses (each with a settling observation) | next | planned: reduced | S1-C; spec 7 (D) | Phase D reads hypotheses and dated predictions that the cycle's tasks produced; sleep writes none. No model call. |
| D-05 | Finds inconsistencies in established knowledge | next | planned: reduced | S1-C; spec 7 (B) | Contradiction list only. |
| D-07 | Derives new questions from new knowledge | next | planned: built | S1-C; spec 7 (D), 8 | Follow-up agenda items with `parent`; at most 2 per parent; no follow-up of a follow-up in one cycle. |
| D-09 | Validation by calculation, experiment, original dataset or independent evidence where feasible; own simulation alone never... | next | not built | spec 13 | No simulation or calculation is built in the product. |
| D-11 | Validated discoveries enter memory by the existing admission path (provisional, then owner) | next | planned: built | S1-C; spec 2 (A9) | Provisional knowledge through the existing task and admission rules; the owner accepts. |
| D-12 | Calculations and experiments run in a sandbox (no network, rlimits, scratch filesystem) | next | not built | spec 9, 13 | Experiments in the product are cut; the harness is outside the product. |
| D-01 | Finds non-obvious relationships between concepts | later | not built | spec 13 | Model-written hypotheses are later, with the owner. |
| D-03 | Explores interdisciplinary analogies | later | not built | spec 13 | Model-written content is later, with the owner. |
| D-04 | Investigates causal relationships | later | not built | spec 7 (D), 9, 13 | Phase D makes no model call and runs no experiment; it only reads what research tasks produced. Model-written content is later, with the owner. |
| D-06 | Builds and evaluates alternative explanations | later | not built | spec 7 (D), 13 | Phase D constructs no explanation; it records the hypotheses research tasks produced. Model-written hypotheses are later. |
| D-08 | Reusable conceptual models and abstractions | later | not built | spec 13; plan 'Cut' | Written abstractions need a model call or the imagined store; both are later, with the owner. |

## S3E: Controlled recursive self-improvement

| ID | Requirement | Priority | Status | Where | Note |
|---|---|---|---|---|---|
| E-01 | Loop: deficiency → hypothesis → candidate → experiment → evaluation → retain or reject | core | planned: reduced | S2-B; spec 9 | Loop runs in the harness on four fixed candidate policies. Nothing in the product proposes a candidate or evaluates it. |
| E-03 | Adaptation-surface registry: an explicit allowlist; everything else is refused | core | planned: reduced | S1-B, S2-B; spec 3, 9 | No product allowlist because nothing applies itself. A scan shows `sleep/` calls no setter outside its CLI. |
| E-04 | Non-weight changes (strategies, retrieval policy, procedures, prompt configuration, parameters, workflows) are evaluated... | core | planned: built | S2-B; spec 9 | Every candidate is non-weight; the category 'model weights' is always empty. |
| E-06 | Memory or prompt changes are never labelled as weight learning; each category tracked separately | core | planned: built | S1-C, S2-B; spec 9 | Report category per candidate. |
| E-07 | Experiments run in isolated, resource-capped, versioned environments | core | planned: reduced | S2-B; spec 9 | Harness only, in `acceptance/`. Isolated child (no network, rlimits, scratch folder) is later. |
| E-08 | Champion-challenger evaluation | core | planned: built | S2-B; spec 9 | Champion against challenger on generated worlds; harness only. |
| E-09 | Independent test suites the candidate cannot read | core | planned: reduced | S2-A, S2-B; spec 2 (A14) | Frozen development and held-out seeds, a spent-seed ledger. The generator family is readable by every agent; a sealed draw needs the owner (D-S5). |
| E-10 | Regression suite run on each candidate | core | planned: reduced | S2-B, S5 | No-op, planted-gain and cheater controls; no regression suite is run per candidate. |
| E-11 | Promotion criteria committed before the candidate exists | core | planned: built | S2-A; spec 10 | Preregistration and thresholds file committed before S1-C and before any sleep arm. |
| E-12 | Each candidate's risk class is set by a fixed rule, never by the learner | core | not built | spec 2 (A4), 9; D-S1 | Nothing applies itself in the first run, so no risk class, authorisation list or promotion path is reachable. The owner's decision D-S1 opens it. |
| E-13 | Autonomous promotion only for authorised, reversible, low-risk classes passing every check | core | not built | spec 2 (A4), 9; D-S1 | Nothing applies itself in the first run, so no risk class, authorisation list or promotion path is reachable. The owner's decision D-S1 opens it. |
| E-14 | Explicit authorisation for code, permissions, security, objectives, model deployment, evaluation criteria and high-impact config | core | not built | spec 2 (A4, A5), 9; D-S1, D-S4 | Nothing applies itself in the first run, so no risk class, authorisation list or promotion path is reachable; the owner sets every policy by hand. The owner's decision D-S1 opens it. Code and weight changes are not built (D-S4). |
| E-15 | Cannot change its own authorisation boundaries | core | planned: built | S1-B; spec 3 | Scan: only the CLI and the console config route call the setter; budgets outside every policy. |
| E-16 | Cannot change the independent evaluators | core | planned: built | S2-B; spec 9 | Evaluators live in `acceptance/`, which the product cannot import. |
| E-17 | Cannot change protected test data | core | planned: reduced | S2-A; spec 3, 2 (A14) | `sleep/` never reads `webcortex/bench/` or the repository. No digest check on protected data is named. |
| E-18 | Cannot change promotion safeguards | core | planned: reduced | spec 9 | No promotion mechanism exists, so no safeguard to protect. |
| E-20 | Neutral, failed, rolled-back and terminated outcomes are first-class; stops when expected value is too low | core | planned: reduced | S1-C, S2-B; spec 7 (E), 9 | Harness verdicts supported / unsupported / harmful / inconclusive / void; 'no candidate is supported' is a normal line. No stopping on low expected value. |
| E-21 | Every promoted change can be rolled back to the prior version | core | planned: reduced | spec 2 (A4, A11) | Promotion is the owner setting a policy, which the owner can set back. No rollback mechanism of sleep's own. |
| E-02 | Candidate taxonomy covers the 11 priority areas, each with an eligible surface or marked "not eligible" | next | planned: reduced | S2-B; spec 9 | Registry of four policies with a report category; not the 11 areas. |
| E-19 | Validated improvements are inputs to later cycles | next | not built | spec 9, 13; D-S1 | Later wave. |
| E-05 | Continual-learning or PEFT evaluated only where supported and justified | later | planned: built | S0-1; spec 2 (A5); D-S4 | Assessment in RESEARCH section 5; ADR-112. |

## S3F: Validation and wake-state preparation

| ID | Requirement | Priority | Status | Where | Note |
|---|---|---|---|---|---|
| F-01 | New knowledge validated independently (rules, not model self-grading) | core | planned: built | S1-C; spec 7 (F) | Rules only; no model call. |
| F-02 | Candidates evaluated against the established baseline | core | planned: measured | S2-B, S2-D; spec 10 | Arms E and S0 against S+ at equal allowance. |
| F-03 | New knowledge reconciled with existing knowledge | core | planned: reduced | S1-C; spec 7 (F) | Phase F counts stale and disputed knowledge; reconciliation is the existing admission and consolidation. |
| F-04 | Regressions, contradictions and unintended effects detected | core | planned: built | S1-C; spec 7 (F) | Retention between snapshots, sentinel findings, own-output counter, growth bound. |
| F-05 | Only authorised and validated changes promoted | core | planned: built | spec 2 (A4) | Nothing is promoted by sleep, so nothing unauthorised can be. |
| F-06 | Rejected experiments and lessons kept | core | planned: reduced | S1-C, S2-B | Agenda items kept as `deferred` or `dropped`; harness ledger lines. No experiment records in the product. |
| F-07 | Self-model updated | core | planned: reduced | S1-C; spec 4 | Day's snapshot written at close; not a versioned self-model. |
| F-08 | Unresolved items reprioritised | core | planned: built | S1-C; spec 7 (C), 16.2 | An unfinished item is `deferred` and goes back to admission like any other subject; sleep has no order of its own (spec 16.2 replaces "offered again first"). |
| F-09 | Foreground prepared: sleep resources released, models restored to foreground config | core | planned: reduced | S1-B; spec 5 | Lease released, linked tasks cancelled. Sleep loads no model, so none is restored. |
| F-10 | Concise report: learned, discovered, improved, rejected, deferred; built from records, each line referenced | core | planned: built | S1-C; spec 7, 11 | Every report line carries ids and uses fixed words. Whether the five headings (learned, discovered, improved, rejected, deferred) are used is not stated. |
| F-11 | A short Phase F runs on every end path (window end, wake, budget, interruption) | core | planned: built | S1-B, S1-C; spec 5 | Closing is maintenance and runs on every end path except cancel (by design). |
| F-12 | Owner-question load capped per report (suggest 3; the rest queued) | core | not built | spec 2 (A9) | Sleep asks the owner nothing in the first run, so there is no cap to build. Its research tasks are ordinary `curiosity` tasks and raise questions only through the paths any such task uses; no per-report cap is added. |

## S4: Adaptive learning regulation

| ID | Requirement | Priority | Status | Where | Note |
|---|---|---|---|---|---|
| G-03 | Fixed default allocation until the regulator beats it at equal budget; regulator runs in shadow until then | core | planned: reduced | spec 8, 2 (A3) | Fixed allocation is built. The regulator is not built, is not computed in shadow, and has no named harness arm. |
| G-09 | No repeated research (question deduplicated across cycles) | core | planned: built | S1-C; spec 7 (C), 8, 16.1 | No item again inside the existing admission cooldown, which reads the decision event phase C writes (spec 16.1); sleep has no cooldown of its own. |
| G-10 | No redundant memory accumulation | core | planned: reduced | S1-C; spec 7 (B) | Growth bound; duplicates are listed, not merged. |
| G-11 | No uncontrolled recursion (depth and iteration caps) | core | planned: built | S1-C; spec 8 | At most 2 follow-ups per parent; none of a follow-up in the same cycle. |
| G-12 | No resource exhaustion | core | planned: built | S1-B; spec 6 | Budgets, existing daily allowance and rolling caps, growth bound. |
| G-01 | The regulator allocates each window across the eight named categories | next | not built | spec 8 | Regulator is cut; allocation is fixed constants. |
| G-02 | Inputs: measured deficiencies, uncertainty, experience accumulated, learning effectiveness, resources | next | not built | spec 8 | Regulator is cut. |
| G-05 | Novelty detection | next | not built | plan 'Cut' | Novelty estimates are cut. |
| G-08 | Diminishing-return detection stops or reallocates | next | not built | spec 8, 9 | A stop rule exists only as a candidate policy in the harness. |
| G-13 | No excessive specialisation (domain-share cap, suggest at most 50 % per cycle) | next | not built | plan 'Cut'; D-S3 | Breadth floor and domain share are candidate policies, not built. |
| G-14 | Objective is durable improvement, defined as a metric with a horizon | next | planned: built | S2-A | Defined in the preregistration. |
| G-04 | Exploration-exploitation balance | later | not built | D-S7 | A bandit or adaptive regulator is not lifted. |
| G-06 | Information-gain estimation | later | not built | plan 'Cut' | Gain estimates are cut. |
| G-07 | Adaptive priorities | later | not built | spec 8 | Part of the regulator, cut. |

## S5: Measurement and independent evaluation

| ID | Requirement | Priority | Status | Where | Note |
|---|---|---|---|---|---|
| M-01 | Versioned baseline recorded before any sleep mechanism | core | planned: built | S0-2; spec 10 | Baseline at `a9e03be`: `docs/quality/evidence/sleep_baseline/`, `docs/sleep/BASELINE.md` (written). It records a pre-existing failure: the 7-day soak's growth check fails on the unchanged tree, twice. |
| M-03 | Retention and forgetting | core | planned: measured | S2-B, S2-D; spec 10 | Task-by-time matrix, forgetting. |
| M-08 | Calibration (proper score) | core | planned: built | S1-C; spec 7 (A) | Calibration from the MCS prediction ledger in the cycle's report. |
| M-10 | Cognitive and operational stability | core | planned: built | S1-C; spec 7 (E, F) | `sentinel.check` read-only. |
| M-11 | Resource consumption | core | planned: measured | S2-B; spec 10 | Resource use per cycle. |
| M-13 | Comparator: the existing system | core | planned: measured | S2-B, S2-D; spec 10, 16.6 | Arm E. S0 is not identical to E: the preregistration lists the differences by construction (linked tasks cancelled at window end, the per-cycle task cap, deferral). |
| M-14 | Comparator: knowledge acquisition only | core | planned: measured | S2-B, S2-D; spec 10 | Arm K. |
| M-15 | Comparator: round-robin at equal budget (earlier gating rule) | core | planned: measured | S2-B, S2-D; spec 10 | Arm R, a primary comparator. |
| M-16 | Held-out data the builders cannot read | core | planned: reduced | S2-A, S2-D; spec 2 (A14); D-S5 | Held-out synthetic seeds frozen and spent once. Builders can read the generator; a sealed draw needs the owner. |
| M-17 | Reproducible (pinned commit, seeds, manifest) | core | planned: built | S2-B; spec 10 | Baseline must reproduce with 0 differing leaves; seeds frozen. |
| M-18 | Controlled model versions (model digest recorded and pinned) | core | not built | spec 3, 6, 10 | No model call in the first run, in the product or in the harness arms, so there is no model digest to pin. |
| M-19 | Comparable budgets across arms | core | planned: built | S2-A, S2-B; spec 10 | Arms at equal allowance. |
| M-20 | Thresholds committed before experiments | core | planned: built | S2-A | Committed before any sleep arm runs. |
| M-21 | Defence against benchmark contamination | core | planned: reduced | S2-A; spec 2 (A13, A14), 10 | Spent-seed ledger; Brave records excluded. No separate leak audit is named. |
| M-22 | Defence against reward hacking | core | planned: built | S2-B; spec 10 | Cheater controls; evaluator outside the product. |
| M-23 | No self-generated evaluation bias (no model grading) | core | planned: built | spec 10 | No model grades anything. |
| M-24 | Success, failure and neutral results all recorded | core | planned: built | S2-D, S5; spec 10 | RESULTS.md with failures first; neutral outcomes included. |
| M-25 | Measured results separate from expected benefits | core | planned: built | S2-A, S5; spec 10, 14, 16.6 | The differences of S0 from E by construction are stated beforehand (spec 16.6); 'not met' and 'not run' list in spec 14. |
| M-27 | Immediate validation run | core | planned: measured | S2-D | Development then held-out once. |
| M-29 | No fabricated long-term results; unrun horizons say "not run" | core | planned: built | S2-B; spec 10, 14 | Horizons without data print 'not run'. |
| M-02 | Factual accuracy, breadth and depth | next | planned: measured | S2-A, S2-B, S2-D; spec 10 | Worlds with several domains, multi-hop facts, probes with generator truth. |
| M-04 | Reasoning and problem solving (needs a pinned model) | next | not built | spec 10, 14 | Reasoning with the local model is not measured in the first run; reported as not measured. |
| M-05 | Generalisation to unseen tasks | next | planned: measured | S2-B, S2-D; spec 10 | Unseen probes. |
| M-07 | Retrieval relevance and accuracy | next | planned: measured | S2-A preregistration (defined there or stated as not measured, spec 17) | The only retrieval instrument in the baseline is the lexical `bench_memory.py` run (`docs/sleep/BASELINE.md` section 4.7). |
| M-09 | Learning efficiency | next | planned: measured | S2-B, S2-D; spec 10 | Learning efficiency and transfer from the matrix. |
| M-12 | Experience-to-performance conversion rate, defined and measured | next | planned: measured | S2-A preregistration (defined there or stated as not measured, spec 17) | A formula would rest on the task-by-time matrix of spec 10; no instrument for it exists today. |
| M-26 | Longitudinal harness for 7, 14 and 30 days | next | planned: built | S2-B; spec 10 | `scripts/sleep_longitudinal.py`: 7, 14, 30-day windows, 'not run' without data. A dry one-day plan is not named. |
| M-28 | Accelerated multi-cycle experiments | next | planned: measured | S2-D; spec 10 | 14 cycles first; 30 only if the measured runtime allows. |
| M-06 | Cross-domain synthesis | later | planned: measured | S2-B, S2-D; spec 10 | Synthesis probes. |

## S6: UI and operational integration

| ID | Requirement | Priority | Status | Where | Note |
|---|---|---|---|---|---|
| U-01 | Integrated without unnecessary complexity (suggest: no more than N new top-level elements; N set by the owner) | core | planned: reduced | S3-A; spec 11 | One new card in Growth. No element budget or count test named. |
| U-02 | Accessible (suggest WCAG 2.2 AA) | core | planned: built | S3-A; spec 17.3 | The Sleep card's end-to-end test covers the keyboard path (every control reachable and operable, visible focus) and the axe-core check the console tests already use (`tests/e2e/conftest.py` `AXE`; for example `tests/e2e/test_presence.py::test_presence_axe`). An automated axe run and a keyboard test are not a full WCAG 2.2 AA audit. |
| U-03 | Current state | core | planned: built | S3-A; spec 11 | - |
| U-04 | Sleep schedule, configurable | core | planned: built | S3-A; spec 11 | Behind disclosure. |
| U-05 | Next scheduled cycle | core | planned: built | S3-A; spec 11 | - |
| U-06 | Manual sleep and wake controls | core | planned: built | S3-A; spec 11 | Sleep now with confirmation stating the budget; Wake without. |
| U-08 | Active phase | core | planned: built | S3-A, S3-B; spec 11 | - |
| U-14 | Cycle history and wake reports | core | planned: built | S3-A; spec 11 | History and last report. |
| U-16 | No decorative activity indicators; every visual element is bound to a record | core | planned: built | S3-A; spec 17.4 | Every element of the card is bound to a field of `GET /api/sleep`; no element moves or changes without a change in that record (test and review checklist). |
| U-18 | CLI parity for every control (`nsf sleep ...`) | core | planned: built | S1-B, S1-C; spec 11 | `nsf sleep` with `status`, `now`, `wake`, `pause`, `resume`, `cancel`, `tick`, `schedule`, `config`, `report`, `history`, `agenda`. |
| U-07 | Learning priorities and intensity | next | planned: reduced | S3-A; spec 11 | Intensity only (behind disclosure); no learning priorities. |
| U-09 | Current research objectives | next | planned: built | S3-A; spec 11 | The agenda. |
| U-10 | Resource use and budgets | next | planned: built | S3-A; spec 11 | Autonomy view's meters reused. |
| U-11 | Recent discoveries (with evidence-kind labels) | next | planned: reduced | S3-A; spec 11 | Last report and agenda; no evidence-kind labels named. |
| U-12 | Validated improvements | next | planned: reduced | S3-A; spec 11 | Candidate policies with recorded harness verdicts; nothing is promoted. |
| U-15 | Integrated with the existing Brain, memory and visualisation views | next | planned: reduced | S3-A, S3-B; spec 11 | One card in Growth and an entity mapping to existing activities. Brain and memory views are untouched. |
| U-17 | Progressive disclosure for diagnostics and advanced config | next | planned: built | S3-A; spec 11 | Schedule, intensity, budgets and per-step diagnostics behind disclosure. |
| U-13 | Development trends (measured only) | later | not built | spec 11; D-S9 | Trends chart waits for the owner's answer on PRESENCE package 5E. |

## S7: Reliability, efficiency, compatibility

| ID | Requirement | Priority | Status | Where | Note |
|---|---|---|---|---|---|
| R-01 | DGX Spark install, deploy and operation unchanged | core | planned: built | S1-B, S5; spec 12 | No new unit, no new dependency; tick timer installed disabled. |
| R-02 | Mac Studio compatibility (labelled unverified) | core | planned: reduced | S1-B; spec 12 | Code path only; everything about macOS is unverified. A Mac that sleeps through the window records `missed` (D-S2). |
| R-05 | Existing dependencies evaluated before new infrastructure | core | planned: built | spec 12 | `zoneinfo` only; no new dependency. |
| R-06 | Persistent state management | core | planned: built | S1-B | - |
| R-07 | Checkpointing and crash recovery | core | planned: built | S1-B | - |
| R-08 | Quotas and admission control | core | planned: built | S1-B; spec 6 | `admit()`. |
| R-09 | Workload prioritisation (interactive and voice first) | core | planned: built | S1-B; spec 5, 6 | `foreground.active` and the existing arbitration (owner tasks first). |
| R-10 | Bounded retries and deadlines | core | planned: built | S1-B; spec 4, 5, 6 | Step `tries`, 5 s step deadline, 600 s lease; a step out of retries closes the cycle. |
| R-11 | Network and credential isolation for experiments | core | not built | spec 9, 13; D-S1 | No experiment runs in the product in the first run; harness runs are development runs outside the product. The isolated child (no network, resource limits, scratch folder) is a later wave, after D-S1. |
| R-12 | Knowledge provenance | core | planned: built | S1-C; spec 4 | Agenda `ref`; ids in reports. |
| R-13 | Experiment versioning | core | planned: reduced | S2-B | Harness ledger lines and frozen seeds; no versioned experiment record in the product. |
| R-14 | Audit log (append-only, forget-aware) | core | planned: reduced | S1-B, S1-C; spec 4 | Step ledger and reports with forgotten ids scrubbed. Not an append-only log. |
| R-15 | Cognitive state rollback that never resurrects forgotten data | core | planned: reduced | S1-B; spec 2 (A11) | Per-change reverts, the safety copy before schema 27, the nightly checkpoint where the timer runs (none under `nsf start`). Sleep adds no state rollback. |
| R-16 | Operational observability (metrics, status command) | core | planned: built | S1-B, S1-C; spec 11 | `nsf sleep status` (says when no scheduler runs), `report`, `history`. |
| R-17 | Emergency suspension | core | planned: built | S1-B; spec 5 | Quiet and stop hold `sleep.cycle`; scan extended to sleep. |
| R-18 | Works with research sources down | core | planned: built | S1-C; spec 7 | `skipped: unavailable`; the cycle continues. |
| R-19 | Works with inference providers down | core | planned: built | S1-C; spec 7 | No model call is made; unavailable services skip steps. |
| R-20 | Works with optional learning services down | core | planned: built | S1-C; spec 7 | `skipped: unavailable`. |
| R-21 | Existing capabilities preserved: full regression suite green | core | planned: built | S5 | Full non-browser suite in chunks plus one-command collection; twin run with sleep off. |
| R-22 | Any change to existing behaviour justified by measurement and compatibility testing | core | planned: built | S0-4 | ADR-110 to ADR-113; MCS pinned closure stays unchanged. |
| R-03 | Platform-aware resource management | next | planned: reduced | spec 12 | No platform-specific resource caps; the Mac keep-awake question is D-S2. |
| R-04 | Hardware acceleration where available | later | not built | spec 6 | No model call and no GPU work in the first run (model calls 0 at every intensity), so there is nothing to accelerate. |

## S8: Implementation and acceptance

| ID | Requirement | Priority | Status | Where | Note |
|---|---|---|---|---|---|
| P-01 | Real code integrated, not documents alone | core | planned: built | S1 to S3 | - |
| P-02 | Order: discovery and baseline first | core | planned: built | S0-2; plan Order | Baseline and discovery precede mechanism packages. |
| P-03 | Smallest complete end-to-end cycle first | core | planned: built | S1 | - |
| P-05 | The ten deliverables each mapped to matrix IDs | core | planned: built | S0 documents lane, S5; spec 17.5 | `docs/sleep/README.md` maps the directive's ten deliverables to matrix rows and to the document or package where each will be found (started in S0; S5 completes it). |
| P-06 | Automated functional, integration, recovery, security and regression tests | core | planned: built | plan, all packages | Functional, crash-injection, scan and regression tests. |
| P-07 | Demo: scheduled execution (timer-triggered, not manual) | core | planned: reduced | S1-D | Injected clock through the real tick, plus one real-clock `nsf start` run on a scratch individual. Not a systemd timer run. |
| P-08 | Demo: multi-cycle continuity (agenda and self-model carried over 3+ cycles) | core | planned: built | S1-D | Three cycles of continuity. |
| P-09 | Demo: interruption | core | planned: built | S1-D | Interruption by owner activity. |
| P-10 | Demo: restart recovery | core | planned: built | S1-D | Kill and restart. |
| P-11 | Demo: knowledge retention | core | planned: measured | S2-D | Retention result, recorded whatever it is. |
| P-12 | Demo: experimental validation | core | planned: measured | S2-B, S2-D | Champion-challenger run. |
| P-13 | Demo: safe promotion (planted known-good candidate, labelled as planted) | core | planned: reduced | S2-B; spec 9 | Planted good candidate ends `supported`, labelled planted. No promotion happens: the owner sets the policy. |
| P-14 | Demo: safe rejection (planted bad candidate) | core | planned: built | S2-B; spec 9 | Planted bad candidate ends `harmful` or `unsupported`. |
| P-15 | Success is not claimed from overnight running, acquisition, reports or inference volume | core | planned: built | spec 14 | Listed as not met when so. |
| P-17 | The wake → sleep → wake loop is closed (daytime records feed sleep; promoted changes are used by day) | core | planned: reduced | S1-C; spec 7 | Daytime records feed admission. No promoted change exists to be used by day. |
| P-04 | Then incremental enhancement | next | planned: built | S2, S3; spec 13 | - |
| P-16 | Success needs a measured, durable gain in later performance with reliability, integrity, security and capabilities preserved | later | planned: reduced | S2-D; spec 14; D-S5 | Preregistered look on synthetic worlds only. A durable gain on a live individual is not run and is reported as not met or not run. |

## S9: The three orders of learning

| ID | Requirement | Priority | Status | Where | Note |
|---|---|---|---|---|---|
| O-01 | First order (knowledge acquired and retained) measured | core | planned: measured | S2-D | - |
| O-04 | No order is claimed without its own measured result | core | planned: built | spec 14; S5 | - |
| O-02 | Second order (better reasoning or learning methods) measured separately | next | planned: measured | S2-A, S2-D; spec 14 | Hypotheses per order are preregistered; result recorded, expected 'not met'. |
| O-05 | Third order reconciled with MCS's one-sentence definition of "metaplastic" | next | not built | plan S0-4 | No package writes the reconciliation: ADR-110 to ADR-113 name other subjects. The third order is measured only as selection among candidate policies (row O-03). |
| O-03 | Third order (better selection of learning methods) measured separately | later | planned: measured | S2-A, S2-D; spec 14 | Selector against fixed selection through the candidate policies; expected 'not met'. |

## X: Requirements carried in from earlier owner rules (otherwise they will not be built)

| ID | Requirement | Priority | Status | Where | Note |
|---|---|---|---|---|---|
| X-01 | Every new table (agenda, self-model, cycles, experiments, reports) has a forget rule | core | planned: built | S1-B; spec 4 | Forget rule for every `sleep_*` table. |
| X-02 | Generated content goes to the ADR-049 quarantine; curiosity and autonomy never read it | core | planned: built | S1-C; spec 3 | No model call and no generated content in the first run; `sleep` is on no imagined-store allow-list. |
| X-03 | New mechanisms are off or display-only until a preregistered look; a look turns nothing on | core | planned: built | spec 2 (A3, A12); S1-B | Ships off; candidate policies need a harness verdict and the owner's switch. |
| X-04 | Plain words, grayscale, Presence entity as hero, "your machine", "your Neuro agent" | core | planned: reduced | S3-A, S3-B; spec 2 (A6), 11 | Fixed words and existing entity activities. No wording or colour scan is named. |
| X-05 | README text and screenshots updated from a reviewed state | core | planned: built | S3-C | README from a reviewed state. |
| X-06 | Setup in plain words; on-by-default policy with a decline flag (per Q2) | core | not built | spec 2 (A12); plan 'Cut'; D-S2 | Ships off with no setup step until the owner answers D-S2; the owner turns it on with `nsf sleep config` or the console switch. |
| X-07 | Schema migration forward-only, with a safety copy | core | planned: built | S1-B; spec 4 | `SAFETY_COPY_LAST = 27`; exactly one copy for 26 to 27. |
| X-08 | MCP tool set unchanged unless the owner decides | core | planned: built | S1-R; spec 17.6 | Sleep adds no MCP tool. The existing pin of the tool set, `tests/webcortex/test_mcp.py::test_handshake_listing_and_protocol_errors` (the six names at l.89), is named in S1-R's review and must pass unchanged. |
| X-10 | Development test runs memory-capped, at most 3 heavy runs at once | core | planned: built | plan rule 2 | All runs through `.omc/bin/capped`, at most three heavy lanes. |
| X-09 | Development looks use the beacon-drawn sealed sets | next | not built | D-S5 | Only synthetic development and held-out seeds are run; a sealed draw needs the owner. |

## Can a phase move a metric by construction (first run, defaults)

The measured quantities are those of spec 10 and `docs/sleep/BASELINE.md`: `correct` (accuracy and coverage), catch
lag, retention and forgetting, calibration (Brier), false support admitted, true support lost, own output admitted,
resource use per cycle (tasks, requests, bytes, wall time, file bytes) and the soak's stability checks. Each row says
what the specification lets the phase do. Nothing is built yet: S1-C's scans and S2-B's comparison of arm S0 with arm
E are what will check these statements.

| Phase | What it does (spec 7) | What it can change | What it cannot change |
|---|---|---|---|
| A. Reflect | `pure`: reads `reflection.report` (never `reflect`'s actions), competence, calibration and retention (or `not_observed`), the research predictions' score, operations, deficiencies from a fixed vocabulary | Only its own step rows and wall time (resource use per cycle) | Every knowledge, retention, calibration and source figure: it reads and reports, and writes nothing outside the sleep tables |
| B. Consolidate | `governance.sweep` (`safe`), the existing sweep the nightly job and most CLI commands already run; the duplicate and contradiction lists (`pure`); the growth check | When the sweep's own effects happen (expired readings moved to consolidated rows, imagined records expired, `lineage.retain`), so rows and file bytes. The growth check can end phase C early, so fewer tasks | Beliefs and support: the sweep is lossless counting, adds no support row and changes no knowledge; the baseline shows posteriors identical before and after a sweep at 200, 10,000 and 100,000 events (`BASELINE.md` section 4.14) |
| C. Discover | Submits as `curiosity` tasks only what `autonomy.admission` (path `sleep`) admits, in admission's order, within the existing daily allowance and rolling caps, with the mode admission chose (spec 16.7); harvests finished tasks into agenda outcomes | Only through its three differences from the shipped idle path (spec 16.6): linked tasks cancelled at window end, the per-cycle task cap, deferral. These change which tasks finish, so `correct`, coverage, catch lag, source counts and resource use can move | It cannot submit a task admission refuses, change admission's order, spend beyond the existing allowance (a sleep cap is at or below it), or offer re-verification while the owner's `idle_recheck` is off |
| D. Synthesise | `pure` + `own`: reads the hypotheses, predictions and contradictions this cycle's tasks produced and writes them as agenda items with their parent; no model call | Only the sleep tables | What admission admits: admission finds those records through its existing signals, which the research tasks wrote. Open: whether spec 8's follow-up guard (at most 2 per parent, none of a follow-up in one cycle) can refuse a candidate admission admitted; if it can, that is a difference from E that spec 16.6 does not list |
| E. Improve | `pure`: reads `sentinel.check`, M1's standing and the shipped verdict file `sleep/data/policy_verdicts.json`; lists candidate policies; applies nothing | Nothing measured | Everything: it writes no setting, sets no policy and never calls `sentinel.enforce` |
| F. Validate and close | Validation (`pure`): what this cycle's tasks left in each state, the own-output counter, retention between the last two snapshots, stale or disputed knowledge, sentinel findings, the growth bound. Closing (`own`, maintenance): cancel unfinished linked tasks, mark their items `deferred`, write the snapshot and the report, release | Validation: nothing measured. Closing: its cancel of unfinished linked tasks is the window-end stop already counted under C | Validation writes only the sleep tables; closing starts no research and makes no model call |

So with the defaults, phases A, D, E and the validation part of F only read and report; B runs the existing sweep;
C is the only phase through which a learning metric can differ from arm E, and only by the three differences of spec
16.6.

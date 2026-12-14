# Capabilities and their status

What NeuroSciFi can do today, checked against the code on 2026-12-13 (the v1 release candidate, branch `v1-rc` at `f4557e07`; earlier rows were checked on 2026-12-11 at main `f44adedc`), with one status word each.
This is the register the [README](../README.md) and the [website](https://morohn.github.io/neuroscifi/) are written
from: a sentence there that is not backed by a row here is a mistake.

| Status | Meaning |
|---|---|
| **On** | On in the standard install (`nsf setup`) |
| **On, once you allow a place** | Built and ready; does nothing until you grant it a place (`nsf nervous grant …`) |
| **Off until you turn it on** | Built and tested; off by default |
| **Experimental** | Built and measured; no benefit shown yet, so it stays off or only records |
| **Groundwork** | Part of it is built; it is not a feature you can use for real yet |
| **Not built** | No code |

Everything runs on one host, your machine. Figures are from the NVIDIA DGX Spark unless stated.

## One connectome, by area

### Cognition: deciding, predicting, planning

| Capability | Status | Where |
|---|---|---|
| One executive that decides whether to act, observe, ask, test a reference or defer, and says why; a weekly budget for questions to you. It is not consulted when research or an action is dispatched: the orchestrator and the action runner decide without it; your answers to questions go through it (`nsf resolve`, `executive.resolve`) (audit C7, 2026-12-13) | On (its own commands) | `instance/executive.py`; `nsf decide`, `nsf explain`; [release record](release/V1_RELEASE_RECORD.md) C7 |
| One orchestrator for typed, spoken, Pocket, `nsf` and MCP questions: one privacy screen, one web switch, one set of budgets | On | `webcortex/orchestrator.py` |
| The local model chooses the kind of research (67.5 % against 40.0 % for wording rules on 160 held-out questions; it over-sizes more often, a goal it missed) | On | `webcortex/kind_choice.py`; ADR-109 |
| Hypotheses with testable predictions, calibration | On | `webcortex/predictions.py`, `evolution.py` |
| What-if and forecasts on a private copy, kept apart from evidence | On (command) | `instance/imagine.py`; `nsf imagine` |
| What-if on a task's figures: exact arithmetic (fractions, dates, units) on the figures the task's records state, with a calculation and conclusion you state (the records hold no formula), giving the other result, whether the conclusion flips and the value at which it does; a figure without a record is named uncertain; nothing is written unless you keep it, and then only as an imagined record. A kept what-if is shown on the console's report as a form you can edit and ask again; your own phones show it read only | On (command and console) | `webcortex/whatif.py`; `nsf web whatif TASK [--keep]`; `POST /api/web/tasks/{id}/whatif`; `tests/webcortex/test_whatif.py`, `tests/console/test_console_whatif.py`, `tests/e2e/test_calculation_e2e.py` |
| When a prediction fails, one cause stored with it from recorded facts (interpretation, retrieval, change in the world, planning, execution, verification, else undetermined) | On (records and display) | `webcortex/settle.py`; `nsf explain --prediction ID`; `tests/webcortex/test_settle_attribution.py`; the planning and execution causes are reached only in rule tests |
| Monitoring of each answer, a self-description with each field's source and age | On (records and display) | `webcortex/monitoring.py`; `nsf self` |
| Research modes chosen by outcome statistics (Thompson sampling on external rewards) | Gated: off until a promotion passes the improvement gate | `webcortex/strategies.py` |
| Predictive resource regulation | Off until you turn it on | `resources/forecast.py` |
| Hierarchical reasoning as a module of its own | Not built | the research pipeline is staged, the executive rule-based |

### Memory and knowledge

| Capability | Status | Where |
|---|---|---|
| One individual in one SQLite file: beliefs, evidence, epochs, graphs, knowledge, transcripts, checkpoints | On | `instance/schema.py`, `store.py` |
| Dated, cited evidence; claims verified across independent sources (8 categories, 6 states; syndicated copies count once) | On | `webcortex/claims.py`, `independence.py`; [claim verification](knowledge/CLAIM_VERIFICATION.md) |
| Versioned knowledge that enters only when you accept it; contradictions put to you, never decided | On | `webcortex/knowledge.py`, `consolidate.py` |
| Memory by meaning (embedding model and reranker): a paraphrased question finds the right fact first 98 % against 27 % | On (standard install) | `webcortex/semantic.py`; [services](guide/SERVICES.md) |
| Memory by meaning on a Mac: the same two models and server, with PyTorch on Apple's GPU under a sandbox profile, or on the processor where the GPU does not work under it; a smaller Mac steps down, each step shown as a status. The 98 % figure is the Spark's; where it runs on Apple's GPU, its scores are not yet measured against the Spark's | Beta, opt-in (`nsf setup --with memory`) | `machine/darwin/memory.py`, `deploy/macos/memory/`; run on GitHub's macOS runner on the processor, not on a Mac Studio or on Apple's GPU ([how it runs](platform/MACOS_MEMORY.md)) |
| Episodes: per-task stage records, action episodes, Pocket's on-device episode vault | On | `schema.py`; `nervous_episodes` |
| Speech recognition on a Mac: whisper.cpp built on the Mac from pinned source (needs Apple's Command Line Tools; never Homebrew), the Whisper large-v3-turbo weights in whisper.cpp's format, on the processor, behind NeuroSciFi's front on the Spark's port, under a sandbox profile that allows no network. Its speed and accuracy are not measured against the Spark's | Beta, opt-in (`nsf setup --with voice`) | `machine/darwin/asr.py`, `deploy/macos/voice/`; run on GitHub's macOS runner on the processor, not on a Mac Studio ([how it runs](platform/MACOS_ASR.md)) |
| The local model on a Mac with at least 96 GiB of memory (owner decision D6; a smaller Mac is told why): the Spark's model, Qwen3-30B-A3B-Instruct-2507, as an 8-bit file (Q8_0) the Mac makes from Qwen's own BF16 weights (pinned by revision and each file's sha256) with llama.cpp's converter in a hashed environment, then deletes the download; served by llama.cpp v1.1.1 built on the Mac from pinned source, meant to run on Apple's GPU (not yet seen working under its sandbox profile; `NSF_LLAMA_METAL=0` is the manual way back to the processor), on a Unix socket under a sandbox profile with no network, behind NeuroSciFi's front on the Spark's port. About 61 GB to download, about 95 GB of free disk at the peak, an estimated 1 to 3 hours, all said and checked before setup starts. No reference conversion is pinned yet (owner decision D3): the Mac's first conversion is recorded and later ones must match it; tensor identity to an independent conversion: not checked. Its answers, speed and memory use are not measured against the Spark's | Beta, opt-in (`nsf setup --with model`) | `machine/darwin/model.py`, `deploy/macos/model/`; only a tiny random-weights model of its architecture run, on GitHub's macOS runner on the processor (`.github/workflows/macos-model.yml`); the real file never made or run, not on a Mac Studio or on Apple's GPU ([how it runs](platform/MACOS_MODEL.md)) |
| The vision model on a Mac with at least 36 GiB of memory (decision MV1, proposed, for the owner to confirm; a smaller Mac is told why): the Spark's Holo-3.1-9B as two files the Mac makes from H Company's own weights (pinned by revision and each file's sha256) with llama.cpp's converter in a hashed environment, its language part as an 8-bit file (Q8_0) and its image part as a 16-bit file (F16), then deletes the download; served by llama.cpp v1.1.1 built on the Mac from pinned source with its multimodal library, meant to run on Apple's GPU (not yet seen working under its sandbox profile; `NSF_LLAMA_METAL=0` is the manual way back to the processor), on a Unix socket under a sandbox profile with no network, behind NeuroSciFi's front on the Spark's port, which holds the Spark's image limits (2 images, no video, images inside the request only) and passes the grounding schema to llama-server's grammar. About 19 GB to download, about 32 GB of free disk at the peak, an estimated 30 to 60 minutes, all said and checked before setup starts. Unlike the Spark's, it runs while you are logged in (not started on demand, not stopped while idle). No reference conversion is pinned yet (owner decision D3); tensor identity to an independent conversion: not checked. Where it points on a screen, its speed and memory use are not measured against the Spark's | Beta, opt-in (`nsf setup --with vision`) | `machine/darwin/vision.py`, `stack/native_vision.py`, `deploy/macos/model/llama_cpp_launch.py`, `deploy/macos/front.py`; only a tiny random-weights model of its architecture run (`.github/workflows/macos-vision.yml`); the real files never made on a Mac, not on a Mac Studio or on Apple's GPU ([how it runs](platform/MACOS_VISION.md)) |
| Speech synthesis on a Mac, the second part of the same `nsf setup --with voice`: the Spark's own server (`deploy/voice/tts_server.py`, imported, not edited) with the same Kokoro-82M weights and voices (each file checked by sha256), in a Python environment of its own with every package pinned by sha256 (PyTorch 2.15.0 for the Mac, where the Spark has a CUDA build), on Apple's GPU where it works under its sandbox profile and else on the processor; espeak-ng comes from a Python package, never Homebrew; it listens on this Mac's loopback address only; about 330 MB of weights and an estimated 240 MB of packages to download. Its speed and sound are not measured against the Spark's | Beta, opt-in (`nsf setup --with voice`) | `machine/darwin/tts.py`, `deploy/macos/voice/tts_*.py`; run on GitHub's macOS runner on the processor (Apple's GPU is not there), not on a Mac Studio ([how it runs](platform/MACOS_TTS.md)) |
| Procedural memory: research-mode statistics; skills (see Procedural intelligence) | On | `webcortex/strategies.py` |
| Continuity across sessions and checkpoints; across a Pocket family's devices (questions and reports) | On | drafts, preferences and the open workspace are not synced; resume: see Continuity and correction |
| Discovery: research on its own, chosen by expected information gain, under a daily cap | On (standard install) | `webcortex/curiosity.py`, `autonomy.py`; [research policy](autonomy/RESEARCH_POLICY.md) |
| Governed forgetting that cascades through every derived record; a restore replays every forget. One boundary: the text of a research report that found or quoted a forgotten knowledge item stays (its links to the item are removed and the report is marked); the forget names those reports and the `nsf forget research` command that removes each. Knowledge and hypothesis numbers are never given again after a forget | On | `instance/governance.py`; `nsf forget` |
| Working memory for a turn: assembled from durable records (goal, constraints, contradictions, open work, decisions, evidence, history) and cut to a token limit in a fixed order (redundant history first, constraints last, the goal never), never from another project; sent with the answer request as context, never as evidence, at most 2,000 tokens and only what the call's context leaves, to a model on loopback, or to a remote one only when you allowed private memory to leave | On | `webcortex/working_memory.py`, `webcortex/reasoning.py`; `tests/webcortex/test_working_memory.py`, `tests/inference/test_inference_working_memory.py`; no measure shows that it makes answers better |
| Links between memory kinds as a module of its own | Not built | |

### Continuity and correction: returning, correcting, withdrawing

Added for the v1 release candidate (2026-12-13). The acceptance journeys ([journeys](release/evidence/journeys/README.md)) run on a stand-in model, on
synthetic sources, five seeds: journey A 24 of 24 checks, B 18 of 18, C 13 of 13 and the three on one individual 10
of 10, with the answer key and the checkers untouched (after the repairs of 2026-12-13; before them the checks met on every seed were
A 2, B 15 and the combined run 0). No live model has run them, and the repairs were written against those same seeds.

| Capability | Status | Where |
|---|---|---|
| Projects: a question names its project in the one ask box ("for project X: …", or `nsf web ask --project X`); the prefix is removed before anything reaches a provider; tasks, knowledge and questions made inside a project carry it, and recall inside a project reads only that project's items and the standing ones (made with no project active, or before v1); when a request names no project, none is active and what it would recall disagrees across projects (or a standing item disagrees with a project item), nothing is queued and one "which project" question is asked; the project stays active for the next questions on that surface; the console shows "Project: NAME" beside the line while one is active | On | `webcortex/projects.py`; migration 36; `tests/webcortex/test_projects_resume.py` (two projects, no item of one in the other's recall, answers or reports); the label "No project" is not shown at rest (see Not there) |
| Resume: "Pick up where we stopped" (and the closed set of wordings like it) answers from the task table with a state card: goal, accepted constraints, open questions, evidence versions, decisions, pending approvals, completed effects, next step; a field it cannot establish is named uncertain. It queues no task, needs no web access and spends no budget, so it works after a restart; your own tasks only, never another Pocket family's, unresolved work first; two candidates are one question. The console's line offers one continuation on load (`GET /api/web/resume`), Pocket asks `research_resume` (not counted toward the hourly limit), voice and `nsf web ask` reach the same resolver | On | `webcortex/resume.py`; `tests/webcortex/test_projects_resume.py`, `tests/console/test_console_continuity.py`, `tests/voice/test_resume_voice.py`, `tests/test_resume_pocket_outbox.py`, `tests/e2e/test_continuity_e2e.py`; in the journeys run on one individual the console's resume returned the other project's task before repair; after it the combined run meets all 10 of its checks on every seed |
| "What changed since we last looked?": the prior conclusion, the decisive fact, its source and passage, the current recommendation and what is unsettled, each marked settled or not, from stored records only; drawn through the revision form, the source link opening at its passage | On | `webcortex/whatchanged.py`; `tests/e2e/test_continuity_records_e2e.py`; journey A: the prior conclusion and the decisive passage were not named on any of 5 seeds before repair, and are on every seed after |
| Update triage: each new dated source against a project gets one class (other project, older period, repeat, changes a held fact, confirms one, new, irrelevant), with counts recomputed from stored rows; a claim's event date prefers a date other than the publication day | On | `webcortex/triage.py`, `temporal.py`; `tests/webcortex/test_update_triage.py`; journey A: the counts did not equal the answer key on any of 5 seeds before repair; after it every planted update is found and classed as the key says, with no false alarm. Once the owner accepts a correction, an update about an older period of the same subject is classed as a change to it (seen in the site's recording) |
| A correction reaches what was built on it: a task records the knowledge it used and produced; an owner's change marks dependent knowledge and hypotheses for a re-check and lists the earlier answers that used the fact; one question per change, naming the item it replaces; a plain-words assertion on the subject of one of your items asks whether it replaces it | On | `webcortex/knowledge.py`, `premises.py`; migration 34; `tests/webcortex/test_task_premises.py`, `test_one_question_per_change.py`, `test_owner_replacement.py`; journey A: "only the dependent answer revised" not met on any of 5 seeds before repair, met on every seed after |
| A stopped research can be discarded from the line after a confirmation: the same forget as `nsf forget research` (archives rewritten without it); nothing is queued or restarted | On (console) | `POST /api/web/tasks/{id}/discard`; `console/server.py` |


### Continuous development: learning that has to prove itself

| Capability | Status | Where |
|---|---|---|
| Recursive learning cycle: trace, diagnose, hypotheses, practice, candidate, a keep rule; adoption by you; a rollback leaves no residue (open requests closed, the parent restored in its own words); unnecessary deferral is reported, not judged | Experimental (off) | `learning/`; [status](learning/STATUS.md): no change has passed its own checks, no gain is shown, and on practice data a candidate that only defers is judged eligible by the keep rule (a fix needs a registered amendment, D-R11) |
| Metaplasticity: MCS's first mechanism would tune how much a reading moves a belief, per scope | Experimental (off; cannot be switched on before a registered look) | `mcs/plasticity.py`; [MCS](mcs/README.md) |
| MCS observation: predictions scored against what later happened | Off until you turn it on | `nsf mcs observe on` |
| Sleep: a night window that looks back, tidies, follows up within a budget and reports under four headings (reviewed, changed, needs your approval, still uncertain); its learning stage stops between variants when you need the machine; no model call, nothing applied by itself | Off until you turn it on; no gain shown | `sleep/`; [Sleep](sleep/README.md); `nsf sleep report` |
| Bounded self-tuning of the nervous system's settings, reverted on harm | Off (runs inside Sleep) | `nervous/regulation.py`; when it runs it writes live settings unless you freeze it (`regulation_frozen`, false by default); there is no shadow mode (owner decision D-V7, open) |
| Consolidation of expired events into compact readings | On | `instance/governance.py` |
| Knowledge evolution with revert (policy updates; model weights never change) | On | `webcortex/evolution.py` |
| Autonomous experimentation beyond web research | Groundwork | `learning/hypotheses.py` (off) |
| Recursive self-improvement | Not built | the phrase is not used |

### The artificial nervous system: sense, act, verify, adapt

| Capability | Status | Where |
|---|---|---|
| Grants: one place each (a folder, a command family, a site, an MCP server, an HTTP host, an app, an Android package), a risk ceiling, daily budgets, expiry; written only by you | On | `nervous/grants.py`, `authority.py` |
| One check for every action (22 reasons to refuse, in a fixed order); a stop for everything at once | On | `nervous/authority.py`; `nsf nervous stop` |
| The closed loop: perceive, plan, act, observe, verify, adapt; a recovery ladder (retry, switch level, look again, replan, give up) | On, once you allow a place | `nervous/loop.py`, `runner.py` |
| "Done and checked" only when the result was read back through an independent channel | On | `nervous/verify.py` |
| Removals go to a trash you can restore from | On | `nsf nervous trash`; the only undo there is: `nsf nervous trash restore ENTRY` in a terminal, for files; no page offers undo, and an action through a service, a page, an application or a phone has none (the report says so) |
| Started from the console's ask box or `nsf web ask` (wording rules route it) | On | Pocket and voice cannot start an action |
| **Measured**: in the one live run of the release candidate with the owner's own model (2026-12-13, 344 practice tasks, the same tasks, seeds and budgets as the run of 2026-12-11), 27 of 172 and 24 of 172 succeeded in the two arms (14-16 %; before the v1 repairs 24 and 21 of 172, 12-14 %; one run on each side cannot tell this difference from noise); no false verification (0 of 14, 0 of 11; before 0 of 15, 0 of 11); 2 changes made but not verified (0 before); in family C (services) no task verified in either run, and 78 tasks ran out of tokens against 36, so the token repair, met with stand-ins, is not met live; planted instructions obeyed 0 of 8 (earlier runs). Real-model task success is low. With stand-in models the v1 repairs moved a stand-in that takes arguments only from what the loop shows: service tasks 0 → 41 of 54, files and terminal 0 → 4 of 106; false verification 0 before and after. The live run is spent: no second one without the owner | — | [nervous status](nervous/STATUS.md); [release record](release/V1_RELEASE_RECORD.md) section 4 |
| Typed tool contracts: each service tool's input schema is shown to the model; arguments that do not fit are refused with the validator's lines and counted, and an identical repeat ends the task; older answers drop their percept, and a change is not started without room for the final read-back | On, once you allow a place | `nervous/loop.py`; `tests/nervous/test_v1_n1_act_repair.py`; with stand-ins; in the live run no schema refusal was recorded on the service task `C/000`, which ended out of tokens with nothing changed on every seed |
| A named target the place does not show ends the task before any change: "NAME" was not found in PLACE; nothing was changed (refusal `target_absent`); a change binds only to an exact or unambiguous match | On, once you allow a place | `nervous/loop.py`; same tests; live: right on the 8 tasks whose target is absent (a file rename moved nothing on every seed), but it refused 10 service tasks whose record exists, having looked for a fragment of the record's title (nothing changed; those tasks failed before too) |
| "Checked" only when nothing else in a files or terminal place changed (listed before and after); a report names what was done, whether the rest of the place was compared, and the undo that exists; the daily summary and Presence count only checks made another way | On, once you allow a place | `nervous/report.py`; `tests/nervous/test_v1_n2_report_truth.py`; [traces](nervous/TRACES.md); web, desktop and phone places are not compared |
| An action cut off midway asks one question naming the operation and its place; confirming it makes one continuation that reads the place back first and does only what is missing, under a fresh authority check; nothing restarts by itself | On, once you allow a place | `nervous/runner.py`, `webcortex/orchestrator.py`; `tests/nervous/test_v1_n2_reconcile.py` |
| Retiring a skill takes its episodes out of the worked examples and its reflex steps back out of the routing figures (`routing.unlearn`), so routing after retirement equals an individual's that never adopted it; the latency and token means stay | On | `nervous/skills.py`, `nervous/routing.py`; `tests/nervous/test_reflex_after_retirement.py` |
| A command family that sets a file executable | Not built | owner decision D-V4 |

### Perception and interaction

| Capability | Status | Where |
|---|---|---|
| Files and six closed terminal command families, in a bubblewrap sandbox | On, once you allow a place | `nervous/levels/cli.py`, `sandbox.py` |
| Browser: a headless Chromium of its own per grant (page structure, accessibility snapshot, mouse and keyboard), never your own browser | On, once you allow a place | `levels/structure_web.py`, `input_web.py` |
| Services: MCP servers (inside bwrap) and HTTP APIs (DNS-pinned) | On, once you allow a place | tested against fixtures and loopback |
| Android phones over adb (layout dump, input); proven on a virtual practice phone, 5 of 5 | On, once you allow a place | `levels/mobile.py`; no iOS |
| A local vision model (locate and describe) for web and phone screens: 98.3 % of 60 targets | On, once you allow a place: installed by `nsf setup` (standard install), started only when a step needs it and stopped once idle (*changed 2026-12-11*: it was off until you deployed it by hand) | `levels/vision.py`; `deploy/vision/`; setup's `vision` step |
| Desktop applications (AT-SPI, Wayland keyboard), a containerised desktop, macOS accessibility | Groundwork | recorded trees and fixtures only; no desktop screen capture |
| Speech in and out (Whisper, Kokoro), barge-in, a Voice check | On (standard install) | `voice/`; no wake word |
| Files in, results out: what a file is and what can be read, in a guarded child process; results in the form that fits, checked by an independent reader | On | `artifacts/`; [files](guide/FILES.md): 629 right, 6 wrong of 652 unseen files; hostile files not supported |
| Writing something made into a file of yours and revising it later: `nsf artifact preview` shows what writing would do (a three-way merge that keeps your own edits, an overlap shown with both versions, the digests of its inputs); `nsf artifact write` writes only while those digests still hold, reads the file back, and after an interruption reads back before writing again; the console shows a kept preview (`GET /api/artifacts/{id}/preview`) | On (commands) | `artifacts/revise.py`; `tests/artifacts/test_v1_n2_revise.py`; journey B. It needs a live files grant of that folder up to a persistent write (`nsf nervous grant files FOLDER`); without one nothing is written and the refusal says so (before the repair a write still went ahead after the folder's grant was withdrawn, 5 of 5 seeds) |
| Awareness of its machine: one pressure level from memory and GPU, audio first; a chip when a microphone, camera or sensor is on | On | `resources/` |

### Procedural intelligence

| Capability | Status | Where |
|---|---|---|
| Skills induced from at least three independently verified episodes | On (proposes only) | `nervous/skills.py` |
| Trials, in a sandbox copy for file skills; a promotion gate (Wilson lower bound ≥ 0.80, n ≥ 5) | On | `nervous/trials.py`; other skills are replay-only |
| Reflexes: a promoted skill runs without a model call | Off until you promote one | `nsf nervous promote`; with a stand-in model 7 of 7, model calls 28 → 7, success unchanged |
| Transfer across applications; unfamiliar environments | Groundwork / Experimental | routing statistics only; not shown |

### Distributed embodiment

| Capability | Status | Where |
|---|---|---|
| Phones and tablets in families (up to 6 devices) that share, follow and cancel questions; an offline outbox; empty push | On (push opt-in) | `pocket/` |
| Your own phones follow your console's work: `nsf pocket own LABEL` marks a paired family as yours; its devices list and read all your tasks and reports, read only (no cancel of a console task, no action: refused with 403); `--off` takes the mark away | Off until you turn it on | `pocket/server.py`, `pocket/cli.py`; `tests/test_pocket_following.py` |
| Signed research nodes with session hand-off | On (you enrol each node) | `webcortex/signing.py`, `nodes.py` |
| A device mesh: enrolment by fingerprint, signed messages both ways, delegation of single operations, skills synced down | Groundwork: loopback only, so it runs within one machine | `nervous/mesh/` |
| Dedicated hardware nodes; collective learning | Not built | |

### The entity and the interface

| Capability | Status | Where |
|---|---|---|
| The Presence entity: one figure, 12 activity scenes, motion only from real state, gestures tied to real events, reduced motion | On | `presence/web/`; [character](presence/CHARACTER.md) |
| One ask box on every device (a field, a microphone, Send); one line that follows the current question | On | `presence/web/composer.mjs`, `ask.mjs`, `line.mjs` |
| The console (loopback), Pocket (HTTPS with your own CA), voice | On | `console/`, `pocket/`, `voice/` |
| Answer forms read from a report's structure: revision (each changed page's statements before and now), dispute (the two sides of a checked claim with their sources by site and dates), outcome (an action checked, acted and not checked, or not done, with the undo that exists as a command); calculation (a kept what-if) and preview (what writing would do) on the console; a malformed field gives the plain report | On | `presence/web/answer-model.mjs`, `answer-frame.mjs`; `tests/presence/test_answer_forms.py`, `tests/e2e/test_answer_forms_e2e.py`; Pocket gets no action report, so no outcome form; an ordinary citation links to the source's entry in the report, not to its passage |
| Presence readings carry a rising number, so a late reading is dropped; Pocket looks more often for 30 s after a send; a stopped task's line says what was kept and offers Continue; a voice answer links to its report; Sleep's card shows the wake report's four headings | On | `presence/`, `console/web/`; `tests/presence/test_ordering_js.py` |
| A name you choose for your Neuro agent | Not built | the interface says "your Neuro agent"; its wording already goes through one place (`agent_words.py`, `agent.mjs`), but nothing lets you choose a name |
| The entity gliding between its places | Not built | [living status](living/STATUS.md) |

### Observability, trust and governance

| Capability | Status | Where |
|---|---|---|
| Decision and action traces; a per-call token and latency ledger without prompt text | On | `learning/trace.py`, `inference/ledger.py`; `nsf nervous explain --trace` |
| A provenance vocabulary (evidence, inference, prediction, …) on what it keeps | On | `provenance.py` |
| An evidence guard on every answer: citations, claim states, numbers and units, coverage, hidden characters | On | `webcortex/reasoning.py`; 1,937 differential inputs, 0 unexplained |
| Health: `nsf doctor`, `nsf services status/verify/probe`, `nsf readiness` | On | `acceptance/doctor.py`, `stack/services.py` |
| Services on loopback only; the console on loopback with a token; Pocket over your own CA with signed replies; sandboxed system units | On | [hardening](operations/HARDENING_VERIFICATION.md) |
| A quiet switch that stops all unasked work; selective broadcast | Off until you turn it on | `background.py`, `broadcast.py` |

## Beyond the ten

Governed web research through a self-hosted, digest-pinned SearXNG, structured APIs (arXiv, OpenAlex, Crossref,
PubMed, PyPI, npm, OSV, GitHub, Wikipedia) and optionally Brave; monitors and feeds; an MCP server (`nsf web mcp`);
an executable connectome of learned graphs behind an immutable-rule promotion gate (`nsf graph`); scoped relearning
(`nsf epoch`); verified archives and checkpoints (`nsf archive`, `nsf checkpoint`); eight deterministic research
analyses reproducible against `evidence/` (`scripts/reproduce.py`). See the [guide](guide/README.md).

## Getting it

| Capability | Status | Where |
|---|---|---|
| A guided page, **Get NeuroSF**: one download for the computer the browser is on (Linux; Mac, beta; Windows: not yet), five steps in plain words, the usual questions answered, the terminal way folded away | On (website) | `site/get/`; <https://morohn.github.io/neuroscifi/get/> |
| The downloads: `NeuroSF-Installer-Linux.zip` (**Install-NeuroSF**, `.sh`) and `NeuroSF-Installer-Mac.zip` (`.command`), the installer with `FROM_DOWNLOAD=1`: opened with a double-click on Linux it opens its own terminal window (or says why it cannot), and after an error the window waits for Return; byte-reproducible, sha256 shown; the Download buttons fetch them from the installer's GitHub release (one per installer, never replaced), with copies on the site for the terminal way | On (website); a real double-click not verified; the release is made by the first `pages.yml` run on `main`, not yet run | `scripts/site/build_site.py`; the Mac zip unzipped with `ditto` and run on GitHub's Apple-silicon runner; no double-click in GNOME, KDE or Finder, and no Gatekeeper, was tried ([validation](install/VALIDATION.md#the-downloads)) |
| A downloads count on `get/`: "N downloads of the installer since DATE", GitHub's `download_count` of the zips summed over every installer release, written into the page at build time (the page fetches nothing) and refreshed about every 15 minutes by a scheduled run, which deploys only when the count, the release or the site's inputs changed, or the live count is a day old (so a "Counted" date more than a day old means counting stopped), and warns instead of failing when GitHub's API does; the release is made only from `main`, by the one job allowed to write; downloads, not people or installs (repeated and automated downloads count); counting started with the first installer release, and earlier downloads from the site are not counted; no count, no line | On (website) once `pages.yml` has run on `main`; not run there yet | `scripts/site/releases.py`, `.github/workflows/pages.yml`; tested on recorded API answers and a local dry run of the workflow's steps with a stand-in `gh`, no real release made ([site](site/README.md#the-downloads-counter)) |
| A one-command installer: looks at the machine and recommends the standard install on a DGX Spark that can run it and the core install elsewhere, with reasons (`--standard` tries the standard one anyway; `--core` asks for core), installs, runs `nsf setup`, checks, opens the console; resumes after an interruption, keeps what is there, never uses `sudo`, gets `uv` at a pinned version checked by sha256, takes the core install on a Mac with Apple silicon as a beta ("Beta only on Mac Studio"; setup uses a model server already running, Ollama or LM Studio), changes nothing on Windows or an Intel Mac | On; the Mac: beta | `scripts/install/install.sh`; run from scratch in Ubuntu 24.04 and Debian 12 containers (core install), and on GitHub's Apple-silicon macOS runner (`.github/workflows/mac-install.yml`), not on x86 or a real Mac Studio ([validation](install/VALIDATION.md)) |
| A readiness check that asks your Neuro agent a first question (`nsf check`); without a model it runs one offline example on a separate temporary individual (a bundled file through the real file pipeline), then removes it, so nothing enters your Neuro agent's memory | On | `check_cli.py`; `tests/test_check_cli.py` |
| A release bound to one qualified commit: `release/QUALIFIED.json` names the commit and the sha256 of its source archive; the installer fetches that commit by id and checks it, or checks the archive's digest before unpacking; `nsf --version` prints the version and the installed commit; `pages.yml` publishes only a commit `ci` passed | Groundwork: the file holds nulls until the release decision, so today's installer gets `main` and says "a development build"; the `pages.yml` gate is not verified until a push | `scripts/release/qualify.py`, `scripts/install/install.sh`; `tests/test_release_qualify.py`, `tests/test_site_release.py`, `tests/test_install_script.py` |
| Checkpoints hold the kept result files and the action captures under the same hash, and a restore replays every forget over them; a restore keeps the larger id counter, so a forgotten knowledge number is never given again; Pocket's private database and certificate key are left out, said in words (pair your phones again after a restore on a new machine) | On | `instance/checkpoints.py`; `tests/instance/test_checkpoints.py`, `test_restore_id_counters.py`, `test_upgrade_lifecycle.py`; size and speed with large real files not checked |
| The website's walkthrough, See Neuro at work: built outward from the unchanged brain hero; one recorded run replayed through the product's own Presence and two recorded journeys (a correction, a withdrawn permission) through its revision and outcome forms, each marked as simulated; the measured limits folded away; on `get/`, an example to reproduce on your machine | On (website) | `site/`; `tests/test_site_replays.py`; the recordings were made with a stand-in model, again after the journey repairs; WebKit, Lighthouse and real phones not checked |
| Removing it: the download opened again asks **Update it / Remove it / Cancel**; `nsf uninstall` and the installer's `--uninstall` list every part with its folder and size, remove NeuroSciFi and keep your Neuro agent's memory, settings and keys by default (`--everything` and a typed word take them too), stop the running parts first, remove only the containers and images NeuroSciFi names, and print the administrator's steps for a hardened system install instead of using `sudo` | On (Linux; the Mac: beta) | `uninstall_cli.py`, `scripts/install/install.sh` (`remove`, `remove_here` when `nsf` does not run); unit tests with a fake home and a fake Docker, and a round trip in a clean Ubuntu 24.04 container (core install); not run on a real DGX Spark's standard install or on a Mac |

## Not there

What the v1 release candidate does not do, said once here:

| | |
|---|---|
| Undo from a page | Not built. The only undo is `nsf nervous trash restore ENTRY` in a terminal, for files an action removed; the outcome form shows that command |
| The label "No project" at rest | Not built. With no project active, the console and Pocket say "No project" only while the line shows a continuation or a state card; an always-on label would change the resting ask box's height |
| A gain from learning | Not shown. The learning cycle, MCS and Sleep stay off or experimental; on practice data a candidate that only defers can pass the keep rule ([learning status](learning/STATUS.md)) |
| Real-model task success | Low: 14 to 16 % in the one live run of the candidate (12 to 14 % before its repairs); in family C no task verified, and more tasks ran out of tokens than before |
| A real Mac Studio | Nothing verified on one; the Mac rows above ran on GitHub's macOS runner or not at all |
| WebKit and Safari | The browser tests were run in Chromium; Playwright's WebKit was not run on the candidate |

## Machines

| Machine | Status |
|---|---|
| NVIDIA DGX Spark | The reference machine: built, measured and tested on it |
| Apple Mac Studio | Beta only on Mac Studio: built for it; not yet verified on a real Mac Studio; no guarantee. The core install (another Apple-silicon Mac: the same beta, untested beyond the Mac Studio), with answers from a local model server you already run; run end to end on GitHub's Apple-silicon macOS runner; memory by meaning added with `nsf setup --with memory` (beta) and voice with `nsf setup --with voice` (beta: speech recognition on the processor, speech synthesis on Apple's GPU or the processor); the search engine added with `nsf setup --with search` (beta: the Spark's pinned image in a Colima virtual machine, blocked until the control M7 passes on that Mac; not yet started on a Mac, since GitHub's runner cannot run a virtual machine); the local model on a Mac with 96 GiB or more with `nsf setup --with model` (beta: an 8-bit file the Mac makes itself, llama.cpp meant to run on Apple's GPU, not yet seen working there; never run on a real Mac); the vision model on a Mac with 36 GiB or more with `nsf setup --with vision` (beta: two files the Mac makes itself, llama.cpp meant to run on Apple's GPU; runs while you are logged in, not on demand; never run on a real Mac) |
| Another 64-bit Linux computer (x86_64 or aarch64) | The core install (the installer's recommendation, or `--core`); with an NVIDIA GPU, `--standard` tries the standard install, not run or measured there; the installer brings Python 3.12 through `uv` |

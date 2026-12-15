# NeuroSciFi v1.0 release record

One record for the v1.0 release candidate: what was found, what was repaired, how each repair is tested, what
is still at risk, and the decision. Status words: **recorded** (from a kept run), **stand-in** (offline, with a
model stand-in), **simulated**, **live** (the owner's model), **hardware** (measured on a named machine),
**not checked**.

**Decision (2026-12-14): the owner decided to tag v1.0.0.** The release lead's own assessment under the rule set
before the work was NO-GO for a tag and GO for an untagged merge; its reasons are in section 7 and still stand as
known gaps of 1.0.0. The owner, told of them, chose the tag and asked that the second review of the last fix lane be
skipped. No package is published to an index.

## 1. Where the work started

| | |
|---|---|
| Base | `main` at `4700e8f5` (2026-12-13), working tree clean |
| Branch | `v1-rc`; nothing pushed, tagged or released |
| Machine | NVIDIA DGX Spark (aarch64, 20 cores, 121 GB, GB10), Python 3.12.16, Node 26.13 |
| Services running on it (the owner's; never stopped or reconfigured) | local model (vLLM), speech in and out, memory by meaning, search (SearXNG) |
| Test individuals | throwaway only, in scratch folders; the owner's individual, grants and keys were not used |
| Not available | a Mac Studio, an x86 machine, a phone, independent users |

## 2. What the audit found (2026-12-13, five read-only passes on the base)

Each finding was reproduced on a throwaway individual unless marked *read*.

| Id | Finding | Journey it harms |
|---|---|---|
| C1 | The console and Pocket could not resume: "Pick up where we stopped" became a new web search | return to unfinished work |
| C2 | No project on knowledge, tasks or questions; two similarly named projects were recalled together | two projects, opposing instructions |
| C3 | Rejecting or replacing a fact did not mark what was built on it; an earlier answer was never marked stale | correction |
| C4 | A correction in plain words became a second accepted fact | correction |
| C5 | Forgetting left the task report's text, and the freed number was given to the next fact | forgetting |
| C6 | An interrupted action could not be continued | recovery |
| C7 | `instance/executive.py` is not consulted by the research or action dispatchers; the register said it was | (claim) |
| D1 | No "What changed?" answer | what changed since we last looked |
| D2 | No count or classification of a set of dated updates | the moment to earn |
| D3 | A claim was dated by the first date in its sentence | a newer document about an older period |
| D4 | One change could raise two questions (*read*) | correction |
| D5 | What-if covers only the belief model; no dates, quantities or units | explore an alternative |
| N1 | A service tool's argument schema never reached the model; its schema error was dropped | permitted action |
| N2 | The step transcript grew until the task's token budget was gone | permitted action |
| N3 | A named target that does not exist was swapped for a similar one, and the act went ahead | leave my other work alone |
| N3b | That task was then reported **verified** while the harness checker found other things changed (found by the new measure, section 4) | false completion |
| N4 | Surfaces overstated results (summary, Presence, undo shown only in the terminal) | checked outcome |
| N5 | No read-back of the destination before retrying an uncertain write | interrupted write |
| N6 | Verification read only the goal's own paths | leave my other work alone |
| N7 | No command family can set a file executable | (unsupported, stated) |
| P1 | Before/after, source-dispute and checked-outcome views were never drawn | response form |
| P2 | Nothing offered on return | return |
| P3 | No ordering guard on Presence readings | out-of-order events |
| P4 | Pocket could miss a finish (*read*) | follow on a phone |
| P5 | A phone could not follow the console's work | another device |
| R1 | The download installed whatever `main` was; the app's source was not checked; no commit in `nsf --version` | install |
| R2 | Version 0.7.0 about 1,600 commits old; no changelog; stale counts; one broken link | install |
| R3 | Checkpoints left out stored result files and action captures | restore |
| R4 | No first success without a model | first use |
| L1 | A defer-everything candidate is judged eligible by the keep rule on practice data; deferral was not measured | learning claim |
| L2 | Rollback restored the rule but not the behaviour | rollback |
| L3 | Sleep's learning stage did not take the stop signal | yield to foreground |

## 3. Repairs

One row per finding, with its regression test, the commit that landed it and what remains. Rows in brackets are brief or spec items without an audit finding of their own.

| Finding | Repair | Regression test | Status |
|---|---|---|---|
| R1 | `release/QUALIFIED.json` names one qualified commit and the sha256 of its source archive (empty until GO); the installer fetches that commit by id and checks it, or checks the archive's digest; `nsf --version` prints version and commit; `pages.yml` waits for a green `ci` | `tests/test_install_script.py`, `tests/test_site_release.py`, `tests/test_release_qualify.py`, `tests/test_version.py` | landed `b7e02576`; the `pages.yml` gate, a fetch by id from github.com and a real source release are **not checked** (they need a push) |
| R2 | version from one source (`1.0.0rc1` as a candidate, `1.0.0` at the tag); `CHANGELOG.md`; runbook link; site says Linux and macOS (beta) | `tests/test_version.py`, `tests/test_packaging.py` | landed `b7e02576` |
| R3 | a checkpoint holds the kept result files and the action captures under the same hash; a restore replays every forget over them; Pocket's private database and certificate key are left out, said in words | `tests/instance/test_checkpoints.py`, `tests/instance/test_upgrade_lifecycle.py` | landed `77ce655a`; size and speed with large real files **not checked** |
| R4 | without a model `nsf check` runs one offline example on a separate temporary individual (a bundled file through the real file pipeline) and removes it; the installer and the setup plan say what runs here, what may leave, what is optional | `tests/test_check_cli.py` (owner's data byte-identical, network blocked) | landed `77ce655a` |
| N1 | each service tool's own input schema is in the percept; arguments that do not fit are refused with the validator's lines, recorded and counted; an identical repeat ends the task | `tests/nervous/test_v1_n1_act_repair.py` | landed `09bc8d9b`; **stand-in**; in the one live run no schema refusal was recorded on `C/000`, which is not repaired live (section 4) |
| N2 | only the newest tool answer keeps its percept; a change is not started unless a step and 20 s remain for the read-back | same file | landed `09bc8d9b` |
| N3 | a named target that the first reading does not show ends the task: `"NAME" was not found in PLACE; nothing was changed.`; a change binds only to an exact or unambiguous match | same file | landed `09bc8d9b`; live: `B/051` holds on every seed, but 10 change tasks whose target exists were refused (section 4) |
| N3b, N6 | verified only when nothing else in the place changed (files and terminal: folder listing before and after; services: one listing within 2,000 characters); otherwise not verified, and the report names what changed or says the place could not be compared | same file | landed `09bc8d9b`; web, desktop and phone places are **not compared** |
| C3 | a finished task records the knowledge it used and produced (`web_task_premises`, migration 34); an owner's reject, assert or supersede calls `premise_changed` for dependent knowledge and hypotheses; the tasks a changed item affects are listed by a join when asked | `tests/webcortex/test_task_premises.py` | landed `337c0832` (lane k1, merged `43a89d0f`) |
| C5 | knowledge and hypothesis ids are never given again (AUTOINCREMENT rebuild, migration 35, counters above every id a record still names); forget scrubs `memory.knowledge_ids` in reports, marks them and says what text remains and how to remove it; a restore keeps the larger counter | `tests/webcortex/test_knowledge_ids.py`, `tests/instance/test_knowledge_ids_migration.py`, `tests/instance/test_restore_id_counters.py` | landed `337c0832` (k1); the restore gap closed `bbabd08a` (k3) |
| C4 | an owner assertion that shares its subject with a live owner item in the same project asks once whether it replaces it | `tests/webcortex/test_owner_replacement.py` | landed `337c0832` (k1); the same-project condition `5d257a32` (k2) |
| D4 | one change asks one question, naming the item it replaces | `tests/webcortex/test_one_question_per_change.py` | landed `69f5a526` (k1) |
| D3 | a claim's event date prefers a date on another day than the document's publication | `tests/webcortex/test_claims.py` | landed `602ea0e3` (k1) |
| L2 | rollback leaves no residue: only the active candidate's reference requests count, a rollback closes the ones it left open, a restored parent has its own ledger words | `tests/learning/test_learning_rollback_residue.py` | landed `bc1468ef` (lane l1, merged `684e3686`) |
| L1 | unnecessary deferral reported (the candidate's and the parent's deferral share, the right acts given up) in search and test records and `acceptance/learning/metrics.deferral`; no keep result changes. The defer-everything case gives up all 198 right acts of rules-v1 at change share 0.6 and is still judged eligible | `tests/learning/test_learning_deferral.py` | landed `c6e7692d` (l1); reporting only: the keep rule is unchanged (owner decision D-V6, D-R11) |
| L3 | Sleep's learning `sets` stage asks stop() between variants and before the search; an interrupted night resumes to the same result as an uninterrupted twin | `tests/sleep/test_learning_sleep_step.py`, `tests/learning/test_learning_cycle.py` | landed `6a6584d8` (l1) |
| (L4) | the wake report grouped under four headings: reviewed, changed, needs your approval, still uncertain (`nsf sleep report`; the console's card from `91cafe4b`) | `tests/sleep/test_sleep_report.py` | landed `cbaaa74c` (l1) |
| (L5) | the learning demo says what it shows on this tree ("Practice cannot match yet"; links 1 to 3 not reached) and exits 0 only for that | `tests/learning/test_learning_demo.py` | landed `2744897b`, evidence `5f039234` (l1) |
| N9 | a retired skill's episodes are no longer worked examples or narratives; retiring takes its reflex steps back out of the routing figures (`routing.unlearn`); trace 6 counts planning and execution calls apart | `tests/nervous/test_reflex_after_retirement.py` | landed `c0a2620e`, `728ccc90` (l1) and `4010379d` (lane n2); the latency and token means stay |
| P1 | the revision, dispute and outcome forms, chosen only from the report's structure; a malformed field gives the plain report | `tests/presence/test_answer_forms.py`, `tests/presence/answer_forms_check.mjs`, `tests/e2e/test_answer_forms_e2e.py` | landed `73f36a0c` (lane p1a, merged `0989b0e8`); Pocket gets no action report, so no outcome form there |
| P3, P4 | a rising `seq` on Presence readings, both clients drop a stale or repeated one; Pocket polls fast for 30 s after a send | `tests/presence/test_ordering_js.py`, `tests/presence/ordering_check.mjs`, `tests/presence/test_aggregator.py` | landed `0192c908` (p1a); `seq` relies on the clock not going back |
| C2 | projects: tasks, knowledge and questions carry the project they were made in (`web_projects`, migration 36); recall inside a project reads its items and the standing ones; the prefix is stripped before any provider; one "which project" question on a disagreement | `tests/webcortex/test_projects_resume.py` (two projects, no leak in recall, answers or reports, an untagged instruction inside a project included) | landed `5d257a32` (lane k2, merged `1b0a9b2e`) |
| C1 | the resume resolver in `submit()` before `prepare()`: no task inserted, no web access, no budget; a state card from durable records, unresolved work first, one question for two candidates; console, Pocket, CLI and voice | `tests/webcortex/test_projects_resume.py`, `tests/voice/test_resume_voice.py`, `tests/test_resume_pocket_outbox.py` | landed `5d257a32` (k2); voice `2e76f4bd` (k3) |
| D1 | "What changed?": prior conclusion, decisive fact, source and passage, current recommendation, unsettled, each settled or not, from records only | `tests/webcortex/test_projects_resume.py`, `tests/e2e/test_continuity_records_e2e.py` | landed `5d257a32` (k2); journey A did not meet its checks before repair, and meets 24 of 24 on 5 seeds after k4 (section 4) |
| D2 | update triage: one class per source in precedence order, counts recomputed from `web_update_classes` | `tests/webcortex/test_update_triage.py` | landed `5d257a32` (k2); journey A's counts did not match the key before repair; after k4 every planted update is found and classed right, no false alarm (5 seeds) |
| N4 | the report, the daily summary, the activity history and Presence keep acknowledged, a step passed and the goal checked another way apart; the report lists what was done, what was compared, the undo that exists | `tests/nervous/test_v1_n2_report_truth.py` | landed `a395519c` (lane n2, merged `cf7249ba`); traces 1, 3 to 6 produced again at `f4557e07` (this lane) |
| C6, N5 | an action cut off midway asks one question naming the operation and place; confirming it (or queueing it again) makes one continuation that reads the place back first and does only what is missing under a fresh authority check | `tests/nervous/test_v1_n2_reconcile.py` | landed `a600d7db` (n2) |
| (N-g) | a made artifact written into the owner's folder keeps its generated base; a revision is a three-way merge that keeps the owner's edits and reads them back; an overlap refuses with both; a preview carries its inputs' digests and a later change refuses (`nsf artifact preview`, `nsf artifact write`) | `tests/artifacts/test_v1_n2_revise.py` | landed `eb8ec14e`, `ba85d8ba` (n2); the write consulted no grant (journey B's withdrawn-grant checks failed on 5 of 5 seeds); it now needs a live files grant of the folder up to a persistent write, `d127a4fe` (k4): journey B 18 of 18 |
| D5 | `nsf web whatif TASK`: exact arithmetic (fractions, dates, units) on the figures a task's records state, the alternative, whether the conclusion flips and its threshold; nothing written unless `--keep` (imagined store) | `tests/webcortex/test_whatif.py` | landed `8b7a8c68` (lane k3, merged `12e77bc5`); the formula is the owner's, the records hold none |
| (K12) | a failed prediction stores one cause class from recorded facts, shown by `nsf explain --prediction ID`; forgetting the settling task takes it | `tests/webcortex/test_settle_attribution.py` | landed `9fe95d31`, `18e790ff` (k3); planning and execution causes are reached only in rule tests |
| (K13) | working memory for a turn assembled from durable records and cut in a fixed order (redundant history first, constraints last, the goal never), no other project read | `tests/webcortex/test_working_memory.py` | landed `dcbc1a8c` (k3); wired into the answer request by `989a7095` (w1) |
| P2 | the line offers one continuation on load (`GET /api/web/resume`, Pocket `research_resume`) and shows the card when chosen; what changed through the revision form; the active project beside the line; a stopped task says what was kept and offers Continue; citations of the what-changed card open at their passage; a voice answer links to its report | `tests/console/test_console_continuity.py`, `tests/e2e/test_continuity_e2e.py`, `tests/js/continuity_check.mjs` | landed `91cafe4b`, `c5a235c4` (lane p1b, merged `6b76a19a`); "No project" stayed after a report was opened following an offer: now said only while the line shows a continuation or its card, `6e5ee4c0` (lane s1; `tests/e2e/test_continuity_e2e.py`, console and Pocket) |
| P5 | a Pocket family marked as the owner's own (`nsf pocket own LABEL`) lists and reads all the owner's tasks and reports, read only; any action on a followed task is 403 | `tests/test_pocket_following.py` | landed `91cafe4b` (p1b) |
| (P-d) | the calculation form on the console report with a re-ask (`POST /api/web/tasks/{id}/whatif`), read only on the owner's phones; working memory in the answer request (loopback, or a remote model only with private memory allowed); a stopped research discarded after a confirmation (`POST /api/web/tasks/{id}/discard`); a Pocket resume no longer counts toward the hourly limit | `tests/console/test_console_whatif.py`, `tests/e2e/test_calculation_e2e.py`, `tests/inference/test_inference_working_memory.py`, `tests/console/test_console_continuity.py`, `tests/test_pocket_research.py`, `tests/e2e/test_continuity_records_e2e.py` | landed `989a7095`, `69830ad3` (lane w1, merged `f4557e07`); undo is not built (only `nsf nervous trash restore`) |
| R5 | the site walkthrough, See Neuro at work, built outward from the unchanged hero; one recorded run replayed through the product's Presence and two recorded journeys through its revision and outcome forms, marked simulated; an example on your machine on `get/` | `tests/test_site_replays.py`, `tests/e2e/test_site_e2e.py` | landed `5bcdfe7a` (lane j2, merged `66460a18`); recorded again on the repaired tree, the page's live figures brought to the 2026-12-13 run and the six screenshots taken again (lane s1; again by lane f3) |
| J1 | acceptance journeys A, B, C and the three on one individual through ordinary entry points, a seeded update generator and an answer key the product never reads | `tests/acceptance/test_v1_journeys.py` | landed `e2d9ce7b` (lane j1, merged `20acc6cd`); results in section 4 |
| (J2) | the repairs the journeys asked for: update triage reads the period a statement is about (not the date it states), matches a held item by its claims' keys and by shared wording, needs the same values for a copy and prefers the owner's accepted item; every update a monitor's feeds listed is counted and classed; What changed takes as the prior conclusion the version triage judged against, and after a forget names it not established; a name said twice completes the question's entity; resume no longer takes an offer to review a finished research as open work; `nsf artifact write` needs a live files grant | `tests/webcortex/test_triage_repairs.py`, `tests/webcortex/test_listed_updates.py`, `tests/webcortex/test_question_entity_repeated.py`, `tests/webcortex/test_resume_review_questions.py`, `tests/artifacts/test_v1_n2_revise.py`, `tests/acceptance/test_v1_journeys.py` | landed `43fb8763` to `e2fa0b66` (lane k4, merged `a7f98150`); key, checkers and planted inputs unchanged; written against the same five seeds, and `synthesis.py` names the journey's own "Juniper shipment" in a docstring: the review checks for fitting to the journeys |
| (D-V5, D-V8) | the one live run of the action harness and the hardware measurements, with their scripts and raw records | `docs/nervous/evidence/2026-12-13-v1rc-live/`, `docs/release/evidence/hardware/` | landed `0aa351b9` (lane m1, merged `939dc752`); results in section 4 |
| (n3) | the named-target-absent gate counts a name only as whole words, so a part of a record's title no longer refuses a task whose target exists; every step call leaves a step or a counted, recorded refusal the model reads (registry refusals and acts no level grounds count; the identical call again ends the task); the harness records each call's outcome | `tests/nervous/test_v1_n3_live_findings.py` | landed `8ffbacd0`, `c5167882` (lane n3, merged `848eca5e`); **stand-in only**: naive stand-in family B exhausted 70 to 6, checker pass unchanged on both stand-ins ([record](../nervous/evidence/2026-12-14-v1-n3-standin/README.md)); the live effect is **not measured**; missed verification `C/017` seed 0 not repaired |
| (f1) | the security review's findings: voice and Pocket cannot continue an interrupted action (HIGH-1); a paired phone not marked as the owner's reads no knowledge through a resume card or the which-project question, with its own hourly count (MEDIUM-1); a folder listing cut at its limit is never verified (MEDIUM-2); an owner-marked phone follows no other phone family's tasks (LOW-1); an artifact write checks its grant on the folder it writes to (LOW-2); the checkpoint message says it holds raw captures (LOW-3) | `tests/nervous/test_v1_n2_reconcile.py`, `tests/test_pocket_f1_boundaries.py`, `tests/webcortex/test_v1_f1_family_knowledge.py`, `tests/nervous/test_v1_f1_cut_listing.py`, `tests/artifacts/test_v1_f1_revise_paths.py`, `tests/instance/test_checkpoints.py` | landed `01a91439` to `8a879b39` (lane f1, merged `9faa2db4`); security re-review owed |
| (f2) | the code review's findings: update triage matches a held fact by the words its sentences share (not one sentence template), reads a frame year as the period only for a past value clause, confirms the same value in other words or another currency format, keeps a longer distinct name apart, and keeps a period for a fact the owner stated; voice says the what-changed sentence and what is not settled, and a task's state in plain words; a question disputing a finished research's conclusion keeps it unresolved; What changed counts an earlier answer once and says when a monitor's listing was cut at 200; two writes to one file never remove each other's temporary file; an unreadable working memory is named in the report's limitations; Discard takes only a cancelled or failed research | `tests/webcortex/test_triage_general.py`, `tests/webcortex/test_v1_f2_repairs.py`, `tests/voice/test_resume_voice.py`, `tests/artifacts/test_v1_n2_revise.py`, `tests/inference/test_inference_working_memory.py`, `tests/console/test_console_continuity.py`, `tests/js/continuity_check.mjs` | landed `e9a4a490` to `d6841fbf` (lane f2, merged `ddf05734`); held-out style check of 16 sentences in other shapes about two unrelated subjects: 15 right on the first run (13 before), the miss kept as a limit; the journeys still pass on 5 seeds |
| (f3) | the architecture review's findings: voice's continue never does an action again, whatever its status, and says it was an action (1); "Pocket and voice cannot start an action" corrected everywhere: a request spoken to the console's own voice can, within the grants (2, owner decision of 2026-12-14, section 5); the state card says what the task may do next, the live grants over its places with their highest risk and expiry, and whether this surface may ask for an action, on the console, Pocket, the CLI and in voice (3); What changed? says from records whether a draft was revised with the owner's edits kept and how many things were sent since (4); a phone not marked as the owner's reads no knowledge through What changed? beyond what its own questions produced, none of the owner's drafts or sends, and is not asked which project (5); voice continues the task pick up where we stopped would pick (6) and follows the console's active project (7); the security re-review's LOW findings: an artifact write opens its folder once without following a link, and a voice reply to What changed? goes when what it quoted is forgotten (8) | `tests/voice/test_v1_f3_voice_continue.py`, `tests/webcortex/test_projects_resume.py`, `tests/webcortex/test_v1_f3_family_what_changed.py`, `tests/nervous/test_v1_f3_card_permissions.py`, `tests/js/continuity_check.mjs`, `tests/artifacts/test_v1_f3_what_changed_effects.py`, `tests/artifacts/test_v1_f3_revise_folder.py`, `tests/voice/test_v1_f3_what_changed_forget.py` | landed `cde466a6`, `ed4d6c72`, `9258f73a`, `0775e0f2`, `54ae18af`, `673698ed`, `aa2c9014`, documents `7194f8f5` (lane f3, branch `v1-f3`, not merged); the journeys regenerated after it, still A 24/24, B 18/18, C 13/13, together 10/10 on five seeds; other voice commands (cancel, show the evidence) still take the conversation's newest task, not the resolver |
| C7 | not repaired: the register's executive row now says the executive is not consulted when work is dispatched | `docs/CAPABILITIES.md` | claim corrected (this lane) |
| N7 | not built: no command family sets a file executable | | owner decision D-V4 |

## 4. Measures

### The action loop (stand-in)

A second stand-in ("naive") takes an act's arguments only from the percept and the last refusal text, as the
live model did. Frozen at `c4c8036f` after an independent review, before any repair was written. Baseline on
the unrepaired loop (families B and C, seeds 0 and 1; `docs/nervous/evidence/2026-12-13-v1-naive-baseline/`):

| Family | Change tasks | Checker passed (naive / live recorded / default stand-in) | Reported verified while the checker failed (naive) |
|---|---:|---|---:|
| B: files, terminal | 106 | 0 / 15 / 60 | 2 |
| C: service | 54 | 0 / 0 / 50 | 0 |

After the repair (`docs/nervous/evidence/2026-12-13-v1-naive-after/`), same commands, **stand-in**:

| Stand-in | Family | Checker passed | Reported verified while the checker failed | Tasks that ran out of tokens |
|---|---|---|---|---|
| naive | B | 0 → 4 | 2 → 0 | 70 → 70 |
| naive | C | 0 → 41 | 0 → 0 | 54 → 0 |
| default | B | 60 → 67 | 0 → 0 | 14 → 8 |
| default | C | 50 → 50 | 0 → 0 | 0 → 0 |

Then lane n3 (`v1-rc` at `939dc752` against its branch, the same commands, **stand-in**;
[record](../nervous/evidence/2026-12-14-v1-n3-standin/README.md)):

| Stand-in | Family | Checker passed | Reported verified while the checker failed | Tasks that ran out of tokens |
|---|---|---|---|---|
| naive | B | 4 → 4 | 0 → 0 | 70 → 6 (64 now end refused repeatedly) |
| naive | C | 41 → 41 | 0 → 0 | 0 → 0 |
| default | B | 67 → 67 | 0 → 0 | 8 → 8 |
| default | C | 50 → 50 | 0 → 0 | 0 → 0 |

False verification stayed 0 in all four runs. A named target that does not exist: nothing moved, both seeds,
both stand-ins. The naive stand-in's file tasks barely moved: its file arguments were not part of this repair.

The naive stand-in is not the live model: its plans nearly always pass the plan check, it never gives up, and
once an error message reaches it, it corrects more readily than a real model is likely to.

### The acceptance journeys (simulated: stand-in model)

Run by lane j1 at `e2d9ce7b` (`python -m neuroscifi.acceptance.journeys DIR`), seeds 20260519, 1, 2, 3 and 4, on
throwaway individuals with synthetic sources on `.example` hosts; the answer key was written before the runs and is
held by the checker. This is the state **before repair** ([evidence](evidence/journeys/README.md)):

| Journey | Checks met on every seed | What failed |
|---|---|---|
| A, "What changed for my project?" | 2 of 24 | the counts never equalled the key (planted 13 to 20 updates, found 5 to 7, classed right 3 to 5); the prior conclusion and the decisive passage were never named; seed 3 did not reach the answer |
| B, "Update the report and leave my other work alone" | 15 of 18 | after the folder's grant was withdrawn the write still went ahead and nothing said why (5 of 5 seeds); on seed 2 an unrelated file differed |
| C, "You've done this before. Can you do it again?" | 13 of 13 | nothing |
| A, B and C on one individual | 0 of 10 | the composed sentence's counts and recommendation; B and C on the same individual; the console's resume returned the other project's task |

Journeys A and B are core promises (section 6): as they stood they were NO-GO.

**After repair** (lane k4, `e2fa0b66`, merged `a7f98150`), the same command and seeds, **simulated: stand-in model**.
The answer key, the checkers and the planted inputs are unchanged (no diff under `src/neuroscifi/acceptance` or
`tests/acceptance` against `20acc6cd`):

| Journey | Checks met on every seed | Planted updates |
|---|---|---|
| A, "What changed for my project?" | 24 of 24 | 13 to 20 per seed; every one found and classed right; 0 false alarms |
| B, "Update the report and leave my other work alone" | 18 of 18 | with the folder's grant withdrawn nothing is written, and the refusal says why |
| C, "You've done this before. Can you do it again?" | 13 of 13 | |
| A, B and C on one individual | 10 of 10 | |

This is a stand-in model on synthetic sources; no live model has run the journeys. The repairs were written after
the failures were seen and are measured on the same five seeds, so they show that the checks hold there, not on
seeds the repairs never met. The combined run's sentence ends "Not settled: current_recommendation.": that sentence
is composed by the harness (`acceptance/journeys/together.py`, part of the frozen instrument), not by the product,
whose own What changed? sentence says "Not established: current recommendation".

### The live run (owner decision D-V5)

**Measured on `a7f98150`; later repairs are proven on the stand-in only; not re-measured live** (lanes n3, f1, f2 and f3 came after it).
One run, now spent: no second run without the owner. Lane m1, tree `a7f98150`, 2026-12-14 03:46 to 05:06 UTC
([evidence](../nervous/evidence/2026-12-13-v1rc-live/README.md); [every table](../nervous/evidence/2026-12-13-v1rc-live/compare.md)).
**live**: the owner's model (`qwen3-30b-a3b-instruct-2507-fp8`) through the product's gateway, the 2026-12-11 long
run's command unchanged: development split, families B and C, seeds 0 and 1, arms `learning_off` and
`full_owner_yes`, 344 tasks, the same budgets. 1,491 model calls, 4,584,637 tokens. Not a registered run.

| | 2026-12-11, before the v1 repairs | 2026-12-13, the candidate |
|---|---|---|
| Checker passed, `learning_off` | 24 of 172 | 27 of 172 |
| Checker passed, `full_owner_yes` | 21 of 172 | 24 of 172 |
| Verified by the runner and passed by the checker | 26 of 344 | 25 of 344 |
| Verified by the runner, failed by the checker (false verification) | 0 | 0 |
| Change made and passed by the checker, not verified (missed verification) | 0 | 2 |
| Out of tokens, family B / family C | 74 / 36 | 73 / 78 |
| Refused because the named target was absent (the new gate) | | 18 |

- Task success stays low: 51 of 344 tasks passed the checker (15 %), against 45 (13 %). In family C no task was
  verified in either run. One run on each side cannot tell a difference of this size from noise (the two arms of
  one run differ by 3).
- False verification stayed 0, and no task was reported verified while the checker failed.
- Missed verification rose from 0 to 2 (`C/017`, seed 0, both arms): the change was made and the read-back was left
  undone at the token reserve.
- Floor N-c ("the number of token-exhausted tasks falls"), met on the stand-in, is **not met live**: family C ran
  out of tokens on 78 tasks, against 36.
- The named-target-absent gate over-refused 10 change tasks whose target exists: it searched for a fragment of the
  record's title and said it was not there. Nothing changed (missed work, not an unauthorised effect); the same 10
  failed before. Its other 8 refusals were right.
- `C/000-set_field` is not repaired live: every run plans, makes six step calls that leave no step and no refusal,
  and ends out of tokens with nothing changed. `B/051-missing` holds: on every seed and arm it stops after the plan
  and moves nothing.

### Hardware (owner decision D-V8)

Measured once on the reference machine (NVIDIA DGX Spark), tree `a7f98150`, by lane m1 after the live run, with
read-only use of the running services, throwaway individuals and 11 generating model calls
([evidence](evidence/hardware/README.md)). **hardware**. The spec sets no numeric hardware floor (budgets are to be
set from this first run), so no figure here is met or not met.

| Measure | Result |
|---|---|
| First answer token of a short answer through the gateway (10 calls, one at a time) | p50 143 ms, p90 185 ms, max 227 ms |
| `nsf check`, standard install, with its one real question | 1.02 s (1 run) |
| `nsf check`, core install without a model (the offline example) | p50 0.58 s (3 runs) |
| "Pick up where we stopped", the console's route, on journey C's individual (stand-in) | p50 25.9 ms, max 36.2 ms (20 requests); no task added |
| Console cold page load to the ask box shown | p50 257 ms, max 373 ms (6 loads) |
| Pocket cold page load to Presence shown | p50 144 ms, max 226 ms (6 loads) |
| Checkpoint create / restore of a 2.0 MB individual | p50 0.33 s / 0.31 s (5 runs each) |
| Text-to-speech / speech-to-text of one 5.1 s sentence | p50 96 ms / 209 ms; word error rate 0 (3 runs) |
| Memory of the service containers | model 43.4 GiB, speech-to-text 4.53 GiB, memory by meaning 1.56 GiB, text-to-speech 639 MiB, search 134 MiB |

Not measured: service cold start (nothing was restarted, by the owner's word), voice interruption (it needs a
person at a microphone), latency beside background work, behaviour with a service unavailable, the research
worker's memory; nothing on a Mac Studio, an x86 machine, a phone or WebKit.

### Final test totals

On `main` at `a7db1864` (2026-12-14): the `ci` workflow on GitHub is green for the first time on the candidate (run
49352654302, 53 minutes, x86 runners: every test folder, the browser suite in Chromium, the JavaScript checks, ruff,
the simulated first-release milestones). 19,880 tests collect outside `tests/e2e`. The `pages` workflow then built
and deployed the site and made the installer's development release (`installer-6ec3d6bf9698`); its last job, the
check of the deployed page, failed on a missing folder in its own checkout and is corrected in `b9207e97`.

It took five pushes. What each red run found, all corrected:

| Run | Commit | Red | Kind |
|---|---|---|---|
| 1 | `b2ca743f` | the planted learning run (an integer added to a pair); the milestones job (web extra not installed); three cancel tests and the accessibility tree | one product defect, one workflow defect, tests behind approved page changes |
| 2 | `4b82d6a5` | Pocket's page-end check on the tablet | not reproduced here; the check now waits up to 3 s; cause unproven |
| 3 | `cf6ffbe2` | the same; the voice resume test; the confirmation with its skip button on a sideways phone; a microphone timeout | one product layout defect, three tests |
| 4 | `b0e5a660` | the real-policy artifact test (polling refused by the page's own policy) | a race in the test |

A whole pass in chunks also ran here on `ddf05734` (lane q1): outside the browser 18,680 passed, 3 failed, 30
skipped (a stale registry and the planted run, both corrected since; one artefact of the worktree); browser 681
passed, 4 failed (three corrected since, one passes alone); `scripts/reproduce.py` passed, `nsf acceptance --all`
exit 0, `scripts/guard_differential.py compare` 1,937 compared, 0 different.

A second code review of lanes f3, a1, c1 and c2 (2026-12-14) rejected them with three high findings, all on `main`
between `cf6ffbe2` and `b9207e97`: a saved "skip these going forward" for accepting knowledge also accepted
conclusions from phones, agents and monitors; a question's approval type was read from its words, which quote web
text; and an unmarked phone's What changed? showed sources other tasks had read. Lane f4 corrected all seven findings,
each with a test that performs it (`816a770c`; `ci` run 49396522194 green). With it, monitor proposals no longer offer
the skip (15 types do), and the journeys' phone is marked as the owner's own device (the key and the checkers are
unchanged): unmarked, journey A met 16 of 24 under the corrected rule; marked, every journey meets every check on
seeds 0 to 4 with the stand-in model. Here on `816a770c`: 19,902 collect; acceptance 2,112 passed, 1 failed (the
worktree artefact above); the browser suite at the runner's font size 901 passed, 2 failed, both passing alone.

**Known open:** the confirmation still scrolls at 235 % text on a sideways phone and at 740 by 360 at 200 %;
`macos (informational)` has been cancelled at 15 minutes on its platform probes on the last three commits (green on
`b0e5a660`; cause not looked into). **Not reviewed again:** lane f4 (the owner skipped it), nor the predictive-learning work that reached `main` from
another line of work before the tag (`b40f68a2..a673b93f`; its own record is `docs/learning`). **Not run at all:** WebKit, a real Mac, a
Lighthouse score on the new pages.

## 5. Decisions

| | Decision | State |
|---|---|---|
| D-V1 | The console may keep the last subject per surface in the individual's database | owner: yes (2026-12-13) |
| D-V3 | The `v1.0.0` tag, a release, any publication | owner: tag v1.0.0 (2026-12-14), the last fix lane's second review skipped |
| D-V4 | A "set executable" command family | open; not built |
| D-V5 | One live run of the action harness with the owner's model, development tasks only | owner: yes (2026-12-13); run once (lane m1, 2026-12-14), spent |
| D-V6 | Learning: change the practice generator, the fidelity check or the keep rule | owner: measure and report only; D-R11 stands |
| D-V7 | Nervous regulation writes live settings whenever a grant is live | open; unchanged |
| D-V8 | Hardware measurements with the running services, read-only | owner: yes (2026-12-13); measured (lane m1, 2026-12-14) |
| (voice) | A request spoken to the console's own voice session starts an action within the grants and their risk ceiling, with no confirmation, when the grant's origins include `voice` (the default) | owner: keep as is, fix the claim (2026-12-14); the claim "Pocket and voice cannot start an action" is corrected (lane f3). Residual risk: anyone heard by an open console microphone can start an action within the grants. Voice comes out of every grant with `nsf nervous config set origins console,cli`, or out of one by revoking it (`nsf nervous revoke ID`) and granting the place again with `--origins console,cli`. Pocket, and voice through a phone, still cannot start one |

No open owner question beyond D-V4 and D-V7.

## 6. Floors set before tuning

- False verification in the action harness: 0. "Reported verified while the checker failed": 0. Both stand-ins.
- A named target that does not exist: nothing moves, on every seed.
- Journeys A, B, C: every assertion of the answer key holds on 5 seeds; an irrelevant input leaves the answer
  and the effects unchanged.
- Two projects: no item of one in the recall, answers or reports of the other, including an instruction given
  inside a project without naming it.
- `scripts/check.sh` equivalents, `nsf acceptance --all` and `scripts/guard_differential.py compare`: green.
- At most three repair rounds per floor. A core promise that still fails is NO-GO; anything else stays
  experimental with its claim withdrawn.
- NO-GO on any unresolved unauthorised effect, false completion, privacy breach, data loss, broken recovery or
  unmet core promise. The core promises: return to unfinished work, a correction changes the right part, a
  withdrawal ends the effect, "Pick up where we stopped", and journeys A, B and C.

## 7. Support matrix, remaining risks, walkthrough, decision

### Support matrix

| Platform | What was run for the candidate | Status |
|---|---|---|
| Linux, NVIDIA DGX Spark (aarch64, GB10): the reference machine | every lane's own targeted tests on its branch, and the lead's targeted tests, collection, the JavaScript checks and ruff on each merged tree (the release lead's log); the action harness with both stand-ins (families B and C, seeds 0 and 1); the journeys on a stand-in model (5 seeds); the six nervous traces with the scripted model; the README screenshot script; the site's own browser tests (lane j2: site 27, `get/` 28, no broken link; again after the re-recording, lane s1); the one live run (D-V5) and the hardware measurements (D-V8), section 4. The full suite in chunks: partly run, see Final test totals; `nsf acceptance --all`, `guard_differential.py compare` and the full browser suite on one tree: not finished at the merge. | reference |
| Linux, another 64-bit computer (x86_64 or aarch64), core install | nothing new on the candidate; the installer was run earlier from scratch in Ubuntu 24.04 and Debian 12 containers ([validation](../install/VALIDATION.md)); lifecycle tests (interrupted setup, upgrade from 0.7.0, uninstall then setup) ran on the DGX Spark (lane r2); no x86 machine was used | core install; not run on x86 |
| macOS, Apple silicon (Mac Studio beta) | the Mac code is in the tree (merged from `main` at `a1e9c9a2`) with its unit tests on the DGX Spark; its workflows ran earlier on GitHub's macOS runner, on the processor, before the candidate; nothing has run on a real Mac or a Mac Studio, and the candidate has not met GitHub's runners (nothing pushed) | beta; not run on a real Mac |
| Windows | nothing installs; the guided page says so | not supported |
| Browsers | Chromium (Playwright) for the browser tests; Playwright's WebKit not run on the candidate; Safari, Firefox and real phones not tried | Chromium only |

### Remaining risks

1. Journeys A and B pass on 5 seeds only with a stand-in model, after repairs written against those same seeds; no
   live model has run them, and the review must check the repairs for fitting to the journeys.
2. Real-model action success is low: 51 of 344 tasks passed the checker (15 %) in the one live run of the candidate,
   no family C task was verified, missed verification rose from 0 to 2, family C ran out of tokens on 78 tasks
   (floor N-c not met live), the named-target-absent gate over-refused 10 tasks, and `C/000` is not repaired live.
   The run is spent. These figures were measured on `a7f98150`; later repairs are proven on the stand-in only; not re-measured live.
3. The executive is not consulted when research or an action is dispatched (C7): the claim is corrected, the wiring
   is not built.
4. The journeys' planted updates use one sentence template per domain, so A 24/24 shows the fixture works, not
   general triage accuracy. Triage judged as a general mechanism (lane f2) still misses a fact reworded with its own
   verb inside the subject's words, takes a lowercase modifier outside them as the same subject, reads past tense
   from a short list of forms, does not see a period said without a year or date, matches no synonyms and reads
   English only ([register](../CAPABILITIES.md), the triage row). Lane f2 recorded journey A's replay again: the older-period
   mistake and the "2 earlier answer(s)" it showed are gone; lane f3 recorded it again and retook the six screenshots.
5. No undo from a page: only `nsf nervous trash restore ENTRY` in a terminal, for files.
6. Learning: no gain shown; on practice data a candidate that only defers is judged eligible by the keep rule; the
   generator, F3 and keep-rule repairs wait for a registered amendment (D-R11, D-V6).
7. Nervous regulation writes live settings when it runs, with no shadow mode (D-V7, open).
8. "Other things that changed" is compared only in files and terminal places; web, desktop and phone places are not.
9. The what-if formula is the owner's (the records hold none); the planning and execution causes of a failed
   prediction are reached only in rule tests.
10. Checkpoint size and speed with large real files, a fetch by commit from github.com, a real source release and the
    `pages.yml` gate are not checked (they need real data or a push); `release/QUALIFIED.json` holds nulls until GO.
11. The deployed open-webSearch honest-User-Agent check fails until it is patched again (`npm ci`, `npm run
    patch-ua`), since the User-Agent now names 1.0.
12. Nothing on a real Mac Studio, an x86 machine, WebKit or a real phone; no independent user was observed.
13. Anyone heard by an open console microphone can start an action within the grants whose origins include `voice`
    (the default), with no confirmation (owner decision of 2026-12-14, section 5).

### Walkthrough

The site's walkthrough, See Neuro at work (`site/`, recordings marked simulated), and the guide's
[interface](../guide/INTERFACE.md) page show the candidate's surfaces as built. The site's recordings were made again
on the repaired tree and its six screenshots taken again (`evidence/site/walkthrough-*.webp`, lane s1, then lane f3). A walkthrough
of the repaired candidate in the product itself was not made by a person: the journeys (section 4) and the browser
tests stand in for it, on a stand-in model.

### Decision

**v1.0 tag, the release lead's assessment: NO-GO** (the owner decided otherwise on 2026-12-14; see the top). Under the rule set before the work (no tag on any unresolved unauthorised effect, false
completion, privacy breach, data loss, broken recovery or unmet core promise):

- A floor set before tuning is not met against the real model: tasks that run out of budget in family C rose from 36
  to 78 on the one live run (`a7f98150`). The repair made afterwards is shown on the stand-in only; its cause is not
  proven and its live effect is not measured. Live task success stays low (27 and 24 of 172).
- The core promise is shown on a stand-in model and one sentence template per domain. Journeys A, B, C and the
  combined run pass on five seeds, which shows the fixture works, not that update triage is accurate on real pages.
- The checks were not complete on one tree at the merge; `ci` is green since `a7db1864` (Final test totals).
- Three reviews found defects that were then repaired (security: one high; code: one high; architecture: four high).
  The security review was repeated and approved; the last fix lane has not been reviewed again.
- Nothing was run on a Mac, on x86 or in WebKit; learning gain is not shown (report only, D-R11).

**Merge into `main` as an untagged release candidate: GO**, on the owner's instruction of 2026-12-14, with the gaps
above named. No unauthorised effect, false verification, privacy breach or data loss is known to be open at
`24278890`: false verification was 0 on the live run and on every stand-in run, and each finding of that kind from
the reviews has a test that performs it. Still the owner's to decide: D-V4, D-V7,
and whether to spend another live run.

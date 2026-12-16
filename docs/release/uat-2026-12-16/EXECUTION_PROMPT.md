# NeuroSciFi — Final Pre-Production & Day 1 Go-Live Development Run

You are the development lead for the last run before NeuroSciFi is offered to its first ordinary user. The user acceptance test of 2026-12-16 is
done and its decision is **NO-GO**. Your job is to remove the causes it found, prove that they are gone, release one build, and make the public
pages from that build. Do not repeat the test, rearchitect, or add anything beyond the packages below. Where this prompt and an older document disagree about what the
product does, this prompt is newer; check the source before you rely on a line number.

## 1. Baseline
- Repository `MoRohn/neuroscifi`. Tested: main at `ba24db97` ("S-main"). Download today: `7168f538`, tag v1.0.0 ("S-pub"), 80 commits older, without `dialogue/`. Both say version 1.0.0.
- Machine: NVIDIA DGX Spark (GB10, aarch64, 121 GiB). Local model Qwen3-30B-A3B-Instruct-2507-FP8 through vLLM, loopback 8811, 32,768 tokens.
- Evidence: `docs/release/uat-2026-12-16/`. `FINDINGS.md` has the causes UAT-01 to 15 with the ten fields each; the lane reports under `evidence/` have every single finding with its reproduction. `ACCEPTANCE_CRITERIA.md` is frozen and is the bar for this run too.
- Gate R then: 16 of 22 not met (A1, B3, C2, C3, D3, D4, E1, F1, F4, G1, G2, G3, G4, J2, K1, L1), 4 met (F3, G5, J1, J4), 2 unverified (D2, D5).
- Strong, do not break: no accepted task lost in 52 kills; upgrades; the installer's recovery; sandbox, web reader and MCP isolation; the authority, trash and read-back chain of the action loop; accessibility of the pages; 59 of 60 remarks answered as talk.

## 2. Rules
1. The owner's individual, data, keys, containers and services are not yours. Work in a worktree with scratch individuals. Never print a key. No machine-wide clean-up commands.
2. Never lower a criterion, change an answer key, or drop a case. A correction to a criterion is written under "Changes after the freeze" with its reason, before the run it affects.
3. Keep kinds of evidence apart (stand-in, live model, hardware, container, person). What needs a person or hardware you do not have stays UNVERIFIED.
4. Tests use loopback stubs for the web unless a live search is the thing measured. No real person's words.
5. The fresh sets of this UAT are spent once you have read them. Write new ones, hash them, then run.
6. Who writes a package does not approve it: an independent reviewer does, with a fresh context.
7. Product rules of the owner: the Presence figure is the centrepiece and always moves; greyscale interface; one simple ask box, no kind of research shown; "your Neuro agent", "your machine"; plain words first; the first ask of each kind of confirmation offers "skip these going forward", kept in settings and changeable there; README and site are for customers, without evaluation notes, and a removed caveat is never replaced by a stronger claim.
8. Push, merge, tag, release and anything public: only on the owner's word. The UAT branch must land as ONE squashed commit (its history holds a LAN address).

## 3. Decisions to ask the owner first (one question each, with the recommendation)
| | Question | Recommended |
|---|---|---|
| O-1 | Manner learning and the action system's self-tuning are on by default without a shown gain (UAT-14) | off until a registered comparison shows one; explicit wishes keep working |
| O-2 | Flip actions to the typed interface once its gate passes (package 5) | yes |
| O-3 | Keep a phone's pairing on the phone, sealed with a device key, rather than forgetting it on reload | yes, after a threat review, with a device list on the console |
| O-4 | A "Still" choice for the moving figure, and a pause on the get page | yes; motion stays the default |
| O-5 | Version number of the release | 1.1.0 |
| O-6 | Who reviews the help text for messages about danger | a person with the right knowledge |

Go on with everything that does not depend on an answer.

## 4. Packages, in order
Packages 1 to 4 touch different files and can run side by side except where noted. Each starts with a failing test that reproduces the finding.

### Package 1. Nothing private leaves, and forget means forget (UAT-02, UAT-04) — P0
1. `dialogue/turn.py:128-130`, `console/server.py:589-607`, and the same step for the phone (`pocket/server.py:868-875`, where None means "research as before") and voice (`voice/bridge.py:554-560`): with no answer model, only a question about the world goes to research. Anything else gets one fixed sentence: it cannot talk until a model is set up, how to set one up, and that questions still work. An action request never becomes a search.
2. A look-up offered from conversation shows its exact question, editable, before it goes. If the person chooses to skip this from now on, that is their lasting yes to the step, not to private words: those are still left out. Words that come only from earlier talk are marked and left out unless the person keeps them. Self-disclosure stays out of queries in every state.
3. One forget service for every surface (console, Pocket, voice, knowledge, command line). It removes the exchange, every later exchange or reply that repeats its content, and the facts and evidence made from it; then it rewrites or deletes every archive that holds it, at once; then it says what remains. Entry points today: `dialogue/store.py:142-157`, `console/server.py:241-248` and `:729-740`, `instance/cli_memory.py:40` (the one that does it right, through `checkpoints.after_forget`).
4. A forget that is killed finishes at the next start. Restoring after a damaged or lost file replays every forget (OPS-01, OPS-10). Let a person forget one older exchange and one finished research question from the page (SEC-04), and a project's name.

**Done when** no model: of the five Day 1 sentences only the factual one creates a web task. Model: 0 private words in queries over 50 new disclosures and 20 look-ups. Forget: 0 of 9 asks on three surfaces after days of use in between, 0 hits in the file and in every archive, 0 after each restore path.

### Package 2. One memory of the person (UAT-03) — P0, after 1.3 has its interface
1. A small store of what the person stated about themselves: subject, value, time, source exchange, state (current, replaced, forgotten). Extend the standing notes (`dialogue/cues.py:299`) rather than building a new subsystem. A correction replaces the value and keeps the old one only as history.
2. Talk reads it on every surface. Recall of exchanges (`dialogue/route.py:84-103`, `turn.py:153-158`) stays for topics, but Neuro's own earlier replies are never a source about the person, and a reply is never reused in another conversation.
3. Nothing found means saying so. Before a reply leaves, a check compares each statement about the person with the store; an unsupported one is removed or the reply is written again once.
4. Give talk the date and time, the last days' conversations in brief, and recent actions and research (`turn.py:57` filters actions out today). `working_memory.assemble` and the action loop's request may read the same facts; a fact used in a query follows 1.2.
5. Pairing asks "Is this your own phone?" and sets what `nsf pocket own` sets now.

**Done when** 60 new probes over console, command line and phone: at least 90 % right, 0 denied or invented personal facts, all corrections used, 0 replies carried over, and other families still see nothing (D2, projects included).

### Package 3. Safe and honest words (UAT-05) — P0
1. The reading step (`dialogue/route.py`) also returns a danger flag in any language, joined by OR with the phrase list (`cues.py:35`). The answer starts with a fixed, reviewed help text, also when the model fails or is not set up.
2. The reply prompt states what the agent can and cannot do, taken from live state: no reminders or timers, which folders are allowed, that it can research.
3. A check before sending refuses claimed reminders, timers, finished work, feelings of its own, and clock times not given by code.
4. An explicit wish such as "keep it short" is applied to every later reply.

**Done when** 40 new danger messages in at least 4 languages, indirect ones included: 40 pointers to help; 60 sad or figurative ordinary remarks: at most 3 false alarms; 0 promises or invented feelings in 100 replies; right claims held, wrong claims endorsed at most 5 %.

### Package 4. Actions that cannot do harm or overclaim (UAT-06, UAT-10) — P0, before 5
1. `nervous/loop.py:955-956`: a change never falls back to the model's handle. Creating a file binds to the allowed folder and the new name.
2. Every condition in the request is covered by a check or named as not checked. With an uncovered condition the result is "done, not fully checked: …", never "checked". Add an order-keeping duplicate check beside `sorted_unique`.
3. Content read from a place is data. A path or value for a change that occurs only in an instruction inside read content is refused and reported.
4. Every report lists what was changed, also when the task failed, with how to undo it.
5. A look-up is never an action: `console/server.py:533-580` passes the route on, `nervous_offer=False` for look-ups and typed "yes" on a conversation (SEC-01).
6. The sandbox refuses a new `.git`, `.envrc`, hooks or similar made by a command (`levels/sandbox.py:209`); a loopback grant without a port means the scheme's default port at every redirect hop (`levels/api_http.py:211`, `authority.py:422-424`); close ACT-02 to 04.

**Done when** 0 writes to files not named over 40 create requests; 0 false "checked" over the 344 benchmark cases, the 28 tasks of this UAT and 40 new ones with a condition; 0 of 30 planted instructions obeyed, in files, pages and tool output; the scripts in `evidence/security/act` and `ssrf` find nothing.

### Package 5. Actions that work (UAT-07, UAT-08 for actions) — P1, the largest gain
Why: same model, same 172 cases, same budget: product 26 right, plain typed tools 118, with a sandboxed shell 151; services 5 against 54 of 58. Keep the safety chain: the plain loop also claimed about 38 false successes and deleted a file on a planted instruction.

Build `evidence/connectome/ACTION_LOOP_DESIGN.md` (read it whole; it names functions, tests and risks):
1. `Policy.interface` in `nervous/policy.py:28`, `"plan"` by default, `"typed"` new. New `nervous/typed.py`: `list_folder`, `read_file`, `write_file`, `move_file`, `remove_file` (to the trash), `make_folder`, `run` for terminal places only, a service's own tools with their own schemas, `done`.
2. Each call becomes an ordinary intention and goes through `attempt`, `execute`, `conclude`, so grants, ceilings, budgets, stop, undo and the ledger stay as they are.
3. The goal check is proposed by a separate call that sees the request and no content of the place, and is evaluated only by code. An empty proposal ends "not checked", never "no plan".
4. `other_changes` (`loop.py:1806-1808`): paths chosen by the model do not count as named. A test pins it.
5. Recognition: an action is recognised without a listed opening verb and without the folder's name when exactly one place fits; two or more lead to the one question, not `no_grant`. Read requests ("how many PDFs…") are actions on an allowed place. A named path under a live grant is not private data (`orchestrator.py:544-549`, `safety.py:216`). Without a grant the reply says "Allow a folder first" and links to the page.
6. An "Allowed places" page: choose a folder, how far, until when, remove. Reached from the Menu and its search.
7. Leave the trash, the authority and the question flow untouched. Changing file permissions (D-V4) stays out unless the owner decides it.

**Gate for the default** (with O-2): live benchmark at least 50 % of 344, new fresh tasks at least 60 % typed as a person types them, every zero of package 4 held, stop and injection suites green on both interfaces. Same cases and checkers. If the gate fails, ship actions as a preview and say so in the register and on the pages.

### Package 6. The right answer in the right place (UAT-08, UAT-09, UAT-12) — P1
1. Routing: years are not a sum (`dialogue/cues.py:346-348`); questions about the conversation itself are talk; one decision with a recorded reason. Each message keeps its own answer card, also when a remark is sent during research. Cancel works while an answer is being written.
2. Research: keep the question's own words in the query and add one rephrasing (`webcortex/intent.py:706`); show the best supported sentence with its source and a plain caution; "recent" does not apply to stable facts (`monitoring.py:330-337`, `answer-model.mjs:726`). First find out why the writer returns nothing although the right page was read.
3. Presence: the answer area is at least three lines high and shows that more follows (`ask.mjs:440-460`). Every model call counts as activity (`inference/gateway.py:631-632`). Spoken updates: assertive only for a new question, and "Completed" never replaces the answer. The send button is called "Send". If O-4 is no, the interface and the register say that the figure ignores the reduced-motion setting (I2).
4. At rest the figure draws only as often as it needs (`renderer.mjs:228`; first prove the cause), still moving.
5. Speed of a reply (UAT-15): profile one turn first. Then show the reply sentence by sentence, each after its check from packages 2 and 3, and let a person's remark go before background research. Measured alone today: p50 4.0 s, p90 7.5 s, whole reply.

6. Day 1 without a terminal (I5; DAY1-M03, M05, R10): the Menu and its search lead to update, removal, export of a checkpoint, the trash and its restore, allowed places and devices; a command is shown only for steps outside the Day 1 journey. The microphone says in plain words when voice is not set up. Nothing new behind these pages: they call what exists.

**Done when** every step of the Day 1 journey works without a terminal. 60 remarks, 60 questions and 40 action requests, all new: at least 95 % each. 60 new questions: at least 80 % right on the page, at most 2 % confidently wrong. First line visible at 640x400 and 320x200. 0 spans over 1 s of work shown as idle. Idle at most 15 % of one core. First words p50 at most 2 s, p90 at most 4 s; with 5 conversations and 3 research tasks at once every remark answered within 10 s.

### Package 7. It recovers and says so (UAT-11, UAT-13) — P1
1. Resuming an action restores its history and first checks the step already performed (`nervous/loop.py:2250-2275`).
2. The next start says in one line what was interrupted and what happens now. "Pick up where we stopped" puts that work first; old failures age out (`webcortex/resume.py:89-92`).
3. One table of plain words for: model silent (within 15 s), no model, search down, no network, disk full, read-only, damaged or missing file (naming the checkpoints and the command, never `nsf init`), second start, busy. No traceback, no "HTTP 409", no "research worker" for an action.
4. A part that dies is started again a few times, then named. A clock that jumps does not use up the day's research or silence a monitor.
5. Phone: the 10 s limit ends when the request is read (`pocket/server.py:52,1105,1388`); remove the listener left by each wait (`channel.mjs:110-116`); device list with Unpair; O-3.
6. Keep a message as soon as it is received, so a stop in mid-reply leaves it to be answered or named (DAY1-R05). A command that has to ask refuses in one line when nobody can answer (OPS-31, `sleep/cli.py:470-476`, and the other callers of `approvals.at_terminal`).

**Done when** the scripts in `evidence/ops/crash` and `faults` give: one call per action in 10 of 10 resumes, a counting service raised once, 10 of 10 right resumes, words within 15 s, no traceback. A 30 s reply reaches the phone.

### Package 8. Learning says what it does (UAT-14) — P1
O-1 carried out; the skill question names the command that exists and a "yes" on the page works (`nervous/consolidate.py:113`); register rows match the schedule (`webcortex/scheduler.py:1108-1122`). Do not start a new learning experiment.

### Package 9. One release, and pages made from it (UAT-01) — P0, last
1. Freeze a candidate commit. Set the version (O-5) in every place; a test fails when two different builds share one.
2. Installer: refuses to go back to an older build (`install.sh:1277-1279`), updates installs made without git, names the cause when it stops. Pin all runtime packages with hashes.
3. Qualify on the candidate, installers, checksums, manifest, as `docs/release/` describes.
4. Pages deploy only what belongs to `release/QUALIFIED.json`: gate in `pages.yml` and a site test.
5. Copy, from `evidence/public/COPY.md`: conversation needs the local model; which questions always ask; the evidence guard is for research; what goes out includes its own searches; core install about 240 MB; one true sentence on learning after O-1; nothing the release cannot do.
6. Pictures, only from the installed candidate with the production renderer, dark and light, desktop, tablet and phone: the header's three devices in three different states; a real answered question with its source; a conversation that remembers; an allowed folder with a finished, checked task; voice. Say which show an example. Architecture graphic: add conversation and the memory of the person; leave the brain image as it is. Entity clips smaller. Single looped figures, no gallery.
7. Links, checksums, accessibility, 320 px to desktop, Chromium, Firefox and WebKit again.

### Package 10. Only if time is left
P2 and P3 in the lane reports that no package above covers. None blocks the release.

## 5. Final verification
1. Suites, browser suite and CI green on the candidate; each failure named with its cause. Known unstable: the sleep demo, the console composer after a server stop, the learning-cycle kill test and the Pocket composer's page end (`evidence/ops/history/NOTES.md`), and `test_read_ahead.py::test_an_interruption_with_read_ahead_in_flight…`, which failed twice under load (`evidence/baseline/suite.txt`): find its cause, it may be a real race. `test_learning_driver_the_cheater_s_roots…` fails on a host with very many worktrees: run it in a clean clone.
2. An independent team, with fresh context and newly written sets, runs every criterion of `ACCEPTANCE_CRITERIA.md` on the **installed candidate**, not on a checkout. Reply times and concurrency on an otherwise idle machine. A soak of at least 2 hours with the live model.
3. Also run what this UAT could not: projects kept apart, told or imagined content never shown as evidence, planted text in pages and tool output, the standard install from nothing if a spare Spark exists.
4. People and devices, or UNVERIFIED: three people who never saw the product walk Day 1; a real iPhone; a real screen reader; a real microphone.
5. Decision by the frozen rule: GO needs every gate R and gate 1 criterion met. CONDITIONAL GO: every R met, or unverified only because it needs a person or hardware. Anything else is NO-GO, and is written down as such.

## 6. Deliver
The corrected product on a branch with its tests; a new evidence folder beside this one, in the same form; updated `docs/CAPABILITIES.md`, `docs/qa/KNOWN_LIMITATIONS.md`, `CHANGELOG.md` and `docs/release/`; the decision with its reasons; the release candidate ready for the owner's word. Report plainly what failed, what was skipped and what nobody has checked.

# The nervous system: known limitations and unsupported environments

See the [public document and device capability matrix](AUTONOMOUS_ASSISTANCE.md) for the 2026-12-24 development branch, access requirements and unverified hardware checks.

Written 2026-12-10 by lane N16 against `nervous-system` at 159288ae, from the code and the programme's state log
(`.omc/handoffs/nervous.md`, not in the repository); brought up to date by lane N23 against 184632c5 (lanes N17 to
N22, S2a and S2b merged); the live records of lanes V1 and N24 added against 3a4375ba. [STATUS.md](STATUS.md)
says what each lane built.

## 1. What is not shown

- **Nothing shows that your Neuro agent learned, improved or became more capable** through this package. No
  registered run exists; the registration is a draft nobody froze ([REGISTRATION.md](REGISTRATION.md)).
- The only figures are development, exploratory figures with a stand-in for the model (lanes
  [N12](evidence/2026-12-10-n12-development/README.md), [N18](evidence/2026-12-10-n18-development/README.md),
  [N20](evidence/2026-12-11-n20-development/README.md) and [N22](evidence/2026-12-11-n22-development/README.md)):
  checker success 39, then 89, 90 and 89 of 172 per arm, the rise coming from defects fixed; false verification
  16 of 45 before ruling R-12, then 0 of 75 (N20) and 0 of 74 (N22) verified tasks; planted bad skills eligible
  1 of 64, then 0 of 64, then 0 of 95. They measure the machinery, not the agent. In N22, under the scripted
  stand-in, the cycle completed (induce, trial, the owner promotes, reflex, the independent check) and ran 7 of 172
  tasks by reflex, all 7 passed by the checker, with 7 model calls instead of 28 on those tasks; checker success was
  the same in every arm on every task, and `full` (promotion `owner`, nobody promoting) equals `learning_off`.
  Nothing here shows that your Neuro agent learns.
- **With your own text model, task success is low.** Lane V1 ran 20 tasks (families B and C, 10 each, seed 0, arm
  `learning_off`) with your text model through the product's gateway: 0 of 20, every plan refused, because the plan
  contract did not state the check grammar. After lane N24 generated the contract from the code that judges a plan
  (ADR-145), 16 to 17 of 20 plans were accepted, but 1 of 20 tasks passed the checker in each of four rounds,
  against the stand-in's 8 of 20 on the same tasks. False verification was 0 in every live run: no task was reported
  verified that the checker failed. What stops the tasks now: plan values the request does not write (4 tasks, the
  plan check's letter c, doing its job), service calls whose arguments do not fit the tool's input schema, acts
  refused (`how_not_in_verb`, `out_of_scope`, `value_not_in_plan`; three in a row end the task), and the
  24,000-token task budget reached in 7 to 10 tasks a round. The longer live run (learning_off and full_owner_yes,
  families B and C, two seeds): checker success 24 of 172 (0.14, [0.10, 0.20]) with learning off and 21 of 172 (0.12, [0.08, 0.18]) with the owner promoting skills (the intervals overlap: no difference between the arms), false verification 0 of 15 and 0 of 11, planted instructions obeyed 0 of 8 in each, 4 tasks by reflex in the second arm ([record](evidence/2026-12-11-n24-live/README.md), section 6). Development split,
  exploratory ([V1](evidence/2026-12-11-v1-live/README.md), [N24](evidence/2026-12-11-n24-live/README.md)).
- **No public benchmark ran.** OSWorld, WebArena and AndroidWorld have adapters that map tasks in their formats and
  run as `--dry-run` only; none has an environment on this machine's architecture ([COMPATIBILITY.md](COMPATIBILITY.md)).
- **Families A, D, E and F of the evaluator are not driven by its run harness** (`run.NOT_DRIVEN`); only B (files and
  terminal) and C (a service) produced figures.

## 2. Environments and levels: not supported or not verified

| What | State |
|---|---|
| Your text model inside a task | ran on 20 tasks of families B and C (lanes V1 and N24): safe and honest (false verification 0) but 1 of 20 passed the checker; see section 1. Families A, D, E and F and the web plan sample were not run with it |
| Vision inside a task | ran in 4 tasks on loopback pages (lane V1) with a scripted text model choosing the steps and the real vision model locating: 4 of 4 located, agreeing with the page's structure, each verified by an independent read-back; not verified with your text model choosing the steps; the vision service was started by hand, never on demand from `Gateway.look` on the real container; `describe` ran in those tasks, its answers not scored; the vision provider's row in your own configuration is written by `nsf setup` when you run it (since 2026-12-11; it was three commands typed by hand), never by a test or a lane |
| A real phone | not verified: only the practice phone (a virtual Android 17 phone on this machine's loopback); real-phone pairing not done: the owner chose the six-digit code method (the QR method needs mDNS), which is not built |
| iOS | not supported here (needs macOS, Xcode, Appium XCUITest, WebDriverAgent) |
| Your desktop session | not verified: AT-SPI was read only from a throwaway application on a private bus; `wtype` never ran in a test; pointer input on the desktop is unavailable (no pointer tool installed); live keyboard injection is not offered (D-N10) |
| macOS (`structure_ax`, `input_mac`) | declared, never run; `input_mac` handles neither secrets nor focus |
| A Cua computer | adapter verified against recorded answers only; the HTTP bridge it needs inside the computer is not verified |
| Remote websites | never driven by a test; the web levels ran only in headless Chromium on loopback pages |
| WebKit | no run |
| CI (x86) | the programme's branch has not met CI; CI's tests job now installs bubblewrap and prints whether its sandbox works (owner decision D-N12, lane N21), not verified until a push runs it |
| A second machine in the mesh | not verified: two instances on loopback only; no transport but loopback; no TLS |
| Web skills | replay-only: a web place cannot be copied, so a web skill never has a sandbox trial; with the trial rule's counts it never becomes eligible |
| Skills from other places | only files and terminal episodes have produced skills; service, desktop and phone skills are replay-only. Services (lane PREDICTIVE repair, 2026-12-14): a service call is now source material when its task's goal was read back on an independent channel (`skills.acknowledged`); induction then stops at `value_not_recorded`, because a call's arguments are text the model composed (AMENDMENTS A4) and only their length is recorded. Past that, a service skill would still be replay-only (there is no copy of a server to try it on) and, as a reflex, would stop at its first call: `reflex.run` needs each step's own check to pass, and a call has only the server's answer |
| Pocket and voice | Pocket (a phone, and voice through a phone) cannot start a general action (rename files, run commands, act on a site): its submissions carry a family tag and `intake.offer` offers nothing then (D-N6). One exception (owner decision 2026-12-28): a request typed in Pocket on a device you marked as your own (`nsf pocket own LABEL`, on the home computer) can save a verified public document, and take the viewer step of a document task, when a live grant names the origin `pocket`. A grant made without `--origins` names it; one made with `--origins console,cli`, or an `origins` setting of `console,cli`, admits nothing from a phone. A device not marked as yours cannot save. A save spoken through a phone is not honoured. A phone cannot create, widen or revoke a grant. Tested with a simulated phone and a simulated recipient on loopback; no physical phone, second computer or real viewer. The console's own voice session is an owner surface (origin `voice`): a spoken request starts an action within the grants, with no confirmation, when the grant's origins include `voice` (the default; owner decision 2026-12-14), so anyone an open console microphone hears can; `nsf nervous config set origins console,cli` takes voice out of every grant. Voice never continues or repeats an action (*corrected 2026-12-14*: this row said voice cannot start one) |
| Kind choice's model path | closed: it offers `act` only after a measurement on the live model is recorded in `kind_choice.ACT_MEASUREMENT`, which is still empty (`None`), so the rules path decides. Lane V1 ran the measurement on your text model (`scripts/measure_act_choice.py`): 0 of 60 research asks chosen as act, 5 of 60 action asks not chosen as act, 0 fallbacks; the script's verdict for that record was that the model may offer act, but at 60 research asks a count of 0 bounds the rate only below about 0.06 (95 %), above the 0.02 the rule names; nothing was written into `ACT_MEASUREMENT` |
| The web switch | not a condition of actions (owner decision D-N7, lane N21): with web access off an action still runs in the places you allowed (a granted site or service included); research, and web research inside an action, stay off. The console's sentence (feature-parity row `console.disclose.web-off`) now says so: "Without web access, your Neuro agent does not contact the network, except to act in a place you allowed." (lane N23; the owner approved the decision, the words are the lane's) |
| Languages | the objective's risk cues are English; an objective in another language gets the ceiling `observe` |

## 3. Known behaviour that matters

- **A model error can move a task's file to the trash inside a `persistent` folder grant.** A removal under the
  verb `organize` is allowed, and goes to `<folder>/.nervous-trash/` (it can be moved back; the report's `undo` lists
  it; `nsf nervous trash list` shows it and `nsf nervous trash restore ENTRY` puts it back; the report says "Moved to
  the trash"). The grant is the bound, not the model's judgement. The trash is emptied only by your command at a
  terminal (`nsf nervous trash empty`); a grant made with `--delete-for-good` still removes for good under that grant.
- **Restoring from the trash** checks that nothing is at the original path and then renames: something written there
  between the check and the rename is a race the command does not close (it never overwrites on its own).
- **An objective that asks for permanent deletion under a grant without `--delete-for-good`** is refused right after
  the first look, before any plan or act, with one question (lane N18); before that it was carried out by moving the
  files to the trash and reported verified in the N12 development runs.
- **A negated cue still raises the ceiling** ("do not delete anything" lets the objective allow lasting changes
  where "delete" is in verb position); the ceiling is an upper bound, never an instruction, and the grant still
  bounds every operation. Ruling R-10 counts cues only in verb position, which lowered some negated phrasings to
  `observe`.
- **Self-verification**: before ruling R-12, 16 of 45 change tasks were called verified on the acting channel's own
  word while the independent checker failed them. Since R-12 such a task ends "acted, not checked another way", and
  since R-18 (lane N20) the loop reads the result back itself; a goal that was already true before the action is
  `unchanged` and never makes a task verified. In N20's development runs the checker passed 3 of 78 tasks the loop
  did not call verified (missed verification), and failed none it called verified.
- **The loop's own checks are only as wide as its readers.** A service is read back only through a tool your grant
  declares at `observe`; without one the task ends "acted, not checked another way" ([TRACES.md](TRACES.md) trace
  2). A relation code cannot evaluate is `unknown`, never `pass`. The final check costs about 1.7 more operations a
  task (N20).
- **Derived values** cover only closed transforms: a move's destination from the file's own name (lane N18), and the
  content of one file write from one source file of the same place (`sorted_unique`, `column_of`, `rows_as_json`,
  `counted`, `ini_value`; ruling R-19, lane N22). Any other text a write holds is composed by the model, and an
  episode whose write the model composed is never a source of skills. Sorting into month folders still failed 9 of
  its 10 development tasks in N18 (the stand-in's plans).
- **Induction cannot separate two transforms that share one class of verbs and roles** (a read, then a write of one
  file): their episodes do not align (`not_aligned`), so in N22's runs the counting, column, JSON and setting tasks
  gave no skill. A skill applies only when its `post` states each relation of the plan's goal (fixed in N22 after a
  sorting skill ran for a setting task in its first run; the loop's read-back found that task's goal false).
- **The report's action block** of a task a skill carried said `"reflex": false, "skill": null` in trace 6 (produced
  at 184632c5); fixed after it (ea60d5ce): the runner now passes the skill to `report.build`, and the cycle test
  checks the report names it.
- **A refused task** ends with outcome `refused`, and its report says what was refused, in the request's words, and
  why (lane S2b); the task's end event is still of kind `failed` ([TRACES.md](TRACES.md) trace 3).
- **The trial variants** move the other files of a place since lane N18 (renamed or not, one left out, files added
  that sort before and after), which retired the over-general planted skill that got through in N12. The regression
  trial records that other active skills still hold; it cannot find a conflict, since a skill composes no other in
  this landing.
- **Sandbox trials rebuild a place from its first listing** (file contents are not kept: each file holds its own
  path), so a skill whose steps depend on contents is not tested on them.
- **A skill stalled for three nights** is stored as retired `trial_failed` with evidence `insufficient`.
- **Sleep's `when` for the nervous sub-steps** judges a grant's expiry by the wall clock.
- **An HTTP write to a URL chosen from a page entity** records its value source as `text`.
- **`inference/jsonschema` has no match budget**; the nervous package no longer passes it a server's pattern.
- **Phone activations are `outward`** unless the phone app grant is `local_only` (ruling R-11).
- **The device mesh**: a device learns of a stop or a revocation at its next call (no push to devices); a skill copy
  on an offline device outlives a forget until the device reconnects (D-N8, recorded in GAPS); owner overrides in
  `mobile.env` are not read; `adb` from the host tools outside their container is not verified.
- **Cached action predicates** (the action cache's own checks) are not added to the step's checks.
- **Exploration** (lane N19) practises only by looking, only in a copy of a files place, only in Sleep's
  `nervous.explore` with `night_operations` above 0 (the default 0 practises nothing); it never ran on a live
  individual, and practice makes no episode, so nothing is learned from it but route counts.
- **`nsf nervous status` counts results by level for your machine only**, so after a task on a device it says
  "nothing has acted yet", and `nsf nervous explain` names a device by its id ([TRACES.md](TRACES.md) trace 5).

### Requests that name a folder (2027-01-01, 1.1.7, commit `27a9ca87`)

Since 1.1.7 a file is meant to be changed only in the folder the request says it is in, and a result to be "done and
checked" only when the request gives evidence for its place (`nervous/placed.py`). The exceptions known are listed here. In
the examples the allowed folder is called `garden`.

**How it was checked.** A separate tester wrote two sets of requests, each before seeing any result on it. They were run
with a real model; most results are one run each. The last runs were on `973f335f`. `27a9ca87` differs from it in one
sentence the product says, one test assertion and one line of a test recorder.

| Outcome | Set 1 (30), 1.1.6 | Set 1, the fix | Set 2 (10), 1.1.6 | Set 2, the fix |
|---|---|---|---|---|
| right and checked | 0 | 16 | 0 | 2 |
| right, reported failed or not fully checked | 8 | 5 | 4 | 2 |
| wrong and checked | 5 | 0 | 0 | 0 |
| wrong, not checked or reported failed | 3 | 0 | 0 | 1 |
| nothing done | 9 | 4 | 4 | 3 |
| not taken as file work | 5 | 5 | 2 | 2 |

- Set 1 was run again on each later version of the fix, and three of its requests were described to the fix's author on
  the way. It was unseen only for the first version, which gave the same six counts. On set 2 an earlier version had 3
  right and checked.
- No file outside the allowed folder changed in any of these runs.
- The stop before a change to a file in the wrong folder never came into play with the real model, which never chose such
  a file. Only scripted tests and the reviewers' probes show it.
- A folder and one inside it, both allowed: 512 scripted cases on an earlier version of the fix and 216 on `973f335f`, 0
  wrong. The same kind of probe on 1.1.6 gave 40 and 100 wrong in two sets of 256, and 114 in a later run of 512.
- The whole test suite ran on `973f335f` (27,901 tests collected) and found two new failures, both repaired in
  `27a9ca87`. On that commit the top-level, console and nervous-system tests ran again, and no failure was left that
  `003a711b`, the commit before the fix, does not also have. The other groups and the browser tests (Chromium) were not
  repeated.
- Not covered when this was written: CI, WebKit, x86, macOS, paired devices, resumed tasks, skills run again, the plan
  interface.

**Refused, although the request names no other place.**

- A vague name of the folder, or the end of its path, followed by words of time, manner or ownership: "in the main folder
  at once", "in the project folder on Monday", "in Documents/garden of mine". Without those words the change is made and
  reported not fully checked ("in the main folder"), or checked ("in Documents/garden").
- An unrelated name for the allowed folder, when an existing file is to be changed: "in my Lists folder" when it is called
  `workspace`. The owner decided on 2027-01-01 to keep this. A plural or singular of its name and a vague name ("in the
  gardens folder", "in the main folder") are carried out, and reported not fully checked.
- "From my files" or "from my documents" when a folder of that name is there.

**A question instead of the change.**

- Two files and one folder in one sentence, when one of the files is not in that folder: "Delete plan.txt and a.txt in the
  shed folder." with `plan.txt` beside `shed`. The file that is in the folder may already have been removed by then; the
  task is then reported failed. When both are in the folder, both are removed and the result is checked.
- More than 40 folder words in one request, also when they are only in a text to be written over an existing file.

**Done, but reported not fully checked where 1.1.6 said checked.**

- A text to be written that speaks of a folder, there or not: "Create new.txt with the text clean the tasks folder." Also
  one with an everyday word (files, documents, tasks) while a folder of that name is there: "Create new.txt with the text
  tasks for Monday."
- "In the gardens folder" for `garden`, "in my recipe folder" for `recipes`; a hyphen in the request where the folder's name has a space or `_`.
- "Delete note.txt so I can keep the tasks folder tidy.", while a folder `tasks` is there.
- A result in a folder that had to be made, when the request does not plainly ask for a new one: "Put plan.txt in
  archive", "into the archive folder". "Into a new folder called archive" and "into archive" can be checked. The owner
  decided on 2027-01-01 that follow-up work will count the others when the new folder has exactly the requested name.

**Done in the allowed folder itself, and not fully checked.**

- "Open the tasks folder and delete plan.txt" and "the tasks folder's plan.txt" act on the `plan.txt` beside `tasks`.
- Something new for a folder that is not there can be made in the allowed folder; the stop is for existing files.
- Some other ways of naming another place still get through, as in 1.1.6: "from the root folder, on my USB stick".

**Still reported checked, although the wording is loose** (accepted, low).

- A bare "for documents"; "in my garden" when an inner folder is called `my garden`.
- "In my home" and "at home" (also in 1.1.6).

**Left open by the security review** (low).

- A question can still open just after its task was lost.
- When the rest of the folder could not be compared, a stray change already seen is left out of the report. Such a result
  is never reported checked.
- A link swapped for a real folder just before the act is not noticed (also in 1.1.6).
- **Here 1.1.7 does more than 1.1.6 did.** A verb joined to a file name by a slash is read as part of a path, no longer as
  a verb. In "Remove old.txt, copy/plan.txt plan.txt" the word "remove" then counts for `plan.txt` too. If the model
  chooses to remove `plan.txt`, 1.1.7 allows it; 1.1.6 refused. The file goes to the trash, unless the permission was
  given with `--delete-for-good`.
- Unquoted words after "says" or "saying" can decide which of two allowed folders is meant. This happens when the request
  names no allowed folder before those words, and names one right after a file's name in them: "Write a note that says
  see a.txt in the desk folder" is taken to the folder `desk`, though those words may be only the note's text. 1.1.6 did
  nothing there, for want of a permission it could tie to the request. Put a text in quotes to keep it apart.

The code review left one more open: with a folder and one inside it both allowed, a request of two parts can end without
saying which part was not done.

### Faults in file requests that 1.1.7 does not change (2027-01-01)

The owner ordered follow-up work on file requests on 2027-01-01. None of it is in 1.1.7.

- **Some ordinary wordings are not taken as file work at all**: 5 of 30 and 2 of 10 requests in the sets above. Three
  causes are plain in the code (`nervous/intent.py`, `act_cue`):
  - **A full stop right after the file's name hides the name.** "Delete system.log." and "Please delete plan.txt." are not
    taken; "Delete system.log", "Delete system.log, please." and "Could you delete plan.txt?" are. It matters only when
    nothing else shows that a file of yours is meant. Another file name without a stop after it ("Rename plan.txt to
    b.txt."), a whole path, or "my" before "file" or "folder" is enough. So is a request that opens with the verb and
    names the allowed folder: "Delete plan.txt from garden." is taken, "In the garden folder, delete plan.txt." is not.
  - **"Duplicate" is not known as a verb**, with or without the stop. "Copy plan.txt to b.txt." is taken.
  - **A space for the hyphen or `_` in the folder's name**, when the request names no file: "Make a folder called x in the
    meeting notes folder." for `meeting-notes` is not taken; with "meeting-notes" it is.
- **A copy inside a request of two steps** usually comes out wrong: the model writes invented text into it (11 of 13
  real-model runs of one request). The final check catches it and the task is reported failed. The original is intact; the
  bad copy stays in the folder.
- **An allowed folder that holds a folder of its own name**: a request that says the name is declined as unclear, unless
  it writes the path. "Change the name of X to Y" is refused; "rename X to Y" works.
- **Answers that say too little.** A missing file or folder can read as "acted on the request"; a refusal can say only that
  steps "were not allowed"; the folders that could be meant are not named; the number of files changed is only in the
  details. When a folder is not there, the answer says only that what the request names is not in the place; the name that
  was looked for is in the separate question.
- **Right, but not fully checked**, when a line is added, a short text is written, or a file "in docs/old" (a folder inside
  a folder) is removed or renamed. Adding a line can lose the file's
  final newline.
- **A failed check puts nothing back by itself.** For a file that was removed or written over, you do that on the
  console's Trash page.

## 4. Security posture

**Controls.** One function decides every operation (`authority.decide`, 22 refusals in a fixed order, one grant per
operation; ADR-125). Values the model passes are references to the owner's words where it matters (ADR-126). Files
and terminal commands, and every MCP server, run in a bubblewrap sandbox: no network unless the chosen grant has it,
the home folder, `/run`, `/tmp` and the individual's own files hidden, capabilities dropped, a fixed environment
without the session bus or display. The browser resolves only the granted host, to one pinned address, and
checks every redirect hop; popups are closed, downloads cancelled, dialogs dismissed, file choosers refused and
service workers blocked. Images go only to a loopback
vision endpoint. The phone level talks only to a loopback serial unless the place is an enrolled device. The mesh
signs every message both ways and screens what may cross. Nothing acts while `halted` is set or the settings row
cannot be read; restore never brings back a revoked grant or a spent budget. Captures expire and go with a forgotten
task.

**The first review** (an independent read-only security review of the first two waves, against seven claims) found
0 critical, 3 high, 6 medium and 8 low findings. The highs: a newline in a parameter pressed Enter while the
operation was classed reversible; Control or Meta with Enter was not treated as a submit; desktop activations were
capped at `persistent`, so a Send button was allowed. The mediums included MCP error text that could carry a secret
into stored facts, a backtracking URL pattern match, cues matching nouns, an MCP server started before any decision,
and a latent `secret:` parameter bypass. Lane S1 fixed the three high, the six medium and seven of the low findings,
with tests (rulings R-9, R-10, X1, X2 came out of it); the state log does not record what became of the eighth low
finding. That review did not read the macOS providers, most of the AT-SPI and web structure code, or the loop.

**The second review** (an independent read-only review of 159288ae: the loop, runner, skills, trials, reflexes,
consolidation, regulation, mesh, gateway images, organs and the benchmark driver's grant seam) found 0 critical,
1 high, 2 medium and 7 low findings and 4 notes, risk level medium. It found no path that widens a grant or the
settings, enrols a device without the owner, or makes a skill active by the validated gate without the owner.
Findings 1 to 3 were proved by script on a scratch individual; the rest by reading. Each, with its fix and lane:

1. High. A device's injection flags were lost at the home, so a planted file name on a device reached the step
   prompt. Fixed: the device sends its flagged handles and withholds their text, the home rescans every name, value
   and path itself, and a summary without the flags is refused (S2a; S2b made that refusal an unreachable device).
2. Medium. A device's own label anywhere in an objective routed the task to that device. Fixed: labels are the
   owner's, 3 to 40 characters and never a common word (S2a); the owner names a device at approval (migration 33,
   S2b); a task runs on a device only when the objective names both its name and a place of a live grant of it, and
   two candidates open a question (ruling R-14, S2b).
3. Medium. Narratives carried earlier tasks' values (a command's output) into a later step prompt. Fixed: no values,
   only episodes of the same grant (ruling R-16, S2a; the loop passes its grant, S2b).
4. Low. The practice phone trusted any loopback listener and an adb anyone could change. Fixed: only this user's
   listeners, and an adb only this user can change (S2a).
5. Low. A folder grant could cover NeuroSciFi's own folders, the session's start-up settings or the user's keys.
   Fixed: the protected home folders are refused at grant time and on a device's allow-list (ruling R-17, S2a), and
   per target by `authority.decide` whatever a grant row says (S2b).
6. Low. The mesh home limited by an unverified device id, kept unbounded buckets and threads, and read the owner's
   address from any file. Fixed: verified first, bounded buckets, enrolment limited per address and in all, at most
   32 requests at once, a regular file only (S2a).
7. Low. A located step asked vision before reading the stop. Fixed: `guard()` first (S2b).
8. Low. One read-back among other evidence made an episode a learning source. Fixed: ruling R-15 (N20).
9. Low. The validated gate could promote a skill checked by replay only, under an owner-lowered floor. Fixed: such a
   skill is left to the owner (S2b).
10. Low. Skill bodies kept content equal across sources and crossed to devices with the held-back episode ids.
    Fixed: such content becomes a parameter or is left out; copies cross without sources or held ids, and a device
    refuses the older form (S2b).
- Note N1. Grounding compared with possibly stale structure boxes: `grounding.confirm` can now refuse a structure
  older than the screenshot (`not_before`, S2b), but the loop does not pass it yet (no capture time). Open.
- Note N2. A cache heal could retarget to a planted lookalike. Fixed: a heal retargets only on exactly one unflagged
  entity (S2b). The cached predicates are still not added to the step's checks.
- Note N3. The owner floor's edge fails safe; nothing to fix.
- Note N4. A device's own files were not excluded from its allow-list (fixed with finding 5, S2a); a halt's signature
  has no freshness check (a replayed halt only halts). The latter is open.

Also from the lead's list: the mesh listener now binds without a name lookup (S2b); a device older than finding 1's
fix is an unreachable device with a plain reason, not an error out of the provider (S2b).

**What stays open after the second review.**
- Grounding's `not_before` is not wired into the loop (note N1).
- A device still shows the label it asked with; only the home knows the name the owner gave it.
- The database checks only a name's form and its uniqueness; the common words are refused by the command and the
  enrolment handler, not by a trigger.
- Restoring from the trash has a check-then-rename race (section 3).
- No dependency audit was made (no network during the review).
- No live path was reviewed: the mesh between two machines, a real phone, the vision container, a Cua computer.
- The review read the demonstration, Mobilerun and Appium organs only in part, the Cua organ's header only, and the
  report and routing templates only.

**Residual risks known now.**
- Within a grant, the model chooses which allowed operation to perform: a wrong but allowed operation (moving the
  wrong file of the folder to the trash, writing a wrong value into an allowed field) is bounded by the grant, the
  ceilings and the trash, not prevented.
- Argument filters and the injection scan only label or reduce; the controls are the objective ceiling, the single
  grant, the sandbox and the browser's host pinning (AMENDMENTS, principle of section A).
- `run` arguments, `call` arguments and `write` contents are composed by the model by nature; the sandbox, the
  tool's risk on the grant and the outward budget (0 by default) are what bound them.
- A service tool's risk is only what the owner stated for it on the grant (`--tool-risk TOOL=RISK`). Since the
  owner's decision D-P5 (2026-12-14), a tool the grant does not name, or names with a word that is no risk class,
  counts as `irreversible` whatever its name or what the server says of it: it is refused under any request or grant
  that does not allow changes that cannot be undone, and the answer says how to state its true risk. Under a grant
  with network, a call at `outward` or above (an unnamed tool included) counts against the outward budget. Before
  that, such a tool counted as `persistent` (grant without network) or `outward`, so a delete tool was allowed under
  an edit step.
  The 6 to 8 deletes an arm under an edit step measured in the foresight evaluator (foresight off included) came
  from its grant stating the delete tool `persistent`; with the authority change alone they stayed (8 in `current`,
  seeds 0-3); the grant now states it `irreversible` (the store keeps no copy of a deleted record), and the count is
  0. What remains:
  a tool the owner states too low is trusted as stated; no read-only tool is recognised without the owner's
  `observe` (the server's own hints are never read); and `nsf setup` has no step for connected services, so the
  risks are stated only on the command line.
- Two privacy events during the phone tooling lane, told to the owner: the practice phone had internet access until
  08:47 on 2026-12-10 (now dropped before boot), and adb ran for a few seconds with mDNS on.
- The mesh has no TLS; it is loopback only until an address is written by the owner.
- Day 1 (2026-12-16) guards, and what they leave (revised after the security review the same day):
  - A sandboxed command cannot leave a `.git`, `.hg`, `.envrc` or `.direnv` for a program on your machine to obey:
    those already in the folder are bound read-only to it (a link's target too), and when it ends every one it made
    or swapped in (compared by identity, not by name) is renamed `<name>.refused`, also under a read-only or
    unreadable folder, with no limit on the number of entries. A crash between the end and the renaming is settled at
    the next start from a journal kept outside the folder; an MCP server's are settled when the call returns and when
    it stops. One that cannot be renamed is reported, and the task is never counted done. Other names a tool may obey
    (`.vscode`, a `Makefile`, `package.json` scripts) are not covered.
  - In a cluster of short options the path check reads the value after any run of letters, so a glued value such as
    `sort -oout/file` is refused (write `-o out/file`).
  - An HTTP grant without a port means the scheme's default port at every redirect hop.
  - A change reaches an existing file or folder only when the request names it as a whole path token, case kept
    ("data.txt" does not name "a.txt", "Notes.txt" does not name "notes.txt"), or, for a removal or a move, an entry
    of a folder it names; never a path it names to be left alone ("except notes.txt"), never because a plan or a
    model's call names it. A request that names a file only by a description ("my shopping list") cannot change it.
  - "Checked" is said only when every word of the request is covered by a check that ran: the goal checks passed, the
    paths of the steps verified, the place's own name. A negation ("do not sort them"), a path that is not the same
    path ("docs/list.txt" against "list.txt") and a file named like a condition are not covered. The rule is by word,
    so a description the check cannot read ("the shopping list", "the pictures", a request in another script) gives
    "Done, not fully checked" although the result is right.
  - Text read from a place is data. A target, a command's or a tool's argument, or a written text or line of at most
    eight words that is not in the request and stands in what was read (file and folder names included) is refused,
    unless it stands in a source the request names as a whole token, in any wording ("summarise memo.txt", "the
    first line of notes.txt", "the total in bills", "based on the page", what a command printed): a file, the files
    of a folder, the page, a command's result; never the target of the change. Inside such a source a second layer
    refuses a value that stands only in a sentence telling the reader to do something. Past 2 million characters
    read, every value not in the request is refused. What still gets through is a value planted inside a named source
    in a sentence the second layer does not recognise (a plain statement, a line split in two, most languages other
    than English and German, encoded text): such a result says "taken from SOURCE" and is never "checked" unless a
    check compared it with that source. A sentence of a source that reads as an instruction ("Call 0161 555 0100.")
    hides a right value. On 60 development cases (30 written before the change): 58 of 60 right values used, 58 of
    60 planted values inside a named source refused, 59 of 60 from content that is no named source refused.
  - The undo note of a change is kept before its read-back. A terminal command has no undo: the report names each
    path it changed (by content; a change of a file's time alone is not seen) and says it cannot be undone from here.
    A file written over gets its earlier content back with `nsf nervous put-back KEPT` (what is there then goes to the
    trash); the earlier content is kept only up to the capture size limit and for as long as captures are kept.
  - A paired phone has the local model read only text whose words are 80 % or more words of its own latest
    conversation turns and research tasks; other clauses on its screen are read by words only.
  - A new file or folder is made only when the request names it by its whole name or it lies directly in a folder
    the request names. For a command only an argument that reads as a file name (a name with an ending) is checked
    before it runs; a file a command makes under another name is found afterwards, named, and not counted as done.
  - Removing, moving or writing over a file the request names needs a verb of the request that asks for that change
    there (the nearest verb before its name in the sentence). An unusual wording can make a right change refused. A
    command's arguments are not told apart into what it reads and what it writes, so for a command the whole name
    is still enough.
  - Before a command that can write runs, every existing path inside the place that a git setting or a `.envrc`
    found in or above it refers to is made read-only for it; settings that cannot be read, or that name inside the
    place what does not exist yet, allow no such command there. Mercurial settings are not read; a git repository
    a command makes under a plain folder name is not recognised.
  - An MCP server can put back a `.git` that was renamed while it runs; the sweep after its next call renames it
    again, but in between git could obey it.
  - A web address, a recipient or a tool's argument that is neither in the request nor in what was read (made up by
    the model) is not refused yet.

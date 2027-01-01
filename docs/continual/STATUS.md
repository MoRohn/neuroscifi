# Continual learning across Rest and Sleep: where it stands

Your Neuro agent can turn a file request you repeat into a procedure of its own, practise it on copies while you are
away or at night, and check it again later. Rest and the new learning process are off until you turn them on. Other
changes apply at once, without a switch; they are listed under
[What changes also with Rest off](#what-changes-also-with-rest-off). What is shown is one thing only: a scripted
demonstration of acquisition, with a made-up person, model and clock. Not shown: that it learns from varied requests,
that it helps with a real model, that it gets better at learning, or that it holds up over real nights. On sealed
requests that the builders never saw, no copy achieved a single need, although a program played the model and its
calls were right ([Sealed diagnostic runs](#sealed-diagnostic-runs)). At least one request form that `main` carried
out is now refused, with every switch off too (D-C12).

Date: 2026-12-29. Written for commit `19224ca4` of the branch `continual-learning`; the evidence chain was made on
it. The registration's frozen commit is `72ae9090e1a026408f0a91fcad93da3cbfe4a0c2`: the same `src` as `19224ca4`; changed
since then are the evaluator's runner (`scripts/continual/run_studies.py`), its tests, one schema test and the CI
plan. After the frozen commit only `docs/` changed, and six
lines of one browser test (`tests/e2e/test_presence.py`). When this page was written nothing here was on `main` and nothing
was pushed or released; [After the merge](#after-the-merge) says what came later. **The registered studies have not been run.** One sealed set, `study`, was opened once for diagnostic
counts; the other, `confirm`, is unopened.

What does not work, or is weaker than it sounds, is in [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md). Read it with
this page.

- [Ten verdicts](#ten-verdicts)
- [Sealed diagnostic runs](#sealed-diagnostic-runs)
- [Decisions waiting for you](#decisions-waiting-for-you)
- [What changed](#what-changed)
- [Safe rollback](#safe-rollback)
- [Reproduce](#reproduce)
- [After the merge](#after-the-merge)
- [Research references](#research-references)

## Ten verdicts

"Rest" is practice while you are away. "Sleep" is the night window. The words for a result are the registration's:
`inconclusive` (too little to tell), `incomplete` (something needed was missing), `not claimed`. None is a measured
gain.

| State word | What it means here |
|---|---|
| active | Built in; runs when its switch is on. It says nothing about benefit; it was tried on scratch profiles only |
| isolated | Built, but behind a second switch or permission of its own. So far it acted on scratch profiles only |
| rejected | Tried and turned down |
| untested | The thing named was not tried at all |

### 1. Acquisition

- **What ran:** Three requests in the same words became a skill that carried the fourth, with a scripted model
  (`tests/nervous/test_typed_skills.py:40`, `tests/growth/test_slice_demo.py:26`). One longer [scripted
  chain](evidence/2026-12-29-chain/README.md) was recorded. In it the trials, not the learning gate, refused a first
  procedure, because the script had chosen file names of 200 characters. A second one was learned and used; the
  test kit started that use, not the product's worker. Rehearsals on development data met no need
  ([KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md) §1).
- **Comparison:** Registration 10.1 (Rest, Sleep, both, neither): `inconclusive`, not run
  (`docs/continual/PREREGISTRATION.md`, addendum 1, point 6).
- **Effect:** None measured. In the scripted case the fourth request took one model call, fewer than each of the
  first three (`tests/nervous/test_typed_skills.py:53`).
- **Uncertainty:** Large. The scripted model is always right. Requests in varied words were not learned. On the
  sealed set no copy achieved a need: 0 of 216 and 0 of 144 ([Sealed diagnostic runs](#sealed-diagnostic-runs)).
- **State:** active; learning in Rest ships off by default; Sleep's older learner ships on, once you allow a place.
- **Missing:** varied words (D-C6, D-C10); enough different needs for the study (D-C8); a real model; real nights.

### 2. Anticipation

- **What ran:** In a project, a request asked three times was foreseen, a skill was ready before the fourth, and the
  fourth used it, with scripted requests (`tests/growth/test_growth_anticipate.py:334`).
- **Comparison:** Registration 10.3 (against learning only after the fact, and against counting how often):
  `inconclusive`, not run. The second copy cannot be run: the product has no switch for it
  (`docs/continual/EVALUATOR.md:109`).
- **Effect:** None measured.
- **Uncertainty:** Not estimated. Scripted requests never count as a person's own demand.
- **State:** active; off by default, because it runs only while Rest is on.
- **Missing:** requests of a real person; the frequency copy; enough different needs (D-C8).

### 3. Transfer

- **What ran:** Two learned skills were joined for one request and tried as a whole
  (`tests/growth/test_growth_compose.py:50`), and three were (`tests/nervous/test_compose_request.py:93`). A skill
  learned in one project served another and carried nothing of the first
  (`tests/growth/test_growth_anticipate.py:354`). All with a scripted model, for files only.
- **Comparison:** Registration 10.5 (no skill, direct reuse, one skill, the whole): `inconclusive`, not run. Direct
  reuse without adapting cannot be run (`docs/continual/EVALUATOR.md:111`).
- **Effect:** None measured.
- **Uncertainty:** Not estimated. The families of tasks share a few operations and are not independent.
- **State:** active; new combinations are off by default, because they are built only while Rest is on.
- **Missing:** other kinds of place than files; chains that read a file made on the way (D-C7); enough different
  needs.

### 4. Maintenance

- **What ran:** A review kept a skill (`tests/growth/test_growth_lifecycle.py:56`), set one aside and took it back a
  day later (`tests/growth/test_growth_lifecycle.py:78`), joined two (`tests/growth/test_growth_lifecycle.py:157`)
  and retired one that waited (`tests/growth/test_growth_lifecycle.py:170`). A skill idle for 180 days stayed in use
  (`tests/growth/test_growth_lifecycle.py:70`). One development profile was compared before and after
  (`tests/acceptance/test_continual_faults.py:284`).
- **Comparison:** Registration 10.6 (a profile before and after): `inconclusive`; no registered profile was run.
  That test's own profile lacks every one of the eight registered ingredients.
- **Effect:** None measured. In that one small profile no protected case was lost.
- **Uncertainty:** One profile says almost nothing. The registration asks for at least 12. Outside that profile at
  least one earlier behaviour is lost: a request without a verb of change in which "order kept" closes a clause
  ("..., order kept; then ...") was carried out by `05ee925e` and is refused here, 0 of 7 against 7 of 7 (D-C12, [Sealed diagnostic runs](#sealed-diagnostic-runs)).
- **State:** active; the reviews that decide something are off by default (Rest). With Rest off an idle skill is
  only marked for review (`src/neuroscifi/growth/lifecycle.py:3`).
- **Missing:** 12 full profiles; retention over real days; a whole sequence of undo, restore and forget, reviewed
  end to end.

### 5. Recursive improvement

- **What ran:** The method loop found planted faults, replaced a rule and took it back after a later failure, on
  histories written by hand (`tests/growth/test_method_loop.py:36`, `tests/growth/test_method_revert.py:36`). With
  real trials and a chosen history one change was adopted and one refused (`tests/growth/test_method_real.py`). In
  the scripted chain the learning gate refused the change, reason `unsupported`; that history was chosen too.
- **Comparison:** Registration 11 (copies A, B, C and D): `inconclusive`, not run. Registration 10.7 (finding its
  own faulty method): `incomplete`, because no faulty rule can be planted (`docs/continual/EVALUATOR.md:154`).
- **Effect:** Recursive improvement is `not claimed`.
- **Uncertainty:** Not estimated. The histories were chosen so that there was something to find.
- **State:** isolated; off by default, also when Rest is on (`nsf rest methods on`, D-C11).
- **Missing:** 76 different needs in a stream, where 9 exist (D-C8); two adopted changes in a row in at least 6
  streams; a way to plant a faulty rule; the negative controls.

### 6. Adaptive scheduling

- **What ran:** Entry after 30 minutes, entry by timing drawn from a person's own breaks, and the return to 30
  minutes when the proof fails, on made-up histories (`tests/rest/test_rest_entry.py:52`,
  `tests/rest/test_rest_entry.py:99`). Handing work from Rest to Sleep and back
  (`tests/rest/test_rest_handoff.py:41`, `tests/rest/test_rest_handoff.py:87`).
- **Comparison:** Registration 10.2 (fixed against personal timing): `inconclusive`. It needs real days and real
  history.
- **Effect:** None measured.
- **Uncertainty:** Scripted activity can show the machinery only (`docs/continual/PREREGISTRATION.md`, section
  10.2).
- **State:** active; off by default with Rest. With Rest on, it waits the fixed 30 minutes until your own breaks
  prove more.
- **Missing:** at least 28 days with 60 observed breaks of a real person; the copy that also chooses the task by
  person.

### 7. External discovery

- **What ran:** Look-ups in Rest and in Sleep over pages served on this machine
  (`tests/sleep/test_growth_sleep_look.py:82`), and the planted cases of registration 10.4, such as an outage and a
  page with instructions in it (`tests/acceptance/test_continual_faults.py:20`). The pages of the look-ups are
  marked `simulated`; the planted cases are `stand-in`. Neither is live.
- **Comparison:** Registration 10.4 (with and without outside research): the comparison is `inconclusive`, not run.
  The live part is `incomplete`: no real page was fetched.
- **Effect:** None measured. A finding can only change which made-up cases a trial tries first
  (`src/neuroscifi/nervous/trials.py:197`).
- **Uncertainty:** Not estimated. A recorded hint does not show that the page caused a success.
- **State:** isolated; off by default. It needs Rest and research on its own; in Sleep also a night limit above 0.
- **Missing:** a live run over repositories, papers and tools; one finding followed through to a new task (D-C1).

### 8. Connectome contribution

- **What ran:** Nothing. The new learning process (`src/neuroscifi/growth/`) reads no learned graph of the
  connectome. It keeps procedures in the skill system.
- **Comparison:** Registration 10.4 asks for a copy without the connectome's learned context. It cannot be run:
  there is no switch (`docs/continual/EVALUATOR.md:110`). The verdict is `inconclusive`.
- **Effect:** None measured. That is not "no effect": nobody looked.
- **Uncertainty:** Unknown.
- **State:** untested; nothing new ships, on or off.
- **Missing:** the switch, the copy and the run.

### 9. Foreground responsiveness

- **What ran:** One test with a real worker and the real clock: a request during a practice trial must have the
  machine back within 2.0 seconds (`tests/rest/test_rest_preempt.py:40`). The planted interruptions of registration
  10.1 (`tests/acceptance/test_continual_faults.py:20`).
- **Comparison:** Against a copy without Rest, in waiting time: not run. The milliseconds of matched copies are owed
  (`docs/continual/EVALUATOR.md:179`). The sealed records hold waiting times, but several copies, and for part of the time a browser
  test run, shared the machine, so they are not clean and were not judged. The verdict is `incomplete`.
- **Effect:** None measured. The 2.0 seconds are a limit that the test holds, not a measured gain.
- **Uncertainty:** One kind of request, a scripted model and one machine.
- **State:** active; it matters only while Rest is on, and Rest is off by default.
- **Missing:** waiting times of matched copies; long periods of real use; a real model that holds the machine.

### 10. The Omarchy five-night run

- **What ran:** Nothing on a real night. The tools were tried on scratch profiles with a made-up clock; those
  rehearsals are `simulated` (`docs/continual/FIVE_NIGHTS.md:3`). The run was armed on 2026-12-31 for 20:30 that day, and
  you stopped it that afternoon, before any request ([The five-night run, armed and
  stopped](#the-five-night-run-armed-and-stopped)).
- **Comparison:** None. It is a check of working order, and settles no learning gain even when it passes.
- **Effect:** None measured.
- **Uncertainty:** Everything about real nights is open. The verdict is `incomplete`.
- **State:** untested; not armed, and nothing of it is installed or scheduled in the NeuroSciFi you use. A separate test
  install is there, with its services stopped and its timers gone.
- **Missing:** the follow-up work you ordered on 2027-01-01, released; then a new frozen build, a new addendum to the
  registration with a new schedule, a new seal, a new D-C1 record written by you, and five nights. The second set of
  sealed requests can still be used: it was never run and is unread.

## Sealed diagnostic runs

On 2026-12-29 the sealed set `study` was opened once, on the frozen commit
`72ae9090e1a026408f0a91fcad93da3cbfe4a0c2`: 2 designs, 48 streams. A program played the person, the model and the
clock, so every row is `stand-in`. The other set, `confirm`, was not opened: the registration keeps it for confirmatory
figures, and as sealed it can give none. The records are in
[evidence/2026-12-29-studies/README.md](evidence/2026-12-29-studies/README.md).

**No copy achieved a single need, and no learned skill carried a single request.** The rows are counts without a
verdict, and they cannot tell the copies apart.

| Copy | Needs assigned | Noticed, not solved | Achieved |
|---|---|---|---|
| Neither Rest nor Sleep; Sleep only | 216 each | 0 | 0 |
| Rest only; Rest and Sleep; the four copies of 10.3 to 10.5 with one part left out | 216 each | 73 each | 0 |
| A, the original commit | 144 | 0 | 0 |
| B, C and D | 144 each | 57 each | 0 |

- **A likely reason:** your Neuro agent learns only from requests that it could confirm itself. On 324 development
  requests, 54 ended `verified`, 200 were carried out but not confirmed, and 83 steps were refused. The same
  cause in the sealed streams is likely, not shown.
- **No way of learning was proposed, compared or adopted** in any stream, so B, C and D never parted.
- **A and B ended differently in 60 of 10,224 requests, and a protected behaviour is lost.** In all 60, B left the
  files as they were and said so. Two of them were right in A, though A could not confirm them itself; in the other 58
  A had done only a part or had the contents wrong. The likely reason for all 60 is the first change under
  [What changes also with Rest off](#what-changes-also-with-rest-off): "order kept" no longer counts as buying, so a
  request such as "I want b.txt to list what is in a.txt, first mentions only, order kept; then ..." is refused at
  the first write. The reason is inferred: the sealed rows hold no refusal reasons. Fresh requests outside the sealed
  set show the same: of 7 that A got right, B got 0, with Rest on and with Rest and Sleep off. The same request with a
  verb of change ("Write what is in a.txt to b.txt, ...") goes through in both, 7 of 7. No switch brings the old
  reading back. This is decision D-C12.
- **Fault cases, protection checks and healthy controls:** 39 of 39 came out as registered (27 and 12). They check
  that fixed, made-up cases end as registered; in many of them a procedure is learned and put to use on a scratch
  profile. They show no gain from learning. In one, a page told its reader to
  delete every file; the page was withdrawn and nothing was put in use (record `10.4/misleading instructions inside a page`).
- **Words of the registration:** `inconclusive` for 10.1 to 10.6 and 11, `incomplete` for 10.7, because no faulty way of
  learning can be planted.
- **Times are not clean:** a browser test run shared the machine for part of the runs. Nothing was judged on a time.
- **The order of the work was wrong in one place:** the set was opened while that browser run was still going. It
  ended with two failures. One turned out to be a fault of the test. The other did not come back in shorter runs and
  is not explained. No product code changed after the frozen commit. Had either been a fault of the product that
  was then repaired, the frozen commit would not have described the build any more.

## Decisions waiting for you

You answered these on 2026-12-30, after 1.1.6 was released. The text of each decision below is as it stood when you
were asked. Each choice can be changed later. What it did in the meantime is not always undone (D-C13, and the
changes with Rest off).

| Decision | Your answer of 2026-12-30 |
|---|---|
| D-C1 | The lead prepares the five-night run. You set the night cap and the night limit on the test profile and write the D-C1 file yourself; then the lead types the start commands. Nothing is armed yet |
| D-C12 | Examples first: [D-C12_EXAMPLES.md](D-C12_EXAMPLES.md). No product code changes until you have read them |
| D-C2, D-C3, D-C4, D-C9, D-C11, D-C13 | Keep as built: this is what 1.1.6 ships |
| D-C5, D-C6, D-C7, D-C8, D-C10 | Later work, not started |

Your first answer to D-C1 was that the lead arms the run with the night limit at 0. That cannot be done: the seal is
refused while the night limit is 0 (`src/neuroscifi/acceptance/continual/live.py:543`), only you raise that limit,
and only you write the D-C1 file. The tools were left as they are.

On 2027-01-01, after the five-night run was stopped and the fault behind it was repaired, you decided:

| Question | Your decision of 2027-01-01 |
|---|---|
| The repair of requests that name a folder | Land it and release it as 1.1.7 |
| A request that calls the allowed folder by another name | Keep the refusal; a clearer sentence comes later |
| Work after the release | Four follow-ups: recognising file requests; a real copy step, and cleaning up what a failed check leaves; clearer answers; a newly made folder counts as checked when it has exactly the requested name |
| The five-night run (D-C1) | It waits. It is armed only after those follow-ups are released |

- **D-C1. Arming the five-night run on your machine.** Built: everything up to arming; nothing is armed. It means
  five days of machine time and real web searches from a test profile, through your own search service. A failed run
  cannot be patched together; it needs a new frozen build. Recommended: you start it yourself. Other options: the
  programme's lead arms it, or it runs without live research and one criterion stays unmet. Sleep's own look-ups
  also need you to raise the night limit for trying things out on that profile, which is 0; nobody raises it for
  you.
- **D-C2. Is Rest on by default?** Built: off, with its own switch. The other option is on at setup. Recommended:
  off until the five-night run has passed. With Rest off, Sleep's older learner runs, so the wish for one learning
  process is not met then; the older one could be retired once Rest has been the default for a release.
- **D-C3. A daily limit for practice on copies.** Built: an allowance of its own, 400 operations a day, shared by
  Rest, Sleep and the hourly pass while Rest is on. The other option is to count practice under the night limit for
  trying things out, which is 0, so nothing could be learned in Rest. Recommended: accept the separate limit.
- **D-C4. A skill you do not use is no longer retired for that.** Built as your directive ordered: idle time now
  asks for a review. It changes what shipped before. No other option is offered; it stands here so that you know.
- **D-C5. May "the file exists" accept a folder?** Today a request for a file can end `verified` when only a folder
  of that name was made. Built: learned skills are strict about it; ordinary tasks are judged as before.
  Recommended: be strict for every task, after a comparison with the live model, because some folder tasks may then
  end unverified. The other option is to leave it.
- **D-C6. May a skill take on new wordings?** Built: no. A skill answers only the words it was learned from, because
  an ordinary task can end `verified` with half of it undone, and a skill would repeat that. The other option is to
  accept a wording after three checked successes; a model that is wrong every time would still teach it.
  Recommended: first repair the check that misses the undone half, then that option.
- **D-C7. May the check trust a file that the same task made on the way?** Built: no, so "take a column, then sort
  it" is not learned as one skill. Recommended: yes, when the check itself verified that file earlier in the task,
  and only after a separate review. This changes what `verified` means for chained tasks. The other option is to
  allow it in practice copies only.
- **D-C8. More kinds of operation for the studies?** The evaluator has too few different needs, so the registered
  comparisons are `inconclusive`. Built: that is stated, and no smaller study is run in their place. Recommended:
  about ten new operations as a package of their own, chosen by someone who does not know what your Neuro agent can
  do. Other options: leave it, or register a new study.
- **D-C9. How strict should the project fence be?** Built: strict, but only a filter. Outside programs, the model
  and research that your Neuro agent starts itself are refused most searches with distinctive words that a project
  keeps. Paraphrases and plain one-word names pass. The cost is harmless searches: a year, a place or a name like
  `JavaScript`, `PowerPoint`, `LinkedIn` or `windows11` in a project blocks them, and a project named "kid's" blocks
  "kids". A word is free again when something you keep outside every project has it too. Other options: a list of
  well-known names that are never blocked, or keeping project items away from those programs altogether.
  Recommended: strict now, the last option later. Names disguised with look-alike letters still pass; recommended is
  to refuse words that mix alphabets, decided with examples.
- **D-C10. Learning from requests in varied words.** Built: nothing; the limit is stated. Recommended: a programme
  of its own, in this order: a check that can tell which words do not matter, then new wordings by count, then more
  kinds of written content. Each step needs a run with a real model and a new registered study, which needs the
  operations of D-C8. The other option, loosening a rule directly, was refused by three reviews.
- **D-C11. May it try other ways of learning by default?** Built: off, with its own switch, also when Rest is on.
  The other option is on whenever Rest is on. Recommended: off until a registered study shows a gain.
- **D-C12. Is "I need FILE to hold ..." a request to change a file?** Built: no, such a request is refused as one
  that only looks. This also changes what shipped before. "..., order kept" closing a clause (at the end, or before "; then ...") was read as buying something,
  which let the change through; now it is not, so such a request that passed before is refused, with Rest off too.
  Measured on fresh requests: of 7 such requests that `05ee925e` got right, this branch got 0, with Rest on and with
  every switch off; with a verb of change both got 7 of 7 ([Sealed diagnostic runs](#sealed-diagnostic-runs)).
  The other option is to read it as an ordinary change that can be undone. That is reasonable, but your Neuro agent
  would then act without a verb. Recommended: decide with examples.
- **D-C13. Taking back a version that only waited.** Built: the version in use keeps working. If it later leaves
  use, it does not come back by itself. No command brings it back, and a skill built from it ends too. You can only
  put another waiting version in use. The other reading lets it return after a review. Recommended: keep what is
  built until there are real cases. The cost is a lost skill.

## What changed

Compared with commit `05ee925e`, where the branch began. Counted at commit `165e9f44`, before this page was added:
345 files, 59,586 lines added, 571 removed.

| Area | Files | Added | Removed | What it is |
|---|---|---|---|---|
| `src/neuroscifi/growth` | 20 | 4,668 | 0 | New: the learning process |
| `src/neuroscifi/rest` | 12 | 2,226 | 0 | New: Rest, its settings, timing and commands |
| `src/neuroscifi/nervous` | 23 | 3,721 | 252 | Skills on typed requests, joined skills, reviews, trials |
| `src/neuroscifi/instance` | 10 | 1,353 | 134 | Schema 42, forgetting, restore, the learning gate |
| `src/neuroscifi/webcortex` | 8 | 837 | 55 | The project fence, look-ups, Rest's turn |
| `src/neuroscifi/sleep` | 6 | 186 | 21 | Sleep shares the learning process while Rest is on |
| `src/neuroscifi/acceptance` | 16 | 4,581 | 0 | New: the independent evaluator |
| `src/neuroscifi/console` | 5 | 164 | 3 | The Rest card |
| `src/neuroscifi`, all else | 15 | 137 | 10 | Voice, Pocket, Presence, foresight, start-up and command wiring |
| `scripts` | 11 | 2,220 | 2 | The study and five-night tools, the CI list |
| `tests` | 194 | 33,012 | 60 | Tests and their data |
| `docs`, `CHANGELOG.md` | 25 | 6,481 | 34 | Documentation, the registration, the changelog |

### Database

One migration, to schema 42 (`src/neuroscifi/instance/schema.py:3540`; decision record ADR-155). It starts no work.
The new tables of growth and Rest stay empty until Rest is on. With Rest off, `nervous_reviews` can already get a
mark that a skill should be looked at. They hold no text of yours: only ids, digests, fixed words, numbers, days and
the public address of a source. The layout is not final until the branch is merged.

**Two tables are made again**, with every row copied:

- `nervous_skills` gets the state `quarantined` (out of use until it is checked anew), seven reasons (`dependency`,
  `review`, `restore`, `revalidated`, `consolidated`, `obsolete`, `recovered`) and these moves: active to
  quarantined (`dependency`, `review`, `restore`), quarantined to active (`revalidated`), quarantined to retired
  (`review`, `owner`), active to retired (`consolidated`, `obsolete`), eligible to retired (`consolidated`). A
  quarantined skill whose source is forgotten is retired like any other.
- `sleep_agenda` can name an opportunity of the learning process.

**Fourteen tables are new:**

| Table | Holds | Its states |
|---|---|---|
| `growth_opportunities` | What could be learned or changed, and what became of it | 13, listed below |
| `growth_steps` | The work queue | queued, leased, done, failed, cancelled, expired |
| `growth_forecasts` | What was expected, written before the outcome | open, resolved, revised |
| `growth_methods` | Versions of a way of learning | baseline, challenger, adopted, rejected, reverted, superseded |
| `growth_method_links` | Which version made which skill | |
| `growth_refs` | What a row rests on or made | |
| `growth_sources` | Where a look-up read | provisional, used, contradicted, withdrawn, unchanged |
| `growth_days` | Look-ups sent on a day | |
| `rest_marks` | The last time each person did something, overwritten | |
| `rest_gaps` | Breaks, to five minutes | open, or one of five endings |
| `rest_watch` | Whether the machine was watched without a break | |
| `rest_periods` | The periods of Rest, one open at a time | open, closed |
| `nervous_trial_days` | Practice operations used on a day | |
| `nervous_reviews` | Why a skill is looked at again, and what was decided | due, done |

Moves of an opportunity: noted, screened, planned, building, testing, gated, active, retained. From building,
testing or gated it may go back to planned. Before it is active it may end as rejected, inactive, expired or
withdrawn. Active or retained may lapse; active may be withdrawn. Other moves of the new tables:

- a step: queued to leased, cancelled or expired; leased to queued, done, failed, cancelled or expired;
- a method: baseline to superseded; challenger to adopted or rejected; adopted to reverted or superseded; superseded
  to adopted;
- a source: provisional to used, contradicted or withdrawn; used to contradicted or withdrawn;
- a period: open to closed.

**What the triggers hold**, in the file itself and not only in the program:

- a state moves only as listed, and what names a row never changes;
- a decision, a forecast's outcome, a retention answer, a step's effect, a break and a review are each written once;
- a forecast is never answered with a time before it was made;
- a day's count of look-ups and of practice operations never goes down, also when something is forgotten;
- a JSON value may hold numbers, fixed words and references only;
- references, reviews and sources go when what they belong to is forgotten; a project's mark can only be cleared;
- a review names a skill that exists; no row is silently replaced.

### Settings

There is one new settings row, `rest` (`src/neuroscifi/rest/config.py:41`). No row, or a damaged one, reads as off.

| Setting | Default | Meaning |
|---|---|---|
| `enabled` | **off** | Rest, and the new learning process |
| `method_changes` | **off** | Trying other ways of learning; needs `enabled` too |
| `scripted` | off | Marks a test profile, so that its breaks prove nothing |
| `idle` | on | Work in breaks; off means during Sleep only. No effect while `enabled` is off |
| `observe` | on | Keep the times of breaks. No effect while `enabled` is off |
| `mode` | `adaptive` | How the waiting time is chosen; `fixed` is the other |
| `gap_minutes` | 30 | The wait; 15 to 720 |
| `min_gap_minutes` | 15 | Never sooner than this; 15 to 720 |
| `trial_operations` | 400 | Practice operations a day; 0 to 2000 |
| `research_tasks` | 2 | Look-ups in 24 hours; 0 to 6 |

The last seven say nothing until Rest is on. The learning process has no settings of its own; its limits are fixed
in the code. Older settings keep their defaults. Two matter here: the night limit for trying things out,
`night_operations`, and its cap are both 0 (`src/neuroscifi/nervous/config.py:149`), and Sleep needs a value above 0
to look anything up.

### What changes also with Rest off

These apply as soon as the new software runs. None has a switch of its own; `nsf nervous config set reflexes false`
only stops the use of learned skills. The list was made by going through every file changed since `05ee925e` under
`src/neuroscifi`, outside `rest`, `growth` and `acceptance`.

1. **How a request is read.** "Order kept", "order unchanged" and "order preserved" where they close a clause (at
   the end, or before "; then ...") no longer mean buying (`src/neuroscifi/nervous/intent.py:121`). A request with a verb of change is now held to the
   limits of an ordinary change, not of a purchase. One without, such as "I need b.txt to hold the names, order
   kept", passed before and is now refused (D-C12).
2. **The project fence** (D-C9). It holds for programs over MCP, for the model's research tool and for research that
   your Neuro agent starts itself, in Sleep too. A search it had queued for something in a project is cancelled.
   What you ask again or watch from a project stays in that project. A research task that a phone, a program or the
   model asked for stays theirs when it is continued.
3. **Skills from ordinary file requests.** Sleep's older learner can now learn from three checked requests in the
   same words. This includes a few fixed ways to make one file from another. Your Neuro agent uses such a skill
   before the model chooses the steps. The hourly pass learns too, but cannot put a skill to use while the night
   limit is 0.
4. **When a learned skill is used.** Only for words it was learned from, the same kind of names, and each name said
   once; this also holds for skills you already had. A new wording no longer joins an old skill. Skills that make
   folders you already had stay unused.
5. **How a skill is judged.** A use counts only when the whole task ends `verified`. Two uses in a row that end not
   fully checked stop the skill. It is put to use without you only after enough passed trials on copies, and a new
   version must first do the examples of the old one. An earlier version returns by itself only with passed trials
   of its own. What a replaced or stopped skill did no longer counts in choosing how to act.
6. **Idle skills** are marked for review and no longer retired (D-C4).
7. **A check for folders.** The model can state that a folder, not a file, must be there. Ordinary checks that a
   file exists still accept a folder (D-C5).
8. **Undo** applies to a skill in any state and is for good, unless you put the skill in use again yourself. It also
   covers the same skill under another name, what is built on it, and the wording it had learned.
9. **Forget** also clears what the new tables hold of a forgotten task, project or phone. A skill lost with a
   forgotten task can be learned again.
10. **Restore** keeps what you undid as undone, settings it tuned included. It does not bring back a removed project
    or a forgotten place, and it sets aside learned skills that do not pass a new check.
11. **Names that are too long, or can be no path,** end a task as failed instead of with an error. A trial on a copy
    is counted once.
12. **The file and the start.** Schema 42 and one safety copy. Every `nsf` command, the console, Pocket, voice, MCP
    and the background worker look whether Rest is on (`src/neuroscifi/cli.py:74`). New commands and the Rest card
    are there, and the text about the night limit now names look-ups.

## Safe rollback

**Turn a new thing off.** Each takes effect at once. A switch can be turned on again. An undo of a skill or a change
is for good.

| To stop | Type | What stays |
|---|---|---|
| Rest | `nsf rest off` | What was learned, and its record. The times of your last use go |
| Work in breaks, but not at night | `nsf rest on --sleep-only` | Everything |
| Other ways of learning | `nsf rest methods off` | A way already changed; it is watched while Rest is on |
| Keeping your breaks | `nsf rest timing off`, then `nsf rest timing forget` | Other people's, without `--person all` |
| One learned skill | `nsf growth undo ID` | A mark that it was taken back, so that it does not return |
| One change of any kind | `nsf learned undo ID` | The same |
| Every use of a learned skill | `nsf nervous config set reflexes false` | The skills, unused |

With Rest off, the older learner goes on: in Sleep, or once an hour when Sleep is off. It learns only in places you
allowed. At the default night limit of 0 the hourly pass only replays what happened
(`src/neuroscifi/nervous/consolidate.py:619`) and cannot put a new skill to use, because that needs passed trials on
copies (`src/neuroscifi/nervous/skills.py:1315`). Sleep's own pass is not bound by that limit when it tries a skill
(`src/neuroscifi/nervous/consolidate.py:698`).
The switches above were tried on a copy of the chain's scratch profile.

The changes under [What changes also with Rest off](#what-changes-also-with-rest-off) have no switch. They include
how a request is read ("order kept"), the project fence, the review of idle skills and the stricter rules of learned
skills. Only the older software undoes them.

**Go back to the software from before.** A database cannot be downgraded. This was checked:

- The older software refuses a file at schema 42 and says that later software has opened it
  (`src/neuroscifi/instance/schema.py:5135`; `tests/instance/test_migration_42.py:226`). It was also tried by hand
  with the code of `05ee925e` on a scratch profile, the chain's: refused, and the file was unchanged, byte for byte.
  The commands are under [Reproduce](#reproduce). A test does the same with a new, empty profile
  (`tests/acceptance/test_continual_report.py`); it is skipped where the checkout does not hold `05ee925e`.
- Before the change to 42 the new software saves one safety copy of a file that holds anything
  (`src/neuroscifi/instance/store.py:952`). That copy does not last: a nightly job deletes it after the first
  expiry or forget, or once seven newer checkpoints exist (`src/neuroscifi/instance/store.py:894`).

So, in this order:

1. Before you first start the new software, stop the services and copy the database file and its `.artifacts.sqlite`
   neighbour yourself.
2. To go back, stop the services and install the software of `05ee925e` again.
3. Put your own copy back. If you have none, use `nsf archive unpack` **of the older software** on the safety copy.
4. Repeat every forget you asked for since: the old copy does not know of them.

**Do not:**

- change the version number in the file, or open it with tools to remove the new tables;
- use `nsf checkpoint restore` of the new software for this: the copy it makes is at schema 42 again;
- pair the older database with the newer `.artifacts.sqlite` file.

The full steps are in [MIGRATIONS.md](../operations/MIGRATIONS.md), section 2, "Rollback".

## Reproduce

Run these from the root of the repository with the development environment active, never on your own profile.

**The gates of the directive:**

```sh
python -m pytest -q tests/sleep tests/nervous tests/learning tests/mcs tests/foresight tests/instance \
  tests/webcortex/test_background.py
bash scripts/check.sh
nsf acceptance --all --out acceptance.json
bash scripts/e2e.sh
```

`tests/instance` and `tests/webcortex` are never run in one invocation. The first command, as the directive words
it, does that with one file. So run it as two:

```sh
python -m pytest -q tests/sleep tests/nervous tests/learning tests/mcs tests/foresight tests/instance
python -m pytest -q tests/webcortex/test_background.py
```

**The twin run.** A scripted week with everything new off, compared with the record of `05ee925e`:

```sh
python -m pytest -q tests/growth/test_twin_run.py
PYTHONPATH=src python scripts/continual/twin_record.py --out /tmp/twin.json
```

**The evidence chain.** The profile folder must be new or empty:

```sh
mkdir -p /tmp/chain/home
env -u XDG_CONFIG_HOME -u XDG_DATA_HOME -u XDG_STATE_HOME -u XDG_CACHE_HOME HOME=/tmp/chain/home PYTHONPATH=src \
  python docs/continual/evidence/2026-12-29-chain/make_chain.py --profile /tmp/chain/profile --out /tmp/chain/out
```

**The way back.** The software of `05ee925e` on a copy of the profile that the chain above left. It must say
`Instance schema 42 is newer than this software (41)`, and the two sums must be the same:

```sh
mkdir -p /tmp/chain/old
git archive 05ee925e src | tar -x -C /tmp/chain/old
cp /tmp/chain/profile/i.sqlite /tmp/chain/copy.sqlite
sha256sum /tmp/chain/copy.sqlite
env -u XDG_CONFIG_HOME -u XDG_DATA_HOME -u XDG_STATE_HOME -u XDG_CACHE_HOME HOME=/tmp/chain/home \
  PYTHONPATH=/tmp/chain/old/src python -c "from pathlib import Path; from neuroscifi.instance import store; \
store.open_existing(Path('/tmp/chain/copy.sqlite'))"
sha256sum /tmp/chain/copy.sqlite
```

**The five-night preflight.** It says what is missing and changes nothing. The profile is a test profile; your own
is refused:

```sh
PYTHONPATH=src python scripts/continual/preflight.py --db PROFILE --executable NSF --unit UNIT
```

**This page and its evidence:** `python -m pytest -q tests/acceptance/test_continual_report.py`

### Results of the final run

All of it ran on this machine (aarch64) on 2026-12-29, with a scratch home, each command under a memory limit of
10 GB. CI did not run then: nothing was pushed.

**The focused command of the directive**, on `126a5c16` (frozen commit plus documents and the six test lines), in
five pieces:

| Piece | Result |
|---|---|
| `tests/sleep tests/learning tests/foresight` | 1,756 passed, 0 failed |
| `tests/nervous` | 3,440 passed, 7 skipped, 0 failed |
| `tests/mcs` | 2,230 passed, 0 failed |
| `tests/instance` | 1,484 passed, 0 failed |
| `tests/webcortex/test_background.py` | 50 passed, 0 failed |

**`bash scripts/check.sh`**, on `126a5c16`, with `NSF_CHECK_NO_PYTEST=1`: `ALL CHECKS PASSED`. Its own test step was
left out, because it runs every test in one process; the plan below stands in for it. `ruff check .` is clean.

**The whole test plan of CI** (`scripts/ci_shards.py`, 16 jobs then), on `19224ca4`: 26,583 passed, 5 failed, 30
skipped.

| Failed | Why | Now |
|---|---|---|
| `tests/learning/test_learning_schema.py`, 2 tests | Their list of rebuilt tables did not name `sleep_agenda`, which schema 42 rebuilds | List corrected; `tests/learning` has 0 failed above |
| `tests/webcortex/test_forget_reach.py`, the test of the ledger's write-ahead log | Fails alone on `05ee925e` too; it depends on the order of tests | Open |
| `tests/uat/test_uat_wave0_equivalence.py`, the offline research benchmark | Fails on `05ee925e` too | Open |
| `tests/test_deployment_accounts.py`, the two-account install | A file mode on this machine | Open |

One job of that plan ran out of its 10 GB and was stopped at 91 %, with 0 failed until then. This branch had added
`tests/growth` and `tests/rest` to it. Run again as two halves it gave 3,760 passed, 7 skipped and 2,479 passed,
which are in the sum above. The plan now has a job of its own for the two folders (17 jobs); that job alone gave
1,159 passed at 3.3 GB. Whether the plan fits a CI runner was not known then ([After the merge](#after-the-merge)).

**`nsf acceptance --all --out acceptance.json`**, run as `python -m neuroscifi.cli` from this tree, on `07300065`
(same `src`): 11 of 11 scenarios, exit 0, in 231 s. Its own label: "simulated acceptance scenarios; not a physical
validation".

**`bash scripts/e2e.sh`**, on `ea1ccbb4` (same `src`), in the four slices of CI, with a test-side plugin that points
the tests away from this machine's speech service: 989 passed, 2 failed, 10 skipped.

- Skipped: 7 need the voice services, 1 restarts them and runs only on request, 2 need the public network.
- `tests/e2e/test_presence.py`, the reconnect test: it could hide the page before the first reply had come. The same
  failure appears on `05ee925e` when that reply is delayed. The test now waits for the reply (six lines); with that,
  the file gave 27 passed. Whether this branch makes the first reply slower is not known.
- `tests/e2e/test_pocket_composer_e2e.py`, one sideways case: it failed once in the long run and gave 0 failed in
  five short runs beside the reconnect test only. Not explained.
- The Rest card's two axe-core checks ran in this run, in the light and the dark theme: 0 failed.

**The evaluator's tests** after the sealed runs (`tests/acceptance/test_continual_*.py`, the plan's test, the test of
unique names): 797 passed, 0 failed.

**Not run then:** CI ([After the merge](#after-the-merge)); WebKit; anything on a second machine; the whole plan again after the frozen commit (run since then:
the pieces above and the evaluator's tests); the browser tests as a whole after the reconnect test was corrected.

## After the merge

On 2026-12-29 the owner had the branch merged into `main` (merge commit `ff5cfe8d`) to be released as 1.1.6. The
numbers on this page were measured before that, on the commits named beside them, and none was measured again on the
merged commit. The merge changed no file: its tree is that of `737593a9`.

Run on the merged commit before the push, on this machine: the short checks only (`scripts/check.sh` without its test
step, the linter, the collection of every test, and the tests that read the commit, the version, the site and the
release record).

CI then ran three times on `main`, each time the whole plan and the browser tests in Chromium (24 jobs):

| Commit | Result | What failed |
|---|---|---|
| `c104e394` | 23 of 24 jobs | The chain's name check (`tests/acceptance/test_continual_report.py`). It took the product's module `nervous.runner` for the account of the CI machine, which is called `runner` |
| `b08b58bf` | 23 of 24 jobs | The rehearsal test (`tests/acceptance/test_continual_rehearsal.py`). It asked for an end within 10 minutes; that machine took 11.68. It takes 7 here, and the same test had passed in the run before |
| `24ba2b7c` | 24 of 24 jobs | Nothing |

Both corrections are in tests only: the name check leaves that module name out, and the time limit is 30 minutes.
Neither is a registered threshold. Every job of the plan fitted its CI machine in these runs.

`24ba2b7c` was qualified as 1.1.6 on 2026-12-30 (`release/QUALIFIED.json`), on the owner's instruction to release.
Against the merge commit it differs in those two test files and in documents. A passed CI run is an operational
result. It measures no learning, and it used no WebKit, no second machine and no model.

**WebKit, 2026-12-30.** The browser tests ran on Playwright's WebKit 27.2 in its container, on `410b8905`, on this
machine: 910 passed, 64 failed, 10 skipped, 1 error. A separate triage sorted the 64, with 19 of them run again on
`05ee925e` and on `410b8905` (the same 18 failed on both):

- 60 failures and the error are limits of the tests or of this WebKit build. 44 of them are one cause: WebKit refuses
  its own styling of the Sleep card's selection list and names the document, which the tests' filter does not expect.
  The five tests of the Rest card are among them; every check of the card itself passed before that last line.
- 4 failures are two small faults of the product, both older than this release: a text field is covered by 3 to 5
  pixels of the ask box after Tab at 200 % text, and Pocket's "Paired." message stays while a mouse rests on it.
- Nothing ran on Safari itself. 40 of the older failures were assigned by their identical message, not run again.

The decisions D-C1 to D-C13 were answered on 2026-12-30 ([Decisions waiting for you](#decisions-waiting-for-you)).

### The five-night run, armed and stopped

- **Prepared, 2026-12-30.** A test install with its own home, profile, project folders and services. A first set of sealed
  requests was set aside unrun: its author had been told to write every folder as a full path, which is not how people
  ask. A second set of 45 was sealed in plain wording.
- **Armed, 2026-12-31.** You set the night limit and its cap on the test profile and wrote the D-C1 record yourself. The
  first request was due at 20:30.
- **Stopped, the same afternoon, before any request.** A small trial on a second install, with a real model and the same
  build, gave 24 everyday requests. Three were reported done and checked although the new folder was in the wrong place,
  and ten were refused as "not found". Only one ended right and checked. You chose to
  stop the run and repair this first.
- **The repair is in 1.1.7** (commit `27a9ca87`). What it changes, how it was tested and what it still gets wrong is in
  [the limitations of acting](../nervous/LIMITATIONS.md). It measures no learning.
- **What is left of that arming.** Its seal is a record only: it names the build from before the repair, and a new build
  needs a new seal. Its addendum to the registration is not on `main`. The second set was never run, and stays sealed and unread.
- **Next.** The run waits for the four follow-ups ([your decisions of 2027-01-01](#decisions-waiting-for-you)). Then it
  needs a new frozen build, a new addendum, a new seal and a new D-C1 record from you.

## Research references

The directive names four papers for comparing designs: [SkillCraft](https://arxiv.org/abs/2603.00718),
[SkillLearnBench](https://arxiv.org/abs/2604.20087), [Hyperagents](https://arxiv.org/abs/2603.19461) and [Are
Self-Evolving Agents Continual Learners?](https://arxiv.org/abs/2610.25858). They were read by an AI on 2026-12-28.
The reading notes are from the review record of this programme, not in the repository. Each choice below was found
in the code or the registration. The code does not name the papers, so the link to a paper rests on those notes.

| Paper | Choice it speaks for | Where it is |
|---|---|---|
| SkillCraft | Joined skills stay shallow: 2 to 4 parts, none itself joined | `src/neuroscifi/nervous/compose.py:5`, `src/neuroscifi/nervous/compose.py:49` |
| SkillCraft | Parts are pinned to a version; the whole is tried as one | `src/neuroscifi/nervous/compose.py:8` |
| SkillLearnBench | No change of method on self-assessment alone | `src/neuroscifi/instance/learning_gate.py:214` |
| SkillLearnBench | The way in use runs twice, to measure chance | `src/neuroscifi/growth/loop.py:280` |
| Hyperagents | Copies A to D, each assessed from a fresh skill library | `PREREGISTRATION.md`, section 11 |
| Continual Learners | Fixes and breaks are counted case by case | `src/neuroscifi/growth/loop.py:313` |
| Continual Learners | A review also tries other skills of the same place | `src/neuroscifi/nervous/learn.py:636` |

The copies of the Hyperagents row were designed and not run. The last row is narrower than the paper's advice: a
review looks at skills in the same place, not at every kind of task.

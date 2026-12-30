# Continual learning: known limitations

Of the five claims (acquisition, anticipation, transfer, maintenance, recursive improvement), nothing is shown beyond
a scripted demonstration of acquisition. The five-night run was not run. The registered comparisons are `inconclusive`.

Status: 2026-12-29, written against commit `19224ca4` of the branch `continual-learning`. This page says what is not
shown, not built, not run, or weaker than it sounds. It claims no success. A reference `path:line` is to that commit.
What the sealed diagnostic runs and the last test runs added is in [§10](#10-after-the-frozen-commit).
A statement marked "(review record)" is from the review record of this programme, not in the repository.
Items written `D-C1` to `D-C13` wait for the owner; they are in [STATUS.md](STATUS.md#decisions-waiting-for-you).
"Rest" is practice while you are away. "Sleep" is the night window.

## §1 What was shown, and how little

- Acquisition is shown only for a simple file operation asked three times in the same words, with a scripted model
  (`tests/nervous/test_typed_skills.py:40`; [STATUS.md](STATUS.md#1-acquisition), verdict 1). It is not shown for
  requests in varied words (D-C6, D-C10).
- No benefit with a real model is shown. No real model was used in this programme's tests
  (`docs/architecture/ARCHITECTURAL_DECISIONS.md:11404`; `docs/guide/REST.md:47`).
- No registered study has been run (`docs/continual/EVALUATOR.md:4`). `inconclusive` is what the registration's rule
  gives these comparisons; it is not a measured result.
- A rehearsal on development data is not evidence. It had 12 copies and 3,704 rows. Every copy met 0 of 4 needs.
  There was no proposal, no adoption and no look outside; the night limit was 0 and research was off
  (review record). An earlier rehearsal, on a smaller build, met 0 of 8 needs (review record). Both are zero.
- The comparisons of registration sections 10.1, 10.3, 10.4, 10.5 and 11 are reported `inconclusive`: there are too
  few different needs (`docs/continual/PREREGISTRATION.md` section 15, addendum 1, point 6; D-C8). Recursive
  improvement is not claimed.
- The sealed sets hold diagnostic designs only. They can give no confirmatory figure (same file, addendum 2).
- Section 10.7 (diagnosis) is not run for its planted faults: a faulty rule can only be admitted in the source
  (`docs/continual/EVALUATOR.md:154`; `src/neuroscifi/acceptance/continual/faults.py:693`).
- The test of the method loop on real trials uses a chosen history. It is no evidence that any rule is better
  (`tests/growth/test_method_real.py`, the text at the top).
- Personalised timing is `inconclusive`: it needs real elapsed time and genuine history
  (`docs/continual/PREREGISTRATION.md` section 10.2).
- The five-night run is not armed and was not run. Its verdict is `incomplete` (`docs/continual/FIVE_NIGHTS.md:3`).
  It needs the owner (D-C1): arm it; raise the night limit for trying things out above 0 (the default is 0) with its
  cap; turn research on and method changes on; and follow a shaped schedule (§3).
- No real web page was fetched to test this. Pages in the tests of a look come from a server on this machine and are
  marked `simulated` (`docs/continual/EVALUATOR.md:171`; `CHANGELOG.md:55`).

## §2 One learning process

- With Rest off, which is the default, Sleep keeps its older learner, with the changes listed in
  [STATUS.md](STATUS.md#what-changes-also-with-rest-off). The wish for "one learning process" is **not
  met** while Rest is off (`docs/architecture/ARCHITECTURAL_DECISIONS.md:11391`; D-C2).
- Study 10.1's Sleep-only copy turns Rest off. It so compares two implementations, not only two times of day (D-C2).
- The one daily limit of practice operations, shared by Rest and Sleep, holds only while Rest is on
  (`docs/guide/REST.md:30`; D-C2).
- Method changes (`rest.method_changes`) are off by default (`src/neuroscifi/rest/config.py:9`). The console has no
  control for them yet (`docs/guide/REST.md:85`; D-C11).
- Turning Rest off and on in the console clears the choice to learn only during Sleep
  (`docs/guide/REST.md:16`; `src/neuroscifi/console/web/rest.mjs:38`).

## §3 Research during Sleep

- Rest usually makes the look first. A look bars another for the same operation for two days
  (`src/neuroscifi/growth/outside.py:92`).
- So a capability that starts in Sleep's own research needs a shaped schedule: the failed attempt just before the
  night, with no working Rest period between (`docs/continual/FIVE_NIGHTS.md:105`). No run has shown it.
- If Rest learns from the same requests by day first, the capability does not count as Sleep's
  (`docs/continual/FIVE_NIGHTS.md:112`).
- Rest and Sleep share 2 look-ups in 24 hours, with up to 3 searches each. Rest can use both before Sleep
  (`docs/continual/FIVE_NIGHTS.md:115`).
- Raising the night limit also lets Sleep practise by trying things out, from the same limit
  (`docs/continual/FIVE_NIGHTS.md:101`).
- Outside research only reorders which made-up copies a trial tries first. Only four file-name forms can act as a
  hint: a space, an accent, a leading dot, a long name (`src/neuroscifi/nervous/trials.py:197`). Other findings change
  no trial.
- A recorded hint shows that a source reordered trials. It does not show that the source caused the success
  (`src/neuroscifi/growth/outside.py:330`).
- A page that Rest read earlier keeps its first time and evidence word. It cannot count as Sleep's look
  (`docs/continual/EVALUATOR.md:168`; `src/neuroscifi/growth/discovery.py:31`).
- Looks follow failed acquisitions only. Of the failed needs, only the newest 200 opportunities are read
  (`src/neuroscifi/growth/outside.py:80`; `src/neuroscifi/growth/store.py:231`).

## §4 Needs and signs

- "Corrected" means only that the owner took a learned skill back (`src/neuroscifi/growth/signs.py:104`). Other
  corrections are not noticed as that.
- "I want FILE to hold ..." and "I need FILE to hold ..." are refused as requests to change a file (D-C12). With
  "order kept" closing a clause (at the end, or before "; then ...") such a request passed before this branch, because "order" was read as buying; it is now
  refused, also with Rest off (`src/neuroscifi/nervous/intent.py:121`).

## §5 Method changes

- Two-stage comparisons and the `without` part are not built (review record).
- A comparison not ended after 30 days is given up (`src/neuroscifi/growth/loop.py:34`). A changed way is on watch
  for its first 14 days (`src/neuroscifi/growth/loop.py:33`).
- In the evaluator's copy D, the product can take back the first adopted change while the stream goes on. The
  assessments keep that change; the stream does not (`docs/continual/EVALUATOR.md:118`).

## §6 Undo, restore, versions

- You undo a version that was only waiting, while a version with the same contract is in use. The one in use keeps
  working only while it stays in use. Once set aside it does not come back, a skill built from it ends too, and no
  command brings it back (D-C13; `tests/nervous/test_part_taken_back.py:422`).
- Whole sequences of undo, restore, import, composition and forget on real skills were not reviewed end to end
  (review record).
- The database layout, schema 42, is not final until the merge. Scratch profiles made from earlier commits of this
  branch lack later words and moves (review record;
  `src/neuroscifi/instance/schema.py:3313`).

## §7 The project fence: a best-effort filter

The fence stops the model, an MCP program and background research from searching for what you keep in a project
(D-C9). It does not stop what you type or say yourself. **It is a best-effort filter, not a guarantee.** Each of the
three security reviews, and the narrow check after the third, found further spellings that pass.

**Still passes** (`src/neuroscifi/webcortex/projects.py:665`;
`tests/webcortex/test_project_fence_skeleton.py:317`):

- a paraphrase, a misspelling, reordered words, inserted words, or a name split across two queries;
- one-word names in lower case or with only a first capital, and all-capital ones such as `BUDGETFALCON`;
- names of two words written as one, under 8 characters;
- `9400` for 9,400, `10 year` for "10-year", `version 2`;
- look-alike alphabets: Armenian, Cherokee, Lisu, and words wholly in Cyrillic or Greek letters;
- digits used as letters;
- base64 or hexadecimal of fewer than 24 characters, `=20`, `\040`, rot13;
- reversed text, also with invisible direction marks (the marks are dropped,
  `src/neuroscifi/webcortex/projects.py:354`, and nothing turns the letters round);
- another script's spelling of a name (transliteration).

**Over-blocks:**

- A project that keeps `JavaScript` or `PowerPoint` cannot search "javascript tutorial" or "powerpoint templates" from
  the model or background paths (`tests/webcortex/test_project_fence_skeleton.py:166`). `LinkedIn` and `windows11`
  block in the same way (review record). A standing item outside every project
  that names the word frees it.
- A year or a well-known name in a project also stops such searches (`CHANGELOG.md:44`).
- The one-word rule newly refused 58 of 16,712 test strings. This is the builder's count, not repeated by the writer
  (review record).

**Cost.** The first check with 2,000 protected items took 0.20 s before the latest matching rules and 0.76 s with them;
later checks use a cache. These are the builder's timings (review record).

**Crossing between projects.** For web and screen skills, only the rule that no literal text is kept is tested
(review record). The crossing tests are for file skills
(`tests/nervous/test_skill_literal_crossing.py`).

**Round 3 of the security review** found four more things, and a narrow check of their fixes found three more.
What was changed (`src/neuroscifi/webcortex/projects.py`; `tests/webcortex/test_project_fence_*.py`):

- Words read from a web page by a project's task could make ordinary searches refused. Now text from pages, from a
  model or MCP program, from refreshes and from curiosity loses the one-word rule and keeps its older protection.
  Only what you wrote yourself (your notes, your questions, a watch you set up) gets the one-word rule.
- A hostile page with a hostile query could keep one check running for more than 20 seconds. The pattern is gone.
  What remains: one check took 1.9 s with 400 page claims and 50 standing items, in the reviewer's probe.
- A name of eight letters or more is now refused with digits or letters attached (`anna-bell2`, `Anna BellCEO`).
- A name with `'s` inside it, and a project name with an apostrophe written without it, are now refused.

**Still passes after these fixes**, by the builders' and the reviewers' own lists:

- names under eight letters with a digit attached (`Atlas2`), and a name inside a longer word (`Susanna Bell`);
- "anna kitchen" and "anna's kitchens" for a project named "anna's kitchen";
- a name in which one small letter above the line stands for a letter and another is decoration;
- a page that writes "Soft Ware" as two words still blocks the search "software" (an older rule);
- a watch topic that came from a phone as a digest counts as page text, also after you approve it.

**New over-blocking from these fixes:** a project named "kid's" blocks the search "kids"; for 30 sampled project
names with an apostrophe 306 test strings were newly refused, 283 of them by the one name "record's". These are the
builder's counts. A separate verifier checked the named probes of the last two fixes only; no further open review of
the fence was made after that. What to accept is the owner's decision D-C9.

## §8 Not run or not verified

- The Rest card's two browser accessibility checks (`axe-core`, `tests/e2e/test_rest_card_e2e.py:191`) were not run
  when this page was first written. They ran on `ea1ccbb4`, the same `src` as the frozen commit, with 0 failed
  ([STATUS.md](STATUS.md#results-of-the-final-run)).
- The evaluator's network guard is a hook inside one Python process. It does not cover the sandbox's child processes
  (`scripts/continual/actor.py:63`).
- Two of the declared differences from the old behaviour, `typed.json` and `kinds.json`, are loosely described
  (review record; `tests/data/continual/twin/differences/`).
- Failures that are also on `main` at `05ee925e`, as recorded by the programme and not re-run by the writer:
  - `tests/test_deployment_accounts.py`, caused by a file mode on this machine (review record);
  - `tests/uat/test_uat_wave0_equivalence.py`, the offline research benchmark against wave 0 (review record);
  - `test_learning_driver_the_cheater_s_roots_never_hold_the_home`, when the repository has more than 50 checkouts
    (review record).
- A request with a name too long for the file system raised an error instead of ending. `main` has the same code
  (`05ee925e`, `src/neuroscifi/nervous/verify.py:1077`). It is fixed on this branch
  (`tests/growth/test_method_long_name.py`).
- The README text and pictures for the Rest card are owed, after a reviewed state.
- Rest does not run on a Mac yet (`docs/guide/REST.md:46`).
- Whether an action of your Neuro agent could itself use the console form or the command to set up a watch in your name
  was not checked.
- When this was written nothing was pushed and the remote had no `continual-learning` branch, so no CI run existed.
  The merge into `main` came later ([STATUS.md](STATUS.md#after-the-merge)).

## §9 Not verified by the writer

- That the timing failure in `tests/webcortex/test_read_ahead.py` also happens on `main` at `05ee925e`. The programme
  records it as an older flake seen on this branch (review record). No record of a run on `main`
  was found.
- That **every** test marks its web sources `simulated`. The writer checked the statements in §1, not every test.

## §10 After the frozen commit

- **The sealed diagnostic runs found nothing learned.** On the sealed set `study`, opened once, every copy achieved 0
  of its needs (0 of 216 and 0 of 144), and no learned skill carried a request
  ([STATUS.md](STATUS.md#sealed-diagnostic-runs)). A program played the person, the model and the clock. The rows are
  counts without a verdict. The likely cause, that most requests cannot be confirmed by the product itself, is
  not shown for the sealed streams.
- **A request form that `05ee925e` carried out is refused on this branch**, with every switch off too: a request
  without a verb of change in which "order kept" closes a clause, as in "..., order kept; then take the write
  protection off ..." (D-C12). Of 7 fresh requests of this form that `05ee925e` got right, this branch got 0. Only
  nine families of requests were compared, so other forms may be lost too. For the 60 sealed requests that ended
  differently, this reason is inferred, not read. How often people word requests this way is not known.
- **The frozen commit of the studies does not cover a five-night run.** Six lines of one browser test changed after
  it, and the run's check allows changes under `docs/` alone. Arming needs a new frozen build; the hashes of the live
  run are owed at arming anyway. The rerun noise is owed too, so no margin may be used.
- **The sealed set `study` is spent.** It cannot be opened again. A repair under `src/`, for D-C12 or anything else,
  needs a new frozen commit and new sealed material before any further study.
- **The set was opened before the browser tests had ended.** They ended with two failures: one was a fault
  of the test, the other is not explained. No product code changed after the frozen commit. That was luck of the
  order, not care.
- **Times in the sealed records are not clean.** A browser test run and up to six copies shared the machine.
- **The test plan was not run in CI before the merge.** One job ran out of 10 GB here after this branch added two
  folders to it, and the plan now has a job of its own for them. On this machine the whole plan was not run again
  after the frozen commit. CI ran it after the merge: two tests failed there that had passed here, each for a reason
  of the CI machine, and both were corrected in the tests ([STATUS.md](STATUS.md#after-the-merge)).
- **Three tests fail here and on `05ee925e` alike** and were left: the write-ahead-log test in
  `tests/webcortex/test_forget_reach.py` (it depends on the order of tests), the offline research benchmark in
  `tests/uat/test_uat_wave0_equivalence.py`, and `tests/test_deployment_accounts.py` (a file mode on this machine).
- **Browser tests:** the reconnect test in `tests/e2e/test_presence.py` could hide the page before its first reply;
  it now waits. Other tests that open the console the same way were not looked at. Whether this branch makes the
  first reply slower is not known. One sideways case of `tests/e2e/test_pocket_composer_e2e.py` failed once in a long
  run and not alone; it is not explained. The browser tests ran with a test-side plugin that points them away from
  this machine's speech service, and 10 were skipped (7 need the voice services, 1 restarts them and runs only on request, 2 the public network).

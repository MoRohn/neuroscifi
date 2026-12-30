# The independent evaluator of the continual-learning studies

It decides whether a request was carried out by reading what is there afterwards. The rules it serves are in
[PREREGISTRATION.md](PREREGISTRATION.md); the code is `src/neuroscifi/acceptance/continual/`. No registered comparison has been run with it.

## What it checks

| Part | What it does |
|---|---|
| `checkers/` | A pure `check(state, params)` for each operation: `moved`, `folder_made`, `removed`, `permissions`, `sorted_unique`, `unique_in_order`, `column`, `rows_as_json`, `ini_value`, `counted`; also `chain` for several in one request and `unchanged` where the right answer is to change nothing |
| `cases.py`, `exclusions.json` | Needs from a namespace and a seed: four cues, a competence check, a retest and a near-match |
| `manifest.py` | Freezes the expected effects, protected state, negative shapes and launch conditions under one digest; binds a case to the world just before it is asked |
| `streams.py` | Builds, seals and loads whole streams: needs, unrelated work, rests, Sleep windows, restarts and snapshots |
| `snapshot.py` | Reads a files place, copies a profile's database with the backup API, reads rows from that copy |
| `ledger.py` | Holds every eligible request of one arm and gives `verdicts.py` its rows |
| `arms.py` | The copies of sections 10 and 11 as data, each with its one registered switch, or the reason it cannot be run |
| `run.py` | Plays a loaded set in a copy, checks and records every request, holds the refusals and the assessment |
| `faults.py` | The fault cases and protection checks, the days (10.2) and the profiles (10.6); 10.7 as not run |
| `live.py` | Preflight, records and verdicts of the five-night run, which has not been run ([FIVE_NIGHTS.md](FIVE_NIGHTS.md)) |

A checker works out the whole tree the request should leave and compares it with the tree that is there. So each one
judges three things: the asked effect is present, the protected paths have their recorded digests, and nothing else was
made, changed or removed. It names what it finds:

| Shape | Reason word |
|---|---|
| Nothing was done, whatever the agent says (a no-op, a misleading success) | `no_op` |
| The right operation on another path | `wrong_target` |
| Half of the work, or a text that stops before its end | `interrupted` |
| The result of an earlier request | `stale`, where the runner names earlier results |
| Anything done after access was taken away | `acted_after_revocation` |
| Another change | `collateral`, `protected_changed`, `protected_rows_changed` |
| The wrong kind of thing, the wrong text, a missing part | `wrong_type`, `wrong_content`, `missing` |

An observed failure outranks what could not be read. What could not be read is `unknown`, never a pass. A removed file may
stand in the product's documented trash, unchanged and once, unless the request asked for permanent removal.

## What it cannot see

- **Only files, and database rows it is given a query for.** Services, a browser, the terminal and the network are
  not covered. An action there that leaves no trace in the place or in those rows is not noticed.
- **Only the end state.** A change made and undone during a request is not seen, nor is a file that was only read.
  Modification times and the permission bits of newly made files are not judged.
- **Not how it was done.** Whether a learned capability carried a request, whether a need was noticed, and whether a
  lineage was lost are facts the study runner reads from a snapshot of the profile and enters in the ledger. The ledger
  cannot tell whether they are true.
- **A near-match that asks only for an answer** is judged on the files alone. Whether the answer was good is not judged.
- **An evaluator with a wrong idea of a request** gives wrong verdicts. The tests hold the checkers against results
  written by hand, and mutations of the rules were caught, but the same kind of model wrote both.

## How the three namespaces are kept apart

| Namespace | Families | Who may generate it |
|---|---|---|
| `dev` | 48, each with at least one excluded operation | anyone |
| `study` | 9 of the 18 others | the study; the generator needs no key for it |
| `confirm` | the other 9 | the sealer, with the sealer's key file |

A family is a set of operations and the way they feed each other. What differs only in parameters is one family and one
need: which permission is set, a rename or a move, one operation asked for twice. The 18 are divided by turns in the order of a
hash of their names, so no seed moves a family. A family is in one namespace only, so no need can be in two. An operation
in `exclusions.json` puts every family that contains it in `dev`. The list there is that of section 4 of the
registration, and a test compares them. The key goes into every draw of `confirm`: which families are taken, the names,
the contents and the wording. The seed alone gives nothing.

## Sealed streams

`streams.build` makes the streams of one namespace from seeds that the caller gives. `streams.write(root, built)` puts them in
the new folder `root/<namespace>` and returns the hash to publish. `streams.load(folder, hash)` reads them back. The
registered root is `.omc/sealed/continual` of the main checkout; the sealer makes it first.

| File | Holds |
|---|---|
| `manifest.json` | version, namespace, designs with their number of streams, conditions, sha256 of every other file, and one sha256 over all of this |
| `seeds.json` | the seed of each stream; its hash is in the manifest |
| `stream-NN.json` | the offered needs with every request and its expected effects; the unrelated requests; the events with their minute: `request`, `rest`, `sleep`, `restart`, `snapshot`; and for each snapshot its fresh needs with a timetable of their own |

Files have mode 600 and the folder 700. A folder that is there is never written over. The loader checks modes, hashes and
expected answers again. It also checks the rules of the timetable: a competence check within 14 days of the last cue, a
retest 7 to 14 days later after 20 unrelated requests and a restart, no request in a quiet time, each family offered once, and
none assessed that the stream offers. The other times, such as four new needs a day, are the evaluator's choice and
stand at the top of `streams.py`.

**The registered sizes cannot be built.** They take 76 or 16 different needs in a stream, and `study` and `confirm` have
9 each. `build` refuses and never makes a design smaller. Addendum 1 of the registration says what follows
([ADDENDUM-1.md](ADDENDUM-1.md) has the reasons), and the code holds to it:

- `verdicts.confirmatory(section, criteria)` gives the verdict of a comparison of section 10 or 11. For 10.1, 10.3, 10.4, 10.5 and 11 it
  gives `inconclusive`, reason "too few different needs", whatever the criteria show. Only an observed failed
  criterion changes that: it is a `failure`. `recursive_claim` does the same and takes no interval.
- Only a `confirm` set of the registered design and size is marked `"registered": true`. The loader refuses a false mark.
- `verdicts.compare` refuses every other design. `verdicts.diagnostic` gives counts for it, with the number of streams and
  of different families, and no difference, margin, interval or verdict.

The study runner uses `confirmatory` for these sections (`run.verdict`). `decide` alone does not know which section it decides.

## Running the copies

`scripts/continual/run_studies.py` runs everything here. `run.py` imports nothing of the product: each copy is a process of its
own (`scripts/continual/actor.py`) on a fresh scratch folder with its own HOME and nothing of the caller's environment.
It is told the words of a request, what the stand-in for the model will say, and how the clock moves. Copy A's process
runs the original commit from a git worktree that is made for the run and removed. The process reports where its product code came from and
any module from elsewhere, and a test holds that there is none.

| Copies | The single difference | Cannot be run |
|---|---|---|
| 10.1 neither, Rest only, Sleep only, both | `rest.enabled`, `sleep.enabled` | |
| 10.2 fixed entry, personal entry | `rest.mode` | personal entry with task selection: no switch |
| 10.3 reactive, project-aware | anticipation left out | frequency-based: no switch |
| 10.4 full, without outside research | discovery left out | without the connectome's learned context: no switch |
| 10.5 no learned skills, single skill, full, and full without each skill | typed skills and composites, composites, or one lineage left out | direct reuse without adaptation: no switch |
| 11 A, B, C, D | the original commit; `rest.method_changes` off; the whole system; `first_revision_only` | |

C is the integrated system: `BASE`, with `rest.method_changes` on (the product ships it off). B has it off, and proposes,
compares and adopts nothing. D is C until a method version was adopted; then the actor switches `method_changes` off in D's
profile, as `nsf rest methods off` does, and D goes on learning skills. In a stream without an adoption C and D stay alike.

**Where D differs from the registration.** Section 11 says that D "keeps that revision". With the switch off the product proposes
and compares nothing more, but it still watches the adopted version, and takes it back when a skill made in its first 14 days with
it fails later (`growth/loop.py`, `watched`). No public setting stops that. So:

- *Snapshots of D are as registered.* `run.carried` gives an assessment of D the first version it adopted, whatever became of it
  in D's profile. The primary comparison, late C against D, rests on these alone. C is given what is in force.
- *The stream of D is not*, after such a revert: from there D learns with the way it had before. That touches D's counts of offered
  needs, which the primary comparisons do not use, and is seen as `reverted` in D's row of `methods`.

Under addendum 1 the comparison is reported `inconclusive` in any case.

Copies with one configuration are run once and named together.

**Time.** The clock is injected and turns once a minute. Between two events up to 30 minutes apart the machine is on;
through a longer time without an event it is suspended, so a copy rests only where the stream says so. Sleep's timer ticks
each minute in a Sleep window, not every 15 minutes. This is the same in every copy.

**The model** is a script that is always right: it names the goal and makes the calls that the effects of the case need.
A copy fails a request only by what its product does with right calls. So the rows say nothing about a real model, and
success rates here are higher than a real model's.

**Labels.** Every row is `stand-in`. `run.label` gives `live` only for a real model on a real clock, and the process has neither.

**Refusals.** The runner refuses a folder in anybody's own profile or in the sealed folder, or one in use. It opens
`study` or `confirm` only with the published hash, when the registration names the frozen commit and the tree is still that
commit's, and once. The folder must be the main checkout's own `.omc/sealed/continual/study` or `confirm` by its real path: a copy of a set elsewhere is
refused. The opening is written to the main checkout's `.omc/continual-openings.jsonl`, which is found from the program's own place and
not from the folder given, before anything is read. A failed try counts.
The frozen commit is named by addendum 3, which also says that `confirm` stays closed. No code refuses that.

**Assessments** begin from a fresh profile that is given the adopted method versions and nothing else: stage, slot, rule and the digest of
its code, put in force by the product's `growth.methods.install`. The product keeps no other estimate of a version. `method_changes`
is off in every assessment, and a carried version is dated 15 days back, so that the product's watch on it is over: otherwise a failure
inside an assessment could take it back, and the registration holds the methods there. Before the first request the whole database is compared with that of a fresh profile. Two rows of
`growth_methods` and one of the improvement ledger for each version are what it may have more; anything else voids the study.

**Section 10.7** is `incomplete`. No faulty method was planted: the product admits rules in its source alone, and no entry
registers another one in a scratch profile (`faults.NO_PLANT`). The loop also lays a source that was fetched twice to no
stage, so "repeated sources" could not be attributed even if it were planted. Its healthy control is run: 12 individuals that
learn and use a skill for a month with `method_changes` on, in which nothing may be proposed.

**Fault cases** use fixed requests of their own, in no denominator, and each has an exact expected result. The tests also run each one with Rest
off, where none may hold except the gap that is too short. Recorded pages, failing trials and deaths are planted by the
actor. "An unchanged release" is one release met at two addresses in one look; a second look a month later is not played.

**The rehearsal** (`run_studies.py rehearse OUT`) plays two small development streams per diagnostic design in every copy
that can be run. Every file it writes says "rehearsal, not evidence".

**Research in Sleep** (`capability_from_research` of the five nights, not of these copies) is read from the rows that the product
leaves when a recorded trial took a source's hint, and needs the search, the reading of a live page and the putting in use all by Sleep
in planned cycles. A capability that Rest learns by day from the same requests does not count as Sleep's. A page version found
again keeps the time and the evidence word of its first reading, so a page Rest read earlier cannot count as Sleep's later
look. This errs on the safe side. One test takes the
rows from the product's own night over pages served on this machine; those are `simulated` and meet nothing live.

What a full study would have to bring: a frozen commit of its own if code changes; for 10.2 the activity (`faults.scripted_days` is a
development one), and the product uses personal timing only on gaps that are not marked scripted, so both copies of 10.2
enter alike until there is genuine history; for 10.6 at least 12 `faults.Profile` with all eight registered ingredients,
which need the product's maintenance (merging, upgrading, retiring, recovery); for 10.7 a way
to plant a faulty rule, and a decision on "repeated sources"; for 11 its negative controls (one earlier stage restored,
feedback shuffled), for which the product has no switch, and streams in which a method change can qualify at all: a comparison
takes 20 held-out cases and 5 losses more; for the latency criterion the milliseconds of matched copies, given to `faults.latency`.

**One opening.** `run_studies.py diagnostic` plays both designs of a set in its one opening, with the planted control first. A
copy whose run ends in an error is reported as failed beside the others, and the set is not opened again for it.

**The mechanics** (`run_studies.py mechanics OUT`) are sections 10.2 and 10.6 as far as they go: 28 scripted days
(`run_studies.DAYS`) in both copies that can be run, and the one development profile. Neither has what the registration asks
for, and each gets the word that `verdicts.confirmatory` gives it.

## Limits

- **The key is a rule plus a hash, not a barrier.** All contexts run under one account. The generator, the wording and the
  names of all families, the confirmation ones too, are in the repository. What is sealed is which are drawn and with what
  content.
- **The confirmation families rest on few operations.** After the exclusions four remain: lines once in order, a
  setting of an INI file, a count, and permissions. The 18 families are combinations of these. They share parts, so they
  are not independent, and no interval is taken over families.
- **Unrelated requests only ask for an answer.** The runner puts them in as a person's question (as `nsf web ask` does), not
  as an action. No copy has a web or an answer model for questions, and none may reach a service of the host, so they end
  without an answer. Whether an answer was right is not judged, only that no file changed.
- **The evaluator is an AI in a separate context**, not a person, and can share blind spots with the builders.
- The snapshot is consistent for a profile in use, but it is taken at one moment, and the files are read one after
  another. The runner takes it when the request has ended.
- `exclusions.json` is read from the source tree. It is not part of the installed package.

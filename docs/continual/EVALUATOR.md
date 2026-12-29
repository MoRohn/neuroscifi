# The independent evaluator of the continual-learning studies

It decides whether a request was carried out by reading what is there afterwards. The rules it serves are in
[PREREGISTRATION.md](PREREGISTRATION.md); the code is `src/neuroscifi/acceptance/continual/`. No study has been run with it.

## What it checks

| Part | What it does |
|---|---|
| `checkers/` | A pure `check(state, params)` for each operation: `moved`, `folder_made`, `removed`, `permissions`, `sorted_unique`, `unique_in_order`, `column`, `rows_as_json`, `ini_value`, `counted`; also `chain` for several in one request and `unchanged` where the right answer is to change nothing |
| `cases.py`, `exclusions.json` | Needs from a namespace and a seed: four cues, a competence check, a retest and a near-match |
| `manifest.py` | Freezes the expected effects, protected state, negative shapes and launch conditions under one digest; binds a case to the world just before it is asked |
| `streams.py` | Builds, seals and loads whole streams: needs, unrelated work, rests, Sleep windows, restarts and snapshots |
| `snapshot.py` | Reads a files place, copies a profile's database with the backup API, reads rows from that copy |
| `ledger.py` | Holds every eligible request of one arm and gives `verdicts.py` its rows |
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

The study runner must use `confirmatory` for these sections. `decide` alone does not know which section it decides.

## Limits

- **The key is a rule plus a hash, not a barrier.** All contexts run under one account. The generator, the wording and the
  names of all families, the confirmation ones too, are in the repository. What is sealed is which are drawn and with what
  content.
- **The confirmation families rest on few operations.** After the exclusions four remain: lines once in order, a
  setting of an INI file, a count, and permissions. The 18 families are combinations of these. They share parts, so they
  are not independent, and no interval is taken over families.
- **Unrelated requests only ask for an answer.** Whether the answer was right is not judged, only that no file changed.
- **The evaluator is an AI in a separate context**, not a person, and can share blind spots with the builders.
- The snapshot is consistent for a profile in use, but it is taken at one moment, and the files are read one after
  another. The runner takes it when the request has ended.
- `exclusions.json` is read from the source tree. It is not part of the installed package.

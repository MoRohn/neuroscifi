# The independent evaluator of the continual-learning studies

It decides whether a request was carried out by reading what is there afterwards. The rules it serves are in
[PREREGISTRATION.md](PREREGISTRATION.md); the code is `src/neuroscifi/acceptance/continual/`. No study has been run with it.

## What it checks

| Part | What it does |
|---|---|
| `checkers/` | A pure `check(state, params)` for each operation: `moved`, `folder_made`, `removed`, `permissions`, `sorted_unique`, `unique_in_order`, `column`, `rows_as_json`, `ini_value`, `counted`; also `chain` for several in one request and `unchanged` where the right answer is to change nothing |
| `cases.py`, `exclusions.json` | Needs from a namespace and a seed: four cues, a competence check, a retest and a near-match |
| `manifest.py` | Freezes the expected effects, protected state, negative shapes and launch conditions under one digest; binds a case to the world just before it is asked |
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
| `dev` | 80, each with at least one excluded operation | anyone |
| `study` | 34 of the 67 others | the study; its seeds are no secret |
| `confirm` | the other 33 | the sealer, with the sealer's key file |

A family is in one namespace only, so no need can be in two. An operation in `exclusions.json` puts every family that
contains it in `dev`. The list there is that of section 4 of the registration, and a test compares them. The key goes into
every draw of `confirm`: which families are taken, the names, the contents and the wording. The seed alone gives
nothing.

## Limits

- **The key is a rule plus a hash, not a barrier.** All contexts run under one account. The generator, the wording and the
  names of all families, the confirmation ones too, are in the repository. What is sealed is which are drawn and with what
  content.
- **The confirmation families rest on few operations.** After the exclusions four remain: lines once in order, a
  setting of an INI file, a count, and permissions in four forms. The 67 families are combinations of these. They share
  parts, so they are less independent than 67 separate tasks, and an interval clustered by family is narrower than it
  should be. The registration also counts parameter variants of one operation as one need; here the four permission
  changes are counted as different operations.
- **The evaluator is an AI in a separate context**, not a person, and can share blind spots with the builders.
- The snapshot is consistent for a profile in use, but it is taken at one moment, and the files are read one after
  another. The runner takes it when the request has ended.
- `exclusions.json` is read from the source tree. It is not part of the installed package.

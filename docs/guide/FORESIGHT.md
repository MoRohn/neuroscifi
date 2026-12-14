# Foresight

> Part of the [NeuroSciFi guide](README.md). Added 2026-12-14 (programme PREDICTIVE). Where it stands, with its
> figures: [status](../foresight/STATUS.md). How it is built: [architecture](../foresight/ARCHITECTURE.md).

Foresight lets your Neuro agent learn from its own past decisions which check to make first, when a familiar shortcut
has stopped being safe, and when to stop and ask you. Before each such decision it writes down what it expects; once
the result is known it marks that expectation as right, wrong or unknown. Over time, and only after you adopt what it
drew from those records, it can change which check it makes first or when it pauses, never what it is allowed to do
or how a result is checked.

## It ships off

Nothing changes until you turn it on. A new or upgraded individual reads `off`, `nsf setup` does not change it, and
with foresight off your Neuro agent acts and researches exactly as before.

## The four modes

| Mode | What it means |
|---|---|
| `off` (the default) | No decision is recorded and nothing drawn from decisions is used. |
| `observe` | Decisions are recorded; nothing drawn from them is used. |
| `shadow` | Decisions are recorded and the version on trial notes what it would have chosen; that changes nothing. |
| `active` | The version in use may change which check is made first or when to pause; permissions, checks and their results never change. |

In `active` with no version in use yet, only the fixed rules (and your corrections) apply: after an update that only the service
acknowledged, read the record back once; never repeat an update whose outcome is uncertain before a reading can
settle it; keep enough of the task's budget for the final check. A version you adopt can add what it learned on top
of these rules: which view to read first, a reader to trust less in one place, a learned procedure to hold back in a
situation where it failed before.

While foresight is not off, the nervous system's idle pass and Sleep (when Sleep is on) turn finished decisions into a
new version and put it on trial. Neither ever puts a version in use: only you do.

## The commands

```sh
nsf nervous foresight status                     # the setting, the versions and how the one on trial compares, your corrections
nsf nervous foresight mode off|observe|shadow|active
nsf nervous foresight adopt VERSION              # put the version on trial in use (its id, fv_..., as status shows it)
nsf nervous foresight rollback                   # stop using the version in use and return to the one before it
nsf nervous foresight forget-correction ID       # delete one of your corrections (its id, fc_..., as status shows it)
```

Each takes `--db DB` (the individual's file; by default the one `nsf setup` made) and `--json` (one JSON object
instead of plain words). On a new individual:

```console
$ nsf nervous foresight status
Foresight is off: no decision is recorded and nothing drawn from decisions is used.
No version yet: nothing has been drawn from decisions.
Corrections you gave: none.
$ nsf nervous foresight mode shadow
Foresight is now in shadow: decisions are recorded and the version on trial notes what it would have chosen; that changes nothing.
$ nsf nervous foresight rollback
nsf nervous foresight: no version is in use, so there is nothing to roll back
```

Once versions exist, `status` gives one line for each version in use, on trial or made ("Version ID: STATE. ASSOC
associations; RECORDS more decisions than the version before it; made WHEN."), then how the version on trial compares
with the decisions it was not drawn from. Until any such decision has ended it says so instead of giving a figure:
"Version ID has not been checked yet: no decision it was not drawn from has ended, so no figure is shown." With
few decisions it adds "Few decisions so far (COUNT): these figures can change a lot." Your corrections are listed by
place, as counts and ids, never with their content.

`adopt` says "Version ID is now in use. It changes a choice only while foresight is active (now: MODE).", and adds "It
was adopted before any decision it was not drawn from had ended." when nothing had checked it. Only the version on
trial can be adopted.

## What you will see

Foresight speaks only from its records. In the report of an action task (and in `nsf nervous explain`), with
foresight on:

- "The service accepted the update; your Neuro agent checked whether the record changed: VIEW shows the change." (or
  "still shows the earlier value", "shows a value that neither the update nor the earlier reading had", "shows
  nothing of the record"; VIEW is the reading tool of the place, as named there; at most four such lines)
- "The record already held that value before the update: nothing was changed."
- "The record already held the value after the update, so your Neuro agent did not repeat it."
- "The two views disagree. Your Neuro agent paused before repeating the update."
- "Whether the update took effect is still uncertain: no view read showed the record."
- "Which view shows the record as it is remains uncertain until you say which view is authoritative here."

When two views of one record disagree after an update the service accepted, the update is not repeated and the task
asks its one question: "Your Neuro agent was asked: OBJECT. The service accepted the update, but two views of the
record disagree (TARGET), so your Neuro agent paused before repeating the update. Which view is authoritative for this
place?" Your answer would apply to that place only: each place keeps its own corrections, and a correction is checked
against later outcomes (`status` shows how often they agreed and disagreed). In this version, answering the question
does not yet store your answer as the place's correction: that link is not built.

In a research report written with foresight active, when the pages read trace back to one announcement, the report's
caution says so: "All three accounts trace back to one announcement. Independent confirmation is still missing." (or,
once an independent source was read, "Three accounts trace back to one announcement. One independent source confirms
it."). Its short form is "Careful: these accounts all trace back to one announcement." Nothing is said about whether
the statement is true. In `shadow` the sentence is kept in the report's monitoring record and not shown.

## What it never does

- **It never changes a permission.** Foresight's own package cannot reach the nervous system, where grants live, and
  every extra reading it asks for goes through the same one check of your grant as any other step.
- **It never calls something checked that was not.** An extra reading never rewrites how a step was verified, and a
  research report keeps every claim's label.
- **It never adopts its own learning.** Consolidation makes versions and puts them on trial; only
  `nsf nervous foresight adopt` puts one in use, and nothing in setup or in the other commands sets the mode.
- **It never counts its own echoes as evidence.** Outcomes from internal read-backs, replays or examples it made
  itself are kept apart and never count as a result in the world.

## How to undo

- `nsf nervous foresight rollback`: the version in use is rolled back and the one it replaced is used again (or none,
  and nothing drawn from decisions is used). A restore of a checkpoint never undoes a rollback.
- `nsf nervous foresight mode off` (nothing recorded or used) or `observe` (recorded, nothing used).
- `nsf nervous foresight forget-correction ID`: one correction goes; a restore never brings it back.
- Forgetting a task, an action episode or a source (`nsf forget`) takes the decision records that name it.

## What is known not to work yet

- **Measured on a stand-in model only.** Every figure so far comes from a rule-based stand-in for the model on
  development tasks, labelled development, exploratory, not evidence; no run with a live model has been made. The
  figures, and the decision on each learned part, are in [status](../foresight/STATUS.md).
- **No service procedure can be learned on this tree.** A service call's arguments are text the model writes, and
  only their length is recorded, so induction stops before a service skill exists; a service skill could also only
  be checked by replay. A skill's learned exceptions are therefore tested with file and terminal skills.
- **Transfer between acting and research is not shown beyond the fixed rule.** With source experience made
  synthetically, research reached the independent page as soon with the fixed rule alone as with experience carried
  over from acting, so the carried-over experience added nothing measurable.
- **The research rule is hand-written.** Whether pages share one origin is decided by English word patterns
  (announcement words, reporting verbs, words for a first-hand check), tested on invented pages of fictional
  companies.
- **The claim label and the new sentence can disagree.** When every account traces back to one announcement, the
  claim's label still reads "supported" while the new sentence says independent confirmation is still missing.
- **Your answer to the two-views question is not stored yet** (above); the evaluator records corrections directly.
- **Some controls have no command.** Turning off one learned part (`instinct`, `intuition`, `deliberation`, `reflex`,
  `ego`, `correction`), replaying one decision without what was learned, and forgetting everything foresight holds
  about one place exist as code the evaluator and the tests use, not as owner commands.
- **Records are not removed by age.** A decision record stays until what it names is forgotten.

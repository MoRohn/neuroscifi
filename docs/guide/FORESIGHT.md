# Foresight

> Part of the [NeuroSciFi guide](README.md). Added 2026-12-14 (programme PREDICTIVE). Where it stands, with its
> figures: [status](../foresight/STATUS.md). How it is built: [architecture](../foresight/ARCHITECTURE.md).

Foresight is built to let your Neuro agent learn from its own past decisions which check to make first, when a
familiar shortcut has stopped being safe, and when to stop and ask you. Before each such decision it writes down what
it expects; once the result is known it marks that expectation as right, wrong or unknown. Only after you adopt what it
drew from those records can that change which check it makes first or when it pauses, never what it is allowed to do.
In the runs measured so far (a stand-in model on development tasks), what it learned changed only which view it read
first after an update, and never whether a task succeeded: what changed outcomes were its fixed rules and your
corrections.

## It ships off

Nothing changes until you turn it on. A new or upgraded individual reads `off`, and `nsf setup` does not change it.
With foresight off your Neuro agent acts and researches as before, apart from a few changes made alongside it that do
not depend on the setting (a learned procedure may now be drawn from a service step whose task was checked
independently; tool titles are kept; the database gains foresight's tables): ADR-147 lists them.

## The four modes

| Mode | What it means |
|---|---|
| `off` (the default) | No decision is recorded and nothing drawn from decisions is used. |
| `observe` | Decisions are recorded; nothing drawn from them is used. |
| `shadow` | Decisions are recorded and the version on trial notes what it would have chosen; that changes nothing. |
| `active` | The fixed rules act, your correction of a place chooses which view the final check reads there, and the version in use may change which view is read first or when to pause. An update the readings show did not land is made once more. Permissions and the words a check gives its result never change. |

In `active` with no version in use yet, only the fixed rules (and your corrections) apply: after an update that only the service
acknowledged, read the record back once; never repeat an update whose outcome is uncertain before a reading can
settle it; treat an update as not landed only on the view you named for the place or when every view agrees, and then
make it once more; keep enough of the task's budget for the final check. A version you adopt can add what it learned on top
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
- "The update did not land: the record still showed the earlier value."
- "Your Neuro agent made the update once more because the first one did not land."
- "The record the request names was not the one read before the work began, so your Neuro agent read the record
  again before acting."
- "The record already held the value after the update, so your Neuro agent did not repeat the update."
- "The two views disagree. Your Neuro agent paused before repeating the update."
- "Whether the update took effect is still uncertain: no view read showed the record."
- "Which view shows the record as it is remains uncertain until you say which view is authoritative here."

While it reads the record back after an update only the service acknowledged, the activity line says: "The service
accepted the update. I'm checking whether the record changed."

When two views of one record disagree after an update the service accepted, the update is not repeated and the task
asks its one question, for example: "Your Neuro agent was asked: OBJECT. The service accepted the update, but two
views of the record disagree, so your Neuro agent paused before repeating the update. The usual view, “VIEW”, still
shows the earlier value; one view, “VIEW”, shows the change. Which one is right for this place? Answer with one of:
“VIEW” or “VIEW”." Each view is named by what the service calls it (its title, else the first sentence of its
description), and the values it showed are given in the record's own field words.

Your answer IS stored, as the correction for that place: an answer that names exactly one of the offered views makes
that view the place's authoritative view (in `active`, the final check of a task there reads it); an answer that names
none of them, or more than one, stores nothing. Each place keeps its own corrections, and a correction is checked
against later outcomes (`status` shows how often they agreed and disagreed).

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
- `nsf nervous foresight forget-place PLACE`: everything foresight holds for one place (as its grant names it: a
  folder, a server or a domain) goes: its decision records, your corrections there and what was learned there.
  Revoking a grant alone does not forget the place.
- Forgetting a task, an action episode or a source (`nsf forget`) takes the decision records that name it.

## What is known not to work yet

- **Measured on a stand-in model only.** Every figure so far comes from a rule-based stand-in for the model on
  development tasks, labelled development, exploratory, not evidence; no run with a live model has been made. The
  figures, and the decision on each learned part, are in [status](../foresight/STATUS.md).
- **No service procedure can be learned on this tree.** A service call's arguments are text the model writes, and
  only their length is recorded, so induction stops before a service skill exists; a service skill could also only
  be checked by replay. A skill's learned exceptions are therefore tested with file and terminal skills.
- **Transfer between acting and research is not shown.** Before the repairs, the association carried over from real
  action records made research read the independent page sooner, but so did the same records with their outcomes
  shuffled, and so did the fixed rule alone. Since the repairs, shuffled outcomes no longer move anything, but neither
  do the true ones: your Neuro agent's own read-backs no longer count as shared evidence, and what is left is too
  thin to beat the rate known without the cue.
- **The research rule is hand-written.** Whether pages share one origin is decided by English word patterns
  (announcement words, reporting verbs, words for a first-hand check), tested on invented pages of fictional
  companies.
- **The claim label and the new sentence can disagree.** When every account traces back to one announcement, the
  claim's label still reads "supported" while the new sentence says independent confirmation is still missing.
- **What it learns has not made a task succeed.** Before the repairs of 2026-12-14 nothing learned changed a choice.
  Since then, in a second look on fresh tasks, learning changed which view was read first in 27 decisions of 272
  tasks; the tasks that succeeded were the same as with the fixed rules alone (144 of 272), the extra readings cost
  about 1 % more operations, and the lookahead (`deliberation`) lost one task. In `active`, expect the fixed rules
  plus your corrections; expect nothing more from a version you adopt.
- **The registered comparison measured older code.** The reviews' defects (an update that was not an edit could be
  called "not landed"; your answer was matched by a part of a view's name) were fixed after it; the second look
  measured the fixed code.
- **The fixed rules cost readings.** With them, an action task made about 6.5 operations instead of 5.9 on the
  stand-in model.
- **Some controls have no command.** Turning off one learned part (`instinct`, `intuition`, `deliberation`, `reflex`,
  `ego`, `correction`) and replaying one decision without what was learned exist as code the evaluator and the tests
  use, not as owner commands. `nsf nervous foresight mode active --explore RATE` (0 to 0.25, 0 by default) makes that
  share of after-update decisions read the other view first so the order can be learned; it was 0 in every measured
  run.
- **Records are not removed by age.** A decision record stays until what it names is forgotten.

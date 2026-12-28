# Schema versions, upgrades and imports

## 1. How the instance database is versioned

The instance database (one SQLite file per individual) stores its schema version in `PRAGMA user_version`. The software holds an append-only list of migrations in `src/neuroscifi/instance/schema.py`; the current schema version is the length of that list (42 with the tables of growth and Rest, the daily count of trial operations and the skill reviews, and `nervous_skills` with the state `quarantined`; 41 with a grant made or removed on the console's Allowed places page, `owner_console`; 40 with what a person told about themselves, dialogue_facts; 39 with conversation's tables, 29 to 38 described below; 28 with the learning cycle's record; 27 with the tables of Sleep; 26 with a forward test's decided result kept while it waits, the close reason `applied` and the refusal of a replace over an MCS record; 25 with the forward test's pause bit, the index of the holds in force and the words of Correction 48; 24 with the actor of a profile revision and the new fixed words of the Metaplastic Cognitive System; 23 with its remaining tables; 22 with its first tables; 21 with OMNIMIND's form outcomes; 20 with its artifact store; 19 before it; 13 in 0.7.0).

- **Forward only.** Opening an instance with `nsf` applies every pending migration in order, each in one transaction that also sets `user_version`. The version is read again under the write lock, so two processes opening an old file at once apply each migration once; a migration that fails is rolled back. There are no down-migrations. A released migration is never edited; changes arrive as a new migration.
- **Newer than the software is refused.** If `user_version` is greater than the software's version, the command stops with "Instance schema N is newer than this software (M)" and changes nothing. Do not run older software on a database an upgrade has opened.
- Because any `nsf` command that opens the database can migrate it, the first command after installing new software is the upgrade. Plan it; do not let the nightly timer or the console be the first thing to touch it.

Read the version with `sqlite3 /var/lib/neuroscifi/instance.sqlite 'PRAGMA user_version'` if the sqlite3 tool is installed *(not part of the project)*.

**Version 14 (consolidation, ADR-044).** It adds one empty table, `evidence_consolidated`, with four indexes (by epoch and seq, the tallies, the copies of a sample with their readings, by root), and an index on the tombstones by epoch and seq. A file that was opened by an earlier build of this unreleased version is brought to this set of indexes when it is next opened. No existing row is changed; building the tombstone index reads every tombstone once (well under a second for a million). What changes is the next sweep: with the default setting, an expiring learning event leaves a consolidated reading instead of nothing (RUNBOOK section 6). An individual upgraded from 0.7.0 has no `consolidation` setting saved and gets the default, on. To keep the 0.7.0 meaning of expiry, run `nsfs config --no-consolidation` as the first command after the upgrade, with the services still stopped: `nsf config` is the one instance command besides `nsf sweep` that does not expire due evidence before it runs, so the setting is in place before the first sweep (a test does exactly this on a version-13 file whose events are all past their lifetime). A checkpoint restored later keeps the setting of the file it is restored from, whatever the archive held. 0.7.0 software refuses a version-14 file.

**Version 15 (forgetting reaches what was left behind, ADR-048).** It adds one empty table, `forgotten_scopes`
(the instance-salted digest and kind of a camera or partner name forgotten while the other channel still holds the
name), and replaces the graph identity trigger so that exactly one update of an invalidated revision is allowed: its
weights erased and the digest of its weights set to `erased` when `forget_dataset` removes the data it learned from.
Every other change to a revision's identity is refused as before, a new trigger keeps an erased revision
invalidated, and another refuses deleting a revision (which also refuses INSERT OR REPLACE over one). Nothing is
written to existing rows by the migration. The first writable open after it finishes, once, the forgets of datasets
an earlier version made, which kept the weights learned from them (logged as dataset deletions with `by: upgrade`;
valid checkpoints become stale, as after any forget): plan the checkpoint rebuild after the upgrade. A file that a
development build of version 15 migrated (an identity trigger without the `erased` digest, no delete trigger) gets
the three triggers of the release at its next writable open (`schema.ensure_triggers`, as `ensure_indexes` does for
14); a step at open that a check of the file refuses is logged and tried again at the next open, never failing it.

**Version 16 (which consolidated readings may be a later copy of a sample, ADR-044).** It adds a column `copied` to
`evidence_consolidated`, a partial index of the flagged readings and three triggers, and flags each reading already
held that has an earlier reading of the same sample (one indexed lookup per reading with a sample id, once: about a
second per million). Nothing else is written; no reading is added, removed or changed in what it says. A belief
computation then finds the samples recorded more than once from the flagged readings instead of grouping every
reading of the epoch by sample on every read. Software of an earlier schema refuses a version-16 file; rollback is the owner's own
copy taken before the upgrade (section 2, \"Rollback\").

**Version 17 (the imagined store, ADR-049).** It adds three empty tables: `imagined` (content the system produced
itself that is not evidence: simulations, speculations, model-written inferences), `imagined_refs` (what each record
was derived from or what its outcome names) and `imagined_forgotten` (payload-free tombstones), with their indexes
and triggers, and on fifteen evidence-side tables (evidence, consolidated readings, belief revisions, tasks, events,
web sources, claims, claim links, knowledge, mentions, hypotheses, predictions, feedback, voice segments, monitors) a
pair of triggers that refuse an id of the form `imagined:` plus 32 hex digits in a reference column (free text is
never tested). No existing row is read or written; the migration takes milliseconds. Version 17 was amended twice
before release: a file migrated by either earlier build gets the current triggers, `imagined_refs.observed` and the
tombstone index at its next open, in one short transaction (`schema.ensure_triggers`; a second process opening it at
the same moment waits and finds it done); records observed under the first build are removed in that transaction,
each with a tombstone and one deletion-log row (kind `imagined`), as their outcomes kept text no forget reached. The
store stays empty until a mechanism writes to it; at the defaults nothing does (Wave 1: scenario records with
`imagine_scenarios` on, `nsf imagine ... --keep` when the owner asks, a reflection's model summary with
`reflection_model_summary` on). Two settings come with it,
`max_imagined_rows` (1000) and `imagined_lifetime_seconds` (7 days), changeable with `nsf config
--max-imagined-rows N` and `--imagined-lifetime-days D`; a file saved by older software reads them as these
defaults. `nsf imagined list` shows what is held. Software of an earlier schema refuses a version-17 file; rollback is
the owner's own copy taken before the upgrade (section 2, \"Rollback\").

**Version 18 (knowledge that knows what it rests on, ADR-055).** It adds five empty tables: `web_hypothesis_details`
(the assumptions, counter-evidence, expected information gain, cost and revision record of each hypothesis recorded
after the upgrade; older hypotheses get none), `web_premises` (what a knowledge item or hypothesis rests on; a CHECK
refuses an imagined id), `web_rechecks` ("to re-check" marks; a mark changes no belief), `web_reflections` (reflection
reports) and `improvement_ledger` (append-only: a trigger refuses an update), with their indexes. `IF NOT EXISTS`
throughout, so the migration can run again on a file that already holds these objects. No existing row is read or
written; the migration takes milliseconds. Forgetting covers the new rows (`governance._premise_cascade` in the web
forget and in a restore's replay). The settings that write to them are WebConfig switches: `hypothesis_fields` and
`premise_recheck` on (records only), `idle_recheck`, `hypothesis_abandon` and `reflection` off, `strategy_selection`
"gate" (off until a promotion passes the gate). The improvement ledger also refuses a DELETE (trigger
`improvement_ledger_no_delete`, added to version 18 before release after the Wave 1 review, S7): a file migrated by
18's first build gets that trigger at its next open (`schema.ensure_triggers`, `_TRIGGERS_18`). Software of an earlier
schema refuses a version-18 file; rollback is the owner's own copy taken before the upgrade (section 2, \"Rollback\").

**Version 19 (an index for reads by kind and time, Wave 1 review A2/A3).** One statement: `CREATE INDEX IF NOT
EXISTS web_events_kind_time ON web_events(kind, created_at)`. It changes no row; building it reads `web_events` once
(milliseconds on a small file; proportional to the number of web events on a large one). It serves Presence's
predictions and findings, the selective broadcast's hourly count, the autonomy windows and the self-description's
decision reads (measured: Presence derive at 500,000 web events 41.15 → 0.15 ms; one more index costs about 10 % per
web-event insert, 5.39 → 5.94 µs; `genesis_fix1a.json`). No setting comes with it and nothing changes at the defaults.
Software of an earlier schema refuses a version-19 file; rollback is the owner's own copy taken before the upgrade (section 2, \"Rollback\").

**Version 20 (the artifact store's index, OMNIMIND lane A, ADR-071).** Five tables, IF NOT EXISTS throughout:
`artifacts`, `artifact_links`, `artifact_events` (append-only by trigger), `artifact_forgotten` (tombstones) and
`artifact_gaps`, plus, on every reference column ADR-049 protects, triggers that refuse an artifact id
(`schema.NO_ARTIFACT_TRIGGERS`). It reads and writes no existing row; it takes milliseconds. The bytes are not in the
file: they live in `<stem>.artifacts.sqlite` beside it, which a restore rebuilds for the copy (since v1 from the checkpoint itself, which holds the bytes its index rows name; before v1 no checkpoint held them).
Nothing writes to the tables unless the owner runs `nsf artifact add`. Software of an earlier schema refuses a
version-20 file; rollback is the owner's own copy taken before the upgrade (section 2, \"Rollback\").

**Version 21 (the outcomes of made forms, OMNIMIND lane L, ADR-078).** One table, `form_outcomes`, with two indexes and
three triggers (a row names a made artifact the file holds; a row is never rewritten; a row goes when its artifact's
row is deleted), IF NOT EXISTS throughout. It reads and writes no existing row; it takes milliseconds. Nothing writes
to it unless the owner sets `nsf config --form-learning record` (or `apply`; `nsf setup` sets `record`, ADR-083) and
gives a reaction, or a production records a check verdict. Software of an earlier schema refuses a version-21 file; rollback is the owner's own copy taken before
the upgrade (section 2, \"Rollback\").

**Version 22 (the Metaplastic Cognitive System, Wave 1; docs/mcs/ARCHITECTURE.md sections 3 and 14).** Two tables,
IF NOT EXISTS throughout: `mcs_predictions` (the predictions that have a real later outcome and no other home: a
change alarm or an epoch match the executive asks the owner about, written only with the owner's `mcs_observe` on)
and `mcs_refs` (what each of them names: an epoch's digest, a question's id, a reading's position), with their indexes
and triggers: what is issued is never rewritten and the outcome is filled once, by the database; no column holds a
scope, epoch or partner name (only instance-salted digests); the JSON columns hold numbers, booleans and fixed words
only; and the reference columns refuse an imagined record's or an artifact's id as the evidence side does. Every
forget, the sweep and a restore's replay delete the rows that what they removed leaves unsupported
(`mcs.lineage`). It reads and writes no existing row; it takes milliseconds. One setting comes with it, `mcs_observe`
(off; a damaged value reads as off and `nsf config` names it; a restore carries the live value), and nothing writes to
the tables while it is off: with every MCS setting off the individual computes what the same software computes
without MCS.

**Version 23 (the Metaplastic Cognitive System, Wave 4; docs/mcs/ARCHITECTURE.md sections 3 and 14).** Five tables,
IF NOT EXISTS throughout, all empty until the owner turns the mechanism on, which no command of this version does:
`mcs_deficiencies`, `mcs_proposals`, `mcs_profiles`, `mcs_holds` and `mcs_counts`, with their indexes and triggers.
No column holds a scope, epoch or partner name (only instance-salted digests); the JSON columns hold a fixed list
of keys each, checked by the database, and none holds a number derived from another scope; close reasons and hold
reasons are fixed words. Every text column refuses a NUL byte and anything that is not text. Version 23 also
repairs the shape checks of the two version-22 tables (`mcs_predictions`, `mcs_refs`) with three added triggers:
they had accepted text with a NUL byte in it. Every forget, the sweep and a restore's replay delete the rows that
what they removed leaves unsupported. It reads and rewrites no existing row; it takes milliseconds. One setting comes with it,
`mcs_plasticity` (off, shadow or propose; default off; "apply" is refused; a damaged value reads as off and
`nsf config` names it; a restore carries the live value). No command of this version sets it. Software at schema 22
refuses a version-23 file ("Instance schema 23 is newer than this software"); rollback is the owner's own copy taken
before the upgrade (section 2, "Rollback").

**The safety copy is taken before version 23 too.** A file older than 22 gets the copy described below at version
21 and is then brought to 23. The software takes the same pre-migration copy before applying version 23 to a file at version 22.
It is the same copy, with the same lock, the same message and the same two ways forward when it cannot be saved.
A checkpoint's in-progress marker is removed only after the write that registers the checkpoint has been
committed, so a process killed in between never leaves an unmarked, unregistered copy of the individual.
The way back that lasts is, as for every upgrade, your own copy from step 1 of section 2.

**The safety copy before version 22.** The first time this software opens an existing individual older than version 22, it
brings the file to version 21, takes a checkpoint of it as it then is (into the usual `<stem>.checkpoints` folder,
registered like any other), and only then applies versions 22 and 23, all under one lock, so that however many processes
open the file at once (console, Pocket bridge, a command) exactly one copy is taken and the others find the file
migrated. The lock is a `flock` on a file in that folder, which may not hold between machines on a network
filesystem: during an upgrade, only one machine opens the individual. It says on stderr, before it starts, that a safety copy is being saved and that this can take a while for a
large individual (about half a minute per GB); and, when it is saved, where it is and how long it lasts. No copy is
taken for a file that holds only what `nsf init` wrote: its identity, its settings as chosen at `nsf init`, the
scoring rules it was born with and its state counter, and no other row (no epoch, reading, question, research,
conversation, artifact, imagined record, changed setting or anything else). If the copy cannot be saved (not enough
room for a copy plus the free-space reserve, a folder that cannot be written, a file where the folder should be, a
disk error) version 22 is not applied and the command stops with one sentence saying what is wrong and naming both
ways forward: fix that, or repeat the command with `NSF_MIGRATE_WITHOUT_CHECKPOINT=1` (exactly `1`) to upgrade without
it; an upgrade made that way says so on stderr. Use the variable for that one command only: never put it in
`/etc/neuroscifi/neuroscifi.env` or another service environment, where every later upgrade would skip its safety copy
without anyone reading the warning.

**This safety copy is short-lived.** It is an ordinary checkpoint, so the first sweep that expires anything (every
command sweeps) or the first forget marks it stale, and the nightly job (`neuroscifi-checkpoint.service`: `nsf
checkpoint rebuild`) deletes it the following night; even with nothing expiring or forgotten, the nightly job keeps
only the seven newest checkpoints, so it is gone after a week. It cannot be kept longer: a stale archive must go, or a
forgotten thing would survive in it. It covers an upgrade that fails in its first hours; **the lasting way back is
your own copy of the file from before the upgrade** (section 2, step 1).

**What rollback means here:** software of schema 21 or earlier refuses a version-22 file ("Instance schema 22 is newer
than this software (21)"), and an archive restored by this software is migrated as it is restored. Going back
therefore means installing the earlier software and putting back, with it, your own copy from before the upgrade (or,
while it still exists, the safety copy: `nsf archive unpack` on its archive file); what was recorded after that copy
is not in it. With every MCS setting off, an individual computes what the same software computes without MCS; it is
not the earlier software, and the earlier software cannot open the file.

**Version 24 (the Metaplastic Cognitive System, Wave 4).** `mcs_profiles` gains the column `by`: who wrote each
revision (owner, sentinel or lifecycle). A revision written before this version reads as `owner`, and every new
revision must say who wrote it. The owner's reasons for rejecting a proposal (not_now, wrong_value,
do_not_change_this, other) and a deficiency closed because no candidate remains (`no_candidate`) become fixed
words. It changes no other row and takes milliseconds. Before applying it, the software takes the same safety copy
as before versions 22 and 23 (one copy, whatever the version the file comes from), with the same refusal and the
same `NSF_MIGRATE_WITHOUT_CHECKPOINT=1` way past it. Software of schema 23 or earlier refuses a version-24 file
("Instance schema 24 is newer than this software (23)"); going back means installing the earlier software and
putting back your own copy of the file from before the upgrade (section 2, Rollback). Unlike versions 22 and 23,
this migration's statements cannot be run a second time on a file that already has the column; the software runs
each migration once.

**Version 25 (the Metaplastic Cognitive System, Wave 4; PREREGISTRATION Correction 48).** A proposal's `basis` may
hold `paused`, 0 or 1: whether the last pass of its forward test found the scope not clear (ARCHITECTURE 7.6), which
the lifecycle had marked by storing the largest count in `last_a` and `last_b`. It is a bit (the integer 0 or 1, as
the Wave 1 key `value` already is), not a JSON true or false, so that it is checked as every other number of these
columns is; `true`, `"1"`, `1.0`, `-0` and a key written twice are refused, and an `ended` proposal's basis never
holds it. From this version no Wave 4 JSON value (a deficiency's measure, a proposal's basis and each entry of its
history, a profile revision's basis) may hold a key written twice or the integer `-0`; no writer of this software
produces either, and a stored value without them stays valid. No stored row
is rewritten: no individual holds a proposal yet (the lifecycle that writes them is not released), so nothing
converts the old marker, and a basis without `paused` stays valid and reads as 0. An index of the holds in force
(`mcs_holds_uncleared`) makes the check for a hold read those alone, however many holds were cleared. Three words of
Correction 48: an `approved` proposal not applied within 30 days may expire, a deficiency may close `rolled_back`
(the sentinel's regret rollback), and a profile revision may be written by `integrity` (a registry-integrity
rollback). The words a revision's writer may be were a column CHECK of `mcs_profiles` (version 24), which SQLite
cannot change in place, so version 25 builds that one table again: its rows are copied aside with their row ids,
the table is created again with a CHECK on the shape of the word only, the rows are copied back, and its indexes and
triggers are created again as versions 23 and 24 wrote them, with two exceptions: `mcs_profiles_by_given` now holds
the words, so a later word never needs a rebuild, and `mcs_profiles_bounded_json` differs from version 23's text by
the refusal of a key written twice and of `-0`. All of it is one transaction: a failure anywhere leaves the file at version 24 as it was. It changes no
row's content and takes milliseconds. Before applying it, the software takes the same safety copy as before versions
22 to 24 (one copy, whatever the version the file comes from), with the same refusal and the same
`NSF_MIGRATE_WITHOUT_CHECKPOINT=1` way past it. Software of schema 24 or earlier refuses a version-25 file ("Instance
schema 25 is newer than this software (24)"); going back means installing the earlier software and putting back
your own copy of the file from before the upgrade (section 2, Rollback). Unlike version 24, this migration's
statements can run a second time on a file that has them and change nothing.

**Version 26 (the Metaplastic Cognitive System, Wave 4; PREREGISTRATION Correction 48, the critic's rulings Q1 and
Q10).** A forward test's result is decided at the first check where its score crosses a bound, but it may have to
wait before it is recorded: while a hold is on, or while the owner already has as many proposals waiting as the
limit allows. From this version the decision is kept in the proposal while it waits: `due` holds the result
(`supported` or `unsupported`) and `due_f` holds the score at the check where it was decided. The database accepts
them only together, only while the proposal is `experimenting`, and only with a score on the matching side of 0
(above 0 for `supported`, below 0 for `unsupported`; not 0, not `-0`, not infinite, and no key written twice). Once
they are set they cannot be changed. They are removed only by the move that records the result, and that move must
record the same result: a decided test is never decided again. A deficiency may now close `applied`. This happens
when the proposal resting on it is applied, and the database accepts that reason only while that proposal's
revision is the value in force. Hardening: an `INSERT OR REPLACE` naming the internal row number of an existing MCS
record is refused on every MCS table, because a replace deletes a row without the checks a delete passes through.
The prediction ledger's values (a prediction's distribution and outcome) now refuse a key written twice and the
integer `-0`, as the other MCS values have since version 25. No writer of this software produces either. The checks
apply only to new values, so no stored row can become invalid. This migration changes only triggers, in one
transaction: no table is rebuilt and no row is read or changed, and a failure anywhere leaves the file at version 25
as it was, except that the safety copy taken just before it stays registered (one checkpoint row, and the state
version it moved). It takes milliseconds. Before applying it, the software takes the same safety copy as before versions 22
to 25 (one copy, whatever the version the file comes from), with the same refusal and the same
`NSF_MIGRATE_WITHOUT_CHECKPOINT=1` way past it. Software of schema 25 or earlier refuses a version-26 file ("Instance
schema 26 is newer than this software (25)"); going back means installing the earlier software and putting back
your own copy of the file from before the upgrade (section 2, Rollback). The statements can run a second time on a
file that has them and change nothing.

**Version 27 (Sleep: the data of the sleep cycle).** Four empty tables, IF NOT EXISTS throughout: `sleep_cycles`
(one row per sleep cycle, and one per scheduled window that passed without one, with its lease, budget and report),
`sleep_steps` (each step of a cycle and how it ended), `sleep_agenda` (what a cycle asked, the record each question
stands on and the research task it started; no question text) and `sleep_snapshots` (one dated row a day of numbers
and ids). The database itself refuses a second open cycle and a second row for the same scheduled window, and every
INSERT or UPDATE OR REPLACE that would delete a row in their place (and so a cycle's open state, its fixed budget or
its steps). They hold ids, fixed words, times and numbers only, each JSON value capped in size and naming no imagined
record or artifact; a forget removes from them what it removed elsewhere, live and in a restored copy
(docs/mcs/FORGET_RULES.md). One settings row comes with it, `sleep`, which a restore carries from the live file. The
migration itself reads and writes no existing row and takes milliseconds; nothing writes to the tables until sleep is
turned on. Before applying it, the software takes the same safety copy as before versions 22 to 26 (one copy,
whatever the version the file comes from; none for a file already at 27), with the same refusal and the same
`NSF_MIGRATE_WITHOUT_CHECKPOINT=1` way past it. So a file that comes from 26 differs afterwards by the four empty
tables (with their indexes and triggers), the schema version, and what that copy writes: one row in `checkpoints`,
its archive file in `<stem>.checkpoints/`, and the counter `state_version` one higher; nothing else of the file
changes, also when sleep is never turned on. Software of schema 26 or earlier refuses a version-27 file ("Instance
schema 27 is newer than this software (26)"), also when sleep was never turned on; going back means installing the
earlier software and putting back your own copy of the file from before the upgrade (section 2, Rollback). The
statements can run a second time on a file that has them and change nothing.

**Version 28 (the learning cycle's record).** Nine empty tables, IF NOT EXISTS throughout: `learning_traces` (one
row per recorded decision) and `learning_trace_scopes` (an act's outcome on each scope it scored), `learning_gaps`
(where Neuro was confidently wrong) and `learning_refs` (what each gap rests on), `learning_hypotheses`,
`learning_experiments`, `learning_candidates` (the changes the cycle built, each adopted or rolled back by you),
`learning_uses` (each decision an adopted change altered) and `learning_policies` (the versions of the policy that
spends the night's practice). They hold ids, digests, fixed words, times and numbers only; the database itself
refuses a move of a state that its table of moves does not allow, a second active change, a rewrite of what is
written once, and every INSERT or UPDATE OR REPLACE in a row's place. A forget reaches them by trigger, live and in
a restored copy (docs/mcs/FORGET_RULES.md); the triggers that do it sit on the tables a forget deletes from or writes
to (decisions, owner's questions, change points, MCS predictions, sleep cycles and steps, the forgotten roots and
scopes, the deletion log) and touch only the learning tables. The `improvement_ledger` table is built again so that
a row may say `harness_owner` (the simulated owner of a test world, never you) or `forget` (a forget ended the
change in force), and may be of level 4 (a local adapter, which only a test world adopts): its rows, ids, index and
triggers are kept as they were. One settings row comes with it, `learning`, which a restore carries from the live file; with no row, learning
is off. The migration takes milliseconds for a ledger of any size the product writes; nothing writes to the new
tables until learning is turned on. Before applying it, the software takes the same safety copy as before versions
22 to 27 (one copy, whatever the version the file comes from; none for a file already at 28), with the same refusal
and the same `NSF_MIGRATE_WITHOUT_CHECKPOINT=1` way past it. So a file that comes from 27 differs afterwards by the
nine empty tables (with their indexes and triggers, and the triggers named above), the rebuilt ledger (the same rows), the schema version, and
what that copy writes; nothing else of the file changes, also when learning is never turned on. Software of schema
27 or earlier refuses a version-28 file ("Instance schema 28 is newer than this software (27)"); going back means
installing the earlier software and putting back your own copy of the file from before the upgrade (section 2,
Rollback). The statements can run a second time on a file that has them and change nothing.

**Version 29 (the nervous system's grants).** Three empty tables, IF NOT EXISTS throughout: `nervous_grants` (what
the agent may do, where, up to which risk, from which origins, within which daily budgets and until when; written
only by `nervous/grants.py`, a revocation written once), `nervous_usage` and `nervous_refs`. Before it the software
takes the same single safety copy as before 22 to 28 (`store.SAFETY_COPY_LAST`, raised by every later migration).

**Version 30 (the action task and its episodes).** `web_tasks` is built again with the same rows, ids, indexes and
triggers so that a task may be of mode `act` and status `acting` (two CHECKs added, nothing else differs); four empty
tables come with it: `nervous_episodes` (one per action task, going with its task), `nervous_steps`,
`nervous_percepts` and `nervous_routes`.

**Version 31 (skills, trials, policies).** Three empty tables: `nervous_skills` (a procedure induced by code from
verified episodes, one row per version; a forget of a source episode clears it), `nervous_trials` and
`nervous_policies`.

**Version 32 (devices).** Three empty tables: `nervous_devices` (a device key that asked to embody the agent: pending,
enrolled by the owner at home, or revoked for good), `nervous_requests` and `nervous_nonces`.

**Version 33 (a device's name).** One table, `nervous_device_names`: the name the owner gives a device at approval,
filled at once from the labels the enrolled devices already had.

**Version 34 (what a finished task used and produced, V1 K1).** One empty table, `web_task_premises(task_id,
knowledge_id, relation 'used'|'produced')`; the tasks a changed item affects are a join computed when asked, never a
stored mark.

**Version 35 (knowledge ids are never given again, V1 K6).** `web_knowledge` and `web_hypotheses` are built again with
the same rows as AUTOINCREMENT tables, and their id counters start above the largest id any record still names (a
question's scope, a link, a mark, a premise, a prediction, feedback, a report's `memory.knowledge_ids`), so an id
freed by a forget is never handed out again.

**Version 36 (projects and resume, V1 K3, K4, K7).** Three empty tables, IF NOT EXISTS throughout: `web_projects`
(the owner's project tag of a task, knowledge item or question: kind, the row's id, the project; a row without a tag is
standing, as everything made before v1 is), `web_surfaces` (per surface, the project the owner named last and the
task last talked about, owner decision D-V1) and `web_update_classes` (each new source's class judged for a task, with
the knowledge version it was judged against). Triggers on `web_tasks`, `web_knowledge`, `pending` and `web_sources`
remove what names a deleted row, live and in a restore's replay. The tag is a table of its own, not a column of the
three tables, because SQLite has no ADD COLUMN IF NOT EXISTS and these statements, like every migration's since 14,
can run a second time on a file that has them and change nothing. No existing row changes.

**Version 37 (the owner's standing choices about approvals, 2026-12-14).** One empty table, IF NOT EXISTS throughout:
`approval_choices` (a type of approval, skip or ask, `owner`, the surface it was chosen on, `console` or `cli`, and
when). Rows are only added, never rewritten (a trigger refuses an UPDATE); the newest row of a type is its state, and a
type without a row is asked each time. A checkpoint restore carries the live file's rows into the restored copy
(nervous/record.carry), as it does the grants. No existing row changes. A safety checkpoint is taken before it, as
before 23 to 36.

**Version 38 (foresight, PREDICTIVE).** Five empty tables, IF NOT EXISTS throughout: `foresight_decisions` (one typed
decision record: fixed words, numbers, digests and ids, resolved once), `foresight_refs` (the tasks, episodes and
sources a record derives from), `foresight_assoc` (versioned learned counts; the `shared` scope holds fixed words
only), `foresight_versions` (candidate, shadow, adopted, superseded, rolled back, retired) and
`foresight_corrections` (the owner's answers, per scope). Triggers refuse every word outside the fixed vocabularies,
resolve a record once, and delete the records naming a deleted task, episode or source, live and in a restore's
replay. Foresight ships off (`foresight.mode` absent reads `off`). No existing row changes. The rules are in
[docs/foresight/ARCHITECTURE.md](../foresight/ARCHITECTURE.md). A safety checkpoint is taken before it, as before 23 to 37.

**Version 39 (conversation, RELATIONAL).** Four empty tables, IF NOT EXISTS throughout: `dialogue_turns` (one
exchange: what a person said, the reply, the cues read; the person is `owner` or a Pocket family's digest),
`dialogue_evidence` (what a message showed about how its person wants to be talked to: a fixed dimension word, a
direction and a weight, or the person's own instruction of at most 300 characters), `dialogue_habits` (what
consolidation learned, versioned: adopted or retired, fixed words and counts only) and `dialogue_forgotten`
(payload-free ids of forgotten exchanges and learned items, so a restore or rewrite of an older archive removes them
too). CHECKs hold every word to its fixed vocabulary and at most one adopted habit per person, dimension and
situation; the trigger `dialogue_turns_voice_gone` deletes a voice session's exchanges and what was learned from them
with the session. Exchanges expire after `keep_days` (the `dialogue` settings row, 180 by default); what was learned
from them keeps its numbers. No existing row changes. A safety checkpoint is taken before it, as before 23 to 38.

## 2. Upgrade procedure

**Read this first when upgrading from 0.7.0 (schema 13) or older.** From schema 14 an event that reaches its lifetime no longer disappears entirely: what a learning event taught is kept without limit as a consolidated reading, with its root name and sample id (ADR-044). This is on by default, also for an individual created by older software. To keep the old meaning of expiry, **stop every service first** (the console and the Pocket bridge expire due evidence whenever they are used, so a service that restarts after the package upgrade consolidates before you can opt out), then make `nsfs config --no-consolidation` the first command you run: it migrates the file and sets the switch without expiring anything. Only then start the services. If readings were kept before you opted out, list them with `nsfs memory consolidated` and forget them (RUNBOOK section 6).

1. **Stop every NeuroSciFi service and timer, then make your own copy of the individual. Do not skip this copy: it
   is the only way back that lasts.**
   ```sh
   sudo systemctl stop 'neuroscifi-*'
   sudo -u neuroscifi install -d -m 700 /var/lib/neuroscifi/before-upgrade
   sudo -u neuroscifi cp -p /var/lib/neuroscifi/instance.sqlite /var/lib/neuroscifi/before-upgrade/
   sudo -u neuroscifi cp -p /var/lib/neuroscifi/instance.artifacts.sqlite /var/lib/neuroscifi/before-upgrade/
   ```
   (the second copy only once the individual kept a file; with every service stopped there is no `-wal` file to copy).
   Every service: a process of the old software that keeps running opens the upgraded file without knowing its new
   tables, so what it forgets is not removed from them until the new software's next forget or sweep. The checkpoint
   of step 2, and the safety copy the upgrade takes itself (section 1, "Version 22"), are deleted by the nightly job
   within a day or a week; this copy is not. **It also keeps whatever you forget after the upgrade**: delete
   `/var/lib/neuroscifi/before-upgrade` as soon as the upgraded system is confirmed good (as for
   `instance.sqlite.damaged`, RUNBOOK), and include it in what you tell anyone who asks you to erase something until
   you have.
2. Take and verify a checkpoint with the **current** software (the pre-upgrade checkpoint):
   ```sh
   nsfs checkpoint create --policy cold
   nsfs checkpoint verify ID
   ```
   Note ID and the current version (`/opt/neuroscifi/venv/bin/pip show neuroscifi`).
3. Keep a copy of the current software, such as the wheel you installed, so you can reinstall it.
4. Install the new software: `sudo bash deploy/install.sh --wheel NEW.whl` (or `--source DIR`). It reuses the venv and the env file and refreshes the unit files; read the diff of the units if you edited them. It does not start anything.
5. Open the instance once to migrate it, then check it: `nsfs birth`, `nsfs regulation`, `nsfs checkpoint list`. If you do not want consolidation, the command that opens it first must be `nsfs config --no-consolidation` (see the top of this section).
6. Take a new checkpoint with the new software and verify it. Start the services you stopped in step 1 again
   (`sudo systemctl start` with their names, or `nsf start`) and watch the journal.

The Pocket database needs no step of its own (section 4).

**Rollback.** Migrations cannot be reversed, so rollback is restore, never downgrade-in-place:

1. Stop the services.
2. Reinstall the previous software (`install.sh --wheel OLD.whl`).
3. Put back the file as it was before the upgrade. There are exactly two ways, and `nsf checkpoint restore` is neither
   (corrected by OMNIMIND fix lane F1 after code review M1; pinned by `tests/instance/test_migrations.py`):
   - the owner's own copy of the individual's file and its sidecar, taken in step 1 of the upgrade above (the one way
     that lasts); or
   - `nsf archive unpack SOURCE DESTINATION` with the OLD software, run on the archive file of a checkpoint taken
     before the upgrade (see `nsf archive --help`), while one still exists: the nightly job deletes such an archive
     after the first expiry or forget, and after a week in any case. For the upgrade to version 22 the safety copy
     the upgrade itself took is one (section 1, "Version 22").
   Why not `restore`: the old software refuses the upgraded live file ("newer than this software"), so it cannot read
   the checkpoint registry; and a restore made by the NEW software migrates the copy, so it yields the new schema,
   which the old software refuses too.
4. Either way brings back whatever was forgotten since that copy or checkpoint was taken: neither applies the
   tombstones of later forgets. Repeat from your records every forget request made since (RUNBOOK section 6), and
   delete the artifact sidecar (`<stem>.artifacts.sqlite`) of the new-schema file rather than reusing it.
5. Keep the new-schema file aside until the old system is confirmed good.

## 3. Importing a prototype database

The earlier prototype (`python -m neuroscifi.legacy_live`) kept epochs and observations in its own SQLite file. `nsf import-legacy` copies them into an individual. The prototype file is opened read-only and is never modified.

```sh
nsfs checkpoint create --policy cold          # protect the target first
nsfs import-legacy /path/to/prototype.sqlite
nsfs birth
```

- Epochs and observations are copied as observed, learnable evidence marked `promoted`, so imported history does not silently expire.
- It can be repeated: identical rows are skipped (`already_present`), ids that were forgotten stay forgotten (`forgotten_skipped`), and an id bound to a different observation stops with a conflict.
- The result reports the counts created. Beliefs are computed on read, so `nsfs status EPOCH` and `nsfs explain EPOCH` reflect the import immediately.
- Import is a write and is refused while writes are paused (RUNBOOK section 7).
- Make the file readable by the service user first (`neuroscifi` cannot read your home folder; copy it to a path it can read, then delete the copy).

## 4. The Pocket database

Pocket's own database (`pocket.sqlite`) has no `user_version`. Its tables are created idempotently every time the bridge starts (`CREATE TABLE IF NOT EXISTS`). The `muted` table (per-pairing "stop learning this pattern") was added after the first Pocket release. An older Pocket database is upgraded automatically at the first start of the new software: the table is created empty, nothing is lost and no operator step is needed. Older software ignores a table it does not know, so Pocket data can move back and forth, but a device's muted channels are then not honored by the older software.

Pocket data lives 24 hours. If in doubt, stop the service, move the file aside, start again, and re-pair the phones.

## 5. Where schema changes are recorded

New migrations append to `MIGRATIONS` in `schema.py`, with a test in `tests/instance`, and an entry in `docs/architecture/ARCHITECTURAL_DECISIONS.md` when the data format changes (ADR-003). Operators need nothing more than the steps above.

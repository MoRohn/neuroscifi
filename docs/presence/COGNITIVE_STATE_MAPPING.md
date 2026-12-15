# Cognitive state mapping

> The state also carries `evidence` (`aggregator.evidence`): for the leading task, `breadth` (different sites read),
> `conflict` (share of its claims that others contest) and `support` (mean confidence of the claims checked), to one
> decimal, or null before anything was read. How signals move the figure: [the living body](MORPHOGENESIS.md).

What the entity shows, and the real signal behind each thing it shows. The entity draws a state only while the
Presence channel's state (`presence/aggregator.py`) or the browser's own signals (the connection, a live
microphone) say it is happening. Nothing is drawn from a timer, a guess or a state that has ended.

The first part maps the directive's cognitive states (§6.3) to those signals. The second part ("How the server
derives each signal") is the aggregator's own table. Checks: `tests/presence/cognitive_check.mjs` reads the tables
of the first part and compares them with `presence/web/interpreter.mjs` (`COGNITIVE_STATES`, `BLENDS`), so this
page cannot drift from the code; `tests/presence/test_aggregator.py` checks the second part. Both run from
`tests/presence/test_cognitive_states.py` and `tests/presence/test_aggregator.py`.

## The directive's states

The directive's §6.3 lists these sixteen states. Earlier drafts of the plan said "seventeen", a miscount of the
same list; no seventeenth state was invented.

Status: **supported** (a real signal reaches the entity and it is drawn), **partly** (drawn for the signals that
exist; the rest of the state has none, as written), **unsupported** (no signal reaches the entity: written down, not
drawn).

| # | State | Key | Status | Real signal (where the server sets it) | What you see |
|---|---|---|---|---|---|
| 1 | Idle equilibrium and presence | `idle` | supported | Nothing runs: no task, question or call (`aggregator.py:563-572`); resting after ten quiet minutes or with the quiet switch on | The calm four-lobed figure, breathing; when resting, the low figure with slow "z" marks |
| 2 | Listening and sensory attention | `listening` | partly | The microphone captures: the voice hub's report (`aggregator.py:547-552`) or this page's `nsf:voice` report with its measured level (`interpreter.mjs voiceCandidates`) | Neuro wearing the headphones, level bars beside it that follow the measured microphone level |
| 3 | Reasoning and planning | `reasoning` | supported | The local model writes an answer from the evidence (`aggregator.py:117-119`); the web searches are being planned (`:101-104`); a spoken request is being read (`interpreting`, `activity.track`, read at `:497-510`) | A circle with a slowly swinging ring; Neuro holding a map with a dashed route while searches are planned |
| 4 | Research and evidence acquisition | `research` | supported | A research task's stage and newest event: searching, reading, verifying (`aggregator.py:101-112`, candidate at `:420-423`); a file you gave being read (`console/artifacts.py:743`) | Neuro at a telescope or with an open book, a magnifier over a page; background research is drawn calmly as the exploring figure |
| 5 | Data exploration | `data` | partly | A graph job holds its lease (`aggregator.py:460-465`) | Neuro at a small screen with a blinking point |
| 6 | Creativity and imagination | `creativity` | supported | A prediction was recorded, or an imagined record was written, in the last 8 s (`aggregator.py:452-459`) | Neuro under a lit bulb (a prediction) or watching a flask with bubbles (an imagined record), at half the motion and with the orbiting dot, because it is background work |
| 7 | Artifact construction | `artifact` | supported | The console's Make runs (`activity.track("generating", subsystem="artifacts")`, `console/artifacts.py:615`; read at `aggregator.py:497-500`) | Neuro setting a cube down on the two it has built |
| 8 | Speaking and communication | `speaking` | supported | The answer is spoken, output not muted (`aggregator.py:553-557`, or this page's `nsf:voice`); a report is written (`:121-123`); a model call streams (`:497-510`) | A speech bubble whose dots follow the measured output level, or the motion energy while a report is written |
| 9 | Reflection and metacognitive evaluation | `reflection` | unsupported | None reaches the entity: a reflection is stored (`webcortex/reflection.py:190-206`) but the aggregator does not read it | Nothing |
| 10 | Learning and memory integration | `learning` | partly | A monitor found a meaningful change (`aggregator.py:447-449`) | Neuro looking up at a rocket in flight (a finding) |
| 11 | Consolidation and stabilization | `consolidation` | partly | Verified findings are consolidated into knowledge (`aggregator.py:115-120`) | Neuro setting a cube down on the two it has built |
| 12 | Self-evaluation and improvement | `self_evaluation` | unsupported | None: the Metaplastic Cognitive System ships its first mechanism off and rules out a Presence word (ADR-093) | Nothing |
| 13 | Uncertainty | `uncertainty` | partly | Sources disagree while claims are evaluated (contradiction links, `aggregator.py:108-111`) | A balance |
| 14 | Degraded operation | `degraded` | supported | Writes paused, memory pressure, failing search providers, unreachable speech engines (`aggregator.py:516-529`, `:540-544`) | A small broken ring at the lower right, on whatever is shown; the words name the cause |
| 15 | Required owner intervention | `owner` | supported | Questions or approvals wait for you (`aggregator.py:467-484`) | The figure with a question mark while a question is fresh (15 min); a small question mark at the lower right while older ones wait |
| 16 | Disconnection and recovery | `disconnection` | supported | The page lost the server or is not signed in (the channel's status, `channel.mjs`; `interpreter.mjs interpret`); a task's worker stopped and it resumes from its checkpoint (`aggregator.py:414-418`) | A grey, dormant figure, fainter and paying no attention; a turning arrow while a task resumes |

### How each is drawn

"Drawn as" names the compositions (`canonical.mjs`, the Tier B templates of `composer.mjs`) or the overlay
(`overlay:` + the `OVERLAY` name). "Leads as" names the rank classes its signals arrive with (`contracts.mjs RANK`):
`overrides` (the connection: nothing else is claimed), `user_critical`, `communication`, `foreground`, `tool`,
`background`, `idle`, or `overlay` (a condition mark beside whatever leads). "Fixtures" are real states in
`tests/presence/fixtures/cognitive_states.json`, each derived by the aggregator from a real row, lease, event or
report (`tests/presence/cognitive_fixtures.py`); the check draws each one and finds the state.

| Key | Drawn as | Leads as | Drawn still | Fixtures |
|---|---|---|---|---|
| `idle` | `present`, `resting` | `idle` | The same figure, still: no breath, no drifting "z" | `idle_resting`, `idle_ready` |
| `listening` | `listening` | `communication` | Neuro sits still in its headphones; the bars stand at their drawn heights, the level no longer moves them, the words still say "Listening" | `listening_server`, `listening_local` |
| `reasoning` | `thinking`, `exploration`, `exploring` | `communication`, `foreground`, `background` | The ring stands at its drawn angle | `reasoning_model`, `planning_query`, `interpreting_voice` |
| `research` | `researching`, `reading`, `evaluating evidence`, `exploring` | `foreground`, `background` | The telescope, the page and the magnifier stand still | `searching`, `reading`, `verifying`, `research_background`, `reading_upload` |
| `data` | `computing` | `foreground` | The cursor does not blink | `analyzing_graph` |
| `creativity` | `ideation`, `experiment` | `background` | Neuro, the rays and the bubbles stand still | `predicting`, `simulating` |
| `artifact` | `construction` | `foreground` | The top cube hangs still over the two below | `making_artifact` |
| `speaking` | `responding`, `exploring` | `communication`, `foreground`, `tool`, `background` | The dots stand in a row | `speaking_voice`, `writing_report`, `model_call` |
| `reflection` | none | none | none | none |
| `learning` | `discovery` | `background` | Neuro, the rocket and its flame stand still | `monitor_finding` |
| `consolidation` | `construction`, `exploring` | `foreground`, `background` | The top cube hangs still over the two below | `consolidating` |
| `self_evaluation` | none | none | none | none |
| `uncertainty` | `comparing`, `exploring` | `foreground`, `background` | The balance stands level | `comparing` |
| `degraded` | `overlay:degraded` | `overlay` | The broken ring is the same, it never moved | `writes_paused`, `memory_pressure`, `speech_engines_down` |
| `owner` | `asking`, `overlay:question` | `user_critical`, `overlay` | The question mark stands still | `question_fresh`, `question_stale` |
| `disconnection` | `disconnected`, `recovering` | `overrides`, `foreground`, `background` | The arrow stands at its drawn angle | `connection_lost`, `signed_out`, `task_recovering` |

Since 2026-12-15 the entity always moves, with reduced motion too (owner decision, ADR-148), so the live figure is
never drawn this way. "Drawn still" is the engine's internal still drawing (`engine.reduced`), used only by the
development gallery's still sheets and the fallback tests: the motion engine draws each planned shape where the
planner put it, with no animation and no life layer (`motion.mjs`, `docs/presence/MOTION_ENGINE.md`). The same slots,
shapes, tones and words are shown: drawing still changes motion only, never what is shown (test: `reduced motion
changes motion only`).

### What is missing, state by state

- **Listening and sensory attention (partly).** The microphone is drawn. Sensors and cameras are not: Pocket's
  sensing belongs to the phone, not to the Spark the entity speaks for, so it lights the attention chip
  (`docs/ui/PRESENCE_ARCHITECTURE.md` §6.3, rows 2 and 3), never the entity (ADR-104). To draw sensory attention, the
  channel would need a sensing signal of the Spark itself; none exists.
- **Data exploration (partly).** Only a graph job holding its lease is drawn. No other data analysis registers an
  activity (`presence/activity.py track`) or writes a row the aggregator reads. A person exploring data in a workspace
  is the person's activity, not the system's, and is not drawn.
- **Learning and memory integration (partly).** Only a monitor's finding is drawn as learning. An answer written
  from memory is drawn as speaking (row 8) and a research task's consolidation as consolidation (row 11), not as
  learning. Memory written elsewhere (the Memory page, the command line) sends no signal the aggregator reads;
  drawing memory integration would need a change to `presence/aggregator.py`.
- **Consolidation and stabilization (partly).** Consolidation is drawn; "stabilization" has no separate signal and
  is not claimed.
- **Uncertainty (partly).** Drawn only while sources disagree. Elsewhere uncertainty is said in words where it is
  known (the report's "Uncertainties", claim states), never drawn as a mood.
- **Reflection and metacognitive evaluation (unsupported).** A reflection does run and is stored, but the aggregator
  does not read `web_reflections`. It could be shown honestly with an existing composition just after a reflection is
  stored, as predictions are (`aggregator.py:452-455`), but that changes `presence/aggregator.py`: owner decision
  O11, default not shown.
- **Self-evaluation and improvement (unsupported).** Its mechanism ships off, shows nothing in the console, and its
  decision record forbids a new Presence word (ADR-093). Any indication is MCS Wave 6, from measured records only.

### Real states outside the sixteen

The entity also shows real states that are none of the sixteen; they map to no key: a model tool running
(`execution`, `executing_tool`), a task queued or a service loading (`waiting`, `queued`), a research task just
finished (`achievement`, `task_finished`) and a task that failed (`error` and the "!" mark, `task_failed`).

### When several hold

One composition leads; it comes from the highest-ranked running activity: `user_critical` > `communication` >
`foreground` > `tool` > `background` > `idle` (`contracts.mjs RANK`). Within one rank the newest leads; at the same
time, the contract's order of activities (`contracts.mjs ACTIVITIES`) decides, so the order is total and the same
activities in any order give the same lead (test: `the lead is total and does not depend on input order`). A lost
connection overrides everything. Conditions never lead; they add one mark, in this order: a question, then a failed
task, then degraded operation, then the orbit of background work (test: `overlay order`).

## Blends

A blend draws two states at once only while both really run: the second one must be among the other running
activities of the channel's state (`intent.others`, at most two). The leading activity keeps its composition; the
partner adds one small accent taken from its own composition, at the upper left, in a free slot (`planner.mjs
ACCENT_SLOTS`; the accent marks are `canonical.mjs ACCENT`, not compositions). The words say "Also: …" for the
partner. Nothing is blended from timing, from a previous state or as decoration.

| Blend | Lead | Partner | Accent | Trigger fixture | Near-miss fixture |
|---|---|---|---|---|---|
| `research+reasoning` | `searching`, `reading`, `comparing` | `reasoning` | `thinking` | `blend_research_reasoning` | `nearmiss_research_report` |
| `research+consolidation` | `searching`, `reading`, `comparing` | `consolidating` | `construction` | `blend_research_consolidation` | `nearmiss_research_writing`, `nearmiss_research_finding` |
| `background-beside` | any activity that is not background | any `background` activity | `orbit` | `blend_background_beside` | `nearmiss_two_foreground` |

- **research+reasoning.** Condition: the primary activity is searching, reading or comparing, drawn as its own
  composition (not the calm exploring figure of background work, not a concept the server set), and one of the other
  running activities is `reasoning` (the local model writing an answer for another task). The research composition
  leads; a small swinging ring from the thinking figure is the accent ("structured motion"). Near miss: the other
  task writes its report (`generating`), not reasoning: no accent.
- **research+consolidation.** Same lead; the partner is `consolidating` (verified findings going into knowledge):
  one small cube settling is the accent ("geometric reorganisation" from verified learning). Nearest miss: the same
  two tasks while the partner still writes its report (`generating`): no cube. Another: a monitor's finding
  (`learning`) beside the research is background work and gets the orbit, never the cube.
- **background-beside** (as before this package). Condition: a background activity runs beside a lead that is not
  background; it is drawn as an orbiting dot. A partner already drawn as an accent is not drawn twice. Near miss: two
  foreground tasks: no orbit.
- Verifying leads no blend: its magnifier fills every slot an accent could take; the words still say "Also: …".
- At the compact size the accent stays visible (slots `m3` or `a1`); at the indicator size only the lead's object is
  drawn (ADR-114).

## The cue

The cue is the one line under the entity on the Presence page (owner decision O3 (b)) that says something real is
waiting, with a "Dismiss" button (`docs/ui/PRESENCE_ARCHITECTURE.md` §9). `planner.mjs cue(state, dismissed,
shown, connection)` is a pure function of the channel's state, the cues dismissed in this page, the key of the last
question cue this page showed (a task cue does not replace it) and the channel's status; `dismissCue(dismissed,
cue)` returns the new set, which the page keeps in memory only (ADR-102). Storage, the button and the call belong to
the shell (package 4A); nothing calls `cue()` yet.

- **Raised by** an open question (condition `awaiting_permission`): "A question waits for your answer" or "2
  questions wait for your answer" (the channel's `signals.open_questions`); or by a research task that has just
  finished (the aggregator's `achievement` candidate, for its 8 s window): "Your research on “…” is ready", ", as a
  partial report" when it is one. A finished background task raises it too, as architecture §9 allows, worded
  "Background research on “…” is ready" (the candidate's origin says nobody asked for it). A question comes first.
  One cue at a time (test: `cue raises`).
- **Never raised by** idleness, time, work still running, a failed task or anything else, and never while the
  channel is not connected (connecting, lost, signed out), so a state held from before cannot keep a cue up. The
  page also clears the line while it is hidden (test: `cue does not raise`).
- **Stays dismissed.** Keys: `task:<id>`; `question:<t>`, where `t` is the newest open question's creation time (the
  channel carries no question ids; the fresh `asking` candidate's `since` is that time), or `question:open` when only
  questions older than 15 minutes wait. A dismissed question cue stays dismissed while no newer question arrives, also
  when the questions grow older; `question:open` counts as dismissed only if the last question cue the page showed
  was dismissed, so a newer question that was never dismissed is not hidden when it grows older (test: `cue stays
  dismissed`).
- **A limit of the channel.** It carries no question ids, so two questions created in the same second share a key:
  after one is dismissed, the other does not raise the cue (the attention chip still counts it). What would make it
  exact: question ids in the Presence channel (a change to `presence/aggregator.py`).
- **Re-raised only for a new event**: a question newer than the dismissed one, or another finished task (test:
  `cue re-raises only for a new event`).
- Dismissing never answers the question; the attention chip stays lit while one waits (the shell's job).
- A finished task's cue lasts as long as the channel shows the task (8 s, `aggregator.py FINISHED_WINDOW`): the
  channel says nothing about whether you have seen the result, so a cue missed in those seconds is not held longer.

## What the entity never does

- It never shows thinking unless the model is writing an answer for a task or a spoken request is being read (test:
  `never thinking without a running task`).
- It never shows listening without a live microphone capture (test: `never listening without a live capture`).
- It never shows speech while output is muted or text only is chosen (test: `never speech while muted`).
- It never draws a state that has no signal: reflection and self-evaluation are never claimed, whatever arrives
  (test: `never an unsupported state`).
- It never claims activity while the connection is lost, the page is signed out, or the state cannot be read: it
  falls back to the plain present figure with "activity unknown" and never throws (test: `never activity while
  unknown`).
- It never draws a concept the server did not send among its own few (test: `never a concept the server did not
  send`).
- It never blends from timing or a previous state (test: `never a blend from timing or a previous state`).
- It never raises the cue from idleness or time (test: `cue does not raise`).
- It never treats an old keystroke or click as recent: typing counts for 2.5 s and an interaction for a minute, by
  the clock value the page passes in, and without one neither counts (test: `never typing or interaction without
  the clock`).
- It never shows a percentage of work done; only a stage, "step 2 of 4", where the task row says so (test: `never a
  percentage`).
- It never changes what it shows when drawn still, only how it moves (test: `reduced motion changes motion only`).
- It never draws half a mark: when a question, a failed task, degraded operation or background work is to be shown,
  slots `m5` and `a3` are the mark's; no composition draws in them (the twelve activity scenes keep them free,
  CHARACTER.md), and a scene that did would give them up (test: `the overlay slots are the overlay's`).
- It never keeps a picture that no longer holds: the page re-plans whenever anything the planner reads changes,
  including the blend's partner and the lead's priority (`planner.mjs planKey`, used by `presence.mjs`; test: `equal
  plan keys give equal plans`).

## Events

LIVING L2b (`events.mjs`; `MOTION_ENGINE.md` §Behaviour engine). An event exists only when two readings, or an act
of the person, show it. Every event below names the evidence it is read from and the gesture the director plays for
it. The first reading of an epoch is a baseline and gives no event.

| Event | Evidence (source: what) | Key | Gesture |
|---|---|---|---|
| `connection.lost` | channel: the status went from ok to disconnected or retrying | the commit | none (the drawing goes dormant) |
| `connection.retrying` | channel: a request after a failure is in flight | the commit | none (the broken ring turns, "Reconnecting…") |
| `connection.restored` | channel: the status went from disconnected or retrying to ok | the commit | wake |
| `activity.changed` | server: the lead activity changed (both known) | from, to, commit | none |
| `rest.entered` | server: the server's lead activity became resting (the doze plays only where the page draws rest) | the commit | doze |
| `rest.left` | server: the server's lead activity left resting (the page's own rule that a click shows idle for 60 s is not an event: it would end by the clock alone) | the commit | wake |
| `stage.advanced` | server: the same task at a later stage (queued counts as stage 0) | task, stage | perk |
| `task.finished` | server: the lead is a finished candidate with a task id | task | settle |
| `task.failed` | server: the lead is a failed candidate with a task id | task | still |
| `question.arrived` | server: `signals.open_questions` rose between two known readings | the commit | tilt |
| `question.cleared` | server: open questions went to 0 | the commit | none |
| `typing.started` | ask: `nsf:ask` typing, told once when a run of typing begins | the run's start | none (lean-in while it lasts) |
| `typing.stopped` | ask: `nsf:ask` stopped (no change for 2.5 s by the ask box's own clock, the field emptied or left) or sent | the run's start | none (back upright) |
| `send.started` | ask: `nsf:ask` sent | the record | none |
| `task.accepted` | ask: `nsf:ask` accepted with the task id the ask box received | task | nod |
| `send.refused` | ask: `nsf:ask` refused (private details: the console's screen, Pocket's own check or its machine) | the record | shake |
| `send.failed` | ask: `nsf:ask` unsent (offline and not kept, an error, web access off, a submit that threw) | the record | shake |
| `speech.started` | voice: this page started speaking an answer (`nsf:voice` speaking, not muted) | the commit | none |
| `speech.interrupted` | voice: the person interrupted (`nsf:voice` interrupted) | its time | yield |

- **Questions.** They are counted only between two known readings. A question that came while the page could not
  see is drawn, not announced late. A question waiting for the person leads over a finish notice, whether it was
  open before or the finishing run opened it as it finished (one gesture: tilt; the finish stays among the
  activities, and a finish that never leads is not marked).
- **Ask box records.** The ask box tells the page what happened with the window event `nsf:ask` (`ask.mjs`). A
  history answer, a clarifying question, a question Pocket keeps for later, and an empty or too long text tell
  nothing.
- **Priority.** When events arrive together, one gesture plays, in A6 order (`MOTION_ENGINE.md`).

## Snapshots

`docs/presence/snapshots/` holds one small JSON plan per supported or partly supported state (its first fixture) and
per blend (its trigger fixture): the intent's words and keys and the planned slots (tone, width, animation kinds,
centre), not images. `tests/presence/cognitive_snapshots.mjs` writes them; with `--check` it fails when one is stale,
missing or extra, and `tests/presence/test_cognitive_states.py` runs it.

# How the server derives each signal

The source of truth is `src/neuroscifi/presence/aggregator.py`. Unit tests in `tests/presence/test_aggregator.py`
check every row of these tables.

## Research tasks (`web_tasks` + the newest `web_events` row)

| Task row | Newest event | Activity | Composition | Secondary |
|---|---|---|---|---|
| `queued` (no live lease, ≥30 s, no worker) | — | waiting ("no research worker has claimed it yet") | waiting | web_research |
| `queued` | — | waiting | waiting | web_research |
| running, lease expired | — | recovering (+condition `recovering`) | recovering | web_research |
| `cancel_requested=1` | — | waiting ("stopping at the next safe point") | waiting | — |
| `discovering` | `decision` with `needs_web: true` (the query plan is made next; ADR-053) | planning | exploration | web_research |
| `discovering` | any other | searching | researching (telescope, scanning) | web_research |
| `reading` | any | reading | reading (book) | web_research |
| `evaluating` | no `contradicts` link | verifying | Tier B *evaluating evidence* (magnifier) | evidence_verification |
| `evaluating` | ≥1 `contradicts` link for the task | comparing | Tier B *comparing* (balance) | evidence_verification |
| `synthesizing` | `stage` | generating | responding (bubble; dots follow intensity) | — |
| `synthesizing` | `extract` with `from_memory` | generating | responding | memory_retrieval |
| `synthesizing` | `synthesized`, model configured with reasoning on | reasoning (confidence 0.8) | thinking (orbit) | — |
| `synthesizing` | `synthesized`, no model | consolidating (0.8) | construction (cubes converge) | knowledge_consolidation |
| `synthesizing` | `decision` with `reasoning`, or `consolidated` | consolidating (0.9) | construction | knowledge_consolidation |
| finished `completed`/`partial` ≤ 8 s ago | — | responding, concept *achievement* | achievement (mountain, flag) | — |
| finished `failed` ≤ 8 s ago | — | waiting, concept *error* (+condition `error` for 60 s) | error ("!" mark) | — |
| proposal (`stage='proposed'`) | — | counted through its pending question | — | — |

The step comes from the stage index (`stage k of 4`). `progress` is always `null` because the backend has no
measured fraction of work done, and the interface never shows a percentage.

Priority: tasks a person asked for are **foreground**: `webcortex.orchestrator.user_initiated(origin)`, the one list
of user origins (`console`, `cli`, `voice`, `pocket`, `pocket-voice`, `owner`, `mcp`, and `refresh-owner:*`); the
voice bridge reads the same list. Everything else (`curiosity`, `refresh:*`, `monitor:*`, `learner`, `bench`) is
**background**, which also adds the interaction `autonomous_research`. A background
primary is shown *subtly*: the calm exploring entity, an orbiting dot and half the motion energy; a recorded
prediction or imagined record keeps its own picture (light bulb, beaker), with the dot and half the energy.

## Other sources

| Source | Condition | Activity / interaction |
|---|---|---|
| `pending` unresolved, created ≤ 15 min ago | `awaiting_permission` | waiting, concept *asking*, priority **user_critical**, `tool_awaiting_confirmation` |
| `pending` unresolved, older | `awaiting_permission` | none (a small "?" overlay) |
| monitor `finding` event ≤ 8 s ago | — | learning, concept *discovery*, background |
| `prediction` event ≤ 8 s ago (a forecast recorded with its check date; owner scope; ADR-053) | — | predicting, background ("Recorded N predictions to check later") |
| `imagined` record written ≤ 8 s ago (instance/imagined.py; owner scope; ADR-053) | — | simulating, background ("Imagining a what-if; imagined, not evidence") |
| unexpired `graph_leases` row (a graph being learned, promoted or rolled back; owner scope; ADR-053) | — | analyzing, foreground ("Fitting and scoring a graph for context …") |
| the open sleep cycle (`sleep/cycle.current`; owner scope; sleep on) while a slice holds its unexpired lease, state `running` or `closing` | — | its phase as an existing activity, background, with no `since` (so it is the last of the background work, above idle only): reflect, synthesise, improve, validate, close → analyzing; consolidate → consolidating (+`knowledge_consolidation`); discover → none (its research tasks are shown as research). Paused, yielding, between slices, sleep off, tables absent or unreadable → nothing (the state is unchanged) |
| `presence.activity` entries of this process: streamed model calls | — | generating, priority tool, with streamed token count |
| `presence.activity` entry `interpreting` (the voice hub while the bridge handles a request; ADR-053) | — | interpreting, priority communication ("Interpreting your request") |
| `presence.activity` entry `executing` (an allow-listed model tool while it runs, `inference.tools`; ADR-053) | — | executing, priority tool, secondary `tool_execution` |
| `<db>.resources/inflight-<pid>.json` of another live process (the research worker's streamed model calls; ADR-053): written when a call starts or ends and at most once a second while tokens stream, removed when the process has none; ignored when the process is gone or the file is older than 600 s | — | generating, priority tool, "… in the research worker" |
| token ledger: calls that ended in the last 30 s | — | feeds intensity (`tokens_30s`) |
| write regulation paused | `resource_constrained`, `sources.writes = "paused"` | — |
| measured memory/GPU pressure `elevated` or `critical` (`resources.monitor`, RD-46; `sources.resources`) | `resource_constrained` | — |
| any provider circuit `open` (web enabled) | `network_degraded` (`sources.search = "degraded"`) | — |
| owner voice session active in a voice mode whose speech engines (ASR; plus TTS in `voice_text`) were last measured not `ready` by the hub (`voice.state.engines`, ≤ 60 s old) | `network_degraded` (`sources.voice = "engines_unavailable"`, `sources.voice_engines_down = "asr,tts"`); the text names the engines | — |
| ≥2 running tasks, or running plus queued | `busy` | — |
| nothing running for 10 min (tasks, ledger, questions) | — | resting (else idle) |
| the owner's quiet switch on (instance setting `quiet`, ADR-050; both scopes; `sources.background = "quiet"`) | — | nothing running: resting at once, detail "Quiet: nothing runs unless you ask"; the client's word is "Quiet" while idle or resting and its description says the sentence once whatever is shown. No new activity or condition |

The words for `resource_constrained` name its cause (ADR-053): `sources.resources = "elevated"` "memory is getting
tight", `"critical"` "memory is nearly full; background research waits", `sources.writes = "paused"` "writes paused
to protect storage", both when both hold, and "resources are constrained" when a server names neither. Before, the
client said "writes paused to protect storage" for memory pressure too.

## Voice (Lane V snapshot, owner scope only)

| Snapshot | Result |
|---|---|
| module absent (`ImportError`) | `voice: null`, `sources.voice = "absent"`; no voice dimension is claimed |
| `mode = text_only` | interaction `text_only`; no audio candidates |
| `mic_capturing` | listening (communication); `user_speaking` when reported |
| `speaking` and not `output_muted`, mode `voice_text` | responding (communication), interaction `responding` |
| `output_muted` | interaction `voice_muted`; speech is never shown |
| `interrupted_at` ≤ 3 s ago | interaction `user_interruption` |

In the browser, `nsf:voice` events (which carry a measured level) replace the backend voice candidates. See
`VOICE_INTEGRATION.md`.

## Arbitration

Candidates are sorted by rank, then by recency (`since`; the client then by the contract's order of activities, "When several hold" above): `aggregator.arbitrate`, which the selective broadcast
(`broadcast.py`, ADR-053) also uses to record which of several live findings is shown first. The first one is primary. Up to two others become
accents: an orbiting dot for background work, a blend's accent ("Blends" above), or a small shape for a condition that is not primary. Conditions are
always shape marks, never colour alone: "?" for awaiting permission, "!" for error, a broken ring for degraded,
dashes for disconnected. When the client cannot reach the server, the concept is *disconnected* and the text says
"activity unknown". Local signals can only lower a claim: typing adds `user_typing`, and recent interaction in the
page turns *resting* into *idle*.

## Intensity

`raw = 0.12·running + events_30s/12 + tokens_30s/600 + 0.5·inflight_calls + 0.05·queued`, then
`intensity = round(1 − e^(−raw), 1)`. The client smooths it (EMA 0.5 per update) and maps it to motion energy
`(0.35 + 0.65·intensity) × preference × (0.5 when subtle) × (0.5 on battery saver)`.

## Family scope (Pocket)

`derive(..., family=digest)` adds `AND family=?` to every task query and filters the ledger to the family's task
ids. It excludes `pending`, the voice snapshot, the in-process registry and the other processes' in-flight files,
and the predicting, simulating and analyzing rows (owner records). Global conditions such as write
regulation still apply. `tests/presence/test_routes.py::test_pocket_presence_is_family_scoped` and
`tests/e2e/test_presence.py::test_pocket_presence_shows_own_family_task` check that nothing of another family
appears.

Questions are the owner's: only the console receives them. Pocket's state never carries `pending`, so where the
console shows a waiting question (it leads: user_critical before a finish notice, whether it was open before a run
finished or the finishing run opened it as it finished), Pocket shows the finish. The two surfaces differ in scope,
not in truth (`tests/presence/test_aggregator.py::test_a_waiting_question_leads_over_a_finish`).

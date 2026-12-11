# The nervous system (NERVOUS): where it stands

Drafted 2026-12-10 by lane N16 from `nervous-system` at 159288ae; rewritten by lane N23 against 184632c5 (lanes
N17 to N22, S2a and S2b merged), before any merge into `main`. *log* is the state log `.omc/handoffs/nervous.md` (not
in the repository). Nothing of the programme has been pushed; the branch has not met CI. The owner said to merge into
`main` and push once the work is validated; that has not happened when this was written.

## The question, and the answer so far

The owner's directive of 2026-12-10 asks for a nervous system: your Neuro agent perceives places (web pages, files,
terminals, services, desktops, phones), acts in them through the most structured level each offers, checks what
it did, and learns procedures from what it did, all inside the same individual, under the owner's control.

The answer so far: the machinery is built and tested with a scripted model and a stand-in; two levels ran live
through product code outside a task (the vision model, the practice phone). **Nothing shows that your Neuro agent
learned, improved or became more capable**: there is no registered run (the owner chose not to freeze the
registration yet), and in every development run with the stand-in every arm had the same checker success on every
task. Under the scripted stand-in the skill cycle now completes (a skill induced from verified episodes, tried,
adopted by the owner, run by reflex, its result checked independently) and saves model calls on the tasks it
covers; it does not change checker success. With the shipped settings nothing acts until the owner allows a place,
Sleep's nervous steps run only when Sleep is on (it ships off), and a skill becomes active only by the owner's word
(promotion policy `owner`).
<!-- LEAD: update after V1 -->

## What is in the tree

| Part | Built | Run | Reviewed by a separate pass | Result that may be cited | On by default |
|---|---|---|---|---|---|
| Vocabulary, schema 29-33, settings (`vocab.py`, `config.py`) | yes | tests | yes (first review; 33 not reviewed) | none needed | the tables exist; nothing is written without a grant |
| Authority and grants (`authority.py`, `grants.py`, `nsf nervous grant/revoke/stop`) | yes | tests, the development runs | yes (both reviews; the second review's fixes not reviewed again) | the first review's 3 high and 6 medium findings and the second review's 1 high, 2 medium and 7 low fixed, with tests | inert: no grant exists until the owner writes one |
| Intake and kind choice (`intake.py`, `intent.py`) | yes: rules path | tests | first review (cues) | none | offers `act` only with a live grant; the model path is closed |
| Actions without the web switch (D-N7) | yes (N21) | tests (`tests/nervous/test_actions_without_web.py`); [TRACES.md](TRACES.md) trace 4 | no | none | yes: an action needs a live grant, not web access |
| The loop and runner (`loop.py`, `runner.py`, `verify.py`, `report.py`) | yes | tests with a scripted model; the stand-in's development runs | second review | false verification 16 of 45 before R-12; 0 of 75 (N20) and 0 of 74 (N22) after R-18 (stand-in) | only for an action task |
| The loop's own read-back and relations (R-18, R-15) | yes (N20) | tests; development runs | no | as the row above | yes, for every action task |
| Derived values (`derived.py`: destinations N18, content R-19 N22) | yes | tests | no | none | only for a write or move the plan allows |
| Levels: files and terminal (`levels/cli.py`, `levels/sandbox.py`) | yes | tests in a real sandbox; development runs | yes | none beyond the development records | only under a grant |
| The trash commands (`nsf nervous trash list/restore/empty`) | yes (N21) | tests | no | none | the owner's command; `empty` asks at a terminal |
| Level: service (`levels/api_mcp.py`, `levels/api_http.py`) | yes | tests with a fixture server; family C runs | yes | none | only under a grant |
| Levels: web (`levels/structure_web.py`, `levels/input_web.py`) | yes | headless Chromium on loopback pages | partly (first review read little of `structure_web`) | none | only under a grant |
| Levels: desktop (AT-SPI, wtype, macOS AX and input, Cua organ) | yes; macOS declared only | a recorded tree; recorded Cua answers | partly | none | only under a grant; live keyboard behind `live_session` |
| Level: vision (`levels/vision.py`, on-demand `vision` service) | yes | live in its lane's host test, outside a task | second review (gateway images) | 60 targets, 98.3 % found | the service is on demand, never started by setup |
| Levels: phone (`levels/mobile.py`, Appium and Mobilerun organs) | yes | live on the practice phone in its lane's host test | partly | 5 of 5 on the practice phone | only under a grant; loopback serials only |
| Routing (`routing.py`) and which grant a task acts under (R-14, `loop.route`) | yes | tests; development runs (one level per place) | second review | none (regret 0.0 over places with one level shows nothing) | yes, under a grant |
| Skills, trials, reflexes (`skills.py`, `trials.py`, `reflex.py`) | yes | tests; planted skills; N22's development runs; [TRACES.md](TRACES.md) trace 6 | second review (before N22) | 0 of 95 planted bad skills eligible, 0 of 10 good rejected; 7 of 7 reflex tasks passed by the checker (stand-in) | induction and replay trials yes under a grant; promotion `owner` |
| Discover and practise (`explore.py`) | yes (N19) | tests | no | none | Sleep only, and practises nothing while `night_operations` is 0 (the default) |
| Consolidation and regulation (`consolidate.py`, `regulation.py`, Sleep sub-steps) | yes | tests | second review | none | background pass hourly under a grant, replay only; Sleep ships off |
| Device mesh (`mesh/`) | yes | two instances on loopback; [TRACES.md](TRACES.md) trace 5 | second review (findings fixed) | none | no: the listener starts only by the owner's command |
| Observability (`status.py`, `explain.py`, `observe.py`) | yes | tests; [TRACES.md](TRACES.md) | partly | none needed | yes |
| Organs from outside projects (`organs/`) | yes | recordings, the practice phone | partly | none | only under a grant; optional extras |
| The evaluator (`acceptance/nervous/`) | yes: families A-F worlds; B and C driven; six arms | development split, stand-in only | no separate review of its wall | a draft registration ([REGISTRATION.md](REGISTRATION.md)); the development records | not part of the product |
| Benchmark adapters (OSWorld, WebArena, AndroidWorld) | dry-run mappings | fixture task files | no | none: no benchmark ran | not part of the product |
| Setup's optional folder question (`setup_cli.py`, step `actions`) | yes (N16) | `tests/test_setup_actions.py` | no | none | asked only in a terminal while no grant exists; Enter skips |
| Documents, decision records (ADR-125 to ADR-144), README section | yes (N16, N23) | the repository's text checks | no | none | |

## What each lane built after 159288ae

- **N17** (wiring): verification honesty, a task verified only on a read-back by another operation (ruling R-12); the
  loop calls the organs (reflection, narratives, grounding agreement, the action cache); the mesh wired into grants,
  the runner, authority, stop and prune; the practice phone wired; application grants carry a Cua computer.
- **N18** (the N12 defects): what a read returned comes first in the step prompt; trial variants move the other
  files and a target anchored only by its position is not induced; permanence is never carried out by the trash
  (refused with a question unless a `--delete-for-good` grant allows it); the checker's trash rule; derived
  destinations; family C's per-tool risks; a refusal's reason stored. Figures in
  [evidence](evidence/2026-12-10-n18-development/README.md).
- **N19** (`explore.py`): discover from the record, practise by looking only in a copy of a files place, as Sleep's
  `nervous.explore` sub-step; `nsf nervous status` says what is not tried enough yet.
- **N20** (ruling R-18 and R-15): the loop reads the result back itself, each read decided by authority and charged;
  closed relations checked by code; learning only from fully read-back episodes; one `verify` event. Figures in
  [evidence](evidence/2026-12-11-n20-development/README.md).
- **S2a and S2b** (the second security review): each finding with its fix is in [LIMITATIONS.md](LIMITATIONS.md)
  section 4; rulings R-14 (routing by the owner's words, and migration 33: the owner names a device at approval),
  R-16 (narratives without values) and R-17 (protected folders); a refused task's report says what was refused and
  why.
- **N21** (owner decisions): D-N7 (actions without the web switch), D-N12 (bubblewrap on CI), `nsf nervous trash
  list|restore|empty`.
- **N22** (ruling R-19): the content of one file write derived by code from a source file of the same place; skills
  from derived steps; trials and reflexes check relations on a decided read-back; the evaluator's arm
  `full_owner_yes`; a skill applies only when its post states each relation of the plan's goal. Figures in
  [evidence](evidence/2026-12-11-n22-development/README.md).
- **N23** (this pass): the documents to 184632c5, the decision records ADR-136 to ADR-144, six traces, the console's
  web-off sentence, the README's counts.

## The development records

Each is a development record, exploratory, with a stand-in for the model on the public `development` split,
families B and C, two seeds, 172 tasks per arm. None is evidence: no registered run exists.

| Record | Made at | What it measured | What it shows |
|---|---|---|---|
| [N12](evidence/2026-12-10-n12-development/README.md) | `e4844b4b` | five arms; planted bad skills; the self-verification gap | every arm 39 of 172 with the same verdict on every task; false verification 16 of 45; 1 of 64 planted bad skills eligible: defects found, nothing about learning |
| [N18](evidence/2026-12-10-n18-development/README.md) | `65ac252d` | `learning_off` and `full` after the seven fixes | 89 of 172 in both arms (the fixes, not learning); no episode verified, so no learning mechanism had an input; 0 of 64 planted eligible |
| [N20](evidence/2026-12-11-n20-development/README.md) | `869e62ce` | the same after R-18 | 90 of 172 in both arms; 75 episodes verified, false verification 0 of 75; induction made no skill (`value_not_recorded`) |
| [N22](evidence/2026-12-11-n22-development/README.md) | `f2dffdd3` | four arms after R-19; planted content skills | 89 of 172 in every arm; 0 of 95 planted eligible, 0 of 10 good rejected; 7 of 172 tasks by reflex in `full_owner_yes` and `skills_validated`, 7 of 7 passed by the checker, model calls on those tasks 28 to 7; checker success unchanged; `full` (nobody promoting) equals `learning_off` |
| V1 (live validation) | - | host tests, the live model in the loop, kind choice's measurement, a bounded live development run | not recorded when this was written <!-- LEAD: update after V1 --> |

## Known defects left in the tree (at 184632c5)

1. A refused task ends with outcome `refused` and the right report, but its end event is still of kind `failed`
   ([TRACES.md](TRACES.md) trace 3).
2. The report's action block says `"reflex": false, "skill": null` for a task a skill carried: the runner does not
   pass them to `report.build` ([TRACES.md](TRACES.md) trace 6).
3. `nsf nervous status` counts results by level for your machine only, and `explain` names a device by its id
   ([TRACES.md](TRACES.md) trace 5).
4. Grounding's `not_before` (a structure older than the screenshot) is not passed by the loop; a device still shows
   the label it asked with; the database checks only a name's form and uniqueness, not the common words; restoring
   from the trash has a check-then-rename race; a halt's signature has no freshness check.
5. Induction cannot separate two transforms that share one class of verbs and roles (`not_aligned`).
6. Owner overrides in `mobile.env` are not read; `adb` from the host tools outside their container is not verified;
   cached action predicates are not added to the step's checks; devices are not pushed a stop (they learn of it at
   their next call).
7. A skill stalled for three nights is stored as `trial_failed` with evidence `insufficient`; Sleep's `when` judges a
   grant's expiry by the wall clock.

Fixed since 159288ae: the refused report's wording and reason (S2b, N18), the doubled `verify` event (N20), the
N12 defects (N18), ASSIMILATION's Cua sentence and the README's test counts (N23: 18,335 collected without
`tests/e2e`). The full list of limits is [LIMITATIONS.md](LIMITATIONS.md).

## Decisions: ANSWERED

On 2026-12-10 the owner wrote: "Continue with verification, evals work. Once completed and validate, answer standing
questions with the ai recommended answers to complete the nervous-system work. Once validated then proceed with merge
into main and push". So each standing question is answered with the lead's recommendation (SPEC 20.2 and the log).

| | Question | Answer | What was built |
|---|---|---|---|
| D-N1 | Which places, if any, does setup offer to allow? | As built: only a folder the owner types, asked in a terminal, up to lasting changes | setup step `actions` (N16) |
| D-N2 | May skills promote themselves (`validated`) by default? | No: `owner` | nothing to build: the shipped policy |
| D-N3 | Install a vision model? | Yes (the owner, earlier) | installed, on demand |
| D-N4 | Install phone tooling? | Yes (the owner, earlier) | installed, the practice phone |
| D-N5 | On which machine do benchmarks run? | The Mac Studio, later | nothing yet |
| D-N6 | May family members or MCP clients start actions? | MCP never; family members later | nothing: Pocket and voice still cannot start an action |
| D-N7 | Should actions stop needing the web switch on? | Yes | built by N21; the console's sentence updated by N23 (ADR-142) |
| D-N8 | A forget does not reach a skill copy on an offline device until it reconnects: accept? | Accept | recorded in GAPS |
| D-N9 | Should the mesh listener start by itself? | No: manual | nothing to build |
| D-N10 | Offer live keyboard injection on the owner's desktop session? | Probe only | nothing to build |
| D-N11 | Freeze the registration? | No, not yet | not frozen: there is no registered run |
| D-N12 | Give CI a working bubblewrap? | Yes | built by N21 in CI's tests job; not verified until a push runs it |
| - | Run the live development command? | Yes, after N20, bounded, in the background | lane V1 <!-- LEAD: update after V1 --> |
| - | Measure kind choice's model path before it may offer actions? | Yes, before the model path opens | lane V1 <!-- LEAD: update after V1 --> |
| - | Pair a real phone, and by which method? | The six-digit code method | chosen, not built |
| - | The vision provider's row in the owner's live configuration | The commands are handed to the owner (it writes the owner's live data) | nothing written by a lane |
| - | The trash: may anything but the owner delete from it for good? | Only the owner's command (`nsf nervous trash empty`) | built by N21 (ADR-144) |
| - | Merge `nervous-system` into `main` and push | Yes, once validated | not done when this was written |

## Not checked

- Any task with the live answer model; vision inside a task; a real phone; the owner's desktop session; macOS; a
  Cua computer; a remote website; WebKit; CI (x86); a second machine; any public benchmark.
  <!-- LEAD: update after V1 -->
- Families A, D, E and F through the run harness.
- The README's `nsf nervous` lines were checked against `--help` under a scratch home; the setup step's terminal
  wording was checked by its tests, not by a person at a terminal.
- What became of the first review's eighth low finding (the log does not say).
- The second review's fixes and lanes N19 to N22 were not reviewed again by a separate security pass.

# The nervous system (NERVOUS): where it stands

Drafted 2026-12-10 by lane N16 on `nervous-n16`, from `nervous-system` at 159288ae, before any merge into `main`.
*log* is the state log `.omc/handoffs/nervous.md` (not in the repository). Nothing of the programme has been pushed;
the branch has not met CI.

## The question, and the answer so far

The owner's directive of 2026-12-10 asks for a nervous system: your Neuro agent perceives places (web pages, files,
terminals, services, desktops, phones), acts in them through the most structured level each offers, checks what
it did, and learns procedures from what it did, all inside the same individual, under the owner's control.

The answer so far: the machinery is built and tested with a scripted model and a stand-in; two levels ran live
through product code outside a task (the vision model, the practice phone). **Nothing shows that your Neuro agent
learned, improved or became more capable**: there is no registered run, and the development runs with the stand-in
gave every arm the same verdict on every task. With the shipped settings nothing acts until the owner allows a
place, Sleep's nervous steps run only when Sleep is on (it ships off), and a skill becomes active only by the owner's
word (promotion policy `owner`).

## What is in the tree

| Part | Built | Run | Reviewed by a separate pass | Result that may be cited | On by default |
|---|---|---|---|---|---|
| Vocabulary, schema 29-32, settings (`vocab.py`, `config.py`) | yes | tests | yes (first review) | none needed | the tables exist; nothing is written without a grant |
| Authority and grants (`authority.py`, `grants.py`, `nsf nervous grant/revoke/stop`) | yes | tests, the development runs | yes (first review; second review reported, fixes running) | the first review's 3 high and 6 medium findings fixed, with tests | inert: no grant exists until the owner writes one |
| Intake and kind choice (`intake.py`, `intent.py`) | yes: rules path | tests | first review (cues) | none | offers `act` only with a live grant; the model path is closed |
| The loop and runner (`loop.py`, `runner.py`, `verify.py`, `report.py`) | yes | tests with a scripted model; the stand-in's development runs | second review (reported) | false verification 16 of 45 before R-12, none of the five pinned wrong plans verified after it (stand-in) | only for an action task |
| Levels: files and terminal (`levels/cli.py`, `levels/sandbox.py`) | yes | tests in a real sandbox; development runs | yes | none beyond the development record | only under a grant |
| Level: service (`levels/api_mcp.py`, `levels/api_http.py`) | yes | tests with a fixture server; family C runs | yes | none | only under a grant |
| Levels: web (`levels/structure_web.py`, `levels/input_web.py`) | yes | headless Chromium on loopback pages | partly (first review read little of `structure_web`) | none | only under a grant |
| Levels: desktop (AT-SPI, wtype, macOS AX and input, Cua organ) | yes; macOS declared only | a recorded tree; recorded Cua answers | partly | none | only under a grant; live keyboard behind `live_session` |
| Level: vision (`levels/vision.py`, on-demand `vision` service) | yes | live in its lane's host test, outside a task | second review (gateway images) | 60 targets, 98.3 % found | the service is on demand, never started by setup |
| Levels: phone (`levels/mobile.py`, Appium and Mobilerun organs) | yes | live on the practice phone in its lane's host test | partly | 5 of 5 on the practice phone | only under a grant; loopback serials only |
| Routing (`routing.py`) | yes | tests; development runs (one level per place) | second review | none (regret 0.0 over places with one level shows nothing) | yes, under a grant |
| Skills, trials, reflexes (`skills.py`, `trials.py`, `reflex.py`) | yes | tests; planted skills | second review | 1 of 64 planted bad skills eligible under R-13; 0 of 6 good rejected (stand-in) | induction and replay trials yes under a grant; promotion `owner` |
| Consolidation and regulation (`consolidate.py`, `regulation.py`, Sleep sub-steps) | yes | tests | second review | none | background pass hourly under a grant, replay only; Sleep ships off |
| Device mesh (`mesh/`) | yes | two instances on loopback | second review (findings being fixed) | none | no: the listener starts only by the owner's command |
| Observability (`status.py`, `explain.py`, `observe.py`) | yes | tests; [TRACES.md](TRACES.md) | partly | none needed | yes |
| Organs from outside projects (`organs/`) | yes | recordings, the practice phone | partly | none | only under a grant; optional extras |
| The evaluator (`acceptance/nervous/`) | yes: families A-F worlds; B and C driven | development split, stand-in only | no separate review of its wall | a draft registration ([REGISTRATION.md](REGISTRATION.md)); the development record | not part of the product |
| Benchmark adapters (OSWorld, WebArena, AndroidWorld) | dry-run mappings | fixture task files | no | none: no benchmark ran | not part of the product |
| Setup's optional folder question (`setup_cli.py`, step `actions`) | yes (this lane) | `tests/test_setup_actions.py` | no | none | asked only in a terminal while no grant exists; Enter skips |
| Documents, decision records (ADR-125 to ADR-135), README section | yes (this lane) | the repository's text checks | no | none | |

## Being changed while this was written

The sentences marked "(being changed: see STATUS)" in these documents describe 159288ae. These lanes were changing
that code; their outcome is not described here.

- **N18** (branch `nervous-n18`): the step prompt's budget for the text a read returned; trial variants that move the
  other files, and no anchor by position alone; an objective asking for permanence is never carried out by the
  trash; the trash rule; a `derived` value source (closed transforms); family C's per-tool risks; the outcome reason
  of a refused path; then the three stand-in measurements again.
- **N19** (branch `nervous-n19`): `nervous.explore`, discovering from the record and practising only in the sandbox,
  as a new consolidation part (nothing practised at the default `night_operations` 0).
- **The second security review's fixes** (S2a, S2b): device routing only when the objective names both the device's
  label and a place of its grant, labels set by the owner at approval (R-14); a stricter skill-source rule (R-15);
  narratives carry no values and only from the same grant (R-16); more protected folders refused for grants (R-17);
  and the review's other findings.

## Known defects left in the tree (at 159288ae)

1. A refused task's report says "the result did not pass the final check", and the episode's and task's outcome
   reason is null (N17 leftover D1; [TRACES.md](TRACES.md) trace 3).
2. The final check's `verify` decision event is written twice (seen in all three traces; found by this lane,
   cause not traced).
3. The N12 defects listed under N18 above.
4. Owner overrides in `mobile.env` are not read; `adb` from the host tools outside their container is not verified;
   cached action predicates are not added to the step's checks; devices are not pushed a stop (they learn of it at
   their next call).
5. A skill stalled for three nights is stored as `trial_failed` with evidence `insufficient`; Sleep's `when` judges a
   grant's expiry by the wall clock.
6. docs/nervous/ASSIMILATION.md still says a Cua computer cannot be granted; N17 made it grantable (application
   grants carry `cua`). Not edited by this lane.
7. The README's test counts (badge and Testing section) were written on 2026-12-09 for 15,321 collected tests; the
   lead's gate collected 17,999 on 159288ae. No scanner checks them; this lane left them for the landing.

The full list of limits is [LIMITATIONS.md](LIMITATIONS.md).

## Decisions that wait for the owner

Each with the lead's recommendation (SPEC 20.2 and the log).

| | Question | The lead's recommendation |
|---|---|---|
| D-N1 | Which places, if any, does setup offer to allow? | Only a folder the owner types, asked in a terminal, up to lasting changes; nothing without a terminal. Built that way by this lane (setup step `actions`); the owner may still say no to the question being there at all. |
| D-N2 | May skills promote themselves (`validated`) by default? | No: `owner` until a registered verdict shows live demotion under 5 % on the confirmation set. |
| D-N3 | Install a vision model? | Answered by the owner: yes (installed, on demand). |
| D-N4 | Install phone tooling? | Answered by the owner: yes (installed, practice phone). |
| D-N5 | On which machine do benchmarks run? | The Mac Studio for OSWorld and AndroidWorld subsets; WebArena needs x86. |
| D-N6 | May family members or MCP clients start actions? | MCP never; family members later, with per-member grants. Pocket and voice carry the family tag today, so they cannot start actions; deciding this decides whether they can. |
| D-N7 | Should actions stop needing the web switch on? | Answered by the owner: yes. Built by lane N21 (branch `nervous-n21`): an action needs a live grant and readable, not-halted settings, not web research. |
| D-N8 | A forget does not reach a skill copy on an offline device until it reconnects: accept? | Accept the gap (recorded in GAPS). |
| D-N9 | Should the mesh listener start by itself? | No: manual until a real second machine is in use. |
| D-N10 | Offer live keyboard injection on the owner's desktop session? | Not beyond `nsf nervous probe`. |
| D-N11 | Freeze the registration? | Only after the owner has read the development record. |
| D-N12 | Give CI a working bubblewrap? | Answered by the owner: yes. Lane N21 added the install and a probe step to CI's tests job; not verified until a push runs it. |
| New | Push `nervous-system` (and `ci-fix-470a70f7`)? | The owner's word. |
| New | Run the live development command (about 344 tasks, 3.4 to 8.3 M tokens, 6 to 11.5 hours on the owner's model server)? | The owner's word; after N18's fixes. |
| New | Pair a real phone, and by which method? | The six-digit code method (the QR method needs mDNS). |
| New | Measure kind choice's model path (`scripts/measure_act_choice.py`, needs the live model) before it may offer actions? | Yes, before the model path opens. |
| New | Move the vision weights into the product's model folder? | The lead's step; not recorded as done. |

## Not checked

- Any task with the live answer model; vision inside a task; a real phone; the owner's desktop session; macOS; a
  Cua computer; a remote website; WebKit; CI (x86); a second machine; any public benchmark.
- Families A, D, E and F through the run harness.
- The README's `nsf nervous` lines were checked against `--help` under a scratch home; the setup step's terminal
  wording was checked by its tests, not by a person at a terminal.
- What became of the first review's eighth low finding (the log does not say).
- The traces of SPEC 16.4 beyond the three in [TRACES.md](TRACES.md) (a web form, a reflex, a delegated step).

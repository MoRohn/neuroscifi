# LIVING baseline: the web interface before the programme's work

These are the "before" numbers for the LIVING programme: what the web interface does today, measured by
`scripts/ui/living_measure.py` on the untouched tree. After the work, run the same command again and compare the two
`measure.json` files with `--compare`. The script prints every number with its change, then every text that
differs (compositions, entity names, slot names, shift sources).

- **Product tree measured:** branch `living` at `8935a6f` (main, 2026-12-08). Nothing under `src/` has changed
  since: `git diff 8935a6f dbec425 -- src` is empty.
- **Script that produced these numbers:** the committed `scripts/ui/living_measure.py` at `dbec425`, run from a
  clean tree. `measure.json` records commit `dbec425`, `tree_dirty: false` (checked over `src`, `scripts` and
  `tests`), `dirty_paths: []`, and `script_matches_commit: true` (the running script's SHA-256 equals the
  committed file's). An earlier baseline (commit `aecbc0e`) was made by an uncommitted working copy of the script.
  It was replaced by this one. One column, springs settle in part c, was re-measured later with a corrected rule
  on the same old tree (see part c).
- **Measured:** 2026-12-08 21:11 EST (02:11 UTC on 2026-12-09), one run of all eight parts on all three devices.
  It took 1161 s and recorded no gap.
- **Host:** aarch64, Linux 7.3, 20 CPUs, 122 GB memory, Python 3.12.16, Playwright 1.64.1, Playwright's own
  Chromium 156.0.8078.4, headless. **This host is a desktop-class machine, not a phone.** Frame times, script
  costs and the 4x CPU throttle describe this host's Chromium, not a phone's browser. The "tablet" and "phone" are
  the viewport size, touch and mobile flags of Pocket, and nothing more.
- **Files:** `baseline/measure.json` holds every number (schema `nsf.living.measure/1`).
  `baseline/pictures/<device>-<state>-<theme>.webp` holds 66 pictures: 11 states × 3 devices × light/dark.
  `baseline/recordings/<device>-<sequence>.webp` holds 6 recordings: the research sequence and the connection
  sequence on each device. The folder is 2.4 MB.

## The numbers that matter most

| | console | tablet | phone |
|---|---:|---:|---:|
| Persistent elements, first open (sum a-d, first screen) | 9 | 8 | 8 |
| Persistent elements while research runs (reading) | 12 | 27 | 24 |
| Persistent elements with the report open (screen / document) | 37 / 119 | 33 / 54 | 26 / 54 |
| Fixture states that draw the creature (of 46) | 30 | 30 | 30 |
| Compositions in use across the 46 states | 23 | 23 | 23 |
| Visible animation resets over the 6 research changes (slot, kind) | 1 (m1, spin) | 1 (m1, spin) | 1 (m1, spin) |
| Visible resets of a slot whose motion did not change, all 8 changes | 0 | 0 | 0 |
| Research changes that replace a shown slot's animation state (not visible by itself) | 5 of 6 | 5 of 6 | 6 of 6 |
| State arrival → entity's first changed frame, research changes (ms, range) | 2.6-12.4 | 2.7-16.9 | 1.5-14.7 |
| Cause → state arrives in the page, research changes (ms, range) | 192-433 | 1354-2012 | 1428-2358 |
| Settle after a research change (ms, range) | 359-1379 | 30-765 | 30-752; 8839 once |
| Peak point speed (viewBox units/s, max over the sequence) | 259.9 | 260.8 | 260.8 |
| Lost connection shown after going offline (s) | 4.9 | 1.2 | 3.7 |
| Back online shown after reconnecting (s) | 23.5 | 3.6 | 3.6 |
| rAF interval p95 at rest / in motion, 1x (ms) | 16.7 / 16.7 | 16.8 / 16.8 | 16.8 / 16.8 |
| Long frames (>33 ms), all six samples at 1x and 4x | 1 (1x, transition) | 0 | 0 |
| Entity script per frame p95 at rest / in motion, 1x (ms) | 0.3 / 2.0 | 1.9 / 2.2 | 2.0 / 2.2 |
| DOM nodes / event listeners (DevTools) | 2731 / 174 | 1388 / 230 | 1390 / 230 |
| Heap change after 200 transitions, 1x / 4x (KB) | +73.1 / +117.8 | -38.1 / +30.1 | +179.3 / +206.9 |
| Presence requests per 10 s at rest | 0 (long-poll) | 4 | 4 |
| CLS while the answer arrives (no recent input) | 0.0015 | 0.4101 | 0.0213 |
| Entity box moved, Enter → report shown (px) | 486 (opening the report) | 362 | 202 |
| Enter → the ask box's own first change (ms) | 10.3 | 8.6 | 12.0 |
| Enter → first visible change outside the ask box (ms) | 27.0 | 25.2 | 28.7 |
| Enter → entity's first changed frame (ms) | 394 | 809 | 595 |
| axe-core violations, every state | 0 | 0 | 0 |

Reading the table:

- **Elements.** The console keeps the research view lean while a run is going (12). Pocket shows the
  research view at once: Enter moves the page to Research, which triples the count (24-27). With the report
  open, the console's document holds 119 persistent elements, against 54 on Pocket.
- **The creature.** It is visible in 30 of the 46 real states. The other 16 draw an object in the body slot:
  the bubble, rocket, bulb, flask, map, cube, gear, headband, mound and mountain. The drawing agrees with EXPLORE_A
  §2's table in all 46 states on all three devices.
- **Animation resets.** At every scene commit the engine (`motion.mjs`) gives each shown slot a new animation
  state, and restarts the decay clock. Only two things show on screen:
  - a `spin` or `orbit` phase that had wound away from 0 goes back to 0;
  - a decaying motion that had faded starts again at full strength (counted here below 90 %).

  `swing`, `shift`, `bob` and `twinkle` are waves of absolute time, so a new state object changes nothing for them.
  Measured that way, there is one visible reset per device: the spinning `m1` at question accepted → searching,
  where the motion changes anyway. No slot resets visibly while keeping the same motion. The raw "state replaced"
  count (5-6 of 6 research changes) is kept as a separate number. Its slots are all wave motions (`twinkle`,
  `swing`, `bob`, `dots`), so it is not visible by itself.
- **Timing.** The entity reacts within one frame of a state reaching the page. What a person waits for is the
  delivery. The console's long-poll answers in 0.2-0.4 s. Pocket asks every 2 s while something runs, so a change
  reaches it 1.4-2.4 s after it happened.
- **After Enter.** The first thing that changes is the ask box itself: its button, 9-12 ms after Enter. The
  first change outside the ask box is the presence line under the entity, 25-29 ms after Enter. The entity
  changes only when the next state arrives: 0.4 s on the console, 0.6-0.8 s on Pocket.
- **Connection.** The console sees a lost connection only when its open long-poll ends, and it needs about 20 s
  to see the connection back, because of its retry backoff (1 s doubling to 30 s). Pocket shows both within its next
  ask (1.2-3.7 s and 3.6 s).
- **Frames.** Frame pacing held at 60 Hz in every sample, even at 4x CPU throttle, with one frame over 33 ms
  (the console's transition sample at 1x). On this host the page is far from its frame budget: DevTools script time
  is 0.2-2.2 ms per frame. Across the two runs the heap moved between -161 and +207 KB after 200 transitions
  (garbage collection timing). That shows no steady growth, but it is not fine enough to show a small leak. Nodes
  stayed the same and listeners grew by 4 on Pocket.
- **Layout.** On the tablet the research body and footer shift while the answer arrives (CLS 0.41, one
  shift of 0.41). On the console the large shift (0.42, `div.grid`) comes from opening the report. It follows a
  click, so it is excluded from CLS by definition, and there the entity moves 486 px to the side column and shrinks by
  164 px. On Pocket the entity moves 202-362 px when Enter takes the page to Research.
- **Peak point speed** is about 260 units/s on every device, which matches the engine's speed limit per point coordinate (`BUDGET.maxVelocity: 260`, contracts.mjs).
  It shows when a change reaches the limit, but it cannot tell apart changes faster than that.

## How it was measured

One command, run from the repository root:

```
PYTHONPATH=src python scripts/ui/living_measure.py --out docs/living/baseline --label before
python scripts/ui/living_measure.py --compare docs/living/baseline/measure.json AFTER/measure.json
```

`--only` takes part names or the brief's letters (`--only a,g`), `--devices` takes `console,tablet,phone`.

**Where it runs.** Everything is in the script's own process on 127.0.0.1, over a scratch folder it deletes at the
end. Each part on each device gets a fresh scratch individual. The console runs with its embedded research worker.
Pocket runs as a bridge with a paired page and a research worker thread. The "public web" is the offline fixture web:
three `.example` pages that answer the question, plus two search results whose pages no host serves (that is the
failed task). No service of the host is contacted, and the owner's individual, data folders and HOME are never
opened. The research is the real pipeline. The script uses one seam, and only inside its own process:
`orchestrator._Run.stage` can hold a run at a stage until the script releases it. That way each of the four stages of
a real run can be looked at for as long as a measurement needs.

**What is added, and to what.** Nothing is added to the product. The measuring browser alone gets a fetch observer
(the presence replies and when they arrived), a `PerformanceObserver` for layout shifts, a `MutationObserver`
(the first visible change outside the entity) and a `requestAnimationFrame` sampler. For each frame the sampler
records the largest move of any drawn point of the entity's figure, in viewBox units (the figure is 100 units wide).
For the engine's own state (spring error, animation phases), the script finds the page's `Presence` instance through
DevTools (`Runtime.queryObjects` on the prototype exported by `/presence/presence.mjs`). If a later tree has no such
class, those numbers are recorded as absent and nothing fails. The same rule holds for every selector the script
uses: they are listed together at the top of the script.

**Devices.** The console at 1440x900, Pocket on a tablet at 820x1180 and on a phone at 390x844 (touch, mobile).
Light theme throughout, plus dark for the pictures. Device scale 1. Motion is not reduced. Chromium is headless.

**Per part:**

- **a census**: `tests/e2e/census.py` `census_two` (method 2) on each state, judged against each app's inventory
  rows, with landing `body > header, main > :not([hidden]), body > footer`. The entity is excluded by census.py
  itself. Categories: a navigation, b controls, c bordered or filled containers, d headings, e words outside those,
  f coloured elements. "sum a-d" is the number to compare. g counts the words that are visually hidden; h counts the
  controls that are closed.
- **b vocabulary**: each fixture of `tests/presence/fixtures/cognitive_states.json` (what the aggregator derives for
  real rows) is served as the page's own `/api/presence` reply through `page.route`. The page's channel then runs as
  usual. The console's long-poll is held until the next state, and Pocket gets `unchanged` for a version it already
  has. Busy states come first, then calm ones, then the lost connection (503) and the signed-out state (403, last,
  because it stops the channel). The voice fixture is delivered as the page's `nsf:voice` event. Recorded per state:
  the scene (`window.__nsfPresence.scene()`: composition and tier), whether both eye marks are drawn, and whether
  they sit inside the body's box ("creature by drawing"). Each body is also checked against the table of EXPLORE_A §2 (copied into the script as `CREATURE_BODIES` and `OBJECT_BODIES`)
  ("creature/object by table").
- **c transitions**: the sequence idle → question accepted → searching → reading → verifying → writing → finished.
  Each change is caused by the script (Enter, then releasing a gate) and held 2.5 s. Then connected → lost → back
  (`context.set_offline`). Per change:
  - *arrival*: when the presence reply carrying the change reached the page, after the cause. For lost, the first
    failed request; for back, the first answered one.
  - *commit*: the first frame with the new state.
  - *first changed frame*: the first frame whose largest point move is above max(0.5, 1.5 × the largest move in the
    second before arrival).
  - *settle*: the first frame after which every frame is as quiet as the last 0.7 s of the hold.
  - *springs settle* (corrected rule, the column re-measured on 2026-12-08, see part c):
    - **What it is.** The time until the largest gap between a drawn point and its target stays below 1.25 times
      the largest gap of the hold's last 0.7 s (never below 0.5 units). So it reports the end of the change only
      when the change is over before that last 0.7 s.
    - **When it is blank.** It is blank, with the reason in `springs_settle_note`, when the change arrived inside
      that last 0.7 s. It is also blank when that threshold is more than 5 units, or more than half of the change's
      own largest gap: the mark of an error that stays, oscillates or jumps late.
    - **Stored beside it:** the threshold (`springs_calm_threshold`), the tail's largest gap
      (`springs_tail_err_max`), the change's largest gap (`springs_peak_err`), their ratio (`springs_calm_share`),
      and the slots still waiting for their new definition at the window's end (`slots_pending_at_end`).
    - **The half was calibrated** on the 48 real rows of both engines (old 8935a6f and L2a 5266366, all devices,
      research and connection changes):
      - every row whose change was over early had a ratio of 0.008-0.213;
      - the 4 rows whose change arrived in the tail had 1.25 (a tail that holds the change's peak gives 1.25 by
        construction).

      0.5 lies more than twice above the first and 2.5 times below the second. On stand-ins of a stuck, an
      oscillating and a late-jumping error, and of a late arrival, the rule gives no number. The rule proposed
      first (calm from the tail, no guard) gave 1-3 ms for them.
    - **The 5-unit cap** is there because the half is relative and real changes have a largest gap of 9-62 units
      (the figure is 100 wide): at a 60-unit change, a gap stuck at 12 or 24 units, or swinging 0..14, stays under
      half and would still get a time. The cap was read off the same 48 rows: every row with a number has a
      threshold of at most 2.84 (old engine) and 2.90 (L2a), and the rows blank for a tail arrival sit at about 10.96.
      5 is about 1.7 times the largest real calm, so it changes no row of either run; the stuck-12, stuck-24 and
      oscillating-14 stand-ins at a 60-unit change give no number.
    - **The first rule** (a fixed 0.5 units) counted a slot that keeps animating, lagging its own moving target,
      as an unsettled change.
  - *peak point speed*: units/s up to settle.
  - *visible resets*: shown slots that visibly restart at a scene commit. Every commit gives each shown slot a new
    animation state, but only two cases show on screen (motion.mjs): a `spin`/`orbit` phase that had wound away
    from 0 (more than 0.05 rad) goes back to 0, or a decaying motion that had faded below 90 % starts again at
    full. "Same motion" is the part of those whose animation definition did not change, so the restart has no
    cause.
  - *state replaced, not visible*: every shown animated slot whose state object was replaced, with its anim kinds.
    The comparison stays open 300 ms after a scene change, because since the L2a engine a changed slot takes its
    new definition 80-130 ms after the scene change (by its role). Replacements after the scene-change frame are
    marked `late` and are not counted as scene commits. A decay's age is the slot's own (`bornAt`) where the engine
    has it. **On the L2a engine this is a different quantity from the baseline's:** the old engine replaced every
    shown animated slot at each scene change, while L2a replaces only a slot whose definition changed. Compare the
    two as different columns, not as a drop.
    For wave motions (`swing`, `shift`, `bob`, `twinkle`, `dots`) this changes nothing on screen.
    It is kept as its own number so that a change of engine can be seen.
- **d frames**: at 1x and 4x CPU throttle (DevTools `Emulation.setCPUThrottlingRate`), each on a fresh individual.
  Three samples: at rest 10 s (requests counted), in continuous motion 5 s (a run held at Reading), and a transition
  over 2.5 s (Reading released to Verifying). For each sample:
  - a plain rAF clock gives the page's frame intervals, with long frames above 20 and 33 ms;
  - `window.__nsfPresence` gives the entity's own frames and its script time per frame;
  - DevTools gives script, layout and style time per page frame.

  Then 200 `nsf:voice` reports 30 ms apart, with heap, nodes and listeners after a forced GC, before and after.
- **e layout** and **f responsiveness**: one natural run (no gates): type, wait 3 s, Enter. Layout shifts are summed
  from Enter to the end of the run, on the page where the question was asked. "CLS (no recent input)" is the
  standard figure; "all shifts" also counts the shifts that follow input, which on Pocket includes the move to
  Research caused by Enter. Opening the report is measured separately.
  f: two numbers, both taken from a MutationObserver outside the entity and then the next frame:
  - Enter to the first visible change anywhere. In every run so far this was the ask box's own change (its button);
  - Enter to the first visible change outside the ask box's own form.

  Only attribute changes that alter what is drawn count (`hidden`, `class`, `style`, `open`, `aria-hidden`,
  `disabled`, `value`, `aria-busy`), and on `<html>`/`<body>` only `class` and `hidden`. Bookkeeping such as
  `data-inflight` and the `--ask-h` height variable does not count. Then Enter to the entity's first changed frame
  and to its new state.
- **g a11y**: axe-core (`node_modules/axe-core`, evaluated through DevTools so the page's CSP stays as served),
  violations per state. The entity's accessible name comes from the DevTools accessibility tree, plus the text of its
  live regions. Tab stops: the number of Tab presses (and Shift+Tab) from the ask box to the first control named
  "Cancel…", while a run is held at Reading. Since LIVING S1 (fix round 2, P1) the script reports four numbers and
  never a minimum: from the ask field to Cancel forward and backward (`forward`, `backward`, as in the baseline), and
  from Cancel back to the field forward and backward (`back_to_field_forward`, `back_to_field_backward`). The
  baseline's `fewest` is no longer written. The baseline's numbers below are the first two (field to Cancel).
- **h pictures**: one picture per state and device, light and dark (`pictures/`). Host-specific text is masked, and
  a picture whose text shows a host path, the host's name or a loopback address is refused. There is also one
  recording per sequence of c and device (`recordings/`). Both come from the real interface with real runs, made by
  Chromium's screencast and encoded to animated WebP at 10 fps.

## All the numbers

Each table is generated from `baseline/measure.json` (rounded as stored). A dash means the value was not reached (in the "first rule" springs column: the gap never stayed below 0.5
units within the hold).

### a census per state (first screen; sum a-d of the first screen and of the whole document)

#### console

| state | entity shows | a | b | c | d | e | f | sum a-d (screen) | sum a-d (document) | g words | h closed |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| first_open | resting / resting | 2 | 3 | 4 | 0 | 0 | 0 | 9 | 9 | 11 | 20 |
| typing | idle / present | 2 | 3 | 4 | 0 | 0 | 0 | 9 | 9 | 11 | 20 |
| question_accepted | waiting / waiting | 2 | 5 | 5 | 0 | 27 | 0 | 12 | 12 | 12 | 20 |
| searching | searching / researching | 2 | 5 | 5 | 0 | 3 | 0 | 12 | 12 | 12 | 20 |
| reading | reading / reading | 2 | 5 | 5 | 0 | 3 | 0 | 12 | 12 | 12 | 20 |
| verifying | verifying / evaluating evidence | 2 | 5 | 5 | 0 | 8 | 0 | 12 | 12 | 12 | 20 |
| writing | generating / responding | 2 | 5 | 5 | 0 | 6 | 0 | 12 | 12 | 12 | 20 |
| answer_arrived | waiting / asking | 3 | 4 | 6 | 0 | 14 | 0 | 13 | 13 | 17 | 21 |
| report_open | waiting / asking | 3 | 9 | 21 | 4 | 152 | 0 | 37 | 119 | 36 | 28 |
| failed_task | waiting / error | 3 | 7 | 21 | 4 | 132 | 0 | 35 | 94 | 41 | 28 |
| disconnected | waiting / disconnected | 3 | 8 | 15 | 6 | 144 | 4 | 32 | 109 | 73 | 28 |

#### tablet

| state | entity shows | a | b | c | d | e | f | sum a-d (screen) | sum a-d (document) | g words | h closed |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| first_open | idle / present | 2 | 3 | 3 | 0 | 0 | 0 | 8 | 8 | 48 | 13 |
| typing | idle / present | 2 | 3 | 3 | 0 | 0 | 0 | 8 | 8 | 48 | 13 |
| question_accepted | waiting / waiting | 2 | 9 | 10 | 5 | 123 | 0 | 26 | 26 | 68 | 14 |
| searching | searching / researching | 2 | 10 | 10 | 5 | 112 | 0 | 27 | 27 | 59 | 14 |
| reading | reading / reading | 2 | 10 | 10 | 5 | 112 | 0 | 27 | 27 | 59 | 14 |
| verifying | verifying / evaluating evidence | 2 | 10 | 10 | 5 | 124 | 0 | 27 | 27 | 65 | 14 |
| writing | generating / responding | 2 | 10 | 10 | 5 | 130 | 0 | 27 | 27 | 65 | 14 |
| answer_arrived | responding / achievement | 2 | 11 | 14 | 6 | 170 | 2 | 33 | 54 | 57 | 15 |
| report_open | responding / achievement | 2 | 11 | 14 | 6 | 170 | 2 | 33 | 54 | 57 | 15 |
| failed_task | responding / achievement | 2 | 4 | 4 | 0 | 15 | 0 | 10 | 10 | 51 | 14 |
| disconnected | waiting / disconnected | 3 | 5 | 5 | 0 | 13 | 1 | 13 | 13 | 55 | 15 |

#### phone

| state | entity shows | a | b | c | d | e | f | sum a-d (screen) | sum a-d (document) | g words | h closed |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| first_open | idle / present | 2 | 3 | 3 | 0 | 0 | 0 | 8 | 8 | 48 | 13 |
| typing | idle / present | 2 | 3 | 3 | 0 | 0 | 0 | 8 | 8 | 48 | 13 |
| question_accepted | waiting / waiting | 2 | 9 | 9 | 3 | 97 | 0 | 23 | 26 | 68 | 14 |
| searching | searching / researching | 2 | 10 | 10 | 3 | 88 | 0 | 25 | 27 | 59 | 14 |
| reading | reading / reading | 2 | 10 | 9 | 3 | 104 | 0 | 24 | 27 | 65 | 14 |
| verifying | verifying / evaluating evidence | 2 | 8 | 10 | 2 | 78 | 0 | 22 | 27 | 65 | 14 |
| writing | generating / responding | 2 | 8 | 10 | 2 | 74 | 0 | 22 | 27 | 65 | 14 |
| answer_arrived | responding / achievement | 2 | 9 | 12 | 3 | 113 | 2 | 26 | 54 | 57 | 15 |
| report_open | responding / achievement | 2 | 9 | 12 | 3 | 113 | 2 | 26 | 54 | 57 | 15 |
| failed_task | waiting / error | 2 | 4 | 4 | 0 | 31 | 0 | 10 | 10 | 62 | 14 |
| disconnected | waiting / disconnected | 3 | 5 | 5 | 0 | 8 | 1 | 13 | 13 | 60 | 15 |

### b vocabulary

| device | states | creature (drawing) | eyes drawn | creature (table) | object (table) | agree | compositions | not delivered |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| console | 46 | 30 | 30 | 30 | 16 | 46 | 23 | none |
| tablet | 46 | 30 | 30 | 30 | 16 | 46 | 23 | none |
| phone | 46 | 30 | 30 | 30 | 16 | 46 | 23 | none |

| fixture | console | tablet | phone |
|---|---:|---:|---:|
| analyzing_graph | computing (A) creature | computing (A) creature | computing (A) creature |
| background_finished | achievement (A) object | achievement (A) object | achievement (A) object |
| blend_background_beside | researching (A) creature | researching (A) creature | researching (A) creature |
| blend_research_consolidation | reading (A) creature | reading (A) creature | reading (A) creature |
| blend_research_reasoning | researching (A) creature | researching (A) creature | researching (A) creature |
| comparing | comparing (B) creature | comparing (B) creature | comparing (B) creature |
| consolidating | construction (A) object | construction (A) object | construction (A) object |
| executing_tool | execution (A) object | execution (A) object | execution (A) object |
| interpreting_voice | thinking (A) creature | thinking (A) creature | thinking (A) creature |
| listening_server | listening (A) object | listening (A) object | listening (A) object |
| making_artifact | construction (A) object | construction (A) object | construction (A) object |
| model_call | responding (A) object | responding (A) object | responding (A) object |
| monitor_finding | discovery (A) object | discovery (A) object | discovery (A) object |
| nearmiss_research_finding | reading (A) creature | reading (A) creature | reading (A) creature |
| nearmiss_research_report | researching (A) creature | researching (A) creature | researching (A) creature |
| nearmiss_research_writing | reading (A) creature | reading (A) creature | reading (A) creature |
| nearmiss_two_foreground | researching (A) creature | researching (A) creature | researching (A) creature |
| planning_query | exploration (A) object | exploration (A) object | exploration (A) object |
| predicting | ideation (A) object | ideation (A) object | ideation (A) object |
| question_and_finished | asking (A-system) creature | asking (A-system) creature | asking (A-system) creature |
| question_fresh | asking (A-system) creature | asking (A-system) creature | asking (A-system) creature |
| question_newer | asking (A-system) creature | asking (A-system) creature | asking (A-system) creature |
| queued | waiting (A-system) creature | waiting (A-system) creature | waiting (A-system) creature |
| reading | reading (A) creature | reading (A) creature | reading (A) creature |
| reading_upload | reading (A) creature | reading (A) creature | reading (A) creature |
| reasoning_model | thinking (A) creature | thinking (A) creature | thinking (A) creature |
| research_background | exploring (A) creature | exploring (A) creature | exploring (A) creature |
| searching | researching (A) creature | researching (A) creature | researching (A) creature |
| simulating | experiment (A) object | experiment (A) object | experiment (A) object |
| speaking_voice | responding (A) object | responding (A) object | responding (A) object |
| task_failed | error (A-system) creature | error (A-system) creature | error (A-system) creature |
| task_finished | achievement (A) object | achievement (A) object | achievement (A) object |
| task_finished_partial | achievement (A) object | achievement (A) object | achievement (A) object |
| task_recovering | recovering (A-system) creature | recovering (A-system) creature | recovering (A-system) creature |
| tasks_finished_two | achievement (A) object | achievement (A) object | achievement (A) object |
| verifying | evaluating evidence (B) creature | evaluating evidence (B) creature | evaluating evidence (B) creature |
| writes_paused | reading (A) creature | reading (A) creature | reading (A) creature |
| writing_report | responding (A) object | responding (A) object | responding (A) object |
| idle_ready | present (A) creature | present (A) creature | present (A) creature |
| idle_resting | resting (A) creature | resting (A) creature | resting (A) creature |
| listening_local | listening (A) object | listening (A) object | listening (A) object |
| memory_pressure | resting (A) creature | resting (A) creature | resting (A) creature |
| question_stale | resting (A) creature | resting (A) creature | resting (A) creature |
| speech_engines_down | resting (A) creature | resting (A) creature | resting (A) creature |
| connection_lost | disconnected (A-system) creature | disconnected (A-system) creature | disconnected (A-system) creature |
| signed_out | disconnected (A-system) creature | disconnected (A-system) creature | disconnected (A-system) creature |

### c transitions

**One column was re-measured.** "springs settle ms (corrected rule)" (`ms_to_settle_springs` in measure.json) was
re-measured on 2026-12-08 at 22:00 EST. It used the corrected rule (living_measure.py at c26dc7e) on the same old
tree, 8935a6f, in a `git archive` with the corrected script placed in it: `--only transitions`, all three devices,
142 s, 0 gaps. The value under the first rule stays beside it, as "first rule" (`ms_to_settle_springs_old_rule`).
The script was then given two more guards (80961f0): blank when no frame falls in the last 0.7 s, and computed
even without a first changed frame. Every one of the 24 rows has both, so these guards change none of them.

- The first rule gave 269-545 ms, one 8406 ms (the phone's two-commit finish), and 4 dashes.
- The corrected rule gives 240-584 ms for 22 rows. It leaves the 2 Pocket idle → question accepted rows blank,
  because that change arrives in the hold's last 0.7 s.
- The two columns come from different runs (corrected 22:00, first rule 21:11), so a difference between them mixes
  the rule and the run: it is not a like-for-like test of the rule (e.g. the phone's writing → finished, 8406 vs
  340 ms, had a second commit only in the 21:11 run).

Every other number of this part and of the file is from the run of 21:11 EST (`measure.json` keeps a note of this
under `remeasured`).

"Visible resets" are shown slots whose spin/orbit phase went back to 0 from a wound position, or whose decaying motion had faded below 90 % and starts again at full. "Same motion" is the part of those whose motion did not change. "State replaced" counts every shown animated slot that got a new animation state object at the commit: for wave motions (swing, shift, bob, twinkle) that is not visible.

#### console

| change | arrival after cause ms | commit ms | first changed frame ms | settle ms | springs settle ms (corrected rule) | springs settle ms (first rule) | peak speed units/s | visible resets | of which same motion | state replaced, not visible (kinds) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| idle -> question accepted | 433.0 | 2.6 | 2.6 | 752.6 | 280.4 | 269.3 | 45.8 | none | none | none |
| question accepted -> searching | 192.4 | 9.4 | 9.4 | 359.4 | 524.6 | 526.0 | 259.9 | m1 | none | m1 (spin) |
| searching -> reading | 335.1 | 7.7 | 7.7 | 757.7 | 341.4 | 341.1 | 213.8 | none | none | a0 (twinkle), m0 (swing) |
| reading -> verifying | 257.9 | 11.5 | 11.5 | 628.2 | 583.6 | 544.9 | 186.1 | none | none | a0 (twinkle), a1 (twinkle), a2 (twinkle), m1 (swing) |
| verifying -> writing | 221.3 | 12.4 | 12.4 | 1379.0 | 275.4 | — | 241.9 | none | none | m0 (swing), m1 (swing) |
| writing -> finished | 283.1 | 8.5 | 8.5 | 758.4 | 240.4 | — | 69.3 | none | none | a0 (twinkle), a1 (twinkle) |
| connected -> lost | 4632.5 | 213.1 | 213.1 | 963.2 | 537.5 | 529.9 | 160.8 | none | none | a0 (bob), a1 (bob) |
| lost -> back | 20361.1 | 2.7 | 19.3 | 752.6 | 303.4 | 319.3 | 163.5 | none | none | none |

Offline until shown 4.9 s, online until shown 23.5 s.

#### tablet

| change | arrival after cause ms | commit ms | first changed frame ms | settle ms | springs settle ms (corrected rule) | springs settle ms (first rule) | peak speed units/s | visible resets | of which same motion | state replaced, not visible (kinds) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| idle -> question accepted | 2012.2 | 13.1 | 13.1 | 29.7 | blank: the change arrived in the tail | 279.7 | 28.9 | none | none | none |
| question accepted -> searching | 1353.5 | 16.2 | 16.2 | 399.6 | 386.2 | 532.9 | 260.8 | m1 | none | m1 (spin) |
| searching -> reading | 1420.5 | 14.7 | 14.7 | 764.7 | 336.5 | 348.0 | 221.1 | none | none | a0 (twinkle), m0 (swing) |
| reading -> verifying | 1470.6 | 16.9 | 16.9 | 716.9 | 336.3 | 350.2 | 189.2 | none | none | a0 (twinkle), a1 (twinkle), a2 (twinkle), m1 (swing) |
| verifying -> writing | 1502.5 | 2.7 | 2.7 | 752.8 | 289.0 | — | 241.9 | none | none | m0 (swing), m1 (swing) |
| writing -> finished | 1455.4 | 3.3 | 3.3 | 753.3 | 346.7 | 469.9 | 259.9 | none | none | a0 (twinkle), m0 (dots), m1 (dots), m2 (dots) |
| connected -> lost | 1176.0 | 16.4 | 16.4 | 766.3 | 343.2 | 349.6 | 222.2 | none | none | none |
| lost -> back | 432.9 | 14.6 | 31.2 | 764.6 | 331.0 | 331.2 | 162.0 | none | none | none |

Offline until shown 1.2 s, online until shown 3.6 s.

#### phone

| change | arrival after cause ms | commit ms | first changed frame ms | settle ms | springs settle ms (corrected rule) | springs settle ms (first rule) | peak speed units/s | visible resets | of which same motion | state replaced, not visible (kinds) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| idle -> question accepted | 2358.1 | 13.6 | 13.6 | 30.2 | blank: the change arrived in the tail | 280.2 | 29.5 | none | none | a0 (twinkle), a1 (twinkle), a2 (twinkle) |
| question accepted -> searching | 1635.0 | 14.7 | 14.7 | 398.1 | 528.0 | 531.3 | 260.8 | m1 | none | m1 (spin) |
| searching -> reading | 1503.1 | 2.2 | 2.2 | 752.2 | 349.7 | 335.5 | 207.2 | none | none | a0 (twinkle), m0 (swing) |
| reading -> verifying | 1428.2 | 2.7 | 2.7 | 652.7 | 342.3 | 336.0 | 188.0 | none | none | a0 (twinkle), a1 (twinkle), a2 (twinkle), m1 (swing) |
| verifying -> writing | 1440 | 1.5 | 1.5 | 751.5 | 272.3 | — | 241.6 | none | none | m0 (swing), m1 (swing) |
| writing -> finished | 1451.2 | 6.1 | 6.1 | 8839.1 | 339.8 | 8405.8 | 259.9 | none | none | a0 (swing/twinkle), m0 (dots), m1 (dots), m2 (dots) |
| connected -> lost | 3596.0 | 5.9 | 5.9 | 755.8 | 335.8 | 322.5 | 160.5 | none | none | a0 (twinkle), a1 (twinkle), a2 (twinkle) |
| lost -> back | 447.0 | 5.5 | 22.2 | 755.5 | 316.8 | 322.2 | 163.5 | none | none | none |

Offline until shown 3.7 s, online until shown 3.6 s.

### d frames

#### console

| sample | frames | p50 ms | p95 ms | max ms | >20 ms | >33 ms | entity frames | entity script p50 | entity script p95 | devtools script ms/frame | requests/10 s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| x1 rest_10s | 601 | 16.7 | 16.7 | 16.8 | 0 | 0 | 602 | 0.2 | 0.3 | 0.211 | 0 |
| x1 motion_5s | 300 | 16.7 | 16.7 | 16.8 | 0 | 0 | 302 | 1.7 | 2 | 1.618 |  |
| x1 transition_2_5s | 149 | 16.7 | 16.8 | 33.4 | 1 | 1 | 150 | 2.2 | 2.6 | 2.21 |  |
| x4 rest_10s | 600 | 16.7 | 16.7 | 16.8 | 0 | 0 | 601 | 0.5 | 1.1 | 0.539 | 0 |
| x4 motion_5s | 300 | 16.7 | 16.7 | 16.8 | 0 | 0 | 302 | 0.7 | 1.2 | 0.772 |  |
| x4 transition_2_5s | 150 | 16.7 | 16.7 | 16.8 | 0 | 0 | 151 | 0.8 | 1.3 | 0.959 |  |

| rate | scene commits/200 | heap before KB | heap after KB | delta KB | nodes before | nodes after | elements | listeners before | listeners after |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| x1 | 11 | 3700.9 | 3774.0 | 73.1 | 2731 | 2731 | 1133→1133 | 174 | 174 |
| x4 | 13 | 3637.9 | 3755.7 | 117.8 | 2731 | 2731 | 1133→1133 | 174 | 174 |

#### tablet

| sample | frames | p50 ms | p95 ms | max ms | >20 ms | >33 ms | entity frames | entity script p50 | entity script p95 | devtools script ms/frame | requests/10 s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| x1 rest_10s | 600 | 16.7 | 16.8 | 16.8 | 0 | 0 | 603 | 0.3 | 1.9 | 0.665 | 4 |
| x1 motion_5s | 301 | 16.7 | 16.8 | 16.8 | 0 | 0 | 302 | 1.5 | 2.2 | 1.317 |  |
| x1 transition_2_5s | 151 | 16.7 | 16.8 | 16.8 | 0 | 0 | 152 | 0.4 | 0.5 | 0.425 |  |
| x4 rest_10s | 600 | 16.7 | 16.8 | 16.8 | 0 | 0 | 603 | 0.7 | 1.2 | 0.731 | 4 |
| x4 motion_5s | 300 | 16.7 | 16.7 | 16.8 | 0 | 0 | 301 | 0.7 | 1.1 | 0.723 |  |
| x4 transition_2_5s | 150 | 16.7 | 16.7 | 16.8 | 0 | 0 | 150 | 0.7 | 1.3 | 0.757 |  |

| rate | scene commits/200 | heap before KB | heap after KB | delta KB | nodes before | nodes after | elements | listeners before | listeners after |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| x1 | 19 | 4428.8 | 4390.7 | -38.1 | 1388 | 1388 | 713→713 | 230 | 234 |
| x4 | 18 | 4297.1 | 4327.2 | 30.1 | 1390 | 1390 | 713→713 | 230 | 234 |

#### phone

| sample | frames | p50 ms | p95 ms | max ms | >20 ms | >33 ms | entity frames | entity script p50 | entity script p95 | devtools script ms/frame | requests/10 s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| x1 rest_10s | 601 | 16.7 | 16.8 | 16.8 | 0 | 0 | 601 | 0.4 | 2 | 0.898 | 4 |
| x1 motion_5s | 300 | 16.7 | 16.8 | 16.8 | 0 | 0 | 302 | 0.5 | 2.2 | 1.22 |  |
| x1 transition_2_5s | 150 | 16.7 | 16.7 | 16.8 | 0 | 0 | 151 | 0.4 | 0.6 | 0.478 |  |
| x4 rest_10s | 601 | 16.7 | 16.7 | 16.8 | 0 | 0 | 602 | 0.7 | 1.2 | 0.739 | 4 |
| x4 motion_5s | 300 | 16.7 | 16.7 | 16.8 | 0 | 0 | 302 | 0.7 | 1.3 | 0.784 |  |
| x4 transition_2_5s | 151 | 16.7 | 16.8 | 16.8 | 0 | 0 | 151 | 0.8 | 1.3 | 0.836 |  |

| rate | scene commits/200 | heap before KB | heap after KB | delta KB | nodes before | nodes after | elements | listeners before | listeners after |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| x1 | 18 | 4308.1 | 4487.4 | 179.3 | 1390 | 1390 | 713→713 | 230 | 234 |
| x4 | 20 | 4183.7 | 4390.6 | 206.9 | 1388 | 1388 | 713→713 | 230 | 234 |

### e layout

| device | phase | CLS (no recent input) | all shifts | shifts | largest | largest from | entity moved px | entity size change px |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| console | answer_arriving | 0.0015 | 0.0098 | 4 | 0.005 | form#askForm.ask-composer | 0.0 | 0 |
| console | opening_report | 0 | 0.5992 | 2 | 0.4153 | div.grid | 486.2 | 164 |
| tablet | answer_arriving | 0.4101 | 0.5913 | 6 | 0.4101 | div#researchbody, footer | 362.1 | 176 |
| tablet | opening_report | 0 | 0 | 0 | 0.0 |  | 362.1 | 176 |
| phone | answer_arriving | 0.0213 | 0.1856 | 5 | 0.1295 | main#main | 201.5 | 108.7 |
| phone | opening_report | 0 | 0 | 0 | 0.0 |  | 201.5 | 108.7 |

### f responsiveness

| device | Enter → first visible change ms | where | Enter → first change outside the ask box ms | where | Enter → entity first changed frame ms | Enter → entity new state ms | new state |
|---|---:|---:|---:|---:|---:|---:|---:|
| console | 10.3 | button#askBtn.ask-btn (ask box) | 27.0 | p#presenceLine.presence-line | 393.6 | 393.6 | waiting |
| tablet | 8.6 | button#researchsubmit.ask-btn (ask box) | 25.2 | p#presenceLine.presence-line | 808.6 | 808.6 | responding |
| phone | 12.0 | button#researchsubmit.ask-btn (ask box) | 28.7 | p#presenceLine.presence-line | 595.3 | 228.6 | idle |

### g a11y

#### console (Tab presses from the ask box to Cancel while a run reads: 9 forward, 1 with Shift+Tab)

| state | axe violations | nodes | serious/critical | rules | entity name | polite live text |
|---|---:|---:|---:|---:|---:|---:|
| first_open | 0 | 0 | 0 | none | Your Neuro agent: Resting. Show details | Resting. Nothing is running; conserving resources. |
| typing | 0 | 0 | 0 | none | Your Neuro agent: Present and ready. Show details | Present and ready. Ready; nothing is running. |
| question_accepted | 0 | 0 | 0 | none | Your Neuro agent: Waiting. Show details | Waiting. “Was the Zephyr compiler version 4.2.0 released?”. Queued for the research worker |
| searching | 0 | 0 | 0 | none | Your Neuro agent: Searching for sources. Show details | Searching for sources (step 1 of 4). “Was the Zephyr compiler version 4.2.0 released?”. |
| reading | 0 | 0 | 0 | none | Your Neuro agent: Reading sources. Show details | Planning (step 1 of 4). “Was the Zephyr compiler version 4.2.0 released?”. Planning the we |
| verifying | 0 | 0 | 0 | none | Your Neuro agent: Verifying evidence. Show details | Verifying evidence (step 3 of 4). “Was the Zephyr compiler version 4.2.0 released?”. Check |
| writing | 0 | 0 | 0 | none | Your Neuro agent: Writing a response. Show details | Writing a response (step 4 of 4). “Was the Zephyr compiler version 4.2.0 released?”. Writi |
| answer_arrived | 0 | 0 | 0 | none | Your Neuro agent: Waiting for your answer. Show details |  |
| report_open | 0 | 0 | 0 | none | Your Neuro agent: Waiting for your answer. Show details |  |
| failed_task | 0 | 0 | 0 | none | Your Neuro agent: A task failed. Show details |  |
| disconnected | 0 | 0 | 0 | none | Your Neuro agent: Not connected. Show details |  |

#### tablet (Tab presses from the ask box to Cancel while a run reads: 6 forward, 1 with Shift+Tab)

| state | axe violations | nodes | serious/critical | rules | entity name | polite live text |
|---|---:|---:|---:|---:|---:|---:|
| first_open | 0 | 0 | 0 | none | Your Neuro agent: Present and ready. Show details | Present and ready. Ready; nothing is running. |
| typing | 0 | 0 | 0 | none | Your Neuro agent: Present and ready. Show details | Present and ready. Ready; nothing is running. |
| question_accepted | 0 | 0 | 0 | none | Your Neuro agent: Waiting. Show details | Waiting. “Was the Zephyr compiler version 4.2.0 released?”. Queued for the research worker |
| searching | 0 | 0 | 0 | none | Your Neuro agent: Searching for sources. Show details | Searching for sources (step 1 of 4). “Was the Zephyr compiler version 4.2.0 released?”. |
| reading | 0 | 0 | 0 | none | Your Neuro agent: Reading sources. Show details | Reading sources (step 2 of 4). “Was the Zephyr compiler version 4.2.0 released?”. |
| verifying | 0 | 0 | 0 | none | Your Neuro agent: Verifying evidence. Show details | Verifying evidence (step 3 of 4). “Was the Zephyr compiler version 4.2.0 released?”. Check |
| writing | 0 | 0 | 0 | none | Your Neuro agent: Writing a response. Show details | Writing a response (step 4 of 4). “Was the Zephyr compiler version 4.2.0 released?”. Writi |
| answer_arrived | 0 | 0 | 0 | none | Your Neuro agent: Finished. Show details | Finished. “Was the Zephyr compiler version 4.2.0 released?”. Research finished. |
| report_open | 0 | 0 | 0 | none | Your Neuro agent: Finished. Show details | Finished. “Was the Zephyr compiler version 4.2.0 released?”. Research finished. |
| failed_task | 0 | 0 | 0 | none | Your Neuro agent: A task failed. Show details |  |
| disconnected | 0 | 0 | 0 | none | Your Neuro agent: Not connected. Show details | Not connected. Connection lost; activity unknown. Note: connection lost. |

#### phone (Tab presses from the ask box to Cancel while a run reads: 6 forward, 1 with Shift+Tab)

| state | axe violations | nodes | serious/critical | rules | entity name | polite live text |
|---|---:|---:|---:|---:|---:|---:|
| first_open | 0 | 0 | 0 | none | Your Neuro agent: Present and ready. Show details | Present and ready. Ready; nothing is running. |
| typing | 0 | 0 | 0 | none | Your Neuro agent: Present and ready. Show details | Present and ready. Ready; nothing is running. |
| question_accepted | 0 | 0 | 0 | none | Your Neuro agent: Waiting. Show details | Waiting. “Was the Zephyr compiler version 4.2.0 released?”. Queued for the research worker |
| searching | 0 | 0 | 0 | none | Your Neuro agent: Searching for sources. Show details | Searching for sources (step 1 of 4). “Was the Zephyr compiler version 4.2.0 released?”. |
| reading | 0 | 0 | 0 | none | Your Neuro agent: Reading sources. Show details | Reading sources (step 2 of 4). “Was the Zephyr compiler version 4.2.0 released?”. |
| verifying | 0 | 0 | 0 | none | Your Neuro agent: Verifying evidence. Show details | Verifying evidence (step 3 of 4). “Was the Zephyr compiler version 4.2.0 released?”. Check |
| writing | 0 | 0 | 0 | none | Your Neuro agent: Writing a response. Show details | Writing a response (step 4 of 4). “Was the Zephyr compiler version 4.2.0 released?”. Writi |
| answer_arrived | 0 | 0 | 0 | none | Your Neuro agent: Finished. Show details | Finished. “Was the Zephyr compiler version 4.2.0 released?”. Research finished. |
| report_open | 0 | 0 | 0 | none | Your Neuro agent: Finished. Show details | Finished. “Was the Zephyr compiler version 4.2.0 released?”. Research finished. |
| failed_task | 0 | 0 | 0 | none | Your Neuro agent: A task failed. Show details |  |
| disconnected | 0 | 0 | 0 | none | Your Neuro agent: Not connected. Show details | Not connected. Connection lost; activity unknown. Note: connection lost. |

## Notes on single values

- **Tab stops after LIVING S1 (P1).** With S1 the forward walk from the field to Cancel grows (console 9 to 10, tablet
  and phone 6 to 13) while the backward walk stays 1 everywhere; from Cancel back to the field it is 1 forward and 9
  (console) or 12 (tablet, phone) backward (measured 2026-12-09 on S1, `--only a11y`). This is not a longer way to Cancel: before S1 the
  forward walk reached the card's (Pocket) or the report's second Cancel below the field; the owner's answer 4 left
  the thread's Cancel, above the field, as the only one, so the forward walk now wraps round the whole page to it. The
  product is unchanged on this point; the script reports all four walks so neither number is read as the other.
- **The layout window after LIVING S1 (P2).** The phone's "CLS while the answer arrives" ends when the interface says
  the run ended. Until S1 Pocket said it on the card's stage line (`#researchstage`); S1 removed that line, so
  commit d55aaa49 ends Pocket's window at the ask box's line (`#researchmsg`), which says it a little later. Measured
  with that same window on both trees, the phone gives 0.035 / 0.846 / 0.035 / 0.035 on the base (6150d1c3) and 0.021
  to 0.152 on S1; the tablet 0.410 to 0.416 on the base and 0.053 to 0.121 on S1. The large runs on both trees come
  from one race that exists on the base: the run's end and its report arrive in different frames, so the card, the
  list row above it (its stage text shrinks from two lines to one, 22 px) and the footer move between them. S1 keeps
  the card's room while its task runs (`data-running`), which removed the footer's part; the 22 px row is the list's
  own row (`research-ui.mjs drawTasks`), drawn as before S1, so holding its height is a change outside S1's scope.

- **Census, failed task and disconnected.** These two states are measured where the sequence leaves the page. On the
  console that is still the open report (asking from the composer does not navigate), so their counts include the
  report. On Pocket the failing question is asked from Presence, and the counts are of the page as it then stands.
  The pictures show each state exactly as counted.
- **The console's finished state.** After the run ends, the console's entity shows `asking` ("Waiting for your
  answer"), not `achievement`, and the header shows "1 question". Pocket shows `achievement` ("Finished"). Why
  the console prefers the open question was not investigated; it is recorded as it is.
- **The failed task** is real. Its two search results point at hosts no fixture serves, every read fails, and the
  run ends as `failed`. The interface words every failed run as "This research stopped because of an error inside
  the research worker". The raw reason stays under Technical detail.
- **Tablet, failed task: the entity still says "Finished".** The script takes this state once the interface says the
  run failed. The entity shows "A task failed" for 8 s only, and Pocket asks every 10 s at rest. In this run the
  tablet's entity still showed the previous run's `achievement` when the failure was shown. In the first run it
  showed `error`. The census row and the pictures show the state as it was.
- **Console, held at Reading: the live text says "Planning".** The entity's accessible name said "Reading sources",
  but its polite live region still held "Planning (step 1 of 4)". In the first run it said "Reading sources (step 2 of
  4)". The live region's text lags the state by an amount the script does not control, so read the per-state live
  text as a sample, not a rule.
- **Pocket, idle → question accepted, "settles" in 30 ms.** This is not a settle time. On Pocket that state
  arrived 2.0-2.4 s into its 2.5 s hold (the next 2 s ask), so the quiet tail the settle is judged against
  overlaps the change itself. `settled_inside_window` is false for both rows. The change is also the smallest of
  the sequence (peak 29 units/s, against 46 on the console).
- **Phone, writing → finished, settles in 8839 ms.** That window runs until the interface says the run ended. It
  holds two scene commits and ends at `idle`/`present`: the finished scene, then the return to idle. The settle is
  that of the second change, not of the first.
- **Phone, Enter → entity new state.** The value is a scene commit with the same activity (`idle`). It is most
  likely the entity moving to Research's smaller stage, since its box moves and shrinks in the same run (part e).
  The new activity follows at a later 2 s ask.
- **Requests at rest.** The console keeps one long-poll open for up to 20 s, so a 10 s window holds 0 or 1 request.
  Pocket asks every 2 s while something runs and every 10 s at rest. The frame part's "rest" sample follows page
  load, when Pocket is still on its 2 s pace, hence 4.
- **Repeatability.** The committed baseline is one run. Before it came a first full run (the replaced baseline)
  and partial runs made while building the script. Together they show how much single values move:
  - CLS while the answer arrives: phone 0.0346, 0.0346 and 0.0213; tablet 0.4101 both times; console 0.0023 and
    0.0015.
  - Arrival and first-frame times stayed in the same ranges.
  - On the console, three settle times repeated within 10 ms (idle → accepted 753-761, searching 353-359,
    finished 753-760). Two did not: reading → verifying gave 309, 437, 628 and 765 ms, and verifying → writing gave
    1076, 1190, 1379 and 1488 ms. A settle depends on where the figure is in its ambient loop when the change
    comes. One first changed frame was once 216 ms instead of about 10.
  - Heap after 200 transitions ranged from -161 to +207 KB.

  Compare settle times by their range over several runs rather than by one value. Treat a heap difference under
  about 250 KB as noise.

## What could not be measured, and why

- **A real phone or tablet.** Only this host's Chromium was used. CPU throttling slows script, not the GPU,
  compositor or network. A phone's frame budget and memory pressure are not represented.
- **Safari / WebKit.** Not measured. Playwright's WebKit on this host renders up to about 490 ms apart, so its
  frame numbers would be meaningless. The owner-approved WebKit container was not used for a measuring run.
- **The entity's internals without a product hook.** Springs settling, animation resets and the scene commit are
  read from the page's own `Presence` instance, found through DevTools (`Runtime.queryObjects`). Nothing was added
  to the product. If a later tree renames the module or the class, these three numbers are recorded as absent. The
  geometric numbers (first changed frame, settle, peak speed) come from the drawn SVG and do not depend on the
  probe.
- **Any stage of a run without the gate.** A natural run on this fixture web takes 2.1-3.2 s from Enter to the
  answer, so the four stages can only be held still by the in-process gate on `orchestrator._Run.stage`. The e/f
  run uses no gate. Its timings are those of a natural run.
- **The console's lost connection on its own clock.** It is noticed only when the open long-poll ends. The time to
  see it (4.9 s here, 0.8-6.2 s across runs) depends on when that poll started, not on the interface.
- **A visible reset, as seen.** The reset counts are derived from the engine's rules: which anim kinds keep a
  phase, how far it had wound, and how far a decay had faded. They are not judged from pixels. A spin wound to
  a full turn (a multiple of 2π) counts as not visible, which is what it is.
- **The rendered quality of motion.** The recordings are Chromium screencasts at 10 fps. They show what happens,
  but not how smooth it looks at 60 Hz. The frame numbers are the measure of smoothness.

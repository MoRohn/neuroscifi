# Motion engine

> Since 2026-12-15 the main figure is always [the living body](MORPHOGENESIS.md), with reduced motion too. This engine
> still holds the drawn scenes and signs, and its pointer, keystroke, scroll, voice and gesture inputs are the body's
> reflexes.

Source: `src/neuroscifi/presence/web/motion.mjs` (engine) and `renderer.mjs` (`Player`, the frame loop).

## Springs

Every coordinate of every slot follows its target on a damped spring: `a = k(target − x) − c·v`, with `c = 2·ζ·√k`,
`k` and `ζ` from the slot's role (below; the body keeps `k = 140`, `ζ = 0.8`, slightly underdamped, so there is a soft
elastic settle). Integration is semi-implicit Euler, sub-stepped to ≤1/120 s. Accelerations are clamped to 5200
units/s² and velocities to 260 units/s (`BUDGET`) for every role. A morph across the whole canvas therefore takes at
least ~0.4 s, and nothing can jump.

- **Morphing**: shapes with the same point count interpolate point by point. `geometry.align()` re-orders the new
  points to the nearest cyclic start and direction.
- **Appearing or leaving**: a new slot grows out of its own centroid, and a slot that is no longer needed shrinks
  into its centroid while fading. This is an intermediate abstraction instead of a crossfade.
- **Interruption**: `setScene` changes only the targets. Positions and velocities carry over, so an interrupted
  morph continues smoothly from where it is (tested: four scene changes 4–9 frames apart give a per-frame
  displacement ≤ vmax·dt, `client_check.mjs`; in the browser, a voice barge-in moves the body ≤20 units per 16 ms
  sample and the recorded peak point speed stays ≤260).
- **Fills** (flask liquid, flame, flag) switch only once the morph is within 2.5 units, so a filled shape never
  smears.

## Unchanged slots keep their life

Each planned slot has a definition key (`slotKey`: its points, outline, tone, width, fill, dash and its animations
with their parameters). `setScene` leaves a slot whose key did not change alone: its animation phase (a gear's angle,
an orbiting dot's place), its decay age and its alignment carry on. Decay is per slot: a slot's clock (`bornAt`)
starts when it takes its definition. So a condition mark arriving, a background dot starting or a size change no
longer makes the gears jump back to their start or the resting "z" bob again for another 12 s. A slot hidden by a
size class and shown again, or given another shape, starts afresh. Tested: a re-plan that only adds an overlay leaves
the spin phase, the base and the decay clock of the untouched slots exactly where they were (`motion_check.mjs`).

## Overlapping action

On a change, each slot starts after the delay of its role, on its own spring (`ROLES`), so a change reads as one
creature moving rather than fourteen paths arriving together:

| Role | Slots | Start delay | Stiffness k | Damping ζ |
|---|---|---|---|---|
| eyes | `eyeL`, `eyeR` | 0 ms | 150 | 0.8 |
| body | `body` | 25 ms | 140 | 0.8 |
| held | object slots the composition names in `held` | 50 ms | 135 | 0.78 |
| standing | `ground`, the other `m0`-`m5` | 80 ms | 125 | 0.8 |
| spark | the other `a0`-`a3` | 130 ms | 95 | 0.86 |

The whole stagger is 130 ms. The condition marks are slots like any other: `m5` takes the standing delay and `a3`
the spark delay, so a "!" or "?" appears or leaves up to 130 ms after the state changed. A slot's role (its spring,
and whether it is held) switches with the definition it belongs to: a slot whose new definition waits keeps its old
role until that definition starts, and starts with the role of the latest scene that asked for it (the same new
shape, held now: it starts held); an unchanged slot takes its new role at once. The eyes lead by only 25 ms, so they
stay with the body they sit in (at the velocity limit 25 ms is at most 6.5 units). The delay holds back the new
target only: until its start the spring keeps following the slot's previous target with its velocity, so nothing
stops, jumps or loses speed. A newer scene that arrives inside a delay replaces the definition that waits and never
moves its start later; a scene that comes back to the definition the slot already has cancels what waited. A slot
waiting for its start counts as motion (the loop runs at the display rate). Instant scenes (first paint) and still
drawing (`engine.reduced`) have no delay. The velocity and acceleration limits hold for every role; measured under
node, the same 15-unit move reaches 90 % in about 240 ms for the eyes, 250 ms for the body and 330 ms for a spark,
counted from each start, and the whole change settles in 0.5 s.

## Pose rig

Display-time channels, each on its own spring (sub-stepped like the physics), beside the life layer (`RIG`):

| Channel | Meaning | Rest | Hard limits | Fastest change |
|---|---|---|---|---|
| `shiftX`, `shiftY` | travel of the figure | 0 | each ±8, and the vector within 8 units | 60 units/s |
| `lean` | rotation about the ground contact, degrees | 0 | ±8° | 40°/s |
| `squash` | `x·(1+q)`, `y/(1+q)` about the ground contact: the area is kept exactly | 0 | ±0.074 (each axis within ±8 %) | 0.6/s |
| `eyeX`, `eyeY` | move of the eye pair | 0 | within 3 units | 40 units/s |
| `eyeOpen` | height of each eye about its own centre: 1 as drawn, 0 shut | 1 | 0 to 1 | 14/s |
| `eyeWide` | added height of each eye | 0 | ±25 % | 3/s |

`engine.pose({lean: 3, squash: 0.04}, {hold: 0.4})` sets the targets of the named channels (others keep theirs),
clamped to the limits; after `hold` seconds (none: held until `relax()` or another pose) each eases back to rest.
The body, the eye pair and held objects take the rig's transform; standing objects, sparks and the ground do not.
A pose is ignored (not stored) under still drawing (`engine.reduced`) and while dim; going dim eases a pose back to
rest, and a loop restart (`rest()`) drops it. `pose()` returns whether it set any channel; a `hold` that is not a number of seconds
releases at once. While a channel moves the loop answers at `LIFE.responsiveFps`; at rest the rig skips every
channel and leaves the drawing untouched.

**How the rig and the life layer add up.** The rig is applied after the life layer, to what it drew:
`display = Rig(Life(physics))`. The life layer keeps its own behaviour and its pinned bounds (they are measured with
the rig at rest). The rig moves a point by at most `8 + 0.22·r` units, where `r` is the point's distance from the
ground contact (8 of travel; 8 % of scale and 8° of lean add at most `(0.08 + 2·sin 4°)·r`), and the eyes by at most
3 more units plus their own height. So the combined offset from the physics is at most the life layer's bound plus
`8 + 0.22·r` (plus 3 and the eye's height for the eyes). Both are display-time: the physics, its velocity limit and
its continuity pins do not see them. Measured under node, a storm of both (the rig flipped between its limits every
other frame, three scroll events, a keystroke and a gaze flip per frame) moves the drawing by at most 80 units/s,
under the physics budget of 260.

## Objects that move with the body

A composition may name `held` slots (object slots only, `HOLDABLE`; the validator rejects the body, the eyes, the
ground and slots the scene does not have; a hidden held slot is simply not drawn). The planner carries the list to
the scene; an overlay that takes a slot removes it from the list. The engine gives a held slot the body's display transform (voice swell, breath and
keystroke squash about the ground contact, the pointer lean, the scroll inertia, the rig) instead of the props'
drift, so it stays put against the body; it does not take the body's contour flow or the eyes' gaze. Held or not is
not part of the slot's definition: a slot that starts or stops being held eases between the two transforms in about
0.3 s, without a jump. None of today's 23 compositions holds anything, so nothing drawn changes; `motion_check.mjs`
holds a mark in a test composition and shows it moving exactly with the body through breath, scroll, keystrokes and
a rig pose, while the same mark standing does not.

## Continuous motion (applied to targets, never positions)

| Kind | Used by | Driven by |
|---|---|---|
| swing (rotate ±amp about a pivot) | thinking orbit, telescope scan, leaves, flag | motion energy |
| spin (integrated phase) | gears, clock hand, recovering arrow | motion energy |
| orbit (centroid along a circle) | background-activity dot | motion energy (≥0.4) |
| shift / bob / converge | speed lines, bubbles, cubes organising | motion energy |
| twinkle (scale about own centre) | accent strokes | motion energy |
| level (vertical scale) | listening bars | **measured RMS level only**; without a level the bars stay still |
| dots (bounce) | responding dots | measured output level while speaking, else intensity |
| decay | resting z's | exponential decay (12 s), then stillness |

Motion energy is `(0.35 + 0.65·smoothed intensity) × {low 0.5, normal 1, high 1.4} × (0.5 subtle) × (0.5 battery
saver)`.

## Life layer (motion.mjs `LIFE`)

While it is on screen the entity is never frozen. On top of the spring positions sits a continuous **life field**:
what is drawn is `physics position + life`, computed once per frame (`engine.view(slot)`). The physics keeps its
own guarantees (settling, velocity limits, interruption without snapping), and the life layer never re-plans a scene.
Every input is a real signal; nothing here invents activity.

| Component | What moves | Driven by |
|---|---|---|
| contour flow | the body outline, three slow radial harmonics (2, 3, 5 lobes; periods 9.1, 6.3, 4.3 s) | intensity of the real activity: 1.1 % of the body radius at rest, up to 3 % when busy, + 5.5 % × the measured audio level; the phases speed up with both |
| breath | body and eyes, vertical scale about the ground contact | 1.2 % over 6.4 s at rest, up to 2.2 % over 2.9 s at full intensity |
| attention | eyes (up to 8 % of the body radius) and a slight lean of the whole body (3.5 %) | the direction to the owner's pointer or last touch, from the largest view on screen; back to rest after 6 s without a move (1.6 s after a touch) or when the mouse leaves the window |
| inertia | body, eyes and (at 55 %) props | scrolling anywhere on the page: each scroll step pushes a target that decays, and an underdamped spring follows it; soft limits (tanh) of 5 units up and 1.2 down, so nothing sticks at a bound |
| squash | body and eyes: a quick spring | each keystroke in a text field |
| voice swell | body and eyes by up to 4.5 % (props half) | the measured audio level, in real time (fast attack, slower release) |
| ripple | one wave round the outline (≈0.12 s attack, ≈0.55 s decay) | a real stage transition of the task being shown (its `step i of n` changes; a switch to another task does not count) |
| light | the halo behind the figure on an interaction stage: strength and reach (`engine.glow()`) | intensity, audio level, the ripple; a slow breath at rest; low while dim |
| props | a vertical drift, out of phase per slot | as the breath; the ground never moves |

Vigour scales the whole layer: the owner's *Motion intensity* (low 0.5, normal 1, high 1.4) × 0.5 for background work ×
0.5 on battery saver × 0.55 while the window is in the background. **Dim**: while disconnected, signed out or not
yet connected (nothing is known about the individual's activity) vigour drops to 0.3, the light falls and attention
is off, so the entity never looks lively about a state it cannot know.

Measured with `motion.mjs` under node, Normal intensity, the canonical *present* body (radius 34.8 units): the drawn
outline stays within 2.2 % of the body radius of the physics at rest (0.8 units), 5 % when busy and 7 % at High;
props drift 0.3 units at rest, 0.8 when busy and 1.1 at High. Every input is smoothed or integrated, and inputs are
ignored while the life layer is off and dropped when the loop restarts after a pause (`rest()`), so nothing piles
up and lands later. `client_check.mjs` drives a storm (three scroll events per frame for half a second, a keystroke,
a stage change and a gaze flip) at 60 and 30 fps: the drawn outline moves at most about 22 units/s (checked < 40;
the physics budget is 260). A non-finite input restarts the life layer instead of hiding the figure.

## Frame loop and budgets

- There is one `requestAnimationFrame` chain per presence (`Player`), and `start()` does nothing while one is
  running. The recorded `maxConcurrentLoops` is always 1.
- While the physics moves (a morph, a scene animation) the loop runs at the display rate. While only the life layer
  moves it is capped: at `LIFE.responsiveFps` (60 fps) while it answers an input (pointer, scroll, keystroke, voice
  level, ripple), also at rest while the living body is worn; the drawn scenes, and a device that cannot keep up, run at
  `LIFE.ambientFps` (30 fps). The loop pauses
  when the page is hidden (`visibilitychange`) or every view is off screen (`IntersectionObserver`), and does not run
  at all under still drawing (`engine.reduced`, used only by the gallery's still sheets and fallback tests).
  `stats().settled` reports whether the physics has settled; `stats().ambientFrames` counts the 30 fps frames.
- Battery saver (`navigator.getBattery`, when available, not charging and below 20 %): capped at 30 fps and half
  energy.
- Rapid state changes are coalesced: at most one scene commit every 220 ms, and the latest state wins. A level
  change alone never re-plans the scene; it only updates `engine.level`.
- The DOM is a fixed pool of 14 `<path>` elements per presence, never re-created. Paths that are hidden get the
  `pc-off` class.

## Behaviour engine

LIVING L2b; decision record ADR-117. Gestures and postures sit on the pose rig, and nothing else moves them. Each
one is caused by an event, and each event names its evidence: a reading the page really received, or something
the person really did. Nothing comes from elapsed time alone, from randomness, or from a guess about what a model
is doing. No feeling is claimed, and gestures are named by what they do. When in doubt, nothing plays. Three
modules make it:

- `events.mjs` (pure) compares two readings and gives events.
- `director.mjs` (pure) is a small statechart: four parallel regions, two tables, a priority order and guards.
- `behavior.mjs` holds the gestures as data and plays them on the rig. `presence.mjs` passes in the page's timers.

The pipeline runs at the end of every commit (`presence.mjs` `behave()`):

1. The reading of this moment is built.
2. The events since the last reading are found.
3. The director chooses.
4. The performer poses the rig.

The rules of `events.mjs`:

- **Baselines.** The first reading after a start, a restart of the channel, or a return from a hidden page (a
  new channel `epoch`, `channel.mjs`) is a baseline and gives no event. What it shows is remembered as seen, so a
  task that finished while the page could not see it is drawn but never announced. The same holds for the server's
  part at the first known reading after the connection was lost: there, only "restored" fires.
- **Once per key.** Events are keyed by (type, task, value). Each key fires once. The newest 64 keys that can come
  again are kept (a task's, a typing run's, an interruption's); a key holding the commit's number cannot, and is not
  kept.
- **No event from a change alone.** "The reading changed" is never itself an event. A streamed model call changes
  the server's state about three times a second, and none of that is an event.
- **Typing.** The ask box tells the page about typing on transitions only (`nsf:ask`, `ask.mjs`): `typing` once
  when a run of typing begins, `stopped` when it ends (no change for 2.5 s by the ask box's own clock, the field
  emptied or left), `sent` when a question goes. The detail is exactly `{ kind }` or `{ kind, taskId }`: never per
  keystroke, never an element, nothing from which the text, its length or the rhythm of typing can be read. The
  page keeps no clock for it.
- **Stages.** A stage advances only from a known stage, or from queued (stage 0); after a reading without a stage
  that was not queued (recovering, say), nothing is known to have advanced.
- **Only what is sent.** Every event type has a sender; a check shows each one fires among 4000 mixed readings.
  Events for answers shown or chosen (and a turn toward them) come with the package that sends them.

Each event, its evidence and its key are listed in `COGNITIVE_STATE_MAPPING.md` §Events.

The director has four regions, each a pure function of the reading and the last state:

| Region | States |
|---|---|
| connection | unknown, live, retrying, lost, locked |
| work | the 20 activities, and unknown |
| attention | typing, listening, work, none |
| vitality | awake; settling during a gesture and its pause; resting while the work rests |

When several events arrive in one commit, one gesture plays, in this order (amendment A6):

1. task failed
2. task finished
3. question arrived
4. connection restored
5. task accepted
6. stage advanced
7. then, in a fixed order: speech interrupted, send refused, send failed, rest left, rest entered

The other events of that commit play nothing, and they are not kept for later (a gesture played late would come
from timing).

A doze plays only where the page draws rest: the server may rest while the page still draws idle for a minute
after the person's click.

Guards silence the expression layer (gestures and postures) in these cases:

- while the connection is not live
- while the state is unknown
- while dim
- gestures only: for 600 ms after the end of a gesture

The drawing and the words carry every fact. A gesture never carries a fact alone. In `commit()` the word, the
accessible name and the live region are written before the behaviour step, so a gesture never delays or changes
them (checked in `behavior_check.mjs`).

The work-state table:

| Work | Posture | Gaze | Idle profile |
|---|---|---|---|
| idle, waiting, recovering | upright | free | calm |
| listening, interpreting | upright | free | attentive |
| reasoning, planning, searching, reading, analyzing, verifying, comparing, learning, consolidating, predicting, simulating, executing, generating, responding | upright | free | busy |
| resting | upright | free | still |
| unknown | upright | none | none |
| (any, while the person types) | lean-in | ask | as the work state |

- **Posture** is upright in every work state. A held posture would be a shape that a still drawing cannot show, so
  the drawing carries the state. Lean-in is held only while the person types in the ask box.
- **Gaze:**
  - *free*: the pointer may lead the eyes.
  - *ask*: toward the ask box. The pointer's look is ignored while it lasts.
- **Attention to the work is the drawing's own.** In every activity scene the eyes are drawn looking at the object
  (CHARACTER.md, ADR-114), so nothing is moved for it: the attention region says `work` in the busy work states, and
  when the person stops typing the eyes simply return to the drawn look. The scene's `focus` point stays as data.
- **The eyes in motion stay off the outline.** No eye's ink comes within `EYE_FLOOR` (1.1 units) of the outline
  as drawn at that moment. Two parts keep it:
  - *The limit on the eyes' travel.* The drawn look plus the eyes' whole offset (the pointer's gaze and the rig's
    eye channels, summed in `motion.mjs`) is limited per scene by `behavior.mjs` `eyeLimiter` (given to the engine
    with every new scene, `presence.mjs`). In each direction the eyes may travel as far as leaves 1.1 units of clear
    space, ink to ink, to the outline at rest, measured per direction, never more than the rig's 3 units. It is a
    constant, not the drawing's own room (the drawings keep CHARACTER.md's 2 units at rest). There is no mirroring:
    the idle figure's eyes are drawn up and right of centre, so they travel further left and down. The reach is
    smoothed so a 1° turn of the pointer moves the eyes at most 0.25 units: per whole degree of the eyes' direction
    it changes by at most `EYE_STEP` (0.1 units), taking the least of the reach within 30° either side plus 0.1
    units per degree away. Between whole degrees it is interpolated, so it has no steps; each degree's reach is
    walked with a degree's margin (`SIDE`), so the interpolation holds.
  - *The drawn frame.* What moves the outline against the eyes is caught where it is drawn. The body's own bob,
    sway and swing carry the eyes too (working's bob; `motion.mjs` `_target`). Everything else (the outline's flow
    under activity and the voice level, the breath, the squash of a typed key or a gesture, a lean) is caught on
    each frame (`motion.mjs` `_eyesOff`): where the outline as drawn comes nearer the eyes than the floor, both
    eyes move away from its nearest part by the shortfall. This cannot be a margin on the travel: at the motion's
    extremes the outline itself comes within 0.64 units of the idle figure's resting eyes (activity 1 at the
    highest intensity) and crosses them under the voice level (-0.58), on `living` as here.
  Measured with the pointer at full reach (units of travel; the room left is 1.15 or more): idle, asking, waiting
  and recovering right 0.44, up-right 0.32, up 0.45, down-right 1.80, down 1.95, left 2.79; error right 1.40, up
  1.61, up-right 0.96; reading right 1.55 (1.68 on `living`, which left 1.06), up-right 1.40 (1.45); working right
  2.51, up-right 2.19, down-right 2.17, the rest as reached. The largest move for a 1° turn is 0.13 units (idle
  family), 0.03 (reading). On the drawn frames the least room is 1.10 in every composition with eyes, at every
  size; the eyes are moved off the outline by at most 0.25 units at idle energy in the idle family (0.51 in working),
  0.86 (1.44) at full activity, 2.18 (3.35) with the voice level at 1 too, at the highest intensity, the worst
  phases of the flow, a gesture's peak and the pointer at full reach together. On `living` the same frames came
  within 0.40 units (working, idle) and crossed the outline (-0.23, full activity). The checks:
  `behavior_check.mjs` (the limit: all 23 compositions, 22 with eyes, at every size and direction at full offset
  against a literal 1.08, the rule less the walk's smallest step of 0.02; the smoothness and the absence of steps;
  the travel the idle family keeps); `eyes_check.mjs` (drawn frames: every composition with eyes, every size, idle,
  full activity and voice level at the highest intensity, each gesture at its peaks alone and on lean-in toward
  three sides, the pointer in 72 directions, the flow and breath at their nearest; and the eyes riding the bob);
  the presence browser test reads the limit on the page.
- **Idle profile** is the profile the idle variation will use (package L2c). Today the breath and the flow follow
  the real intensity only.

The gesture table and its evidence are in `COGNITIVE_STATE_MAPPING.md` §Events.

Gestures (`behavior.mjs` `GESTURES`) are data. Each has three beats (anticipation, action, follow-through), and each
beat is a duration and rig targets (offsets from rest). Every beat boundary is timed from the gesture's start, so a
gesture lasts its own length and never more. After the last beat the rig's springs settle back. A new gesture or a
posture change only changes targets, so positions and speeds carry. A posture and a gesture together are kept
inside the rig's hard limits (`withinRig`).

| Gesture | Beats | ms |
|---|---|---|
| nod | main: shiftY down. A rise of 1.5; a dip of 3 with a 4 % squash; back (11 px at 240 px) | 600 |
| perk | main: shiftY up. A small give of 0.3; a plain lift of 3; eased back from 1.4 (6.5 px) | 800 |
| settle | main: squash, wider and lower. A breath out: 3 %, 7 %, 3.5 %, eased back; no lift, no move (6.2 px on the finished drawing) | 900 |
| still | nothing: every pose channel at rest and the idle motion held (flow, breath, gaze), its whole length (a failed task; no droop, no eye sign) | 700 |
| tilt | main: lean. -1°; 5°; 2.5° (a lean only, never an eye sign: A4) (13 px) | 860 |
| shake | main: shiftX both ways. Left 5.8, right 4.6, left 2.4 (8.7 px left, 8.2 px right, 3.4 px left again) | 600 |
| yield | main: one blink (eyeOpen, both eyes, to 0.13 of their height), then held still 400 ms (the idle motion too); no recoil, no widened eyes (6.0 px) | 600 |
| wake | main: the eyes shut on its first frame (placed: `engine.place`), open as the stretch (squash taller) comes; eased back in two steps (8.4 px) | 880 |
| doze | a slow sink of 5 %, 1.5 lower; back (the resting drawing closes the eyes; plays only on it) (6.1 px) | 880 |
| lean-in (posture) | the eyes 2.4 toward the ask box; after 120 ms the body tips up to 6° (by the box's side) and moves 3.5 units toward it (3.6 px on a 112 px figure); held while typing (12.8 px) | held |

Each gesture's main movement is on a channel, or a direction of one, that no other uses, and moves some point of
the figure at least 3 px on a 240 px figure (the peaks above, measured against the same scene not playing; at 112 px
divide by 2.14). Doze shares settle's squash (wider and lower) and nod's sink; it cannot be taken for either, as it
plays only on the resting drawing (the eyes drawn shut), where neither plays. The eyes close only together, in the
yield's blink (to 0.13 of their height: eyeOpen moves at most 14 per second) and shut at the start of a wake,
never narrowed or winked (A4); no gesture widens them. The idle row of DESIGN_ENGINE §3.3
(look-around, blink, shift) is not here: it belongs to L2c, and it never comes from an event. The end of a task
claims no outcome: a finished task (completed, partial, or not answered) plays the same settle, and a failed one a
still beat. The details panel's "Last gesture" row says in plain words what the figure did and why ("a nod:
your question was taken on"; `director.mjs` `PLAIN`), with no internal name and no task id.
Gestures play under reduced motion too (ADR-148).
`window.__nsfPresence.behaviour()` returns the director's last output, the last events and the gestures played.
The checks are `tests/presence/behavior_check.mjs` (events, director, gestures) and `fidelity_check.mjs`
(sequences recorded from the real aggregator, run through the client pipeline).

## Reduced motion

Since 2026-12-15 the entity always moves (owner decision, ADR-148): `prefers-reduced-motion: reduce` changes nothing
for the figure, and there is no *Motion* setting. The life layer, the pose rig, postures and gestures run as usual.
The rest of the interface still honours the system setting.

The engine keeps `engine.reduced` as an internal capability, used only by the development gallery's still sheets and
the fallback tests. With it set, scenes are applied instantly (no start delays), no frame loop runs, and the life
layer and the pose rig are off (no breath, flow, attention, inertia or pose; the halo stays at its resting
strength). The static geometry
is exactly what it was before the role springs, the rig and held objects existed (`motion_check.mjs` compares a
digest of every composition at every size). Every state still
has its own static geometry (tested: listening, responding and idle give three distinct path sets with zero frames).

# Motion engine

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
role until that definition starts; an unchanged slot takes its new role at once. The eyes lead by only 25 ms, so they stay with the body they sit in (at the velocity
limit 25 ms is at most 6.5 units). The delay holds back the new target only: until its start the spring keeps
following the slot's previous target with its velocity, so nothing stops, jumps or loses speed. A newer scene that
arrives inside a delay replaces the definition that waits and never moves its start later; a scene that comes back
to the definition the slot already has cancels what waited. A slot waiting for its start counts as motion (the loop
runs at the display rate). Instant scenes (first paint) and reduced motion have no delay. The velocity and
acceleration limits hold for every role; measured under node, the same 15-unit move reaches 90 % in about 240 ms for
the eyes, 250 ms for the body and 330 ms for a spark, counted from each start, and the whole change settles in 0.5 s.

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
A pose is ignored (not stored) under reduced motion and while dim; going dim eases a pose back to rest, and a loop
restart (`rest()`) drops it. `pose()` returns whether it set any channel; a `hold` that is not a number of seconds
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
  level, ripple), else at `LIFE.ambientFps` (30 fps), where slow motion stays smooth at half the work. The loop pauses
  when the page is hidden (`visibilitychange`) or every view is off screen (`IntersectionObserver`), and does not run
  at all under reduced motion. `stats().settled` reports whether the physics has settled; `stats().ambientFrames`
  counts the 30 fps frames.
- Battery saver (`navigator.getBattery`, when available, not charging and below 20 %): capped at 30 fps and half
  energy.
- Rapid state changes are coalesced: at most one scene commit every 220 ms, and the latest state wins. A level
  change alone never re-plans the scene; it only updates `engine.level`.
- The DOM is a fixed pool of 14 `<path>` elements per presence, never re-created. Paths that are hidden get the
  `pc-off` class.

## Reduced motion

When `prefers-reduced-motion: reduce` is set (with the preference on "Follow system") or the preference is
"Reduced", scenes are applied instantly (no start delays), no frame loop runs, and the life layer and the pose rig
are off (no breath, flow, attention, inertia or pose; the halo stays at its resting strength). The static geometry
is exactly what it was before the role springs, the rig and held objects existed (`motion_check.mjs` compares a
digest of every composition at every size). Every state still
has its own static geometry (tested: listening, responding and idle give three distinct path sets with zero frames).

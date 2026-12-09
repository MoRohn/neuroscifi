# The character: Neuro in every scene

The owner's decision (ADR-114, 2026-12-08): "The nine object-only drawings are redrawn as Neuro using the object
(wearing the headphones, on the summit by the flag). The objects from your reference grid stay; the tiny 28 px
indicator keeps today's drawing."

This page says what the creature is, how it is drawn into a scene, and the numbers that hold at small sizes. The
code is `web/canonical.mjs` (the `creature()` section and `DOODLES`). Each rule below says what holds it:
`tests/presence/character_check.mjs` (node, in the suite), a measurement made once, or review.

## The creature

One creature in all twelve activity scenes: the seated body (`smallBody`, the reading figure's outline) at radius
`SEAT_R` = 19.5 units, with the seated eye pair (`SEAT_EYES`: two vertical strokes 7.8 units apart and 6.4 tall,
bold ink). It is drawn by `creature(cx, base, { look })`:

- `base` is the line it sits on: `BASE` = 85 in all twelve scenes.
- It sits upright in every scene. It does not lean: a tilt of 12° or less was drawn in the first two rounds and no
  reader saw it at 112 px, so it was taken out. The attention is carried by the eyes alone.
- `look` places the eyes inside the body (fractions of the radius), so the gaze turns to the object. The eyes keep
  at least 2 units of clear space to the outline in every scene (2.35 to 4.65; the solo figure has 1.5). That rule
  bounds how far they can turn: up and to the left, at most a tenth of the radius left at 0.4 of it up.

Its size: the square root of its area over the solo (present) body's area is 0.67 in all twelve. The rule (A3) is at
least 0.62.

One ground: every scene draws the same ground stroke (`floor()`, y 87, lifted with the scene to y 84) and seats the
creature on `BASE`, lifted with it. The check holds that the twelve ground strokes are identical, that the twelve
creatures sit at the same height (within 1 unit) and, for the morph,
drives one motion engine from every scene to every other for 40 frames and finds that the ground never moves.

The scenes that are not activities (present, thinking, working, responding, exploring, resting and the system
states) are not redrawn.

## The twelve scenes

The object is today's drawing, the one the reference grid gave and the 22 px indicator has always shown, placed by
`copyAt(k, dx, dy)`: k times its size, moved; its animations' origins and distances go through the same similarity.

| Scene | What Neuro does | Object marks (role) | Accent | Indicator keeps |
|---|---|---|---|---|
| reading | reads the open book beside it | two pages, their top and bottom edges curved into the spine, and a line on each (standing) | purple strokes (spark) | the two pages and the left page's line |
| computing | works at the laptop beside it | screen, base, two lines of text on the screen (standing; a dot there read as an eye) | mint strokes (spark) | screen, base, both lines |
| researching | looks through the telescope | tube, two legs (standing) | yellow sparkle (spark) | tube and legs |
| discovery | sits on the left, as in every scene, its eyes turned up and right as far as the eye rule allows, at the rocket in flight above it; the rocket rises and comes back (no smoke on the ground: it said "launch" and read as a second creature) | hull, window, fins (standing) | yellow flame behind the rocket (standing) | hull, window, a fin |
| ideation | the bulb lights above its head, a clear stroke width above it (touching, it read as a hat); it looks up | bulb, filament, one base line (held) | yellow rays (held) | bulb, filament, base line |
| experiment | watches the flask, bubbles rising from it | flask, rim (standing) | purple liquid inside the flask, clear of its stroke (standing); two solid bubbles, a smaller one above a larger (spark) | flask, rim, liquid |
| exploration | holds the map up against its side and studies the route | map, folds, dashed route, cross (held) | purple pin and its dot (held) | map and its folds |
| construction | builds: the second cube hangs above the first, half over it, and is set down on it and lifted again; each cube 0.8 of its height | the cube on the ground; the cube above, moving (standing) | a mint arrow beside the cube above, pointing down, moving with it (spark) | both cubes whole, one above the other |
| execution | watches the big gear turn, with a clear gap to it; the small gear turns with it | two gears, two hubs (standing) | two blue arcs on opposite sides of the big gear, which say it turns (two on one side read as a wifi sign) (spark) | big gear, hub, small gear |
| listening | wears the headphones: the band arches clear over its head, a cup on each side | band, cups (held) | mint level bars, measured microphone level only (standing) | band and cups |
| growth | sits by the seedling and watches it grow | mound, stem, two leaves (standing) | mint vein; a mint tick rising above (spark) | mound, stem, both leaves |
| achievement | sits on the ground at the foot of the mountain, clear of its slope, its eyes turned up and right toward the flag as far as the eye rule allows; a short dashed trail goes up the slope from its side; the peak stands above its head (the mountain is today's, at today's size, its base on the ground line) | mountain, snow line, pole, trail (standing) | purple flag (standing) | mountain, snow line, pole: today's triangle |

Each object fits at most five ink marks (m0-m4) and three accent marks (a0-a2) in the scene's one accent colour.
Slots `m5` and `a3` stay free for the condition marks (a question, a failed task, degraded operation, background
work); *reading* leaves `m3` free as well, for a blend's accent at 40 px. Only what the creature wears or carries
touches its outline; every other mark keeps at least 1 unit clear of it, so no stroke joins the creature to
anything as a limb would (the check holds this). The creature has no arms.

### Roles

Every composition names the role of each of its marks (`roles`), which the motion engine reads
(`motion.mjs roleOf`, MOTION_ENGINE.md):

- **held**: worn or carried; it moves exactly with the body (`held` lists them). A held mark has no motion of its
  own that moves it (a twinkle of the rays only, or the level of the bars).
- **standing**: an object of the scene that stays where it is.
- **spark**: an accent flair (a ray, a spark, a motion arc) with its own short delay.

The compositions that were not redrawn name the roles the old name guess gave them, so they move as before.

## Sizes (A3)

| Size | What is drawn |
|---|---|
| expanded, normal (> 64 px) | the whole scene |
| compact (≤ 64 px: the headers' 40 px figure) | the creature and the object, fine detail dropped (`contracts.SIZES`); one drawing for every size |
| indicator (≤ 28 px: Pocket's navigation, 22 px) | the object marks the scene names (`indicator`), no creature and no ground |

Pocket's indicator is a second renderer on the engine of the header figure (`presence.mjs addIndicator`), which is
compact. It keeps the scene's `indicator` marks whatever size the figure is (`renderer.mjs keeping`) and, framed on
them, draws them at 1 / `indicatorScale` (`renderer.mjs zoom`): the object at today's size, so its strokes keep
today's weight against it. The check draws the indicator of all twelve scenes that way (the header figure at
compact, then the indicator's renderer) and finds the same picture beside a normal or expanded figure and at the
planner's indicator size, which the gallery draws.

Against today's indicator, drawn by today's renderer, measured once on 2026-12-08 (the largest distance between a
path and today's, at 22 px; a script outside the tree, `.omc/handoffs/living/l1/tools/icmp.mjs`; the pairs are in
`.omc/handoffs/living/l1/indicator-*.png`):

- listening, achievement, exploration: the same picture (at most 0.02 px apart).
- ideation, discovery: at most 0.22 px apart.
- execution: at most 0.45 px apart. The gear was drawn in the body slot, which has 72 points; it is now an object
  slot of 28, so its teeth are a little rounder.
- experiment: up to 2.7 px apart. In the scene the flask is drawn at 0.6 of its size with today's stroke, so the
  liquid had to be drawn smaller to stay clear of the flask's stroke; the indicator enlarges both, so its liquid is
  smaller than today's and sits clear of the glass.
- growth keeps both leaves (today one), so the drawing reads as a seedling.
- reading, computing and researching drew the bare figure today, the same for all three; they now show the book, the
  laptop (with its two lines of text) and the telescope. This goes beyond the letter of the owner's answer (ADR-114).
- construction (fourth round, 2026-12-08): today's two cubes side by side read as spectacles ("oo") at 22 px; it
  now keeps both cubes whole, the second above the first and half over it, as the scene draws them. This, too, goes
  beyond the letter of the owner's answer (ADR-114, item 5).

At 40 px the clear gap between the two eye strokes is 3.4 units, 1.21 px, in every scene (the rule is at least
1 px); the check holds this geometric number. The rendered pixels were measured once, on 2026-12-08, with a render
tool outside the tree (`.omc/handoffs/living/l1/tools/render.py`): summing the background between the two strokes,
the gap was 1.21 to 1.56 px at 1x, 1.21 to 1.22 px at 2x and 1.21 to 1.22 px at 3x, in both themes, for all twelve
scenes (today: 0.64 to 0.67 px). At 1x the clear space can fall across two partly inked pixel columns: in
*ideation*, *execution*, *growth*, *reading* and *researching* the lightest column between the eyes is still a fifth
to a third ink. No test in the suite renders pixels.

## What the creature never has

The check holds these in every scene at every size it draws the creature:

- No face beyond the two eyes. Nothing but the eyes lies inside the outline: a mark may touch or cross it (a cup on
  the ear, the map against the side), but at most 30 % of its points fall within it and none
  within 14 units of the eyes. No two round marks of about the same size sit side by side at eye scale, and no
  single filled round dot of about an eye's size (at most 10 units across) sits within 12 units of the eyes'
  height (the laptop's screen dot read as an eye). On the objects, `validator.faceErrors` finds eye-like marks as
  well.
- No hat, no antenna: a mark above the head that the creature does not wear (only the headphones are worn) keeps
  at least one bold stroke width (4.4 units) of clear space to the outline, so the bulb floats above the head.
- Nothing in front of the eyes: every other mark keeps at least 1 unit of clear space to them, ink to ink, and no
  closed mark, filled or not, holds an eye inside it.
- The creature and the ground in ink, bold and unfilled; one accent colour, counted over every slot.

Held by review only: no drawing claims a signal the system lacks. The level bars follow the measured microphone
level only, and no scene suggests progress, a percentage or a feeling.

Three faults planted in a scratch copy were each caught by the check (2026-12-08): a filled accent circle of radius
13 over *experiment*'s eyes, *growth*'s ground in blue, and a fine arc 8 units under *growth*'s eyes.

## Focus

Each activity scene names the object its creature attends to (`focus` in the composition: a list of its marks).
`canonical.composition` turns it into a point, the middle of those marks' extent at rest, in scene units (the canvas
is 0 to 100), and the planner passes it to the scene as `scene.focus` (`[x, y]`, or null where the creature
attends to nothing, as in *present*). It is data only: nothing here moves the eyes. The behaviour layer (package
L2b) may turn the eyes toward it through the pose rig's eye channels (MOTION_ENGINE.md), within the eye rule above.
The validator accepts a point on the canvas (-4 to 104 on each axis) or null; the check holds that every activity
scene has one, outside the creature's outline, the same at every size.

| Scene | Focus marks |
|---|---|
| reading | both pages |
| computing, execution, researching, experiment, exploration, ideation | the screen, the big gear, the tube, the flask, the map, the bulb |
| discovery | the rocket's hull |
| construction | the cube above |
| listening | the level bars |
| growth | the stem and leaves |
| achievement | the flag |

The figures that are not activities name one where they attend to a mark of their own (asking: its question;
waiting, error, recovering: their sign); the rest have none.

## Reduced motion

Under reduced motion every scene is drawn still, in its drawn pose: the creature looking at its object, the object
at rest (COGNITIVE_STATE_MAPPING.md, Reduced motion). In *construction* the second cube then hangs still above the
first, lifted clear of it.

## Known limits

- At 40 px on a 1x screen most scenes take effort to read. An independent reader, shown the pictures without being
  told what they meant (2026-12-08, `.omc/handoffs/living/READER_L1.md`, second look, before this round's redraw),
  read 1 of the twelve at a glance, 9 with effort and 2 not as meant (construction: its cubes were too small;
  discovery: it read as a launch). At 240 px the same reader read 9 at a glance, 2 with effort and 1 not as meant.
  The cause is the size: at 40 px the creature and its object share 40 pixels across, a bold stroke is 1.6 px wide
  and a fine one 1 px, so an object of five marks becomes a few blots. On a 3x screen the same figure reads.
- What was tried: the object at the size and stroke of today's drawing (it then crowds the creature); a drawing of
  its own for the compact size (construction, first round: Pocket's indicator then showed it instead of today's
  cubes); thinner inner edges at 40 px; one ground and one seat so the figure does not jump. None makes a scene of
  creature and object as quick to read at 40 px on a 1x screen as today's object alone.
- Discovery is drawn with the rocket, the owner's reference object. Whether a rocket should mean discovery (the
  first readers saw a launch; the fourth round removed the smoke on the ground, the launch cue) is a question for
  the owner.
- Achievement: the creature sits at the foot of the mountain, not on the summit; its eyes toward the flag and the
  trail up the slope are the only signs that it has been up there.
- The eyes can turn only as far as the eye rule allows (above), so a gaze toward an object far to one side is a hint,
  not a turn of the head.
- Yellow (rays, flame, sparkle) is faint on the light theme; the tones are the palette's, and a heavier stroke does
  not change their contrast.
- Reading and computing share a layout and the three-stroke spark fan of today's drawings.

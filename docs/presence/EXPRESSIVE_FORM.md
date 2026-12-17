# What the entity can become, make and hold

[The living body](MORPHOGENESIS.md) says how the entity moves. [The form of a conversation](SEMANTIC_FORM.md) says how
ideas and their relations are read. This page says what the entity does with them: the figures its whole body takes, the
things it makes out of itself, what it does with those things, the one colour that says where to look, and how it
chooses. How it moves is unchanged: the same springs, flow, rhythm and reflexes carry all of it.

Nothing here feels or understands in a human sense. What is shown about an idea can be wrong. Which work is shown
(searching, reading, a plan's stage, a finished task) comes only from the state the server reports. How it is acted out does
not: the three loose pieces it searches through stand for "many" and count nothing, and its eyes go along the page at their
own pace, not at the speed of real reading.

## The layers

```
words, work, events -> context.mjs, interpreter (what holds, what runs)
                              |
                       imagine.mjs         chooses: one directive for the whole scene
                  /           |            \
           pose.mjs       stage.mjs       form.mjs         a figure | things and limbs | ideas as parts of the body
                  \           |            /
                       organism.mjs        one simulation, fixed steps of 1/60 s
                              |
                        renderer.mjs       a fixed number of SVG paths
```

Each layer is pure and seeded: no clock, no DOM, no `Math.random`, no network. Meaning comes from outside and late;
nothing waits for it, and no model is asked per frame.

### Figure

`pose.mjs` describes the whole body by one line of matter with 16 continuous measures: how long it is drawn out, how far
it bends, whether it winds or coils, where it is thick, whether it stands on a foot, divides, sends out rays, and where
on the line its eyes sit. Any set of measures is a figure and every way between two figures is one too, so an arch can
become a ring and a ring a tree without a cut. The matter stays the same amount. The body's 16 cells take the places on
the line by the shortest way and keep being moved by the same forces as always. Where a figure is thin, neighbouring
cells are joined so that it stays one piece.

The twelve measured relations of a meaning lean toward measures (growth: upright and divided; containment: an open bowl).
The strongest leads, the next one colours it, and the reading's own numbers turn and bend it. So there is a small fixed table,
from each measured relation to a starting set of measures (`LEAN`), and no table from words or topics to figures.

### Things

A thing is two to five soft shapes and how each sits to the one before it (`objects.mjs`, `drawing.py`):

```
key -> head small hoop, shaft wide rod beside, tooth tiny rod under
```

13 shapes, 5 sizes, 6 ways to sit. The local model writes such a line for an idea of the conversation
(`POST /api/presence/meaning {text, idea}`), in the sense its sentence gives the word: a bank by the river and a bank
with a loan come out differently. There is no table from words to things. Each idea is drawn once in a talk, at most
three for an exchange, one question at a time, behind every answer, and never by a model outside your machine. The
answer is checked against the grammar on the server and again on the page, and only numbers computed from it reach the
picture. Until a drawing is there, and where there is no model, an idea has a **token**: a plain solid made from what was
measured about it, which claims to be no picture.

What it works with is built from the same shapes: a lens, a page, a way with stages, a tick and loose pieces. Which kind of work
uses which is a fixed table (`DOING`), because the server reports a fixed set of activities. A plan's way has exactly the stages
the server reports, up to ten. Beyond ten they would run into each other: then it has its two ends and one mark as far along
as the work is. With no stage reported it is a plain four, none marked and none pointed at.

**No faces.** The only eyes are the entity's own. A line whose finished shapes would show two like marks side by side in
something larger is refused, a small thing is not visible on or just below the eyes, and an opening of the body does
not stay there either.

### Stage

`stage.mjs` carries out one directive: a deed (attend, present, turn, inspect, search, read, assemble, open, gather, plan,
work, confirm, relate), at most two things from the talk, at most one tool, up to three pieces, at most one emphasis.

- A thing leaves the body as a drop, takes its form shape by shape, keeps its identity as long as it is wanted, changes
  form where it stands and goes back into the body as a drop. Nothing jumps.
- What is held hangs on a **limb**: matter drawn out of the body in the same field, so there is no seam. The tip touches
  the thing's edge; the bow of the limb follows later and hangs a little. A thing swings when it is moved, is drawn out
  along a fast way, and pushes the body aside where they would meet.
- The eight relations are said by where two things stand: pushing at each other, one on another, one inside another, far
  apart with a thinning body between them, joined by a line, one leading to another along a line.
- The body makes room (it moves and keeps itself smaller) and looks at what it is busy with. A pointer still comes first.

### Choosing

`imagine.mjs` puts together at most seven candidates and takes the best by a plain sum: the bare body, a figure, ideas as
parts of the body, one thing, two things, the work going on, work that ended well. What counts: how clear the relation
or the idea is, whether there is a drawing, whether real work runs (that goes first), what stands already (it is kept),
what was shown the last times (it tires), and a cost for every thing. The weights are in the file with their reasons.

A scene stands at least 3.2 s (one idea alone 1.6 s when a second joins it) unless the work or the understanding changed. In a
correction, what it does not touch stays where it is. Twenty seconds after the last words the
body is by itself again. With a sign meant for the person (a question to you, offline, an error) nothing else is shown.

### Colour

The body keeps its ink. One part of one thing may carry one of seven colours, which are close in lightness in OKLCH in
each theme (0.62 to 0.68 in the light one) and differ in hue; the sand is the palest (`theme.css` `--pc-e-*`):

| Attention | Information | Exploring | Insight | Verified | Unsure | Trouble |
|---|---|---|---|---|---|---|
| cyan | blue | violet | amber | teal | muted sand | coral |

"Verified" appears only after the server reports a finished task. "Trouble" is kept free: a failure has the entity's own sign,
and nothing is shown beside it. Every state also differs in what is done, so the
colour is never the only sign. In forced colours the highlighted part uses the system's highlight.

## Limits that hold

| | |
|---|---|
| Things, tools and pieces at once | 5, and 2 more on their way back |
| Paths | 14 for the figure, 20 for things, created once |
| Drawings kept | 16, in the page's memory, until the idea leaves the talk or the talk is forgotten |
| Drawing requests | one at a time; one every 2 s from a caller; up to 4 s each |
| Small figures (header, indicator) | no things and no whole-body figures; only the arrangement of SEMANTIC_FORM.md |
| Reduced motion | the body moves as before (ADR-148); limbs stay in, things fade in where they stand |
| A fault on the stage | costs the stage; the body goes on |
| A slow device | the detail steps down and then 30 frames a second, as before |

Nothing said, no idea and no drawing is stored, logged, or part of the state the page reports to its tests.

## Evidence

**Does the outline alone say what is going on?** `scripts/ui/expressive_measure.mjs` shows 16 situations (eight relations,
seven kinds of work, a finished task), each with six pairs of ideas and two seeds, as filled black pictures: no colour, no
line, no eyes. A decoder that has seen five of the pairs names the situation on the sixth. Guessing is right 6 % of the
time.

| | Before | New figures only | Everything |
|---|---|---|---|
| Situation named | 55 % | 53 % | **95 %** |
| Distance between different situations (half the pairs are further) | 0.40 | 0.49 | 0.66 |
| Pairs of different situations that look nearly the same | 7.6 % | 0.3 % | 0 % |

The figures of the body alone make the outlines more different and do not make them easier to name; the things and
what is done with them do that. These situations were also used while tuning, so the last number is the top of what to
expect. The drawings were given and the sentences are plain ones.

**A viewer that did not know the answers.** Another model saw 16 pictures of each version without captions and matched
them to 16 descriptions (chance: about 1 right). Before: 4. Now: 12. It found the new pictures "much better" to read,
some things ambiguous, and called two bodies giraffe-like. It is a model's judgement and one run. **No person has judged
this yet.**

**Relations and cost.** Asking for the drawing in the same reply as the relations kept the relations (15 of 16 right either
way) but mixed both ideas into one drawing, so it is a question of its own: 0.9 s as a rule.

**Time.** In a real browser on the reference machine, 66 seconds of talk and work without a pause
(`expressive_capture.py --perf 66`):

| | Before | Now | Now, while the local model writes two answers |
|---|---|---|---|
| Frames a second | 60 | 60 | 60 |
| Frames later than 33.4 ms | 1 of 3986 | 0 of 3981 | 0 of 3982 |
| Computing the body, half the frames / 95 % / 99 % | 0.9 / 2.9 / 3.7 ms | 1.8 / 4.7 / 5.9 ms | 1.8 / 5.3 / 6.2 ms |
| Page elements at the start and the end | 54, 54 | 75, 75 | 75, 75 |

The new version uses about twice the time to compute a frame, of the 16.7 ms there are, and steps its outline down to the
second of three levels of detail when the machine is busy. Fifteen minutes without a pause: 60 frames a second, 3 frames of 54 340 later
than 33.4 ms, 75 page elements at the start and the end, no fault. Phones were not measured.

**Old and new beside each other.** The same nine talks and kinds of work, the version before and this one
([light](assets/expressive-before-after-light.webp), [dark](assets/expressive-before-after-dark.webp)):

![Nine pairs of pictures of the entity. On the left of each pair the version before, a rounded body alone; on the right the new one, with the things it made, held up, set beside each other, looked at through a lens or read from](assets/expressive-before-after-light.webp)

## Is it ready?

**Ready to ship, and on.** Checked: the rules of this page, three independent reviews whose findings are fixed, the complete browser
suite, fifteen minutes without a pause, and running beside the local model. It can be switched off in one place, and a fault in
it costs only the things, not the body.

Not established, and nothing on a public page claims it: that people read the pictures as intended, how good the drawings are
over many real conversations, how it runs on phones and older machines, and WebKit, which was not run for this change.

## Known limits

- A small model draws: umbrellas, flowers and bells are recognisable, "theory" is a shape that stands for theory.
- The word rules are English. In other languages drawings still come, relations mostly do not.
- Two things are the most it shows; a talk about five ideas shows the two that matter most at the moment.
- What a thing looks like does not change during a talk, even when the talk shows another sense of the word.

## Try it and repeat it

```
node tests/presence/expressive_check.mjs                       # the rules on this page
node scripts/ui/expressive_measure.mjs --before OLD_WEB_DIR    # the table above
PYTHONPATH=src python scripts/ui/expressive_capture.py --out DIR [--strip]     # pictures of 19 scenes, light and dark
PYTHONPATH=src python scripts/presence/draw_ideas.py           # the website's drawings, by the local model
```

To switch it off: `new Living(engine, { without: ['stage'] })` in `presence.mjs` gives the body of SEMANTIC_FORM.md, number
for number (a test compares them).

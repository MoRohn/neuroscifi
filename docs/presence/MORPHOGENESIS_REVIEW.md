# The living body: review after the first build

2026-12-15, branch `morphogenesis`, compared with 7f3d4163. How it works: [the living body](MORPHOGENESIS.md).

## Verdict: CONDITIONAL PASS

The figure is one continuous body moved by what your Neuro agent really does. It reacts to the pointer and to a rising
voice faster than the old one, and it does not slow the agent's answers. It is not a PASS, for these reasons:

1. **No person has judged it.** Whether it looks alive, graceful and fitting is the point of the whole change, and no
   measurement here answers that. The [protocol](MORPHOGENESIS_EVALUATION.md) is ready.
2. **It ran on one machine and in one browser family.** No phone in a hand, no Mac, no Safari or Firefox.
3. **It always moves.** The owner decided on 2026-12-15 that the figure's motion is part of the product and not a setting.
   A person whose system asks for less motion gets less of every other animation, but not a still figure. For some people
   that is a real barrier, and no one affected has tried it.

Two independent reviews found earlier versions of this report too kind. What they named is corrected here or stated
below. Memory, the weak reactions and the frame rate at rest were open then and were corrected afterwards (marked
"later" in the table).

**The first build did not meet the intent**, although its tests passed and its recordings looked good. Its eyes followed
the pointer later than the old figure's. The same question asked twice looked as different as two different questions,
so most of its variety was chance. After an hour it trembled. Those three are corrected; what is not is listed above.

## Thresholds

Written down before the runs marked "new"; the rest had been seen. None was loosened afterwards. A7, the
variety of repeats and A1 are also measured in a stricter way than first written: a response counts when it is visible.
"Now" is the final code, on a quiet machine, unless a row says otherwise.

| | What | Accept when | First build | Now | Met |
|---|---|---|---|---|---|
| A1 | Pointer, key, voice to a changed picture | median ≤ 34 ms, p95 ≤ 50 (new) | pointer visible after 318 ms, 18 of 40 | first changed picture: 15 / 18, 32 / 33, 16 / 17 ms. **Visible, later:** pointer 33 / 37 ms, 40 of 40; louder voice 17 / 33 ms, 20 of 20; quieter voice 16 / 19 ms, 20 of 20 (6 before the correction, 8 for the old figure in the same run); key 33 / 52 ms, 38 of 40 (1 before, 0 for the old figure) | yes |
| A2 | New work to a changed picture | ≤ 50 ms (new) | 40 ms | 40 / 41 ms quiet; 50 / 55 ms later, with other work on the machine (old figure in the same run 41 / 47); p95 116 ms on a busy one (old figure 130). **Visible, later:** after 50 ms, 39 of 40 (27 before, 21 for the old figure) | only on a quiet machine |
| A3 | Frame pacing | p95 ≤ 34 ms, none above 50 | met | p95 16.8–33.4 ms, longest 33.5 ms, also with the processor slowed 4 times | yes |
| A4 | Largest change in 0.1 s | ≤ 0.12 | 0.10 | 0.115 later, with the stronger reactions | yes, close to the limit |
| A5 | One simulated hour of mixed, contradictory and broken signals | no fault, all lists bounded, area 0.7–1.35 of rest, equally lively at the end | area 0.58 | no fault, area 0.76–1.16, liveliness 1.08 | yes |
| A6 | Ten real minutes in a browser | heap grows < 2 MB, nodes constant (new) | +2.5 MB | +2.7 MB in 15 minutes; **later +1.8 MB in 10** (old figure +1.0 in the same run), of which 1.4 in the first minute; nodes constant, one loop | yes, later |
| A7 | Thirty minutes at rest | < 1 % of moments return; no period | 0 %, none | 0 %; five bodies over an hour echo at most 0.20, each at another delay | yes |
| A8 | One signal raised in steps | the change grows with it (rank ≥ 0.8); unrelated facts 0 | support 0.54 | 0.94–1.0; 0 | yes |
| A9 | Two wordings of one question against unrelated ones | closer in ≥ 75 % (new) | 73 % | with the meaning model 84 % and 78 % in one asking, on two sets of twenty unseen pairs. **Without it, later, from the meaning of the words: 82 % and 73 %** (letters alone: 59 and 57 %) | with the model yes; without it on one set of two |
| A10 | Kind of work told from the body alone | on: well above chance (11 %); off: at chance | 75 % / 0 % | 74 % / 0 %. Off, every kind gives the same body, which is never the right guess: 0 % says nothing is left to read, not that it reads worse than chance | yes |
| A11 | Late, missing, malformed signals | no fault, no jump, nothing stale | late replies reached the wrong question | none | yes |
| A12 | Speed of an answer beside expression calls | ≥ 97 %, with meaning calls and compositions | not measured | 98 % beside meaning calls. **Later, with compositions that no longer give way:** one beside an answer 97.1 % (median of 20 cycles, 95 % interval 96.9–97.4; first token no later). In an earlier run two gave 94.5 % and compositions without pause 73 %. A run while other work used the machine gave 93 % for one and is not counted | at the limit with one; not with two or more |
| A13 | Test suites | nothing fails that passed before | | see below | yes, with one open case |
| A14 | Processor use of the page at rest | ≤ 1.5 times before | 0.85 | **later, now also 60 frames a second at rest:** 14.7 % of a core against 14.5 % for the old figure; during research 17.3 % against 19.7 % (medians of four rounds in turn, pinned to one kind of core) | yes |

A6: the first fault was a CSS variable for the stroke colour that changed all the time and filled the browser's style
cache. What still grows comes mostly in the first minute, while the browser compiles the code; from minute 1 to 10 it was
0.4 MB, and 0.2 MB for the old figure.

A14: earlier versions of this report gave 0.57–0.78 at rest and 28–52 % during research. Those runs were spread over this
machine's two kinds of cores and are not comparable. The single rounds still vary by a third, so the two figures cost
about the same; a saving is not shown.

**Variety of the compositions.** The model had a habit: on 72 questions of different kinds, at two moments each, one force
led 83 % of its compositions, the middle was the place in 95 %, and one tempo in 58 %. Now a short list of forces, places
and tempi follows from the question, in changing order, and a force that led lately is set back. Goals written down
before the runs; same questions, real model:

| | Goal | Before | Now |
|---|---|---|---|
| Most frequent leading force | ≤ 20 % | 83 % | 16 % |
| Forces used, of 12 | ≥ 10 | 8 | 12 |
| Most frequent place | ≤ 25 % | 95 % | 18 % (27 % for the leading force alone) |
| Most frequent tempo | ≤ 35 % | 58 % | 24 % |
| Two wordings nearer than unrelated questions | ≥ 70 % | 73 %; 62 % on a second set | 85 %; 82 % |
| Different codes, of 144 | none set | 46 | 142 |

Most of the meaning comes from the list and not from the model: choosing from the list by chance already gives 71 %.

**A13.** Final code: 993 Python tests (entity, console, Pocket's page, README, site, docs) and 96 browser tests (the
entity on the console, both website pages) pass, none failed. **Not run on the final code:** the rest of the browser suite
and the wide Python suites. Their last complete runs were before the last corrections: 911 browser tests passed and 5
failed, four of them the same way on the original code; 4,102 Python tests passed. The fifth, a question that was never
expressed, came back in the first run on GitHub. A mark for a machine short of memory or a weak network silenced the
body, so it went quiet when the machine was busy. Only a question to the person, an error or a wait does that now, and a
test covers it. That this was the cause of both failures fits the evidence but was not recorded at the time.

## Objectives

| Objective | State | Evidence |
|---|---|---|
| One continuously changing body | implemented, verified | A4, A7; parts and merges in the recordings; the old figure jumped up to 0.68 |
| Recognisable as Neuro | implemented; people have to say | the resting form with four lobes, the eyes, the three strokes; returns to it after work |
| Several activities at once, from real signals | implemented, verified | A8, A10; no signal is invented; the panel marks each as measured or inferred |
| Fine signals (work rate, sources, support) | implemented, **weak** | in step with the signal (A8), but by less than the body moves by itself |
| Expression from meaning | implemented, verified in part | A9. The word table knows 18,000 English words, not sentences: order, negation and other languages are lost on it. A question is recognised from the shape in 75 % of askings (`recognise.mjs` with the readings of `real-model-2.json`; chance 11 %, first build 25 %): nine questions, not the ones it was tuned on, but looked at between rounds. Not repeated after the last changes |
| The agent composes its own expression | implemented | always on since 2026-12-15 (owner's decision): at most once when a question is asked and once when its answer is found, 0.6 s in the median, 144 of 144 valid. The model chooses forces, places, sizes and tempo in about 11 tokens from a short list that suits the question; the rest follows from the question's reading. See "Variety" |
| No lookup table | partly | two tables of weights written by hand remain (kind of work, relation); they add up and name no shape |
| Reflex, instinct, deliberation together | implemented, verified in part | A1, A2 with their limits; no frame waits for a model |
| Smooth 60 frames a second | implemented, verified here | 60 at rest and in motion, p95 16.8 ms over ten minutes; 30 on a device that cannot keep up or with a low battery |
| Continuity over pages and reloads | implemented, verified | browser tests; ten minutes, numbers only |
| Small sizes, failure | implemented, verified | the drawn scenes return; browser tests |
| Reduced motion | **not offered for the figure**, by the owner's decision | every other animation still follows the system setting |
| Memory recall, association, insight | **not shown** | the server reports no such signal of its own, so none is shown |
| Looks alive to people | **not validated** | nobody has been asked |

## What was wrong, and why

| Found | Cause | Correction |
|---|---|---|
| Eyes slower than the old figure's | the pointer passed three smoothings in a row | reflexes are added as the body is drawn |
| New work hardly seen at first | only the slow matter reacted | one soft start through the body, up or down with the load, at most once in 0.8 s |
| Same question, different body | chance drew the forces and moved every number | the question's relations and its own latent decide; chance keeps a small part |
| A hair's difference could switch a force | a hard cut between ranked forces | a force fades out as it nears the cut |
| Trembling after an hour (twice the acceleration) | elapsed time multiplied by a changing rate | the phase is summed step by step |
| Body shrank during fast changes | matter restored too slowly (0.5 s) | restored twice as fast |
| A question mark or "!" could vanish | signs were recognised by guessing from the drawing | the scene names its sign |
| The figure's own model call shown as work | it was counted like any call | left out by purpose |
| A late reply shown on the next question | no check on return | each reply carries a ticket |
| Calls from hidden or still pages | no condition | asked only for a figure somebody can see moving |
| Silent after a fault, for as long as the page had been open | a retry time on the old body's clock | real time, per question |
| Background drop made laps and stuck to the body | a constant rate, too close | it wanders, and stands apart most of the time |
| A grey line inside the body in almost every kind of work, so they looked alike | a fixed share of it was always on | it shows with inward thought: 96 % of the time while reasoning, at most 11 % in other work |
| A weak force still appeared at 15 % strength; a missed "found" was never tried again; a wrong reply of the meaning model stayed cached | found in the last review | fades to 1 %; tried again; checked and not kept |
| An opening beside the eyes looked like a third | nothing kept matter there | a little matter always stays about the face |
| Status page of the model server could hold a lock; question text kept in memory; body kept after unpairing | no overall limit; text as a key; no signal | a limit on the whole read, a digest, removed on unpairing |

Three browser tests had been made weaker in the first build (voice, background work, the small indicator). They check the
drawn picture again; two of them failed at first and showed real faults.

## Before and after

`scripts/ui/morph_capture.py` plays both versions through ten scenarios on one clock; `scripts/ui/morph_live.py`
measures response, processor use and long runs in a browser; `scripts/ui/morph_audit.mjs` the interventions and the
simulated hour. Response to what can be seen, the same probe on both, median and how often within 0.9 s:

| | Before | Now |
|---|---|---|
| Pointer | 66 ms, 39 of 40 | 33 ms, 40 of 40 |
| Voice gets louder | 158 ms, 20 of 20 | 17 ms, 20 of 20 |
| Voice gets quieter | 583 ms, 8 of 20 | 16 ms, 20 of 20 |
| Keystroke | none of 40 | 33 ms, 38 of 40 |
| New work | 600 ms, 21 of 40 | 50 ms, 39 of 40 |

Both columns come from one run of the corrected version. Each trial now lasts the full 0.9 s: before, a quick reaction
cut its trial short and spoiled the start of the next one. "Seen" means a point of the outline or the eyes moved more
than 1 of the 112 units across the figure beyond its own drift. It says that a camera could see it, not that a person does.

## What these numbers do not say

- The last reviewer looked at the recordings and criticised them: the three strokes keep their place whatever the body
  does, the eyes sometimes slide to the very edge, the closed eyes read as a smiley, and at rest it is a wobbling outline
  more than a lava lamp. The strokes and the eyes belong to the figure's identity and were kept. People should say.
- That moments do not return and jumps are small follows from the construction. It says nothing about beauty.
- The kind of work can be told from the body because a hand-written table maps it. That shows a real connection, not
  understanding.
- All runs are on one DGX Spark with Chromium drawing in software. No phone, Mac, Safari or Firefox; no display drawn by
  a GPU; no run of hours in a real browser (the hour and the 72 hours are simulated).
- The questions were written by the author of the change.

## Before this can be a PASS

1. Run the protocol with people who do not know which version is which.
2. See it on a real phone and in Safari.

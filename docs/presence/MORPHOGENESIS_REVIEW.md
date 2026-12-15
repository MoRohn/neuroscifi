# The living body: review after the first build

2026-12-15, branch `morphogenesis`, compared with 7f3d4163. How it works: [the living body](MORPHOGENESIS.md).

## Verdict: CONDITIONAL PASS

The figure is one continuous body moved by what your Neuro agent really does. It reacts to the pointer and to a rising
voice faster than the old one, and it does not slow the agent's answers. It is not a PASS, for these reasons:

1. **No person has judged it.** Whether it looks alive, graceful and fitting is the point of the whole change, and no
   measurement here answers that. The [protocol](MORPHOGENESIS_EVALUATION.md) is ready.
2. **Memory (A6) misses its threshold**, by 0.7 MB over a longer run than asked.
3. **Some reactions are there but hard to see**: new work in 27 of 40 cases within 0.9 s (before: 20), a falling voice in
   6 of 20 (before: 11), a single keystroke hardly ever (before: never).

The last independent review found the first version of this report too kind: it had left out the keystroke and the voice,
the 30 frames a second at rest and the limits of A12. They are stated below. That reviewer has not seen this version.

**The first build did not meet the intent**, although its tests passed and its recordings looked good. Its eyes followed
the pointer later than the old figure's. The same question asked twice looked as different as two different questions,
so most of its variety was chance. After an hour it trembled. Those three are corrected; what is not is listed above.

## Thresholds

Written down before the runs marked "new"; the rest had been seen. None was loosened afterwards. A7, the
variety of repeats and A1 are also measured in a stricter way than first written: a response counts when it is visible.
"Now" is the final code, on a quiet machine, unless a row says otherwise.

| | What | Accept when | First build | Now | Met |
|---|---|---|---|---|---|
| A1 | Pointer, key, voice to a changed picture | median ≤ 34 ms, p95 ≤ 50 (new) | pointer visible after 318 ms, 18 of 40 | first changed picture: 15 / 18, 32 / 33, 16 / 17 ms. **Visible:** pointer 32 / 36 ms, 40 of 40; louder voice 24 / 33 ms, 20 of 20; quieter voice 559 ms, 6 of 20; key 1 of 40 | as written yes; visibly only pointer and louder voice |
| A2 | New work to a changed picture | ≤ 50 ms (new) | 40 ms | 40 / 41 ms; on a busy machine p95 116–130 ms, like the old figure. **Visible** after 533 ms, 27 of 40 | on a quiet machine |
| A3 | Frame pacing | p95 ≤ 34 ms, none above 50 | met | p95 16.8–33.4 ms, longest 33.5 ms, also with the processor slowed 4 times | yes |
| A4 | Largest change in 0.1 s | ≤ 0.12 | 0.10 | 0.10 | yes |
| A5 | One simulated hour of mixed, contradictory and broken signals | no fault, all lists bounded, area 0.7–1.35 of rest, equally lively at the end | area 0.58 | no fault, area 0.76–1.16, liveliness 1.08 | yes |
| A6 | Ten real minutes in a browser | heap grows < 2 MB, nodes constant (new) | +2.5 MB | +2.7 MB in 15 minutes, of which 2.2 in the first 1.5; nodes constant, one loop | **no** |
| A7 | Thirty minutes at rest | < 1 % of moments return; no period | 0 %, none | 0 %; five bodies over an hour echo at most 0.20, each at another delay | yes |
| A8 | One signal raised in steps | the change grows with it (rank ≥ 0.8); unrelated facts 0 | support 0.54 | 0.94–1.0; 0 | yes |
| A9 | Two wordings of one question against unrelated ones | closer in ≥ 75 % (new) | 73 % | 84 % in one asking, on twenty new pairs (the same before and after the last correction) | yes |
| A10 | Kind of work told from the body alone | on: well above chance (11 %); off: at chance | 75 % / 0 % | 74 % / 0 %. Off, every kind gives the same body, which is never the right guess: 0 % says nothing is left to read, not that it reads worse than chance | yes |
| A11 | Late, missing, malformed signals | no fault, no jump, nothing stale | late replies reached the wrong question | none | yes |
| A12 | Speed of an answer beside about two expression calls a second | ≥ 97 %, with meaning calls and compositions | not measured | 98 %, beside meaning calls. The composing model gave way or was busy 100 of 100 times, as intended, so a composition never ran beside an answer | yes, by giving way |
| A13 | Test suites | nothing fails that passed before | | see below | yes, with one open case |
| A14 | Processor use of the page at rest | ≤ 1.5 times before | 0.85 | 0.57–0.78 in three runs, **because it draws 30 frames a second at rest and the old figure 60**. During research 28–52 % of a core against 32–36 %: no saving | yes |

A6: after the first minute and a half the new body grows by 0.5 MB in 13 minutes and the old figure by 0.3. That looks
like warm-up and not like a leak, but the threshold as written is missed. Measured before the last correction.

**A13.** Final code: 35 browser tests of the entity, 306 Python tests (entity, Pocket's page, site and README) and all
script checks pass. Just before the last correction (four files of the entity): the whole browser suite, 911 passed, 5
failed, 7 skipped. Four of the five fail the same way on the original code. The fifth, a question that was never expressed,
happened once while the machine was busy with other runs; it did not come back in 24 repeats, 8 of them under moderate and
16 under heavy load, and **its cause is not known**. The wide Python suites ran earlier still: 4,102 passed, none failed.

## Objectives

| Objective | State | Evidence |
|---|---|---|
| One continuously changing body | implemented, verified | A4, A7; parts and merges in the recordings; the old figure jumped up to 0.68 |
| Recognisable as Neuro | implemented; people have to say | the resting form with four lobes, the eyes, the three strokes; returns to it after work |
| Several activities at once, from real signals | implemented, verified | A8, A10; no signal is invented; the panel marks each as measured or inferred |
| Fine signals (work rate, sources, support) | implemented, **weak** | in step with the signal (A8), but by less than the body moves by itself |
| Expression from meaning | implemented, verified in part | A9 (without the meaning model only 59 %: there the variety comes from the letters and not from the meaning); a question is recognised from the shape in 75 % of askings, chance 11 % (first build 25 %); nine questions, not the ones it was tuned on, but looked at between rounds |
| The agent composes its own expression | implemented, **limited** | real local model, 9 of 10 valid in 3.7–4.0 s; only where its server reports its load; it favours a few forces |
| No lookup table | partly | two tables of weights written by hand remain (kind of work, relation); they add up and name no shape |
| Reflex, instinct, deliberation together | implemented, verified in part | A1, A2 with their limits; no frame waits for a model |
| Smooth 60 frames a second | partly, on purpose | 60 while it moves, 30 at rest |
| Continuity over pages and reloads | implemented, verified | browser tests; ten minutes, numbers only |
| Reduced motion, small sizes, failure | implemented, verified | the drawn scenes return; browser tests |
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
| Pointer | 82 ms, 39 of 40 | 32 ms, 40 of 40 |
| Voice gets louder | 190 ms, 20 of 20 | 24 ms, 20 of 20 |
| Voice gets quieter | 700 ms, 11 of 20 | 559 ms, 6 of 20 |
| Keystroke | none of 40 | 1 of 40 |
| New work | 666 ms, 20 of 40 | 533 ms, 27 of 40 |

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

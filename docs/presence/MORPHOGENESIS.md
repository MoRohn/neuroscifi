# The living body

Since 2026-12-15 the figure on every screen is one body that never stops existing. Before, each
kind of work chose one of 23 drawings (a telescope, a book, a planet) and springs moved the pen from one to the next.
Now the same lines, the same two eyes and the same three strokes of colour belong to a piece of soft matter that is
simulated all the time, and what your Neuro agent is doing changes how that matter behaves.

Nothing here feels or is conscious, and nothing on the screen says so. It shows activity that was measured, or read
off the kind of work that is running, and the panel says which.

Since 2026-12-16 its form also follows what is being talked about: [SEMANTIC_FORM.md](SEMANTIC_FORM.md), and it takes whole figures, makes
things and works with them: [EXPRESSIVE_FORM.md](EXPRESSIVE_FORM.md).

## What was rigid before

| Cause (in the code of 7f3d4163) | What one saw |
|---|---|
| One concept, one fixed drawing (`planner.mjs`, `canonical.mjs`); each point sprung to a fixed place | The same picture every time, whatever the question |
| The idle movement was three sines at about 1.1 % of the radius (`motion.mjs` LIFE) | In two minutes of rest, 52 % of moments at least 5 s apart showed almost the same outline |
| The body was one closed line of a fixed number of points | It could not part, merge or open |
| Only the leading activity shaped the figure | Several things at once looked like one thing and a dot |
| The question's meaning, the sources read and the claims in dispute never reached the figure | A question about tides and one about coffee looked the same |

## How it works

```text
 state from the server ─┐                                     meaning of the question (embedding model)
 events, voice level ───┤→ nerve.mjs ── 14 dimensions ──┐     or a composition by the local model
 typing, evidence ──────┘                               │     or, with neither, its wording
                                                        ↓               ↓
 pointer, keys, scroll, gestures (motion.mjs) ──→ organism.mjs ←── expression.mjs (force fields, material, tempo)
                                                        ↓
                                      morphology.mjs: one outline from sixteen soft cells
                                                        ↓
                                      renderer.mjs: the same fourteen SVG paths as before
```

- **Geometry** (`morphology.mjs`). Each cell is a soft bump of finite reach; the body is where their sum passes a
  threshold (an implicit surface, or metaballs). Two cells that come near grow a neck and become one; a neck stretched
  too far pinches. Merging and parting are never started by anyone: they follow from where the matter is. The outline
  is found on a grid that stays still in space and drawn as one smooth path.
- **Body** (`organism.mjs`). Sixteen cells with place, speed, size, warmth and a pulse. Springs and friction make the
  material; a divergence-free (curl noise) flow stirs it; warm matter rises and cool matter sinks; the pulses draw
  into one breath when things are coherent and drift apart in doubt; the amount of matter is kept. The four soft lobes
  it is known by are its resting form, always slightly elsewhere. At rest it lies down on the ground.
- **Nerve** (`nerve.mjs`). Every running activity counts, with its rank and the server's confidence, not only the first.
  The work rate, the sources read, the claims that disagree, the support for them, the voice level, typing and real
  events add to it. Attention comes fast and leaves slowly. Influences are marked `measured` or `inferred`.
- **Grammar** (`expression.mjs`). An expression has no name in a list. It is one to four force fields out of twelve
  (gather, push away, circle, draw out, grow limbs, part, open, line up, divide, layer, swell, fold), each with place,
  size, direction, number, speed and onset, plus a material and a tempo. They act on one another in order, so a
  mixture is a new form and not an average. A force fades out as it nears the cut, so similar questions get similar
  mixtures. It gathers slightly the other way first, and lets go at its own pace.

### Three layers at once

| Layer | What | Waits for |
|---|---|---|
| Reflex | pointer, keystroke, scroll, voice level, a start and a glance when the work changes, a settling when a voice falls, the gestures of `behavior.mjs` | the next frame: added as the body is drawn, past the matter's slow springs |
| Instinct | the body's own habits, rhythm and material | nothing; runs 60 steps a second whatever the screen does |
| Deliberation | an expression for a question, when it is asked and when its answer is found, renewed while long work runs | nothing: it arrives when it arrives and blends in |

### Who composes

1. **The meaning** (console and Pocket, where memory by meaning is on). The embedding model on your machine measures how much the
   question is about each of twelve relations between things: connection, hierarchy, cycle, opposition, growth,
   convergence, dispersion, flow, containment, sequence, precision, depth. These are relations, not topics. The page
   composes from them, from what is going on and from what it showed last, which it leans away from.
2. **The local model** (console and Pocket; always on, there is no setting). For each question a person asks, when it
   is asked and when its answer is found, the answer model writes a short code under the server's structured output:
   one or two different operators, the leading one first, each with a place (a keypad digit) and a size, and a tempo
   digit, for example `ring95 wave17 4` (about 11 tokens instead of 190). Each call offers the model a part of the
   grammar that follows the question's reading: the five operators that suit it best, with those used lately set back,
   in an order drawn anew; the three places on the side it points to, with the middle when the question is mostly
   about one answer, one enclosure or one exact fact; and three neighbouring tempi near its energy. Within that offer,
   which forces, where, how large and how fast are the model's. The server turns the code into an expression:
   direction, number, turning, onset, material and the plain words follow from the code and the reading. One composition at a time, each in its turn (up to three wait), behind
   every answer in the server's queue, half a second after the question so its answer's first token comes first. It
   never gives way and needs nothing from the server beyond structured output: no `/metrics`. Two limits stay: never a
   model on another machine, and never waking a sleeping one (the idle policy's record says when it sleeps).
3. **The meaning of its words** (console and Pocket, wherever the embedding model is not configured, is on another
   machine or does not answer). `presence/words.py` reads the question from `words.bin`, about 290 kB shipped with the
   package: for 18,108 English words, 20 numbers each, distilled once from the same embedding model
   (Qwen3-Embedding-0.6B, Apache-2.0; the vocabulary is that model's tokenizer's whole words, Apache-2.0, and an
   everyday list written for this project) by `scripts/presence/distill_words.py`, weighted by rarity. A question's
   reading is the sum over its words, in about 0.01 ms, with nothing downloaded. It knows words, not sentences: order
   and negation are lost on it. The panel says "from the meaning of its words". On twenty unseen pairs of wordings
   (`.omc/handoffs/morphogenesis/paraphrases-3.json`) two wordings of one question came out closer than unrelated
   questions in 81.5 % of one-asking comparisons (the embedding model 84.5 %, the letters 59 %); on twenty more pairs
   written for this test, 73.2 % (the embedding model 78.3 %), under the 75 % aimed at
   (`.omc/handoffs/morphogenesis/words-meaning.json`).
4. **The wording alone** (wherever there is no server to ask, or no known word). A fixed projection of the letters: a
   source of variety that is stable for the same words. It understands nothing, and the panel says "from the wording
   only".

The grammar is checked on the server and again on the page. What does not fit is refused, never repaired. The question
is read on the server by its task number and is never sent to a model on another machine.

What is a table here: `nerve.mjs` says which dimensions each kind of work raises, and `expression.mjs` says which force
fields each relation leans toward. Both are weights that add up and are bent by everything else; neither names a shape.
They are still written by hand, and they bound what the body tends toward. Which forces a question gets is decided
mostly by the question (77 % of the variation; the rest is chance and what was shown last), so two questions about the
same relation differ, two wordings of one question stay close, and a repeat is similar but never the same.

### What stayed

The signs that must be read at a glance are still drawn: the question mark, the "!", the clock, the turning and the
broken ring, and the marks of a condition. The body makes room for them. The word under the figure, the sentence read
aloud and the panel do not depend on the body. The body moves even when your system asks for less motion (owner
decision 2026-12-15, ADR-148); the rest of the interface still honours that setting. The old drawings still show in
three places:

- on the still sheets of the development gallery;
- in the 22 px indicator of Pocket's menu;
- if the body ever fails: it starts again once, and the second time gives the figure back until the page is reloaded.

Work nobody is waiting for does not take the body over: one drop leaves it, wanders beside it, and comes back when the work ends.

### From one page to the next

Moving between pages of the console moves the same element, so nothing restarts. A reload or a return within ten minutes
takes up the same body from about 3 KB of numbers in the tab's own storage. No words are kept there.

### When there is less to spend

The steps of the simulation are always the same; only the drawing gets coarser (three levels, by measured cost), and a
slow device, or a battery below 20 %, keeps to 30 frames a second. Otherwise it draws 60, at rest too, and none while the
page is hidden or the figure is off screen. The outline is computed in buffers that are kept from frame to frame, and
the colours are mixed to plain values: a CSS variable that changes all the time fills the browser's style cache. There is no GPU code: one frame's calculation takes about 0.1 ms, so a GPU path would save nothing that can
be measured and would compete with the models for the same chip.

## Evidence

Both versions ran in the same page, with the same states at the same moments and the same virtual clock
(`scripts/ui/morph_capture.py`; before is 7f3d4163). A difference of 0 is the same filled outline, 1 is nothing in common.

| Scenario | Largest change in 0.1 s, before → after | Moments ≥ 5 s apart that look the same, before → after |
|---|---|---|
| At rest, 2 minutes | 0.00 → 0.01 | 52 % → 0.01 % |
| Conversation, interruption | 0.42 → 0.10 | 0.57 % → 0 % |
| Eight questions, 5 s each | 0.53 → 0.05 | 21 % → 0 % |
| One minute of reasoning | 0.17 → 0.06 | 9 % → 0 % |
| A research task, start to end | 0.62 → 0.07 | 0.05 % → 0 % |
| Disagreement, a question to you, resolution | 0.68 → 0.06 | 3 % → 0 % |
| Several activities at once | 0.20 → 0.05 | 5 % → 0 % |
| Background work only | 0.23 → 0.06 | 25 % → 0 % |
| Five unusual questions | 0.56 → 0.06 | 21 % → 0 % |
| 80 changes in 20 s | 0.62 → 0.06 | 0.77 % → 0 % |

These two columns show that the body no longer jumps and no longer repeats itself. They follow from how it is built (any
drifting body scores 0 % in the second), so they are not evidence that it is expressive. The figures for that, the
thresholds set beforehand, what failed on the way and the verdict are in [the review](MORPHOGENESIS_REVIEW.md).

## What is not shown

- **No person has judged it.** Whether it looks alive, graceful or fitting is not measured. The
  [protocol](MORPHOGENESIS_EVALUATION.md) is ready and has not been run.
- No real phone, no Mac, and no WebKit or Firefox run; no measurement on a GPU-drawn display.
- **Strengths are felt, not readable.** Which kind of work runs, and disagreement, move the body more than it wanders on
  its own. The work rate, the number of sources and the support for the claims move it too, in step with their size,
  but by less than its own wander: nobody could read them off it.
- A composition beside an answer still costs that answer a little: every token the model writes while the answer runs
  slows the answer's next token by about 40 % (one decoding step of a mixture-of-experts model reads more experts for
  two sequences). Measured on this machine (2026-12-15, `.omc/handoffs/morphogenesis/compose-beside.json`, answers of
  420 tokens): one composition per answer, as when a question is asked, keeps 97.1 % of the answer's speed over the
  whole answer (20 answers, each between two answers alone; middle half 96.7 to 97.6 %), the same as before the offer
  followed the question (97.3 %). In a second run a question composed in the middle of the answer as well keeps
  93.7 %, and compositions back to back keep 73.9 %. Median composition 0.97 s beside an answer, half a second of it
  the wait for the answer's first token; 94 of 94 fitted the grammar. Not measured on the Mac's model server.
- The short code narrows the model's choice, and the offer narrows it further: the weights that rank the operators, and
  the rules for places and tempi, are written by hand. Over 144 compositions for 72 questions of eight kinds
  (`compose-variety.json`) all twelve operators lead at least once and none leads more than 16 % (one led 83 % before);
  the commonest place is 18 % (the middle, 94 % before) and the commonest tempo 24 % (58 % before). Two wordings of one
  question are composed closer than unrelated questions in 84 % of comparisons (25 unseen pairs; 73 % before; 71 % when
  chance chooses inside the same offer). Questions that differ only in their topic still resemble each other, and the
  model leans toward the operator named first in the offer. A composition that does not fit the grammar is dropped,
  not repaired.
- Memory recall, consolidation and device use reach the body through the kind of work the server reports. There are no
  signals of their own for association or insight, and none is invented.

## Where to change what

| To change | Edit |
|---|---|
| How a kind of work or an event is felt | `nerve.mjs` KIND, EVENT, TAU |
| The resting form, the material, the limits | `organism.mjs` |
| A force field | `expression.mjs` OPERATORS and `pull`; the same name in `presence/expression.py` OPS (a test compares them) |
| What the local model is told | `presence/expression.py` PROMPT |
| Pace, detail levels, what is kept | `living.mjs` PACE, DETAIL, KEEP_MS |

Replay: an `Organism` with the same name, fed the same readings at the same steps, gives the same numbers.

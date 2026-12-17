# What the body says: the form follows the conversation

[The living body](MORPHOGENESIS.md) says how the entity moves. This page says how what is being talked about, by you and
by your Neuro agent, decides the shape that movement takes. The movement is unchanged: the same springs, flow, rhythm
and reflexes carry the matter. What is new only says where the matter would go.

Nothing here feels or understands in a human sense, and nothing on the screen says so. The shape shows relations between
the ideas in the words, read by rules and measured by models on your machine, and it can be wrong.

Since the same day the entity also takes whole figures and makes things for the ideas; what it shows at a moment is
chosen in [EXPRESSIVE_FORM.md](EXPRESSIVE_FORM.md). The arrangement on this page is one of its choices.

## What decided the form before

| | Decided by | What was missing |
|---|---|---|
| Movement | `organism.mjs` (springs, flow, coupled pulses, mass), `morphology.mjs` (the outline), `behavior.mjs` (reflexes), `nerve.mjs` (activity) | nothing; kept as it was |
| Meaning | `expression.mjs` `compose()` and `expression.py`: one reading for a whole question, turned into one to four forces on the whole body | which idea stands how to which; the talk before; a change of mind; the agent's own replies; a conversation without a task got no expression at all |

## The layers

```
the bubble's words -> shared.mjs -> converse.mjs (time) -> discourse.mjs (clauses) -> context.mjs (what holds now)
                                        |                                                  |
                                  meaning.py, relate()                             form.mjs (arrangement)
                                  (asked aside, never waited for)                          |
                                                                        organism.mjs (movement) -> renderer.mjs
```

### Feed

`shared.mjs` compares two states of the conversation bubble and tells what is new: words being said, words sent, a reply,
words taken back, everything forgotten. It is a function call inside the page, not a window event, because those carry no
words. A draft is read in the page only and is never sent before Send.

### Reading

`discourse.mjs` cuts text into clauses and finds in each: the ideas it names, how they stand to each other, and what the
clause does to what was said (a turn to something else, a correction, the reverse, a conclusion, a contrast, agreement,
a question). It knows English function words and relation words and no topics. There are eight relations, and the
direction counts:

| `in` | `needs` | `against` | `then` | `over` | `like` | `with` | `apart` |
|---|---|---|---|---|---|---|---|
| one inside another | one resting on another | two opposed | one becoming another | one governing another | two alike | two joined | two with no bearing on each other |

Nesting, a hierarchy, a chain or a cycle is made of several of them.

### Meaning

Two requests to the page's own server (`POST /api/presence/meaning`), answered by models on this machine only:

- `{texts}`: twelve measured relations for each clause and a short sketch whose angle to another sketch says whether the
  subject stays, returns or changes (`meaning.py`; the embedding model, or the meaning of the words where there is none).
- `{text, ideas}`: how the ideas of one exchange stand to each other, by the answer model, in one or two lines of a
  closed grammar such as `king rules country` (`expression.py` `relate`). It is asked once the reply has been told, waits
  behind every answer and never wakes a sleeping model.

Nothing said is stored, cached or logged by either. When they are late or absent, the words alone decide.

### Context

`context.mjs` holds at most 12 ideas and 16 relations. Each has a weight that fades (about 110 s, faster with every new
clause), rises when the idea is named again, and falls at once when the talk turns to something else. A correction
weakens what it replaces; "the other way round" turns the relation. What has just changed (a new link, a revision, a turn
of subject, a settling) is kept apart from what holds, because it drives the transformation. Words that may still change
count for less and are taken back exactly.

### Form

`form.mjs` gives each important idea a part of the body's 16 cells, at most four parts, and lets the relations pull the
parts into place: a neck, a distance, two sides pressed flat toward each other, a small part resting on a broad one, a
small one passing into a larger one, a body opened around a drop. The table sets tendencies, not shapes: seed, earlier
places, weights and the other relations decide the rest, so one meaning has several forms.

| Influence | Shown by |
|---|---|
| Understanding: what holds between the ideas | the arrangement of the parts |
| Reaction: what just changed | how the arrangement changes: it loosens and regroups on a revision or a turn, draws together when something settles |
| Activity: what your Neuro agent is doing | rhythm, flow, warmth and the older forces, inside the arrangement |

A new arrangement is made only when the relations changed enough; more words of the same kind hold the form. An idea that
comes back within ten minutes returns near its earlier side, not to the same place. Without ideas there is no form, and
the body is the one of MORPHOGENESIS.md, number for number (a test compares them).

**It never becomes a picture.** Two eyes over a hole would be a smiling face, so in an opened body the eyes sit at a side
or below. The first version got this wrong in 21 % of the moments with an opening; a test now covers 48 talks.

### Time

`converse.mjs` takes the clauses at the pace they are said, read or spoken. New words from you end the reply's queue:
what was not yet told is not shown. A second of waiting is the most a clause gives the server. Nothing is asked while
nobody can see the figure.

## Evidence

Three versions were compared on the same words, clock and seeds: the entity **before** this work (its own files, with its
own model compositions), the entity **now**, and the entity now with meaning switched **off**.

### Does the outline carry the relation?

A program sees only the silent outline, without the eyes, and names which of the eight relations the sentence said. It
learns from nine of ten pairs of ideas and is tested on the tenth. Guessing is right 12.5 % of the time. The models'
replies are real ones, recorded from the answer model and the embedding model on the reference machine.

**The registered run** (2026-12-16, commit `9551cb80`): 160 sentences about ten pairs of ideas not used before, run once.
The mark was written down first: a gain of at least 10 points, and the lower end of its 95 % interval above zero.
**Met:** a gain of 14.7 points, interval 6.9 to 22.4 (Student, over the ten pairs).

| Version | Relation named | 95 % interval |
|---|---|---|
| Before | 14.1 % | 10.6 to 17.8 |
| Now, meaning off | 14.1 % (the same) | 10.6 to 17.8 |
| **Now** | **28.7 %** | 22.8 to 34.7 |
| Now, without the answer model | 26.3 % | 20.9 to 31.6 |
| Now, word rules only | 25.9 % | 20.0 to 31.9 |
| Now, told the right relation | 50.9 % | 45.0 to 57.5 |

What this says, and what it does not:

- The form carries something about meaning that it did not carry before. It is still named wrongly seven times in ten.
- Even told the right relation, the shape is recognised half the time: both the reading and the shapes are limits.
- The answer model adds little. Most of the gain comes from the word rules and the measured meaning.
- The decoder learned from examples. A person sees the figure without training.
- The ten pairs share training data, so the interval is somewhat too narrow.

**Two earlier runs flattered the new version** and are named so that nobody quotes them: 42.5 % against 15.0 % and 31.6 %
against 13.8 %, each on 160 other sentences. The old version had been run without its model compositions, and the answer
model had been asked about the very pair each sentence was made from, which the page cannot know. No mark was set before the
first. Review found both faults; a third, unused set was kept for the run above.

Other measurements of the registered run:

| | Before | Now |
|---|---|---|
| The same relation in other words lies nearer than another relation | 51.0 % | 59.6 % |
| Distance between two selves saying the same | 0.29 | 0.39 |
| Distance between other ideas in the same relation | 0.39 | 0.47 |
| Largest change of the outline in a tenth of a second | 0.158 | 0.158 |
| Time to compute a frame | 0.088 ms | 0.089 ms |

### Can a viewer read it?

**Not shown.** Two different models looked at 24 silent strips of each version, without knowing which was which, and chose
among four conversations (chance: 6 of 24).

| | Before | Now |
|---|---|---|
| Viewer A | 7 | 10 (6 % likely by chance) |
| Viewer B | 7 | 6 |

Separation, opposition and one inside another were matched best; governing, joined, alike and resting on were hardly ever
matched. The strips came from an earlier commit (`1c628cd2`), with the old version lacking its model compositions. **No
person has judged the entity yet.**

### The same conversations, before and after

Thirteen short talks, six selves each (`scripts/ui/semantic_demo.mjs`, which also draws the pictures side by side). These
talks were used while building, so they illustrate and prove nothing. Distance is the share of the two outlines that does not
overlap. A talk without a task gave the earlier entity nothing to express, so its form did not depend on the words: hence the
zeros.

| | Before | Now |
|---|---|---|
| The same meaning in other words | 0 | 0.12 |
| Nearly the same words, another meaning | 0 | 0.36 |
| The same reply after a different talk | 0 | 0.39 |
| Change made by a correction | 0.16 | 0.21 |
| Change made by an agreement | 0.16 | 0.14 |
| Change at a gradual turn of subject | 0.14 | 0.30 |
| Change at an abrupt turn of subject | 0.14 | 0.18 |
| Largest change in a tenth of a second | 0.04 | 0.16 |

The last row is a cost: in a talk without a task the body now moves more than it did. It stays at what the old body already
reached when it expressed a question (0.158 above).

### Speed

With this feature's requests forced into the middle of an answer, the answer ran at 97.4 % of its speed (median of ten
pairs, 87 to 107 %), and its first word came no later. The relations of one exchange took the answer model about 0.3 s.

### To run it again

```sh
python scripts/presence/semantic_fixtures.py --help          # sentences and the models' replies
node scripts/ui/semantic_eval.mjs                            # the decoder; arms and files in its head comment
node scripts/ui/semantic_demo.mjs --before OLD_WEB --replies FILE --out DIR
node scripts/ui/semantic_blind.mjs                           # strips for a blind match, the key kept apart
```

The sets `held`, `fresh` and `third` are used up. Tune on `dev` only, and write a new set before claiming a new gain.

## Limits

- **English only.** The word rules know English. On 26 new everyday sentences written by a reviewer they read 23 rightly.
  Known mistakes: "triggered by", "cut off from" and similar passives, "The students in the class like the teacher" (read as
  alike), "They meet every Friday", and words such as "friends" and "enemies", which are never ideas of their own.
- A typed draft and provisional speech at the same moment share one saved state.
- When the page was hidden with a draft open and clauses still waiting, the shown ideas fade twice as fast until the next edit.
- A message the server refuses takes its draft out of the context until the next key.
- The context is lost on a reload, on purpose: nothing said is stored.
- The recorded evaluation answers without the delay a real model has.
- Not run on WebKit, Firefox or a real phone.

## Readiness

**Conditional.** The movement is kept, the gain in meaning is shown by measurement on unseen sentences, the cost is not
noticeable, and architecture, code and security were reviewed independently. What is missing is a person: whether the shapes
can be read, and whether they please or distract, is for people to say. `without: ['meaning']` (ADR-152) gives the earlier
body at once if they say no.

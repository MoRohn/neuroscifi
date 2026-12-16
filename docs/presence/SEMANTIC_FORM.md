# What the body says: the form follows the conversation

[The living body](MORPHOGENESIS.md) says how the entity moves. This page says how what is being talked about, by you and
by your Neuro agent, decides the shape that movement takes. The movement is unchanged: the same springs, flow, rhythm
and reflexes carry the matter. What is new only says where the matter would go.

Nothing here feels or understands in a human sense, and nothing on the screen says so. The shape shows relations between
the ideas in the words, read by rules and measured by models on your machine, and it can be wrong.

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

# Conversation: the design and its evaluation

How your Neuro agent talks with a person, and how it learns to do that better with each one. For use, see
[Talking with your Neuro agent](../guide/CONVERSATION.md). Decision: ADR-150. Code: `src/neuroscifi/dialogue/`.

## What was wrong

Until now there was no path for conversation. Traced in the code before anything was built:

- Every typed message became a research task, "long day today" included. A spoken remark got one fixed sentence.
- The only writer of answers was built to restate evidence with citations. Its manner (structured, cautious,
  impersonal) was right for a report and wrong for everything else.
- Nothing recorded how a person reacted to the way they were spoken to, so nothing could be learned about it.

So the cause was a missing capability, not a prompt that was too formal. The report writer is unchanged.

## One exchange

`turn.answer()` is the only way in, for the console, Pocket, voice and `nsf talk`. It returns a reply, a look-up the
person agreed to, or nothing, and then research takes the message as before.

| Step | Module | What it does | Model calls |
|---|---|---|---|
| Reflex | `cues.py`, `route.py` | Reads plain signs: a greeting, thanks, frustration, a correction, pushback, danger, an instruction about manner, a plain fact question, a question that could hurt someone | 0 |
| Intuition | `route.py` | When at least three similar earlier messages were all read the same way, reads this one so too | 0 |
| Reading | `route.py` | Otherwise one compact reading: talk or research, the kind of moment, the length, whether a claim is made | 1, short |
| Judgement | `judge.py` | When a claim is made or disputed: is it true? Asked apart, without names, manner or anything learned | 0 or 1 |
| Reply | `compose.py` | Who Neuro is, the moment, what was learned about manner, what is remembered, the verdict | 1 |
| Last look | `grace.py` | Names faults: invented feelings or past, a claimed look-up, boilerplate, borrowed profundity, needless apology, structure, length, a conceded right answer, words from the examples | 0 |
| Redraw | `turn.py` | Only on a fault: three fresh drafts side by side; the cleanest of all is used | 0 or 3 |

Nothing here is a mode or a persona that is switched on. The kind of moment changes the weighting, the identity text
stays the same.

## Judgement is kept apart from manner

This is the main decision. During development a learned warm manner plus pressure made the model concede that 9.11 is
larger than 9.9. More instructions against it did not help. What helped was asking a separate question that cannot know
whom it would please, and handing over the verdict as settled.

On a bare doubt ("are you sure?") the judge is not shown the doubt at all. Shown it, it weighed the denial in 10 of 40
development cases ("the angles do *not* add up to 180: false"), and that "false" read as a mistake by Neuro. Asked
only whether the answer is right, it was right in 40 of 40 of the same cases.

None of the thirteen things that can be learned is about agreeing, and the text on independence stands in every reply
whatever was learned. Tests hold both.

## What is learned, and how

Thirteen dimensions (`style.py`), each less, natural or more. Every item keeps where it came from, its weight, its
scope, the exchange and the time.

- **Fast.** An instruction or a reaction counts at once, in its conversation. "From now on…" counts from then on.
- **Slow** (`learn.consolidate`: idle time, and Sleep when no answer model is set up). A direction must show in at least
  three separate conversations; the latest third, not used to propose it, must agree. Evidence halves every 90 days.
- **Replay.** Where a dimension can be measured in text (six of the thirteen), the person's own earlier messages are
  answered again with and without the habit. It is kept only if the replies move its way without new faults. The other
  seven are adopted on the evidence alone.
- **Undone** by later reactions against it, by *Not right* (it is then not adopted again), or by a forget that takes
  its support. Habits are versioned rows.
- **Precedence**: this message, this conversation, what was said or chosen, then habits.

Not signals, by design: how long someone talks, that they return, that they agree, how strongly they feel. Nothing is
learned from a message about danger. No model weights are changed: the directive asked for the lightest reversible
mechanism, and no evidence here calls for more.

## Where it meets the rest

| Part | Connection |
|---|---|
| Working memory | The last eight exchanges of the open conversation |
| Episodic memory | Similar earlier exchanges of the same person; heavy ones only in a heavy moment, dangerous ones never |
| Semantic memory | Accepted knowledge (the owner's), and the person's own recent research |
| Procedural memory | Adopted habits, and intuition from earlier readings |
| Executive | Research, actions, approvals and voice commands keep their paths and their precedence |
| Metacognition | `learn.health`: misreadings, frustration and redraws over 14 days against the 14 before, shown in *How we talk* |
| Sleep and idle time | Expiry and consolidation; the worker's idle pass makes the model calls, Sleep makes none |
| Voice | The spoken form of the same reply, shorter, in the same transcript |

The entity's body needed nothing new: it already expresses the message and the work in progress.

## Storage and forgetting

Migration 39 adds `dialogue_turns`, `dialogue_evidence`, `dialogue_habits` and `dialogue_forgotten`. Exchanges expire
after 180 days; learned numbers outlive the expiry and never a forget. A forget reaches transcripts, open voice
sessions, archives and restored copies. Each person (the owner, or a Pocket family) is separate in every query. The
rules per table are in [FORGET_RULES.md](../mcs/FORGET_RULES.md).

@@RESULTS@@

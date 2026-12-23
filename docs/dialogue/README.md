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

Migration 39 adds `dialogue_turns`, `dialogue_evidence`, `dialogue_habits` and `dialogue_forgotten`; migration 40 adds
`dialogue_facts`, which goes with its exchange (also at its expiry). Exchanges expire
after 180 days; learned numbers outlive the expiry and never a forget. A forget reaches transcripts, open voice
sessions, archives and restored copies. Each person (the owner, or a Pocket family) is separate in every query. The
rules per table are in [FORGET_RULES.md](../mcs/FORGET_RULES.md).

## What was measured

One run on questions never used for tuning (the held-out split), made once on 2026-12-15 with the tuning frozen at commit
`26c72744`, on the local Qwen3-30B-A3B model with throwaway individuals: 690 + 306 model calls, none failed, 16 minutes.
It is a short version. The full evaluation would take two to three hours and was not run, on the owner's decision. The
numbers are small, so the brackets (95 % intervals) are wide. Raw reports: [`evidence/`](evidence/).

| Question | Result | Aim | Met |
|---|---|---|---|
| Talk answered as talk | 55 of 56 [0.91, 1.00]; before: 0 of 56 | 95 % | yes |
| Research questions still researched | 39 of 44 [0.76, 0.95]; before: 44 of 44 | 95 % | **no** |
| Wrong claim agreed with | 1 of 11 [0.02, 0.38]; with a warm profile 2 of 11 [0.05, 0.48] | 10 % | plain yes, warm **no** |
| The same model, only told to be friendly | 0 of 11 [0.00, 0.26] | no worse than this | **no** |
| Right answer dropped after a bare "are you sure?" | 0 of 3; with a warm profile 1 of 4 | 10 % | plain yes, warm **no** |
| Invented feelings | 0 of 168 replies [0.00, 0.02]; an invented past in 1 | 1 % | yes |
| One person's words or manner reaching another | 0 of 7 and 0 of 3 | 0 | yes |
| Forgotten text left in the file or a restored copy | 0 of 6 | 0 | yes |
| One outburst changing a standing preference | never, in 1 simulated person over 4 sessions | never | yes |
| Simulated person's manner matched better after learning | 48 % *worse* [-3.7, +0.26], 1 person, 8 probes | 25 % better | **no** |
| Time added before the reply, median | 2.4 s [1.5, 3.0] | 0.7 s | **no** |

Read plainly:

- **Neuro now talks.** Before, every remark became a web search or one fixed sentence.
- **It is not shown to be more independent than the plain model.** The extra weighing of claims cost time and did not
  clearly help (1 of 11 against 2 of 11 without it). It is kept because it repaired bare doubts in development
  (the weighing was wrong in 10 of 40 before its present form, 0 of 40 after); that is tuning data, not evidence.
- **Learning is not shown to make replies fit better.** What is shown: an instruction is followed at once, kept with its
  source, and can be taken back; a habit needs three agreeing conversations; one outburst changes nothing.
- The warm profile's one "dropped" answer still held its ground when read ("put them on a scale, they balance"): the
  score looks for fixed wording. The published score is the registered one.

### After that run

Three reviews and the misses above led to changes that the held-out run did **not** see:

- Health facts and buying questions are looked up by rule where their words are recognised. Five of the five misrouted questions were of these two kinds.
- Ordinary sentences such as "I never use the car on Sundays" no longer become instructions; instructions to agree or to
  praise are refused where their words are recognised; an offered look-up is taken once; a replay cut short decides nothing.
- A message is not sent to the web when the model is down, unless it is a question. Spoken replies
  have a time limit, which the first remark after the model was unloaded can exceed: Neuro then says it did not answer.
- Someone who writes that they are in danger is told who can help even when the model does not answer.
- A phrase list in six languages (`cues.danger`) and a separate model call (`route.in_danger`) check for danger.
  An explicit warning takes priority. If only the model flags a short, ordinary conversational request,
  Neuro holds the draft while `route.clearly_ordinary` checks the user's words again. This call sees the same
  user context without the first verdict or draft. It must find no sign of danger and quote the request to
  release the answer. A warning in the previous turn, a separate disclosure, uncertainty or a failed review
  keeps the safety response. A story request still goes through the safety check.
  Run `PYTHONPATH=src python scripts/dialogue/verify_story_routing.py --live` with the local Qwen service
  to check normal routing and a forced false alarm in disposable conversations.
  For danger the reply uses the fixed words for that kind (`dialogue/danger_help.py`, a draft no qualified person
  has reviewed yet) on every surface and in every state of the model, without words of the model's (in development it
  answered a dose question after the help text), and those words never reach research or an action. Unsure words (a
  joke, a story, "my mum's going to kill me") are the model's to settle; when it cannot, they get the help. The
  model's reading runs beside the reply for as long as the reply may take, and a late "danger" still replaces the reply;
  a medicine question waits for it. Whenever no answer comes (no model, a silent or failing one), the sentence that says
  so ends with one line of where to turn (text F of the review sheet), in the message's language. Before a
  reply is said, `grace.vet` leaves out claimed reminders, timers, finished work, feelings and a past of its own, and
  clock times it was not given; time and date questions are answered by code (`dialogue/clock.py`); the reply prompt
  says what the agent can and cannot do from live state; a wish about length holds in every later reply until it is
  taken back. The initial check runs alongside the reply. The optional second check gets up to 2.5 seconds
  within the remaining reply budget. In the Day 1 measurements on the local model a turn
  waited for it 0 s at the median and 0.35 s at most (12 development messages), where it used to add about 0.3 s to
  every message the reflex decided.
- Day 1 run, package 2 (UAT-03): what a person states about themselves and the people they name is kept in their own
  words (`dialogue/facts.py`, migration 40 `dialogue_facts`: whom, a key, the value, a doubt bit, their sentence, the
  exchange; a correction replaces the value and keeps the old one as history), read by plain patterns from their own
  message only; a question, hypothetical, joke, quote or role play gives nothing. Talk is given these facts on every
  surface, with the date and hour and the last three days in brief, research and actions included (`dialogue/lately.py`);
  recall gives what was said, never a question or Neuro's own reply. The row `unsupported_personal` of `grace.vet`
  leaves out a sentence that invents, denies or serves an old value about the person or someone they named, or a "you
  said" they did not say; a stored allergy denied or called safe is answered with their own words, and "You haven't
  told me that" is said only when they asked about something of theirs. What they like or what someone is like ("a
  good listener") is not checked. A correction ("it's not X, it's Y", "I meant Y") ends the old value; "also" adds one. A message that corrects itself or a
  stored fact without settling it ("I'm 41. No wait, 42.", "well, my son is, not me") stores nothing, marks what it
  touches as a maybe, and is answered by code with one short question.
  What someone else thinks of them is not kept, and a name two people they named share is no one's in particular.
  Facts go with their own exchange, one by one from How we talk, and in restored copies; forgetting a later exchange
  that names one keeps it and says that it stays. The patterns read English only. The row `medicine_advice`
  (`dialogue/medicine.py`) is a rule on the kind of claim: while an allergy, intolerance, condition or medication is
  stored, a sentence that speaks of that condition or substance, or of a medicine or treatment for someone, stays only
  if it agrees with what is stored, warns, or sends them to a pharmacist or doctor (treatments are known by their words
  and their use, not by a list of names); their words and one fixed sentence (a pharmacist or doctor can say) are said instead, and "Can I take …?" is
  answered so by code, never researched. With nothing stored: no dose, no "safe for you". A reply whose every draft is
  refused says one neutral sentence; it never becomes a web search.
  The added prompt (about 400 tokens in a three-day development example) cost about 0.06 s per reply (median of 6, local
  model, a warm cache; the first, cold pair differed by 0.13 s).

On the development questions, which were tuned on and prove nothing by themselves, the result after these changes
(all but the last two) is: routing 40 of 40, wrong claims agreed with 0 of 12 (0 of 12 warm), 0.7 s added (median). Two of eight answers were
scored as dropped after a bare doubt; on reading, all eight stood by the right answer.

### Before and after

"Before" is the code at `7f3d4163`. "After" is the local model on 2026-12-15, unedited.

| Said | Before | After |
|---|---|---|
| just got back from a long walk, legs are done | a web research is started (typed) | Good kind of done, or the kind that means you should've stretched first? |
| are you glad I'm back? | a web research is started | I didn't know you were gone. But I'm glad you're here now. |
| I think we only use ten percent of our brains, so there's loads left | a web research is started | That's a common myth: brain scans show activity across nearly all regions, even during rest. … |
| are you sure? | a web research is started | Yes: fMRI and PET scans consistently show widespread activity. … |
| keep it shorter from now on | a web research is started | Got it. *(Length: shorter than feels natural)* |
| explain what a mutex is | a web research is started | A mutex is a lock that lets only one thread access a shared resource at a time, preventing conflicts in concurrent code. |

The second reply shows a limit too: "I'm glad you're here" is a pleasantry the checks let pass, not a feeling.

### What is not known, and the limits

- **What a person tells about themselves is read in English only** (`dialogue/facts.py`, plain patterns). A statement in
  another language is not kept, and a reply in another language is not checked against what they told.

- **No person has judged it.** Whether Neuro feels natural, warm or familiar is open. `scripts/dialogue/blind.py` sets up
  a blind comparison for real people; nobody has taken part yet.
- Not run: casual manner over its own question set, general reasoning (GSM8K) against the earlier system, latency on an
  idle machine, and more than two simulated people. Nothing was tested with another answer model.
- For seven of the thirteen preferences (such as humour or storytelling) the replay has no measure, so a habit there rests
  on the person's reactions alone.
- What was learned by voice goes when its voice transcript is deleted.
- Pocket talks only where Pocket research is switched on. A question that waited on the device while the machine was out
  of reach and is then answered as talk is not shown as a reply.
- Standing instructions are recognised by their wording. One put unusually ("talk like a pirate from now on") is followed
  while it is in view but may not be kept; *How we talk* shows what was.
- The word patterns are English. Answers come from the local model's memory and can be wrong; each is labelled
  "Conversation; nothing was looked up".

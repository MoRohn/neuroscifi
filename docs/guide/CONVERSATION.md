# Talking with your Neuro agent

You can simply talk. Write or say something that is not a question about the world, and your Neuro agent answers in
conversation instead of starting research. There is nothing to switch to: it is the same ask box, the same voice and the
same phone. Conversation is on in the standard install, because it needs the local answer model; without one, everything
works as it did before.

## What it does with what you say

| You say | What happens |
|---|---|
| Something about your day, an idea, a joke, a piece of writing or code to work on together | It answers, usually in a few sentences, from the model on your machine. The reply is marked **Conversation; nothing was looked up**. |
| A question about the world: facts, news, products, places | It is researched with sources, as before. |
| A question where a wrong answer could hurt someone: health, safety, law | It is researched, even when it is put casually. Neuro recognises these by their words, so an unusual wording can slip through; **Look it up** is then one press away. |
| Something to do in a place you allowed, or a spoken command | The action or the command, as before. |
| "Yes", after it offered to look something up | It researches exactly the question it offered. |

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/console-talk-dark.webp">
  <img src="../assets/screenshots/console-talk-light.webp" alt="The console after the remark My garden and my work pull against each other this spring.: the Presence entity large in the middle, holding up two small things it made for the ideas in the remark, and above the Ask anything field one bubble with the remark and the reply in a few sentences, marked Conversation; nothing was looked up, with the buttons Look it up and Forget this">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/pocket-talk-dark.webp">
  <img src="../assets/screenshots/pocket-talk-light.webp" width="300" alt="A remark on a phone, We put the seed inside an old teacup.: the Presence entity beside a cup with a seed in it, which it made from the remark, and above the Ask anything field the reply with Look it up and Forget this under it">
</picture>

Two buttons stand under each reply. **Look it up** sends the same words to research. **Forget this** removes the exchange, from the screen too.

It can be wrong in conversation, like anyone speaking from memory. When you dispute a point, it checks the point
on its own before it answers, without being shown who said what or how you like to be talked to. Then it stands by what
holds, or says once that it was wrong.

## What it remembers about you

When you tell your Neuro agent something about yourself or the people in your life, such as "I'm allergic to
penicillin" or "my sister is called Mira", it keeps it in your own words, with whom it is about, and uses it on every
device that talks as you. "My daughter is allergic to nuts" stays about your daughter. When you correct something, the
new value is used and the old one is kept only as history; if it cannot tell which is right, it asks you once. A question, a "what if", a joke, a quote or a role play is not
kept, and "I think" stays a maybe. Only your own words count: never its replies, a web page or a file.

When you have told it about an allergy, a condition or a medicine, it never tells you that a medicine or a food is
safe for you, or to take, stop or change one, and never that what you told it is not so: it says what you told it and that a pharmacist or doctor can tell you
whether it is safe with that. It never gives a dose.

When you ask about yourself and you have not told it, it says so instead of guessing. Before a reply is shown, anything
in it about you that you did not say is taken out. It also knows the date and time from your machine's clock, and what you
talked about and asked it to do over the last few days.

With history on, text chat and Pocket can look further back on a standard DGX Spark or a Mac Studio
running the local 30B model through llama.cpp with Metal. **Beta for Mac Studio**.
A paired iPhone or iPad uses the same settings as its host. Try asking “What material
did I use for the lighthouse hinge?” If you want to check a saved fact, try “From what we saved, what time does
the community pool close?” Your agent can say when it couldn’t find that detail. It still forgets things on
your schedule. [See which setups use this feature and how to turn it off](../acceleration/LONG_CONTEXT_EVALUATION.md).

You see what it keeps under **How we talk**, on the console and in Pocket, in **What you told your Neuro agent about
yourself**, and can forget each one there. Forget an exchange and what you told in it goes too, from the archives as
well. What you told it earlier stays, and it tells you so.

It reads what you tell it about yourself in English only. Said in another language, it is not kept.

When you add a phone, the console asks **Is this your own phone?** Your own phone talks as you and knows what you told
your Neuro agent here. Someone else's phone keeps its own private history.

## Steering the conversation

Try saying “I just want to vent.” Neuro will try to stay with what happened and leave out advice and follow-up questions.
If you want a practical next step later, ask for one. “Not now” ends the offer. “Stop suggesting meditation” sets a
boundary that can survive a restart. “You can suggest meditation again” lifts it. Name the topic for a lasting change.
“Stop suggesting this” stays in the current conversation because the reference can be ambiguous.

“Shorter” and “Less advice” adjust this conversation. “That sounded patronizing” tells Neuro to drop the tone without
starting an argument about it. “Just this once, be brief” applies to one answer. Use “From now on, less advice” or
“Always give me detailed answers” to carry a choice across conversations. A new instruction takes precedence over
an older conflicting choice. These English phrases are examples of what it can recognize. It can miss a paraphrase
or offer similar advice in different words.

You can inspect standing instructions in **How we talk**, withdraw one with **Not right**, or clear a dimension by
choosing **Natural**. **Start over** clears communication preferences while leaving the transcript available to you.
To remove what you said as well, forget the exchange. Saved facts about you have separate controls.
This changes what the agent selects and how it replies. The model weights stay the same.

## How it learns to talk with you

It learns *how* you like to be talked to, never what you want to hear. There are thirteen things it can learn, such as
how long answers should be, how direct, how playful, how formal, how much formatting, how often to ask back. None of
them is "agree with me", and none can become it.

| What it goes by | How long it holds |
|---|---|
| You say it for now: "shorter, please" | This conversation |
| You say it for good: "from now on keep it short", "when we talk code, be blunt" | Until you change it; for that kind of talk, if you named one |
| You choose it in **How we talk** | Until you change it |
| It notices it: the same sign in at least three separate conversations | Tried first; until the signs turn, or you press **Not right** or **Undo** |

A single bad day changes nothing lasting. What you say always outranks what it noticed, and a habit it noticed never
overrides it. How long you talk, how often you come back, and whether you agree are never counted as success. Text you
paste or quote, a page, a file or a tool's output, is never taken as a wish of yours.

Your Neuro agent learns small things by itself, such as how you like to be talked to: each is tried first, dropped
when your reactions turn against it, and listed with an undo under *What it has learned*. A new way of
working with your files is first tried in a closed sandbox.

When your machine has nothing else to do, it looks back over recent conversations. A habit it may have noticed is first
tried on what you said before, with and without the habit. Where the difference can be measured (length, formatting,
follow-up questions, expressiveness, depth, focus) it is kept only if the replies move the right way without new faults;
the other seven rest on what you showed alone. Then it is tried in half of your conversations for up to three weeks and
kept only if enough conversations actually used that habit and the measured trouble stayed within the allowed margin.
An answer shaped by an explicit instruction instead does not count as a trial of that habit. A trial can time out.
Continuing the conversation does not tell Neuro that you liked a suggestion. At most one new habit a week, and
at most three learned habits shape one reply, the most recent and best supported first; older signs count for less
(half as much after 90 days).

Your Neuro agent learns from how you use it, by itself and within fixed limits. You can open what it has learned, and
undo it. It never asks you whether it may learn something. It never learns anything about safety, danger, medicine,
honesty, permissions or privacy, nothing that touches your health, money or someone in your life, and nothing it could
not undo. When a learned habit shaped a reply, the reply's *Details* say so in one line, for example "Shorter than feels
natural: a sentence or two, as you usually like."

**Keep signs of how you like to be talked to**, under *How we talk*, is your privacy choice. Off: signs of how you talk
are not kept, and habits learned from them are not used. What you said yourself, such as "keep it short", stays in
force.

## Seeing and changing it

**How we talk** is on the console's *Privacy and web* page, and in Pocket under *Your machine*:

- what was learned, why, and how sure it is, each with **Not right** (one being tried says so);
- a choice of less, natural or more for each of the thirteen;
- **Talk with your Neuro agent** and **Let your Neuro agent learn how you like to be talked to**, on or off;
- **Start over**: forgets what was learned and keeps what was said;
- **Forget our conversations**: forgets both, spoken ones included.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/console-howwetalk-dark.webp">
  <img src="../assets/screenshots/console-howwetalk-light.webp" alt="The card How we talk: two switches, one for talking and one for learning how you like to be talked to; what was learned, Length: shorter, with why and how sure, and the button Not right; Choose for yourself; Start over and Forget our conversations">
</picture>

The same in a terminal:

```
nsf talk "long day today"           one exchange
nsf talk                            a conversation; an empty line ends it
nsf talk --learned                  what was learned, why, and how sure
nsf talk --set length less          your own choice (less, natural, more)
nsf talk --learning off             stop learning by itself
nsf learned                         what it has learned by itself, each with its ID
nsf learned undo ID                 undo one of them
nsf talk --off                      no conversation: everything goes to research again
nsf talk --reset                    start over
nsf talk --forget                   forget our conversations
```

## Privacy

- Everything stays on your machine: what was said, what was learned, and the model that answers. A model on another
  machine sees a conversation only if you allowed it private memory.
- What was said is kept 180 days and then removed. What was learned stays as numbers until you remove it.
- A forget reaches the archives too: restoring an old one does not bring a forgotten conversation back.
- Each person has their own. A family member's phone never sees or changes yours, and unpairing the last device of a
  family removes what that family said. Your own devices talk as you and show **How we talk**, but change it only on your machine.
- If you write that you are in danger, or that someone you know is, the reply tells you where to get help, also when no
  model answers. Those words are never looked up on the web or acted on. It learns nothing from that message and does not bring it up later.

## What it is not

It does not claim feelings, a past or a life outside your conversations, and does not try to keep you talking. It cannot
set reminders or timers, and says so. It tells the time and the date from your machine's clock. A wish such as "keep it
short" holds for every later reply until you take it back in **How we talk**. The local
model is small: it can misread a joke, miss a nuance, or be plainly wrong. How good the conversation feels has not been
judged by people yet. The measured results, misses included, are in
[the design and its evaluation](../dialogue/README.md#what-was-measured).

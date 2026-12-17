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

## How it learns to talk with you

It learns *how* you like to be talked to, never what you want to hear. There are thirteen things it can learn, such as
how long answers should be, how direct, how playful, how formal, how much formatting, how often to ask back. None of
them is "agree with me", and none can become it.

| What it goes by | How long it holds |
|---|---|
| You say it for now: "shorter, please" | This conversation |
| You say it for good: "from now on keep it short", "when we talk code, be blunt" | Until you change it; for that kind of talk, if you named one |
| You choose it in **How we talk** | Until you change it |
| It notices it: the same sign in at least three separate conversations | Until the signs turn, or you press **Not right** |

A single bad day changes nothing lasting. What you say always outranks what it noticed. How long you talk, how often
you come back, and whether you agree are never counted as success.

When your machine has nothing else to do, it looks back over recent conversations. A habit it may have noticed is first
tried on what you said before, with and without the habit. Where the difference can be measured (length, formatting,
follow-up questions, expressiveness, depth, focus) it is kept only if the replies move the right way without new faults;
the other seven rest on what you showed alone.

## Seeing and changing it

**How we talk** is on the console's *Privacy and web* page, and in Pocket under *Your machine*:

- what was learned, why, and how sure it is, each with **Not right**;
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
nsf talk --learning off             stop learning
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
- If you write that you are in danger, it names people who can help. It learns nothing from that message and does not
  bring it up later.

## What it is not

It does not claim feelings, a past or a life outside your conversations, and does not try to keep you talking. The local
model is small: it can misread a joke, miss a nuance, or be plainly wrong. How good the conversation feels has not been
judged by people yet. The measured results, misses included, are in
[the design and its evaluation](../dialogue/README.md#what-was-measured).

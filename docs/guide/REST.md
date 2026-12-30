# Rest

> Part of the [NeuroSciFi guide](README.md).

Rest lets your Neuro agent practise while you are away. If you have asked for the same thing several times in the
same words, it can turn that into a procedure of its own and use it the next time you ask. **Rest is off until you turn
it on.**

```sh
nsf rest on        # turn it on
nsf rest off       # turn it off
nsf rest status    # on or off, and why it is or is not resting right now
```

If you want it to learn only at night, use `nsf rest on --sleep-only`. It then does nothing while you are away and works
only during [Sleep](SLEEP.md), which has to be on. `nsf rest on` without it brings the breaks back; so does turning Rest
off and on in the console.

## What it does

Rest needs three things: a folder you have allowed (see [acting in places you allow](ACTING.md)), `nsf start`
running so that the research worker can give Rest its turns, and a break from you of about 30 minutes.

- A request counts when it was done in your folder, checked, and asked **three times in the same words**.
- In the break your Neuro agent draws a procedure from those three, tries it on a copy of the folder, and puts it to
  use only when those trials pass. It checks it again about 30 days later.
- A procedure is used only for the words it was learned from, and for names of the same kind. Anything else is done
  the ordinary way.
- The moment you ask for something, Rest stops.
- While Rest is on, practice in Rest and in [Sleep](SLEEP.md) shares one daily limit.
- It also notes when requests failed, had to be asked again, were given up, took much longer than usual, or used a
  procedure you then took back. It notes this from the second time on, as a count and a link to those requests, never
  as a copy of your words. It learns nothing from a failure itself: it waits for requests that worked.

## What it does not do

- It gives your Neuro agent no new permission, and it practises on copies, never on your own files.
- It asks you nothing and calls no model.
- It looks things up on the web only if you have turned on Rest **and** research your Neuro agent starts by itself, and
  only after a procedure it tried did not work, or when it could draw no procedure from your requests at all. It then
  sends only fixed, general words, such as "python move files folder manual edge cases": never your words, a file's name
  or a project's. The limit is 2 look-ups in 24 hours, for Rest and Sleep together, with up to 3 searches each, within the
  daily allowance of [research on its own](SERVICES.md#research-on-its-own-nodes-and-resources).
  Each look-up is ordinary research, done the usual way. Nothing found is installed or run. What is found can only decide
  which made-up cases a later practice run tries first; `nsf growth show` then names the page.
- It does not run on a Mac yet.
- Rest has been tested with a scripted stand-in model only.

## See what was learned, and take it back

```sh
nsf growth list          # learned, being worked on, noticed, and left alone with the reason
nsf growth show ID       # one of them: why it was noticed and what was done
nsf growth methods       # whether any way of learning has been changed
nsf growth undo ID       # take a learned procedure back, for good
nsf rest summary         # what Rest did in the last 7 days
```

In the console, the Rest card under **Mind → Growth** has the switch, says why Rest is or is not resting now, and lists
what was learned, each with its reason and an **Undo** button. The timing of your breaks is there too.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/rest-card-dark.webp">
  <img src="assets/rest-card-light.webp" width="100%" alt="The Rest card on the console's Growth page, under the page header with the small Neuro figure and the words Present and ready. Rest is on. It is not resting now, because the last period found nothing useful to do, and it looks again in about 2 minutes. It ran 1 time in the last 7 days, with 4 learning steps. Under Learned is one entry, A procedure to organize in your folders, noticed because you asked for this more than once and it worked, with an Undo button. Under Timing are what is kept about your breaks and the buttons Turn timing off and Delete my timing.">
</picture>

*An example profile: one procedure, learned from three requests to rename a file.*

An undo lasts: the same examples do not bring the procedure back, also after you restore an older checkpoint.
Everything your Neuro agent has learned, from any source, is in `nsf learned` and in *What it has learned* in the
console.

The [Sleep](SLEEP.md) report in the morning adds a short part, *Learned while you were away*, when there is something
to say. By voice you can ask "What have you learned since yesterday?"; "Status report" says whether Rest is on.

## Other ways of learning

Your Neuro agent learns in fixed, built-in ways: which need it works on first, which skills it builds a new one from, how
it tries a new skill, when it checks one again, and which step it does next. You can let it try other built-in ways. This
is **off unless you turn it on**, also when Rest is on, and it works only while Rest is on.

```sh
nsf rest methods status   # whether it may, and what that covers
nsf rest methods on       # let it try other ways
nsf rest methods off      # stop; a way it changed before stays, and is still watched
nsf growth methods        # what was changed
nsf learned undo ID       # take a change back, for good
```

When something learned in the first two weeks of a changed way fails later, the way before it comes back by itself. This goes
on after you turn the switch off, as long as Rest is on.

It cannot change what it may do or reach, how much it may try in a day, how good a skill must be, or how that is checked.
Another way is kept only when it did better when checked against your own past requests, and few people will have enough of them for that.
No study has shown that this makes it learn better. The switch is in the terminal only: the console does not have it yet,
and no phone, voice command or other program can change it.

## The timing of your breaks

To find a good moment, Rest keeps the time you last did something (one time for each way you reach your Neuro agent,
replaced each time) and, for each break, when it began and ended, rounded to five minutes. No words of a request are
kept in it. With timing off no new break is kept, but the time you last did something still is while Rest is on. Breaks older than 180 days go. Each person's breaks are kept apart. Rest waits 30 minutes until a
person's own breaks have proved a better time.

```sh
nsf rest timing show                  # what is kept, and what it is used for
nsf rest timing off                   # keep no new breaks (Rest then waits a fixed time); "on" brings it back
nsf rest timing forget                # delete yours
nsf rest timing forget --person all   # delete everyone's
```

Deleting takes the breaks, the exact times and what was forecast from them. The next time you use your Neuro agent while Rest
is on, a new time is kept. Removing a family member's phones also deletes their breaks.

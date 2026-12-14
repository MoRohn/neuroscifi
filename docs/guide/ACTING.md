# Acting in places you allow (the nervous system)

> Part of the [NeuroSciFi guide](README.md). This text was the README's section of the same name until 2026-12-11, when the README became a shorter introduction; its words are unchanged except where marked.

Your Neuro agent can also do things for you: rename and sort files in a folder, run a few kinds of commands in a terminal folder, call a service's tools, fill in a page, and, on a practice phone, change an app. This is the nervous system: it looks at the place, says what it wants to do and what it expects to see, acts through the most structured way the place offers, looks again, and checks the result.

- **It is off until you allow a place.** You allow one place at a time (a folder, a website, a terminal folder, a service, a desktop application, a phone app), up to one level of risk: look only, changes that can be undone, lasting changes, sending things out of your machine, or changes that cannot be undone. Without a grant your individual behaves exactly as before. `nsf setup` asks, only in a terminal, whether to allow one folder you type; Enter skips.
- **One check decides every action.** The model proposes; code decides, against your grant, the risk your own words allow and daily budgets. Nothing a page or a file says can widen that. A refusal says why, and when a permission is missing you get one question with the command that would allow it.
- **It says how it checked.** "Done and checked" only when another reading confirmed the result; otherwise "acted, not checked another way", with what was done, what else in the place was compared (or why it could not be), and the undo that exists ("no undo" for a service, a page, an application or a phone).
- **It stops when what you named is not there** (*added 2026-12-13*). A file or item your request names that the first look does not show ends the task: "NAME" was not found in PLACE; nothing was changed. A change is made only to an exact or unambiguous match. A task is "done and checked" only when nothing else in a folder or terminal folder changed. Each service tool's own description of its inputs is shown to the model, and inputs that do not fit are refused before anything is called.
- **An interrupted action is read back before anything is repeated** (*added 2026-12-13*). When an action is cut off midway, you get one question naming the operation and its place. Confirming it makes one continuation that first reads the place back, says what it found and does only what is missing, under a fresh check of your grant. Nothing restarts by itself.
- **It may propose procedures from what it did.** A procedure (a skill) is tried in a copy first and becomes active only when you adopt it (`nsf nervous skills`, `nsf nervous promote`). Learning runs in Sleep or in the worker's idle time, replays only by default, and never acts in a place on its own. Retiring a procedure takes it out of the examples and the routing figures (*added 2026-12-13*).
- **Actions start from the console's ask box or `nsf web ask`, and do not need web access**: with it off, an action still runs in the places you allowed (a site you allowed included) and research waits. Pocket and voice cannot start one yet.

```sh
nsf nervous grant files ~/Documents/inbox --up-to persistent    # allow one folder, up to lasting changes
nsf nervous grants                                              # what is allowed, and what was used today
nsf nervous status                                              # places, today's actions, results by level, skills
nsf nervous explain                                             # the newest action task, step by step (--trace: its events)
nsf nervous probe                                               # what each level can do on your machine right now
nsf nervous stop                                                # stop every action now (--revoke: revoke every grant too)
nsf nervous resume                                              # allow actions again
nsf nervous revoke ID                                           # revoke one grant (--all: every one)
nsf nervous trash list                                          # what removals put in the trash, and where from
nsf nervous trash restore ENTRY                                 # put one back (never over something there now)
nsf nervous trash empty --older-than 30                         # delete for good what is older (asks you first)
```

Removals go to a trash folder inside the allowed folder unless you made the grant with `--delete-for-good`; only your `nsf nervous trash empty` deletes from it for good. Within a grant the model still chooses which allowed change to make: a wrong but allowed change is bounded by the grant and the trash, not prevented.

**What is shown and what is not.** The machinery is built and tested with a scripted model; the vision model found 98.3 % of 60 targets in a live test of the product's own code, and a virtual practice phone on your machine passed 5 of 5. Live runs with the owner's own model have been made since (*corrected 2026-12-11*: in the longest, 344 practice tasks, 24 of 172 and 21 of 172 succeeded in the two arms, 12 to 14 %, with no false verification; [STATUS](../nervous/STATUS.md)), no public benchmark has run, and **nothing shows that your Neuro agent became better at anything through it**: the only figures for learning are development figures with a stand-in for the model (*corrected 2026-12-11*: "for learning" added). With that stand-in the whole cycle runs (a procedure is made from checked tasks, tried in a copy, adopted by the owner, then carries a later task with fewer model calls, and the result is still checked), but it did not change how many tasks came out right. One sentence of the console changed: with web access off it now says "Without web access, your Neuro agent does not contact the network, except to act in a place you allowed." No picture in this README shows that card, so there is no new picture. Where it stands, part by part: [docs/nervous/STATUS.md](../nervous/STATUS.md).

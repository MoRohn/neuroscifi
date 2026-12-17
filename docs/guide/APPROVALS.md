# Approvals you can skip going forward

> Part of the [NeuroSciFi guide](README.md). *Added 2026-12-14*, at the owner's request.

Your Neuro agent asks before it does some things: accepting a conclusion as knowledge, forgetting something, starting a
sleep cycle, and the others listed below. Every such question has a type. While you have not chosen otherwise, each
time a type is asked the question also offers **Skip the approval on these going forward**. Choosing it answers that
question as approved and saves your choice; the next time the same type would be asked, your Neuro agent goes ahead as
approved instead, and what it records (the question, the knowledge item's note, the research's log, the command's
output, the console's status line) says **allowed by your standing choice**.

- **Only you, on the console or the command line, can skip a type or ask it again.** A phone, whether or not it is
  marked as yours, and voice can answer a single question where they already could, but cannot skip a type going
  forward: the phone has no way to, and voice says so in plain words (the voice confirmation route answers 403). A
  voice confirmation still says that the option exists on the console and the command line.
- **Skipping a question widens nothing else.** Your grants, the places they cover, their origins and risk ceilings,
  budgets and allowances, and every refusal still decide what may happen at all; a skipped question only stands in
  for the one answer you would have given. If the step itself is refused (the allowance is spent, the item is no
  longer open), the question is asked as before.
- **A skipped question stands in for you only on your own work.** Knowledge that rests on research you asked for on the
  console or the command line, or on a refresh, is accepted or kept without asking; a conclusion or a dispute that
  comes from research a phone, an agent, a monitor, curiosity or voice asked for is still asked, whatever you chose.
  Which type a question is comes from your Neuro agent's own record of why it asked, never from the question's
  words, which quote web pages.
- **Where the effect cannot be undone, the option says so** in one short clause: *Skip the approval on these going
  forward (what it allows cannot be undone)*. It is still offered.
- **Asking again takes effect at the next ask.** A question already open stays open with its answers.
- **Your choices are kept** through a checkpoint restore (the live file's choices are carried into the restored copy)
  and an upgrade (schema 37 adds them; nothing else changes). A forget does not touch them: each records only the
  type, skip or ask, `owner`, the surface it was chosen on and when.

**Where to see and change them.** On the console: **Autonomy → Approvals**, a list of every type with its state (ask
each time, or skipped since DATE on SURFACE) and a switch, *Ask each time*. At the terminal:

```sh
nsf approvals list                          # every type, what skipping means, and its state
nsf approvals skip memory.forget            # do not ask this type again: go ahead as approved, and say so
nsf approvals ask memory.forget             # ask this type each time again, from the next time
nsf resolve ID "yes" --skip-forward         # answer an open question as approved and skip its type going forward
```

At a terminal prompt that offers it (`nsf sleep now`, `nsf nervous trash empty`), answer `skip`.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/console-approval-question-dark.png">
  <img src="../assets/screenshots/console-approval-question-light.png" alt="The console's Questions page: one open question, You said «Project Atlas reports use imperial units». Does it replace knowledge #1 «Reports for project Atlas use metric units»?, with the buttons Yes, it replaces it, No, both stay and Skip the approval on these going forward (what it allows cannot be undone)">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/console-approvals-dark.png">
  <img src="../assets/screenshots/console-approvals-light.png" alt="Autonomy, part of the Approvals list: Continue an action that was cut off, always asked, not offered because an interrupted action never restarts by itself; Forget something, skipped since 2026-12-14 on the command line, its switch Ask each time off; then Discard a stopped research, Keep evidence for good, Stop a monitor and Prune or rebuild checkpoints, each asked each time with its switch on and what skipping it means">
</picture>

## The types

| Type | Plain name | Where it is asked | What skipping means | Can it be undone |
|---|---|---|---|---|
| `knowledge.accept` | Accept as knowledge | a question on Questions: Accept as knowledge «…»? (from a research's conclusion, or Remember by voice) | a conclusion of research you asked on the console or the command line (or of a refresh) is accepted as soon as it is offered, and Remember by voice needs no confirmation; any other research's conclusion is still asked | yes: reject it later |
| `knowledge.keep` | Keep it as knowledge | a question on Questions when sources, an echo of an earlier answer or a failed prediction dispute a held item | a held item of your own research that your own research or a refresh disputes stays accepted (the dispute is still recorded with its sources); any other dispute is still asked | yes: reject it later |
| `knowledge.replace` | Replace what you said before | a question on Questions: You said «…». Does it replace knowledge #N «…»? | a statement of yours that shares its subject with an earlier one replaces it at once; the earlier one is kept only as an old version | no |
| `research.proposal` | Run a proposed research | a question on Questions: Curiosity proposes researching «…». Run it? | a proposed research is queued at once, within the daily allowance of research without being asked | no |
| `monitor.proposal` | Start a monitor a phone proposes | a question on Questions: A paired device proposes monitoring «…». Allow it? | **not offered**: a standing choice answers only for your own work on the console or the command line, and a monitor proposal comes from a phone; you always answer this one | — |
| `action.continue` | Continue an action that was cut off | the continuation card, and a question on Questions, after an action stopped midway | **not offered**: an interrupted action never restarts by itself (a rule of the product); you always answer this one | — |
| `memory.forget` | Forget something | the console's confirmation before forgetting evidence, a dataset, a reading, knowledge, an epoch, a partner, a camera or something made; voice's Forget | what you ask to forget is forgotten at once | no |
| `research.discard` | Discard a stopped research | the console's confirmation before Discard on a stopped research | a stopped research and what it kept are forgotten at once | no |
| `evidence.keep` | Keep evidence for good | the console's confirmation before Keep on an evidence row | an evidence row is kept past its lifetime at once; you can still forget it | yes |
| `monitor.stop` | Stop a monitor | the console's confirmation before Stop on a monitor | a monitor stops at once and cannot be restarted (add a new one instead) | no |
| `checkpoint.prune` | Prune or rebuild checkpoints | the console's confirmation before pruning or rebuilding checkpoints | older or stale checkpoint archives are deleted at once | no |
| `node.revoke` | Revoke a research node | the console's confirmation before Revoke on a research node | a node loses its sessions and its key at once; it must enrol again | no |
| `phone.unpair` | Unpair a phone | the console's confirmation before Unpair on a paired phone or tablet (Add a phone) | a phone is unpaired at once; when it was the last of its pairing, what it said and asked is forgotten | no |
| `autonomy.on` | Turn on research without being asked | the console's confirmation when you switch autonomous research on; voice's Turn on autonomy | autonomous research switches on at once; you can switch it off | yes |
| `sleep.start` | Start a sleep cycle now | the console's confirmation before Sleep now; `nsf sleep now` at the terminal | a sleep cycle starts at once; you can wake it or cancel it | yes |
| `sleep.on` | Turn sleep on | the console's confirmation when you turn sleep on | sleep is turned on at once; you can turn it off | yes |
| `research.look_up` | Send a look-up from conversation | the question a reply offered to look up (Look it up, or yes), put in the ask box to check and change first | Look it up and yes send the offered question at once; words that only earlier talk holds and the names in what you said about yourself are still left out | no |
| `disclosure.send` | Send words that look private | the console's confirmation before Send anyway on a question that looks like it holds private details; voice's confirmation | a question that looks like it holds private details is sent to the search providers at once | no |
| `trash.empty` | Empty the trash for good | `nsf nervous trash empty` at the terminal | the trash entries you name are deleted for good at once | no |
| `trash.put_back` | Put back an earlier version of a file | the console's confirmation before Put back on the Trash page | the earlier content is put back at once; what is in the file now goes to the trash, so it can be restored | yes |

## Questions that are not approvals

These are asked too, but they have no type and are always asked, because an answer given in advance would be a guess
or would grant something:

- **Questions of fact**: whether a setup changed, whether this is an earlier setup, what a partner means, which of two
  disagreeing values holds, a reference reading. Monitor findings, research reviews and the reflection's questions are
  informational.
- **Permissions**: a grant (`nsf nervous grant`, with `--yes-irreversible` or `--yes-live-session` where needed), a
  device asking to embody your Neuro agent (`nsf nervous approve`), a graph rule (`--owner-approved`). Skipping these
  would widen what may happen.
- **Your own commands that are the decision**: adopting a skill (`nsf nervous promote`; the setting
  `nsf nervous config set promotion validated` already lets validated skills be adopted without you), adopting a
  learning candidate, writing a previewed result, keeping a what-if.
- **Not built** (each is outside an individual's reach): `nsf setup`'s questions run before the individual exists, and
  `nsf uninstall`'s remove it; the voice self-test's questions are a dry run; a phone's own confirmations (forget a
  pairing, erase this device's vault, remove a waiting question, share a field episode, allow a link) act on the
  phone's own data, and a phone may not save a standing choice.

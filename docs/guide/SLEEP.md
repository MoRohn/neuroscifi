# Sleep

> Part of the [NeuroSciFi guide](README.md). This text was the README's section of the same name until 2026-12-11, when the README became a shorter introduction; its words are unchanged except where marked.

Sleep gives your Neuro agent a night of its own. Inside a window you choose (by default 23:00 to 06:00 every day, by your machine's clock), it works through what it already holds: it looks back over its recent work, tidies its records, researches and re-checks only what its existing rules for research on its own already admit, within the same daily allowance, notes what to follow up, and writes a short report for the morning.

- **On by default for new installations.** `nsf setup` enables Sleep for a new individual, including with `--core`. Leave `nsf start` running and your computer awake. Turn it off with `nsf sleep config --off`. Setup preserves existing files, including older ones with no Sleep setting. For those and for bare `nsf init`, use `nsf sleep config --on`.
- **Sleep itself makes no model call, and spends no money unless you set a money cap for the deep intensity.** A research task it starts is ordinary research on its own, done by the research worker the usual way.
- **Research findings stay provisional.** Sleep cannot accept knowledge for you. Separately, a skill for a place you have allowed can become active after validation.
- **It gives way to you.** When you ask your Neuro agent something, or a voice session is open, the night's work stops at its next step and goes on at a later pass. Quiet (`nsf quiet on`) and a machine short of memory stop it too.

**What one night does.** At most one cycle runs in each window, in six parts:

1. **Looks back.** What was researched, what failed or was refused and why, and how many items were verified.
2. **Tidies.** The usual sweep of expired records (what they taught stays as consolidated readings). It lists duplicate links and contradictions, and settles none of them. It also checks that the file has not grown past its bound.
3. **Researches.** Each subject comes from the same admission as research on its own, with the same rules, order and cooldown. It is charged to the daily allowance of [research on its own](SERVICES.md#research-on-its-own-nodes-and-resources) (at most 20 searches a UTC day, for both together). Stored knowledge is re-checked only if you turned that on (`nsf web config --set idle_recheck=true`). Without web access and research on its own, this part is skipped and the rest still runs. *(Added 2026-12-29:)* while [Rest](REST.md) is on too, Sleep can also look up how a kind of task is usually done after a procedure it learned did not work, or when it could draw none from your requests: with fixed, general words only, at most 2 such look-ups in 24 hours for Rest and Sleep together, with up to 3 searches each, as one of the night's own research tasks, and only if the night's limit for trying things out is above 0 (it is 0 unless you changed it).
4. **Notes follow-ups.** The hypotheses, predictions and contradictions that the night's research produced go on its agenda, so a later night can take them up.
5. **Lists candidate policies.** Four other ways to choose, order or stop research are listed with their recorded results. Today each reads "not run yet", and none is applied.
6. **Checks and reports.** What the night's research ended as, what went stale or disputed, a dated snapshot of the day's numbers, and the report.

**Sleep, research on its own and MCS.** Sleep's research is research on its own, admitted by the same rules and charged to the same allowance. Sleep reads what the [Metaplastic Cognitive System](../mcs/README.md) has measured (while MCS observation is off, its report says "measurement is off") and reports the standing of MCS's first mechanism; it never changes an MCS setting.

**In the console.** Open the menu → **Growth** (under Mind). The **Sleep** card comes first.

- **The switch** turns Sleep off or back on. Turning it on asks for confirmation and shows the next window and budget.
- **Sleep now** starts a cycle at once. Sleep must be on, and it states the budget and asks first.
- **Wake** ends the open cycle; its report is written at the next pass. **Pause**, **Resume** and **Cancel the cycle** are beside it when they apply. A cancelled cycle writes no report, and its research tasks are cancelled.
- **The last report** opens with three plain lines: what it looked over, what it researched, and whether anything needs you. The whole report is behind one disclosure, which opens (*since 2026-12-13*) with the four headings `nsf sleep report` prints: what was reviewed, what changed, what needs your approval, and what is still uncertain; a heading with nothing under it is left out.
- **In a terminal only, for now:** `nsf sleep report` adds *Learned while you were away* when [Rest](REST.md) or Sleep put something to use or did learning steps since the report before. It says nothing when there is nothing to say.
- **Under the report:** the agenda, the candidate policies with their results, and the history of cycles. A window that passed with no cycle while sleep was on shows as missed.
- **Schedule, intensity and budget** sets the window for each day, the intensity and the longest cycle.

**In a terminal:**

```sh
nsf sleep status                        # on or off, the next window, the open cycle, and what needs your attention
nsf sleep config --on                   # turn sleep on (--off turns it off and cancels an open cycle)
nsf sleep schedule --daily 23:00-06:00  # the windows (--day sat=off: none that day)
nsf sleep config --intensity light      # light, standard (the default) or deep
nsf sleep now                           # start a cycle now: it states the budget and asks first
nsf sleep wake                          # end the open cycle now; it writes its report (also: pause, resume, cancel)
nsf sleep report                        # the last cycle's report in plain words (--cycle ID for another)
nsf sleep history                       # the cycles, newest first, missed windows included
nsf sleep agenda                        # what it asked and what came of it
```

Each cycle has a fixed budget, set by its intensity:

| Intensity | Minutes of work | Research tasks | Requests / data | Model calls | Money |
|---|---|---|---|---|---|
| `light` | 30 | 4 | 200 / 20 MB | 0 | none |
| `standard` (the default) | 90 | 8 | 400 / 40 MB | 0 | none |
| `deep` | 240 | 12 | 400 / 80 MB | 0 | none, unless you set a cap (`nsf sleep config --money`) |

Minutes of work count only the time sleep itself is working. A cycle also ends when its window ends, or after the longest cycle, which is by default the intensity's minutes (`nsf sleep config --duration`). Because a task's usage is read when the task finishes, one task can take a cycle past a cap.

<table>
<tr>
<td width="50%" valign="top">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/console-sleep-on-dark.png">
  <img src="../assets/screenshots/console-sleep-on-light.png" alt="The Sleep switch is on. The next window is 23:00 to 06:00, and there is no report yet.">
</picture>
<br><b>Sleep after setup.</b> Check the next window or open Schedule, intensity and budget to change it.
</td>
<td width="50%" valign="top">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/console-sleep-report-dark.png">
  <img src="../assets/screenshots/console-sleep-report-light.png" alt="The Sleep card the morning after a night: sleep is on, no cycle is open, the next window tonight 23:00 to 06:00; the switch, on, and Sleep now; the last report of the cycle from 23:00 to 23:30, started by the schedule and completed with nothing left to do, under a minute of work, 2 research tasks and 15 requests: looked over the records, 2 research tasks queued with 1 kept provisional and 1 unresolved, and nothing needs you; the whole report and its technical detail closed; the agenda, kept provisional 1 and unresolved 1; four candidate policies, each Not run yet, and none of them changes the model's weights; and the history with last night's window">
</picture>
<br><b>Sleep, the morning after.</b> The last report in three plain lines, the rest behind one disclosure; the agenda; the candidate policies, each "not run yet"; the history.
</td>
</tr>
</table>

Both pictures are the real console on seeded scratch instances ([how they are made](../assets/screenshots/README.md)): the night's research ran through sleep's real steps, and the research worker's results were written in for the picture.

**What runs it.** Sleep has no process of its own: a pass every 15 minutes opens, continues and closes its cycles, so a night usually starts within about 15 minutes of its window opening. If you are using your machine, quiet is on, or memory is short, it starts later, and a window that passes with no cycle is recorded as missed. `nsf start` always runs that pass, which does nothing while sleep is off. On a system installed with `deploy/install.sh`, the research timer runs it once you enable it (`sudo systemctl enable --now neuroscifi-webcortex-tick.timer`). When neither runs, the card says "Nothing on your machine starts sleep by itself yet, so no cycle will run", and `nsf sleep status` says so too.

**What has been shown, and what has not.**

- **Shown, in a recorded demonstration** ([record](../quality/evidence/sleep_demo.json), written by `scripts/sleep_demo.py` on the DGX Spark):
  - a cycle opens by itself when its window opens, and completes;
  - it survives a process killed in the middle of a step: the next pass takes it over, with no step or research task made twice;
  - it yields to a question from you at its next step, and goes on later;
  - it obeys quiet, and your pause, resume, wake and cancel;
  - an individual with sleep off stays identical, table for table, to its twin.

  Most of the demonstration ran with a simulated clock and research worker. One part ran on the real clock under `nsf start`, with web access off, so that night researched nothing. One cycle with two research tasks added about 20 KB to the file.
- **Not shown: that sleep makes your Neuro agent better.**
  - With its defaults it cannot show that, by construction: it researches what research on its own would admit anyway, by the same rules.
  - Only a candidate policy could show a gain. None is active, and each reads "not run yet".
  - In the evaluation's development sample, sleep's research had no allowance left to work with.
  - No held-out test has been made.
- **Not run:** nothing has run on macOS, and no week-long or month-long run on a live individual exists yet.

Details: [overview](../sleep/README.md) · [operations](../sleep/OPERATIONS.md) · [known limitations](../sleep/KNOWN_LIMITATIONS.md) · [architecture](../sleep/ARCHITECTURE.md) · [preregistration](../sleep/PREREGISTRATION.md) · [results](../sleep/RESULTS.md).

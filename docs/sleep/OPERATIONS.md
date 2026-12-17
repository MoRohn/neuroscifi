# Sleep: operations

How to turn
sleep on and off, set its schedule and budget, tell what runs it, read what it did, and what to do when it says no.
Everything here was read from the code (`src/neuroscifi/sleep/`, `start_cli.py`, `deploy/`); nothing here was run on
macOS. What is not built or not verified is in [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md); how it is built is in
[ARCHITECTURE.md](ARCHITECTURE.md).

Every command below takes `--db PATH` (or the `NSF_DB` variable) to name the individual's file, and `--json` to print
one JSON object instead of plain words. A command that does what was asked exits 0; one that is refused exits 2 and
prints one sentence on stderr that ends with the fixed word in parentheses, for example
`nsf sleep now: No cycle was started: quiet is on (quiet).` Section 11 lists every word.

## 1. What turning it on does

With sleep on, inside each window your Neuro agent works through the records it already holds, within a fixed budget:
it reads its own reports and measurements, runs the existing tidy-up (the governance sweep), queues as research only
what the existing admission rule admits (charged to the same daily allowance as research on its own), files what came
of it in an agenda, and writes a dated snapshot and a wake report. It calls no model and changes no setting. Nothing
it finds applies itself. With the defaults it is not expected to make your Neuro agent better at anything, and the
development run did not show that it does; see [RESULTS.md](RESULTS.md) and
[KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md) section 1.

Sleep is **on by default** when `nsf setup` creates an individual. Rerunning setup preserves existing settings.
For an older file with no setting or a bare `nsf init`, enable it with `nsf sleep config --on`.

## 2. On and off

| Do this | Command line | Console |
|---|---|---|
| Turn on | `nsf sleep config --on` | Mind › Growth › Sleep, the on/off switch |
| Turn off | `nsf sleep config --off` | the same switch |
| See the setting | `nsf sleep config` | the card |

Turning sleep off while a cycle is open cancels that cycle (section 7): the setting and the cancel are saved
together. A setting that cannot be read is treated as off, and `nsf sleep status` says so ("The sleep settings could
not be read (...), so sleep is off. Save them again: nsf sleep config --on").

A cycle needs nothing else to run its local steps. For its research steps it also needs web access on, research on
its own enabled (`nsf web autonomy`), and a running research worker; without them the research phase records
`web_off`, `autonomy_off` or `no_worker` and the cycle goes on.

## 3. Schedule and time zone

The default window is **23:00 to 06:00 every day**, in your machine's time zone. A window that crosses midnight
belongs to the day it starts.

```
nsf sleep schedule                                   # show the windows
nsf sleep schedule --daily 23:00-06:00               # the same window every day
nsf sleep schedule --day sat=01:00-08:00 --day sun=off   # one day's window, or none that day (repeatable)
nsf sleep config --zone Europe/Berlin                # the zone of the windows; --zone system for your machine's
```

- **Times** are 24-hour `HH:MM`. A window cannot start and end at the same time, and a window that crosses midnight
  must end before the next day's window starts.
- **`system`** is your machine's zone as the process that runs the pass sees it: the `TZ` variable when it is set,
  else `/etc/localtime`. A service started by systemd can see a different `TZ` from your shell; name the zone if you
  want to be sure.
- **Clock changes.** A local time that does not exist (the hour skipped in spring) moves to the next valid instant; a
  repeated hour (autumn) is taken at its first occurrence.
- **No zone.** If your machine names no zone, has no zone database, or names one the database does not hold, the
  window is read in UTC (23:00 means 23:00 UTC) and `nsf sleep status` and the card say so. `nsf sleep config --zone`
  refuses to save a zone your machine does not know.

## 4. Intensity and budget

```
nsf sleep config --intensity light|standard|deep
nsf sleep config --duration 60          # the longest cycle in minutes (1 to 1440); --duration intensity to go back
nsf sleep config --money 2.50           # dollars, only for deep (0 to 1000, whole cents; default 0)
```

| Intensity | Longest cycle | Research tasks | Requests | Bytes | Model calls | Money |
|---|---|---|---|---|---|---|
| light | 30 min | 4 | 200 | 20 MB | 0 | none |
| standard (default) | 90 min | 8 | 400 | 40 MB | 0 | none |
| deep | 240 min | 12 | 400 | 80 MB | 0 | your money cap (default none) |

- **Every cycle ends at its window's end or at its start plus its longest duration, whichever is first.** With the
  default window and intensity, a cycle that opens at 23:00 ends by 00:30.
- These caps are per cycle and **sit below** the existing ones: every research task sleep queues is also charged to
  the daily allowance and the rolling caps of research on its own (`nsf web autonomy`). If the day's allowance is
  spent, sleep queues nothing that night (`allowance_spent`).
- "Minutes of work" counts the time a pass works while the cycle is running, not the time it waits for its research
  tasks or the worker's time.
- A cycle's budget is fixed when it opens. A change applies from the next cycle.

## 5. What runs it

Sleep has no timer or service of its own. A **pass** (`advance`) is made by:

| What | When | How to tell it runs |
|---|---|---|
| `nsf start` | always schedules `nsf sleep tick` every 15 minutes while it runs (the first after 2 minutes); it says "sleep pass: nsf sleep tick ..., every 15 minutes (it does nothing while sleep is off)" | `nsf start` is running in a terminal |
| the tick timer `neuroscifi-webcortex-tick.timer` (installed deployments) | every 15 minutes; its service runs `nsf web tick`, whose first step is sleep's pass, before the check for web access | `systemctl is-enabled neuroscifi-webcortex-tick.timer` (the installer leaves it **disabled**) |
| you | `nsf sleep tick`, `nsf sleep now`, `nsf sleep wake` | |

When `nsf start` is running and research is part of your setup, it also runs the research timer pass, whose first
step is sleep's pass too. Two passes at once are safe: one works, the other returns at once.

**How to tell that nothing runs it.** `nsf sleep status` (and the card) checks whether the tick timer is enabled
(system and user units) and whether an `nsf start` process is running. If neither, it says:

> Nothing on your machine starts sleep on its own: the tick timer is not enabled and nsf start is not running. Run
> nsf start, or enable the timer: systemctl enable --now neuroscifi-webcortex-tick.timer

If the machine has no `systemctl` and its processes cannot be listed, it says it cannot tell and how to check by hand.
With nothing running passes, a window passes with no cycle and is recorded `missed` at the next pass.

The console never makes a pass on its own: its buttons record your request and apply it when no pass holds the
cycle. After **Wake** in the console the cycle stays `closing` until the next pass (or `nsf sleep tick`).

## 6. The commands

| Command | What it does | What it prints |
|---|---|---|
| `nsf sleep status` | Nothing changes | On or off; the intensity and its budget; the open window, if any, and the next one; a zone warning; cycle records dated in the future; the open cycle (state, why it waits, phase, when it ends at the latest, a request not yet applied); a line if nothing runs sleep |
| `nsf sleep now [--yes]` | Starts a cycle now, outside the window, then makes one pass | First the budget, the option "Skip the approval on these going forward: answer skip." and "Start it now? [y/N/skip]" (`--yes` skips the question; with `--json`, `--yes` is required unless you skipped this approval going forward, see [Approvals](../guide/APPROVALS.md)); then "A cycle was started." and what the pass did |
| `nsf sleep wake` | Ends the open cycle: it goes to closing and its closing steps run | What the pass did, or that the request is recorded and when it applies |
| `nsf sleep pause` | Pauses the open cycle; its research tasks stop at their next stop check | "The cycle is paused by you.", or that the request waits |
| `nsf sleep resume` | Lets a paused cycle go on (if the checks of section 11 pass) | The cycle's state, or why it waits |
| `nsf sleep cancel` | Stops the open cycle at once: its unfinished research tasks are cancelled, its open agenda items deferred; no snapshot and no wake report | The cycle's state |
| `nsf sleep tick` | One pass: start, continue or close a cycle | One line, for example "Sleep is off: nothing was done.", "No window is open now: nothing was done.", "No cycle was started: quiet is on.", "The cycle is waiting: it waits for its research tasks to finish. Steps this pass: 23." or "The cycle is completed: nothing was left to do. Steps this pass: 3." |
| `nsf sleep schedule [--daily ...] [--day ...]` | Shows or sets the windows | The windows by weekday and zone |
| `nsf sleep config [--on\|--off] [--intensity] [--zone] [--duration] [--money]` | Shows or sets the other settings | On or off; the windows; intensity, longest cycle and money cap; the cancelled cycle when it turned sleep off |
| `nsf sleep history [--limit N]` | Nothing changes | The cycles, newest first, missed windows included (default 20, at most 1000), one line each: window, trigger, state, why it closed, minutes of work, research tasks |
| `nsf sleep report [--cycle ID]` | Nothing changes | The wake report of the last cycle that closed, or of one cycle (section 6.1) |
| `nsf sleep agenda [--status S] [--limit N]` | Nothing changes | Counts by status, then items newest first (default 50): id, kind, the record it stands on, status, tries, research task, parent |

### 6.1 Reading a wake report

The first line names the cycle, who started it, when, and how it ended, for example
`Cycle slc_... (schedule), opened Tue 09 Dec 23:00: completed, nothing was left to do.` Each further line is

```
<phase>: <what> <count> (<word>); <name> <count>, ...; <references>
```

for example `consolidate: duplicate links 3; ...` or `discover: research tasks queued 0 (today's research allowance is
spent)`. The references are record ids (`knowledge:...`, `task:...`) that you can look up with the usual commands. A
phase that did not run has a line with "not run". A cancelled cycle, a missed window and an open cycle have no wake
report, and the command says which. The report also lists the candidate policies and their verdicts; at this
version every one reads "not run yet" and the report says that no candidate policy is supported yet.

`nsf sleep agenda` shows what research a cycle asked for and what came of it: `kept (provisional)`, `disputed`,
`unresolved`, `deferred to a later cycle` or `not researched`. A deferred item has no priority of its own: it goes
back to the admission rule like any other subject, and the 24-hour cooldown applies.

## 7. When each owner command applies

`pause`, `resume`, `wake` and `cancel` are requests: each is recorded with who asked and when, and applied:

- **at once**, when no pass is working on the cycle;
- otherwise **at the pass's next step boundary** (a step takes milliseconds to a few seconds), or right after the
  pass ends.

Special cases:

- A **cancel** is never replaced by a later request; wake, pause or resume while one is pending are refused
  (`cancel_pending`).
- A **pause** of a cycle that is waiting (`yielding`) waits until it works again (`pause_waits`).
- A **resume** that the checks refuse (quiet, you busy) waits until they pass.
- A request with no open cycle is refused (`no_cycle`).
- **Turning sleep off** is a cancel.
- Your Neuro agent's research tasks linked to the cycle stop at their next stop check when the cycle is paused,
  closing or over (section 11, task words). Tasks you asked for, or that no cycle queued, are never stopped by sleep.

## 8. Restart, kill, missed windows, clock changes

- **Restart or kill.** Nothing lives in memory: the cycle and every step are rows. The next pass, from any of the
  schedulers, continues from the last finished step; a step that was half done is found by its record and not done
  twice. A pass killed while holding the cycle leaves a lease that expires after 10 minutes, or at once if its
  process is gone.
- **A window ends while nothing ran.** A cycle still open after its end closes at the next pass: `interrupted` when
  nothing was seen working in the last 30 minutes before the end, otherwise `window_end` (or `duration_cap`, or
  `pause_ended` if it was paused). Its closing steps run then.
- **Missed windows.** A window that passed while sleep was on and no cycle ran is one `missed` line in the history: at
  most the last 7 after downtime, and none from before sleep was last turned on. A window in which the checks
  refused every pass (quiet all night, a voice session) is also `missed`. Nothing is caught up.
- **The clock set back** to before a cycle opened (by more than 30 minutes): the cycle closes `clock_moved`.
- **The clock set forward and back again.** Rows written while the clock was ahead keep their dates. `nsf sleep
  status` counts them and they do not hold back the next window, but when those dates come, those windows count as
  used, and they sort first in the history (KNOWN_LIMITATIONS.md section 6).
- **Mac asleep.** A Mac that sleeps through the window records `missed`. Sleep does not keep a Mac awake (decision
  D-S2).

## 9. Upgrading to schema 27, and going back

The first command that opens the individual's file with this software (any `nsf` command, `nsf start`, the first
pass) migrates it from schema 26 to 27: four empty tables, in milliseconds. Before it does, it takes **one safety
copy** of the file into `<file stem>.checkpoints/` (a file at an older version gets one copy in all; a file already at
27 gets none). Details: `docs/operations/MIGRATIONS.md`, version 27.

- **Not enough room.** If the copy cannot be saved (the folder is not writable, or the free space is less than the
  file's size plus the minimum free space), the open is refused, the file stays at 26, and **it cannot be opened by
  this software until there is room for the copy**. Free space and run the command again. The variable
  `NSF_MIGRATE_WITHOUT_CHECKPOINT=1` skips the copy; with it you have no way back except your own copy.
- **Going back to an older build.** Software of schema 26 refuses a file at 27 ("Instance schema 27 is newer than this
  software (26)"), even if sleep was never turned on. Going back means installing the older software and putting
  back a copy of the file from before the upgrade.
- **The safety copy is short-lived.** The nightly checkpoint job deletes it after its first expiry or forget, and
  once seven newer checkpoints exist; `nsf start` runs no nightly checkpoint job at all. **Before upgrading, make your
  own copy of the file** if you may want to go back (`docs/operations/MIGRATIONS.md` section 2).
- **Restore.** The `sleep` setting is carried from the live file into a restored checkpoint, so a restore does not
  turn sleep on or off.

## 10. Forgetting

A forget reaches sleep's records. When you forget a web record (for example `nsf web forget ID`), the same
transaction deletes the agenda items that stood on it or on its task (after requesting the cancel of that task if it
is unfinished), and removes its ids from step results, wake reports and snapshots, also in restored copies. A cycle
that was submitting research at that moment queues nothing more that night (`forgotten`).

The agenda keeps a 16-hex digest of each subject, salted per individual. A forget of a partner does not reach it, so
someone holding the file could confirm a guessed subject (`docs/mcs/FORGET_RULES.md`).

Each forget reads through sleep's history, which is never trimmed: on a scratch individual with 1,000 cycles this
added about 22 to 100 ms to a forget (KNOWN_LIMITATIONS.md section 4).

## 11. Troubleshooting by word

### Why a cycle did not start, or waits (`admit` and requests)

| Word | Means | What to do |
|---|---|---|
| `sleep_off` | Sleep is off | `nsf sleep config --on` |
| `no_window` | No window is open now | Wait for the window, or `nsf sleep now` |
| `window_over` | The cycle's window is over | Nothing; it closes at the next pass |
| `quiet` | Quiet is on | `nsf quiet off` when you want background work |
| `owner_task` | A task you asked for is running | Nothing; sleep waits for you |
| `owner_task_recent` | You asked for a task in the last 5 minutes | Nothing; not checked for `nsf sleep now` |
| `voice_session` | A voice session is open (updated in the last 10 minutes) | Nothing |
| `model_call` | The local model answered you in the last 2 minutes | Nothing; not checked for `nsf sleep now` |
| `audio` | Audio is playing or recording | Nothing |
| `pressure` | Your machine is short of memory | Close something, or wait |
| `writes_paused` | Writes are paused | `nsf regulation` |
| `budget_spent` | The cycle's budget is spent | Nothing; it closes |
| `admit_error` | The check could not be made | Run `nsf sleep tick` and read its line; if it stays, report it |
| `cycle_open` | A cycle is already open | `nsf sleep status` |
| `window_used` | This window already had its cycle (or its `missed` row) | Wait for the next window |
| `no_cycle` | No cycle is open | Nothing to pause, wake or cancel |
| `slice_running` | A pass is working on it | Nothing; it applies at the pass's next step |
| `cancel_pending` | The cycle is being cancelled | Nothing replaces a cancel |
| `waiting` | It waits for its research tasks to finish | Nothing; `nsf sleep wake` to end it |
| `pause_waits` | The cycle is waiting; the pause applies when it works again | Nothing |
| `request_changed` | Another request was made meanwhile, and that one applies | Nothing |

### Why a cycle closed

| Word | Means |
|---|---|
| `work_done` | Nothing was left to do (also: nothing was admitted for research) |
| `window_end` | Its window ended |
| `duration_cap` | It reached its longest duration |
| `budget_spent` | Its budget was spent |
| `wake` | You woke it |
| `step_failed` | A step failed three times; `nsf sleep report` and `--json` show which |
| `pause_ended` | It was paused when its window ended |
| `interrupted` | A pass stopped part-way and its window ended (your machine was off or asleep, or nothing ran passes) |
| `clock_moved` | The clock was set back to before it opened |
| `cancelled` | You cancelled it, or turned sleep off |
| `missed` | No cycle ran in this window |

### Why a step skipped or what it found (wake report, `--json`)

| Word | Means | What to do |
|---|---|---|
| `no_worker` | No research worker is running | `nsf start`, or start the research service |
| `unavailable` | A service could not be reached | Check `nsf services status`; the cycle went on |
| `web_off` | Web access is off | Turn web access on if you want research |
| `growth_bound` | What is stored grew past 256 MB or 250,000 rows since the last snapshot | Research waits until the next snapshot |
| `autonomy_off` | Research on its own is not enabled | `nsf web autonomy` |
| `allowance_spent` | Today's research allowance is spent | Nothing; sleep never adds to it (KNOWN_LIMITATIONS.md section 1) |
| `nothing_admitted` | The admission rule admitted nothing | Nothing |
| `cycle_budget_spent` | The cycle's budget is spent | A higher intensity |
| `cap_reached` | Today's research cap is reached | Nothing |
| `recheck_off` | Re-verification is off (the owner's `idle_recheck`) | `nsf web config --set idle_recheck=true` if you want re-checks |
| `recheck_share` | Today's re-verification share is spent | Nothing |
| `forgotten` | You forgot a record it stood on | Nothing |
| `already_queued` | The same research was already queued | Nothing |
| `refused_at_submit` | The research was refused when queued | The research task's own refusal says why |
| `held_for_reaching` | Today's remaining places are kept for subjects nothing is known about yet | Nothing; your allowance division |
| `gate_closed` | The step before it did not run | Read the step before it |
| `not_observed` | Measurement is off (`mcs_observe`) | Turn measurement on if you want calibration and retention |
| `not_recorded` | Not recorded | Nothing |
| `not_measured` | Not measured yet | Nothing |
| `not_run` | A phase did not run before the cycle closed | Read the close reason |

### Why a step failed or how it ended (`--json`, step rows)

| Word | Means |
|---|---|
| `error` | The step raised an error |
| `deadline` | A try of a local step took more than 5 s and was rolled back; it is tried again in a later pass |
| `pure_wrote` | A reading step tried to write (refused) |
| `bad_result` | The step returned something that is not allowed in a sleep record |
| `out_of_tries` | Three tries failed |
| `over_deadline` | On a `done` row: the step ran past 5 s, but its effect had already happened, so it was kept |
| `waiting` | The step waits for research tasks |

### Why a linked research task stopped

| Word | Means |
|---|---|
| `sleep_window_over` | Its cycle's window is over |
| `sleep_paused` | Its cycle is paused |
| `sleep_closing` | Its cycle is closing, or being cancelled |
| `sleep_closed` | Its cycle is closed |

A task stopped this way ends `cancelled`, keeps nothing it had read, and is not counted against its subject.

### Settings refused

`nsf sleep config` and `schedule` refuse a setting with one of: `bad_enabled`, `bad_schedule`, `bad_time`,
`empty_window`, `schedule_overlap`, `bad_timezone`, `bad_intensity`, `bad_duration`, `bad_money`, `bad_record`,
`bad_config`; the sentence before the word says what is expected. A saved setting that cannot be read later reads as
off, with one of `unreadable`, `unknown_version`, `unknown_field`, `missing_field`.

## 12. macOS

Nothing about sleep was run on macOS. The code path is the same: `nsf start` runs the sleep pass every 15 minutes,
and `nsf sleep status` looks for it with `ps -axo command`, since there is no `systemctl`. There is no tick timer on a
Mac. A Mac that sleeps through the window records `missed`; sleep does not keep it awake (decision D-S2).

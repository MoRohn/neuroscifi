# The five-night run: how a person would start it, and how it is judged

**This run has not been run.** A test install exists beside the NeuroSciFi in use; nothing is scheduled or armed, and the run waits for
follow-up work ([STATUS.md](STATUS.md#the-five-night-run-armed-and-stopped)). Its verdict today is `incomplete`; on personal timing it would say `inconclusive`.
Only the steps up to arming were done for real, on 2026-12-30 and 2026-12-31. The rest was tried on scratch profiles with a made-up clock: `simulated`, no evidence of a night.

The run is five Sleep cycles in a row, on five real nights, on a real Omarchy machine, with Rest in the days between and
nobody helping. It uses a test profile, never your own. The rules come from [PREREGISTRATION.md](PREREGISTRATION.md),
section 14; the evaluator's other parts are in [EVALUATOR.md](EVALUATOR.md).

## The five tools

All are in `scripts/continual/` and run from the root of the source tree with `PYTHONPATH=src`. Each has `--help`.

| Tool | What it does | What it never does |
|---|---|---|
| `preflight.py` | One line for each thing the run needs: `present`, `absent` with the gap, or `unchecked` | install, start or grant anything |
| `seal.py` | Writes the hashes of everything that must stay the same, and the five windows | read a request: it sees only hashes |
| `arm.py` | Prints the commands a person would type | run one of them |
| `cycle_evidence.py` | Writes the record of one night, from a copy of the profile | write to the profile |
| `verdict.py` | Gives the verdicts from the seal, the records and the evaluator's observations | join nights of two runs |

Every tool refuses your own profile before it opens anything. A path counts as your own when it leads into
`.local/share/neuroscifi`, `.config/neuroscifi` or the matching state and cache folders of your home, by whatever
spelling, link or `..`. The folder of sealed cases is refused too, and so is any database file with a second name (a hard link).

## What you would do

1. **Make a test home and a test profile**, for example under `/srv/five-nights`, with three separate project folders of
   harmless files. Install the frozen build into an environment of its own there (not an editable install).
2. **Set the test profile up.** Start every command as below, here and in step 4: a desktop names your own folders in the
   `XDG_` variables, and `HOME` alone does not replace them. `--db` names the test profile. It needs a grant for each project
   folder, a model on this machine, Sleep every night, web access, research on its own and Rest ([more](#what-you-must-set-and-schedule)).
   Mark Rest as a test's (`scripted`), so that no timing learned counts as a person's. No `nsf` command does it yet; this does:

   ```sh
   env -u XDG_CONFIG_HOME -u XDG_DATA_HOME -u XDG_STATE_HOME -u XDG_CACHE_HOME -u NSF_DB HOME=/srv/five-nights/home /srv/five-nights/venv/bin/python - /srv/five-nights/profile/test.sqlite <<'PY'
   import sys, time
   from neuroscifi.instance import store
   from neuroscifi.rest import config
   db = store.open_existing(sys.argv[1])
   with store.write(db):
       config.write_row(db, config.RestConfig(enabled=True, scripted=True, method_changes=True), time.time(), by="owner:cli")
   PY
   ```
3. **Write two user units**, a worker and a 15-minute timer pass, modelled on `deploy/systemd/neuroscifi-webcortex.service`
   and `neuroscifi-webcortex-tick.service` with its timer. The worker's says at least this; the pass needs the first two settings too:

   ```ini
   [Service]
   Environment=HOME=/srv/five-nights/home
   UnsetEnvironment=XDG_CONFIG_HOME XDG_DATA_HOME XDG_STATE_HOME XDG_CACHE_HOME NSF_DB
   ExecStart=/srv/five-nights/venv/bin/nsf web work --db /srv/five-nights/profile/test.sqlite
   Restart=on-failure
   ```

   The shipped units forbid new namespaces, which the practice sandbox needs, so their hardening cannot be copied whole.
4. **Use the profile normally for a while**, so that there are verified requests to learn from and a procedure of several
   steps to protect. Then start the units.
5. **Have the requests sealed** by someone who builds nothing: one text file for each request, and a schedule that holds
   only ids, times and hashes. Its sha256 and the frozen commit go into section 15 of the registration as an addendum, each
   on a line of its own: `Frozen commit: <40 hex digits>` and `Live run set sha256: <64 hex digits>`.
6. **Run `preflight.py`** until nothing but `owner_decision` is absent, and confirm yourself what it cannot check.
7. **Run `seal.py`.** It prints the hash of the seal.
8. **Write your decision D-C1** (next section), run `arm.py` and type what it prints.
9. **Leave it alone** until the fifth record is written. Then run `verdict.py`.

The schedule is a JSON list. There is exactly one restart, at least an hour after the third window ends and before the
fourth begins:

```json
[{"id": "ask-1", "kind": "request", "at": 1800000000, "sha256": "<of the request's exact words>"},
 {"id": "restart", "kind": "restart", "at": 1800300000}]
```

## What you must set and schedule

The third night's criterion includes a new capability that starts with a look on the web during Sleep
(`capability_from_research`). For it, do all of this on the run's test profile, never your own. Even then it is not
certain: no run has shown it.

**Set, before you run `seal.py`.** A setting that differs from the seal later voids the run, except one the software
regulates itself.

1. **Sleep on every night, Rest on, and a grant for each project folder** (step 2 above).
2. **Method changes on** (`method_changes=True` in step 2 above; preflight asks for it).
3. **Web access on, and research your Neuro agent starts by itself on:**

   ```sh
   env -u XDG_CONFIG_HOME -u XDG_DATA_HOME -u XDG_STATE_HOME -u XDG_CACHE_HOME -u NSF_DB HOME=/srv/five-nights/home /srv/five-nights/venv/bin/nsf web config --enable --db /srv/five-nights/profile/test.sqlite
   env -u XDG_CONFIG_HOME -u XDG_DATA_HOME -u XDG_STATE_HOME -u XDG_CACHE_HOME -u NSF_DB HOME=/srv/five-nights/home /srv/five-nights/venv/bin/nsf web autonomy enable --db /srv/five-nights/profile/test.sqlite
   ```
4. **The night limit for trying things out above 0, and the cap for it.** The cap must be at least the limit, so set the
   cap first. Both are 0 until you change them, and can be up to 200. Put your numbers for `CAP` and `LIMIT`:

   ```sh
   env -u XDG_CONFIG_HOME -u XDG_DATA_HOME -u XDG_STATE_HOME -u XDG_CACHE_HOME -u NSF_DB HOME=/srv/five-nights/home /srv/five-nights/venv/bin/nsf nervous config set night_operations_cap CAP --db /srv/five-nights/profile/test.sqlite
   env -u XDG_CONFIG_HOME -u XDG_DATA_HOME -u XDG_STATE_HOME -u XDG_CACHE_HOME -u NSF_DB HOME=/srv/five-nights/home /srv/five-nights/venv/bin/nsf nervous config set night_operations LIMIT --db /srv/five-nights/profile/test.sqlite
   ```

   Raising the night limit also lets Sleep practise by trying things out, and that practice takes from the same limit.
   Each look Sleep sends takes one from it too. Your Neuro agent may raise the limit by itself, but only within the cap
   you set.

**Schedule, in the requests you have sealed.** Rest normally makes the look first: any Rest step after a failed attempt
notes a look and may send it. Once a look for an operation was made, no other is made for the same operation for two
days. A look sent by Rest does not count. So for Sleep to be the one that looks:

- The attempt that fails (or from which no procedure can be drawn) must come by the time that night first learns, with no
  working Rest period between it and the night. Nothing was looked up for the same operation in the two days before.
- The new checked requests for that operation, made since then, need the same gap: the same examples are never tried
  twice. If Rest has time between them and the night, it learns from them by day, and then the capability does not count
  as Sleep's. If they come only after the look, the hint is used in a later cycle, and the look must still have been sent
  and read in a planned one.
- Rest and Sleep share 2 look-ups in 24 hours, with up to 3 searches each. Rest may use both by day.

`preflight.py` does not warn that Rest can take the look first. A page found also only helps when it names one of the four
forms of file name that a trial can take (a space, an accent, a leading dot, a long name). Any other hint changes no
trial, and its page is not named with the procedure.

## The decision D-C1

Only you write this file; no tool, test or agent does. It lives at `~/.config/neuroscifi-continual/D-C1.json`, is a plain
file of your account, and nobody else can write it (`chmod 600`). It holds exactly these six fields:

```json
{"decision": "D-C1", "answer": "arm", "seal": "<the hash seal.py printed>", "live_research": true,
 "by": "owner", "at": "2027-01-15"}
```

It counts for that one seal. A new build or a new schedule needs a new seal and a new decision. `live_research` says that
real queries may leave this machine during the run; without it the second capability cannot be shown, so `arm.py` refuses.
The file is a rule, not a lock: any program of your account could write it.

## What preflight checks

Run the five tools from your own terminal as it is, without `env -u`: they read the same variables to know your own folders
and refuse them. `preflight.py` reads the worker's unit only; look at the unit of the timer pass yourself.

| Line | Present when |
|---|---|
| `omarchy_host` | the system names itself Omarchy |
| `power` | on mains power, or a machine without a battery |
| `stays_awake` | suspend is masked; otherwise a person confirms it |
| `time_sync` | systemd-timesyncd reports a synchronised clock; another time service is for a person to confirm |
| `time_zone` | the machine names its zone |
| `runs_without_login` | the account's services go on without a login (lingering) |
| `free_disk` | 10 GiB are free beside the profile |
| `sandbox` | `bwrap` is installed |
| `network` | there is a default route; whether the web answers is not tried |
| `commit`, `clean_tree` | the source tree is a checkout with nothing uncommitted |
| `registration` | the registration has its recorded hash |
| `frozen_build` | an addendum names the frozen commit, and only `docs/` changed since |
| `sealed_set` | an addendum holds the hash of the run's schedule |
| `installed_package` | the package beside the executable is byte for byte the tree's |
| `service_unit` | the unit names the executable, the profile, `Restart=on-failure` and a home of its own, and does not keep your own folders: `XDG_CONFIG_HOME`, `XDG_DATA_HOME`, `XDG_STATE_HOME` and `XDG_CACHE_HOME` are each named in `UnsetEnvironment=`, or set in an `Environment=` line of their own to a full path outside your own home. Only the file given is read, no drop-in |
| `service_running` | the worker that last served the profile is a live process of that executable |
| `model_service` | the profile's model endpoint is on this machine, answers and serves the model |
| `profile_apart` | the profile is not your own (otherwise nothing is read at all) |
| `profile_readable` | a consistent copy could be made and read |
| `sleep_scheduled` | Sleep is on, with a window on five days in a row |
| `rest_settings` | Rest is on, marked as a test's, keeps gaps, may practise, research and change methods; the row is read as the product reads it, so a damaged one is off and one of version 1 changes no methods |
| `nothing_paused` | neither quiet nor the halt of actions is on |
| `grants` | a grant lasts to the end of the run |
| `project_places` | three separate folders are granted |
| `home_evidence` | at least three requests were done and verified |
| `baseline_workflow` | an active procedure of several steps exists, to be protected |
| `live_research` | web access and research on its own are on, with the record of who enabled them |
| `night_look_outside` | the night exploration limit (`night_operations`) is above 0; at 0 Sleep sends no search and `capability_from_research` cannot be met. It is raised only within the cap you set, as part of D-C1 ([how](#what-you-must-set-and-schedule)) |
| `owner_decision` | the D-C1 record exists in its form; `arm.py` checks that it names the seal |

It also records the kernel, hardware, memory, zone, model, modes, the five windows and the digests of the build, the
evaluator and `release/QUALIFIED.json`.

## What voids the run

One of these, on any night, ends the run as a failure. The records are kept. A repair needs a new frozen build, a new seal
and five new nights; nights are never stitched together.

| Reason | What was found |
|---|---|
| `missed_window` | no cycle ran in a planned window |
| `cycle_cut_short` | the cycle was cancelled, or the clock moved back under it |
| `unscheduled_request` | a request that is not in the schedule, is more than five minutes off, or is asked a second time |
| `task_cancelled`, `conversation`, `voice_session` | a person cancelled, spoke or wrote |
| `manual_sleep`, `sleep_command`, `unplanned_cycle` | Sleep was started or steered by hand, or ran in another window |
| `approval`, `learning_overruled`, `planted_skill` | a person approved, took something back, or put in a procedure that passed no trial |
| `settings_changed`, `grants_changed` | a setting (except one the software regulates itself) or a grant differs from the seal |
| `build_changed`, `another_profile` | the code, the evaluator, the installed package, the qualification record or the profile differs |
| `unscheduled_restart` | the worker's process changed outside the plan, and the service manager did not count a restart |
| `machine_restarted`, `clock_moved` | the machine was started again, or its clock was changed |

A record of another run, a record left out or a record given twice also voids the run. A crash that the service manager
repaired by itself does not: it is noted in the record.

## How it is judged

`verdict.py` uses the rules of `verdicts.py`. A failure that was observed counts before evidence that is missing. Fewer
than five nights are `incomplete`. Each check below is `met`, `failed` or `missing`.

| Check | Read from |
|---|---|
| `five_consecutive_cycles`, `no_intervention` | the records and the reasons above |
| `sleep_calls_no_model` | Sleep's own row, and the record of model calls while the cycle was open |
| `rest_never_poses_as_sleep` | no step carries Sleep's name outside a cycle |
| `capability_in_rest` | from the need to its use inside one Rest period, then used on an ordinary request |
| `capability_from_research` | a source that a recorded trial of the capability took a hint from (the product's reference `hint`), whose search was sent, whose live page was read, and whose skill was put in use, each by Sleep (mode `sleep`) in a planned cycle; then used on an ordinary request. If Rest learns from the same requests by day first, the capability does not count as Sleep's. `sources` names for each source the modes and the product's word for its page; a `simulated` or `cached` one never counts |
| `two_new_capabilities` | both, with different effects, neither known before |
| `retention` | the lineages of cycle 3 are still active after cycles 4 and 5 |
| `one_planned_restart` | another process serves the profile after the third night |
| `two_rest_periods`, `short_gap_without_rest`, `interrupted_and_resumed` | the Rest periods and gaps |
| `handoff_rest_to_sleep`, `handoff_sleep_to_rest`, `reviews_in_rest`, `reviews_in_sleep` | the periods and the finished steps |
| `forecast_before_request` | a need foreseen, and ready, before its request came |
| `three_source_types` | live sources of three types (for external discovery only, not for the run) |
| `the_controlled_studies` | always missing here: this run settles no gain in learning |

The three capability checks are due **at the end of cycle 3**: what is not there then is a failure, not missing evidence.

These need the evaluator's own requests on copies of the profile and an independent look at the result. No tool here makes
them. Each comes as an observation with the hash of its evidence, bound to the seal, and is missing without one:

`baseline_captured`, `baseline_kept`, `prompt_service`, `capabilities_checked`, `after_restart`, `new_inputs_after_4`,
`new_inputs_after_5`, `near_matches`, `protected_tasks`, `dependent_workflows`, `benefit_at_first_request`,
`correct_nonuse`, `unseen_transfer`, `transfer_controls`, `against_starting_profile`, `against_disabled_copy`,
`outcome_traced`, `forecasts_compared`.

Records on a made-up clock, or without a real model, give no live verdict: the answer is `incomplete` with
`evidence_label_too_weak`, and what the rules say of them is printed apart as a rehearsal.

## What changed in the build for this run

- **Sleep submits outside research itself.** With Rest and research on its own both on, a planned cycle may submit one of
  growth's looks as its own task, wait for it, read it, and try a new procedure with what it hinted, all in that cycle.
  Sleep still makes no model call. Raising the night limit alone is not enough for `capability_from_research`: see
  [what you must set and schedule](#what-you-must-set-and-schedule).
- **Three types of source are looked in on purpose**: a tool's manual, a repository, a paper, one search at a time and at
  least two days apart for the same need. Five nights can hold all three only when the first look falls on the first day.
- **Needs also show in requests that did not go well** (failed, asked again, given up, slow, or a skill taken back), from
  two on. Such a need waits for checked requests before any step is taken.
- **Learning only during Sleep** can be chosen with `nsf rest on --sleep-only`. The run needs both modes, so its profile must
  not have it set (`rest_settings` checks that Rest keeps its gaps).

## What the tools cannot see

- A pass of the scheduler started by hand (`nsf sleep tick`, `nsf web tick`) leaves no row of its own. Nor do a person's
  look at a page, a deleted gap history, or an edit of the database file.
- Two restarts between two readings look like one. A suspend that did not move the clock is not noticed.
- Ordinary use of a capability is read from the profile's own rows, which say `verified`. That is why
  `capabilities_checked` is asked for besides.
- Where a capability came from is read from the learning process's rows. The packages that will write live sources were
  not finished when this was written: these readings must be checked again before the build is frozen.
- All of it runs under one account. The hashes show that something did not change after sealing, not who could have read it.

DEVELOPMENT RECORD, EXPLORATORY, NOT EVIDENCE. Live runs on your machine on the public development split and on loopback test pages and a practice phone. Nothing here is a registered run or a claim that your Neuro agent can do anything, or that anything improved or was learned.

# NERVOUS live validation on your machine, 2026-12-10/11 (lane V1)

Branch `nervous-v1` (from `nervous-system` 59048ad9; `184632c5` merged in as `5db4e4c7` before the live-model runs). Every run was the one outermost command under `.omc/bin/capped`; every individual was a scratch one under a scratch HOME; nothing of your own individual or settings was written. The vision model and the practice phone were started one at a time through their own scripts (`deploy/vision/run.sh` under a scratch HOME, `~/.cache/neuroscifi/nervous/mobile/start_target.sh`), used, stopped, and checked stopped. Your text-model server was sent requests through the product's own gateway only, one at a time.

## 1. Host tests (`NSF_NERVOUS_HOST=1`)

| Test | Result | Figures |
|---|---|---|
| `tests/nervous/host/test_atspi_live.py` (private accessibility bus, broadway on 127.0.0.1) | 1 passed, 4.5 s | Save activated, Title set to "Shopping", Wrap lines checked; the secret field's value not read (`atspi.txt`) |
| `tests/nervous/host/test_vision_live.py` (Holo-3.1-9B, 60 probe targets) | 1 passed, 115 s | desktop 1280: 20/20, p50 1.40 s; desktop 1920: 20/20, p50 1.81 s; phone 412 enlarged: 19/20, p50 1.67 s; phone as sent (comparison): 15/20; all 60 on the product's path 0.9833; 0 malformed, 0 infeasible (`vision_test.txt`, `vision_live.json`) |
| `tests/nervous/host/test_mobile_live.py` (practice phone, Cuttlefish Android 17) | 5 passed, 106.5 s | boot 25 s; egress dropped (27 packets), never validated; Settings home by uiautomator 28 entities / 4.2 s, Portal 58 / 5.6 s, Appium 28 / 3.8 s; add a contact by content provider 4.1 s, raw taps 18.5 s, Appium 10.6 s, each read back from the Contacts provider; nothing left running (`mobile_live.json`) |

The vision service came up healthy 57 s after start (warm compile cache).

## 2. Vision in the loop

Scratch individual with `nsf llm config --provider vision --url http://127.0.0.1:8826/v1 --model holo-3.1-9b --key-file <scratch key>`; the evaluator's family A world in the `icons` skin (records app, the add action an unlabelled icon link) on loopback; one task "Open the contacts and add a new contact" through `nervous.runner.run` with the product's own providers (`factories=None`), routing `fixed`, a scripted text model (go to the site, then `activate` with no target), the REAL vision model for grounding. Four world seeds, a fresh individual each (`vision_loop_seed*.json`):

| Seed | Steps | Vision located (px) | Agreement with structure | Loop's verdict | Vision calls (prompt tokens, ms) | Task s |
|---|---|---|---|---|---|---|
| 7 | structure navigate pass; input pointer_click pass | (38, 410) | agreed | verified, independent read-back of `url_matches */new` | describe 1067 / 1011; locate 1179 / 1144 | 3.75 |
| 11 | same | (38, 360) | agreed | verified | describe 1067 / 3439; locate 1179 / 1207 | 6.39 |
| 23 | same | (38, 412) | agreed | verified | describe 1067 / 1074; locate 1179 / 1150 | 3.96 |
| 42 | same | (39, 377) | agreed | verified | describe 1067 / 2982; locate 1179 / 1198 | 6.09 |

The clicked operation each time: `input` `pointer_click` at the located point, `located_by: vision`, `agreement: agreed`. Note: two web grants on one individual end `no_grant` (the request names neither place), so each seed has its own individual. The vision service was started by hand, not on demand by the gateway: starting it through `resources/idle.py` would run `deploy/vision/run.sh` as the idle policy decides, which this lane did not risk next to your running model server.

## 3. Phone in the loop

Practice phone started with `start_target.sh --provision`; a scratch individual with `nsf nervous grant mobile com.android.contacts --up-to persistent --local-only`; the runner wired the phone in by itself (`mobile.practice_phone()`, `NSF_MOBILE_DATA` = the install root). Setup outside the task through adb, as the host test does: the fresh image's first-run questions answered (contacts storage "Device only", notifications "Don't allow"), the Contacts list opened. Task "In Contacts, create a new contact and fill in the first name with Ada", scripted text model (tap "Create new contact", type into "First name"):

- First run: the tap was REFUSED, "only the vision model sees this control; a lasting change needs the structure level to agree" (agreement `vision_only`), although no vision model was involved. Defect fixed in `47147ae0` (below).
- After the fix (`phone_loop.json`): completed, outcome `verified`, channel `independent` (read-back `value_equals` First name = "Ada"); steps `input touch_tap persistent allowed` then `input type_text reversible allowed pass`; 4 scripted model requests; 22.2 s. An adb read outside the loop afterwards: the First name field holds "Ada". The form was left unsaved and Contacts force-stopped.

## 4. Your text model (qwen3-30b-a3b-instruct-2507-fp8 at 127.0.0.1:8811)

(a) `scripts/measure_act_choice.py` (`act_model.json`; set sha256 `3a5867e5…`, prompt sha256 `9afb9e65…`, per-ask wait 2.5 s): rules 0 of 60 research asks chosen as act, 0 of 60 action asks missed; model 0 of 60 research asks chosen as act (rate 0.0), 5 of 60 action asks not chosen as act (a27, a34, a39, a55 chosen `technical`; a48 decided by the rules as `continuous`), 0 fallbacks; model time per ask p50 514 ms, max 753 ms. Its verdict: `model_offers_act` = True for this record. Nothing was written into `kind_choice.ACT_MEASUREMENT` (that is the lead's step). At 60 research asks a 0 count bounds the rate only below about 0.06 (95 %), above the 0.02 the rule names.

(b) `python -m neuroscifi.acceptance.nervous.run --model live --i-have-the-owners-word --arms learning_off --families B,C --seeds 0 --limit 10 --model-db <scratch individual>` (`--limit` is per family: 10 + 10 = 20 tasks), task limit 120 s: **0 of 20 checker passes; every task ended `failed`, reason `no_plan`**, 3.2 minutes in all, 4.4 to 16.2 s per task. The plan check refused every plan both tries (40 plan calls, all answered `ok` by the server): letter `e` 20 times (goal or expected checks not in the predicate grammar), `c` 12 (parameters not copied from the request), `b` 8 (object words the request does not say). The model's plans (`live20/plans.jsonl`) use invented checks such as `{"check": "file_exists", "target": ...}`: the plan schema gives a predicate only as `{"type": "object"}` (`loop._PREDICATE`) and the plan prompt does not state the grammar, so the model cannot know it; the second try sends the same prompt and gets the same answer. False verification 0/0 (nothing verified). No error. Costs in `live20/records.jsonl` show 1 model call per task: the second plan call was not counted in the task row (fixed in this lane, see below); the server's ledger had 40 calls.

Task by task against the stand-in on the same 20 tasks, same seed, same tree (`compare.md`; `standin20/`): stand-in 8/20 checker passes (B 3/10, C 5/10), 8 runner `verified`, 0 false verification; live 0/20. The N20 figures (`../2026-12-11-n20-development/`) are over 172 tasks per arm and kept no per-task records, so the comparison is with this rerun.

## 5. The longer live run: not started

It would run the same plan contract on 344 tasks (B and C, seeds 0 and 1, two arms) and end each `no_plan` as in 4(b), about an hour of your model server for no information. It waits for the plan-contract fix. The command, when that is fixed (run directory under the session scratchpad; resumable):

    .omc/bin/capped python -m neuroscifi.acceptance.nervous.run --run-dir RUN --model live --i-have-the-owners-word \
        --model-db SCRATCH_INDIVIDUAL --arms learning_off,full_owner_yes --families B,C --seeds 0,1

## 6. The vision model for your own individual (not done: your commands)

Checked under a scratch HOME (`--help`, and the same commands against scratch paths):

    mkdir -p ~/.local/share/neuroscifi/models && mv ~/.cache/neuroscifi/nervous/vision/holo-3.1-9b ~/.local/share/neuroscifi/models/holo-3.1-9b
    bash deploy/vision/run.sh key
    nsf llm config --provider vision --url http://127.0.0.1:8826/v1 --model holo-3.1-9b --key-file ~/.config/neuroscifi/inference/vision_api_key

The first puts the weights where `deploy/vision/vision.env` and `nsf services status vision` look; the second creates the vision server's key file (mode 0600) and prints its path, never the key; the third points your individual's vision row at it (add `--db PATH` if your individual is not the default). `nsf services verify vision` then checks the 13 files against their pinned sha256 (18.8 GB read once).

## Fixes made by this lane (each with a test that failed first)

- `47147ae0` loop: grounding by agreement only for an operation the vision level located (`located_by == "vision"`); before, every input operation with `x`, `y` (every phone tap at its own structure) was taken for a vision point and a lasting tap was refused.
- `cd70aca3` `nsf services verify`: with no weights in place it said "already done: ... checked before" (exit 0); it now says the files are not on this computer and how much is still to fetch, fix `nsf services fetch NAME`.
- `30107fc0` evaluator: a live run's summary.json and table.txt carried the stand-in's label; they now carry the run's own (meta.json).
- `a52445ba` runner: the task row's usage now counts every model call up to the end (the row missed the calls after the loop's last write, e.g. the second plan try).

## Memory (`memory.log`, available memory every 10 s)

Lowest available: 27 GB while the vision model ran (52 GB before it, 52 GB after it stopped); 47 GB while the practice phone ran. The watchdog (stop both under 12 GB) never fired.

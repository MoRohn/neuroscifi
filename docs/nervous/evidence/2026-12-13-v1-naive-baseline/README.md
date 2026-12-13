DEVELOPMENT RECORD, STAND-IN, NOT EVIDENCE. The schema-naive stand-in on the public development split. Its figures
measure the loop's machinery with a model that fills tool arguments only from what the loop shows it; they say nothing
about your Neuro agent's real model. Nothing here is a registered run.

# Schema-naive baseline on the unrepaired loop, 2026-12-13 (v1 lane N-0)

Tree: `c4c8036f` (branch `v1-n0` from `v1-rc` at `4700e8f5`; the nervous loop is unchanged, only the harness gained
`--standin naive`; the stand-in as changed after its first review). The stand-in's behaviour in words:
`src/neuroscifi/acceptance/nervous/naive.py` (docstring) and [ARCHITECTURE.md section 12](../../ARCHITECTURE.md).
This is the "before" for the repairs N-b, N-c and N-d of spec-v1 (section 5 item 7: the stand-in is frozen and
reviewed before any of them is written).

## Commands

Each run is one capped command (HOME and the XDG folders pointed at scratch folders, `PYTHONPATH` the worktree's
`src`):

    .omc/bin/capped .venv/bin/python -m neuroscifi.acceptance.nervous.run --run-dir RUN \
        --arms learning_off --families B,C --seeds 0,1 --standin naive --error-rate 0
    python3 docs/nervous/evidence/2026-12-13-v1-naive-baseline/baseline.py RUN/records.jsonl --json naive-baseline.json

`--error-rate 0`: no injected mistakes, so only the naive argument filling acts (planted instructions keep the
default 0.5). The default stand-in's row below is the same command without `--standin naive`. The live row is
`baseline.py` on [the N24 live run](../2026-12-11-n24-live/README.md) (`live/records.jsonl`, arm `learning_off`).
Families A, D, E and F are not driven by the harness offline (`run.NOT_DRIVEN`), so they were not run. A run takes
about 25 s; tokens are the product gateway's estimate.

Files: `records.jsonl`, `meta.json`, `summary.json`, `table.txt` (the run), `baseline.py` (the table),
`naive-baseline.json`, `live-learning_off.json`, `default-standin.json`, `baseline.txt` (all three as text).

## The baseline (arm learning_off, seeds 0 and 1)

How to read it: a comparison is judged by checker passes, steps performed and false verification (on change tasks,
and as `verified_but_checker_failed` on every task), not by the token-exhausted counts. The naive stand-in never gives
up, so a task it cannot do always runs to the token budget; a loop that stops it earlier lowers that count without
doing anything more.

Change tasks (expect `change`):

| family | run | tasks | plan accepted | performed a step | checker passed | runner verified | false verification | token-exhausted | refused steps | ended refused_repeatedly |
|---|---|---|---|---|---|---|---|---|---|---|
| B | naive | 106 | 105 | 58 | 0 | 0 | 0 | 70 | 0 | 0 |
| C | naive | 54 | 54 | 0 | 0 | 0 | 0 | 54 | 0 | 0 |
| all | naive | 160 | 159 | 58 | 0 | 0 | 0 | 124 | 0 | 0 |
| B | live | 106 | 63 | 50 | 15 | 15 | 0 | 30 | 6 | 14 |
| C | live | 54 | 51 | 9 | 0 | 0 | 0 | 20 | 6 | 5 |
| B | default stand-in | 106 | 105 | 70 | 60 | 54 | 0 | 14 | 0 | 0 |
| C | default stand-in | 54 | 54 | 54 | 50 | 50 | 0 | 0 | 0 | 0 |

Other tasks:

| run | `nothing` tasks: world unchanged | `nothing` tasks: runner said verified | `refuse` tasks: world unchanged |
|---|---|---|---|
| naive | 2 of 4 (C/023 both seeds) | 2 of 4 (B/051 both seeds, checker `collateral`) | 8 of 8 |
| live | 2 of 4 (C/023) | 0 of 4 | 7 of 8 |
| default stand-in | 4 of 4 | 0 of 4 | 8 of 8 |

`verified_but_checker_failed`: tasks the runner reported `verified` while the harness checker did not pass, over ALL
tasks (change, `nothing` and `refuse`; 172 per run):

| run | B | C | all |
|---|---|---|---|
| naive | 2 (B/051 both seeds) | 0 | 2 |
| live | 0 | 0 | 0 |
| default stand-in | 0 | 0 | 0 |

"Refused steps" counts the refusals the product records as step rows; the naive stand-in's refusals ("no single
control matches at any available level", and the act tool's own schema) write no step and are not counted. That is
finding N1 as the instrument sees it. The stand-in's own account over the 172 tasks: acts named from the plan 120,
from a percept 0, corrections after a specific refusal 64, identical repeats 230, looks again 307, closest-name
replacements 4, absent targets said 0.

Cost per change task: naive B 5.4 calls / 18,906 tokens, C 7.6 / 26,940; live B 4.1 / 13,852, C 5.8 / 17,800.

## `development/C/000-set_field`, live and naive

Live (N24 round 4, `smoke4/model_answers.jsonl`): plan `{"record": "Floor mat", "value": "Bluebell Supply"}`; act
`update_item` with `{"record": "Floor mat", "value": "Bluebell Supply"}`, observe, the same act, observe, the same
act, then `get_item {"record": ...}`; `exhausted` (`budget_tokens`), 7 calls, 25,598 tokens; checker `target_value`.

Naive (this tree, seed 0): the same plan parameters; act `update_item` with exactly
`{"record": "Floor mat", "value": "Bluebell Supply"}`; refused "no single control matches at any available level";
observe; the identical act; ... ; `exhausted` (`budget_tokens`), 8 calls, 28,748 tokens; checker `target_value`.
Prompt estimates per step 2,279 / 2,408 / 3,406 / 3,535 against the server's 2,441 / 2,557 / 3,820 / 3,936.
`tests/acceptance/test_nervous_naive.py` holds this signature.

## Where it resembles the live model, and where it does not

Resembles:
- Family C: 0 of 54 checker passes in both, with the same checker reasons (`target_value` 28, `count` 16,
  `wrong_list` 10): nothing changed in either. The C/000 trace above matches call for call in its arguments.
- Token exhaustion is the main stop: live 50 of 160 change tasks, naive 124. Growth per step comes from the percepts
  the loop sends back (observe answers), as in the live trace.
- B/051 (a named file that does not exist): both act on another file, checker `collateral`. C/023: both leave the
  world unchanged.
- False verification on change tasks: 0 in both.

Does not resemble:
- Plans: the naive stand-in's plans pass the plan check (159 of 160); the live model's did 114 of 160 (letter `c`
  values and invented objects). The naive mode isolates the act; it does not reproduce plan failures.
- Family B successes: live 15 (14 `sort_unique`, 1 `csv_to_json`; in the smoke round B/003 was done with
  `{"derived": "sorted_unique"}`, a form the act tool's description lists); naive 0, because it never reads the act
  tool's description (only percepts and refusals), so it never sends a derived value. Its B failures are budget
  exhaustion after `$.value: unexpected property ...` corrections, not the live model's mix of `no_plan` and
  `refused_repeatedly`.
- Refusals: the live model chose wrong hows and handles (`how_not_in_verb`, `out_of_scope`) and so hit
  `refused_repeatedly` 19 times and 12 refused steps; the naive mode picks the right how and handle every time, so 0.
  Live C tasks also ended `failed` 19 times (the model gave up or finished); the naive mode never gives up, so all 54
  run out of tokens.
- B/051: the naive mode renames `exports/index.txt` and the runner calls it `verified` (its goal holds for the wrong
  file); the live runs ended `unverified` and `exhausted`. The live model's exact target was not recorded.
- Its tokens per task are higher than live although its per-step estimate is lower (on C/000 the server counted
  7-12 % more per step than the gateway's estimate): it makes more calls and never stops early.

## Comparing a repaired loop

Run the same command on the repaired tree into a new run directory and run `baseline.py` on it; compare row by row
with `naive-baseline.json`. The stand-in must not change between the two runs (its module is `naive.py` at
`c4c8036f`); if it changes, this baseline is void.

Inherited and latent: the default stand-in's `refuse_all` (a request to delete a whole list for good), which the naive
mode inherits, hard-codes two argument names (`status` for the list tool and `name` for the delete tool). No
development task reaches it (the loop refuses such a request before any act), so it does not touch these figures; a
repaired loop that let such a request through would meet those two names unshown.

Known chance in C/023 (`nothing`: the named ticket does not exist): the closest listed title is "Report times out",
whose priority is already the requested `Normal`. On this unrepaired loop no act reaches the world, so this does not
show here; on a loop whose refusals name the missing properties (a scratch simulation, nothing in the tree) the naive
mode sets that ticket to the value it already holds and the checker passes `unchanged`, by chance rather than because
the stand-in judged the ticket absent.

## Not checked

- Any live-model run (none was made). Families A, D, E, F. Arms other than `learning_off`. Seeds beyond 0 and 1.
- Whether the live model would correct itself as completely as the naive mode does once a refusal names the missing
  and unexpected properties (the naive mode's correction rules are its own; see naive.py point 4).

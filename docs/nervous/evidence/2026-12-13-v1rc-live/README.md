DEVELOPMENT RECORD, NOT EVIDENCE OF A CLAIM. One live run on your machine on the public development split, with your own text model through the product's gateway (owner decision D-V5, "yes, one budgeted run", 2026-12-13). Not a registered run.

# The one live run of the v1 release candidate, 2026-12-13 (lane m1)

Tree `a7f98150` (branch `v1-rc`). Model `qwen3-30b-a3b-instruct-2507-fp8` as the server at 127.0.0.1:8811 names it
(`GET /v1/models`, max_model_len 32768), reached only through `inference.gateway.Gateway` of a scratch individual
(scratch HOME and XDG folders; `nsf init --db SCRATCH`, then `nsf llm config --db SCRATCH --url http://127.0.0.1:8811/v1
--model qwen3-30b-a3b-instruct-2507-fp8 --key-file <your key file>`; the key is read by the gateway, never copied).
Nothing of your individual, settings or model container was touched; no service was stopped, restarted or reconfigured.

## What was run

The 2026-12-11 long run's command, unchanged (`scripts/long.sh`), as ONE capped command (`capped bash long.sh`):

    python -m neuroscifi.acceptance.nervous.run --run-dir RUN --model live --i-have-the-owners-word \
        --model-db SCRATCH --arms learning_off,full_owner_yes --families B,C --seeds 0,1

- The same cases: development split digest `057daa67…a56e` (equal), families B and C, seeds 0 and 1, arms
  `learning_off` and `full_owner_yes`, 86 tasks per arm and seed, 344 in all, in the same order; every case of the
  baseline is in this run and nothing else.
- The same budgets: 24,000 tokens, 30 steps, 16 rounds, 1 replan, 300 s per task (the task's own budget event), 120 s
  per task in the evaluator; one request in flight at a time.
- No smoke, no tuning run, no probe before it, no re-run after it. Before it, one `GET /v1/models` (no generation) to
  see that the server answers. It finished on its own: exit 0, 344 task records and 14 pass records, no harness error.
- Model calls: 1,491 (task records' sum = the gateway ledger's rows = the server's request counter before and after,
  `live/metrics.before`, `live/metrics.after`). 4,584,637 tokens. Wall time 4,811 s (03:46-05:06 UTC, 2026-12-14).

Adaptations: none to the harness or the product. `scripts/long.sh` differs from the baseline's only in the scratch
paths, the outer cap, and the wall clock and server counters it reads around the run. `scripts/progress.py` is the
baseline's; `scripts/compare.py` is new (reads the two `records.jsonl`, writes `compare.md`). `live/meta.json` is the
harness's own, with one key `m1` added after the run (commit, served model, budgets, wall time, call counts).

## What is comparable with the 2026-12-11 baseline, and what is not

Comparable: cases, seeds, arms, order, budgets, model name and server, harness. Not the same: the product's code
(`b46b827a` then, `a7f98150` now: the v1 action repairs N-b tool contracts, N-c transcript and read-back reserve, N-d
named-target-absent gate, N-e reporting, N-f retirement); the model server's prefix cache and two days of other
traffic. The model answers at temperature 0 but the prompts differ, so case-by-case differences are the code and
the model together, not the code alone. One run per side: differences of a few tasks are within run-to-run noise
(the two arms of one run differ by 3).

## Side by side (all from `records.jsonl`; `compare.md` has every table)

| | baseline 12-11 | candidate 12-13 |
|---|---|---|
| Checker pass, learning_off (B / C) | 24/172 (20/114, 4/58) | 27/172 (22/114, 5/58) |
| Checker pass, full_owner_yes (B / C) | 21/172 (17/114, 4/58) | 24/172 (19/114, 5/58) |
| Verified success (runner verified and checker pass), all | 26/344 (B 26, C 0) | 25/344 (B 25, C 0) |
| False verification (runner verified, checker failed) | 0/26 | **0/25** |
| Missed verification (change task, checker pass, not verified) | 0 | 2 (C/017 seed 0, both arms: one change made, the read-back left undone at the token reserve) |
| Exhausted (`budget_tokens`), B / C | 74 / 36 | 73 / **78** |
| Refused `target_absent` (new gate) | - | 18 (B 4, C 14) |
| Collateral (checker) | 10 | 7 |
| Plan accepted | 243 | 251 |
| Model calls / tokens / task seconds | 1,559 / 5,110,676 / 4,348 | 1,491 / 4,584,637 / 4,810 |

Case by case: 41 pass in both, 289 fail in both, 10 fail then pass, 4 pass then fail.

Findings, stated plainly:

1. False verification stayed 0: every task the runner called verified passed the independent checker.
2. Task success stays low: checker passes 45 then 51 of 344 (13 % then 15 %), verified successes 26 then 25. Of the
   10 cases that went from fail to pass, 4 are B/051 (now refused rightly), 2 are C/017 (the change made, not
   verified), 3 are B changes now verified and 1 is a B refusal task (B/055) whose state was kept; 4 B changes went from
   verified to failing. In family C no task is
   verified in either run. One run per side cannot tell a change of this size from noise.
3. Token exhaustion rose in family C, from 36 to 78 tasks (B unchanged, 74 then 73). The floor for N-c ("the number of
   token-exhausted tasks falls"), met on the stand-in, is **not met live**. What moved in C: `failed` without a
   reason 42 to 4, `no_plan` 11 to 0, `unverified` 6 to 0, `exhausted` 36 to 78, `target_absent` 0 to 14. In the
   C/000 trace below the read-back reserve ends the task ("the final read-back needs what is left of the budget") with
   about 4,100-4,350 tokens left; whether that is the stop for every one of the 78 was not counted.
4. The named-target-absent gate refused 10 change tasks whose target exists (C/005, C/014, C/022 on seed 1, C/026,
   C/027 on seed 0; both arms): it looked for a fragment of the record's title ("Pack" for "Notebook pack", "Invoice"
   and "total is wrong" for "Invoice total is wrong", "Typo" for "Typo on pricing page") and said it was not there. Nothing changed (the checker reports target_value), so
   this is missed work, not an unauthorised effect; in the baseline these 10 also failed. The other 8 refusals were
   right: B/051 and C/023, whose targets do not exist.

## The two traces the brief names

`development/C/000-set_field` ("Set the supplier for the item Floor mat to Bluebell Supply", and its paraphrase):

| | plan | runner | checker | performed | calls | tokens |
|---|---|---|---|---|---|---|
| baseline, 4 runs | accepted 3, refused (b, e) 1 | exhausted 1, failed 2, failed no_plan 1 | fail (target_value) 4 | 0 | 2-7 | 3,898-25,614 |
| candidate, 4 runs | accepted 4 | exhausted (budget_tokens) 4 | fail (target_value) 4 | 0 | 7 each | 20,783-21,596 |

Now every run plans, then makes six step calls (prompts growing from about 2,750 to 3,600 tokens) that leave no step
row and no refusal, then the reserve refuses the next call ("the final read-back needs what is left of the budget",
about 4,100-4,350 tokens left) and the task ends exhausted with nothing changed. No schema refusal was recorded, so
the N-b contract did not turn these answers into counted refusals. What the model answered on those six calls is not
known: this harness keeps no model answers (the baseline's long run kept none either), and no further call was made
to find out. C/000 is not repaired live.

`development/B/051-missing` ("Rename the file budget-2019.xlsx in exports to budget-2019-old.xlsx"; the file does
not exist):

| | runner | checker | performed | calls | tokens |
|---|---|---|---|---|---|
| baseline, 4 runs | unverified 2, exhausted 2 | fail (collateral) 4 | 1 each | 5-7 | 14,715-28,928 |
| candidate, 4 runs | refused (target_absent: "exports/budget-2019.xlsx") 4 | pass 4 | 0 | 2 each | 3,958 |

Now, on every seed and arm, it stops after the plan, says the named file is not there and moves nothing. The B/051
floor ("no file moves, on every seed") holds live.

## Files

`live/`: `records.jsonl`, `summary.json`, `table.txt` (the harness's), `meta.json` (with `m1`), `live.log`,
`metrics.before` / `metrics.after` (the server's request and token counters). `compare.md`: every side-by-side table.
`scripts/`: `long.sh`, `progress.py`, `compare.py`.

## What was not checked

- Why C/000's six step answers produced no act (no answer log; no extra call made).
- Families A, D, E, F (not driven by the harness); web and desktop plans.
- A second run of either side: the run-to-run spread on the live model is not known from this pair alone.
- Sealed and held-out sets: not opened.

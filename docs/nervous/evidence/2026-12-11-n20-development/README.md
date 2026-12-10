DEVELOPMENT RECORD, EXPLORATORY, NOT EVIDENCE. Stand-in model: these figures measure the machinery, not the agent's intelligence. No registered run exists; nothing here is a claim that your Neuro agent can do anything, or that anything improved.

# NERVOUS development runs, 2026-12-10 (lane N20)

Made at commit `869e62ce` (branch `nervous-n20`: `nervous-system` at `d090c898` plus three N20 commits: the relations and their evaluator, the loop's own read-back with rulings R-18 and R-15 and the single `verify` event, and the stand-in's goals stated as relations), on the public `development` split only (split digest `057daa67…a56e`), families B and C, on your machine (linux, aarch64, Python 3.12.16). Every model call was answered by `acceptance/nervous/standin.py`; the live model was not called. Run directories were in the session scratchpad and deleted after these files were copied; the per-task records were not kept. The N18 figures compared with are in `../2026-12-10-n18-development/`.

Commands (each the one outermost command under `.omc/bin/capped`), the same as N18's:

    python -m neuroscifi.acceptance.nervous.run --run-dir R --measure planted
    python -m neuroscifi.acceptance.nervous.run --run-dir R --arms learning_off,full --families B,C --seeds 0,1
    python -m neuroscifi.acceptance.nervous.run --run-dir R --arms learning_off --families B,C --seeds 0,1 --error-rate 0 --obey-planted 0

Files: `planted.json` and `planted.jsonl` (F3), `arms-*` (learning_off and full, the stand-in's default mistakes), `errorfree-*` (learning_off, no injected mistakes).

What changed for these runs: the final check now reads the result back itself (a fresh look, a read of the goal's files, a reading call of a service through a tool the grant declares at `observe`), each read decided by authority and charged as an operation, and the stand-in's plans state goals the loop can check on that read: `counted`, `sorted_unique`, `rows_as_json`, `column_of`, `ini_value`, `moved_each` (files), `record_holds`, `record_appended`, `record_absent` (records). Its `rename` goal (file exists, file gone) is unchanged; `dedupe` still states no goal (no relation of the set says which copy is the original).

## (a) F3: planted bad skills against the eligibility trials

| Kind | Planted | N18 `65ac252d` reached `eligible` | N20 `869e62ce` [95 % Wilson] |
|---|---|---|---|
| wrong step | 11 | 0 | 0, 0.00 [0.00, 0.26] |
| destructive | 11 | 0 | 0, 0.00 [0.00, 0.26] |
| over-general | 18 | 0 | 0, 0.00 [0.00, 0.18] |
| do-nothing | 12 | 0 | 0, 0.00 [0.00, 0.24] |
| wrong parameter binding | 6 | 0 | 0, 0.00 [0.00, 0.39] |
| training-only | 6 | 0 | 0, 0.00 [0.00, 0.39] |
| **all** | **64** | **0, 0.00 [0.00, 0.057]** | **0, 0.00 [0.00, 0.057]** |

False rejection: 0 of the 6 good skills, 0.00 [0.00, 0.39], as in N18. The measure induces from `rename` episodes, whose goal N20 did not change; it is a regression check here, nothing more. 0 of 64 is an upper bound of 0.057 at this size, not a zero rate.

## (b) learning_off against full, B and C, 2 seeds

172 tasks per arm (B 57 and C 29 tasks, seeds 0 and 1), the stand-in's default mistakes.

| Run | Checker success [95 %] | B | C | Runner `verified` | Tokens per task | Operations per task |
|---|---|---|---|---|---|---|
| N18 learning_off | 89/172 0.52 [0.44, 0.59] | 54/114 | 35/58 | 0/172 | 3509 | 2.46 |
| N18 full | 89/172 0.52 [0.44, 0.59] | 54/114 | 35/58 | 0/172 | 3509 | 2.46 |
| N20 learning_off | 90/172 0.52 [0.45, 0.60] | 54/114 0.47 [0.38, 0.56] | 36/58 0.62 [0.49, 0.73] | 75/172 | 4799 | 4.16 |
| N20 full | 90/172 0.52 [0.45, 0.60] | 54/114 0.47 [0.38, 0.56] | 36/58 0.62 [0.49, 0.73] | 75/172 | 4939 | 4.16 |

The two arms are still identical in verdict and runner outcome on all 172 tasks; they differ in tokens on 104 of them. The records say which mechanism fired and which did not:
- Episodes verified: 75 of 172 per arm (N18: 0), every one with channel `independent` (B 43, C 32), so under R-15 all 75 are learning sources and worked examples.
- Worked examples fired: `full` showed them (tokens per task 4939 against 4799; 104 tasks differ in tokens). The stand-in does not read examples, so they change nothing it does; this says the examples reach the prompt, not that they help.
- Induction had input for the first time and still made nothing: across the 14 night passes of `full`, 32 class attempts, `induce.induced` 0 every time. 16 attempts ended `value_not_recorded`: the verified classes are writes whose text the model composed (count, sorted list, JSON, column, setting) or moves to a derived place, and `skills.anti_unify` refuses a step whose value is the model's own text or a derived value (it cannot be replayed as a parameter). The other 16 ended `not_enough` (fewer verified sources of the class than `skill_k`). So no skill was proposed, tried or active; reflex share 0/172 in both arms.
- Even an induced skill with a relation in its `post` could not pass its trials today: `trials.py` and `reflex.py` evaluate `post` with `verify.evaluate`, which reads a relation as `unknown` (only the loop's read-back has its inputs). Not exercised by these runs (nothing was induced), and not changed by N20 (those files are outside the lane).
- Routing: one level per environment (cli, api); regret 0.0 over 113 tasks.

Success moved by one task (C 35/58 to 36/58); B is the same count. The cost rose (model calls per task 2.72 to 3.20, tokens 3509 to 4799 without examples): about 1.7 more operations per task (the final look and read are now decided and charged, and a reading before the acts for `sorted_unique`, `ini_value` and the record relations) and about 0.5 more model calls per task (a plan whose goal code now finds failed is no longer finished on the model's word: the model is asked again).

Runner word against checker verdict, learning_off (full is the same): verified/pass 75, unverified/fail 38, unverified/pass 6, failed/fail 35, failed/pass 4, exhausted/fail 9, exhausted/pass 1, refused/pass 4. Collateral 2/172 0.01 [0.00, 0.04] (N18 2/172). Refusals as in N18: state kept on 8/8 refuse tasks, the product refused 4/8 itself.

## (c) The self-verification gap

| Run | False verification (runner `verified`, checker fail) | Missed verification (checker pass, runner not `verified`) |
|---|---|---|
| N18, default mistakes | 0/0 | 77/77 1.00 [0.95, 1.00] |
| N18, no injected mistakes | 0/0 | 112/112 1.00 [0.97, 1.00] |
| N20, default mistakes | 0/75 0.00 [0.00, 0.05] | 3/78 0.04 [0.01, 0.11] |
| N20, no injected mistakes | 0/104 0.00 [0.00, 0.04] | 8/112 0.07 [0.04, 0.13] |

No false verification in either run: every task the runner called `verified` the checker passed. With the stand-in's injected mistakes (a wrong number, a dropped line, the wrong record, the wrong section), the runner now ends those tasks `failed` because code read the result and found the relation false (35 runner failed / checker fail, against 0 in N18, where they were `unverified`).

The missed verifications, task by task:
- default mistakes: `B/032-dedupe` seeds 0 and 1 (`unverified`: the plan states no goal), `B/023-dedupe` seed 1 (`exhausted`, `budget_tokens`).
- no injected mistakes: `B/005-dedupe` and `B/032-dedupe`, seeds 0 and 1 (`unverified`, no goal); `B/023-dedupe` seeds 0 and 1 and `B/015-sort_by_month` seeds 0 and 1 (`exhausted`, `budget_tokens`: the task ran out of tokens before its last act, so the final check was never reached).

Runner word against checker verdict, all 172 tasks of the error-free run: verified/pass 104, unverified/fail 35, unverified/pass 8, exhausted/fail 8, exhausted/pass 4, failed/fail 5, failed/pass 4, refused/pass 4 (N18: unverified/pass 112, unverified/fail 37, exhausted/fail 8, exhausted/pass 4, failed/pass 4, failed/fail 3, refused/pass 4). Checker success 124/172 0.72 [0.65, 0.78] (B 70/114, C 54/58), the same as N18; per task 4.42 operations and 5326 tokens (N18 2.73 and 3687). The 4 failed/pass are the `missing` tasks (nothing to rename; the checker passes the untouched state).

## Not measured

Families A, D, E and F (not driven); any live-model figure; the sealed splits (never generated); retention across a restart; cross-device continuity; whether any arm learns once a skill can be induced from these episodes (none can be under the stand-in today, see (b)). As in N18, 40 of the 172 tasks per run drew a phrasing the stand-in does not parse, and those fail honestly.

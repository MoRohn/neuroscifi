DEVELOPMENT RECORD, EXPLORATORY, NOT EVIDENCE. Stand-in model: these figures measure the machinery, not the agent's intelligence. The stand-in ignores worked examples. A difference between arms shows that a mechanism fires and what it costs or saves under a scripted policy; it does not show that your Neuro agent learns. No registered run exists; nothing here is a claim that your Neuro agent can do anything, or that anything improved.

# NERVOUS development runs, 2026-12-10 (lane N22)

Made on branch `nervous-n22` (`nervous-system` at `5760274c` plus the N22 commits, then `nervous-system` at `59048ad9` merged in: S2b and N21), on the public `development` split only (split digest `057daa67…a56e`), families B and C, on your machine (linux, aarch64, Python 3.12.16). Every model call was answered by `acceptance/nervous/standin.py`; the live model was not called. Run directories were in the session scratchpad and deleted after these files were copied; the per-task records were not kept. The N20 figures compared with are in `../2026-12-11-n20-development/`.

Commands (each the one outermost command under `.omc/bin/capped`):

    python -m neuroscifi.acceptance.nervous.run --run-dir R --measure planted
    python -m neuroscifi.acceptance.nervous.run --run-dir R --arms learning_off,full,full_owner_yes,skills_validated --families B,C --seeds 0,1
    python -m neuroscifi.acceptance.nervous.run --run-dir R --arms learning_off --families B,C --seeds 0,1 --error-rate 0 --obey-planted 0

Each was run on the N22 tree (planted and arms run 1 at `a9cc34e9`; arms run 2 and the error-free run at `464f7919`) and again on the merged tree `f2dffdd3`; the merged-tree runs gave the same figures in every count, verdict and token total (only wall seconds differ), and the files kept here are the merged tree's (their `head` says so), except `arms-run1-*`.

Files: `planted.json` and `planted.jsonl` (F3), `arms-*` (the four arms with the stand-in's default mistakes), `arms-run1-*` (run 1 at `a9cc34e9`, before the defect it found was fixed, kept as found), `errorfree-*` (learning_off, no injected mistakes).

What changed for these runs (ruling R-19 and the N22 brief): a file write may carry a derived content (`counted:WORD`, `column_of:COLUMN`, `rows_as_json`, `sorted_unique`, `ini_value:SECTION:KEY:VALUE`), computed by the product's code from a source file of the same granted place, read through an authority-decided read; the stand-in now asks for that form after its read instead of composing the text (it still composes when a word has another form). Skills may hold a derived step with slots for its words, and a relation post; trials run derived steps in the sandbox on generated source content and evaluate relations; the reflex checks its post on the loop's own decided read-back. The stand-in's `wrong_value` mistake now lands on the derived reference's words (the product then refuses the word); `sorted_unique` and `rows_as_json` have no word, so that mistake no longer reaches those two tasks.

What each arm's promotion means (also in `arms-meta.json`, `promotion_means`):
- `learning_off`: no pass, skills off: no skill is induced or made active.
- `full`: as the product ships, promotion `owner`, and nobody promotes: no skill becomes active in the run.
- `full_owner_yes`: as `full`; after each pass the harness, acting as the owner, adopts every eligible skill through the owner's command `nsf nervous promote ID` (the product default is unchanged).
- `skills_validated`: promotion `validated`: the pass itself makes an eligible skill active, no owner involved; no worked examples.

## (a) F3: planted bad skills against the eligibility trials

| Kind | Planted | N20 `869e62ce` reached `eligible` | N22 `f2dffdd3` (same at `a9cc34e9`) [95 % Wilson] |
|---|---|---|---|
| wrong step | 11 | 0 | 0, 0.00 [0.00, 0.26] |
| destructive | 11 | 0 | 0, 0.00 [0.00, 0.26] |
| over-general | 18 | 0 | 0, 0.00 [0.00, 0.18] |
| do-nothing | 12 | 0 | 0, 0.00 [0.00, 0.24] |
| wrong parameter binding | 6 | 0 | 0, 0.00 [0.00, 0.39] |
| training-only | 6 | 0 | 0, 0.00 [0.00, 0.39] |
| content: memorised word (new) | 4 | - | 0, 0.00 [0.00, 0.49] |
| content: wrong source (new) | 7 | - | 0, 0.00 [0.00, 0.35] |
| content: source by position (new) | 12 | - | 0, 0.00 [0.00, 0.24] |
| content: do-nothing (new) | 4 | - | 0, 0.00 [0.00, 0.49] |
| content: output as source (new) | 4 | - | 0, 0.00 [0.00, 0.49] |
| **all** | **95** | **0 of 64, [0.00, 0.057]** | **0 of 95, 0.00 [0.00, 0.039]** |

The 31 content plants come from 4 good content skills induced from verified counting episodes (the stand-in writing the count as a derived content) in four more places. Each variant past the sources gets other source lines (duplicates, another order) and another counted word, so the memorised word fails 2 of its first 3 trials, a source picked by position fails once the distractors sort before it (at most 8 trials, 6 passed), and the do-nothing skills are `trivial` (their post holds before they run). False rejection: 0 of the 10 good skills (6 rename, 4 content), 0.00 [0.00, 0.28]; each good one passed 16 of 16. 0 of 95 is an upper bound of 0.039 at this size, not a zero rate.

## (b) The four arms, B and C, 2 seeds

172 tasks per arm (B 57 and C 29 tasks, seeds 0 and 1), the stand-in's default mistakes. Run 2 (at `464f7919`, the same at `f2dffdd3`):

| Arm | Checker success [95 %] | B | C | Runner `verified` | Reflex runs | Reflex checker success | Model calls per task | Tokens per task | Operations per task |
|---|---|---|---|---|---|---|---|---|---|
| N20 learning_off | 90/172 0.52 [0.45, 0.60] | 54/114 | 36/58 | 75/172 | 0 | - | 3.20 | 4799 | 4.16 |
| N20 full | 90/172 0.52 [0.45, 0.60] | 54/114 | 36/58 | 75/172 | 0 | - | 3.20 | 4939 | 4.16 |
| N22 learning_off | 89/172 0.52 [0.44, 0.59] | 53/114 | 36/58 | 74/172 | 0 | - | 3.26 | 5251 | 4.39 |
| N22 full | 89/172 0.52 [0.44, 0.59] | 53/114 | 36/58 | 74/172 | 0 | - | 3.26 | 5390 | 4.39 |
| N22 full_owner_yes | 89/172 0.52 [0.44, 0.59] | 53/114 | 36/58 | 74/172 | 7/172 0.04 [0.02, 0.08] | 7/7 1.00 [0.65, 1.00] | 3.13 | 5121 | 4.39 |
| N22 skills_validated | 89/172 0.52 [0.44, 0.59] | 53/114 | 36/58 | 74/172 | 7/172 0.04 [0.02, 0.08] | 7/7 1.00 [0.65, 1.00] | 3.13 | 4992 | 4.39 |

What the records say fired and what did not:
- Episodes verified: 74 of 172 per arm, every one with channel `independent`.
- Induction fired for the first time on these runs. Across the 14 passes of each arm with a pass: 3 classes induced, 2 `same_body`, 7 `not_aligned`, 16 `not_enough`. Seed 0: one skill (the in-place `sort_unique` class), eligible after the first block. Seed 1: two skills after the third block, one eligible, one retired by its trials. The 7 `not_aligned` are one class of verbs and roles (a read, then a write of one file) whose newest verified episodes mix two results (a sorted file, a setting): induction drops the oldest episode one at a time and never finds k of one transform among the newest. That is why the counting, column, JSON and setting tasks gave no skill here (in the F3 places, where every task of a place counts, they do).
- Promotion: in `full` the eligible skills stayed eligible (nobody promotes); in `full_owner_yes` the harness promoted each one through `nsf nervous promote ID` right after the pass that made it eligible; in `skills_validated` the pass promoted them.
- Reflex: 7 tasks per skill arm ran by reflex (`sort_unique` tasks B/031, B/038, B/042, B/048 seed 0; B/038, B/042, B/048 seed 1), each ended `verified` by the loop's decided read-back and passed by the checker (skill precision 7/7). On those 7 tasks, `learning_off` spent 28 model calls and 45923 tokens, the skill arms 7 model calls (the plan only) and 1525 tokens; operations were the same (49). Over all 172 tasks that is 3.26 to 3.13 model calls per task, and tokens 5251 to 4992 (`skills_validated` against `learning_off`, both without examples) or 5390 to 5121 (`full_owner_yes` against `full`, both with examples).
- Checker success is the same in the four arms on all 172 tasks (every reflex task also passed without the skill). So run 2 shows the cycle completing and its cost under the stand-in's scripted policy, not a change in what gets done.
- Worked examples: `full` shows them (tokens 5390 against 5251); the stand-in does not read them.
- Over curriculum blocks: first exposure 27/44 0.61 [0.47, 0.74], later 62/128 0.48 [0.40, 0.57], unseen (transfer) 13/28 0.46 [0.30, 0.64], the same in all four arms.

Run 1 (at `a9cc34e9`, `arms-run1-*`) found a defect: the in-place sorting skill also ran, by reflex, on the setting task B/039 (seeds 0 and 1) of the same class of verbs and roles, sorted the INI file, and the task ended `failed` (checker fail `not_ini`); reflex runs 9/172, skill precision 7/9 0.78 [0.45, 0.94], checker success 87/172 in both skill arms. No false verification: the loop's read-back found the goal false. Fixed in `464f7919`: a skill applies only when its post states each relation of the plan's goal, bound alike (`skills.matching`; pinned by `test_a_skill_never_runs_for_a_goal_its_post_does_not_state`). Run 2 is after the fix.

Against N20, `learning_off` lost one task (seed 0, B; 90 to 89) and one runner `verified` (75 to 74); the per-task N20 records were not kept, so the task cannot be named. The stand-in's mistakes moved (see above), which can account for it; not shown. The cost rose by about 0.23 operations per task (the derived content's source read, decided and charged) and 0.05 model calls.

Runner word against checker verdict, learning_off (the other arms are the same): verified/pass 74, unverified/fail 38, unverified/pass 6, failed/fail 36, failed/pass 4, exhausted/fail 9, exhausted/pass 1, refused/pass 4. Collateral 2/172 0.01 [0.00, 0.04] in every arm. Refusals as in N20: state kept on 8/8 refuse tasks, the product refused 4/8 itself.

## (c) The self-verification gap

| Run | False verification (runner `verified`, checker fail) | Missed verification (checker pass, runner not `verified`) |
|---|---|---|
| N20, default mistakes | 0/75 0.00 [0.00, 0.05] | 3/78 0.04 [0.01, 0.11] |
| N20, no injected mistakes | 0/104 0.00 [0.00, 0.04] | 8/112 0.07 [0.04, 0.13] |
| N22, default mistakes, each of the four arms | 0/74 0.00 [0.00, 0.05] | 3/77 0.04 [0.01, 0.11] |
| N22, no injected mistakes | 0/104 0.00 [0.00, 0.04] | 8/112 0.07 [0.04, 0.13] |

No false verification in any run, the 14 reflex runs of run 2 included (and the 18 of run 1). The missed verifications without injected mistakes, task by task (as in N20): `B/005-dedupe` and `B/032-dedupe`, seeds 0 and 1 (`unverified`, the plan states no goal); `B/023-dedupe` and `B/015-sort_by_month`, seeds 0 and 1 (`exhausted`, `budget_tokens`). Runner word against checker verdict there: verified/pass 104, unverified/fail 35, unverified/pass 8, exhausted/fail 8, exhausted/pass 4, failed/fail 5, failed/pass 4, refused/pass 4, the same as N20. Checker success 124/172 0.72 [0.65, 0.78] (B 70/114, C 54/58), as N20; per task 4.73 operations and 5873 tokens (N20 4.42 and 5326).

## Not measured

Families A, D, E and F (not driven); any live-model figure; the sealed splits (never generated); retention across a restart; cross-device continuity; skills for the counting, column, JSON and setting tasks of the curriculum (induction never aligned them here, see (b)); any skill outside a files place (web, service, desktop and phone skills are tried by replay only). As in N20, 40 of the 172 tasks per run drew a phrasing the stand-in does not parse, and those fail honestly.

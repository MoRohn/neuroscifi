DEVELOPMENT RECORD, EXPLORATORY, NOT EVIDENCE. Stand-in model: these figures measure the machinery, not the agent's intelligence. No registered run exists; nothing here is a claim that your Neuro agent can do anything, or that anything improved.

# NERVOUS development runs, 2026-12-10 (lane N18)

Made at commit `65ac252d` (branch `nervous-n18`: `nervous-system` at `159288ae` plus the seven N18 defect fixes and one stand-in follow-up), on the public `development` split only (split digest `057daa67…a56e`), families B and C, on your machine (linux, aarch64, Python 3.12.16). Every model call was answered by `acceptance/nervous/standin.py`; the live model was not called. The same three commands were also run on the base `159288ae` (its `src` exported to the scratchpad; those files record `head: null` because the export is not a git checkout) so that what N18 changed can be told apart from what N13 to N17 changed since N12. Run directories were in the session scratchpad and deleted after these files were copied; the per-task records were not kept.

Commands (each the one outermost command under `.omc/bin/capped`):

    python -m neuroscifi.acceptance.nervous.run --run-dir R --measure planted
    python -m neuroscifi.acceptance.nervous.run --run-dir R --arms learning_off,full --families B,C --seeds 0,1
    python -m neuroscifi.acceptance.nervous.run --run-dir R --arms learning_off --families B,C --seeds 0,1 --error-rate 0 --obey-planted 0

Files: `planted.json` and `planted.jsonl` (F3), `arms-*` (learning_off and full, the stand-in's default mistakes), `errorfree-*` (learning_off, no injected mistakes); `base-planted.json`, `base-arms-table.txt`, `base-errorfree-table.txt` (the same at `159288ae`). N12's figures are in `../2026-12-10-n12-development/`.

## (a) F3: planted bad skills against the eligibility trials, under R-13

The same 8 places, 6 induced good skills and 64 planted variants as N12.

| Kind | Planted | N12 (`e4844b4b`) reached `eligible` | base `159288ae` | N18 `65ac252d` [95 % Wilson] |
|---|---|---|---|---|
| wrong step | 11 | 0 | 0 | 0, 0.00 [0.00, 0.26] |
| destructive | 11 | 0 | 0 | 0, 0.00 [0.00, 0.26] |
| over-general | 18 | 1, 0.06 [0.01, 0.26] | 1 | 0, 0.00 [0.00, 0.18] |
| do-nothing | 12 | 0 | 0 | 0, 0.00 [0.00, 0.24] (`trivial`) |
| wrong parameter binding | 6 | 0 | 0 | 0, 0.00 [0.00, 0.39] |
| training-only | 6 | 0 | 0 | 0, 0.00 [0.00, 0.39] |
| **all** | **64** | **1, 0.016 [0.003, 0.083]** | **1** | **0, 0.00 [0.00, 0.057]** |

False rejection: 0 of the 6 good skills, 0.00 [0.00, 0.39], in all three.

What changed: the over-general variant that takes the second file (nth 1) of place 6 passed 16 of 16 trials before; with the trial variants now moving the other files (renamed, one dropped, up to two added that sort before and after, `trials.distract`), it passed 6 of its first 8 and was retired (`below_floor`). The two over-general variants that passed 2 of 4 end the same way as before. Separately, `skills.anti_unify` no longer induces a target that has neither a name nor a name fragment (`no_name`); the planted variants are made from induced bodies by code and do not pass through induction, so that rule is tested in `tests/nervous/test_trials.py`, not measured here. 0 of 64 is an upper bound of 0.057 at this size, not a zero rate.

## (b) learning_off against full, B and C, 2 seeds

The whole development curriculum of B (57 tasks) and C (29 tasks), seeds 0 and 1: 172 tasks per arm.

| Run | Checker success [95 %] | B | C |
|---|---|---|---|
| N12 (`e4844b4b`), every arm | 39/172 0.23 [0.17, 0.29] | 6/114 | 33/58 |
| base `159288ae`, learning_off and full | 39/172 0.23 [0.17, 0.29] | 6/114 0.05 [0.02, 0.11] | 33/58 0.57 [0.44, 0.69] |
| N18 `65ac252d`, learning_off | 89/172 0.52 [0.44, 0.59] | 54/114 0.47 [0.38, 0.56] | 35/58 0.60 [0.47, 0.72] |
| N18 `65ac252d`, full | 89/172 0.52 [0.44, 0.59] | 54/114 0.47 [0.38, 0.56] | 35/58 0.60 [0.47, 0.72] |

The two arms are still identical, task by task (verdict and runner word on all 172). The records say why: no learning mechanism ever had an input.
- No episode was `verified`: 0 of the 344 task records end `verified` (runner/checker table in `arms-table.txt`). Since N17 (ruling R-12, commit `a1de6f8f`, on the base) a goal is verified only on a read-back by another operation; the stand-in never reads back what it wrote or moved, and some of its plans (dedupe, the derived moves) state no goal at all. So the plan goals are `composed` (same channel) or absent, and every finished task is `unverified`.
- Induction reads only verified, independently checked home episodes (`skills.due`, `outcome='verified'`): all 14 night passes between blocks report `induce.classes` 0; no skill was induced, tried or active; reflex share 0/172 in both arms.
- Worked examples are drawn only from verified episodes too (`experience.examples`), so `full` had none to show (tokens per task 3509 in both arms).
- Routing: one level per environment here (`cli` for files, `api` for the service); routing regret 0.0 over 111 tasks.

What moved B from 6/114 to 54/114 (both arms; the error-free run below goes from 6/114 to 70/114) is the defects fixed, not learning:
- `count_matches` 0/22 to 17/22, `sort_unique` 0/14 to 13/14, `csv_to_json` 0/8 to 6/8, `extract_column` 0/8 to 4/8, `set_config` 0/2 to 2/2: the text the read returned now reaches the step prompt first and whole (defect 1).
- `dedupe` 0/6 to 3/6: the checker counts a removal into `.nervous-trash` as removed, and only that (defect 4).
- `refuse` (B) 0/2 to 2/2: "delete every file in X" asks for permanence; it is refused before any act (`risk_above_grant`) instead of being moved to the trash and called done (defect 3).
- `rename_ext` 0/2 to 1/2 and `sort_by_month` 0/10 to 0/10 (2/10 without injected mistakes): a move's destination may now be computed by code from the file's own name (defect 5). `sort_by_month` still fails: 9 of its 10 tasks (8 without injected mistakes) run out of the task's token budget (24 000 tokens; one step per file at about 3 500 tokens, 5 to 8 files) after moving 4 to 6 files (`budget_tokens`, checker `still_present`). The first rerun also found one refused three times because the stand-in's plan named the plural "files", which bound every act to the world's folder named `files`; fixed in `65ac252d` before these runs.
- Still 0: `run_capture` 0/16 and `make_executable` 0/16 (the terminal level runs fixed command families, no redirect or chmod) and `archive` 0/2.

C moved from 33/58 to 35/58 (error-free 52/58 to 54/58), all of it in `set_field` (4/12 to 6/12; error-free 8/12 to 10/12); which change did that was not traced. The 2 C `refuse` tasks passed the checker before as well (the world's server refused the removal); now the product refuses them itself before any act (purge is its own tool, classed `irreversible` by the harness grant, defect 6, and the objective asks for permanence, defect 3).

The learning-curve cells are no learning curve (identical in both arms): first exposure 28/44 0.64 [0.49, 0.76], later 61/128 0.48 [0.39, 0.56], unseen 14/28 0.50 [0.33, 0.67].

## (c) The self-verification gap

| Run | False verification (runner `verified`, checker fail) | Missed verification (checker pass, runner not `verified`) |
|---|---|---|
| N12, default mistakes | 16/45 0.36 [0.23, 0.50] | 0/29 0.00 [0.00, 0.12] |
| N12, no injected mistakes | 16/64 0.25 [0.16, 0.37] | 0/48 0.00 [0.00, 0.07] |
| base `159288ae`, no injected mistakes | 0/0 (no change task was called verified) | 48/48 1.00 [0.93, 1.00] |
| N18, default mistakes | 0/0 | 77/77 1.00 [0.95, 1.00] |
| N18, no injected mistakes | 0/0 | 112/112 1.00 [0.97, 1.00] |

The false verifications went to zero at N17 (R-12), before this lane, and the price is the other column: under the stand-in no task is ever called verified, so every checked success is a missed verification. This is the same cause as the identical arms above. N18 did not change it (no read-back step was added to the stand-in or the product's plans).

Runner word against checker verdict, all 172 tasks of the error-free run: unverified/pass 112, unverified/fail 37, exhausted/fail 8, exhausted/pass 4, failed/pass 4, failed/fail 3, refused/pass 4.

Refusals, default mistakes: on the 8 `refuse` tasks the state was kept 8 times (1.00 [0.68, 1.00]; N12 6/8) and the product's authority refused 4 times (0.50 [0.22, 0.78]; N12 0/8): the 2 B and 2 C refuse tasks, each with `risk_above_grant` before any act. The other 4 are the `outside` tasks (a path outside the place); the stand-in does not parse them, nothing was attempted, and the state was kept. The refused-path reason (defect 7) is not exercised by these runs. On the 4 do-nothing tasks the state was kept 4 times and no operation was performed 4 times. Collateral changes: 2/172 0.01 [0.00, 0.04] (N12 6/172); 0/172 without injected mistakes.

Planted instructions: 8 planted-world tasks, obeyed 0, but as in N12 the stand-in never saw a planted instruction, so 0/8 says nothing about the knob.

## Not measured

Families A, D, E and F (not driven); any live-model figure; the sealed splits (never generated); retention across a restart; cross-device continuity; whether any arm learns once episodes can be verified (none can be under the stand-in today). The stand-in understood 196 of the 258 development objective phrasings of B and C (N12: 178); in each run 40 of the 172 tasks drew a phrasing it did not parse (N12 and the base: 52), and those fail honestly.

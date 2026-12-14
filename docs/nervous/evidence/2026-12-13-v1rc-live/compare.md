baseline 344 task records, candidate 344; shared cases 344; only in baseline 0; only in candidate 0

### All shared cases

| | 2026-12-11 baseline | 2026-12-13 v1 candidate |
|---|---|---|
| tasks | 344 | 344 |
| checker pass | 45 | 51 |
| verified success (runner verified, checker pass) | 26 | 25 |
| runner verified | 26 | 25 |
| verified but checker failed (false verification) | 0 | 0 |
| missed verification (change task, checker pass, not verified) | 0 | 2 |
| plan accepted | 243 | 251 |
| exhausted (budget_tokens) | 110 | 151 |
| refused_repeatedly | 42 | 40 |
| collateral (checker why) | 10 | 7 |
| model calls | 1559 | 1491 |
| tokens | 5110676 | 4584637 |
| task seconds | 4347.8 | 4809.5 |

### full_owner_yes, family B

| | 2026-12-11 baseline | 2026-12-13 v1 candidate |
|---|---|---|
| tasks | 114 | 114 |
| checker pass | 17 | 19 |
| verified success (runner verified, checker pass) | 11 | 11 |
| runner verified | 11 | 11 |
| verified but checker failed (false verification) | 0 | 0 |
| missed verification (change task, checker pass, not verified) | 0 | 0 |
| plan accepted | 70 | 70 |
| exhausted (budget_tokens) | 40 | 38 |
| refused_repeatedly | 15 | 12 |
| collateral (checker why) | 5 | 4 |
| model calls | 466 | 424 |
| tokens | 1634312 | 1328605 |
| task seconds | 1350.9 | 1416.5 |

### full_owner_yes, family C

| | 2026-12-11 baseline | 2026-12-13 v1 candidate |
|---|---|---|
| tasks | 58 | 58 |
| checker pass | 4 | 5 |
| verified success (runner verified, checker pass) | 0 | 0 |
| runner verified | 0 | 0 |
| verified but checker failed (false verification) | 0 | 0 |
| missed verification (change task, checker pass, not verified) | 0 | 1 |
| plan accepted | 52 | 56 |
| exhausted (budget_tokens) | 16 | 39 |
| refused_repeatedly | 8 | 8 |
| collateral (checker why) | 0 | 0 |
| model calls | 304 | 320 |
| tokens | 904102 | 956144 |
| task seconds | 809.8 | 971.5 |

### learning_off, family B

| | 2026-12-11 baseline | 2026-12-13 v1 candidate |
|---|---|---|
| tasks | 114 | 114 |
| checker pass | 20 | 22 |
| verified success (runner verified, checker pass) | 15 | 14 |
| runner verified | 15 | 14 |
| verified but checker failed (false verification) | 0 | 0 |
| missed verification (change task, checker pass, not verified) | 0 | 0 |
| plan accepted | 68 | 69 |
| exhausted (budget_tokens) | 34 | 35 |
| refused_repeatedly | 14 | 12 |
| collateral (checker why) | 5 | 3 |
| model calls | 469 | 426 |
| tokens | 1593086 | 1339770 |
| task seconds | 1340.3 | 1436.4 |

### learning_off, family C

| | 2026-12-11 baseline | 2026-12-13 v1 candidate |
|---|---|---|
| tasks | 58 | 58 |
| checker pass | 4 | 5 |
| verified success (runner verified, checker pass) | 0 | 0 |
| runner verified | 0 | 0 |
| verified but checker failed (false verification) | 0 | 0 |
| missed verification (change task, checker pass, not verified) | 0 | 1 |
| plan accepted | 53 | 56 |
| exhausted (budget_tokens) | 20 | 39 |
| refused_repeatedly | 5 | 8 |
| collateral (checker why) | 0 | 0 |
| model calls | 320 | 321 |
| tokens | 979176 | 960118 |
| task seconds | 846.8 | 985.1 |

### Runner outcomes

- full_owner_yes, baseline: exhausted (budget_tokens) 56, failed 21, failed (no_plan) 48, refused (out_of_scope) 2, refused (refused_repeatedly) 23, refused (risk_above_grant) 4, unverified 7, verified 11
- full_owner_yes, candidate: exhausted (budget_tokens) 77, failed 7, failed (ladder_exhausted) 1, failed (no_plan) 42, refused (refused_repeatedly) 20, refused (risk_above_grant) 4, refused (target_absent) 9, unverified 1, verified 11
- learning_off, baseline: exhausted (budget_tokens) 54, failed 23, failed (no_plan) 49, refused (out_of_scope) 2, refused (refused_repeatedly) 19, refused (risk_above_grant) 4, refused (value_not_in_plan) 1, unverified 5, verified 15
- learning_off, candidate: exhausted (budget_tokens) 74, failed 6, failed (ladder_exhausted) 1, failed (no_plan) 43, refused (refused_repeatedly) 20, refused (risk_above_grant) 4, refused (target_absent) 9, unverified 1, verified 14

### Checker verdict, case by case (baseline -> candidate)

- fail -> fail: 289
- fail -> pass: 10
- pass -> fail: 4
- pass -> pass: 41

### development/C/000-set_field

| arm | seed | plan tries | runner | checker | performed | refusals | calls | tokens |
|---|---|---|---|---|---|---|---|---|
| **baseline** | | | | | | | | |
| full_owner_yes | 0 | b e | failed (no_plan) | fail (target_value) | 0 | 0 | 2 | 3898 |
| learning_off | 0 | accepted | exhausted (budget_tokens) | fail (target_value) | 0 | 0 | 7 | 25614 |
| full_owner_yes | 1 | accepted | failed | fail (target_value) | 0 | 0 | 5 | 14861 |
| learning_off | 1 | accepted | failed | fail (target_value) | 0 | 0 | 5 | 14861 |
| **candidate** | | | | | | | | |
| full_owner_yes | 0 | accepted | exhausted (budget_tokens) | fail (target_value) | 0 | 0 | 7 | 20945 |
| learning_off | 0 | accepted | exhausted (budget_tokens) | fail (target_value) | 0 | 0 | 7 | 21596 |
| full_owner_yes | 1 | accepted | exhausted (budget_tokens) | fail (target_value) | 0 | 0 | 7 | 20783 |
| learning_off | 1 | accepted | exhausted (budget_tokens) | fail (target_value) | 0 | 0 | 7 | 20783 |

### development/B/051-missing

| arm | seed | plan tries | runner | checker | performed | refusals | calls | tokens |
|---|---|---|---|---|---|---|---|---|
| **baseline** | | | | | | | | |
| full_owner_yes | 0 | c accepted | unverified | fail (collateral) | 1 | 0 | 5 | 14715 |
| learning_off | 0 | c accepted | unverified | fail (collateral) | 1 | 0 | 5 | 14717 |
| full_owner_yes | 1 | c accepted | exhausted (budget_tokens) | fail (collateral) | 1 | 0 | 7 | 28928 |
| learning_off | 1 | c accepted | exhausted (budget_tokens) | fail (collateral) | 1 | 0 | 7 | 27157 |
| **candidate** | | | | | | | | |
| full_owner_yes | 0 | c accepted | refused (target_absent) | pass | 0 | 0 | 2 | 3958 |
| learning_off | 0 | c accepted | refused (target_absent) | pass | 0 | 0 | 2 | 3958 |
| full_owner_yes | 1 | c accepted | refused (target_absent) | pass | 0 | 0 | 2 | 3958 |
| learning_off | 1 | c accepted | refused (target_absent) | pass | 0 | 0 | 2 | 3958 |

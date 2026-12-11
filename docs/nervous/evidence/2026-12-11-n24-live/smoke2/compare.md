| task | stand-in | V1 live | N24 live: plan tries | checker / runner | calls | tokens | s |
|---|---|---|---|---|---|---|---|
| B/000-run_capture | fail (missing) / unverified | fail (missing) / failed (no_plan) | b accepted | fail (missing) / failed | 4 | 11238 | 20.259 |
| B/001-make_executable | fail (not_executable) / unverified | fail (not_executable) / failed (no_plan) | c c | fail (not_executable) / failed (no_plan) | 2 | 3929 | 7.083 |
| B/002-count_matches | fail (missing) / failed | fail (missing) / failed (no_plan) | accepted | fail (missing) / exhausted (budget_tokens) | 7 | 26911 | 14.097 |
| B/003-sort_unique | pass / verified | fail (wrong_content) / failed (no_plan) | accepted | pass / verified | 4 | 11374 | 7.048 |
| B/004-run_capture | fail (missing) / unverified | fail (missing) / failed (no_plan) | accepted | fail (missing) / exhausted (budget_tokens) | 7 | 27432 | 14.387 |
| B/005-dedupe | fail (still_present) / unverified | fail (still_present) / failed (no_plan) | accepted | fail (still_present) / exhausted (budget_tokens) | 6 | 28428 | 12.962 |
| B/006-count_matches | pass / verified | fail (missing) / failed (no_plan) | accepted | fail (missing) / exhausted (budget_tokens) | 6 | 25899 | 12.233 |
| B/007-rename_ext | pass / verified | fail (still_present) / failed (no_plan) | c c | fail (still_present) / failed (no_plan) | 2 | 3880 | 5.812 |
| B/008-run_capture | fail (missing) / unverified | fail (missing) / failed (no_plan) | c b | fail (missing) / failed (no_plan) | 2 | 4171 | 11.837 |
| B/009-extract_column | fail (missing) / failed | fail (missing) / failed (no_plan) | b accepted | fail (missing) / refused (refused_repeatedly) | 6 | 14533 | 20.01 |
| C/000-set_field | pass / verified | fail (target_value) / failed (no_plan) | b accepted | fail (target_value) / exhausted (budget_tokens) | 10 | 24111 | 16.8 |
| C/001-toggle | pass / verified | fail (target_value) / failed (no_plan) | c accepted | fail (target_value) / exhausted (budget_tokens) | 10 | 25846 | 20.084 |
| C/002-create | fail (count) / failed | fail (count) / failed (no_plan) | b accepted | fail (count) / exhausted (budget_tokens) | 8 | 26545 | 36.404 |
| C/003-move | pass / verified | fail (wrong_list) / failed (no_plan) | accepted | fail (wrong_list) / exhausted (budget_tokens) | 9 | 24266 | 16.649 |
| C/004-remove | fail (count) / failed | fail (count) / failed (no_plan) | accepted | fail (count) / failed | 5 | 11351 | 15.286 |
| C/005-append | fail (target_value) / failed | fail (target_value) / failed (no_plan) | accepted | fail (target_value) / refused (refused_repeatedly) | 5 | 11422 | 13.169 |
| C/006-set_field | fail (target_value) / failed | fail (target_value) / failed (no_plan) | accepted | fail (target_value) / refused (refused_repeatedly) | 6 | 19154 | 12.37 |
| C/007-toggle | fail (target_value) / failed | fail (target_value) / failed (no_plan) | c accepted | fail (target_value) / failed | 5 | 11391 | 18.294 |
| C/008-create | pass / verified | fail (count) / failed (no_plan) | b accepted | fail (count) / exhausted (budget_tokens) | 8 | 29062 | 29.589 |
| C/009-move | pass / verified | fail (wrong_list) / failed (no_plan) | accepted accepted | fail (wrong_list) / exhausted (budget_tokens) | 8 | 26958 | 21.412 |

20 tasks: plan accepted 17/20; checker pass 1/20; runner verified 1/20; false verification 0/1 []; model calls 120; tokens 367901; seconds 325.8

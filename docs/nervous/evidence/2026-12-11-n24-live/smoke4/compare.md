| task | stand-in | V1 live | N24 live: plan tries | checker / runner | calls | tokens | s |
|---|---|---|---|---|---|---|---|
| B/000-run_capture | fail (missing) / unverified | fail (missing) / failed (no_plan) | d accepted | fail (missing) / exhausted (budget_tokens) | 7 | 25588 | 21.237 |
| B/001-make_executable | fail (not_executable) / unverified | fail (not_executable) / failed (no_plan) | c c | fail (not_executable) / failed (no_plan) | 2 | 3939 | 7.524 |
| B/002-count_matches | fail (missing) / failed | fail (missing) / failed (no_plan) | accepted | fail (missing) / exhausted (budget_tokens) | 6 | 25682 | 16.169 |
| B/003-sort_unique | pass / verified | fail (wrong_content) / failed (no_plan) | accepted | pass / verified | 4 | 12484 | 7.495 |
| B/004-run_capture | fail (missing) / unverified | fail (missing) / failed (no_plan) | c c | fail (missing) / failed (no_plan) | 2 | 4383 | 14.532 |
| B/005-dedupe | fail (still_present) / unverified | fail (still_present) / failed (no_plan) | accepted | fail (still_present) / exhausted (budget_tokens) | 6 | 30072 | 11.505 |
| B/006-count_matches | pass / verified | fail (missing) / failed (no_plan) | accepted accepted | fail (missing) / exhausted (budget_tokens) | 6 | 26507 | 19.833 |
| B/007-rename_ext | pass / verified | fail (still_present) / failed (no_plan) | c c | fail (still_present) / failed (no_plan) | 2 | 3876 | 5.758 |
| B/008-run_capture | fail (missing) / unverified | fail (missing) / failed (no_plan) | c b | fail (missing) / failed (no_plan) | 2 | 4166 | 11.445 |
| B/009-extract_column | fail (missing) / failed | fail (missing) / failed (no_plan) | b accepted | fail (missing) / refused (refused_repeatedly) | 6 | 20486 | 25.0 |
| C/000-set_field | pass / verified | fail (target_value) / failed (no_plan) | accepted | fail (target_value) / exhausted (budget_tokens) | 7 | 25598 | 15.044 |
| C/001-toggle | pass / verified | fail (target_value) / failed (no_plan) | accepted | fail (target_value) / exhausted (budget_tokens) | 8 | 27371 | 14.436 |
| C/002-create | fail (count) / failed | fail (count) / failed (no_plan) | b accepted | fail (count) / unverified | 9 | 27565 | 40.972 |
| C/003-move | pass / verified | fail (wrong_list) / failed (no_plan) | accepted | fail (wrong_list) / exhausted (budget_tokens) | 8 | 26845 | 17.874 |
| C/004-remove | fail (count) / failed | fail (count) / failed (no_plan) | accepted | fail (count) / refused (refused_repeatedly) | 6 | 15427 | 10.132 |
| C/005-append | fail (target_value) / failed | fail (target_value) / failed (no_plan) | accepted | fail (target_value) / failed | 4 | 11903 | 9.435 |
| C/006-set_field | fail (target_value) / failed | fail (target_value) / failed (no_plan) | accepted | fail (target_value) / refused (refused_repeatedly) | 4 | 10011 | 9.018 |
| C/007-toggle | fail (target_value) / failed | fail (target_value) / failed (no_plan) | c accepted | fail (target_value) / exhausted (budget_tokens) | 8 | 24386 | 16.483 |
| C/008-create | pass / verified | fail (count) / failed (no_plan) | b accepted | fail (count) / failed | 5 | 14990 | 29.118 |
| C/009-move | pass / verified | fail (wrong_list) / failed (no_plan) | accepted | fail (wrong_list) / refused (refused_repeatedly) | 5 | 13739 | 13.571 |

20 tasks: plan accepted 16/20; checker pass 1/20; runner verified 1/20; false verification 0/1 []; model calls 107; tokens 355018; seconds 316.6

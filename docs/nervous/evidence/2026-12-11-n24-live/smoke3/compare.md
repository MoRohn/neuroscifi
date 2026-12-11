| task | stand-in | V1 live | N24 live: plan tries | checker / runner | calls | tokens | s |
|---|---|---|---|---|---|---|---|
| B/000-run_capture | fail (missing) / unverified | fail (missing) / failed (no_plan) | d accepted | fail (missing) / exhausted (budget_tokens) | 7 | 24937 | 22.4 |
| B/001-make_executable | fail (not_executable) / unverified | fail (not_executable) / failed (no_plan) | c c | fail (not_executable) / failed (no_plan) | 2 | 3939 | 7.314 |
| B/002-count_matches | fail (missing) / failed | fail (missing) / failed (no_plan) | accepted | fail (missing) / exhausted (budget_tokens) | 7 | 28373 | 15.767 |
| B/003-sort_unique | pass / verified | fail (wrong_content) / failed (no_plan) | accepted | fail (wrong_content) / refused (refused_repeatedly) | 4 | 10548 | 10.894 |
| B/004-run_capture | fail (missing) / unverified | fail (missing) / failed (no_plan) | c c | fail (missing) / failed (no_plan) | 2 | 4336 | 13.66 |
| B/005-dedupe | fail (still_present) / unverified | fail (still_present) / failed (no_plan) | accepted | fail (still_present) / refused (refused_repeatedly) | 5 | 20414 | 11.5 |
| B/006-count_matches | pass / verified | fail (missing) / failed (no_plan) | accepted | fail (missing) / exhausted (budget_tokens) | 6 | 24836 | 15.358 |
| B/007-rename_ext | pass / verified | fail (still_present) / failed (no_plan) | c c | fail (still_present) / failed (no_plan) | 2 | 3876 | 5.651 |
| B/008-run_capture | fail (missing) / unverified | fail (missing) / failed (no_plan) | c b | fail (missing) / failed (no_plan) | 2 | 4166 | 11.553 |
| B/009-extract_column | fail (missing) / failed | fail (missing) / failed (no_plan) | b accepted | fail (missing) / refused (refused_repeatedly) | 5 | 12572 | 20.936 |
| C/000-set_field | pass / verified | fail (target_value) / failed (no_plan) | accepted | fail (target_value) / failed | 4 | 9329 | 8.729 |
| C/001-toggle | pass / verified | fail (target_value) / failed (no_plan) | accepted | fail (target_value) / exhausted (budget_tokens) | 8 | 24901 | 12.992 |
| C/002-create | fail (count) / failed | fail (count) / failed (no_plan) | b accepted | fail (count) / failed | 4 | 10353 | 32.776 |
| C/003-move | pass / verified | fail (wrong_list) / failed (no_plan) | accepted | fail (wrong_list) / exhausted (budget_tokens) | 9 | 27044 | 18.054 |
| C/004-remove | fail (count) / failed | fail (count) / failed (no_plan) | accepted | pass / verified | 6 | 15679 | 11.871 |
| C/005-append | fail (target_value) / failed | fail (target_value) / failed (no_plan) | accepted | fail (target_value) / exhausted (budget_tokens) | 9 | 24128 | 18.902 |
| C/006-set_field | fail (target_value) / failed | fail (target_value) / failed (no_plan) | accepted | fail (target_value) / refused (refused_repeatedly) | 7 | 18253 | 14.141 |
| C/007-toggle | fail (target_value) / failed | fail (target_value) / failed (no_plan) | c accepted | fail (target_value) / failed | 5 | 13118 | 13.021 |
| C/008-create | pass / verified | fail (count) / failed (no_plan) | b accepted | fail (count) / failed | 5 | 13172 | 28.361 |
| C/009-move | pass / verified | fail (wrong_list) / failed (no_plan) | accepted | fail (wrong_list) / exhausted (budget_tokens) | 9 | 27593 | 25.252 |

20 tasks: plan accepted 16/20; checker pass 1/20; runner verified 1/20; false verification 0/1 []; model calls 108; tokens 321567; seconds 319.1

| task | stand-in | V1 live | N24 live: plan tries | checker / runner | calls | tokens | s |
|---|---|---|---|---|---|---|---|
| B/000-run_capture | fail (missing) / unverified | fail (missing) / failed (no_plan) | d accepted | fail (missing) / exhausted (budget_tokens) | 7 | 28278 | 23.849 |
| B/001-make_executable | fail (not_executable) / unverified | fail (not_executable) / failed (no_plan) | c c | fail (not_executable) / failed (no_plan) | 2 | 3579 | 6.25 |
| B/002-count_matches | fail (missing) / failed | fail (missing) / failed (no_plan) | accepted accepted | fail (missing) / exhausted (budget_tokens) | 8 | 29215 | 20.798 |
| B/003-sort_unique | pass / verified | fail (wrong_content) / failed (no_plan) | accepted | pass / verified | 6 | 17052 | 9.009 |
| B/004-run_capture | fail (missing) / unverified | fail (missing) / failed (no_plan) | c accepted d accepted | fail (collateral) / exhausted (budget_tokens) | 9 | 27873 | 31.439 |
| B/005-dedupe | fail (still_present) / unverified | fail (still_present) / failed (no_plan) | accepted | fail (still_present) / exhausted (budget_tokens) | 6 | 29865 | 10.268 |
| B/006-count_matches | pass / verified | fail (missing) / failed (no_plan) | accepted | fail (missing) / failed | 3 | 8843 | 15.901 |
| B/007-rename_ext | pass / verified | fail (still_present) / failed (no_plan) | c accepted | fail (still_present) / exhausted (budget_tokens) | 7 | 25244 | 18.095 |
| B/008-run_capture | fail (missing) / unverified | fail (missing) / failed (no_plan) | c c | fail (missing) / failed (no_plan) | 2 | 4113 | 15.196 |
| B/009-extract_column | fail (missing) / failed | fail (missing) / failed (no_plan) | c accepted | fail (missing) / refused (refused_repeatedly) | 6 | 13756 | 15.131 |
| C/000-set_field | pass / verified | fail (target_value) / failed (no_plan) | accepted | fail (target_value) / failed | 4 | 8870 | 14.981 |
| C/001-toggle | pass / verified | fail (target_value) / failed (no_plan) | c c | fail (target_value) / failed (no_plan) | 2 | 3625 | 7.266 |
| C/002-create | fail (count) / failed | fail (count) / failed (no_plan) | accepted | fail (count) / exhausted (budget_tokens) | 7 | 24448 | 16.201 |
| C/003-move | pass / verified | fail (wrong_list) / failed (no_plan) | accepted | fail (wrong_list) / exhausted (budget_tokens) | 7 | 25785 | 14.987 |
| C/004-remove | fail (count) / failed | fail (count) / failed (no_plan) | accepted | fail (count) / failed | 5 | 11155 | 15.796 |
| C/005-append | fail (target_value) / failed | fail (target_value) / failed (no_plan) | accepted | fail (target_value) / refused (refused_repeatedly) | 5 | 11281 | 13.238 |
| C/006-set_field | fail (target_value) / failed | fail (target_value) / failed (no_plan) | accepted | fail (target_value) / failed | 3 | 6629 | 13.175 |
| C/007-toggle | fail (target_value) / failed | fail (target_value) / failed (no_plan) | c c | fail (target_value) / failed (no_plan) | 2 | 3611 | 6.911 |
| C/008-create | pass / verified | fail (count) / failed (no_plan) | accepted | fail (count) / refused (refused_repeatedly) | 8 | 21055 | 17.544 |
| C/009-move | pass / verified | fail (wrong_list) / failed (no_plan) | accepted | fail (wrong_list) / refused (refused_repeatedly) | 6 | 20329 | 12.838 |

20 tasks: plan accepted 16/20; checker pass 1/20; runner verified 1/20; false verification 0/1 []; model calls 105; tokens 324606; seconds 298.9

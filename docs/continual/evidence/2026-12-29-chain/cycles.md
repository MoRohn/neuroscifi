# The Rest periods and Sleep cycles of the scripted chain

Label: **scripted demonstration, no evidence of a learning gain**. Written by `make_chain.py`; do not edit.
All times are UTC on the injected clock. No real night passed.

- A Rest period is planned for 30 minutes after the person's last activity, a Sleep cycle for the start of its window.
- An id is cut to eight digits here; `records.jsonl` has it whole.
- A forecast is the stated chance that a step ends as expected, with what came of it.
- The last column is the evaluator's own look at the folder, not the product's word.
- The row of many periods holds the other procedures that the last decision rests on; each period is in
  `records.jsonl`. Their requests were not checked by the evaluator.
- Left out: 83 Rest periods and 49 Sleep cycles in which no learning was done,
  and 1 window from before Sleep's timer first ran, which the product records as missed.

| Mode | Planned | Opened | Closed | Experiment | Version | Steps ended | Forecasts | Decisions | Cost | Handoff | Cut short by | Independent check of the requests before it |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| rest | 2027-01-15 14:35 | 2027-01-15 14:35 | 2027-01-15 14:35 | go_45889573 | nk_9c779e87 | plan done, induce done, trial trial_failed | 0.90 hit, 0.90 hit, 0.90 failed | rejected: trial_failed | 10 operations on copies, 0 model calls |  |  | 3 of 5 done |
| rest | 2027-01-16 05:33 | 2027-01-16 05:33 | 2027-01-16 05:33 | go_4188d839 | nk_3efe3bd0 | plan done, induce done, trial done | 0.91 hit, 0.91 hit, 0.82 hit |  | 5 operations on copies, 0 model calls |  | user returned | 3 of 3 done |
| rest | 2027-01-16 07:50 | 2027-01-16 07:50 | 2027-01-16 08:00 | go_4188d839 |  | trial done | 0.83 hit |  | 4 operations on copies, 0 model calls | to sleep | sleep boundary |  |
| sleep | 2027-01-16 08:00 | 2027-01-16 08:09 | 2027-01-16 08:09 | go_4188d839 | nk_3efe3bd0 | trial done, gate done | 0.85 hit, 0.90 hit | promote: validated | 6 operations on copies, 0 model calls | from rest |  |  |
| sleep | 2027-02-16 08:00 | 2027-02-16 08:00 | 2027-02-16 08:00 | go_4188d839 |  | settle done | 0.90 hit |  | 5 operations on copies, 0 model calls |  |  | 1 of 1 done |
| 40 periods | each as above | 2027-02-16 09:23 first | 2027-03-01 00:06 last | the other procedures | 41 versions | plan, induce, trial, gate |  | 40 promoted | 1700 operations on copies, 0 model calls |  |  | 1 of 1 done; the later requests: not checked |
| sleep | 2027-03-01 08:00 | 2027-03-01 08:00 | 2027-03-01 08:00 | go_39fc5381 | gm_60088bf9 | challenge done | 0.90 hit |  | 0 operations on copies, 0 model calls |  |  |  |
| rest | 2027-03-02 05:55 | 2027-03-02 05:55 | 2027-03-02 05:55 |  |  | none; a step was begun and goes on |  |  | 399 operations on copies, 0 model calls | from sleep |  |  |
| rest | 2027-03-03 01:55 | 2027-03-03 01:55 | 2027-03-03 01:55 |  |  | none; a step was begun and goes on |  |  | 399 operations on copies, 0 model calls |  |  |  |
| rest | 2027-03-03 23:55 | 2027-03-04 00:00 | 2027-03-04 00:00 |  |  | none; a step was begun and goes on |  |  | 399 operations on copies, 0 model calls |  |  |  |
| rest | 2027-03-04 23:55 | 2027-03-05 00:00 | 2027-03-05 00:00 |  |  | none; a step was begun and goes on |  |  | 400 operations on copies, 0 model calls |  |  |  |
| rest | 2027-03-05 23:55 | 2027-03-06 00:00 | 2027-03-06 00:00 |  |  | none; a step was begun and goes on |  |  | 400 operations on copies, 0 model calls |  |  |  |
| rest | 2027-03-06 23:55 | 2027-03-07 00:00 | 2027-03-07 00:00 |  |  | none; a step was begun and goes on |  |  | 400 operations on copies, 0 model calls |  |  |  |
| rest | 2027-03-07 23:55 | 2027-03-08 00:00 | 2027-03-08 00:00 |  |  | none; a step was begun and goes on |  |  | 400 operations on copies, 0 model calls |  |  |  |
| rest | 2027-03-08 23:55 | 2027-03-09 00:00 | 2027-03-09 00:00 | go_39fc5381 |  | compare done | 0.90 miss | rejected: unsupported | 38 operations on copies, 0 model calls |  |  |  |

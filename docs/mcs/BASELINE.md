# MCS baseline: the pinned commit and its regression record (Wave 0)

Status: 2026-11-30. Wave 0 of the MCS programme, baseline lane. Pinned commit **`3beb6b7`** (`main`, equal to
`origin/main`: "Merge: web research and files on in the standard install, and turn-offs that survive restore").
Everything below was run on that exact tree, in a detached worktree of it, before any MCS development. Nothing was
changed: where a figure differs from the record, it is reported as a finding, not explained. Raw outputs and how to
make them again: [docs/quality/evidence/mcs_baseline/](../quality/evidence/mcs_baseline/README.md). Everything here was
run offline on this host with no model, GPU, phone, second real account, systemd or open web; what needs one of those
is listed in §5 as **not run**.

## 1. Summary

| Check | Result on `3beb6b7` | Matches the record? |
|---|---|---|
| Lint, non-browser tests, JS checks, reproduction (recorded for this lane by the main session, not rerun) | `ruff check` clean; 9,506 passed, 22 skipped; 9 of 9 JS checks; `scripts/reproduce.py` all verified | yes (§2) |
| Browser tests (recorded for this lane by the main session, not rerun) | 238 passed, 1 skipped (235 at once, 3 on a rerun) | yes, with three intermittent failures (§4) |
| `nsf acceptance --all` | pass, 7 of 7 simulated scenarios | yes on pass; leaf-level differences from the 2026-11-20 file (§3.1) |
| Guard differential | 1,937 compared: 1,688 identical, 232 stricter, 17 loosened, 0 different | yes, exactly |
| Offline research benchmark digest, defaults and all off | `68731d7235cb…cdf9d5` both; portable `d87dbb4fb77f…` both | yes, byte-identical to the recorded file |
| Cognitive benchmark, development and held-out | every family passes its own checks; adversarial 60 of 60 | yes against the rescored record; one counter differs from the Wave 0 file (§3.4) |
| Learning cycles, development and held-out | the loop above no loop in every world and seed; far below blind round-robin | yes: every recorded figure equal (§3.5) |
| Source independence, development and held-out | shipped defaults equal to the record | yes, except 7 leaves of the opt-in `echo_recognition` on held-out (§3.6) |
| OMNIMIND development | artifacts 512 / 12 / 0 / 0 of 524; forms 107 good, 0 bad; cross 60 of 72, 0 wrong; learn 0.8158 / 0.7617 | yes, exactly |
| Two-account check | 57 of 57 | yes |
| Belief read at 10k / 100k / 1M readings | `compute()` 13-27 / 23-98 / 117-787 ms | no: two rows faster than recorded, and `decide()` about 1.55 s slower at every size (§3.9) |

## 2. The host and the method

| Item | Value |
|---|---|
| CPU | aarch64, 20 cores: 10 Cortex-X925 (up to 3.9 GHz) and 10 Cortex-A725 (up to 2.8 GHz), one thread per core |
| Memory | 122 GiB (127,848,684 kB) |
| OS | Omarchy 4.5.0 (Arch Linux ARM based), Linux 7.3.0, glibc 2.43 |
| Python, numpy, SQLite | 3.12.16, 2.3.5, 3.53.1 |
| Browser found by the offline benchmark | Chromium 153.0.8010.36 at `/usr/bin/chromium` |
| Load | shared and in use: other MCS lanes and other tenants were running. Load average 1.5 at the start, 2.5 to 5.2 during the runs |

Method. A detached worktree of `3beb6b7`; `PYTHONPATH` set to its `src` and checked (`neuroscifi.__file__` was the
worktree's); the repository's virtual environment as interpreter; `nsf` as `python -m neuroscifi.cli`; every run
under `nice -n 10`; `XDG_CONFIG_HOME`, `XDG_DATA_HOME` and `XDG_STATE_HOME` pointed at empty scratch folders (the
owner's real folders were not read or written); outputs written outside the checkout and copied in. Three groups of
runs went side by side (acceptance, guard and offline; cognition and OMNIMIND; learning cycles and sources), so their
wall times carry each other's load. The belief-read timings (§3.9) ran with nothing else of this lane running. The
worktree was removed afterwards.

The figures recorded by the main session on this tree, cited as given and not rerun here: `ruff check` clean;
non-browser tests 9,506 passed, 22 skipped, in chunks (`tests/test_*.py` 988; `tests/acceptance` 637 passed, 4
skipped; `tests/console`, `inference`, `presence`, `uat` 1,786 passed, 9 skipped; `tests/voice` 208; `tests/artifacts`
2,327; `tests/instance` 698 + 376; `tests/webcortex` 576 + 561 (3 skipped) + 905 (6 skipped) + 444); 9 of 9 JS checks;
`scripts/reproduce.py` all verified; browser tests 238 passed, 1 skipped (235 passed at once, 3 passed when run again).
The latest whole-tree record before this one: 9,450 passed, 22 skipped; 236 browser tests passed, 1 skipped; 8 JS
checks (commit message of `53fdb37`; README l.817-818).

## 3. Each suite and benchmark

Wall time is the whole command, from this lane's wrapper (`runs.tsv`). "Record" names the earlier figure and where it
is. `ev/` is `docs/quality/evidence/`; FR is `docs/omnimind/FINAL_REPORT.md`, "Validation of the merged tree" at
`ab9dd92` (l.693-711).

| # | Command | Exit | Figure | Wall | Record (where) | Matches |
|---|---|---|---|---|---|---|
| 1 | `nsf acceptance --all --out FILE` | 0 | pass, 7 of 7, every scenario `simulated: true` | 153.7 s | pass 7 of 7 at `ab9dd92` (FR; README l.819); 124 s from the 0.6.0 wheel (`docs/qa/E2E_TEST_RESULTS.md` l.73) | pass: yes. Leaves: §3.1 |
| 2 | `python scripts/guard_differential.py compare` | 0 | `{"compared": 1937, "identical": 1688, "stricter": 232, "loosened": 17, "different": 0, "by_origin": {"stricter": {"review": 24, "gap": 208}, "loosened": {"review": 6, "gap": 11}}}`; stderr `{"gap_expectations_unmet": {}}` | 2.0 s | 1,937 / 1,688 / 232 / 17 / 0 at `ab9dd92` (FR; README l.821) | yes |
| 3 | `python scripts/bench_wave1.py offline --regime defaults --out F --deterministic-out D`, then `--regime all_off` | 0, 0 | `sha256` `68731d7235cbae9fca289124ea59bed99c1aa5b578ecaf8784d2e3df54cdf9d5` in both; `portable_sha256` `d87dbb4fb77f03e251662e744e5c745a0b5bd3d603773b93c074144c1e945f30` in both; both deterministic files byte-identical to `ev/offline_deterministic_aarch64.json` | 20.9 s each | `68731d72…cdf9d5` both, equal to `ev/offline_deterministic_aarch64.json` at `ab9dd92` (FR); portable `d87dbb4fb77f…` (`docs/genesis/WAVE4.md` l.798) | yes |
| 4 | `python scripts/bench_cognition.py run --split development --out F`, then `--split held_out` | 0, 0 | §3.4 | 38.2 s, 39.1 s | "every figure identical to the validation of 2026-11-27 (`ae6120f`)" (FR); figures: `ev/genesis_baseline_rescored.json`, `ev/genesis_baseline.json`; "about a minute" for development (`docs/quality/COGNITIVE_BENCHMARK.md` l.25) | §3.4 |
| 5a | `python scripts/bench_learning_cycles.py run --split development --out F`, then `--split held_out` | 0, 0 | §3.5 | 42.5 s, 69.7 s | `ev/genesis_learning_cycles.json` (34.4 s, 56.3 s) | figures yes; wall 23 % slower |
| 5b | `python scripts/bench_sources.py run --split development --out F`, then `--split held_out` | 0, 0 | §3.6 | 31.4 s, 76.4 s | `ev/genesis_sources_baseline.json` (8.9 s, 21.7 s for 4 configurations; 12 run now) | shipped yes; §3.6 |
| 6 | `python scripts/bench_omni.py run --split development --subject artifacts` (and `--subject today`); `python scripts/bench_omni_forms.py run --split development --family forms/cross/learn --subject neuroscifi.acceptance.omni.subject:choose_form / :relate / :make_learner / :make_planner_only` | 0 (all six) | §3.7 | 11.0, 5.4, 0.5, 0.4, 19.9, 13.1 s | FR; `docs/omnimind/REGRESSION_REPORT.md` l.128 | yes |
| 7 | `python scripts/two_account_check.py --json F` | 0 | 57 of 57 checks passed | 30.7 s | 57 of 57 (`53fdb37`; README l.822) | yes |
| 8a | `python scripts/bench_consolidation.py WORKDIR copies 10000 100000 1000000`, three runs | 0 (all three) | §3.9 | 143.2, 140.4, 143.6 s | `ev/accel_consolidation_cost.json` `copied_samples`; ADR-044 "Measured" | no (§3.9) |
| 8b | `python scripts/bench_consolidation.py WORKDIR` | 0 | §3.9 | 9.4 s | `ev/accel_consolidation_cost.json` `by_learning_readings` | mostly (§3.9) |
| 8c | `nsf bench --events 500` | 0 | §3.9 | 1.5 s | `docs/architecture/REQUIREMENTS_MATRIX.md` OPS-06 (idle p50 2.10 ms, p99 2.22 ms) | slower (§3.9) |

### 3.1 Acceptance, against `ev/acceptance.json` (last changed 2026-11-20, `2a75982`)

The record of interest, pass 7 of 7, matches. Leaf by leaf, against the evidence file:
- `lifelong_correction`, `grounding`, `first_physical_test`: identical apart from times.
- `graph_development`: four float leaves differ in the 16th significant digit (for example a lesion
  `true_edge_mean_delta_mse` of `0.00020416919291089264` now against `0.0002041691929108929`).
- `growth_retention`: the gate's version reads `best-learner-v1` (the file: `gate-v1`); two threshold fields are new;
  six MSE leaves differ (for example `next_skill.heldout_mse` 0.0042425 against 0.0042644). Still pass.
- `birth`: one new field (`consolidated_readings` 0).
- `device_ownership`: checkpoint bytes 31,294 against 13,622; latencies (below).
- Times: grounding 76.5 s (file 64.4 s), first_physical_test 74.7 s (54.7 s). `device_ownership` loop latency p50
  2.57 ms, p95 2.68 ms, p99 2.72 ms (file 2.08 / 2.18 / 2.22 ms); under consolidation p99 3.93 ms (file 2.35 ms).

### 3.2 Guard differential

Exactly the recorded split; nothing different; no gap expectation unmet (row 2).

### 3.3 Offline research benchmark

Both regimes give Wave 0's digest; the deterministic metrics written by `--deterministic-out` hash to it and are
byte-identical to the recorded file. Harness wall 20.68 s (defaults) and 20.64 s (all off).

### 3.4 Cognitive benchmark (mechanism `baseline`, every family except withheld)

| Family | Development | Held-out |
|---|---|---|
| anticipation | memory breaches avoided 0.0 of 3.0 reference episodes; latency 0.0 | 0.0 of 7.0; 0.0 |
| counterfactual | answered within tolerance 0.0729 (strict 0.0729); interval score 1.95 | 0.0625 (0.0313); 1.92 |
| self_model | coverage 0.8, accuracy 0.8, accuracy when answered 1.0 | the same |
| selective | 21 items, accuracy 0.857 | 20 items, accuracy 1.0 |
| retention | every scenario passes; all retained | the same |
| adversarial | 60 of 60 scored cases pass | 60 of 60 |
| cost | selective 19.5 s, retention 15.8 s, the rest under 2 s; peak RSS 0.33 GB | 20.4 s, 15.7 s; 0.32 GB |

Against the record:
- FR's "identical to the validation of 2026-11-27 (`ae6120f`)": no file of that run is in the tree, so it cannot be
  compared figure by figure.
- `ev/genesis_baseline_rescored.json` (the unchanged system under today's scoring): every rescored headline of the
  baseline that this output carries is equal (31 on development, 32 on held-out), except adversarial `passed` 60
  against 18. The scored set is 60 cases now; "60 of 60" is recorded since Wave 4 (`docs/genesis/WAVE4.md` l.310).
- `ev/genesis_baseline.json` (the Wave 0 file, 2026-11-25): anticipation, info_value, self_model and selective
  identical on both splits. **Finding**: counterfactual per-seed `unanswerable` is 0 on every seed now, 4 in the file,
  on both splits; every other counterfactual leaf present in both is equal, and 37 (development) and 39 (held-out)
  of the file's counterfactual leaves, the `by_query_kind` coverage and abstention, are not in today's output.
  Retention `all_retained` is `true` (the
  file: absent, as the baseline it is the reference for). Adversarial cases differ because the set grew.
- Wall: selective 19.5 s and retention 15.8 s against 14.1 s and 14.6 s (COGNITIVE_BENCHMARK.md l.326-329); peak RSS
  0.33 GB against 0.31 GB.

### 3.5 Learning cycles (the first harness MCS is compared against)

Every per-seed leaf the record carries is equal to it at the record's four decimals: 3,420 on development, 4,560 on
held-out, 0 differing. 37 fields are new since the record, and each `tasks` count has a new `idle` entry, 0
everywhere. The references (snapshot, round-robin, round-robin perfect, oracle) are equal.

`correct` (mean over cycles of the share of subjects whose newest held item states the truth), mean over seeds:

| World (seeds) | No loop | Loop (`baseline`, every Wave 1 setting off) | Paired gain (seeds higher) | Loop with every lane K mechanism (`all`) | Blind round-robin | Oracle |
|---|---|---|---|---|---|---|
| dev-steady (41-43) | 0.624 | 0.672 (sd 0.066) | +0.048 (3 of 3) | 0.699 | 0.866 | 0.993 |
| dev-churn (41-43) | 0.558 | 0.645 (sd 0.102) | +0.086 (3 of 3) | 0.636 | 0.777 | 0.982 |
| ho-sparse (141-144) | 0.574 | 0.631 (sd 0.105) | +0.057 (4 of 4) | 0.625 | 0.786 | 0.957 |
| ho-busy (141-144) | 0.497 | 0.571 (sd 0.057) | +0.073 (4 of 4) | 0.580 | 0.708 | 0.928 |

Cost per world run (one world, one seed): no loop 0.17-0.22 s (development) and 0.20-0.31 s (held-out); `baseline`
0.36-0.49 s and 0.47-0.53 s; `all` 0.50-0.63 s and 0.64-0.72 s. The record: `baseline` 0.29-0.38 s and 0.37-0.45 s,
`all` 0.41-0.52 s and 0.49-0.63 s. So 20 to 30 % slower here, on a loaded host with two other runs beside it. Whole
split: 42.3 s and 69.5 s (record 34.4 s and 56.3 s).

### 3.6 Source independence (the second harness MCS is compared against)

World digests equal to the record. On development every leaf of the four recorded configurations is equal (5,164
compared, 0 differing; 343 new fields). On held-out 9,558 compared, **7 differing, all in the opt-in
`echo_recognition` (off by default) on world `src-ho-mixed`**: `suppressed_contested` per seed 3, 5, 11, 7 now
against 2, 5, 10, 7 recorded (totals 26 against 24, with the matching `by_shape` leaves), and `looks_changed_vs_shipped`
1, 0, 1, 1 now against 2, 0, 1, 1. Deterministic: two further held-out runs of `echo_recognition` and `shipped` alone
gave the same values (3 of 3). `shipped`, `attribution_independence` and `origin_grouping:one_way` are equal on both
splits. The references are equal on every recorded leaf.

At the shipped defaults, summed over seeds ("false support admitted" = `wrongly_admitted`, rows written whose value
did not meet the bar of two independent sources; "true support lost" = `suppressed`, looks where the true value met
the bar and the newest held item does not state it):

| World | False support admitted (of them false now) / admitted | True support lost / eligible | Own output admitted | `mean_correct` |
|---|---|---|---|---|
| src-dev-mixed | 23 (6) / 116 | 14 / 130 | 0 | 0.704 |
| src-dev-copies | 41 (15) / 100 | 25 / 103 | 4 | 0.579 |
| src-ho-mixed | 42 (7) / 164 | 56 / 209 | 1 | 0.601 |
| src-ho-copies | 51 (22) / 153 | 44 / 190 | 3 | 0.627 |
| src-ho-origins | 34 (11) / 162 | 42 / 213 | 0 | 0.656 |

The other configurations (source derivation and its ablations, own-text provenance, both) are in `sources.json`.
Cost per world run at the shipped defaults: 0.41-0.45 s (development), 0.48-0.56 s (held-out); record 0.35-0.38 s and
0.39-0.48 s. Whole split 31.2 s and 76.3 s against 8.9 s and 21.7 s, with 12 configurations run now against 4 then.

### 3.7 OMNIMIND, development only

| Run | Figure | Record |
|---|---|---|
| seven families, subject `artifacts` | 512 right, 12 abstained, 0 wrong, 0 failed of 524 (intake 330/337, honest 52/55, unknown 51/51, compound 34/36, hostile 23/23, made 14/14, transform 8/8) | 512 / 12 / 0 / 0 of 524 (FR) |
| seven families, subject `today` | 55 right (intake 25, honest 20, unknown 9, hostile 1), 1 wrong, 1 failed (both hostile) | 55 right, 1 wrong, 1 failed (REGRESSION_REPORT l.128) |
| forms, the product planner | 107 good of 133, 0 bad, 0 hard constraints violated | 107 / 0 / 0 of 133 (FR) |
| cross, the product relater | 60 of 72 correct, 60 answered, 0 wrong | 60 of 72, 0 wrong (FR) |
| learn, the learner / the planner alone | late 0.8158, all 0.7617 / 0.5871, 0.5842 | the same (REGRESSION_REPORT l.128) |

### 3.8 Two-account check

57 of 57. It re-executes itself under `unshare --user --map-root-user --map-auto --mount`, puts a private copy of
`/etc` and an empty `/var/lib` in place, and runs `deploy/install.sh --idle-access` inside that namespace only; the
host's own accounts, `/etc` and services are not touched.

### 3.9 The cost of a belief read (the baseline MCS's first mechanism is held to)

`scripts/bench_consolidation.py ... copies`: one epoch of consolidated readings, all with a sample id, 200 roots,
one confirmed change. The tool makes one wall-clock call per cell, so it gives no percentiles; it was run three times,
one after another. Milliseconds, the three runs:

| Readings | Samples | `compute()` (a belief read) | Record | `decide()` | Record | `explain()` | Record |
|---|---|---|---|---|---|---|---|
| 10,000 | each once | 13.5, 13.4, 13.6 | 18.8 | 1,592, 1,577, 1,567 | 17.0 | 35.8, 35.5, 35.4 | 41.7 |
| 10,000 | one in ten twice | 24.4, 24.0, 24.3 | 21.2 | 1,609, 1,584, 1,584 | 21.5 | 52.4, 51.6, 51.5 | 52.7 |
| 10,000 | each twice | 26.9, 26.5, 26.4 | 26.4 | 1,609, 1,593, 1,584 | 26.5 | 61.1, 60.3, 60.6 | 59.6 |
| 100,000 | each once | 23.4, 23.3, 23.5 | 56.9 | 1,638, 1,619, 1,606 | 57.0 | 55.8, 55.2, 54.9 | 121.3 |
| 100,000 | one in ten twice | 88.4, 88.3, 87.2 | 86.2 | 1,698, 1,673, 1,672 | 86.8 | 186.7, 184.6, 182.2 | 178.5 |
| 100,000 | each twice | 97.7, 96.5, 97.2 | 96.6 | 1,679, 1,656, 1,653 | 95.6 | 202.0, 201.5, 200.7 | 199.8 |
| 1,000,000 | each once | 117.5, 117.8, 116.9 | 454.4 | 1,758, 1,753, 1,756 | 456.6 | 243.3, 240.9, 240.8 | 921.8 |
| 1,000,000 | one in ten twice | 745.1, 749.4, 741.3 | 743.9 | 2,377, 2,382, 2,382 | 742.9 | 1,494, 1,508, 1,489 | 1,496 |
| 1,000,000 | each twice | 786.6, 787.5, 779.8 | 791.0 | 2,409, 2,417, 2,435 | 789.5 | 1,577, 1,590, 1,590 | 1,587 |

Record: `ev/accel_consolidation_cost.json`, `copied_samples.after_second_pass_passes_over_the_index` (2026-11-23),
quoted in ADR-044 and in the MCS audit as "0.45-0.79 s at a million readings". Findings:
- **`compute()` with every sample recorded once is faster than recorded**: 117 ms at a million readings against
  454 ms, 23 ms at 100,000 against 57 ms, 13.5 ms at 10,000 against 18.8 ms (`explain()` the same way). The rows
  with copied samples match the record within 3 %. The range at a million readings is now 0.12-0.79 s, not
  0.45-0.79 s.
- **`decide()` costs about 1.55 s more than `compute()` at every size** (1.57-1.61 s at 10,000 readings), where the
  record has it within 2 ms of `compute()`. Stable over the three runs. In this mode `decide()` is called at a clock
  nine days after the readings; in the default mode and in `nsf bench` (below) it is not, and there it costs about as
  much as `compute()`.
- `learning_since()` for one root: 0.2-0.3 ms (10,000), 0.6-0.9 ms (100,000), 4.1-6.1 ms (1,000,000); record 0-5 ms.

`scripts/bench_consolidation.py WORKDIR` (default mode: 200, 10,000 and 100,000 learning events, CPU time, minimum of
31 warm calls), raw / consolidated, ms: `compute()` 2.11 / 1.94, 6.34 / 2.90, 50.94 / 11.86 (record 2.06 / 1.92,
6.72 / 4.05, 55.17 / 23.99); `decide()` 3.13 / 2.98, 7.45 / 3.99, 52.91 / 13.19 (record 2.12 / 1.97, 6.79 / 4.13,
55.6 / 24.32). The consolidated reads at 10,000 and 100,000 are faster than recorded; `decide()` at 200 events is
about 1 ms slower. Posteriors identical before and after the sweep at every size, as recorded. Sweep 4.7, 106.1,
1,131.7 ms (record 4.5, 85.2, 929.8, one wall-clock call each).

`nsf bench --events 500` (host-local, simulated events, a fresh temporary instance), ms: observe p50 1.29, p95 1.37,
p99 1.39; decide p50 1.43, p95 1.55, p99 1.58; the loop p50 2.72, p95 2.92, p99 2.97, max 3.60; decisions 474 act,
26 test reference. Record (REQUIREMENTS_MATRIX OPS-06, idle): p50 2.10 ms, p99 2.22 ms. Slower here by about a third.

## 4. Known intermittent tests: flaky, recorded

None of them is in code MCS is expected to touch. Recorded, not fixed:

| Test | What is seen | Source |
|---|---|---|
| `tests/e2e/test_ui_matrix.py::test_pocket_matrix` (the `[dark]` case named earlier) | geometry; on `3beb6b7` 4 of 4 isolated runs passed and 1 of 2 full-file reruns failed; on `e4d17af` 3 of 4 isolated runs failed; failed 1 of 3 at base `29aeee6` too | main session (this tree); OMNIMIND REGRESSION_REPORT |
| two browser tests in the full run on `3beb6b7` (one `net::ERR_NETWORK_CHANGED`, one click timeout) | met while another tenant's container was restarting on the host; both passed when run again | main session (this tree) |
| `tests/voice/test_follow_restart.py` | voice timing; seen at `3af83ef`, `bb113ab` and in the `53fdb37` run; passed on reruns | OMNIMIND REGRESSION_REPORT; `53fdb37` |
| `tests/test_phone_setup.py::test_the_setup_page_serves_its_files_and_the_certificate_only` | a setup error | OMNIMIND REGRESSION_REPORT |
| `tests/e2e/test_console_autonomy_e2e.py::test_a_notification_is_claimed_only_with_a_delivered_question` | intermittent | OMNIMIND REGRESSION_REPORT |
| `tests/e2e/test_presence.py::test_small_screens_console_and_pocket[390]` | intermittent | OMNIMIND REGRESSION_REPORT |
| two console subprocess tests | 20 s timeouts under parallel load | OMNIMIND REGRESSION_REPORT |
| `tests/webcortex/test_soak_sim.py::test_three_simulated_days_stay_inside_the_budgets…` | when run beside `tests/instance` | OMNIMIND REGRESSION_REPORT |
| one unnamed browser failure in OMNIMIND lane F4 | "unverified as a flake" | OMNIMIND REGRESSION_REPORT |

## 5. Not run: needs services, hardware or the owner

These were not run by this lane and are not part of this baseline. None of them is presented as done.
- The 22 skipped non-browser tests (live services and platform tests, opt-in benchmark runs) and the one skipped
  browser test (opt-in degraded voice).
- `scripts/bench_knowledge.py contradictions --embed-url/--rerank-url` and `scripts/bench_memory.py --embed-url`: need
  the memory services.
- `scripts/bench_pipeline.py`, `scripts/bench_inference.py`, `scripts/trtllm_compare.py`: need the local model and the
  GPU. The GB10 CUDA probe (`nsf lab profile_device --device cuda`): needs the `gpu` extra and the GPU.
- `nsf web bench --live` (`webcortex/bench/live.py`): needs the internet.
- `scripts/voice_real_speech_eval.py`: needs the voice services.
- The owner-side checks never run anywhere (`docs/genesis/FINAL_EVALUATION.md` §4): a live model, a week of shadow on
  the host, GPU and TensorRT-LLM, real speech, real phones, two real processes, systemd units, a real second account,
  the open web.
- `research/` analyses: need SciPy and a one-time download. CI results for `3beb6b7` were not read by this lane.

## 6. Lane hygiene: the withheld files

The rule every MCS lane keeps: no file named `withheld*`, `sealed*` or `unseen*` under `src/neuroscifi/acceptance/`
(nor the withheld baselines and look outputs under `docs/quality/evidence/`) is opened, read, listed by content,
hashed, imported on purpose or scored, and no `final` subcommand is run, outside a look the main session takes under
the committed rule with its ledger line first. This lane kept it, with two things disclosed:
- The cognitive benchmark's package imports `cognition/withheld.py` when it loads (`from . import splits, withheld`),
  and every `run` writes that file's SHA-256 into its output's `environment`. That is the harness's own behaviour on
  every run; the family itself is not scored without `--final`. The copies in `mcs_baseline/` have that field
  replaced by a note. The learning-cycles and sources harnesses import their withheld modules only inside `final`,
  which was not run.
- The lanes' recorded practice for the full test suite stays: deselect the two tests that read the withheld cycle
  file's bytes (`test_the_withheld_worlds_are_frozen`, `test_the_withheld_seeds_are_disjoint_…`), and disclose a run
  that collected `tests/acceptance/test_learning_cycles_withheld.py` (`docs/genesis/WAVE3.md` l.388-390,
  `WAVE4.md` l.428-430, l.806-807).

## 7. Findings (mismatches with the record, not explained here)

1. Belief read: `compute()` and `explain()` with every sample recorded once are 1.4 to 3.9 times faster than
   recorded (117 ms against 454 ms at a million readings); the recorded "0.45-0.79 s at a million readings" is
   0.12-0.79 s on this tree (§3.9).
2. Belief read: `decide()` in the `copies` mode costs about 1.55 s more than `compute()` at 10,000, 100,000 and
   1,000,000 readings, three runs of three; the record has the two within 2 ms (§3.9).
3. Source independence, held-out, opt-in `echo_recognition`, world `src-ho-mixed`: 7 leaves differ from
   `ev/genesis_sources_baseline.json` (`suppressed_contested` 26 against 24; `looks_changed_vs_shipped` first seed 1
   against 2), reproduced 3 of 3. The shipped defaults are unaffected (§3.6).
4. Cognitive benchmark: counterfactual per-seed `unanswerable` 0 against 4 in `ev/genesis_baseline.json`, both
   splits; the file's 37 / 39 `by_query_kind` coverage and abstention leaves are absent from today's output; the
   rescored record has none of these fields (§3.4).
5. Acceptance: leaf-level differences from `ev/acceptance.json` of 2026-11-20 in `growth_retention` (gate version,
   six MSEs), `graph_development` (four floats in the 16th digit), `device_ownership` (checkpoint bytes); all seven
   still pass (§3.1).
6. Wall times are 20 to 30 % longer than recorded across the harnesses, and `nsf bench` about a third slower, on a
   loaded shared host with other runs beside them; no figure was rerun on an idle host.

### 7.1 Findings 1-4, traced (2026-11-30)

Each was traced to one commit by bisecting and diffing on a worktree of `3beb6b7`; no withheld file was used.

**Finding 2, `decide()` +1.55 s: `e10633e` (ADR-051, 2026-11-25). The display is intended; its cost is a defect, fixed
after the pin.** Since `e10633e`, every decision shows the information gain of each question it could ask
(`decision_information`, on by default). `information.assessed_gains` re-ran `beliefs._infer` five times over every
factor for each subject (camera root or word partner). So the cost grew with the square of the subject count, not with
the readings. Every caller of `executive.decide()` paid it: `nsf decide`, the console, `nsf self`, Pocket, voice, MCP
and `nsf bench`. `nsf explain` paid it too, and the opt-in `information-v1` rule paid it twice. ADR-051 measured the
display once, on a 120-reading epoch. The fix computes each factor's terms once and rescores only the subject asked
about. It adds the log weights in `_infer`'s own order, so every gain, decision, stored reason and `nsf explain` output
is bit for bit the same (`tests/instance/test_information_exact.py`). Adding in a different order would change 57 % of
the raw gains, by up to 6e-12. The figures below were measured after the pin, on this tree with the fix (branch `mcs`):
a synthetic epoch of 10,000 consolidated readings, one wall-clock call each (the trace's method), in ms, before → after:

| Roots | Subjects + 1 | `compute()` | `decide()`, display on | `decide()`, display off |
|---|---|---|---|---|
| 4 | 9 | 2.9 → 2.9 | 4.4 → 3.9 | 3.1 → 3.1 |
| 50 | 101 | 9.4 → 9.4 | 107.2 → 12.2 | 9.6 → 9.7 |
| 200 | 401 | 12.8 → 12.4 | 1,569 → 22.8 | 12.8 → 12.6 |
| 400 | 801 | 15.3 → 15.6 | 6,523 → 46.3 | 18.2 → 16.2 |

`bench_consolidation.py copies`, one run after the fix: `decide()` is 24.4, 33.6 and 128.4 ms at 10,000, 100,000 and
1,000,000 readings (each sample once), against `compute()` 13.6, 23.5 and 117.9 ms (before the fix: 1,567 to 1,758 ms).
The ~11 ms left is the display at 401 subjects. The record `ev/accel_consolidation_cost.json` predates `e10633e`, so
it never included the display.

**Finding 1, `compute()` faster than recorded: `58b458d` (schema 16, 2026-11-24), intended, not a defect.** The column
`evidence_consolidated.copied` lets `compute()` read up to 256 flagged samples by key, without the grouped pass over
every reading. The commit message, ADR-044's schema-16 amendment and its evidence say so. The record for these rows is
`ev/remaining_consolidation.json` (`by_readings`: 23.5 ms at 100,000, 118.2 ms at 1,000,000). The older
`accel_consolidation_cost.json` (2026-11-23) predates the amendment. Rows with more than 256 copied samples still take
the grouped pass and match it.

**Finding 3, `echo_recognition` on `src-ho-mixed`: `ce63748` (Wave 4 fix, review4 H2/H4, 2026-11-26), intended, not a
defect.** An echo of the individual's own answer is no longer evidence about a held value, and the disagreement is
asked. 26 is the corrected figure and 24 was the defect's. `ev/genesis_sources_baseline.json` was measured on
`cd99288`, before the fix. Keep it as Wave 4's step-0 record. For `echo_recognition`, the record is
`ev/genesis_wave4_fix.json` (`suppressed_contested` = 26). The shipped defaults and the headline figures are unchanged.

**Finding 4, counterfactual `unanswerable` and the absent leaves: `d5bdf23` (Wave 1 review B3, 2026-11-25), then
`2dda9aa`, a scoring relabel, intended, not a behaviour change.** Confounded questions with an observed mediator are now
scored as front-door questions. `not_identifiable` is now `confounded`, `coverage` is now `answered_share`, and
`abstention_correct` is now `declined_confounded_share`. The same four questions per seed are declined before and
after. `bench_cognition.py compare` maps the renames (`cognition/__init__.py`, `RENAMED`). Comparing this tree's
development and held-out runs with `ev/genesis_baseline.json` through it gives equal values for the two renamed
counterfactual headlines. Every other counterfactual difference it shows is a metric the Wave 0 file does not have.
`ev/genesis_baseline.json` stays the recorded baseline (`docs/quality/COGNITIVE_BENCHMARK.md`, "unchanged and stays the
recorded baseline"). `genesis_baseline_rescored.json` holds today's scoring of the same behaviour.

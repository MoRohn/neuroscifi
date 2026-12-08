# Sleep baseline: the pinned commit and its record (wave S0)

Status: 2026-12-07. Wave S0 of the Sleep programme. Pinned commit **`a9e03be`** (`main`: "Merge: the console works
in Safari without the layout error, and its status chip keeps clear of the figure"). This is the versioned baseline
that section 5 of the owner's directive asks for before any change. Everything below was run on that exact tree, in a
detached worktree of it, before any sleep code existed. Nothing was changed: where a figure differs from an earlier
record, it is reported as a finding, not explained. Raw outputs and the script:
[docs/quality/evidence/sleep_baseline/](../quality/evidence/sleep_baseline/). Everything here ran offline with no
model, no GPU work, no phone, no second real account, no systemd unit and no open web. What needs one of those is
listed in section 6 as **not in this baseline**.

Every number below is copied from the file named beside it. `ev/` is `docs/quality/evidence/sleep_baseline/`.

## 1. Findings first

1. **The 7-day soak fails its "growth" check on the unchanged tree, twice.** Run 1: "heap grew 2152833 bytes on the
   last day (median 187724)" (`ev/soak7.json`, `checks.growth`). Run 2: "heap grew 2153613 bytes on the last day
   (median 188166)" (`ev/soak7_run2.json`). The rule in `scripts/soak_sim.py` (l.307) fails when the last day's growth
   is more than twice the median daily growth plus 1,000,000 bytes. The other five checks (budget, decisions, drift,
   leases, reset) are `ok` in both runs. A third run did not start: it exited with code 2 at once (`ev/reruns.txt`),
   because the scratch worktree the rerun script used was gone by then; the cause is not known (the lead's state log,
   entry of 2026-12-07 19:50). The earlier record has all six checks passing, 71 s for 7 days, heap growth per day
   0.2-1.2 MB and the last day -0.6 MB (`docs/autonomy/RESEARCH_POLICY.md` l.398, 409, 412). This finding existed
   before the Sleep programme. The sleep work did not cause it and must not hide it. **Every later soak result must be
   read against it**: a failing growth check after sleep code lands is not, by itself, evidence that sleep caused it.
2. **`belief_read_default` failed once (exit 1, `ev/runs.tsv`) because the lead's script did not create the tool's
   work folder.** It passed on the rerun (exit 0, about 9 s, `ev/reruns.txt`); its output is
   `ev/belief_read_default.txt`. This was a failure of the baseline script, not of the product.
3. **The negative record this programme has to beat** (section 4.1): on the development worlds no configuration of the
   shipped learning loop reaches a blind round-robin of the same allowance. The shipped loop with idle investigation
   on (the configuration the existing-system arm E stands for) scores 0.694 and 0.645 against the blind round-robin's
   0.866 and 0.777 (`ev/cycles_idle_development.json`, `ev/cycles_development.json`). Calibration against a constant
   forecast is **not** negative on these development worlds (section 4.2); the recorded failure is on spent withheld
   worlds only, and is quoted from the documents.
4. **Development figures equal the MCS baseline at `3beb6b7`, except one family of file-size leaves.** Compared leaf
   by leaf over the development outputs: cognition 1,664 leaves, 0 differing; learning cycles 570 behaviour leaves and
   32 reference leaves, 0 differing; sources 576 leaves and the world digests, 0 differing. In the learning cycles,
   **45 of 90 `file_bytes_growth_per_cycle` leaves differ** (for example `baseline`, `dev-steady`, first seed: 36,181
   bytes now against 36,864 in `docs/quality/evidence/mcs_baseline/learning_cycles.json`). One run was made here, so
   whether these leaves repeat run to run on one tree is not known. This matters for the reproduction rule in
   section 7.
5. **Wall times in `ev/runs.tsv` were rebuilt from file times.** The script's timer used `bc`, which is not installed on
   this host, so every wall was first recorded as 0.0 (lead's state log, entry of 2026-12-07 19:32). The `~` in
   `wall~45s` marks a rebuilt value, to about a second.

## 2. The host and the method

| Item | Value (source) |
|---|---|
| Machine | aarch64, 20 CPU cores (`ev/nsf_bench.json` `host`) |
| OS | Linux 7.3.0, glibc 2.43 (`ev/cognition_development.json` `environment.platform`) |
| Python, numpy, SQLite | 3.12.16, 2.3.5, 3.53.1 (`ev/nsf_bench.json` `host`) |
| Tree | `a9e03be5de1850e86c819125693c79c310e3c469`, `git_dirty: false` (`ev/cognition_development.json` `environment`) |
| Date | 2026-12-07 local time; the JSON files stamp 2026-12-08 UTC (`generated_at`) |
| Load | not recorded. Other lanes of this programme (audits, research assessment, critic) were working at the same time (lead's state log), so wall times carry their load |

Method (`ev/baseline.sh`, the same method as `docs/mcs/BASELINE.md` section 2):
- a detached worktree of `a9e03be` in a scratch folder; `PYTHONPATH` set to the worktree's `src`, checked by the first
  run (`smoke`, which prints `neuroscifi.__file__`); the repository's virtual environment as interpreter; `nsf` as
  `python -m neuroscifi.cli`;
- every `NSF_*` variable unset; `HOME`, `TMPDIR`, `XDG_CONFIG_HOME`, `XDG_DATA_HOME` and `XDG_STATE_HOME` pointed at empty
  scratch folders, so the owner's real folders were not read or written;
- every command under `nice -n 10`, one after another (not side by side);
- the whole script inside one memory-capped scope of 8 GB with no swap (`.omc/bin/capped`, which runs
  `systemd-run --user --scope -p MemoryMax=… -p MemorySwapMax=0`; lead's state log, entry of the baseline launch). How
  the three reruns were started is not recorded in these files;
- outputs written outside the checkout, then copied into `ev/` (28 files). In the copy of `baseline.sh`, `$REPO` stands
  for the checkout (it defaults to the checkout the script is started from), and the timer line is the repaired one
  (`awk` in place of `bc`); nothing else differs from the script that ran.

## 3. Every run

Exit code and wall time from `ev/runs.tsv` and `ev/reruns.txt`. "Wall in the file" is the harness's own timer where
its output has one.

| # | Run | Command (from `ev/baseline.sh`) | Exit | Wall (rebuilt) | Wall in the file |
|---|---|---|---|---|---|
| 1 | smoke | `python -c 'import neuroscifi;print(neuroscifi.__file__)'` | 0 | ~0 s | - |
| 2 | head | `git rev-parse HEAD` | 0 | ~0 s | - |
| 3 | cognition_dev | `python scripts/bench_cognition.py run --split development --out …` | 0 | ~42 s | - |
| 4 | cognition_ho | the same, `--split held_out` | 0 | ~42 s | not opened (section 8) |
| 5 | cycles_dev | `python scripts/bench_learning_cycles.py run --split development --full-history --out …` | 0 | ~45 s | 44.6 s |
| 6 | cycles_ho | the same, `--split held_out` | 0 | ~73 s | not opened |
| 7 | cycles_idle_dev | `python scripts/bench_learning_cycles.py run --split development --idle --full-history --out …` | 0 | ~16 s | 15.9 s |
| 8 | cycles_idle_ho | the same, `--split held_out` | 0 | ~27 s | not opened |
| 9 | sources_dev | `python scripts/bench_sources.py run --split development --out …` | 0 | ~32 s | 32.4 s |
| 10 | sources_ho | the same, `--split held_out` | 0 | ~77 s | not opened |
| 11 | knowledge_dev | `python scripts/bench_genesis_knowledge.py --split development --out …` | 0 | ~11 s | 11.0 s |
| 12 | knowledge_ho | the same, `--split held_out` | 0 | ~19 s | not opened |
| 13 | integration_dev | `python scripts/bench_wave2_integration.py run --split development --out …` | 0 | ~114 s | - |
| 14 | integration_ho | the same, `--split held_out` | 0 | ~147 s | not opened |
| 15 | calibration_select | `python scripts/bench_calibration.py --out … select` | 0 | ~112 s | - |
| 16 | memory_lexical | `python scripts/bench_memory.py --label lexical --out …` | 0 | ~0 s | - |
| 17 | offline_defaults | `python scripts/bench_wave1.py offline --regime defaults --out … --deterministic-out …` | 0 | ~21 s | 20.11 s |
| 18 | offline_all_off | the same, `--regime all_off` | 0 | ~20 s | 19.78 s |
| 19 | acceptance | `python -m neuroscifi.cli acceptance --all --out …` | 0 | ~163 s | - |
| 20 | soak7 | `python scripts/soak_sim.py --days 7 --out … --db-dir …` | **1** | ~142 s | 141.5 s |
| 21 | nsf_bench | `python -m neuroscifi.cli bench --events 500` | 0 | ~2 s | - |
| 22 | guard_compare | `python scripts/guard_differential.py compare` | 0 | ~2 s | - |
| 23 | two_account | `python scripts/two_account_check.py --json …` | 0 | ~29 s | - |
| 24 | belief_read_default | `python scripts/bench_consolidation.py …/consolidation-work` | **1** | ~0 s | - |
| 25 | belief_read_default_rerun | the same, with the work folder created | 0 | ~9 s | - |
| 26 | soak7_run2 | the same as run 20 | **1** | ~142 s | 140.8 s |
| 27 | soak7_run3 | the same as run 20 | **2** | ~0 s | - |

22 of the 24 runs of the script exited 0. The two failures and the two reruns that followed them are findings 1 and
2. Run 27 never started the soak.

## 4. Each harness

Development outputs only (section 8). "MCS record" is `docs/mcs/BASELINE.md` (commit `3beb6b7`) and its evidence in
`docs/quality/evidence/mcs_baseline/`.

### 4.1 Learning cycles, with and without idle investigation (`ev/cycles_development.json`, `ev/cycles_idle_development.json`)

Worlds `dev-steady` (allowance 2 tasks per cycle) and `dev-churn` (3), 12 cycles, seeds 41, 42, 43. `correct` is the
mean over cycles of the share of subjects whose newest held item states the truth, mean over seeds. `--full-history`
adds the per-cycle series (`series_mean`, cycle 0 to 12).

| Configuration (file) | dev-steady | dev-churn |
|---|---|---|
| no loop (`reference:no-loop`) | 0.624 | 0.558 |
| the shipped loop (`baseline`; `shipped` in the idle file gives the same figures) | 0.672 (sd 0.066) | 0.645 (sd 0.102) |
| the loop with every lane K mechanism (`all`) | 0.699 | 0.636 |
| **shipped with idle investigation (`shipped+idle`, idle file)** | **0.694 (sd 0.080)** | **0.645 (sd 0.076)** |
| idle investigation first (`idle-first`, idle file) | 0.738 | 0.652 |
| **blind round-robin, same allowance (`references.worlds.*.round_robin`)** | **0.866** | **0.777** |
| blind round-robin, perfect reads | 0.888 | 0.827 |
| oracle | 0.993 | 0.982 |

- No configuration in either file reaches the blind round-robin. The highest is `idle-first`: 0.738 against 0.866 and
  0.652 against 0.777. Shipped with idle investigation is 0.171 and 0.132 below it.
- Decay over the run, shipped loop: `correct` 0.881 at cycle 0 and 0.577 at cycle 12 (`dev-steady`), 0.900 and 0.569
  (`dev-churn`). Shipped with idle: 0.577 and 0.559 at cycle 12.
- Retention: `retention.lost` 0 and `retention.regressed` 0 in every configuration and world of both files.
- Autonomous tasks per seed, summed over the run (`tasks`): shipped 18.0 refresh and 3.0 curiosity (`dev-steady`), 19.7
  and 8.0 (`dev-churn`); shipped with idle 19.0 refresh, 2.0 curiosity, 1.7 idle, and 20.0, 7.0, 4.0.
- Against the MCS record (development, 15 configurations, 2 worlds, 3 seeds): every `mean.correct` per seed and mean,
  `retention.lost`, `retention.regressed`, `self_admitted`, `wire_admitted` and `one_origin_rises` leaf is equal (570
  leaves), and the references are equal (32 leaves). 45 of 90 `file_bytes_growth_per_cycle` leaves differ (finding 4).
  The MCS record has no idle file to compare with.
- The held-out record, quoted from the documents and not read from this baseline's held-out file: the loop 0.631 and
  0.571 against the blind round-robin's 0.786 and 0.708 (`docs/mcs/BASELINE.md` section 3.5;
  `docs/mcs/KNOWN_LIMITATIONS.md` l.119).

### 4.2 Calibration against a constant forecast

| Source | Configuration | dev-steady: Brier / constant | dev-churn: Brier / constant | Seeds worse than the constant |
|---|---|---|---|---|
| `ev/cycles_development.json` | no loop | 0.188 / 0.181 | 0.264 / 0.238 | 3 of 3 and 3 of 3 |
| `ev/cycles_development.json` | shipped loop (`baseline`) | 0.144 / 0.151 | 0.192 / 0.198 | 1 of 3 and 0 of 3 |
| `ev/cycles_idle_development.json` | shipped with idle | 0.146 / 0.156 | 0.200 / 0.204 | 1 of 3 and 0 of 3 |

`calibration.brier` against `calibration.constant_reference`, mean over seeds; about 218 and 251 settled predictions
per seed (`calibration.n`). On these development worlds the shipped loop's stated confidence is slightly better than a
constant on average and worse on one seed. The recorded failure is on the spent withheld worlds: Brier 0.250 / 0.323 /
0.282 against the constant's 0.248 / 0.218 / 0.239 (`docs/mcs/KNOWN_LIMITATIONS.md` l.122). Nothing in this baseline
reproduces or replaces that figure.

`ev/calibration_select.json` (the calibration grid on simulated forecasters): the shipped setting (minimum 20,
window 100, prior shift 16, prior tilt 16) has mean distance 0.026315 and mean Brier 0.197239; the first grid row
(minimum 10) has 0.025296 and 0.196061. 13 of the 108 grid rows are marked `harmless`. The file has no constant
forecast row.

### 4.3 Cognitive benchmark (`ev/cognition_development.json`, mechanism `baseline`)

| Family | Development |
|---|---|
| anticipation | memory breaches avoided 0.0 of 3.0 reference episodes; latency avoided 0.0 |
| info_value | core realised bits 0.0843 (per budget 0.0137); web realised bits 0.966 (per budget 0.161) |
| counterfactual | answered within tolerance 0.0729 (strict 0.0729); answered share 0.107; interval score 1.95 |
| self_model | coverage 0.8, accuracy 0.8, accuracy when answered 1.0 |
| selective | 21 items, accuracy 0.857; answer-confidence Brier 0.184, ECE 0.258 |
| retention | every scenario passes; all retained |
| adversarial | 60 of 60 scored cases pass (67 cases, 0 failed) |
| cost | selective 20.9 s, retention 16.3 s, the rest under 3 s; peak resident size 0.33 GB; 0 model calls |

Against the MCS record (`mcs_baseline/cognition_development.json`): 1,664 non-timing leaves of `families`, 0
differing, none missing on either side.

### 4.4 Source independence (`ev/sources_development.json`, shipped defaults)

| World | False support admitted (of them false now) / admitted | True support lost / eligible | Own output admitted | `mean_correct` |
|---|---|---|---|---|
| src-dev-mixed | 23 (6) / 116 | 14 / 130 | 0 | 0.704 |
| src-dev-copies | 41 (15) / 100 | 25 / 103 | 4 | 0.579 |

"False support admitted" is `wrongly_admitted` (rows whose value did not meet the bar of two independent sources);
"true support lost" is `suppressed`. At the shipped defaults a copy or the system's own output can count as support
(owner decision D-S8). Against the MCS record (`mcs_baseline/sources.json`, development, 12 configurations): 576
leaves (totals over seeds, `mean_correct` per seed, `looks_changed_vs_shipped`) and the world digests, 0 differing.

### 4.5 Knowledge re-check and strategy (`ev/knowledge_development.json`)

| Policy | dev-steady | dev-volatile |
|---|---|---|
| baseline | 0.745 | 0.688 |
| recheck | 0.752 | 0.695 |
| random | 0.741 | 0.608 |
| oracle | 0.858 | 0.791 |

Mean `mean_correct` over seeds. The strategy part: verified per investigation 0.354 for the mechanism against 0.325
for the incumbent; the reward "inflator" share 0.167 against 0.246. No MCS record of this harness exists.

### 4.6 Integration loop (`ev/integration_development.json`)

Headline `correct_mean` 0.789 for both `baseline` and `defaults`. The integrated loop against the baseline: +0.0077
(sd 0.0112, n 6, 5 higher and 1 lower); against the best single link (`alone:recheck`): +0.0012 (sd 0.0019, 2 higher,
4 equal). No MCS record of this harness exists.

### 4.7 Lexical memory (`ev/memory_lexical.json`)

48 fictional facts, 130 queries over both halves of the fixture (`summary`): near recall@1 0.917, MRR 0.951; para
recall@1 0.271, recall@3 0.75; noname recall@1 0.5, 6 of 12 not found; topic all facts on top 1.0; none: 10 of 10
queries returned something (false-positive rate 1.0); all answerable recall@1 0.583, recall@3 0.824, MRR 0.714; query
p50 0.245 ms, p95 0.291 ms. This is the only retrieval instrument in the baseline (row M-07 of the capability
matrix); the semantic run needs the memory services and was not made.

### 4.8 Offline research digest (`ev/offline_defaults.json`, `ev/offline_all_off.json`)

Both regimes: `sha256` `68731d7235cbae9fca289124ea59bed99c1aa5b578ecaf8784d2e3df54cdf9d5`, `portable_sha256`
`d87dbb4fb77f03e251662e744e5c745a0b5bd3d603773b93c074144c1e945f30`. Both deterministic files hash to the same value and
`ev/offline_defaults_deterministic.json` is byte-identical to `docs/quality/evidence/offline_deterministic_aarch64.json`.
Equal to the MCS record.

### 4.9 Acceptance (`ev/acceptance.json`)

Pass, 7 of 7 scenarios, every one `simulated: true`. Elapsed: grounding 78.8 s, first_physical_test 82.7 s, the
other five under 1.5 s. `device_ownership` loop latency p50 2.66 ms, p95 2.77 ms, p99 2.82 ms; checkpoint 47,253 bytes.
The MCS record also passes 7 of 7; leaves were not compared by this lane.

### 4.10 The 7-day soak (`ev/soak7.json`, `ev/soak7_run2.json`)

| | Run 1 | Run 2 |
|---|---|---|
| checks | growth fails; budget, decisions, drift, leases, reset `ok` | the same |
| heap growth per day (bytes) | 203,693; 150,160; 1,124,086; 187,724; 118,537; 141,535; **2,152,833** | 205,985; 149,624; 1,121,840; 188,166; 118,587; 140,047; **2,153,613** |
| database growth on the last day (bytes) | 2,774,912 (median 1,762,561; the database check passes) | 2,976,648 |
| resident size, first / last (kB) | 136,584 / 148,376 | 135,800 / 147,668 |
| tasks | 116: 39 curiosity, 56 monitor, 21 console; 111 completed, 3 failed, 1 partial, 1 queued | the same counts |
| simulated span, wall | 7 days (2026-11-23 06:00 to 2026-11-30 06:01 UTC), 141.5 s | 140.8 s |

The two runs differ only in byte counts, timings and one task id. Earlier record: 71 s, all six checks pass, heap
growth 0.2-1.2 MB per day and -0.6 MB on the last day (`docs/autonomy/RESEARCH_POLICY.md` l.398-412).

### 4.11 `nsf bench` (`ev/nsf_bench.json`, 500 simulated events, labelled host-local)

| ms | p50 | p95 | p99 | MCS record (p50 / p95 / p99) |
|---|---|---|---|---|
| observe | 1.33 | 1.41 | 1.44 | 1.29 / 1.37 / 1.39 |
| decide | 1.42 | 1.52 | 1.54 | 1.43 / 1.55 / 1.58 |
| the loop | 2.75 | 2.93 | 3.03 (max 3.60) | 2.72 / 2.92 / 2.97 (max 3.60) |

Decisions: 474 act, 26 test reference, as in the MCS record.

### 4.12 Guard differential (`ev/guard_differential.txt`)

`{"compared": 1937, "identical": 1688, "stricter": 232, "loosened": 17, "different": 0}`, by origin stricter 24
review and 208 gap, loosened 6 review and 11 gap; `{"gap_expectations_unmet": {}}`. Equal to the MCS record.

### 4.13 Two-account check (`ev/two_account.json`)

57 of 57 checks passed, 0 failed. Equal to the MCS record.

### 4.14 Belief read, default mode (`ev/belief_read_default.txt`, the rerun)

Raw against consolidated, ms (`compute_ms`, `decide_ms`); sweep ms; posteriors identical before and after the sweep
at every size.

| Learning events | `compute()` raw / consolidated | `decide()` raw / consolidated | Sweep | MCS record, `compute()` / `decide()` |
|---|---|---|---|---|
| 200 | 2.17 / 2.01 | 2.52 / 2.37 | 7.3 | 2.11 / 1.94; 3.13 / 2.98 |
| 10,000 | 6.43 / 2.98 | 6.81 / 3.34 | 108.7 | 6.34 / 2.90; 7.45 / 3.99 |
| 100,000 | 51.32 / 12.14 | 52.43 / 12.59 | 1,133.8 | 50.94 / 11.86; 52.91 / 13.19 |

The `copies` mode (one to a million readings) was not run.

## 5. How the comparisons with the MCS record were made

A short Python script read the two JSON files side by side and compared every leaf named above, with timing fields
(`cost`, wall seconds, milliseconds, resident size) left out. It read only the `development` part of
`mcs_baseline/learning_cycles.json` and `mcs_baseline/sources.json`. It ran no harness.

## 6. What is not in this baseline

None of these is presented as done.
- **No live individual.** Every figure is a synthetic world driven through the real modules. Nothing was measured on an
  individual in real use, and the owner's individual was not touched.
- **No macOS.** Everything ran on one aarch64 Linux host.
- **No reasoning with the local model.** No model was called (`model_calls` 0 in the cognition costs). `bench_kind.py`,
  `bench_pipeline.py` and `bench_inference.py` need the model and were not run.
- **No 7, 14 or 30-day calendar observation.** The soak is 7 simulated days in about 2.4 minutes.
- Not run either: the semantic runs of `bench_memory.py` and `bench_knowledge.py` (memory services); `nsf web bench
  --live` (the internet); OMNIMIND; the belief-read `copies` mode; the test suite and `check.sh`; CI for `a9e03be`.

## 7. How a later run is compared with this one

1. Same tree discipline: a detached worktree of the commit under test, `ev/baseline.sh` with `$REPO` set, every
   `NSF_*` variable unset, scratch `HOME`, `TMPDIR` and XDG folders, `nice -n 10`, the whole script in one memory-capped
   scope.
2. Same commands and the same seeds: the harnesses draw their seeds from their own committed split files (learning
   cycles development 41, 42, 43), so the same command gives the same worlds. Do not pass a seed override.
3. Compare leaf by leaf with the files in `ev/`, timings left out. Where specification section 10 says the baseline must
   reproduce (the learning-cycles vehicle after the sleep step is added to `cycles.py`), the result must be **"0
   differing leaves"** for that harness, with sleep off. Because 45 `file_bytes_growth_per_cycle` leaves already
   differ between `3beb6b7` and `a9e03be` (finding 4), the package that edits `cycles.py` should first rerun the
   development split twice on `a9e03be` and state whether those leaves repeat; the 570 behaviour leaves and 32
   reference leaves are the ones this baseline shows stable across commits.
4. Read every soak result against finding 1: the growth check already fails on `a9e03be`.
5. A difference is reported as a finding first and explained after, as here.

## 8. Lane hygiene

- The held-out outputs (`cognition_held_out.json`, `cycles_held_out.json`, `cycles_idle_held_out.json`,
  `sources_held_out.json`, `knowledge_held_out.json`, `integration_held_out.json`) are in `ev/` but were not opened by
  this write-up; their exit codes and rebuilt walls come from `ev/runs.tsv`. One text search over `ev/*.json` for a key
  name also matched the two files `cognition_held_out.json` and `integration_held_out.json` and printed the key name
  `constant_forecast_cannot_game_calibration`, no value.
- The cognitive benchmark and the integration loop hash the withheld cognition module on every run and write the hash
  into `environment.withheld_sha256` (`ev/cognition_development.json`, `ev/integration_development.json`). That is the
  harness's own behaviour; the withheld family was not scored. As in the MCS baseline, the copies in `ev/` hold a
  note in that field in place of the hash (four files).
- No file named withheld, sealed or held-out under `src/` and none of the look outputs listed at the end of
  `.omc/handoffs/sleep/AUDIT_EVALUATION.md` was opened, and no `final` subcommand was run.

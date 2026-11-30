# MCS baseline evidence (Wave 0, commit `3beb6b7`)

What each file here is, and how to make it again. The reading of these files is
[docs/mcs/BASELINE.md](../../../mcs/BASELINE.md). Everything was run on 2026-11-30 in a detached worktree of `3beb6b7`
with `PYTHONPATH=$REPO/src` (the worktree's own package was checked to be the one imported), under `nice -n 10`, with
`XDG_CONFIG_HOME`, `XDG_DATA_HOME` and `XDG_STATE_HOME` pointed at empty scratch folders and `TMPDIR` at a short scratch
folder. No model, no service, nothing outside loopback. Paths inside the files are written `$REPO` (the checkout),
`$OUT` (the scratch output folder), `$TMPDIR` and `$VENV`.

The large raw outputs (learning cycles 0.5 MB per split, sources up to 1.2 MB, the offline benchmark's deterministic
tree) are not copied. Their summaries are, with the SHA-256 of each raw file, so a rerun can be checked against them.

| File | What it is | Made by (run from the checkout, `PYTHONPATH=src`) |
|---|---|---|
| `runs.tsv` | every command this lane ran, in order, with its exit code and wall time. The first two `cognition_*` rows (exit 1) are this lane's own setup error, not a product failure: Chromium refused a `TMPDIR` whose socket path was too long; both were rerun with a short `TMPDIR` (exit 0, later rows) | the lane's wrapper |
| `acceptance.json` | `nsf acceptance --all`: the 7 simulated scenarios, pass and metrics | `python -m neuroscifi.cli acceptance --all --out acceptance.json` |
| `guard_differential.txt` | exactly what the guard differential printed (stdout, then stderr) | `python scripts/guard_differential.py compare` |
| `offline_digest.json` | the offline research benchmark's digest at the defaults and with every setting off: `sha256`, `portable_sha256`, environment, wall seconds, the SHA-256 of the `--deterministic-out` file, and the SHA-256 of the recorded `offline_deterministic_aarch64.json` | `python scripts/bench_wave1.py offline --regime defaults --out X.json --deterministic-out X_det.json`, then the same with `--regime all_off` |
| `cognition_development.json`, `cognition_held_out.json` | the cognitive benchmark, every family except withheld, mechanism `baseline`. One field is changed from the raw output: `environment.withheld_sha256` (the harness hashes the withheld file on every run) is replaced by a note | `python scripts/bench_cognition.py run --split development --out X.json` and `--split held_out` |
| `learning_cycles.json` | summary of `bench_learning_cycles.py run` per split: per configuration and world, `mean.correct` per seed and its mean, retention lost/regressed, the self/wire/one-origin counters, wall seconds per run, file growth per cycle; the references' `mean_correct` (snapshot, round_robin, round_robin_perfect, oracle); `raw_sha256` of the full output | `python scripts/bench_learning_cycles.py run --split development --out X.json` and `--split held_out` |
| `sources.json` | summary of `bench_sources.py run` per split: per configuration and world, the totals over seeds (`wrongly_admitted` = false support admitted, `suppressed` of `eligible` = true support lost, `own_admitted`, ...), `mean_correct` per seed, `suppressed_contested` per seed, `looks_changed_vs_shipped`, wall seconds per run, world digests, `raw_sha256`. Also two held-out reruns of `echo_recognition` and `shipped` alone (the repeatability check of the one mismatch) | `python scripts/bench_sources.py run --split development --out X.json`, `--split held_out`, and `run --split held_out --config echo_recognition --config shipped` |
| `omni_artifacts_development.json`, `omni_today_development.json` | OMNIMIND's seven families, development split, subjects `artifacts` and `today` | `python scripts/bench_omni.py run --split development --subject artifacts --out X.json` (and `--subject today`) |
| `omni_forms_development.json`, `omni_cross_development.json`, `omni_learn_development.json`, `omni_learn_planner_only_development.json` | forms (the product planner), cross (the product relater), learn (the learner, and the planner alone), development split | `python scripts/bench_omni_forms.py run --family forms --split development --subject neuroscifi.acceptance.omni.subject:choose_form --out X.json`; `--family cross ... :relate`; `--family learn ... :make_learner`; `--family learn ... :make_planner_only` |
| `two_account.json` | the two-account check in a user namespace: every check with its detail | `python scripts/two_account_check.py --json X.json` |
| `belief_read_copies.json` | three runs, one after another, of the belief-read cost at 10,000, 100,000 and 1,000,000 consolidated readings (every sample once, one in ten twice, every sample twice): `compute()`, `decide()`, `learning_since()`, `explain()`, a forget, a sweep; one wall-clock call per cell per run, milliseconds | `python scripts/bench_consolidation.py WORKDIR copies 10000 100000 1000000` (WORKDIR a scratch folder; about 2.4 minutes per run here) |
| `belief_read_default.json` | the same tool's default mode: 200, 10,000 and 100,000 learning events, raw against consolidated, CPU time, minimum of 31 warm calls | `python scripts/bench_consolidation.py WORKDIR` |
| `nsf_bench.json` | `nsf bench`: observe, decide and the loop, p50/p95/p99/mean/max over 500 simulated events on a temporary instance | `python -m neuroscifi.cli bench --events 500` |

Not here, by rule: nothing withheld, sealed or unseen was opened, listed by content, scored or hashed by this lane, and
no `final` subcommand was run.

# Sleep

Status: 2026-12-08, wave S5. **Built; ships off; see [RESULTS.md](RESULTS.md).** No held-out look was made. With its
defaults sleep is not expected to make your Neuro agent better at anything, and nothing here shows that it does: in
the registered evaluation vehicle its research phase queued no task in 60 development instances, H1 reads
`inconclusive` because sleep's own records put its file growth at the registered margin, and the candidate-gain
hypothesis is not tested on held-out ([KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md) section 1). Whether sleep should
get a share of the daily allowance, or another place in the day, is the owner's pending decision D-S10. WebKit, macOS
and the 7, 14 and 30-day observations are not run (same file, section 7). The owner turns sleep on with
`nsf sleep config --on` or the console switch ([OPERATIONS.md](OPERATIONS.md)).

Sleep is the owner's programme (directive of 2026-12-07) for a scheduled, resumable cycle that uses the night window
for reflection, consolidation, research and checks, inside the existing individual and its rules. With its defaults
the first run cannot show a measured, durable gain; only a harness comparison of a candidate policy can.

## What this folder holds

| File | What it is |
|---|---|
| [RESEARCH_ASSESSMENT.md](RESEARCH_ASSESSMENT.md) | The literature assessment for the directive's section 1, by topic (consolidation, replay, complementary learning systems, curiosity, discovery, self-improvement and more), with what is worth building first and what is rejected |
| [CAPABILITY_MATRIX.md](CAPABILITY_MATRIX.md) | Every requirement of the directive (262 rows, 179 core) with what was built, the code and the test or evidence, and which phase can move which metric |
| [BASELINE.md](BASELINE.md) | The versioned baseline at `a9e03be`, before any sleep code; findings first (the 7-day soak's growth check already fails) |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Section 1: each capability the cycle uses, classed reuse, extend, connect, improve or new. Sections 2 to 10: what sleep is and is not, the package, data, lifecycle, budgets, the six phases as built, the words, the interface, the evaluation |
| [OPERATIONS.md](OPERATIONS.md) | Turning it on and off, schedule and time zone, budgets, what runs it, every `nsf sleep` command, reading a wake report, restarts and missed windows, upgrading to schema 27 and going back, forgetting, troubleshooting by word, macOS |
| [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md) | What is not built, built smaller, measured as a cost, found and left, or not verified, with its source; the pending decisions |
| [PREREGISTRATION.md](PREREGISTRATION.md) | Hypotheses, arms, metrics, thresholds and the verdict rule, committed before any sleep arm ran. Frozen: a change is a new registration |
| [RESULTS.md](RESULTS.md) | The development evaluation run (60 instances, 14 cycles) and its registered words, failures first; no held-out look |

## The directive's ten deliverables

From section 8 of the directive ("Deliver:"). Row IDs are those of [CAPABILITY_MATRIX.md](CAPABILITY_MATRIX.md),
whose rows say why a part is `not built`, `built: reduced`, `not run` or `not tested on held-out`. The status column
counts the rows of each deliverable by the matrix's status words on 2026-12-08. Some rows count under two deliverables
(7 and 1).

| # | Deliverable (the directive's words) | Matrix rows | Status of those rows | Where it is found |
|---|---|---|---|---|
| 1 | "Integrated autonomous cognitive sleep scheduling and lifecycle management" | S2-01 to S2-40, S0-03, S0-04 | 42 rows: built 24, built: reduced 11, measured 2, not built 5 | `src/neuroscifi/sleep/` `window.py`, `config.py`, `cycle.py`, `admit.py`, `foreground.py`; the pass in `webcortex/scheduler.py` and `start_cli.py`; [OPERATIONS.md](OPERATIONS.md); `tests/sleep/` |
| 2 | "Functional memory consolidation and experience-driven learning" | B-01 to B-22, P-17 | 23 rows: built 6, built: reduced 7, not built 9, measured 1 | phase B in `sleep/phases.py` (the existing sweep and lists only); merging, compression and re-weighting are not built (ARCHITECTURE.md section 7) |
| 3 | "Autonomous knowledge discovery and hypothesis investigation" | C-01 to C-14, D-01 to D-12 | 26 rows: built 7, built: reduced 8, not built 10, measured 1 | phases C and D in `sleep/phases.py`, `sleep/agenda.py`; the `sleep` path of `webcortex/autonomy.py`; the stop check in `tests/webcortex/test_sleep_stop_check.py` |
| 4 | "Evidence-driven metacognitive self-discovery" | A-01 to A-13, F-07 | 14 rows: built 3, built: reduced 8, not built 3 | phase A in `sleep/phases.py`; `sleep/snapshot.py`; the `sleep` section of `self_description.py` |
| 5 | "Controlled, independently evaluated recursive self-improvement" | E-01 to E-21, F-02, F-05, O-01 to O-05 | 28 rows: built 9, built: reduced 10, not built 5, measured 2, not run 1, not tested on held-out 1 | candidate policies and verdicts in the harness, `src/neuroscifi/acceptance/cognition/sleep_*.py`, `scripts/bench_sleep.py`; `sleep/data/policy_verdicts.json` (all `not_run`); nothing applies itself (D-S1) |
| 6 | "Persistent cognitive growth metrics and operational visibility" | M-26, M-29, R-16, A-10, A-11 | 5 rows: built 3, built: reduced 2 | `sleep_snapshots`; `scripts/sleep_longitudinal.py` ("not run" until a live individual has the data); `nsf sleep status`, `report`, `history` |
| 7 | "Integrated configuration and user interface controls" | U-01 to U-18, S2-05 to S2-08, S2-12 to S2-16 | 27 rows: built 20, built: reduced 6, not built 1 | the Sleep card `console/web/sleep.mjs` in Mind › Growth and `/api/sleep` in `console/server.py`; the Presence mapping in `presence/aggregator.py`; `sleep/cli.py` |
| 8 | "Automated functional, integration, recovery, security and regression tests" | P-06, R-21, S0-01, S2-27, S2-30, X-08 | 6 rows: built 5, planned: built 1 (R-21, the full suite, run at the merge) | `tests/sleep/`, `tests/webcortex/test_sleep_stop_check.py`, `tests/console/test_console_sleep.py`, `tests/e2e/test_console_sleep_e2e.py`, `tests/presence/test_aggregator_sleep.py`, `tests/acceptance/`; `scripts/sleep_demo.py` and `docs/quality/evidence/sleep_demo.json` |
| 9 | "Reproducible comparative cognitive evaluation results" | M-01 to M-29, P-11, P-12, P-16 | 32 rows: built 12, measured 12, built: reduced 2, not built 2, not run 3, not tested on held-out 1 | [BASELINE.md](BASELINE.md) and `docs/quality/evidence/sleep_baseline/`; [PREREGISTRATION.md](PREREGISTRATION.md) and `docs/quality/evidence/sleep_thresholds.json`; `scripts/bench_sleep.py`; [RESULTS.md](RESULTS.md) and `docs/quality/evidence/sleep_dev_14_verdict.json`, `sleep_dev_14_size.json`, `sleep_dev_14.json.gz` |
| 10 | "Concise architectural and operational documentation" | S1-01, S1-02, P-05, X-05 | 4 rows: built 4 | [ARCHITECTURE.md](ARCHITECTURE.md), [OPERATIONS.md](OPERATIONS.md), [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md), this README; the Sleep section of the main README |

The table was started in wave S0 and completed in wave S5 (specification section 17.5).

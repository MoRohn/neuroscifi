# Sleep

Status: 2026-12-07, wave S0. **Nothing is built yet: no sleep code is committed on branch `cognitive-sleep`; wave S1 has
just started.** When it is built, sleep ships off, and the owner turns it on with `nsf sleep config` or
the console switch.

Sleep is the owner's programme (directive of 2026-12-07) for a scheduled, resumable cycle that uses the night window
for reflection, consolidation, research and checks, inside the existing individual and its rules. With its defaults
the first run cannot show a measured, durable gain; only a harness comparison of a candidate policy can.

## What this folder holds

| File | What it is |
|---|---|
| [RESEARCH_ASSESSMENT.md](RESEARCH_ASSESSMENT.md) | The literature assessment for the directive's section 1, by topic (consolidation, replay, complementary learning systems, curiosity, discovery, self-improvement and more), with what is worth building first and what is rejected |
| [CAPABILITY_MATRIX.md](CAPABILITY_MATRIX.md) | Every requirement of the directive (262 rows, 179 core) with its planned status, package and reason, and which phase can move which metric |
| [BASELINE.md](BASELINE.md) | The versioned baseline at `a9e03be`, before any sleep code; findings first (the 7-day soak's growth check already fails) |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Section 1: each capability the cycle uses, classed reuse, extend, connect, improve or new, with the module and a reason |
| PREREGISTRATION.md | Being written (package S2-A): hypotheses, arms, metrics, thresholds, committed before any sleep arm runs |

## The directive's ten deliverables

From section 8 of the directive ("Deliver:"). Row IDs are those of [CAPABILITY_MATRIX.md](CAPABILITY_MATRIX.md);
packages are those of the plan. Where a row's status is `not built` or `planned: reduced`, the matrix says why.

| # | Deliverable (the directive's words) | Matrix rows | Where it will be found |
|---|---|---|---|
| 1 | "Integrated autonomous cognitive sleep scheduling and lifecycle management" | S2-01 to S2-40, S0-03, S0-04 | `src/neuroscifi/sleep/` `window.py`, `config.py` (S1-A), `cycle.py`, `admit.py`, `foreground.py` (S1-B); OPERATIONS.md (S5) |
| 2 | "Functional memory consolidation and experience-driven learning" | B-01 to B-22, P-17 | phase B in `sleep/phases.py` (S1-C); B-09 (merging duplicates) is not built |
| 3 | "Autonomous knowledge discovery and hypothesis investigation" | C-01 to C-14, D-01 to D-12 | phases C and D in `sleep/phases.py`, `sleep/agenda.py` (S1-C); the `sleep` path in `webcortex/autonomy.py` (S1-B) |
| 4 | "Evidence-driven metacognitive self-discovery" | A-01 to A-13, F-07 | phase A and `sleep/snapshot.py` (S1-C); the `sleep` section of `self_description` (S1-C) |
| 5 | "Controlled, independently evaluated recursive self-improvement" | E-01 to E-21, F-02, F-05, O-01 to O-05 | candidate policies and verdicts in the harness, `acceptance/cognition/sleep_*.py` (S2-A, S2-B); phase E reads the verdicts (S1-C); nothing applies itself (D-S1) |
| 6 | "Persistent cognitive growth metrics and operational visibility" | M-26, M-29, R-16, A-10, A-11 | `sleep_snapshots` (S1-B, S1-C); `scripts/sleep_longitudinal.py` (S2-B); `nsf sleep status`, `report`, `history` (S1-B, S1-C) |
| 7 | "Integrated configuration and user interface controls" | U-01 to U-18, S2-05 to S2-08, S2-12 to S2-16 | the Sleep card in the console's Growth view and `/api/sleep` (S3-A); the entity mapping (S3-B); `sleep/cli.py` (S1-B) |
| 8 | "Automated functional, integration, recovery, security and regression tests" | P-06, R-21, S0-01, S2-27, S2-30, X-08 | `tests/sleep/` (S1-A to S1-C); `scripts/sleep_demo.py` and `docs/quality/evidence/sleep_demo.json` (S1-D); the reviews (S1-R); the full suite (S5) |
| 9 | "Reproducible comparative cognitive evaluation results" | M-01 to M-29, P-11, P-12, P-16 | [BASELINE.md](BASELINE.md) and `docs/quality/evidence/sleep_baseline/` (S0); PREREGISTRATION.md (S2-A); `scripts/bench_sleep.py` (S2-B); RESULTS.md (S2-D) |
| 10 | "Concise architectural and operational documentation" | S1-01, S1-02, P-05, X-05 | [ARCHITECTURE.md](ARCHITECTURE.md) (section 1 now, the rest in S5), this README, OPERATIONS.md and KNOWN_LIMITATIONS.md (S5); the main README (S3-C) |

This table is started in wave S0 and completed in wave S5 (specification section 17.5).

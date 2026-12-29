# Testing and verification

> Part of the [NeuroSciFi guide](README.md). This text was the README's section of the same name until 2026-12-11, when the README became a shorter introduction; its words are unchanged except where marked.

```sh
bash scripts/check.sh                       # ruff, unit and integration tests, JavaScript checks, reproduction
bash scripts/e2e.sh                         # browser end-to-end: console, Pocket, Presence, voice, accessibility
nsf acceptance --all                        # simulated first-release milestones
python scripts/guard_differential.py compare   # the answer guard against its attack-tested reference
```

| Gate | Result |
|---|---|
| Quality gate (`bash scripts/check.sh`) | **20,772 tests** in the suite (collected on 2026-12-15 with conversation; 20,362 earlier that day with the living body; 20,291 on 2026-12-14 with foresight, its repairs, D-P5 and its review fixes; 20,279 before the review fixes; 20,269 before D-P5; 20,155 earlier that day on branch `pl-eval`; 19,630 on 2026-12-13, the 1.0 release candidate at `f4557e07`), some skipped unless asked for (live-service and platform tests, opt-in benchmark runs); 28 JavaScript checks. On the DGX Spark the tests are run folder by folder; CI runs them as 14 jobs side by side |
| Browser end-to-end (`tests/e2e`) | **903 tests** in Chromium, in 48 files (collected on 2026-12-13; 2 tests for WebKit only are left out), each file run alone; a test aborted by a change of the host's network is run once more and named. The two voice files use the running speech services. One Pocket shell test failed once in an earlier pass (once in five runs of its file); the cause is not known. The same tests can run in Playwright's WebKit, in a container; that is not Safari ([Testing](../operations/TESTING.md)) |
| Acceptance scenarios | 7 of 7 pass ([pre-registered](../quality/PREREGISTRATION_D1.md) D-1 redesign) |
| Reproduction | 8 of 8 analyses within tolerance |
| Answer guard differential | 1,937 inputs against the attack-tested reference: 0 unexplained differences, every change stricter or a proven exact restatement |
| Two-account install (`scripts/two_account_check.py`) | 57 of 57 checks with two real accounts, planted-link attacks included |

Rest and the learning process behind it are tested with a scripted model and a moved clock only (`tests/rest`, `tests/growth`).

CI runs the quality gate, the simulated milestones and the browser tests with an accessibility check on every push and pull request. A second workflow runs platform probes on GitHub's macOS machines on every push, and the same tests there every night and when started by hand; it is for information only (its probe job fails only when a probe itself breaks) and is not a check a change must pass to merge ([what it records](../platform/evidence/macos-ci/README.md)). Its first run, on GitHub's own macOS machine and not on a Mac Studio: 13,398 of the tests passed there, 470 did not and 52 were skipped, before any macOS work on them. Verified on the DGX Spark without root: the units' sandbox enforced by the kernel ([hardening](../operations/HARDENING_VERIFICATION.md)), Pocket's TLS chain with negative controls ([TLS](../operations/TLS.md#3-verified-on-the-reference-host-2026-11-22)), LUKS2 storage and zram swap, a 7-day accelerated autonomy soak that passed its six checks on 2026-11-22 ([soak](../autonomy/RESEARCH_POLICY.md#9-soak-results); in two reruns on 2026-12-07 its heap-growth check failed and the other five passed, [Sleep baseline](../sleep/BASELINE.md) finding 1), a live remote-inference contract ([remote inference](../architecture/COGNITIVE_INFERENCE.md#8-remote-providers-live-contract-2026-11-22)) and push through Google's FCM.

Release status: the 1.0 release candidate's record, with its repairs, journeys, support matrix and risks: [V1 release record](../release/V1_RELEASE_RECORD.md); the earlier [0.7.0 release acceptance](../qa/V0.7.0_RELEASE_ACCEPTANCE.md). The acceptance journeys A, B and C (`python -m neuroscifi.acceptance.journeys DIR`, a stand-in model, five seeds) and their evidence: [journeys](../release/evidence/journeys/README.md); after the repairs of 2026-12-13, A meets 24 of 24 checks, B 18 of 18, C 13 of 13 and the three on one individual 10 of 10, on every seed. All simulated results specify their hidden variables, source graphs and assumptions in code; the reference model, the sensory front end and the graph benchmark are separate components, and their results do not amount to an integrated human-level system.

<details>
<summary><b>Repository layout</b></summary>

```text
neuroscifi/
├── src/neuroscifi/
│   ├── instance/        persistent individual: beliefs, executive, governance, memory, graphs, checkpoints
│   ├── webcortex/       governed web research, claim verification, knowledge evolution, autonomy, nodes
│   ├── inference/       model-independent OpenAI-compatible inference gateway
│   ├── artifacts/       files in, results out: detection, guarded readers, relating, making, checking, the store
│   ├── voice/           Voice Cortex: engines, bridge, capture hub, transcripts, Voice check
│   ├── presence/        Presence Cortex: state aggregator and renderer
│   ├── resources/       memory and GPU monitoring, scheduling policy, idle unloading
│   ├── sleep/           sleep: windows, budgets, the resumable cycle and its phases, agenda, report
│   ├── mcs/             Metaplastic Cognitive System: prediction ledger, competence, the first mechanism (off)
│   ├── nervous/         acting in places you allow: authority, grants, levels, the loop, skills, the device mesh
│   ├── stack/           the four included services: pinned weights catalog, fetch, start, status, contract probe
│   ├── console/         loopback owner console
│   ├── pocket/          phone bridge, private CA, push and web client
│   ├── lab/             deterministic research analyses and benchmarks
│   ├── acceptance/      simulated first-release scenarios
│   ├── vendor_tufazip/  pinned upstream arithmetic coder
│   └── cli.py           the `nsf` command
├── deploy/              installer, systemd units, searxng/, vllm/, memory/, voice/, open-websearch/
├── tests/               unit, integration, JavaScript and browser end-to-end suites
├── scripts/             gate, benchmarks, reproduction, guard differential, two-account check
├── evidence/            reference outputs for the reproduction (numerical tolerance 1e-9)
├── research/            human-data workflow, timing runs and inputs
├── mobile/              Pocket guide and native Android and iOS collectors
├── docs/                architecture, knowledge, autonomy, voice, presence, operations, review and QA records
└── Architecture.md      the architecture brief (PDF alongside)
```

</details>

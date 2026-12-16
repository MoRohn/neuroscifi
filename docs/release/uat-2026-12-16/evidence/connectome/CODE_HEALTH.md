# Code health survey (read-only) for the final development run

Source: worktree `uat`, branch uat-2026-12-16. Scripts: `scripts/importgraph.py` (AST import graph: static imports only, so
`import_module`/string-registered modules look unused), `scripts/wordpins.py`. Raw: `raw/seam_sizes.txt`,
`raw/named_fanin.txt`, `raw/zero_nontest_importers.txt`, `raw/wording_pins.txt`. No suite was run.

## 1. Seam sizes (src = non-test importers in src/neuroscifi incl. acceptance/, tests = test files importing it)

| Module | Lines | src fan-in | tests | Longest functions | Note |
|---|---|---|---|---|---|
| nervous/loop.py | 2464 | 1 (nervous/runner.py) | 20 | attempt 126 (l.1155) | single entry, safest to change |
| nervous/verify.py | 1113 | 7 | 9 | none >120 | imported by loop, forethought, skills, organs |
| nervous/intent.py | 393 | 8 | 34 | none | many tests pin its output |
| webcortex/orchestrator.py | 3486 | 37 | 133 | read 227 (l.1715), _execute 197 (l.2753) | biggest blast radius; 37 importers are mostly acceptance/ benches |
| dialogue/turn.py | 263 | 6 | 4 | none | console, pocket, voice.bridge, scheduler, door, cli |
| dialogue/compose.py | 176 | 2 | 1 | none | only learn.py and turn.py |
| webcortex/working_memory.py | 106 | 1 | 2 | none | used only by reasoning.py:3414 (a lazy import) |
| console/server.py | 1283 | 3 | 42 | none | |
| pocket/server.py | 1944 | 9 | 34 | main 224 (l.1717), research 160 (l.899) | |
| voice/hub.py (session core) | 1708 | 2 | 16 | _deliver 183 (l.1097) | voice/bridge.py 944 lines, fan-in 2, tests 20 |
| instance/store.py | 1161 | 148 | 409 | none | do not change its API |
| cli.py | 73 | 2 | 125 | none | loads 25 modules from COMMAND_MODULES |

Functions over 300 lines in the whole tree: 4, none in the seam files: webcortex/consolidate.py:1823 `run` (305),
acceptance/scenarios.py:1635 (306), acceptance/mcs/final.py:1117 (309), acceptance/omni/withheld2_unknown_hostile.py:587 (307).
No seam file needs function-splitting to be fixed; the pain is size of modules (orchestrator 3.5k, governance.py 4.2k).

## 2. Dead or never-consulted on the default path

| Module | Evidence | Verdict |
|---|---|---|
| instance/executive.py (833 lines) `decide` | Non-test callers outside acceptance/: console/server.py:158,163 (HTTP routes), instance/cli_evidence.py:123 (CLI), self_description.py:462,835 (computed read-only, record=False). Zero callers in pocket/, dialogue/, webcortex/orchestrator, nervous/. Private helpers (`_decide`, `_observe`, `_policy`) are used by beliefs.py:1202, learning/*. | Not consulted by research/action/dialogue dispatch; reachable only from console routes, CLI and the self-description. Confirms the docs. |
| legacy_live.py (90) | one importer: lab/compression_bench.py (itself imported by nothing) | dead from the product; 5 tests |
| lab/ | cli.py, compression_bench, graph_compression_bench, profile_device, recalibrate: 0 importers (lab/cli.py is in COMMAND_MODULES, so a CLI entry); core, graph_bench, source_groups, context_recall are used by instance/beliefs, datasets, recall | mostly bench/CLI tooling |
| causal.py (492) | importers: instance/cli_imagine.py, acceptance/cognition/{adversarial,imagination} | only the imagine CLI and benches |
| graph_store.py (96) | instance/beliefs, files_cli, instance/cli | used, small |
| internal_state.py (428) | 7 importers: resources/cli, acceptance/cognition/*, others | check whether anything on the turn path reads it (importers are CLI/bench) |
| broadcast.py (167) | self_description, webcortex/autonomy, webcortex/scheduler | live |
| mcs/ | 22 src importers, 10 outside the package (instance/beliefs, governance, checkpoints, sleep/phases, learning/estimate, self_description) | live but off by default (M1 off per memory); mcs/cli.py 1877 lines, only CLI |
| learning/ | 27 importers; adapter/train.py, adapter/runner.py have no static importer (loaded by string/subprocess) | live behind sleep/learning cycle, ships off |
| nervous/mesh/ | loop.py, levels, cli import it; embody/home/sync reached only inside the package | live |

42 modules in src have no non-test static importer and are not CLI-registered (full list `raw/zero_nontest_importers.txt`):
artifacts/adapters/* (17, string-registered, so a false positive), acceptance/* benches (18), instance/cli_*.py (6, string-loaded),
instance/forget_rules.py (2061 lines, test-only importers: check `grep forget_rules src` for string loading before concluding it is dead),
machine/interfaces.py (86, no test either), lab/* tooling.

## 3. Duplicated mechanisms

| Concern | Parallel implementations (file) | Evidence |
|---|---|---|
| Recall / retrieval | instance/memory.py `retrieve` :222; instance/recall.py `run` :22 (a dataset benchmark, not a lookup); webcortex/semantic.py `rank` :329 (embed + rerank); dialogue/route.py `similar` :84 (token overlap over past turns, used for turn recall in dialogue/turn.py:155); webcortex/knowledge.py `query` :288 (topic cache; dialogue/turn.py `_known` :78) | five paths, four independent scorers: none shares code |
| Clock | `def now`/`_now`/`_clock`/`clock` in 15 classes: nervous/loop.py:602, forethought.py:271, mesh/delegate.py:90, levels/{cli:679,api_http:258,api_mcp:471,vision:385,structure_web:1305}, organs/cua.py:436, webcortex/orchestrator.py:918, sleep/cycle.py:1354, mcs/lifecycle.py:112, artifacts/store.py:468; plus 177 direct `time.time()` calls | no single seam: a test that fakes the clock needs the per-object hook; dialogue passes `now` as a parameter |
| Consolidation | instance/governance.py (4247), webcortex/consolidate.py (2127, `run` :1823, 305 lines), nervous/consolidate.py (700), sleep/cycle.py (1456) + sleep/phases.py (1542), dialogue "consolidate" (tests/dialogue/test_dialogue_consolidate.py) | five places that fold memory; sleep/phases.py is imported by only 1 module |
| Preferences / profile | dialogue/style.py (98, resolve of levels), instance/beliefs.py (1666), instance/information.py, pocket settings in pocket/server.py | no single owner of "how this person wants to be addressed" |
| Wording layers | agent_words.py (40, `words()` name substitution), presence/words.py (92, concept table), nervous/words.py (201, one table of operation words), voice/commands.py, dialogue/compose.py, plus literal prose in each server | at least four tables; agent_words.words() is the one name seam |
| Budgets | webcortex/config.py:32 MODE_BUDGETS; nervous/loop.py:175,194; nervous/intake.py:47; nervous/grants.py:39 DEFAULT_BUDGET; instance/schema.py:1883 NERVOUS_GRANT_BUDGET; sleep/config.py:42; learning/search.py:75; webcortex/cli.py:28 | grants.py:39 DEFAULT_BUDGET (defaults: 50/1000/0) and schema.py:1883 NERVOUS_GRANT_BUDGET (the largest allowed values: 1000/100000/1000) are not a duplicate (checked by the lane lead); budgets otherwise live per subsystem |

## 4. Test weight and risks

| Folder | `def test_` | Folder | `def test_` |
|---|---|---|---|
| webcortex | 1712 | learning | 426 |
| acceptance | 1349 | instance | 487 |
| nervous | 1152 | sleep | 353 |
| artifacts | 908 | inference | 345 |
| mcs | 886 | console | 291 |
| top-level test_*.py (103 files) | 1776 | e2e (browser, outside testpaths) | 590 |
| voice 218, dialogue 223, presence 159, foresight 166, machine 89, uat 81 | | | |

Counts are defs; `parametrize` appears 1670 times, so the docs figure holds: 19,880 collected outside e2e
(docs/release/V1_RELEASE_RECORD.md:244; the nervous handoff records 18,445 earlier).
Markers: only `live` and `live_services` (pyproject.toml:66). skip 65, skipif 63, xfail 0, slow 0, "rerun" 47 mentions (mostly
words), time.sleep 243, `timeout=` 639. No retry plugin.
CI: scripts/ci_shards.py emits 14 test jobs (3 x test_mcs_final by test, 2 acceptance, 2 mcs, 2 webcortex, 2 console/inference/presence/uat,
artifacts+instance+sleep+learning, top-level+voice, nervous+machine+foresight+dialogue) plus 2 browser shards; tests/ci_slices.py
slices by file (`i/n`) or by test (`i/n:tests`) through NSF_TEST_SLICE in tests/conftest.py. Whole `ci` run: 53 minutes on x86
(V1_RELEASE_RECORD.md:244); no job may exceed 60 minutes (ci.yml:64,127).

Wording pins (wordpins.py, a ceiling: counts any assert holding a literal of 5+ words): 2759 asserts in 450 files. Heaviest:
tests/test_install_script.py 104, mcs/test_cli_w4.py 85, inference/test_inference_reasoning.py 59, webcortex/test_claims.py 51,
test_uninstall_cli.py 45, webcortex/test_synthesis.py 41, webcortex/test_orchestrator.py 38, mcs/test_cli_w1.py 36,
test_resources_idle.py 34, acceptance/test_mcs_seal.py 34, acceptance/test_mcs_final.py 33, sleep/test_sleep_cli.py 33,
webcortex/test_intent.py 32, dialogue/test_dialogue_eval_measure.py 31, voice/test_commands_bridge.py 22.

Known flaky (from .omc/handoffs, not in docs/release): presence eye-limit test (figure concept/eyes race), console microphone race,
Pocket focus test (closed 2026-12-11), nervous test_end_to_end trash test (needed 9 reruns), e2e test_history_list timing flakes,
test_answer_frame route.fetch after context close, console research-journey "Research queued" transient (nervous.md:792-850,
onboarding.md:20, v1.md:232). Browser suite: WebKit never run on this host.
Environment-bound: 21 tests mention port 18431 (tests/conftest.py:155 guard; test_real_ports_guard.py, e2e voice check):
need the e2e `nospeech` plugin on this host; tests/test_version.py:54,82, test_install_script.py:667-675 and test_release_qualify.py read git
`rev-parse HEAD` (re-run after committing); unquoted CI differences are in memory (LD_LIBRARY_PATH, fonts, slower runners).

## Recommendations for the final run

1. Fix at the narrow seams first: nervous/loop.py (one importer, nervous/runner.py), dialogue/turn.py and compose.py (6 and 2 importers). Avoid changing signatures in webcortex/orchestrator.py (37 importers, 133 test files) and instance/store.py (148 / 409).
2. Any wording fix: change the string in one table (agent_words.py, nervous/words.py, presence/words.py) and `grep -rn` the old sentence in tests first. Expect breaks in test_install_script.py, mcs/test_cli_w*.py, webcortex/test_claims/synthesis/orchestrator/intent.py, test_uninstall_cli.py, voice/test_commands_bridge.py. Update tests and product in one commit.
3. Do not wire executive.decide into dispatch as a fix: it has no caller on the pocket/dialogue/webcortex path, and learning/mcs/beliefs read its private helpers; touching it moves 69 test files.
4. Add one clock seam instead of patching each of the 15 `now`/`_clock` methods, only if a finding is time-related; otherwise leave it (177 `time.time()` calls).
5. If a finding is "memory not recalled", decide which of the five retrieval paths the turn should use (dialogue/route.similar + knowledge.query today) before editing; semantic.rank is not wired into dialogue turns.
6. Run per-folder, not whole: use the 14 CI slices (`NSF_TEST_SLICE=i/n` with the folder args from scripts/ci_shards.py) under a memory cap; run the browser suite only for ask-box/UI changes.
7. Before concluding, rerun tests/test_version.py, test_install_script.py and test_release_qualify.py after committing (they read HEAD) and expect the known flaky list above to fail under load; rerun alone before treating as regression.
8. Leave alone: lab/, legacy_live.py, mcs/cli.py, learning/adapter, acceptance/ benches. They are tool code with test pins and no effect on the default path.

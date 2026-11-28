# Preservation of existing behaviour (deliverable 9: "Complete Regression Report")

Status: 2026-11-27, written on `omni-docs2` from `omnimind` at `21193c4`; Wave O-3's rows (lanes FX3 to FX7 and the
four security checks) added by documentation lane 3 at `b67377c`; the fifth check, lane FX8 and the screenshot and
console lanes added by documentation lane 4 at `324f41e` (2026-11-28), the sixth check and the main session's runs before the third look from `ab9dd92`. This page collects what each lane, each
reviewer and finally the main session measured about the system that existed before OMNIMIND: the offline research
digest, the sentence guard's differential, the test suites, the acceptance scenarios, the two-account check and the
browser suite, each with its commit and counts. **The main session's final validation ran on `55f89be`** (the clean
commit that pins the drivers beside the look rule; the section at the end): every check it ran passed. It did not
run CI, x86_64, a real model, real phones or a screen reader.

Sources: the lane reports (`lane-*.md`) and review reports in the main session's scratch folder, and the main
session's log (`.omc/handoffs/omnimind.md`); none of these is tracked by git. The committed reference for the digest is
`docs/quality/evidence/offline_deterministic_aarch64.json`.

## The first screen

- **The final validation at `55f89be` passed every check it ran** (below): 8,472 passed in the non-browser suite,
  235 in the browser suite, the guard 0 different, the digest unchanged in both regimes, acceptance 7 of 7, two
  accounts 56 of 56.
- **Nothing existing changed at the defaults, by every check run**: the offline digest is byte-identical in
  both regimes, the guard differential reports 0 different, `nsf acceptance --all` passes 7 of 7, the two-account
  check passes 56 of 56, and the default import path of the new package needs only numpy. Last checked by the code
  reviewer's second pass at `09bfff6`, by fix lane F4 at `1aa7eb6` and by the main session at `55f89be`.
- **Deliberate changes to existing behaviour** (each a fix, listed below): the audit's defects closed by lane S, the
  console heat map's colours (now gray, the owner's palette rule), the gateway's handling of dict content and tool-call
  arguments, the bound on `nsf archive unpack`, and a new console view that is on by default.
- **The browser suite was not run from lane FX3 to lane FX7, and 4 of its tests had gone stale** (they expected "They
  DISAGREE" in a made document where the relater says "Cannot tell" since lane FX5's ruling C6): the screenshot lane
  found them failing on `c367fac`; CI would have failed on them. The console lane updated them to the relater's
  current answer and ran the whole browser suite: 234 passed, 2 failed (Pocket layout tests under load; both pass
  alone), 1 skipped.
- **Not run anywhere in OMNIMIND**: CI (it needs a push, which is the owner's decision; the code reviewer estimates
  the added test time at about 2.3 minutes locally and says the check job fits its 40-minute cap only if CI is no
  more than about 2.2 times slower than this host); x86_64; macOS and Windows (the decode guard's memory limit is
  Linux-only there).
- **Flaky tests seen under load**: four, each passed on rerun or alone, none in code OMNIMIND touched, and one e2e
  failure in fix lane F4 that did not recur but whose name was not captured (table below).

## What each lane and reviewer measured

| when | commit | non-e2e suite | browser (e2e) | digest, both regimes | guard differential | acceptance | two-account |
|---|---|---|---|---|---|---|---|
| lane B2 | `a48bdf0` | 6,801 passed, 0 failed (chunks) | not run | not stated | not stated | not stated | not run |
| integration lane, items 1-8 | `3af83ef` | 7,638 passed + 1 voice timing failure that passed on rerun | G2 explorable 8 of 8 | same | 0 different | 7 of 7 | not run |
| merge of `main` with Wave 4 (lane main) | `1a00f50` | 7,726 passed, 23 skipped, 0 failed | 22 passed (the rest not run) | same | not stated | not stated | not run |
| integration lane, final | `4604f38` (`c1f5f2f`) | 8,025 passed, 0 failed | G2 explorable 8 of 8 | same | 0 different | 7 of 7 | not run |
| integration lane 2 | `38f80a7` / `505b55b` | 8,205 passed, 23 skipped, +1 setup error that passed on two reruns | G2 explorable 8 of 8 | `68731d72...` both | 1,937 compared, 0 different | 7 of 7 | 55 of 55, then 56 of 56 with the artifacts line |
| lane U (console view) | `841c3a0` | 8,230 passed, 23 skipped, 0 failed | all of `tests/e2e`: 236 run, 235 passed, 1 skipped (+1 flaky failure that passed on rerun) | `68731d72...` both | 1,937 compared, 0 different | not stated | 56 of 56 |
| fix lane F1 | `b4798aa` | 8,243 passed in chunks, +1 failure fixed in the same lane (an adapter UAT reusing a name; then 41 of 41) | G2 explorable 8 of 8 | `68731d72...` both, 0 differing leaves | 0 different | 7 of 7 | 56 of 56 |
| fix lane F1, after merging `omnimind` | `bb113ab` | chunks: 548 + 1,073 + 2,485 + 1,735 + 1,527 + 946 passed; 2 failures: a race in lane U's test (fixed) and `test_follow_restart` (passed alone 2 of 2; `tests/voice` 208 of 208) | console artifacts + G2: 19 passed | `68731d72...` both, 0 leaves | 0 different | 7 of 7 | 56 of 56 |
| fix lane F3 | `a0c7491` | 8,353 passed in chunks, +1 failure (the same console race, present at `29aeee6` too; fixed, then 6 of 6 runs) | all of `tests/e2e` by file group: 42 + 49 + 48 + 62 + 27 passed (1 skipped), `test_ui_matrix.py` 7 of 7 on one run | `68731d72...` both | 1,937 compared, 0 different | 7 of 7 | 56 of 56 |
| main session, merged tree | `09bfff6` | artifacts + console + guards + all acceptance: 2,224 passed, 4 skipped (not the whole suite) | not run | not run | not run | not run | not run |
| code review, second pass | `09bfff6` | `tests/artifacts` 1,526 (80 s); `tests/console` (63 s against 49 s on `main`); `tests/test_no_home.py` 3 passed | not run | 0 differing leaves, both | 1,937 compared, 0 different (232 stricter, 17 loosened, as before) | not run | 56 of 56 |
| measurement review, second pass | `09bfff6` | benchmark tests 160 passed | not run | not run | not run | not run | not run |
| fix lane F4 | `1aa7eb6` | chunks: acceptance 580 (4 skipped; withheld-cases and final run as tests), instance 1,073, artifacts 1,588, console 134 (with the guard tests), presence + inference + voice + data 1,620 (9 skipped), uat 246 + 1 failure (`test_artifact_adapters`, adapted in `1aa7eb6`; `test_uat_rollback.py` then 42 passed; the whole uat chunk not re-run), top-level 740, webcortex 2,485 | all of `tests/e2e` in 4 chunks: 73 + 60 + 49 passed, last chunk 52 passed, 1 skipped, 1 failure that did not recur on a re-run (its name not captured: **unverified as a flake**) | 4,116 leaves, 0 differing, both | 1,937 compared, 0 different | 7 of 7 | 56 of 56 |
| Wave O-3, lane FX3 | `403fd61` | artifacts (+ withheld2 test) 1,784; acceptance 568 (4 skipped; sealed and final files left out); console 116; artifact-touching others 210 (not the whole suite) | not run | `68731d72...` both | 1,937 compared, 0 different | not run | not run |
| Wave O-3, lane FX4 | `83a2453` and follow-ups | artifacts 1,845; acceptance 568 (4 skipped); console + references + packaging 281 (not the whole suite) | not run | `68731d72...` both | 1,937 compared, 0 different | not run | not run |
| Wave O-3, lane FX5 (C1 to C6) | `07c7688` | artifacts 2,155; acceptance 543 (4 skipped); top-level 740; console + inference + presence + uat 1,773 + 2 failures (console subprocess 20 s timeouts under parallel load; `test_console_api.py` alone 33 passed); voice 208; instance 697 + 376; webcortex 582 + 536 + 899 + 467 + 1 failure (`test_cli.py::test_ask_inline_then_inspect_review_refresh_and_forget`, failing identically on `6328828`) | not run | byte-identical both | 1,937 compared, 0 different | not run | not run |
| Wave O-3, lane FX5 last part (withdrawal) | `ec1b8bc` | artifacts 2,161; acceptance 543 (4 skipped); console 116; top-level 740; instance 697 + 376 (webcortex, voice, presence, inference, uat not re-run) | not run | byte-identical both | 1,937 compared, 0 different | not run | not run |
| Wave O-3, lane FX7 | `781f037` | artifacts 2,234; acceptance 543 (4 skipped; sealed and final files left out); console 116; instance 1,073; webcortex 2,484 (9 skipped) + 1 failure under parallel load (`test_soak_sim.py::test_three_simulated_days_stay_inside_the_budgets_with_no_stuck_leases`, passed alone); development 512 / 12 / 0 / 0 (not the whole suite as one run; e2e, JS and `reproduce.py` not run) | not run | byte-identical both | 1,937 compared, 0 different | not run | not run |
| Wave O-3, the four security checks | `f2efbea`, `ec46b71`, `252786a`, `4f66291` | not run | not run | `68731d72...` both, at each | 1,937 compared, 0 different, at each | not run | not run |
| Wave O-3, the fifth security check | `c367fac` | not run | not run | byte-identical to the recorded file, both | 1,937 compared, 0 different | not run | not run |
| Wave O-3, the screenshot lane | `fdb1d73` | not run (no `src` or `tests` change) | `test_console_artifacts_e2e.py`: 7 passed, **4 failed** (stale: "They DISAGREE" expected, "Cannot tell" shown) | not run | not run | not run | not run |
| Wave O-3, the console lane | `a1403fe` | `tests/console` 118; `tests/artifacts -k "console or view or artifact_page"` 66; `test_f4_forget_hold.py`, `test_f4_guard_once.py`, `test_launch_sites.py` 15; `test_uat_wave0_equivalence.py`, `test_uat_rollback.py` 48 (not the whole suite); `node tests/js/*.mjs` 8 of 8 | all of `tests/e2e`: **234 passed, 2 failed, 1 skipped** (18 min); the 2 (`test_presence.py::test_small_screens_console_and_pocket[390]`, `test_ui_matrix.py::test_pocket_matrix[dark]`) pass alone (5 passed) | not run | 1,937 compared, 0 different | not run | not run |
| Wave O-3, lane FX8 | `ac2f4f9` (merged at `324f41e`) | the main session's runs at `324f41e`: `pytest tests/artifacts` exit 0 (count not reported), `tests/console` 118 passed; `tests/acceptance` figure not reported to this record (**unverified** here); development 512 / 12 / 0 / 0; opened unknown 170 / 1 / 0 of 171, hostile 62 of 62; `reproduce.py` 8 verified; ruff clean | not run (nothing in the browser's path touched) | byte-identical both | 1,937 compared, 0 different | not run | not run |
| Wave O-3, the sixth security check | `324f41e` | not run | not run | byte-identical to the recorded file, both | 1,937 compared, 0 different | not run | not run |
| Wave O-3, the main session before the third look | `3427801` | development 512 / 12 / 0 / 0 and cross 60 of 72; driver pins equal; the suite not run (the full validation was not a precondition; it is run afterwards on the merged tree: [FINAL_REPORT.md](FINAL_REPORT.md), end) | not run | not run | not run | not run | not run |
| fix lane F5 | `bf3dac6` | the suites its brief names: artifacts 1,602, console + uat 363, acceptance 233 (omni) + 347 (4 skipped; the rest); the whole suite not re-run as one run (instance, webcortex, presence and others not re-run; nothing they import changed but one help string) | `test_console_artifacts_e2e.py` 11 passed (the rest not run) | 4,116 leaves, 0 differing, both | 1,937 compared, 0 different | not run | not run |

`scripts/reproduce.py`: 8 of 8 verified at every lane that ran it (integration lanes, U, F1, F3). `node` on
`tests/js/*.mjs`: 8 of 8 at the integration lanes, U, F1 (merged) and F3.

Also measured by the code reviewer at `09bfff6`: the 91 modules of the artifacts package and `neuroscifi.cli` import
only numpy beyond the standard library; with `console.server`, `console.artifacts` and `presence.aggregator` also
zstandard; both are default dependencies.

## Deliberate changes to existing behaviour

| change | lane | at the defaults | evidence |
|---|---|---|---|
| The gateway refuses message parts it cannot count and screen (image, audio, malformed parts) | S (`feaed2a`) | honest text unchanged | `tests/inference/test_inference_gateway.py`; ADR-070 |
| `.npy` / `.npz` headers and zip directories checked before numpy allocates; plain files only, bounded reads, named errors instead of tracebacks | S (`9129457`) | honest files give byte-identical outputs | `tests/test_input_files.py` |
| Forget reaches imagined records that name a forgotten root, encoded values included | S (`38079c4`) | nothing removed when nothing names the root | `tests/instance/test_erasure.py` |
| Voice engines: a port held by another account's process is not used; reply sizes capped | S (`6d6c10c`) | unchanged for this deployment's own services | `tests/voice/test_http_engines.py` |
| Web setting changes leave one audit row each | S (`950beaf`) | new `deletion_log` rows of kind `web_setting` | ADR-070 |
| An honest `savez_compressed` of constant data is accepted (lane S's ratio rule removed) | F1 (`aac5bca`) | honest files no longer refused | `test_input_files.py::test_an_honest_npz_of_constant_data_is_not_refused` |
| The gateway refuses dict content and privacy-screens tool-call arguments | F1 (`aac5bca`) | text content unchanged | `test_inference_gateway.py::test_dict_content_is_refused_and_tool_call_arguments_are_screened` |
| `nsf archive unpack` stops at 16 GiB of output, checked before each block is decoded; nothing is written | F3 (`30fe2f9`) | honest archives unchanged | `tests/test_files_cli.py` |
| The console's heat map is a gray ramp with a slash on negative cells (was white, blue and rust) | U (`51c5a5d`) | an existing view looks different | `tests/e2e/test_console.py` (assertion deliberately updated), `tests/console/test_palette_rule.py` |
| The console shows a new view, "Made and kept" (`console_artifacts`, default **on**); existing routes and the security headers unchanged to the character | U | a new view at the defaults | `test_console_artifacts.py::test_every_route_needs_the_session_token_and_sends_the_unchanged_headers`; ADR-079 |
| The "Made and kept" view says a refused upload's reason, reads a relation from its source, calls a workbook a workbook, gives technical detail in words; its example request is "how do they compare?"; `GET /api/artifacts/<id>` gains two fields (`from_this`, `note_kinds`; for a workbook `sheet`, `table`) | the console lane (`6a07fee` to `a1403fe`) | display only; no setting, store, decoder or relater change; one browser test's expectation updated (stale, above) | `tests/console/test_console_artifacts.py`, `tests/e2e/test_console_artifacts_e2e.py` |
| Schema 19 to 21 (artifact tables; `form_outcomes`): forward-only; an upgraded file cannot be opened by an older build | A, L | the individual's file is upgraded when opened | `docs/operations/MIGRATIONS.md` §2; `test_migrations.py::test_rollback_facts` |

Everything else OMNIMIND added is reached only through new owner commands (`nsf inspect`, `nsf artifact ...`, `nsf
form ...`) or settings that are off by default.

## Flaky tests seen under load

| test | seen | rerun | touched by OMNIMIND |
|---|---|---|---|
| `tests/voice/...test_follow_restart` (voice timing) | integration lane (`3af83ef`), F1 merged (`bb113ab`) | passed alone (2 of 2); `tests/voice` 208 of 208 | no |
| `tests/test_phone_setup.py::test_the_setup_page_serves_its_files_and_the_certificate_only` (setup error) | integration lane 2 | the file alone 16 passed; again on `505b55b` | no |
| `tests/e2e/test_console_autonomy_e2e.py::test_a_notification_is_claimed_only_with_a_delivered_question` | lane U | passed alone; the file 8 of 8 twice | no |
| `tests/e2e/test_ui_matrix.py::test_pocket_matrix[dark]` (geometry), once `console overview 320 light` | F3 | fails 1 of 3 at the base `29aeee6` too, 2 of 4 at F3 | no |
| `tests/console/test_console_artifacts.py::test_make_is_bounded_and_one_at_a_time` | F1, F3 | a race in lane U's own test: fixed (`bb113ab`, `a0c7491`) | yes (fixed) |
| one test of the e2e chunk with pocket UAT, phone setup and voice (name not captured) | F4 | the same chunk re-run: no failure | unknown (**unverified as a flake**) |
| two console subprocess tests (20 s timeouts) | FX5, under parallel load | `tests/console/test_console_api.py` alone 33 passed | no |
| `tests/webcortex/test_cli.py::test_ask_inline_then_inspect_review_refresh_and_forget` | FX5 (failing identically on `6328828`) | not a flake: a fixed-date test the real clock passed; fixed in pull request #10 (tests only, merged into `main` as `1f7ad1c`, into `omnimind` as `25b6081`); not seen in FX7's webcortex run | no |
| `tests/webcortex/test_soak_sim.py::test_three_simulated_days_stay_inside_the_budgets_with_no_stuck_leases` | FX7, while `tests/instance` ran beside it | passed alone (61 s) | no |
| `tests/e2e/test_presence.py::test_small_screens_console_and_pocket[390]` (the Pocket root not visible in time) and `tests/e2e/test_ui_matrix.py::test_pocket_matrix[dark]` (layout read mid-scroll) | the console lane, whole browser suite on the shared machine | passed alone (5 passed) | no (Pocket pages the lane did not touch) |
| `tests/e2e/test_console_artifacts_e2e.py::test_the_view_in_both_themes_and_at_phone_width_with_axe` (4 parametrisations) | the screenshot lane, on `c367fac` | not a flake: a stale expectation ("They DISAGREE") after lane FX5's ruling C6; updated by the console lane to assert the current answer and that no verdict link is stored | yes (updated) |

## Final validation at the final commit (the main session, on `55f89be`)

Run by the main session on the clean commit `55f89be` (fix lanes F1 to F5 merged, these documents, the look rule and
the driver pins), before the withheld looks.

| check | command | result |
|---|---|---|
| lint, the whole non-browser suite, JavaScript, reproduction | `scripts/check.sh` | **ALL CHECKS PASSED**: ruff clean; 8,472 passed, 22 skipped, 35 subtests in 1,481 s; the JavaScript checks, including the explorable runtime's 77; reproduce |
| acceptance | `nsf acceptance --all` | pass, 7 of 7 |
| sentence guard | `scripts/guard_differential.py compare` | 1,937 compared: 1,688 identical, 232 stricter, 17 loosened, **0 different** |
| two accounts | `scripts/two_account_check.py` | 56 of 56 |
| offline digest | `scripts/bench_wave1.py offline`, defaults and all off | `68731d7235cb...` (portable `d87dbb4fb77f...`) in both regimes, equal to the recorded one |
| cognitive benchmark | `bench_cognition.py run`, development and held-out | completed |
| browser suite | `bash scripts/e2e.sh` | 235 passed, 1 skipped in 1,078 s; none of the tests seen to flake under load failed in this run |
| OMNIMIND development, every family and subject (the look rule's precondition) | `scripts/bench_omni.py run --split development` (artifacts and today); `scripts/bench_omni_forms.py run --split development` (forms, cross, learn) | reproduced exactly: artifacts 512 right / 12 cannot / 0 wrong / 0 failed of 524 (today's system 55 right = 25 intake answers + 30 correct "cannot", 1 wrong, 1 failed); forms 107 good of 133, 0 bad, 0 violations; cross 72 of 72; learn 0.8158 / 0.7617 against the planner alone 0.5871 / 0.5842 |
| CI check job | needs a push (the owner's decision) | **not run** |

One slip, stated: the main session's script's first attempt at the two seven-family development runs failed at once
because a scratch folder did not exist; the folder was created and both runs were taken again (the results above).
Not run anywhere: CI, x86_64, a real model, real phones, a screen reader.

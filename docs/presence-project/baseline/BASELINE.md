# Project PRESENCE: functional and performance baseline (work package 1C)

This is the "before" that every later PRESENCE change is compared with: which tests pass, which do not, and how fast
the console and Pocket are, on the commit the `presence` branch was cut from. It serves the directive's section 1
("establish a functional baseline ... before modifying the implementation"), section 15 ("measure and compare pre-
and post-redesign") and section 16 ("maintain ... a recoverable baseline").

## 1. The branch point

| | |
|---|---|
| Commit | `dc6408552bb67ed92af739610f19a9d3c802374c` (2026-12-02 10:15 -0500, "Merge: the Metaplastic Cognitive System as built ...") on `main`; branch `presence` cut there |
| Recover it | `git checkout dc6408552bb67ed92af739610f19a9d3c802374c` (or `git worktree add <dir> dc64085`) |
| Python | 3.12.16 (`.venv`), pytest 9.2.0 |
| Node | v26.13.0 |
| Playwright | 1.64.1 (Python package) |
| Chromium | 156.0.8078.4, Playwright build 1248, full Chromium in new headless mode (`tests/e2e/conftest.py:launch_chromium`) |
| WebKit | 27.2, Playwright build 2370: downloaded, but it CANNOT START on this machine (it is built for Ubuntu and needs five libraries this Arch system lacks; see `census.json`, `browsers.webkit`). Nothing in this baseline was run in WebKit. |
| Machine | aarch64 (Cortex-X925 / Cortex-A725, 20 cores), Linux 7.3.0-3.1-omarchy, 121 GB RAM; the owner's live, shared machine, with other agents and containers running |

## 2. Functional baseline: the non-e2e suite

Run by the coordinator on dc64085, 2026-12-02, in memory-capped chunks (it was not run again for this package).
Every chunk passed.

| Chunk | Passed | Failed | Skipped | Duration |
|---|---:|---:|---:|---:|
| `tests/mcs` | 2216 | 0 | 0 | 627 s |
| `tests/instance` | 1171 | 0 | 0 | 152 s |
| `tests/acceptance` without `test_mcs_final.py` | 1235 | 0 | 4 | 711 s |
| `tests/acceptance/test_mcs_final.py` | 330 | 0 | 0 | 1299 s |
| `tests/artifacts` | 2327 | 0 | 0 | 116 s |
| `tests/test_*.py` | 1019 (35 subtests) | 0 | 0 | 253 s |
| `tests/console` + `tests/inference` + `tests/presence` + `tests/uat` | 1796 | 0 | 9 | 534 s |
| `tests/voice` | 281 | 0 | 0 | 83 s |
| `tests/webcortex` | 2905 | 0 | 9 | 558 s (1 warning) |
| **Total** | **13280** | **0** | **22** | **4333 s (72 min)** |

### What the 22 skips are

Found by running only the skipped tests with `-rs` (a few seconds each; the counts match the chunk totals exactly).
Every one is an opt-in test, gated on an environment variable or a key, not a broken one.

| Chunk | Count | Tests | Reason given |
|---|---:|---|---|
| acceptance | 3 | `test_cognition_monitoring.py:32,50,62` (the shipped calibration is the development fit; held-out claim Brier; unfitted claim score) | `set NSF_BENCH_COGNITION=1` (slow benchmark) |
| acceptance | 1 | `test_cognition_bench.py:514` (`test_full_development_run_is_deterministic`) | "the full cognitive benchmark (about a minute); set NSF_BENCH_COGNITION=1" |
| console+inference+presence+uat | 9 | `tests/inference/test_inference_remote_live.py` (all 9) | "live remote-provider contract; set NSF_LIVE_REMOTE=1 and NSF_REMOTE_*" (contacts a real model provider) |
| webcortex | 6 | `test_providers.py:630` (4), `test_net.py:745` (1), `test_openwebsearch.py:339` (1) | "live internet test; set NSF_LIVE=1" (`tests/webcortex/conftest.py`) |
| webcortex | 3 | `test_live_providers.py` (3) | "no usable Brave key" (the test run points NSF_SEARCH_KEY_DIR at an empty folder, by design) |

## 3. Functional baseline: the browser suite (`tests/e2e`)

`pyproject.toml` excludes `tests/e2e` from the default run (`norecursedirs`), so it is run by naming it. It needs
Playwright's bundled full Chromium (`launch_chromium`), which is installed. Servers run in-process on free ports
against temporary databases (`tests/e2e/conftest.py:Bridge`, and each file's own Spark or console helper); the
suite-wide fixtures of `tests/conftest.py` apply (private XDG_RUNTIME_DIR and XDG_STATE_HOME, empty
NSF_SEARCH_KEY_DIR, refusing stack runners).

Run for this package on dc64085 (with the scratch XDG_* and NSF_SEARCH_KEY_DIR set as well), 2026-12-02 10:19,
load average 2.67 at the start:

    .omc/bin/capped env XDG_CONFIG_HOME=... XDG_DATA_HOME=... XDG_STATE_HOME=... XDG_RUNTIME_DIR=... NSF_SEARCH_KEY_DIR=... \
      .venv/bin/python -m pytest -q -rfEs -p no:cacheprovider --junitxml=... <the 24 files below, by name>

**Result: 226 passed, 4 failed, 0 skipped, in 886 s (14 min 46 s).** The 4 failures are all intermittent: each
passed when the 4 were run again on their own (4 passed in 14.5 s).

Not run: `test_voice_e2e.py` and `test_voice_check_e2e.py`. They use the deployed speech services (Whisper on
127.0.0.1:18431, Kokoro on 127.0.0.1:18432) and, for one scenario, vLLM on 127.0.0.1:8811 and SearXNG on
127.0.0.1:8888, which are the owner's running `neuroscifi-*` containers; they skip only when those are down. Running
them would talk to the live containers, which this package must not do. (`test_voice_degraded_text_only_still_works`
also stops and restarts the speech containers; it is opt-in with `NSF_VOICE_DEGRADED=1`.)
`test_pocket_push_e2e.py` did not skip: the crypto extra it needs (`neuroscifi.pocket.push`) is installed.

| File | Passed | Failed | Skipped | Time (s) |
|---|---:|---:|---:|---:|
| `test_a11y_tree.py` | 3 | 0 | 0 | 15.9 |
| `test_caution_e2e.py` | 2 | 0 | 0 | 9.5 |
| `test_console.py` | 18 | 0 | 0 | 67.6 |
| `test_console_artifacts_e2e.py` | 14 | 0 | 0 | 55.5 |
| `test_console_autonomy_e2e.py` | 8 | 0 | 0 | 15.6 |
| `test_console_research.py` | 5 | **1** | 0 | 36.8 |
| `test_console_uat.py` | 27 | **1** | 0 | 78.2 |
| `test_focus_kept.py` | 3 | 0 | 0 | 25.6 |
| `test_g2_explorable_e2e.py` | 8 | 0 | 0 | 8.3 |
| `test_phone_setup_e2e.py` | 2 | **1** | 0 | 10.0 |
| `test_pocket.py` | 13 | 0 | 0 | 30.2 |
| `test_pocket_autonomy_e2e.py` | 1 | 0 | 0 | 2.8 |
| `test_pocket_caution_e2e.py` | 2 | 0 | 0 | 5.8 |
| `test_pocket_handoff_e2e.py` | 6 | 0 | 0 | 20.4 |
| `test_pocket_outbox_e2e.py` | 5 | **1** | 0 | 10.5 |
| `test_pocket_push_e2e.py` | 7 | 0 | 0 | 19.6 |
| `test_pocket_research_e2e.py` | 12 | 0 | 0 | 46.5 |
| `test_pocket_signing_e2e.py` | 2 | 0 | 0 | 7.9 |
| `test_pocket_uat.py` | 42 | 0 | 0 | 80.7 |
| `test_presence.py` | 19 | 0 | 0 | 95.0 |
| `test_presence_perf.py` | 1 | 0 | 0 | 138.7 |
| `test_reasoning_console.py` | 3 | 0 | 0 | 12.7 |
| `test_t4_ux.py` | 16 | 0 | 0 | 63.1 |
| `test_ui_matrix.py` | 7 | 0 | 0 | 28.5 |
| **24 files** | **226** | **4** | **0** | **885 (sum of test times)** |

### The pre-existing failures (recorded, not fixed)

| Test | First error line | Run again |
|---|---|---|
| `test_console_research.py::test_keyboard_reaches_every_enabled_button[knowledge-Knowledge]` | `AssertionError: ['Failed to load resource: net::ERR_NETWORK_CHANGED', ...]` (3 such console errors) | passed |
| `test_console_uat.py::test_history_question_and_follow_up_in_the_research_view` | `AssertionError: ['Failed to load resource: net::ERR_NETWORK_CHANGED']` | passed |
| `test_phone_setup_e2e.py::test_add_a_phone_from_the_console_to_a_paired_phone` | `AssertionError: assert ([] == [] ... first extra item: 'Failed to load resource: net::ERR_NETWORK_CHANGED'` (7 such errors) | passed |
| `test_pocket_outbox_e2e.py::test_a_question_written_offline_waits_and_is_sent_once_when_back` | `AssertionError: assert (3 == 2)` at `test_pocket_outbox_e2e.py:86` (three `research_submit` bodies were posted where the test allows two: the try that failed offline and the one send) | passed once; intermittent (below) |

The first three are one cause: Chromium reported `net::ERR_NETWORK_CHANGED` for requests to 127.0.0.1, which it
does when the host's network interfaces change during the run (on this host, container networking); the tests
count any console error as a failure. The README already records failures of this kind ("two had met a network
change on the host").

The Pocket outbox failure is a real intermittent fault, not the host. To find how often, the whole file was run 23
more times on its own, about 11 s a run:

- `test_a_question_written_offline_waits_and_is_sent_once_when_back` failed with the same `assert (3 == 2)` in 6 of
  the 14 runs where the failing test was named (and 2 further runs of 5 had one unnamed failure);
- `test_a_lost_reply_is_asked_again_and_queues_one_task` failed in 2 of those 14 runs, and in 2 of 4 other runs,
  with `playwright._impl._errors.TimeoutError: Locator.click: Timeout 30000ms exceeded.` waiting for
  `#outboxsend` (the only test in the file that clicks it, `test_pocket_outbox_e2e.py:111`); those runs take about
  40 s instead of 11 s.

So the file fails roughly every second run; the extra `research_submit` (a waiting question sent twice when Pocket
comes back online) is the defect to look at, and the lost-reply timeout may share its cause.

## 4. Performance baseline

Measured by `scripts/ui/presence_perf.py` on dc64085, 2026-12-02 10:43 to 11:19, in Chromium 156.0.8078.4,
3 repeats of 3 views at 3 viewports (27 runs, all completed, no page errors), run as

    .omc/bin/capped env PYTHONPATH=src .venv/bin/python scripts/ui/presence_perf.py --scratch <scratch folder>

The script's docstring defines every measurement. In short: each run is a fresh browser context against in-process
servers on free ports (the console with fixture research, offline; the Pocket bridge with research on), with
XDG_CONFIG_HOME, XDG_DATA_HOME, XDG_STATE_HOME, XDG_RUNTIME_DIR, NSF_SEARCH_KEY_DIR and NSF_MEMORY_DIR in a scratch
folder and the stack's command runners refusing. Motion is on (no reduced-motion emulation), the scale factor is 1,
and there is no CPU or network throttling.

- `console-landing`: the console's overview, loaded with its token.
- `console-research`: the Research view with the finished report of a fact-verification task open. It is reached
  in-app from the landing, so its load figures are those of the console document; `open_report_ms` is the in-app
  step (Research link, then "Open research task").
- `pocket-home`: Pocket's home, paired. The load is measured on a returning visit (the context's second load). A
  reload forgets a pairing kept in tab memory (POC-07), so the phone pairs after that load (`pair_ms`); the frames,
  the idle minute and the input latency are measured paired.

The load average was 2.9, 3.3 and 2.7 (1 minute) at the start of repeats 1, 2 and 3; every run's own load average
is in `perf.json` (`loadavg_1_5_15_before`; 1.55 to 3.91). The machine has 20 cores.

Each cell is the **median (min–max)** of the 3 repeats. **wide** marks a range above 25% of the median: those
repeats do not agree closely, and the median must not be read as more precise than the range. Times are in ms,
idle figures cover 60 s, heap is the JS heap after a forced GC, `idle_cpu_pct` is renderer main-thread busy time
as a percentage of one core, `raf_chains_max` is the most requestAnimationFrame callbacks run in one frame.

#### console-landing

| Metric | 390x844 | 820x1180 | 1440x900 |
|---|---:|---:|---:|
| ttfb_ms | 2.4 (1.8–3.7) **wide** | 1.8 (1.5–2.2) **wide** | 2.2 (1.8–2.5) **wide** |
| fcp_ms | 64 (44–80) **wide** | 40 (40–68) **wide** | 52 (40–64) **wide** |
| dcl_ms | 103.7 (86.5–122) **wide** | 75.6 (69.2–110.3) **wide** | 70.2 (68.6–81.4) |
| load_ms | 111 (93.2–135.8) **wide** | 84.1 (76.2–123.1) **wide** | 79.3 (73.3–86.9) |
| load_resources | 27 (27–27) | 27 (27–27) | 27 (27–27) |
| load_transfer_bytes | 507501 (507499–508068) | 507436 (507227–507468) | 507468 (507413–507472) |
| entity_first_commit_ms | 114.6 (98.6–136.4) **wide** | 84.6 (82–131.6) **wide** | 86 (77–87.2) |
| first_focusable_ms | 114.6 (63.3–136.4) **wide** | 84.6 (82–131.6) **wide** | 86 (77–87.2) |
| frames_10s | 601 (601–601) | 601 (600–601) | 601 (601–601) |
| frame_interval_ms_p50 | 16.7 (16.7–16.7) | 16.7 (16.7–16.7) | 16.7 (16.7–16.7) |
| frame_interval_ms_p95 | 16.7 (16.7–16.8) | 16.7 (16.7–16.7) | 16.7 (16.7–16.8) |
| frame_script_ms_p50 | 0.3 (0.3–0.3) | 0.3 (0.2–0.3) **wide** | 0.3 (0.2–1.2) **wide** |
| frame_script_ms_p95 | 1.3 (1.2–1.5) | 1.3 (1.3–1.3) | 1.3 (0.4–1.3) **wide** |
| raf_chains_max_10s | 1 (1–1) | 1 (1–1) | 1 (1–1) |
| idle_task_s | 8.827 (7.843–10.856) **wide** | 7.692 (6.469–8.794) **wide** | 7.058 (6.942–9.462) **wide** |
| idle_cpu_pct | 14.712 (13.072–18.094) **wide** | 12.82 (10.781–14.657) **wide** | 11.764 (11.57–15.77) **wide** |
| idle_heap_before_kb | 2528.6 (2475.4–2530.2) | 2468.5 (2442.4–2540.7) | 2508 (2475.8–2531.2) |
| idle_heap_after_kb | 2510 (2509.3–2511.1) | 2466.4 (2457.8–2512.7) | 2509.5 (2437.6–2522.6) |
| idle_requests | 3 (3–3) | 3 (3–3) | 3 (3–3) |
| idle_bytes_received | 1743 (1742–1743) | 1742 (1741–1743) | 1742 (1742–1742) |
| idle_entity_frames | 3093 (3090–3601) | 3094 (3093–3601) | 3096 (3092–3601) |
| idle_raf_chains_max | 1 (1–1) | 1 (1–1) | 1 (1–1) |

#### console-research

| Metric | 390x844 | 820x1180 | 1440x900 |
|---|---:|---:|---:|
| ttfb_ms | 2.1 (1.9–2.3) | 1.9 (1.8–2) | 2 (1.8–2) |
| fcp_ms | 60 (32–64) **wide** | 64 (48–84) **wide** | 64 (36–132) **wide** |
| dcl_ms | 86.1 (57–100.8) **wide** | 85.6 (68.4–120.5) **wide** | 80.9 (61.9–173.6) **wide** |
| load_ms | 91.1 (61.2–109.1) **wide** | 91.1 (75.1–133) **wide** | 86.7 (65.6–182.2) **wide** |
| load_resources | 27 (27–27) | 27 (27–27) | 27 (27–27) |
| load_transfer_bytes | 507467 (507444–507471) | 507467 (507410–507469) | 507473 (507453–507473) |
| entity_first_commit_ms | 95.4 (64.8–109.5) **wide** | 95 (80.7–133.4) **wide** | 91.1 (68.9–189.6) **wide** |
| first_focusable_ms | 95.4 (64.8–109.5) **wide** | 80.7 (76–133.4) **wide** | 91.1 (68.9–189.6) **wide** |
| open_report_ms | 370.9 (291.6–485.4) **wide** | 545.9 (307.3–566.2) **wide** | 439.7 (355.5–441) |
| input_next_frame_ms_p50 | 4.6 (4–14.5) **wide** | 11.6 (10.4–16.7) **wide** | 15.2 (13–16.7) |
| frames_10s | 0 (0–0) | 601 (601–601) | 601 (601–601) |
| frame_interval_ms_p50 | n/a | 16.7 (16.7–16.7) | 16.7 (16.7–16.7) |
| frame_interval_ms_p95 | n/a | 16.7 (16.7–16.7) | 16.7 (16.7–16.8) |
| frame_script_ms_p50 | n/a | 0.3 (0.2–1.3) **wide** | 0.2 (0.2–1.2) **wide** |
| frame_script_ms_p95 | n/a | 1.5 (0.3–1.5) **wide** | 0.3 (0.3–1.5) **wide** |
| raf_chains_max_10s | 0 (0–0) | 1 (1–1) | 1 (1–1) |
| idle_task_s | 0.027 (0.022–0.035) **wide** | 11.33 (7.828–12.28) **wide** | 11.573 (10.199–15.736) **wide** |
| idle_cpu_pct | 0.045 (0.037–0.059) **wide** | 18.884 (13.046–20.467) **wide** | 19.289 (16.999–26.227) **wide** |
| idle_heap_before_kb | 2926.1 (2904.9–2940.4) | 3081.4 (3074–3100.6) | 3039.6 (3006.4–3087.2) |
| idle_heap_after_kb | 2931.5 (2910.3–2945.1) | 3062.9 (3033.7–3067.7) | 3062.5 (3030.4–3104) |
| idle_requests | 3 (3–3) | 3 (3–3) | 3 (3–3) |
| idle_bytes_received | 1741 (1741–1742) | 1742 (1742–1743) | 1741 (1741–1741) |
| idle_entity_frames | 0 (0–0) | 3601 (3601–3601) | 3601 (3601–3601) |
| idle_raf_chains_max | 0 (0–0) | 1 (1–1) | 1 (1–1) |

#### pocket-home

| Metric | 390x844 | 820x1180 | 1440x900 |
|---|---:|---:|---:|
| ttfb_ms | 8.6 (5.9–8.7) **wide** | 7.2 (6.4–13.8) **wide** | 7.7 (6.1–9.5) **wide** |
| fcp_ms | 76 (52–88) **wide** | 52 (48–68) **wide** | 68 (60–72) |
| dcl_ms | 109.1 (95.9–135) **wide** | 88.2 (81.9–89.4) | 90.6 (81.6–110.6) **wide** |
| load_ms | 113 (101.5–138.5) **wide** | 93.5 (86.8–94.5) | 95.8 (84.7–114) **wide** |
| load_resources | 30 (30–31) | 30 (30–31) | 31 (30–31) |
| load_transfer_bytes | 410862 (359869–434949) | 410862 (410862–434949) | 434949 (410862–434949) |
| entity_first_commit_ms | 108.8 (102.6–119.5) | 98.2 (81.6–98.7) | 96.1 (80.9–115.1) **wide** |
| first_focusable_ms | 37.3 (32.7–47.7) **wide** | 31.4 (27.1–35.3) **wide** | 47.6 (31.6–53.3) **wide** |
| pair_ms | 206.1 (172.6–241.5) **wide** | 156.5 (120.2–194.4) **wide** | 169.8 (147.2–196.1) **wide** |
| input_next_frame_ms_p50 | 14.3 (12.9–23.3) **wide** | 18.3 (12.5–26) **wide** | 12.4 (9.8–27.4) **wide** |
| frames_10s | 601 (600–601) | 600 (599–601) | 600 (600–601) |
| frame_interval_ms_p50 | 16.7 (16.7–16.7) | 16.7 (16.7–16.7) | 16.7 (16.7–16.7) |
| frame_interval_ms_p95 | 16.8 (16.7–16.8) | 16.7 (16.7–16.8) | 16.7 (16.7–16.8) |
| frame_script_ms_p50 | 0.4 (0.3–0.4) | 0.4 (0.3–1.7) **wide** | 0.4 (0.4–1.7) **wide** |
| frame_script_ms_p95 | 1.8 (1.6–1.9) | 1.8 (1.7–1.9) | 1.9 (1.8–1.9) |
| raf_chains_max_10s | 1 (1–1) | 1 (1–1) | 1 (1–1) |
| idle_task_s | 12.488 (9.673–13.388) **wide** | 13.622 (10.625–14.782) **wide** | 9.582 (9.056–11.414) |
| idle_cpu_pct | 20.813 (16.122–22.313) **wide** | 22.704 (17.708–24.637) **wide** | 15.97 (15.093–19.024) |
| idle_heap_before_kb | 2984.7 (2925.2–2985.7) | 2985.7 (2743.6–3085.3) | 2918.9 (2872.3–2943.4) |
| idle_heap_after_kb | 3051.7 (2998.1–3135.7) | 3040.8 (2792.2–3041.7) | 3046.2 (2996.9–3091) |
| idle_requests | 22 (22–22) | 22 (22–22) | 22 (22–22) |
| idle_bytes_received | 33959 (33957–33961) | 33956 (33938–33961) | 33951 (33950–33959) |
| idle_entity_frames | 3601 (3600–3601) | 3600 (3596–3601) | 3600 (3600–3601) |
| idle_raf_chains_max | 1 (1–1) | 1 (1–1) | 1 (1–1) |

### What the repeats say

- **Load and first-commit times are wide but small.** They are tens of milliseconds over loopback (DOMContentLoaded
  70 to 110 ms, load 80 to 115 ms, first entity commit 85 to 115 ms by median), and the spread between repeats is up
  to 2.8 times the fastest (the research view at 1440x900: DOMContentLoaded 61.9 to 173.6 ms). Compare after the redesign only with the same script on the same machine, and only
  differences well outside these ranges.
- **Frame pacing agrees exactly.** Wherever the entity runs, it runs at the display rate: 600 frames in 10 s,
  interval p50 16.7 ms and p95 16.7 to 16.8 ms, one rAF chain, renderer scripting p95 0.3 to 1.9 ms per frame
  by median (single repeats reach 1.5 ms in the console and 1.9 ms in Pocket).
- **Idle CPU is wide, and partly for a reason, not noise.** Console landing: 11.8 to 14.7% of one core by median
  (range 10.8 to 18.1%). In repeat 1 the entity stayed at the display rate for the whole idle minute; in repeats 2
  and 3 it settled to the 30 fps ambient rate for its last ~17 s (about 55 s after load, as `test_presence_perf.py`
  also found: 55.6 s). Pocket home: 16 to 23% by median; the console research view at 820 and 1440: 19%.
- **The entity is off screen in two views**, and the numbers show it:
  - Console research at 390x844: the opened report puts the entity off screen and nothing else animates, so the
    loop pauses (0 frames, 0.05% CPU idle). The same view at 820 and 1440 keeps the entity in view (60 fps, 19% CPU).
  - Pocket home after pairing: Pocket moves the page down (scrollY 956 at 1440x900, 3790 at 390x844), so the hero
    entity is off screen and paused at every viewport. The 60 fps frames counted there are those of the 22 px
    header indicator (`svg.pc-ind`), which keeps the loop at the display rate on its own.
- **Network at idle is constant.** Console: 3 requests a minute (the presence long-poll), about 1.7 kB. Pocket:
  22 requests a minute (`/api/presence`, `/api/research_list` and `/api/self_status` 6 each, `/api/voice_status`
  4), about 34 kB.
- **Pocket grows a little while idle.** JS event listeners went from 140 to 146 over the idle minute in all 9
  Pocket runs, and the heap after a forced GC rose in 8 of 9 (by 13 to 150 kB; median of all 9: +125 kB). The
  console's listeners and DOM nodes did not change.
- **Input latency** (key press to the first task after the next frame): 4.6 to 15 ms by median in the console's
  question field, 12 to 18 ms in Pocket's; the fastest is the 390x844 research view, where the entity loop is
  paused. Single presses reach 18 to 43 ms (`next_frame_ms_max` per run in `perf.json`).
- **Pocket's measured load was served by its service worker in only 2 of 9 runs** (`service_worker_controlled`),
  which is why its transferred bytes take three values (359,869, 410,862 and 434,949).

### The existing `test_presence_perf.py`

It passed in the e2e run above (138.7 s). Its measurements (written to the temp folder; `NSF_UPDATE_PERF_DOCS` was
not set, so `docs/presence/perf/measurements.json` is unchanged) are copied into `perf.json` under
`test_presence_perf`. In brief, on the presence gallery at 1280x900 and 390x844: continuous motion at 304 to 305
frames in 5 s, interval p50 16.7 ms and p95 16.7 to 16.8 ms, renderer scripting p95 1.6 ms at x1 CPU and 0.9 ms at
x4; 200 transitions changed the heap by -5.4 to +112.3 kB with no new DOM nodes or listeners and at most one
loop; the console at rest settled after 55.6 s and then drew 301 ambient frames in 10 s (30 fps) with renderer
scripting p95 1.3 ms and one completed request.

## 5. What could not be measured, and why

- **Battery.** Headless Chromium has no battery, and power cannot be read per page on this machine.
- **GPU, compositor and presentation time.** rAF intervals measure the main thread's frame cadence, not when
  frames reached the screen or how many the compositor dropped.
- **Whole-browser CPU and memory.** `TaskDuration` is the renderer main thread only (not the GPU or browser
  processes, nor the in-process Python servers). `JSHeapUsedSize` is the JS heap only, not the process's resident
  memory.
- **Input latency on the console landing.** The overview has no text field in view (`#askObjective` is in the
  Research view), so that cell is "n/a".
- **Bytes sent while idle**, and the bytes of a long-poll still open when the idle minute ends. Only bytes
  received by finished requests are counted.
- **WebKit and Firefox.** CDP `Performance.getMetrics` exists only in Chromium, and the brief asks for Chromium.
- **Real phones and real networks.** Viewports are emulated on a desktop-class aarch64 CPU over loopback, with no
  CPU or network throttling. `test_presence_perf.py` has the x4 CPU-throttled entity figures.
- **The two voice e2e files.** They were not run, for the reason given in section 3.

## 6. The idle census, second count (package 1D)

`tests/e2e/census.py` now holds two methods. Method 1 is package 1B's first-screen census, unchanged; method 2
(`census_two`, PRESENCE_ARCHITECTURE.md §11, ADR-103) counts (a)-(f) as (i) the first screen and (ii) the whole idle
document, counts containers by role and visible boundary instead of by tag, finds visually hidden words by what they
look like (g), and lists the controls behind closed disclosures (h), each judged against `docs/ui/feature-parity.json`.
Compare method 2 only with method 2: its containers include landmarks (header, nav, main), so its count (i) is 1 to 7
higher than method 1's on the same page.

Measured on a `git archive` copy of `dc64085` (the product imported from that copy, asserted), Chromium 153 as in 1B,
the eight viewports, both themes, the same fixture state, census-only:
`scripts/ui/presence_capture.py --census-only --browsers chromium --commit dc64085… --check census.json`. The run
reproduced every method-1 count of `census.json` exactly (48 entries; "census matches"), three times. The new key
`census_two` holds the counts, `measured_at`, the commit, `method: 2` and the inventory's SHA-256. Light and dark gave
the same counts everywhere.

Sum (a)+(b)+(c)+(d), method 2 (ranges over the class's viewports; phone 320/390/430, tablet 820×1180/1180×820,
desktop 1440/1920/2560):

| | Count (i) | Count (ii) | Words (i) | Words (ii) | (g) words | (h) controls |
|---|---|---|---|---|---|---|
| console, phone | 12-15 | 98 | 49-129 | 467 | 10 | 1 |
| console, tablet | 27-28 | 98 | 162-195 | 467 | 10 | 1 |
| console, desktop | 34-47 | 98 | 212-384 | 467 | 10 | 1 |
| Pocket paired, phone | 10-14 | 93 | 30-55 | 526 | 322 | 45 |
| Pocket paired, tablet | 32-41 | 93 | 88-153 | 526 | 322 | 45 |
| Pocket paired, desktop | 34-48 | 93 | 95-231 | 526 | 322 | 45 |
| Pocket unpaired, phone | 10-18 | 55 | 53-72 | 211 | 181 | 33 |
| Pocket unpaired, tablet | 26-41 | 55 | 94-133 | 211 | 181 | 33 |
| Pocket unpaired, desktop | 32-50 | 55 | 106-188 | 211 | 181 | 33 |

Count (ii) does not change with the viewport on these pages: nothing on them is hidden or shown by width. Most of
(g) is words in `hidden` elements of the landing sections that no inventory row with a conditional `shows` covers
(Pocket's state-dependent boxes: the pairing form, the outbox, the voice consent and confirmation, the research
section before pairing); the visually hidden words proper are the skip links and the console's hidden table captions,
which rows name, and Pocket's voice field label "Message", which none does. Of the (h) controls, 1 (console), 7
(Pocket paired) and 9 (Pocket unpaired) belong to no row that names their disclosure; the census lists each.
"50 % fewer" means at most half of each number above, per viewport.

## 7. Files

- `scripts/ui/presence_perf.py`: the measuring script (rerun it after the redesign with the same arguments).
- `docs/presence-project/baseline/perf.json`: every run (3 views x 3 viewports x 3 repeats), the load average
  beside each, the summary (median, min, max and range per metric), and the existing `test_presence_perf.py`
  measurements of the same commit.
- `docs/presence-project/baseline/census.json`: the idle census, method 1 (`census`, 1B) and method 2
  (`census_two`, 1D, section 6), with every item (g) and (h) found; `tests/e2e/census.py` counts it.
- This file.

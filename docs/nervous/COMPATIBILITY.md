# The nervous system: what each level and organ needs, and where it has run

Every row says what the provider needs, where it was exercised against the real thing ("live"), the versions that
run was made with, and the licences. Only facts that can be pointed to are written; anything else says
**not verified**. "This machine" is the Linux aarch64 reference machine the work was done on (Wayland, Hyprland).
"Fixture" means recorded or written data replayed by a test, never the real program.

Sources used below, by their short names:
- [tech] `.omc/handoffs/nervous/tech-research.md` (package metadata fetched 2026-12-10)
- [vision] `.omc/handoffs/nervous/vision/REPORT.md`
- [mobile] `.omc/handoffs/nervous/mobile/REPORT.md`
- [log] `.omc/handoffs/nervous.md` (the programme's state log: N4m and N4v entries)
- [deps] `docs/web-cortex/DEPENDENCY_REVIEW.md`
- [pkg] this machine's package database (`pacman -Qi`, read 2026-12-10)
- [pyproject] `pyproject.toml` (the pinned extras)

## Levels and organs (`nervous.levels.PROVIDER_MODULES`)

| Provider | What it needs | Exercised live | Versions | Licences |
|---|---|---|---|---|
| `levels.cli` (with `levels.sandbox`) | bubblewrap (`bwrap`) on Linux; nothing on macOS (unavailable there) | This machine: real sandboxes in `tests/nervous/host/test_bwrap_live.py` and the live tests of `tests/nervous/test_cli_level.py` (skipped with the probe's reason where `bwrap` does not work); the CI runner installs bubblewrap and prints whether it works (owner decision D-N12, lane N21), not verified until a push runs it | bubblewrap 0.13.1 [pkg] | bubblewrap LGPL-2.1-or-later [pkg] |
| `levels.api_mcp` | bubblewrap (each MCP server runs in the sandbox), the server's own command | This machine: the stdio echo server `tests/nervous/fixtures/mcp_echo_server.py` inside a real sandbox (`tests/nervous/test_api_mcp.py`) | bubblewrap 0.13.1 [pkg]; no MCP SDK (the protocol is spoken by the module) | as above |
| `levels.api_http` | nothing beyond the standard library | Loopback servers started by `tests/nervous/test_api_http.py` only; no remote API | - | - |
| `levels.structure_web`, `levels.input_web` | the `web-render` extra (Playwright) and a Chromium | Headless Chromium on loopback fixture pages (`tests/nervous/test_structure_web.py`, the organ tests); never the owner's browser | Playwright 1.64.1 [pyproject], Chromium 153.0.8010.36 [pkg] | Playwright Apache-2.0 [deps]; Chromium: not verified |
| `levels.structure_atspi` | PyGObject with Atspi 2.0, reached through the system Python | A tree recorded once by `tests/nervous/host/atspi_probe.py` from its own throwaway GTK 3 application on a private bus (`tests/nervous/fixtures/atspi/gtk3_probe_app.json`), replayed by `tests/nervous/test_atspi.py`; never the owner's desktop | at-spi2-core 2.62.1, python-gobject 3.58.1 [pkg] | both LGPL-2.1-or-later [pkg] |
| `levels.input_wlr` | `wtype` on a wlroots compositor, the owner's live session (`live_session` grant) | **not verified**: tests use a fake runner and assert the argv; `wtype` is never executed by a test | wtype 0.4 [pkg] | wtype MIT [pkg] |
| `levels.structure_ax`, `levels.input_mac` | macOS, pyobjc (ApplicationServices, Quartz), the Accessibility permission | **not verified**: declared only; `available()` says why on every machine | - | pyobjc ApplicationServices MIT [tech 7.6]; Quartz: not verified |
| `levels.mobile` | adb; a phone or the practice phone (Cuttlefish) reachable on loopback or enrolled | Practice phone on this machine (Cuttlefish, Android 17 arm64): 5/5 in lane N4m [log], `tests/nervous/host/test_mobile_live.py`; other tests replay `tests/nervous/fixtures/android` | adb 37.0.1 [mobile] | adb: not verified |
| `organs.mobilerun` | the `nervous-mobile` extra (`mobilerun-core-local`), the Portal app on the phone | Practice phone, as above [log] | mobilerun-core-local 0.7.3 [pyproject], Portal 0.8.2 [mobile] | mobilerun-core-local MIT [tech 5]; **Portal AGPL-3.0-or-later** [mobile, tech 5] |
| `organs.appium` | the `nervous-mobile` extra (Appium-Python-Client), an Appium server with UiAutomator2 | Practice phone, as above (12/12 Appium checks in the tooling lane [mobile]; UiAutomator2 ran here without the x86 build-tools [tech 6] had expected to be needed) | Appium 4.1.0, UiAutomator2 10.7.1 [mobile], Appium-Python-Client 6.7.3 [pyproject] | all Apache-2.0 [tech 6] |
| `levels.vision` | the on-demand `vision` service: Holo-3.1-9B in the pinned vLLM image, on loopback | This machine: 60 targets, 98.3 % (desktop 100/100; phone 95 % enlarged) in lane N4v [log], `tests/nervous/host/test_vision_live.py`; other tests use `tests/nervous/vision_fake.py` | Holo-3.1-9B @ `bcd6a36a` [vision]; vLLM 0.33.0rc1.dev910, image digest in `deploy/vision/vision.env` | Holo-3.1-9B Apache-2.0 per its card, **no LICENSE file in the repository** [vision]; vLLM: not verified here |
| `organs.cua` | a Cua computer: the Cua Driver inside it, its MCP endpoint published to this machine's loopback (the driver's own transports are stdio, CLI and SDK: an HTTP bridge is needed; not verified) | **not verified**: fixtures only (`tests/nervous/fixtures/organs/cua/computer.json`, replayed by a loopback fake in `tests/nervous/test_organ_cua.py`) | cua-driver 0.73.1 (the `nervous-cua` extra; the organ checks this version on the wire) [pyproject] | Cua Driver MIT; Cua Spaces FSL-1.1-MIT; `cua-som` and `cua-perception` AGPL (never installed) [tech 2] |
| iOS (no provider) | macOS, Xcode, Appium XCUITest, WebDriverAgent | **not verified** [mobile] | - | Appium XCUITest Apache-2.0 [tech 6] |

## Native mechanisms (no third-party package; `nervous/organs/`)

| Module | What it needs | Exercised | Tests |
|---|---|---|---|
| `organs.grounding` (structure and vision agreement) | a percept and a vision point | Evaluator worlds with the poor-accessibility skins (`icons`, `canvas`) in headless Chromium | `tests/nervous/test_organ_grounding.py` |
| `organs.reflection` (what changed, reflection, narrative memory) | percepts or stored summaries; the episode tables | The real loop on a files environment with a scripted model | `tests/nervous/test_organ_reflection.py` |
| `organs.demonstration` (the owner's demonstration recorder) | the web level (Playwright) for web sessions; the `cli` level for workspace sessions | Loopback fixture pages in headless Chromium; a scratch workspace | `tests/nervous/test_organ_demonstration.py` |
| `organs.actioncache` (per-task action cache with healing) | a percept | Five fixture page variants in headless Chromium | `tests/nervous/test_organ_actioncache.py` |

## Benchmarks (`acceptance/nervous/bench`)

None has run here, and no score exists. Each was exercised only on fixture task files written in its own format
(`tests/nervous/fixtures/organs/bench`), by `tests/acceptance/test_nervous_bench.py`.

| Benchmark | What it needs | On this machine | Licence |
|---|---|---|---|
| OSWorld | its repository installed (`desktop_env`), a virtual machine (VMware, VirtualBox, Docker with KVM, or a cloud provider), the Cua Driver inside it | not supported: the Docker provider fetches x86 images only, VMware picks the ARM image only on macOS [tech 8.1] | Apache-2.0 [tech 8.1] |
| WebArena | its repository installed (`browser_env`, `evaluation_harness`), the site containers, the site variables | not supported: the site images are amd64 only [tech 8.2]; `fuzzy_match` asks a hosted model | Apache-2.0 [tech 8.2] |
| AndroidWorld | its repository installed (`android_world`), the Android emulator (Pixel 6, API 33, gRPC on 8554) | not supported: no Linux aarch64 emulator; over Cuttlefish it stopped with `EmulatorBootError` [mobile] | Apache-2.0 [tech 8.3] |

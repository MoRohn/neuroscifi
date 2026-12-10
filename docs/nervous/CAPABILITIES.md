# The nervous system: what is built, what it was tested against, what ran live

Written 2026-12-10 by lane N16 against `nervous-system` at 159288ae. One row per environment kind and level
(`vocab.ENVIRONMENT_KINDS`, `vocab.LEVELS`). Versions, licences and what each provider needs are in
[COMPATIBILITY.md](COMPATIBILITY.md); how each outside project is present is in [ASSIMILATION.md](ASSIMILATION.md).
This page does not repeat them.

What the columns mean:
- **Tested against**: what the automated tests drive. "Scripted model" means `tests/nervous/nervous_loopkit.Scripted`
  answered every model call (no model server); "stand-in" means `acceptance/nervous/standin.py` did, in the
  evaluator's runs. Neither is your Neuro agent's model.
- **Live through product code**: a run of the product's own provider code against the real program, on your machine
  (the Linux aarch64 reference machine), with the figure and where it is recorded.
- **Not verified**: what no test and no run has shown.

**No row was run with the live answer model in the loop.** The vision model and the practice phone ran live through
the product's own level code, in their lanes' host tests, outside a task. No public benchmark was run.

| Kind | Level | Built | Tested against | Live through product code | Not verified |
|---|---|---|---|---|---|
| files | `cli` (`levels.cli` in `levels.sandbox`) | yes | scratch folders in a real bubblewrap sandbox (`tests/nervous/test_cli_level.py`, `tests/nervous/host/test_bwrap_live.py`); whole tasks through the console's submit, the worker and the runner with a scripted model (`tests/nervous/test_end_to_end.py`); family B worlds through the runner with the stand-in (`tests/acceptance/test_nervous_eval_runner.py`, the development runs) | the sandbox and file operations run for real in every one of those tests; no task with the live model | the live model in the loop; CI (the runner has no working bwrap: D-N12) |
| terminal | `cli` | yes: six command families (`vocab.COMMAND_FAMILIES`), run in the sandbox | as files; a terminal grant's first look at its own folder (ruling X2) and a `cp` command end to end with a scripted model | as files | the live model; commands outside the families (no redirect, no chmod) cannot run by design |
| service | `api` (`levels.api_mcp`) | yes: an MCP stdio client spoken by the module; the server runs in the sandbox | the fixture server `tests/nervous/fixtures/mcp_echo_server.py` in a real sandbox; a `create` verb end to end (ends "done, not independently checked": ruling R-12); family C worlds with the stand-in | the fixture server only | any real MCP server; the live model |
| service | `api` (`levels.api_http`) | yes | loopback HTTP servers started by `tests/nervous/test_api_http.py` | no | any remote API |
| web | `structure` (`levels.structure_web`) | yes: Playwright, DOM and accessibility snapshot | headless Chromium on loopback fixture pages (`tests/nervous/test_structure_web.py`); a loopback form filled and submitted end to end with a scripted model; family A worlds through the runner (lane N5b) | headless Chromium on loopback pages only; never your browser, never a remote site | a remote site; WebKit; the live model; family A in the run harness (not driven) |
| web | `input` (`levels.input_web`) | yes: coordinates and keys inside the Playwright page | headless Chromium on loopback pages | as above | as above |
| web | `vision` (`levels.vision`) | yes | the fake endpoint `tests/nervous/vision_fake.py` inside the loop (lane N17's seams) | grounding on screenshots, see the desktop row | vision inside a live task |
| desktop | `structure` (`levels.structure_atspi`) | yes, reached through the system Python | a tree recorded once from a throwaway GTK 3 application on a private accessibility bus (`tests/nervous/host/atspi_probe.py`), replayed by `tests/nervous/test_atspi.py` | the recording itself, on the private bus; never your desktop session | your desktop session (D-N10); acting through AT-SPI on a real application |
| desktop | `structure` (`levels.structure_ax`) | declared | its `available()` says why not on every machine | no | everything: no macOS run |
| desktop | `structure` and `input` (`organs.cua`) | yes: an adapter to a Cua computer's driver | recorded driver answers replayed by a loopback fake (`tests/nervous/test_organ_cua.py`) | no | a Cua computer; the HTTP bridge it needs |
| desktop | `input` (`levels.input_wlr`) | yes: `wtype` keyboard behind a `live_session` grant | a fake runner; `wtype` is never executed by a test | no | everything live; pointer input on the desktop is unavailable (no pointer tool on this host) |
| desktop | `input` (`levels.input_mac`) | declared | its `available()` | no | everything: no macOS run; it handles neither secrets nor focus |
| desktop | `vision` | yes | the fake endpoint | **60 targets, 98.3 %** of the probe through the level's `locate` and the gateway's image path against Holo-3.1-9B (lane N4v, `tests/nervous/host/test_vision_live.py`; desktop viewports all found; phone screenshots 95 % enlarged against 75 % as sent); p50 1.4-1.8 s | vision inside a live task; starting the on-demand service through `Gateway.look` on the real container; `describe` live |
| mobile | `cli` (`levels.mobile`, `MobileCli`: closed `adb` commands, `vocab.PHONE_COMMANDS`) | yes | recorded fixtures (`tests/nervous/fixtures/android`, `FixtureAdb`); a family E world through the phone level end to end with a scripted model | **the practice phone, 5 of 5** in lane N4m's live run (`tests/nervous/host/test_mobile_live.py`: no route out confirmed first; Settings read by three sources; one contact added three ways, each checked by an independent adb read) | a real phone (pairing not done; D-N4 route (a) not taken yet); iOS; the live model |
| mobile | `structure` (`organs.mobilerun`, `organs.appium`) | yes | fixtures | the practice phone, as above | as above |
| mobile | `input` (`levels.mobile`, `MobileInput`) | yes: taps, swipes, keys through adb | fixtures | the practice phone (raw taps at the Portal's bounds), as above | as above |
| mobile | `vision` | yes | the fake endpoint | in the desktop row's run (phone screenshots enlarged) | vision inside a live task |

## Across every row

| Mechanism | Built | Tested against | Not verified |
|---|---|---|---|
| Authority (`authority.decide`, 22 refusals) | yes | `tests/nervous/test_authority.py`, `test_security_s1.py`, `test_threats.py` (adversarial plans, values and pages, no model needed) | the second security review is in progress ([LIMITATIONS.md](LIMITATIONS.md)) |
| Verification honesty (R-12) | yes | `tests/nervous/test_n17_wiring.py`; the five self-verified-but-wrong plans of the evaluator all end `partial` | a live model's plans |
| Routing (`routing.choose`) | yes | `tests/nervous/test_routing.py` | a choice between two levels on a real place: in the development runs every place had one level (routing regret 0.0 over 101 tasks shows nothing) |
| Skills, trials, reflexes | yes | `tests/nervous/test_skills.py`, `test_trials.py`, `test_reflex.py`, `test_skill_lifecycle.py`; planted bad skills (below) | no skill was ever active in a development run |
| Consolidation, regulation | yes | `tests/nervous/test_nervous_consolidate.py`, `test_background_pass.py`, `test_regulation.py`, `tests/sleep/test_nervous_steps.py` | a night on a live individual |
| Device mesh | yes | two instances on loopback (`tests/nervous/mesh/test_two_instances.py`), a family F world (`tests/nervous/mesh/test_mesh_world_f.py`) | a second machine; any transport but loopback; TLS (none) |
| Benchmark adapters (OSWorld, WebArena, AndroidWorld) | dry-run mappings only | fixture task files in each benchmark's format (`tests/acceptance/test_nervous_bench.py`) | every benchmark: none has run, no score exists |

## The only figures, and what they are

Development, exploratory, stand-in figures from lane N12 ([evidence](evidence/2026-12-10-n12-development/README.md)),
families B and C, two seeds. They measure the machinery with a stand-in for the model, not your Neuro agent, and
they show nothing about learning:

- every arm (learning off, examples only, routing only, skills validated, full) succeeded on **39 of 172** tasks, with
  the same verdict on every task;
- false verification **16 of 45** change tasks (the runner said verified, the independent checker failed them),
  measured before ruling R-12;
- **1 of 64** planted bad skills reached `eligible` under ruling R-13 (an over-general skill, because the trial
  variants never moved the other files).

## How each assimilated system is present

Details, citations and boundaries: [ASSIMILATION.md](ASSIMILATION.md).

| System | Present as | Where |
|---|---|---|
| Agent-S | native mechanism | `organs/reflection.py` (what changed, reflection, narratives), `organs/grounding.py` (structure and vision agreement) |
| Cua | organ adapter (extra `nervous-cua`), fixtures only | `organs/cua.py` |
| OpenAdapt | native mechanism (demonstrations of page and workspace sessions); nothing in the product records one yet | `organs/demonstration.py` |
| Stagehand | native mechanism (per-task action cache with healing) | `organs/actioncache.py` |
| Mobilerun | organ adapter (extra `nervous-mobile`; `mobilerun-core-local` and the Portal app) | `organs/mobilerun.py` |
| Appium | organ adapter (extra `nervous-mobile`; UiAutomator2) | `organs/appium.py` |
| OpenCUA | not present (measured behind the chosen vision model) | - |
| UFO³ | not present (reference only) | - |
| UI-TARS | not present (measured behind the chosen vision model) | - |
| OmniParser | not present | - |
| Playwright | the product's own browser pathway (extra `web-render`) | `levels/structure_web.py`, `levels/input_web.py` |
| Native accessibility | native mechanism: AT-SPI 2 read by the product; macOS AX declared | `levels/structure_atspi.py`, `levels/structure_ax.py` |

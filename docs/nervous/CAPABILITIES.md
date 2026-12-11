# The nervous system: what is built, what it was tested against, what ran live

Written 2026-12-10 by lane N16 against `nervous-system` at 159288ae; brought up to date by lane N23 against 184632c5.
One row per environment kind and level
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
<!-- LEAD: update after V1 -->

| Kind | Level | Built | Tested against | Live through product code | Not verified |
|---|---|---|---|---|---|
| files | `cli` (`levels.cli` in `levels.sandbox`) | yes | scratch folders in a real bubblewrap sandbox (`tests/nervous/test_cli_level.py`, `tests/nervous/host/test_bwrap_live.py`); whole tasks through the console's submit, the worker and the runner with a scripted model (`tests/nervous/test_end_to_end.py`); family B worlds through the runner with the stand-in (`tests/acceptance/test_nervous_eval_runner.py`, the development runs) | the sandbox and file operations run for real in every one of those tests; no task with the live model | the live model in the loop; CI (lane N21 gave CI's tests job a bubblewrap and a probe, owner decision D-N12; not verified until a push runs it) |
| terminal | `cli` | yes: six command families (`vocab.COMMAND_FAMILIES`), run in the sandbox | as files; a terminal grant's first look at its own folder (ruling X2) and a `cp` command end to end with a scripted model | as files | the live model; commands outside the families (no redirect, no chmod) cannot run by design |
| service | `api` (`levels.api_mcp`) | yes: an MCP stdio client spoken by the module; the server runs in the sandbox | the fixture server `tests/nervous/fixtures/mcp_echo_server.py` in a real sandbox; a `create` verb end to end (ends "done, not independently checked" when the grant declares no tool at `observe` to read back with: ruling R-12, [TRACES.md](TRACES.md) trace 2); family C worlds with the stand-in, where the loop reads records back through a tool declared at `observe` (ruling R-18) | the fixture server only | any real MCP server; the live model |
| service | `api` (`levels.api_http`) | yes | loopback HTTP servers started by `tests/nervous/test_api_http.py` | no | any remote API |
| web | `structure` (`levels.structure_web`) | yes: Playwright, DOM and accessibility snapshot | headless Chromium on loopback fixture pages (`tests/nervous/test_structure_web.py`); a loopback form filled and submitted end to end with a scripted model, also with web access off ([TRACES.md](TRACES.md) trace 4); family A worlds through the runner (lane N5b) | headless Chromium on loopback pages only; never your browser, never a remote site | a remote site; WebKit; the live model; family A in the run harness (not driven) |
| web | `input` (`levels.input_web`) | yes: coordinates and keys inside the Playwright page | headless Chromium on loopback pages | as above | as above |
| web | `vision` (`levels.vision`) | yes | the fake endpoint `tests/nervous/vision_fake.py` inside the loop (lane N17's seams) | grounding on screenshots, see the desktop row | vision inside a live task |
| desktop | `structure` (`levels.structure_atspi`) | yes, reached through the system Python | a tree recorded once from a throwaway GTK 3 application on a private accessibility bus (`tests/nervous/host/atspi_probe.py`), replayed by `tests/nervous/test_atspi.py` | the recording itself, on the private bus; never your desktop session | your desktop session (D-N10); acting through AT-SPI on a real application |
| desktop | `structure` (`levels.structure_ax`) | declared | its `available()` says why not on every machine | no | everything: no macOS run |
| desktop | `structure` and `input` (`organs.cua`) | yes: an adapter to a Cua computer's driver; an application grant may carry a Cua computer (`cua`, `cua_secret`, lane N17) | recorded driver answers replayed by a loopback fake (`tests/nervous/test_organ_cua.py`) | no | a Cua computer; the HTTP bridge it needs |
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
| Authority (`authority.decide`, 22 refusals) | yes | `tests/nervous/test_authority.py`, `test_security_s1.py`, `test_threats.py` (adversarial plans, values and pages, no model needed); the second review's fixes with their tests (lanes S2a, S2b) | what the second review did not read ([LIMITATIONS.md](LIMITATIONS.md) §4) |
| Verification honesty (R-12) and the loop's own read-back (R-18) | yes | `tests/nervous/test_n17_wiring.py`; `test_n20_relations.py`, `test_n20_loop_readback.py`; the five self-verified-but-wrong plans of the evaluator all end `partial`; development: false verification 0 of 75 (stand-in, lane N20) | a live model's plans |
| Which grant a task acts under (R-14) | yes | `tests/nervous/mesh/test_mesh_s2b.py`, `tests/nervous/mesh/test_two_instances.py`; [TRACES.md](TRACES.md) trace 5 | a second machine |
| Routing (`routing.choose`) | yes | `tests/nervous/test_routing.py` | a choice between two levels on a real place: in the development runs every place had one level (routing regret 0.0 shows nothing) |
| Skills, trials, reflexes | yes | `tests/nervous/test_skills.py`, `test_trials.py`, `test_reflex.py`, `test_skill_lifecycle.py`, `test_n22_skills_cycle.py`; planted bad skills (below); the whole cycle with the stand-in in lane N22's runs (7 tasks of 172 by reflex) and [TRACES.md](TRACES.md) trace 6 | a skill induced from the live model's episodes; any skill outside a files place (tried by replay only) |
| Derived content (R-19) | yes: five closed transforms, one source file of the same place | `tests/nervous/test_n22_derived_content.py` | the live model asking for them |
| Discover and practise (`explore.py`) | yes: practice looks only, in a copy of a files place | `tests/nervous/test_explore.py` (lane N19) | practice at night with `night_operations` above 0 on a live individual |
| Consolidation, regulation | yes | `tests/nervous/test_nervous_consolidate.py`, `test_background_pass.py`, `test_regulation.py`, `tests/sleep/test_nervous_steps.py` | a night on a live individual |
| Device mesh | yes | two instances on loopback (`tests/nervous/mesh/test_two_instances.py`), a family F world (`tests/nervous/mesh/test_mesh_world_f.py`); [TRACES.md](TRACES.md) trace 5 | a second machine; any transport but loopback; TLS (none) |
| The trash commands | yes | `tests/nervous/test_trash_commands.py` (round trip byte-identical, refusals, planted links, a caller scan) | the owner at a terminal |
| Benchmark adapters (OSWorld, WebArena, AndroidWorld) | dry-run mappings only | fixture task files in each benchmark's format (`tests/acceptance/test_nervous_bench.py`) | every benchmark: none has run, no score exists |

## The only figures, and what they are

Development, exploratory, stand-in figures from four development records, each on the public `development` split,
families B and C, two seeds, 172 tasks per arm. They measure the machinery with a stand-in for the model, not your
Neuro agent; no registered run exists; and they show nothing about learning: in every record every arm had the
same checker success on every task.

| Record | Checker success, every arm | False verification | Planted bad skills reaching `eligible` |
|---|---|---|---|
| N12 ([evidence](evidence/2026-12-10-n12-development/README.md)), before ruling R-12 | 39 of 172 | 16 of 45 change tasks | 1 of 64 (an over-general skill: the trial variants never moved the other files) |
| N18 ([evidence](evidence/2026-12-10-n18-development/README.md)), seven defects fixed | 89 of 172 | 0 (no episode was verified: 0 of 172) | 0 of 64 |
| N20 ([evidence](evidence/2026-12-11-n20-development/README.md)), the loop reads back itself | 90 of 172 | 0 of 75 verified | 0 of 64 |
| N22 ([evidence](evidence/2026-12-11-n22-development/README.md)), derived content and the skill cycle | 89 of 172 | 0 of 74 verified | 0 of 95 (31 content plants added); false rejection 0 of 10 good skills |

What moved success from 39 to 89 is the defects N18 fixed (the read text reaching the prompt, the trash counted as
removed, permanence refused, derived destinations), not learning. In N20, 75 episodes per arm were verified and so
could be learned from, worked examples reached the prompt, and induction still made no skill (`value_not_recorded`).
In N22, under the scripted stand-in, the cycle completed: induction made skills, trials made them eligible, and in
`full_owner_yes` (the harness promoting as the owner) and `skills_validated`, 7 of 172 tasks ran by reflex, all 7
passed by the checker (7 of 7, [0.65, 1.00]), with 7 model calls and 1,525 tokens on those tasks against 28 and
45,923 in `learning_off`. It did not change checker success: every reflex task also passed without the skill, and
first, later and unseen exposures were the same in all arms. `full` (promotion `owner`, nobody promoting) equals
`learning_off`. Induction could not separate transforms sharing one class, so the counting, column, JSON and setting
tasks gave no skill. Routing had one level per place, so its regret of 0.0 shows nothing. Nothing here shows that
your Neuro agent learns.

## How each assimilated system is present

Details, citations and boundaries: [ASSIMILATION.md](ASSIMILATION.md).

| System | Present as | Where |
|---|---|---|
| Agent-S | native mechanism | `organs/reflection.py` (what changed, reflection, narratives), `organs/grounding.py` (structure and vision agreement) |
| Cua | organ adapter (extra `nervous-cua`); an application grant may carry a Cua computer since N17; fixtures only | `organs/cua.py` |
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

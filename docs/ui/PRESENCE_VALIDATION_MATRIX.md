# Project PRESENCE: validation matrix

Status: design, 2026-12-02. Nothing here is built yet. Written after the independent review of the Phase 2 documents
(finding F11: "the validation matrix cannot be traced").

This page says, for everything the owner's directive asks to be tested, which test proves it, which package writes
that test, what it runs on, and whether it can run on this machine. It is the checklist that package 7A builds into
tests, 8A walks by hand, and 8C photographs.

Companions:
- [RESPONSIVE_SPEC.md](RESPONSIVE_SPEC.md): every number (sizes, breakpoints, durations) and its rule-by-rule test
  list (§8). This page names no new number.
- [PRESENCE_ARCHITECTURE.md](PRESENCE_ARCHITECTURE.md): how the parts work.
- [FEATURE_PARITY.md](FEATURE_PARITY.md) and `feature-parity.json`: every existing capability, with the browser test
  that exercises it (each row's `check` field).
- `.omc/handoffs/presence/OWNER_DECISIONS.md`: the owner's open questions (O1-O27; O1, O10, O22 and O23 answered on 2026-12-02, O2 and O27 on 2026-12-03), cited here by id.
- `.omc/plans/presence-plan.md` §4: the packages.

---------------------------------------------------------------------------------------------------------------------

## 1. How to read this page

**Device classes and their test screens** (the directive's eight, `DIRECTIVE.md:1473-1487`; the classes are
RESPONSIVE_SPEC §1.1):

| Code | Class | Screens |
|---|---|---|
| P | phone | 320×568, 390×844, 430×932 (and held sideways: 844×390) |
| T | tablet | 820×1180, 1180×820 |
| D | desktop | 1440×900, 1920×1080, 2560×1440 |

"All 8" means the eight screens. A row that names fewer says which.

**Themes:** L light, K dark. **Modes:** Pr Presence, W Workspace, C Control. **Apps:** con (the owner's console),
poc (Pocket on a phone or tablet).

**Engines.** Every browser test runs in Chromium, automated. WebKit (Safari's engine) could not start natively on this
machine: Playwright's WebKit build needs libraries this host lacks (`.omc/handoffs/presence/REPORT_1B.md:20-22`).
The owner answered O10 on 2026-12-02: WebKit runs in Playwright's official container image, and the tests here connect
to a WebKit browser server inside it (package W1, before Phase 4; ADR-107). W1 is built
(`scripts/ui/webkit_runtime.sh`; `scripts/ui/webkit_probe.py` passed on WebKit 27.2). It is Playwright's WebKit on
Linux, not Safari on an iPhone or iPad: reports say "tested in Playwright WebKit". Until 3A wires the switch and a
test has run, a WebKit cell reads **"not run yet"**, never "passed" or "skipped"; from then on, each cell marked for
WebKit runs. The console landing page logs about 20 style-src console errors per load in WebKit (open finding, cause
unconfirmed; 3A's first WebKit task: find the cause before filtering anything). The switch is `NSF_E2E_BROWSERS` (ADR-107): an engine listed there that does not start or
cannot be reached fails the run loudly, in the browser fixture, in `test_voice_e2e.py`'s own launches (3D) and in
`presence_capture.py` (1D). The hand checklist in §5 stays as a complement: the on-screen keyboard, the installed web
app and VoiceOver on a real device.

**"Runs here"** says whether the test runs on this machine in Chromium (yes), and what it cannot show here. For a WebKit row it reads "yes, in Playwright WebKit through W1, once 3A wires the switch"; for a real-device row it reads "owner's hands-on checklist" (§5).

**Evidence kind** (the directive asks to tell real evidence from simulated, `DIRECTIVE.md:1561-1563`):
- **real**: the real console or Pocket bridge code path, with a scratch individual on this machine;
- **sim**: a part replaced by a fixture: the search providers, a fake microphone or camera, a stubbed battery, an
  emulated slow processor or network. Every report labels it "simulated".

---------------------------------------------------------------------------------------------------------------------

## 2. Fixtures

The e2e files today each start their own console or bridge (`spark` in `test_presence.py:88`, `idle_spark` `:103`,
`console` in `test_console.py:36`, and so on). Package 7A adds one shared module, `tests/e2e/presence_states.py`,
that the new scenario tests use. Every fixture starts its servers on loopback, with the XDG folders and
`NSF_SEARCH_KEY_DIR` in the test's temporary folder (plan §0 rule 3), never the owner's.

| Fixture | What it gives | Built from | Kind |
|---|---|---|---|
| `new_page(width, height, theme)` | a Chromium page at one screen and theme | `tests/e2e/conftest.py:92` | real |
| `bridge` | a Pocket bridge on a scratch individual | `conftest.py:64` | real |
| `pair(page)` | Pocket paired with the bridge | `conftest.py:112` | real |
| `presence_console` | the console on a scratch individual, with fixture search providers so research can finish | `test_presence.py:88` (`spark`) | real console, sim providers |
| `idle_console` | the console with nothing running | `test_presence.py:103` (`idle_spark`) | real |
| `task_in(state)` | a research task driven to `queued`, a working step, `completed`, `partial`, `failed` or `cancelled` | the fixture providers, the cancel route | sim providers |
| `web_off` | web access off, so a submit answers "web access is disabled" (409) | the existing switch | real |
| `privacy_refusal` | a question the privacy check refuses (a fake e-mail address in it) | the existing check | real |
| `clarify` | a question the console asks to clarify | the existing flow | real |
| `writes_paused` | regulation pauses writes (507 at submit) | the existing regulation state | real |
| `worker_missing` | the research worker stopped responding | stop the scratch worker | real |
| `server_stopped` | the console's server stopped, then started again | stop and restart the scratch server | real |
| `locked` | the console opened without its session link | open the page without `#token=` | real |
| `unpaired`, `pairing_refused` | Pocket not paired; Pocket's pairing erased on the Spark side | `nsf pocket erase-pairing` on the scratch individual | real |
| `spark_unreachable` | the bridge stopped while Pocket is paired | stop the scratch bridge | real |
| `pocket_research_off` | the Spark does not allow Pocket research | the existing setting | real |
| `upload_on`, `upload_off` | console upload on or off | `nsf config --console-artifact-upload` on the scratch individual | real |
| `question_waits` | an open question for the owner | the existing pending table | real |
| `enrolment_waits` | a research node's enrolment waiting for the owner | the existing node route | real |
| `fake_media` | a fake microphone and camera | Chromium's fake media flags (`FAKE_MEDIA`, `conftest.py:85`) | sim |
| `low_battery` | `navigator.getBattery()` answering 15 %, not charging | an init script | sim |
| `slow_cpu`, `slow_network` | 4× slower processor; a slow 3G network | Chromium's DevTools protocol | sim |
| `keyboard_open` | the phone's on-screen keyboard | `visualViewport` resized (RESPONSIVE_SPEC §3.6) | sim |

---------------------------------------------------------------------------------------------------------------------

## 3. The directive's functional scenarios

`DIRECTIVE.md:1497-1553` lists **29** scenarios (one every second line). Lines 1555, 1557, 1559 and 1561 add four
more requirements (X1-X4 below). Each scenario has its own test function in
`tests/e2e/test_presence_scenarios.py` (package 7A), named `test_s<NN>_…`; where a package's own test already proves
part of it, that test is named too. The scenario test runs over the devices, themes and modes in its row.

| # | The directive's words | Devices × themes × modes | Tests (file::function) | Package | Fixtures | Kind | Runs here |
|---|---|---|---|---|---|---|---|
| S01 | Initial application loading | all 8 × L, K × Pr; con and poc | `test_presence_scenarios.py::test_s01_initial_load` (opens on `#presence`; no wrong-theme flash; the entity at its hero size; nothing asks for the microphone, camera, notifications or sensors) | 7A (built by 3B, 3C, 4A) | `idle_console`, `bridge`, `pair` | real | yes |
| S02 | Authentication and locked states | P, T, D (390×844, 820×1180, 1440×900) × L, K × C; con and poc | `::test_s02_locked_and_unpaired` (the locked page; `#token=` taken before anything else; Pocket unpaired and pairing refused, each with its words and the chip); `test_pocket.py` for `#pair=` | 7A (3B, 3C) | `locked`, `unpaired`, `pairing_refused` | real | yes |
| S03 | Default Presence experience | all 8 × L, K × Pr; con and poc | `::test_s03_presence_home` (only the emblem, the menu button, the entity, the line under it, the composer; the census of RESPONSIVE_SPEC §8 for this screen, both counts reported per device class against the 50 % direction, not gated on it (O2); a forbidden reduction fails) | 7A (3B, 3C, 7C census) | `idle_console`, `pair` | real | yes |
| S04 | Entity-state accuracy | P, T, D × L × Pr, W | `::test_s04_entity_follows_real_work`; `test_presence.py::test_research_task_drives_presence_through_stages`, `::test_background_research_is_subtle`; 4B's node check (every blend has a real fixture that triggers it and one that does not) | 4B, 7A | `presence_console`, `task_in` | real, sim providers | yes |
| S05 | Entity persistence during navigation | all 8 × L, K × Pr → W → C → Pr | `test_entity_continuity.py::test_one_entity_through_every_mode` (a mark on the SVG survives; `instances()` stays 1) | 4A | `presence_console` | real | yes |
| S06 | Entity animation continuity | P, T, D × L, K × every move | `test_entity_continuity.py::test_one_animation_loop` (the `requestAnimationFrame` wrapper: at most one chain at every frame), `::test_move_lasts_inside_the_range`, `::test_reduced_motion_moves_instantly`; `test_presence.py::test_theme_toggle_mid_animation_keeps_state_and_motion` (its Theme select at `:219` and `:236` is reached on System › Appearance from 5E on, architecture §3.5); `test_entity_continuity.py::test_move_passes_over_the_header` (no animated ancestor or stacking context, the host keeps its `position`, RESPONSIVE_SPEC §6.6) | 4A, 5E | `presence_console` | real | yes |
| S07 | Theme switching | all 8 × L→K→L × Pr, W, C | `::test_s07_theme_in_every_mode` (from System › Appearance, O14; the entity keeps its state; no flash on reload); the Theme and Motion selects of `test_presence.py` (`:219`, `:236`, `:457`, `:462`, `:669`) re-specified to `#appearance` by 5E | 7A (5E, 5F) | `idle_console`, `pair` | real | yes |
| S08 | Viewport resizing | 1440→390→1440, 1920→820→1920 × L × Pr, W | `test_entity_continuity.py::test_resize_keeps_the_entity`; `test_presence_touch_e2e.py::test_split_screen_widths` (507×1180, 585×820, 780×820) | 4A, 6B | `presence_console` | real | yes |
| S09 | Device orientation changes | 820×1180↔1180×820, 390×844↔844×390 × L, K × Pr, W | `test_entity_continuity.py::test_rotation_keeps_entity_and_focus`; `test_presence_touch_e2e.py::test_rotation_keeps_the_reading_place` (RESPONSIVE_SPEC §2.4) | 4A, 6B | `presence_console` | real | yes (Chromium rotates by resizing; a real device's rotation is §5's checklist) |
| S10 | Multimodal composer | all 8 × L, K × Pr; and W on `#research` | `test_console_composer_e2e.py::test_text_talk_more_and_limits`, `::test_composer_holds_no_privacy_sentence` (on `#presence` and on `#research`: the words of `console.disclose.ask` are not in the composer, not at rest, after focus, after typing and blurring, or after dictated text; the field's `aria-describedby` does not name `askHelp`: O27), `::test_composer_slots` (RESPONSIVE_SPEC §3.5), `::test_attach_follows_upload`; `test_console.py::test_privacy_sentence_on_the_privacy_page` (`#privacy` shows `askHelp` as visible text in the words of `console.disclose.ask`, character for character; reached from `#presence` in two actions: open the menu, choose "Privacy and web"); `test_pocket_composer_e2e.py::test_text_dictate_and_limits`, `::test_composer_holds_no_privacy_sentence` (the same, also after a shared link); `test_pocket.py::test_privacy_sentence_on_your_spark` (`#spark` shows `researchhelp` in the words of `pocket.disclose.research` while research is on; reached in two actions: open the menu, choose "Your Spark") | 3B, 3C, 5D, 5F | `idle_console`, `upload_on`, `upload_off`, `pair`, `fake_media` | real, sim media | yes |
| S11 | Research submission | P, T, D × L × Pr → W | `test_console_composer_e2e.py::test_submit_from_presence` (queued, then working, from the task row), `::test_privacy_refusal_waits_for_the_owner` (no automatic resend), `::test_clarify`, `::test_web_off_is_not_sent`; `test_pocket_composer_e2e.py::test_submit_and_outbox_when_offline` | 5D, 5F | `presence_console`, `privacy_refusal`, `clarify`, `web_off`, `pair` | real, sim providers | yes |
| S12 | Research completion | P, T, D × L, K × Pr and W | `test_console_composer_e2e.py::test_words_stay_true_off_research` (the line goes to "Finished" while you stay on Presence: the widened poll, ADR-098), `::test_poll_stops_when_hidden`, `::test_poll_resumes_when_shown` (and after `setOffline(false)`); `::test_s12_cue_under_the_entity` (O3) | 5D, 7A | `presence_console`, `task_in('completed')` | real, sim providers | yes |
| S13 | Evidence exploration | T, D (820×1180, 1440×900, 2560×1440) and P 390×844 × L, K × W | `test_workspace_presenter_e2e.py::test_report_evidence_expands`, `::test_provenance_classes_stay_apart` (the six classes, in words first) | 5B, 5D | `task_in('completed')` | real, sim providers | yes |
| S14 | Voice interaction | P, T, D × L, K × Pr (Talk) and the voice page | `test_voice_e2e.py` and `test_voice_check_e2e.py` (re-specified to reach the voice page through the menu, 3D); `::test_s14_talk_and_the_chip` (Talk opens voice; the chip lights for every capture and clears at stop) | 3D, 7A | `fake_media`, `idle_console`, `pair` | sim media; the speech engines are real where installed | yes, with a fake microphone. The speech-engine parts need the engines (`need_speech`, `test_voice_e2e.py:58`); the report says which ran |
| S15 | Supported file handling | D (1440×900, 1920×1080), T 1180×820 × L × Pr, W | `test_console_composer_e2e.py::test_attach_follows_upload`; `test_presence_desktop_e2e.py::test_drop_on_the_composer` (6A); `test_console_artifacts_e2e.py` (upload, limits, held files) | 5D, 6A | `upload_on`, `upload_off` | real | yes |
| S16 | Artifact creation and exploration | all 8 × L, K × W | `test_workspace_presenter_e2e.py::test_each_kind_has_its_view`, `::test_full_screen_and_back` (O19, default (b): the entity stays in its adjacent host, nothing in the header's compact host), `::test_export_command_is_named`; `test_presence_desktop_e2e.py::test_open_beside_swap_close`; `test_console_artifacts_e2e.py`, `test_g2_explorable_e2e.py` (re-specified) | 5B, 5D, 6A | `upload_on`, the existing artifact fixtures | real | yes |
| S17 | Knowledge and memory access | P 390×844, T 820×1180, D 1440×900 × L × C (lists), W (one item) | `test_workspace_presenter_e2e.py::test_knowledge_item_and_graph_open_in_workspace` (`#knowledge/<id>`, `#graphs/<id>`, Esc back to the list); `::test_s17_memory_log_in_mind` (O17) | 5D, 7A | `idle_console` with a knowledge item, a graph, memory records | real | yes |
| S18 | Autonomy configuration | P, T, D × L × C | `test_console_autonomy_e2e.py` and `test_pocket_autonomy_e2e.py` (re-specified `go()`); `::test_s18_enrolment_lights_the_chip` (O7) | 3B, 3C, 7A | `owner` (`test_console_autonomy_e2e.py:97`), `enrolment_waits` | real | yes |
| S19 | System diagnostics | P, T, D × L, K × C | `test_console_control_e2e.py::test_status_page_holds_the_instance` (System › Status at `#overview`: instance, regulation, resources, provider health, language model) | 5E | `idle_console`, `writes_paused` | real | yes |
| S20 | Device pairing | P 390×844 (Pocket), D 1440×900 (console) × L, K × C | `test_phone_setup_e2e.py` (re-specified); `::test_s20_pair_link_opens_your_spark` (`mobile.js` reads `#pair=` first; the shell then opens `#spark`) | 3B, 3C, 7A | `bridge`, `unpaired` | real | yes |
| S21 | Cross-device continuity | P 390×844 + D 1440×900 together × L × Pr, W | `::test_s21_family_task_on_both`; `test_pocket_handoff_e2e.py`; `test_voice_e2e.py::test_voice_pocket_asks_and_the_owner_hands_over_the_microphone`; that a draft is not carried between devices is disclosed (ADR-102), not tested as a feature | 7A | `presence_console`, `bridge`, `pair` | real, sim providers | yes |
| S22 | Offline behavior | P, T × L, K × Pr, W (Pocket) | `test_pocket_pwa_e2e.py::test_offline_shell_and_routes` (6C); `tests/js/offline_check.mjs`; `test_pocket_outbox_e2e.py`; `test_pocket_composer_e2e.py::test_submit_and_outbox_when_offline` | 6C, 5F | `pair`, page offline | real | yes |
| S23 | Disconnection and recovery | P, T, D × L × Pr, W | `::test_s23_console_server_stops_and_returns` (chip row 1 lights, the composer says offline, both clear on return); `::test_s23_spark_unreachable_and_back` (chip row 6; the outbox sends on return) | 7A | `server_stopped`, `spark_unreachable` | real | yes |
| S24 | Failed and interrupted tasks | P, T, D × L, K × Pr, W | `test_console_composer_e2e.py::test_failed_cancelled_and_paused_words` (cancelled keeps its own word; "paused" only from writes paused or a missing worker); `::test_s24_reload_during_a_task` | 5D, 7A | `task_in('failed')`, `task_in('cancelled')`, `writes_paused`, `worker_missing` | real, sim providers | yes |
| S25 | Pending approvals | all 8 × L, K × Pr, W, C, and with the menu open | `::test_s25_question_lights_the_chip_on_idle_presence` (from the Presence channel, no change of page), `::test_s25_needs_you_in_the_menu`; `test_console_composer_e2e.py::test_privacy_refusal_waits_for_the_owner` | 7A, 7B | `question_waits`, `enrolment_waits`, `privacy_refusal` | real | yes |
| S26 | Authorization restrictions | P, T × L × every Pocket route; D × L × con | `test_presence_privacy_e2e.py::test_owner_only_never_reaches_pocket`, `::test_menu_lists_no_owner_only_destination_on_pocket`; `::test_s26_research_off_opens_presence_with_why` | 7B, 7A | `pair`, `pocket_research_off`, `locked` | real | yes |
| S27 | Privacy-sensitive operations | all 8 × L, K × Pr, W, C, and with the menu open | `test_presence_privacy_e2e.py::test_nothing_starts_on_load`, `::test_every_capture_lights_the_chip` (the five `nsf:capture` sources), `::test_stop_sensing_one_step`, `::test_headers_unchanged` (CSP, Permissions-Policy, HSTS bytes equal the baseline) | 7B | `fake_media`, `pair` | real, sim media | yes |
| S28 | Accessibility preferences | all 8 × L, K × Pr, W, C | `test_presence_a11y_e2e.py::test_axe_clean`, `::test_reduced_motion`, `::test_more_contrast`, `::test_forced_colours`, `::test_screen_reader_tree`, `::test_keyboard_only_journeys`, `::test_targets_44px`; `test_presence.py::test_reduced_motion_is_static_and_distinguishable` | 7C | `idle_console`, `pair` | real | yes (a real screen reader is §5's checklist) |
| S29 | Resource-constrained operation | P 390×844, T 820×1180, D 1440×900 × L × Pr, W | `test_presence_perf_compare.py::test_low_battery_caps_frames` (30 frames a second below 20 %, `presence.mjs:150-153`), `::test_hidden_page_draws_and_polls_nothing`, `::test_offscreen_entity_pauses`, `::test_slow_cpu_and_network_stay_usable` | 7C | `low_battery`, `slow_cpu`, `slow_network` | sim | yes. Real battery drain cannot be measured headless (disclosed) |

**The four added requirements:**

| # | The directive's words | Devices × themes × modes | Tests | Package | Fixtures | Kind | Runs here |
|---|---|---|---|---|---|---|---|
| X1 | "Explicitly test transitions between Presence, Workspace and Control modes" (1555) | all 8 × L, K × every ordered pair of modes (six), plus each through the emblem, Esc, back and forward | `test_entity_continuity.py::test_every_mode_pair` (the host, `data-mode`, the focus after the move, one entity); `::test_x1_back_and_forward` | 4A, 7A | `presence_console` | real | yes |
| X2 | "Test rapid interaction sequences, interrupted transitions and concurrent state changes" (1557) | P 390×844, T 1180×820, D 1440×900 × L × all modes | `test_entity_continuity.py::test_rapid_a_b_a_leaves_nothing_behind`; `test_presence.py::test_rapid_transitions_do_not_accumulate`; `::test_x2_concurrent` with each of: a theme switch during a move; a rotation during a move; the menu opened during a move; a task finishing while the menu is open; a question arriving while the owner types; the server stopping during a submit; two tabs on the same console, one finishing a task the other shows | 4A, 7A | `presence_console`, `task_in`, `question_waits`, `server_stopped` | real, sim providers | yes |
| X3 | "Existing functionality remains accessible and correct through the new navigation" (1559) | P, T, D × L × every destination | `test_feature_parity_e2e.py::test_every_row_reachable_in_two_actions`, `::test_every_control_visible_at_its_target`, `::test_every_legacy_address_opens`, `::test_every_row_names_its_check` (the inventory's `check` field names a test that exists) | 7A | all of §2 | real | yes |
| X4 | "Distinguish real integration evidence from simulated fixtures" (1561-1563) | every row | the "Kind" column of this page, copied into `docs/presence-project/RESULTS.md` and the review package; no simulated result is reported as live | 7C, 8C | none | | yes |

**The owner's identity instruction of 2026-12-02** (`.omc/handoffs/presence/IDENTITY_DIRECTIVE.md` §6) is verified
by its own package before Phase 3, and again after the redesign:

| # | What is checked | Devices × themes | Tests | Package | Kind | Runs here |
|---|---|---|---|---|---|---|
| I1 | Every visible product name follows the hierarchy (icon first; "NeuroSF" only where the audit allows; "NeuroSciFi" only where official) | the web folders, served pages, titles, manifests | the visible-name scan of 2D (against `docs/ui/brand-audit.json`'s allow-list) | 2D-build | real | yes |
| I2 | The emblem reads the same at every size and theme, and nothing stands beside it | P, T, D (390×844, 820×1180, 1440×900) × L, K, against the 39 baseline images | 2D-verify's before-and-after captures | 2D-verify, again in 8C | real | yes |
| I3 | The emblem's accessible name is exactly "NeuroSciFi", its description "Back to Presence"; it works by keyboard | all 8 × L | 2D-verify's accessible-name check; `test_presence_a11y_e2e.py::test_screen_reader_tree` | 2D-verify, 7C | real | yes |
| I4 | Nothing else changed: the existing suites pass | | the existing suites, in chunks | 2D-verify, 7D | real | yes |
| I5 | The voice says "Neuro S F" when it names the product (owner answer O23): the pronunciation pass turns written "NeuroSF" into the letters form; the two spoken strings that name the product use it; "NeuroSF" is accepted as a spoken address; the name is in `SELF_NAMES`, so it is never searched as a subject | the voice engine and command code (no device) | `tests/test_brand_identity.py` (new) plus the voice unit tests | 2D-build | real | yes; "heard on the owner's speakers" is the owner's hands-on check, not automated |

---------------------------------------------------------------------------------------------------------------------

## 4. The seven people of §19

`DIRECTIVE.md:1685-1699`. Package 8A (a fresh agent, on a scratch instance, ADR-105) walks each script in Chromium at
the screens named, in both themes, and ticks each line. A line that cannot be ticked is a defect in
`docs/presence-project/AUDIT.md` with its severity. Lines that need a real device or a person are marked "§5" and go
to the owner's checklist.

### 4.1 A first-time user
Screens: 390×844 (Pocket, unpaired then paired), 1440×900 (console). Script: open the app for the first time; say
what it is from the first screen alone; pair Pocket from the console's "Add a phone"; ask a first question; find
where the answer is.
- [ ] The first screen shows the entity, the composer and two header controls, and nothing that needs explaining.
- [ ] The composer's placeholder says what it does (O4), and the composer holds no privacy sentence; the sentence is on
  System › Privacy and web (console) and Your Spark (Pocket), in the same words, two actions from the menu (O27).
- [ ] Pairing works from the QR or the link, and Pocket opens on Your Spark afterwards (S20).
- [ ] After asking, the line under the field says what is happening in plain words, and changes when it finishes.
- [ ] The answer is one tap or click away from the finished line.
- [ ] No message uses a code name, a file name or an internal word.

### 4.2 A returning user
Screens: 1440×900, 390×844. Script: open the console with a finished task, a waiting question and an enrolment
request from yesterday; catch up; answer the question; reopen the last report.
- [ ] The chip shows what needs you without opening anything; the menu's "Needs you" lists each one.
- [ ] The finished task appears as one line under the entity, which can be dismissed and does not return while the
      page is open.
- [ ] The question opens in at most two actions; answering it clears the chip.
- [ ] The research list shows yesterday's tasks with their follow-ups; "Recent" in the menu is empty after a reload
      (nothing about what was looked at is stored).

### 4.3 A voice-first mobile user
Screens: 390×844 and 844×390 (Pocket), with `fake_media`. Script: one-handed, open Pocket, press Talk, ask by
voice, stop, read the answer; dictate a question; mark an activity by voice.
- [ ] Talk and the menu button are within the thumb's reach (RESPONSIVE_SPEC §3.7).
- [ ] Every capture lights the chip, with its own stop, and the chip clears when it stops (all five sources).
- [ ] Consent is asked before the microphone, exactly as today.
- [ ] Dictation is reachable (behind More, O18) and the limits (300 characters, 1024 bytes) are said when reached.
- [ ] Held sideways with the keyboard open, the field and Send stay on screen above the keyboard, and the entity
  (at its 96 px floor) is one short scroll up; it is never hidden or moved into the header (RESPONSIVE_SPEC §2.5).
- [ ] §5: on a real phone, the keyboard does not cover the field, and the back gesture closes a sheet.

### 4.4 A desktop power user
Screens: 1920×1080, 2560×1440. Script: keyboard only. Open the menu with Ctrl/Cmd+K, go to five places by typing,
ask a question, open two items side by side, swap them, go back to Presence with `g` `p`, list the shortcuts with `?`.
- [ ] Every step works without a mouse; focus is always visible and never lost after a move of the entity.
- [ ] Ctrl/Cmd+K focuses the search field; arrows and Enter choose; Esc closes and returns focus.
- [ ] "Open beside", "Swap" and "Close pane" work, and a reading line never exceeds the measure of RESPONSIVE_SPEC.
- [ ] Every old address (`#overview`, `#research`, …) still opens its page when typed.

### 4.5 A tablet-based researcher or creator
Screens: 820×1180 and 1180×820, touch. Script: ask a question; read the report with its evidence; rotate; open a
knowledge item and a graph; make something from the artifacts page; with a pen (§5), mark text.
- [ ] Upright, the entity is a strip above the work; sideways, a column beside it; it is never a header icon in W.
- [ ] Rotating keeps the page, the reader's place in the work (the block at the top stays at the top, RESPONSIVE_SPEC
  §2.4), the entity and the focus.
- [ ] A knowledge item and a graph open as their own reading space and Esc returns to the list.
- [ ] Every target is at least 44 px; sheets close by swipe or by their button.
- [ ] §5: a real pen selects and drags like a mouse, and the hint words do not promise drag where it does not work.

### 4.6 A system owner managing advanced capabilities
Screens: 1440×900, 390×844 (Pocket). Script: turn web access off and on; change autonomy; approve a research node;
check System › Status; find the quiet command and the paired-phone commands; confirm Pocket shows none of this.
- [ ] Each management page is in the menu under its group, in at most two actions.
- [ ] A question sent while web access is off says "Not sent: web access is off" with a link to the switch.
- [ ] Every setting keeps its confirmation, and every limit is still said where it applies.
- [ ] The quiet and paired-phone commands are named on their pages (O15, O16 defaults).
- [ ] Pocket's menu lists no owner-only page, and typing an owner-only address on Pocket opens Presence.

### 4.7 A user under accessibility or resource limits
Screens: 320×568 and 1440×900; reduced motion, more contrast, forced colours, 200 % zoom; `low_battery`, `slow_cpu`.
Script: do 4.1's question journey under each setting, then with a screen-reader tree check.
- [ ] Under reduced motion the entity moves between places instantly and is still told apart by shape and words.
- [ ] More contrast and forced colours keep every control, the chip and the provenance words visible.
- [ ] At 320×568 and at 200 % zoom nothing needs sideways scrolling, and the composer stays usable.
- [ ] The screen-reader tree has one `main`, one `h1`, a named menu dialog, and the chip announced when it lights.
- [ ] With low battery the entity draws at most 30 frames a second; with the page hidden it draws nothing and polls
      nothing.
- [ ] §5: VoiceOver on the owner's iPhone reads the emblem as "NeuroSciFi" and the menu as a dialog.

---------------------------------------------------------------------------------------------------------------------

## 5. The owner's hand checklist for Apple devices (a complement to W1's automated WebKit runs)

Package 7A prepares it; the owner ticks it on his own iPhone and iPad; 8C copies the result into the review package
as "checked by hand on <device>, <date>". About ten minutes. Each line names the scenario or person it stands in for.

- [ ] iPhone, Safari: open Pocket from the home screen icon; it opens on Presence (S01, S22).
- [ ] Type a question: the keyboard does not cover the field, and the entity shrinks but stays (RESPONSIVE_SPEC §3.6).
- [ ] Open the menu by tapping: no keyboard rises; swipe down closes it (S25, F10).
- [ ] Start Talk: Safari asks for the microphone once; the chip lights; stopping clears it (S14, S27).
- [ ] Turn the phone sideways and back: nothing is lost (S09).
- [ ] Airplane mode: ask a question; it waits in the outbox; turn the network on; it sends (S22, S23).
- [ ] VoiceOver: the emblem reads "NeuroSciFi"; the menu reads as a dialog with its heading (S28).
- [ ] iPad, Safari, upright then sideways, then in Split View at half width: the layout follows (S08, S09).
- [ ] iPad with a pen, if available: select text in a report; drag works where the words say it does (4.5).

---------------------------------------------------------------------------------------------------------------------

## 6. Screenshots: modes × screens × themes

Package 8C captures every cell below, for each app, with `scripts/ui/presence_capture.py`, into
`docs/ui/gallery/presence-after-<app>-<mode>-<width>x<height>-<theme>.webp` (the "before" images use the same pattern,
`presence-before-…`). 8 screens × 2 themes × 3 modes = 48 images per app, 96 in all. Each is taken in Chromium, from a
fixture state, and labelled "simulated" where the state comes from a fixture.

What each mode shows:

| Mode | Console | Pocket |
|---|---|---|
| presence | `#presence`, idle | `#presence`, paired, idle |
| workspace | `#research` with a completed report open (`task_in('completed')`) | `#research` with a finished family task |
| control | `#overview` (System › Status) | `#spark` (Your Spark) |

| Screen | presence L | presence K | workspace L | workspace K | control L | control K |
|---|---|---|---|---|---|---|
| 320×568 | [ ] | [ ] | [ ] | [ ] | [ ] | [ ] |
| 390×844 | [ ] | [ ] | [ ] | [ ] | [ ] | [ ] |
| 430×932 | [ ] | [ ] | [ ] | [ ] | [ ] | [ ] |
| 820×1180 | [ ] | [ ] | [ ] | [ ] | [ ] | [ ] |
| 1180×820 | [ ] | [ ] | [ ] | [ ] | [ ] | [ ] |
| 1440×900 | [ ] | [ ] | [ ] | [ ] | [ ] | [ ] |
| 1920×1080 | [ ] | [ ] | [ ] | [ ] | [ ] | [ ] |
| 2560×1440 | [ ] | [ ] | [ ] | [ ] | [ ] | [ ] |

(One such grid per app.)

**Key states, in addition** (§20 asks for "key flows and states"), at 390×844 and 1440×900, both themes:
the menu open; the chip lit with "Needs you" in the menu; the composer in each of its words (drafted, submitted,
queued, working, waiting for you, finished, failed, cancelled, paused, offline, "not sent: web access is off");
a knowledge item and a graph in Workspace; two panes side by side (1440×900 only); full screen (O19); the phone
keyboard open (390×844 only); Pocket unpaired; Pocket offline; the locked console; reduced motion; forced colours.

The six recordings of §20 (Playwright video, ffmpeg) are listed in the plan, 8C.

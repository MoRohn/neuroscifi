# Identity refinement: browser verification

What this is: the browser evidence for the identity refinement as **committed** on branch `presence` in `3d0a5be`
("Identity: the brain icon alone in the headers, NeuroSF where a name is needed, NeuroSciFi as the official name").
The headers show only the brain emblem, a link named "NeuroSciFi"; visible full-name wordmarks became "NeuroSF" or
were removed; tab titles say "NeuroSF · ...". The owner's directive asks for this evidence
(`.omc/handoffs/presence/IDENTITY_DIRECTIVE.md` section 6).

Two verification passes produced this document. Every figure says which pass it comes from.

- **Pass 1** (2026-12-02, before the fixes): ran on the working tree as it then was, against `de39ea4`. It found the
  console header growing 16 px on phones and three smaller problems. Its full `tests/e2e` run is kept in section 6
  and is marked as such.
- **Pass 2** (2026-12-02, this revision, on the committed tree): re-measured, re-captured and re-ran the browser
  files that exercise headers and layout after the fix lane's changes. **Before** = `3d0a5be~1` (= `de39ea4`),
  extracted with `git archive` into a scratch folder and run with `PYTHONPATH` at that copy's `src` (every script
  asserted that `neuroscifi` and `presence_capture` were imported from the copy). **After** = the committed tree
  `3d0a5be` (the working tree had no change under `src`, `scripts` or `tests/e2e` against it).
- Machine: the owner's shared aarch64 workstation. Every run went through `.omc/bin/capped` with a `timeout`, one
  browser session at a time, with `HOME` and the `XDG_*` folders (and `NSF_SEARCH_KEY_DIR`) in a scratch folder;
  loopback only. No product file, test or other document was changed by either pass.
- Browsers: Chromium 153.0.8010.36 (`/usr/bin/chromium`, the browser `scripts/ui/presence_capture.py` launches, used
  for every before/after measurement and capture so both sides render identically); Playwright's bundled Chromium
  (used by `tests/e2e`); Playwright WebKit 27.2 in the `nsf-test-webkit` container (`scripts/ui/webkit_runtime.sh`).

## Verdict

The four claims of the fix lane hold in Chromium, measured on both trees with one script and the same fixture state:

1. **No header grows: true.** 114 cells per state (14 console views and pages x 6 widths in light, console Overview
   in dark, Pocket unpaired and paired x 6 widths x 2 themes), in both the screenshot state and the live state: every
   cell is equal to the hundredth of a pixel, except the accepted tablet exception (console at 820 px, the 10 views
   whose entity sits in the header, 99.14 → 67.80). The console Research and Voice header at 390 px is 76.34 → 76.34
   in the state where pass 1 saw it grow to 92.34, and 100.03 → 100.03 in the live state.
2. **The drawn brain is flush with the content edge: true for the drawing's box** (0 px at every width, both apps,
   both themes). The first inked pixel is 1 px inside it (the drawing's own margin inside its view box); the
   wordmark's first inked pixel was on the edge.
3. **The hint is `hidden` and the description is read once: true** in the browser's accessibility tree.
4. **Nothing else moved: true** apart from the accepted exception, the expected brand, footer and sentence changes,
   and run data. Pixel noise within a run is zero.

New in pass 2 (findings 1 and 2): the fix makes the link's box reach the very top of the viewport in the console's
three stage views on phones, so **the top side of the emblem's focus ring is drawn off screen** there; and the
console's header has been wrong in a right-to-left page since before the change (the fix corrects that), while
every page of both apps, before and after, gets a 10,000 px horizontal overflow in right-to-left from the skip
link.

## 1. The fix lane's claims, tested (pass 2)

| # | Claim | Result | Evidence |
|---|---|---|---|
| 1 | No header grows; one accepted exception (console at 820 px, 99.14 → 67.80, views whose entity sits in the header) | **True** | section 2: 114 cells per state; the only difference over 0.5 px is the exception, in exactly the 10 views it names (Overview also in dark) |
| 2 | The drawn brain's left edge is flush with the content's left edge at every width | **True for the drawing's box; first inked pixel 1 px inside** | SVG box left minus content edge: 0 px in all 114 cells; inked-pixel scan: +1 px everywhere (before: 0 px); vertical centre equals the row's centre to 0.01 px |
| 3 | `#emblemHint` is `hidden`; the description is read once | **True** | `hidden` is true in both apps; the accessibility tree has one `link` "NeuroSciFi" with description "Back to Overview" / "Back to the top" and no separate text node with those words |
| 4 | Nothing else moved | **True**, with the exception and the expected changes | section 3: every difference is the brand area, a footer prefix, an audit sentence, run data, or the tablet shift; within-run noise 0 px |

## 2. Header measurements (Chromium, pass 2)

**Method.** One script (`probe.py`, scratch) imports `presence_capture.py`'s own `Run` (the README research console
with one finished question and the entity idle; the e2e Pocket bridge and Spark) and `new_context` (scale 1, reduced
motion, UTC, en-US, touch up to 1180 px) from each tree, then opens every view at 320x568, 390x844, 430x932,
820x1180, 1180x820 and 1440x900. In each view it measures the header's height, the link's box (before: the
console's `.brandline` or Pocket's `.brand`), the SVG's box, the SVG's left edge against the content edge (the visible
heading's text, or on the desktop console the sidebar's first item, and the header's padding edge, which agree in
every cell), the first inked pixel of the drawing from a clip screenshot, and the SVG's vertical centre against the
centre of its header row and its neighbours. Each view is measured twice: as served (the live state) and after
`presence_capture`'s `MASK_JS` (the state of every screenshot, see below).

**Why pass 1 saw 76.34 and the fix lane 100.03 at 390 px.** It is the fixture state, not the viewport height or the
stage. The header's status line ("Instance … State version … Writes …") holds the instance id. As served it is the
id's first 8 characters (`console.js:357`); in every screenshot `MASK_JS` replaces it with "demo". At 390 px wide
the 8-character id makes the status line wrap to two lines (23.69 px more) and the 4-character "demo" does not. Pass
1 measured the captured (masked) pages: 76.34 / 99.14. The fix lane measured the live pages: 100.03 / 122.83. Both
viewports were 390x844. In both states the Research and Voice header is the emblem alone on the first row plus the
status. The growth pass 1 found appeared in the masked state; this pass measured both states: **in neither is there
growth any more**.

**Header height, before → after (CSS px; light; identical in dark where measured).** "Screenshot" = masked state,
"live" = as served; they differ only at 390 px.

| View | 320 | 390 screenshot | 390 live | 430 | 820 | 1180 | 1440 |
|---|---|---|---|---|---|---|---|
| Console, entity in the header: Overview, Teach & beliefs, Evidence, Questions, Autonomy, Knowledge, Graphs, Checkpoints, Memory log, Add a phone | 122.83 → 122.83 | 99.14 → 99.14 | 122.83 → 122.83 | 99.14 → 99.14 | **99.14 → 67.80** (accepted) | 67.80 → 67.80 | 67.80 → 67.80 |
| Console, entity on a stage: Research, Made and kept, Voice | 100.03 → 100.03 | **76.34 → 76.34** (pass 1: 92.34 after) | 100.03 → 100.03 | 76.34 → 76.34 | 64 → 64 | 64 → 64 | 64 → 64 |
| Console, locked page | 122.83 → 122.83 | 99.14 → 99.14 | 99.14 → 99.14 | 99.14 → 99.14 | 67.80 → 67.80 | 67.80 → 67.80 | 67.80 → 67.80 |
| Console Overview, dark | 122.83 → 122.83 | 99.14 → 99.14 | 122.83 → 122.83 | 99.14 → 99.14 | 99.14 → 67.80 | 67.80 → 67.80 | 67.80 → 67.80 |
| Pocket unpaired and paired, light and dark | 60 → 60 | 60 → 60 | 60 → 60 | 60 → 60 | 60 → 60 | 60 → 60 | 60 → 60 |

"Made and kept" also carries a stage (the third `data-presence-dock`); pass 1 did not know it. The page below the
header starts where it did in every cell except the 820 px exception (main top 148.14 → 116.80 on Overview).

**Box, drawing, alignment and centre (after; the same in light and dark and in both states).**

| App, width | Link box (x, y, w, h) | Drawn SVG (x, y, size) | Content edge | SVG left − edge | First inked pixel − edge (before → after) | SVG centre − row centre |
|---|---|---|---|---|---|---|
| Console, header entity, 320 / 390 / 430 | 8, 11.39, 44, 44 | 16, 19.39, 28 | 16 | 0 | 0 → 1 | 0 (33.39 vs 33.40; entity 33.40) |
| Console, stage views, 320 / 390 / 430 | **8, 0, 44, 44** | 16, 8, 28 | 16 | 0 | 0 → 1 | 0 (22.00 alone on row 1) |
| Console, 820 (header entity / stage) | 18, 11.39 / 9.50, 44, 44 | 24, 17.39 / 15.50, 32 | 24 | 0 | 0 → 1 | 0 (33.39 / 31.50, status the same) |
| Console, 1180 | 18, 11.39 / 9.50, 44, 44 | 24, 17.39 / 15.50, 32 | 24 (sidebar item box) | 0 | 0 → 1 | 0 |
| Console, 1440 | 64, 11.39 / 9.50, 44, 44 | 68, 15.39 / 13.50, 36 | 68 (sidebar item box) | 0 | 0 → 1 | 0 |
| Console, locked, every width | as header-entity views | as header-entity views | 16 / 24 / 68 | 0 | 0 → 1 | 0 |
| Pocket, 320 / 390 / 430 | 8, 7.50, 44, 44 | 16, 15.50, 28 | 16 | 0 | 0 → 1 | 0 (29.50; pairing state 29.50) |
| Pocket, 820 / 1180 / 1440 | 18 / 48 / 184, 7.50, 44, 44 | 24 / 54 / 188, 13.50 / 13.50 / 11.50, 32 / 32 / 36 | 24 / 54 / 188 | 0 | 0 → 1 | 0 |

The link is 44 x 44 in every cell, its box never leaves the viewport (smallest left 8, smallest top 0), and it
overlaps no other control in any cell (0 overlaps against every visible link, button, field and focusable element).
The vertical centre of the drawing is exactly where the wordmark's was (33.39 / 22.00 / 31.50 / 29.50) in every
cell. The drawing's geometry starts 1.76 / 2.01 / 2.26 px inside its 28 / 32 / 36 px box; with its stroke the first
inked pixel is 1 px in.

## 3. Where pixels differ (Chromium, pass 2)

78 full-page captures per side, the same set as pass 1: console Overview (320x568, 390x844, 820x1180, 1180x820,
1440x900); Research with its report open, Voice, Add a phone and the locked page (390x844, 820x1180, 1440x900); Pocket
unpaired and paired (the five sizes) and its Research and Voice sections (viewport, scrolled); the phone setup page
(opened); the Presence gallery (viewport); light and dark. Each capture was taken twice 1.5 s apart, and Pocket's
light set was captured a second time in a separate run of the after tree, to know the noise. Differences are
pixels whose channels differ by more than 24, grouped into boxes.

| Area | What changed | Example boxes (page x, y, w, h) |
|---|---|---|
| Header brand area | wordmark and "Owner console" replaced by the emblem | console 390: (10, 13, 107, 40) and (117, 22, 114, 23); console 1440: (62, 9, 120, 48) and (183, 23, 113, 23); Pocket 390: (10, 10, 107, 40); Pocket 1440: (182, 6, 120, 48) |
| Footer | "NeuroSciFi · " prefix gone | console 390 Overview (68, 4682, 255, 24); Pocket 390 (92, 5740, 206, 24) |
| Sentences the audit names | "Talk to NeuroSF.", "answers come as text and speech", "Run `nsf start` …", the select's "Choose for me" | voice 1440 (417, 145, 503, 27), (818, 437, 257, 26); Add a phone 1440 (331, 338, 519, 27); research 1440 (664, 531, 174, 24); Pocket voice section 1440 (378, 466, 275, 26) |
| **Tablet exception** (console 820, Overview and Add a phone) | the header is one row: the navigation and the page start 31.34 px higher | best whole-pixel realignment is 31 px (mean difference 1.82 against 5.57 at 30 px); what remains is the same text re-rasterised at a 0.34 px offset, read in crops |
| Pocket 320x568 paired | page 21 px shorter | the voice-mode sentence ("answers come as text and speech") is one line shorter; the content below is the same, shifted |
| Run data, not the change | timestamps ("2026-12-02 23:58:14 UTC"), loopback ports, "tokens/s" | console Overview 390 (248, 2188, 67, 24); research report times at x 72 to 120 and 980 to 1047; endpoint and speed (1188, 5430) |
| Noise, not the change | Pocket unpaired 1440: the chip row (y 335) renders 1 px apart **between runs** (the same boxes appear between two runs of the after tree); console Voice 820: the selected tab label shows the same 1 px effect (attributed by analogy, not re-run); the setup page's pulsing icon tile (14 to 21 px between captures, both trees) | second Pocket run |
| No difference | the Presence gallery (6), Pocket's Research section (6); the setup page apart from its pulse; the locked page apart from brand and footer | 0 px |

Captures 1.5 s apart within a run differed by 0 px everywhere except the setup page's icon and one box of the
entity on the Research stage at 390 dark. Nothing else differed.

## 4. Accessibility and keyboard (Chromium, pass 2, after tree)

| Check | Result |
|---|---|
| Accessibility tree (CDP `Accessibility.getFullAXTree`), both apps, 390 and 1440, light and dark | one `link` named exactly "NeuroSciFi", description "Back to Overview" (console) / "Back to the top" (Pocket), no children, not ignored |
| The hint as separate text | none: no `StaticText` with the hint's words anywhere in the tree; the header's aria snapshot reads link "NeuroSciFi", the entity's button, the status (console) or the pairing state (Pocket), with no "Back to …" text (pass 1 found it there) |
| Tab order from a fresh load | as in pass 1: console 1 skip link, 2 emblem, 3 the entity's button, 4 "Overview"; Pocket 1 skip link, 2 emblem, 3 "Enter it under Your Spark", 4 "Field session" |
| Enter on the emblem | console, from Research: hash `#overview`, view Overview, focus on `h1#h-overview`; Pocket: hash `#main`, scroll 1500 → 4 (390) and 885 → 16 (1440), focus on `main` (no ring, existing behaviour) |
| Focus ring, landing views (Overview, Pocket), 390 and 1440, both themes | 3 px outline, 2 px offset, fully visible on all four sides (images read): ring top 6.39 (console) / 2.5 (Pocket), left 3 at 390 |
| **Focus ring, console stage views on phones** (Research, Voice, Made and kept at 320, 390, 430; both themes) | **the box's top is at y 0, so the ring's top side (y −5 to −2) is outside the viewport: three sides show** (images read); its bottom (y 49) reaches into the status line's box (which starts at 44) and touches the top of "Instance". At 820 and 1440 the ring top is 4.5: fully visible. Finding 1. |
| Hit box | 44 x 44 in every cell; no overlap with any other control (section 2) |
| 320 CSS px at 200 % (device scale 2), and 720 CSS px at 200 %, both apps, both themes | no overlap between header items, no horizontal overflow (scroll width = viewport width) |

**Right-to-left** (`document.documentElement.dir = 'rtl'` after load; console Overview and Research, Pocket paired;
390 and 1440; both trees):

- **After:** the emblem's drawing is flush with the content's **right** edge: SVG 346 to 374 against an edge of 374
  at 390, 1336 to 1372 against 1372 (console) and 1216 to 1252 against 1252 (Pocket) at 1440. Header heights are
  the same as left-to-right. With touch emulation at 390 the header reads emblem right, entity left, status mirrored
  (image read).
- **Before:** Pocket's wordmark was flush right too. The console's was not: `.brandline` used `margin-right: auto`,
  so at 390 the wordmark ended at 297 (77 px short of the edge) and at 1440 the brand block sat in the middle of the
  header (657 to 879). The change fixes this.
- **Broken in both trees, not by the change:** the skip link sits at `left: -9999px`. In right-to-left that is
  scrollable overflow: the page is 10,389 px wide at 390 and 11,439 px at 1440. With touch emulation the layout
  viewport widens to 1,560 px and the first screen is empty; element screenshots of the header in a desktop context
  came out blank. Finding 2.

## 5. Playwright WebKit (container `nsf-test-webkit`, WebKit 27.2, pass 2)

Console Overview and Pocket unpaired and paired, 390x844 and 1440x900, light and dark, before and after (Pocket with
touch emulation at both sizes, because of the existing hang at 1440 without it, which was not re-tested).

| | Before | After |
|---|---|---|
| Console header | 98.70 (390), 67.39 (1440) | 98.70, 67.39: unchanged |
| Pocket header | 60 | 60 |
| Link box | wordmark block | 44 x 44 at x 8 / 64 (console), 8 / 184 (Pocket) |
| SVG left − content edge | 0 | 0 (16 / 68 console, 16 / 188 Pocket) |
| SVG centre − row centre | 33.19 vs 33.20; Pocket 29.5 = 29.5 | the same |
| Console errors per load | console 21, Pocket unpaired 5, Pocket after pairing 3 | **the same: 21, 5, 3** |

Every error is "Refused to apply a stylesheet because its hash, its nonce, or 'unsafe-inline' does not appear in the
style-src directive", in both trees. (Pass 1 counted 6 for Pocket unpaired; this pass counted 5 on both trees.
The console count rose to 23 on both trees after the screenshot mask ran.) The container was started and stopped
only through `scripts/ui/webkit_runtime.sh` and is not running.

## 6. Browser tests

**Pass 2: the files that exercise headers and layout, each alone on the committed tree** (`pytest -q -rfEs -p
no:cacheprovider tests/e2e/<file>`, Playwright's bundled Chromium):

| File | Passed | Failed | Time (s) | Pass 1 (before the fixes) passed / failed / time |
|---|---:|---:|---:|---|
| `test_ui_matrix.py` | 7 | 0 | 28.78 | 7 / 0 / 29.28 |
| `test_console.py` | 18 | 0 | 69.78 | 18 / 0 / 67.01 |
| `test_pocket.py` | 13 | 0 | 30.79 | 13 / 0 / 30.31 |
| `test_a11y_tree.py` | 3 | 0 | 14.02 | 3 / 0 / 15.68 |
| `test_presence.py` | 19 | 0 | 98.47 | 19 / 0 / 96.92 |
| `test_t4_ux.py` | 16 | 0 | 64.63 | 16 / 0 / 64.82 |
| `test_console_uat.py` | 28 | 0 | 78.22 | 28 / 0 / 80.07 |
| `test_phone_setup_e2e.py` | 3 | 0 | 11.17 | 3 / 0 / 9.67 |
| `test_presence_perf.py` | 1 | 0 | 139.09 | 1 / 0 / 139.60 |
| **9 files** | **108** | **0** | **534.95** | **108 / 0** |

The first four ran at 19:18 to 19:20; the session was then stopped by the machine's out-of-memory guard (another
process), so the other five ran again from the start at 20:20 to 20:26, each alone.

**Performance against `docs/presence-project/baseline/perf.json`** (`test_presence_perf.py`, run twice):

| Measurement (continuous motion, 5 s) | Baseline | Run 1 | Run 2 |
|---|---|---|---|
| desktop 1280, x1: frames; rAF p50 / p95 ms | 304; 16.7 / 16.8 | 305; 16.7 / 16.8 | 304; 16.7 / 16.7 |
| desktop 1280, x1: renderer script ms per frame p50 / p95 | 0.3 / 1.6 | 0.3 / 1.5 | 0.3 / 0.4 |
| phone 390, x1: frames; rAF p50 / p95 ms | 305; 16.7 / 16.8 | 304; 16.7 / 16.7 | 303; 16.7 / 16.8 |
| phone 390, x1: renderer script ms per frame p50 / p95 | 0.3 / 1.6 | **1.5** / 1.7 | 0.3 / 1.6 |
| phone 390, x1: DevTools script / layout / style ms per frame | 0.494 / 0.184 / 0.116 | 1.407 / 0.527 / 0.321 | 0.638 / 0.237 / 0.150 |

Run 1's phone script time was 5 times the baseline; run 2, straight after, was back at the baseline, so it is
machine noise, not the change. Frame rate, DOM nodes (2,776), listeners (75), SVG paths (14), scene commits
(31 to 33 at x1, 62 to 65 at x4; baseline 31 to 32 and 62 to 64), the 200 transitions' wall time (6.5 to 7.1 s;
baseline 6.6 to 7.1) and the idle console (300 and 301 frames, settled after 55.5 and 55.7 s against 55.6) match
the baseline in both runs. Heap change over 200 transitions stayed between -59 and +61 KB in every run (baseline
-5 to +112).

**Pass 1: the full `tests/e2e` run.** Run before the fixes, on the tree that then had the 16 px header growth; the
files in the table above were re-run after. Each file ran as its own capped run, in order. Not run:
`test_voice_e2e.py`, `test_voice_check_e2e.py` (they talk to the live speech containers), `census.py` (a helper).

| File | Passed | Failed | Time (s) | Baseline passed / failed / time |
|---|---:|---:|---:|---|
| `test_a11y_tree.py` | 3 | 0 | 15.68 | 3 / 0 / 15.9 |
| `test_caution_e2e.py` | 2 | 0 | 9.76 | 2 / 0 / 9.5 |
| `test_console_artifacts_e2e.py` | 14 | 0 | 57.00 | 14 / 0 / 55.5 |
| `test_console_autonomy_e2e.py` | 8 | 0 | 15.66 | 8 / 0 / 15.6 |
| `test_console.py` | 18 | 0 | 67.01 | 18 / 0 / 67.6 |
| `test_console_research.py` | 6 | 0 | 37.04 | 5 / 1 / 36.8 |
| `test_console_uat.py` | 28 | 0 | 80.07 | 27 / 1 / 78.2 |
| `test_focus_kept.py` | 3 | 0 | 28.88 | 3 / 0 / 25.6 |
| `test_g2_explorable_e2e.py` | 8 | 0 | 9.30 | 8 / 0 / 8.3 |
| `test_phone_setup_e2e.py` | 3 | 0 | 9.67 | 2 / 1 / 10.0 |
| `test_pocket_autonomy_e2e.py` | 1 | 0 | 3.21 | 1 / 0 / 2.8 |
| `test_pocket_caution_e2e.py` | 2 | 0 | 6.36 | 2 / 0 / 5.8 |
| `test_pocket_handoff_e2e.py` | 6 | 0 | 20.33 | 6 / 0 / 20.4 |
| `test_pocket_outbox_e2e.py` | 4 | **2** | 41.55 | 5 / 1 / 10.5 |
| `test_pocket_push_e2e.py` | 6 | **1** | 19.77 | 7 / 0 / 19.6 |
| `test_pocket.py` | 13 | 0 | 30.31 | 13 / 0 / 30.2 |
| `test_pocket_research_e2e.py` | 11 | **1** | 50.48 | 12 / 0 / 46.5 |
| `test_pocket_signing_e2e.py` | 2 | 0 | 7.91 | 2 / 0 / 7.9 |
| `test_pocket_uat.py` | 42 | 0 | 84.16 | 42 / 0 / 80.7 |
| `test_presence_perf.py` | 1 | 0 | 139.60 | 1 / 0 / 138.7 |
| `test_presence.py` | 19 | 0 | 96.92 | 19 / 0 / 95.0 |
| `test_reasoning_console.py` | 3 | 0 | 13.67 | 3 / 0 / 12.7 |
| `test_t4_ux.py` | 16 | 0 | 64.82 | 16 / 0 / 63.1 |
| `test_ui_matrix.py` | 7 | 0 | 29.28 | 7 / 0 / 28.5 |
| **24 files** | **226** | **4** | **938.4** | **226 / 4 / 885** |

What happened to each pass-1 failure (each run again alone twice on that tree and twice on the then-committed copy):

| Test | First error | Pass-1 tree, alone | `de39ea4` copy, alone | Touches the change? |
|---|---|---|---|---|
| `test_pocket_push_e2e.py::test_unpairing_drops_the_subscription_on_the_spark_and_in_the_browser` | a 403 after unpairing (`:189`) | passed, passed | passed, passed | No: a request that raced the unpairing; the change edits only `sw.js`'s notification title and cache name |
| `test_pocket_outbox_e2e.py::test_a_question_written_offline_waits_and_is_sent_once_when_back` | `assert (3 == 2)` (baseline signature) | passed, passed | **failed**, passed | No: outbox code unchanged; known intermittent fault (BASELINE.md §3) |
| `test_pocket_outbox_e2e.py::test_a_lost_reply_is_asked_again_and_queues_one_task` | `#outboxsend` click timeout: the page's own resend won the race (baseline signature) | failed, failed | passed, **failed** | No: over 18 interleaved runs each, 7 failures on the pass-1 tree, 3 on the copy (baseline 4 in 18); Fisher's exact test p = 0.26 |
| `test_pocket_research_e2e.py::test_notifications_are_opt_in_and_only_from_the_open_page` | `net::ERR_NETWORK_CHANGED` | passed, passed | passed, passed | No: a host network flake (a container restarted during that session) |

## 7. Non-browser suites (reported to this pass, not run by it)

Run by the coordinator on the tree before the fixes: **9,608 passed, 0 failed, 18 skipped**:

| Suite | Passed | Skipped |
|---|---:|---|
| `tests/test_*.py` | 1,049 | |
| `tests/console`, `tests/inference`, `tests/presence`, `tests/uat` | 1,875 | 9 (live remote-provider tests) |
| `tests/voice` | 281 | |
| `tests/webcortex` | 2,905 | 9 (live network and provider-key tests) |
| `tests/artifacts` | 2,327 | |
| `tests/instance` | 1,171 | |

Not run: `tests/mcs` and `tests/acceptance`, whose code the change does not touch.

Run by the fix lane after the fixes: the brand, console, intent and sense tests (`test_brand_identity.py`,
`test_brand_assets.py`, `test_brand_wordmark.py`, `tests/console`, `test_intent.py`, `test_sense.py`) **448 passed**;
`tests/voice` and `tests/test_packaging.py` **295 passed**; the ten `tests/js` checks passed.

## 8. Branding in the running pages (pass 1; pass 2's pixel comparison found the same changes)

- "NeuroSF" appears only in the four tab titles ("NeuroSF · Owner console", "NeuroSF · Pocket", "NeuroSF · Set up
  Pocket", "NeuroSF · Presence gallery") and in "Talk to NeuroSF." on the console Voice view.
- "NeuroSciFi" appears only as the emblem's accessible name in every console and Pocket view. No visible
  "NeuroSciFi" remained in any view pass 1 opened (all four footers, the voice lede and mode text, "Let NeuroSciFi
  choose" and "Start NeuroSciFi with `nsf start`" are gone).
- Served by the Pocket bridge: the manifest's `name` "NeuroSciFi Pocket" and its description are unchanged (allowed);
  the service worker cache went from `-28` to `-29`; the notification title from "NeuroSciFi Pocket" to "Pocket",
  checked in a browser by `test_pocket_push_e2e.py::test_push_opt_in_test_push_finish_and_opt_out`.
- Views pass 1 did not open: Made and kept's "Made by NeuroSciFi" labels, the microphone consent dialog, the voice
  check, the transcript speaker label, the setup page's per-phone certificate steps.

## 9. Images for the owner (`docs/ui/gallery/`, pass 2)

All re-captured from the committed tree in this pass (viewport, top of the page, WebP quality 82). Each Chromium image
pairs with the committed `presence-before-*.webp` of the same name.

- Chromium (18): `identity-after-console-overview-{1440x900-light, 1440x900-dark, 820x1180-light, 820x1180-dark,
  1180x820-light, 390x844-light, 390x844-dark, 320x568-light}.webp`, `identity-after-console-research-390x844-dark`,
  `identity-after-console-voice-{1440x900-light, 390x844-dark}`, `identity-after-console-phones-1440x900-light`,
  `identity-after-pocket-paired-{390x844-light, 390x844-dark, 820x1180-light, 1440x900-dark, 320x568-light}`,
  `identity-after-pocket-unpaired-390x844-light`.
- Playwright WebKit (4): `identity-after-console-overview-390x844-light-webkit`,
  `identity-after-console-overview-1440x900-dark-webkit`, `identity-after-pocket-paired-390x844-dark-webkit`,
  `identity-after-pocket-paired-1440x900-light-webkit` (Pocket with touch emulation).
- `identity-before-after.png` (2432 x 3774): rows console desktop 1440, tablet 820, phone 390, **console phone 390
  Research view (new: its whole header, where pass 1 saw it grow)**, Pocket phone 390, Pocket tablet 820; before on
  the left, after on the right, each as the first screen and its header brand area enlarged 2x; light above, dark
  below. Both sides come from this pass's captures of `3d0a5be~1` and `3d0a5be`, in the screenshot state.

## 10. What a person sees (pass 2: the sheet and 17 of the new images read)

- **Recognisable.** At 28, 32 and 36 px the emblem reads as a brain seen from above. Crisp and bright in dark; in
  light at 28 px the interior lines are thin and read as texture, the outline carries it (unchanged from pass 1).
- **Alignment.** The brain now lines up with the heading below on phones and tablets, with "Pocket" on Pocket's
  desktop page, and with the sidebar's item boxes on the console desktop (the sidebar's text starts 14 px further
  in, as before).
- **Console phone, Research and Voice.** The header is as tall as before and the status line sits where it was. The
  emblem is still alone on the first row, with nothing beside it, and the drawing sits 8 px below the top of the
  screen with the status line close underneath: the row reads a little tighter than the old wordmark row, and the
  emblem still looks orphaned there. Not worse than before in height; still the least balanced header.
- **Tablet console.** One row instead of two: tidier, and the page starts 31 px higher (the accepted exception).
- **Desktop and Pocket.** Balanced at every size; a small emblem top left, the status or pairing state top right.
- **Entity.** Nothing competes with it; the emblem is smaller and static.
- **Worse than before:** the focus ring in the console's stage views on phones loses its top side (finding 1). Seen
  only with the keyboard.

## 11. Findings

| # | Severity | Finding | Evidence | Suggestion |
|---|---|---|---|---|
| 1 | **Low to medium** (new with the fix) | Console, Research / Voice / Made and kept, at 320, 390 and 430 px: the link's box is at y 0, so the 3 px focus ring (2 px offset) is drawn from y −5 to −2, **outside the viewport: its top side is invisible**, and its bottom edge touches the status line. Three sides stay visible, so focus is still seen; the ring is not complete. At 820 and wider, and in every other view and in Pocket, the ring is whole. | section 4; images read | Give the emblem a smaller outline offset or an inset ring (for example `outline-offset: -3px` on `.nsf-emblem:focus-visible`), or keep at least 5 px between the box and the header's top in that row. Owner's call. |
| 2 | Low (exists before the change) | Right-to-left: the skip link's `left: -9999px` becomes 10,000 px of horizontal overflow in both apps and both trees; with touch emulation the first screen is empty. The change improves the console header in RTL (flush right, where the wordmark sat 77 px off or mid-header). | section 4 | Position the skip link with `inset-inline-start` or a clip-based visually hidden style before any RTL locale is supported. |
| 3 | Low (cosmetic) | The drawing's first inked pixel is 1 px inside the content edge (its box is flush); the wordmark's was on the edge. | section 2 | None needed; it is the icon's own margin. |
| 4 | Low (subjective) | The console's phone header in the stage views still has the emblem alone on its first row. Its height is unchanged. | images | 3B sets the header layout. |
| 5 | Low (subjective) | Light theme at 28 px: interior lines thin and light. | images | None unless the owner finds it too faint (A2 was the owner's choice). |
| 6 | Info (exists before the change) | Pass 1's intermittent e2e failures (outbox, push 403, network flake); WebKit hangs opening Pocket at 1440 without touch (not re-tested); the setup page's icon pulses under emulated reduced motion; the measured header height of the console at 390 depends on the instance id's length (8 characters wrap the status line, 4 do not). | sections 2, 3, 6 | Fix the outbox resend race (BASELINE.md §3); investigate the WebKit hang before WebKit joins the matrix. |

Resolved since pass 1: the 16 px phone growth (pass-1 finding 1), the drawn inset of 8 / 6 / 4 px (pass-1 finding
3), the hint read twice (pass-1 finding 4). The tablet header's single row (pass-1 finding 2) is now an accepted
exception, recorded in `docs/ui/BRAND_IDENTITY.md` section 6 item 12.

## 12. Not run, and why

- `tests/e2e/test_voice_e2e.py`, `tests/e2e/test_voice_check_e2e.py`: they talk to the owner's running speech
  containers.
- How the speech engine pronounces "NeuroSF": needs the speech servers (not started).
- Real iPhone and iPad Safari, real Android Chrome: not available. "Playwright WebKit" above is not Safari.
- A real screen reader (VoiceOver, NVDA, TalkBack): not available; section 4 is the browser's accessibility tree.
- Pass 2 did not re-run the rest of `tests/e2e` (section 6 keeps pass 1's run), the non-browser suites (section 7
  reports them), lint, type checks or the brand generator's `--check`.
- Not captured in either pass: the voice consent dialog, the voice check, the offline banner. Pass 2 measured the
  header of every console view but captured pixels only of the views pass 1 captured.
- Right-to-left was emulated by setting `dir`; no right-to-left language is shipped.

## 13. How to reproduce

The scratch scripts were deleted with the raw captures. Method: `presence_capture.py`'s `Run`, `new_context`,
`MASK_JS` and `launch` imported from each tree; the header measured with `getBoundingClientRect` and the inked edge
from a clip screenshot; full-page PNG captures twice per view; pixel differences labelled into connected boxes
(`scipy.ndimage`) and compared against the same tree's second capture and a second run; the shifted pages compared
again after removing the shift; the accessibility tree read through CDP; WebKit through `pw.webkit.connect` to the
endpoint `scripts/ui/webkit_runtime.sh` prints.

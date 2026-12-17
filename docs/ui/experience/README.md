# NeuroSciFi interaction review

Starting point on main was `925a747d6ba178c47704e05b1274a16dcb5f64f5`. The renderer, its theme and the brain artwork are unchanged.

[Before and after contact sheet](comparisons.webp) · [Full-size pairs](frames.md) · [Capability checklist](capabilities.csv) · [Atlas walkthrough](atlas.mp4)

## From asking to deciding

At rest, the shell centers the whole motion envelope in the usable viewport. The dock reports its height outside resize observer delivery. A wrapped detail line uses the space below the figure. The current turn and input share a surface. Expanded evidence scrolls above a fixed input. A report has a separate reading column at 960 px and up. On a narrow screen or with the keyboard open, the same figure moves to the header.

The console demo uses a disposable owner assertion for Atlas. Choosing a Monday does not write. Compare [the preview](proposal.png), [original statement](original.png), [failed request](retry.png) and [verified result](verified.png). The first update request in the recording receives an injected 503. The second reaches the local database. The tests check refusal, editing, recovery, and two sessions racing on the same version. No standing grant or persistent proposal is created.

## What was measured

The contact sheet pairs matching fixtures by viewport and theme. The browser draws the original moving figure, so frames can differ in phase. Timestamps and local example identifiers can differ. The keyboard frame uses a 310 px visual viewport inside a 320 × 568 layout. The rest of that image is the area a keyboard would cover.

| Task | Before | After |
|---|---|---|
| Resting body at 1440 × 900, approximate width | 223 px | 319 px |
| Resting body at 390 × 844, approximate width | 129 px | 184 px |
| Reach a brief answer's evidence | One disclosure | One disclosure, with a source count when available |
| Inspect a citation | Jump to the source | Jump and return to the referring sentence |
| Inspect a finished report during other work | Repeated question and ambiguous stage | Named background task and separate completion state |
| Correct an asserted deadline | No equivalent conversational preview | One choice of week, one explicit confirmation, retry in place |
| Three menu open/close cycles, Chromium trace | 90 layout events, max 1.50 ms | 91 layout events, max 1.39 ms |

The trace used Escape at 80, 35 and 220 ms. These are individual browser runs, insufficient for a performance claim. The scripted width sweep covered 320, 390, 479–481, 599–601, 819–821, 959–961, 1199–1201, 1280, 1365–1367 and 1440 CSS px. The accessibility tree contained the input and Send. Axe found no serious or critical violations at light rest or on the expanded dark conflict in either capture run.

The checklist's inventory column records the static parity suite against [the register](../FEATURE_PARITY.md). The register includes the controls, API boundaries and named checks. A row without a separate interaction result has no individual usability claim. No independent participants were available. Human task times, mistakes, backtracking, prediction of consequences and recovery times remain unknown. Physical touch devices, real speech, screen-reader use and live model quality remain unverified. Browser tests exercise scripted speech, enlarged text, touch emulation and visual viewport changes.

## Public page

The rebuilt [desktop](hero1440.png), [phone](hero390.png) and [compact phone](hero320.png) frames use reduced motion. At [200% browser zoom](hero200.png), a 1440 × 900 Chromium window used a 720 × 450 layout. Setup, resting Presence, a short answer, expanded sources and the report also fit without horizontal page scrolling. The practice decision changes only the page. The README uses a single responsive picture. Local Markdown previews checked 320, 390 and 1080 px in both themes.

## Repeat the checks

Use the repository development environment with Chromium, axe-core and the documented screenshot dependencies. Use an empty temporary directory for capture output. For the original build, point PYTHONPATH at the starting commit's extracted src tree. Keep traces local because browser traffic can contain temporary credentials.

```sh
PYTHONPATH=src python scripts/ui/experience_capture.py /tmp/experience
PYTHONPATH=src python scripts/ui/experience_capture.py /tmp/experience --inspect
PYTHONPATH=src python scripts/ui/experience_capture.py /tmp/atlas --decision
python scripts/ui/readme_screenshots.py --out /tmp/public-frames
python scripts/site/build_site.py
python scripts/site/check_links.py
python tests/site_replays.py --check
pytest -q tests/console/test_deadlines.py tests/e2e/test_deadline_e2e.py tests/e2e/test_bubble_e2e.py
pytest -q tests/console/test_feature_parity_inventory.py tests/test_brand_identity.py tests/test_pocket_shell_cache.py
pytest -q tests/e2e/test_{console,pocket}_{composer,shell}_e2e.py
pytest -q tests/test_site*.py tests/e2e/test_{site,get}_e2e.py
NSF_CHECK_NO_PYTEST=1 bash scripts/check.sh
```

Local results included 255 passing focused checks. Of 382 bubble, shell and composer cases, 324 passed on the first pass and all 58 failed cases passed on the targeted rerun after fixes. Five Pocket keyboard and offline checks passed, including recovery from a missing conversation model. The site and guided setup run passed 180 checks. Fresh permission replay verification required a working file sandbox and failed locally. The recorded example was retained. Linux artifact previews used a disposable isolated Linux console connected to the host browser. No installer download was tested against a live release. Consult the GitHub Actions run for release qualification.

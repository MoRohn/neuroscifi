# The product website: validation

These results were measured on 2026-12-11 on a local build of the `product-identity` branch, served under
`/neuroscifi/` from `127.0.0.1` on a free port. The host was the ARM reference workstation, with Playwright's Chromium
156 in headless mode. This host has no GPU in headless mode, so WebGL ran in software (SwiftShader). How the site is
built and deployed: [README.md](README.md).

## Tests

| Command | Result |
|---|---|
| `.venv/bin/python -m pytest -q tests/test_site.py` | 15 passed |
| `.venv/bin/python -m pytest -q tests/e2e/test_site_e2e.py` | 15 passed in 47 s (Chromium) |
| `.venv/bin/python -m pytest -q tests/test_unique_test_names.py tests/test_ci_shards.py` | passed |
| `python scripts/site/check_links.py` | 19 files, 0 broken links |

[`tests/test_site.py`](../../tests/test_site.py) checks the build without a browser:

- the files exist, and no `{{BASE_URL}}` is left;
- every local address resolves to a built file and none starts with `/`;
- the 404 page's addresses resolve from the site root;
- every `app/*.mjs` is byte-identical to `src/neuroscifi/presence/web/`, and every relative import resolves;
- the CSP allows only `'self'` scripts and styles; the only inline script is the structured data, and there are no
  inline styles;
- the description, canonical link and social card are present;
- the link checker reports nothing.

[`tests/e2e/test_site_e2e.py`](../../tests/e2e/test_site_e2e.py) drives the page in the browser:

- no console or page errors anywhere on the page;
- the hero figure is drawn;
- the tour advances by itself; Pause holds it; a state button shows that state and pauses the tour;
- reduced motion: all five figures are still, the hero is `gl-still`, and the tour is paused;
- the WebGL hero runs (`?gl=software`), its frame counter advances, and two screenshots 2 s apart differ;
- software WebGL without the parameter falls back to the drifting still picture;
- the tabs follow the WAI-ARIA keyboard pattern (arrows with wrap, Home, End, `aria-selected`, hidden panels);
- the navigation anchors scroll to their sections;
- the header emblem's accessible name contains "NeuroSciFi";
- axe-core finds nothing serious or critical in three scans (light desktop, dark desktop, light 390 px);
- the 404 page renders at a deep address.

## Lighthouse

Lighthouse 13.8.0 used Playwright's Chromium (`CHROME_PATH`), headless, with its default simulated throttling. The
mobile preset is a Moto G Power with 4× CPU slowdown and slow 4G; the desktop preset is `--preset=desktop`. The host's
benchmark index was 3536.

```sh
npm i --prefix /tmp/claude-1000/s/lh lighthouse
CHROME_PATH=<playwright chromium> lighthouse http://127.0.0.1:<port>/neuroscifi/ [--preset=desktop] \
  --only-categories=performance,accessibility,best-practices,seo --chrome-flags=--headless=new --output=json
```

| Run | Preset | Performance | Accessibility | Best practices | SEO | FCP | LCP | TBT | CLS |
|---|---|---|---|---|---|---|---|---|---|
| before fixes | mobile | **70** | 100 | 100 | 100 | 1.4 s | 1.9 s | 2,920 ms | 0 |
| before fixes | desktop | 98 | 100 | 100 | 100 | 0.3 s | 0.5 s | 130 ms | 0 |
| fix 1 (software GL) | mobile | **86** | 100 | 100 | 100 | 1.4 s | 1.8 s | 520 ms | 0 |
| fix 1 (software GL) | desktop | 100 | 100 | 100 | 100 | 0.3 s | 0.5 s | 0 ms | 0 |
| fix 1 + 2 (lazy figures) | mobile | 99 | 100 | 100 | 100 | 1.4 s | 2.2 s | 0 ms | 0 |
| fix 1 + 2 (lazy figures) | desktop | 100 | 100 | 100 | 100 | 0.3 s | 0.6 s | 0 ms | 0 |
| fix 1 + 2, repeated | mobile | 98 | 100 | 100 | 100 | | | | |
| fix 1 + 2, repeated | desktop | 100 | 100 | 100 | 100 | | | | |

What was found and fixed:

1. **The WebGL hero in software.** Before the fix, `hero-gl.mjs` caused 6.6 s of main-thread work on mobile. The
   long tasks were 130 to 420 ms after Lighthouse's 4× slowdown, so TBT was 2.9 s. In software the shader draws at
   only 14 to 20 frames a second (see [Animation cost](#animation-cost)). The fix: when the WebGL renderer is software
   (SwiftShader, llvmpipe, softpipe), the hero shows the still picture with the CSS drift instead. `?gl=software` runs
   the shader anyway. Browsers with a GPU are unchanged.
2. **Figures nobody sees yet.** All five entity figures were planned and drawn at load. That was one long task of
   about 100 ms observed, and 391 ms with the slowdown. Now each figure is built when its place comes within 600 px of
   the screen. The hosts are sized in CSS, so CLS stays 0.

What remains: Lighthouse's render-blocking insight estimates that inlining the four head resources (`theme-boot.js`,
`ui.css`, `theme.css`, `site.css`) would save 590 ms on mobile. They stay as they are. The CSP forbids inline scripts
and styles, and the first three are the product's own files, copied unchanged. The cache-lifetime and compression
audits depend on the server; GitHub Pages sets its own caching and gzip, so this local server tells us nothing about
them.

## Accessibility (axe-core)

The tests inject axe-core 4.10.2 from `node_modules/axe-core` into the whole page after scrolling through it.

| Scan | Before | After |
|---|---|---|
| light, 1440 × 900 | 0 serious or critical | 0 |
| dark, 1440 × 900 | 0 serious or critical | 0 |
| light, 390 × 844 | **1 serious**: `scrollable-region-focusable` on `#install-cmds` (the install commands scroll sideways on a phone and could not be reached by keyboard) | 0 |

The fix: the `<pre>` has `tabindex="0"`, and its focus ring sits inside its rounded border. Lighthouse's own axe
(4.14.1) scored accessibility 100 in every run.

## Animation cost

Measured with Playwright: 5 s of `requestAnimationFrame` intervals, long tasks from a `PerformanceObserver`, and each
figure's `player.stats.intervals` and `scriptMs` (the Player's script time per frame). Chromium ran with
SwiftShader WebGL (no GPU), at 1440 × 900 (DPR 1) and 390 × 844 (DPR 3, mobile). Figures are milliseconds, given as
median / p95 / max.

| What | Viewport | Page rAF interval | Long tasks | Player interval | Player script per frame |
|---|---|---|---|---|---|
| hero, CSS drift (the default without a GPU) | desktop | 16.7 / 33.3 / 33.4 | none | | |
| hero, CSS drift | phone | 16.7 / 16.8 / 16.8 | none | | |
| hero, WebGL shader in software (`?gl=software`) | desktop | 66.6 / 100 / 233 (76 shader frames in 5 s) | none | | |
| hero, WebGL shader in software | phone | 50.0 / 83.3 / 100 (108 frames in 5 s, canvas 585 × 690) | none | | |
| entity Player, hero figure | desktop | | none | 41.7 / 66.7 / 217 | 1.5 / 2.7 / 5.7 |
| entity Player, hero figure | phone | | none | 33.3 / 33.4 / 50.0 | 0.6 / 2.0 / 5.2 |

How to read it:

- The Player's own work is small: under 3 ms of script per frame at p95. Its interval of about 33 ms is its ambient
  30-frames-a-second cap, which applies when nothing is changing.
- Only one Player ran at a time, the one on screen.
- The shader's cost was not measured with a GPU, because this host has none in headless mode. Measure it on a machine
  with a real GPU before claiming anything about it.

## Screenshot review

The pages were captured with Playwright Chromium (SwiftShader) at desktop 1440 × 900, tablet 820 × 1180 and phone
390 × 844, in light and dark. Each capture walked the whole page and took one screenshot per screen plus a full-page
one. No capture had console errors. In every capture the hero was `gl-off`, the drifting still picture, which is
expected with software WebGL.

Looked at by eye: the desktop light hero, the "Meet" figure and the "Intelligence in action" section; the phone dark
hero; the phone light "Begin" section.

- The hero heading, the lead and both buttons are readable over the picture on desktop and phone.
- The "Intelligence in action" figure is built lazily. It appears beside the steps and follows them: "Asking" shows
  the asking composition.
- On the phone, the install commands are cut off at the right edge and scroll sideways. The block is now
  keyboard-focusable (see the axe fix). The Copy button does not cover any command.

The other captures were not reviewed one by one.

## Production, after the first deploy (2026-12-11)

The site was deployed by `pages.yml` (run 48784886943, smoke job included) and checked again on
`https://morohn.github.io/neuroscifi/`.

**Lighthouse 13 on production** (Playwright's Chromium, headless, default throttling):

| Preset | Performance | Accessibility | Best practices | SEO | LCP | TBT | CLS |
|---|---|---|---|---|---|---|---|
| mobile | 100 | 100 | 100 | 100 | 1.2 s | 50 ms | 0 |
| desktop | 100 | 100 | 100 | 100 | 0.4 s | 0 ms | 0 |

The audits left below 0.9 are the cache lifetime that GitHub Pages sets (10 minutes), unminified CSS and JavaScript
(about 21 KiB, kept readable on purpose: the product's own modules are copied unchanged), and the render-blocking head
resources described above.

**An independent design review** of the live site at 1440, 820, 390 and 360 px, light and dark, found two visible
defects and a set of polish items. All were fixed in the follow-up commit:

- **The hyphens and slashes in commands.** A visitor with a programming font such as JetBrains Mono, Fira Code or
  Cascadia Code saw `--core` as one long dash and `//` joined. Code is now set without ligatures.
- **The headline at 360 px.** A non-breaking space held "artificial connectome." on one line, and the hero clipped
  the full stop. It now wraps.
- **The phone hero.** The band now holds the whole brain, centred on it. The shader uses the same framing.
- **Tablets.** At 760 px and up, "Intelligence in action" uses the two-column layout with the sticky figure. Below
  the ring, the stage list and the four tenets share the text column, two by two.
- **Polish.** Headings are balanced. The step headings use the serif at every width. The nine state buttons sit
  together, with Pause on its own line. The status tags line up across "Intelligence that evolves". The tab strip
  fades at the edge on a phone, and a chosen tab is scrolled into it. The links sit in a 2 × 2 grid on a phone, and
  the 404 page carries the emblem.

After the fixes there was no horizontal overflow at any width, no console error, and the site tests (15) and browser
tests (15, with the three axe scans) passed.

**The README on GitHub** was captured in light and dark. Every image loaded, and the picture of each theme was the
right one. Three things were changed:

- The four screenshots now pair the two wide ones and the two tall ones.
- The dimension table says each status in words. `◐` and `◌` were hard to tell apart in GitHub's font.
- The install comments no longer run past the code block.

## The guided page (get/), 2026-12-11

*Replaced the same day by the one-screen guided download (below): this section records the six-stage wizard as it
was measured.*

Measured on a local build of the `onboarding` branch (after 5b0f86bf, with the recommendation policy below), built
with `--require-installer` from the real `scripts/install/install.sh`, served under `/neuroscifi/` from `127.0.0.1`.
The browser tests build with the stand-in `tests/data/site/install.sh`, so their sha256 does not move with the
installer. Same host and Chromium as above.

**The recommendation policy (2026-12-11).** The standard install is recommended only on the NVIDIA DGX Spark. On
another Linux computer with an NVIDIA GPU the installer and the page recommend the core install; Standard stays
selectable there, marked "worth trying", and the page then adds `install.sh --standard` (passed to `nsf setup` as
`--full`; refused together with `--core`). The recommendation itself adds no flag: `--core` only for a Core card the
person picked, and a guess never adds one.

**Tests**

| Command | Result |
|---|---|
| `.venv/bin/python -m pytest -q tests/test_site.py tests/test_install_script.py tests/test_check_cli.py` | 96 passed in 76 s (25 + 58 + 13) |
| `.venv/bin/python -m pytest -q tests/e2e/test_get_e2e.py tests/e2e/test_site_e2e.py` | 43 passed in 103 s (28 + 15, Chromium) |
| the same with `NSF_E2E_FONT_ADJUST=0.56` | 43 passed in 102 s |
| `ruff check .` | clean |
| `shellcheck -s sh scripts/install/install.sh` (`koalaman/shellcheck:stable` in Docker) | clean; `validate_clean.sh` clean |

The deployment's smoke job was run against a local server: it passes, and with one byte added to the served
`install.sh` it fails with "the sha256 shown on …get/ (…) is not the served install.sh's (…)".

[`tests/e2e/test_get_e2e.py`](../../tests/e2e/test_get_e2e.py) walks the journey to Awaken by mouse and by keyboard
only (focus lands on each stage's heading), checks the command for each set of choices and the review path's sha256,
the Mac and Windows paths (no command, even at `#install`), the guess said to be a guess, the state across a reload
and the welcome back, back and forward, Copy (Chromium's clipboard permission), the help disclosures, reduced motion
(no frame drawn by the figure's loop, no running animation), the figure more present stage by stage, no horizontal
overflow at 390 and 1440 px, and no page or console error anywhere. Since the recommendation policy: the flags for
each pick (the recommendation adds none; `--standard` only off the Spark; voice left out only of a standard install),
the Install summary for five machine and pick pairs, the flags read by a real shell (`bash -c 'printf "%s\n" "$@"' _
FLAGS`) for ten folders with spaces, quotes, `$`, backquotes, globs and `~`, folders the page refuses (`/`, `~/`, `~`
past the start), the site address used only when plain, a guess that adds no flag, Start over hidden on a first
visit, a deep link to `#awaken` that marks nothing done, `#questions` kept, a stored Standard clamped to the machine
(and a first-version record not taken as a pick), Initialize and Awaken gated on a Mac, the folder problem announced
once while typing, and the figure measured at most a few times over 30 pointer moves.

**Accessibility.** axe-core 4.10.2 on every one of the six stages, with every disclosure open, in two scans (light,
1440 × 900; dark, 390 × 844): 0 serious or critical. Lighthouse's own axe scored accessibility 100.

**Lighthouse 13** (same command as above, address `…/neuroscifi/get/`):

| Preset | Performance | Accessibility | Best practices | SEO | FCP | LCP | TBT | CLS |
|---|---|---|---|---|---|---|---|---|
| mobile | 100 | 100 | 100 | 100 | 1.5 s | 1.5 s | 10 ms | 0 |
| desktop | 100 | 100 | 100 | 100 | 0.4 s | 0.4 s | 0 ms | 0 |

(The same after the policy change, with the real installer.)

Audits below 0.9: unused CSS (the page loads `site.css` for the shared buttons, emblem and footer, most of it for the
product page), the render-blocking head resources and the cache lifetime, as for the product page.

**Screenshots.** Every stage at 1440 × 900 and 390 × 844, light and dark, was captured and looked at, and the
defects found were fixed: the figure drawn at the renderer's 40 px default, a command broken inside `--core`, a
class shared with the product page (`.states`) that misaligned the Initialize list, list rows that mixed text into a
grid, and "Start over" wrapping on a phone. After the policy change: the Core card's title pushed down by its
stretched grid rows (the card is now a column with its facts line at the foot).

**Not validated for get/:** real Safari, Firefox, real phones; a screen reader; the guess on a real Mac, a Windows
computer or a DGX Spark (the Mac and Linux guesses were simulated, by overriding `navigator.platform`); a command
from the page run end to end on a real machine (the flags were read by a real shell, and the installer's own tests
run each flag against a simulated machine).

## The guided download (get/) and Begin, 2026-12-11 (redesign)

The owner: "a single guided setup process with a download button and not commands". `get/` became one screen: the
figure, one Download button picked from the browser's platform, "Not this computer?", five steps, the terminal way in
one closed `<details>`, the ten questions. Begin on the product page became a heading, two sentences, one Get NeuroSF
button and where it runs. Measured on a local build (stand-in installer for the browser tests, the real one for
`build_site.py`), served under `/neuroscifi/` from `127.0.0.1`, Chromium on this host.

**Tests**

| Command | Result |
|---|---|
| `ruff check .` | clean |
| `shellcheck -s sh scripts/install/install.sh scripts/install/validate_clean.sh` (`koalaman/shellcheck:stable`) | clean |
| `pytest -q tests/test_site.py tests/test_install_script.py tests/test_check_cli.py` | 120 passed in 93 s (28 + 79 + 13) |
| `pytest -q tests/e2e/test_get_e2e.py tests/e2e/test_site_e2e.py` | 39 passed in 63 s (24 + 15, Chromium) |
| the same with `NSF_E2E_FONT_ADJUST=0.56` | 39 passed in 62 s |
| `node tests/js/*.mjs` (each, as `scripts/check.sh` runs them) | all passed |
| `python scripts/site/build_site.py` | 57 files, both zips and their `.sha256` |

`tests/e2e/test_get_e2e.py` was rewritten for the new page: platform detection for Linux, a Mac, Windows and a phone
(and an iPad that says `MacIntel` with touch), the switch by mouse and keyboard, each download's address, `download`
attribute, served size and file name, the Mac lane with "no guarantee" once, the Linux steps, Windows "not yet" with
no download and the steps hidden, the terminal way (closed at first; Copy; every option; the three sha256 against the
served files and `.sha256` files), the ten questions closed, nothing of the wizard or `localStorage` left, reduced
motion, no horizontal overflow at 390 and 1440 px for each computer (and the download on a phone's first screen), and
axe (light 1440 Linux, dark 390 Mac, light 390 Windows, every `<details>` open): 0 serious or critical. The deployment's
smoke script was run against a local server: it passes and fetches both zips and their `.sha256` files.

*After the independent review (same day):* the files in the zips are now `Install-NeuroSF.sh` and
`Install-NeuroSF.command` (no space); step 2 says a terminal window opens and, if none can, a message says what to do;
Begin says "your machine" and, like step 4, that the window shows the first answer and then the console opens; the
download area is `aria-live="polite"`; without script the "Not this computer?" switch is hidden (every download
shows). The installer's own fixes are in `docs/install/VALIDATION.md#the-downloads`. Rerun:

| Command | Result |
|---|---|
| `ruff check scripts tests src` | clean |
| `shellcheck -s sh scripts/install/install.sh` (`koalaman/shellcheck:stable`) | clean |
| `pytest -q tests/test_site.py tests/test_install_script.py tests/test_check_cli.py tests/test_unique_test_names.py` | 135 passed in 118 s (28 + 92 + 13 + 2) |
| the same after the second review (the mark in the arguments; step 2 names the log) | 138 passed in 122 s (28 + 95 + 13 + 2) |
| `pytest -q tests/e2e/test_get_e2e.py tests/e2e/test_site_e2e.py` | 39 passed in 62 s (Chromium) |
| `node tests/js/*.mjs` (each) | all passed |
| `python scripts/site/build_site.py` | 57 files; `unzip -Z`: `-rwxr-xr-x unx stor Install-NeuroSF.sh` |
| relaunch by hand, `debian:12` (dash) and `busybox:stable` | a failing terminal passed over in about 2 s; one that returns 0 and opens 3 s later: one window |

**Screenshots** (`get/` at 1440 × 900 for Linux, a Mac in dark and Windows, and at 390 × 844; Begin at 1440 and 390)
were captured and looked at.

**Not validated:** Lighthouse was not re-run after the redesign; real Safari, Firefox and phones; a screen reader; the
platform guess on a real Mac, Windows computer or DGX Spark (simulated by overriding `navigator.platform`); a real
download opened by a double-click (see [the installer's validation](../install/VALIDATION.md#the-downloads)).

## The downloads counter (get/), 2026-12-12

The Download buttons now point at the installer's GitHub release, and `get/` shows GitHub's download count of it
([README.md](README.md#the-downloads-counter)). Measured on a local build of the `worktree-agent-a21435bb363e3fbb1`
branch (stand-in installer for the browser tests, the real one for `build_site.py`), served under `/neuroscifi/`
from `127.0.0.1`, Chromium on the ARM reference workstation. No release was made and no workflow was run.

**Tests**

| Command | Result |
|---|---|
| `ruff check .` | clean |
| `pytest -q tests/test_site.py tests/test_site_downloads.py tests/test_install_script.py tests/test_check_cli.py tests/test_unique_test_names.py tests/test_ci_shards.py` | 219 passed in 121 s |
| `pytest -q -p nsf_nospeech tests/e2e/test_get_e2e.py tests/e2e/test_site_e2e.py` | 42 passed in 64 s (27 + 15, Chromium) |
| `NSF_E2E_FONT_ADJUST=0.56 pytest -q -p nsf_nospeech tests/e2e/test_get_e2e.py` | 27 passed in 19 s |
| `shellcheck -s bash -e SC2086` on every `run:` block of `pages.yml` (`koalaman/shellcheck:stable`) | clean (SC2086 left out: `$COUNT_ARGS` is unquoted on purpose) |
| `python scripts/site/build_site.py --downloads SAMPLE` / without | 58 / 57 files; the two builds differ only in `get/index.html` and `downloads.json` |
| `python scripts/site/check_links.py` | 19 files, 0 broken links |

[`tests/test_site_downloads.py`](../../tests/test_site_downloads.py) (new, 42 tests): the sum (other releases, a
prefix that is not `installer-`, `.sha256` and other assets, drafts, two pages of `gh api --paginate` output with a
release on both, no release at all, a counted zero, a negative count refused); the tag (the sha256 of the two
`.sha256` files, the same twice, a new one for a changed installer) and the release's name and notes; the release
check (exact files, sizes, digests, a missing or extra asset, a draft, an asset not fully uploaded, no digest);
the buttons' release addresses (and another repository's); the build with and without a count (no line, no
sentence, no `downloads.json` without one); the line's words for 0, 1, 2, 999, 1,000, 1,284 and 1,234,567, its
`<time>` elements; counts the build refuses; when a run deploys (eight cases); and that no workflow or site script
fetches a `releases/download` address, uses `gh release download`, or reads `browser_download_url`.
`tests/e2e/test_get_e2e.py`: every `releases/download` request is answered from the build's own copy (`page.route`),
the click downloads the file with the site copy's sha256 and reaches nothing else; the counter line under the
download on Linux and the Mac (two lines of text, both `datetime`s, tabular figures, no animation, under the meta and
aligned with the button), hidden for Windows; the note in the terminal way.

**The workflow, dry-run here.** The `run:` blocks of the build and smoke jobs were run in order with a stand-in `gh`
(a script that keeps one fake repository's releases in a file) and a local server as the live site: a first push
made the release with `--latest=false` and `--target`, checked it and built "0 downloads"; a second push only looked
it up; scheduled runs skipped the deploy when nothing changed, deployed when two downloads appeared or the commit
differed, and skipped when the count could not be fetched (with a warning); a release whose Mac zip was one byte
longer failed the run (`::error::… 75282 bytes on the release, 75281 in this build`); the smoke script passed
against the local site and read the release through the stand-in API only.

*After the independent review (same day):* the release moved to its own job, the only one with `contents: write`,
run only on `main` (another branch: a `not-main` job fails with a message, nothing is made); the build job is
`contents: read` and needs the release job's checked tag (`--release-tag`); every action is pinned by commit SHA. A
scheduled run warns instead of failing on any lookup, creation, read-back or count failure, or a live site that does
not answer, skips the link check, and decides on the live `downloads.json`'s tag, inputs digest and count (no longer the
commit), deploying also when the live count is more than 20 hours old (23 at first; lowered at the second review); the note says a "Counted" date more than a day
old means counting has stopped. The `reason=` output is one quoted line; the Download links carry `rel="nofollow"`;
`page-tag` reads the buttons with an HTML parser; the release job warns about a leftover draft named like the tag;
the no-release-fetch search covers every workflow, every script under `scripts/` and every browser test. Rerun:

| Command | Result |
|---|---|
| `ruff check .` | clean |
| `pytest -q tests/test_site.py tests/test_site_downloads.py tests/test_unique_test_names.py` | 83 passed (28 + 53 + 2) |
| `pytest -q -p nsf_nospeech tests/e2e/test_get_e2e.py tests/e2e/test_site_e2e.py` | 42 passed in 64 s (27 + 15, Chromium) |
| `shellcheck -s bash -e SC2086` on every `run:` block of `pages.yml` (seven) | clean |

The dry run was repeated against the new jobs, with a harness that evaluates each job's and step's `if:` as GitHub
would: a first push with a leftover draft named like the tag (warned about, then the release made with
`--latest=false`, deployed); a second push (looked up, deployed); scheduled runs with nothing changed and with a main
commit outside the site's inputs (no deploy, no link check), with two new downloads, with a changed `site/` file whose
push deployment had failed, and with a live count 25 hours old (each deployed); a rate limit (HTTP 403) on the release
lookup and on the release list in a scheduled run (a warning, nothing built or deployed, exit 0) and on the lookup in
a push (an error, exit 1); a live site that does not answer (a warning, no deploy); a release one byte longer (an error
and exit 1 on a push and on a scheduled run alike, after the second review); a run by hand on another branch (the `not-main` job's
error, nothing else). The smoke script passed against the deployed local site.

*After the second review (same day):* a release whose files are not this build's is an error on every run, scheduled
ones included (API failures stay warnings on a schedule); the release job gives `setup-python` no token
(`token: ""`); the build job has `pages: read` (configure-pages v5.0.0 without `enablement` only calls
`GET /repos/OWNER/NAME/pages`: `src/api-client.js` at the pinned SHA); a count is redeployed after 20 hours. Rerun:
`ruff check .` clean; `pytest -q tests/test_site.py tests/test_site_downloads.py` 81 passed (28 + 53); shellcheck on the seven `run:` blocks clean; the dry run's
scheduled mismatch case: two `::error::` lines and exit 1 (a push: the same), while a rate limit on a scheduled lookup stays a warning with exit 0.

**Screenshots** (`get/` with a count of 1,284 at 1440 × 900 for Linux and a Mac in dark, at 390 × 844 for the same,
and the same four without a count, and the terminal way's verification block) were captured and looked at. The line
sits under the download's file name and size (under the beta note on a Mac), one size smaller in muted ink, the
number in the ink colour; the time beneath it one size smaller again.

**The product page.** The count is not repeated near Begin's "Get NeuroSF" button. Begin is one heading, two sentences
and one button; a bare number there would read as a sales figure without the words that keep it honest (downloads,
not people; automated downloads included), which live on `get/`, beside the files it counts.

**Not validated:** the workflow on GitHub (it has not run: the pinned actions' behaviour at those SHAs, the first release, `gh release create` with
`--latest=false` when the repository has no other release, the API's `digest` field on real assets, the schedule and
how late GitHub starts it, the Pages environment accepting a scheduled deployment); real Safari, Firefox and phones;
a screen reader reading the two-line counter.

## The walkthrough, 2026-12-13 (v1, lane j2)

Built and served under `/neuroscifi/` from a local folder, Chromium (Playwright), this host.

**Tests.** `tests/test_site_replays.py` (15): the hero's three pictures and `hero-gl.mjs` pinned by sha256, with a
control; the recordings equal what `tests/site_replays.py` records now; what the page says happened is what they
record; the build serves them under their digest and a changed recording is a new address (control); the build is
byte-reproducible with them; nothing of the walkthrough is loaded by the page itself; the text without script is
written from the recordings; the walkthrough's sentences speak of learning only with a negation (with a control);
`get/#try`. `tests/e2e/test_site_e2e.py` gains 12: nothing loaded at first paint, no movement when it loads (1440,
820, 390), the page without script, the replay by keyboard, Previous state by keyboard with the focus kept, reduced
motion (no signal, no autoplay, a stepper), the signal in software WebGL, the plain link without WebGL, axe on the
walkthrough's states in both themes. `NAV` gains `work` for the new "At work" link of the header.

**First paint** (requests until the network is idle, no scrolling): 20 requests before and after, the same files;
bytes at 1440 px 403,092 before, 428,255 after (+25,163: `index.html` 20,155 to 36,723, `site.css` 18,290 to 23,425,
`site.mjs` 10,802 to 14,262). On reaching the walkthrough: 12 more requests, 266,188 bytes (`walk.mjs` 9,382, eight
product modules, three recordings of 22.8 kB, 10.3 kB and 6.2 kB). The whole build without the installer files:
1,639,168 to 1,993,436 bytes.

**The hero.** At 390, 820 and 1440 px in both themes, with reduced motion, the picture's region below the header is
pixel-identical before and after; at 390 px the hero is 52 px taller (the third button wraps to a second row).

**Screenshots** (looked at): `docs/release/evidence/site/walkthrough-{1440,820,390}-{light,dark}.webp`, the hero to the
end of `#change`, with the replay at "Writing the report" and the correction accepted.

**Recorded again, 2026-12-14 (lane s1)**, after the journey repairs (k4) on `939dc752`: `python tests/site_replays.py
--write` changed only `journey-a.json`. In the state where the updates arrive, the earlier conclusion is now named
(it was "not established"); after the correction is accepted, triage classes 1 change, 2 confirmations and 3 copies
(before: 0, 2 and 4), the one change being the update about a 2026 deadline, an older period before the acceptance
(the page's folded limits say so). `permission.json` did not change. The page's live figures follow the one live run
of the candidate (2026-12-13). Site e2e and `get/` e2e: 55 passed, and 55 with `NSF_E2E_FONT_ADJUST=0.56`. The six
screenshots were taken again in the same states (the replay at "Writing the report", the correction accepted), with
reduced motion, from a fresh build served under `/neuroscifi/`; their heights are unchanged (3486, 3552, 4088 px).

**Recorded again, 2026-12-14 (lane f3)**, after lanes f2 and f3 on `v1-f3`: `python tests/site_replays.py --write`
changed only `journey-a.json` (What changed? now says "Nothing has been sent." from its records and carries its
`drafts`, `sent` and `rests_on` fields; the earlier answer is counted once and the 2026 deadline stays an older
period, as lane f2 left them). The action part's folded limits now say that a phone cannot start an action but a
request spoken to the console's own microphone can, within the places allowed, and that the live figures were
measured on `a7f98150` and not re-measured after the later repairs. Site e2e and `get/` e2e: 55 passed, and 55 with
`NSF_E2E_FONT_ADJUST=0.56` (both with the test-side plugin that keeps the browser off this host's speech port). The
six screenshots were taken again in the same states; each is 26 px taller (3512, 3578, 4114 px), the one more line of
What changed?'s sentence.

## The walkthrough told by itself, 2026-12-14 (lane s2)

The owner asked that Follow one decision, Change one fact and Discover the rest be redesigned and more automated,
without the buttons. Built and served under `/neuroscifi/` from a local folder, Chromium (Playwright), this host.

**What changed.** No step buttons: each part plays by itself once its stage reaches the middle half of the screen,
waits out of view, holds while a mouse moves over its content or the focus is in it, and has one quiet control (Pause,
Play, then Replay at the end; `#rest`: Pause the screens). `#work`: the Presence figure large, the recorded question in
an ask box, the six recorded stages as one rail, ending on "Yours to decide". `#change`: the two journeys one after the
other, three moments each (before, the change arriving, after), drawn by `build_site.py` from the recordings
(`journeys_html()`) and stacked in one place so the card never changes height; a two-part tab indicator; the product's
answer forms, the classed updates and the written-out text in the details. `#rest`: each item a short claim beside its
real screens or recorded states in one 16:10 frame, sides alternating; four screenshots more are served
(`console-continuation`, `console-approval-question`, `omnimind-table`, `omnimind-kept`), all lazy.

**Tests.** `tests/test_site_replays.py` gains 5 (no step buttons and one pending control a part; the label first in
each stage; the change stage built from the recordings, with what changed struck and replaced and what remained
quiet; whole-word striking, with a control; the rest frames are real screens or recorded states, lazy, with their
tags). `tests/e2e/test_site_e2e.py`'s walkthrough tests were rewritten for the new behaviour (autoplay in view and the
end resting, pause by the control, by focus and out of view, both journeys told by themselves, the journeys as tabs by
keyboard, reduced motion showing the ends still, the page without script, the rest screens stepping and pausing, no
horizontal scroll at 320 px and at 200 % text, axe on the ends and in motion). Site e2e and `get/` e2e: 61 passed, and
61 with `NSF_E2E_FONT_ADJUST=0.60`; `test_site*.py` and `test_unique_test_names.py`: 114 passed; `tests/js`: 27 of 27.

**Size.** Sources: `index.html` 34,721 to 39,299 bytes, `site.css` 23,425 to 36,588, `site.mjs` 14,262 to 14,307,
`walk.mjs` (loaded on request) 9,382 to 14,965. The first paint makes the same requests (the test above). Lighthouse
was not run again.

**Screenshots** (looked at): `docs/release/evidence/site/walkthrough-{1440,820,390}-{light,dark}.webp` taken again,
with reduced motion, the hero to the end of `#change`: the replay at its end, the correction accepted, and the
written-out text under the stage (3953, 4515, 4785 px).

## Not validated

- **Real Safari** (macOS and iOS): not run. Playwright's WebKit runs on this host only in its container, and the site
  tests were run in Chromium only.
- **Real phones and tablets**: only emulated viewports, touch and DPR.
- **The WebGL shader on a real GPU**: its frame rate and its cost on battery-powered devices.
- **Screen readers** (VoiceOver, TalkBack, NVDA, Orca): not tried. axe-core and Lighthouse check the markup, not
  how the page is spoken.
- **PageSpeed Insights**: not run; its field data needs real visitors.
- **Firefox**: not run.
- **The walkthrough** on real devices, in WebKit and Firefox, and with a screen reader; the signal on a real GPU.

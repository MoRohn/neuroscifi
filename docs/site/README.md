# The product website

NeuroSciFi's public page at <https://morohn.github.io/neuroscifi/>: one static page that introduces your Neuro agent,
the guided setup page at [`get/`](https://morohn.github.io/neuroscifi/get/), the downloads it hands out (two zips
made from the installer) and the installer itself (`install.sh`), and a 404 page. It is served by GitHub Pages from this repository. Its measured results are in
[VALIDATION.md](VALIDATION.md).

The opening artwork and shader are pinned by the replay tests. The headline introduces how Neuro adapts,
and the subtitle describes local processing, saved details, sources and user control. On phones the two
actions sit below the text. GitHub stays in the header. [See the built page at 390 px](../ui/experience/hero390.png).

The release walkthrough ends with a local practice decision. Both outcomes are reversible with **Try again**.
The choice makes no request and writes no knowledge. The example report is a separate console capture.
The permission replay uses the committed sandbox recording. Recreate it only on a host that can run the
sandbox. The installer and the published page must still pass the qualification check below.

## Where the source is

| Path | What it is |
|---|---|
| [`site/index.html`](../../site/index.html) | the page: hero, then the walkthrough's `#work` and `#change`, the sections `#meet`, `#beyond`, `#action`, `#evolves`, `#experience`, `#begin` ("Download, open, say hello.": one Get NeuroSF button to `get/`, where it runs, no command), with the walkthrough's `#rest` before `#experience`. `#away` (Rest, off until turned on, beside its card) and `#further` (six more features, in words) stand between `#evolves` and `#rest` |
| [`site/site.css`](../../site/site.css) | GitHub light and dark palettes, layout and controls over the product design files |
| [`site/site.mjs`](../../site/site.mjs) | the choreography: the entity figures, the hero tour, the tabs and themed screenshots |
| [`site/appearance.mjs`](../../site/appearance.mjs) | Light, Dark and Follow system in each header. The default follows the device. The app theme adapter keeps the footer, other tabs and future visits in sync using `nsf.theme` on the Pages origin. |
| [`site/hero-gl.mjs`](../../site/hero-gl.mjs) | the hero's brain picture, kept moving by a small WebGL shader (pinned byte for byte with the three pictures by `tests/test_site_replays.py`) |
| [`site/walk.mjs`](../../site/walk.mjs) | the walkthrough, told by itself while in view: the recorded replays, drawn by the product's Presence and answer forms, and the screens of Discover the rest; loaded only on request |
| [`tests/site_replays.py`](../../tests/site_replays.py), [`docs/release/evidence/site/replays/`](../release/evidence/site/replays) | the recorder of the two journeys and its recordings |
| [`site/get/index.html`](../../site/get/index.html) | the guided setup page: one download, five steps (`#steps`), an example on your machine (`#try`), the terminal way folded away (`#adv`), and the questions (`#questions`) |
| [`site/get/get.mjs`](../../site/get/get.mjs), [`get.css`](../../site/get/get.css), [`get-boot.js`](../../site/get/get-boot.js) | the switch, Copy and the figure; the layout; the download picked before first paint |
| [`scripts/install/install.sh`](../../scripts/install/install.sh) | the installer, served at the site root as `install.sh` with `install.sh.sha256`, and the source of the two downloads |
| [`site/404.html`](../../site/404.html), [`robots.txt`](../../site/robots.txt), [`sitemap.xml`](../../site/sitemap.xml) | the rest of what Pages serves |
| [`site/img/`](../../site/img) | the hero picture, in three widths, and the Rest card in light and dark (byte copies of `docs/guide/assets/rest-card-*.webp`) |
| [`scripts/site/build_site.py`](../../scripts/site/build_site.py) | the build |
| [`scripts/site/releases.py`](../../scripts/site/releases.py) | the installer's GitHub release (its files, checked through the API) and the downloads count |
| [`scripts/site/check_links.py`](../../scripts/site/check_links.py) | the relative-link checker for the README and the guide |
| [`.github/workflows/pages.yml`](../../.github/workflows/pages.yml) | the deployment |

## The figure that takes shape from a conversation (`#talked`)

In `#meet`, under the tour: the product's living body beside eight lines of a made-up conversation, written in the page. `site.mjs`
hands each line to `Living.hear`, the call the product's bubble makes, so the product's own word rules read it and its own words
name the shape under the figure. No model is asked and nothing is sent. Pause holds the line shown; with reduced motion it starts
paused on the first line, and the figure goes on moving. Design, results and limits: [SEMANTIC_FORM.md](../presence/SEMANTIC_FORM.md).

## The guided page (`get/`)

One screen, no stages (the owner, 2026-12-11: "a single guided setup process with a download button and not
commands"). The six-stage wizard it replaced, with its two choices and personalised command, is gone; the installer
itself recommends the install and asks for it.

- **The download.** `get-boot.js` picks it before first paint from what the browser says (`userAgentData.platform`,
  else `navigator.platform`): a Mac gets **Download for Mac (beta)** with "Beta for Mac Studio" under it, Windows
  gets "Windows: not yet" and nothing to download, anything else **Download for Linux**; a phone or tablet gets the
  Linux download and a note to download on the computer instead. Each button names its file and size. "Not this
  computer?" (three radios) chooses another; nothing is kept between visits. Without script both downloads and both
  ways of opening them show. The buttons download from the installer's GitHub release, which counts them; under the
  download one quiet line says how often (below, [The downloads counter](#the-downloads-counter)).
- **After the download**, the button brings the selected computer’s instructions into view. The same steps are
  available through **Already downloaded? See install steps**. Match the ZIP to the extracted file, open it, review
  both approval prompts, confirm the console is running and optionally pair another device. Expand the relevant help
  if the file opens as text, macOS cannot verify it or the console does not appear. The installer window reports
  progress. The page cannot tell whether the download finished.
- **The terminal way**, one closed `<details>` ("Prefer a terminal, or setting up over SSH?"): the curl command with
  Copy, the options `--check`, `--core`, `--standard`, `--without NAME`, `--dir DIR`, `--yes`, the exit codes, the
  review path, the sha256 of `install.sh` and of both zips, and `nsf check`, `nsf start`, `nsf add-phone`.
- **Common questions** has eleven answers, collapsed until opened.
- **The figure** is the product's own planner, motion engine, living body, renderer and gestures (`behavior.mjs`), present, as an
  illustration: it nods when another computer is chosen and lifts when a download is clicked. The page never talks
  to the machine and shows no progress: the installer's window does. It moves under reduced motion too, as in the
  product (ADR-148).

## The downloads counter

GitHub Pages counts nothing, so the Download buttons do not point at the site's copies of the zips: they point at the
same files on the repository's GitHub release for this installer,
`https://github.com/MoRohn/neuroscifi/releases/download/<tag>/NeuroSF-Installer-{Linux,Mac}.zip`, and GitHub counts
each download of a release file (`download_count`). Under the download, `get/` then says, for example:

> **1,284** downloads of the installer since 12 Dec 2026<br>
> Counted 12 Dec 2026, 14:07 UTC

**What it counts.** The sum of `download_count` over the assets named `NeuroSF-Installer-*.zip` of every published
release whose tag starts with `installer-`: both zips, every installer version. "Since" is the date the first of those
releases was published. It counts downloads, not people or installs: a person who downloads twice counts twice, and
bots and other automated downloads count too. Not counted: the `.sha256` files, the copies of the zips beside
`install.sh` on this site (kept for the terminal way and for checking), the `curl … | sh` command, and every download
from this site before the first release. **Counting started with the first installer release; earlier downloads from
Pages were never counted and are not in the number.** The terminal way's verification block says this in two
sentences; the main line does not.

**One release per installer, kept forever.** Replacing a release file resets its count, so a release is never
replaced or edited: a changed installer gets a new release, and the total adds them all up. The tag is
`installer-` followed by the first 12 hex digits of the sha256 of the two `.sha256` files, Linux then Mac
(`build_site.release_tag`), which anyone can check:

```sh
cat NeuroSF-Installer-Linux.zip.sha256 NeuroSF-Installer-Mac.zip.sha256 | sha256sum | cut -c1-12
```

It is made from the zips' bytes rather than from `install.sh` alone, so a change to how the zips are made (not only
to the installer) also gets its own release instead of a mismatch. The release is named "Installer of NeuroSciFi
`<version>` (`<12 hex>`)" once a build is qualified, "Installer, development build (`<12 hex>`)" before that, carries
the two zips and their `.sha256` files, the served `install.sh` and `SHA256SUMS` over the zips and `install.sh`
(`sha256sum -c SHA256SUMS`), and is never marked the repository's latest release (`--latest=false`), so a product
release keeps that place.

**The qualified build.** [`release/QUALIFIED.json`](../../release/QUALIFIED.json) names the one commit the installer
installs and the sha256 of its archive; it is written once, at the release decision, by
[`scripts/release/qualify.py`](../../scripts/release/qualify.py) `<commit>` (`--check` makes the archive again and
compares). Until then it holds nulls. `build_site.py` stamps it into the `install.sh` it serves (and so into the zips):
`RELEASE_VERSION`, `APP_COMMIT`, `APP_ARCHIVE_SHA256`, empty before a build is qualified, when the installer says
"development build" and gets `main` as it is. It also stamps `INSTALLER_VERSION`, the first 12 hex digits of the sha256
of `install.sh` as committed (no hand-edited date). With a commit named, the installer fetches that commit by its id and
checks `git rev-parse HEAD`; without git it downloads the archive of the release `source-<commit>` and checks the
sha256 of the tar it decompresses to before unpacking it. The archive is `git archive --format=tar.gz
--prefix=neuroscifi-<commit>/ <commit>`; its sha256 is taken of the uncompressed tar, which is the same bytes on every
git, while git 2.38 changed the gzip around it (GitHub's archive checksums changed in January 2023 for that reason).
The source release has its own tag because the installer cannot name its own release (that tag is made from its
bytes); it is not counted. `--ref` still picks another branch, tag or commit, and the installer then says "not the
qualified build".

**How it gets onto the page.** [`pages.yml`](../../.github/workflows/pages.yml) has five jobs (below, "How it
deploys"); after the ci gate, the release and the count are made in the next two, with the workflow's `GITHUB_TOKEN`:

1. **release** (only on `main`, only for the commit the ci gate passed; the only job with `contents: write`, the token
   given to its two release steps and not to `setup-python`, the checkout keeping no credentials): `releases.py
   files` writes the release's six files, the same bytes the build serves, and prints the tag. If no release has that
   tag (`gh api …/releases/tags/<tag>` answers 404), it first warns about any draft release of that name (see "A
   creation that stops halfway"), then `gh release create` makes it (a draft until the six files are uploaded, then
   published). Then, or if it existed, `releases.py verify` checks through the API that its assets are exactly those
   six files, uploaded, with the same sizes and, where GitHub gives one, the same sha256 `digest`. Nothing is
   downloaded. The checked tag is the job's output. When `release/QUALIFIED.json` names a commit, a second step fetches
   that commit, makes its archive (`releases.py source`, which runs `qualify.py`'s check first) and makes or checks the
   release `source-<commit>` (`releases.py verify-source`: the archive and `SHA256SUMS`, and notes naming the commit
   and the archive's sha256; compressed bytes that differ from an earlier upload are a warning, since the installer
   checks the tar).
2. **build** (`contents: read`, `pages: read` for `actions/configure-pages`, which without `enablement`
   only reads the Pages site): `gh api --paginate "repos/OWNER/NAME/releases?per_page=100"` lists every release and
   `releases.py count` sums the counts into a small JSON file (total, Linux, Mac, how many releases, since, counted
   at). If either fails, or no installer release exists, the site is built without it.
   `build_site.py --downloads FILE --repo OWNER/NAME --release-tag TAG` writes the line into `get/` at build time (no
   script reads or fetches anything) and the same numbers, with the tag and the inputs digest (below), to
   `downloads.json` at the site root; the build fails if its own tag is not the one the release job checked. Without
   `--downloads` there is no line, no sentence about the count and no `downloads.json`: never a placeholder, a zero
   nobody counted, or an old number presented as current. A release with no downloads yet is a counted zero and shows
   as "0 downloads".

A run by hand on another branch makes no release and deploys nothing: a `not-main` job says so and fails, and the
other jobs are skipped.

**The lag, and when a scheduled run deploys.** A schedule (`7,22,37,52 * * * *`) runs the workflow about every 15
minutes, so the number is usually 10 to 15 minutes behind, and later when GitHub starts scheduled runs late, which it
does under load. A push or a run by hand always builds and deploys. A scheduled run builds (without the link check)
and then compares its `downloads.json` with the live one (`releases.py decide`). It deploys when the live site shows
no count, or another release tag, or other site inputs, or another count, or a count more than 20 hours old;
otherwise it stops. The site inputs are one sha256 (`build_site.inputs_digest`) over every file the site is made
from (each output path with the sha256 of its source bytes: `site/`, the entity modules and design files, the brand
files, the screenshots, `install.sh` and the zips made from it), `build_site.py` itself, the address, the repository
and the tag; the count is not in it. So a commit to `main` that changes nothing the site is made from never causes a
deployment, while a push whose own deployment failed is repaired by the next scheduled run, because the live site
still carries the old inputs. The 20-hour rule keeps "Counted" honest: while counting works, the live time stays
under about 20 hours 15 minutes, with hours to spare for scheduled runs GitHub starts late, so a "Counted" date older
than a day means counting has stopped, and the note in the terminal way says so.

**A scheduled run never goes red for GitHub's API.** If it cannot look up, make or read back the release (a rate
limit, an outage), cannot count, or the live `downloads.json` does not answer (anything but 200 or 404), it writes a
warning and does not deploy; the live page keeps its line and its own "Counted" time. On a push or a run by hand the
same failures stop the run with an error. A release whose files are not this build's (`verify` finds a missing,
extra, resized or different file) is an error on every run, scheduled ones included: that is never GitHub's weather,
it means the release or the build changed and someone must look. GitHub
turns a public repository's schedules off after 60 days without activity in the repository; the "Counted" time then
stops moving until the workflow is turned on again.

**A creation that stops halfway.** `gh release create` makes a draft, uploads the six files, then publishes it. If
it stops in between (a network failure, a cancelled job), a draft named like the tag is left behind. A draft has no
tag yet, so the next run's lookup does not see it and makes the release again; the draft is never counted (drafts are
skipped), but it stays in the repository's releases until someone deletes it. The release job warns about it
(`releases.py drafts`) each time it is about to make a release; delete the draft on GitHub.

**Our own traffic is not counted.** Nothing in CI downloads a release file: the deployment's smoke check reads the
release's metadata through the API (`releases.py page-tag`, then `verify`) and downloads only the site's own copies;
`mac-install.yml` unzips the zip it builds itself; the browser tests answer every `releases/download` request from the
build's copy (`page.route`). `tests/test_site_downloads.py` fails if any workflow, any script under `scripts/` or any
browser test under `tests/e2e/` fetches a `releases/download` address, uses `gh release download` or reads a
`browser_download_url`. The Download links carry `rel="nofollow"`, so search engines' crawlers are asked not to follow
them.

**Privacy.** The page itself still contacts nothing (CSP `connect-src 'self'`); the number is part of the HTML. A
click on Download is a request to GitHub, as any download from a GitHub release is.

## The walkthrough (v1, lane j2)

Built outward from the hero, which is not edited. Five parts: the hero's lead says only what the register backs and
offers **See Neuro at work**; `#work` replays one recorded research run (the `run_to_finish` readings of
`tests/presence/fixtures/sequences.json`) through the product's own `new Presence(stage, {channel: null})`, the entity
large above the recorded question drawn as the ask box holds it, beside one rail of the run's stages (the current one
marked, the finished ones receding), ending on "Yours to decide"; `#change` tells two journeys recorded by
`tests/site_replays.py` (a correction among ten dated updates; a permission withdrawn while an action runs), one after
the other, each as before, the change arriving and after, with what changed marked (the old value struck, the new one
beside it) and what remained left in place and quiet; the stage is built from the recordings by `build_site.py`
(`journeys_html()`), a two-part tab indicator moves between the journeys, and the product's revision and outcome forms
(`answer-frame.mjs`), the classed updates and the written-out text are in the details; `#rest` shows research, memory,
permitted action, checked outputs and learning ("Experimental, off by default"), each a short claim beside its
real screenshots or recorded states in one frame of one size, stepping by themselves while in view, each with
"How it works" folded away; `get/#try` says how to run `nsf check`'s offline example, then your
own work.

No part has step buttons (lane s2, the owner's request of 2026-12-14). Each plays by itself once in view
(IntersectionObserver), waits out of view, holds while a mouse moves over its content or the focus is in it, and has
one quiet control: Pause, Play, then Replay at the end (`Pause the screens` for `#rest`). It rests on its end, never
snapping back, and says the end once in a polite live region; the Presence figure's own live regions are silenced, as
it shows a recording. With reduced motion nothing advances by itself: `#work` shows its last reading, `#change` the
correction's end (the tab shows the permission's) with the written-out text in view, and `#rest` every screen one under
another. Without script: the rail as text, the still of Pocket, the written-out journeys and every screen.

Every replay is labelled "Recorded example" on the page, its "How it works" says the model was scripted, and the
recording itself says "Recorded replay (simulated: stand-in model)". The journeys ran on a throwaway individual
with the nervous tests' scripted gateway and a fixed clock, no model server. `build_site.py` serves the recordings as
`app/replays/<name>.<first 12 hex of sha256>.json` and writes the same content out as text in the page
(`{{REPLAY_TEXT_*}}`), which is what a visitor without script reads. Nothing of the walkthrough loads at first paint:
`site.mjs` imports `walk.mjs` when the button is chosen or `#work`, `#change` or `#rest` come into view, and the still of
Pocket in `#work` is in `<noscript>`. The signal of See Neuro at work is four of the shader's own bursts, set from
`site.mjs` through `heroGl.state.bursts` along a strand of bright points; never under reduced motion, nor on the still
picture, where a note in the section's details says what it would show. The stages' and the figure's room is kept
before the script arrives, and the hero figure's state buttons are made at load, so nothing moves under a reader
scrolling past.

Record again after a change to the product's forms or loops: `python tests/site_replays.py --write`, then review the
diff of `docs/release/evidence/site/replays/`.

## How it reuses the product

The site does not keep its own copy of the entity or of the design system. `build_site.py` copies them from the
product at build time, unchanged:

- the Presence entity: `planner.mjs`, `motion.mjs`, `renderer.mjs`, `contracts.mjs`, `theme.mjs`, the walkthrough's
  `presence.mjs` and `answer-frame.mjs`, and every module they import, from `src/neuroscifi/presence/web/` into `app/`;
- the design files `ui.css`, `theme.css` and `theme-boot.js` into `app/`;
- the brain emblem, favicons and social card from `docs/assets/brand/` into `brand/`;
- the README's screenshots from `docs/assets/screenshots/` into `img/`;
- the installer `scripts/install/install.sh` to the site root as `install.sh`, with `install.sh.sha256`, and as the
  two downloads: `NeuroSF-Installer-Linux.zip` holding `Install-NeuroSF.sh` and `NeuroSF-Installer-Mac.zip` holding
  `Install-NeuroSF.command`, each the stamped installer (above, "The qualified build") with its one line
  `FROM_DOWNLOAD=0` set to 1, with a `.sha256` beside it. The zips are byte-reproducible: stored, dated by the day the
  build was qualified (1980-01-01 before that), mode 0755 recorded for Unix
  (`create_system` 3) so Archive Utility and GNOME's extractor keep the file runnable. `get/` gets the sha256 of each
  file (`{{INSTALL_SHA256}}`, `{{LINUX_ZIP_SHA256}}`, `{{MAC_ZIP_SHA256}}`) and the zips' sizes (`{{LINUX_ZIP_SIZE}}`,
  `{{MAC_ZIP_SIZE}}`). Without the script, or without its marker line, the build fails. The Download buttons get the
  release's address (`{{RELEASE_DOWNLOAD}}`, `{{RELEASE_PAGE}}`), and the counter its line and sentence
  (`{{DOWNLOADS_LINE}}`, `{{DOWNLOADS_NOTE}}`, empty without a count).

So a change to the entity or to the design system reaches the site on the next deployment. `tests/test_site.py`
fails if a copied module differs from its source by one byte.

The build replaces `{{BASE_URL}}` with the site's address. Only the canonical link, the social cards, the sitemap,
`robots.txt` and the 404 page use it. Everything else in `index.html` is relative, so the page works under the
`/neuroscifi/` path and from any local folder. The 404 page uses absolute addresses because Pages serves it at
whatever address was asked for.

## Build and preview locally

```sh
python scripts/site/build_site.py --out /tmp/site/neuroscifi --base-url http://127.0.0.1:8000/neuroscifi/
python -m http.server 8000 --bind 127.0.0.1 --directory /tmp/site
# open http://127.0.0.1:8000/neuroscifi/
```

Add `--downloads FILE` to see the counter, with a file shaped like the one `releases.py count` writes:
`{"total": 1284, "linux": 900, "mac": 384, "releases": 2, "since": "2026-12-12T09:14:02Z", "counted_at":
"2026-12-12T14:07:31Z"}`. Serve the build's parent folder, so the page is under `/neuroscifi/` as on Pages. Then run
the checks:

```sh
python scripts/site/check_links.py               # README.md, docs/README.md, docs/guide/*.md
.venv/bin/python -m pytest -q tests/test_site.py               # the build, no browser
.venv/bin/python -m pytest -q tests/test_site_downloads.py     # the release, the count, the counter line
.venv/bin/python -m pytest -q tests/e2e/test_site_e2e.py       # the page in Chromium
.venv/bin/python -m pytest -q tests/e2e/test_get_e2e.py        # the guided page in Chromium
```

## How it deploys

[`pages.yml`](../../.github/workflows/pages.yml) runs when the `ci` workflow completes for a push to `main`
(`workflow_run`), so every push to `main` that passes ci builds and deploys the site. It can also be started by hand
(`workflow_dispatch`), and it runs on a schedule for the downloads count (above). Every action is pinned by its full
commit SHA, with its version in a comment. The workflow's token is read-only except in the release job. Its jobs:

0. **ci** (the gate): the commit to publish is the one ci ran on, or `main`'s for a scheduled run or a run by hand.
   `gh run list --workflow ci.yml --commit <sha> --event push --branch main --status success` must list a run for it,
   and for the qualified commit when `release/QUALIFIED.json` names one; otherwise nothing is released or deployed (a
   scheduled run warns, any other run fails). A commit that is no longer `main`'s is left to its own run. Every later
   job checks out the commit the gate passed. **Unverified until a push**: the gate is read and asserted by
   `tests/test_site_release.py`, not run ([VALIDATION](../install/VALIDATION.md#the-qualified-build-and-the-ci-gate)).
1. **release** (on `main` only): makes or checks the installer's release and, when a build is qualified, its source
   release (above). On another branch, **not-main** runs instead and fails with a message; nothing is made or
   deployed.
2. **build**: counts the downloads, builds into `_site` with the address Pages reports and the release job's tag,
   checks the links (not on a scheduled run), decides whether to deploy (a scheduled run only when something
   changed, above), and uploads the Pages artifact.
3. **deploy**: publishes the artifact to the `github-pages` environment (skipped when the build decided not to).
4. **smoke**: in each try, for up to about two minutes (the CDN may serve a new page before the new installer), it
   fetches the page, `get/`, `install.sh` and both zips with their `.sha256` files, and checks for HTTP 200, the hero's
   heading ("One developing artificial"), "Get NeuroSF", an installer that starts with `#!/bin/sh`, that the sha256
   `get/` shows for each file is the `sha256sum` of the file served, and that each zip passes `sha256sum -c` against
   its `.sha256`. Then it checks that `app/planner.mjs` answers 200, and that both Download buttons point at one
   release whose files, by the API's sizes and digests, are the ones the site serves (never downloading them).

One deployment runs at a time, and a running one is never cancelled (a waiting one can be replaced by a newer run,
which builds the newest commit). The repository's Pages source must be set to
"GitHub Actions".

## Fallbacks

- **Reduced motion** (`prefers-reduced-motion: reduce`): the WebGL hero does not start (the hero gets the class
  `gl-still`) and the picture stays still. The entity figures still move, as in the product (owner decision
  2026-12-15, ADR-148). The tour starts paused, the cycle ring does not run, and the sections appear without the reveal.
- **No WebGL, or WebGL drawn in software** (no GPU: SwiftShader, llvmpipe): the hero gets `gl-off` and shows the still
  picture with a slow CSS drift. A software renderer would spend tens of milliseconds of the processor on every frame
  (measured in [VALIDATION.md](VALIDATION.md)). Add `?gl=software` to the address to run the shader anyway; the
  browser tests do this.
- **Off screen or in a hidden tab**: the shader and every figure's frame loop pause. A figure is built only when its
  place comes within 600 px of the screen.
- **No JavaScript**: all text, the still picture and the first screenshot show. The entity figures and the tabs need
  script.

## The honesty rule

The page must not claim more than the product does:

- **The entity's states are illustrations.** The figures are drawn live by the product's own planner, motion engine and
  renderer, but the page chooses the states. In NeuroSciFi the figure moves only for what your Neuro agent is
  actually doing. The page says this under the figure and in the footer.
- **The brain picture is an illustration.** It is not a map of any real network, and nothing in the shader reads or
  stands for system state.
- **Screenshots are of the real console and Pocket**, taken on test instances.
- **The downloads count is GitHub's**, summed as [above](#the-downloads-counter): downloads, never "users" or
  "installs", and never shown when it was not counted.
- **Measured claims** (the nervous system's success rate, what is experimental or off) must match the status documents
  they link to. If a figure in the product's documents changes, change the page with it.

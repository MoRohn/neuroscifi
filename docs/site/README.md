# The product website

NeuroSciFi's public page at <https://morohn.github.io/neuroscifi/>: one static page that introduces your Neuro agent,
the guided setup page at [`get/`](https://morohn.github.io/neuroscifi/get/), the downloads it hands out (two zips
made from the installer) and the installer itself (`install.sh`), and a 404 page. It is served by GitHub Pages from this repository. Its measured results are in
[VALIDATION.md](VALIDATION.md).

## Where the source is

| Path | What it is |
|---|---|
| [`site/index.html`](../../site/index.html) | the page: hero, then the sections `#meet`, `#beyond`, `#action`, `#evolves`, `#experience`, `#begin` ("Download, open, say hello.": one Get NeuroSF button to `get/`, where it runs, no command) |
| [`site/site.css`](../../site/site.css) | layout and composition only; colours, type and controls come from the product's design files |
| [`site/site.mjs`](../../site/site.mjs) | the choreography: the entity figures, the hero tour, the tabs, the theme choice |
| [`site/hero-gl.mjs`](../../site/hero-gl.mjs) | the hero's brain picture, kept moving by a small WebGL shader |
| [`site/get/index.html`](../../site/get/index.html) | the guided setup page: one download, five steps (`#steps`), the terminal way folded away (`#adv`), and the questions (`#questions`) |
| [`site/get/get.mjs`](../../site/get/get.mjs), [`get.css`](../../site/get/get.css), [`get-boot.js`](../../site/get/get-boot.js) | the switch, Copy and the figure; the layout; the download picked before first paint |
| [`scripts/install/install.sh`](../../scripts/install/install.sh) | the installer, served at the site root as `install.sh` with `install.sh.sha256`, and the source of the two downloads |
| [`site/404.html`](../../site/404.html), [`robots.txt`](../../site/robots.txt), [`sitemap.xml`](../../site/sitemap.xml) | the rest of what Pages serves |
| [`site/img/`](../../site/img) | the hero picture, in three widths |
| [`scripts/site/build_site.py`](../../scripts/site/build_site.py) | the build |
| [`scripts/site/check_links.py`](../../scripts/site/check_links.py) | the relative-link checker for the README and the guide |
| [`.github/workflows/pages.yml`](../../.github/workflows/pages.yml) | the deployment |

## The guided page (`get/`)

One screen, no stages (the owner, 2026-12-11: "a single guided setup process with a download button and not
commands"). The six-stage wizard it replaced, with its two choices and personalised command, is gone; the installer
itself recommends the install and asks for it.

- **The download.** `get-boot.js` picks it before first paint from what the browser says (`userAgentData.platform`,
  else `navigator.platform`): a Mac gets **Download for Mac (beta)** with "Beta only on Mac Studio" under it, Windows
  gets "Windows: not yet" and nothing to download, anything else **Download for Linux**; a phone or tablet gets the
  Linux download and a note to download on the computer instead. Each button names its file and size. "Not this
  computer?" (three radios) chooses another; nothing is kept between visits. Without script both downloads and both
  ways of opening them show.
- **Five steps** in plain words, each following the computer chosen: Download; Open it (GNOME's "Run as a Program",
  Dolphin's "Launch"; on a Mac, a double-click, and "Open Anyway" if macOS refuses it); the window sets everything
  up (what it asks, how long, about 94 GB only for the standard install); Say hello (keep the window open: closing it
  stops your Neuro agent); Add your phone.
- **The terminal way**, one closed `<details>` ("Prefer a terminal, or setting up over SSH?"): the curl command with
  Copy, the options `--check`, `--core`, `--standard`, `--without NAME`, `--dir DIR`, `--yes`, the exit codes, the
  review path, the sha256 of `install.sh` and of both zips, and `nsf check`, `nsf start`, `nsf add-phone`.
- **The questions**: the same ten, closed.
- **The figure** is the product's own planner, motion engine, renderer and gestures (`behavior.mjs`), present, as an
  illustration: it nods when another computer is chosen and lifts when a download is clicked. The page never talks
  to the machine and shows no progress: the installer's window does. Under reduced motion it is drawn once.

## How it reuses the product

The site does not keep its own copy of the entity or of the design system. `build_site.py` copies them from the
product at build time, unchanged:

- the Presence entity: `planner.mjs`, `motion.mjs`, `renderer.mjs`, `contracts.mjs`, `theme.mjs` and every module
  they import, from `src/neuroscifi/presence/web/` into `app/`;
- the design files `ui.css`, `theme.css` and `theme-boot.js` into `app/`;
- the brain emblem, favicons and social card from `docs/assets/brand/` into `brand/`;
- the README's screenshots from `docs/assets/screenshots/` into `img/`;
- the installer `scripts/install/install.sh` to the site root as `install.sh`, with `install.sh.sha256`, and as the
  two downloads: `NeuroSF-Installer-Linux.zip` holding `Install-NeuroSF.sh` and `NeuroSF-Installer-Mac.zip` holding
  `Install-NeuroSF.command`, each the installer with its one line `FROM_DOWNLOAD=0` set to 1, with a `.sha256` beside
  it. The zips are byte-reproducible: stored, dated by the installer's `INSTALLER_VERSION`, mode 0755 recorded for Unix
  (`create_system` 3) so Archive Utility and GNOME's extractor keep the file runnable. `get/` gets the sha256 of each
  file (`{{INSTALL_SHA256}}`, `{{LINUX_ZIP_SHA256}}`, `{{MAC_ZIP_SHA256}}`) and the zips' sizes (`{{LINUX_ZIP_SIZE}}`,
  `{{MAC_ZIP_SIZE}}`). Without the script, or without its marker line, the build fails.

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

Serve the build's parent folder, so the page is under `/neuroscifi/` as on Pages. Then run the checks:

```sh
python scripts/site/check_links.py               # README.md, docs/README.md, docs/guide/*.md
.venv/bin/python -m pytest -q tests/test_site.py               # the build, no browser
.venv/bin/python -m pytest -q tests/e2e/test_site_e2e.py       # the page in Chromium
.venv/bin/python -m pytest -q tests/e2e/test_get_e2e.py        # the guided page in Chromium
```

## How it deploys

[`pages.yml`](../../.github/workflows/pages.yml) runs on a push to `main` that changes `site/**`, `scripts/site/**`, `scripts/install/**`,
`src/neuroscifi/presence/web/**`, `docs/assets/**` or the workflow itself. It can also be started by hand
(`workflow_dispatch`). It has three jobs:

1. **build**: builds into `_site` with the address Pages reports, checks the links, and uploads the Pages artifact.
2. **deploy**: publishes the artifact to the `github-pages` environment.
3. **smoke**: in each try, for up to about two minutes (the CDN may serve a new page before the new installer), it
   fetches the page, `get/`, `install.sh` and both zips with their `.sha256` files, and checks for HTTP 200, the hero's
   heading ("One developing artificial"), "Get NeuroSF", an installer that starts with `#!/bin/sh`, that the sha256
   `get/` shows for each file is the `sha256sum` of the file served, and that each zip passes `sha256sum -c` against
   its `.sha256`. Then it checks that `app/planner.mjs` answers 200.

One deployment runs at a time, and a running one is never cancelled. The repository's Pages source must be set to
"GitHub Actions".

## Fallbacks

- **Reduced motion** (`prefers-reduced-motion: reduce`): the WebGL hero does not start (the hero gets the class
  `gl-still`) and the picture stays still. Each entity figure is drawn once and does not animate. The tour starts
  paused, the cycle ring does not run, and the sections appear without the reveal.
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
- **Measured claims** (the nervous system's success rate, what is experimental or off) must match the status documents
  they link to. If a figure in the product's documents changes, change the page with it.

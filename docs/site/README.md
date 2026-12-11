# The product website

NeuroSciFi's public page at <https://morohn.github.io/neuroscifi/>: one static page that introduces your Neuro agent,
the guided setup page at [`get/`](https://morohn.github.io/neuroscifi/get/), the installer it hands out
(`install.sh`), and a 404 page. It is served by GitHub Pages from this repository. Its measured results are in
[VALIDATION.md](VALIDATION.md).

## Where the source is

| Path | What it is |
|---|---|
| [`site/index.html`](../../site/index.html) | the page: hero, then the sections `#meet`, `#beyond`, `#action`, `#evolves`, `#experience`, `#begin` |
| [`site/site.css`](../../site/site.css) | layout and composition only; colours, type and controls come from the product's design files |
| [`site/site.mjs`](../../site/site.mjs) | the choreography: the entity figures, the hero tour, the tabs, the theme choice |
| [`site/hero-gl.mjs`](../../site/hero-gl.mjs) | the hero's brain picture, kept moving by a small WebGL shader |
| [`site/get/index.html`](../../site/get/index.html) | the guided setup page: the six stages `#discover`, `#personalize`, `#prepare`, `#install`, `#initialize`, `#awaken`, and the questions |
| [`site/get/get.mjs`](../../site/get/get.mjs), [`get.css`](../../site/get/get.css), [`get-boot.js`](../../site/get/get-boot.js) | its journey, state, command and figure; its layout; the stage shown before first paint |
| [`scripts/install/install.sh`](../../scripts/install/install.sh) | the installer, served at the site root as `install.sh` with `install.sh.sha256` (built by the installer lane) |
| [`site/404.html`](../../site/404.html), [`robots.txt`](../../site/robots.txt), [`sitemap.xml`](../../site/sitemap.xml) | the rest of what Pages serves |
| [`site/img/`](../../site/img) | the hero picture, in three widths |
| [`scripts/site/build_site.py`](../../scripts/site/build_site.py) | the build |
| [`scripts/site/check_links.py`](../../scripts/site/check_links.py) | the relative-link checker for the README and the guide |
| [`.github/workflows/pages.yml`](../../.github/workflows/pages.yml) | the deployment |

## The guided page (`get/`)

One journey on one page, not six pages: **Discover → Personalize → Prepare → Install → Initialize → Awaken**. Each
stage has its own address (`get/#install`), so back, forward and shared links work; `get-boot.js` shows the stage
the address names before first paint, and without script every stage shows, one after another.

- **Two choices** build the command. Where your Neuro agent will live (preselected from a guess the page calls a
  guess: `navigator.userAgentData`, `getHighEntropyValues`, the WebGL renderer's name) and the install
  (preselected to the installer's recommendation: standard only on the NVIDIA DGX Spark, core elsewhere; on another
  Linux computer with an NVIDIA GPU, Standard stays selectable, marked "worth trying"). The recommendation adds no
  flag, since the installer decides on the machine itself: `--core` appears only when the person picks the Core card,
  `--standard` only when they pick Standard where it is not the recommendation, and a guess never adds one. "More
  options" adds `--without NAME`, `--dir` (a full path; not `/` or the home folder itself, `~` only at the start)
  and `--yes`. A Mac or Windows gets an honest "not yet" and no command anywhere on the page, Initialize and Awaken
  included.
- **The command** follows the installer's interface contract: `curl -fsSL BASE/install.sh | sh`, with
  `-s -- FLAGS` when the choices add flags. BASE is the page's own site address (a fork or a local preview hands out
  its own script, when its address holds only plain characters; otherwise, and from a file, the canonical address). Install also gives the review path (download, read, run) and
  the script's sha256, which the build writes in. The page never talks to the machine: the terminal is the
  truthful progress surface, and Initialize and Awaken say what it will show.
- **State** stays in this browser only (`localStorage` key `nsf.get`): the choices, the furthest stage reached and
  the last one seen. A returning visitor at `get/` sees "Welcome back" with a way to continue where they left off;
  Start over (shown once there is something of the person's own to forget) forgets everything. A stage not reached
  yet cannot be chosen from the rail, but its address works, and an address that jumps ahead marks nothing before it
  done. Another address (`#questions`) is left as it is.
- **The figure** is the product's own planner, motion engine, renderer and gestures (`behavior.mjs`). It is dormant
  at Discover (resting, dim), then asking, researching, construction and execution, and fully present at Awaken.
  Its size, light and vigour grow with each stage. It nods when a choice is taken on, lifts at each new stage, and
  wakes at Awaken. Under reduced motion it is drawn once and nothing moves.

## How it reuses the product

The site does not keep its own copy of the entity or of the design system. `build_site.py` copies them from the
product at build time, unchanged:

- the Presence entity: `planner.mjs`, `motion.mjs`, `renderer.mjs`, `contracts.mjs`, `theme.mjs` and every module
  they import, from `src/neuroscifi/presence/web/` into `app/`;
- the design files `ui.css`, `theme.css` and `theme-boot.js` into `app/`;
- the brain emblem, favicons and social card from `docs/assets/brand/` into `brand/`;
- the README's screenshots from `docs/assets/screenshots/` into `img/`;
- the installer `scripts/install/install.sh` to the site root as `install.sh`, with `install.sh.sha256`. Its sha256
  replaces `{{INSTALL_SHA256}}` in `get/`. Without the script, the page is built with its checksum line hidden;
  `--require-installer`, which the deployment passes, makes a missing script an error.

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

1. **build**: builds into `_site` with the address Pages reports and `--require-installer`, checks the links, and
   uploads the Pages artifact.
2. **deploy**: publishes the artifact to the `github-pages` environment.
3. **smoke**: in each try, for up to about two minutes (the CDN may serve a new page before the new installer), it
   fetches the page, `get/` and `install.sh`, and checks for HTTP 200, the hero's heading ("One developing
   artificial"), "Get NeuroSF", an installer that starts with `#!/bin/sh`, and that the sha256 `get/` shows is the
   `sha256sum` of the `install.sh` served. Then it checks that `app/planner.mjs` answers 200.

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

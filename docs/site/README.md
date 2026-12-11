# The product website

NeuroSciFi's public page at <https://morohn.github.io/neuroscifi/>: one static page that introduces your Neuro agent,
plus a 404 page. It is served by GitHub Pages from this repository. Its measured results are in
[VALIDATION.md](VALIDATION.md).

## Where the source is

| Path | What it is |
|---|---|
| [`site/index.html`](../../site/index.html) | the page: hero, then the sections `#meet`, `#beyond`, `#action`, `#evolves`, `#experience`, `#begin` |
| [`site/site.css`](../../site/site.css) | layout and composition only; colours, type and controls come from the product's design files |
| [`site/site.mjs`](../../site/site.mjs) | the choreography: the entity figures, the hero tour, the tabs, the theme choice |
| [`site/hero-gl.mjs`](../../site/hero-gl.mjs) | the hero's brain picture, kept moving by a small WebGL shader |
| [`site/404.html`](../../site/404.html), [`robots.txt`](../../site/robots.txt), [`sitemap.xml`](../../site/sitemap.xml) | the rest of what Pages serves |
| [`site/img/`](../../site/img) | the hero picture, in three widths |
| [`scripts/site/build_site.py`](../../scripts/site/build_site.py) | the build |
| [`scripts/site/check_links.py`](../../scripts/site/check_links.py) | the relative-link checker for the README and the guide |
| [`.github/workflows/pages.yml`](../../.github/workflows/pages.yml) | the deployment |

## How it reuses the product

The site does not keep its own copy of the entity or of the design system. `build_site.py` copies them from the
product at build time, unchanged:

- the Presence entity: `planner.mjs`, `motion.mjs`, `renderer.mjs`, `contracts.mjs`, `theme.mjs` and every module
  they import, from `src/neuroscifi/presence/web/` into `app/`;
- the design files `ui.css`, `theme.css` and `theme-boot.js` into `app/`;
- the brain emblem, favicons and social card from `docs/assets/brand/` into `brand/`;
- the README's screenshots from `docs/assets/screenshots/` into `img/`.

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
```

## How it deploys

[`pages.yml`](../../.github/workflows/pages.yml) runs on a push to `main` that changes `site/**`, `scripts/site/**`,
`src/neuroscifi/presence/web/**`, `docs/assets/**` or the workflow itself. It can also be started by hand
(`workflow_dispatch`). It has three jobs:

1. **build**: builds into `_site` with the address Pages reports, checks the links, and uploads the Pages artifact.
2. **deploy**: publishes the artifact to the `github-pages` environment.
3. **smoke**: fetches the deployed page and checks for HTTP 200 and the hero's heading ("One developing
   artificial"). Then it checks that `app/planner.mjs` answers 200.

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

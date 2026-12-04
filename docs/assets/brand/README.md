# NeuroSciFi brand assets

## The three levels of the identity

The owner's rule (identity directive, 2026-12-02): "NeuroSciFi should be recognized by its brain icon first, named
NeuroSF only when necessary, and formally identified as NeuroSciFi when appropriate."

| Level | What it is | Where it is used | Files |
|---|---|---|---|
| 1. The brain icon | the principal visual identifier | headers, navigation, compact controls, app icons, favicons: wherever the user already knows which product this is | `neuroscifi-icon.svg` (the icon itself, with its tile and its pulse), `neuroscifi-emblem*.svg` (its drawing, static, transparent), `raster/` |
| 2. NeuroSF | the short name, shown only when a name is genuinely needed | onboarding and welcome screens, places where the icon alone would be ambiguous; never beside every icon | `neurosf-wordmark-{light,dark}.svg`, `neurosf-logo-{light,dark}.svg` |
| 3. NeuroSciFi | the official, full name | the repository, official documents, licences, packages and technical identifiers, banners | `neuroscifi-banner.svg`, `neuroscifi-logo-{light,dark}.svg`, `neuroscifi-wordmark-{light,dark}.svg` |

Application headers show only the emblem (no wordmark, no text: it carries the accessible name "NeuroSciFi"). The
emblem together with a wordmark is for banners, repository documents and other brand material, never with a tagline,
subtitle or any other subtext.

## Files

| File | What it is for |
|---|---|
| `neuroscifi-icon.svg` | the existing brain icon (unchanged; hash-locked): the brain on its dark rounded tile, with its gentle pulse. Pocket's app icon and favicon are byte-identical copies |
| `neuroscifi-emblem.svg` | the icon's drawing alone, still (no animation, no `<style>`), transparent, in the icon's own colours: for dark backgrounds |
| `neuroscifi-emblem-light.svg`, `neuroscifi-emblem-dark.svg` | the header emblem: the same drawing with its lines drawn heavier for small sizes (option A2, the owner's choice of 2026-12-02), coloured for the light and the dark theme (see "Colours"); the apps inline this drawing in their headers |
| `neuroscifi-emblem-mono-light.svg`, `neuroscifi-emblem-mono-dark.svg` | one-colour versions: dark ink `#1D191B` for light backgrounds, light ink `#EEE9EA` for dark backgrounds (print, forced colours, embossing) |
| `neuroscifi-banner.svg` | the repository README's banner (1280 × 400): the icon's drawing and the NeuroSciFi wordmark, centred together on the card. No tagline, subtitle or description |
| `neuroscifi-logo-light.svg`, `neuroscifi-logo-dark.svg` | the horizontal logo: emblem and NeuroSciFi wordmark side by side, transparent, for documents on light or dark pages |
| `neuroscifi-wordmark-light.svg`, `neuroscifi-wordmark-dark.svg` | the NeuroSciFi wordmark alone |
| `neurosf-wordmark-light.svg`, `neurosf-wordmark-dark.svg` | the short name NeuroSF alone |
| `neurosf-logo-light.svg`, `neurosf-logo-dark.svg` | the icon with NeuroSF beside it, the name clearly smaller than the icon (see "NeuroSF") |
| `options/` | evidence for the header emblem: the comparison sheet and the four drawings it compares (see "The header emblem"), and `neurosf-preview.png` (see "NeuroSF") |
| `raster/` | PNG exports (see "Raster exports") |
| `rasters.json` | the size of every PNG and a hash of the document it was rendered from, so `--check` knows when one is out of date |

## The emblem and the icon

The emblem is the existing brain icon's drawing, unchanged. `neuroscifi-icon.svg` and the banner hold the same
drawing: their `<g class="brain">` groups are byte-identical (both hemispheres, 16 folds, 7 links, 30 nodes, and the
pulse and halo layers that animate). Only the placement differs: the icon draws it at 0.8 times its size, centred on a
256 × 256 dark rounded tile; the banner draws it at 1.2 times, centred at (250, 200) of the card (the banner's group
is the one `tests/test_brand_wordmark.py` hash-locks). The static emblem files take every hemisphere, fold, link and
node path from the icon as it is, in the icon's still pose (the pulses and halos are invisible when the icon is still,
so they are left out), with the icon's line widths and opacities written as presentation attributes. Their view box is
cropped to the drawing (a square 4 % larger than it), without the tile.

## Colours

The emblem keeps the icon's gradient (cyan `#22D3EE`, indigo `#818CF8`, fuchsia `#E879F9`, white nodes) wherever it
reaches 3:1 against the theme's background, the contrast a meaningful graphic needs (WCAG 1.4.11). On the dark theme
(`#121011`) every colour already does, so the dark files use the icon's colours exactly. On the light theme
(`#F6F4F3`) none does, so each colour is adapted by one rule: the same hue and saturation, with the lightness lowered in
0.5 % steps until it reaches 3:1, and no further. The white nodes have no hue to keep; on the light theme they take
the theme's ink `#1D191B`, white's counterpart there. The hemispheres' faint inner tint uses the adapted colours at
the icon's own opacities. The table is generated by `build_brand.py` (contrast of each colour against the theme's
page background and its surface):

<!-- nsf-brand:begin (generated by scripts/brand/build_brand.py; do not edit by hand) -->

| Option | Colour | Light: as given | on #F6F4F3 / #FFFFFF | Light: used | on #F6F4F3 / #FFFFFF | Dark: used | on #121011 / #1A1719 |
|---|---|---|---|---|---|---|---|
| A | stop 0 | `#22D3EE` | 1.65 / 1.81 | `#0E9BB1` | 3.02 / 3.31 | `#22D3EE` | 10.49 / 9.84 |
| A | stop 1 | `#818CF8` | 2.72 / 2.98 | `#7783F7` | 3.00 / 3.29 | `#818CF8` | 6.35 / 5.96 |
| A | stop 2 | `#E879F9` | 2.24 / 2.46 | `#DF46F7` | 3.01 / 3.30 | `#E879F9` | 7.70 / 7.23 |
| A | nodes | `#FFFFFF` | 1.10 / 1.00 | `#1D191B` | 15.87 / 17.40 | `#FFFFFF` | 18.95 / 17.79 |
| A2 | stop 0 | `#22D3EE` | 1.65 / 1.81 | `#0B7A8B` | 4.59 / 5.03 | `#22D3EE` | 10.49 / 9.84 |
| A2 | stop 1 | `#818CF8` | 2.72 / 2.98 | `#4E5EF5` | 4.51 / 4.95 | `#818CF8` | 6.35 / 5.96 |
| A2 | stop 2 | `#E879F9` | 2.24 / 2.46 | `#BE0AD9` | 4.52 / 4.96 | `#E879F9` | 7.70 / 7.23 |
| A2 | nodes | `#FFFFFF` | 1.10 / 1.00 | `#1D191B` | 15.87 / 17.40 | `#FFFFFF` | 18.95 / 17.79 |
| B | stop 0 | `#22D3EE` | 1.65 / 1.81 | `#0E9BB1` | 3.02 / 3.31 | `#22D3EE` | 10.49 / 9.84 |
| B | stop 1 | `#818CF8` | 2.72 / 2.98 | `#7783F7` | 3.00 / 3.29 | `#818CF8` | 6.35 / 5.96 |
| B | stop 2 | `#E879F9` | 2.24 / 2.46 | `#DF46F7` | 3.01 / 3.30 | `#E879F9` | 7.70 / 7.23 |
| B | nodes | `#FFFFFF` | 1.10 / 1.00 | `#1D191B` | 15.87 / 17.40 | `#FFFFFF` | 18.95 / 17.79 |
| C | stop 0 | `#36C9EE` | 1.78 / 1.95 | `#109ABD` | 3.00 / 3.29 | `#36C9EE` | 9.70 / 9.10 |
| C | stop 1 | `#589FE5` | 2.55 / 2.80 | `#4091E1` | 3.01 / 3.30 | `#589FE5` | 6.77 / 6.36 |
| C | stop 2 | `#A68AF0` | 2.55 / 2.79 | `#9878EE` | 3.06 / 3.36 | `#A68AF0` | 6.78 / 6.37 |
| C | nodes | `#639DD8` | 2.61 / 2.86 | `#5191D3` | 3.02 / 3.31 | `#D6E6FF` | 15.00 / 14.08 |

| Option | Folds (per brain) | Links | Nodes | Line widths in the drawing (px at 32 px) |
|---|---|---|---|---|
| A | 16 | 7 | 30 | 0.29, 0.58 |
| A2 | 16 | 7 | 30 | 0.50, 1.00, 1.50 |
| B | 6 | 4 | 12 | 1.50 |
| C | 10 | 0 | 16 | 0.75, 1.05 |

Option B's recorded changes: every kept line 10.65 units wide (view box 227.08), node radius 9.59, fold and link opacity 1.

Option A2's recorded changes (view box 227.07): outline 10.64, folds 7.1 at opacity 1, links 3.55 at opacity 0.6, node radius 4.26; inner tint off on the light theme, as the icon on the dark; light colours to 4.5:1.

<!-- nsf-brand:end -->

Note: the folds and links are drawn at the icon's opacities (0.55 and 0.35), so on screen they show lighter than
their colour; the outline and nodes are drawn at full strength.

## The header emblem: the evidence sheet

`options/emblem-options.png` (and `.svg`) shows four drawings at 24, 28, 32, 36 and 48 px, at actual size and
enlarged 3 times, on both themes, and each at 32 px beside a 300 px gray circle standing in for the entity:

- **A: the existing brain icon, unchanged.** Recommended at first (the identity directive: "Preserve the icon's
  original visual character ... Avoid redesigning, replacing, or unnecessarily stylizing the existing logo"); the
  large files (the 1024 px emblem PNGs, the launch screens, the banner and the logos) still draw A.
- **A2: the same drawing, its lines drawn heavier for small sizes.** The owner chose A2 for the headers
  (2026-12-02): it is the drawing of `neuroscifi-emblem-{light,dark}.svg`, of the NeuroSF lockup and of the emblem
  inline in the console's and Pocket's headers. Every path and every node of the icon is kept
  exactly (the same path data and node centres as A); only line widths, opacities, the node radius and the inner
  tint change, as an optical size for sizes below 48 px. Drawn 32 px tall: the outline 1.5 px, the folds 1 px at full
  opacity, the links 0.5 px at opacity 0.6, the nodes 0.6 px in radius (exact values below the table). On the light
  theme the pale inner tint is left out (it is what washed A out) and the colours are darkened, by the same rule, to
  4.5:1 instead of 3:1: both were tried side by side and the 4.5:1 set is crisper at 28 px while keeping the hues; the
  dark theme keeps the icon's colours and tint. Tuned by looking at 28, 32 and 36 px: heavier links drew a dark dash
  across the middle and larger nodes (0.75 and 1 px) turned into a scatter of blots on the light theme, so both were
  taken down to the values above.
- **B: fewer, thicker folds.** A change to the icon, shown only in case A is not clear enough at small sizes. The rule
  that makes it from A: keep the outline (both hemispheres, whose inner edges draw the midline); keep the 3 longest
  folds of each hemisphere with their mirror images; keep a node only where it sits on an end of a kept fold; keep a
  link only if it is its own mirror image and both its ends are kept nodes; draw every kept line 1.5 px wide when
  the emblem is 32 px tall (folds and links at full opacity), and grow the nodes by the same factor as the folds.
  Every path in B is a path of A; only widths, the node radius and the opacity change (recorded below the table).
- **C: the simpler brain from the concept sheet.** A different drawing, copied exactly from the approved concept
  (`designfoundation.svg`) with its softer gradient (cyan `#36C9EE`, blue `#589FE5`, violet `#A68AF0`).

C draws its connections as one layer of 10 short pathways, counted as folds in the table above.

**What the sheet shows (looked at on 2026-12-02).** At the header sizes (28, 32 and 36 px) the icon's lines are
thinner than one pixel (0.29 and 0.58 px at 32 px), so the screen blends them with the background:

- A on the dark theme: the two-hemisphere outline and the white node dots survive at 28, 32 and 36 px, and the
  bright midline reads as a lighter band; the folds merge into a faint texture at 28 and 32 px and only begin to
  show as separate lines at 36 px; the links are not visible below 48 px. It is recognisably the icon, but soft.
- A on the light theme: weaker. The pale inner tint dominates; the outline is a faint thin edge, the folds are
  barely visible even at 36 px, and the dark nodes read as scattered specks. The shape is recognisable as the icon's
  silhouette at 36 px, much less so at 28 px.
- A2: clearly the same icon as A at 48 px, at 28, 32 and 36 px on both themes: the outline, all eight folds of each
  hemisphere and the nodes stay distinct, and the inside stays open rather than closing into a blob. Two details do
  merge: the two hemispheres' inner edges are only about 1.7 px apart at 32 px, so they join into one solid midline
  bar (A shows the same band, fainter), and at 28 px the upper folds touch the outline in places. The links are
  faint, as they are in the icon.
- A2 against B: B is bolder and simpler and reads most strongly as a symbol, but it is a sparser brain; A2 keeps the
  whole icon and is nearly as strong (stronger on the light theme by the measure below).
- Measured on the renders (the share of drawn pixels that reach 3:1 against the background, at 28 / 32 / 36 px):

  | Option | Light theme | Dark theme |
  |---|---|---|
  | A | 2 % / 3 % / 4 % | 6 % / 6 % / 8 % |
  | A2 | 36 % / 46 % / 52 % | 44 % / 51 % / 51 % |
  | B | 28 % / 24 % / 25 % | 47 % / 49 % / 49 % |
  | C | 1 % / 15 % / 7 % | 41 % / 52 % / 56 % |

  Every colour of A reaches 3:1; its lines are simply too thin at these sizes for the screen to show them at full
  strength. Part of A2's lead on the light theme comes from leaving out the faint inner tint, whose pale pixels
  count as drawn pixels in the other rows.

Each option exists as `options/emblem-option-{a,a2,b,c}-{light,dark}.svg` (theme colours) and
`options/emblem-option-{a,a2,b,c}-light-as-given.svg` (the colours as drawn, which miss 3:1 on the light theme: for
comparison only). Their renders are in `options/raster/`.

## NeuroSF

NeuroSF is drawn from the NeuroSciFi wordmark's own glyph table in `build_wordmark.py`: the same capitals N, E, U, R,
O, S and F at the same positions, weights, tube layers and gray-matter gradients, without the small c and i that the
S and F hold in NeuroSciFi. No letter is new and no font is used.

In the lockup (`neurosf-logo-*.svg`) the whole wordmark, from the top of its tallest letters (S and F) to the bottom
of their tails, is half the icon's height, so its capitals are about a third of the icon's height; the gap between
them is a fifth of the icon's height. Why: the icon stays the dominant mark, twice the height of any letter and three
times the height of the capitals, as the directive asks ("the abbreviated wordmark should remain subordinate to the
brain icon"), while the capitals stay readable: a lockup 48 px tall has 16 px capitals.

`options/neurosf-preview.png` shows NeuroSF alone and with the icon, beside the full NeuroSciFi logo with the icon at
the same height, large (the name about 480 px wide) and as on a welcome screen (the icon 48 px tall), on both themes.
Without the small letters NEUROSF reads cleanly. The space between S and F is the wordmark's own spacing rule (a
round side against a straight stem: 13 units, as in NeuroSciFi), so there is no hole between the letters. The open
space that remains is under the F's long top bar, which was drawn to shelter the small i; it reads as a stylised F,
and shortening it would be a new letterform. At 48 px the lockup keeps its proportion: the icon dominates and the
name is legible.

## Raster exports

Rendered by Chromium in the still pose (as `build_app_icons.py` renders Pocket's icons):

| File | Purpose |
|---|---|
| `raster/favicon-16.png`, `favicon-32.png`, `favicon-48.png` | browser tab icons (the icon with its tile) |
| `raster/apple-touch-icon-180.png` | iPhone and iPad home screens (full square; iOS rounds the corners) |
| `raster/pwa-192.png`, `raster/pwa-512.png` | installable web app icons (manifest `purpose: any`) |
| `raster/pwa-maskable-512.png` | Android adaptive icon shapes (manifest `purpose: maskable`, full square) |
| `raster/launch-light-1080x1920.png`, `launch-dark-1080x1920.png` | launch (splash) screens: the emblem, 320 px, on the theme's background |
| `raster/emblem-light-1024.png`, `emblem-dark-1024.png` | the emblem in high resolution, transparent (drawing A: at this size the icon's own lines are clear) |
| `raster/neuroscifi-logo-light-2048w.png`, `neuroscifi-logo-dark-2048w.png` | the horizontal logo, 2048 px wide, transparent |
| `raster/social-preview-1280x640.png` | the repository's social preview image (GitHub's 1280 × 640) |
| `options/raster/option-*.png` | the four header emblem drawings at 24, 28, 32, 36 and 48 px, for the evidence sheet and its tests |
| `options/neurosf-preview.png` | NeuroSF previews for the owner (see "NeuroSF") |

## Regenerate

```sh
.omc/bin/capped .venv/bin/python scripts/brand/build_brand.py           # write the files; render changed PNGs
.omc/bin/capped .venv/bin/python scripts/brand/build_brand.py --render  # render every PNG again
.venv/bin/python scripts/brand/build_brand.py --check                    # exit 1 when anything is stale (no browser)
.venv/bin/python -m pytest -q tests/test_brand_wordmark.py tests/test_brand_assets.py
```

Edit the rule constants in `build_brand.py` (or the glyphs in `build_wordmark.py`), never the outputs. Rendering is
not byte-stable across Chromium versions, so `--check` compares each PNG's size and the hash of its source document,
not its pixels.

## Not done in this part

- Pocket's app icons and the favicon in the apps are unchanged (`build_app_icons.py`; they are the icon itself).
- The header emblem link goes to Overview (console) and to the top of the page (Pocket); the Presence view (3B) will
  point it at the entity.

The application headers show the emblem alone (package 2D-build, 2026-12-02); NeuroSF appears in the apps only where
a sentence must name the product (`docs/ui/BRAND_IDENTITY.md` §4).

## The NeuroSciFi wordmark

### Construction

The wordmark follows the owner's hand sketch: **N E U R O** in capitals on one cap height, then a large **S** that
holds a small **c** in its upper-right bay and a small **i** in its lower-left bay (S-ci), then a tall **F** whose long
top bar shelters a small **i** under its middle bar (F-i). It reads NeuroSciFi.

Every glyph is a monoline centre line with round caps and round joins, defined once in
`scripts/brand/build_wordmark.py` (font units, cap height 100, y grows downwards):

| Element | Metric |
|---|---|
| Capitals | cap tops at 0, baseline at 100; stroke 11 (display cut) or 11.5 (small cut) |
| E | middle arm at 48 (just above the middle), about two thirds of the top arm |
| U, O | round overshoot: U 1.5 and O 2 beyond the cap lines; O is an egg, widest at 55 |
| R | the leg leaves the bowl and sweeps down to 8 units below the baseline, ending in a small curl to the right |
| S | -16 to 116 (above the caps and below the baseline), 78 wide; the lower bowl is the larger |
| F | -24 to 124, the tallest glyph; top bar 83 long (twice the middle bar), middle bar at 48 |
| Nested lowercase | stroke 8.5 (display) or 9 (small); i stems 27 tall, c 28.5 tall with overshoot, i dots 11 wide |
| S-ci | the c sits under the S's top terminal, the i stands on the baseline in the lower bay; each clears the S by at least 5 units |
| F-i | the long i hangs under the end of the middle bar and stands on the F's foot |

Spacing is optical (display cut): straight to straight 19 units, open or round sides closer (E to U 12, O to S 14,
S to F 13, R to O 7 where the leg tucks under the O). `python scripts/brand/build_wordmark.py --report` prints every gap.

The strokes are drawn as a tube in three layers of the same centre line: a rim (the full stroke, the shadow edge), a
body (72 % of the stroke, offset 10 % towards the upper left) and a highlight (20 %, offset 24 %). The rim and the body
carry a two-stop tonal gradient along the strokes, lighter at the top. No filters, fonts, scripts or foreignObject: the
files render the same on GitHub, in browsers and in image viewers.

### Palette: gray matter

Warm greys with a pink, mauve and taupe cast, like cortical gray matter. The nested c and i take a rosier tone of the
same family.

| Role | Dark backgrounds | Light backgrounds |
|---|---|---|
| Rim (gradient) | `#A08C93` → `#927E86` | `#4F3F45` → `#42343A` |
| Body (gradient) | `#DCCBC8` → `#BBA3A6` | `#6F5D63` → `#57464C` |
| Highlight | `#F4EAE7` | `#8D7A80` |
| Nested rim | `#B0808D` → `#A57683` | `#6A3445` → `#5A2B3A` |
| Nested body | `#E8B9C0` → `#D29EA8` | `#9A5A6B` → `#7F4555` |
| Nested highlight | `#FBE7EA` | `#B37C89` |

Contrast (WCAG), the lowest stop of each role against the backgrounds it is used on (the highlight is inside the
stroke and never meets the background):

| Variant, background | Rim | Body | Nested rim | Nested body |
|---|---|---|---|---|
| dark on the banner's `#1A0F3D` (its lightest navy) | 4.71 | 7.55 | 4.68 | 7.80 |
| dark on the banner's `#070A1F` | 5.18 | 8.30 | 5.15 | 8.58 |
| dark on the app's `#070908` / `#101413` | 5.28 / 4.91 | 8.47 / 7.87 | 5.25 / 4.88 | 8.75 / 8.13 |
| light on Pocket `#f4f7f5` | 9.14 | 5.69 | 8.89 | 4.81 |
| light on the console header `#fff` | 9.86 | 6.14 | 9.59 | 5.19 |

`tests/test_brand_wordmark.py` keeps every rim and body stop at 4.5:1 or more.

### Clear space and minimum size

- Clear space: half the cap height on every side of the outline box (the box includes the S and F flourishes and the
  R's tail); nothing should come closer.
- Display cut (banner, standalone files): 64 px tall or more (cap height 43 px).
- Small cut: 24 px tall or more. Under 24 px the nested c closes up: use the brain icon, or the name in text. The
  application headers show the emblem, not the wordmark.
- Do not set the wordmark in a font, recolour it outside the gray-matter family, move the nested letters out of their
  hosts, or change the brain icon.

### Regenerate the wordmark

```sh
python scripts/brand/build_wordmark.py           # rewrite every output from the geometry
python scripts/brand/build_wordmark.py --check   # exit 1 when an output is stale
python scripts/brand/build_wordmark.py --report  # glyph gaps and the outline bounds
.venv/bin/python -m pytest -q tests/test_brand_wordmark.py
```

The wordmark lives in brand files only; `build_wordmark.py` writes no application page. `build_brand.py` owns the
header emblem: the block between the `nsf-emblem:begin` and `nsf-emblem:end` markers in
`src/neuroscifi/console/web/index.html` and `src/neuroscifi/pocket/web/index.html` (the A2 drawing, inline, with its
own gradient ids and no colour of its own), and the `/* nsf-emblem:begin */` block of
`src/neuroscifi/presence/web/theme.css` (the `--em-*` colours for both themes, the sizes per device class and the
link's box); it also places its banner block in the banner. Edit the geometry, palette or layout constants in the
scripts, never the outputs. A change to Pocket's `index.html` or `theme.css` also needs a new shell cache name in
`src/neuroscifi/pocket/web/sw.js` (and in `tests/js/offline_check.mjs`) so installed Pockets fetch it.

### App icons (Pocket on a home screen)

The brain logo (`neuroscifi-icon.svg`, unchanged) is Pocket's app icon. `src/neuroscifi/pocket/web/icon.svg` is a
byte-identical copy (favicon, notifications, the phone setup page; the console's favicon is the same file).
`scripts/brand/build_app_icons.py` renders it in Chromium, in its still pose, to:

| File | For |
|---|---|
| `apple-touch-icon.png` (180, full square) | iPhone and iPad: they ignore SVG icons and round the corners themselves |
| `icon-192.png`, `icon-512.png` (as drawn) | Android and other browsers (manifest `purpose: any`) |
| `icon-maskable-512.png` (512, full square) | Android adaptive icon shapes (manifest `purpose: maskable`). The brain reaches 36 % of the size from the centre, inside the 40 % safe zone, so the logo is not shrunk |

```sh
python scripts/brand/build_app_icons.py           # copy the logo and render the PNGs
python scripts/brand/build_app_icons.py --check   # the copy is identical and every PNG has its size
```

A change to these files needs a new shell cache name in `src/neuroscifi/pocket/web/sw.js` (and in
`tests/js/offline_check.mjs`).

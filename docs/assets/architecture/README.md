# Architecture diagram

`neuroscifi-architecture-light.svg` and `neuroscifi-architecture-dark.svg` are the hand-authored system diagram for the
top-level README. Both files have the same geometry. Only the `<style>` block differs, and that block holds every colour.

## Embedding

```html
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/architecture/neuroscifi-architecture-dark.svg">
  <img src="docs/assets/architecture/neuroscifi-architecture-light.svg" width="100%"
       alt="NeuroSciFi architecture, over a faint brain icon: clients, with the Presence entity and one ask box on every screen; one host with the orchestrator, research on its own (on) and sleep (off), Web Cortex, the inference gateway, the individual with MCS beside it, files in and results out, and loopback services; and the external services that receive only screened queries, page fetches and empty pushes">
</picture>
```

The README's `## Architecture` section holds the full alt text and the numbered legend; both follow the picture.

## Editing

- **Keep the two files in sync.** Make each geometry or text change in both files. The two files must differ only in the
  `<style>` block, and this check prints nothing when they do:

  ```sh
  cd docs/assets/architecture
  diff <(sed '/<style>/,/<\/style>/d' neuroscifi-architecture-light.svg) \
       <(sed '/<style>/,/<\/style>/d' neuroscifi-architecture-dark.svg)
  ```

- **Structure.** Every component is a `<g>` with an id, such as `web-cortex`, `wc-verify`, `inference-gateway`,
  `individual`, `mcs`, `omnimind`, `sleep`, `svc-vllm` or `ext-brave`. A card is one `<rect>` followed by its `<text>`
  lines. The background brain is the group `watermark`, the last element of the file (see below).
- **Styling.** Styling uses classes only. Flow lines are `f-q` (question and research), `f-a` (guarded answer),
  `f-o` (owner review), `f-e` (leaves the host), `f-l` (loopback call) and `f-n` (client link). Each flow has a matching
  arrowhead marker (`ah-q`, `ah-a`, and so on). Badges are `b-q`, `b-a`, `b-o`, `b-e` and `b-n` (step 7, files).
  A part that is on in the standard install carries the `pill` tag "on"; a part that ships off is drawn as `card-off`
  (muted, dashed) with the dashed `pill-off` tag "off" (Sleep), and a setting inside a card that ships off carries
  the `pill-off` tag alone (MCS's observing and adapting).
- **Layout grid.** The viewBox is 1200 × 1040. There are four layers, from y 100 to 920: clients at x 24–174, the host
  at x 190–948, the egress trunk at x 960 and External at x 972–1176. The legend is below, from y 940. The client
  column and the interface column (x 202–350) share rows: Pocket, every screen and the Presence Cortex, the console,
  `nsf`, autonomy and sleep (no client: a note), voice, and files. The orchestrator rail (x 358–376) ends above the
  voice bridge's loopback line. The Web Cortex chips sit in columns at x 398, 582 and 765.
- **Text.** Text is at least 12 px and uses the system-ui stack. There are no web fonts, scripts, `foreignObject` or
  external references. Keep about 10 % horizontal slack in each card, because other platforms' system fonts are wider
  than Liberation Sans.
- **Contrast.** Text meets WCAG AA in both palettes, with the watermark in place. Measured per pixel on 2x renders
  (each label's colour against its own background within 2 px, so a watermark edge that cuts through a glyph counts):
  the lowest is 4.87:1 in the light theme ("owner accepts", magenta on the host tint) and 4.75:1 in the dark theme
  (grey on the individual's card). Label colours were raised a shade for this, never the lines and arrows: in the
  light theme the green flow labels (`.t-a`, `#157030`; the lines stay `#1A7F37`), the indigo labels (`.t-q`, `.sub-i`,
  `.railt`, `#4338CA`; the lines stay `#4F46E5`) and the grey text (`.sub`, `.cb`, `.lbl`, `.lbls`, `.meta`, `.pillt`,
  `.askt`, `.t-n`, `#4F5761`); in the dark theme the indigo labels (`.t-q`, `.sub-i`, `.railt`, `#A5B4FC`; the lines
  stay `#818CF8`).
- **Names.** Component names follow the docs: [SYSTEM_ARCHITECTURE](../../architecture/SYSTEM_ARCHITECTURE.md),
  [COGNITIVE_INFERENCE](../../architecture/COGNITIVE_INFERENCE.md), [RESOURCE_SCHEDULING](../../architecture/RESOURCE_SCHEDULING.md),
  [Web Cortex](../../web-cortex/ARCHITECTURE.md), [voice bridge](../../voice/COGNITIVE_VOICE_BRIDGE.md),
  [Presence](../../presence/PRESENCE_CORTEX_ARCHITECTURE.md) and [the ask box](../../ui/PRESENCE_ARCHITECTURE.md) (section 7),
  [Pocket](../../../mobile/README.md), [Sleep](../../sleep/ARCHITECTURE.md), [MCS](../../mcs/ARCHITECTURE.md),
  [OMNIMIND](../../omnimind/ARTIFACT_ARCHITECTURE.md) and ADR-034 to ADR-042. When a component is renamed there,
  rename it here as well. Draw only what is built, and mark what ships off as off.

## The background: the brain icon

The brand's brain icon ([`neuroscifi-icon.svg`](../brand/neuroscifi-icon.svg)) sits large and faint behind the
diagram, as the owner asked (2026-12-08: "a lightly colored, very transparent Brain icon image as the backgrounds").

- **Embedded, not referenced.** GitHub shows a README's SVG as an image, so an external `href`, a script or a
  `foreignObject` would be dropped. The drawing is copied into the file: the hemisphere outline once in `<defs>`
  (`wm-hemi`, the icon's path data byte for byte) and drawn twice with `<use>` (the second mirrored, as in the icon),
  then the icon's 16 folds at its own line width. Its gradient (`wm-grad`, the icon's diagonal) takes its colours from
  classes on its `<stop>` elements, so the colours live in `<style>` and the diff check holds. The icon's 7 links and
  30 nodes are left out: at this size and strength they read as smudges, not as part of the shape.
- **Colours.** Light: the brand's light-theme colours for drawing A (`#0E9BB1`, `#7783F7`, `#DF46F7`; brand README,
  "Colours"). Dark: the icon's own (`#22D3EE`, `#818CF8`, `#E879F9`).
- **A filled silhouette.** The shape is carried by a wash: the two hemispheres are filled with the gradient, with a
  fainter outline and folds, because a filled silhouette reads as a brain at the README's width where thin lines do
  not. In the dark theme a Gaussian blur (`wm-soft`, 1.5 icon units, about 5 px) softens every edge; the light theme
  draws the edges crisp (no filter), because on white a soft edge left only a pale blob without the two hemispheres and
  the cleft between them, and the blur barely changed the contrast figures.

  | | Fill | Outline | Folds | Edge | Blend |
  |---|---|---|---|---|---|
  | Light | .14 | .08 | .06 | crisp | `multiply` |
  | Dark | .17 | .07 | .06 | blur 1.5 | `screen` |

- **Size and place.** Scale 3.4, centred on the four layers (600, 510): about 675 × 707 px.
- **Drawn last, blended.** The group `watermark` is the last element of the file. Multiply can only darken and screen
  only lighten, so the brain shows through every card the way a print shows under ink, and a label keeps its
  contrast with its background (the figures under "Contrast"). A viewer that ignores the blend mode draws it as a
  plain overlay at the same opacities.
- **Checking legibility.** Render both files (below) at 1x and 2x, and in an `<img width="900">`, and look at every
  place the silhouette's edge or a fold crosses a label. Measure the contrast again if a palette colour, an opacity,
  the blur or the blend mode changes.

## Checking a change

```sh
xmllint --noout docs/assets/architecture/*.svg
chromium --headless --hide-scrollbars --window-size=1200,1040 \
  --screenshot=/tmp/arch-light.png docs/assets/architecture/neuroscifi-architecture-light.svg
```

Look at the PNG for clipped text, overlaps and misaligned arrows, and check the dark file too. To see it at the
README's column width, place the SVG in an `<img width="880">` on a `#ffffff` or `#0d1117` page.

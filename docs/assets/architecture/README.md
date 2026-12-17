# Architecture diagram

`neuroscifi-architecture-light.svg` and `neuroscifi-architecture-dark.svg` are the hand-authored system diagram for the
top-level README. Both files have the same geometry. Only the `<style>` block differs, and that block holds every colour.

## Embedding

```html
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/architecture/neuroscifi-architecture-dark.svg">
  <img src="docs/assets/architecture/neuroscifi-architecture-light.svg" width="100%"
       alt="NeuroSciFi architecture, drawn over a faint NeuroSciFi brain icon. On the left, the clients where you ask: Pocket, every screen with the Presence entity and one ask box, the console, nsf and MCP, voice, and your files. In the middle, one host, your machine: the parts that receive each question, research on its own (on) and Sleep (on), one orchestrator, Web Cortex, the inference gateway and evidence guard, knowledge evolution, the individual with the resource scheduler and MCS beside it, Files in, results out, and the services that listen on loopback only. On the right, the external services, which receive only screened queries, page fetches and empty pushes">
</picture>
```

The README's `## Architecture` section holds the same alt text and the numbered legend; both follow the picture and
use its words.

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
  lines: the name, then the description. The background brain is the group `watermark`, the last element of the file
  (see below).
- **Styling.** Styling uses classes only. Flow lines are `f-q` (question and research), `f-a` (guarded answer),
  `f-o` (owner review), `f-e` (traffic leaving the host), `f-l` (loopback call) and `f-n` (client link). Each flow has a
  matching arrowhead marker (`ah-q`, `ah-a`, and so on). Badges are `b-q`, `b-a`, `b-o`, `b-e` and `b-n` (step 7, files).
  A part that is on in the standard install carries the `pill` tag "on" as a tab on the top edge of its card (including Sleep); a part
  that ships off is drawn as `card-off` (muted, dashed) with the dashed `pill-off` tab "off". A part that is
  built but whose main setting ships off keeps a solid card with the `pill-off` tab (MCS, whose observing and adapting
  are off). Brave's tab reads "keyed".
- **Layout grid.** The viewBox is 1200 × 1264. There are four layers, from y 100 to 1132: clients at x 24–178 (cards
  x 32–170), the host at x 188–948, the egress trunk at x 960 and External at x 972–1176 (cards x 980–1168). The legend
  is below, from y 1162. The client column and the interface column (x 198–364) share rows: Pocket, every screen and
  the Presence Cortex, the console, `nsf`, research on its own and Sleep (no client: a note naming both, with a bracket to their two cards), voice, and
  files. The
  orchestrator rail (x 372–390) ends above the voice bridge's loopback line. The Web Cortex chips are 160 wide, in
  columns at x 408, 588 and 768; the gateway, the individual and the loopback services sit under them.
- **Copy.** Each card gives a name, then one to four short lines that say what the part does: lower case, present
  tense, a verb where it helps ("pairs phones and tablets", "obeys robots.txt"), with a port, a cap or
  a default set in the mono style (`.mono`). Leave out what a newcomer cannot use, such as internal mode letters or a
  bare count. Each area has a purpose line under its title. The legend's seven lines are one sequence of short
  sentences in sentence case, and the labels on the arrows use the same words, shortened. The middle dot separates
  names in a short list only, never clauses. One name per thing, as the README uses it ("research on its own",
  "Files in, results out", "the individual", "Presence entity", "ask box", "your machine", "your Neuro agent"). Nothing
  in the picture claims that a part makes the Neuro agent better.
- **Text.** Text is at least 12 px and uses the system-ui stack. There are no web fonts, scripts, `foreignObject` or
  external references. Keep about 10 % horizontal slack in each card, because other platforms' system fonts are wider
  than Liberation Sans; when better copy needs room, make the card or the canvas taller rather than the type smaller.
- **Contrast.** Text meets WCAG AA in both palettes, with the watermark in place. Measured per pixel on 2x renders
  (each label's colour against its own background within 2 px, so a brain line that cuts through a glyph counts; boxes
  taken in screen space, so the rotated rail label counts too): the lowest is 4.77:1 in the light theme (the rail label
  "ORCHESTRATOR · privacy screen · web switch · budgets", indigo on the rail) and 4.59:1 in the dark theme ("pulls out
  the text and", grey on a chip, crossed by a brain line). Label colours were raised a shade for this, never the lines and arrows: in the light theme
  the green flow labels (`.t-a`, `#11602A`; the lines stay `#1A7F37`), the indigo labels (`.t-q`, `.sub-i`, `.railt`,
  `#4338CA`; the lines stay `#4F46E5`) and the grey text (`.sub`, `.cb`, `.lbl`, `.lbls`, `.meta`, `.pillt`, `.askt`,
  `.t-n`, `#434A53`); in the dark theme the indigo labels (`.t-q`, `.sub-i`, `.railt`, `#A5B4FC`; the lines stay
  `#818CF8`) and the grey text (the same classes, `#AEB6C1`; the tag outlines, the microphone, the lock and badge 7
  keep `#9DA7B3`). The green and grey were raised again on 2026-12-08, when the brain's lines were made more defined.
- **Names.** Component names follow the docs: [SYSTEM_ARCHITECTURE](../../architecture/SYSTEM_ARCHITECTURE.md),
  [COGNITIVE_INFERENCE](../../architecture/COGNITIVE_INFERENCE.md), [RESOURCE_SCHEDULING](../../architecture/RESOURCE_SCHEDULING.md),
  [Web Cortex](../../web-cortex/ARCHITECTURE.md), [voice bridge](../../voice/COGNITIVE_VOICE_BRIDGE.md),
  [Presence](../../presence/PRESENCE_CORTEX_ARCHITECTURE.md) and [the ask box](../../ui/PRESENCE_ARCHITECTURE.md) (section 7),
  [Pocket](../../../mobile/README.md), [Sleep](../../sleep/ARCHITECTURE.md), [MCS](../../mcs/ARCHITECTURE.md),
  [OMNIMIND](../../omnimind/ARTIFACT_ARCHITECTURE.md) and ADR-034 to ADR-042. When a component is renamed there,
  rename it here as well. Draw only what is built, and mark what ships off as off.

## The background: the brain icon

The brand's brain icon ([`neuroscifi-icon.svg`](../brand/neuroscifi-icon.svg)) sits large and faint behind the
diagram, as the owner asked (2026-12-08: "a lightly colored, very transparent Brain icon image as the backgrounds"),
drawn as a defined brain behind glass (2026-12-08: "more defined/contrasted but same transparency"): a light wash, with
crisp lines carrying the shape.

- **Embedded, not referenced.** GitHub shows a README's SVG as an image, so an external `href`, a script or a
  `foreignObject` would be dropped. The drawing is copied into the file: the hemisphere outline once in `<defs>`
  (`wm-hemi`, the icon's path data byte for byte), drawn with `<use>` (each second copy mirrored, as in the icon), then
  the icon's 16 folds and its 7 links, in the icon's own path data. The icon's 30 nodes are left out: at this size
  they read as scattered specks, not as part of the shape.
- **The icon is not changed.** The brand rule "do not change the brain icon" ([brand README](../brand/README.md))
  holds: every path is the icon's own and none is redrawn; only the tint, the line widths and the opacities differ, as
  the header emblem A2 does for small sizes. `neuroscifi-icon.svg` itself is not touched.
- **Layers, from the bottom.** The fill (`wm-hemi`, two copies), the folds (`wm-folds`), the links (`wm-links`), the
  outline (`wm-edge`, two copies) and the cleft (`wm-cleft`, two copies). The outline and the cleft stroke the same
  hemisphere path and split it with a dash pattern taken from the path's length (337.7 icon units around the outside,
  194 along the middle edge), so the long, straight middle edges do not read as layout lines: the cleft is drawn at
  about a third of the outline's strength in the light theme and a fifth in the dark theme. In both themes the fill
  also strokes its own middle edge, 12 units wide, with the same dash pattern; the fill's opacity is set on the
  element (`opacity`, not `fill-opacity`), so that stroke and the fill make one even wash. The two washes meet in the
  middle, so no paler or darker column shows between the hemispheres. The mirrored copy mirrors its gradient too, so
  the colours on either side of the cleft match and the colour runs across the whole brain without a step.
- **Colours.** Two gradients on the icon's diagonal, their colours set on classes of their `<stop>` elements, so the
  colours live in `<style>` and the diff check holds. The fill (`wm-grad`) uses, in the light theme, the brand's
  light-theme colours for drawing A (`#0E9BB1`, `#7783F7`, `#DF46F7`; brand README, "Colours"), and in the dark theme
  the icon's own (`#22D3EE`, `#818CF8`, `#E879F9`). The lines (`wm-line`) use more saturated colours of the same three
  hues, so the drawing shows colour where it costs the labels least contrast: light `#0891B2`, `#6366F1`, `#C026D3`;
  dark `#06B6D4`, `#6366F1`, `#D946EF`.
- **Values.** Opacities, and line widths in icon units (at scale 3.6 one unit is 3.6 px). Both themes draw every edge
  crisp: no blur.

  | | Fill | Outline | Cleft | Folds | Links | Widths: outline, folds, links | Blend |
  |---|---|---|---|---|---|---|---|
  | Light | .12 | .28 | .10 | .18 | .12 | .9, .8, .55; fill's middle edge 12 | `multiply` |
  | Dark | .08 | .26 | .05 | .18 | .06 | .9, .8, .55; fill's middle edge 12 | `screen` |

  The wash stays at or below its earlier strength (light .14, dark .17). The lines replace the earlier faint bands
  (outline .08 and .07, folds .06, all 4 units wide, with a 1.5-unit blur in the dark theme), which read as a blob.
- **Size and place.** Scale 3.6, centred on the four layers (600, 616): about 713 × 749 px.
- **Drawn last, blended.** The group `watermark` is the last element of the file. Multiply can only darken and screen
  only lighten, so the brain shows through every card the way a print shows under ink, and a label keeps its
  contrast with its background (the figures under "Contrast"). A viewer that ignores the blend mode draws it as a
  plain overlay at the same opacities.
- **Checking legibility.** Render both files (below) at 1x and 2x, and in an `<img width="900">`, and look at every
  place an outline, a fold or a link crosses a label. Measure the contrast again if a palette colour, an opacity, a
  line width, the blend mode, the scale or the position changes. A line that runs along a row of small text and
  distracts is lowered, not the label's colour raised further.

## Checking a change

```sh
xmllint --noout docs/assets/architecture/*.svg
chromium --headless --hide-scrollbars --window-size=1200,1264 \
  --screenshot=/tmp/arch-light.png docs/assets/architecture/neuroscifi-architecture-light.svg
```

Look at the PNG for clipped text, overlaps and misaligned arrows, and check the dark file too. To see it at the
README's column width, place the SVG in an `<img width="900">` on a `#ffffff` or `#0d1117` page.

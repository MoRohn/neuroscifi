# Responsive layout and tokens

**Current implementation, December 2026.** The [interaction guide and measurements](experience/README.md)
supersede the original layout estimates below. The stage uses the visual viewport minus the header, safe
insets and measured composer. The existing figure moves into the header below 440 px of screen height on
Presence, with an open software keyboard, or below 960 px of width with an open report. Reports at 960 px
and above keep a 180–240 px column for Neuro and up to 72ch for reading.

The remaining sections record the original project specification. Historical line references describe
the code at the time of design.

Companion documents: [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md) (the design system as built today, with the parts this
redesign replaces marked), [PRESENCE_ARCHITECTURE.md](PRESENCE_ARCHITECTURE.md) (modes, hosts, routes; package 2A),
[FEATURE_PARITY.md](FEATURE_PARITY.md) (where every control goes) and
[PRESENCE_VALIDATION_MATRIX.md](PRESENCE_VALIDATION_MATRIX.md) (which test proves each scenario).

**This document is the only source of numbers.** Sizes, breakpoints, durations, the device classes and the test
bounds that name a size live here and nowhere else. The other documents point here and repeat none of them; where an
older copy of a number survives elsewhere, this document wins.

**Changed after the independent review (2026-12-02, `.omc/handoffs/presence/CRITIC_PHASE2.md`).** On a phone in
Workspace mode the entity now stays in a band above the work (§2.2, §2.6, §3.2), not in the header. The tablet's
upright Workspace strip is 144 px. The emblem's accessible name is "NeuroSciFi" alone (§4). The menu opened by touch
focuses its heading, not the search field (§5.3). Closing a sheet and then navigating follow a fixed order (§5.3).
WebKit runs from Playwright's official container through package W1, which is built (§8; owner decision O10, answered); the e2e switch is 3A's. The
open points moved to `.omc/handoffs/presence/OWNER_DECISIONS.md` (§9).

**Changed after the second review (2026-12-02, `.omc/handoffs/presence/CRITIC_PHASE2_RECHECK.md`).** Full screen
keeps the entity in its band, strip or column (§2.4, §3.2; O19 (b)). A phone held sideways with the keyboard open has
its arithmetic and rule (§2.5). The composer's controls have fixed slots (§3.5). 2D-build's share of the header is
exact (§4). The entity's move cannot be hidden under the header by a stacking context (§6.6).

**Changed by the owner's identity instruction (2026-12-02, `.omc/handoffs/presence/IDENTITY_DIRECTIVE.md`).** The
header emblem is the existing brain icon, the same drawing with heavier lines for small sizes and darker light-theme
tones (the owner's answer A2 to O1; §4, §6.5). A product name shown on screen is "NeuroSF", and only
where the identity standard allows one (`docs/ui/BRAND_IDENTITY.md`, owned by the identity lane); this spec adds no
visible name anywhere.

**In plain words.** The page works out what kind of screen it is on from the space it has and from how it is being
touched or pointed at, never from the browser's name. There are three kinds: a desktop, a tablet and a phone. On
each one the entity has a size range the owner set, and this document gives the exact sums that keep it inside that
range on all eight test screens. It also fixes the size of everything around the entity (the header, the brain
emblem, the ask box, the menu and the sheets that slide in), every colour in both themes with its contrast checked,
and every animation's timing. Section 8 lists the test that will check each rule.

Contents:

1. [Device classes](#1-device-classes)
2. [Entity size tokens and the arithmetic](#2-entity-size-tokens-and-the-arithmetic)
3. [Layouts per mode and device](#3-layouts-per-mode-and-device)
4. [The header](#4-the-header)
5. [Menu, sheets, drawers and dialogs](#5-menu-sheets-drawers-and-dialogs)
6. [Tokens](#6-tokens)
7. [Accessibility numbers](#7-accessibility-numbers)
8. [Which test checks which rule](#8-which-test-checks-which-rule)
9. [Open points for the owner](#9-open-points-for-the-owner)

---------------------------------------------------------------------------------------------------------------------

## 1. Device classes

**In plain words.** A page is a *phone* when it is narrower than 600 pixels (or a phone held sideways), a *tablet*
from 600 to 1199 pixels (and a large touch-only screen up to 1366), and a *desktop* from 1200 pixels. The class only
decides layout and sizes. It never decides what you are allowed to see or do.

### 1.1 The rules

| Class | Media query (exact string) | Typical screens |
|---|---|---|
| phone | `(max-width: 599.98px)` | 320×568, 390×844, 430×932 |
| phone (held sideways) | `(orientation: landscape) and (max-height: 499.98px) and (max-width: 999.98px)` | 568×320, 844×390, 932×430 |
| tablet | `(min-width: 600px) and (max-width: 1199.98px)`, unless the phone-sideways query matches | 820×1180, 1180×820, 768×1024, 1024×768 |
| tablet (large touch screen) | `(min-width: 1200px) and (max-width: 1366px) and (pointer: coarse) and (hover: none)` | 1366×1024 iPad Pro landscape |
| desktop | `(min-width: 1200px)`, unless the large-touch query matches | 1440×900, 1920×1080, 2560×1440 |

Orientation inside a class: `(orientation: portrait)` when the height is at least the width, otherwise landscape.
A square window counts as portrait.

How the cascade expresses "unless" without a preprocessor (CSS has no named media queries): `shell.css` (package 3A)
writes the phone values on `:root.shell-root` with no query, then overrides them in this order, so the last matching
block wins:

```css
:root.shell-root { /* phone values */ }
@media (min-width: 600px) { :root.shell-root { /* tablet values */ } }
@media (min-width: 1200px) { :root.shell-root { /* desktop values */ } }
@media (min-width: 1200px) and (max-width: 1366px) and (pointer: coarse) and (hover: none) { :root.shell-root { /* tablet values */ } }
@media (orientation: landscape) and (max-height: 499.98px) and (max-width: 999.98px) { :root.shell-root { /* phone values */ } }
```

The phone is the base: it has no block, so the phone row's `(max-width: 599.98px)` describes the class and appears
in no stylesheet. The cascade has four queries. The class `shell-root` on `<html>` switches the whole file on, so
linking `shell.css` changes nothing until it is set.

The tablet values appear twice and the phone values twice. That duplication is accepted. The alternative, a class
attribute set by script, would leave the first paint without a layout.

**CSS is the source of truth.** `shell.mjs` (3A) exports the same four strings, in cascade order, as one frozen
constant, `DEVICE_QUERIES`, and mirrors the result onto `<html>` as `data-device="phone|tablet|desktop"` and
`data-orient="portrait|landscape"`, through `matchMedia(...).addEventListener('change', …)` (no polling, no resize
listener). Script uses these attributes for one decision only: which kind of sheet the menu opens as (§5). Which
host each mode uses no longer depends on the class (§2.4); how the Workspace host is laid out (a band, a strip or a
column) is CSS. A node check (3A) asserts that the strings in `shell.mjs` and `shell.css` are identical.

**This is the one definition of a phone** (and of a tablet and a desktop). `PRESENCE_ARCHITECTURE.md` and every
test use these rules; no other document defines a class.

### 1.2 Inputs, read separately from the class

| Capability | Query | What it changes |
|---|---|---|
| Coarse pointer (finger) | `(pointer: coarse)` | nothing extra: every control is already 44 px on every pointer (`ui.css:95`) |
| Hover available | `(hover: hover)` | hover styles apply only here; `(hover: none)` keeps the resting look (`ui.css:273-277` today) |
| Fine pointer and hover | `(hover: hover) and (pointer: fine)` | the menu button shows its shortcut in a tooltip ("Menu, Ctrl K" or "⌘ K" on Apple); the "?" shortcut sheet mentions the pointer |
| Any fine pointer | `(any-pointer: fine)` | nothing today: the composer takes no dropped file (the attach button, while artifact upload is on, is the way that works everywhere; the Artifacts page has its own drop zone, `artifacts.mjs:666`), so no capability depends on the pointer (`PRESENCE_ARCHITECTURE.md` §2.4 rule 2) |
| Pen (stylus) | `pointerType === 'pen'` in pointer events | see §1.5 |
| Keyboard | cannot be detected | shortcuts (Ctrl/Cmd+K, `/`, `g p`, `?`) always work on every class |
| On-screen keyboard | `visualViewport` (§3.6) | phone only: the entity shrinks so the composer stays visible |
| Reduced motion | `(prefers-reduced-motion: reduce)` and the entity's own setting | §6.7 |
| More contrast | `(prefers-contrast: more)` | §6.8 |
| Forced colours | `(forced-colors: active)` | §6.9 |

### 1.3 What the class must never do

- **Never read the browser's name.** No `navigator.userAgent`, `navigator.userAgentData` or `navigator.platform` in
  `shell.mjs`, `stage.mjs`, `destinations.mjs`, `ask.mjs` or `shell.css`-driven code. (The one exception is the
  shortcut label "⌘" against "Ctrl", which may read `navigator.platform` for the label text only.)
- **Never decide permissions.** What a page may show comes from which app it is (console or Pocket) and from the
  server's authorisation, exactly as today. `destinations.mjs` filters destinations by app and by the owner-only flag,
  never by `data-device`, the viewport or a media query. The directive forbids it (§5.4: "Do not infer permissions,
  authorization or data access from device type or viewport dimensions").
- A desktop window made narrow gets the tablet or phone layout. That is intended: layout follows space. The input
  rules above still follow the real pointer.

### 1.4 Container queries

Some components live in boxes of different widths on the same screen. They size by their own box, not by the
window:

| Container | Declared on | Breakpoints | What changes |
|---|---|---|---|
| `header` (`container: header / inline-size`) | the app header | `(max-width: 479.98px)` | the attention chip shows its icon and count only (its words move to its accessible name) |
| `composer` (`container: composer / inline-size`) | the composer form | (no query since ASK-A) | the container stays named for its parts; nothing moves behind a "more options" disclosure (the console has none; owner's words of 2026-12-04, §3.5), so with a third slot the field keeps its 140 px floor |
| `workspace` (`container: workspace / inline-size`) | the Workspace content column | `(min-width: 720px)`, `(min-width: 1100px)` | presenters (5B) choose one or two columns (comparison, gallery) |
| table wrapper (exists) | `.tablewrap` (`console.css:109`) | `(max-width: 879.98px)` (`console.css:308`) | stacked labelled rows; kept as is |

### 1.5 Stylus, split screen and limited resources

**Stylus.** A pen is handled through the same pointer events as a finger or a mouse. Pressure and tilt are ignored:
no control does anything different with them. A pen that can hover (an iPad pencil, a Windows pen) matches
`(hover: hover)` and `(any-pointer: fine)` when the browser reports it so, and then gets the fine-pointer extras of
§1.2 (the tooltip, the "or drop a file here" words); nothing else changes. Swipes on sheets (§5.3) accept
`pointerType` `touch` and `pen` alike. No capability depends on the pen.

**Split screen.** A tablet showing two apps side by side gives the page a narrower window, and the class follows the
width (§1.1): an 820×1180 iPad at half width (about 507×1180) is a phone; a 1180×820 iPad at half width (about
585×820) is a phone; at two thirds (about 780×820) it is a tablet. Nothing else is needed; the menu and every control
stay the same. Test: §8, "split screen".

**Limited resources.** The redesign adds no work while the page cannot be seen, and keeps what the entity already
does:
- a hidden tab stops the frame loop (`presence/web/presence.mjs:134-135`, `visibilitychange`), and a figure scrolled
  off screen pauses it (`:137-144`, `IntersectionObserver`);
- on battery below 20 % and not charging the loop is capped at 30 frames a second (`presence.mjs:150-153`);
- reduced motion stops the loop and draws still frames (§6.7);
- the composer's status poll runs only while a task it started is active and the page is visible
  (`PRESENCE_ARCHITECTURE.md` §7.3);
- the move between hosts is instant while the page is hidden (§6.6).

Battery use cannot be measured in the test browser; the review package says so (plan, risk 8).

---------------------------------------------------------------------------------------------------------------------

## 2. Entity size tokens and the arithmetic

**In plain words.** The entity's size is worked out from the width and the height of the screen, then capped so that
the header, the state word, the line under it and the ask box always fit below it. On all eight test screens the
result lands inside the owner's range. Size means the width of the square the entity is drawn in (for tests: the
width of `svg.pc-svg`, as `tests/e2e/test_ui_matrix.py:40-42` measures it today). On every view where you ask,
research or read an answer the entity stays large; only management pages show it small in the header.

### 2.1 Today

`--stage-size` is `clamp(148px, 42vw, 212px)` on phones, 216 px from 600 px, 232 px from 1200 px and 272 px from
1800 px (`src/neuroscifi/presence/web/ui.css:105-109`); 304 px on the console from 2200 px (`console/web/console.css:6`);
132 px on a phone held sideways (`pocket/web/style.css:7`). That is 132–304 px; the directive asks for 160–420 px. The
header entity is 40 px (`presence/web/theme.css:27`), the docked one beside a dialogue 72 px (`theme.css:68`), the
panel's 168 px (`theme.css:53`). The size classes are `indicator` ≤ 28, `compact` ≤ 64, `normal` ≤ 140 and
`expanded` above (`presence/web/contracts.mjs:31-41`); `normal` and `expanded` both draw every slot, so no new size
class is needed.

### 2.2 The tokens

| Token | Phone | Tablet | Desktop | Meaning |
|---|---|---|---|---|
| `--entity-target` | `clamp(160px, min(56vw, 30svh), 240px)` | `clamp(220px, min(40vw, 36svh), 320px)` | `clamp(260px, min(30vw, 42svh), 420px)` | the size the class wants, inside the directive's range |
| `--hero-fixed` | `196px` | `225px` | `240px` | the fixed heights around the entity in Presence mode (§2.3) |
| `--entity-floor` | `96px` | `96px` | `96px` | the smallest the hero may get on an extreme screen (400 % zoom, §7.4) |
| `--entity-hero` | `max(var(--entity-floor), min(var(--entity-target), calc(92svh - var(--hero-fixed) - var(--safe-t))))` | same | same | **the Presence-mode size** |
| `--entity-adjacent` | `clamp(96px, 13svh, 112px)` (upright: a band above the work; sideways: a column beside it) | upright `144px` (a strip above the work); sideways `clamp(160px, 24svh, 220px)` (a column) | `clamp(180px, 24svh, 240px)` (a column) | **the Workspace size** |
| `--entity-adjacent-kb` | `72px` | (not used) | (not used) | the Workspace size on a phone while the on-screen keyboard is open (§2.6) |
| `--adjacent-band-h` | `calc(var(--entity-adjacent) + 16px)` | upright: `calc(var(--entity-adjacent) + 16px)` | (not used) | the height of the band or strip that holds the entity above the work |
| `--entity-compact` | `40px` | `44px` | `48px` | the header size (Control mode and the locked page only; never a reading view, not even in full screen: owner decision O19 (b)) |
| `--stage-size` (legacy) | `var(--entity-hero)` | same | same | kept as an alias until 3B and 3C remove the old selectors (`ui.css:262`, `console.css:354`) |

`svh` (the small viewport height: the height with the browser's address bar showing) is used rather than `dvh` so the
entity does not resize while a phone's address bar slides away during scrolling. The `92svh` is `100svh` minus the
composer's bottom gap of `8svh` (§3.5).

### 2.3 Where `--hero-fixed` comes from

Presence mode stacks, from top to bottom: header, a flexible space, the entity, the state word, the line under it
(owner decision O3), a gap, the composer and the bottom gap. `--hero-fixed` is everything fixed except the entity and the bottom
gap:

| Part | Phone | Tablet | Desktop |
|---|---|---|---|
| header (`--header-h`, §4) | 56 | 60 | 64 |
| minimum space above the entity | 8 | 8 | 8 |
| entity → state word | 12 | 16 | 16 |
| state word (13 px small caps, line box) | 16 | 16 | 16 |
| state word → line | 4 | 8 | 8 |
| the line (`--fs-line` × 1.3: 18, 22, 24 px at most) | 24 | 29 | 32 |
| minimum line → composer | 24 | 32 | 40 |
| composer (`--composer-h`) | 52 | 56 | 56 |
| **total** | **196** | **225** | **240** |

The line's row is one line high. A sentence that wraps runs on below it, so nothing above the line moves, and it
never reaches the composer: the line shows as many lines as fit above it, cut with an ellipsis. On a phone held
sideways (§1.1) the room under the line is only a few pixels, so there the line is one line; the whole sentence always
stays in the accessible text (added in 3B's fix rounds).

### 2.4 The eight viewports (Presence, Workspace, compact)

Arithmetic for `--entity-hero`: `min(target, 92svh − fixed)`, then at least 96. Safe-area insets are 0 in the test
browser; on a real phone they are added to `--hero-fixed` (top) and to the bottom gap (bottom).

| Viewport | Class, orientation | Target: the clamp's middle term | Target | Room: 92svh − fixed | **Presence px** | Workspace px | Compact px |
|---|---|---|---|---|---|---|---|
| 320×568 | phone, portrait | min(56vw = 179.2, 30svh = 170.4) | 170.4 | 522.6 − 196 = 326.6 | **170** | clamp(96, 13svh = 73.8, 112) = **96** (band) | 40 |
| 390×844 | phone, portrait | min(218.4, 253.2) | 218.4 | 776.5 − 196 = 580.5 | **218** | clamp(96, 109.7, 112) = **110** (band) | 40 |
| 430×932 | phone, portrait | min(240.8, 279.6) → cap 240 | 240 | 857.4 − 196 = 661.4 | **240** | clamp(96, 121.2, 112) = **112** (band) | 40 |
| 820×1180 | tablet, portrait | min(40vw = 328, 36svh = 424.8) → cap 320 | 320 | 1085.6 − 225 = 860.6 | **320** | **144** (strip) | 44 |
| 1180×820 | tablet, landscape | min(472, 295.2) | 295.2 | 754.4 − 225 = 529.4 | **295** | clamp(160, 24svh = 196.8, 220) = **197** | 44 |
| 1440×900 | desktop | min(30vw = 432, 42svh = 378) | 378 | 828 − 240 = 588 | **378** | clamp(180, 24svh = 216, 240) = **216** | 48 |
| 1920×1080 | desktop | min(576, 453.6) → cap 420 | 420 | 993.6 − 240 = 753.6 | **420** | clamp(180, 259.2, 240) = **240** | 48 |
| 2560×1440 | desktop | min(768, 604.8) → cap 420 | 420 | 1324.8 − 240 = 1084.8 | **420** | clamp(180, 345.6, 240) = **240** | 48 |

Every Presence value is inside the directive's range: phone 170, 218 and 240 (range 160–240); tablet 320 and 295
(220–320); desktop 378, 420 and 420 (260–420).

Where the entity sits vertically: the entity, the state word and the line form one block, centred in the space
between the header and the composer. That reproduces the concept, which draws the entity's centre at 43 % of the
screen height on all three devices (desktop frame: centre y 140.6 in a frame from y 40 to 274; tablet 129.2 in 20–274;
phone 167.4 in 87–274). Worked: at 390×844 the space runs from 56 to 724.5 (the composer's top), the block is
218.4 + 12 + 16 + 4 + 24 = 274.4 px, so the entity's centre is at 56 + (668.5 − 274.4) / 2 + 109.2 = 362 px, or
42.9 %. At 1440×900: 42.4 %. At 820×1180: 43.2 %.

Size classes reached (`presence/web/contracts.mjs:31-41`: `compact` up to 64 px, `normal` up to 140, `expanded`
above): every Presence value, the tablet-upright strip (144) and every desktop or tablet-sideways Workspace value are
`expanded`; the phone band (96–112) and its keyboard size (72) are `normal`; the compact host (40–48) is `compact`. A
move between hosts that changes the class re-plans the scene and morphs (VISUAL_DESIGN_SYSTEM.md, "Sizes"). The
phone band keeps one class whether the keyboard is open or not, so typing never changes the drawing's detail.

**Which host each mode uses** (AD-1; `stage.mjs`, 4A). The host is the same on every class; only its layout differs:

| Mode | Desktop | Tablet | Phone |
|---|---|---|---|
| Presence | hero | hero | hero |
| Workspace | adjacent: a column beside the content | adjacent: sideways a column beside the content, upright a strip above it | adjacent: upright a band above the content, sideways a column beside it |
| Workspace, expanded to full screen | adjacent, unchanged (owner decision O19, default (b)) | adjacent, unchanged | adjacent, unchanged |
| Control | compact | compact | compact |

Rotating a device or resizing a window keeps the host and only changes its layout (band, strip or column) and its
size; when the size class changes the entity re-plans and morphs as above. Such a change is never animated as a move
between hosts. The first placement after loading is instant, never animated.

**Rotating keeps the reader's place.** When the device class or the orientation changes, the column of the work
re-flows and would otherwise jump. `stage.mjs` (4A builds it; 6B's touch e2e tests it) remembers, at the first resize event, the first block of
the work (a heading, a paragraph, a table row: a child of the item's body) whose top is at or below the top of the
work area, and its offset from that top; after the new layout (one `requestAnimationFrame` after the last resize
event) it scrolls the work so that block is at the same offset again, by setting the scroll container's position
(`scrollTop += block.top − areaTop − offset`), never smoothly. Browsers' own scroll anchoring
(`overflow-anchor`) keeps a place while content above it changes, not across a re-flow of the whole column, so it is
not enough by itself. Focus is never moved by this. Test: 6B's e2e at 820×1180 ↔ 1180×820 on a long report scrolled
to its middle: the remembered block's top is within 8 px of its old offset after each rotation, and the focused
element is unchanged.

### 2.5 The smallest phone (320×568)

Without the keyboard: 56 (header) + 8 + **170** (entity) + 12 + 16 (state word) + 4 + 24 (one line) + 24 + 52
(composer) + 45 (bottom gap: 8svh = 45.4) = 411 px of 568. 157 px are left as space around the block. The line at
18 px is "What shall we explore?": 22 characters at about 9 px each, 198 px, on one line in the 288 px column.

With the on-screen keyboard open (§3.6): the line under the entity is hidden, the state word stays, gaps shrink to
4 px, and the page is laid out in the visible part only. Keyboard reserve:
56 (header) + 4 + 4 + 16 (state word) + 4 + 52 (composer) + 8 (above the keyboard) = **144 px**.

| Keyboard height (with its suggestion row) | Visible height `--vvh` | Room: vvh − 144 | Entity: max(96, min(170.4, room)) |
|---|---|---|---|
| 260 px (typical 320-px-wide keyboard) | 308 | 164 | **164** (inside 160–240) |
| 300 px (keyboard plus Safari's 44 px form bar) | 268 | 124 | **124** (below the range) |
| 380 px (extreme) | 188 | 44 | **96** (floor; the page scrolls by 52 px) |

**A phone held sideways with the keyboard open.** The keyboard takes most of the height: at 844×390 a sideways
keyboard is about 200-240 px tall, leaving a visible height `--vvh` of about 150-190 px; at 568×320 less still.
Presence needs the 144 px keyboard reserve plus the 96 px floor, 240 px, so it cannot fit:

| Viewport, sideways | Keyboard | `--vvh` | Room: vvh − 144 | What happens |
|---|---|---|---|---|
| 844×390 | 200 px | 190 | 46 | below the floor: the rule below |
| 844×390 | 240 px | 150 | 6 | below the floor: the rule below |
| 568×320 | 190 px | 130 | −14 | below the floor: the rule below |

Rule (the same as the upright extreme case): while the keyboard is open and `--vvh` − 144 is below the 96 px floor,
the entity keeps the floor (96 px) and the view scrolls. The composer stays fixed 8 px above the keyboard, so the
field and Send are always on screen; the entity and the state word sit above it in the scrolled view, one short
scroll up. The entity is never hidden and never moved into the header. In Workspace held sideways the entity is in
its column beside the work (§2.6), which does not take height, so only the column's own scroll is affected.

Said plainly: on the smallest phone, with the keyboard open, the entity stays at about 164 px with a common keyboard
and drops to about 124 px when Safari adds its form bar. On a phone held sideways, the keyboard leaves too little
height for the entity and the composer together: the composer stays above the keyboard, and the entity is one short
scroll up. The directive allows this: it calls the sizes "design
targets, not rigid dimensions" and asks the phone size to adapt "to viewport height and keyboard presence" (§5.3,
§5.4). The entity is never hidden, and the state word and the composer always stay on screen.

### 2.6 The phone in Workspace mode: the band above the work

On a phone held upright, Workspace (a report, research history, questions, something made) puts the entity in a
band directly under the header, with its state word and the request's state beside it. The band is
`position: sticky` under the header, so the entity stays in view while the work scrolls beneath it. Sideways, the
band becomes a column beside the work (`--entity-col` = `--entity-adjacent` + 32 px), as on a tablet held sideways.

Arithmetic on `#research`, the fullest case (the composer is fixed at the bottom for a follow-up; `#questions` and
`#artifacts` have no composer and gain its 52 px and the bottom gap). "Content" is the visible height between the
band's bottom edge and the composer's top edge, where the work scrolls:

| Viewport | Entity `--entity-adjacent` | Band `--adjacent-band-h` | Header + band + composer + bottom gap | **Content** |
|---|---|---|---|---|
| 320×568 | 96 | 112 | 56 + 112 + 52 + 45.4 = 265.4 | **303 px** (about 11 lines of 26 px) |
| 390×844 | 109.7 → 110 | 125.7 | 56 + 125.7 + 52 + 67.5 = 301.2 | **543 px** |
| 430×932 | 112 | 128 | 56 + 128 + 52 + 74.6 = 310.6 | **621 px** |

**With the on-screen keyboard open** (typing a follow-up; §3.6 detects it): the band's entity uses
`--entity-adjacent-kb` (72 px, band 88), the composer sits 8 px above the keyboard, and the visible height `--vvh` is
the window's height minus the keyboard. Content = `--vvh` − 56 (header) − 88 (band) − 52 (composer) − 8 = `--vvh` − 204:

| Viewport | Keyboard 260 px | Keyboard 300 px (with a form bar) | Keyboard 380 px (extreme) |
|---|---|---|---|
| 320×568 | vvh 308 → **104 px** | vvh 268 → **64 px** | vvh 188 → **−16**: the band stops being sticky (below) |
| 390×844 | | vvh 544 → **340 px** | vvh 464 → **260 px** |
| 430×932 | | vvh 632 → **428 px** | vvh 552 → **348 px** |

Rule for the extreme case: while the keyboard is open and `--vvh` − 204 is below 64 px, the band is no longer sticky.
It scrolls with the work, at the top of it, and the visible area under the header is `--vvh` − 116 (72 px at a
380 px keyboard on the smallest phone). The entity is never removed and never moved into the header; the person's
own scrolling is what takes it out of view in that one case. Said plainly: on the smallest phone with a very tall
keyboard, the report shows about three lines at a time while you type.

The same holds on Pocket without the keyboard when the ask box leaves under 8rem of work between the band and the box
(two lines of controls at the person's text size; LIVING S1 follow-up): on a 320×568 phone at 200 % text the box takes
303 px and 97 px are left, less than a wrapped control (98 px). The band then scrolls with the work at its top and
the scroll padding leaves it out (`pocket/web/style.css`, from `--ask-h` and `--vvh`), so every control can be brought
whole into view above the box. At 100 % text, and on larger phones at 200 %, the band sticks as before.

Why 72 px with the keyboard: it is the largest size that leaves at least 64 px of work visible with a 300 px keyboard
on the smallest phone, and it stays in the `normal` size class with the 96–112 px band, so typing never changes the
drawing's detail. The resize is not animated (it is a resize, not a move between hosts).

---------------------------------------------------------------------------------------------------------------------

## 3. Layouts per mode and device

**In plain words.** Presence is the entity in the middle with its words under it and the ask box below, and nothing
else on screen but the header. Workspace makes room for content: on a desktop the content goes beside the entity; on
a tablet beside it when held sideways and below it when upright; on a phone the entity stays in a band above the
content, smaller than on the start page but still large. Control pages are management pages with the small entity in
the header.

Box sizes below are in CSS pixels. `G` is the page gutter: 16 px on phones, 24 px from 600 px, 28 px from 1200 px
(`ui.css:101,107-108`, kept).

### 3.1 Presence mode

Nothing else is persistent: no sidebar, no cards, no headings, no tabs (§2, §4.1). The attention chip shows only
while something needs the owner.

Desktop (1440×900):

```
┌──────────────────────────────────────────────────────────────────────────────────────┐ 0
│ [emblem 36]                                              (attention chip)  [menu ≡] │ header 64
├──────────────────────────────────────────────────────────────────────────────────────┤ 64
│                                                                                      │
│                                     ┌────────────┐                                   │ entity top 193
│                                     │   entity   │ 378 × 378                         │ centre at 42 %
│                                     └────────────┘                                   │
│                                        PRESENT          state word, 13 px small caps │
│                                 What shall we explore?  the line, 23 px              │
│                                                                                      │
│                 ╭──────────────────────────────────────────────────────╮             │ composer top 772
│                 │ [+]  Ask anything…                            [🎙/➤] │ 720 × 56    │ radius 18
│                 ╰──────────────────────────────────────────────────────╯             │
│                                                                                      │ bottom gap 72 (8svh)
└──────────────────────────────────────────────────────────────────────────────────────┘ 900
```

Tablet portrait (820×1180): the same column, entity 320, composer `min(100% − 2G, 640px)` = 640 × 56, bottom gap 94.
Tablet landscape (1180×820): entity 295, composer 640 × 56, bottom gap 66.

Phone (390×844):

```
┌──────────────────────────────────┐ 0 (+ safe area top)
│ [emblem 28]      (chip) [menu ≡] │ header 56
├──────────────────────────────────┤
│                                  │
│          ┌──────────┐            │
│          │  entity  │ 218 × 218  │ centre at 43 %
│          └──────────┘            │
│            PRESENT               │
│      What shall we explore?      │
│                                  │
│ ╭──────────────────────────────╮ │ composer 358 × 52, radius 20
│ │ [+] Ask anything…     [🎙/➤] │ │ thumb zone
│ ╰──────────────────────────────╯ │
│                                  │ bottom gap max(safe-b + 16, 8svh) = 67.5
└──────────────────────────────────┘ 844
```

On a phone held sideways (e.g. 844×390) the same stack is used: entity 160, room 92svh − 196 = 162.8, so it fits
without scrolling.

### 3.2 Workspace mode

The content's own layout (reading, wide, gallery, audio, graph, comparison) is the presenter's (5B). This section
fixes only the frame around it.

Desktop (1440×900): two columns inside `--workspace-max` (1680 px), centred.

```
┌──────────────────────────────────────────────────────────────────────────────────────┐
│ [emblem 36]                                              (attention chip)  [menu ≡] │ 64
├──────────────┬───────────────────────────────────────────────────────────────────────┤
│  ┌────────┐  │  content column: 1440 − 2×28 − 264 − 32 = 1088 px wide                 │
│  │ entity │  │  ┌──────────────────────────────────────┐                             │
│  │  216   │  │  │ reading kinds: max 68ch (`--measure`) │  wide kinds use all 1088 px │
│  └────────┘  │  │ centred in the column                 │                             │
│   READING    │  └──────────────────────────────────────┘                             │
│  step 2 of 4 │                                                                       │
│ sticky column│  ╭────────────────────────────────────╮ follow-up composer, sticky    │
│ 264 = 216+48 │  │ Ask a follow-up…                   │ to the column's bottom, 16 px  │
│              │  ╰────────────────────────────────────╯ width = the reading width      │
└──────────────┴───────────────────────────────────────────────────────────────────────┘
```

The entity column (`--entity-col` = `--entity-adjacent` + 48) is `position: sticky; top: calc(var(--header-h) +
16px)`, like today's wide stage (`console.css:352-355`). Columns are not animated in width; only the entity moves
(§6.6) and the content fades in.

Tablet landscape (1180×820): the same two columns: entity column 197 + 32 = 229 px, gap 24, content
1180 − 48 − 229 − 24 = 879 px.

Tablet portrait (820×1180): stacked.

```
┌──────────────────────────────────────┐
│ [emblem 32]        (chip)   [menu ≡] │ 60
├──────────────────────────────────────┤
│ ┌────────┐  READING                  │ presence strip, 160 high, sticky under the header
│ │  144   │  step 2 of 4 · Reading…   │ state word and request state beside the entity
│ └────────┘                           │
├──────────────────────────────────────┤
│ content, full width: 820 − 48 = 772  │
│ (reading kinds still max 68ch)       │
│                                      │
│ ╭──────────────────────────────────╮ │ composer at the bottom, sticky
│ ╰──────────────────────────────────╯ │
└──────────────────────────────────────┘
```

Phone upright (390×844): the entity in a band under the header (§2.6); the content full width below it. The
header's compact host is empty.

```
┌──────────────────────────────────┐
│ [emblem 28]      (chip) [menu ≡] │ header 56
├──────────────────────────────────┤
│ ┌───────┐  READING               │ presence band, 126 high, sticky under the header
│ │  110  │  step 2 of 4           │ state word and request state beside the entity
│ └───────┘                        │
├──────────────────────────────────┤
│ content, full width 390 − 32     │ 543 px visible between the band
│ (reading kinds still max 68ch)   │ and the composer
│                                  │
│ ╭──────────────────────────────╮ │ composer fixed above the bottom gap
│ ╰──────────────────────────────╯ │
└──────────────────────────────────┘
```

Phone sideways (844×390): a column beside the content, entity 96 (13svh = 50.7, so the floor), column 128 px; the
content is 844 − 2×16 − 128 − 16 = 668 px wide.

Expanded workspace (the "full screen" of §4.2 and §9; owner decision O19, default (b)): the entity stays in its
adjacent host at the same size (the band, the strip or the column), so expanding is not a move between hosts. What
steps aside is everything else of the work view: the follow-up composer, a second pane and the item lists. The item
takes all the rest. Arithmetic: on the smallest phone the item gets 568 − 56 (header) − 112 (band) = **400 px** of
height against 303 px in the normal view; at 1440×900 the column stays 264 px and the item is 1440 − 2×28 − 264 − 32
= 1088 px wide, as before, and 900 − 64 = 836 px tall instead of the space above the composer. So (b) fits on every
class, and no reading view ever puts the entity in the header (S1). "Collapse" returns to the layout above.

**Two panes side by side** (directive §4.2 "rearranging", §9 "side-by-side comparison"; package 6A). The smallest
version that is real: any item open in Workspace (a report, something made, a knowledge item, a graph) has an "Open
beside" action in its details. It puts a second item next to the first. Each pane has "Swap" (exchange the two) and
"Close pane". The work area's container query decides the layout, never the control: from 1100 px of work-area width
(desktops, and tablets held sideways when expanded) the two panes stand side by side, each at least 480 px wide; below
that they stack, the second under the first. The action exists on every class. Which items are open beside each
other is kept in the page's memory only, like every workspace selection (ADR-102): the address names the first pane,
and a reload shows only it. Nothing more is built: no free dragging of panes, no more than two.

### 3.3 Control mode

Management pages (System, Mind, the old views). The entity is in the header's compact host on every class. The
page is one column, `max-width: var(--content-max)` (1280 px; 1600 px from 1800 px wide), centred; prose inside it
keeps `--measure` (68ch). Tables keep their scroll wrappers and stacking (`console.css:308-323`). The composer is not
shown; the emblem returns to Presence.

Inspectors and drawers (§4.3: "contextual drawers, expandable inspectors"):

| Class | Inspector |
|---|---|
| desktop, width ≥ 1440 | a docked drawer on the right, `--drawer-w` 400 px; the page column narrows; no scrim, not modal; Esc closes it and returns focus |
| desktop 1200–1439, tablet | a side sheet from the right (§5), modal, with a scrim |
| phone | a bottom sheet (§5) |

Short inspectors that are only "show more" stay `<details>` in the page (5E).

### 3.4 Safe areas

Today's tokens `--safe-t/-r/-b/-l` (`ui.css:99-100`) are kept, and every page uses `viewport-fit=cover`
(`console/web/index.html:2`, `pocket/web/index.html:2`).

| Element | Inset rule |
|---|---|
| header | `padding-top: var(--safe-t)` above its `--header-h`; left and right padding `max(G, var(--safe-l))`, `max(G, var(--safe-r))` |
| composer | bottom gap `max(calc(var(--safe-b) + 16px), 8svh)`; sideways phones add `--safe-l/-r` to its side margins |
| bottom sheet | `padding-bottom: calc(var(--safe-b) + 16px)` |
| side sheet | `padding-top: calc(var(--safe-t) + 16px)`, `padding-right: max(16px, var(--safe-r))` |
| anchored menu panel | inside the viewport by at least 8 px plus the insets |
| toast | `bottom: calc(var(--safe-b) + 16px)` (`ui.css:245`, kept); on phones it sits above the composer |

### 3.5 The composer's place

| Class | Where | Width | Height | Radius |
|---|---|---|---|---|
| phone | on a dock fixed at the bottom of the screen: the screen's width in Presence, the content's width in Workspace (a phone held sideways too) | `100% − 2G` (288 / 358 / 398 px) | 52 (grows to 6 lines, at most 40svh, then scrolls) | 20 |
| tablet | beneath the entity block, on a dock fixed at the bottom above its gap (Presence); the content's width, fixed at the bottom (Workspace) | `min(100% − 2G, 640px)` | 56 | 18 |
| desktop | beneath the entity block, on a dock fixed at the bottom above its gap (Presence); the content column's width, fixed at the bottom (Workspace) | `min(100% − 2G, 720px)` | 56 | 18 |

**Its controls and their slots** (ASK-A, from the owner's words of 2026-12-04: "make sure the ask box is much more
simplied in all versions, include a microphone icon for switching to/from voice mode. And make it all less clunky and
the 'kind of research' selector should be removed and the model/system should automate and select automatically").
At rest the composer is one rounded field (the pill) holding the text field and, on the right, the **microphone**
(5C's `mountTalk`, the switch to and from voice mode) and **Send**, in that order, always, at fixed places and widths:
nothing in the row moves when text comes or goes (ASK-A fix round 1, R1: before it, Send appearing slid the
microphone 44 px, so a finger aimed at the microphone landed on Send). While the field is empty Send is its arrow
alone, in the muted ink (6:1 and more on the pill, light and dark), without its disc, and `aria-disabled` (not
`disabled`): a tap says what Enter says; the disc, in the ink, comes with text (fix round 2, S1: a grey disc read as
a broken button). Each is a 44 px slot (drawn discs 36). There is no kind
of research: every question is sent as the automatic choice. **More** (`+`, on the left) exists only where the page
gives it content; no page gives it any: the console has none, and Pocket's Dictate folds into the microphone icon
(owner decision O18, answered under ASK-ANSWERS: "Should fold into the microphone icon and be same layout/design to
console for conformity in UI across devices"). **Attach** is not built in the
console's ask box: uploads stay on the Artifacts page (`#artifacts`); the component keeps a slot for it at the left of
the field, used by no page today. With the microphone and Send, the narrowest composer (288 px at 320×568) keeps the
field 288 − 2 × 44 − 2 × 8 (padding) = **184 px**; with a third slot (More, which no page gives today) **140 px**, the
field's floor.
The microphone is also always in the menu (Voice).

**What it holds, and nothing more.** The field and its button slots at rest; nothing else, and no space kept for
anything. **Above** the pill, only while it is true: the count (from 80 % of a limit, in today's words), one state
line (today's sentence for a real state, with the actions it offers), and, after the console's privacy refusal and
while that refusal is open, the box "Send these details to search providers anyway". No visible label (the field's
accessible name is each app's label), no hint, no "why Send cannot be pressed" line. The privacy sentence is not in
the composer and no space is kept for it: it is on the settings page of each app (the console's `#privacy`, Pocket's
`#spark`; `PRESENCE_ARCHITECTURE.md` §7.1, owner decision O27), so the heights above are the pill's whole height at
rest on every class.

**Nothing moves because of it** (ASK-A fix round 1, measured before it at 390×844: the pill jumped up 125 px when a
state showed, the entity moved 62 px, page text showed around the box on Research and its footer was hidden behind
it; "Type instead" was 1291 px below the first screen):
- **R2. The pill never moves.** The state (the line with its actions, the count, the "send anyway" box) opens above
  the pill, the pill's width, joined to it as one opaque surface (`--surface`, the pill's own edge; its lower edge
  behind the pill's rounded top corners, and that lower edge holds no content: what scrolls ends at the pill's real
  top edge, whatever the field's height; fix round 2, M2, measured before it at 360×640: the "send anyway" box was
  behind the pill). It grows upward, up to 8 px under the header, lying over the entity (opaque) if it must (M3:
  before it, 57 px for a 127 px refusal at 844×390, and under the header on Research); only when it is taller than
  that does it keep a `max-block-size` and scroll inside itself, from its first line, its actions with it, and a
  control in it that takes the focus is brought fully into view. A state never takes room from the field (fix round
  3, N4, measured before it at 360×640: a three-line question showed one and a half lines in a 52 px pill after the
  privacy refusal): the field's height with a question is the same with and without a state.
- **R3. The entity never moves or changes size because of the ask box.** The hero's place on Presence is computed
  from the pill at rest (`--composer-h` and the bottom gap), never from the box's real height. The field's growth
  while typing (6 lines / 40svh) stops at the bottom of the entity's word (the page gives the box that limit,
  `top().field`, and `ask.mjs` `fit()` caps it by that room; the field then scrolls inside; the room is computed
  again when the entity's word changes size). Empty, the field is one line whatever the font: its placeholder never
  wraps and is cut with an ellipsis (fix round 3, N1: with a wider font the box at rest was 72 px at 360×640). A state
  may lie over the entity (R2, M3); the entity stays where it is and as large. The line under the entity keeps its
  own rule (`presence/web/line.mjs` clamps it above the composer).
- **R4. The box stands on a dock.** A band of the page's background at the bottom of the screen, so nothing of the
  page shows around or through it: in Presence it is fixed, the screen's width, with no edge (at rest it looks as the
  pill alone); in Workspace it is fixed at the bottom of the screen on every class, the pill the content column's
  width, the dock reaching past it to the screen's edges or to the entity's column beside the work (the console gives
  its insets and padding; fix round 3, N5: before it the cards' shadows showed beside the dock), with a 1 px `--line`
  edge on top, so it never overlaps the entity beside the page. The pill is at the same place wherever the page is
  scrolled, its very end included (fix round 2, M4: a sticky dock was pushed up by the footer, the pill at 582 instead
  of 724.5 at 390×844); the page ends the dock's height and 8 px below its footer, so its last card and the footer
  scroll clear above the dock by a real margin (fix round 3, N3), and a page at its end stays at its end when the dock
  grows (N2). Its real height, the dock included, is `--ask-h` (scroll padding, WCAG 2.4.11). While a state shows it
  lies over the entity's band by its own z-index (`--z-header`), not by document order (N7 g).
- **R5. "Type instead" is in the first screen.** On the Voice page it stands on a dock like it, fixed at the bottom of
  the screen, at the same place wherever the page is scrolled (fix round 3, N7 k), the page's end clearing it (no
  taller than the button with 8 px above and below, and the safe-area inset: fix round 2, S2), its end
  edge where the pill's icons end, as a button with the keyboard icon and the visible words "Type
  instead"; the page's own content scrolls clear of it. Its behaviour is unchanged (`PRESENCE_ARCHITECTURE.md` §7.3).

**Pocket** (package ASK-B) has the same box (`PRESENCE_ARCHITECTURE.md` §7.1), on Presence and Research, and the
rules above. Measured in Chromium, light and dark alike (`tests/e2e/test_pocket_composer_e2e.py`), the pill is 52 px
on a phone and 56 on a tablet at rest and with a state line, where it does not move: its top at 470.6 (320×568), 536.8
(360×640), 724.5 (390×844), 805.5 (430×932), 1029.6 (820×1180), 698.4 (1180×820), 306.8 (844×390), and at 200 % zoom
336.2 (390×422) and 316.0 (640×400); with six lines the field stops at six lines or 40svh (160 px, 81 to 96 px where
the entity's word is the limit sideways and zoomed) and scrolls. So Presence's hero is centred as §2.4 says (42.9 %
of the height at 390×844, 43.2 % at 820×1180) and Presence fits a phone held sideways without scrolling. It has
the console's layout (ASK-ANSWERS): no More; its microphone icon switches to voice mode while the paired Spark offers
voice, else dictates into the field where the phone dictates on the device, else is not shown. Where the box cannot send (not paired, or research off on the Spark) it is not shown, and the page's
note (`#researchnote`) stands in its place above the bottom gap, saying why. "Type instead" is on Pocket's Voice page
on its own dock, as R5 says. With the on-screen keyboard open, `ask.mjs` writes `--vvh` and `--vv-top` and
`data-keyboard="open"` (§3.6 steps 1-3 and 5) and the box stands 8 px above the keyboard; the rest of step 4 (Presence's
root fixed, the line hidden, the 4 px gaps) is 6B's and not done.

**The thread** (LIVING S1, owner decision `LIVING-ANSWERS` 3 and 4, ADR-115; `PRESENCE_ARCHITECTURE.md` §7.3). While
the box follows the page's focus task, its state is one quiet line, on every class the same: the sentence, the step
("2 of 4", tabular figures), the marks (6 px discs, 3 px apart, one per page so far up to 8, then "+n"; the room of
all 8 and "+n" is kept while a stage runs, so a new mark shifts nothing), "Details", and the task's actions, Cancel
last. It replaces the console report's status badge and stage pills and Pocket's stage line, its second "Cancel
research" and its "Who drives this research" box. Every action and "Details" is at least `--control-h` (44 px) high.
The line wraps, never scrolls sideways: at 320 px and at 200 % text the sentence takes its own line and the step,
marks, "Details" and actions the next. With the keyboard open the state stands on the pill above the keyboard (the
rules above), so Cancel stays on screen at 320×568 with the keyboard's height taken away; the actions stay at the
lower edge of the part that scrolls (sticky, on the state's surface) while a long sentence or the details scroll above
them. When the line in two rows would make the ask box cover more than 40 % of the visible height (ask.mjs
`COMPACT_SHARE`, measured on the laid-out box: a phone held sideways, the keyboard open, large text on any screen) the
line is one row: the sentence clipped with an ellipsis (its whole text first in the details), the step, "Details" and
the actions, Cancel last; the page marks leave the row, their count whole in the details. That row and the pill are
the floor: where even they cover more than 40 % (320×568 at 200 % text: 53 %) the box is that floor. When the actions no longer
share that row all but Accept and the last are in the details, so Cancel stays whole on screen, one Shift+Tab from the
field. In every mode an offered hand-off keeps its whole sentence and "Accept hand-off" on the line. Reading and Tab
order: the sentence, the step, "Details", the details it opens, the actions. The details open in place inside the
part that scrolls (on a phone the state is then a sheet on the pill, capped under the header as M3 says), never inside
the entity's band; a hairline (`--line`) above and under them. No colour: the inks only (stage marks by
shape: a filled disc done, a filled ring in progress, an empty ring not reached); hue stays for the warning and danger
tones of the sentence.

From the concept: the composer's radius is a third of its height on desktop and tablet (rx 9 on a 27-unit box) and
37.5 % on the phone (rx 6 on 16), hence 18 px and 20 px. The concept draws it at 80 % of the frame's width on all
three devices; this spec departs twice: on the phone it is 92 % (16 px gutters), so the text field is wider at
320 px; on the desktop it stops at 720 px (50 % at 1440), because §5.1 says "avoid unnecessarily stretching text and
content across wide displays". The text inside is at least 16 px (`--fs-md`), which also stops iOS from zooming the
page when the field gets focus.

### 3.6 The phone keyboard (`visualViewport`)

Owned by 6B (`shell.mjs`/`ask.mjs`). The browser's layout does not shrink when the on-screen keyboard opens (iOS
always; Android Chrome by default since version 108). Only `window.visualViewport` shrinks.

1. Listen to `visualViewport` `resize` and `scroll` (events, not polling); coalesce into one `requestAnimationFrame`.
2. Write `--vvh` (`visualViewport.height` in px) and `--vv-top` (`visualViewport.offsetTop`) on `<html>` through
   `style.setProperty` (CSSOM: allowed under the CSP; never `setAttribute('style')`).
3. The keyboard counts as open when `innerHeight − visualViewport.height > 150` (address-bar changes are 50–100 px)
   and a text field inside the composer has focus. Set `html[data-keyboard="open"]`.
4. While open, on phones: the Presence view's root becomes `position: fixed; inset-inline: 0; top: var(--vv-top);
   height: var(--vvh)`; the line under the entity is hidden (`hidden` from layout, still in the live region's text);
   gaps go to 4 px; `--entity-hero` uses `var(--vvh) - 144px` in place of `92svh - var(--hero-fixed)` (§2.5); the
   composer sits 8 px above the keyboard.
5. On close, remove the attribute. The entity's size change is not animated (it is a resize, not a host move); the
   entity's own physics re-plans only if its size class changes.

Workspace on phones keeps the content scrollable and the composer 8 px above the keyboard by the same `--vvh`; the
band's entity uses `--entity-adjacent-kb` while the keyboard is open (§2.6).

### 3.7 One-handed reach (phones)

On a 390×844 phone held in one hand, the bottom 40 % (y > 506) is easy to reach, the middle is reachable, and the top
25 % (y < 211) is a stretch. Rules:

- Everything used often sits in the bottom 40 %: the composer, voice, send, the menu's and sheets' items (they open
  as bottom sheets, so their items land low).
- The entity sits in the middle (centre at 43 %), where it can be seen and tapped (its panel opens as a bottom sheet:
  `theme.css:73` today).
- Only infrequent controls sit at the top: the emblem (back to Presence) and the menu button, as the concept draws
  them (open point 2 in §9 offers a lower menu button).
- Gestures are extras, never the only way (§5.3: "gesture-enhanced, but not gesture-exclusive").

### 3.8 Ultrawide screens

| Mode | At 1920×1080 | At 2560×1440 |
|---|---|---|
| Presence | entity 420, composer 720, everything centred; side space is empty by design | the same; nothing grows past 420 / 720 |
| Workspace | `--workspace-max` 1680: entity column 288, content 1360; reading text 68ch | 1680 centred, 440 px of empty space each side |
| Control | `--content-max` 1600 | 1600 centred |

No line of running text is longer than 75 characters on any width (6A's test); `--measure` is 68ch.

---------------------------------------------------------------------------------------------------------------------

## 4. The header

**In plain words.** The header holds the brain emblem on the left (it takes you back to Presence), a small chip on
the right only while something needs you, and the menu button. Nothing else: no wordmark, no "Owner console" text,
no instance details (those move to System › Status, the page at `#overview`).

Today: the console header is 64 px tall with the wordmark, "Owner console" and an instance `<dl class="meta">`
(`console.css:15-19`, `console/web/index.html:5-13`); Pocket's is 60 px with the wordmark and the pairing state
(`pocket/web/style.css:17-25`). The wordmark is 32 px tall, 28 px on phones (`theme.css:79-80`). The directive's header
correction replaces all of this with the emblem alone. It happens in two steps:
- **Package 2D-build (identity refinement, before Phase 3, on today's layout)** replaces exactly two things: the
  header's wordmark block, and the header's descriptive brand text ("Owner console" in the console's brandline;
  it stays in the tab title, the footer and the locked page). Both become the emblem link, which points to
  `#overview` in the console and to the top of the page in Pocket. Everything else in the headers stays as it is
  today: the instance details `<dl>`, Pocket's link state, the header heights. In Pocket's 40 px header the link's
  box is 40 × 40 until 3B and 3C set the heights below; then 44 × 44.
- **3B and 3C** build the header of this section around that emblem: the heights, the chip, the menu button, the
  instance details moved to Status, and the emblem pointed at `#presence`.

**Which emblem** (the owner's answer **A2**, 2026-12-02, O1; ADR-099): the existing brain icon,
`docs/assets/brand/neuroscifi-icon.svg` (the same file as Pocket's app icon), the same drawing: every path and node
kept exactly. For the header's small sizes its lines are heavier (at 32 px: outline 1.5 px, folds 1 px, links 0.5 px
at 0.6 opacity, nodes 0.6 px in radius), which is optical sizing, not new geometry. The unchanged icon was measured
first: its lines are thinner than a pixel at these sizes and only 2-4 % of its drawn pixels stand out on the light
page; A2 reaches 36-52 % (light) and 44-51 % (dark). It is drawn static (without the icon's travelling pulse) on a
transparent ground (the header correction's "crisp transparent SVG"), with the colours of §6.5. Files:
`docs/assets/brand/options/emblem-option-a2-{light,dark}.svg`, promoted to the header emblem by 2D-build through
`scripts/brand/build_brand.py`. Nothing is added beside it: no wordmark, no "NeuroSF", no caption (the identity
standard, `docs/ui/BRAND_IDENTITY.md`).

**Where its tokens live.** One marked emblem block in `presence/web/theme.css`, written by 2D-build: the `--em-*`
colours for both themes, `--emblem-size` (28 / 32 / 36 per device class, §1.1), `--emblem-target`, and the link's box
and focus ring (§7.2). 3A's `shell.css` uses these tokens and does not define them again.

| | Phone | Tablet | Desktop |
|---|---|---|---|
| `--header-h` (minimum height, plus `--safe-t`) | 56 | 60 | 64 |
| `--emblem-size` (the drawn emblem, square) | 28 | 32 | 36 |
| emblem button target (`--emblem-target`) | 44 × 44 (padding 8) | 44 × 44 (padding 6) | 44 × 44 (padding 4) |
| `--entity-compact` (when the entity is in the header) | 40 | 44 | 48 |
| menu button | 44 × 44, glyph 20 × 14 | same | same |
| attention chip | 44 tall target, 32 tall visible pill | same | same |

Layout, left to right: the emblem's drawn mark at `max(G, --safe-l)`, flush with the content edge (the headings start
there too), as 2D built it (`docs/ui/BRAND_IDENTITY.md`); its 44 × 44 target extends the padding (8 / 6 / 4) into the
gutter on the start side; the compact entity host, centred on the header's width; the attention chip; the menu button
at `max(G, --safe-r)` from the right. At 320 px: emblem mark 16–44 (its target 8–52), entity 140–180, chip and menu
208–304; nothing overlaps. (Corrected 2026-12-03 in 3B's second fix round: this line said "emblem button at
`max(G, --safe-l)`" and "emblem 16–60", which indented the mark 8 / 6 / 4 px from the headings; the owner's flush
construction stands.)

**Header surface.** Background `--bg` (the page colour), no shadow, no blur. In Presence there is no bottom line. In
Workspace and Control a 1 px `--line` bottom border appears once content has scrolled under the header: `shell.mjs`
sets `data-scrolled` from an `IntersectionObserver` on a 1 px marker at the top of `main` (no scroll listener).
The header is `position: sticky; top: 0`.

**Emblem link** (2D-build places it on today's header; 3B and 3C re-point it; 2B's generator supplies the SVG):

- the static emblem SVG inline (no `<style>`, no animation, classes only: AD-6), colours from `--em-*` (§6.5);
- one `<a href="#presence">` in both apps, accessible name exactly "NeuroSciFi" (`aria-label`; the official name,
  which the header correction asks for and the identity instruction keeps: "Do not remove semantic information simply
  because the visible interface no longer displays a wordmark"), accessible
  description "Back to Presence" (`aria-describedby` pointing at a visually hidden span, and the same words as its
  `title`, so a mouse user sees them on hover), no visible text; the markup is `PRESENCE_ARCHITECTURE.md` §6.1;
- the same size in every mode; never animated; never larger than the entity in any host (28/32/36 against at least
  40/44/48);
- focus ring §7.2 with a 12 px radius.

The concept draws the emblem relatively larger: about 0.17 of the entity's halo diameter on the desktop frame, 0.24 on
the tablet and 0.32 on the phone (it is a thumbnail sheet). This spec keeps the concept's trend, relatively larger on
smaller devices, at the directive's stated sizes: 36 / 378 = 0.10 at 1440×900, 32 / 320 = 0.10 at 820×1180,
28 / 218 = 0.13 at 390×844. That keeps "never visually compete with the central cognitive entity".

**Attention chip** (3B, 3C): shown only while one of the real states of `PRESENCE_ARCHITECTURE.md` §6.3 holds
(a pending question or approval, an active microphone, camera or sensing, the server stopped, writes paused, a
pairing problem, an observation to review); otherwise `hidden`. One chip at most; several reasons show a count.
While the menu is open, the same entries appear as the menu's first group, "Needs you", with the same actions
(§5.3), so stopping the microphone or sensing stays one step away.

| Reason | Ground / text / border | Glyph |
|---|---|---|
| waiting for the owner (questions, approvals) | `--surface-muted` / `--ink` / `--line-strong` | count ("?" while no number is known) |
| privacy-sensitive activity on (microphone, camera, sensing) | `--primary` / `--on-primary` / `--primary` (inverted graphite) | microphone or sensor glyph |
| offline | `--surface-muted` / `--ink-muted` / `--line-strong` | broken link |
| warning | `--warn-soft` / `--warn` / `--warn-line` | "!" |
| error, danger | `--danger-soft` / `--danger` / `--danger-line` | "!" |

The words are visible from a 480 px header width ("2 waiting", "Microphone on", "Offline"); below it, glyph and count
only, with the words in the accessible name. Nothing in the header overlaps: where the words would come within 8 px
of the entity centred in the header (header widths of about 480 to 700 px with the longer rows), the chip drops its
words the same way and keeps its glyph and count (added in 3B's second fix round). The chip's appearance is announced through the existing polite live
region. It never pulses or glows.

**Menu button**: three lines, 20 px wide, strokes 2 px, 6 px apart, `--ink-muted` (the concept's secondary ink),
accessible name "Menu", `aria-haspopup="dialog"`, `aria-expanded`. On hover-capable fine pointers a tooltip shows the
shortcut.

---------------------------------------------------------------------------------------------------------------------

## 5. Menu, sheets, drawers and dialogs

**In plain words.** The menu opens as a small panel under its button on a desktop, slides in from the right edge on
a tablet and rises from the bottom on a phone. It is one and the same menu each time. Anything that slides in can be
closed with its close button, the Escape key, a tap outside it, or a swipe, and the keyboard focus goes back to where
it was.

### 5.1 Sizes

| Surface | Desktop | Tablet | Phone |
|---|---|---|---|
| Menu (AD-3, one `<dialog>`) | anchored panel: `--menu-w` 360 px wide, `max-height: min(640px, 100svh − header − 32px)`, top = header bottom + 8, right edge = the menu button's right edge, radius `--r-lg` 16 | side sheet from the right: `--sheet-side-w` `min(400px, 85vw)`, full height, radius 24 on its two left corners | bottom sheet: full width, `max-height: var(--sheet-max-h)` (85svh), radius 24 on its two top corners |
| Inspector (Control) | docked drawer 400 px (≥ 1440 wide) or side sheet | side sheet | bottom sheet |
| Entity panel (status, facts) | anchored under the entity, 360 px (today `theme.css:50`) | same | bottom sheet (today `theme.css:73`) |
| Dialog (confirmation, consent) | centred, `min(92vw, 520px)`, radius 16, padding 24 (today `ui.css:242-244`, kept) | same | same; consent dialogs are never turned into sheets, so their whole text is visible at once |
| Toast | `ui.css:245-249`, kept | same | above the composer |

Surfaces: background `--surface`, a 1 px `--line` edge, `--shadow-3`; no blur, no transparency. Scrim `--scrim`
(`ui.css:36,71`: 42 % graphite in light, 60 % black in dark) behind side sheets, bottom sheets, dialogs and the
phone's entity panel. The anchored menu panel has a transparent backdrop that still catches outside clicks.

The bottom sheet carries a grab handle (36 × 4 px, radius 2, `--line-strong`, 8 px from the top, decorative and
hidden from assistive technology) in a 44 px tall drag area, and a close button (44 × 44) at the top right of its
heading row. It opens at its content's height, at most 85svh; longer content scrolls inside it with
`overscroll-behavior: contain`.

The entity's panel always ends inside the screen, with its last row (Close) in reach, whatever the text size:

- in the header it is as tall as the screen under the header allows and scrolls inside itself;
- under the large figure (Presence, Voice) the page brings it into view when it opens and stops 8 px clear of the
  screen's end;
- beside a Workspace page the entity's host is sticky, so the page cannot scroll the panel: the panel takes the room
  between its top and the screen's end and scrolls inside itself. `presence.mjs` measures that room when the panel
  opens, and while it is open when the window changes, the page scrolls, the entity's word wraps onto another line,
  or the host moves far enough to cut the panel at the screen's end. On a phone held sideways that room is about
  130 px of a 390 px screen: usable, not comfortable. Giving it the phone's bottom sheet there, as the table says
  for a phone, is open work for the validation pass.

### 5.2 Opening and closing

| Surface | Opens | Closes |
|---|---|---|
| anchored panel | opacity 0 → 1, `translateY(-4px)` → 0, scale 0.98 → 1: `--dur-fast` 160 ms, `--ease-out` | the reverse: 160 ms, `--ease-in` |
| side sheet | `translateX(100%)` → 0: `--dur-sheet` 280 ms, `--ease-out`; scrim opacity with it | `--dur-sheet-out` 200 ms, `--ease-in` |
| bottom sheet | `translateY(100%)` → 0: 280 ms, `--ease-out` | 200 ms, `--ease-in` |
| dialog | opacity and scale 0.98 → 1: 160 ms | 160 ms |
| any, under reduced motion | instantly | instantly |

Only `transform` and `opacity` are animated (no layout properties). An open or close that is interrupted reverses
from where it is.

### 5.3 Behaviour

- **One element.** The menu is one `<dialog>` opened with `showModal()`; CSS places it per class (§1.1). Native modal
  dialogs make the rest of the page inert, which is the focus trap; no hand-written trap.
- **The attention entries inside the menu.** The native modal dialog makes the header's chip unreachable while the
  menu is open. So whenever the chip is lit, the menu's first group is "Needs you", listing the chip's entries with
  their own actions ("Stop sensing", "Go to Questions"). This holds on every class: at the top of the anchored panel
  on a desktop, at the top of the side sheet on a tablet, and at the top of the bottom sheet on a phone. It is drawn
  from the same state as the chip (`setAttention`), so the two can never disagree.
- **Focus on open.** The menu: if it was opened by touch or pen (the `pointerdown` that preceded the button's
  activation had `pointerType` `touch` or `pen`), its heading (`#menuTitle`, "Menu", `tabindex="-1"`), so no
  on-screen keyboard rises over the sheet; if it was opened from the keyboard (Ctrl/Cmd+K, `/`, or Enter or Space on
  the menu button) or with a mouse, its search field. Tapping the search field focuses it as any field. A content
  sheet or inspector: its heading (`tabindex="-1"`). A confirmation dialog: its least destructive button.
- **Focus on close.** Back to the control that opened it. `shell.mjs` stores that element before opening and calls
  `focus()` on it after closing, rather than relying on browser differences. If that control has gone (its view
  changed), focus goes to `main`.
- **Esc** closes the top-most surface only (the dialog's `cancel` event). With nothing open, Esc in Workspace returns
  to Presence (5D).
- **Outside tap or click** closes the menu, sheets and inspectors; never a consent or confirmation dialog.
- **Swipe** (pointer events, 6B): a bottom sheet closes when dragged down by more than 33 % of its height or released
  faster than 0.6 px/ms; a side sheet when dragged right by more than 33 % of its width or at the same speed;
  otherwise it settles back in `--dur-base`. Dragging starts only in the handle area or the heading row
  (`touch-action: none` there only), so the content still scrolls. A visible close button is always present (WCAG
  2.5.7).
- **Back gesture** (Android): an open sheet adds one history entry with the same URL (`history.pushState`, no hash
  change); the browser's back closes the sheet. Closing it any other way removes the entry with `history.back()`.
- **Choosing a destination from a sheet: close first, then navigate.** Choosing an entry in the menu (or a link
  inside any sheet that changes the address) runs in this order: (1) close the sheet and remove its history entry
  with `history.back()`; (2) wait for that `popstate`; (3) only then set the new address. Navigating first would let
  the later `history.back()` undo the navigation. If no entry was pushed (the anchored panel on a desktop pushes
  none), step 2 is skipped. 6B's e2e checks that after choosing an entry, one press of back returns to the page the
  menu was opened on.
- **Scroll lock**: the page under a modal surface does not scroll (the `<dialog>` with `overflow: hidden` on `html`
  while open).

---------------------------------------------------------------------------------------------------------------------

## 6. Tokens

**In plain words.** A token is a named value (a colour, a size, a duration) that every page uses instead of writing
the value itself, so the light and dark themes and the accessibility settings change everything in one place. Today's
colours already equal the owner's palette; the redesign adds names for sizes, sheets, timings and the brain emblem.

### 6.1 Colour tokens (today's values, `ui.css:12-76`)

The directive's palette (§13) names five roles per theme. All ten values are exactly the values in `ui.css` today:

| Directive role | Token | Light (directive / `ui.css`) | Dark (directive / `ui.css`) | Equal |
|---|---|---|---|---|
| Background | `--bg` | `#F6F4F3` / `#F6F4F3` (`:15`) | `#121011` / `#121011` (`:50`) | yes |
| Primary surface | `--surface` | `#FFFFFF` / `#FFFFFF` (`:16`) | `#1A1719` / `#1A1719` (`:51`) | yes |
| Primary ink | `--ink` | `#1D191B` / `#1D191B` (`:21`) | `#EEE9EA` / `#EEE9EA` (`:56`) | yes |
| Secondary ink | `--ink-muted` | `#595155` / `#595155` (`:22`) | `#B5ABAF` / `#B5ABAF` (`:57`) | yes |
| Subtle borders | `--line` | `#E0DAD9` / `#E0DAD9` (`:19`) | `#302A2D` / `#302A2D` (`:54`) | yes |

The other interface tokens are derived from those five and are not in the directive. They stay:

| Token | Light | Dark | Use |
|---|---|---|---|
| `--surface-muted` | `#F0EDEC` | `#221F21` | table heads, hover, **the composer's fill** (the concept's 7.5 % ink tint composites to `#E6E4E3` / `#222021`; this is the nearest existing token, slightly off the page in the same direction) |
| `--surface-sunken` | `#E9E5E4` | `#0C0A0B` | meter tracks |
| `--line-strong` | `#8A8084` | `#7A7075` | control borders, **the composer's border**, chips |
| `--primary`, `--primary-hover`, `--on-primary` | `#1D191B`, `#3A3437`, `#FFFFFF` | `#EEE9EA`, `#D6D0D2`, `#141213` | primary actions, the send disc, the privacy chip |
| `--primary-soft`, `--primary-line` | `#ECE8E7`, `#BDB5B7` | `#2A2628`, `#554D51` | current menu item |
| `--link`, `--focus` | `#1D191B` | `#EEE9EA` | links (underlined), focus ring |
| `--accent` | `#595155` | `#C9C0C3` | counts |
| `--ok`, `--ok-soft`, `--ok-line` | `#1D191B`, `#ECE8E7`, `#9C9497` | `#EEE9EA`, `#242022`, `#6A6266` | done |
| `--info`, `--info-soft`, `--info-line` | `#595155`, `#F0EDEC`, `#CFC8C8` | `#B5ABAF`, `#1F1C1E`, `#474044` | informational |
| `--neutral`, `--neutral-soft`, `--neutral-line` | `#4A4246`, `#EEEAE9`, `#CFC8C8` | `#D0C7CA`, `#262224`, `#474044` | neutral |
| `--warn`, `--warn-soft`, `--warn-line` | `#8A3A14`, `#FBE9DF`, `#E5B8A1` | `#F2A88A`, `#2E1B13`, `#6A3B28` | warnings (hue) |
| `--danger`, `--danger-soft`, `--danger-line` | `#A3361A`, `#FBE7E0`, `#E3AE9C` | `#F59C84`, `#331912`, `#7A3A27` | errors, destructive actions (hue) |
| `--scrim` | `rgba(29,25,27,.42)` | `rgba(0,0,0,.6)` | behind sheets and dialogs |
| `--qr-light`, `--qr-dark` | `#FFFFFF`, `#000000` | the same | QR codes, both themes (cameras need it) |

**Tokens in today's code that differ from the directive's palette** (all are the entity's own, `theme.css:8-19`, and
`theme.mjs:12-16`):

| Token | Today light / dark | Directive's nearest role | Note |
|---|---|---|---|
| `--pc-ink` | `#101010` / `#F7F7F7` | primary ink `#1D191B` / `#EEE9EA` | neutral, not warm; 17.35:1 and 17.69:1 on `--bg`. Pinned by `tests/e2e/test_presence.py:217,221,237`. Open point 4 (§9). |
| `--pc-secondary` | `#666666` / `#A8A8A8` | secondary ink `#595155` / `#B5ABAF` | neutral, not warm; 5.24:1 and 7.97:1 on `--bg` |
| `--pc-bg`, `TOKENS.*.bg` | `#FFFFFF` / `#050505` | background `#F6F4F3` / `#121011` | used only by the gallery (`gallery.css:2,11`) and by the entity's own contrast check (`validator.mjs:117-126`), which therefore measures against a background no page uses. The ink and secondary pass against the real backgrounds too (figures above). Recommendation for 4B: also check against `CHROME` (`theme.mjs:46`, already `#F6F4F3` / `#121011`). |
| `--pc-halo` | `#E2DDDC` / `#2C282A` | (none) | neutral. The concept draws a faint violet halo (`#AD93DD` at 17 %, which composites to `#EAE4EF` / `#2C2634`). Open point 1. |
| `--wm-*` | rose-tinted grays (`theme.css:77-78`) | (none) | the wordmark's tints; the wordmark leaves app headers (header correction), the tokens stay for banners until 2B removes the block |
| manifest `background_color`, `theme_color` | `#F6F4F3` only (`pocket/web/manifest.webmanifest:9-10`) | `--bg` | equal in light; a manifest has no dark value, so an installed Pocket's splash screen is light on a dark phone. A known limitation for 6C to record; the page itself never flashes (theme-boot.js). |

### 6.2 The hue rule

The interface is grayscale. A colour with hue (an RGB spread above 16, `tests/console/test_palette_rule.py:18`)
may appear only in:

1. `--warn*` and `--danger*` (and their old alias `--rust*`): warnings, errors, destructive actions;
2. the entity's five flair tones `--pc-purple`, `--pc-blue`, `--pc-mint`, `--pc-yellow`, `--pc-pink` (mint is the only
   green allowed anywhere);
3. the brand: `--wm-*` (the wordmark, today) and **`--em-*`** (the emblem, new: AD-6; 2B adds `^--em-` to
   `HUE_NAMES` at `test_palette_rule.py:21` and records it in an ADR).

`--em-*` names colours only. Sizes of the emblem use `--emblem-*`, so the hue exception cannot leak into a size
token. Nothing else gets hue: not the composer, not the chips (privacy uses inverted graphite), not the menu, not
focus, not links, not the halo (unless the owner chooses otherwise, §9).

### 6.3 Type

Faces unchanged (`ui.css:81-87`): system sans, serif for what sources and the individual say, mono for ids.
Existing scale unchanged (`ui.css:88-91`). New:

| Token | Value | At 320 / 390 / 820 / 1180 / 1440 / 1920+ px wide | Use |
|---|---|---|---|
| `--fs-state` | `.8125rem` (13 px), weight 600, letter-spacing .14em, `font-variant-caps: all-small-caps` | 13 everywhere | the state word under the entity ("present"); small caps keep the real word for `innerText` and screen readers, as the house rule requires (DESIGN_SYSTEM.md, Type) |
| `--fs-line` | `clamp(1.125rem, 1rem + .5vw, 1.5rem)`, weight 400, line-height 1.3, at most 32ch wide | 18 / 18 / 20.1 / 21.9 / 23.2 / 24 | the one line under the state word (owner decision O3) |
| composer text | `--fs-md` (1rem = 16 px) | 16 | never smaller (iOS zooms the page into smaller fields) |
| chip text | `--fs-sm` (14 px), weight 600 | 14 | |

### 6.4 Space, shape, layout sizes

Spacing `--sp-1` 4 … `--sp-10` 72 and radii `--r-xs` 6 … `--r-pill` (`ui.css:92-94`) are unchanged. New layout tokens
(all set in `shell.css`, 3A, per class as in §1.1):

| Token | Phone | Tablet | Desktop | |
|---|---|---|---|---|
| `--header-h` | 56px | 60px | 64px | §4 |
| `--emblem-size` | 28px | 32px | 36px | §4; defined in `theme.css`'s emblem block (2D-build), not in `shell.css` |
| `--emblem-target` | 44px | 44px | 44px | §4; as above |
| `--entity-target`, `--hero-fixed`, `--entity-floor`, `--entity-hero`, `--entity-adjacent`, `--entity-adjacent-kb`, `--adjacent-band-h`, `--entity-compact` | §2.2 | §2.2 | §2.2 | |
| `--entity-col` | `calc(var(--entity-adjacent) + 32px)` (sideways) | `calc(var(--entity-adjacent) + 32px)` (sideways) | `calc(var(--entity-adjacent) + 48px)` | Workspace entity column |
| `--z-header`, `--z-move` | 20, 30 | same | same | the sticky header's stacking level, and the moving entity's host's for the duration of a move (§6.6) |
| `--composer-h` | 52px | 56px | 56px | minimum; grows with text |
| `--composer-radius` | 20px | 18px | 18px | concept proportions (§3.5) |
| `--composer-max` | `none` | 640px | 720px | |
| `--composer-gap-b` | `max(calc(var(--safe-b) + 16px), 8svh)` | same | same | bottom gap under the composer |
| `--workspace-max` | (none) | (none) | 1680px | Workspace frame |
| `--content-max` | (none) | 1280px | 1280px; 1600px from 1800px wide | Control pages |
| `--measure` | 68ch | 68ch | 68ch | exists (`ui.css:96`) |
| `--menu-w` | (sheet) | (sheet) | 360px | anchored menu |
| `--sheet-side-w` | (none) | `min(400px, 85vw)` | `min(400px, 85vw)` | side sheet |
| `--sheet-max-h` | 85svh | (none) | (none) | bottom sheet |
| `--sheet-radius` | 24px | 24px | 24px | = `--r-xl` |
| `--drawer-w` | (none) | (none) | 400px | docked inspector |
| `--vvh`, `--vv-top` | set by script (§3.6) | | | visual viewport |
| `--focus-w`, `--focus-gap` | 2px, 2px | same | same | §7.2 |

**Elevation.** The directive forbids "excessive glassmorphism, gradients and glowing interface elements" (§2).
Allowed: solid surfaces; 1 px hairlines; the three existing shadows (`ui.css:37-39,72-74`): `--shadow-1` for a card at
rest, `--shadow-2` for the toast, `--shadow-3` for the menu, sheets and dialogs; the scrim. Not allowed on new
chrome: `backdrop-filter` (Pocket's blurred chip row, `style.css:34-38`, goes with the chip row in 3C), translucent
surfaces, gradients on surfaces, coloured or glowing shadows, borders thicker than 1 px except the focus ring and
`aria-invalid`. The only glow on screen is the entity's own halo (`theme.css:43-48`).

### 6.5 Emblem tokens (names; 2B sets the values)

| Token | Role | Light and dark |
|---|---|---|
| `--em-stop-0` | gradient start (cyan) | light `#0B7A8B`; dark the icon's `#22D3EE` |
| `--em-stop-1` | gradient middle (indigo) | light `#4E5EF5`; dark the icon's `#818CF8` |
| `--em-stop-2` | gradient end (fuchsia) | light `#BE0AD9`; dark the icon's `#E879F9` |
| `--em-node` | the synapse dots | light the ink `#1D191B`; dark the icon's white |
| `--em-fill` | the hemispheres' faint inner tint | light none (left out: it washed the small icon out); dark the icon's own |
| `--em-mono` | the single colour of the monochrome variant | `--ink` by default |

These are the owner's answer A2 (O1). They are defined in the generated `nsf-emblem` block of `theme.css` for `:root, [data-theme="light"]` and
`[data-theme="dark"]`, so the emblem is right on the first paint with no script. Requirement for 2B: the emblem's
outline stroke reaches at least 3:1 against `--bg` and `--surface` in both themes (WCAG 1.4.11: the emblem is the
visible part of a control). The icon's own colours do not reach it on the light theme (§7.1, table C), so the light
set uses darker tones of the same three hues, about 4.5:1 (4.59, 4.51, 4.52 on `--bg`): the owner chose these over
tones that only just reach 3:1, because they are crisper at 28 px. The dark set keeps the icon's colours.

### 6.6 Motion tokens

Today: `--dur-1` 120 ms, `--dur-2` 200 ms, `--dur-3` 320 ms, `--ease-out`, `--ease-in-out` (`ui.css:97-98`). `--dur-3`
is defined but used nowhere (a search of every `.css` and `.mjs` under `src/neuroscifi` finds only its definition),
and 320 ms is outside the directive's 160–300 ms.

| Token | Value | Used for |
|---|---|---|
| `--dur-1` | 120ms (kept) | press and hover feedback only (the directive's "immediate perceived interaction feedback"), never a change of place or context |
| `--dur-fast` | 160ms | menu panel, chips, dialogs, content leaving |
| `--dur-base` | 200ms (= `--dur-2`, kept) | content entering, sheet settle after a cancelled swipe |
| `--dur-move` | 240ms | the entity's move between hosts (AD-1, FLIP) |
| `--dur-sheet` | 280ms | side and bottom sheets opening |
| `--dur-sheet-out` | 200ms | side and bottom sheets closing |
| `--dur-3` | 280ms (was 320; unused today) | kept as an alias of `--dur-sheet` |
| `--ease-out` | `cubic-bezier(.2, .7, .2, 1)` (kept) | entering |
| `--ease-in` | `cubic-bezier(.4, 0, 1, 1)` (new) | leaving |
| `--ease-in-out` | `cubic-bezier(.4, 0, .2, 1)` (kept) | |
| `--ease-move` | `cubic-bezier(.2, 0, 0, 1)` (new) | the entity's move: quick start, long settle |

Every change of place or context lasts 160–300 ms. What moves, and how (4A, 5D, 6B):

- **The entity's move between hosts**: FLIP, step by step in `PRESENCE_ARCHITECTURE.md` §4.3. The numbers that
  belong here: the figure (`svg.pc-svg`, never the root button with its word) is animated from its old box to its
  new one with `transform-origin: 0 0`, over `--dur-move` with `--ease-move`; the host it lands in has
  `z-index: var(--z-move)` (above the sticky header's `--z-header`) for the duration. That class sets **only**
  `z-index`, on a host that is already positioned (the hero is `position: relative`; the strip, the band and the
  column are `position: sticky`); it never changes `position`, so a sticky host keeps sticking during the move. No
  ancestor of a stage host may be animated or become a stacking context while a move runs (no `opacity` below 1,
  `transform`, `filter` or `will-change` on it), or the raised host could not pass over the header. A move that starts
  while the page is scrolled measures after the layout change, from the boxes as they are on screen. A new move while one
  runs cancels it and starts from where the figure is on screen (read with `getBoundingClientRect`, which includes the
  running transform), so nothing jumps. The entity's own life and physics keep running during the move (one frame
  loop, `renderer.mjs:124-174`).
- **Content** entering: opacity 0 → 1 and `translateY(8px)` → 0 over `--dur-base`; leaving: opacity over
  `--dur-fast`. This animates the **children** of a section other than its stage host, never the section itself
  (the hero host sits inside the `home` section): the entity never fades with the content, and the section never
  becomes a stacking context during a move.
- **Never animated**: colours (house rule, `ui.css:160`), width, height, top, left, grid columns, shadows, blur, the
  composer's growth, the entity's resize for the keyboard.

### 6.7 Reduced motion

| What | Under `prefers-reduced-motion: reduce` (or the entity setting "Reduced") |
|---|---|
| every CSS transition and animation | 0 s (`ui.css:269-272`, kept) |
| the entity's host move (WAAPI) | duration 0: it appears in its new host at once |
| sheets, menu, dialogs | appear and disappear at once; a swipe still follows the finger (it is the user's own motion), and on release the sheet closes or settles at once |
| the entity itself | as today: no frame loop, no life layer, scenes applied instantly (MOTION_ENGINE.md, "Reduced motion") |

`stage.mjs` and `shell.mjs` use the entity's own decision function, `reducedMotion(prefs)` (`a11y.mjs:41`), so the
owner's "Full" choice in the entity settings applies to the host move as well, and one rule governs both.

### 6.8 More contrast (`prefers-contrast: more`)

Today (`ui.css:112-116`): `--line` becomes `#8A8084` / `#8E8489`, `--ink-muted` `#3E373A` / `#D9D0D3`, `--line-strong`
`#5F565A` / `#A89EA3`, `--primary-line` `#6E6569` / `#8E8489`, `--info` like `--ink-muted`; links get a 2 px underline.
Through those tokens the parts the redesign adds change too:

| Element | Normal | More contrast |
|---|---|---|
| header bottom line (Workspace, Control) | `--line`, 1.26:1 (decorative) | 3.48:1 / 5.25:1 |
| composer border | `--line-strong`, 3.48:1 / 3.97:1 | 6.46:1 / 7.30:1 |
| sheet, menu, dialog edge | `--line` | strong value as above |
| state word, menu group labels | `--ink-muted`, 7.01:1 / 8.49:1 | 10.57:1 / 12.56:1 |
| chip borders | `--line-strong` | strong value |
| emblem | unchanged | unchanged (brand) |
| entity | unchanged (already 17:1) | unchanged |
| new: `--scrim` | 42 % / 60 % | 60 % / 72 % (3A adds this to the block) |

### 6.9 Forced colours (`forced-colors: active`)

The system's colours replace ours. Shadows vanish, so every surface needs a real border. Today: `ui.css:279-285`,
`console.css:362-373`, `pocket/web/style.css:180-185`; the entity's halo is hidden (`theme.css:48`); the entity's
strokes are left to the browser, untested (`docs/presence/ACCESSIBILITY.md`, "High contrast / forced colours": "gap").

| Element | Rule |
|---|---|
| header | 1 px `CanvasText` bottom border in every mode |
| composer | 1 px `CanvasText` border; the send and voice buttons 1 px `ButtonText` border (their filled disc is lost) |
| menu, sheets, dialogs, drawers | 1 px `CanvasText` border |
| current menu item | 2 px `Highlight` outline (as the nav today, `console.css:367`) |
| attention chip | 2 px `CanvasText` border; its glyph carries the kind |
| emblem | `forced-color-adjust: auto`; strokes and nodes `CanvasText`, gradient off |
| entity | strokes and fills `CanvasText` by an explicit rule (closes the gap above); halo hidden (kept) |
| focus ring | `Highlight` (`ui.css:283`, kept) |

---------------------------------------------------------------------------------------------------------------------

## 7. Accessibility numbers

**In plain words.** Every text colour was checked against every background it can sit on, in both themes and with
"more contrast" on: all meet the accessibility standard we follow (WCAG 2.2 AA). Some thin decorative lines are too
faint to count as borders; the spec says where a real border must be used instead. The brain emblem's bright colours are too faint on the light
theme and need darker light-theme versions.

Target: WCAG 2.2 level AA. Ratios are computed with the WCAG formula (the same as `test_ui_matrix.py:47-55`).

### 7.1 Contrast

**A. Text (needs 4.5:1; 3:1 for text from 24 px, or 18.66 px bold).** Smallest ratio of each text token over every
surface it can sit on (`--bg`, `--surface`, `--surface-muted`, `--surface-sunken`, `--primary-soft`, the halo):

| Text token | Light: lowest (on) | Dark: lowest (on) | Light, more contrast | Dark, more contrast |
|---|---|---|---|---|
| `--ink` | 12.93 (halo) | 12.10 (halo) | 12.93 | 12.10 |
| `--ink-muted` | 5.71 (halo); 6.14 (sunken) | 6.52 (halo); 6.69 (primary-soft) | 8.61 | 9.63 |
| `--link` | 13.91 (sunken) | 12.43 (primary-soft) | same | same |
| `--accent` | 6.14 (sunken) | 8.40 (primary-soft) | same | same |
| `--on-primary` on `--primary` / `--primary-hover` | 17.40 / 12.16 | 15.53 / 12.27 | same | same |
| `--ok` on `--ok-soft` | 14.30 | 13.40 | same | same |
| `--info` on `--info-soft`, `--bg`, `--surface` | 6.60 | 7.57 | 9.95 | 11.19 |
| `--neutral` on `--neutral-soft`, `--bg`, `--surface` | 8.14 | 9.50 | same | same |
| `--warn` on `--warn-soft`, `--bg`, `--surface`, `--surface-muted` | 6.61 | 8.35 | same | same |
| `--danger` on `--danger-soft`, `--bg`, `--surface`, `--surface-muted` | 5.68 | 7.74 | same | same |
| `--ink` on every `*-soft` | 14.30 | 13.08 | same | same |

New pairs of the redesign: state word (`--ink-muted` on `--bg`) 7.01 / 8.49; the line (`--ink` on `--bg`) 15.87 /
15.78; composer placeholder (`--ink-muted` on `--surface-muted`) 6.60 / 7.32; composer text (`--ink` on
`--surface-muted`) 14.94 / 13.59; send glyph (`--on-primary` on `--primary`) 17.40 / 15.53; privacy chip (same);
waiting chip (`--ink` on `--surface-muted`) 14.94 / 13.59; menu labels (`--ink-muted` on `--surface`) 7.68 / 7.97.

**No text pair fails, in either theme, with or without more contrast.**

**B. Interface parts (needs 3:1 against what is next to them, WCAG 1.4.11).**

| Pair | Light | Dark | Verdict and rule |
|---|---|---|---|
| `--line-strong` vs `--bg` / `--surface` / `--surface-muted` | 3.48 / 3.82 / 3.28 | 3.97 / 3.73 / 3.42 | pass: every control border, the composer's border, chips |
| `--line-strong` vs `--surface-sunken` / `--primary-soft` | 3.05 / 3.14 | 4.14 / 3.13 | pass, with little margin: never put a control on a darker ground than these |
| `--focus` vs `--bg`, `--surface`, `--surface-muted` | 15.87 / 17.40 / 14.94 | 15.78 / 14.81 / 13.59 | pass |
| `--focus` vs `--primary` | **1.00** | **1.00** | **fails if the ring touches a primary button.** Fix: the ring is always drawn with a 2 px gap (`outline-offset: 2px`, `ui.css:140`), so it sits on the page ground (15.87 / 15.78). Never set the offset to 0 on `.primary` or the send disc. |
| `--line` vs `--bg` / `--surface` | **1.26 / 1.38** | **1.35 / 1.27** | **fails as a boundary.** By design it is decorative (hairlines between sections). Rule: `--line` is never the only thing that shows where a control or a surface is. Fix where needed: the composer, chips and fields use `--line-strong`; sheets and the menu are set apart by the scrim or `--shadow-3` and, in forced colours, by a real border. With more contrast on it becomes 3.48 / 5.25. |
| `--primary-line` vs `--bg` | **1.83** | **2.32** | decorative (current-item bar has the ground change too); never a control's only boundary |
| `--ok-line`, `--info-line`, `--neutral-line`, `--warn-line`, `--danger-line` vs `--bg` | **2.70, 1.50, 1.50, 1.64, 1.77** | 3.21, **1.88, 1.88, 2.05, 2.22** | badge borders: the badge's word carries the meaning (text pairs above pass), so they are decorative. A chip that is a button keeps its word or glyph and uses `--line-strong` when neutral. |
| `--pc-ink` vs `--bg` / halo | 17.35 / 14.14 | 17.69 / 13.57 | pass |
| `--pc-secondary` vs `--bg` / halo | 5.24 / 4.27 | 7.97 / 6.12 | pass |

**C. Brand and flair colours (graphics).**

| Colour | On light `--bg` / `--surface` | On dark `--bg` / `--surface` | Verdict |
|---|---|---|---|
| the icon's cyan `#22D3EE` | **1.65 / 1.81** | 10.49 / 9.84 | fails on light |
| the icon's indigo `#818CF8` | **2.72 / 2.98** | 6.35 / 5.96 | fails on light |
| the icon's fuchsia `#E879F9` | **2.24 / 2.46** | 7.70 / 7.23 | fails on light |
| concept cyan `#36C9EE` / blue `#589FE5` / violet `#A68AF0` (not used: the owner kept the existing icon) | **1.78 / 2.55 / 2.55** | 9.70 / 6.77 / 6.78 | fails on light |
| concept nodes `#D6E6FF` (not used, as above) | **1.15** | 15.00 | fails on light |

Fix (the owner's answer A2): a light-theme set of `--em-*` with darker tones of the same hues, `#0B7A8B` (4.59:1 on
`--bg`), `#4E5EF5` (4.51:1), `#BE0AD9` (4.52:1), nodes in `--ink`.
The dark set may use the icon's colours as they are (they are the reference banner's colours too).

Entity flairs on the light page: purple 3.24, blue 2.56, mint 1.57, yellow 1.40, pink 2.76 (dark: 6.92 to 13.15).
They are decorative by rule ("never the only carrier of a meaning", VISUAL_DESIGN_SYSTEM.md, Palette), so WCAG does
not require 3:1 of them, and every state is also told apart by shape (ACCESSIBILITY.md). That rule must stay.

### 7.2 Focus

- A 2 px solid ring in `--focus` (`--focus-w`), 2 px off the control (`--focus-gap`); 1 px on fields, where the field's
  border also turns `--focus` (`ui.css:140,182-183`, kept). The outline follows the control's radius.
- At rest the ring surrounds the field. With a turn open it identifies the individual focused control.
- Inside scrolling lists (menu items) the ring is inset (`outline-offset: -3px`) so the list's edge does not clip it.
- Forced colours: `Highlight`.
- **Never hidden under fixed parts (WCAG 2.4.11):** `scroll-padding-top: calc(var(--header-h) + var(--safe-t) +
  8px)` on `html`; on phones, while the composer is fixed at the bottom, `scroll-padding-bottom: calc(var(--composer-h)
  + var(--composer-gap-b) + 8px)`. After a re-layout (the dock or the page's content changes size) the ask box brings
  a covered control into view one frame later (`ask.mjs` keepFocusClear, ASK-B), but never moves the page under a
  person who put it there: only a control with the keyboard's focus (`:focus-visible`), only while the page has not
  been scrolled since that control took the focus (a scroll the rule made does not count), and only where it is really
  covered (at a point where its box meets the dock's, the header's or Pocket's message bar's, `elementFromPoint` finds
  neither the control nor what holds it, such as the entity's open panel over the dock) (fix round 2 of ASK-B, M3).
  What the tests hold: after each Tab the focused control is clear of the box once the page has settled, with a
  deadline of 250 ms. The browser's own focus scroll does this wherever the page's bottom scroll padding is the box's
  height; the rule above acts where that scroll cannot (the dock grows after the focus is set). The box's height
  (`--ask-h`) is written one frame after its line changes: the worst measured was 2 frames (144 runs, on Pocket's
  Research at 390 × 422 only).
- Order: skip link, emblem, (compact entity), attention chip, menu button, then `main` (3B's test).
- Inspect inset focus outlines separately in forced colours.

### 7.3 Target sizes (WCAG 2.5.8)

AA asks for 24 × 24 px; the house rule is 44 × 44 for every control on every pointer (`--control-h`, `ui.css:95`;
checked on coarse pointers by `test_ui_matrix.py:30-38`). New controls: emblem button 44 (drawn 28/32/36, the rest is
padding), menu button 44, attention chip 44 tall, composer attach, voice and send 44 (drawn discs 36), sheet close
44, the sheet's drag area 44 tall. The compact entity's button is 44 even when the figure is 40. The only exception
stays the one WCAG allows: a link inside a sentence (`test_ui_matrix.py:36-37`).

### 7.4 Reflow, zoom, text spacing

- **320 px wide (1.4.10):** no horizontal scrolling anywhere except two-dimensional content (tables inside their
  scroll wrapper, graphs, images). The phone class starts there.
- **400 % zoom:** a 1280 × 1024 window at 400 % is 320 × 256 CSS px. The classes are chosen by width, so zoom gets the
  phone layout with no extra rule; the entity drops to its 96 px floor and the page scrolls vertically (allowed).
  Text is in `rem`, so text-only zoom (Safari, Firefox) at 200 % grows text; the header and composer use
  `min-height`, so they grow with it.
- **Text spacing (1.4.12):** with line height 1.5, paragraph spacing 2 em, letter spacing .12 em and word spacing
  .16 em, nothing is clipped: text boxes use `min-height`, never a fixed `height`; no `overflow: hidden` on text
  except the compact header word, which is hidden from assistive technology (`theme.css:26`) and whose full text is
  the entity button's accessible name.
- **Orientation (1.3.4):** both orientations everywhere; the manifest locks none (`manifest.webmanifest`).

### 7.5 Other numbers kept from today

Live announcements at most one per 1.5 s, assertive only for user-critical states (ACCESSIBILITY.md); one `h1` per
view; empty live regions stay in the accessibility tree (`ui.css:226`).

---------------------------------------------------------------------------------------------------------------------

## 8. Which test checks which rule

Packages are those of the plan (section 4). "New" means the package creates the test; "extend" means it changes an
existing one.

**Browsers.** Every browser test below runs in Chromium, automated. WebKit could not start natively on this host (its
Playwright build needs libraries this Arch system lacks: `docs/presence-project/baseline/census.json`,
`browsers.webkit`), which is why W1 exists. The owner answered O10 on 2026-12-02: WebKit runs in Playwright's official container image, and
the tests on this host connect to a WebKit browser server inside it (package W1, before Phase 4; ADR-107). W1 is
built (`scripts/ui/webkit_runtime.sh`; `scripts/ui/webkit_probe.py` passed on WebKit 27.2); until 3A wires the switch
and a test has run, every "WebKit" cell in this table reads **not run yet**; from then on, each row marked "WebKit"
runs in both engines, reported as "tested in Playwright WebKit" (Linux), never as Safari on a device. One switch, `NSF_E2E_BROWSERS` (default `chromium`; `chromium,webkit` asks
for both), read once in `tests/e2e/conftest.py` (package 3A); `test_voice_e2e.py`'s own launches (3D) and
`presence_capture.py`'s `--browsers` (1D) obey it too. When WebKit is asked for and cannot start or be reached, the
session fails at once with an error that names O10. It is never skipped quietly.

| Rule | Test | Package |
|---|---|---|
| The five device queries are the same strings in `shell.css` and `shell.mjs` | `tests/js/shell_check.mjs` via `tests/presence/test_shell_js.py` (new) | 3A |
| Destinations do not depend on the device class (same app and permissions, three classes, identical lists) | the same node check | 3A |
| No user-agent read in shell, stage, destinations or composer code | the same, by source scan | 3A |
| Hue only where §6.2 allows. Every `*.css`, `*.mjs`, `*.js` and `*.html` file of `console/web`, `presence/web`, `voice/web` and `pocket/web` is scanned, plus `artifacts/web` (whose `explorable.css` is scanned today), so new scripts are covered without editing the test. An `--em-*` token may be **defined** only in `presence/web/theme.css` between the `nsf-emblem:begin` and `nsf-emblem:end` markers; a definition anywhere else fails, whatever its colour | `tests/console/test_palette_rule.py` (extend: `FILES` becomes that glob; `^--em-` added to `HUE_NAMES` together with the placement check) | 3A (glob), 2B (`--em-` and its placement) |
| Emblem outline ≥ 3:1 on `--bg` and `--surface`, both themes | `tests/test_brand_assets.py` (new) | 2B |
| Header height 56/60/64, emblem box 28/32/36, emblem target 44 at the eight viewports | `tests/e2e/test_console.py` (extend) and `tests/e2e/test_pocket.py` (extend) | 3B, 3C |
| No sidebar; at 1440×900 the Presence view shows only the header, entity, words and composer | `test_console.py` (extend) | 3B |
| Entity size per mode equals §2.4 within ±2 px at all eight viewports: Presence (hero), Workspace (adjacent: the phone band 96/110/112, the tablet strip 144, the columns 197/216/240/240) and Control (compact 40/44/48); `data-size` is `expanded` for hero, tablet and desktop adjacent, `normal` for the phone band, `compact` in the header | `tests/e2e/test_entity_continuity.py` (new) | 4A |
| Phone Workspace (§2.6): at 320×568, 390×844 and 430×932 on `#research` the figure is in the band under the header, above the content (figure bottom ≤ content top), and the content between the band and the composer is at least 303/543/621 px − 2 | the same | 4A |
| One SVG and one frame loop survive Presence → Workspace → Control, 1440→390→1440, 820×1180↔1180×820. "One loop" is proved by an init script that wraps `requestAnimationFrame` and counts the callback chains that schedule themselves again (at most one at every frame). `stats().maxConcurrentLoops` proves nothing: `renderer.mjs:132` sets it to `max(…, 1)` | the same | 4A |
| The host move: lasts `--dur-move` (240 ms, inside 160–300) and is 0 under reduced motion; animates the SVG with `transform-origin: 0 0` (at 50 % of the move the figure's box lies between the two hosts' boxes); `data-size` equals the destination's class when the move ends, with no resize after it; the entity's toggle keeps keyboard focus when it had it before the move; a fast A→B→A ends in the right host with no transform left on the SVG | the same, plus `tests/presence/stage_check.mjs` (new) for the FLIP sums | 4A |
| The old hero assertions are re-specified, not deleted: `test_presence.py:361-385` and `:584-618`, `test_ui_matrix.py:84-87` with its `STAGED` tuple (`:17`), `test_console_artifacts_e2e.py:146` (each one's old and new check: `PRESENCE_ARCHITECTURE.md` §3.5) | those files (extend) | 4A |
| The move's stacking: during a header ↔ hero move, no ancestor of either host has an animation, `opacity` below 1, a `transform`, a `filter` or `will-change` (`getComputedStyle` sampled at 25, 50 and 75 % of the move); the raised host keeps its `position` (a sticky band or column stays sticky: its box does not move while the page scrolls during the move); the figure is above the header at 50 % (`elementFromPoint` at its centre returns the figure) | `tests/e2e/test_entity_continuity.py` (new) | 4A |
| Full screen keeps the host: expanding an item on `#research` at 320×568, 820×1180 and 1440×900 leaves the figure in the band, strip or column at its §2.4 size, hides the follow-up composer and the second pane, and the item's box grows; the header's compact host stays empty | `tests/e2e/test_workspace_presenter_e2e.py` (new) | 5D |
| Composer slots (ASK-A, owner's words of 2026-12-04, fix round 1 R1): the field, the microphone and Send always, at fixed places (to the pixel at rest, typed and cleared; Send its arrow alone and `aria-disabled` while the field is empty); at 288 px of composer width the field is at least 184 px with those two, 140 px with a third (the console's attach while upload is on, or a More no page gives today). The pill does not move when a state opens above it (R2), the entity does not move in any state (R3), the dock on Research hides nothing and the pill stays where it is at the page's end (R4, M4), a state is whole above the pill and under the header (M2, M3), "Type instead" is in the first screen (R5) | `tests/e2e/test_console_composer_e2e.py` (`test_r1_…` to `test_r5_…`, and the sizes test); `tests/js/ask_check.mjs` for the slots; ASK-B's for Pocket | ASK-A, ASK-B |
| Sideways keyboard: at 844×390 with the visual viewport resized by 200 and 240 px, the composer (field and Send) is inside the visual viewport, the entity is 96 px and one scroll up, and nothing is in the header's compact host | `test_presence_touch_e2e.py` | 6B |
| Composer text ≥ 16 px; radius 18/20; height 52/56; never hue | `tests/js/ask_check.mjs` (new, computed-style part in 5D's e2e) | 5A, 5D |
| Keyboard open at 320×568 (visual viewport resized by 260 px): Presence: entity 164 ± 2, composer bottom inside the visual viewport, state word visible. Workspace (`#research`): entity 72 ± 2 in the band, content at least 104 − 2 px | `tests/e2e/test_presence_touch_e2e.py` (new) and a console e2e at 390×844; Chromium (WebKit: O10) | 6B |
| Sheets: open and close times, Esc, outside tap, swipe threshold, close button present, focus returns; choosing a menu entry from a sheet, then one press of back, returns to the page the menu was opened on (§5.3) | the same, plus `test_presence_a11y_e2e.py` (new) | 6B, 7C |
| The menu opened by touch focuses `#menuTitle`, and no text field has focus; opened with Ctrl+K, `/` or the keyboard, it focuses `#menuSearch` | `test_presence_touch_e2e.py` (touch) and `tests/e2e/test_console.py` (keyboard, extend) | 6B, 3B |
| While the menu is open with the chip lit, "Needs you" is its first group and its "Stop sensing" stops sensing in one step | `tests/e2e/test_presence_privacy_e2e.py` (new) | 7B |
| Split screen: at 507×1180, 585×820 and 780×820 the class is phone, phone and tablet; the menu lists the same destinations and every control of `#research` is present at all three | `test_presence_touch_e2e.py` | 6B |
| Safe areas: with `--safe-t/-b` forced to 47/34 px, nothing under them | 6B's e2e (sets the tokens; the test browser has no notch) | 6B |
| No running-text line longer than 75ch at 1440, 1920 and 2560; Workspace ≤ 1680 px | 6A's e2e | 6A |
| The eight viewports replace today's ten widths; every token pair of §7.1 (A, B and the new pairs); in both themes and with `contrast: "more"` | `tests/e2e/test_ui_matrix.py` (extend `WIDTHS` at `:14`, `TEXT_PAIRS` and `UI_PAIRS` at `:58-63`) | 7C |
| Forced colours: emblem, entity, composer, menu and sheets keep a visible edge | `test_ui_matrix.py::test_forced_colours_keep_states_legible` (extend) | 7C |
| Reflow at 320×568 and at 320×256 (400 % zoom): no horizontal scroll | `test_ui_matrix.py` (extend) | 7C |
| Text spacing (1.4.12): with the four spacings injected, no clipped text | `test_presence_a11y_e2e.py` (new; a context with `bypass_csp=True` for that one test only, said so in the test) | 7C |
| Focus order, focus not hidden under the header or composer, axe in both themes × 3 modes × 8 viewports | `test_presence_a11y_e2e.py` and `test_a11y_tree.py` (extend) | 7C, 3D |
| Idle census, two counts per device class: (i) the first screen, (ii) the whole idle document, with the visually hidden words that are not `aria-hidden` and the controls behind disclosures counted separately (`PRESENCE_ARCHITECTURE.md` §11, ADR-103). Reported against the 50 % direction (owner decision O2), not gated on it; the forbidden reductions fail | `tests/e2e/census.py` (1B; count (ii) added by 1D), the report and the forbidden-reduction checks in `tests/e2e/test_presence_a11y_e2e.py` (7C) | 1B, 1D, 7C |

---------------------------------------------------------------------------------------------------------------------

## 9. Open points for the owner

The owner's decisions are gathered in one list, `.omc/handoffs/presence/OWNER_DECISIONS.md`. The five points below
are there as O12 (halo), O5 (menu button), O6 (privacy chip), O13 (entity ink) and O20 (the line while typing), with
the same defaults. They are kept here only so this document's numbers stay next to the choice they depend on; the
answer is recorded in OWNER_DECISIONS.md.

1. **The entity's halo.** The approved concept draws a faint violet glow behind the entity (`#AD93DD` at 17 %).
   Today the halo is a neutral gray (`theme.css:11,17`).
   - (a) **Recommended, default.** Keep it neutral: the grayscale rule stays simple, and the entity's colour stays in
     its flairs.
   - (b) Tint it like the concept. The glow behind the entity would turn faint violet: one more coloured thing on
     screen that the grey-only rule would have to allow (`--pc-halo` would join the palette rule's exceptions).
2. **Where the phone's menu button sits.** The concept puts it top right, which is a stretch for a thumb on a large
   phone.
   - (a) **Recommended, default.** Top right, as in the concept. The menu itself opens at the bottom, within reach.
   - (b) On phones, move the menu button into the composer's row (bottom left), and keep only the emblem and the
     chip at the top.
3. **How "microphone, camera or sensing is on" looks.** The directive reserves strong colour for warnings, errors
   *and privacy indicators* (§13); the owner's rule allows hue only for warn and danger.
   - (a) **Recommended, default.** An inverted graphite chip (light text on the ink colour) with a glyph and the
     word: unmissable, and no new hue.
   - (b) The warning colour: louder, but it makes a normal, chosen activity look like a problem.
4. **The entity's ink.** The entity draws in a neutral near-black (`#101010`) and near-white (`#F7F7F7`); the
   interface ink is warm (`#1D191B` / `#EEE9EA`).
   - (a) **Recommended, default.** Keep the entity's own neutral ink: it is the entity's palette, the difference
     cannot be seen at a glance, and a test pins it (`test_presence.py:217`).
   - (b) Use the interface ink, so one ink runs through everything.
5. **The line under the entity while typing on a phone.** On the smallest phone the keyboard leaves little room.
   - (a) **Recommended, default.** Hide the line while the keyboard is open, keep the state word: the entity stays
     about 164 px.
   - (b) Keep the line: the entity drops to about 136 px with a common keyboard (308 − 172 px of fixed parts).

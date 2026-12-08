# Brand identity standard

The owner's instruction of 2026-12-02 (`.omc/handoffs/presence/IDENTITY_DIRECTIVE.md`) in one line: the product
"should be recognized by its brain icon first, named NeuroSF only when necessary, and formally identified as
NeuroSciFi when appropriate". This page is the standard that follows from it, for the owner first and for whoever
builds the next screen. Its evidence is the audit [`brand-audit.json`](brand-audit.json): 75 entries, one per brand
instance a person can see, hear or have read to them in today's product (commit `dc64085`; no product code has changed
on this branch since). The audit and this page change no file of the product.

**Built (package 2D-build, 2026-12-02).** The owner answered three open points the same day (O1, O22, O23), and those answers
override this page's first recommendations: **O1** the header icon is option A2 (the same drawing with heavier lines; light
theme `#0B7A8B` / `#4E5EF5` / `#BE0AD9` with nodes in the ink and no inner tint; dark theme the icon's own colours);
**O22** the terminal keeps "NeuroSciFi"; **O23** the voice says "Neuro S F" (one pronunciation entry), hears
"NeuroSF", "neuro s f" and "neuro sf" as an address, and keeps "NeuroSF" out of searches. Two points the owner has not
answered were built at their defaults and can still be changed: **O24** the installed app's names stay
("NeuroSciFi Pocket", "Pocket"); **O25** tab titles read "NeuroSF · …". Every audit entry now carries
`done`: "built" (35) or "unchanged" (40); `change` holds the words the product has now. `tests/test_brand_identity.py`
enforces the standard, reading the audit as its allow-list. After the review and the browser verification
(`docs/presence-project/IDENTITY_VERIFICATION.md`) the same day: the emblem's box no longer grows any header and its
drawing is flush with the content edge (section 3), its hint is `hidden`, the emblem link is an inventory row of its own
(`console.header.home`, `pocket.header.home`), and the one header that changed height is recorded as an intentional
exception (section 6).

This is a refinement, not a redesign: the layout, the navigation, the Presence entity, the colours, the typefaces and
every feature stay as they are (section 13).

## 1. The three levels

| Level | What a person meets | Where | Rule |
|---|---|---|---|
| **The brain icon** | the existing brain logo, with no words | every app header (top left, a link back home), favicons, home-screen and notification icons | The default. Wherever a person already knows which product they are in, the icon alone is enough. |
| **NeuroSF** | the short name, as ordinary text in the sentence | a sentence that cannot make sense without naming the product: the research note's lead ("NeuroSF note: …"); the browser tab titles ("NeuroSF · Owner console", O25); the product's name spoken aloud, "Neuro S F" (O23) | Only when a sentence needs a name and rewording without one would be less clear. Never decoration, never beside the icon in the apps. |
| **NeuroSciFi** | the full, official name | the label a screen reader reads for the icon; things that leave the app (made files, their attribution, file metadata); the installed app's formal name and description; certificates; the repository, documentation, licences and the command line | Wherever the name is official, formal or technical. |

**The agent's words are not a brand level.** Who you talk to (who answers, who is speaking, who receives your speech)
is named by the agent's token, `{agent}`, shown as "your Neuro agent" until the owner chooses a name (the owner's words
of 2026-12-05, AGENT-NAME; audit treatment `agent-words`), in the apps, the voice check and the terminal (the owner's
answers of 2026-12-07). The computer that runs NeuroSciFi is "your machine" (MACHINE-WORDS-2026-12-05; treatment
`machine-words`). Neither names the product.

## 2. Choosing for a new surface: five questions

Ask them in order; the first "yes" decides.

1. **Is it a technical identifier** (package, command, environment variable, folder, service, storage or cache key,
   URL, file name, CSS class, schema, header, event, certificate field)? Then it keeps its name. Do not rename it to
   match the visible brand.
2. **Does it leave the app** (a file the system makes, its metadata, an install prompt, the repository,
   documentation, a licence, the terminal)? Then it says **NeuroSciFi**. (Spoken words follow the written sentence:
   where it names the product it writes NeuroSF, and the voice says "Neuro S F", O23.)
3. **Is it app chrome** (a header, a navigation area, a compact control, a tab, a favicon, a notification's icon)?
   Then it shows **the brain icon only**, and only where the icon is already shown today or the header correction puts
   it. No text beside it.
4. **Does a sentence the person reads need a name to make sense?** Who you talk to, who is speaking or who receives
   your speech: the agent's token (`{agent}`, "your Neuro agent"), not a brand. The product (whose note this is):
   first try the sentence without a name. If it is as clear, use that. If not, write **NeuroSF**.
5. Otherwise: **no brand at all.** The person already knows where they are.

A sentence that the owner must be told (a disclosure in `docs/ui/feature-parity.json`) changes by the product's name
only, never in meaning, and only with the owner's recorded approval (section 7).

## 3. The brain icon

**Which icon.** The existing brain logo, `docs/assets/brand/neuroscifi-icon.svg` (byte-identical to
`src/neuroscifi/pocket/web/icon.svg`, both hash-locked by `tests/test_brand_wordmark.py:21-25`). Its geometry, its
proportions and its cyan to indigo to fuchsia gradient do not change. The identity directive settles the choice
between the existing icon and a simplified cut ("Avoid redesigning, replacing, or unnecessarily stylizing the existing
logo"): the existing icon is used, as `docs/ui/RESPONSIVE_SPEC.md` §4 already says. The brand lane's size sheet
showed the icon's sub-pixel lines fading at 28 to 36 px, and the owner chose **A2** for the header (O1): every path
and node of the icon, with heavier lines (`docs/assets/brand/README.md`, "The header emblem").

**Two forms, one drawing.**

- *The app icon* (the logo file as it is: the brain on its dark rounded tile, with its slow pulse): favicons, the
  phone's home screen (`apple-touch-icon.png`, the manifest's PNGs, rendered by `scripts/brand/build_app_icons.py`),
  notifications, and the top of the phone setup page. Unchanged.
- *The header emblem* (new in the apps, replacing the wordmark): the same brain drawing, **static** (no pulse, no
  breathing, no animation of any kind), on a **transparent** ground, no tile, in A2's line weights.
  `scripts/brand/build_brand.py` generates it from the hash-locked icon group as
  `docs/assets/brand/neuroscifi-emblem-{light,dark}.svg` and as the inline block the headers carry.

**Sizes.** From `docs/ui/RESPONSIVE_SPEC.md` §1.1 and §4 (the only source of numbers):

| Device class (media query) | Drawn emblem (`--emblem-size`) | Link box | Today's header holds |
|---|---|---|---|
| phone, `(max-width: 599.98px)` | 28 px | 44 x 44, reaching 8 px into the header's padding before, above and below | console: 64 px header, 8 px padding, 48 px content; Pocket: 60 px header, 10 px padding and a 1 px border, 39 px content |
| tablet, 600 to 1199.98 px | 32 px | 44 x 44, reaching 6 px | as above |
| desktop, 1200 px and wider | 36 px | 44 x 44, reaching 4 px | as above |

Today's headers fit every drawn size without growing; the 44 px link box does not, so it must not take its own size
in the row. Built: one rule for both apps, in the generated block of `presence/web/theme.css`: the box is 44 x 44
(`--emblem-target`, the coarse-pointer target `tests/e2e/test_ui_matrix.py` enforces) with `margin-block` and
`margin-inline-start` of `calc((var(--emblem-size) - var(--emblem-target)) / 2)` (-8 / -6 / -4 px). In its row the box
takes only the drawn size, which is never taller than what the row held before (the wordmark was 28 / 32 px), so no
header grows; the rest of the box reaches into the header's padding. (First built with a box of its own size in the
console, it grew the phone header by 16 px in the views whose entity is on a stage; Pocket's separate
`margin-block: -2.5px` is gone with this rule.) The box never leaves the viewport (left edge 8 px at 320 px wide) and
overlaps no other control. 3B sets the new header heights (56 / 60 / 64). The emblem is never larger than the entity:
it is 28 / 32 / 36 px against today's compact header entity of 40 px (`presence/web/theme.css:27`) and a stage entity
of 72 px or more.

**Clear space and alignment.** Nothing else sits inside the link box. Neighbours keep at least the header's own gap
(console `--sp-2`, 8 px, the shell header's since package 3B; Pocket `--sp-3`, 12 px). **The drawn icon is flush with the content edge**: its start edge
is the page gutter (`max(var(--edge), var(--safe-l))`, the left edge of the page content and its headings below; the
console has had no sidebar since package 3B), as the wordmark's was; the hit box extends past it into the header's padding
(start, top and bottom), never past the viewport. Measured in Chromium at 320, 390, 430, 820, 1180 and 1440 px wide in
every console view, the locked page and Pocket: the drawing's left edge equals the content edge to 0 px. The emblem is
centred vertically in the header row. Margins are logical properties (`margin-inline-start`; the shell header's
padding is logical too), so a right-to-left page mirrors it. It sits at the same place in every state of the page
(paired or not, locked, offline).

**Colour per theme.** The emblem takes its colours from `--em-*` custom properties (`RESPONSIVE_SPEC.md` §6.5),
defined in a generated block of `presence/web/theme.css` for the light and the dark theme, so it is right at first
paint. The dark theme keeps the icon's own colours. The light theme uses darker stops of the same three hues (A2:
`#0B7A8B`, `#4E5EF5`, `#BE0AD9`, about 4.5:1 against the page and surface colours, above the 3:1 of WCAG 1.4.11 for
the visible part of a control), nodes in the ink `#1D191B`, and no inner tint. This hue is the brand's own exception to the grayscale rule (ADR-099); it may not
leak into any other element. Forced-colours mode draws it in the system's text colour.

**Never.** Animated in the apps. Beside a wordmark, "NeuroSF", a caption or a tagline in any app header. Larger than,
next to, or inside the entity's stage. Used as the entity, or the entity as the emblem. Repeated as a decoration.
Added to a page that does not have a brand mark today (the Presence gallery, the voice panel, the made files).

**Accessible name and keyboard.** The emblem is one link, `<a id="emblem" class="nsf-emblem">`, whose accessible name
is exactly **"NeuroSciFi"** (`aria-label`; the header correction: "Retain an accessible NeuroSciFi label without visible
text"). The drawing inside is `aria-hidden="true" focusable="false"` and has no `<title>`, so the name is read once.
Where it goes is its accessible description and its `title` (so a mouse user sees it on hover): "Back to Presence"
(console, `href="#presence"`, since package 3B) and "Back to the top" (Pocket, `href="#main"`, until 3C), from
`<span id="emblemHint" hidden>`, which `aria-describedby` reads although it is hidden, so the words are read once (a
visually hidden span was read a second time as text). The console's target is the Presence page, whose section id
is `home` (`PRESENCE_ARCHITECTURE.md` §3.2). `presence` is already an element id in both pages (the header's presence
host), so the emblem must not rely on `#presence` resolving as an element id; the address `#presence` reaches the
page only through 3B's router, which finds the destination before it would find the element. It is the first stop after the skip link; Enter follows it; it shows the shared focus ring
(`presence/web/ui.css:140`: 3 px `--focus` outline, 2 px offset). Having no visible text, it has no label-in-name
relation to keep (WCAG 2.5.3); speech-input users say "click NeuroSciFi" or "click link".

## 4. NeuroSF

- **Spelling:** exactly `NeuroSF`: capital N, lower-case "euro", capital S and F, one word. Not "NEUROSF", "NeuroSf",
  "Neuro SF" or "NSF". `nsf` stays the command's name and is never the product's written name.
- **Typography:** plain text in the interface's own typeface, size and weight of the sentence it is in. The NeuroSF
  lockup and wordmark files the brand lane makes (`docs/assets/brand/neurosf-*.svg`) are for brand material outside the
  apps (section 5); no app uses them.
- **Where:** only the instances whose treatment is `neurosf-text` in the audit (8 entries: the research note's lead,
  in its two copies; the pronunciation of NeuroSF; and the five tab titles). The voice panel, its check, the voice
  page's opening sentence, the transcript's speaker label and the voice check's spoken sentence name the agent since
  package W (treatment `agent-words`, 10 entries; the report's place is `machine-words`, 2 entries). A new one needs a
  reason under question 4 of section 2 and an audit entry.
- **Not:** a heading, a button label, a header, a footer, a watermark, a repeated badge. The speaker label in the voice
  transcript repeats once per answer because it names a party of the conversation, not as decoration. The tab titles
  are the one place it leads a title (O25): a title is read where the icon is absent (history, window lists).
- **Spoken and read aloud.** The voice says **"Neuro S F"** (O23): the speech pass has one pronunciation entry,
  `"neurosf": "nˈʊɹO ˌɛs ˈɛf"` (audit `voice-pronunciation`). The voice check's first sentence names the agent, as
  written: "This is your Neuro agent." (the owner's answer D5 of 2026-12-07; never "Neuro S F" for the agent).
  Screen readers read "NeuroSF" as the browser's speech engine guesses (often "neuro S F"); that is acceptable,
  because the name is never the only thing that says what a control does.

## 5. NeuroSciFi, the official name

**Places it stays:** the repository, `README.md` and the documentation tree; licences, attribution and external
communication; the full logo and the banner (emblem and wordmark, no tagline or subtitle: the header correction);
the accessible name of the emblem and of the icon file; the label inside and on everything the system makes ("Made by
NeuroSciFi from a specification...", the files' metadata); the installed app's formal name and its description in the
manifest; the certificate a phone installs; the address a person may speak (which also accepts "NeuroSF"); the
command line (O22).

**Identifiers that never change for the brand** (found in the code; "Do not indiscriminately rename underlying
packages, services, environment variables, API identifiers, URLs, or persistence keys"):

| Kind | Names |
|---|---|
| Python package | `neuroscifi` (`pyproject.toml:6`), extras such as `neuroscifi[crypto]` |
| Command | `nsf` (`pyproject.toml:27`, `nsf = "neuroscifi.cli:main"`) and every `nsf ...` subcommand shown in the apps (102 occurrences in scope) |
| Environment variables | the `NSF_` prefix (99 names in `src/` and `deploy/`, for example `NSF_DB`, `NSF_POCKET_CA_DIR`, `NSF_POCKET_CONTROL_DIR`, `NSF_WAKE_DIR`) |
| Config and data folders | `~/.config/neuroscifi`, `~/.local/share/neuroscifi`, `~/.local/state/neuroscifi`, `/etc/neuroscifi`, `/var/lib/neuroscifi`, `/var/lib/neuroscifi-wake`, `/run/neuroscifi`, `/tmp/neuroscifi-<uid>` |
| Services and units | `neuroscifi-console`, `-pocket`, `-webcortex`, `-webcortex-tick`, `-idle`, `-wake`, `-checkpoint`, `-searxng`, `-websearch`, `-vllm`, `-memory`, `-memory-embed`, `-memory-rerank`, `-voice-asr`, `-voice-tts` (`deploy/systemd/`) |
| Browser storage and caches | `localStorage` `nsf.theme`, `nsf.presence.prefs`, `nsf.voice.device`, `nsf.voice.muted`, `nsf.voice.volume`, `nsf.voice.input`, `neuroscifi.field.v1`; IndexedDB `nsf-node`; service-worker cache `neuroscifi-pocket-shell-<n>` |
| URL paths and files | `/neuroscifi-ca.crt`, `/icon.svg`, `/icon-192.png`, `/icon-512.png`, `/icon-maskable-512.png`, `/apple-touch-icon.png`, `/manifest.webmanifest` |
| Media types and schemas | `application/vnd.neuroscifi.explorable+html`; `nsf.presence.state/1`, `nsf.presence.scene/1`, `nsf.self-description/1`, `neuroscifi.voice.selftest/1`, `neuroscifi.csv/1`, `neuroscifi.table/1` |
| Protocol | signing labels `NSF-ENROL-1`, `NSF-REQ-2`, `NSF-RES-1`, `NSF-KEY-1`; HTTP headers `X-NSF-*`; Server header `NeuroSciFi-Pocket`; user agents `NeuroSciFi-WebCortex/...`, `NeuroSciFi-Inference/...` |
| Page code | DOM events `nsf:session`, `nsf:voice`; CSS class and id prefixes `nsf-`, `nsfv-`, `nsf-xp-`, `nsfwm-`, the new `nsf-em`; custom properties `--wm-*`, `--nsf-*`, the new `--em-*`; the AudioWorklet name `nsf-capture`; the transcript speaker value `neuroscifi` |
| Certificate | organisation `NeuroSciFi`, common name `NeuroSciFi Pocket CA (...)` (`pocket/tls.py:161-162`): every paired phone trusts this CA by these words |
| Integration | the MCP server's name "NeuroSciFi Web Cortex" (`webcortex/mcp.py:41`) |

## 6. Where each is used today, and after

Counts of audit entries per surface and treatment (`brand-audit.json`, 75 entries, after the owner's answers and
package W, which moved twelve entries from NeuroSF to the agent's or the machine's words).

| Surface | Entries | Icon only | NeuroSF | Agent's words | Machine's words | NeuroSciFi kept | Name removed | Technical, unchanged |
|---|---|---|---|---|---|---|---|---|
| Owner console | 16 | 2 | 2 | 1 | 0 | 4 | 4 | 3 |
| Pocket (page, manifest, notifications, icon file) | 16 | 10 | 1 | 0 | 0 | 3 | 1 | 1 |
| Phone setup page and certificate | 11 | 2 | 1 | 0 | 0 | 0 | 0 | 8 |
| Presence gallery | 2 | 1 | 1 | 0 | 0 | 0 | 0 | 0 |
| Voice panel (console and Pocket) and voice server | 17 | 0 | 1 | 9 | 2 | 1 | 4 | 0 |
| Research reports (console and Pocket) | 4 | 0 | 2 | 0 | 0 | 0 | 1 | 1 |
| Made files and the interactive-model viewer | 9 | 0 | 0 | 0 | 0 | 9 | 0 | 0 |
| **All** | **75** | **15** | **8** | **10** | **2** | **17** | **10** | **13** |

**Moved by package W (2026-12-07).** To `agent-words`: `console-voice-lede` ("Talk to {agent}."), `voice-consent`,
`voice-speaking` ("${mic} · {Agent} speaking"), `voice-speaker-label`, `voicecheck-speaker`, `voicecheck-barge`,
`voicecheck-echo`, `transcript-label`, `transcript-correct-refused` and, by the owner's answer D5, `voice-check-phrase`
("This is {agent}. …"). To `machine-words`: `voicecheck-report` and `voicecheck-intro` ("a report on your machine").
Items 6, 7, 10 and 11 below record the NeuroSF step of 2026-12-02; the words shown today are these.

No instance is `icon-with-neurosf`: the icon with NeuroSF beside it exists only as a brand file for material outside
the apps. 35 entries were built (`done: "built"`); 40 stay as they are (`done: "unchanged"`).

**What a person would notice, before → after**

1. Console header, every page and device: the wordmark "NEUROSciFi" and "Owner console" → the brain emblem alone,
   top left; it takes you back to Overview (audit `console-header-wordmark`, `console-header-product`).
2. Pocket header: the wordmark → the brain emblem alone; it takes you back to the top (`pocket-header-wordmark`).
3. Browser tabs: "NeuroSciFi · Owner console", "NeuroSciFi · Pocket", "Set up Pocket · NeuroSciFi", "NeuroSciFi ·
   Presence gallery" → "NeuroSF · Owner console", "NeuroSF · Pocket", "NeuroSF · Set up Pocket", "NeuroSF · Presence
   gallery" (O25), each beside the brain favicon; the `nsf start` forwarding page likewise (`console-title`,
   `pocket-title`, `setup-title`, `gallery-title`, `start-opener-title`).
4. Footers: "NeuroSciFi · Owner console · loopback only" → "Owner console · loopback only"; "NeuroSciFi · Mobile
   sensory bridge" → "Mobile sensory bridge" (`console-footer`, `pocket-footer`).
5. Push notification on the phone: title "NeuroSciFi Pocket" → "Pocket", with the same brain icon (`push-title`).
6. Voice page: "Talk to NeuroSciFi." → "Talk to NeuroSF." (`console-voice-lede`).
7. Voice transcript and status: the speaker "NeuroSciFi" → "NeuroSF"; "· NeuroSciFi speaking" → "· NeuroSF speaking";
   the badge "NeuroSciFi template reply (no model involved)" → "Template reply (no model involved)", and the status
   answer's badge likewise (`voice-speaker-label`, `transcript-label`, `voice-speaking`, `voice-label-template`,
   `voice-label-status`).
8. Research reports: "NeuroSciFi note: ..." → "NeuroSF note: ..." (spoken "Neuro S F note"); "every model
   sentence failed NeuroSciFi's citation and claim checks" → "... failed the citation and claim checks"
   (`note-lead-reasoning`, `note-lead-sense`, `research-rejected-why`).
9. Research form: the option "Let NeuroSciFi choose" → "Choose for me" (`console-research-auto`).
10. Voice panel and voice check wording: "You speak or type; NeuroSciFi answers in text and speech." → "You speak or
    type; answers come as text and speech."; the three check steps say "NeuroSF says / talks"; "NeuroSciFi is still
    answering earlier requests" → "Still answering earlier requests"; Add a phone: "Start NeuroSciFi with `nsf start`"
    → "Run `nsf start`" (`voice-mode-text`, `voicecheck-*`, `voice-busy`, `console-phones-start`).

11. The voice check's spoken sentence: "This is NeuroSciFi. ..." → "This is NeuroSF. ...", spoken "Neuro S F"
    (`voice-check-phrase`, `voice-pronunciation`).
12. **Header height, one intentional exception to "nothing moved".** On a tablet (measured at 820 px wide) the
    console's header was two rows only because the wordmark and "Owner console" did not fit beside the entity and the
    status; with them removed (the owner's header correction) it is one row: **99.14 → 67.80 px**, and the navigation
    and the page start 31 px higher, in every view whose entity is in the header (Overview, Teach & beliefs, Evidence,
    Questions, Autonomy, Knowledge, Graphs, Checkpoints, Memory log, Add a phone). It is a consequence of the removal
    the owner ordered, not a redesign, and is kept. Every other header height is unchanged within 0.5 px: the console
    at 320, 390, 430, 820, 1180 and 1440 px in all thirteen views and the locked page, and Pocket unpaired and paired
    (60 px), measured in Chromium against the committed tree.

**Sentences reworded to need no name.** Every audit entry of treatment `none` whose words changed beyond losing a
leading name. They follow section 2, question 4 ("first try the sentence without a name"); they are not the owner's
answer, and each can take the name-only form instead (also in `brand-audit.json`, `reworded_to_need_no_name`):

| Entry | Old | New | Name-only alternative |
|---|---|---|---|
| `console-research-auto` (a control label) | Let NeuroSciFi choose | Choose for me | Let NeuroSF choose |
| `console-phones-start` | Start NeuroSciFi with `nsf start` (it runs Pocket for you), then try again. | Run `nsf start` (it runs Pocket for you), then try again. | Start NeuroSF with `nsf start` (it runs Pocket for you), then try again. |
| `voice-mode-text` | You speak or type; NeuroSciFi answers in text and speech. | You speak or type; answers come as text and speech. | You speak or type; NeuroSF answers in text and speech. |
| `voice-busy` | NeuroSciFi is still answering earlier requests; try again in a moment. | Still answering earlier requests; try again in a moment. | NeuroSF is still answering earlier requests; try again in a moment. |
| `research-rejected-why` | every model sentence failed NeuroSciFi's citation and claim checks | every model sentence failed the citation and claim checks | every model sentence failed NeuroSF's citation and claim checks |

Only a leading name was removed from the two footers and the two voice badges ("NeuroSciFi template reply" →
"Template reply", "NeuroSciFi status from its own records" → "Status from its own records"); the header's "Owner
console" was removed.

Not changed: the home-screen icon and its label "Pocket", the installed app's name "NeuroSciFi Pocket", the favicons,
"Made by NeuroSciFi, not evidence" and every made file's label, the phone setup page's certificate steps, the command
line's words.

**Each state the directive names, and where it lives today**

| State | Where it is today | Brand instance |
|---|---|---|
| Desktop, tablet, phone headers | one header per app, the same markup at every width (`console/web/index.html:5-13`, `pocket/web/index.html:4`); the wordmark is 32 px, 28 px at 480 px and below (`theme.css:79-80`) | `console-header-wordmark`, `pocket-header-wordmark` |
| Navigation and sidebar | console side list (desktop) or tab row (phone) `console/web/index.html:15-29`; Pocket chip row `pocket/web/index.html:8` | none; no brand there today, none added |
| Expanded and collapsed states | does not exist: no collapsible sidebar; the console's list becomes a scrolling tab row on phones | none |
| Welcome and onboarding | the phone setup page (`setup.html`); Pocket's "Not paired yet" nudge (`pocket/web/index.html:7`, no brand); Add a phone in the console | `setup-*`, `console-phones-*` |
| Loading | no splash page in the apps ("Loading…" placeholders carry no brand); Android draws a launch splash from the manifest's `name`, icon and background | `manifest-name`, `manifest-icons` |
| Empty states | carry no brand ("Nothing is kept yet...", "No questions yet...") | none |
| Modals, overlays, menus, settings | the microphone consent box, the voice confirm box, the browser confirm on Forget, the Presence panel (no brand), voice settings (no brand) | `voice-consent`, `console-forget-confirm` |
| Browser titles, favicons, manifests | four page titles plus the `nsf start` forwarding page; favicons on all four pages; the Pocket manifest | `*-title`, `*-favicon`, `manifest-*` |
| Tooltips and accessible labels | no `title=` tooltip names the product today; the wordmark's `aria-label="NeuroSciFi"`; the icon file's `<title>` | `*-header-wordmark`, `icon-asset-title` |
| Product references and system messages | voice and research messages, made-by labels, notifications | sections 6 and 7 |

## 7. Sentences the owner must be told

Four disclosure sentences (seven rows of `docs/ui/feature-parity.json`) change by the name only. Built: each row has
its new `words`; the disclosure gate accepts a change of "NeuroSciFi" to "NeuroSF" and nothing else under the owner's
identity directive and lists the rows it counted, so no `owner_approved_changes` entry was needed or added.

| Rows | Old words | New words |
|---|---|---|
| `console.disclose.voice` | Talk to NeuroSciFi. Questions go through the same research, evidence checks and memory as typed ones; spoken text is a short rendering of the checked answer, with details and citations here. | Talk to NeuroSF. Questions go through the same research, evidence checks and memory as typed ones; spoken text is a short rendering of the checked answer, with details and citations here. |
| `console.disclose.voice-consent`, `pocket.disclose.voice-consent` | Before the first capture on this device: when the microphone is on, NeuroSciFi sends your speech to its own speech recognition on this computer (never to an outside service) and keeps the transcript. Raw audio is not stored unless the owner turns retention on. You can turn the microphone off at any time; capture then stops. | Before the first capture on this device: when the microphone is on, NeuroSF sends your speech to its own speech recognition on this computer (never to an outside service) and keeps the transcript. Raw audio is not stored unless the owner turns retention on. You can turn the microphone off at any time; capture then stops. |
| `console.disclose.voice-check`, `pocket.disclose.voice-check` | A guided test of this device's microphone, speaker, echo cancellation and interruptions. You read five sentences; they go to this computer's speech recognition to be scored and are deleted right after. Only the numbers are kept, in a report on the NeuroSciFi computer. | A guided test of this device's microphone, speaker, echo cancellation and interruptions. You read five sentences; they go to this computer's speech recognition to be scored and are deleted right after. Only the numbers are kept, in a report on the NeuroSF computer. |
| `console.disclose.voice-check-report`, `pocket.disclose.voice-check-report` | Report saved on the NeuroSciFi computer as ${r.file}. No audio was kept. | Report saved on the NeuroSF computer as ${r.file}. No audio was kept. |

Two disclosures that name the product stay word for word: `console.disclose.made-not-evidence` ("... what NeuroSciFi
made from them. Everything it made is marked “made by NeuroSciFi, not evidence” ...") and
`console.disclose.forget-artifact` ("Its bytes and everything NeuroSciFi made from it are deleted ..."): exception 1.

## 8. Intentional exceptions

1. **"Made by NeuroSciFi" stays everywhere it marks a made thing** (the badge, the count line, the Made and kept
   sentence, the Forget warning, and every label and metadata field inside the made files: 13 entries). It is
   attribution, which the directive keeps official; the files leave the app; and the warning on Forget and the
   badges must use the same words as the label inside the file the owner opens, or the owner could wonder whether they
   are different things.
2. **The phone setup page shows the app-icon tile, not the static emblem** (`setup-intro-icon`): it shows a new phone
   the icon its home screen will carry. Its slow pulse stops under "reduce motion", as it does today; adding or
   removing animation is outside this refinement.
3. **Certificate words stay "NeuroSciFi"** on the setup page and in Add a phone (`setup-android-name`,
   `setup-ios-trust`, `setup-verify-*`, `console-phones-cert-path`): they must match what the phone shows, which comes
   from the certificate every paired phone already trusts.
4. **The terminal keeps "NeuroSciFi"** (O22): every string `nsf` prints, its help included, is unchanged; the
   forwarding page `nsf start` opens is a browser page and follows the tab titles.
5. **The installed app keeps its formal name "NeuroSciFi Pocket"** in the manifest (`manifest-name`): it is what an
   install prompt opened from a bare network address shows, and a change does not reach phones that already have it.
6. **Three technical companions change though they are not visible brand** (`voice-pronunciation`, `voice-address`,
   `self-names`): once the apps write NeuroSF, the voice must say it right, must not take "NeuroSF, ..." into a spoken
   request, and must keep "NeuroSF" out of web search queries as it keeps "NeuroSciFi" out today. Without them the
   visible change would break behaviour (directive §5: "Any necessary modification outside the branding scope must be
   explicitly justified").

## 9. The three judgement items

**(i) The terminal's words.** Owner's answer O22: unchanged, as recommended. 65 strings the command line prints name the product in words (58 in 10 command-line
modules, most in `mcs/cli.py` and `setup_cli.py`, and 7 in `start_cli.py`, such as "NeuroSciFi is running." at
`start_cli.py:436`); 21 more are errors, user agents and integration names elsewhere. Recommendation: **unchanged**.
The command line is `nsf` itself, the closest place to the official and technical identity, and tests pin its
sentences (`tests/test_stack_setup.py:412`,
`tests/test_phone_setup.py:303`). I agree with the default.

**(ii) What the voice says.** Owner's answer O23: the voice says **"Neuro S F"**; the self-test sentence says
"This is NeuroSF."; the address accepts "NeuroSF", "neuro s f" and "neuro sf" (not "Neuro's F ..."); `SELF_NAMES` gains
"NeuroSF", "Neuro SF", "Neuro-SF" and "Neuro S F". What
follows is the audit's first recommendation, kept for the record. The speech server is given text; `voice/engines.py:269-292` rewrites names from a
pronunciation table before synthesis, and the table holds `"neuroscifi"` (spoken "NOOR-oh-sigh-fye", checked by a
speech round trip after the RC1 server dropped the unknown word). Spoken strings that name the product today: the
voice check's first sentence "This is NeuroSciFi. If you can hear this sentence clearly, answer yes."
(`voice/selftest.py:42`, spoken in the browser check through `hub.py:1012` and in `nsf voice selftest`), and the
research note whenever an answer has one ("NeuroSciFi note: ...", appended to the spoken reply by `bridge.py:222-227`).
No other reply names it (self-status answers are built from records that do not). A person may also *say* the name
as an address ("NeuroSciFi, ..."), which `commands.py:67` strips. "NeuroSF" has no entry in the table: the engine
would spell it or guess. Recommendation: **the voice always says NeuroSciFi.** Keep the self-test sentence; add one
table entry so a written "NeuroSF" is spoken with the same phonemes; accept "NeuroSF" as a spoken address too.

**(iii) The installed app's name.** Not yet answered by the owner; built at the defaults: A for the installed app
(O24, names unchanged), with the tab titles "NeuroSF · …" (O25) rather than A's bare titles. What the owner sees today and after each option:

| Option | Home screen (iPhone, Android) | Install prompt, Android app settings, launch splash | Browser tab | Already-installed phones |
|---|---|---|---|---|
| **A (recommended)**: `name` "NeuroSciFi Pocket", `short_name` and `apple-mobile-web-app-title` "Pocket" unchanged; page titles lose the prefix | brain icon above "Pocket" (as today) | "NeuroSciFi Pocket" (as today) | brain favicon + "Pocket" | nothing to update |
| B: `name` "NeuroSF Pocket" | as today | "NeuroSF Pocket" | as A | iPhones never update; Android only when Chrome refreshes the installed app (it may ask the owner), so phones show two names for a while |
| C: `short_name` "NeuroSF" | brain icon above "NeuroSF" on new installs only | as chosen | as A | old phones keep "Pocket" |
| D: everything unchanged, titles included | as today | as today | brain favicon + "NeuroSciFi · Pocket" | nothing to update |

A keeps the icon first where people look every day (home screen, tab), keeps the formal name where an app is
identified to the system and to someone deciding to install it from a network address, and changes nothing that an
installed phone cannot pick up. The page-title change reaches installed Pockets after the service worker's cache name
is bumped.

## 10. Where the rules pull against each other, and how this resolves it

- **"Never add a brand element" vs the header correction.** The header correction puts the emblem, as a link, where
  the wordmark is today. That is a substitution in the same place, ordered by the owner, not a new surface; the emblem
  is added nowhere else (not to the gallery, the setup page's header, the voice panel or the made files).
- **"Remove descriptive text from headers" vs "Do not remove functional application labels required for clarity".**
  "Owner console" leaves the header (ADR-100) because it is not needed there for clarity: it stays the tab title,
  the footer and the heading of the locked page.
- **"Return-to-Presence action" on today's layout.** There is no Presence page until 3B. Package 2D links the emblem
  to each app's start (console `#overview`, Pocket `#main`) with descriptions "Back to Overview" and "Back to the top";
  3B changes the target to the Presence page (its section id is `home`, not the element `#presence`, which is the
  header's presence host; section 3) and the description to "Back to Presence". The accessible name "NeuroSciFi"
  never changes.
- **ADR-099's owner decision O1** (default: a compact cut of the reference emblem) predates the identity instruction,
  which says to use the existing icon unchanged. This standard follows the later instruction, as `RESPONSIVE_SPEC.md`
  §4 does; ADR-099's text is its owners' to update.
- **"Prefer rewording without a name" vs disclosures that change "by the name only".** The disclosure rule wins:
  disclosures swap NeuroSciFi for NeuroSF and nothing else; rewording is used only for sentences that are not
  disclosures.
- **"NeuroSF replaces full-name UI wordmarks" vs "NeuroSciFi for attribution".** The made-by labels are attribution,
  not wordmarks: kept (exception 1).
- **"Static, never animated" vs the existing pulsing icon.** The header emblem is static; the existing app icon keeps
  its pulse where it is already used (exception 2), because changing animations outside the brand scope is not
  allowed.
- **The 44 px link box vs the header rows (Pocket's is 39 px).** 44 x 44, taking only the drawn size in the row and
  reaching into the padding (section 3); 3B sets the header heights; growing a header in 2D would be a layout change.

## 11. The smallest central implementation

The pages are hand-written HTML, CSS and plain ES modules with no framework and no build step; brand assets already
come from generators that write marked blocks into the pages and are checked by `--check` and by tests. The
implementation reuses exactly that.

1. **The emblem: the existing generated-block pipeline.** The brand generator (`scripts/brand/`, owned by the brand
   lane) writes an `<!-- nsf-emblem:begin ... -->...<!-- nsf-emblem:end -->` block (the static inline SVG, classes
   only, no `<style>`, `aria-hidden="true" focusable="false"`) into `console/web/index.html` and
   `pocket/web/index.html` where the `nsf-wordmark` block is today, and a `/* nsf-emblem:begin */` block into
   `presence/web/theme.css` with the `--em-*` colours for both themes and the `.nsf-em` sizing rule. The `nsf-wordmark`
   blocks leave both pages and `theme.css` (the wordmark stays in brand files only). The `<a id="emblem">` wrapper and
   its hidden hint are two hand-written lines in each page, outside the generated block, so the generator never owns
   behaviour.
2. **Size: three custom properties.** `--emblem-size` (28 / 32 / 36) and `--emblem-target` per device class, defined
   once in the shared design system beside the other size tokens (`RESPONSIVE_SPEC.md` §6, token table), used by one
   `.nsf-emblem` rule. No per-app copies.
3. **One CSS rule set for the link**, built inside the generated `/* nsf-emblem */` block of
   `presence/web/theme.css` (both apps load it), beside the `--em-*` colours and the sizes: box and centring; the focus
   ring is the shared `:focus-visible` rule of `ui.css`. The box's margins (section 3) are in the same rule, one for
   both apps. The console's `.brandline`, `.brand` and `.product` rules and Pocket's `.brand` rule went; the console
   keeps the old `margin-right: auto` role as `margin-inline-end: auto` (`.top > .nsf-emblem`); nothing else in the
   headers moves (the tablet console header's single row is the exception recorded in section 6).
4. **Strings: edited in place.** About a dozen literal sentences change (section 6). The Pocket shell cache name in
   `sw.js:1` goes up by one (and in `tests/js/offline_check.mjs:26`) so installed Pockets fetch the new files.
5. **Three companion one-liners**: a `"neurosf"` pronunciation entry (`voice/engines.py:255`), the spoken address
   (`voice/commands.py:68`), `SELF_NAMES` (`webcortex/intent.py:134`).
6. **The inventory**: new `words` for the seven disclosure rows (name only, no approvals); the seven `nsfwm-*` ids left
   `structural_ids` of console and Pocket, and `emblemHint`, `nsf-em-stroke` and `nsf-em-fill` went into it. The
   emblem link is a control: one row per app, `console.header.home` ("Go back to the Overview from any page by
   choosing the brain icon in the header") and `pocket.header.home` ("Go back to the top of the page ..."), target
   Presence in every mode.

**Not centralised, on purpose.** The visible name is *not* put in a shared constant or a "brand config" module. The
sentences are few and stay literal, so the disclosure gate keeps comparing the exact words a person reads with the
page (`said()` in `tests/console/test_feature_parity_inventory.py:82` reads string literals and HTML text; a `${NAME}`
would hide the name from it), translators and reviewers see whole sentences, and the scan test below enforces the
spelling instead. The two identical `NOTE_LEAD` constants (`reasoning.py:3155`, `sense.py:256`) stay two: merging them
is a refactor outside this scope; the scan test checks both. The made-file labels stay where they are.

## 12. The checks that keep it true

Built as `tests/test_brand_identity.py` (pure Python, items 1 to 3 and 5 to 7 below; the terminal's help strings and
the tab titles as well), reading `brand-audit.json` as its allow-list. Item 4 was checked by captures in package
2D-build, not by a committed browser test:

1. **No visible full name outside the allow-list.** Scan every file under `src/neuroscifi/*/web/` (HTML text and the
   `title`, `aria-label`, `alt` and `content` attributes; JS and JSON string literals) and the string literals of the
   web-writing modules listed in the audit's completeness block, for `NeuroSciFi` in any spelling; each hit must match
   an entry whose treatment is `neuroscifi-full` or `unchanged-technical`, by file and by its words (not by line
   number, which drifts): the piece equals the entry's words, a quoted string or a quoted element's text, or holds one
   of them whole with every name inside it; a bare name in another sentence or element fails. Literal pieces joined
   by `+` and constant template or f-string slots are read joined. The scanned modules include every module of
   `src/neuroscifi` that names the HTML media type or writes a document head, except those listed with a reason.
2. **NeuroSF only where the audit says, spelled right.** Every case-insensitive `neurosf` in the same scope is exactly
   `NeuroSF` and belongs to an entry that puts it there (`neurosf-text`); a new one fails until it has an entry. This is the guard against
   NeuroSF becoming decoration.
3. **The header emblem.** In each app page: exactly one `a#emblem` inside the header, `aria-label="NeuroSciFi"`, an
   `href` to the app's home, containing only the generated SVG (`aria-hidden="true"`, `focusable="false"`, no
   `<title>`, no `<style>`, no `animation`); no text node inside the link and no `.nsf-wm` anywhere in the page;
   beside it only `<span id="emblemHint" hidden>`; no other `nsf-em` drawing outside the generated blocks; nothing but
   the emblem link, the entity host and the status chip in the header.
4. **In a browser** (Playwright, both themes, at 390x844, 820x1180 and 1440x900): one link named "NeuroSciFi" in the
   banner landmark; its SVG box is 28 / 32 / 36 px; it receives focus right after the skip link and shows the focus
   ring; Enter goes home; axe passes; the header height is unchanged from the before-images, except the tablet
   console header's single row (section 6, item 12).
5. **Label in name.** Every control whose visible text contains NeuroSF has that text inside its accessible name
   (none is a control today; the check stops one being added wrongly).
6. **Asset hashes and generated blocks.** The icon hash lock stays (`tests/test_brand_wordmark.py:21-25`); the
   generator's `--check` covers the new `nsf-emblem` blocks; the palette rule allows `--em-*` only inside that block
   (ADR-099, `tests/console/test_palette_rule.py:21`).
7. **Speech and search.** `speakable("NeuroSF note: x")` carries the phonemes of "Neuro S F";
   `intent.query_text("NeuroSF's learning rule")` does not contain "NeuroSF"; a request "NeuroSF, what is X" is parsed
   as "what is X".
8. **The existing disclosure gate**, which counts the seven rows as changed by the name only.

Tests that pin today's brand text or assets and change with the implementation are listed per entry in the audit's
`tests_pinning`; in short: `tests/test_brand_wordmark.py:117,123` (the header wordmark; the file is being edited by the
brand lane, so its lines move), `tests/console/test_feature_parity_inventory.py:263,282,321,384`,
`tests/console/test_palette_rule.py:21`, `tests/e2e/test_console_uat.py:491`, `tests/e2e/test_t4_ux.py:165`,
`tests/js/offline_check.mjs:26,46`, `tests/e2e/test_pocket_push_e2e.py:157`,
`tests/voice/test_hub_transcripts.py:36`, `tests/webcortex/test_sense.py:100,322`,
`tests/inference/test_inference_reasoning.py:1020,1111,1113,1118,1155,1158,1160`.

## 13. What this standard does not change

The layout and the navigation of both apps; the Presence entity, its sizes, motion and behaviour; the colours (the
emblem's own hues are the scoped brand exception already allowed for the wordmark); the typefaces and type sizes; every
feature, route, control, address and limit; the command line; the documentation; every technical identifier in
section 5; the brain icon file and the home-screen icons.

## 14. How complete the audit is

`occurrences.py` lists every occurrence of the name forms (case-insensitive `neuroscifi`, also with a space or a
hyphen between its parts, `neurosf`, and `nsf` at the start of a word) in every text file under
`src/neuroscifi/*/web/` and in the 26 Python modules that write HTML, files or strings a person meets in the web apps
(`console/server.py`, `console/artifacts.py`, `pocket/server.py`, `pocket/setup_page.py`, `pocket/push.py`,
`pocket/tls.py`, `presence/__init__.py`, `start_cli.py`, `voice/bridge.py`, `voice/hub.py`, `voice/transcripts.py`,
`voice/selftest.py`, `voice/engines.py`, `voice/commands.py`, `webcortex/reasoning.py`, `webcortex/sense.py`,
`webcortex/intent.py`, `artifacts/make/{documents,explorable,datafiles,raster,solids,sound}.py`, `artifacts/store.py`,
`self_description.py`, `provenance.py`). `check_complete.py` assigns each one to an audit entry (a product-name
occurrence on an entry's line) or to a named class, and fails on anything left over. Both are kept in the audit
lane's scratch folder (`p_brand_audit/`). Run:

```sh
CAP=4G .omc/bin/capped .venv/bin/python <scratch>/p_brand_audit/check_complete.py
```

Result on `dc64085`: **869 occurrences, 0 unclassified.**

| Scope | Occurrences | Audit entries | Technical, unchanged | Comments and docstrings | Terminal | Log | Model prompt |
|---|---|---|---|---|---|---|---|
| web folders | 599 | 40 | 521 | 38 | 0 | 0 | 0 |
| web-writing Python | 270 | 25 | 135 | 88 | 7 | 12 | 3 |
| **total** | **869** | **65** | **656** | **126** | **7** | **12** | **3** |

The 656 technical occurrences by class: CSS classes, ids and DOM names 454 (most of them the wordmark's generated
markup and the `nsfv-` and `nsf-xp-` styles), command names 102, process, thread and server names 16, storage and
cache keys 15, file paths and URLs 12, Python module names 10, protocol labels and headers 18, schema ids 8, events 6,
environment variables 5, JS identifiers 4, media types 3, the transcript speaker value 3. The 65 occurrences fall on
the lines of 61 entries; the other 14 entries carry no name form in their text: icons and favicons (9), the home-screen
labels "Pocket" (2), the header's "Owner console", the open-page notification, and the spoken address
(`voice-address`). Every entry's `file:line` was read back, ids are
unique, and the JSON parses.

Outside that scope (`out_of_scope_default` in the audit, unchanged): 65 terminal strings (section 9), 21 other Python
messages and integration names, 274 lowercase technical identifiers in the rest of `src/`, 370 mentions in the
documentation (67 files), 128 more comments and docstrings, 3 test names, 12 log prefixes, 4 model prompts.

## 15. What the audit could not settle

- Which manifest field each Android launcher, install sheet and task switcher shows varies by browser and version; the
  table in section 9 follows Chrome on Android and Safari on iOS as documented, not as tested on a phone.
- How the speech engine says "NeuroSF" with its table entry was not heard: the Kokoro to Whisper round trip needs
  the speech servers, which package 2D-build did not start. The phonemes are the "neuro" of the checked "neuroscifi"
  entry and misaki's names of the letters S and F.
- The light-theme emblem colours and the legibility at 28 px were measured by the brand lane and settled by O1.
- Line numbers in `tests/test_brand_wordmark.py` are as of this audit; the brand lane is editing that file.

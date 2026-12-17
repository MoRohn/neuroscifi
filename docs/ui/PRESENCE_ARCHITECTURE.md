# Project PRESENCE: the architecture every package builds against

Work package 2A, 2026-12-02. **Status: a design, proposed on branch `presence`; nothing in it is built and nothing
is approved by the owner.** It turns the owner's directive (`.omc/handoffs/presence/DIRECTIVE.md`) and the plan
(`.omc/plans/presence-plan.md`, decisions AD-1 to AD-10) into contracts precise enough that two packages working at
the same time produce parts that fit. The decisions behind it are recorded as ADR-094 to ADR-108 in
[ARCHITECTURAL_DECISIONS.md](../architecture/ARCHITECTURAL_DECISIONS.md). Where each existing capability goes is
the `target` of every row of [feature-parity.json](feature-parity.json) (readable copy:
[FEATURE_PARITY.md](FEATURE_PARITY.md)).

Paths are under `src/neuroscifi/` unless they start with `docs/`, `tests/`, `scripts/` or `.omc/`. A `file:line`
reference is to the tree of 2026-12-02 on branch `presence` (commit `dc64085`). Where this document and the plan
disagree, this document is the later reading and says why; where it and the directive disagree, the directive wins
and the disagreement is a defect of this document.

Who decides what is still open: `.omc/handoffs/presence/OWNER_DECISIONS.md` lists every point that is the owner's,
with the default that applies until the owner answers (section 13 maps the old ids to it). Every size, breakpoint,
duration and device class is in [RESPONSIVE_SPEC.md](RESPONSIVE_SPEC.md), the only source of numbers; this document
repeats none of them. Which test proves each of the directive's scenarios is in
[PRESENCE_VALIDATION_MATRIX.md](PRESENCE_VALIDATION_MATRIX.md).

**Changed after the independent review (2026-12-02, `.omc/handoffs/presence/CRITIC_PHASE2.md`, findings F1-F13).**
- Sizes now live in RESPONSIVE_SPEC only. On a phone in Workspace the entity stays in a band above the work, never in
  the header (4.4).
- The move between hosts is corrected: the figure is animated, from its top-left corner; the size class is read from
  layout size; stacking and focus are kept; CSS View Transitions are rejected (4.3).
- The composer reads its task's state from the research poll, widened while a task it started is active (7.3). It
  keeps the web-off recovery and the upload state (7.1, 7.2), and the `next()` transition function is gone (7.2). The
  privacy sentence is on each app's settings page (7.1; owner decision O27).
- The attention chip lights from the Presence channel and from every microphone and sensor; the menu repeats its
  entries (6.2, 6.3).
- The menu opened by touch does not raise the keyboard (6.2).
- "What it is doing now" stays under Presence (3.2).
- Knowledge and graph items open in Workspace (8.4).
- The census counts two ways and reports both against the 50 % direction (11; owner decision O2), and the inventory
  has a frozen baseline (11, 12).

**Changed after the second review (2026-12-02, `.omc/handoffs/presence/CRITIC_PHASE2_RECHECK.md`).**
- The inventory gate is described as the inventory lane builds it: rows point into `src/neuroscifi/`, scripted names
  are checked, approvals are single differences citing an id of `owner_decisions`, the name-only rule is code, and
  `recovery` and live-region rows exist (11, 12 rule 6).
- The move cannot be hidden by a stacking context: `stage-moving` sets only `z-index`, no ancestor of a host is
  animated, the content animation applies to a section's children other than the stage host, and the last box is
  measured after layout (4.3).
- The widened poll resumes on `visibilitychange` and when the console comes back online (7.3).
- The privacy sentence is not in the composer: it is on the console's `#privacy` and Pocket's `#spark`, in the same
  words (7.1, 3.2, 3.3; owner decision O27).
- Full screen keeps the entity in its adjacent host (2.1, 4.4; owner decision O19, default (b)).
- "Turn it on" calls `showWebOff` (7.2); the composer's controls have two slots (7.1).
- The Theme and Motion select lines of `test_presence.py` are re-specified by 5E (3.5).
- The section 12 rules are numbered once each; sizes and durations repeated here now point to RESPONSIVE_SPEC.

**Changed by the owner's identity instruction (2026-12-02, `.omc/handoffs/presence/IDENTITY_DIRECTIVE.md`).** The
header emblem is the existing brain icon, the same drawing with heavier lines for small sizes (the owner's answer A2
to O1), with nothing beside it (6.1; ADR-099, ADR-100). Product names on
screen follow the identity standard: "NeuroSF" only where a name is needed, "NeuroSciFi" as the official and
accessible name (12, rule 7; ADR-108). Package 2D-build makes the header and wording change before Phase 3 (6.1).

---------------------------------------------------------------------------------------------------------------------

## 1. The idea in plain words

Today NeuroSciFi's console opens on an eight-card dashboard with a thirteen-link sidebar, and Pocket is one long page
of sections. After PRESENCE, both open on the entity: large, centred, alone with a quiet line of words and one place to
ask. Nothing that exists today goes away; it moves behind one menu, into four groups (Presence, Workspace, Mind,
System). When you start real work (a research question, a report, something made), the screen reorganises around the
entity: it slides aside and the work takes the space. When you open a management page, the entity shrinks into the
header. It is always the same entity: it is never redrawn from scratch, it never restarts, and it only shows what the
system is really doing.

Three rules hold everywhere:

1. **One entity per page, moved, never re-created.**
2. **The address says where you are.** Every view has a `#` address; every address that works today keeps working.
3. **What a device may do is decided by its pairing and the server, never by the screen size or the mode.**

---------------------------------------------------------------------------------------------------------------------

## 2. The three presentation modes (a state machine)

### 2.1 What a person sees in each mode

| Mode | What is on the screen | Where the entity is (its *host*) |
|---|---|---|
| **Presence** | The emblem (upper left), the menu button (upper right), the attention chip only when something needs you, the entity large in the centre, its state word, one line (owner decision O3), and the composer below. On Pocket before pairing: one line saying how to pair. Nothing else. | `hero`: centred, at the directive's size for the device (RESPONSIVE_SPEC §2.4) |
| **Workspace** | The same header; the work (a report, research history, an artifact, questions to answer, one knowledge item, one graph) takes most of the space; on research the composer stays for a follow-up. | `adjacent`: beside the work on wide screens and on phones held sideways; above it on an upright tablet (a strip) and an upright phone (a band). Never the header, not even when one item is expanded to full screen (owner decision O19, default (b)): the entity is the hero of every view where you ask, research or read an answer (the owner's standing rule) |
| **Control** | The same header; a management page (settings, logs, checkpoints, devices, knowledge lists, graphs). Dense pages are allowed here because you asked for them. | `compact`: a small figure in the header, beside the attention chip and the menu button |

A fourth state exists only in the console: **locked**, before a valid session key has arrived (today's locked page,
`console/web/index.html:16-20`). It shows the header and the locked text; the entity sits in `compact` and says it is
not signed in (`interpreter.mjs:83-86`).

### 2.2 The states and the events that move between them

The mode is never stored on its own: it is a property of the current address (section 3). Every event below either
changes the address or changes nothing.

| Event | What triggers it | Effect |
|---|---|---|
| **route** | a menu choice, a link in a page (for example the report's "review them under Knowledge", `console.js:2085-2086`, or `location.hash = '#research'` at `console.js:544`), the browser's back or forward button, an address typed or opened from a shortcut | the mode of the new address; the entity moves to that mode's host |
| **work started** | the composer's submit gets back a real task (the server returned a task id) or a stored answer (`kind: 'history'`, `console.js:3158-3161`) | go to `#research` with that task open: Presence to Workspace |
| **work not started** | the submit was refused for private details, asked for clarification, failed, was held (writes paused) or is waiting offline | no route change; the composer shows the request state (section 7) |
| **open a report** | "Open" on a research task (anywhere) | `#research` with the task open (Workspace) |
| **open an artifact** | choosing an item that was made or kept | `#artifacts` with the item shown (Workspace) |
| **open an item** | choosing one item in Knowledge or one graph in Graphs | `#knowledge/<id>` or `#graphs/<id>`: the item in a Workspace reading view (section 8.4). The lists stay Control pages |
| **emblem** | activating the emblem in the header | `#presence` (Presence) |
| **Esc** | the Escape key | closes the topmost layer first, in this order: a dialog (menu, attention list, confirmation), the entity's details panel (`presence.mjs:100`), an open inspector. Only when none is open **and** the mode is Workspace **and** the focus is not in a text field that holds text does Esc leave: an item view (`#knowledge/<id>`, `#graphs/<id>`) returns to its list; every other Workspace page goes to `#presence`. Esc never leaves a Control page (forms there would lose their place) and never discards a draft |
| **back** | the browser's back button or gesture | the previous address, so the previous mode. There is no second history of its own |
| **unlock / lock** (console) | a valid `#token=` arrives (`console.js:3310-3318`) / the key is refused (`console.js:3294-3306`) | locked to the address's mode (an empty address means `#presence`) / any mode to locked |
| resize, rotate, theme change, menu opened | | **nothing**: the mode and the host stay; only the host's layout and size follow the device class (section 4.4). Rotating also keeps the reader's place in the work and the focus (RESPONSIVE_SPEC §2.4) |

```
           route / emblem / Esc(from Workspace)            route / open report / open artifact / work started
   ┌──────────────────────────────────────────────┐    ┌───────────────────────────────────────────────┐
   │                                              ▼    │                                               ▼
 [Control] ◀──── route ────▶ [Presence]  (default)  ──┘                                         [Workspace]
   ▲  compact host             hero host                                                       adjacent host
   └──────────────────────────────── route ───────────────────────────────────────────────────────┘
 [locked] (console only) ── unlock ──▶ the mode of the address; any mode ── lock ──▶ [locked]
```

### 2.3 What the page's root element says in each state

`<html>` carries the state as data attributes, so CSS lays the page out and tests can read it. Nothing else may hold
the mode.

| State | `html[data-mode]` | `html[data-group]` | `html[data-view]` | entity's `data-place` |
|---|---|---|---|---|
| Presence | `presence` | `presence` | `presence` or `voice` | `hero` |
| Workspace | `workspace` | `workspace`, or `mind` for an item view | `research`, `questions`, `artifacts` (console); `research`, `field` (Pocket); `knowledge` and `graphs` while an item is open, with `html[data-item]` holding the item's id | `adjacent` |
| Control | `control` | `mind` or `system` | the destination's `id` (section 5), for every existing console view exactly today's name | `compact` |
| locked | `locked` | absent | absent | `compact` |

`data-view` keeps today's meaning and values for every existing console view (`console.js:3337` at commit dc64085, before PRESENCE; the shell sets it now, `shell.mjs:51-52`), so every test that
waits on `html[data-view='research'][data-inflight='0']` keeps working. `data-app` (`console` / `pocket`) stays as it
is (`console/web/index.html:2`). The entity's root keeps `data-size` (`presence.mjs:146`) and `data-place`, whose
values change from today's `dock` / `header` (`presence.mjs:170`) to `hero` / `adjacent` / `compact`. That change is
4A's: after 3B, `presence.mjs` is unchanged, so `data-place` reads `dock` in the hero hosts (`#stageHero`, the Voice
page's) and in `#stageAdjacent` (all carry `data-presence-dock`), and `header` in the compact host `#presence`.

### 2.4 What must never happen

1. **The entity is never re-created.** One `Presence` per page (section 4.1). A route, a mode change, a theme switch,
   a resize, a rotation or a move between hosts re-parents the same element; the SVG element, the engine and the one
   frame loop survive (`presence.mjs:163-171`, `renderer.mjs:124-174`).
2. **Authorisation is never inferred from a mode or a viewport.** The server decides what a key may do, as today. In
   the browser:
   - no control's presence in the page, or whether it is enabled, may depend on `matchMedia`, the width, the height,
     the pointer type or the mode; CSS may rearrange and restyle, but every control of a destination is reachable at
     320 px and at 2560 px alike;
   - the menu lists the same destinations at every viewport; on Pocket it lists only Pocket destinations (section 5),
     so nothing owner-only can appear there;
   - a destination that the server has not allowed (Pocket research while the owner has it off, `research-ui.mjs:88`)
     is listed or hidden by the **server's answer**, exactly as Pocket's links are today (`pocket/web/index.html:8` before PRESENCE (commit dc64085),
     `#navresearch` hidden until allowed).
3. **A mode change starts nothing by itself.** No microphone, camera, sensing, notification permission, autonomy
   switch or network request is triggered by entering a mode or a destination, beyond the destination's own loader
   that runs today (`console.js:3332-3335`). Opening `#voice` mounts the panel; the microphone still needs your tap
   and consent (`voice-ui.mjs:46` onward; consent unchanged).
4. **Active privacy-sensitive work is never hidden by a mode.** Whatever is shown, a live microphone, live sensing,
   pending questions and a stopped server light the attention chip (section 6.3).
5. **No second animation loop.** The move between hosts is a Web Animations API animation (run by the browser's
   compositor), never a `requestAnimationFrame` loop of its own.

---------------------------------------------------------------------------------------------------------------------

## 3. The route table

### 3.1 How an address is read (both apps)

In order, the first rule that applies decides:

1. An empty address or `#` → `#presence`.
2. An address the app consumes before routing: the console's `#token=…` (`console.js:3310-3318`) and Pocket's
   `#pair=…` (`mobile.js:9-20`). Both remove themselves from the address bar (`history.replaceState`) as today. After
   `#token=` the console shows `#presence`; after `#pair=` Pocket opens `#spark` with the code filled in (today it
   scrolls there, `mobile.js:516-524`). **The order is fixed by how the scripts load:**
   - Pocket: `mobile.js` is a deferred classic script listed before every module (`pocket/web/index.html:2`), so it
     runs first and reads `#pair=` before the shell exists (`mobile.js:16-22`). Its `replaceState` writes
     `location.pathname + location.search + '#spark'` instead of no hash (3C changes that one expression), so the
     shell's first `resolve()` sees `#spark` and opens it; the code itself never reaches the router or the history.
     A `#pair=` link opened while Pocket is already open arrives as a `hashchange`: the shell's `intercept` hands it
     to the same reader (3C exposes it to `pocket-boot.mjs`), which removes it from the address at once in the same
     way.
   - Console: `takeToken()` (`console.js:3310`, handed out as `consoleApp.intercept`) runs at load in
     `console-boot.mjs`, before the entity starts its channel and before `mountShell` (3B: taken any later, the entity
     would show "Not connected" until the token arrived); on a later `hashchange` the shell calls `intercept` first,
     which is `takeToken`. The shell never routes an address that still holds `#token=`. The token leaves the address
     at once (`history.replaceState`, no history entry of its own); once the header has loaded and the shell has
     opened Presence, the bare address becomes `#presence` the same way (written then, not during the page's load,
     where the browser would start the Tab order at the header's `#presence` host). Should `console-boot.mjs` not run
     (one of its imports failed), `console.js` takes the token itself once the page's scripts have run
     (`DOMContentLoaded`, `console.js:3503`), so it never stays in the address or in history. In that case only (the
     shell was never attached) the locked notice says "This page did not load completely. Reload it.", since opening
     the URL again would fail the same way.
   - Console, until 5E builds the item views: `consoleApp.intercept` also replaces `#knowledge/<id>` and
     `#graphs/<id>` by the list's address (`dropItem`, `console.js:3322`), so no page shows an item that nothing
     opens.
3. The `hash` (or one of the `legacy` hashes) of a destination of this app → that destination. An **item address**
   `#<hash>/<id>` (only for destinations whose entry declares `item`, section 5.1: `#knowledge/<id>`,
   `#graphs/<id>`) → that destination's item view in Workspace mode.
4. **The anchor rule:** the id of an element that lies inside a destination's sections → that destination, then the
   element is focused (if it can take focus) and brought into view, at once under reduced motion; one path for a
   mouse, the keyboard and code. The console brings it into view once more when that page's own loads have settled,
   if it still has the focus and the person has not moved on (a wheel, a touch, a key or a press since the route
   cancels it; `console.js` `keepInView`): lists above it may have grown. This keeps every in-page link
   working: Pocket's
   `#sensor`, `#mark`, `#review`, the manifest shortcuts (`pocket/web/manifest.webmanifest`: `/#workspace`, `/#mark`,
   `/#sensor`), and any console anchor such as `#reportCard` or `#webEnable`.
5. The id of an element outside every destination's sections (the skip link's `#main`) → **no route change**; the
   browser's own anchor behaviour applies.
6. Anything else → `#presence`.

**A destination that is not allowed.** When rule 3 or 4 finds a destination that `isAllowed` refuses (Pocket's
Research or Voice once the paired Spark has not allowed them: the same condition that hides `#navresearch` and
`#navvoice` today, `research-ui.mjs:128` before PRESENCE (commit dc64085)), the shell opens `#presence` instead and
replaces the address with `#presence`; for Research the composer's status line shows the Spark's existing words
("Research is not available from this Spark.", `research-ui.mjs:88`), written only when a paired Spark has answered
(`pocket-boot.mjs` `onRoute`) and cleared when a pairing is made. While the answer is not known (`isAllowed` returns
`null`), the shell opens the destination and the app decides what that shows. Pocket's Research is not known while
the device is not paired (`pocket-boot.mjs` `caps`: a pairing kept in the vault may still be restored), and an
unpaired Pocket has nothing to show there (before PRESENCE the section stayed hidden), so Pocket opens Presence with
the pairing nudge and no refusal, and opens Research once a pairing is made or restored and the Spark allows it
(unless the person has gone on to a page where pairing does not happen). If the answer comes back `false`, the
redirect above happens. This covers a reload or a bookmark of `#research`, the notification's `/#research` with
Pocket closed (`pocket/web/sw.js:25-30`) and the manifest shortcuts.

**The skip link.** The shell handles the skip link's activation itself: it moves focus to `<main>` and cancels the
navigation (`preventDefault`), so the address never becomes `#main` and the page stays where it is. Should a page be
loaded with an address that rule 5 matches (an old bookmark of `#main`), there is no current destination to keep:
the shell opens `#presence` and replaces the address with `#presence`. Before PRESENCE (commit dc64085) the skip link (`console/web/index.html:4`,
`href="#main"`) fired `hashchange`, and `route()` turned every unknown name into `overview` (`console.js:3333-3334`),
so "Skip to content" on any view jumped to the Overview page; this rule fixes that defect.

Query strings are not routes: Pocket's share target `/?share_url=…` (`research-ui.mjs:948-957`) keeps working as it is.

### 3.2 Console destinations

Existing addresses keep their names, their section ids and their heading ids. New ones are marked **new**.

| Address | Mode | Group | Menu label | What is there (row ids in `feature-parity.json`) |
|---|---|---|---|---|
| `#presence` **new, default** | presence | Presence | Presence | entity (hero), state word and line, composer (the research form moved out of `#research`: `console.research.ask`); "What it is doing now / what we were just doing" (`console.overview.now`) inside the entity's details panel, closed at rest (directive §8, line 825: current cognitive activity belongs to Presence) |
| `#voice` | presence | Presence | Voice | the voice panel beneath the entity (`console.voice`) |
| `#research` | workspace | Workspace | Research | report, history, the web-off notice, the composer for a follow-up (monitors, web settings, provider health and the language model left it: ADR-119) |
| `#questions` | workspace | Workspace | Questions | questions waiting for your answer |
| `#artifacts` | workspace | Workspace | Made and kept | make, upload, shown, kept |
| `#knowledge` | control | Mind | Knowledge | `console.knowledge` (the list); `#knowledge/<id>` opens one item in Workspace (section 8.4) |
| `#monitors` **new** | control | Mind | Monitors | the monitors (from Research: `console.research.monitors`, `console.disclose.stop-monitor`, `console.limit.monitor-hours`; ADR-119, the owner's answer 2 of 2026-12-08); second in Mind |
| `#teach` | control | Mind | Teach & beliefs | `console.teach.*` |
| `#evidence` | control | Mind | Evidence | `console.evidence.*` |
| `#graphs` | control | Mind | Graphs | `console.graphs.*` (the list); `#graphs/<id>` opens one graph in Workspace (section 8.4) |
| `#memory` | control | Mind | Memory log | memory log, deletions, decisions, browse, and the memory inventory (from Overview); stays a Control page (owner decision O17) |
| `#growth` **new** | control | Mind | Growth | development counters, what it imagined, curiosity (from Overview and Research) |
| `#overview` | control | System | Overview | birth record, regulation, resources, instance metadata (from the header), provider health and language model (from Research) |
| `#autonomy` | control | System | Autonomy | `console.autonomy.*` |
| `#checkpoints` | control | System | Checkpoints | `console.checkpoints.*` |
| `#phones` | control | System | Add a phone | add a phone or tablet |
| `#places` **new** | control | System | Allowed places | the folders where the agent may act when asked: allow one (look only or change files; an hour, today, a week or until removed) and remove one (Day 1 package 5; `nsf nervous` keeps every other kind of place) |
| `#learned` **new** | control | System | What it has learned | what the agent learned by itself, within fixed limits, each with Undo; no switch and no question (Day 1 package 8; the same list as `nsf learned`) |
| `#privacy` **new** | control | System | Privacy and web | the web settings (from Research): web access, autonomous research, research from phones, sandboxed rendering, latest questions on phones; and the privacy sentence `askHelp` (row `console.disclose.ask`, from the research form; section 7.1, owner decision O27) |
| `#appearance` **new** | control | System | Appearance | theme, motion, motion intensity, model doodles (today in the entity's panel, `presence.mjs:73-89`; the panel keeps a link here) |

Four pages keep the names of today's sidebar in the menu, "Overview", "Teach & beliefs", "Memory log" and "Add a
phone", until the owner decides otherwise (open decision O28, which proposes "Status", "Teach and beliefs", "Memory"
and "Devices"); their search keywords hold the proposed words, so "status", "devices", "pairing" and "memory" find them.
`#overview` keeps its address and its heading id `h-overview`; its search keywords include "status" and "health". The plan's separate `#health` is folded into it: two pages for the same kind of
reading would be the redundant navigation §8 forbids. Ids that already exist make three other names impossible:
`id="presence"` is the entity's header host (`console/web/index.html:7`), so the Presence page's section is `home`
(the address is still `#presence`; rule 3 finds the destination before rule 4 could find the element);
`h-self` is taken (`index.html:42`) and `development` is taken (`index.html:459`), so the new Mind page is `#growth`.

### 3.3 Pocket destinations

| Address | Mode | Group | Menu label | Sections it shows (row ids) |
|---|---|---|---|---|
| `#presence` **new, default** | presence | Presence | Presence | `home` (new: hero host, line, pair nudge before pairing, "What your Spark is doing" behind the entity's details), composer (`#researchform` moved out of `#research`; the privacy sentence of `#researchhelp` goes to `#spark`, section 7.1) |
| `#voice` | presence | Presence | Voice | `voice` |
| `#research` | workspace | Workspace | Research | `research`: answers, one answer, waiting to send, saved for offline |
| `#workspace` | workspace | Workspace | Field session | `workspace`, `sensor`, `mark`, `review` (owner decision O8, default (a); the anchors `#sensor`, `#mark`, `#review` open this page at that section, its heading focused; Sense has no entry of its own, which would open the same page: decision PRESENCE-NAV-POCKET, directive §8 "Avoid redundant navigation mechanisms that perform the same function."; a search for "sense" finds this page) |
| `#localmem` | control | Mind | Memory | `localmem` |
| `#evening` | control | Mind | Evening review | `evening` |
| `#spark` | control | System | Spark | `spark`; and moved into it: research node, "notify me", push notices, and the privacy sentence of `researchhelp` (row `pocket.disclose.research`; section 7.1, owner decision O27) |
| `#appearance` **new** | control | System | Appearance | theme and motion (today in the entity's panel; package 5F; owner decision O14) |

Pocket today has no router (`pocket/web/index.html:8` before PRESENCE (commit dc64085): links scroll one long page). With PRESENCE it shows one
destination at a time; every old link still lands on the same content (rules 3 and 4). `#research` and `#voice`
stay listed only when the Spark allows them (`mobile.js` and `research-ui.mjs` decide that today; nothing about it
changes). Two pages keep the words of today's links in the menu, "Memory" and "Spark", until the owner decides
otherwise (open decision O28, which also proposes "Memory on this device" and "Your Spark"); their page headings
("Device memory", "Your Spark") are unchanged, and their search words hold the proposed names. The switches "Notify me
when a question finishes" and push notices are on `#spark` (their rows' target); the composer's status line, where
research-ui.mjs says what they did, stands at the end of `#spark` while that page is open (`pocket-boot.mjs` `show`). Evening review is placed in Mind, not in the Field session: it reviews what was learned and forgets it,
which is the Mind group's "Learning" and "Memory" (directive §8). This is owner decision O8, default (a); the owner
may move it. The name `#workspace` for the Field session page is kept because outside links (the manifest
shortcut) use it, although "Workspace" is also the name of a mode and a group.

The phone setup page (`pocket/web/setup.html`) and the Presence gallery (`presence/web/gallery.html`) are separate
pages with their own addresses; they are not destinations of the shell and keep their own layout (their rows carry
`route: null`).

### 3.4 Addresses that must keep working, and the tests that pin them

| Address or link | Today | After PRESENCE | Pinned by |
|---|---|---|---|
| every console view `#overview` … `#phones` (`console.js:7-8`) | opens the view | opens the same view, in its mode | `go()` helpers below; 7A's parity e2e |
| `#token=…` | unlocks, then Overview | unlocks, then Presence | `tests/e2e/test_console.py:576` and every console e2e fixture |
| `#pair=…` | fills the code, scrolls to Your Spark | fills the code, opens `#spark` (the order: section 3.1 rule 2); the code is in neither the address nor the history | Pocket e2e pairing tests; `test_pocket_pwa_e2e.py::test_pair_link_opens_your_spark` (6C, new) |
| `#knowledge/<id>`, `#graphs/<id>` **new** | (no such address) | opens that item in Workspace; back returns to the list | `test_workspace_presenter_e2e.py` (5D, new) |
| `/#research` while the Spark has research off | scrolls to a hidden section | paired: opens `#presence` with "Research is not available from this Spark."; not paired: opens `#presence` with the pairing nudge, then `#research` once paired and allowed | `test_pocket_pwa_e2e.py::test_research_link_when_research_is_off` (6C, new) |
| `/#research` from a notification (`pocket/web/sw.js:25-30`) | scrolls to Research | opens `#research` | `tests/js/offline_check.mjs` (worker code) |
| `/#workspace`, `/#mark`, `/#sensor` (manifest shortcuts) | scroll | open the Field session at that section | `tests/test_mobile_http.py:195` |
| Pocket's `#spark` link in the pair nudge (`pocket/web/index.html:10`) | scrolls | opens `#spark` | Pocket UAT |
| `#knowledge` set by the report (`console.js:1814`) | opens Knowledge | the same | `tests/e2e/test_console_research.py` |
| `#main` (skip link) | jumps to Overview (defect) | moves focus to the main area; no route change and no change of address; a page loaded with `#main` opens `#presence` | `tests/e2e/test_a11y_tree.py:118` (focus order); `test_console.py::test_skip_link_keeps_the_page` (3B, new) |

### 3.5 Tests that pin today's layout: re-specified, not deleted

Each package that changes one of these behaviours rewrites the assertion **in the same commit** to the new contract.
Deleting an assertion without a replacement is a blocker (plan §0 rule 8).

| Pinned today (file:line) | Owner package | Re-specified as |
|---|---|---|
| sidebar beside the content: `#nav` left of `#main` (`tests/e2e/test_console.py:620-621` at commit dc64085, before PRESENCE; the plan's old `:628-629` was the axe helper) | 3B | at 1280×900 no navigation landmark is visible until the menu opens; the menu button is in the header's right half; `#main` starts at the content's left edge |
| nav labels (`test_console.py:15-17`, `test_console_uat.py:23-25`, both at commit dc64085, before PRESENCE) | 3B | label dictionaries become destination ids; the labels are read from `destinations.mjs` |
| `#nav li` in one row on a phone (`test_console_uat.py:425-452` at commit dc64085, before PRESENCE) | 3B | at 390×844 the header is one row (emblem, chip when lit, menu button); the menu opens as a bottom sheet holding four group headings; the current destination carries `aria-current="page"` inside the menu |
| `go()` clicking `#nav` (`test_console.py:89-93`, `test_console_research.py:98-102`, `test_ui_matrix.py:90-92`, all at commit dc64085, before PRESENCE; and the artifacts, autonomy and phone-setup e2e files) | 3A writes `tests/e2e/nav.py` `go(page, dest)`; 3B switches the callers | open the menu, activate `[data-dest="<id>"]`, then the same waits (`html[data-view=…][data-inflight='0']`, no `aria-busy`) |
| landing on Overview (`#h-overview` visible right after opening: 8 places in `test_console.py`, 3 in `test_console_uat.py`, 2 in `test_ui_matrix.py`, 1 each in `test_a11y_tree.py`, `test_console_research.py`, `test_console_artifacts_e2e.py`) | 3B | landing waits for `html[data-view='presence']`; a test that needs Overview calls `go(page, 'overview')` |
| `test_console_research_and_voice_views_stage_the_presence_as_the_hero` (`tests/e2e/test_presence.py:584-618` at commit dc64085, before PRESENCE). Today: at 1280×900 on `#research` and `#voice` the entity is inside `[data-presence-dock]`, `data-size="expanded"` (`:595`, `:608`), `data-place="dock"`, at least 200 px wide and left of `.dialogue`; on Overview it is in the header | 4A | Every size below is the value RESPONSIVE_SPEC §2.4 gives for the viewport, ±2 px. Landing (`#presence`): `data-place="hero"`, `data-size="expanded"`, the hero size. `#research`: `data-place="adjacent"`, `data-size="expanded"` (kept), the desktop adjacent size, the figure's right edge left of the content column. `#voice` (Presence mode): `data-place="hero"`, `data-size="expanded"`. `#overview`: `data-place="compact"`, `data-size="compact"`, the compact size. Throughout: one `svg.pc-svg`, `instances() === 1`, and one `requestAnimationFrame` chain counted by the wrapper of section 4.5 |
| `test_small_screens_console_and_pocket` (`test_presence.py:361-385` at commit dc64085, before PRESENCE). Today: at widths 320, 360 and 390 the console's Overview shows the compact header figure at most 44 px wide (`:373`); Pocket shows the docked hero, `data-size="expanded"` | 4A | Both apps land on `#presence`: `data-place="hero"`, `data-size="expanded"`, the phone hero size, inside the viewport. Added: the console's `#research` at 390×844 shows `data-place="adjacent"`, `data-size="normal"`, the phone band size, the figure above the content (its bottom at or above the content's top) and below the header |
| `test_ui_matrix.py:84-87` (at commit dc64085, before PRESENCE) with `STAGED = ("research", "voice")` (`:17`). Today: on the staged views `place == "dock"` and the figure at least 140 px wide, at every width of `WIDTHS` | 4A | `STAGED` becomes a mapping from view to expected host: `research` → `adjacent`, `voice` → `hero`, every other console view → `compact`, Pocket's landing → `hero`. The assertion checks that host and that the width equals the RESPONSIVE_SPEC token for the width's class ±2 px (adjacent on a phone: the band, at least 96; hero: at least the class's floor). Nothing is deleted; 7C later replaces `WIDTHS` with the eight viewports |
| `test_the_view_in_both_themes_and_at_phone_width_with_axe` (`test_console_artifacts_e2e.py:146` at commit dc64085, before PRESENCE). Today: `#artifacts [data-presence-dock] .nsf-presence` has count 1 | 4A | `#stageAdjacent .nsf-presence` has count 1, `html[data-mode='workspace']`, and the entity's `data-place` is `adjacent`, at both widths of the test |
| before PRESENCE (every line here at commit dc64085): the console's `#nav` clicks in the voice e2e files (`tests/e2e/test_voice_e2e.py:139`, `:485`, `:533`; `test_voice_check_e2e.py:168`) and in `test_t4_ux.py` (`:138`, `:211`, `:242`, `:267`), and Pocket's `#navvoice` clicks in the same files (`test_voice_e2e.py:402-403`, `:540-541`; `test_voice_check_e2e.py:216-217`; `test_t4_ux.py:125`) | 3D | the console clicks call `go(page, '<dest>')` of `tests/e2e/nav.py`; the Pocket clicks open the menu first and then click `#navvoice`, which is now the menu's Voice entry. What each test checks after navigating is unchanged |
| Pocket's `#navresearch` and `#navvoice` visible once allowed (`tests/e2e/test_pocket_uat.py:683-687`) | 3C | the two ids move to the Research and Voice entries of Pocket's menu; the test asserts they lose `hidden` once allowed and are visible when the menu is open |
| `test_pocket_navigation_shows_the_small_indicator`: the small indicator `#navresearch svg.pc-ind` (`test_presence.py:640-676`) | 3C, 4A | the indicator (`presence.mjs:175-185`, `pocket-boot.mjs:16-18` before PRESENCE (commit dc64085); now `pocket-boot.mjs:210-212`) moves with `#navresearch` into the menu entry (owner decision O9, default (a)); the same assertions run with the menu open |
| "Field session" in the offline shell (`tests/js/offline_check.mjs:39`) | 3C | unchanged: the field session stays in Pocket's document |
| the ids and counts that today's scripts address in a navigation link (`research-ui.mjs:128` `navresearch`, `pocket-voice.mjs:7` `navvoice`, before PRESENCE (commit dc64085), `console.js:393-394` and `:1698` `openCount` and `activeCount`) | 3A (the table and the shell), 3C | the table's `navId` field names the id a menu entry's link carries (Pocket's Research `navresearch`, Voice `navvoice`); `count` names its count element. The shell builds every entry and adopts or makes every count when it mounts, before the menu first opens, and keeps an entry that is not allowed in the document with `hidden`. Each entry has an empty slot `[data-slot="ind"]` for the indicator (`shell.slot(id)`). A node check fails if a script addresses a navigation id that no entry carries |
| Pocket's Research shown only under today's condition (`research-ui.mjs:128` before PRESENCE (commit dc64085)) | 3C | Pocket feeds `capabilities.research` with that whole condition: research on, or saved answers, or sharing, or questions waiting to send. So saved answers stay reachable offline. `capabilities.voice` is `pocket-voice.mjs`'s `available()` |
| the h1 "Pocket" (`tests/e2e/test_pocket.py:211`) | 3C | the h1 stays; it may be visually hidden, and the role-and-name query still finds it |
| one `.nsf-wm` wordmark per page header (`tests/test_brand_wordmark.py:108-120`) and the tagline kept (`:68-78`) | 2B (the brand files), 2D-build (the headers; it owns the file from then on) | 2B: no tagline, subtitle or `<desc>` in any brand file; the emblem hash lock (`:18-25`) stays, and the header emblem's path data, transforms and node centres equal the icon's (A2). 2D-build: one emblem block per page header, no `.nsf-wm` in any app page, and `tests/test_brand_identity.py` (new) for the rest of `BRAND_IDENTITY.md` §12 |
| the Theme and Motion selects in the entity's panel: `test_presence.py:220` and `:237` (Theme, in `test_theme_toggle_mid_animation_keeps_state_and_motion`), `:460` and `:465` (Motion, in `test_reduced_motion_is_static_and_distinguishable`), `:688` (Theme, in `test_presence_axe`), in both apps | 5E (it owns `test_presence.py` in wave 3) | each select is reached on System › Appearance (`go(page, 'appearance')`, both apps) instead of the panel; the same label and the same option are selected, and the test then returns to the view it was checking (the entity's state and motion are checked as before, the axe run covers both pages). The entity's panel is asserted to link to `#appearance` |

---------------------------------------------------------------------------------------------------------------------

## 4. The entity host contract (ADR-094)

### 4.1 One instance per page

`presence/web/presence.mjs` keeps `class Presence` and gains a module-level guard:

```js
let created = 0;                              // Presence objects made in this document
export function instances() { return created; }
// in the constructor, first line:
if (created > 0) throw new Error('nsf: a second Presence in one page');   // always, not only in development
created += 1;
```

There is no build step and so no "development mode"; the guard always throws. Boot code never calls `new Presence`
twice: `console-boot.mjs:18`, `pocket-boot.mjs:14` and `gallery.mjs:52` each make the page's only one today, and the
gallery page never loads a boot module. The throw turns a future mistake into a visible error instead of a silent
second engine.

### 4.2 `presence/web/stage.mjs`: mount, move, current host

```js
export const HOSTS = Object.freeze({ hero: 'stageHero', adjacent: 'stageAdjacent', compact: 'presence' });
export const MODE_HOST = Object.freeze({ presence: 'hero', workspace: 'adjacent', control: 'compact', locked: 'compact' });

// Called once by the boot module after the Presence exists. Returns the page's one Stage; a second call returns the
// same object (and ignores its arguments).
export function mountStage(presence, { doc = document } = {}) /* -> Stage */;
export function stage() /* -> Stage | null */;

class Stage {
  get host();                       // 'hero' | 'adjacent' | 'compact': where the entity is now
  // Move the entity to `to`. `mutate` is the caller's DOM change (show the new section, hide the old one, set the
  // html data attributes); it runs synchronously between the two measurements. Resolves when the move has finished
  // or was replaced by a newer move. Never re-creates anything.
  transition(to, mutate = () => {}, { instant = false } = {}) /* -> Promise<void> */;
  stats();                          // { host, moves, interrupted, animated, last: { from, to, ms } }
}
```

- **The hosts and their ids.** `#presence` is today's header host (`console/web/index.html:7`, in Pocket's header at
  `pocket/web/index.html:4`); it becomes the `compact` host and keeps its id, so `#presence .nsf-presence` keeps its
  meaning. `#stageHero` is a new element inside the Presence page's `home` section. `#stageAdjacent` is one new
  element at shell level, beside `<main>` (wide) or above it (narrow), used by every Workspace page. The per-view docks
  (`[data-presence-dock]` in the console's research and artifacts views and Pocket's first column) are removed with
  the layouts that held them; they carry no ids, so the inventory is not affected. The console's Voice page keeps one
  hero host of its own, `[data-stage="hero"]` without an id (3B): `#stageHero` is inside `home`, which is hidden while
  Voice is open.
- **What 3B built on `#presence`** (`console/web/console.css`, the Presence block). The large entity, its state word
  and the line under it are one block, centred in the space between the header and the composer's top (RESPONSIVE_SPEC
  §2.4: the entity's centre at about 43 % of the height); the composer is fixed at the bottom above its gap (§3.5:
  8svh, or the home indicator plus 16 px; `100% − 2G` wide up to 640 / 720 px; 52 / 56 px tall). It is a minimal
  composer, one field and Send, which hands the question to Research's form (5D replaces it with `mountAsk`). The line
  (owner decision O3) is the interpreter's description of the current activity (`presence/web/interpreter.mjs`): the
  server's own detail for a task, or one of the interpreter's own sentences (connecting, the voice panel listening or
  speaking, the state unreadable, the connection lost). It is hidden at rest and when it only says the word again
  (`addsNothing` in `console-boot.mjs`: the same words, without case, punctuation, "a", "the", "research" and "task",
  so "Finished" / "Research finished" hides it). Its row is one line high whether it is hidden, shown or wraps; a
  second line runs on below, so nothing above it moves, and it shows only as many lines as fit above the composer
  (one on a phone held sideways), cut with an ellipsis, the whole sentence still its text. In the header the compact host is centred on the header's
  width (§4) and its panel is centred under it, 360 px wide, inside the page at every width (§5.1); beside a Workspace
  page the panel opens from the entity's start edge (logical sides, so right-to-left mirrors it). When the console
  locks, the entity goes back to the header and its word says "Not connected" at once; after an unlock the channel
  asks for the whole state (a stopped channel forgets its version), so the word is right at once. On `#presence` and `#voice`
  the panel under the large figure is scrolled into view when it opens. Where the chip's words would come within 8 px
  of the entity centred in the header (header widths of about 480 to 700 px), the chip shows its glyph and count
  only (`fitChip` in `shell.mjs`).
- **Who calls it.** The shell's router (section 6) calls `stage().transition(MODE_HOST[mode], mutate)` on every route.
  The MutationObserver on `data-view` that placed the entity before PRESENCE (`console-boot.mjs:14-20` at commit dc64085) is removed with it: one caller, one order.
- **`mount()` stays.** `transition` re-parents with the existing `presence.mount(host)` (`presence.mjs:166-171`),
  which collapses an open details panel first. 4A changes `mount` to set `data-place` from the host's `data-stage`
  attribute (`hero` / `adjacent` / `compact`) and changes `expand()` (`presence.mjs:194`) to move the figure into the
  panel only in `compact` (today: everywhere but `dock`).

### 4.3 The move, step by step

What moves is the **figure**: `presence.svg` (`svg.pc-svg`), the square the entity is drawn in. It is never the root
`.nsf-presence`: that is an inline-flex button (`presence/web/theme.css:21-22`) holding the SVG and the `pc-word`
label, so its box is not square and not where the figure is. The whole root is re-parented (with its button, label
and panel); only the figure is animated, so the label simply appears or disappears in the new host.

| Step | What happens |
|---|---|
| 1. measure first | `first = presence.svg.getBoundingClientRect()` while the old host is still showing. If a move is running, this box already includes its transform, so the new move starts from where the figure is on screen now |
| 2. cancel | the running animation, if any, is cancelled (`animation.cancel()`), and its classes are removed; `stats().interrupted` counts it |
| 3. remember focus | `hadFocus = presence.root.contains(document.activeElement)` |
| 4. change | `mutate()` runs (the route's DOM change), then `presence.mount(newHost)`. Re-parenting removes the element from the document for an instant, which drops keyboard focus; if `hadFocus`, the same element (normally the entity's toggle button) is focused again at once with `focus({ preventScroll: true })`. A tablet rotated while the entity has focus keeps it |
| 5. measure last | `last = presence.svg.getBoundingClientRect()` (no transform is on it now). Reading the box forces the layout of step 4 first, so a move that starts while the page is scrolled (a "Collapse" from full screen half-way down a report) measures where the host really is after the change, with the scroll as it is then |
| 6. play | the figure gets the class `pc-moving` (`transform-origin: 0 0`, set in `shell.css`, so the scale grows from the top-left corner that `dx` and `dy` are measured from), and the new host gets the class `stage-moving`, which sets **only** `z-index: var(--z-move)` (above the sticky header). Every host is already positioned (the hero `position: relative`; the strip, band and column `position: sticky`; the header's compact host inside the sticky header), and `stage-moving` never changes `position`, so a sticky host keeps sticking during the move. No host clips its content (`overflow` stays visible on hosts at all times). So a figure flying out of the header or into it passes over the page and the header, never under them. Then `presence.svg.animate([{ transform: 'translate(dx, dy) scale(s)' }, { transform: 'none' }], { duration, easing })` with `dx = first.left - last.left`, `dy = first.top - last.top`, `s = first.width / last.width` (one scale: the figure is square). Transform only: no layout property is animated, so nothing reflows during the move |
| 7. settle | when the animation finishes or is cancelled, both classes are removed and the animation is dropped (no `fill`), so nothing stays on the element. Then the stage calls `presence.resized()`, which re-reads the size class from the layout size (below) |

- **The size class comes from layout size, never from the box on screen.** Today the ResizeObserver reads
  `this.svg.getBoundingClientRect().width` (`presence.mjs:145-147`), which includes a running transform: it fires right
  after `mount()`, while the figure is still scaled to its old size, keeps the old class, and does not fire again when
  the animation ends because the layout size no longer changes. The hero would then be drawn at compact detail until
  the next resize. 4A changes the observer to read `entry.contentRect.width` (the layout width, which a transform
  does not change), and adds `presence.resized()`, which does the same from `this.svg.clientWidth` and which the stage
  calls at step 7. So the class is set for the destination as soon as the move starts (the drawing morphs to the new
  detail level during the move) and is checked once more when it ends. Today's `data-size="expanded"` assertions stay
  in the re-specified tests (section 3.5).
- **No ancestor of a host may be animated or become a stacking context during a move.** The hero host
  (`#stageHero`) sits inside the `home` section. If the fade and slide of content entering a mode (RESPONSIVE_SPEC
  §6.6) were applied to that section, the entity would fade with it, and the section (with `opacity` below 1 or a
  `transform`) would become a stacking context, so the raised host could not lift the figure above the header. So
  the content animation is applied to the section's **children other than the stage host**, never to the section; no
  ancestor of a host carries `opacity` below 1, `transform`, `filter` or `will-change` while a move runs. 4A's test
  samples the ancestors' computed styles during a move.
- **Duration and easing.** `--dur-move` with `--ease-move` (RESPONSIVE_SPEC §6.6), read once per move with
  `getComputedStyle(document.documentElement)`; it must stay inside the directive's 160–300 ms (§12).
- **Instant moves.** No animation (steps 1, 2, 6 and 7's animation skipped; steps 3, 4 and the `resized()` call kept)
  when reduced motion applies (the system setting or the entity's own "Reduced" preference: `reducedMotion(prefs)` in
  `a11y.mjs`), when the page is hidden, when `first` has no size (the old host was not displayed), and on the very
  first placement at load.
- **Interrupted moves.** A route while a move runs starts a new move from where the figure is on screen (step 1); the
  old animation is cancelled, never left to finish. A rapid A → B → A ends in A's host with no class and no transform
  left on the figure.
- **Inside the move, the entity keeps living.** The motion engine morphs the drawing to the new detail level as it
  does today. That morph is the existing scene transition, not a second animation of the stage.
- **Sharpness while scaled up.** A move from the header to the hero starts with the figure laid out at its hero size
  and scaled down, so it stays sharp. A move from the hero to the header starts with the small figure scaled up by the
  ratio of the two sizes (RESPONSIVE_SPEC §2.4); whether Chromium draws that blurred for the first frames is not known. 4A records one frame at
  half the move in that direction and puts it in its report; it is not a gate.
- **CSP.** Only the Web Animations API and CSS classes. Never `setAttribute('style', …)`, never a `style=` in markup
  (the console's policy is `style-src 'self'`, `console/server.py:65-66`; Pocket's at `pocket/server.py:735`).
- **Rejected: CSS View Transitions** (`document.startViewTransition`). The browser would show the old figure as a
  still image (a snapshot) for the length of the move, so the entity would stop living exactly while it moves, and the
  transition's overlay takes the pointer for its duration, so a click during the move is lost. They also restart from
  a snapshot when interrupted instead of from where the figure is. The measured transform above keeps the one live
  SVG on screen the whole time (ADR-094).

### 4.4 Sizes per device class

The device classes (phone, tablet, desktop: one definition, RESPONSIVE_SPEC §1.1), every size token and every test
bound that names a size are in [RESPONSIVE_SPEC.md](RESPONSIVE_SPEC.md) §1, §2 and §8; this section repeats none of
them. The classes decide **layout and size only** (section 2.4, rule 2). What this document fixes is which host each
mode uses, and that is the same on every class:

| Mode | Host | Its layout per class (RESPONSIVE_SPEC §2.4, §3) |
|---|---|---|
| Presence | `hero` | centred, the directive's size for the class |
| Workspace | `adjacent` | a column beside the work (desktop; tablet and phone held sideways); a strip above it (upright tablet); a band above it (upright phone). Never the header |
| Workspace, one item expanded to full screen | `adjacent`, unchanged | owner decision O19, default (b): the other parts of the work view step aside, the entity does not move (RESPONSIVE_SPEC §3.2) |
| Control, locked | `compact` | the header |

These tokens replace `--stage-size` (`presence/web/ui.css:105-109`, `console/web/console.css:6` at commit dc64085, before PRESENCE). They are defined in
`presence/web/shell.css` (package 3A), which both apps load after `ui.css`; package 6B adapts them while a phone's
keyboard is open.

### 4.5 What `__nsfPresence` exposes (read-only, for tests)

Today's hooks stay as they are (`presence.mjs:371-379`: `stats`, `frames`, `intent`, `scene`). 4A adds, read-only:

| Hook | Returns | Proves |
|---|---|---|
| `instances()` | the number of `Presence` objects made in this page | "one instance": always 1 |
| `host()` | `'hero'`, `'adjacent'` or `'compact'` | where the entity is |
| `moves()` | `stage().stats()` | moves happen, interrupted moves are counted, reduced motion moves instantly (`animated` stays 0) |

"Never re-created" is proved by identity, not by a counter: a test sets a marker on the element
(`document.querySelector('svg.pc-svg').__probe = 1`), walks Presence → Workspace → Control → Presence, switches the
theme, resizes 1440→390→1440 and rotates 820×1180↔1180×820, and then finds the marker on the one `svg.pc-svg` still
there, with `stats().transitions` higher than before. "One animation loop" is proved by an init script that wraps
`requestAnimationFrame`: a callback that schedules another one from inside itself continues a chain; the wrapper
counts the chains alive in each frame, and the test asserts at most one at every frame of the walk (the move itself
is a Web Animations API animation and adds none). `stats().maxConcurrentLoops` is not evidence:
`renderer.mjs:132` sets it to `Math.max(…, 1)` whenever the loop starts, so it can never exceed 1.

---------------------------------------------------------------------------------------------------------------------

## 5. `presence/web/destinations.mjs`: one table for the menu, the router and the parity test (ADR-095)

Plain data, no DOM, no imports. Every place that needs to know "which pages exist, where they go and what they are
called" reads this one table: the shell's menu and palette (section 6), both routers (section 3.1), and the parity
checks (3A's node check and 7A's e2e).

```js
export const GROUPS = Object.freeze(['Presence', 'Workspace', 'Mind', 'System']);
export const MODES = Object.freeze(['presence', 'workspace', 'control']);
export const APPS = Object.freeze(['console', 'pocket']);
export const DEFAULT_ID = 'presence';
export const CONSUMED = Object.freeze({ console: ['#token='], pocket: ['#pair='] });   // rule 2
export const DESTINATIONS = Object.freeze([ /* entries, below: one per app and destination */ ]);
export function forApp(app) /* -> entries of that app, in menu order */;
export function byId(app, id) /* -> entry | null */;
export function isItemId(id) /* -> true for a safe item id: one path segment */;
// true, false, or null while the server has not answered. capabilities[dest.needs] is the app's whole condition
// for the destination. Pocket never gets an owner-only entry. Never reads the viewport or the mode.
export function isAllowed(dest, app, capabilities = {});
export function groupsFor(app, capabilities = {}) /* -> the four groups, each with its allowed listed entries */;
// The routing rules of section 3.1, minus the DOM. The page supplies `sectionOf(id)` (the destination section that
// holds element `id`, or null) and `exists(id)`. With `capabilities`, a destination the server refuses opens the
// default instead. Returns { dest, mode, group, item, anchor, rule, replace, consumed, refused, allowed }:
// `consumed: true` with `dest: null` for rule 2; `dest: null` with an anchor for rule 5; `replace: true` when the
// address must be rewritten (rule 6, or a refusal, with `refused` naming the destination).
export function resolve(app, hash, { sectionOf = () => null, exists = () => false, capabilities = undefined } = {});
export function rank(query, entries);           // section 6.2
export function search(query, app, capabilities = {});
```

### 5.1 The entry shape, with two full examples

```js
{
  id: 'research',                 // stable key; the value of html[data-view]; equal to today's view name where one exists
  app: 'console',                 // 'console' | 'pocket': one entry per app, never shared
  group: 'Workspace',             // one of GROUPS
  mode: 'workspace',              // one of MODES
  hash: '#research',              // the canonical address
  legacy: [],                     // other addresses that open it (kept when anything is ever renamed)
  sections: ['research'],         // ids of the element(s) shown for this destination
  heading: 'h-research',          // id focused on arrival (an element with tabindex="-1")
  label: 'Research',              // the menu's words
  hint: 'Ask the web, follow tasks, read reports',   // one short line under the label, or null
  keywords: ['ask', 'question', 'report', 'history', 'monitor', 'sources', 'web'],
  owner: true,                    // owner-only: every console entry; never a Pocket entry
  count: 'activeCount',           // optional: id of an existing element whose text the menu shows ("2 active")
  navId: null,                    // optional: the id the menu entry's link carries (Pocket: 'navresearch', 'navvoice')
  needs: null,                    // optional: the capability that allows it (Pocket: 'research', 'voice')
  item: null,                     // optional: { kind, mode: 'workspace' }, below
  ask: true,                      // the composer is shown on this destination
  menu: true,                     // listed in the menu
  order: 20,                      // position inside its group
}
```

The menu shows `label`. The table holds one entry per app: the console's and Pocket's Research are two entries,
each with its own `app`, `label` and `owner`.

```js
{
  id: 'field',
  app: 'pocket',
  group: 'Workspace',
  mode: 'workspace',
  hash: '#workspace',             // today's anchor, kept as the address (manifest shortcut "/#workspace")
  legacy: [],
  sections: ['workspace', 'sensor', 'mark', 'review'],   // owner decision O8 (a): the Field session page holds these
  heading: 'h-field',             // new heading id (the section's h2 has no id today, pocket/web/index.html:23 before PRESENCE (commit dc64085))
  label: 'Field session',
  hint: 'Predict, sense, mark and review',
  keywords: ['field', 'session', 'predict', 'sense', 'sound', 'light', 'mark', 'activity', 'review'],
  owner: false,
  count: null,
  ask: false,
  menu: true,
  order: 20,
}
```

One optional field more: `item: { kind, mode: 'workspace' }` on a destination whose single items open as a
Workspace view (`knowledge` with kind `'knowledge'`, `graphs` with kind `'graph'`, section 8.4). `resolve()` then
reads `#knowledge/<id>` as `{ dest, item: '<id>' }`.

Rules on the data, checked by 3A's node check (`tests/js/shell_check.mjs`): ids unique per app; exactly the four
groups; every console view name of today (`console.js:7-8`) has an entry whose `id` equals it; no Pocket entry has
`owner: true`; every `heading` and every `sections` id exists in that app's `index.html` once the package that adds
it has landed; `resolve` implements section 3.1 for every address in the table of 3.4.

### 5.2 How the three readers share it

- **The menu** lists `forApp(app).filter(d => d.menu && isAllowed(d))`, grouped by `group`, in `order`; the search
  ranks `label`, `keywords` and `hint` (section 6.2). It never builds its own list.
- **The router** calls `resolve(app, location.hash, { sectionOf })`, then sets `html[data-mode]` from `dest.mode`,
  `html[data-group]` from `dest.group.toLowerCase()`, `html[data-view]` from `dest.id`, and moves the entity.
- **The parity check** joins `docs/ui/feature-parity.json` with the table: every row's `target.route` must be `"*"`,
  `null`, a destination `hash` of the row's app, or an element id inside one of that app's destination sections
  (the anchor rule), and for a routed row its `target.mode` and `target.group` must equal the destination's. So a
  destination cannot move without the parity data moving with it, and the reverse.

### 5.3 The `target` of a parity row

| Field | Values | Meaning |
|---|---|---|
| `group` | `Presence`, `Workspace`, `Mind`, `System` | the group it belongs to; every row has one |
| `mode` | `presence`, `workspace`, `control`, or `all` | the mode of the page it lives on; `all` only for the shell itself (header, menu, notices, confirmation, locked page, the entity), which is on every page |
| `route` | `"#…"`, `"*"` or `null` | the address that shows it; `"*"` for the shell on every address; `null` for what has no address in the apps: command-line capabilities, the phone setup page and the Presence gallery, which keep their own addresses |

A command-line row carries the group and mode it would have if it got a surface, with `route: null`. Section 13
lists the two that may need a surface and leaves that to the owner.

---------------------------------------------------------------------------------------------------------------------

## 6. The shell (ADR-101, ADR-096, ADR-100)

### 6.1 What a person sees in the header

Left to right, one row on every device:

1. **The emblem**: the brain emblem only, no word next to it. It is a link to `#presence` in both apps. Its
   accessible name is exactly "NeuroSciFi" (the directive's header correction: an accessible NeuroSciFi label, no
   visible text); "Back to Presence" is its accessible description and its `title`, never part of the name. It carries
   `aria-current="page"` while you are on Presence. Its size per class is RESPONSIVE_SPEC §4. Static: no animation in
   the apps (ADR-099).
2. **The compact host** (`#presence`): empty in Presence and Workspace; the small entity in Control and while locked.
3. **The attention chip**: hidden unless one of the real states of section 6.3 holds.
4. **The menu button**: three lines, accessible name "Menu", `aria-keyshortcuts="Control+K Meta+K /"`.

```html
<header class="top">
  <a id="emblem" class="nsf-emblem" href="#presence" aria-label="NeuroSciFi" aria-describedby="emblemHint"
     title="Back to Presence">
    <!-- nsf-emblem:begin (generated by scripts/brand/build_brand.py) --><svg class="nsf-em" aria-hidden="true" focusable="false">…</svg><!-- nsf-emblem:end -->
  </a>
  <span id="emblemHint" hidden>Back to Presence</span>
  <div id="presence" class="presence-host" data-stage="compact"></div>
  <button type="button" id="attention" class="attention" hidden aria-haspopup="dialog" aria-controls="attentionList">
    <span id="attentionText"></span></button>
  <button type="button" id="menuBtn" class="menu-btn" aria-haspopup="dialog" aria-controls="menu" aria-expanded="false"
          aria-keyshortcuts="Control+K Meta+K /"><svg aria-hidden="true" focusable="false">…</svg><span class="vh">Menu</span></button>
</header>
<p id="shellLive" class="vh" aria-live="polite"></p>
```

The skip link stays the first focusable element, before the header (`console/web/index.html:4`,
`pocket/web/index.html:3`). Tab order: skip link, emblem, chip (when shown), menu button, then the page.

**Which emblem, and nothing beside it.** The emblem is the owner's answer A2 (O1, 2026-12-02; ADR-099): the existing
brain icon (`docs/assets/brand/neuroscifi-icon.svg`), the same drawing with every path and node kept, its lines
heavier for small sizes, drawn static on a transparent ground with per-theme colours (RESPONSIVE_SPEC §4, §6.5).
Nothing is shown next to it: no wordmark, no "NeuroSF" (ADR-108). Its colours, its size tokens, its link box and its
focus ring are in one marked emblem block of `presence/web/theme.css`; `shell.css` uses those tokens.

**In two steps** (ADR-100):
- *2D-build, before Phase 3, on today's layout*: the header's wordmark block and the console's "Owner console" text
  (`console/web/index.html:6`) become the emblem link. It points to `#overview` in the console and to the top of the
  page in Pocket. Everything else in the headers stays exactly as it is.
- *3B and 3C*: the rest of this section. The link is pointed at `#presence`, and the header gets its chip and menu
  button.

What leaves the header and where it goes: the wordmark and "Owner console" leave it in 2D-build ("Owner console"
stays in the tab title, the footer and the locked page); the instance metadata (`index.html:36-40`, row `console.header.instance`) moves to Overview (`#overview`),
and "writes paused" also lights the chip; Pocket's link state (`#linkstate`, `pocket/web/index.html:4`) stays in the
header as the chip's Pocket text source (it is shown only when it says something is wrong; when paired and reachable
it is visually hidden but still in the page, so `#linkstate` keeps its text for the tests).

### 6.2 The menu, which is also the palette (ADR-096)

One `<dialog id="menu">` opened with `showModal()` (the console already uses a native dialog,
`console/web/index.html:485-489`). Inside, top to bottom:

- a heading `#menuTitle` ("Menu", `tabindex="-1"`);
- a search field `#menuSearch` (type `search`, label "Go to");
- **Needs you**, only while the attention chip is lit: the chip's entries with their own actions (section 6.3).
  The modal dialog makes the header's chip unreachable while the menu is open, so this group keeps "Stop sensing"
  and "Go to Questions" one step away on every class;
- **Recent**: up to five destinations and items you opened in this tab (kept in memory only, section 10);
- the four groups, each a heading with its destinations as links (`<a href="#…" data-dest="<id>">`), each
  destination's `count` shown beside its label (the questions and research counts of the nav before PRESENCE,
  `console/web/index.html:19-20` at commit dc64085, come with it: `openCount` and `activeCount` move into the menu entries).

| Device class | The menu appears as |
|---|---|
| desktop | a panel anchored under the menu button, at the top right |
| tablet | a sheet sliding in from the right edge, full height |
| phone | a sheet rising from the bottom, at most 85 % of the height, with a visible Close button (gestures are optional, never the only way) |

**Where the focus goes when it opens.** Opened by touch or pen (the `pointerdown` before the button's activation had
`pointerType` `touch` or `pen`): the heading `#menuTitle`, so no on-screen keyboard rises over the sheet (the same
reason as section 6.4: the focus never goes into a text field by itself on a phone). Opened from the keyboard
(Ctrl/Cmd+K, `/`, or Enter or Space on the menu button) or with a mouse: the search field, so typing filters at once.
Tapping the search field focuses it like any field. Choosing an entry from a sheet closes the sheet first and
navigates after (RESPONSIVE_SPEC §5.3), so the browser's back button is not confused.

Search: typing filters the groups to matching destinations, ranked by (1) a label that starts with the text, (2) a
keyword that starts with it, (3) a label or hint that contains it; ties keep `order`. The ranking is the pure function
`rank(query, entries)` in `shell.mjs`, checked by node.

**Keyboard map**

| Key | Where | Does |
|---|---|---|
| Ctrl+K / Cmd+K | anywhere, even in a text field | opens the menu; again closes it |
| `/` | anywhere except a text field | opens the menu; never closes it |
| Esc | in the menu | closes it; focus returns to the button that opened it |
| ↓ / ↑ | in the menu | moves through the visible entries (from the search field, ↓ enters the list) |
| Home / End | in the list | first / last entry |
| Enter | on an entry | goes there; the menu closes; focus moves to the destination's heading |
| Tab / Shift+Tab | in the menu | moves through it; focus stays inside the dialog while it is open |
| `g` then `p` | anywhere except a text field | goes to Presence, when `p` follows `g` within 1,000 ms (a click in between ends the wait) |
| `?` | anywhere except a text field | opens the list of shortcuts (package 6A) |

Single-key shortcuts never act while the focus is in a text field, a select or a content-editable element (the same
test `presence.mjs:14-16` uses for typing).

**The single-key preference** (WCAG 2.1.4). `/`, `?` and `g p` are on by default. A person can turn them off with the
switch "Single-key shortcuts" on Appearance (3B and 3C put it there). The shell keeps the choice in `localStorage`
under `nsf.single-keys` (`'on'` or `'off'`, named like `nsf.theme`), reads it at mount and when another tab changes
it, and exposes it as `shell.singleKeys.get()` and `.set(on)`. While they are off, the menu button's
`aria-keyshortcuts` is `Control+K Meta+K`. Ctrl/Cmd+K always works.

### 6.3 The attention chip: exactly which real states light it

The chip is the directive's "immediately discoverable" (§8, §14) in one place. It lights only from a state the page
already knows; it adds **no polling** and no request of its own. When several hold, the chip shows the most urgent
(the order below) and "+ n"; activating it opens `<dialog id="attentionList">` with one entry per state, each with its
own action, focus on the first.

| # | App | Real state (source today) | Chip words | Entry's action |
|---|---|---|---|---|
| 1 | console | the server stopped answering (`setOffline(true)`, `console.js:287-291`) | "Server stopped" | none; the existing `#offline` alert (`index.html:14`) stays and says what to do |
| 2 | both | a microphone or camera is capturing, from **any** of the five capture paths (the `nsf:capture` event below) | "Microphone on" (or "Camera on") | the path's own stop: the voice panel's microphone switch, "Stop" for dictation, the field session's `#stop`; and "Go there" |
| 3 | Pocket | sensing is live (`nsf:capture` with `source: 'sensing'`, sent where `mobile.js` starts it, `:191` (sensing) and `:291` (marking by voice), and stops it, `:160` in `stop()`, `:149`) | "Sensing on" | "Stop sensing": the existing `#stop` button's action (`mobile.js:149`) |
| 4 | console | questions or approvals wait for you: the Presence channel's state (condition `awaiting_permission` and `signals.open_questions`, `presence/aggregator.py:469-473`, sent with every state, `:576-581`). The channel is a long-poll that already runs on every page (`presence/web/channel.mjs:2`), so a question that arrives while you sit on the idle Presence page lights the chip. The light follows the condition exactly (it is part of the state's version, `aggregator.py:585-590`); the number shown is the newest of the channel's count and `loadHeader`'s (`console.js:392-393`) | "2 questions" | go to `#questions` |
| 5 | console | writes are paused by regulation (`inv.regulation.writes_allowed === false`, `console.js:389-391`) | "Writes paused" | go to `#overview` |
| 6 | Pocket | the pairing was refused, or the Spark is unreachable, or the device is offline (the text `mobile.js:54` writes into `#linkstate`) | that text, e.g. "Paired · Spark unreachable" | go to `#spark` |
| 7 | Pocket | an observation waits for your review (`#draft` says one waits; `pocket/web/index.html:34`) | "1 to review" | go to `#review` |
| 8 | console | a research node's enrolment waits for the owner (the pending list of `GET /api/web/nodes`, `console.js:2372-2373`), read by `loadHeader` at load and on every change of page; owner decision O7, default (a) | "1 device waits for you" | go to `#autonomy`, focused on `#autoNodes` |

**One event for every capture.** Every place that starts or stops a microphone, a camera or a sensor dispatches one
event on `window`: `nsf:capture` with `{ source, kind, on }`, where `source` is `voice` (the voice panel,
`voice-client.mjs`, where it already sends `nsf:voice`, `:160`), `dictation` (Pocket's Dictate, `research-ui.mjs:856-891`
and its stop), `mark-voice` ("Mark an activity" by voice, `mobile.js:256-295`), `voice-check` (the guided voice check,
`voice-check.mjs:77`) or `sensing` (`mobile.js`, row 3); `kind` is `microphone`, `camera` or `sensors`; `on` is
true at start and false at every way it ends (stopped, finished, failed, the page hidden). The shell keeps one row
per source and kind, so sensing's microphone and camera never switch each other off, and lights rows 2 and 3 from
them, whichever page is showing. A start whose source or kind is not one of these lights a generic row 2,
"Microphone or camera in use", which the same source and kind turn off; a live capture is never dropped. The apps
mount the shell before any capture can start; a capture already live at mount is declared in `captures` (or with
`shell.replay`). Row 6 takes `{ ok, text }`: the app says whether the link is right, and the shell shows `text`
only while `ok` is false. So a live microphone on a hidden page (the
router hides sections, which it did not before) always shows. `nsf:voice` stays as it is for the entity
(`presence.mjs:101-102`). Who adds each dispatch: 3B for `voice-client.mjs` and `voice-check.mjs`; 3C for `mobile.js`
and `research-ui.mjs` (plan §4). 7B tests each of the five.

The entity's own "waiting for your answer" (condition `awaiting_permission`) is row 4's source, so it adds no row of
its own: one source, one chip entry.

**While the menu is open** the chip's entries are the menu's first group, "Needs you" (section 6.2), on every class.

Not lit, on purpose: a finished or failed task (the entity shows it, and the composer shows the request's state);
autonomous research running (the owner turned it on, and the entity shows background work subtly,
`interpreter.mjs:122-126`). Row 8 adds no polling: `GET /api/web/nodes` is read with the header's existing reads when
a page loads or changes, never on a timer (on Autonomy its own list sets the row; a failed read turns the row off
rather than keep an old number). The header is also read again whenever the Presence channel's count of questions or
of research tasks changes (`console-boot.mjs`), so the menu's "open" and "active" counts follow the long-poll the page
already runs. A device request that arrives while you stay on one page still lights the chip at the next change of
page or of those counts; this is disclosed in the review package. A live light would need the Presence channel to
carry the count, which is a change to `presence/aggregator.py` that no package owns.

### 6.4 Focus and announcements

- Every route to a new address moves the focus to the destination's `heading`: the menu, a link, the emblem, Esc,
  `go()`, and code that sets `location.hash` (as `route(true)` did before PRESENCE, `console.js:3345` at commit dc64085). An address inside the
  page already open focuses that element and runs no loaders again. On Pocket, where most of these places are not
  focusable, an address naming a part of a page (`#sensor`, `#mark`, `#review`) focuses that part's heading, and any
  other place inside a page that does not take the focus itself (`#pushbox`) the page's heading; this holds from
  another page, inside the page already open, and at load, where the browser would otherwise leave the focus on the
  body (`placeFocus` in `presence/web/pocket-boot.mjs`). The Presence page's heading is a visually hidden
  `<h1 id="h-presence">`. A route at load, and back or forward, moves no focus. The shell tells back and forward
  apart by a mark on the history entries it routed (`nsfEntry`), read on `popstate`.
- When a dialog closes and the element that opened it is gone or hidden, the focus goes to `main`. When the menu
  re-renders under the focus, the focus returns to the control with the same key, else to the search field.
- The focus never goes into the composer by itself (on a phone that would open the keyboard).
- Closing a dialog returns the focus to the element that opened it.
- `#shellLive` (polite) announces chip changes in words ("Microphone on", "2 questions wait for you", "Sensing
  stopped"). Route changes are not announced there: the focused heading is announced by the screen reader. "Server
  stopped" is announced by the existing `role="alert"` (`index.html:14`). The entity's own two live regions stay as
  they are (`presence.mjs:66-67`).

### 6.5 `presence/web/shell.mjs`: exports

```js
// Mount the header controls, the menu, the attention chip and the router. One call per page, before any capture
// can start. Sets the class `shell-root` on <html>, which switches shell.css on.
export function mountShell({
  app,                      // 'console' | 'pocket'
  stage = null,             // the Stage of stage.mjs (null on a page without an entity)
  intercept = () => false,  // (hash) -> true when the app consumed the address. Called first, on every address, also
                            // while locked. A #token= or #pair= it declines is replaced by #presence (never a second
                            // history entry) and Presence opens
  capabilities = {},        // { [needs]: true | false | null }: the app's whole condition per destination (section 3.5)
  captures = [],            // [{ source, kind, on: true }] already live at mount
  onRoute,                  // ({ dest, anchor, item, from, focus, refused, allowed }) -> void: the app shows its
                            // sections and starts its loads
  onHelp = null,            // () -> void: "?"
  locked = false,           // console: start locked
  stops = {},               // { [capture source]: { label, run } }: the path's own stop for "Needs you"
  reducedMotion = () => false,   // () -> true to open and close the sheets at once
}) /* -> Shell */;

// Shell: go(id, { replace, item, label }) (throws on an unknown id or an item the destination cannot open),
//        current() -> { dest, mode, group, item }, lock(), unlock(), openMenu(source), closeMenu(),
//        setAttention(key, item | null) with item { text, urgency (1-8, the row of 6.3), look, glyph,
//        target: an address inside `dest` | null, dest: destId | null, action: { label, run } | null },
//        signals { server, writes, questions, questionCount, enrolment, link({ ok, text }), review, capture },
//        replay(captures), setCapabilities(next), refreshMenu(), slot(id) -> the entry's [data-slot="ind"],
//        nameItem(id, item, label), announce(text, urgency), attention() -> rows,
//        singleKeys { get(), set(on) }
export function rank(query, entries);           // pure (re-exported from destinations.mjs)
export function shortcut(event, { inText, prefix, single });   // pure: 'menu' | 'open' | 'presence' | 'help' | 'prefix' | null
export function sheetStep(state, event);        // pure: the close-then-navigate order of RESPONSIVE_SPEC §5.3
// also: DEVICE_QUERIES, MODE_HOST, deviceClass, sheetKind, routeState, Recents, Attention, menuModel
```

Announcements in `#shellLive` are at most one per 1.5 s; what arrives in between is joined into the next one, the
most urgent first. A route asked for while one applies runs after it, never inside it; more than eight redirects in a
row written by `onRoute` stop on the page reached.

The router is the shell's: one `hashchange` listener per page (before PRESENCE it was `console.js:2999` at commit dc64085; it moved). On each
route the shell calls `stage.transition(MODE_HOST[dest.mode], () => { set the html attributes; onRoute(...) })`.
The console's `route()` (`console.js:3331-3350` at commit dc64085, before PRESENCE) becomes its `onRoute` (`console.js:3450-3462`) (show the section, poll, load), and keeps
`artifactView?.leave()` (`console.js:3454`) when leaving `#artifacts`. Pocket's `onRoute` is new (package 3C) and
only shows and hides sections; Pocket's loads stay where they are.

`presence/web/shell.css`: the header, the menu and attention dialogs, the three hosts, the mode layouts
(`html[data-mode=…]`), the device classes (media queries for the viewport, container queries for the work area),
the tokens of section 4.4. Tokens only, no literal colours (the palette rule, section 12).

---------------------------------------------------------------------------------------------------------------------

## 7. The composer (ADR-098)

### 7.1 What a person sees

ASK-A, from the owner's words of 2026-12-04: "make sure the ask box is much more simplied in all versions, include a
microphone icon for switching to/from voice mode. And make it all less clunky and the 'kind of research' selector
should be removed and the model/system should automate and select automatically".

One rounded field, the pill (its placeholder is owner decision O4, in the owner's words of 2026-12-04, ASK-ANSWERS:
"Ask anything…"), and, inside it on the right, the **microphone** (the switch to and from voice mode, 5C's control
below; on Pocket, where the paired Spark offers no voice but the phone dictates, the same icon dictates into the field) and **Send**, in that order, always, at fixed places (RESPONSIVE_SPEC §3.5; ASK-A fix round 1, R1:
nothing in the row moves when text comes or goes; while the field is empty Send is its arrow alone, in the muted ink
without its disc (fix round 2, S1), and `aria-disabled`, and a
tap on it says what Enter says). Nothing else at rest: no visible label (the field's accessible name stays each app's
label: the console's "Question or objective", Pocket's "Question for your Spark"), no count, no hint, no line and no
space kept for any of them.
- There is **no kind of research**: every question is sent as the automatic choice (`mode: 'auto'`, what "Choose for
  me" sent; `console/server.py` treats it as none and the research service chooses). Owner decision `ASK-SIMPLE`.
- **More** (`+`, on the left) exists only where the page gives it content. No page gives it any: the console has none,
  and Pocket's Dictate folds into the microphone icon (owner decision O18, answered under ASK-ANSWERS: "Should fold
  into the microphone icon and be same layout/design to console for conformity in UI across devices"). The component
  keeps the slot.
- **Attach** is not built in the console's ask box: uploads stay on the Artifacts page (`#artifacts`). The component
  keeps an attach slot (only when a page passes `slots.attach: true`); no page does.
- **Above** the pill (R2: the pill never moves), joined to it as one opaque surface, only while it is true: the count
  (from 80 % of a limit), **one state line** (today's sentence for a real state, with the actions it offers), and,
  after the console's privacy refusal and while that refusal is open, the box "Send these details to search providers
  anyway". It grows upward and, when the room above is short, scrolls inside itself, its actions with it.
- **Nothing else moves** (fix rounds 1 and 2; RESPONSIVE_SPEC §3.5 has the measurements): the entity's place on
  Presence is computed from the pill at rest, never from the box's height, and the field's growth stops at the bottom
  of the entity's word (R3). A state may take the room up to 8 px under the header, lying over the entity (opaque) for
  as long as it shows; the entity itself never moves (M3). What of the state scrolls ends at the pill's real top edge,
  whatever the field's height (M2). The box stands on a dock, a band of the page's background fixed at the bottom of
  the screen (on Research the pill is the content column's width and the dock reaches past it to the screen's edges,
  or to the entity's column beside the work, with a 1 px edge on top, so nothing of the page shows beside it and the
  entity is never covered; R4, fix round 3 N5), and the pill is at the same place wherever the page is scrolled, the
  page's end and its footer scrolling clear above the dock by 8 px, and staying clear when the dock grows while the
  page is at its end (M4; fix round 3, N2 and N3); on the Voice page "Type instead", with its words, stands on a dock
  like it, fixed at the bottom of the screen in the first screen (R5; fix round 3, N7 k), no taller than the button
  with 8 px above and below (S2). Empty, the field is one line whatever the font: its placeholder never wraps and is
  cut with an ellipsis (fix round 3, N1).

It is on `#presence` and, for a follow-up, on `#research` (`ask: true` in the table); nowhere else. It is one element
on both pages, so a draft goes along, in memory only.

It is mounted once into a shell-level `<div id="askBar">` (the last child of `#main`, `display: contents`, shown on
the two pages that have it) and keeps the ids of the console's research form that tests, the shell and scripts use
(`askForm`, `askObjective`, `askCount`, `askDiscloseRow`, `askDisclose`, `askBtn`, `askStatus`); `askMode` is gone
with the selector, and so are Presence's `homeAsk`, `homeQuestion` and `homeSend`. The two help lines that carry the
privacy sentence, `askHelp` and `researchhelp`, keep their ids and are on the settings pages (below).

**Pocket (package ASK-B).** The same component, mounted once by `research-ui.mjs` through Pocket's adapter
`pocket/web/ask-pocket.mjs` (`mountPocketAsk`) into `<div id="researchask" class="pocket-ask">` (`display: contents`,
`pocket/web/index.html`), on `#presence` and `#research` only, one element on both pages, so the draft goes along in
memory only. It builds the research form's ids: `researchform`, `objective`, `objectivecount`, `researchsubmit` and
`researchmsg` (its one state line, not itself live; the announcing line is `researchsay`), and `askvoice` for the
voice slot. `researchmode` is gone with the selector (the owner's words of 2026-12-04), and `researchsubmithint` with
Submit's hint: the state line says what the hint said ("This device is offline. …", "Shorten the question to enable
Submit."; "Type a question to enable Submit." is not shown, ASK-A D5). The box is laid out as the console's: the
field, the microphone icon, Send; Pocket gives no More, and its Dictate button is gone (owner decision ASK-ANSWERS:
"Should fold into the microphone icon and be same layout/design to console for conformity in UI across devices").
The microphone icon (`voice-talk.mjs`) is the one speech control. Where the paired Spark offers voice
(`pocketCaps.voice`, the same rule as the menu's Voice) it switches to voice mode as on the console: its first use
opens `#voice`, whose dock has "Type instead" (`voice/web/pocket-voice.mjs`): it stops a live or starting microphone
and returns to the page the person came from (Presence or Research), the focus in the field. Where the Spark offers
no voice but the phone dictates on the device (`speechGate`, the rule that showed `#dictate`), the same icon, named
"Dictate", dictates into the field in place (`setDictation`, `research-ui.mjs` `dictate`): only on the person's tap,
the live state on the icon ("Microphone on") and the attention chip, a second tap or the chip's Stop stopping it.
Where both hold, voice mode wins (the lead's reading): dictation into the field is then reached through the Voice
page's own typed and spoken paths. Where neither holds there is no icon. A sentence of the page itself (a saved finding, a push, a hand-off, a
refusal by the Spark) goes to the ask box's line where the box can send (paired, research allowed, not on Your Spark);
elsewhere it goes to the page's note `#researchnote` (`role="status"`), which stands where the box stands on Presence
and at the end of Your Spark. Unpaired, or with research off, the box is not shown: the note says why. Pocket's own
checks (too long, private details) run before anything is sent (`check`, §7.3) and are said without "Sending…".

**What stays behind in `#research`.** `askHistory` (`index.html:150`), the table of a topic's stored versions and
timeline that a `kind: 'history'` answer fills (`showHistory`, `console.js:3158-3161`), stays in the research
section: it is a wide table, not a status line, and the `history` outcome opens `#research` (section 2.2). The web-off
notice `#webOff` and its switch `#webEnable` stay in `#research` (web access off blocks research; ADR-119 moved the
web settings card to `#privacy` and kept the notice, whose words "Web settings" link there): "Turn on web access"
opens `#research` and calls `showWebOff` there.

**The privacy sentence is on the settings page, not in the composer.** Owner decision O27 (answered 2026-12-03):
"This is not necessary in the always user facing UI. Add this to a settings page instead." The console's `askHelp`
("Up to 2000 characters. Do not include private names, e-mail addresses or other personal details: the question is
sent to search providers.", `index.html:470` at db49f67) and Pocket's `researchhelp` ("Your Spark researches the public web and
reports with sources. Pocket only sends the question.", `research-ui.mjs:140`) are disclosures (rows
`console.disclose.ask` and `pocket.disclose.research`). Each element moves whole, with its id and its words
unchanged, to its app's settings page: `askHelp` to System > Privacy and web (`#privacy`), `researchhelp` to
System > Your Spark (`#spark`), together with the two other lines it writes when research is off or a shared link
waits for pairing. There it is normal visible text, shown whenever its page is. The composer, on `#presence` and on
`#research`, holds no privacy sentence: not under the field, not on focus, not when text arrives, not behind "More",
and the field's `aria-describedby` no longer names it (the console's field keeps `askCount`, which tells the
2000-character limit). The privacy refusal and the "send these details anyway" confirmation
(`console.disclose.ask-anyway`) stay with the composer: they act on a question being sent. Both settings pages are
in the menu, so the sentence is reachable in at most two actions (open the menu, choose).

In the inventory, the package that moves the sentence (3B for the console, 3C for Pocket) points the row's
`current`, `beside` and `target` at the settings page, which the gate does not compare with the baseline, and records
one approval of `capability` (today's capability sentences say "beside the question" and "above the question") and,
where its `shows` changes, one of `shows`, each citing the decision `O27`, in the same commit. `O27` excuses only
those two fields on those two rows: the words, the controls and the rows stay.

**Attach: not built.** The console's ask box has no attach button: uploads stay on the Artifacts page (`#artifacts`,
its upload box, or `nsf artifact add FILE` while upload is off, the words of `#uploadOff`). The plan that was here
(the button shown from a read of `GET /api/artifacts?page=0` at load, and dropping a file on the composer) is not
built: the owner's words of 2026-12-04 do not settle an attach icon (OWNER_DECISIONS.md, ASK-SIMPLE: "what it does NOT
settle"), and wiring it needs `artifacts.mjs`'s upload, a later package. The component keeps the slot (`slots.attach`),
which no page passes. Pocket has no attach (it shows no artifacts, ADR-079).

Not to be confused with `presence/web/composer.mjs`, which composes the entity's drawings.

### 7.2 The request states, from real states only

`presence/web/ask-state.mjs` is pure (no DOM, no network) and maps what the apps already know to the directive's
words (§7). "Real" means each word comes from a field or an outcome that exists today. The word below is the state's
short word, `word` in the view model, for the entity and the chip; the status line says something else (next
paragraph after the table):

| Word shown | State | Console: from | Pocket: from |
|---|---|---|---|
| (nothing) | `empty` | the field is empty | the field is empty |
| Draft | `drafted` | text in `#askObjective`; also after a clarification question (`t.kind === 'clarify'`, `console.js:3153`, shown at `:3170-3172`), with that question shown | text in `#objective`; also after the device's own private-details check (`research-ui.mjs:897`) |
| Sending | `submitted` | `POST /api/web/tasks` in flight (`console.js:3146`) | `research_submit` in flight (`research-ui.mjs:905`) |
| Queued | `queued` | task `status: 'queued'` (`webcortex/types.py:28`; labels `console.js:1514-1515`); with "no research worker is running" when `workerMissing(t)` (`console.js:1859-1868`) | the same status from the Spark (`research-ui.mjs:123`) |
| Working, step n of 4 | `running` | `discovering`, `reading`, `evaluating`, `synthesizing` (`console.js:1513`); "stopping" while `cancel_requested` | the same (`research-ui.mjs:121-127`) |
| Waiting for you | `awaiting_approval` | a privacy refusal (`kind: 'refused'` or a 400 naming private data, `console.js:3147-3152`): only your explicit "send anyway" and its confirmation resend it, never an automatic resend; a task `proposed` by autonomy (`console.js:1529`) | the voice panel's confirmation (`voice-ui.mjs:152-153`) when the request was spoken |
| Done | `completed` | `completed`; `partial` as "Done, partly" (the aggregator's words, `aggregator.py:443-445`); a stored answer (`kind: 'history'`) | `completed`, `partial` |
| Failed | `failed` | `failed` (`console.js:1883`), and any HTTP error with its existing words (`errorText`, `console.js:185-196`) | `failed`; an outbox entry refused for good (`outbox.mjs:40`; state `refused` set at `research-ui.mjs:285`), with "Edit" |
| Failed (web access off) | `failed`, note `web-off` | the submit's 409 "web access is disabled" (`isWebOff`, `console.js:183`): nothing was sent. The line says today's `WEB_OFF_TEXT` (`console.js:182`) with a link "Turn on web access" (`href="#webEnable"`). Activating it calls the existing `showWebOff` (`console.js:1802-1806`) once the page that holds the switch (`#research`; the notice stays there, ADR-119) has loaded: that function shows `#webOff` and then focuses `#webEnable`. The anchor rule alone (section 3.1 rule 4) would focus before `#research`'s loader shows `#webOff`, so on a first visit the switch would still be hidden. The draft stays in the field | the Spark's answer that research is off (`research-ui.mjs:88`): "Research is not available from this Spark." (the owner turns it on at the Spark; Pocket has no switch for it) |
| Paused | `paused` | writes paused by regulation at submit (HTTP 507, `console.js:192-194`: nothing was queued); a running task whose worker stopped responding (`t.worker_alive === false`, `console.js:1907-1908`: resumable) | the Spark held it (`heldBy === 'spark'`, `research-ui.mjs:294`: hourly limit, paused storage, research off; the words of `laterNote`, `:215-225`); the microphone paused because the page went to the background (`voice-ui.mjs:294`) |
| Offline · waiting to send | `offline` | the console server stopped (`state.offline`, `console.js:288-291`): the draft stays; the word is "Offline", since nothing sends it later | a submit that got no answer or an unconfirmed one, kept in the outbox (`research-ui.mjs:910-922`); an outbox entry waiting because the network or the Spark is out of reach (`state: "waiting"`, `outbox.mjs:13`; `heldBy === 'network'`, `research-ui.mjs:294`) |
| Cancelled | `cancelled` | `cancelled` | `cancelled` |
| Cannot tell | `unknown` | input that is none of the above (a malformed outcome or row) | the same |

"Cancelled" is a tenth word the directive's list lacks: folding a cancel you chose into "Failed" would be false, so it
keeps its own word. "Cannot tell" (`unknown`, the twelfth state) is what malformed input gives, never a guess and never
a throw. "Paused" is shown only from the sources in its row; research tasks have no paused status of their
own (`webcortex/types.py:28-29`). Monitors can be paused (`webcortex/scheduler.py:141`), but a monitor is not a
composer request; it shows its own status on `#research` as today. "Conversations" (§4.2, §8) are shown as what
exists: research history with follow-ups through `previous` (`console.js:3142`, `:3157`), no conversation store.

**The status line says today's sentences.** `line` (what the status line shows and announces) is, for every state that
exists today, the sentence that app says today, word for word: the console's from `console.js` (`submitResearch`,
`errorText`, `askCount`, `renderReport`'s messages, `taskLabel`) and its `index.html`; Pocket's from
`research-ui.mjs` (the submit handler, `fail()`, `buttons()`, `stageText()`, `drain()`, `refusedNote`) and its
`index.html`. 5A's node check reads those files at HEAD and compares. Only these lines have no counterpart today:
- "Cannot tell what is happening with this question." (`unknown`: a task row, outbox, draft or view model that is not
  one);
- "Cannot tell whether the question was sent. It is still in the field." (`unknown`: only after a submit whose
  outcome could not be read);
- "Draft" (a draft's line, shown nowhere unless a page renders it);
- "Completed · Answered from memory": the console's label and its badge (`renderReport`) on one line;
- "Waiting to send “{question}” · {note}": Pocket's outbox row (`drawOutbox`) without "written {date}" and "kept on
  this device until {date}", since the mapping reads no clock, and naming the question that waits, quoted and cut to
  90 characters (`short()`), since the field no longer holds it (fix round 1 of ASK-B, C6); with several waiting, the
  last asked is named and the others counted: "Waiting to send “{question}” and {n} more · {note}" (fix round 2, L4).
  While a question waits, this is the box's resting line (fix round 2, W1): the sentence said at Send shows first and
  gives way to it six seconds later (`ask-pocket.mjs` REST_MS); a page's sentence that clears the line, the general
  "Spark unreachable" and the person's typing give way to it (`ask.rest()`), and no "This device is offline" hint is
  said over it; it goes only when no question waits (sent or removed);
- a refused outbox entry with no note says `refusedNote`'s general sentence, where today's row is empty (`drain()`
  always writes a note, so it does not occur from Pocket's own code).

```js
export const STATES = Object.freeze(['empty', 'drafted', 'submitted', 'queued', 'running', 'awaiting_approval',
  'completed', 'failed', 'paused', 'offline', 'cancelled', 'unknown']);
export const TEXT = Object.freeze({ word, both, console, pocket });   // word: the "Word shown" column; the rest per app
export function fromTask(task, { app, workerMissing = false, workerDown = false } = {});
export function fromSubmit(outcome, { app, workerMissing = false } = {});
export function fromOutbox(entries, online, { draining, heldBy, sent, gone } = {});
export function fromDraft(text, limits, { app, mode } = {});
export function disclosure(kinds);                                        // -> { title, text, ok }
export const LIMITS = Object.freeze({ console: { chars: 2000, bytes: 8192, reserve: 200 },
  pocket: { chars: 300, bytes: 1024, reserve: 0 } });
// each mapping -> { from, state, word, line, say, tone, step, primary, secondary, accepted, invalid, override, kinds,
//                   count, controls: { send, talk, more, attach }, thread }
export const MARKS_MAX = 8;   // the thread's marks, one per page so far, then "+n"
```

`app` is `'console'` (the default) or `'pocket'`. `workerMissing` is a flag the page computes (the console's
`workerMissing(t)` reads a clock, `console.js:1859-1868`; Pocket's is `workerRunning === false`); `workerDown` says the
console's web status reports no worker alive (`queuedHint`'s first wording). The console's `LIMITS` carry its byte
limit: 8192 bytes (`MAX_TEXT_BODY`), less the 200 that the console's `askCount` kept for the rest of the body
(`console.js` at db49f67; the ask box counts now, `fromDraft`).

`outcome` is one of:
- `{ kind: 'sending' }`: the composer's own request in flight;
- `{ kind: 'task', task }`: accepted (the console's task row; Pocket's `{ id }` or `{ id, replayed }`);
- `{ kind: 'history', topic }` (console);
- `{ kind: 'clarify', clarify }`: the server's field is `clarify` (`text` is read too);
- `{ kind: 'refused', kinds }`: the privacy screen (console) or Pocket's own check before sending; every console
  refusal offers the override (`_web_submit` refuses only a send without authorization, `console/server.py:534-535`);
- `{ kind: 'web-off' }`;
- `{ kind: 'error', status, message, code }`: the console's in its own words (`errorText`); Pocket's by code, then
  status (`fail()`), its transport message ("Spark returned N") never shown;
- `{ kind: 'thrown' }`: the page's submit threw;
- `{ kind: 'offline' }` (console: the server stopped) or `{ kind: 'offline', kept, unverified, message }` (Pocket: kept
  in the outbox, the field empties; `unverified` for a reply Pocket could not confirm; not kept, `message` says why);
- `{ kind: 'empty' }` and `{ kind: 'too-long', chars | bytes, limit }`: stopped before sending.

**No second store, no transition machine.** The module has only these stateless mappings: each takes what the app
already holds (the field's text, the submit's outcome, the server's task row, the outbox entry) and returns the words
to show. It keeps no record of a request of its own and has no `next()` function: what a request is doing is always
read again from the server's task row or the outbox, never derived from an earlier word. The composer shows the
mapping of the newest input. 5A's node check proves every state comes from one of these inputs, and that the same
input always gives the same words.

**The thread (LIVING S1, owner decision `LIVING-ANSWERS` 3 and 4, ADR-115).** A task's model (`fromTask`, and
`fromSubmit` for an accepted task) carries `thread`: the ask box's foot drawn as one quiet line about the page's
**focus task**, the task this page last sent or opened, kept in page memory only (§7.3). `thread` holds the task's
`id`, `status`, stage `word`, `question` (cut to 60), `step` and `stepText` ("2 of 4"), `pages`, `marks` (up to
`MARKS_MAX`), `moreText` ("+3") and `marksLabel` ("11 pages so far"), `note` (the line when it says more than the
stage word: cancelling, no worker, the worker stopped, a proposal, an ending with its reason, the Send's own
sentence), `offered` (Pocket: "“{owner}” offers this research to this device."), its own `actions` (`accept`, Pocket's
"Accept hand-off"; `dismiss` once the task has ended) and two sentences: `quiet`, drawn while the entity's lead task is
this one (a running stage is the entity's word, so only what the line adds), and `named`, drawn otherwise (the stage
word or the note with the question). `sections` are the details: Stages (each stage in words, done, in progress or not
reached, the end, and "The stage is the one the worker reports; nothing is estimated."), So far (the counts in words),
Asked from, Chosen as (the kind and why it was chosen), Budget (console) and Your question (how a follow-up was read,
"already running"). `say` is what the status region announces: a running stage with its step ("Reading · step 2 of
4"), otherwise `line`. `line` stays today's sentence, so the table above and its pins are unchanged; `thread` and `say`
are what the foot draws and says. A draft, the outbox, a refusal and every outcome without a task have no thread.
tests/js/thread_check.mjs checks every state and the table of homes (each fact of a label S1 removed has its home in
the thread).

### 7.3 The adapter per app, and the existing call behind each action

`presence/web/ask.mjs` draws the composer and drives `ask-state.mjs`; it calls nothing on the network itself. Each app
gives it an adapter:

```js
export function mountAsk(root, { app, limits, onSubmit, check, confirm, onMore, onAttach, onAction, top, slots, ids });
//   onSubmit({ text, disclose, ...extra }) -> Promise<outcome>   required: a missing one throws at mount
//   check(text) -> outcome | null   optional (ASK-B): the page's own check before anything is sent (Pocket's privacy and
//            length checks); an outcome is shown at once, without "Sending your question…", and onSubmit is not called
//   confirm(action, { kinds, title, text, ok }) -> Promise<boolean>   the console's dialog before a disclosure;
//            required on the console: a missing one throws at mount
//   top() -> { field, state } (px; one number for both) or null   where the field's growth stops (R3) and where the
//            state above the pill may rise to (M3); past it the state scrolls inside itself
//   slots: { attach: true | false, voice: Node, more: Node }   ids: { form, field, ... }
// -> { root, field, slots: { voice, more }, value, busy, focus(), clear(), setDraft(text), send(text, extra),
//      fit(), setAvailability({ send, reason, online }), render(viewModel), setDetails(node), detailsOpen,
//      openDetails(open), dispose() }
export const ANNOUNCE_GAP_MS = 1500;
```

- **Root and ids.** The composer is one `<form class="ask-composer">`. `ids` names its parts: ASK-A passes all of
  `askForm`, `askObjective`, `askBtn`, `askCount`, `askStatus`, `askDisclose` and `askDiscloseRow` (as `form`,
  `field`, `send`, `count`, `status`, `disclose`, `discloseRow`). The same id given to two parts throws, and so does
  an id already in the document at mount.
- **No kind of research** (owner decision `ASK-SIMPLE`). There is no `modes` option, no `setModes` and no `mode` in
  what `onSubmit` gets: the page sends every question as the automatic choice.
- **One path to the server.** Send, Enter and the disclosure all go through `onSubmit`, behind one busy guard: while a
  submit is in flight Send and the disclosure box are disabled and nothing sends twice. Enter, or a tap on the
  dimmed Send, with an empty field sends nothing: the console says its empty sentence ("Write a question or objective
  first."), Pocket says nothing ("Type a question to enable Submit." names a Submit that is not there). `send(text,
  extra)` is the page's own question (the console's "Research this on the web now"): a Send of that text through the
  same guard, `extra` (its `route`) given to `onSubmit`, the person's draft left in the field. The field is emptied only for an accepted outcome, and only if it still
  holds the text that was sent. The composer invents no timeout: a submit that never settles keeps "Working…" and
  `busy`; the page owns timeouts.
- **The override.** After the console's privacy refusal the composer remembers the refused text. The box "Send these
  details to search providers anyway" (above the pill) shows while the refusal is open: while the field holds exactly
  that text (the field is then marked `aria-invalid`), or, for the page's own question (`send()`'s: "Research this on
  the web now"), until the next input; that line names the question quoted and cut to 90 characters ("Nothing was
  sent. The question “…” contains …"; cut by character, never half of an emoji, and shown as plain text: its
  backticks are not code), and the confirmation names it quoted and whole (`disclosure(kinds, question)`; the dialog
  scrolls inside itself when it is very long; fix round 3, N7 c-e), so "anyway" never sends something the person
  cannot see. A refusal of a question the person changed while it was in flight shows **no** box and does
  not mark the field: "Nothing was sent. The question you sent contains {kinds}, and you have changed it since. Send
  it again when it is ready." (fix round 2, M1: before it, ticking the box sent the old text, with the address the
  person had just removed). Any input removes the box and every action the outcome offered, as `clearPrivacy` did
  (`console.js:3120` before ASK-A). Ticking it calls the page's `confirm` (today's `confirmAction` dialog with
  today's words: `disclosure(kinds)` for the field's own question, `disclosure(kinds, question)` for the page's own
  question), then sends the refused text once with `disclose: true` (and its `extra`);
  declining unticks it. The console's `confirm` is required, so the box the refusal sentence names always shows with
  it. Pocket has none. While a Send is in flight or
  the refusal is open, `render()` of a task or outbox model (a poll) changes nothing: the line is about the newest
  question (fix round 1, B1); input, a new Send, `clear()` and `setDraft()` close the refusal.
- **The count.** In today's words for each app, shown only from 80 % of a limit (characters or bytes; `count.near`
  of `fromDraft`): the console's (`askCount`, `aria-live="polite"`) with the "too long" sentences in its place;
  Pocket's with characters and bytes, the bytes those of the body `body()` builds (no kind of research any more).
- **`setAvailability({ send, reason, online })`.** The page disables Send, with a reason shown on the one state line
  while the field holds text: Pocket's `'unpaired'` ("Pair with a research-enabled Spark to submit."); Pocket's line
  also says "Shorten the question to enable Submit." and, while `online` is false, "This device is offline. …". The
  component also knows the console's `'web-off'` ("Turn on web access first."), but the console never passes it: its
  ask box is disabled only while the server is stopped (`setOffline`, no reason: the banner says why), and web access
  off is answered by Send itself, with the web-off line and its "Turn on web access". "Type a question to enable
  Submit." is not shown: with an empty field Send is dimmed and says what Enter says.
- **The microphone.** The voice slot is always shown when the page gives it, with Send after it; there is no
  `setCapture`.
- **Showing.** The line and its actions change at once; only the screen reader's announcement waits, at most one per
  `ANNOUNCE_GAP_MS`, the latest winning. Two live regions: `p.ask-say` (`role="status"`, `aria-live="polite"`,
  `aria-atomic="true"`, visually hidden, outside the line so it is never hidden with it; id `ask-{n}-say`) says each
  status line; the console's count (`askCount`, `aria-live="polite"`, no role) says the count and the "too long"
  sentences. The status line (`askStatus`) is not a live region; Send's `aria-describedby` names it. The same words
  are said again after a new Send or an edit (each attempt is heard), never for a repeated `render()` alone. A view
  model that is not one shows "Cannot tell what is happening with this question.". Focus inside the composer when
  Send is pressed returns to the field after the outcome, unless the page has moved it elsewhere. The composer writes
  its real height, the dock included, to `--ask-h` on the root element, from which the page's scroll padding keeps
  what it covers clear (WCAG 2.4.11); the hero's place never reads it (R3). With `top()` given, `fit()` caps the state
  part at the room from the pill's real top edge up to `top().state` and the field's growth at the room under
  `top().field`, the same with or without a state: a state never takes room from the field (fix round 3, N4). It
  reads layout only when that room can change (fix round 2, M5): the box's size (from its `ResizeObserver`, in the
  next frame), the state appearing or going, a resize, and the page's `ask.fit()` when its entity moves (a change of
  page) or the entity's word changes size (it wraps as what the individual is doing changes; fix round 3, N7 h);
  never per keystroke. A control of the state that takes the focus is scrolled fully into view inside it. The state
  is read from its first line when its kind changes; a refresh of the same kind (the 2-second poll) leaves it where
  the person scrolled it (fix round 3, N7 f).
- **The thread** (LIVING S1, ADR-115). A model with a `thread` is drawn as one quiet line in the state above the pill,
  in this order: the details (`.ask-details`, closed), the sentence (`askStatus`: `thread.quiet` while the form's
  `data-lead` is the thread's task, else `thread.named`), the step and the marks (`.ask-progress`: "2 of 4", one 6 px
  disc per page up to `MARKS_MAX`, then "+n"; the marks are one image named "11 pages so far"; their room is kept
  while a stage runs, so a new mark moves nothing), "Details" (`.ask-toggle`, a button with `aria-expanded` and
  `aria-controls`), and the actions, the thread's own first, then Open, then Cancel last: one Shift+Tab from the field,
  and on a phone the pill with its state stands on the keyboard. The details open in place above the line inside the
  part that scrolls, never in the entity's band; the focus stays on "Details"; Escape inside the state closes them and
  gives the focus back to "Details"; a poll's redraw leaves them open. A redraw keeps the focus on the same action, or
  gives it to the field when that action is gone (Cancel after a cancel). Typing keeps a thread's actions. The form
  carries `data-focus` (the thread's task), which `line.mjs` reads: while the entity's lead task (`intent.taskId`,
  written on the form as `data-lead`) is the focus task, the line under the entity hides, since the thread says that
  task's state. `setDetails(node)` puts the page's own part last in the details (Pocket: "Who drives this research"),
  the same node through redraws; `detailsOpen` and `openDetails(open)` read and set the disclosure. What is said is
  `say` (a running stage with its step), once per change.
- **The focus task** (LIVING S1, V2-3). Each adapter keeps one: the task this page last sent (`track`, or the Send's
  outcome) or opened (`open(task, chosen)` from the console's `loadTask`, Pocket's `openTask`), in page memory only:
  none after a reload, and a monitor's, sleep's or another device's task never becomes it by itself. `focused()` names
  it. While it runs it is followed (`following()`; the console's poll reads it on any page, even when it was only
  opened, and not twice on Research); when it ends its outcome and its one action stay, with Dismiss, until it is
  dismissed, a new question is sent or another task is opened; no timer removes it. A dismissed task comes back on the
  console only when the person opens it again. On Pocket a page sentence (`say`) is said on the thread while it is
  drawn, so Cancel stays; `handoff(id, { owner } | null)` (from `research_session`) puts an offer of the focus task to
  this device on the thread with "Accept hand-off"; Pocket's poll reads the focus task first and its session with it.

| Action | Console (`console/web/ask-console.mjs`, given a context object as `loadArtifacts` gives one, `console.js:3286-3287`) | Pocket (inside Pocket's own modules) |
|---|---|---|
| submit | `POST /api/web/tasks` with `{ objective, mode: 'auto', authorization?, previous?, route? }` (`ask-console.mjs` `requestBody`), mapped by `outcomeOf` / `outcomeOfError`; web access off is answered without a request; an accepted task stays on the page it was sent from, a `history` answer opens `#research` | `research_submit` with `{ objective, request }`, no kind of research (`ask-pocket.mjs` `requestBody`, `outbox.mjs` `request`), through `submitQuestion` (`research-ui.mjs`), including the outbox when the Spark is out of reach (`keeps`); any other failure by status and code (`outcomeOfError`); Pocket's own checks first (`precheck`, given to the ask box as `check`); an accepted task opens on `#research` after "Queued" is said, and the line follows it (`follow`, `track`) |
| cancel | `POST /api/web/tasks/{id}/cancel` as `taskActions` does (`console.js:1771-1789`) | `cancelTask` (`research-ui.mjs`), from the line's "Cancel research" (since LIVING S1 the only one: the research view's second "Cancel research" is gone) |
| accept hand-off | none (the console has no session ownership) | `sessionAction(id, 'accept')` (`research-ui.mjs`), from the thread's "Accept hand-off" (LIVING S1) |
| dismiss | the adapter's own: the focus task is let go, the line cleared | the same; the line gives way to the questions that wait, or clears |
| resume / retry | `resumeTask` (`console.js:1791-1802`) | `continueTask(id, true)` (`research-ui.mjs:800-804`): the continued task is followed |
| updates | the research view's existing poll, **widened** (below): `schedulePoll` (`console.js:2218-2222`) and `poll` (`:2224-2253`) | Pocket's existing poll (`research-ui.mjs:858`), unchanged: it has no view guard today and gets none; each task row it reads goes to the adapter's `follow`, which draws the followed task's line when it changes; the outbox's rows go to `outbox` |
| attach | not built: the console's ask box has no attach; uploads stay on the Artifacts page (`#artifacts`), and the console has no "More" | absent: Pocket shows no artifacts (ADR-079 consequences) |
| microphone | owner decision O31, answered by the owner's words of 2026-12-04 (ASK-SIMPLE in `OWNER_DECISIONS.md`: the icon switches to voice mode by this rule, and from it by the panel's own stop): goes to `#voice` (the panel mounts as today), except that once consent was given in this page visit and session, the voice slot's control (below) starts listening in place when the reply will be spoken: mode `voice_text`, speech output up and not muted | the same rule (O31) while the paired Spark offers voice; where it offers none but the phone dictates on the device, the same icon dictates into the field (owner decision ASK-ANSWERS; `research-ui.mjs:890` `dictate`, on-device recognition only), a second tap stopping it; neither: no icon |
| open result | `#research` + `openTask(id)` (`console.js:1825`) | `#research` + `openTask(id)` (`research-ui.mjs:609`) |

**The voice slot: the compact microphone control (5C, `voice/web/voice-talk.mjs`).** The owner's "microphone icon for
switching to/from voice mode" (ASK-A). `mountTalk(parent, { app, onOpenVoice, onLive, onDictate })` returns `{ node, button,
state, live, setDisabled(on), setDictation({ on, live }), dispose() }` (`onDictate` and `setDictation`: Pocket's Dictate folded into the icon, ASK-ANSWERS: while on, a tap calls `onDictate`, the icon is named "Dictate" and, while live, "Microphone on"; a live capture of the panel wins); the page puts `node` in `slots.voice` and calls `setDisabled(busy)` from
the composer's busy state, and on lock `window.__nsfVoice?.client?.micOff()` with `setDisabled(true)` (busy
sets `aria-disabled="true"` and the control ignores taps; it never sets `disabled`, so a focused button keeps focus,
and never while a capture is live, which can always be stopped). `onLive` is called once at mount, then whenever the
panel's capture becomes live or a live capture ends; a start that never went live calls nothing. If `onLive` throws at
mount, `mountTalk` throws it and leaves nothing mounted (no node, listener or watcher). The control holds no microphone,
lease, session or stream: it follows the page's voice panel (`voice-ui.mjs` `watchPanel`, before or after the panel
mounts) and reads the panel's client on each of its `state` events. Its states, each from the client: **off**;
**asking** (a start in flight, `client.starting`; an open consent dialog is not asking); **live** (the microphone on
and a track still capturing); **speaking** (a reply plays, output not muted); **unavailable** (not a secure page, the
browser blocked the microphone, speech recognition down, text-only mode; the reason in today's words is the button's
description), which wins over asking. A tap, by owner decision O31 (answered by the owner's words of 2026-12-04, see `OWNER_DECISIONS.md` under ASK-SIMPLE): live stops it
through the panel's own stop (`client.micOff`); off or speaking starts it in place through the panel's own start path
(`startMic`: consent check, lease, `getUserMedia`, the busy and hand-off notices) **only** when all hold: consent was
given in this page visit and session (the dialog's "Allow microphone", or a capture started here from the panel;
reset by every new session whatever ended the old one, i.e. in the client's `start()`, and also when the session ends:
"End voice session", the server's "session ended" event, a 404 on the lease renewal or on the event poll, a forgotten
conversation (a fresh session), and consent withdrawn), a session is open, speech
recognition is up, the mode is `voice_text`, speech output is up and not muted, and the guided voice check is not
capturing. Otherwise, and in every other state, it does what Talk does in the table (`onOpenVoice()`, `#voice`), so
the microphone is never opened by the control on first use, not even when the server remembers an earlier consent. A
start that leaves no live capture opens `#voice` too, where the panel says why. What `tests/js/voice_talk_check.mjs`
proves: `live` turns false, once, on every way a live capture ends (the control, the panel's switch, an error,
`pagehide`, every track ended by itself, the lease lost, the session ended, consent withdrawn, Pocket's page hidden; a
change of input is off then on). A start in flight is cancelled by `micOff()`, `pagehide`, consent withdrawn, the
session ended and Pocket's hidden page, and a browser answer that arrives after any of them, or after the session
changed, is stopped and its lease given back, with no "on"; a start cancelled while the lease is asked for gives back
a lease granted later and shows no error if the request fails; one cancelled while the audio context resumes never
asks for `getUserMedia`; one cancelled while the worklet loads sends "on" and "off" once. The guided voice check begun
during a start in flight cancels it, so only one capture is live. A lease that does not answer within one renewal period
(`RENEW_MS`, 5 s) ends the start with "The voice service did not answer, so the microphone stays off.", and a later
start works. When every track ends by itself the capture ends through `micOff()` ("The microphone stopped: the browser
or the device ended the capture."), so the switch, the indicator, `data-mic`, `nsf:voice`, `nsf:capture` (off once)
and the lease agree. While the voice check captures, `micOnNow` refuses. A panel mounted later first ends the earlier
panel's capture, so no capture stays on unfollowed; a host whose `watchPanel` callback throws does not break the mount.
No live region of its own: the shell's chip announces "Microphone on"; the control's name says its state ("Talk",
"Microphone on", "Waiting for microphone permission", with " · reply playing" while a reply plays), and its icon's
shape too (live adds a sound mark either side of the microphone; unavailable is crossed), so off and live are not
told apart by colour alone. `nsf:voice` and `nsf:capture` keep the shapes of commit 313c012; the client tells the
views with `state` only. The way back: on the voice page, the button "Type instead" (the keyboard icon and its visible
words) on a dock at the bottom of the screen, where the ask box stands on the other pages, in the first screen at
every size (fix round 1, R5; before it, an unnamed icon 1291 px down the page at 390×844), stops the microphone through
the panel's own stop first, then opens the page the person came from (Presence when that page has no ask box) with the
focus in the ask field and the draft kept. A plain change of page starts or stops no
capture.

**Where the composer's live state comes from (ADR-098).** Before ASK-A the console's poll ran only on the research
view: `schedulePoll` returned unless `state.view === 'research'` (`console.js:2207` at db49f67), and so did `poll`
(`:2214` there). A question sent from `#presence`, or a return to Presence with Esc while a task runs, would have left
the composer's line frozen ("Working, step 2 of 4" after the task has finished). Two existing sources were compared:
- **The Presence channel's long-poll** (`presence/web/channel.mjs`) runs on every page, but it is not a record of a
  task. It carries at most eight activities (`activities: cands[:8]`, `presence/aggregator.py:576`). A finished task
  appears for only 8 seconds (`FINISHED_WINDOW`, `aggregator.py:49`). It has no cancelled state at all (only
  completed, partial and failed are read, `:427-449`). And it leaves out a task that waits for the owner's approval
  (`:401-402`). The composer would have to conclude "finished" from a task's absence, which is a guess, not a state.
- **The research poll** reads the task row itself (`GET /api/web/tasks/{id}`, the call `loadTask` makes), which holds
  every status word the composer shows, cancelled included.

**Chosen: the research poll, widened.** The guard becomes "on the research view, **or** the composer has a task it
started that is not finished". Off the research view, the widened poll fetches only that one task (not the list),
every `POLL_MS` (2 s, `console.js:1521`). It stops when the task is finished (completed, partial, failed or
cancelled), when the server answers 404 for it (it is no longer followed: fix round 1, B6), when a new question is
sent (from that moment the line is about the new question: B1), and while the page is hidden (`document.hidden`: this
part of the poll obeys the directive's "no polling while hidden", §12). While the server seems stopped
(`state.offline`) no task is read: the poll asks only the server's status (`GET /api/web/status`) every `POLL_MS`, so
the page finds out by itself that the server is back (fix round 1, B2: before it, one aborted request could leave
"Server stopped" and disabled controls until the owner moved); that first answer ends the stop (`request()` calls
`setOffline(false)`, `console.js:273`) and the poll goes on. It **resumes** when the page is shown again, on
`visibilitychange` to visible (the console had no such listener; Pocket's is `research-ui.mjs:938`). Without this the
chained timer would simply stop and the line would freeze again. No new endpoint and no new timer: the same
`web.timer`. The tests, in `tests/e2e/test_console_composer_e2e.py`: `test_poll_stops_when_hidden`,
`test_poll_resumes_when_shown`, `test_b2_after_an_aborted_request_the_page_finds_the_server_back_by_itself` (offline
and back), `test_b6_a_followed_task_that_is_gone_is_not_asked_for_again` and
`test_b1_a_refresh_never_overwrites_the_line_about_a_newer_question`. It is the same request the page already makes on
the research view, for the one task the owner is waiting on. Pocket needs no change: its poll already runs whatever section is showing (`research-ui.mjs:836-839`:
paired, research allowed, page visible, a task active). The router does not add a view guard to it.

**The limits that stay**: the console's 2000 characters in a body of 8192 bytes less the 200 kept for the rest of the
body (`LIMITS`, `presence/web/ask-state.mjs:24-30`, counted by `fromDraft`); Pocket's 300
characters and 1024 bytes (`pocket/web/index.html:11`), 10 questions an hour per family (`research-ui.mjs:99`), at most
10 waiting questions kept 7 days (`outbox.mjs:8`); the upload's size limit and 1 MiB chunks, the make's 60 s and 16 MiB
(ADR-079). An unsafe or unclear request is answered by the existing clarification or refusal, never by choosing a path
silently (§7).

---------------------------------------------------------------------------------------------------------------------

## 8. The workspace presenter (directive §9; ADR-106)

### 8.1 What a person sees

Whatever is opened in Workspace gets a layout made for its kind: a report reads as a focused column; a table uses the
full width; pictures get a canvas; a sound gets a player; an interactive model gets its own surface. Every item says,
in words, what kind of thing it is: checked evidence, something you gave, something NeuroSciFi made, a model's
conclusion, something imagined, or a claim without support. Expand (full screen), collapse, and back to Presence
(the emblem or Esc) are always there. "Open beside" puts a second item next to the first for comparison, with "Swap"
and "Close pane" (two panes at most; RESPONSIVE_SPEC §3.2; package 6A).

**Export.** Keeping a copy outside NeuroSciFi is command-line only today, and the presenter says so rather than
offering a button that does not exist. Every artifact's details show its export command, the server's `export`
field (`nsf artifact export ID FILE`, `console/artifacts.py:465`; for a held file, how to forget or release it,
`:396`); today the page shows it only when it cannot draw the item (`artifacts.mjs:219-222`). A research report is
printed in a terminal with `nsf web show ID` (`webcortex/cli.py:1207`), and its details say that.

### 8.2 The registry

`console/web/workspace.mjs` (package 5B) exports exactly these:

```js
export const LAYOUTS = Object.freeze(['reading', 'wide', 'gallery', 'audio', 'interactive', 'compare']);
export const PROVENANCE_CLASSES = Object.freeze(['verified', 'owner', 'made', 'inferred', 'imagined', 'unsupported', 'unknown']);
export function register(kind, { layout, title, provenance, exportHint, actions, render });  // once per kind
export function kinds();                    // the registered kinds
export function presenterFor(item);         // {kind, layout, title, provenance, actions, exportHint, mount}
export function present(item, pane, ctx);   // one item per pane: sets pane.dataset.layout, mounts, returns ready
export function leave();                    // disposes the shown item and removes pane.dataset.layout
```

- `register`: `layout` is a name of `LAYOUTS` or a function of the item; `title`, `provenance`, `exportHint` and
  `actions` are functions of the item; `render(item, body, v, ctx)` draws the content into `body`. Registering a kind
  that has a presenter throws.
- `presenterFor(item)` never throws: an item whose kind has no presenter gets the `unknown` presenter.
- `mount(root, item, ctx)` draws the item it is given, by that item's own kind, appended to `root`, and returns
  `{node, ready, dispose}`. `ready` settles when the drawing is done. `dispose()` stops a sound, unmounts a model,
  removes the listeners it added and its nodes; after it nothing more is read or drawn.
- The frame draws, in order: the provenance line (8.3), the title, the content, and the export commands, each
  command in a code element of its own.
- `provenance` is `{cls, words, source, when}`: `cls` is a name of `PROVENANCE_CLASSES`, `words` the label, `source`
  where it came from (or null), `when` seconds since 1970 (or null).
- `exportHint` is a list of `{words, command}`. Commands are the command line's, built only from an id the server
  makes (`artifact-` and 32 hex digits, a task's UUID, a revision number):
  - something kept or made: `nsf artifact export ID FILE`; a held file: `nsf artifact forget ID` and
    `nsf artifact release ID`;
  - a research report: `nsf web show ID`;
  - a graph: `nsf graph show ID` and `nsf graph export ID FILE`;
  - knowledge: `nsf web knowledge` (no command prints one item by its number);
  - nothing to export: the frame says "There is no command to keep a copy of it."
- `actions` is a list of `{name, label}` that the page wires and draws beside the item: `forget` ("Forget") for
  something kept or made, then `leave()` once it is forgotten. The presenter draws no action button.

Item shapes:
- something kept or made: the detail of `GET /api/artifacts/{id}` as the server sends it; its kind is the server's
  `view`, and counts only with an id of the form `artifact-` and 32 hex digits;
- a research report: `{kind: 'report', task}`, `task` from `GET /api/web/tasks/{id}` (the report is `task.result`);
- a knowledge item: `{kind: 'knowledge', knowledge}`, one item of `GET /api/web/knowledge`;
- a graph: `{kind: 'graph', graph}`, from `GET /api/graphs/{id}`.
An item names its own kind only as `report`, `knowledge`, `graph` or `unknown`.

`ctx`: the page's helpers as the "Made and kept" view receives them (`h`, `rich`, `table`, `technical`, `kv`,
`badge`, `fmtBytes`); `content(id, 'text'|'bytes')` (the stored file), `image(id)` (`{url}`, the short-lived picture
address under `/artifact-image/`), `explorable()` (the runtime module: `artifacts.mjs` `loadExplorable`), and
`draw.report(task, {h})`, `draw.knowledge(knowledge, {h})`, `draw.graph(graph, {h})` (a node or a list of nodes; a
renderer that builds with the given `h` has its listeners removed by `dispose()`). The presenter never fetches.

The kinds and the renderer each uses:

| Kind | Renderer | Layout |
|---|---|---|
| `report` | `ctx.draw.report`: today's `reportBody(r, t)` (`console.js`), with `reasoningBlock` and the comparison table | `reading` (a comparison: `compare`) |
| `document` | `showDocument` (artifacts `view` `document`, `artifacts.mjs`) | `reading` |
| `held` | the hold notice (`artifacts.mjs`) | `reading` |
| `table` | `tableOf` (`artifacts.mjs`) | `wide` |
| `svg` | `showSvg` through the allow-list (`artifacts.mjs`) | `gallery` |
| `raster` | `showRaster` (`artifacts.mjs`) | `gallery` |
| `sound` | `soundBlock` (`artifacts.mjs`) | `audio` |
| `explorable` | `showExplorable`, the explorable runtime's own mount (`artifacts.mjs`) | `interactive` |
| `unknown` | "This view cannot show it…" with the export command; the server's `view` `facts` is this kind (`artifacts.mjs` `cannotShow`) | `reading` |
| `knowledge` | `ctx.draw.knowledge`: one knowledge item as the list draws it today (`console.js`), with its versions, sources and review actions | `reading` |
| `graph` | `ctx.draw.graph`: one graph as its detail panel draws it today (`console.js`) | `interactive` |

Video has no renderer and no kind, and Pocket shows no artifacts (ADR-079); neither is claimed. A future kind is a
`register` call and the server field that names it.

### 8.3 Provenance classes that must stay visibly apart

The presenter draws the item's provenance line before its content, from these server fields only:

| Class | Item and field | Words |
|---|---|---|
| `verified` | knowledge with provenance `verified_conclusion`, status `accepted`, not stale and not contested | "Last verified" |
| `owner` | something kept with `origin == 'given'` | "Given by you" |
| `owner` | knowledge with provenance `user_asserted`, status `provisional` or `accepted`, not stale and not contested | "Asserted by you" |
| `made` | something kept with `origin == 'made'` | "Made by NeuroSciFi, not evidence" |
| `inferred` | a report whose `reasoning` holds a model-written answer | "Model-written summary" |
| `inferred` | knowledge with provenance `verified_conclusion` and status `provisional` | "Last checked against sources" |
| `inferred` | a graph with origin `learner` | "Learned from datasets" |
| `imagined` | no item the Workspace opens | — |
| `unsupported` | a report with no sources read | "No sources were read." |
| `unsupported` | a report whose `reasoning` is the template (no model sentence survived) | "Extractive summary (template)" |
| `unsupported` | knowledge that is contested; knowledge that is stale | "Contested", "Stale" |
| `unsupported` | knowledge with status `rejected`, `superseded` or `archived` | "Rejected", "Replaced by a newer version", "Archived" |
| `unknown` | a report with no `reasoning`, where today's page heads the answer "Answer" | "Answer" |
| `unknown` | no provenance field; any other origin (`fetched`); a graph with origin `founding` ("Founding graph: not learned here"); a report not finished | "Not established" |

Rules:
- An item whose class cannot be read shows "Not established", never "verified"; "verified" means accepted, not stale
  and not contested.
- The line then names where the item came from ("Made from …", "Research task ID (origin)", "From 2 sources",
  "Lineage: …", or "source not recorded") and when.
- Control and direction-changing characters in a title or a source become spaces, as the artifact store cleans a
  label.
- The seven classes differ by their words first and by shape second (`workspace.css`: the edge's style and width,
  the words' underline or slant), never by colour alone; contrast settings change colours only.
- No renderer may drop a citation, a limitation or a freshness note.
- `fetched`: nothing writes this origin. The first writer of it changes the server's `provenance` field and the
  "Made and kept" page's badge to a choice on `origin` with three answers in the same change; until then the page's
  badge keys on `made`, and the Workspace says "Not established" for it.

### 8.4 Knowledge and graph items

The directive names knowledge retrieval and "a complex cognitive relationship [that] may require an interactive
graph" among the work that gets its own space (§4.2, lines 302-315). So opening **one item** is Workspace; the
**lists** stay Control pages:
- `#knowledge` (the list, filters, review queue) and `#graphs` (the list of graphs and fitting jobs) are Control.
- Choosing an item, through the knowledge item's "Open" or the graph's existing "Show" button (`showGraph(id, button)`,
  `console.js:1153`), sets `#knowledge/<id>` or `#graphs/<id>` (section 3.1 rule 3). The router enters Workspace
  mode, the entity moves to the adjacent host, and the presenter draws the item with kind `knowledge` (layout
  `reading`) or `graph` (layout `interactive`). The renderers are today's, moved into a `register` call: no new
  drawing code.
- Back, or Esc, returns to the list (section 2.2). Every control of the item keeps its handler: accept, reject,
  re-check, archive, forget for knowledge; the graph's own controls.
- Who builds it: 3A (the item address in `destinations.mjs` and `resolve()`), 5B (the two kinds), 5D (the console
  wiring and its e2e, `tests/e2e/test_workspace_presenter_e2e.py`). The inventory rows `console.knowledge` and
  `console.graphs.detail` keep their Control target (the lists); 5D adds the item view to them (the item address in
  the row's note and its `check`) in the commit that builds it.
- Memory records are not items with an address: the Memory log stays a Control page (owner decision O17).

---------------------------------------------------------------------------------------------------------------------

## 9. The honesty map (directive §6.3 and §6.4; ADR-104)

What the entity may show, and the real signal behind each. "Backed" means a runtime fact exists today and reaches the
entity; the composition is what `ACTIVITY_CONCEPT` (`interpreter.mjs:12-18`) or the aggregator picks. Today's 20
activities (`contracts.mjs:7-9`, the same list in `aggregator.py:33-35`) are all backed by at least one source.

| §6.3 state | Activity or condition | Real signal (code) | Shown today as | Verdict |
|---|---|---|---|---|
| Idle equilibrium and presence | `idle`, `resting` | nothing runs (`aggregator.py:569-570`); you interacted in the last minute (`interpreter.mjs:109-111`) | `present`, `resting` | backed |
| Listening and sensory attention | `listening` | the microphone captures (`nsf:voice`, `presence.mjs:253-272`; the voice snapshot, `aggregator.py:550-552`) | `listening` | backed for listening. **Pocket's sensors are not the Spark's attention**: the entity on Pocket shows what the Spark does (`pocket-boot.mjs:1-4`), so live sensing is shown by the attention chip (6.3, row 3), never by the entity |
| Reasoning and planning | `reasoning`, `planning`, `interpreting` | the local model writes an answer (`aggregator.py:117-119`); the web was judged needed (`:101-104`); a spoken request is being read (`voice/hub.py:1035`) | `thinking`, `exploration` | backed |
| Research and evidence acquisition | `searching`, `reading`, `verifying`, `comparing` | the task's stage and newest event (`aggregator.py:95-112`) | `researching`, `reading`, `evaluating evidence`, `comparing` | backed |
| Data exploration | `analyzing` | a graph job holds its lease (`aggregator.py:460-465`) | `computing` | backed, only for graph jobs |
| Creativity and imagination | `simulating`, `predicting` | an imagined record or a prediction was written (`aggregator.py:452-459`) | `experiment`, `ideation` | backed |
| Artifact construction | `generating` (subsystem `artifacts`) | `activity.track("generating", subsystem="artifacts")` during a make (`console/artifacts.py:615`) | `responding` | backed; 4B may draw it as `construction` when `subsystem === 'artifacts'` (same signal, a fitting existing composition) |
| Speaking and communication | `responding`, `generating` | speech output (`interpreter.mjs:63-64`); the report being written (`aggregator.py:121-123`) | `responding` | backed |
| **Reflection and metacognitive evaluation** | none reaches the entity | a reflection **does** run: `reflection.reflect()` writes a `web_reflections` row (`webcortex/reflection.py:190-206`), on the owner's request or on a schedule when the owner's `reflection` setting is on (`:249`). The aggregator does not read it (`aggregator.py:450-465` reads predictions, imagined records and graph jobs only) | nothing | **not drawn; disclosed as not shown.** It could be shown honestly with a word the entity already has (a background "analyzing" just after a reflection is stored, as predictions are shown today), but that needs a change to `presence/aggregator.py`, which no PRESENCE package owns: owner decision O11, default not shown |
| Learning and memory integration | `learning`, `consolidating` | a monitor found a meaningful change (`aggregator.py:448-449`); verified findings are consolidated (`:115-116`) | `discovery`, `construction` | backed |
| Consolidation and stabilization | `consolidating` | as above | `construction` | backed for consolidation; "stabilization" has no separate signal and is not claimed |
| **Self-evaluation and improvement** | none | the Metaplastic Cognitive System measures, but its first mechanism ships off (`dc64085`), shows nothing in the console (`docs/mcs/ARCHITECTURE.md:1461-1469`), and its decision record forbids a new Presence word (ADR-093, `ARCHITECTURAL_DECISIONS.md:8084`); any Presence indication is MCS Wave 6, from measured records only (`docs/mcs/ARCHITECTURE.md:1467-1469`, `:1986-1989`) | nothing | **not drawn; disclosed as unsupported** |
| Uncertainty | `comparing` | contradictions found while evaluating (`aggregator.py:108-111`) | `comparing` | backed only while sources disagree; otherwise uncertainty is said in words where it is known (the report's "Uncertainties", `console.js:2068`; claim states), never drawn as a mood |
| Degraded operation | conditions `network_degraded`, `resource_constrained` | failing providers, unreachable speech engines, memory pressure, paused writes (`interpreter.mjs:27-50`) | the `degraded` overlay (`planner.mjs:49`) | backed |
| Required owner intervention | `asking`; condition `awaiting_permission` | open questions (`aggregator.py:469-483`) | `asking`, the `question` overlay (`planner.mjs:47`) | backed |
| Disconnection and recovery | `disconnected`; `recovering` | the channel lost the server, or no key (`interpreter.mjs:83-86`); an expired lease on a task (`aggregator.py:414-417`) | `disconnected`, `recovering` | backed |

**Blends** (§6.3 "controlled compositional blending"). A blend may draw a second motif only from a candidate that is
really running at the same time: `intent.others` (`interpreter.mjs:114`, at most two, already named in words as
"Also: …" by `describe`, `:144-146`). Example: research with the local model reasoning → the research composition with
a structured-motion accent. Nothing is blended from time of day, from guesses or from a finished state. 4B's checks:
every blend has a real-state fixture that triggers it and one that does not; `CANONICAL_NAMES ∪ SYSTEM_NAMES` keeps
today's 23 (`canonical.mjs:210-212`: 6 entity, 12 doodles, 5 system) plus the 4 overlays (`:216-221`).

**Simulated is never presented as real.** The gallery's live harness drives made-up states and says so ("Not real
activity", row `gallery.live`). Screenshots and recordings made from fixtures are labelled as fixtures in every
report (plan §0 rule 8). The anticipative cue of §10 comes only from a real pending question (the `question` overlay)
or a finished task (`background_task_completed`, `aggregator.py:440-441`), one at a time, dismissible.

**How a cue is dismissed, and where that is kept.** A cue is shown as the line under the entity on `#presence` (owner
decision O3 (b): "Your research on … is ready", "A question waits for your answer"), with a "Dismiss" button beside it
(the target size of RESPONSIVE_SPEC §7.3, accessible name "Dismiss: " followed by the cue's words). Dismissing puts the line back to its resting
words and moves focus to the composer's field only if the focus was on the button. The shell keeps the dismissed cues
in the page's memory, keyed by their source (`task:<id>`, `question:<id>`), so the same cue does not come back while
the page is open; a different task or question shows its own cue. Nothing is stored: after a reload, a cue whose
source is still real appears once more (ADR-102). Dismissing never answers the question or opens the task; the chip
(row 4) stays lit while a question waits, because a dismissed cue is not an answered question.

---------------------------------------------------------------------------------------------------------------------

## 10. What is not synced across devices, and why (ADR-102)

| Kept where | What | Why it stays there |
|---|---|---|
| this browser, `localStorage` (as today) | the theme (`nsf.theme`, `theme.mjs:6`); the entity's motion, intensity and doodle preferences (`nsf.presence.prefs`, `contracts.mjs:46`); the console's voice settings (`voice-ui.mjs:38`) | there is no authorised transport for preferences between the console (loopback only) and a paired phone, and §11 forbids a second store or a new sync path. Pocket keeps nothing of the voice panel in storage (`voice-ui.mjs:42`) |
| this page, in memory only | drafts in the composer; recent items of the menu; which item a workspace shows | the console keeps your last question in memory only, never stored (`console.js:3128-3132`); Pocket's credential is kept sealed on the device and never read by its service worker (POC-07 as changed by O-3, `pocket/web/pair-keep.mjs`). Writing drafts to `sessionStorage`, as the plan's §6.2 suggested, would store question text that today is never stored; the composer's element persists across modes anyway, so a draft survives every move inside the page |
| already shared, unchanged | research tasks of one family, handoff of a research session (`research-ui.mjs:702-780`), voice handoff, the outbox per device (in the vault when open, `outbox.mjs:1-6`) | these are the authorised contracts that exist; PRESENCE shows them, it adds nothing to them |

**Recent activity and work history** (directive §8, line 907). Two different things, kept where they already are:
- *Recent* in the menu: the last five destinations and items opened in this tab, newest first, kept in the shell's
  memory only. A reload or a new tab starts it empty. Nothing is stored, because the console deliberately stores no
  trace of what the owner looked at.
- *Work history*: what was done, kept by the server and visible after any reload, on its existing pages: the research
  task list with its reports and follow-ups (`#research`; on Pocket, the family's questions), the made and kept
  items (`#artifacts`), the memory log of what was decided and deleted (`#memory`) and the autonomy decisions
  (`#autonomy`). The menu's search finds these pages by the keyword "history".

Syncing preferences, drafts or the open workspace across devices would need a new authorised contract: an owner-scope
route, family scoping, and a decision on what a phone may hold. That is a feasibility note for a later directive, not
part of this project.

---------------------------------------------------------------------------------------------------------------------

## 11. How "50 % fewer idle elements" is measured (ADR-103)

The idle view is what the app shows on opening with nothing running: before PRESENCE `#overview` in the console
(`console/web/index.html:39-53` at commit dc64085, with its header and nav) and Pocket's page; after PRESENCE, `#presence`. The census is
`census(page)` of `tests/e2e/census.py` (package 1B), at the eight viewports of §17, in both themes: (a) navigation
items, (b) other controls, (c) containers, (d) headings, (e) visible words, (f) elements with a hue.

**It is counted two ways, and reported per device class (phone, tablet, desktop: RESPONSIVE_SPEC §1.1):**
- **(i) The first screen**: what intersects the viewport on opening, without scrolling. This is today's census
  (`docs/presence-project/baseline/census.json`).
- **(ii) The whole idle document**: everything a person can reach on the landing view by scrolling, without
  navigating. For Pocket that is its whole long page; for the console, the Overview below the fold. Package 1D adds
  this count to `census.py` and measures the baseline for it on `dc64085`.

**The 50 % is a direction, and both counts are reported (ADR-103).** Owner decision O2 (answered 2026-12-03): "Be
reasonable, the 50% fewer is not a 'required' target, but more of a directive target". The census report gives, per
device class and viewport, (a)+(b)+(c)+(d) and (e) under both counts, each beside its baseline and the reduction
reached, measured honestly. A reduction short of 50 % is reported as it is, not as a failure, and no layout is
contorted to reach the number. The direction:
- Desktop and tablet: (a)+(b)+(c)+(d) toward 50 % lower under **both** counts, at each of their viewports.
- Phone: (a)+(b)+(c)+(d) toward 50 % lower under count **(ii)**; count (i) is reported beside it with the reduction it
  reaches. Today's phone first screens hold only 8 to 13 such elements (console 11, 12, 13; Pocket paired 8, 10, 12;
  Pocket unpaired 8, 13, 15 at 320, 390 and 430 px wide). The designed Presence home holds 7: the emblem and the
  menu button (a); the field, the microphone and Send, always (b; ASK-A fix round 1, R1: the row never changes); the
  composer and the home region (c); no attach button (not built). Its `h1` is visually hidden and counted in (g), not (d).
- Every class: (e) toward 50 % lower under both counts.

Hard rules, whatever the reduction: (f) holds only the entity, the emblem and live warnings, and none of the
reductions below is used.

**Reductions that do not count, and how the census catches each.** These are forbidden by §18 ("not through
inaccessible controls, suppressed warnings or weakened accessibility"), and the census fails on each of them. 1D
builds the detection; 7C applies it:

| Forbidden way to lower a count | How the census detects it |
|---|---|
| Moving text into visually hidden elements | a new count (g): words in visually hidden elements (`.vh`, `.pc-vh`, anything clipped to 1 px or less, or positioned off screen) that are **not** under `aria-hidden="true"`. (g) may rise above its baseline only by words that a parity row names as an accessible name or hidden heading (the Presence page's `h1`, the menu button's "Menu", the emblem's description), listed with their row in the census's allow-list; any other rise fails |
| Swapping a `<section>` (or `<article>`) for a `<div>` | (c) counts by role and box, not by tag: any element whose role is `region`, `article`, `group`, `complementary`, `form` or a landmark, and any element with a visible boundary (a border of at least 1 px, a background different from its parent's, or a box shadow) |
| Removing a border but keeping the box | the same rule: a box with its own background or shadow is still counted |
| Words in `hidden` elements | (g) also counts the words of elements with the `hidden` attribute inside the landing view's sections, unless an inventory row's `shows` declares the condition under which they are visible |
| Moving a control behind a disclosure without saying where | a count (h): controls inside a closed `<details>`, or inside an element with `hidden` within the landing view's sections. Each must belong to a parity row whose `target` names the disclosure that holds it; a control in (h) with no such row fails |

The counts still exclude the entity (`.nsf-presence`) and `[aria-hidden="true"]` content.

**No control leaves the idle view without a row saying where it went.** Every element id visible in today's idle view
(the console header, the nav, the Overview section; Pocket's header, nav and first screen) belongs to a row of
`feature-parity.json` whose `target` names a group and either a route or `"*"`. 7A proves every such row reachable
from the menu in at most two actions (open the menu, choose) and its controls visible there.

**The inventory is checked against a frozen baseline** (the inventory lane, 2026-12-02; findings F1 and the second
review's items 1-2). The files are `docs/ui/feature-parity.json`, `docs/ui/feature-parity.baseline.json` (frozen at
`dc64085`, committed alone by the coordinator before any product change) and
`tests/console/test_feature_parity_inventory.py`. What the gate checks, as the inventory lane is building it now:
- **Rows.** A baseline row may not disappear, and its capability, controls, words, limit values, `scripted` names
  and address may not change, except as below. An id that was not structural in the baseline may not become
  structural.
- **Where a row points.** A row's `current.file` must lie under `src/neuroscifi/`, so a row's words or limit cannot
  be "kept" by pointing at a document. Each `scripted` name's fixed text must appear in the code of that app.
- **Row kinds.** Besides destinations: `disclosure` (words such as `askHelp`, Pocket's `pushhelp`,
  `researchnotifyhelp`, `voicehelp`, `autoSwitchHelp`, `uploadOff`); `limit` (10 questions an hour, an outbox of 10
  kept 7 days, the character and byte limits, the upload and make limits, and timed refreshes such as the autonomy
  page's 15 s and the research poll); `recovery` (what a person is told to do after a failure, such as `errorText`'s
  advice for 403, 409, 429 and 507, and where focus goes, such as `showWebOff`); and live-region announcements.
- **Disclosures stay visible whenever their control can act on text.** A disclosure may be out of the layout only
  while its control cannot act, and its row says so. It is never visually hidden.
- **The `shows` field.** Each disclosure row says in `shows` when its sentence is visible; its value at `dc64085` is
  pinned, and a change needs an approval citing a decision that covers `shows` on that row. The inventory decision
  `O27` (owner decision O27) covers `shows` and `capability` on `console.disclose.ask` and `pocket.disclose.research`
  only, for the privacy sentence's move to the settings pages (section 7.1); it never covers their words, their
  controls or their removal. The census exemption for `hidden` words keys on `shows`: only a row whose `shows` is
  conditional may have its words out of the layout.
- **Approvals.** An entry of `owner_approved_changes` is `{row, field, item, reason, decision, approved_by_owner_on}`.
  `decision` must be an id in the `owner_decisions` list at the top of `feature-parity.json`, which is committed and
  holds ids of `.omc/handoffs/presence/OWNER_DECISIONS.md` answers (seeded with `IDENTITY-2026-12-02`, the owner's
  identity instruction). One entry excuses exactly one difference, never a whole row.
- **The product's name.** Words, a capability and control names may differ from the baseline by "NeuroSF" standing
  where "NeuroSciFi" stood, and by nothing else, with no approval entry: the gate compares them with "NeuroSF" put
  back. A name removed from a sentence ("Let NeuroSciFi choose" becoming "Choose for me") is a change of words and
  needs one entry citing `IDENTITY-2026-12-02` (ADR-108).
- **Checks.** Every row names in `check` the browser test that exercises it, and 7A fails when a row has none.

Simplification by removal is not a pass (§18).

---------------------------------------------------------------------------------------------------------------------

## 12. Constraints that bind every package

1. **No framework, no build step, no new runtime dependency.** Vanilla ES modules as today (`console.js:1`; ADR-001
   at `ARCHITECTURAL_DECISIONS.md:5`). New logic goes into new modules that receive a context object; `console.js`
   (3,377 lines) changes one package at a time.
2. **The CSP does not change by one character**, in the console (`console/server.py:65-66`), Pocket
   (`pocket/server.py:735`) or the setup page. So: no inline `<script>` or `<style>`, no `style=` in markup or through
   `setAttribute`; motion by CSS classes or the Web Animations API; SVG from the brand pipeline with classes, no
   `<style>` element (as the wordmark is, `tests/test_brand_wordmark.py:108-120`). 7B pins the header bytes.
3. **Pocket's offline shell.** Every file Pocket loads that changes or is added (for example `stage.mjs`,
   `destinations.mjs`, `shell.mjs`, `shell.css`, `ask.mjs`, `ask-state.mjs`, `ask.css`, the emblem file) goes into the
   service worker's list with a new cache name (`pocket/web/sw.js:1-5`, `neuroscifi-pocket-shell-28` today), and
   `tests/js/offline_check.mjs` follows (the name at `:26`, the count of 39 at `:32`). New shared modules are added to
   `SHARED` in `presence/__init__.py:19-24` so both servers serve them.
4. **The palette rule.** Grayscale everywhere; hue only for `--warn`, `--danger`, `--rust`, the entity's five flairs
   (`--pc-*`) and the wordmark (`--wm-*`) (`tests/console/test_palette_rule.py:20`), plus, from ADR-099, the emblem's
   own `--em-*` tokens (the `--wm-*` exception goes when 2D-build removes the wordmark's dead rules). No green except the entity's mint flair. 3A makes the rule scan every `*.css`, `*.mjs`, `*.js`
   and `*.html` of the console, presence, voice and Pocket web folders, plus `artifacts/web` (scanned today). Today
   it scans eight named files, three of them scripts or markup (`test_palette_rule.py:15-17`, `:83`), and not
   Pocket's `style.css`; a glob over stylesheets alone would drop those scripts. 2B allows an `--em-*` token to be
   **defined** only in `presence/web/theme.css` between the `nsf-emblem:begin` and `nsf-emblem:end` markers (the
   one marked emblem block 2D-build writes). A name
   rule alone cannot enforce that, so the test also checks where each definition is.
5. **Plain words.** Every sentence a person reads says what they can do and what happened, without internal names.
   Words the owner already knows stay ("Made and kept", "Your Spark").
6. **Inventory first.** A package that changes an id, a control, a disclosure or a limit updates
   `docs/ui/feature-parity.json` (the row's `controls`, `scripted`, `check`, or `structural_ids`) in the same commit,
   and regenerates `FEATURE_PARITY.md` from it with `scripts/ui/render_feature_parity.py` (its `--check` fails when
   the two differ; the Markdown is never edited by hand); otherwise the inventory test fails. The frozen baseline
   (`docs/ui/feature-parity.baseline.json`) is never edited by a package. A difference from it is allowed only
   through one `owner_approved_changes` entry `{row, field, item, reason, decision, approved_by_owner_on}` whose
   `decision` is an id in the committed `owner_decisions` list (an answer in
   `.omc/handoffs/presence/OWNER_DECISIONS.md`, or `IDENTITY-2026-12-02`); one entry excuses one difference. The
   product's name changing from "NeuroSciFi" to "NeuroSF" alone needs no entry (section 11). An id may not become
   structural. The `target` of a row changes
   only with the destination table (section 5.2). The parity files are changed by one package at a time (plan §4).
7. **Product names on screen follow the identity standard** (ADR-108; `docs/ui/BRAND_IDENTITY.md` and
   `docs/ui/brand-audit.json`, owned by the identity lane). The brain icon identifies the product; a visible name is
   "NeuroSF", and only where the standard allows one (welcome and pairing, a message that must name the product);
   "NeuroSciFi" stays in accessible names that carry the brand, official text and every technical identifier. No
   package adds a visible name, or anything beside the emblem. This applies to every word this document specifies:
   the composer's placeholder and help lines, the menu's entries, the line under the entity, the chip's words, the
   voice panel (today "Talk to NeuroSciFi", `console/web/index.html:400`), Pocket's welcome and pairing text, and the
   error and offline pages. 2D's test fails on a visible full name outside the audit's allow-list.
8. **Names.** `console.js` must not contain the letters `mcs` anywhere (`tests/console/test_console_self_mcs.py:76`).
9. **The shared machine.** Tests and runs follow plan §0 (memory-capped scopes, at most three heavy runs, never the
   running containers or the real configuration folders).

---------------------------------------------------------------------------------------------------------------------

## 13. Open points that are the owner's

All of them are now in one list, `.omc/handoffs/presence/OWNER_DECISIONS.md`, in plain words, each with its options,
the recommended one, the default that applies until the owner answers, and the phase that needs the answer. None of
them adds scope silently. This document's old ids map to it as follows:

| Old id | What it asks | Now |
|---|---|---|
| OP-1 | A switch on the Privacy page that does exactly what `nsf quiet on` does, after asking you to confirm (row `cli.quiet`; today the console only shows the state, `console.js:433-435`) | O15, default: keep the command and show it on `#privacy` |
| OP-2 | A list of your paired phones on the Add a phone page, each with a Remove button (row `cli.pocket-pairings`) | O16, default: keep the commands and name them on `#phones` |
| OP-3 | Let the entity show it is thinking things over, just after NeuroSciFi really has reviewed its own research (section 9); this needs a small change behind the screens | O11, default: not shown |
| OP-4 | Pocket's evening review under Mind or in the Field session | O8, default: Mind |
| OD-1 … OD-5 | the plan's five questions | O1 (answered 2026-12-02: A2), O3, O8, O10 (answered 2026-12-02: Playwright's container, W1), O21 |

`nsf mcs` (row `cli.mcs`) is **not** an open point: MCS decided that the console and Pocket get no control path to it
(ADR-093, `ARCHITECTURAL_DECISIONS.md:8084`). Its row carries group Mind and no route.

---------------------------------------------------------------------------------------------------------------------

## 14. Who builds which part (from plan §4, with what this document adds)

| Part | Package | Files (plan §4) | Added or changed by this document |
|---|---|---|---|
| identity refinement (before Phase 3) | 2D-build | the two header lines of each `index.html` and the brand lines of `setup.html` and `gallery.html` the audit names; the header rules of `console.css` and Pocket's `style.css`; one marked emblem block in `presence/web/theme.css` (`--em-*`, `--emblem-size`, the link's target and focus ring) and the removal of unused `--wm-*` rules; `scripts/brand/**`, `docs/assets/brand/**`, `tests/test_brand_wordmark.py`, `tests/test_brand_assets.py`, `tests/test_brand_identity.py` (new); `docs/ui/BRAND_IDENTITY.md` and `brand-audit.json`; every file and pinning test the audit lists under a changed entry (among them `voice/engines.py:254`, `voice/commands.py:67`, `webcortex/intent.py:134`); the inventory rows whose words change; Pocket's cache name (`sw.js`, `tests/js/offline_check.mjs`) (plan §4) | the wordmark block and "Owner console" become the emblem link (to `#overview` / the top of Pocket's page); the instance details and link state stay until 3B and 3C (6.1); rule 7 of section 12; `shell.css` (3A) uses the emblem tokens and does not redefine them |
| destinations, shell, shell.css, size tokens | 3A | `presence/web/{destinations.mjs,shell.mjs,shell.css}`, `tests/js/shell_check.mjs`, `tests/e2e/nav.py`, `tests/e2e/conftest.py` (the browser switch), `tests/console/test_palette_rule.py` (the glob) | the tokens of RESPONSIVE_SPEC §2 and §6 live in `shell.css`, except the emblem's, which 2D-build put in `theme.css`; the node check joins the parity JSON (5.2); item addresses (3.1 rule 3); the `nsf:capture` listener (6.3); the `NSF_E2E_BROWSERS` switch (RESPONSIVE_SPEC §8), which reaches WebKit through W1's container (ADR-107) |
| console shell | 3B | console web files, console e2e, the console side of `test_presence.py`, `test_ui_matrix.py`, `test_a11y_tree.py`; `voice/web/{voice-client.mjs,voice-check.mjs}` for the capture events only | the Presence section is `home`; the skip link (3.1); `openCount`/`activeCount` move into the menu; chip rows 1, 4, 5, 8; `askHelp` moves to `#privacy` with the row's `O27` approvals (7.1) |
| Pocket shell and router | 3C | Pocket web files (`mobile.js` with the `#pair=` order of 3.1 rule 2; `research-ui.mjs` for the dictation capture event only), Pocket e2e | Pocket's `onRoute`; `#navresearch`/`#navvoice` become menu entries (3.5); chip rows 3, 6, 7; `researchhelp` moves to `#spark` with the row's `O27` approvals (7.1) |
| mixed e2e files | 3D | the Pocket side of `test_presence.py`, `test_ui_matrix.py`, `test_a11y_tree.py`; `test_voice_e2e.py`, `test_voice_check_e2e.py`, `test_t4_ux.py`; `scripts/ui/readme_screenshots.py` selectors | the re-specified clicks of 3.5 |
| stage and the guard | 4A | `presence/web/{stage.mjs,presence.mjs,…}`; for Phase 4 also `tests/e2e/test_presence.py`, the placement assertions of `test_ui_matrix.py`, and `test_console_artifacts_e2e.py:146` | `instances()`, `host()`, `moves()`, `resized()`; the `data-place` values; `mount()` and `expand()` follow the hosts; the corrected move of 4.3; each re-specification of 3.5 |
| honest vocabulary | 4B | `presence/web/{interpreter,planner,canonical}.mjs` | the artifacts `construction` option (section 9) |
| composer | 5A, 5D, 5F | `presence/web/{ask.mjs,ask-state.mjs,ask.css}`, `console/web/ask-console.mjs`, Pocket modules | `cancelled` as a tenth word; stateless mappings, no `next()`; `web-off`; the widened research poll (7.3); no privacy sentence in the composer, and the upload read (7.1); drafts in memory only |
| presenter | 5B | `console/web/{workspace.mjs,workspace.css,artifacts.mjs}`; `console/server.py` (`ASSETS` only: it also adds the `ask-console.mjs` entry for 5D) | the kind table of 8.2 with `knowledge` and `graph`; `leave()`; export named as command-line only (8.1). The report kind is wired to `reportBody` by 5D, which owns `console.js` |
| new pages | 5E | console files, and `presence/web/presence.mjs` in wave 3 (the entity's panel loses its theme and motion settings and gains the "what it is doing now" slot) | `#growth`, `#privacy`, `#appearance`, the Overview split of 3.2 |
| Pocket wiring | 5F | Pocket files of 3C, `research-ui.mjs`, `pocket-voice.mjs` | Pocket's `#appearance` page; Pocket's composer at §3.5's 52 / 56 px: until then it is today's research form, taller (measured 2026-12-03 before a send: 169.9 px on phones, 126.5 on tablets, 122.5 at 844×390), and it still grows after a send while its status line shows (246.9 px at 320–390, 225.2 at 430, 181.9 on tablets, 156.2 at 844×390, with the "no research worker" sentence) |

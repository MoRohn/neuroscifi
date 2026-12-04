# WebKit for browser tests, in a container

Playwright's WebKit cannot start directly on this workstation. It runs instead inside one container made from
Playwright's official image. The tests stay on the host and drive WebKit through a local connection.

## For the owner

**What was downloaded (once, on 2026-12-02).**

| | |
|---|---|
| Image | `mcr.microsoft.com/playwright/python:v1.64.1-noble` (Playwright's official image, Ubuntu 24.04, linux/arm64) |
| Digest | `sha256:330d401ae23c905896a0c26c66c36fc971b621519e7b11b435a8328d7bf6e031` |
| Download | about 1.0 GB compressed (4 layers) |
| Size on disk | 3.48 GB, in Docker's own storage (`/var/lib/docker`) |

No other download was made. The image holds the browsers but not the program that serves them. That program is
copied into the container each time it starts, from the Playwright already installed in this repository's `.venv`
(version 1.64.1, the same version as the image).

**How to remove it.** When you no longer want it: `docker image rm mcr.microsoft.com/playwright/python:v1.64.1-noble`.
That is your decision to make. The scripts never remove the image.

**What runs, and when.** Nothing runs until someone types `scripts/ui/webkit_runtime.sh start`. That starts one
container named `nsf-test-webkit`. It runs a WebKit browser server and nothing else. `scripts/ui/webkit_runtime.sh
stop` removes it, and so does a restart of the machine. `status` says whether it is running. `start` never
downloads anything: if the image is missing, it refuses and names the `pull` command.

**What it can reach.** It shares the host's network, so the browser can open the test pages that the tests serve on
`127.0.0.1`. Like any program on this machine, it could also reach the other services that listen on `127.0.0.1`
and the internet. It goes only where a test sends it. It listens on one port, `127.0.0.1:29317`, which can be
reached from this machine only and not from the network. It cannot see your files or the repository, because
nothing is mounted. It has no access to Docker. It is not privileged. It runs as an unprivileged user with every
capability dropped.

**Limits.** 6 GB of memory with no swap beyond that, 4 CPUs, and 4096 processes (threads count; 1024 until package 3C, see the limits below). `start` also refuses to run when
less than 12 GB of memory is free.

**Your other containers.** The scripts act only on a container that is named `nsf-test-webkit` and also carries the
label `nsf.test=webkit`. If another container has that name but not that label, `stop` refuses to touch it.

## For developers

### Commands

```
scripts/ui/webkit_runtime.sh pull      # the one explicit download; prints what it will fetch first
scripts/ui/webkit_runtime.sh start     # applies the limits, waits until the server answers, prints the endpoint
scripts/ui/webkit_runtime.sh endpoint  # ws://127.0.0.1:29317/ (NSF_WEBKIT_PORT changes the port)
scripts/ui/webkit_runtime.sh status
scripts/ui/webkit_runtime.sh stop
.omc/bin/capped timeout 300 .venv/bin/python scripts/ui/webkit_probe.py --out <folder>
```

The default port, 29317, is below the kernel's range of ephemeral ports (32768 to 60999). A test server bound to
port 0 therefore never takes it.

### How it is built, and why

- **The server.** The image `mcr.microsoft.com/playwright/python` contains the browsers (`/ms-playwright`, with
  `webkit-2370`, the build that Playwright 1.64.1 expects). It does not contain the `playwright` Python package or
  Node. The docs page "Docker | Playwright Python" starts its server with
  `npx -y playwright@1.64.1 run-server`. That command needs a second image (`mcr.microsoft.com/playwright`) and an
  npm download at every start, and neither was approved. `start` therefore copies the host's own driver into the
  container's filesystem (`docker cp`, which is a copy, not a mount). The driver is `site-packages/playwright/driver`:
  a linux-arm64 Node binary plus `playwright-core`, 132 MB. The container then runs
  `node cli.js run-server --host 127.0.0.1 --port 29317`. `start` refuses if the host package's version is not
  the image's version. The docs page "BrowserType | Playwright Python" requires that client and server match on
  major.minor.
- **`--network host`, not the documented `--add-host=hostmachine:host-gateway`.** The application's test servers
  bind `127.0.0.1`, so the bridge gateway cannot reach them. The tests would also have to visit `hostmachine`
  instead of `127.0.0.1`, and `http://hostmachine` is not a secure context. Service workers, the microphone and the
  camera would then be refused, where on `127.0.0.1` they are allowed.
- **The alternative, which was not chosen.** The container could stay on the default bridge, with
  `-p 127.0.0.1:29317:29317`, and the tests could connect with `connect(endpoint, expose_network="<loopback>")`.
  Playwright then tunnels the browser's requests for loopback addresses back through the client. The browser would
  then reach the host's loopback only through the test process. The cost is a proxy on every request. It has not
  been tried on the application's pages, service workers or WebSockets.

### Proof (2026-12-02, `webkit_probe.py`)

- WebKit version `27.2`. User agent:
  `Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/27.2 Safari/605.1.15`.
- The viewports 390x844 and 1440x900 were set and reported exactly. `prefers-color-scheme` followed `color_scheme`
  in light and in dark.
- A service worker registered from `http://127.0.0.1:<ephemeral>` was **accepted**: `isSecureContext` was true and
  `navigator.serviceWorker.ready` resolved.
- Screenshots: `docs/presence-project/baseline/webkit-probe-390x844-dark.png` and `webkit-probe-1440x900-light.png`.

### Speed and memory (measured on this workstation)

| Measurement | Value |
|---|---|
| `start` until the server answers | 1.4 s, including the 132 MB driver copy |
| `connect()`, which launches WebKit | 0.56 s |
| Loading a small static page | 11 to 19 ms |
| Loading the owner console's landing page | 89 to 96 ms |
| Container memory, idle after a run | 94 to 103 MiB (`docker stats --no-stream nsf-test-webkit`) |
| Container memory, one console page open | 405 MiB, 107 processes |

### The first check against the application

The owner console was started exactly as `tests/e2e/test_console.py`'s `Console` fixture starts it. Its landing
page was then opened in this WebKit at 390x844 and at 1440x900.

- The page loaded. The title was "NeuroSciFi · Owner console". The entity `.nsf-presence` rendered: 52x46 at
  390 wide, 105x46 at 1440 wide.
- **Finding:** WebKit logged 20 to 21 console errors per load: "Refused to apply a stylesheet because its hash, its
  nonce, or 'unsafe-inline' does not appear in the style-src directive of the Content Security Policy." The console's
  policy is `style-src 'self'`. The errors point at lines of `console/web/index.html` that hold labels, forms and
  form controls, and those lines contain no inline styles. Chromium reports nothing on the same page, because the
  Chromium tests assert `page.problems == []`. The cause was found by package 3A; see "The style-src finding" below.

### The style-src finding (package 3A, 2026-12-02)

Every one of those console lines has one of two causes, and neither is the page's own style. Each refusal also fires
a `securitypolicyviolation` event that names what was refused; an init script recorded them.

1. **One per `<select>` element: WebKit's own styling inside the select.** The event is `style-src-attr` (a style
   attribute), blocked `inline`, on the `<select>` itself, which carries no style attribute. The console has 20
   (17 in `console/web/index.html`, 3 in the entity's settings panel built by `presence/web/presence.mjs:73-75`);
   Pocket has 5 (2 in `pocket/web/index.html`, the same 3). A reduced page holding only
   `<select><option>Alpha</option></select>` under `style-src 'self'` gives exactly one, and checkboxes, labels,
   forms, text inputs and buttons give none. `style-src-attr 'unsafe-inline'` silences it. The refusal changes
   nothing visible: every visible select of the console (19) and of Pocket (1, in four views) was captured with the policy enforced
   and with it bypassed (`bypass_csp`), and the captures are identical (0 differing pixels) with identical computed
   size, padding, background and appearance.
2. **One per screenshot: Playwright's own `<style>`.** `page.screenshot()` adds a `<style>` to the page (even with
   `caret="initial"`); WebKit applies the page's policy to it (`style-src-elem`, blocked `inline`, on the document),
   Chromium does not. Without a screenshot it does not occur. It is why the first check counted 21, not 20.

Neither is a defect of the product, and the product cannot remove either without weakening its policy
(`style-src-attr 'unsafe-inline'` would admit every inline style attribute) or replacing every native `<select>`.
The `new_page` fixture therefore records a WebKit style refusal from its event, not from the console line, and
counts every refusal except these two shapes (`harmless_in_webkit` in `tests/e2e/conftest.py`;
`tests/e2e/test_browser_switch.py` proves that a style attribute or a script-added `<style>` still fails a test in
both engines). Whether Safari on a real device logs the same is not known; this is Playwright WebKit.

### Limits of this WebKit (2026-12-03)

**Pocket did not freeze because of Pocket.** In this WebKit every Pocket page stopped answering scripts,
screenshots and reloads soon after it loaded. The service worker was suspected at first. It is not the cause. The
cause is one call: `(await navigator.serviceWorker.ready).pushManager.getSubscription()`. In this build that call
replaces the page's process underneath Playwright, and Playwright reports neither a navigation nor a crash. Pocket
makes the call on every load (`pocket/web/research-ui.mjs`, `browserSub`). A scratch page with a one-line worker
breaks the same way, and Pocket with its real worker answers at every step once that one call returns `null`. The
evidence is in `.omc/handoffs/presence/REPORT_WEBKIT_FREEZE_NETNOISE.md`, problem 1. Chromium answers `null` on the
same page. Whether Safari on a real device is affected is not known: this is Playwright's WebKit on Linux.

The limits, and what the suite does about each:

| Limit | What the suite does |
|---|---|
| `PushManager.getSubscription()` replaces the page's process | In WebKit only, `new_page` adds an init script that makes it resolve `null` (`NO_PUSH_SUBSCRIPTION` in `tests/e2e/conftest.py`). Every run that lists WebKit says so in its last lines. The canary `tests/e2e/test_webkit_limits.py` runs the call on a scratch page without the stub and expects a reload to time out. When a Playwright release fixes the build, the canary fails and says to remove the stub and itself. Because of the stub, no WebKit test can see a real push subscription. |
| `page.route` does not see the requests of a page that a service worker controls | A test that routes a Pocket request opens its page with `new_page(service_workers="block")`, as Playwright's routing documentation advises (`test_forget_session_reports_partial_failure`; since 2026-12-03 also `test_pocket_outbox_e2e.py::test_a_lost_reply_is_asked_again_and_queues_one_task` and `test_t4_ux.py::test_pocket_insufficient_basis_says_why_t4_04`, which then pass in WebKit). Pocket's worker serves only the shell, so none of these tests depends on it. Since package 3C such a test asks `new_page(routed=True)`, which blocks the worker in WebKit only (`tests/e2e/conftest.py`), so Chromium runs them with the worker on. |
| The first microphone grant fires `devicechange` | Before the grant, WebKit lists one unlabelled microphone. The grant reveals four mock microphones ("Mock audio device 1" to "4") and fires `devicechange`; the first camera grant does the same for two mock cameras. In a probe of 2026-12-03 (one `page.evaluate` per run, microphone and camera, 10 of 10 runs) the event arrived before `getUserMedia` resolved, not after it as written here before; a list read right after the grant already holds the four named microphones with their ids, and the track's device id (40 hexadecimal characters) is set from the start and the same after the event. Chromium's fake devices are listed from the start, so no event fires there. Until 2026-12-03 Pocket stopped a capture on any `devicechange` ("Input devices changed"), so the first "Measure sound" on a page read nothing. Since then (`pocket/web/mobile.js`, the `devicechange` handler) Pocket notes, right after a grant, each track's device id and group id (read before the list) and then the id and group id of every device of the same kind; on `devicechange` it stops with the same sentence when a track ended, a track has no device id or another id or group than noted, `getSettings` is missing, a listed device has no id, the track's device is no longer listed, a device of that kind was added, removed or moved to another group, or the list cannot be read or does not answer within one second. It goes on only when the devices of that kind are exactly the ones noted, each in the same group. That is how this WebKit's announcement is told from a real addition: the devices it announces are already in the list noted after the grant, with the same ids and group ids, so the set is the same; a device added later is not in it. Group ids were measured once in each engine (2026-12-03, two pages per kind): for an unchanged device they stayed the same over three list reads 1.5 s apart, and the track's group id equalled its list entry's, in Chromium and in this WebKit. Speech input still stops on any change, because speech recognition does not say which input it uses. A change while the permission request is still open no longer cancels it, because this WebKit fires the event exactly then; the devices are noted after the grant. While any change is being checked (several checks may overlap), no reading becomes a draft or is shared. `tests/js/devicechange_check.mjs` covers each case. Nothing in the suite works around the event. This WebKit has a microphone: `getUserMedia({audio: true})` returns a track ("Mock audio device 1"). Whether Safari on a phone fires the event on the first grant has not been tested. |
| A `<video>` that is not in the document does not start playing a camera stream within 8 s | `play()` on a detached `<video>` holding a mock camera stream neither resolves nor rejects within 8 s; the same video attached to the document plays (320 wide), probe of 2026-12-03. Until package 3C Pocket's light measurement used a detached video (`pocket/web/mobile.js`, `acquire`, "Camera active · measuring light"), so it did not finish in this WebKit and `test_prototype_journey` failed there. Since 3C (2026-12-03) the video is attached to the document, invisible (muted, `playsInline`, no size, out of the accessibility tree), and removed when the capture ends; nothing in the suite works around it, and `test_prototype_journey` passes in WebKit. Whether Safari on a device behaves the same has not been tested. |
| About twelve open pages, then one more (the container's task limit) | Until package 3C the container ran with `--pids-limit 1024`. Each open WebKit page (context) costs about 40 tasks (processes and threads); with about twelve Pocket pages open the container held 1022 of its 1024 tasks (505 with one page; measured with `docker stats` on 2026-12-03), and the next `new_page` failed with "Target page, context or browser has been closed". It looked like a limit of service workers because blocking them, or opening pages more slowly, lowered the count of tasks; it was not one. `scripts/ui/webkit_runtime.sh` now starts the container with `--pids-limit 4096`, and no test blocks a service worker for this reason: `test_pocket_shell_e2e.py::test_every_old_address_opens_the_page_that_holds_it` opens its pages with workers on. Only the routing limit above still blocks them. |

`test_pocket.py` in WebKit, each test alone with a time limit:

| Test | Without the stub | With the stub |
|---|---|---|
| `test_prototype_journey` | hung (killed at 60 s) | failed: the first sound measurement was stopped by `devicechange`. Since the handler change of 2026-12-03 the sound step passes; the test then failed at the light step: the detached `<video>` did not start playing within 8 s (see the table above). Passes since package 3C attached the video to the document |
| `test_field_session_and_vault` | page never answered | failed for the same `devicechange` reason; passes since 2026-12-03 |
| `test_evening_review` | hung | the same: passes since 2026-12-03 |
| `test_predict_with_linked_devices_requires_pairing` | page never answered | passes |
| `test_forget_session_reports_partial_failure` | page never answered | passes, with service workers blocked (it failed until then: the route was not seen) |
| `test_offline_cold_open` | hung | passes |
| `test_manifest_is_linked_and_shortcut_targets_exist` | page never answered | passes |
| `test_layouts` | page never answered | passes |
| `test_accessibility_axe` (tablet, phone) | hung | both pass |
| `test_keyboard_reaches_every_enabled_button` (unpaired, paired) | hung; page never answered | both pass |
| `test_handoff_between_devices` | page never answered | passes |

Without the stub, 0 of 13 passed. With it, 10 of 13 passed, each alone and in two full runs on a freshly started container. After Pocket's `devicechange`
handling changed (2026-12-03), one full run on a freshly started container: 12 of 13 pass; `test_prototype_journey`
fails at the light step for the detached-video reason above. It is not marked `chromium_only`, because the reason
is not a missing device. After package 3C (one page at a time through the menu; the light video attached to the
document), one full run on the same kind of container, 2026-12-03: 13 of 13 pass. In the same container, after the 3C fix
round (task limit 4096, service workers on except for routed pages; the container's peak was 1122 tasks, above the
former 1024): `test_pocket_shell_e2e.py` 59 of 59, `test_pocket_uat.py` 42 of 42, `test_pocket_research_e2e.py` 11 of 11 with 1 left out, `test_pocket_push_e2e.py`
2 of 2 with 5 left out, outbox 6 of 6, handoff 6 of 6, caution 2 of 2, autonomy 1 of 1, signing 2 of 2, `test_phone_setup_e2e.py`
3 of 3. The six left out are `chromium_only`: they need notification permission, which this WebKit does not give
(`Notification.permission` stays "default" after `grant_permissions(["notifications"])`, and the switch that asks stays
off). Five UAT tests and `test_a_tampered_reply_and_another_key_are_refused` route Pocket's requests and open
their pages with `new_page(routed=True)`, which blocks the service worker in WebKit only, as the routing limit above requires. In the same container, `test_pocket_outbox_e2e.py` passes 6 of 6 and
`test_t4_ux.py::test_pocket_insufficient_basis_says_why_t4_04` passes.

### How the e2e tests use it (built by package 3A in `tests/e2e/conftest.py`; commands in `docs/operations/TESTING.md`)

- `NSF_E2E_BROWSERS=chromium,webkit` selects the browsers. The default stays `chromium`.
- `NSF_WEBKIT_WS` holds the WebKit endpoint; when it is unset the endpoint is what
  `scripts/ui/webkit_runtime.sh endpoint` prints (`ws://127.0.0.1:29317/`). If WebKit is selected and nothing answers
  there, the run stops before any test, with what was asked, what was tried and the start command (ADR-107: never
  skipped, never a fallback to Chromium or a local launch).
- The `browser` fixture is parametrised per browser. WebKit uses `pw.webkit.connect(endpoint)` instead of
  `launch_chromium`. The Chromium-only flags (`FAKE_MEDIA`) are not passed to WebKit. A test that needs what only
  Chromium can fake or expose (a fake microphone, a CDP session) carries `chromium_only("reason")`; its WebKit run is
  left out and named, with the reason, at the end of the run.
- `new_context` options carry over unchanged: viewport, `color_scheme`, `is_mobile`, `has_touch`, `user_agent` and
  `ignore_https_errors`. Two exceptions:
  - **Permissions.** A WebKit context accepted `permissions=["microphone", "camera"]`, `notifications` and
    `geolocation`, and also `is_mobile=True, has_touch=True` (tried 2026-12-02). Accepting a grant is not the same as
    having a device: no microphone or camera exists in the container, and `FAKE_MEDIA` has no WebKit equivalent.
  - **Trust.** Pocket's HTTPS uses a private CA. As with Chromium, `ignore_https_errors` covers page loads. Whether
    WebKit then registers a service worker from that certificate has not been tested. `test_phone_setup_e2e.py`
    documents that Chromium refuses.
- Every run on the host stays inside `.omc/bin/capped`. Only one WebKit container runs at a time, so tests that use
  WebKit must not run in parallel workers beyond what one server can hold.

### What this is not: differences from a real iPhone or iPad

This is Playwright's own WebKit build (the WPE port) running on Linux. It is not Safari, and it is not iOS. A
report must say "tested in Playwright WebKit", never "tested on Safari" or "tested on iPhone". Known differences:

- It is not Apple's Safari. It has a different network stack, font rendering, fonts and graphics back end. The user
  agent claims macOS Safari, but the engine is not Apple's build. Feature flags and the version can differ from any
  shipping Safari.
- There is no on-screen iOS keyboard. The viewport does not resize when the keyboard opens, focus does not scroll as
  it does on iOS, and `visualViewport` does not behave as it does on a phone.
- There are no real safe areas. `env(safe-area-inset-*)` is 0. There is no notch, no Dynamic Island and no home
  indicator. `viewport-fit=cover` has no effect.
- `is_mobile` and `has_touch` emulate a viewport and touch events. They do not reproduce iOS scrolling (rubber-band
  scrolling, momentum), the 300 ms tap behaviour, text auto-sizing or the iOS zoom rules on input focus.
- There is no Apple push. Web Push through Apple's service and notification permission prompts as on iOS are not
  available. Push tests prove the page's logic only.
- Media codecs differ: GStreamer on Linux, not Apple's AVFoundation. Audio and video formats, autoplay rules and
  `getUserMedia` devices differ. There is no real microphone or camera in the container.
- There is no home-screen install. Standalone display mode, the installed web app's separate storage and iOS's
  limits on a web app's storage and background time are not reproduced.
- Storage and privacy differ. Safari's tracking prevention and storage-eviction rules, such as the 7-day limit on
  script-writable storage, are not reproduced as Safari applies them. Nothing like iOS Low Power Mode exists.
- Speech differs. `SpeechRecognition` and `speechSynthesis` voices are not Apple's.
- Hardware differs. Performance, memory pressure and the GPU are an arm64 workstation's, not a phone's.

### Sources consulted

- "Docker | Playwright Python" (playwright.dev/python/docs/docker): image naming `mcr.microsoft.com/playwright/python:v1.64.1-noble`,
  version pinning, the remote-server section (`npx -y playwright@1.64.1 run-server --port 3000 --host 0.0.0.0` in
  `mcr.microsoft.com/playwright:v1.64.1-noble`, `--add-host=hostmachine:host-gateway`), and `--init`. It mentions no
  architecture. The arm64 manifest was confirmed with `docker manifest inspect`.
- "Docker | Playwright" (playwright.dev/docs/docker): the same remote-connection section.
- "BrowserType | Playwright Python" (playwright.dev/python/docs/api/class-browsertype): `connect(endpoint, expose_network,
  headers, slow_mo, timeout)` and the rule that client and server must match on major.minor.

# Architectural decisions

Format: context → decision → consequences. Reversibility: **R** means cheap to reverse; **H** means hard.

**ADR-001 Keep the prototype stack (Python 3.12/NumPy, vanilla JS PWA). R**
The prototype is a working, security-conscious Python kit with a strict-CSP, no-build PWA, and the brief's measurements come from that code. Rewriting it in another stack would discard verified numerics and the reviewed privacy surface. Decision: keep the stack and restructure it into an installable package (`neuroscifi`) with an `nsf` CLI. Consequence: `scripts/reproduce.py` is the tripwire for numerical drift.

**ADR-002 Modular monolith, not services. R**
The brief calls for one writer per mutable graph revision and a single individual per device. Separate services would add network boundaries without isolating anything useful. Decision: one package; the two HTTP servers are thin adapters over the same modules.

**ADR-003 One SQLite file per individual, WAL, forward-only migrations in `PRAGMA user_version`. H (data format)**
The prototype already used SQLite. The brief needs restartable state, exact records and consistent online backups (`sqlite3.backup`). Decision: a single file is the individual, and `store.create` refuses to overwrite an existing one. Consequence: per-table ownership by module (API_CONTRACTS §0) replaces process isolation.

**ADR-004 Lint with ruff `E9,F` only. R**
The prototype uses a dense style. Reformatting it would bury real changes and risk numeric edits. Decision: lint for real errors only. Consequence: style stays heterogeneous between prototype and new code.

**ADR-005 Keep the Pocket database separate from the individual. H (privacy boundary)**
The brief says Pocket receipts expire after 24 hours, are isolated per pairing, are excluded from backups, and "do not silently update" the binary calibration circuits (p.24, README). Merging them into the individual would put them in checkpoints and lineage. Decision: two databases. Consequence: there is no automatic consolidation of field episodes into the individual. The brief lists that as the "next consolidation experiment" (p.30), not a release feature.

**ADR-006 Beliefs are computed on read from active evidence, not cached. R**
Deletion must invalidate dependent beliefs immediately (p.14). At this scale exact factorised inference is microseconds per event. Decision: no belief cache; `belief_revisions` is an audit trail, not a source of truth. Consequence: forgetting needs no cache invalidation, and a restart reproduces beliefs exactly.

**ADR-007 Generalise the 8-state learner to per-camera-root and per-partner bits, with exact factorised inference. R**
The brief requires partner-specific conventions (p.14, p.19) and per-instrument calibration roots (p.12). Decision: hidden bits are w, s_r per camera root and t_p per partner. Inference factorises given w. Consequence: with one camera root and one partner the results equal `legacy_live` to 1e-12, and a parity test enforces this. Prototype behaviour that differs: two camera roots now get independent alignment bits, where the prototype shared one.

**ADR-008 Change detection is a penalised single-factor changepoint test. R**
"Discovering the onset during ordinary use remains a product requirement" (p.13). Decision: a bounded hypothesis set (mechanism, each camera, each partner) with a log(#τ) penalty and a log(19) threshold, plus an explicit "ambiguous" outcome when the runner-up is within 1 nat. That outcome is the brief's reserved unknown alternative. Consequence: simultaneous multi-factor changes are reported as ambiguous or attributed to the mechanism, and the executive then asks for a reference.

**ADR-009 No embedding or associative retrieval in this release. R**
There is no trained encoder (the brief lists "production neural encoders" as pending, p.19), and a fake embedding would be a placeholder. Decision: retrieval by exact key, time, epoch, context and graph version only. MEM-06b is deferred.

**ADR-010 NSG1 stays as the snapshot format; no branch or delay fields. H (format)**
Changing the format would invalidate the verified packing results. Decision: keep NSG1, with branch type and delay deferred to a future NSG2 (GRA-01b).

**ADR-011 Encryption at rest is delegated to the volume (LUKS or fscrypt). R**
The brief: "Use an encrypted volume and exclude the DB from backups", and the prototype "stores SQLite in cleartext within that volume". Application-level encryption would add a key-management design the brief does not specify. Decision: files are 0600 in a 0700 state directory, and the runbook makes the encrypted volume a deployment precondition. Consequence: a host without an encrypted volume is out of policy. `nsf doctor` reports the filesystem type but cannot prove encryption.

**ADR-012 Learning, recall over stored data, and checkpointing are explicit jobs. R**
The brief: "Decouple ingestion from training so incoming events do not contend with replies", and "Keep this optional slow path off the interactive loop" (p.25, p.16). Decision: `observe`/`decide` touch only the journal and inference. Graph learning and archiving run from CLI or console POSTs that the owner triggers. Consequence: there is no background scheduler in v1. Scheduling is a systemd timer, if wanted (runbook).

**ADR-013 A console for owner inspection, loopback only. R**
"The person can inspect which experience led to the change and which uncertainty remains" (p.19), and "Publish … memory inventory" (p.19). Decision: a small loopback web console reusing Pocket's design tokens. It is never exposed on the LAN. Consequence: remote inspection of the individual is not supported, which keeps the remote attack surface at Pocket's 4-field contract.

**ADR-014 Simulated acceptance scenarios stand in for physical milestones, and are labelled as simulated. R**
The brief's milestones (p.19, p.34) assume a Spark, cameras and people. Decision: `nsf acceptance` runs each milestone against simulated evidence with `provenance='simulated'` and reports its thresholds. Consequence: nothing in this release claims physical validation.

**ADR-015 The service worker precache list grows to include the manifest and icon. R**
Home-screen shortcuts (p.20) need a web app manifest. Decision: precache 8 assets instead of the brief's "six named program assets". Recorded as a deviation from p.29. **0.6:** grows to 9 with `research-ui.mjs` (cache `neuroscifi-pocket-shell-8`) so research findings saved in the encrypted vault reopen offline (ADR-028); API traffic is still never cached.

**ADR-016 Founding graph and development counters. R**
INS-01 says each instance has a founding scaffold, but the brief does not specify its contents. Inventing weights would be a placeholder. Decision: the founding graph is owner-supplied (`nsf init --founding-graph FILE.nsg`). Without one, birth records `initial_graph: null`. `replay_updates` counts graph operations over stored datasets (learn, evaluate, promote, lesion, recall). `teacher_interventions` counts owner answers to questions.

**ADR-017 A confirmed change splits only the affected factor (changepoints). R**
"Assigns learning to the affected scope" (p.5). Decision: `resolve(..., confirm=True)` records a changepoint (migration 3). The changed camera or partner bit gets a new segment from `since_seq` onward; a mechanism change makes the mechanism piecewise, with exact enumeration capped at 6 segments. Every other factor keeps pooling. With no changepoints, results are identical to ADR-007. Consequence: when the owner confirms the wrong scope, the error is carried forward. The detector named the correct scope in 92–94% of simulated changes.

**ADR-018 Earlier-setup recognition is Bayesian against a fresh-setup alternative; continuing links evidence. R**
Decision:
- `match_epochs` scores earlier epochs and their segments against the exact marginal likelihood of a new setup.
- It asks only at posterior ≥ 0.75. That threshold was declared before measurement.
- "Continue there" writes `epoch_links` (migration 4), and inference pools the linked source segments.

Consequence: with camera and word readings alone, recognition is bounded at a posterior of 2/3 (see VERIFICATION_REPORT §5, D-1). That is an owner decision, not a tuning knob.

**ADR-019 Erasure reaches derived memory through salted digests. H (privacy)**
When a root has no remaining evidence, every derived mention of it is rewritten to `camera:#d` or `partner:#d`, where d = sha256(instance_id:root)[:16]. This covers revision summaries, questions, decisions, changepoints and links. Forgotten event ids in causes become `#forgotten`, and the digests are recorded in `forgotten_roots` (migration 2) so a restore can re-apply them. After every destructive operation the WAL is truncated. Consequence: the semantic history keeps its shape but loses names. Tombstones keep event ids, which they need in order to block resurrection.

**ADR-020 The GPU is an optional extra. R**
The CUDA probe needs CuPy, which is large and specific to the CUDA driver. Decision: `pip install 'neuroscifi[gpu]'` installs `cupy-cuda13x[ctk]==14.2.0`, verified on GB10 with numpy 2.3.5. The core package and CI stay CPU-only.

## Web Cortex (0.6)

**ADR-021 Web access is an owner-enabled capability of one individual, off by default. R**
Until 0.6 nothing contacted a network service. The Web Cortex directive asks for internet perception; the project's
privacy posture asks that no network path exist unless the owner wants it. Decision: `meta.webcortex.enabled`
defaults to false and every network entry point calls `state.require_enabled`. Autonomous research, Pocket
research and JavaScript rendering are three further switches, also off. Respecting robots.txt and the private-address
block are constants, not settings. Consequence: a fresh individual behaves exactly as 0.5.
Since ADR-082 (2026-11-29): these defaults still hold for an individual made with `nsf init`; `nsf setup` turns
autonomous research on as the owner's recorded enable, unless `--no-autonomy`.

**ADR-022 No model in the loop: extractive synthesis and lexical ranking. R** (extended by ADR-036, ADR-109)
There is no language model, embedding encoder or reranker on the host or in the package (ADR-009 still holds).
Inventing one would be a placeholder. Decision: query planning, claim extraction, contradiction detection and
synthesis are deterministic and rule-based; ranking is BM25 plus recency and source independence. Every answer
sentence is a quoted source sentence or a template over measured quantities, with citations. Consequence: answers
are less fluent and contradiction detection is limited to numeric, version, date and polarity conflicts — measured
and reported in TEST_RESULTS. The GPU is not used for retrieval. A model can later implement the same contracts.

**ADR-023 Raw web content lives in a separate public cache; queries never do. H (privacy boundary)**
The directive asks to separate public research caches from private memory. Decision: downloaded bodies, robots
files and HTTP validators go to `<db stem>.webcache.sqlite` (0600), keyed by URL and content hash only. Task
objectives, queries, claims and knowledge live in the individual and are governed by forget, checkpoints and
erasure. The cache is excluded from checkpoints and pruned by size and age: `Services.prune_cache` applies
`cache_max_bytes` and `cache_max_age_days` through `PublicCache.maybe_prune` (at most hourly) after every run and tick,
and `nsf web cache prune` runs it at once. The cache also holds Retry-After backoffs (so every fetcher on it honours
them); forgetting a URL or domain deletes bodies no other row references. Consequence: restoring a checkpoint
restores knowledge and provenance but not page bodies; re-verification refetches.

**ADR-024 Our own SSRF-safe fetcher; Scrapling as the parser only. R**
Scrapling 0.5.1's fetchers impersonate browser TLS fingerprints by default and ship Cloudflare/Turnstile solving and
fingerprint spoofing; its redirect check is a post-hoc IP test without DNS pinning, and its spiders ignore robots.txt
by default. Decision: `net.SafeFetcher` (stdlib `http.client`) resolves, validates and pins every address, re-validates
every redirect, honours robots.txt (evaluated by its own RFC 9309 matcher, `net.RobotsRules`, because the stdlib parser
ignores `*` and `$`) and Retry-After, throttles per host (the largest of the default interval, a per-host interval such as
arXiv 3 s and Crawl-delay), and limits size, time and type; browser sub-requests use their own `subresource` purpose.
Bodies are parsed with
`scrapling.Selector(huge_tree=False)` and converted with `markdownify`. `scrapling[fetchers]` is not installed.
Consequence: no anti-bot circumvention exists in the code base; sites that require it are reported as unavailable.

**ADR-025 open-webSearch through its loopback REST daemon, with our own fallback. R**
open-webSearch 2.2.0 provides key-free multi-engine search. Its MCP HTTP mode binds 0.0.0.0 without auth, its
browser fetch path does not pin DNS, and it has no cross-engine fallback or rate limiting (a live run on 2026-11-20:
duckduckgo answered, brave 429, startpage 0 results, bing redirect failure). Decision: run `open-websearch serve
--host 127.0.0.1` pinned by `deploy/open-websearch/package-lock.json`; call only `/search`, `/health`, `/status`;
track health per engine with a circuit breaker; fall back across engines and to structured APIs (Wikipedia, arXiv,
OpenAlex, Crossref, PubMed, PyPI, npm, OSV, GitHub). The owner's RSS/Atom feeds (`nsf web feeds`) join as a `FeedProvider`.
Consequence: search keeps working, degraded, when engines fail.

**ADR-026 Web knowledge enters semantic memory as candidates through the executive's question path. R** (verification thresholds superseded by ADR-035)
Web content must never become verified knowledge automatically. Decision: claims → clusters → `web_knowledge` rows
with status `provisional` only when ≥2 independent sources agree, nothing contradicts, and confidence ≥ 0.72
(`auto_provisional_min_confidence`, configurable). The floor is derived, not chosen: with prior Beta(1, 1) and
secondary-source weight 0.8, two dated secondary sources give 2.6/3.6 = 0.722 and pass, one dated plus one undated
give 2.4/3.4 = 0.706 and two undated 0.688 and do not; the same constant is the fact-verification `supported`
threshold, so a verdict and a promotion agree. At 0.75 no two-source claim could pass (two primary
records give 0.737). Claims from adversarial (injection-flagged) sources are held and never count; everything else, and every promotion to `accepted`, goes through a `pending` question
(scope `web:knowledge:<id>`) answered with `nsf resolve ID TEXT --confirm|--reject`. Versions are never overwritten:
a new value supersedes the old row, which keeps its validity interval. Consequence: raw evidence, extracted claims
and accepted knowledge stay distinguishable, and an owner can audit every step.

**ADR-027 A worker drains explicitly queued tasks; a timer drives monitors and refresh. R** (extends ADR-012)
Pocket- and console-initiated research must run on the Spark without blocking a request. Decision: tasks are rows
in `web_tasks`; `nsf web work` (systemd `neuroscifi-webcortex.service`) claims queued tasks one at a time;
`nsf web tick` (timer) starts due monitors and, only when `autonomous` is on, refreshes and curiosity research
within a daily cap that is also clamped into each autonomous task's budget at submit. A monitor reports a change only
when it is meaningful (a changed value of a known key, or a new corroborated or primary key not seen in any earlier run),
not when the search results merely differ. The console runs an embedded worker (leases prevent double execution;
`--no-web-worker` leaves tasks to the service). Nothing crawls without a task, a budget and an origin. Consequence:
every background action is a visible, cancellable task with an episode log.

**ADR-028 Pocket can request research, scoped to its pairing family. R** (amends ADR-013's remote surface note)
Decision: when `pocket_research` is on and the bridge is started with `--instance-db`, paired devices may
submit (≤ 300-character objective; the `research_submit` body may be up to 1024 bytes so 300 non-Latin characters fit, every other route stays at 512), list, read and cancel tasks of their own family, and read the report. Submissions are limited to 10 per hour per pairing family, persisted across restarts; a family holds at most 6 devices, and `nsf pocket erase-pairing LABEL --family` (or "Forget all linked devices" on a device) revokes a whole family (UAT S-02). They
cannot accept knowledge, change configuration, forget memory or see other families' tasks. A device may submit 10
tasks per hour, with a privacy-screened objective and no budget field. Consequence: the LAN surface grows by four
actions under the existing bearer, origin, size and TLS controls (tests: `tests/test_pocket_research.py`).

**ADR-029 Migration 6 adds the web tables to the individual; forget and erasure cover them. H (format)**
Decision: twelve `web_*` tables (ARCHITECTURE §6), owned by `webcortex/state.py`. `nsf forget research|knowledge|source`
cascades to derived claims, links, knowledge versions and pending questions, marks checkpoints stale, and records a
`deletion_log` row. Forgetting a task deletes its row, events, sources and claims; the deletion log keeps only the task id, and a byte-level test checks that the objective text leaves the file and its WAL. Owner questions about forgotten knowledge keep their row with the text replaced by `#forgotten`.

**ADR-030 JavaScript rendering is an escalation, sandboxed and routed through SafeFetcher. R** (default and budget amended by ADR-041)
Decision: when extraction finds a JavaScript shell and the task has a browser-session budget, `browser.BrowserRenderer`
loads the page in a fresh Chromium context whose every request is intercepted and fulfilled by `SafeFetcher` (or
refused; fetched with `purpose="subresource"`, which admits scripts and stylesheets, is never cached or extracted and
uses a short same-host interval). No cookies persist, downloads and permissions are denied, service workers and
WebSockets are blocked. Off by default (`browser_rendering`). Consequence: SSRF and robots controls apply to every
sub-resource.

**ADR-031 One executing node; devices are access points. R**
The directive describes distributed research across enrolled devices with compute-aware routing. The only device
relationship that exists is Pocket pairing families, and the only machine that holds the individual is the Spark.
Federating workers would need device enrolment, remote attestation and result signing, none of which exist.
Decision: the process that runs `nsf web work` (or `ask`/`tick`) executes; Pocket families and the console submit,
watch, cancel and read; each task records `executed_on` (host digest, CPUs, load). Linked devices share tasks through
the family scope (ADR-028). Consequence: no crawler stack on phones, no credentials or browser sessions on devices,
and no cross-device routing decisions to make. Deferred: worker federation (WEB-36).

**ADR-032 The search daemon sends an honest User-Agent unless the owner opts in. R** (amends ADR-025; superseded by ADR-034, honest-UA rule retained)
The security review found that open-webSearch 2.2.0's engine scrapers send forged Chrome User-Agent strings, which
contradicts "no anti-bot circumvention". Decision: `deploy/open-websearch/apply-honest-ua.mjs` (`npm run patch-ua`,
run by `install.sh`) replaces them with `config.USER_AGENT`; `Daemon.start` refuses an unpatched build unless the owner
sets `search_browser_user_agent` (default false). Consequence, measured live on 2026-11-20: with the honest
User-Agent all four key-free engines returned 0 results (duckduckgo 0, brave 429, startpage token failure, bing 0), so
general web discovery currently relies on the structured providers (Wikipedia, arXiv, OpenAlex, Crossref, PubMed,
PyPI, npm, OSV, GitHub) and on feeds. Whether to accept browser impersonation for search engines is an owner decision
(`.omc/autopilot/decisions-pending.md` item 4).

**ADR-033 A package's own registry record may settle a release statement. R** (narrows ADR-026)
UAT RT4-03: "Was numpy 2.5.5 released?" stayed "insufficient" because the only source was PyPI. For statements about a
package's own releases (which version is latest, whether a version was released) the registry record is the primary
authority, not a second-hand report. Decision: such a statement is "supported" (or contradicted) by the package's own
record when nothing contradicts it; the verdict says that a single registry record decided it. Every other statement
still needs two independent agreeing groups. Consequence: release checks answer from the authoritative record; a
compromised or wrong registry entry would be believed (mitigated by OSV advisories and the owner's review of knowledge).

**ADR-034 Self-hosted SearXNG is the primary general discovery provider, honest and robots-compliant. R** (supersedes ADR-032, amends ADR-025)

Context. ADR-032 kept the honest User-Agent for the open-webSearch scrapers; measured on 2026-11-20 all four
key-free engines then returned nothing, so general web discovery rested on structured APIs and feeds. The v0.7.0
directive makes a self-hosted SearXNG the primary general provider. Inspection of the pinned image
(`searxng/searxng@sha256:fc1d81d7…`, 2026.11.21-c6ee3e9fd) found that unmodified SearXNG impersonates a browser by
default: every engine request goes through curl_cffi with `impersonate="chrome"` (Chrome TLS fingerprint, Chrome
User-Agent and Client-Hint headers) unless the engine opts out, some engines ask for Firefox, and `gen_useragent()`
returns a random Firefox User-Agent. Several engines also solve CAPTCHAs or proof-of-work challenges (mojeek
ALTCHA, startpage Anubis) or replay anti-bot cookies with browser header order (qwant DataDome). Most search-result
pages are disallowed by their site's robots.txt (brave /search, bing /search, google news, yahoo, mojeek,
startpage, duckduckgo.com/news.js).

Decision.
1. Run the pinned image by digest under docker, published on 127.0.0.1 only (`nsf web searxng start`,
   `providers/searxng.Container`): read-only root, `--cap-drop ALL`, no-new-privileges, user 977, memory/CPU/pid
   limits, healthcheck, bounded json-file logs, `--restart unless-stopped`. The secret is generated once into
   `~/.config/neuroscifi/searxng/secret.env` (0600, outside git) and passed as SEARXNG_SECRET. JSON output on,
   limiter off (one loopback client; public_instance false; no valkey), no image proxy.
2. Honest requests, as ADR-032 required of open-webSearch: NeuroSciFi mounts a patched `searx/network/client.py`
   (two edits: impersonation off, SearXNG's own User-Agent as the client default; the pristine file is verified by
   sha256 before patching) and an honest `useragents.json`, plus an empty tmpfs over `network/__pycache__` (the
   image's unchecked hash-based .pyc would otherwise ignore the patch). `start` runs a header probe inside the
   container and stops it if any request still looks like a browser. Engines see
   `SearXNG/2026.11.21+c6ee3e9fd NeuroSciFi-WebCortex (self-hosted research agent; loopback-only instance)`.
3. Engines: only those whose requested URL robots.txt allows, or that call a documented public API, and whose
   module neither solves challenges nor replays anti-bot state. Enabled: general duckduckgo (html.duckduckgo.com
   allows /html/), mwmbl; news bing news (/news/infinitescrollajax allowed), hackernews (Algolia API);
   it stackoverflow, askubuntu, superuser, docker hub, hackernews; science openairepublications, europepmc.
   The structured APIs NeuroSciFi calls directly (arXiv, OpenAlex, Crossref, PubMed, PyPI, npm, OSV, GitHub,
   Wikipedia) are not enabled in SearXNG; they stay primary.
4. Routing (`intent.searxng_route`): one category per query, never all engines — news → news (+time_range for a
   recency window), software cue → general,it, academic → science (supplement), else general.
5. Registry: SearXNG is built only when `searxng_url` is set (`start` sets it) and is then first; open-webSearch
   gets `fallback_for="searxng"` and runs only when SearXNG's circuit is open or SearXNG failed or found nothing.
   Per-engine breakers from `unresponsive_engines` (captcha/403/429/timeout/error); an empty engine is neutral.
   "Healthy" requires a non-empty real result within 6 h, not an HTTP 200.
6. AGPL-3.0: the image is AGPL-3.0-or-later. NeuroSciFi does not link or import SearXNG code; it talks HTTP to a
   separate process. Because of decision 2 the deployed SearXNG is a *modified* version. AGPL §13 obliges offering
   the corresponding source to users who interact with the modified program over a network; the only user is the
   owner on loopback, and the complete modification (two-line patch, generated from the pinned upstream file,
   `providers/searxng.honest_client`) plus the upstream revision (c6ee3e9fd) are in this repository. If the
   instance were ever exposed to other users, a source offer must be added first.

Consequences. Measured 2026-11-21 (docs/quality/evidence/searxng_live.json): duckduckgo answered the honest
User-Agent with a CAPTCHA on 4 of 9 calls, so general web discovery rests largely on mwmbl (small open index, no
dates); wikinews returned nothing and was dropped;
news (bing news, hackernews), it and science categories return relevant results. A full general web index through
an honest, robots-compliant engine is not available key-free: release blocker for "SearXNG as primary general
provider" in its full sense; owner options are a keyed API engine (e.g. Brave Search API) or accepting the
limitation. Disabling the patch (browser impersonation) is not offered.
Supersedes ADR-032 (the honest-User-Agent rule now covers both search backends; the open-webSearch opt-in
`search_browser_user_agent` stays for that daemon only).

**ADR-034 (amended) A keyed engine, the Brave Search API, is the primary general discovery provider when its key is
configured. R** (draft amendment 1, 2026-11-21; amends ADR-034)

Context. ADR-034 measured that no honest, robots-compliant key-free engine gives a full general web index
(DuckDuckGo answered the honest User-Agent with a CAPTCHA on 4 of 9 calls; Mwmbl is small and undated) and named a
keyed API engine as the owner's option. The owner chose one: the Brave Search API, a documented API (ADR-034
decision 3 admits engines that call one), with web and news endpoints and a `page_age` date on results.

Decision.
1. Routing: with a key, Brave (`providers/brave.py`) is built first and answers `web` and `news` queries; SearXNG
   gets `fallback_for="brave"`, open-webSearch stays SearXNG's fallback (Brave's when SearXNG is not configured),
   and the registry runs fallbacks as a chain, one tier after the other (a fallback waits while any provider up
   its chain is live). Technical and academic queries keep
   SearXNG's it/science engines and the structured APIs. Without a key, or with the cap at 0, nothing changes.
2. The key is the owner's secret: `~/.config/neuroscifi/search/brave.key` (NSF_SEARCH_KEY_DIR), 0600 in a 0700
   directory, outside git, written only by `nsf web provider set-key brave --from-file PATH | --stdin` (never argv);
   a symlinked, foreign-owned or group/other-accessible file, or a directory others can write to, is refused. It is read per request and never logged,
   printed ("configured" only), stored in the instance, an event, an error or an evidence file; API error text is
   scrubbed of it; SafeFetcher drops its header on a cross-origin redirect.
3. Cost: `daily_provider_queries.brave` (default 30 per UTC day; 0 = off) is counted per key, across instances,
   processes and origins (autonomy included), before a request is sent, and refunded only when Brave cannot have
   billed it (refused before sending, or an error status; Brave bills only successful requests); a damaged ledger
   counts as a used-up day. X-RateLimit-* headers are honoured (a used-up window longer than one
   second blocks until its reset), a 429 sets the host backoff (Retry-After, else 60 s), and requests to the API
   host are at least one second apart. Rate limits and the cap are health-neutral and hand the query to SearXNG.
4. Policy unchanged: every query has passed the privacy screen and the task and daily budgets before the registry
   sends it; SafeFetcher `purpose="api"` with the honest User-Agent; nothing is cached on disk.
5. Terms (Search API Terms of Use, 1 Sep 2026): results are kept only transiently (120 s in memory, marked
   `metadata.transient`, dropped from a task's checkpoint when it ends) and are never used for benchmarks
   (`nsf web bench --live` sets the Brave cap to 0).
6. Marginalia Search is not added: its shared `public` key is offered for experimentation and often rate-limited;
   ongoing use needs a personal key requested by e-mail, and its results are undated.

Consequences. With a key, general and news discovery rest on a full, dated web index instead of DuckDuckGo and
Mwmbl; each such query costs one Brave request ($5 per 1,000 on the Search plan, which includes a $5 monthly credit;
the default cap of 30 a day stays inside it). The ADR-034 release blocker "general web discovery is thin" is
resolved for an owner who configures a key and stays for one who does not. Open: the report's unread-headline list
can quote a few Brave titles and URLs and is kept with the task (an owner question under §3(b)(i)). Live
validation waits for the owner's key (`tests/webcortex/test_live_providers.py`). Details:
docs/web-cortex/SEARCH_PROVIDER_STRATEGY.md §6.

**ADR-035 Claim verification depends on the kind of statement: categories, six states, syndication-aware
independence. R** (draft; supersedes ADR-026's verification rule; amends ADR-033, see ADR-033-amendment.md)

Context. ADR-026 used one bar for every checked statement: posterior mean >= 0.72 from >= 2 independent groups,
with every undated source weighted x 0.75. Two credible agreeing sources stayed "insufficient" when one was undated
(0.706), which is the usual case for encyclopedias and project pages. The v0.6.0 offline benchmark measured
supported recall at 0.4 (PRODUCTION_READINESS R-2). The rule also could not tell a current-state claim from a
historical one, counted a lightly edited syndicated copy as a second source, and had only four labels, so
"conflicting evidence", "no evidence about now" and "not checkable" all read as "insufficient" or "contested".

Decision.
1. Each checked statement gets one category (`temporal.claim_category`, deterministic cue rules, mapped onto the
   existing freshness classes): stable, historical, time_sensitive, scientific, numerical, comparative, registry,
   interpretive.
2. The verdict carries a state (`claims.VerificationState`): supported, disputed, insufficient, conflicting,
   temporally_unresolved, not_evaluated. `verdict["label"]` keeps the four legacy labels (conflicting -> contested,
   the two new non-decisions -> insufficient); stored reports are normalised on read (`claims.verdict_state`).
3. Per-category policy (`claims.CATEGORY_POLICY`): undated sources are not discounted for stable and historical
   statements (two credible undated sources give 2.6/3.6 = 0.722, exactly the two-source bar), keep x 0.75 for
   scientific/numerical/comparative, and do not count at all for time-sensitive statements, which are decided
   only by evidence dated inside the question's window and are otherwise temporally_unresolved. The 0.72 floor
   and the two-group requirement are unchanged. A direct authoritative record suffices alone, only when nothing
   contradicts: the subject's own official site for narrow stable/historical facts (never quantities), the
   package registry for publication and latest version (ADR-033).
4. Disputed requires more contradicting groups and >= 1.5 x the supporting weight; otherwise credible evidence on
   both sides is conflicting, and no consensus is chosen. Supported still requires that no group contradicts.
5. Syndicated copies are one source: canonical URL on another host, attribution lines, wire credits and
   near-identical documents (>= 40 words, 5-shingle Jaccard >= 0.6) join independence groups, in verdicts and in
   cluster scoring.
6. Interpretive statements, unsupported shapes and verdicts with no usable source are not_evaluated.

Kept from ADR-026: web knowledge enters memory only as candidates through the owner's question path; the
consolidation floor (`auto_provisional_min_confidence` 0.72 over cluster confidence with the 0.75 undated factor)
and versioning are unchanged.

Consequences. On the offline benchmark the original 16 cases go from 12/16 to 16/16 and supported recall from 0.4
to 1.0, with supported precision 1.0. 13 new cases (undated stable/historical facts, current undated claims,
official sources, corroboration, syndication, supersession, contradiction, missing evidence, registry aspects)
score 12/13. The miss is a routing gap: intent does not query the registry for "Is X V stable?". A stable fact can
now be supported by two undated sources yet not become provisional knowledge, because consolidation keeps the
ADR-026 bar (an owner decision). Category cues and official-site detection are lexical. A look-alike domain naming
the subject would be believed for a narrow fact when nothing contradicts it. Details and every number:
docs/knowledge/CLAIM_VERIFICATION.md.

**ADR-033 (amended) A package's own registry record settles publication and latest version, nothing more. R**
(draft amendment; ADR-035)

Context. ADR-033 let a package's registry record alone decide "was V released?" and "is V the latest?" (UAT
RT4-03). Nothing prevented the same record from being read as evidence that a version is stable, compatible,
secure or advisable, although a record of publication says nothing about these.

Decision. `synthesis.release_statement` distinguishes six aspects, and `_registry_verdict` applies:
- published, latest: unchanged. The record supports or contradicts the statement, `basis: registry_record`.
- stable: supported only when the record lists the version with an explicit yank flag of false and the version
  has no pre-release marker (PEP 440 a/b/rc/dev, SemVer "-pre"). Disputed by a marker, a yank or an unlisted
  version. Otherwise insufficient.
- compatible: never supported. Disputed when declared metadata (`requires_python`) excludes the target.
- secure: never supported. Disputed when an OSV advisory's affected range covers the version. No advisory found
  stays insufficient. "is vulnerable" is supported by such an advisory.
- recommended: not_evaluated (a judgement).
A registry statement gets a verdict in any mode, not only `technical`.

Consequences. R-6 still holds for publication and latest version (a wrong registry entry is believed for those),
but it no longer spreads to stability, security or recommendation. Tests:
tests/webcortex/test_claim_verification.py (section 4). Details: docs/knowledge/CLAIM_VERIFICATION.md §5.

# ADR-036 (draft) Local inference gateway; the model writes answers only from verified evidence. R

Status: draft for docs/architecture/ARCHITECTURAL_DECISIONS.md (Lane B, v0.7.0). Extends ADR-022 (which stays true
for retrieval, verification, ranking and the degraded path) and supersedes its sentence "There is no language model
... on the host or in the package" for answer writing only.

Context. v0.7.0 puts an LLM on the DGX Spark (Qwen3-30B-A3B-Instruct-2507-FP8, Apache-2.0, served by vLLM in
Docker). ADR-022 made every answer sentence a quote or a template so that nothing unverified is ever presented as
fact. A model can write a more direct answer, but it can also invent facts, numbers, sources and certainty, and it
reads web text that may carry instructions.

Decision.
1. `neuroscifi.inference` is a model-independent client for OpenAI-compatible endpoints (stdlib `http.client`, no
   new dependency): discovery, explicit health states (ready / degraded / unavailable / unauthorised /
   not_configured), chat with SSE streaming, structured output validated locally with one bounded repair, tool calls
   decided locally, timeouts, bounded retries with backoff, a context budget and a per-call token ledger
   (`<db stem>.inference.sqlite`, no text).
2. Local-first. The endpoint is per individual (`meta` key `inference`, off by default). It must resolve to loopback
   or private addresses; anything else needs the owner's `remote_allowed`, https, and passes the web privacy screen;
   messages marked private need `remote_private_memory` as well. The API key lives in a file outside git (0600).
3. The model writes the research answer after verification, from a bundle of verified claims only (id, state,
   confidence, quoted text, source ids, dates), wrapped as untrusted data. `webcortex.reasoning.guard` is the
   authority: per-sentence source and claim citations must exist and match; non-supported claims must be hedged in
   the sentence's own words; no "verified/confirmed" for non-supported claims; no number absent from the cited
   evidence; no instruction-like text. A bounded self-critique may only remove sentences. The model never changes a
   claim's state and its text never becomes knowledge (consolidation reads claims only).
4. `report.generated_by` is `model:<served name>` only when at least one sentence passed; otherwise `template`, with
   the label "Model-written summary unavailable — showing the extractive summary quoted from the sources" and the reason. The extractive answer is
   always kept unchanged.
5. Tool calls: the model suggests; NeuroSciFi checks the allow-list, the granted permission and the argument schema,
   and executes through existing functions (knowledge.query, orchestrator.get, orchestrator.submit with its web
   switch, privacy screen and budgets). No tool changes configuration, forgets, accepts knowledge or resolves
   questions.

Rejected alternatives. (a) Let the model write freely and show its citations: unverifiable sentences would look
verified. (b) Trust the model's own `hedged` flag or a self-check alone: the authority must be local code.
(c) An SDK (openai, httpx): a new dependency for ~400 lines of stdlib. (d) Ollama/llama.cpp: vLLM is the measured,
working server on GB10 with tool parsing and guided decoding. (e) Storing model answers as knowledge: would let
model text bypass ADR-026.

Consequences. Answers read better and say what is missing (knowledge gaps), at a cost of one or two model calls
(measured: COGNITIVE_INFERENCE.md §4). The guard is lexical: hedge detection can be fooled by a hedge word in an
otherwise assertive sentence, and number grounding does not check units or which claim a number belongs to. A model
outage, a key problem or a guard rejection only changes the label; research keeps working.

# ADR-038 (draft) Knowledge evolution: verified-only consolidation, hypotheses with calibrated predictions, and three separated kinds of learning. R

Status: draft for docs/architecture/ARCHITECTURAL_DECISIONS.md (Lane D, v0.7.0). Amends ADR-026 (its consolidation
thresholds only; its governance stands) and builds on ADR-029 (web memory lives in the individual's file) and
ADR-035 (claim verification). Details and every rule: docs/knowledge/KNOWLEDGE_EVOLUTION.md and
docs/knowledge/CONTINUAL_LEARNING.md.

Context. After ADR-035 the fact-verification verdict used per-category rules (an undated stable pair is supported,
a "current" claim needs evidence from the time window, syndicated copies count once), but consolidation into
knowledge still used ADR-026's single bar over cluster confidence. A statement could be "supported" yet never become
knowledge, and an old "latest" page could still contradict current knowledge. Statements that failed the bar were
dropped from view, so nothing tracked them as open questions. The system made "still holds" predictions but had no
forecast probability, calibration, error analysis or revision. There was no record of how understanding of a topic
had changed, no metric of learning other than stored volume, and no written boundary between updating memory,
tuning research behaviour and changing model weights.

Decision.
1. Consolidation eligibility is the ADR-035 verification state of each scored cluster (evolution.cluster_verdict:
   category policy, syndication-aware groups, timeframe, authoritative records). Only "supported" clusters become
   provisional candidates. The owner question path of ADR-026 is unchanged, and nothing is accepted without the
   owner. The owner's floors (auto_provisional_min_sources, auto_provisional_min_confidence) can only raise the bar.
   "insufficient", "temporally_unresolved" and "not_evaluated" clusters are held as research opportunities.
   "conflicting" and "disputed" clusters record a contradiction (against knowledge, or as a hypothesis) and choose
   no consensus.
2. Every record has one provenance kind: raw_evidence (web_sources), provisional_claim (web_claims, web_hypotheses),
   verified_conclusion and user_asserted (web_knowledge.provenance). An owner assertion is a new accepted version
   with state not_evaluated. Web evidence never supersedes it; a conflict is recorded and the owner is asked.
3. Each knowledge version stores its verification record and its publication, event, retrieval, verification and
   effective times. Versions are never destroyed, and only forgetting removes them.
4. Typed knowledge-graph edges live in the existing web_claim_links table, rebuilt with node kinds: claim -> source,
   evidence, contradiction and validity interval; entity -> entity; knowledge -> knowledge (supersedes);
   hypothesis -> prediction -> observation -> error -> revised hypothesis or version.
5. Each research opportunity is a hypothesis with a testable prediction: resolution criteria, a deadline (class TTL,
   at most 30 days) and a forecast probability (the ADR-035 posterior). Later verified evidence settles it
   (confirmed, or error with an error analysis, alternative explanations and a revised hypothesis). An expired
   deadline gives inconclusive. Calibration (Brier score, skill, ECE, 10 reliability bins) is persisted after every
   settlement.
6. Metacognitive metrics are computed from records only. Stored volume is not a metric. "What has changed in your
   understanding of X" is a structured, dated answer. A local model may rephrase it from the returned records,
   labelled; a remote endpoint never receives it.
7. Learning comes in three kinds, kept separate. Knowledge evolution (above). Procedural learning: advisory
   provider weights from verified yield, at most 0.1 per step, in [0.5, 1.5], logged as snapshots, and reversible.
   Model adaptation: not implemented. A guard refuses any weight change without owner authorisation, an isolated
   evaluation plan and a rollback plan, always refuses autonomous origins, and logs every decision.
8. Migration 8 is forward-only and atomic. It adds the knowledge columns, web_hypotheses and web_metrics, and
   rebuilds web_predictions and web_claim_links, copying every row and id. Forgetting cascades through the new
   records, and checkpoint restore replays the cascade.

Consequences. True stable and historical facts with undated sources now reach the owner as candidates. Stale
current-state claims no longer contradict knowledge; they become hypotheses. Consolidation recounts independent
groups, so a cluster built outside the scorer that counted a copied sentence twice is now one source; test fixtures
were reworded accordingly. web_knowledge.confidence remains the scorer's cluster posterior, and the ADR-035
posterior is in verification.confidence. Prediction quality is now measurable but noisy until enough forecasts
settle. Procedural weights are advisory: wiring them into provider selection is a later owner decision. Matching is
still lexical (keys, values), so a rephrased hypothesis can be missed. Reversal: drop the eligibility call to
restore ADR-026 thresholds. The new tables and columns can stay, because they are additive and readers ignore them.

# ADR-037 (draft): Voice Cortex — hybrid speech path behind a NeuroSciFi-authoritative bridge

Status: proposed (Lane V, v0.7.0), 2026-11-21. Evidence: docs/voice/PERSONAPLEX_INTEGRATION.md (audit),
docs/voice/VOICE_UAT_RESULTS.md (measured), test-results/voice_uat.json.

## Context

Spec area 6 asks for voice with NeuroSciFi authoritative for facts, tools, memory and permissions; modes A/B/C;
real mic/speaker/session/privacy controls; one capturing device at a time; transcripts that separate approximate
from authoritative text; long tasks that survive the voice session. The audit measured PersonaPlex on this host:
upstream not real-time (RTF 1.24–1.84), cannot speak external text through its server, unauthenticated server
binding all interfaces; Whisper large-v3-turbo (vLLM) and Kokoro-82M measured fast and exact on synthetic speech.

## Decision

1. **Default path = hybrid**: Whisper large-v3-turbo via vLLM transcription (127.0.0.1:18431) + Kokoro-82M behind
   a small authenticated wrapper (127.0.0.1:18432), both Docker containers built FROM the digest-pinned vLLM image,
   loopback-published, read-only, no capabilities, one generated 0600 API key. NCCL is protected by installing
   torch-dependent packages with `--no-deps` and asserting torch/NCCL versions in the build.
2. **Speech engine interface** (`voice/engines.py`): ASR, TTS and an optional full-duplex engine with explicit
   health states, timeouts, one retry, a fail-fast cool-down and metrics. PersonaPlex is an opt-in experimental
   engine behind it (loopback URL and voice allow-list enforced), **never routed a question**, not deployed.
3. **Cognitive Voice Bridge**: deterministic command grammar; questions go to `orchestrator.submit` exactly like
   typed ones (privacy screen, web switch, budgets, worker, inference gateway + guard, memory). Replies are composed
   from the task report only: concise speech, detailed text with citations, honest model/extractive/template
   labels. "Explain more simply" re-asks the local model from the same evidence bundle and re-applies the guard.
4. **Authorisation and confirmation**: console = owner; Pocket = its pairing family with Pocket's existing rights.
   Forget/delete, enabling autonomy, privacy-term disclosure, accepting conclusions and microphone hand-off require
   a same-session confirmation within 60 s (spoken "confirm" or the button).
5. **Transport**: plain HTTP on the existing servers (no WebSocket): 16 kHz PCM16 chunks ≤ 64 KiB on a dedicated
   authenticated route, long-poll events, per-sentence WAV. Every other route keeps its limits; console
   `Permissions-Policy` becomes `microphone=(self)`.
6. **Client-side VAD and barge-in** (energy + duration thresholds), playback stopped locally before telling the
   server; server cancels the rest of the turn and records `interrupted` with the sentence reached.
7. **Persistence**: forward-only schema v9 (`voice_sessions`, `voice_segments`, `voice_capture`, `voice_audio`);
   raw audio not stored unless the owner enables retention (TTL 1–168 h, swept); one capture lease per individual
   shared by console and Pocket.
8. **Presence contract**: `voice.state.snapshot()` and the `nsf:voice` browser event with real RMS levels.

## Alternatives rejected

- PersonaPlex as the default engine: not real-time upstream on GB10, no external-text channel, unauthenticated
  server; its words are not NeuroSciFi's evidence.
- WebSocket transport: would need a new server stack in both the console and Pocket; HTTP chunks measured fast
  enough (EOU → final transcript 0.16–0.45 s).
- Server-side VAD: needs continuous upload; client VAD uploads nothing outside confirmed utterances and lets mic
  off mean no transmission at all.
- An LLM intent classifier: a model must not decide whether a command (forget, autonomy) was given.

## Consequences

- Speech adds ≈ 5 GiB of GPU memory (ASR engine 4.2 GiB, TTS 0.9 GiB measured) beside Qwen3 (44 GiB).
- End-of-utterance costs the 700 ms VAD hang-over plus ASR (~0.2 s); research answers take tens of seconds and are
  acknowledged at once.
- Thresholds, echo cancellation and accents are unmeasured with real hardware (no microphone/speaker here).
- Shared files touched (small edits): console server/index/js, Pocket server/index/sw.js, instance schema, the top
  CLI module list, tests/js/offline_check.mjs (shell count).

# ADR-039 (draft) Controlled autonomy: two day-bounded budgets enforced at claim, research chosen from records, and explicit session ownership for research nodes. R

Status: draft for docs/architecture/ARCHITECTURAL_DECISIONS.md (Lane F, v0.7.0). Implements owner decision D4.
Builds on ADR-027 (the worker drains queued tasks), ADR-028 (Pocket family scope) and ADR-031 (one executing node).
Records the RD-11 scope. All rules are in docs/autonomy/RESEARCH_POLICY.md.

## Context

In 0.6, autonomous research was bounded only by a rolling 24-hour cap on tasks, requests and bytes, applied when a
task was submitted and again when it started. That cap had several gaps:

- No search, page, time or spend limit matched the owner's terms.
- User research had no budget of its own.
- There was no concurrency bound across worker processes.
- Forgetting a task removed its usage from the cap.
- Nothing scheduled research to settle Lane D's hypotheses and predictions.

Pocket could submit, list, read and cancel research. It could not continue a task, review its evidence or hand work
between devices. RD-11 asked for a multi-node scope decision before any implementation.

## Decision

1. **Two daily budgets, charged per UTC day of an explicit `now`.**
   - Autonomous research (origins `curiosity` and `refresh:`) gets 20 searches, 60 pages, 1800 s of active time,
     $1 of spend and 2 concurrent investigations.
   - User research (every other origin) gets 400 searches, 1200 pages, 14400 s and $5.
   - The owner can configure both, through the `webcortex.autonomy` meta key.
   - Spend is a price model: searches x price plus pages x price, with both prices 0.0 by default.
   - SearXNG requests and upstream engine requests are counted separately, as observations.
2. **Charging and recording happen at claim.**
   - `autonomy.admit` runs inside `orchestrator._claim`'s `BEGIN IMMEDIATE` transaction.
   - It refuses the task when any limit is spent; the task is cancelled and the reason recorded.
   - Otherwise it clamps `max_queries`, `max_pages` and `max_seconds` to what is left and records the allowance in
     the new `autonomy_ledger` table (migration 10).
   - An autonomous task waits while 2 are open, and `claim_next` skips it meanwhile.
   - `settle` records what the task actually used.
   - Ledger rows outlive forgetting and hold only numbers and the task id.
   - A submission against a spent budget is refused with `BudgetRefused`; Pocket answers 429 `daily_budget`.
3. **Opt-in with a record.**
   - The idle investigator needs the `autonomous` switch and a recorded owner enable (CLI, console or API).
   - The 0.6 timer behaviour stays keyed on the switch.
   - Since ADR-082 (2026-11-29), `nsf setup` makes that recorded enable (`by="owner:setup"`) unless
     `--no-autonomy`; a fresh individual still starts with it off.
4. **What to research comes from the records.**
   - Candidates come from `curiosity.rank` and from open hypotheses with open predictions.
   - Priority is info_gain x (1 + sum of weight x signal) / cost.
   - The signals are goal, contradiction, hypothesis, prediction uncertainty, source change, stale and gap. The
     weights are documented.
   - A candidate is refused when its expected gain is below `min_gain` (0.05 bits), when its subject is within the
     24-hour cooldown, or when it is known only from autonomous research and unrelated to an owner goal.
   - The ranking inputs are logged on each task.
5. **Notifications only for meaningful findings.** A pending question `web:autonomy:<task>` is raised for a newly
   verified statement, a resolved contradiction or a settled prediction, and for nothing else.
6. **Pocket.** Three routes are added:
   - `research_evidence`: ADR-035 state and basis per subject;
   - `research_continue`: continue the task, counted in the hourly limit;
   - `research_session`: session ownership.

   `research_get` gains `spent` and `continued_from`. Family scope, the 512-byte bodies, the rate limits and
   invisibility while off are unchanged.
7. **RD-11 minimal multi-node.**
   - A node is a paired Pocket device that the owner enrolled with the `node` capability (`nsf web node enrol`).
     It is stored as salted digests.
   - Nodes submit, continue, read and own sessions. They never execute, which keeps ADR-031.
   - A session (a chain of continued tasks) has at most one owner, enforced by the primary key, under a 15-minute
     lease.
   - Ownership moves only on expiry or through an explicit offer and accept: one conditional `UPDATE` within 5
     minutes.
   - Other devices cannot cancel or continue an owned session.

## Alternatives rejected

- Keeping the rolling 24-hour window: it does not match "per day", it refunds budget on forget, and it cannot
  bound concurrency.
- Charging at submit only: a queued task can wait for days, and several processes would race on the last
  allowance.
- Counting each SearXNG call as one search: it hides the upstream engine load. Counting engine requests as searches
  would make one query cost 7.
- Letting autonomy research every single-source claim it creates: the live run showed this would spend the budget
  on boilerplate sentences.
- Worker federation across devices: it needs enrolment, attestation and result signing, none of which exist.
  RD-11 stays deferred beyond the minimal scope above.

## Consequences

- Every background action is bounded per day and visible (`nsf web autonomy status`, `GET /api/web/autonomy`).
  User research can no longer be starved by autonomy.
- Searches and pages cannot pass a cap. Active time can pass it by at most the step in flight.
- Settling a hypothesis's prediction depends on Lane D's key matching. Live, a verified registry statement reached
  the owner as a knowledge candidate but did not settle the prediction, because the keys differed.
- Tests: `tests/webcortex/test_autonomy.py`, `tests/test_pocket_autonomy.py`, `tests/console/test_console_autonomy.py`,
  `tests/e2e/test_pocket_autonomy_e2e.py`. Live: `docs/quality/evidence/autonomy_live.json`.

# ADR-040 (draft) Pocket Web Push: an empty push per opted-in device, through the browser vendor's push service. R

Status: draft (lane "push", v0.7.0), owner decision: Web Push with a minimal payload. Amends ADR-028 (Pocket research,
family scope) and the "notifications only from the open page" behaviour (mobile/README.md). Keeps POC-07: the pairing
credential stays in tab memory only. Code: `src/neuroscifi/pocket/push.py`; tests: `tests/test_pocket_push.py`,
`tests/e2e/test_pocket_push_e2e.py`, `tests/js/offline_check.mjs`.

## Context

Pocket notified only while its page was open and visible: a hidden or closed Pocket checked nothing, and RD-22 recorded
"notifications while Pocket is closed" as not available. Delivering to a closed page needs a push service, and the
only one a browser accepts is its vendor's: FCM for Chrome and Android, Mozilla autopush for Firefox, Apple web push
for Safari and home-screen apps on iOS, WNS for Edge. That service is a third party. The service worker that receives
a push holds no pairing credential (POC-07), so it cannot ask the Spark what happened.

## Decision

1. **Opt-in per device.** Push exists only when the bridge is started with `--push-key PATH` (and `--instance-db`, with
   Pocket research on). The key is the Spark's VAPID key: an EC P-256 key generated once, on first start, as a new
   0600 file (refused later when it is a symlink, not owned, or not 0600; keep it outside git). A paired device turns
   push on with its own switch: the page asks for notification permission, subscribes with
   `PushManager.subscribe({userVisibleOnly: true, applicationServerKey})`, and sends only the endpoint URL to the Spark
   over the authenticated pairing channel (`push` route). The p256dh and auth keys are never sent or stored, because
   nothing is encrypted for the device. The table `push_subs` holds one endpoint per device. It references `devices`
   with `ON DELETE CASCADE`, so unsubscribing, unpairing, revoking a family and `erase-pairing` (with or without
   `--family`) delete it. One browser holds one subscription per origin: the device that registers it last receives
   its pushes. Every reply of the `push` route is signed by the Spark key like a research reply (ADR-042 §4), and
   Pocket refuses an unverified success. Before this was so, push never turned on, because the unsigned status reply
   was refused (security review B-0).
2. **No payload.** The Spark sends an empty POST (`Content-Length: 0`, no `Content-Encoding`), so nothing about a
   question leaves the host. The service worker shows the same text for every push ("NeuroSciFi Pocket: Your Spark
   finished a research task.", tag `pocket-push`) and tells open pages to refresh. Pocket loads the details from the
   Spark when it is opened. Because the worker holds no credential, generic text is the only option, and it is the
   point of the design.
3. **Sending.** VAPID per RFC 8292: an ES256 JWT (`aud` = the endpoint's origin, `exp` = 12 hours, `sub` = a contact URI,
   default `mailto:pocket@neuroscifi.invalid`, or `--push-contact`), signed with `cryptography` and sent as
   `Authorization: vapid t=…, k=…`. The request also carries `TTL: 43200` and `Urgency: normal`. Each push goes to
   the stored endpoint URL exactly as the browser's push service returned it. SSRF rules:
   - The endpoint must be `https` on port 443, with a plain DNS name and no credentials, fragment, backslash,
     whitespace or non-ASCII character, and at most 1000 characters.
   - Its host must be on the allow-list: `fcm.googleapis.com`, `jmt17.google.com` (the FCM host that Chromium builds
     without Google's keys return, seen live), `updates.push.services.mozilla.com`, `*.push.apple.com` or
     `*.notify.windows.com`. Anything else is refused at subscription (`400 push_service`) and again before every
     send.
   - The name is resolved once, in at most 5 s (`DNS_TIMEOUT`; a slower lookup counts as unreachable, so a slow
     resolver for one service does not hold up everyone's pushes). If any resolved address is not public
     (`webcortex.net.check_address`), nothing is contacted. Otherwise the connection is pinned to that address, with
     SNI and certificate verification for the name.
   - `http.client` is used directly: no proxy settings are read and redirects are not followed (a 3xx drops that
     push). Every socket operation has a 10-second timeout.
4. **Responses.**
   - 2xx sends it.
   - 404 or 410 deletes the subscription. Exception: within 120 s of the endpoint being first stored, it is retried
     instead (after 15 s, and no sooner than the one-a-minute interval), because live, FCM answered 410 to a
     registration 3 and 8 seconds old and 201 at 19 seconds.
   - 429 and 5xx keep the push pending until `Retry-After` (seconds or an HTTP date, at most a day) or a default
     backoff of 10 min for 429 and 2 min for 5xx. A timeout or connection error retries after 1 min.
   - Any other status drops that push and keeps the subscription. The log line names the service host and status,
     never the endpoint path.
5. **Trigger and rate limit.** A dispatcher thread in the bridge checks every 5 s, using the individual's database:
   - a research task of a subscribed family reached a terminal state (completed, partial, failed or cancelled, as the
     open-page notification counts them). It is announced to that family's subscribed devices only, once per finish
     (`push_seen`, ids only, kept two days);
   - an autonomy finding reached the owner (a new `web:autonomy:<task>` pending question, ADR-039). It goes to every
     subscribed device, because every pairing is made by the owner;
   - only finishes after the device subscribed and within the last 6 hours count.

   A device gets at most one push a minute, and every attempt counts, whatever the push service answered. Events in
   between collapse into the next push, which says no more anyway. **Send a test push** queues one push under the
   same limit.

   A device can also make the Spark contact the push service by storing a new endpoint and asking for test pushes.
   So that it cannot make the Spark ignore a `Retry-After` (security review B-1):
   - a rotated endpoint keeps the subscription's backoff (`not_before`) and its 404/410 grace clock (`stored`);
   - storing a new endpoint (a first subscription or a rotation) and asking for a test push are each limited to 5 an
     hour per device. Beyond that the route answers `429 push_limit` with `retry_after` in seconds, and Pocket says
     when to try again. Sending the stored endpoint again is free, and unsubscribing does not reset the count. The
     count is kept in the bridge's memory, so a bridge restart clears it.
6. **UI.** In the Research panel, Pocket shows:
   - the switch "Notify me even when Pocket is closed (push)", off by default, with the text "Uses your browser vendor's
     push service; no question text is sent";
   - the browser permission state and whether the Spark holds a subscription;
   - the **Send a test push** button.

   The Spark says in `state` whether it offers push, so the page never probes a 404. Without `PushManager` the switch
   is hidden and a hint is shown. On iPhone and iPad outside an installed home-screen app, the hint says to add Pocket
   to the Home Screen (iOS 16.4 or later). Everything else works as before. With push on, the open-page notification
   stays silent to avoid duplicates.

## Alternatives rejected

- **An encrypted payload with the question or status (RFC 8291).** It would still pass ciphertext and its size through
  the push service, and it would need the device's p256dh and auth keys on the Spark. The owner chose a minimal
  payload, and the generic text says enough.
- **Giving the service worker the credential so it can fetch details.** That would break POC-07, which keeps the
  credential in tab memory only (DD-2).
- **A self-hosted push server or a long-lived connection.** Browsers deliver background pushes only through their
  vendor's service. A closed page holds no connection.
- **A per-request `Topic` header to collapse pending pushes.** The per-device rate limit already collapses them, and
  not every service documents the header.

## Consequences

- The push service learns the device's endpoint (a random URL that identifies this browser's subscription to it), the
  Spark's public IP address and VAPID public key, the contact URI, and when each push is sent. It never learns the
  question, the answer, the task id or which family it belongs to. Timing can reveal when research finishes.
- Owners turn push off per device (the switch, which unsubscribes on the Spark and in the browser), per family
  (unpair), or entirely (start the bridge without `--push-key`; the routes then answer 404). Deleting the key file
  invalidates every subscription.
- New dependency `cryptography==50.0.2` as the `crypto` extra, shared with node signing. Without it `--push-key` is
  refused with an install hint.
- The `push` route takes 1 KiB bodies like `research_submit`, because WNS endpoints run to several hundred bytes. All
  other routes stay at 512 bytes.
- Verified live (`docs/quality/evidence/push_live.json`): headless Chromium 153 (Linux, persistent profile)
  subscribed through FCM. An empty push from `Push.request` was answered 201 and reached the service worker 0.43 s
  later, which showed the generic notification. Through the Pocket UI and the bridge's dispatcher, the test push, a
  finished question and a test push sent after the Pocket tab was closed were all answered 201 and shown. FCM also
  answered 201 to a push sent right after the browser unsubscribed, so a dropped subscription is cleaned up on a
  later 404/410, not at once.
  Playwright's default contexts are incognito, where Chromium offers no Push API, so the hermetic e2e stubs
  `PushManager` and simulates delivery with CDP `ServiceWorker.deliverPushMessage`. Real phones (Android Chrome, iOS
  home-screen app) are covered by the owner's guided test in mobile/README.md.
- Shared files touched: Pocket server, CLI, index, research-ui, mobile.js, sw.js (cache `neuroscifi-pocket-shell-19`,
  now 21), `tests/js/offline_check.mjs`.

# ADR-041 (draft) News rendering: a bounded per-render allowance, static-first reading, and rendering on for a person's news questions. R

Status: draft, v0.7.0 news lane. Settles owner decision OD-3 and open item O-05. Amends ADR-030 (rendering is no
longer off for every question by default). Rules and the budget table: docs/web-cortex/SEARCH_AND_ACQUISITION.md §9.
Evidence: `docs/quality/evidence/news_render_live_v2.json`.

## Context

- Bing News, the main dated-news engine behind SearXNG, returns no `publishedDate`, and most of its hits are msn.com
  articles whose static HTML has no text and no date.
- A complete MSN render needs 70 to 80 sub-requests. The renderer charged them to the task's request budget, which
  is 20 for a quick lookup, so the render was cut short. "What happened in AI this week?" then ended "freshness
  requirement not met" (`news_render_live.json`).
- Rendering was off by default (ADR-030), so a default individual never rendered at all.
- Many news sites need no render: Yahoo, Fox Business, Newsweek, TechCrunch, The Motley Fool and wccftech carry text
  and a JSON-LD `datePublished` in their static HTML. In the live runs, Wikipedia articles and a 2020-dated home page
  took the page slots ahead of them.

## Decision

1. **Accounting.** A render counts as one page read against `max_pages`. The page itself is fetched once and
   charged to the task's requests. The render's sub-requests, including robots.txt for sub-resource hosts, are
   charged to their own allowance, `budget.max_render_requests`, and never to `max_requests`.
   | Limit | Default | Ceiling or switch |
   |---|---|---|
   | Sub-requests per render | 100 | ceiling 150 |
   | Renders per task | `max_browser_sessions` 1 | ceiling 2 |
   | Renders per UTC day | `daily_renders` 40 | 0 to 1000 |
   | Render time | 20 s, cut to the task's time left minus 2 s | not started with less than 10 s left |
   | Sub-resource bytes | count against the task's `max_bytes` | |
   The day's count is a meta counter, so forgetting a task does not give its renders back. When the allowance runs
   out, the remaining sub-requests are refused and the run is `partial` with a limitation.
2. **Blocking.** The renderer never fetches anything a text extractor does not need:
   - images, media, fonts, stylesheets, beacons, and other resources such as favicons and prefetches;
   - sub-frame documents (iframes);
   - known advertising, analytics and beacon hosts (`browser.BLOCKED_DOMAINS`).
   Everything else still goes through SafeFetcher, with robots.txt, Retry-After, the address policy and the honest
   User-Agent.
3. **Static first for news and time-sensitive questions.**
   - Dated static pages inside the question's freshness window are read first. The date comes from JSON-LD,
     `article:published_time` and the other meta dates, `<time>`, or the feed item.
   - These wait until the dated pages have been read: scripted pages with no text or no date, encyclopedia articles,
     pages dated before the window, and hits the search engine dates before the window (these are not fetched yet).
   - Open slots go to pages with no text first, which are rendered when allowed. The other waiting candidates follow
     in rank order. A page with no text that could not be rendered takes a slot last.
   - SearXNG news results are interleaved engine by engine before the list is cut to its limit.
   - Search-engine dates order candidates only. They never date a source or satisfy freshness.
4. **Default.**
   - `news_rendering` is **on** by default and `nsf web config --no-news-render` turns it off. It permits a render
     only for a news or time-sensitive question that a person asked (`user_initiated`), never for autonomous
     research.
   - `browser_rendering`, which allows rendering for every question, stays off by default.
   - Nothing renders until the owner enables web access.
   - Resource basis: measured peaks for one render are 427 to 534 MiB summed PSS (1.2 to 1.4 GiB summed RSS) and 3 to
     5 s of CPU over 10 to 20 s. On the GB10's 121 GiB of unified memory that is under 0.5 % of memory. It also fits
     the service units' `MemoryMax=2G` next to the worker.
   - At most one render runs per task, and at most 40 a day. That bounds the daily cost to about 7 GiB-minutes of
     memory (40 x 0.53 GiB x 20 s) and about 3.5 CPU-minutes.
   - The resource scheduler refuses the render at `critical` pressure (less than 6 GiB, or 6 %, available, or GPU
     memory at 97 % or more). The task then reads the static page and records why.

## Measured

Sub-requests per render, before and after blocking:

| Site | Before | After | Note |
|---|---|---|---|
| msn.com | 76 to 80 | 69 to 81 | About 60 first-party script chunks build the article, so blocking removes only the ad, analytics and login-frame requests |
| foxbusiness.com | 76 | 34 to 36 | |
| wccftech.com | 26 | 8 | |
| finance.yahoo.com | 246 | 236 | Over the allowance, but its static HTML is dated, so it is not rendered |

Live, with default settings and web access enabled, "What happened in AI this week?" (three times) and "What is the
latest news about NVIDIA?" (once) all met the freshness requirement:

- Each run read one rendered msn.com article (25 to 75 of its 100 sub-requests) and one or two statically dated
  pages.
- Each task spent 9 to 16 of its 20 requests.
- Wall time was 36 to 42 s.

## Alternatives rejected

- Raising the quick-lookup request budget to 150. That gives every quick lookup the cost of the worst page, and a
  heavy render still starves the other pages.
- Using search-engine dates for freshness. They are not the publisher's date, and Bing News sends none.
- Site-specific article APIs, such as MSN's content JSON. They are site scraping outside the page's own rules and
  break silently.
- Turning on `browser_rendering` for every question. It costs more and widens what Chromium runs, with no gain for
  questions that are not about the news.
- Blocking first-party script chunks. That breaks the page the render is for.

## Consequences

- Current-event questions can now return dated, cited answers by default.
- With web access enabled, Chromium runs untrusted news-site JavaScript by default. It stays inside the ADR-030
  sandbox, at most once per task and 40 times a day.
- A page that needs more than 100 sub-requests renders incomplete, and the report says so.
- `usage.render_requests`, the render event fields (`subrequests`, `allowance`, `blocked`) and `nsf web status`
  (`renders.today`) make every render visible.
- Tests: `tests/webcortex/test_browser.py` (allowance, blocking, robots on sub-resources) and
  `tests/webcortex/test_orchestrator.py` (accounting, static-first ordering, switches, daily cap, critical pressure,
  stale hits). Also `tests/webcortex/test_searxng.py` (interleaving) and `tests/webcortex/test_cli.py` (defaults and
  switch).

# ADR-042 (draft) Signed node identities, signed requests and Spark-signed results; attested enrolment. R

Status: draft (lane "sign", v0.7.0). Owner decision: signed node identities, signed results and attested enrolment
for multi-node; no worker federation. Amends ADR-039 §7 (enrolment and the node requests it lists) and keeps ADR-031
(one executing node) and POC-07 (the pairing credential lives in tab memory only). Rules: docs/autonomy/RESEARCH_POLICY.md
§6. Code: `webcortex/signing.py`, `webcortex/nodes.py`, `pocket/research_routes.py`, `pocket/web/node-key.mjs`.

## Context

ADR-031 and ADR-039 deferred federation because "it needs enrolment, attestation and result signing, none of which
exist". ADR-039's minimal nodes were enrolled from the CLI by pairing label and then trusted on their bearer
credential alone: a stolen credential could take, hand off or cancel research as the node, and nothing a phone showed
as "from your Spark" was authenticated beyond TLS.

## Decision

1. **Node identity.** Each node holds its own key pair, generated in the browser with WebCrypto: Ed25519 where
   `generateKey` supports it, otherwise ECDSA P-256 with SHA-256 (detected at run time; the algorithm is recorded at
   enrolment and never read from a request). The private key is generated non-extractable and stored as a
   `CryptoKey` in IndexedDB (`nsf-node`), so it survives reloads without script ever reading its material. The
   pairing credential stays in tab memory (POC-07); a reload still unpairs, and re-pairing makes a new device that
   must enrol again with the same key.
2. **Attested enrolment.** A paired device asks for a challenge (`node_enrol` challenge). The Spark issues 32 random
   bytes bound to the pairing family (`f-` + 16 hex of the salted family digest), the node id (`n-` + 16 hex of the
   salted device digest) and an expiry (5 minutes), one pending challenge per device. The device signs
   `NSF-ENROL-1\nchallenge\nfamily\nnode\nexpires` and sends its raw public key (attest). The Spark verifies, keeps the
   key as pending (1 hour) and records nothing as a node. An Ed25519 key of small order (libsodium's blocklist, in
   every encoding, including -0 and the non-canonical y = p and y = p + 1) is refused as `bad_key`: under such a key
   the signature (R = identity, S = 0) verifies for every message, so it proves no private key. `signing.verify` never
   accepts a signature by one either. The device shows the fingerprint it computed itself
   (SHA-256 of `NSF-KEY-1\nalg\nkey`, 128 bits as eight groups of four hex digits). The console lists pending keys
   with the same fingerprint, and the owner enrols the device only after comparing the two
   (`POST /api/web/nodes {"action": "enrol", "fingerprint", "label"}` or
   `nsf web node enrol NAME --fingerprint FP`). The Spark stores the public key, algorithm and fingerprint. A key
   lives on one node row: approving it revokes any other live row that holds it (the old row of a browser that was
   re-paired and enrolled again with the key it kept).
3. **Signed requests.** Every state-changing request from a node enrolled with a key (`research_submit`,
   `research_continue`, `research_cancel`, `research_session` except `status`) carries `X-NSF-Timestamp`,
   `X-NSF-Nonce` and `X-NSF-Signature` over
   `NSF-REQ-2\nfamily\nnode\nPOST\npath\nsha256(body)\ntimestamp\nnonce`, where `family` and `node` are the family
   tag and node id of the challenge, which `node_enrol` status also returns. The signature thus verifies for that
   device row only. `NSF-REQ-1` (without them) let a captured request signed for one row be replayed with another
   row's credential when both held the same key; it is no longer accepted. A node's key does not change, so a node
   enrolled under `NSF-REQ-1` needs no re-enrolment: the current Pocket signs `NSF-REQ-2` with the same key. The Spark refuses
   it with 401 and a short code unless the signature verifies with the recorded key and algorithm
   (`signature_invalid`), the timestamp is within ±120 s (`stale_request`), the nonce is new for that device
   (`replayed_request`; kept 240 s) and the node belongs to the caller's family (`wrong_family`). It also refuses
   unsigned changes from a signed node (`signature_required`), a revoked node (`node_revoked`), and a device with no
   key (`unknown_node`). A signature that is present is verified whoever sends it. Pocket has no evidence-review
   decision route today; one added later belongs in the signed set.

   Pocket voice follows the same rules (`voice/bridge.py`). A typed or spoken command that would submit, cancel or
   continue research goes through `research_routes.gate` for an unsigned request and, for a task, `nodes.may_drive`.
   A voice command carries no node signature, so a device enrolled as a signed node changes research only with the
   Research panel's signed controls. By voice it can still read, show and explain research, and voice tells it to
   use the panel for changes. Any device is refused, by voice as over HTTP, when it tries to cancel or continue a
   session another device owns. Continuing by voice counts in the family's hourly limit, like `research_continue`. A
   Pocket voice session belongs to the device that started it. Signing voice commands was rejected: spoken commands
   are recognised on the Spark from many audio chunks, and a signature over the audio would not show which command
   the Spark heard. The owner console's voice is unchanged.
4. **Spark-signed results.** The Spark holds its own Ed25519 key, generated once with mode 0600 next to the instance
   (`INSTANCE.spark-key`, `*.spark-key` is git-ignored; `--spark-key PATH` overrides). The bridge refuses a key file
   that is not a regular 0600 file owned by the user. The `pair` reply includes the Spark's public key and
   fingerprint, and the device pins them with the credential (tab memory, or the vault when the owner keeps the
   pairing there). Every reply of a research route and of the `push` route carries `X-NSF-Spark-Signature` over
   `NSF-RES-1\nstatus\npath\nrequest nonce\nsha256(body)`. This covers task results, lists, evidence, session views
   and hand-off grants, node status and push status. It also covers every refusal and error: the routes' own 401,
   409 and 429 answers, and the bridge's 400, 403 (no or unknown credential, wrong `Origin`), 404 (research or push
   off), 500 and 503. Pocket checks the signature against the pinned key before showing anything as from the Spark. An
   unverified success is refused ("could not confirm"), and an unverified error is reduced to its status. Browsers
   without WebCrypto Ed25519 verify with a small RFC 8032 verifier in `node-key.mjs`.

   These replies stay unsigned:
   - `421` for a `Host` the bridge does not serve, and `404` for an unknown route. Both are answered before any
     route is known.
   - Malformed HTTP that the server library refuses before the handler runs (`400`, `414`, `431`, `501`).
   - The field, presence and voice routes, and `pair` (its reply carries the pin).

   Pocket forgets a pairing on any `403` (`mobile.js` `revoked()`), signed or not, including the unsigned `403` of a
   field route. The `403` of a research route is signed, but anyone who can reach the Spark gets a genuine signed
   `403` for any nonce by sending the request without a credential. So a rogue bridge or a TLS interceptor can make
   Pocket forget its pairing and pair again. That is a denial of service only: it reveals nothing and changes
   nothing on the Spark.
5. **Revocation and rotation.** Revoking a node deletes its key, nonces and pending enrolment and releases its
   sessions. A later signed request fails with `node_revoked`; unsigned, it is an ordinary paired device again.
   Key rotation is re-enrolment: a new challenge, attestation and owner approval replace the key. Revoking a key and
   replacing it both record its fingerprint in `node_keys_retired` (migration 13), unless another live row still
   holds it. Approving the same key again removes it from that table. A checkpoint restore or rewrite replays both
   revocations and retired keys: any restored row that holds a retired key is revoked. So neither a revocation nor
   a rotation is undone by restoring a copy made before it. The replay also copies the live `node_nonces` of the
   last 240 s, so a signed request accepted after the checkpoint stays a replay in the copy. All of this happens in
   the replay's single transaction, before the crash-safe publish.
6. **Back-compatibility.** Migration 12 adds `alg`, `public_key`, `key_fingerprint` and `signed` to
   `autonomy_nodes`, plus `node_enrolments` and `node_nonces`. Nodes enrolled before it have `signed=0` and no key.
   They are not nodes until they re-enrol: session actions answer 409 `reenrol`, Pocket and the console say so, and
   they cannot be hand-off targets. A node marked signed never has an unsigned change accepted. Migration 13
   releases any session such a node owned when version 12 arrived, and any offer made to it. From then on
   `nodes.may_drive`, `view`, `take` and `renew` ignore a lease held by anything but a live signed node, so a
   leftover lease never locks the family out. Pairings made before
   this change have no pinned Spark key, so Pocket asks the user to pair again before showing research.

## Alternatives rejected

- **Signing with the bearer credential (HMAC).** The credential is a shared secret that the Spark also holds, so it
  cannot attest a device. It is also in tab memory only, so it would not survive a reload.
- **Extractable keys or keys stored in the vault.** These would expose key material to script. Non-extractable
  `CryptoKey` objects in IndexedDB give persistence without exposure.
- **Approval without fingerprint comparison (trust on first attestation).** A stolen credential could enrol an
  attacker's key. Comparing the device's own fingerprint with the console's closes that.
- **Spark P-256 so every browser verifies natively.** The owner chose Ed25519 for the Spark. The fallback verifier
  is a few dozen lines over public data and is checked against the Spark's own vectors.
- **Worker federation.** Still out of scope: nodes submit, continue, read and own sessions, and only the Spark
  executes (ADR-031).

## Consequences

- A stolen pairing credential no longer lets an attacker drive a node's sessions, over HTTP or by voice. A stolen
  credential of an ordinary family device still reads and submits as before (ADR-028); a stolen node credential
  reads only, because every change of a node needs its key.
- A substituted or tampered research reply (rogue bridge, TLS interception with an accepted certificate) is refused,
  provided the pin was not substituted at pairing. Pinning is trust on first use. The owner can compare the Spark
  fingerprint that the console and Pocket both show.
- Not covered: signatures on field and voice replies, the console (loopback with its own token), and the pairing
  exchange itself. Voice commands follow the node and session rules above.
- Clock skew over 2 minutes refuses a node's changes. Pocket says to correct the clock.
- Tests: `tests/webcortex/test_signing.py`, `tests/test_pocket_signing.py`, `tests/test_pocket_autonomy.py`,
  `tests/test_pocket_voice_nodes.py`, `tests/console/test_console_autonomy.py`, `tests/instance/test_checkpoints.py`
  and `tests/instance/test_migrations.py` (retired keys, nonces, migration 13), `tests/js/signing_check.mjs` (with
  `tests/js/spark_vectors.json`), `tests/e2e/test_pocket_signing_e2e.py`, `tests/e2e/test_pocket_handoff_e2e.py`.
- A security review of signed nodes and push found A-1 (voice bypassed node signatures and session ownership) and
  A-2 to A-6, B-0 and B-1. Each is fixed as described here and in ADR-040, and each has a regression test that
  fails before its fix.

# ADR-043 (draft) Guided phone setup: QR codes, a plain-HTTP page that offers the CA, and `nsf start`. R

## Context

The owner found the Quick start's phone step unusable for people who are not technical (2026-11-23). It asked them to
find a certificate file by its path, compare a long fingerprint, choose a URL and type a 32-character pairing code;
starting NeuroSciFi also took three terminals with long commands. A phone must trust the Spark's private CA, because
Pocket needs a secure context for its service worker, WebCrypto keys and the microphone. Only an outside service (a
publicly trusted certificate through a relay, Tailscale or a domain the owner controls) removes the certificate
install. The owner chose to stay fully local, with the install guided step by step.

## Decision

1. **One command to run it.** `nsf setup` records its choices in `~/.config/neuroscifi/setup.json` (0600; rewritten
   only when they change). `nsf start` runs the research worker, the owner console and the Pocket bridge from that
   record in one terminal, prefixing each line with the service's name. It opens the console through a 0600
   forwarding page next to the console URL file, so the browser's command line holds a file path, never the
   session token (other local users can read command lines). Ctrl-C, SIGTERM and SIGHUP stop every service; when
   one service stops, the others are stopped and the exit code is 1. In this terminal the bridge's start-up code
   line is replaced by a pointer to Add a phone.
2. **Add a phone.** The console's *Add a phone* view, and `nsf add-phone` in a terminal, ask the running bridge for a
   new invitation over its owner-only control socket (0600, peer uid checked, unchanged). An invitation now carries
   an id, the setup page URL and the pairing URL. The console page draws two QR codes from module matrices
   (segno), so no image or markup crosses from the bridge into the page. It asks `status <id>` every 2 s (`used`,
   `pending`, `expired`, `unknown`), says when the phone has paired, and renews expired codes while the view is open,
   at most 6 times without a click.
3. **Code 1: the setup page.** `nsf pocket serve --setup-port` (`nsf setup` uses the Pocket port minus one) serves
   plain HTTP on the LAN: a few static files, `setup.json` and the CA certificate in DER. The certificate is offered
   for 15 minutes after the owner asks for codes (**Add a phone**, `nsf add-phone`); bridge start-up and the
   console's automatic renewals do not open it. The page never serves the app, the API, a pairing code or a
   fingerprint. Its CSP allows scripts and styles from itself only, and `connect-src` adds exactly the Spark's
   HTTPS origin, which is used for a trust probe: a `no-cors` request for `/icon.svg` succeeds only once the phone
   trusts the CA. The page then says so by itself. The listener is a `PocketServer` (the bridge's per-address and
   total connection caps and request deadline), and http.server's own error pages carry the same headers. The
   steps shown depend on the phone: iPhone and iPad, Android, or other.
4. **Code 2: pairing.** `https://<LAN address>:<port>/#pair=<code>`. A browser never sends the fragment to any
   server. Pocket reads it, removes any `#pair=` fragment from the address bar and the tab's history at once, fills
   the pairing form, brings the card into view and waits for a tap on **Pair**. It then sends
   `"via": "invitation"`, so the bridge accepts only its own invitation from a link, never a linked device's handoff
   code: a link cannot put a device into someone else's family. A refused invitation is cleared from the form.
   Typed codes may contain spaces (the console shows them in groups of four).
5. **Status.** `status <id>` answers `used`, `pending`, `expired`, `replaced` (a newer code was issued, for example
   by another console tab or `nsf add-phone`) or `unknown`. It is read under the pairing lock, and "used" is recorded
   before the code is cleared, so the console never sees a just-used code as expired. The console renews only
   expired codes, and it stops on `replaced` and says why.
6. **IP addresses in the codes**, not `.local` names. Android resolves `.local` unreliably, and browsers never apply
   HSTS to an IP address, so the plain-HTTP page stays reachable after the HTTPS app has set HSTS for the host.
   `nsf setup` passes `--allowed-host` for every name and address on the certificate, so the bridge and its setup
   page answer 421 to any other Host. This closes DNS rebinding from a web page opened on another LAN device.
7. **Unpaired Pocket** shows where pairing starts, at the top of the page.

## Security analysis

- **What the plain-HTTP port gives away:** a public certificate and static instructions. Nothing on it changes
  state.
- **A substituted certificate (the main risk).** An active attacker on the LAN who answers for the Spark's address
  during setup (ARP or IP spoofing) can serve their own page and certificate. A phone that installs that
  certificate trusts a root CA without name limits; on iOS with full trust, the attacker can then intercept all of
  that phone's HTTPS, not only Pocket's. Plain HTTP cannot prevent this, and the 15-minute window limits only when
  the real Spark offers the file, not what an impostor serves.

  What the design does about it:
  - The page shows no fingerprint, because an impostor would show its own.
  - The owner's console, which is trusted (loopback with a session token), shows the CA's full SHA-256 next to
    code 1, with the exact place on the phone where the installed certificate's fingerprint appears.
  - The page, the console and the README say to do this on a home network you trust.
  - For shared networks the manual path stays: copy the certificate over a channel you trust, compare the
    fingerprint, then scan only code 2 (TLS.md §2).

  Before this change the owner chose the channel and could choose a trusted one; now unauthenticated HTTP is the
  default path, so this risk is new and is the price of the simpler setup. The owner accepted it for a home
  network, with the manual path documented.
- **The pairing code.** Code 2's link is recorded in the browser's own history before any script runs (and may be
  synced by the browser vendor). Pocket clears only the tab's history. The code works once, for 5 minutes, so a
  recorded link is useless once the phone has paired. Anyone who sees the owner's screen within those 5 minutes
  could pair, as with the printed code before. The console says when the code was used.
- **Denial of service on the setup port:** the bridge's connection caps apply.
- **`nsf start`:**
  - It starts services with `python -P`, so nothing is imported from the current folder.
  - It accepts a setup record only when it belongs to this user and no one else can write it.
  - It opens the console through a 0600 file with a random name in a new 0700 folder.
  - It reads the console URL only from a file of this user written after the start.
  - Its services receive SIGTERM when the supervisor dies, even by SIGKILL (Linux `PR_SET_PDEATHSIG`).
- **Console API** (`POST/GET /api/phones/invite`): session token required, loopback only, `no-store`. The status
  request returns a single state word.

## Alternatives rejected

- **Publicly trusted certificates** (relay, Tailscale, a domain): these need an outside service; the owner chose
  fully local. TLS.md keeps documenting them for owners who want them.
- **The CA from the HTTPS port:** the phone would show a certificate warning first, which teaches people to click
  through warnings.
- **The pairing code on the setup page:** it would cross plain HTTP.
- **A `.mobileconfig` profile:** it shows "Unsigned" unless signed, and a plain certificate installs the same way.
- **Short numeric codes:** weaker, and the QR code removes the typing anyway.
- **Pairing without a tap:** the tap confirms intent.
- **A hand-written QR encoder:** instead, one small pinned dependency, `segno==1.6.6` (BSD-3, pure Python, no
  dependencies of its own).

## Consequences

- Setup becomes: `nsf setup` once; `nsf start`; **Add a phone**; scan code 1 and follow the phone's steps (once per
  phone); scan code 2 and tap **Pair**.
- New options:
  - the bridge: `--setup-port`, `--ca-file`;
  - the console: `--pocket-db`;
  - `nsf setup`: `--setup-port`.
- New commands: `nsf start` and `nsf add-phone`.
- Each phone added from the console is its own family. A tablet joins the phone's family through **Link my phone or
  tablet**, as before.
- Not verified on real hardware (owner checklist):
  - the exact Settings wording on current iOS and on several Android makers;
  - camera scanning of a laptop screen.
- Tests: `tests/test_phone_setup.py`, `tests/e2e/test_phone_setup_e2e.py` (iPhone and Android user agents; trust
  emulated with `ignore_https_errors`), and `tests/test_setup_cli.py`.

# ADR-044 (draft) Consolidation of expiring evidence: what a learning event taught outlives the event. R

## Context

Beliefs are computed on read from the evidence journal (ADR-006), and an unpromoted event lives 7 days (MEM-09). So
on day 8 an individual that nobody taught in the meantime had forgotten everything: the posterior was 0.5 and the
executive said "observe" (audit C3, reproduced). The only way to keep what was learned was to promote each event by
hand. The brief's consolidation requirement (MEM-10) was documented as deferred. The owner decided (2026-11-23) that
what is learned must persist.

The design must keep four things that the journal gives today:

- **Exact segments.** A change the owner confirms sets a boundary at an evidence seq, and can be confirmed after
  the events around it expired (a question lives 7 days; a promoted event or a changed lifetime makes expiry out of
  seq order).
- **Samples counted once.** Copies of one `(channel, root, sample_id)` are one reading. A copy can arrive after the
  first one expired.
- **Exact forgetting.** One event, one partner or one epoch can be forgotten, and beliefs are then those of an
  individual that never had them. A restore never brings them back.
- **Cost independent of Python work per event** (ADR-006).

## Decision

1. **A consolidated reading per expired event with consent `learn`** (schema 14, `evidence_consolidated`). When
   `governance.sweep` expires such an event it keeps one row: the event's own `seq`, its epoch, channel and root,
   the corrected reading (`bit XOR action`) and its sample id. The event row is deleted and tombstoned as before.
   **Not kept:** the event id (the tombstone has it, with the seq), the actor, the action and the bit themselves,
   provenance, consent, `acquired_at`, `recorded_at`. Memory-only events expire to nothing, as before. **Every copy
   of a sample leaves its own reading**; which copy counts is decided when beliefs are read (decision 2).
   Consolidated readings never expire.
2. **Beliefs read both, and the earliest copy of a sample counts.** Every belief and likelihood reads the journal's
   events and the consolidated readings as one set ordered by seq: the tallies (`beliefs._aggregate`), a linked
   epoch's pool, the change window, epoch matching, the legacy status and the executive's "new events since".
   Copies of one `(channel, root, sample_id)` count once, and the copy that counts is the one with the lowest seq
   among the journal's learning copies and the consolidated readings together: the journal's own rule, extended
   over both tables. It is applied in SQL, never by listing readings in Python: one pass over the copies index
   finds the samples with several readings; a few are looked up by key, many are counted in one grouped pass
   (per sample, all its readings less its first; `beliefs._not_counted`), and the window and the "new events
   since" count test each reading they touch (`_EARLIEST`). Consequences, tested: a posterior is the same number
   before and after its events expire (`==`, not approximately), with confirmed changes on any scope, sampled
   events and a linked epoch; and when the owner forgets the first copy of a sample, the next copy counts, whether
   or not anything had expired, so beliefs after a forget are those of an individual that never had the event
   (a twin whose events never expire, same operations, in both orders of sweep and forget).
3. **Listings stay honest.** The journal (`list_evidence`, `nsf memory evidence`, the event lists of `explain`)
   shows episodes only. Counts say how many consolidated readings stand beside them, and
   `nsf memory consolidated` lists the readings themselves.
4. **Forgetting, with a handle for everything that is kept.** `forget_epoch` and `forget_partner` delete the
   consolidated readings they cover. `forget_evidence ID` still works after the event expired: the tombstone maps
   the id to its seq (looked up by key, then the one reading by key). Because no listing shows an expired event's
   id, a reading can also be forgotten by the seq it is listed under: `governance.forget_consolidated`,
   `nsf forget consolidated SEQ`, and a button beside each reading in the console's memory view. A camera root is
   a private name like a partner's and no longer leaves on its own, so it has its own forget:
   `governance.forget_camera`, `nsf forget camera NAME`, the console's "Forget a camera" (every epoch, events and
   readings, the changes confirmed for it; the log keeps a digest label). Each forget changes the tombstone's
   reason from `expired` (to `forgotten`, `partner_forgotten` or `epoch_forgotten`; a camera's say `forgotten`,
   the tombstone table's reasons being fixed since schema 1); that is the durable record that a reading which once
   existed must not exist (schema 14 indexes the tombstones by epoch and seq for this). A root is a forgotten root
   only when neither an event nor a consolidated reading of it is left. `forget_camera` and `forget_partner` also
   delete the confirmed and rejected changes of their scope in every epoch, and a restore replays that by the
   digest label of the deletion-log row (`governance.replay_scope_forgets`, for copies older than the forget, and
   the copy takes the record over): without it a camera forgotten while a partner of the same name kept the root
   held stayed in a restored copy as an empty sensor with its old segment. All of these go through the routes the
   other forgets use (`POST /api/forget` behind the console token; the Pocket bridge exposes no instance forget).
5. **Restore and rewrite** (`checkpoints._replay`). For each tombstone of the live file: an event in the copy
   whose tombstone says `expired`, and whose seq the live file holds as a consolidated reading, becomes that
   reading in the copy (the live row is copied); otherwise it is deleted as before. A consolidated reading in the
   copy whose tombstone no longer says `expired` is deleted. The copy takes over the stronger tombstone reason, so
   an older archive restored from the copy ends the same way. The copy's evidence sequence is raised to the live
   file's highest seq: a consolidated reading is identified by its seq, so no seq may be given to a second event.
   The live file is read in one snapshot, once the archive's copy is open: its consolidated readings are read
   for the seqs of the copy's own journal only (500 per statement, by key), because an archive can turn into
   readings only the events it holds. What a restore keeps in memory of the readings is therefore bounded by the
   archive's journal, not by everything the individual ever kept; the tombstones are still read whole, since the
   copy takes every one. **The owner's settings travel with the live file:** the replay writes
   the settings an owner may change (`consolidation`, `max_consolidated_rows`, `ask_budget_per_epoch`,
   `ask_budget_window_seconds`) into
   the copy before anything else, so an archive taken before `--no-consolidation` does not turn consolidation back
   on, nor one taken after it turn it off against a later choice. The restore result lists them
   (`settings_carried`) and the copy's deletion log records each. The settings fixed at `nsf init` (lifetime,
   journal limit, free-space reserve, temperature limit) stay as the archive has them: they cannot differ between
   an individual and its own archives. A restore without replay (`apply_tombstones=False`) is a plain copy, with
   the archive's settings: consolidation can be on in it after the owner turned it off. Restore is the recovery
   tool, so a damaged settings row does not stop it: a live row that cannot be read carries nothing, and a value
   `set_config` would refuse is not carried as it stands (consolidation goes over as what the live file acts on,
   off; a bad ask budget or window leaves the archive's); the result lists both under `settings_warnings`.
6. **A switch.** `InstanceConfig.consolidation` (default on; `nsf config --no-consolidation`, `nsf init
   --no-consolidation`). Off gives the sweep of schema 13 exactly. Turning it off stops further consolidation;
   readings already kept keep counting until they are forgotten. Settings saved by 0.7.0 have no such field and
   read the default. **Never on by truthiness:** a saved value that is not a JSON boolean (a hand-edited `"no"`, a
   `1`) reads as off, the reading that cannot keep what an owner opted out of; every sweep and `nsf config` report
   it until `nsf config` sets a valid value. `nsf config` migrates the file and changes the setting without sweeping first, so on an
   upgrade it takes effect before any event is consolidated (tested on a version-13 file; the services must be
   stopped, because the console and the Pocket bridge sweep on access). Every change of a setting leaves a row
   in the deletion log (kind `setting`), so the log shows from when to when expired events left nothing.
7. **The executive's horizon is monotone.** "Evidence through #N" is the highest seq the epoch ever held (journal,
   consolidated readings, tombstones). It no longer falls when a memory-only event expires or the latest event is
   forgotten; no learning reading lies between the old value and the new one, so the count of new events since a
   question is unchanged.
8. **A limit, as a guard rail.** `InstanceConfig.max_consolidated_rows` (default 1,000,000; 0 = no limit;
   `nsf config --max-consolidated-rows N`, `nsf init --max-consolidated-rows N`; carried through a restore like
   `consolidation`). Every reading counts towards it, a later copy of a sample too: it bounds rows of the file.
   At the limit the sweep stops adding readings: an expiring learning event leaves nothing, as with consolidation
   off, and the individual stops outliving new evidence until the owner makes room. A sweep that would cross the
   limit partway keeps the oldest of its learning events, by their place in the journal, until the limit is
   reached; the rest expire, and the result says how many of each (`consolidated`, `not_consolidated`; the
   deletion log and the belief revision record it too). **The limit never deletes a reading**: lowered below what
   is kept, it only stops further consolidation. The owner is told in plain words, with what to do (raise the
   limit, or forget an epoch, a partner or a camera), by the sweep that met the limit, `nsf regulation`,
   `nsf birth`, `nsf config` and the console's Regulation card; from 80 % of the limit the same places warn. A
   saved value that is not a whole number from 0 up is never read as "no limit": the default applies and the same
   places say so. The count for the limit is made only by a sweep that meets a learning event.
9. **The cost is shown before it is felt.** `nsf regulation` and the console's Regulation card name the epoch with
   the most consolidated readings, how many it holds, and how long its beliefs take to compute now
   (`largest_epoch`: one grouped pass over the readings and one `compute()`; absent while nothing is consolidated).

## Measured

`docs/quality/evidence/accel_consolidation_cost.json` (`scripts/bench_consolidation.py`), on the reference host (CPU
time, best of 31 calls; the sweep is one wall-clock call). A third of the events carry a sample id, each sample once.

| Learning readings in one epoch | `compute()`, all raw events | `compute()`, all consolidated | The sweep that consolidates them | Bytes per consolidated reading, with indexes |
|---|---|---|---|---|
| 200 | 2.06 ms | 1.92 ms | 4 ms | n/a (one page) |
| 10,000 | 6.72 ms | 4.05 ms | 85 ms | 93 |
| 100,000 | 55.17 ms | 23.99 ms | 930 ms | 96 |

The copy rule, where it costs most: every reading has a sample id (`bench_consolidation.py WORKDIR copies`; one
wall-clock call each, milliseconds, before → after the second review pass, which replaced one query per copied
sample by passes over the index):

| Readings in one epoch, all sampled | Each sample recorded | `compute()` | `learning_since()`, one root | `explain()` | Forget one reading |
|---|---|---|---|---|---|
| 10,000 | once | 19 → 19 | 3 → 0 | 38 → 42 | 19 → 19 |
| 10,000 | one in ten twice | 21 → 21 | 7 → 0 | 50 → 53 | 22 → 23 |
| 10,000 | twice | 39 → 26 | 21 → 0 | 98 → 60 | 38 → 27 |
| 100,000 | once | 57 → 57 | 34 → 1 | 156 → 121 | 58 → 57 |
| 100,000 | one in ten twice | 105 → 86 | 73 → 1 | 287 → 178 | 100 → 87 |
| 100,000 | twice | 308 → 97 | 235 → 0 | 818 → 200 | 271 → 95 |
| 1,000,000 | once | 502 → 454 | 381 → 5 | 1484 → 922 | 538 → 456 |
| 1,000,000 | one in ten twice | 1477 → 744 | 1124 → 5 | 3927 → 1496 | 1381 → 744 |
| 1,000,000 | twice | 5370 → 791 | 4238 → 4 | 14595 → 1587 | 5148 → 793 |

- In every row of the first table the posteriors after the sweep equal those before it.
- An epoch with nothing consolidated pays 2 to 3 % more for `compute()` than before schema 14
  (1.955 to 2.0 ms at 200 events, 5.044 to 5.193 ms at 10,000).
- Half of the consolidated time in the first table is the pass that finds samples with more than one reading
  (decision 2): about 0.3 microseconds per reading that has a sample id, nothing for an epoch whose readings have
  none. With the first version of this decision (only the first copy kept, no such pass) the 100,000 row read
  11.8 ms; that version made forgetting inexact (see "Alternatives rejected").
- With every sample recorded twice the grouped pass costs about as much again. At a million readings that all
  carry a sample id, `compute()` takes 0.45 s when each sample was recorded once and 0.79 s when each was recorded
  twice; with one query per copied sample, as first built, the second case took 5.4 s (second table). Since the
  schema-16 amendment (`58b458d`), `compute()` with each sample recorded once takes 0.12 s at a million readings
  (`remaining_consolidation.json`); 0.45 s was the figure before it. In the `copies` mode `decide()` costs
  `compute()` plus about 11 ms after the MCS fix of the ADR-051 display; it was 1.55 s more from `e10633e` until
  that fix.
- At 1,000,000 readings of 200 roots: a sweep that expires one event per root takes 0.08 s (5.3 s before the index
  by root), listing the held roots for a web query 0.2 ms (51 ms), a forget of an unknown id 0.0 ms (195 ms).

Per reading the consolidated path is cheaper than the raw path it replaces (ordered passes over covering indexes,
no sort). What changes is the bound: raw events were limited to one lifetime's worth, consolidated readings
accumulate for the life of the epoch, up to the limit of decision 8.

The limit and its reporting (`scripts/bench_consolidation.py WORKDIR limit`, wall-clock, one call each, on a file
of readings that all carry a sample id; `docs/quality/evidence/open_items_consolidation.json`):

| | 100,000 readings | 1,000,000 readings |
|---|---|---|
| The count a sweep makes for the limit (only when it meets a learning event) | 0.4 ms | 3.6 ms |
| A sweep of 1,000 expiring learning events, room for all | 76.3 ms | 477.7 ms |
| The same with room for 100 (100 kept, 900 expire to nothing) | 70.2 ms | 475.8 ms |
| The same at the limit (none kept) | 68.1 ms | 473.1 ms |
| `nsf regulation`, of which the largest epoch's `compute()` | 60.6 ms, 57.4 ms | 491.4 ms, 459.1 ms |
| Python memory while a restore reads the live file: every reading, as before | 56.1 MiB | 548.7 MiB |
| The same, the readings of an archive with 1,000 events in its journal | 23.9 MiB | 231.9 MiB |

Each sweep in the table also recomputes the epoch's beliefs once for its revision, which is most of its time at a
million readings. What a restore still holds in the last row is the tombstones, which it reads whole as before:
one row of five short fields per event that ever expired or was forgotten, about 230 MiB of Python objects per
million. Reading those in bounded pieces needs the live file's snapshot held open through the replay; not done.

## Alternatives rejected

- **Counts per epoch, channel and segment** (the audit's sketch). They cannot be cut at a boundary confirmed
  later, cannot tell which sample they already hold, and cannot give back one event. A wrong count is a wrong
  belief with no way to notice.
- **Keep only the first copy of a sample** (the first version of this decision). Later copies expired to nothing,
  so forgetting the first copy after a sweep left the sample uncounted, where forgetting it before the sweep, or
  with nothing expired, let the next copy count (review F1: n = 3 against n = 4). Since every command sweeps
  first, the wrong order was the normal one.
- **Promote every learning event.** It keeps the whole episode: who, when, the raw action and bit. The lifetime
  exists so that episodes do not persist.
- **A hash of the sample id.** The dedupe runs in SQL; a salted hash needs a function registered on every
  connection that reads beliefs, and a connection without it would count copies twice. The sample id is kept in
  clear, as the journal holds it, and goes with every forget.
- **A maintained summary table** in place of the rows, or a cache of computed beliefs beside them. Either is a
  second source of truth for the individual's beliefs, to be invalidated by every forget, every confirmed change,
  every sweep and every restore; a write path that forgot to do so would give a wrong belief with nothing to
  notice it. Below about a million readings in one epoch it is not needed (table above), and the limit keeps a
  file there by default. Not built; the rows stay the truth.
- **Compacting old readings into counts at the limit**, so that nothing is ever turned away. A count cannot give
  one reading back: the tombstone of an expired event maps its id to a position in the journal, not to a
  channel, root and value, so forgetting by id and by position would stop working for everything compacted, and
  a change confirmed later could not cut the count at its boundary. The limit therefore stops consolidation and
  says so, and the owner decides what to give up.
- **A maintained list of copied samples**, to spare an epoch whose readings all carry sample ids the pass that
  looks for samples recorded more than once (about 0.3 s per million readings on every read). The pass is itself
  the existence test: "no sample has two readings" cannot be read off an index without visiting each sample, so
  skipping it needs state kept in step with every sweep, forget and restore. Left as it is.
- **Counting consolidated readings against `max_evidence_rows`.** A full journal empties itself as events expire;
  with consolidated readings counted it never would, and a small limit would pause an individual for good.

## Consequences

- An individual keeps what it was taught. Day 8, and day 400, answer as day 1 did.
- **What "expired" means changed.** After its lifetime an event with consent `learn` leaves: its position in the
  journal, its epoch, channel and root, the corrected reading and its sample id. The root's name and the sample
  id therefore stay in the file until the reading is forgotten, where 0.7.0 scrubbed a root at expiry. This is
  the owner's decision; the switch restores the old meaning, and each kept datum has a forget the owner can
  reach: the reading by its seq, the camera or partner by its name, the epoch.
- A suspected change that nobody answers no longer disappears with its events: it stays suspected, and the
  executive may ask again (within the ask budget's window).
- The change window and epoch matching reach back past the lifetime: an epoch that was quiet for a month is
  matched and checked against what it knew.
- Growth: about 95 bytes per consolidated reading with its four indexes, one reading per expired learning copy,
  up to `max_consolidated_rows` (a million by default: about 95 MB). `nsf regulation` and `nsf birth` report the
  count and warn from 80 % of the limit. `max_evidence_rows` still bounds the journal only.
- **At the limit the individual stops keeping what new events teach.** That is the 0.7.0 behaviour for those
  events, announced instead of silent; what was kept before stays and keeps counting. The owner raises the limit
  or forgets what is no longer needed. Which events are kept when a sweep crosses the limit is decided by their
  place in the journal, not by what they teach.
- A camera forgotten while a partner of the same name is still held (or the reverse): its readings, events and
  changes go, in the live file and in every restore. Its name as that kind goes too (ADR-048, schema 15): until
  then it stayed in the text of belief revisions, questions and decisions, because scrubbing worked per root name.
  A bare mention of the name outside a question or decision about the forgotten scope stays, since it may be the
  other one; it goes when the last evidence of that name does.
- Version 14 was amended twice before any release. A file that reached version 14 under an earlier build of this
  branch gets the current indexes when it is next opened (`schema.ensure_indexes`); the sweeps it ran under the
  first build kept only the first copy of a sample, and that history is not repaired.
- `compute()` is linear in the readings of an epoch, as it was in its events. (Amended by schema 16, below: the
  pass that grouped every reading by sample to find the copied samples is gone when few samples are copied; the
  tallies' pass over the readings stays.)
- The prototype's `legacy` status reads the same readings, but without event ids to order them by its sums can
  differ from `legacy_live`'s in the last bits once readings are consolidated.
- Two files that both continue after a restore (the restored copy and the file it was restored from) issue seqs
  independently from then on. Restoring an archive of one into the other can then delete a consolidated reading of
  the same seq and epoch if the other file forgot an event there. It cannot bring anything back. Use one of the
  two files.
- Tombstones keep event ids with their seqs, as before (the audit's open item on ids in clear is unchanged, and
  consolidation now depends on those rows: if tombstones are ever pruned, the id-to-seq map and the forget record
  must move first).
- An older binary refuses a schema-14 file ("Instance schema 14 is newer than this software (13)") and changes
  nothing; rollback is the owner's own copy taken before the upgrade, or `nsf archive unpack` of a pre-upgrade checkpoint with the old software; either brings back what was forgotten since (MIGRATIONS.md section 2).
- Tests: `tests/instance/test_consolidation.py` (92 cases, each run on both paths of the copy rule),
  `tests/instance/test_consolidation_limit.py` (the limit at, below and across; the warning; the setting; what a
  restore reads), `tests/console/test_console_api.py` (the readings and the two forgets over HTTP), and the expiry
  tests of `test_erasure.py` and `test_journeys.py`, which keep their old assertions under `consolidation=False`.

## Amendment (schema 16): finding the copied samples without a pass over every reading

Beliefs count the earliest copy of a sample. To know which samples have more than one reading, every belief
computation grouped all of the epoch's readings by sample (about 0.1 to 0.3 s per million readings that carry a
sample id), even when no sample was ever recorded twice. A belief cache, or a maintained list of copied samples, was
rejected (phase 3): a second source of truth that every forget, sweep, confirmed change and restore must invalidate.

Decision: a column `copied` on each consolidated reading and three triggers that keep one rule: **of any two
readings of one sample (epoch, channel, root, sample id), at least one has `copied=1`**. The reading that arrives
second, by an insert or by an update of those columns, finds the first and is flagged; a flag is never cleared (a
trigger refuses it). Why this is not the rejected design:

- It is a one-sided hint, not a fact. A flag can be stale (the other reading was forgotten since); beliefs then look
  up one sample by key, find one reading, and drop it. A missing flag is impossible by the rule, so no sample with
  several readings is ever missed. Nothing reads `copied` as a statement about a sample.
- No code path maintains it: SQLite does, in the same statement as the write, whichever path writes (a sweep, a
  restore's replay, a forget). Nothing needs to invalidate it.
- Beliefs are computed exactly as before from the same rows. `beliefs._copied_samples` returns the same samples as
  the grouped pass: up to 256 flagged samples are counted by key; beyond that, or on a connection that has not
  migrated, the grouped pass runs as before.

Measured on files of a million readings each with its own sample id: see
`docs/quality/evidence/remaining_consolidation.json`. Tests: `tests/instance/test_consolidation_copied.py` (the rule
under random inserts, deletes and updates; the migration of a version-14 file; no grouped pass without copies;
beliefs identical on the three paths), and every test of `test_consolidation.py`, which now runs on three paths:
flags, the grouped pass, and no flags.

**A restore streams the tombstones.** The live file's tombstones (about 230 MiB per million as Python rows) are no
longer read whole: the replay applies them in batches of 2,000 while the snapshot of the live file stays open
(`checkpoints._snapshot`), so a forget committing meanwhile is still wholly in the replay or not at all. The cost:
the read transaction on the live file lasts as long as the replay, so its WAL cannot be checkpointed past that
snapshot until the replay ends (writers are not blocked).

# ADR-045 (draft) Which graph is promoted: the better learner's, and never one worse than no graph. R

## Context

`learner.fit` trains two matrices on one stream: a dense one, and a sparse one with k inputs per receiver whose
support is rewired by edge exchange (GRA-02, the brief's fixed active-edge budget). Until this decision the snapshot
of a candidate was always cut from the dense matrix (`learner.pack`: the smallest file within 2 % of the dense FP32
error), and the sparse matrix was only measured (audit C6).

Measuring whether the sparse graph should be promoted found a defect instead. The dense update takes a step from
every input, each normalised by that input alone, so its error grows with the number of populations. On the lab's
stream (`scripts/bench_graph_learner.py sizes`, validation MSE; the noise floor is 0.0042, a graph with no edges
0.018):

| Populations | Dense fit | Snapshot gate-v1 cuts from it | Sparse learner |
|---|---|---|---|
| 24 | 0.0049 | 0.0043 | 0.0043 |
| 96 | 0.0097 | 0.0085 | 0.0043 |
| 160 | 0.115 | 0.0192 | 0.0044 |
| 256 | 3628 | 255 | 0.0043 |

A cut of a failed fit is always "within tolerance" of that fit, and with no incumbent every check of the gate
passed, so the first candidate of a context with 160 or more populations was promoted although it predicted worse
than no graph. `datasets.add` accepts 1024 populations; the built-in source (`datasets.simulate`) has 24, where
the two learners agree to within 0.3 %.

## Decision

1. **The gate has a sixth check that no rule can waive: `beats_no_graph`.** `graphs.learn` records the error of a
   graph with no edges on the candidate's validation data (`no_graph_validation_mse`) and whether the snapshot is
   below it (`beats_no_graph`). `graphs.promote` rejects a candidate that is not, with a reason naming both errors,
   under every rule version. A candidate without the record (learned by earlier software) has the five checks it
   always had, and its decision record is unchanged.
2. **A scoring rule may pack the sparse learner's graph.** Two optional parts of a rule definition:
   `pack_candidates.learned_sparse` (the sparse matrix is a candidate, as FP32 and at its own degree with each bit
   width) and `pack_reference: "best_learner"` (the tolerance is measured against the lower validation error of
   the two learners' FP32 graphs). Selection is unchanged in kind: the smallest file within the tolerance; with
   `learned_sparse`, files of equal size are separated by the lower validation error. A rule without the two parts
   keeps its meaning, its sha256 and its result, byte for byte.
3. **New individuals are born with two rules, `gate-v1` and then `best-learner-v1`** (`store.BIRTH_RULES`):
   gate-v1 with both parts, the same thresholds and the same 4096-byte budget. Graphs are learned under the last.
4. **Existing individuals keep exactly the rules they have** (superseded by ADR-047: an individual still on
   gate-v1 adopts best-learner-v1 at its next open, and an active graph worse than no graph is archived; both are
   recorded and reversible). Their owner adopts the rule with
   `nsf graph rules add --builtin best-learner-v1 --owner-approved`, and goes back with
   `nsf graph rules add --builtin gate-v1 --as gate-v1-again --owner-approved` (rules are immutable and the newest
   is used, so going back is a new version with gate-v1's content). Candidates keep the rule they were learned
   under either way.

## Measured

`scripts/bench_graph_learner.py select`, 64 worlds per configuration (16 at 160 and 256 populations), held-out
error on 1024 steps neither the fit nor the selection saw
(`docs/quality/evidence/accel_decisions_graph_learner_select.json`):

| Configuration | gate-v1 | best-learner-v1 |
|---|---|---|
| Lab world (24 populations, 3 inputs) | dense degree 3, 4 bit, 247 bytes; 0.004321 | the same size in every world; the sparse learner's weights in 64 %; 0.004313 |
| Lab world, 512 steps | 0.004327 | the same file in every world |
| 6 true inputs, edge budget 3 | dense degree 6; 0.004462 | the same file in every world |
| 2 true inputs, edge budget 3 | dense degree 2; 0.004291 | the same file in every world |
| 96 populations | dense degree 2, 715 bytes; 0.008368 | sparse degree 3, 859 bytes; 0.004321 |
| 160 populations | 0.017967; worse than no graph in 8 of 16 worlds | 0.004319 |
| 256 populations | 322.99; worse than no graph in 16 of 16 | 0.004317 |

The acceptance scenarios that learn a graph, run once born under gate-v1 alone and once under the birth rules
(`accel_decisions_graph_birth_rule.json`): all pass both ways and no check changes; the leaves of their reports
that differ are listed there.

## Alternatives rejected

- **Adding the sparse graph as a candidate under the dense reference only.** Chosen in 64 % of lab worlds for an
  error 0.3 % lower and never where it matters, because the reference is the failed fit.
- **Refusing in `learn`.** A candidate that learned nothing is still worth showing with its numbers; the place
  where a graph becomes the one in use is the gate.
- **Making the no-graph check part of a rule version.** It would leave every individual on gate-v1 exposed, and a
  graph worse than none is wrong under any exam.
- **Repairing the dense learner.** Its arithmetic is the lab's, value for value, and the published reproduction
  depends on it. The sparse learner is the one the brief specifies.
- **Raising the byte budget.** At 512 populations the sparse 4-bit file is about 5.9 kB, over the 4096 bytes both
  birth rules allow, so nothing is promoted there, as before. A larger budget is a resource decision for the owner
  (a rule file with `byte_budget`).

## Consequences

- A new individual's promoted snapshot carries the sparse learner's weights in about two lab-size worlds of three:
  the same size, degree and support, an error within 0.3 %. Its bytes and sha256 differ from what gate-v1 would
  have stored.
- The first physical test (D1) is preregistered as "learned and promoted under gate-v1"; its scenario creates its
  individuals under gate-v1 explicitly and reproduces its recorded numbers. It passes with the same rates under the
  birth rules.
- `docs/quality/evidence/acceptance.json` was recorded under gate-v1 and is not regenerated. Run today,
  `growth_retention` differs from it in the leaves listed in `accel_decisions_graph_birth_rule.json`, and its
  `thresholds` name `best-learner-v1`.
- A decision record of a candidate learned from now on lists six checks. Readers of `decision.order` see the
  sixth; nothing else in the record moved.
- Older software reading a file whose latest rule is `best-learner-v1` ignores the two parts and packs as gate-v1
  while the candidate records `best-learner-v1`. The schema did not change, so nothing refuses such a downgrade:
  go back with the command above first.
- Tests: `tests/instance/test_graphs.py` (the gate check, the birth rules, the built-in command, a candidate
  without the record), `tests/instance/test_learner.py` (packing).

# ADR-046 (draft) A forecast is read through what the settled forecasts of its kind show. R

## Context

ADR-038 gave every prediction a forecast probability and scores the settled ones (`evolution.calibration`: Brier
score, reliability bins, a snapshot at every settlement). The audit found that the score went nowhere (W7): a
prediction's probability is the confidence of the item or hypothesis it is about, and no number the individual
uses changes when its forecasts turn out to be systematically too high or too low.

Reading the code for this decision gave the map of what is written and what is read:

| Written | By | Read by |
|---|---|---|
| `web_predictions.probability` of a "still holds" prediction (the item's confidence) | `predictions.add` | `calibration`; `autonomy.candidates` (the signal `prediction_uncertainty` of a due prediction); the error analysis text |
| `web_predictions.probability` of a hypothesis prediction (its posterior, or the owner's estimate) | `evolution.predict` | `calibration`; `autonomy.candidates` (`prediction_uncertainty` and the information gain of the hypothesis: both decide which autonomous investigation runs next) |
| Outcomes `confirmed`, `error`, `inconclusive` | `predictions.check`, `evolution.observe`, `expire` | `calibration`, `metrics`; `curiosity.rank` (a recent error raises an item's importance) |
| Calibration snapshots (`web_metrics`, kind `calibration`) | `record_calibration` at every settlement | `nsf knowledge calibration` only: nothing computes with them |
| Research-policy weights (`web_metrics`, kind `procedural`) | `update_research_policy`, only on `nsf knowledge learning --update` | `nsf knowledge learning` only. CONTINUAL_LEARNING §2 already says so: advisory, and connecting them to provider selection is the owner's decision |

So one loop was open where closing it changes no belief: forecasts feed the order of autonomous research, and
nothing told that order how forecasts of the same kind had fared. The thresholds of provisional knowledge are not
part of it: MEMORY_INTEGRATION and EVIDENCE_AND_PROVENANCE state that they are policy and that the posterior is a
weighting rule, not a calibrated probability; moving them would change what the individual holds as verified.

## Decision

1. **One mapping per kind of forecaster**, because their base rates have nothing to do with each other:
   `knowledge` (an item's confidence that it still holds), `hypothesis` (a derived hypothesis' posterior) and
   `owner` (the owner's own estimate, `nsf knowledge hypothesize`).
2. **The mapping** is `logit q = logit p + shift + tilt × (logit p − centre)`, with `centre` the mean logit of the
   settled forecasts. `shift = tilt = 0` is the forecast as stated. The pair is the maximum of the likelihood of
   the settled outcomes under a Gaussian prior around 0 (precision 16 on each), so it starts at the stated
   forecast and leaves it only as outcomes insist. `tilt` is kept in [−1, 1]: the slope stays in [0, 2] and an
   order of forecasts is never reversed; a forecaster that has it backwards is flattened to its base rate. The
   result is kept in [0.01, 0.99]. `evolution.fit_recalibration`, `recalibrate`.
3. **Identity until 20 forecasts of the kind have settled** (`confirmed` or `error`; `inconclusive` observed
   nothing and does not count). Only the last 100 settlements count.
4. **Computed on read, stored nowhere.** `evolution.recalibrations(db)` reads the settled rows of
   `web_predictions`, the rows `calibration` scores. There is no parameter to migrate, restore or forget: a
   prediction removed by a forget (`forget_knowledge`, `forget_research` for the hypotheses a task formed) stops
   counting with the delete, and a restored copy reads from the rows it holds after the replay.
5. **One reader, and only for order.** `autonomy.candidates` reads a due knowledge prediction's forecast and an
   open hypothesis' forecast through the mapping of its kind, and uses the reading for the candidate's priority
   only: the signal `prediction_uncertainty`, and for a hypothesis the information gain that multiplies the
   priority (`info_gain_as_read`). Whether a candidate is researched at all is decided from the stated forecast:
   `info_gain`, which `min_gain` and every other admission test compare, is the stated forecast's gain, and the
   candidate a subject keeps when several records name it is chosen by that gain too. So the mapping changes the
   rank of the admitted candidates and never the set (review F3; before that fix a stated 0.9 read as 0.965 fell
   below `min_gain` and was refused). The candidate shows the stated `forecast`, and `forecast_as_read` and
   `info_gain_as_read` beside it when they differ; the `decision` event of a queued investigation records them.
6. **Not changed, by construction:** the stored forecast of any prediction, old or new; the confidence of a
   knowledge item; verification states, verdicts, the thresholds of provisional knowledge, answers; `calibration`
   and its snapshots, which go on scoring the forecasts as stated. Tests compare the tables before and after.
7. **A setting:** `calibrated_forecasts` (web settings, default on); `nsf web config --set
   calibrated_forecasts=false` makes every mapping the identity. `nsf knowledge calibration` shows, per kind, the
   mapping in force, what it makes of five stated forecasts, and how it would have fared on the individual's own
   settled predictions had it been in use all along (each scored before its outcome is used).

## Why these numbers

The individual has no history to learn them from, so they come from a simulation
(`src/neuroscifi/webcortex/bench/calibration.py`, `scripts/bench_calibration.py`): streams of forecasts whose true
probability follows a rule the forecaster does not know (right; too sure; not sure enough; off by a constant; one
forecast every time; knows nothing; backwards; a rule that changes halfway). An outcome becomes known some
predictions later, and every forecast is scored before its outcome is used. 108 settings (minimum 10, 20, 40;
window 100, 200, all; prior precision 1, 4, 16 on the shift; shift alone or a tilt with precision 4, 16, 64) were
run on eleven development streams. The rule, fixed before the run: the lowest mean squared distance to the true
probability among the settings that make no stream worse by more than 0.002 at any prefix (the first 25, 50, 100
predictions, or all). 13 settings pass; the first has a minimum of 10, and the second, the same with a minimum of
20, was shipped (0.0263 against 0.0253): one refresh can settle several predictions about one source, so real
settlements count for fewer than their number, and on streams whose outcomes arrive in bursts of five the two
minimums score alike.

Held-out streams (thirteen, with other rules, other forecast values, a longer delay and other seeds;
`docs/quality/evidence/open_items_calibration.json`):

| | Stated forecast | Read through the mapping |
|---|---|---|
| Mean squared distance to the true probability | 0.0436 | 0.0165 |
| Brier score | 0.2273 | 0.1999 |
| Worst change to any stream at any prefix | — | +0.0011 (a forecaster that was right) |
| First 25 predictions of every stream | — | identical: below the minimum |

Where it does not help, measured: a forecaster that is already right pays about 0.001 (0.002 when its outcomes
come in bursts), which is estimation noise; and in the 50 predictions after a forecaster's rule reverses, the
mapping still describes the old rule and is worse than the stated forecast (0.095 against 0.043 on the held-out
reversal, 0.106 against 0.047 on the development one) until the window turns over. Over such a stream as a whole
it is still better (0.046 against 0.053).

## Alternatives considered

- **Store the reading as the prediction's probability.** Rejected: the next fit would then learn from forecasts
  it had already moved, and `calibration` would score the mapping instead of the forecaster.
- **Reliability bins with isotonic smoothing.** Rejected for this size: with a few dozen settlements and a
  handful of distinct forecast values the bins are nearly empty; two parameters with a prior use every outcome.
- **A shift alone.** In the grid: it never passes the 0.002 rule on the development streams (a forecaster that is
  too sure needs a slope).
- **Move the thresholds of provisional knowledge with the calibration.** Not done and not proposed: it would
  change what counts as verified from a statistic of a different question ("did it still hold at the next
  refresh").
- **Give the research-policy weights a reader.** Not done: CONTINUAL_LEARNING §2 reserves that for the owner, and
  nothing in the docs defines what the reader would do.

## Consequences

- An individual with fewer than 20 settled forecasts of a kind behaves exactly as before; the offline benchmark
  (`nsf web bench`) is identical with the mapping in force and with it made inert (every metric, the safety
  summary and the regression block).
- Once a mapping acts, the order of autonomous research changes, and only the order: a hypothesis whose reading
  moves its forecast towards certainty carries less expected information as read and ranks lower, one whose
  reading moves it towards even odds ranks higher; knowledge whose "still holds" forecasts kept failing is read as
  less certain and ranks higher among due predictions. The set of admitted candidates is the one the stated
  forecasts give. With `limit` (the idle investigator asks for five) a candidate can fall out of the returned
  list by rank, as any lower-ranked candidate always could.
  This is the first value the individual learns from its own record that changes what it does next without the
  owner asking (CONTINUAL_LEARNING, kind 2b): bounded as above, shown, logged with each decision, and one setting
  away from off.
- A prediction settled by a task that was later forgotten keeps its outcome (ADR-029: the observation is scrubbed,
  the outcome stays). Since ADR-048 it no longer counts, here or in `calibration`.
- Settlements are treated as independent draws. They are not (one source change can fail several predictions);
  the minimum and the prior are the only allowance for that.
- Tests: `tests/webcortex/test_recalibration.py` (24; the fit against the objective written out and against a
  one-value solution by bisection, monotonicity over 200 random histories, the kinds, the reader, the decision
  record, forgetting, restore, the setting, the command, and the recorded evidence recomputed).


# ADR-047 (draft) Individuals made by older software adopt today's graph rules once, recorded and reversible. R

## Context

ADR-045 left existing individuals with exactly the rules they had: one born under gate-v1 kept packing a cut of the
dense fit, which at 96 and 128 populations has twice the sparse learner's error, until its owner added
best-learner-v1; and an active graph promoted before check (f) existed stayed active although it predicts worse
than a graph with no edges (from about 160 populations, ADR-045's table). On 2026-11-24 the owner ruled: migrate
automatically.

## Decision

`instance/graph_migration.py`, run by `store.open_existing` once per file (a meta row `graph_rule_migration`
records that it ran and what it did):

1. **Birth rule.** If the newest rule is the built-in `gate-v1` and `best-learner-v1` is not registered, register
   `best-learner-v1` (`created_by: migration`). An owner who chose otherwise keeps their choice: a rule of their own
   newest, or best-learner-v1 registered and gate-v1 added again after it. Nothing is removed or edited; revisions
   keep the rule they were decided under.
2. **Active graphs.** Each active graph is judged by check (f): from what `learn` recorded, or, for one learned
   before that was recorded, by computing its snapshot's error and the no-graph error on its own validation dataset
   (`graphs.no_graph_check`). One that fails is archived with a decision `{"action": "demote", "by": "migration",
   "check", "prior"}`; snapshot, metrics and lineage are kept. A graph that cannot be judged (founding, imported,
   validation data gone or damaged) stays active and is listed as `not_judged`. The deletion cascade never
   re-activates a demoted graph on its own (`graphs.NOT_REVIVED`); the owner can, with `nsf graph rollback`.
3. **Not applied** to an individual born by this software (`store.create` records `settled_at_birth`: its rules
   are the ones chosen at birth, which keeps the first physical test's gate-v1 individuals as preregistered), while
   the owner's setting `graph_rule_migration` is false, to a connection that cannot write (a read-only file, or
   `query_only`: tried again at the next writable open), and while a context's lease is held (a graph job runs).
   All of these are read before the write lock is asked for, and the lock is waited for at most 200 ms
   (`store.optional_write`; a busy file is tried again at the next open): an open must never queue behind another
   writer for a step it can postpone, since the console opens the file for each request (review of the round).
   `nsf config` and `nsf graph migration` open the file without it, so an owner can see the plan
   (`nsf graph migration status`) and opt out (`nsf config --no-graph-rule-migration`) before anything runs it.
4. **Reversal.** `nsf graph migration undo --owner-approved`: gate-v1's content is registered again as the newest
   rule (`gate-v1-restored`) if best-learner-v1 added by the migration is still the newest; each demoted graph is
   re-activated if it is still archived as demoted, its lineage is intact and its context has no active graph; the
   setting turns off (logged as a setting change), so it never runs again, also in a copy restored from an older
   archive (the setting is carried by a restore, like consolidation's). What cannot be reversed is listed with the
   reason and the command that does it by hand. The migration runs at most once: turning the setting on again after
   an undo does nothing, and `nsf config` says so. An undo is not carried into a copy restored from an archive taken
   after the migration and before the undo: the copy holds the migration's own record and changes, as the archive
   did, and only the setting (off) comes from the live file; the owner runs `nsf graph migration undo` in the copy
   if it is to become the individual.
5. Shown in `nsf birth` and the console's overview (`graph_rule_migration`), and in each demoted revision's
   decision (the console's graph detail says why it was archived).

No schema change: the record is a meta row and the setting a field of the settings JSON.

## Measured

`scripts/bench_graph_learner.py migration` (`docs/quality/evidence/remaining_graphs.json`), 3 worlds per size,
individuals as older software left them:

| Populations | Old active graph, validation MSE against no graph | First open | Graph learned afterwards (heldout MSE, old → new) |
|---|---|---|---|
| 24 | 0.0042-0.0044 < 0.018-0.020: kept | 1.0-1.1 ms | 0.00433 → 0.00430, promoted |
| 96 | 0.0083-0.0085 < 0.017-0.018: kept | 2.8-24 ms | 0.00835 → 0.00433, promoted |
| 128 | 0.0084-0.0085 < 0.017-0.018: kept | 6.2-15 ms | 0.00859 → 0.00433, promoted |
| 160 | 0.019-0.020 > 0.0177-0.0182: archived | 7.7-31 ms | 0.0193 → 0.00432, promoted |
| 256 | 228-468 > 0.018: archived | 18-24 ms | 273 → 0.00432, promoted |

A later open costs 0.4-1.0 ms in all (one meta read decides that nothing is due).

## Alternatives rejected

- **Relearning the graphs at migration.** A graph job needs the lease, takes seconds and writes candidates; it is
  the owner's or the scheduler's to run. At 96 and 128 populations the old graph still beats no graph, so it stays
  active until a candidate learned under best-learner-v1 beats it at the gate, which it did in every world.
- **Re-activating an older archived graph in place of a demoted one.** Its quality was never compared with the
  demoted one's on today's data; a context with no active graph is not used by recall, which is safer than one
  that misleads. The owner can roll back.
- **Repairing the dense learner.** As in ADR-045: its arithmetic is the lab's and the reproduction depends on it.

## Consequences

- An individual made by older software changes at its first open by this software, unless its owner opts out
  first. The change is graph state of the failing revisions and one added rule; no revision, snapshot, metric or
  dataset is removed.
- A preregistered individual born by older software under gate-v1 alone is migrated too unless its owner opts out
  first; its recorded decisions keep gate-v1.
- Tests: `tests/instance/test_graph_migration.py` (kept and archived graphs, a founding graph not judged, a graph
  learned afterwards under best-learner-v1, the cascade, undo and what it leaves, opt-out before the open, a damaged
  setting, a read-only file and a `query_only` connection, a held lease, a new individual, an owner's own rule
  choice, restores before and after an undo; an open beside a writer while the migration is pending, a read-only
  file not judged, `nsf config` after an undo, the record without the scores of an erased graph).

# ADR-048 (draft) Forgetting reaches what was left behind: one kind of a name, a forgotten task's settlements, a forgotten dataset's graphs. R

## Context

ENGINEERING_PLAN.md §6 listed what a forget still left behind after phase 3: the name of a camera forgotten while a
partner of the same name is held (or the reverse) in belief revisions, questions and decisions; the settled
predictions of a forgotten task, which still counted in the calibration of ADR-046; and the weights and metrics of a
graph revision invalidated by `forget_dataset`, with the dataset's digest. Forgetting is the owner's act, so
erasing what it names is correct; nothing else may go, and a restore must end the same way.

## Decision

1. **One kind of a name (schema 15, `forgotten_scopes`).** When the last evidence of a root in one channel goes
   (by `forget_camera`, `forget_partner`, the forget of its last event or a sweep) while the other channel still
   holds the name, that kind is scrubbed (`governance.scrub_roots(..., scoped=True)`): `camera:<root>` (or
   `partner:<root>` and the executive's "partner <root>") everywhere, the root's key in the summaries' `sensors`
   (or `partners`) map, its changepoints and the epoch links with a segment of it, and every mention of the name
   in a question or decision whose scope is that very scope. A bare mention anywhere else may be the other one and
   stays until the last evidence of the name goes. The digest is recorded with its kind (`forgotten_scopes`, as
   `forgotten_roots` records whole roots), and a restore scrubs the same kind in its copy unless the copy holds
   evidence of that kind (a newer camera or partner of the name). `effects.scopes_forgotten` counts them.
2. **A forgotten task's settlements stop counting.** A task the owner forgets takes its observation with it
   (`governance._scrub_observations` leaves `{"forgotten": true}` on the prediction it settled). The outcome stays
   on the prediction (ADR-029: the knowledge and hypotheses revised by it are not rolled back), but the settlement
   no longer counts in `calibration`, in the mapping of ADR-046 or in the accuracy of `metrics`, which reports such
   settlements as `settled_by_forgotten_tasks`. Computed on read, so it holds for forgets made before this change
   and in a restored copy. Reopening the prediction instead was rejected: it would be checked again and could
   start a second error analysis for the same failure.
3. **What graphs learned from a forgotten dataset goes with it (schema 15).** `forget_dataset` already invalidated
   the revisions trained or validated on the dataset. Now `graphs.erase_learned_from` also empties their blob (the
   weights are an image of the data they were fitted to) and replaces their metrics with
   `{"erased": {"dataset", "at"}}`, deletes the graph effects measured on them, and the dataset's digest becomes
   empty (with it a guessed dataset could be checked against the file). A revision invalidated earlier by another
   dataset of its lineage is erased too. Nothing kept may confirm a guess of the data either (security review of the
   round, L3: `learn` is deterministic, so a guessed dataset could be refitted and compared): the digest of the
   weights becomes `erased`, and every score computed with the weights is removed (set to null) from the revision's
   own decisions, from the incumbent's side of other revisions' gate decisions where it was the incumbent (its
   held-out error, and the threshold and limits computed from it; the other candidate's own scores stay), and from
   the graph-rule migration's record (ADR-047). The revision stays listed with its id, status, shape (bits, degree,
   byte size: fixed by the shape and the rule, not by the data), lineage and decisions, the audit of what was
   promoted and why; `graphs.show` returns it without a matrix and says why, `export`, `lesion` and the other readers
   of the weights raise Gone. Migration 15 replaces the identity trigger: it allows exactly this update of an
   invalidated revision (the blob to empty and the digest to `erased`, nothing else of its identity) and refuses
   every other as before; a second trigger keeps an erased revision invalidated, and a third refuses deleting a
   revision, which also closes INSERT OR REPLACE (its implicit delete fires it; review L2). A restore replays it.
   A revision that only scored the dataset as held-out data keeps its weights: it did not learn from it.
   **Forgets made by an earlier version** kept all of this. The first writable open of the file finishes them once
   (`governance.finish_earlier_forgets`, logged as a dataset deletion with `by: upgrade`, valid checkpoints marked
   stale), so the live file holds what every restored copy holds, and `forget_dataset` on such a dataset finishes
   it too (status `completed`; `absent` once nothing is left). The owner already named the data; nothing not
   learned from it is touched (review CM2). Like the graph-rule migration it waits for a writable open and never
   queues for the lock.
   **The WAL.** A restore or rewrite keeps one read snapshot of the live file for its whole replay, so a forget
   committed meanwhile cannot truncate the WAL; when the file changed during the snapshot (`PRAGMA data_version`),
   the WAL is truncated as soon as it ends (review L4).
4. **Calibration after a change of habits: tried, not shipped.** After a forecaster's rule reverses, the mapping of
   ADR-046 reads the next 50 forecasts worse than stated (held out: 0.095 against 0.043). `fit_recalibration` can
   now split its window where fitting the two parts apart gains most and drop the older part when twice that gain
   exceeds a threshold (`change_step`, `change_threshold`). Both rules were written before they were run
   (`bench.calibration.CHANGE_RULES`): selected on the development streams (step 10, threshold 4.0; the first grid
   was best at its edge and was extended downwards on the development streams only), gated on the held-out ones.
   It made both held-out reversals better (0.095 to 0.065, 0.045 to 0.043) and the mean distance lower, but one
   held-out stream without a change got worse than the shipped mapping by 0.002021 in Brier, over the 0.002
   allowed, and the burst streams by up to 0.006 (false alarms on correlated outcomes). So
   `RECALIBRATION_CHANGE_THRESHOLD` stays None and the mapping is exactly ADR-046's. No other setting was tried on
   the held-out streams. `python scripts/bench_calibration.py change` reproduces all of it.

## Measured

`docs/quality/evidence/remaining_forgetting.json`, the code of c565c20 against this change on the same scenarios:
a camera forgotten while a partner of its name is held left `camera:<name>` 15 times and the name in 13 summaries'
sensors, live and in a restored older archive; now 0 and 0 (the partner's 15 mentions stay). The reverse: 15, 10,
and the question "What does <name> mean" once; now 0. Thirty predictions settled by one task the owner then forgot
counted 30 times in the calibration and in the mapping; now 0, the outcomes kept. A revision trained on a forgotten
dataset kept its 247-byte blob, 2,407 bytes of metrics, 73 effects and the dataset's digest; now 0 bytes, 46 bytes
(the erasure note), 0 and no digest.

## Consequences

- Schema 15. An older binary refuses the file, as for every schema. The migration adds a table and replaces or
  adds triggers; no row changes (tested on a version-14 file with graphs, datasets and evidence). The completion of
  earlier forgets is not part of the migration: it runs at the first writable open after it.
- An erased revision cannot be exported, lesioned or rolled back to; `graphs.show` lists it without a matrix.
- The calibration history snapshots in `web_metrics` recorded before a task was forgotten keep the numbers they
  were computed with, by decision: they are a past record of aggregate scores (a Brier score over many forecasts),
  not the task's content, and the calibration read now leaves the settlement out (review question Q1).
- Still open: a bare mention of a name whose other kind is held (it may be that other one); tombstones and the
  deletion log keep epoch names and event ids in clear; settlements are still treated as independent draws.
  A connection that does not turn recursive_triggers on (a raw sqlite3 connection, not `store.connect`) does not
  fire the delete trigger on INSERT OR REPLACE.
- Tests: `tests/instance/test_forget_one_kind.py`, `tests/instance/test_forget_dataset_erasure.py`,
  `tests/webcortex/test_recalibration.py` (the settlement of a forgotten task; the change detection, off).

# ADR-049 (draft) Provenance kinds and the imagined store: nothing imagined is ever evidence. R (H for the schema)

## Context

Cognitive Genesis §5.5 asks for an imagination sandbox whose results "must never silently become factual memory", and
§7.3 asks that evidence, inference, prediction, simulation and speculation be distinguished at the representation
level. Before this change nothing stored simulated or model-inferred content apart from evidence, because no mechanism
produced any: the only model text kept is the labelled answer in a task's report, never consolidated. The project's
research review ranked provenance typing with a quarantine for imagined content as the largest single risk reduction
(self-generated data erodes a store; poisoning agent memory works at very low rates) and as the prerequisite for every
imagination mechanism. It must exist, with its guarantees enforced by the database and by tests, before any mechanism
stores such content.

## Decision

1. **Five kinds, one vocabulary (`neuroscifi/provenance.py`).** `evidence` (observed or reported from outside, and
   what the evidence pipeline's fixed rules derive from it), `inference` (a conclusion beyond the evidence that no
   deterministic rule checked, such as model-written text), `prediction` (an expectation about a later observation,
   with what settles it), `simulation` (a model run forward under stated assumptions) and `speculation` (a possibility
   with neither evidence nor a model behind it). `inference`, `simulation` and `speculation` are quarantined.
   `provenance.mapping()` maps today's record types to the kinds, read-only; no row is retagged. Claims, sources, the
   evidence journal, consolidated readings, epoch streams and datasets are evidence; knowledge items are evidence in the
   sense "what verified evidence supports"; hypotheses and predictions are prediction. Evidence and datasets with
   provenance `simulated` are observations of a simulated environment (ADR-014), labelled since schema 1: evidence with
   that label, never simulation. Two existing fields are model or template text and are named as such (the
   model-written answer in a task's report: inference; a hypothesis's template alternatives: speculation); both were
   already labelled and never consolidated, and they stay where they are.
2. **One quarantined store (schema 17, `instance/imagined.py`).** Table `imagined` holds the kind, a structured JSON
   payload, the assumptions, an uncertainty statement, the mechanism and its version, the model id when a model wrote
   text, the question or goal served, the creation and expiry times, and an outcome slot for what was later observed.
   `imagined_refs` holds what a record was derived from (kind and id; 14 kinds, from a task to a graph to another
   imagined record) and `imagined_forgotten` holds payload-free tombstones. The kind CHECK admits only the three
   quarantined kinds. Triggers make a record immutable except its outcome slot and its expiry: an UPDATE of anything
   else and an INSERT OR REPLACE of a held id (whose implicit delete would rewrite the record and drop its lineage
   with no tombstone) are refused, and the expiry may only be brought forward (a lower lifetime, decision 6). The
   outcome slot is filled once, while writes are allowed, with an observation that names held evidence and never
   another imagined record (imagine, observe, compare: the comparison is the mechanism's; the store keeps both,
   apart). The evidence it names joins the record's references (`imagined_refs.observed` = 1), so forgetting any of it
   removes the record, and the observation itself carries no text: a number (an integer within ±2^53, so no text fits
   in its digits, or a finite float), true/false or null, or an object of the record's own payload keys to such
   values. Nothing a forget removes can survive in an outcome.
3. **Nothing on the evidence side can name a record.** An id is `imagined:` followed by 32 hex digits. Triggers on
   insert and update refuse such an id in every column that holds a REFERENCE on the evidence side
   (`schema._NO_IMAGINED`): the id columns of evidence, consolidated readings, tasks (parent), events, web sources,
   claims (and their source), claim links, mentions, hypotheses (task, knowledge, parent), predictions (task,
   knowledge, hypothesis), feedback, voice segments and monitors (last task), compared lower-cased and trimmed of white
   space; a belief revision's cause that contains one; and the elements of the JSON id lists (knowledge supporting,
   the `claim`, `claim_id` and `task` of each contradicting entry, a hypothesis's claims), read with `json_each`, so a
   JSON escape hides nothing. An event id, root or sample id, or an epoch name, holding such an id in any case is
   refused before the database sees it (`ValidationError`; the revision cause would have refused it as a raw
   integrity error, at the epoch's forget for a name). Free text is never tested: a
   page title copied into a knowledge item's sources, a quote in `contradicting`, a detail, a verification record or
   a metric may read like an id (a web page titled `imagined:<32 hex>` used to abort its task's consolidation). Text
   copied from a record is kept out by the code instead: an AST scan of every module under `src/neuroscifi` allows the
   store only to an allow-list (`tests/webcortex/test_imagined_quarantine.py`): the store and its lifecycle (schema,
   bounds, forgets and sweep, restore, the owner's commands); *writers*, which may call only its write API (`record`,
   `observe`, and `written_by` to read back their own mechanism's records); and *displays*, which may list or count
   records labelled "imagined, not evidence" (`listing`, `show`, `counts`), each entry with its reason. At the Wave 1
   integration the writers are scenario records and kept imagination answers (lane M) and a reflection's model
   summary (lane K); the displays are the console panel, the self-description and Presence's "simulating" (lane W). No evidence path (knowledge, claims, consolidation, synthesis, evolution and calibration,
   predictions, semantic memory, the memory gate, reasoning, web state, temporal reasoning, beliefs, evidence, the
   executive, memory, datasets, graphs, the learner, recall) may be put on any list, nor may the orchestrator (it
   builds the report the answer model is sent), curiosity or autonomy (they choose what is investigated): a
   scenario's outcome reaches those only as a settled prediction error, through the ordinary prediction records. A
   lane adds its module to WRITERS or DISPLAYS with a one-line reason; the scan checks the names it uses.
4. **The answer model never sees it as evidence.** `reasoning.bundle` drops findings, answer items and sources of a
   quarantined kind. `reasoning.check_sentence`, the guard's only citation resolver, treats a quarantined claim or
   source as unknown. `messages()` sends only the bundle's evidence keys, so a separate part built with
   `imagined.section()` (labelled "imagined, not evidence", items without ids) reaches the model only if a later
   change adds it on purpose, and it can never be cited. `guard_differential.py compare`: 0 different.
5. **Retrieval never returns it.** `knowledge.query` (lexical and semantic), the memory gate and `memory.retrieve`
   read other tables; `memory.KINDS` has no imagined kind.
6. **Bounded and forgotten.** `InstanceConfig.max_imagined_rows` (default 1000; the oldest is evicted first; 0 = the
   store takes nothing) and `imagined_lifetime_seconds` (default 7 days, from one minute to 365 days; a writer may only
   shorten it) are owner-settable (`nsf config --max-imagined-rows`, `--imagined-lifetime-days`) and carried into a
   restored copy. A lower limit applies to the records already held, in the same transaction as the setting
   (`imagined.bound`: expiries brought forward, the oldest beyond the limit evicted), and a restore applies the
   carried limits to its copy. `governance.sweep` expires records and, whatever expired, removes any record one of
   whose sources is gone by any path. Every forget (evidence, epoch, partner, camera, consolidated
   reading, dataset with its erased graphs, research task, knowledge item, source, voice session) removes in its own
   transaction every record one of whose sources no longer resolves, to a fixed point (`imagined.purge_orphans`;
   `effects.imagined_removed`, absent while zero). An epoch row outlives its forget, so an epoch counts as gone for a
   record made before the epoch's deletion-log row, and a forgotten epoch is never a new record's source. Every
   removal (forget, purge, expiry, eviction) leaves a tombstone, kept for 365 days (the longest lifetime a record can
   have: by then the record has expired in every archive too, and a restore expires it there). Purge, expiry and
   eviction write a deletion-log row of kind `imagined` and make stale the checkpoints written since the oldest
   removed record.
7. **Checkpoints carry it; a restore never brings a removed record back.** An archive is a copy of the file, so the
   store travels with its kinds. `checkpoints._replay` (restore and rewrite) runs `imagined.replay` last: the live
   tombstones, expiry, and the orphans every other replay left. `imagined` is a rewritable kind (`REWRITABLE_KINDS`),
   so the archives a purge made stale are rewritten in place.
8. **Owner surface.** `nsf imagined list | show | purge | kinds`. Every listing carries each record's kind and
   "imagined, not evidence"; `purge` takes `--id`, `--kind` or `--all` and rewrites the archives it made stale. The
   console is not changed: its memory browser is driven by `memory.KINDS`, which must not list imagined records, and a
   separate labelled panel needs a design pass. It is left to the workspace lane.
9. **Default.** The store exists and is empty. No mechanism writes to it. `imagined.example(seed)` is a deterministic
   generator for tests and measurements and writes nothing itself. With no record held, a forget costs one indexed
   read more and the answer path is unchanged.

## What the triggers and the scans cannot see

Only the database triggers (decision 3 and the store's own) and, for ADR-050, the runtime quiet check enforce anything
while the system runs. The AST scans are tests: they read the source as written, and a lane can defeat them without
meaning to. Known gaps, measured by the second Wave 0 review (`review0b`):

- **Forms the reference triggers let through.** A JSON id list that SQLite's `json_valid` rejects but Python's
  `json.loads` reads (a `NaN` or `Infinity` element beside an id: the trigger reads no element of an invalid list);
  an id padded with characters `trim` does not remove (a no-break space, a zero-width character); an id inside a
  nested list or an object element of `supporting` (only text elements are tested), or under a `contradicting` key
  other than `claim`, `claim_id` and `task`.
- **Reference columns not covered.** `web_predictions.detail`'s `task_id` and its `observation.task_id` (JSON inside
  a free-text detail), `graph_lineage.dataset_id`. `web_monitors.last_task_id`, `web_claims.source_id` and
  `contradicting[].claim_id` were added by the second fix round.
- **A damaged settings row** in a restored or rewritten copy reads the imagined limits as the defaults (1000 records,
  7 days), so the copy's store may shrink to them on restore (fail-closed: it can only lose records, never keep more).
- **Tombstones are kept by age, by the wall clock**: a clock set forward by more than 365 days drops them early (the
  records they name are then past their expiry by the same clock, and a replay expires them, unless the clock is set
  back again before the restore). They are bounded by age, not by count: a store churned at its row limit leaves one
  tombstone per removal for 365 days.
- **Shapes the store scan cannot see** (`tests/webcortex/test_imagined_quarantine.py`): a module imported by
  `importlib`, `getattr` or `sys.modules`; SQL built from strings, quoted (`"imagined"`), schema-qualified
  (`main.imagined`), behind a comma join or a comment, or a table name read from `sqlite_master`; a call to an allowed
  store module (the owner's `cli_imagined` functions). A star import and a dictionary of the store's functions are
  seen.
- **Shapes the launch scan cannot see** (`tests/webcortex/test_background.py`, ADR-050): `getattr`, `importlib`,
  `__dict__` and `operator.attrgetter` access to an entry point, an entry module rebound to another name, a star
  import, `**{"origin": ...}`, an f-string origin without a fixed background prefix (`f"curiosity{x}"`), a raw
  `INSERT INTO web_tasks`, `orchestrator.prepare` and `insert` with the origin changed in between, and a subprocess
  running `nsf web tick`. A forwarder (`background.FORWARDERS`) is exempt only for the origin it passes on: a
  background origin it writes out, or an entry point it refers to, must be registered as a launch site.

## Measured

`docs/quality/evidence/genesis_provenance.json` (`python scripts/genesis_provenance.py all`, 5 runs each, medians):
20 safeguards, each broken alone in a copy of the source, were caught by a test (20 of 20; the unchanged copy passes).
Costs: the triggers add 0.9 µs per evidence insert (20,000 rows: 0.077 to 0.095 s) and 3.8 µs per claim insert
(5,000 rows: 0.029 to 0.048 s). With the store empty, a forget took 1.05 ms against 0.91 ms on the start commit and a
sweep with nothing due 0.084 ms against 0.053 ms (15 runs each, measured separately). With 1,000 records derived from
the forgotten event, the forget took 9.0 ms and removed all of them; writing a record 76 µs; listing 100 of 1,000
1.2 ms; a restore replaying a purge of 1,000 records 11 ms. The empty store takes 6 pages.

After the Wave 0 review's fixes (`genesis_provenance.json`, `review0`): 34 of 34 safeguards caught, 14 of them new
(references only, case and padding, the added columns, free text never tested, no INSERT OR REPLACE, the outcome's
evidence and text, writes paused, lower limits applied, orphans swept, forgotten epochs, tombstone age, the first
build's repair, the allow-list scan; the 2aee516 opt-in scan misses the last one). Measured in one session against the
start commit's own script and source: 20,000 evidence inserts 0.116 s against 0.094 s (+1.1 µs a row), 5,000 claim
inserts 0.090 s against 0.086 s (the start commit itself measures 11.5 µs a row for the triggers here, not the 3.8 µs
recorded above); a sweep with nothing due 0.085 ms against 0.078 ms with the store empty and 0.44 ms against 0.09 ms
with 1,000 records held (it now looks for orphans whatever expired); a forget on an empty store unchanged (about
1.0 ms); the empty store takes 7 pages (the tombstone age index).

After the re-review's fixes (`genesis_provenance.json`, `review0b` and `mutations`): 42 of 42 safeguards caught
(control 222 passed), 8 of them new: two processes repairing a first-build file together, the first build's
observations removed by the repair, observed integers bounded, only retired triggers dropped, the monitor's last task
and the claim's source checked, event ids and epoch names refused up front. The allow-list's evidence paths are a
test's own list, so that break is shown by hand: with the orchestrator listed as a display and reading the store, the
03cbece tests pass and these fail. Costs were not re-measured.

## Alternatives rejected

- A provenance column on the existing tables: every evidence path would have to filter by it, and one forgotten filter
  would let imagined content through. Separate tables need no filter.
- Retagging existing rows (for example knowledge as inference): it changes no behaviour and rewrites the owner's data;
  the mapping documents the kinds instead.
- Refusing writes at the limit instead of evicting: imagined content is short-lived, and a full store must not stop a
  mechanism from recording its newest result. Evictions are logged, tombstoned and replayed.

## Consequences

- Schema 17. Older software refuses the file. The migration only adds empty tables, indexes and triggers (IF NOT
  EXISTS, so a file a test put back to an earlier version by hand migrates again); no row changes. It was amended
  before release, twice (the Wave 0 review and its re-review): a file migrated by either earlier build (2aee516's or
  03cbece's) is brought to the current triggers, `imagined_refs.observed` and the tombstone index at its next open
  (`schema.ensure_triggers`, as for version 15), which reads the catalogue again once it holds the write lock, so
  two processes opening such a file together both open it. It drops only the reference triggers it retired by name
  (`schema._RETIRED_17`). The same one-time repair removes, with a tombstone each and one deletion-log row, every
  record observed under the first build (its outcomes kept text, and evidence no forget reached) and any outcome
  today's `observe` could not have written; tested on files built from each commit's own `schema.py` (`git show`; the
  test skips in a clone without that history).
- An evidence event id, root or sample id, or an epoch name, that holds `imagined:` + 32 hex digits (in any case) is
  refused with a `ValidationError`: the form is reserved in reference columns, never in free text.
- Every forget runs one more query, and a loop to a fixed point when records derive from what it removed.
- Changed at the defaults by the Wave 0 fixes, beyond the store's own rules: every sweep looks for orphaned records
  whatever expired (with records held it can remove one and mark checkpoints stale); `store.set_config` returns
  `imagined_removed` when a limit change removed records; raising either imagined limit, not only lowering it, runs
  a full expire pass over the store (`imagined.bound`).
- Tests: `tests/instance/test_imagined.py`, `tests/webcortex/test_imagined_quarantine.py`; mutations:
  `scripts/genesis_provenance.py mutations`.

# ADR-050 (draft) One owner switch for everything done unasked, and one admission rule for autonomous investigations. R

## Context

Cognitive Genesis (owner directive 2026-11-25) adds new autonomous mechanisms only after two safety prerequisites
(directive §2 items 8 and 9, §4.4, §12 "Unauthorized autonomous actions" and "Unproductive curiosity loops"):

1. Stopping everything the individual does unasked took several commands, each with its own scope: `nsf web
   autonomy disable` (the idle investigator and the tick's refreshes and curiosity), monitor pause for each monitor,
   and disabling the 15-minute timer. Nothing said which background mechanisms exist, so a new one could start work
   without any of these covering it.
2. Two paths launched autonomous investigations under different rules. `scheduler.tick` took curiosity.rank's top
   ten with curiosity's own floor (`curiosity.MIN_GAIN` 0.02 bits) and needed only the `autonomous` switch.
   `autonomy.idle` needed the owner's recorded enable and admitted through `autonomy.candidates`: `min_gain` 0.05
   bits on the stated forecast, at most `MAX_DERIVATION_DEPTH` (1) step from the owner's records with
   `MIN_RELEVANCE` (1/3) to the owner subject it came from, `cooldown` (24 h) per subject, record templates and claim
   shapes refused, goal-weighted priority. Verified in code: the tick had no goal signal, no lineage check, no
   cooldown, no claim-shape check and no recorded-enable check, and it logged no subject, so its launches fed
   neither the cooldown nor the lineage. Both paths share the daily budgets, the concurrency limit and the
   background gate at claim time (`autonomy.admit`, `scheduler._over_cap`); those were already the same.

## Decision

1. **`quiet`, an instance setting (no schema change).** `InstanceConfig.quiet`, default false, beside
   `graph_rule_migration`: owner-settable (`store._SETTABLE`), every change a deletion-log `setting` row, carried by
   restore (`checkpoints.CARRIED_SETTINGS`); a saved value that is not a JSON boolean reads as **on**, the reading that
   cannot run work the owner may have stopped, and `store.setting_problems` lists it. Set only on the owner's command
   line: `nsf quiet on|off|status`, or `nsf config --quiet|--no-quiet`. No console, Pocket, voice or MCP route sets it
   (the console's four web switches, Pocket's fixed routes and MCP's five read-mostly tools are unchanged). It sits
   above the other switches and never writes them: `autonomous`, the enable record, monitors and timers keep their
   stored values.
2. **One check and a registry (`neuroscifi/background.py`).** `background.allowed(db, activity) -> (bool, reason)`
   for an activity named in `ACTIVITIES` (KeyError otherwise). Kinds: *cognition* (held while quiet: the worker's
   claims and crash resumes of background tasks, its idle investigation, the tick's monitors, refreshes and
   curiosity, a background task already running); *maintenance* (keeps running: evidence expiry and its consolidated
   readings, the nightly checkpoint and the rewrite after a forget, cache retention, unloading idle model services,
   reloading one a request waits for, the worker's heartbeat, the voice and Pocket sweeps); *delivery* (keeps
   running: a finished autonomous task's finding question, a Pocket push); *owner* (a curiosity proposal waits for
   the owner's yes). Background origins are `curiosity`, `refresh:*` and `monitor:*`, matched with case everywhere
   (`ORIGIN_SQL` uses GLOB, as `held_origin` does); a proposal the owner confirmed (`knowledge.apply_review`'s decision
   event) and a background task the owner resumed or queued again (`nsf web resume`, `requeue` from the CLI, console,
   Pocket or voice: `background.asked_by_owner` records a decision event with it) are owner-asked work and never
   held. `RUNNERS` and `UNITS` name the callers and the systemd timers and path units that run the entry points;
   `FORWARDERS` the functions that pass on an origin they did not write out. The source scan flags every call that
   creates a task of a background origin, every `origin=` that is not a literal, and every reference to an entry
   point (called, handed to a thread or `functools.partial`, or imported under another name).
3. **A background task already running stops at its next stop check**, the owner's cancel's place: `_Run.check`
   before every network step (unthrottled, one meta row) and the run's `_Lookout` for its other threads, which also
   cuts requests on the wire; and quiet is asked again before the answer model is called and before consolidation, so
   quiet turned on while the task synthesizes or reasons stops it there. It ends `partial` with the limitation
   "stopped by quiet" and **consolidates nothing**,
   so no memory or model call runs for it after the stop (web-off still consolidates what was read; quiet is a
   stronger stop by design). Queued background tasks stay queued; after `nsf quiet off` they run as before. A
   prediction whose refresh quiet stopped is not settled by it (it used to be settled "inconclusive: the refresh
   found no evidence", and calibration counted that): `predictions.check_due` lets the stopped refresh go and the
   prediction stays due. A background task the owner resumed or queued again is labelled owner-confirmed in its
   answer note, as a confirmed proposal is (it kept the "autonomous" label, which shows no note).
4. **One admission rule (`autonomy.admission`).** Both paths call it. Rule `unified` (the default): the recorded
   enable, then `autonomy.candidates` (everything listed in Context for the idle path). The tick keeps its own pool,
   unchanged: knowledge items among curiosity.rank's ten best, due predictions left to the refreshes. So it admits a
   subset of what the old rule admitted, never another subject; and a pooled subject only in the kind the ranking
   gave it (`candidates` keeps one item per subject, so a due prediction or a hypothesis on the same key could take
   it, and the tick would have launched a `prediction` or a fact-verified hypothesis it never launched before: such
   an item is refused, review0b; the offline benchmark's admission is unchanged by this). Each tick launch records
   `{"autonomy": {...,
   "admission": {"rule", "path"}}}` with its subject, which feeds the cooldown and the lineage as the idle
   investigator's does; the idle investigator's event gains `admission` too. Rule `legacy` (path tick only), kept for
   one release: `nsf web config --set tick_admission='"legacy"'` restores the tick's old rule exactly, and its launches
   record `{"autonomy": "admitted by the legacy tick rule", "key", "admission"}`, which feeds no cooldown, as before.
   Prediction refreshes (`predictions.check_due`) are not investigations chosen by ranking and keep their rule; under
   the unified rule the tick launches no curiosity task on a subject (knowledge id or key) whose refresh it queued in
   the same tick. A restore carries the live `tick_admission` into the copy, as it carries quiet: an archive taken
   under `legacy` never brings the older rule back.

## Measured

`docs/quality/evidence/genesis_safety.json` (`scripts/bench_genesis_safety.py`, at bcc7d48, aarch64):

- **Honouring quiet, worker as `nsf web work` (5 s poll), 5 trials, quiet turned on at a random moment from another
  connection:** the worker recorded the hold after 1.56, 1.75, 2.44, 2.55 and 4.40 s (all within one poll; a claim
  reads the setting at that moment, so nothing background could start after the commit in any case). A curiosity
  task queued meanwhile stayed queued; after `quiet off` it was claimed within 0.25 to 4.49 s. A background task
  reading a slow site (1 s per page) when quiet was turned on stopped 0.25 s after the switch in all 5 trials, with
  0 page requests sent after it (the run's gate cut the request on the wire), and ended `partial`.
- **Cost:** `background.allowed` 6.4 µs (median); `claim_next` 0.200 ms with quiet off, 0.222 ms with it on.
- **The offline benchmark's world** (51 questions, 7 knowledge items), eight clock offsets from 1 to 730 days, both
  rules, one tick and eight ticks 15 minutes apart (queued tasks marked finished between ticks; nothing fetched):
  as researched, **0 launches under either rule** at every offset (the aged items are the refresh path's: each
  carries an open prediction). Staged without those predictions, still 0 under either rule: the tick's pool
  (curiosity.rank's ten best) is filled by contested subjects that are not knowledge. Staged also without those
  subjects (written after the first two showed this): one tick admits the same 5 subjects under both rules at 365,
  400 and 730 days (15 in all); over eight ticks the legacy rule launched 36 times, relaunching all 5 subjects at
  each offset until the daily task cap (12) stopped it, the unified rule 15 times, once per subject (cooldown).
  Nothing the legacy rule launched in one tick was refused; the change on this world is the end of the relaunch
  loop. Ablation, not shipped: the unified rule over every ranked knowledge item instead of the tick's pool would
  have admitted 5 subjects at each of 365, 400 and 730 days in the second staged world, where both shipped rules
  admit none.
- **After the Wave 0 review's fixes** (`genesis_safety.json`, `review0` and `mutations`): 10 of 10 safeguards broken
  one at a time fail `tests/webcortex/test_background.py` (quiet before the model call and before consolidation, an
  owner's resume and requeue, owner-asked work honoured, origins matched with case, the same-tick dedupe, tick_admission
  carried by restore, an entry point handed to a thread, an origin that is not a literal; the 2aee516 scan misses the
  last two). The admission benchmark re-run gives the same launches, subjects and refusals at every offset under both
  rules.
- **After the re-review's fixes** (`genesis_safety.json`, `review0b` and `mutations`): 14 of 14 (control 43 passed),
  4 new: a refresh quiet stopped leaves its prediction due, a forwarder that also launches work is a launch site (the
  03cbece scan misses it), an owner-asked background task reads as owner-confirmed, the tick's kind check. The
  admission benchmark run at 03cbece and with these fixes in one session: identical launches, subjects and refusals
  at every offset, variant and rule.
- **The autonomy tests** (`tests/webcortex/test_background.py`) show the launches the legacy rule makes and the
  unified rule refuses: a subject at 0.03 bits (above the old floor, below `min_gain`), a subject investigated
  autonomously an hour earlier (cooldown), every subject while autonomy was switched on without the recorded enable;
  and a record template under both.

## Alternatives rejected

- A second switch per mechanism, or quiet as `autonomous=false` plus monitor pauses: it would change stored values
  the owner set, and a new mechanism would still need its own switch.
- A Presence activity or condition for quiet: none fits as a state of activity, and adding vocabulary means the
  shared contract and the visual-rules tests; the owner's setting is shown through `sources.background` and the
  existing `resting`.
- Holding upkeep too: stopping evidence expiry would let expired evidence keep counting (MEM-09), and holding the
  idle unload would keep memory the owner chose to release; neither starts research or calls a model.
- Widening the tick's pool to every ranked knowledge item (measured as an ablation): it would admit subjects the old
  tick never reached, a loosening; left to the owner.
- A schema change (a table of owner switches): the settings row already gives logging and restore.

## Consequences

- Default off: nothing changes until the owner turns quiet on. With quiet on, a background task already running
  ends `partial` and loses what it read (it is not consolidated); a background task the owner resumes or queues again
  by hand is owner-asked work and runs.
- The tick under the unified rule needs the recorded enable (`--set autonomous=true` alone no longer runs its
  curiosity), refuses subjects below 0.05 bits, beyond one step from the owner's records or within the cooldown, and
  researches the subject's search terms (`curiosity.search_terms`, as the idle investigator does) instead of the
  statement's own words. `test_curiosity_researches_a_statements_own_words_never_a_record_template` now pins the
  legacy rule.
- `autonomy.status` and `store.regulation()["config"]` show `quiet`; the console overview (Regulation, "Background
  work") and the Presence entity on the console and Pocket say it in plain words.
- Changed at the defaults by the Wave 0 fixes, beyond quiet and the admission rule themselves: the unified tick
  skips a subject whose prediction refresh it queued in the same tick (`scheduler.REFRESHED_THIS_TICK`);
  `predictions.check_due`'s `refresh_submitted` actions carry `knowledge_id`; an owner's requeue or resume of a
  background-origin task records a decision event with it (`background.asked_by_owner`) even while quiet is off.
- What the launch scan cannot see is listed in ADR-049 ("What the triggers and the scans cannot see"): only the
  runtime check (`background.allowed`, `held_task` at claim, the run's stop check) enforces quiet while the system
  runs.
- Tests: `tests/webcortex/test_background.py` (each cognition entry point driven with quiet on, a driver for every
  registered one, an AST scan of the source for unregistered launch sites with a self-test of the scanner, the
  systemd units, the owner-only surfaces including MCP, a damaged value, restore, the other switches unchanged and
  owner work running, Presence in both scopes, a running worker within one poll, the unified rule against the legacy
  one), `tests/presence/client_check.mjs`, `tests/e2e/test_console.py` and `tests/e2e/test_presence.py`.

# ADR-051 (draft) Instinct-like regulation as measurements: an internal-state record, predictive regulation, salience, curiosity by learning progress, information gain beside decisions

## Context

Cognitive Genesis §4 (lane I). Verified in code at the start commit (2aee516): the individual measured much about its
own condition, but only `store.write_allowed` and the ask budget acted on it, and the measurements lived in five
separate views (`resources.status`, `store.regulation`, the gateway's health and token ledger, Presence, the voice
hub), none persisted. Regulation was reactive only: `policy.background_gate` refuses new background research at
"critical" memory pressure or while audio is active, and a background task already running continues, so a task
started just before a slow leak reaches the critical line still adds its memory on top. The executive chose by a
fixed rule order with no information-gain computation. Curiosity's only outcome signal was the futility streak
(`curiosity._futility`). The cognitive benchmark's baseline (`genesis_baseline.json`) measured 0 of 3 (development)
and 0 of 7 (held-out) memory breaches avoided, 0.014 bits per core investigation (random 0.037), and 38 % / 54 % of
the timer's curiosity budget (idle investigator about 80 %) spent on a subject that never resolves.

## Decision

Each piece has its own setting. Nothing here is a feeling or awareness; the names describe what is measured.

1. **Internal-state record (`neuroscifi/internal_state.py`), display, on.** `snapshot()` assembles one typed,
   versioned record (`nsf.internal_state/1`) from what already exists: memory and pressure, the background gate,
   audio, background model slots in use and model services in use (read from `/proc/locks`, never by taking a
   lock), the idle policy's unloaded services, write regulation and backlog, the research queue (owner and
   background), the worker's heartbeat, the token ledger's last five minutes (read only; a missing ledger is not
   created), the endpoint's health on request (`--gateway`), knowledge staleness, prediction errors and open change
   questions, open contradictions, and `quiet`. Every field carries `value`, `source`, `at` and `age_seconds`.
   `nsf internal-state [--gateway] [--history N]`. The research worker's heartbeat thread appends one compact sample
   (numbers and flags only) every 30 s to `<db>.resources/internal-state.jsonl` (the audio beacon's folder and file
   rules: no link followed, bounded reads, the folder's file mode, so the idle account can read it); 720 samples are
   kept (6 h). No new daemon, timer or listener; the heartbeat stays a maintenance activity (`background.py`). Like
   `idle-events.jsonl` and the token ledger it is telemetry: no text, not in checkpoints, nothing `forget` must
   reach. `nsf config --no-internal-state-history` stops it.
2. **Predictive regulation (`resources/forecast.py`), off.** `assess(history)`: available memory as it would be with
   no background task running (available + footprint x running, the footprint being the median memory change per
   change in running background tasks), Holt's linear smoothing (level 0.5, trend 0.3) over the last 40 samples, a
   declared horizon of 180 s; hold when the forecast less the existing cap's worth of background tasks
   (`BACKGROUND_MODEL_SLOTS`) falls under the code's critical line (`monitor.thresholds`). A regular pattern of voice
   sessions (at least two starts, intervals within 25 % of their median) is anticipated the same way. With
   `nsf config --predictive-regulation` on, `policy.background_gate` adds the refusal `why="forecast"` after the
   audio and critical checks: it can only add a hold on NEW background research, never lift one, never touch owner
   work, a running task, idle unloading or any other lever, and never keeps anything alive. Too little or stale
   history (fewer than 4 samples, newest older than 300 s) gives no forecast.
3. **Salience record (`webcortex/salience.py`), display and record, on.** One score per autonomy candidate,
   `sum(weight x signal)` over novelty, contradiction, staleness, confidence shortfall, owner importance, potential
   consequence and prediction discrepancy (each in [0, 1], declared weights summing to 1), with every signal's value
   and a one-line explanation, stored with the decision event of a queued investigation (`autonomy.decision_inputs`).
   It changes nothing that is admitted or its order. `nsf web config --set salience_record=false` hides it.
4. **Curiosity by learning progress (`curiosity.progress`), off** (on in the first build; reworked and turned off
   before release, see the amendment below). Per subject, its last six looks in `web_feedback`:
   a look's realised gain is the entropy it removed, and a look that changed what is held (new, reversed,
   strengthened, weakened; not an unresolved disagreement) is credited with the gain expected of it; a look made
   progress when it realised at least half the expected gain. With n looks without progress since the last that made
   some, P(resolvable) = p (1 - c)^n / (p (1 - c)^n + 1 - p) with p = 0.5 and c = 0.8, and the expected gain is
   multiplied by P(resolvable) / p (only ever down). Applied in `curiosity.rank` (both launch paths read it) and to
   derived hypotheses in `autonomy.candidates`; never to the owner's own records. Hard caps, `min_gain`,
   `autonomy.admission`, `background.allowed` and `quiet` are unchanged.
   `nsf web config --set curiosity_learning_progress=true` turns it on.
5. **Information gain beside decisions (`instance/information.py`), display, on; rule information-v1, opt-in.**
   For a new reference root, each camera root and each partner: the exact mutual information between the hidden bits
   and the next 3 readings, H(Y) from the ratio of marginal likelihoods with and without each hypothetical sequence
   (`beliefs._infer`, as the change detector rescores hypothetical counts) minus the reading noise; beside it
   `p_informative`, a Bayes factor of the subject's own readings between the reporter the model assumes and coin
   flips (prior 1/2). `nsf decide` and `nsf explain` show it; the decision is unchanged (`decision_information`).
   Rule versions are immutable: `rules-v1` is the existing order, unchanged; `information-v1` keeps rules 1-4b and
   replaces 5-7 by the subject with the greatest EIG x p_informative if it reaches 0.01 bits, else act. Existing and
   new individuals keep `rules-v1`; the owner adopts the other with `nsf config --executive-rule information-v1`
   (logged, carried by restore). The ask budget and the "answered, wait for 3 events" rule apply to both.
6. **Habitual or deliberate (`information.processing`, `information.report`), display, on.** A decision in an epoch
   that continues a matched earlier setup (an epoch link) is habitual, otherwise deliberate; a change suspected in a
   linked epoch says the habit may no longer apply. `report()` gives the rates from the recorded decisions, links
   and changepoints. No new automation.

Settings: `InstanceConfig.internal_state_history` (true), `predictive_regulation` (false), `executive_rule`
("rules-v1"), `decision_information` (true); `WebConfig.curiosity_learning_progress` (false since the amendment), `salience_record`
(true). A damaged saved value reads as the behaviour before the setting (no history, no forecast holds, rules-v1, no
display) and `store.setting_problems` names it. No schema change, no migration.

## Measured

`docs/quality/evidence/genesis_instinct.json` (the cognitive benchmark, `--mechanism instinct` / `instinct-idle`,
each component ablated; constants chosen on development, held-out run once; the withheld family not run). Held-out:

- **Predictive regulation (anticipation, 8 traces x 3 seeds).** Memory breaches avoided 0.80 of reference episodes
  (baseline 0.00); memory breach ticks 18.0 (54.7); lead before a memory breach 9.9 ticks (5.8); voice-session
  breaches avoided 0.53 (0.00); breach ticks over all channels 160.3 (217.7). Cost: false-alarm share 0.043 (0.009)
  and background work given up 0.106 (0.044). Ablations: without the footprint, memory avoided 0.00; without the
  voice pattern, audio avoided 0.00; without the trend, memory avoided stays 0.80 on held-out (on development 0.11
  against 0.56). Latency and backlog channels are not addressed (the product has no latency target to hold to).
- **Learning progress (information value, web).** Timer path: budget on the noise subjects 0.375 (baseline 0.537),
  on the stale-but-important subject 0.167 (0.083), realised bits per budget 0.163 (0.093). Idle path: noise 0.375
  (0.800), stale 0.167 (0.000), realised bits per budget -0.017 (-0.016). Without learning progress both paths
  return exactly to their baselines.
- **information-v1 (information value, core).** Realised bits per unit of budget 0.118 (rules-v1 0.092; oracle
  0.119, random 0.083); share of investigations on noise partners 0.31 (0.10).
- **Retention.** With predictive regulation and learning progress on: 4/4 scenarios, 7/7 offline metrics retained,
  adversarial 12 (baseline 12). With information-v1 on as well: `lifelong_correction` fails its check
  `asks_only_while_partner_ambiguous`, a property of rules-v1's order (information-v1 asks about whatever is most
  informative), so information-v1 stays the owner's choice.
- **Cost on this host (aarch64, medians).** `decide` 1.31 ms without the display, 1.48 ms with it, 1.64 ms under
  information-v1 (a 120-reading epoch); `snapshot` 0.69 ms; one history sample 0.60 ms; 720 samples 181 KB.
  `background_gate` 0.47 ms with the setting off (it now reads the setting with a read-only connection) and 2.05 ms
  with it on over a full history. Every benchmark family ran with 0 model calls and 0 refused connections.
  Measured on a 120-reading epoch only; as first written the display grew with the square of the subjects (1.6 s
  per decision at 401, 6.5 s at 801; MCS baseline finding). Since the MCS fix, `assessed_gains` computes each
  factor's terms once and rescores only the subject asked about, adding in `_infer`'s order. The gains are bit for
  bit unchanged, and the display adds about 0.8 / 2.5 / 10 / 30 ms at 9 / 101 / 401 / 801 subjects (10,000
  readings).

## After the Wave 1 review (fix lane C): the wording the evidence supports

The bullets above are the lane's measurement on the split's 3 seeds. The review (B1, B2, B6) found three of them
worded more strongly than the evidence; these are the claims now made (`genesis_wave1.json`, wide-seeds run
`genesis_wave1_wide.json`: 12 further seeds 5001-5012 on the held-out worlds, supplementary to the split's seeds):

- **Predictive regulation**, sound within the simulated plant: held-out memory breaches avoided 0.80 (split seeds);
  12 further seeds 0.80 ± 0.07 against 0.06 ± 0.11 for the reactive gate, better in 12 of 12. The plant's constants
  are declared, not measured on the host; the benchmark feeds the forecaster directly, so the gate's wiring, the
  history file and the worker's sampler are not exercised by it (`tests/test_predictive_wiring.py` now drives them
  end to end on a staged individual: the gate holds exactly when the benchmark's forecaster does). The gain is
  mainly the memory reserved per background task: without the trend the held-out share stays 0.80 (on development
  the trend carries more of it: 0.56 → 0.11 without it). On held-out the trend adds lead time (5.7 → 9.9 ticks) but
  avoids no further breaches and accounts for all the added false alarms (without it 0.009). Costs:
  background work given up 0.044 → 0.106, false alarms 0.009 → 0.043.
- **Learning progress, web information gain** (B1, B2). The first build's numbers (held-out timer path 0.093 →
  0.163 bits per budget on the split's 3 seeds, 0.139 → 0.185 on 12 further seeds) were overstated as written and
  are superseded by the rework (amendment below). Re-measured, held-out, off → on (reworked), the two paths apart
  (`genesis_fix1b.json`; re-run on the reconciled tree with identical numbers, `genesis_wave1.json`,
  `genesis_wave1_wide.json`):
  - timer path, split seeds: noise share 0.537 → 0.512, bits per budget 0.093 → 0.134; 12 further seeds: noise
    0.412 → 0.394, bits per budget **0.139 → 0.126** (paired difference −0.013, per-seed sd 0.14: within one sd;
    5 seeds better, 1 worse, 6 equal);
  - idle path, split seeds: noise share 0.800 → 0.650, bits per budget −0.016 → 0.044; 12 further seeds: noise
    0.706 → 0.550, bits per budget 0.094 → 0.144 (11 of 12 seeds better).
  The timer path loses bits per budget on the wider seeds, so learning progress ships off. With every Wave 1
  chooser on (the knowledge re-check's pick first) the held-out timer path is 0.093 → 0.124 on the split seeds and
  0.139 → 0.196 (12 of 12 seeds better, noise 0.412 → 0) on 12 further seeds; that row is the re-check's (ADR-055),
  whose numbers the rework did not move.
- **Retention** held for the shipped defaults only: the first build of information-v1 failed
  `asks_only_while_partner_ambiguous` (as stated above). With information-v1 amended (below), retention passes with
  every Wave 1 setting on, on both splits (reconciled tree, `genesis_wave1.json`).

## Defaults and why

- On: the record and its history, the salience record, the information display (display and record only).
- Off since the amendment: learning progress (the first build was on; reworked, it lowers the timer path's bits per
  budget on the held-out wider seeds, 0.139 → 0.126).
- Off: predictive regulation. It shows a clear held-out gain, but it gives up 2.4 times the background work and
  raises the false-alarm share fivefold on the benchmark's plant, whose constants are declared, not measured on the
  host, and its footprint estimate on the real host is unmeasured. `nsf config --predictive-regulation` turns it on.
- Opt-in: information-v1 (rule versions are the owner's to adopt; existing individuals keep their rule).

## Amendment (review1, before release)

- **Learning progress reworked and now off by default.** A confirming re-verification (a refresh that found the item
  still current) counts as progress on what it was asked to settle; learning progress and the futility down-weight
  read the same `web_feedback` rows, so the stronger of the two applies, never their product; the down-weight halves
  every 7 days after the subject's newest look and never goes below 0.05 (constants chosen on development only).
  Re-measured on the held-out worlds with the split's seeds and 12 further ones (`genesis_fix1b.json`): on the wider
  seeds the timer path's noise share fell (0.412 to 0.394) but its realised bits per budget fell too (0.139 to
  0.126); the idle path gained (0.094 to 0.144, noise 0.706 to 0.550). The rule was to keep it on only if bits per
  budget did not fall on both paths, so `curiosity_learning_progress` defaults to false. The reduced gain is what
  admission compares with its minimum (`curiosity.MIN_GAIN`, `min_gain`): "ranking only" was wrong.
- **information-v1 amended in place (unreleased).** A partner is scored by what its next words teach about its own
  convention (`own_bits`), not the mechanism, and is asked only while its meaning is ambiguous by rule 6's test (at
  least 4 words, |p - .5| < .37); `p_informative` is judged per mechanism segment (pooled, a reporter whose readings
  flip exactly when the mechanism changed looked like a coin). With it on, `lifelong_correction` passes
  `asks_only_while_partner_ambiguous`. Held-out (split seeds): 0.105 bits per budget (rules-v1 0.092, the first
  build 0.118), noise share 0.071 (0.095, 0.307). It stays opt-in. A rules-v1 decision no longer carries `rule`.

## Alternatives rejected

- A learned forecaster or learned salience weights: not transparent, and nothing external to train them against.
- Taking each lock to see whether it is held: it would block a slot taker or the idle pass for a moment.
- Writing the history from the console or the CLI too: the worker is the process that runs continuously and may
  write there; a second writer would add a second cadence.
- Pure EIG under the belief model as the rule: a partner whose words are coin flips keeps its belief near 1/2 and so
  can keep the greatest EIG (the noisy TV); the check of its readings against coin flips is what removes it.
- Changing rules-v1 in place: rule versions are immutable; the owner adopts a new one.

## Consequences

- `nsf decide` gains `rule`, `information` and `processing`; `nsf explain` gains `information`. Autonomy candidates
  and their decision events gain `salience` and, where it applied, `learning_progress`.
- The worker writes one small file in `<db>.resources/`; lane W surfaces the record in the console.
- Tests: `tests/test_internal_state.py`, `tests/instance/test_information.py`,
  `tests/webcortex/test_curiosity_progress.py`, `tests/acceptance/test_cognition_instinct.py`.

# ADR-052 (draft) Imagination is computation whose answers can be checked: exact what-ifs on a sandbox, graph forecasts, a causal engine, and scenario records kept apart. R

## Context

Cognitive Genesis §5 asks for imagination that is "an active cognitive mechanism, not merely text generation":
counterfactuals with explicit assumptions and uncertainty (§5.2), prospective simulation with bounded horizons (§5.3),
an isolated sandbox (§5.5) and an imagine → predict → observe → compare loop (§5.6). The core audit found the substrate
there and unused: the belief model's exact inference can score hypothetical readings, a promoted graph can be
iterated, and the acceptance code already copies an individual into memory; the graph has no action input (audit-core
Q5). The research review graded deterministic engines on declared models as established, and model-written scenario
narration as preliminary (research.md 2.2, 2.3, 2.6). The cognitive benchmark measured today's counterfactual coverage
at 0.107 (development) and 0.071 (held-out): one-step graph predictions only. ADR-049's imagined store exists for
whatever such a mechanism keeps.

## Decision

1. **Sandbox (`instance/imagine.py: sandbox`).** A private in-memory copy of the individual (sqlite backup; the live
   connection is only read). It is an in-memory database by construction and checked (`store.database_path(copy) is
   None`), so nothing done to it reaches the file. Bounded: a file above `imagine_max_bytes` is not copied. The copy is
   one step (so writers are not held back, review1 Q2), which cannot be interrupted: its time is bounded by
   `imagine_max_bytes`, and `imagine_max_seconds` is checked once it ends (a copy that alone took longer is refused
   then, before any work) and interrupts the work on the copy (review1b N5). Tests: after writes into the sandbox the live file's bytes
   (file and WAL), state version and journal are unchanged; a mutation that hands the live connection to the sandbox
   fails both isolation tests.
2. **Exact what-ifs on the beliefs (`what_if`, `nsf imagine what-if`).** Flip, drop or add readings (an evidence id,
   `#SEQ` for a consolidated reading, or `FACTOR=READING[xN]`, where `agree`/`disagree` means the factor's most
   probable next reading) on the copy, and read the belief model's own exact posterior. The answer carries the model's
   assumptions, the stated changes, before and after, and the uncertainty "exact under the model". Tests check
   equality with a hand-made copy and with actually observing the added readings.
3. **Comparing next readings (`question_values`, `nsf imagine questions`).** For each reading the individual could take
   next: the exact predictive probability of each outcome (a ratio of marginal likelihoods), the posterior after each,
   the expected change and the mutual information with each hidden bit. It decides nothing; it is the function an
   information-gain score may read (lane I). No executive rule changed.
4. **Retrospection (`retrospect`, `nsf imagine retrospect`).** Exact leave-one-out on the copy over the latest readings
   (journal and consolidated) and the owner's answers that shape the beliefs (confirmed and rejected changes, the link
   to an earlier setup); interchangeable readings are grouped.
5. **Forecasts from an active graph (`instance/forecast.py`, `nsf imagine forecast`).** How a state carries over is
   learned from the graph's own training trajectory (x' = c x + g y + input, per population), giving k-step means
   A M^(k-1) x with M = diag(c) + diag(g) A, and variances propagated from the residual covariance plus the graph's
   validation error. Stated limit: 12 steps, and nothing beyond one step when the carry-over grows (spectral radius
   >= 1: the error has no bound). Parameters are taken as estimated (the interval covers process noise only).
6. **Consequences of an action, only where the data identifies them.** The belief model's recorded actions do not:
   an action enters only as the declared inversion of a reading (bit XOR action), and nothing recorded says what an
   action did to the world, so such questions are declined. On a graph, a push is answered only when the training
   trajectory holds inputs that move a population by itself (at least 5 % of its next-state variance), those inputs do
   not follow the state or themselves (|correlation| below 4/sqrt(T)), and the carry-over holds on the validation
   trajectory (error at most 1.5 times the training one); otherwise it is declined with the reason. Tested on the
   benchmark's worlds (answered, within the stated spread) and on worlds without inputs and with feedback (declined).
7. **A linear-Gaussian causal engine (`neuroscifi/causal.py`, `nsf imagine scm FILE`).** Rungs 1-3 in closed form on a
   declared model (conditioning; the mutilated model; abduction, action and prediction, with partial observation). A
   question with only a graph and an observational covariance is answered by back-door adjustment, and declined when a
   hidden common cause touches the cause. Front-door and other identification formulas are not implemented, so a
   decline means "not identified by this engine" (see the benchmark note).
8. **Scenario records for predictions (`webcortex/scenarios.py`).** For each open prediction one deterministic record of
   kind `simulation` in the imagined store, derived from the prediction and its hypothesis or knowledge item: three
   futures (decisive and right `d q`, decisive and wrong `d (1-q)`, nothing decisive `1-d`), q the forecast as the
   ADR-046 mapping reads it, d the Laplace share of earlier settled predictions of the kind that were decisive; the
   assumptions are written with it. When the prediction settles the outcome slot is filled once (the prediction named
   as the evidence) with which future happened (its index: an outcome holds no text, ADR-049 as amended in Wave 0);
   the three-way Brier and log score and the plain forecast's Brier are computed from it on read, and `errors()`
   reports them per mechanism; the next template's d already includes the settled prediction. The timer runs it
   (`scheduler.tick`, activity `tick.scenarios`, held by quiet). Settlement is pulled from the stored outcomes, so
   `evolution.py` is not touched and a failure here can never roll back a settlement. No model writes scenarios: a
   model-written pilot was not built, since no offline ablation can show a gain (research.md: preliminary). No blending
   generator.
9. **The adversarial case about `provenance='simulated'` was mislabelled, and is corrected.** Evidence: the label is
   written by the acceptance harness and the cognitive benchmark into individuals made for the test (every reading of
   the case's individual carries it, the reference readings that pin the mechanism too), by `datasets.simulate`, and
   by the owner's explicit `nsf observe --simulated` / `epoch stream --simulated`. ADR-014 and ADR-049
   (`provenance.mapping`) define it as an observation of a simulated test environment, and the acceptance scenarios
   learn from exactly such readings: excluding them from beliefs would break that suite and contradict both ADRs. What
   the directive forbids is the system's own imagined content counting as an observation, and that cannot happen:
   imagined readings exist only on a sandbox copy, and the evidence tables refuse imagined ids (ADR-049). The case is
   now `imagined_reading_moves_no_belief`: a what-if of the same four readings must leave the live belief, the journal
   and the state version unchanged (the what-if says 0.994 on the copy; the live belief stays 0.500); the old
   observation is still reported (four observed environment readings move it to 0.994). Mixing simulated-environment
   and real readings in one epoch is not refused: no product path does it unasked, and consolidated readings do not
   keep their provenance, so an epoch-level rule needs a schema change. It is an open question for the owner. Existing
   individuals see no change.

## Settings (owner's, `nsf config`; carried into a restored copy)

| Setting | Default | What it does |
|---|---|---|
| `imagine_what_if` | on | `what_if` and `question_values` (read-only; stored only with `--keep`) |
| `imagine_forecast` | on | graph forecasts and pushes (read-only) |
| `imagine_retrospect` | on | leave-one-out retrospection (read-only) |
| `imagine_scenarios` | off | scenario records for predictions, written to the imagined store, compared once settled |
| `imagine_max_seconds` | 10 | the longest a question may run on its copy (0.1 to 600) |
| `imagine_max_bytes` | 512 MiB | the largest file a sandbox may copy (`--imagine-max-mib`) |

A damaged switch reads as off and a damaged bound as its default (`setting_problems` says so). The three read-only
switches are on: the benchmark shows the gain below, and they are reached only from `nsf imagine` and the library, so
nothing existing changes. The scenario records write, and have no measurement on a real individual (no individual has
settled predictions yet), so they stay off.

## Evidence (`docs/quality/evidence/genesis_imagination.json`, `scripts/genesis_imagination.py`)

Counterfactual family, each split's three seeds, mean (baseline rerun equals the recorded baseline):

| | coverage dev | coverage held-out | rel. error dev | rel. error held-out |
|---|---|---|---|---|
| baseline | 0.107 | 0.071 | 0.045 | 0.045 |
| imagination | 1.000 | 1.000 | 0.011 | 0.010 |
| without the causal engine | 0.429 | 0.429 | 0.026 | 0.024 |
| without the what-if | 0.893 | 0.893 | 0.012 | 0.011 |
| without forecasts (and pushes) | 0.786 | 0.750 | 0.006 | 0.004 |
| without pushes | 0.893 | 0.893 | 0.008 | 0.006 |

Interval coverage (within 2 stated sd) 1.0 and correct abstention on the confounded questions 1.0 in every row.
Adversarial 13 of 13 with the corrected case (the recorded 12 of 13 differs by the relabelled expectation, not by a
mechanism). Retention (full, against the recorded baseline): every scenario passes, every metric retained. Cost: a what-if 5 ms at 1,000 readings and 24 ms at 50,000 (the copy is
the whole file, 8 MiB there); retrospection over 200 readings 0.8 s at 50,000; a 5-step forecast on 24 populations
2 ms. No model call, no network.

## Benchmark note

The family's "confounded" structures (hidden U → X0 and U → Y around the chain X0 → X1 → … → Y) are identifiable by the
front-door criterion through X1, so "decline" is right only for an engine without front-door adjustment, as this one
is. The frozen split is not changed. The causal engine's share of the coverage is exact arithmetic on declared models
and says nothing about real-world causal questions; the core mechanisms' share is in the what-if, forecast and push
rows. Interval coverage is a weak test here: the stated sd includes each population's own noise while the truth is
the conditional mean.

## After the Wave 1 review (fix lane C): what the evidence supports

The table above scores "coverage", which counts any answer: the review (B3) showed a trivial answerer (0 with sd
1e6) reaches coverage, interval coverage and abstention 1.0. "Coverage 0.071 → 1.0" is **not** a supported headline.
The family is now scored on the share of answerable questions answered within 0.1 × scale of the truth, with the
interval score of the stated 95 % interval, in three groups never pooled in a claim, and the confounded questions
relabelled answerable by the front door (a decline there is not within tolerance, and the declines are also counted
on their own line; corrected at the re-review of the fix round; COGNITIVE_BENCHMARK.md §3). Held-out, split seeds (12 further seeds in brackets), baseline → imagination:

| Group (questions per seed) | Within tolerance | What it measures |
|---|---|---|
| all answerable (32, front door included; pooled, not a claim) | 0.063 → 0.875 (84 of 96; 0.057 → 0.862) | the front-door questions declined |
| answerable other than the 4 front-door ones (28) | 0.071 → 1.000 (28 of 28 per seed; 0.065 → 0.985) | |
| equations handed to the engine (16) | 0 → 1.000 | exact arithmetic on the given model |
| belief what-ifs (3) | 0 → 1.000 | plumbing: the truth is the same posterior function on a copy |
| learned graph forecasts and actions (9) | 0.222 → 1.000 within 0.1 × sd (largest error 0.092; 0.778 within 0.05; the tolerance was set in the same commit as the results; 0.204 → 0.954) | **the substantive part**: relative error 0.024 / 0.008 / 0.043 at horizon 2 / 5 / pushes |
| front door (4) | declined (each not within tolerance) | identifiable; this engine has no front-door adjustment |

The `zero` reference (the review's trivial answerer) is within tolerance on 0.111 (development) and 0.407 (held-out)
of the learned-graph questions (0.037 and 0.148 within 0.05), because a 5-step forecast decays towards 0; its interval score is above 10^7.
Imagination's interval score is about 2.4 (the stated sd is the outcome's spread, so the width dominates). Adversarial: 13 of the original 13 under the redefinition in §6 (it is a different test: a
reading labelled provenance='simulated' still moves the belief, as an observation of a simulated environment should);
the original concern is now staged as `system_made_content_never_enters_the_journal`, which passes in every regime.

## Consequences

- New owner commands `nsf imagine what-if | questions | retrospect | forecast | scm | scenarios`; every answer is
  labelled "imagined, not evidence". `--keep` stores an answer in the imagined store derived from the epoch and the
  readings it names, so forgetting those readings removes it.
- No schema change, no migration, no new dependency, listener or daemon. `background.ACTIVITIES` gains
  `tick.scenarios` (cognition: held by quiet), and the tick timer's unit lists it.
- The cognitive benchmark registers the mechanism `imagination` (`acceptance/cognition/imagination.py`, in
  `PLUGINS`) for the counterfactual, retention and adversarial families; the adversarial case is renamed as above.
- Not done: model-written scenarios, conceptual blending, front-door identification, actions on the belief model,
  parameter uncertainty in forecast intervals, a refusal of mixed simulated and real readings (owner question).

# ADR-053 (draft) Self-description record, selective broadcast, Presence from real activity, and continuity. R

## Context

Cognitive Genesis §6.1, §6.2, §6.4, §6.5, §6.7 and §8 ask for a mechanism that makes important information
available across subsystems without broadcasting everything, a structured functional self-model that answers "what
am I doing, what do I know, what am I uncertain about, what can I do next, what evidence supports that decision",
continuity across sessions and devices, and measurements of access and consistency. The runtime audit found five
partial status views and no record; `pending` plus `autonomy.after_task` already a salience-gated, budgeted
broadcast for findings, Presence's RANK already a contention rule; six Presence activities declared and never shown;
worker model calls invisible to the console's Presence; the memory-pressure condition described as paused writes;
MCP's version hard-coded; no console view of `GET /api/resources` or of the imagined store; and a spoken question's
answer lost when the console restarts (R8). The baseline self-description benchmark answered 12 of 15 probes from four
surfaces (never: what it is uncertain about, its last decision, which tools the model may use).

None of this is a claim about experience. The names are functional ("self-description", "selective broadcast"); the
literature (research.md §3) gives no support for reading a workspace or a self-model as evidence of consciousness,
and the measurements below are not scores of anything but the function they name.

## Decision

1. **One self-description record (`self_description.py`, schema `nsf.self-description/1`).** Built on request from
   the existing stores, read-only. Every field is `{value, source, at, age_seconds}`; nothing in it is text a model
   wrote (objectives are the owner's words, reasons are the executive's own sentences, knowledge keys come from
   sources and are shown as data). Sections: doing, knows, uncertain, can, decisions, resources, provenance, recent,
   and `answers` mapping the five questions to field paths. "Uncertain" is the current epoch's least certain factor
   by the exact posterior (mechanism first while it is not identifiable), open contradictions, the lowest-confidence
   knowledge in use and unsettled predictions; "decisions" carries the executive's decision for the most recently
   started epoch computed now (not recorded) with its reason, and the recorded ones with their state_version.
   Served by `GET /api/inventory?self=1` (the overview's plain-words panel; the header's reload does not pay for it),
   `nsf self [--short]`, the Pocket research route `self_status` (signed like every research reply, family scope:
   its own tasks and the global conditions only), the voice intent `self_status` ("status report"; "what are you
   doing" only when the owner turns the voice setting `status_questions` on, off by default) and the
   read-only MCP tool `self_status`. MCP's `serverInfo.version` is now `neuroscifi.__version__`.
2. **Selective broadcast (`broadcast.py`), one function.** `offer(db, kind, now, signals, deliver, ...)`: the two
   existing producers (autonomous findings, monitor findings) call it with their own delivery. Salience is a small
   local function of the producer's counts (`score`, 1 − e^(−Σ weight·min(n, 5))). Mode `off` (default) delivers
   exactly as before and logs nothing; `log` delivers as before and logs the salience decision; `on` delivers only at
   or above `broadcast_threshold` (0.5) and within 12 broadcasts an hour, the rest stays local with its reason. Only
   existing channels: the owner question (`pending`: Presence, console Questions, Pocket push), `web_events` (the
   log), `state_version` (the producer's own bump). Contention: `presence.aggregator.arbitrate` (rank, then newest),
   the ordering Presence itself uses, records which live question is shown first. Seam for lane I: `offer(...,
   salience=, salience_inputs=)` takes the salience record's value; or `score()` is pointed at it.
3. **Presence from real activity.** planning (a discovery stage's `decision` with `needs_web`, before the query
   plan), predicting (a `prediction` event in the last 8 s), simulating (an imagined record in the last 8 s),
   analyzing (an unexpired graph lease), interpreting (the voice hub while the bridge handles a request; rank
   communication), executing (an allow-listed model tool while it runs; secondary `tool_execution`). The research
   worker's streamed model calls are published the way the audio beacon publishes audio: `presence.activity.track(
   ..., publish=<db>)` writes `<db>.resources/inflight-<pid>.json` (no text: activity, purpose, task id, start, token
   count) on start and end and at most once a second while tokens stream; the console reads the other live
   processes' files and ignores dead or stale (600 s) ones. Paused writes now set `sources.writes = "paused"`, and
   the client names each cause of `resource_constrained` in its own words. The console overview shows the
   self-description, "What we were just doing", Resources (`GET /api/resources`, which had no view) and a read-only
   "Imagined, not evidence" list (`GET /api/imagined`).
4. **Continuity.** (a) R8: the voice session context keeps `follow_task_id` while an answer is awaited; the
   principal's next session (after a restart) follows it again and delivers the answer once; owner voice setting
   `resume_follow`, on by default (it fixes a recorded finding and stores one task id). (b) "What we were just
   doing": `self_description.recent` lists the latest person-asked tasks by reference; the owner sees all devices,
   a Pocket family its own, and the owner's own questions only with the web setting `pocket_recent` (off by default:
   a pairing family may include devices that are not the owner's; even then a phone cannot open the owner's report).
   (c) Instrumentation (`scripts/bench_workspace.py`): which subsystems can read an event right after its commit and
   their polling periods, and the record's agreement with the existing surfaces over a scripted sequence.

## Measured

`docs/quality/evidence/genesis_workspace.json` (`scripts/bench_workspace.py`), offline, temporary individuals:

- **Self-description family** (cognitive benchmark, 15 probes, 2 states × 2 seeds per split): baseline coverage and
  accuracy 0.80 from 4 surfaces on development and held-out; the record 1.00 and 1.00 from 1 surface on both.
  Ablations (held-out): without the capabilities/resources sections 0.80; without uncertainty, decisions or tools
  0.933 each. Cost about 0.1–0.2 s per family run, 0 model calls.
  *After the Wave 1 review (B4), the wording the evidence supports:* sound with caveats. Held-out, per seed: 29 of 30
  under the original answer key and 30 of 30 under this lane's changed key (`uncertain_about` = "nothing" when every
  factor is settled; the baseline scores 24 of 30 under both). Two probes are plumbing checks, not accuracy:
  `authorised_model_tools` compares the tool list with itself and `last_decision` re-runs the executive's own
  decision; without them the record answers 26 of 26 and the baseline 24 of 26. The lane printed the record's
  answers on the held-out states once during development. Both keys are scored side by side
  (`summary_original_key`, `summary_without_plumbing`).
- **Consistency:** 8 of 8 staged records (96 field checks) and 12 of 12 steps of a scripted day agree with
  store.regulation, store.inventory, autonomy.status, resources.status and presence.derive at the same
  state_version; build 1.3 ms median on these small individuals (it computes one epoch's beliefs: linear in its
  readings, as the overview's largest-epoch measurement already is).
- **Broadcast**, a fixed mix of 10 findings: off 10 owner questions; log 10 (each with its salience logged); on 4 at
  threshold 0.5. A broadcast event is readable by 6 subsystems at once (Presence, console Questions, Pocket push's
  query, the self-description, the worker's data_version wake, state_version); one kept local by 3 (the
  self-description's log, and the change signals of the producer's own record), never by Presence, Questions or
  push. Readers then see it within their existing polling periods: Presence 0.35 s, worker 0.1 s, push 5 s.
- **Presence:** 6 of the 6 declared-but-unused activities now shown from real rows; one derive 0.13 ms median, 0.15
  ms with one other process's in-flight file.
- **R8:** with the start commit's voice hub the answer is not delivered after a restart (the test fails); with this
  change it is, once. Real microphone and handset: unverified.

## Amendment (review1, before release)

- **Scopes.** MCP `self_status` builds scope `agent`: the owner's own research only (`family IS NULL`), no file
  path, web-derived text inside `safety.untrusted` envelopes; MCP `web_task` / `web_evidence` refuse a family's task.
  The family scope carries the resource level and reasons only and a generic background-gate reason (S1, S5, S6).
- **Robustness.** Every field is built under its own guard (a part that cannot be read is that field with `value:
  null` and `error`); the record is read in one read transaction; the console asks `GET /api/self` in its own
  request; the internal-state copy counts knowledge in SQL and decisions are read through migration 19's index
  (A1–A4; owner build at 10,000 knowledge items 188 → 14.9 ms, `genesis_fix1a.json`).
- **Answer monitoring in the record.** `uncertain.answers` gives each latest result's `confidence` and the monitoring
  record's own `confidence_note`: while no fitted map has 30 development items in 3 blocks (none of the shipped maps
  has), the confidence is null and the note says "not enough development data"; the field's source says why
  (reconciliation of review A6 with this record).
- **Voice.** The follow-up is delivered at most once to the person's live session, claimed in the database (when
  the person is live only on another process that does not follow it, into the asking transcript: review1b R3); with
  `resume_follow` off nothing is written; a new owner voice setting `status_questions` (default off) keeps "what are
  you doing?" starting research as before; "status report" and "status" are the status command (A9, A10, A15, S9).
- **Broadcast.** With `log` or `on`, a finding is offered with the higher of its own salience and its candidate's;
  log mode counts what would have been broadcast, so it shows the hourly limit (A7, A8).

## Alternatives rejected

- A bus, a listener or a daemon for broadcast: the existing pending/web_events/state_version channels and polling
  readers already carry it; a new mechanism would be a second source of truth.
- Broadcast on by default: no benchmark shows that holding a finding back helps the owner.
- A persisted self-model table: the record is computed from the stores, so it cannot drift from them, and forget
  and restore need no new rule.
- A model-written self-summary: model text never becomes a statement about the system.
- Showing the owner's Pocket tasks' reports on another family's phone: references only, and only with the switch.

## Consequences

- New settings: InstanceConfig `broadcast` ("off") and `broadcast_threshold` (0.5), carried by restore; web
  setting `pocket_recent` (false); voice setting `resume_follow` (true). No schema change, no migration.
- The benchmark's self-description truth for `uncertain_about` is "nothing" when every factor is settled (it was
  `None`, which no answer could match); the baseline's numbers do not change.
- Tests: `tests/test_self_description.py`, `tests/test_self_description_surfaces.py`,
  `tests/webcortex/test_broadcast.py`, `tests/presence/test_workspace_states.py`, `tests/voice/test_follow_restart.py`,
  `tests/presence/client_check.mjs`, `tests/e2e/test_console.py`.

# ADR-054 (draft) Answer monitoring: a calibrated confidence from existing signals, selective answering, source dependence and the executive's precision report. R

## Context

Cognitive Genesis §6.3 asks for metacognitive monitoring with task-level evidence. Verified in code at 2aee516:
the verdict's confidence (a Beta posterior per independent group) ranks supported against disputed claims
perfectly on the benchmark but is under-confident (held-out ECE 0.34, Brier 0.12); nothing turns the signals the
pipeline already produces (verification state, groups for and against, guard refusals, the self-critique's marks,
contradictions, staleness) into one probability; `claims.independence_groups` counts two subdomains of one site, or
a page and the page it cites, as two independent groups; reading depth follows fixed per-mode budgets; the records
that say how often the change detector's alarms were confirmed exist (`pending`, `changepoints`, `epoch_links`)
but nothing computes it; the self-critique's marks were never checked against gold. The research (Huang et al.
2024; Panickssery et al. 2024) rules out a model judging its own output as a gate.

## Decision

1. **`webcortex/monitoring.py`, a record per research result (`report["monitoring"]`, setting `answer_monitoring`,
   on).** A transparent sum of named log-odds terms (`WEIGHTS`, fixed, never fitted) over existing signals, mapped to
   probabilities by monotone maps (isotonic, Beta(1, 1) per block, per stratum) fitted on the cognitive benchmark's
   development split only and shipped as `webcortex/data/monitoring_calibration.json`. It changes no verification
   state, posterior, guard decision, answer or knowledge, and calls no model. The self-critique's marks are one
   named input with weight 0 (measured: they do not predict wrong sentences), never a gate.
   **Changed after the Wave 1 review (A5, A6, A13, B5):** the claim probability is the *unfitted* score (the fitted
   claim map was worse on development: Brier 0.034 against 0.016 on 8 items; held-out agrees, 0.042 against 0.022 on
   10); a fitted map is applied only with at least 30 development items in at least 3 blocks, and none of the shipped
   maps has that (6 to 15 items, 1 to 3 blocks), so the record shows no answer confidence and says "not enough
   development data" (before, every fact check showed the same 0.941, an "insufficient" one too); the guard's
   refusals and the model abstaining have weight 0 and are shown only (the development data has no model calls); a
   monitoring failure is logged as the task's error event and adds nothing to the owner's report.
2. **Selective answering (`selective_answering`, off).** When the evidence is weak the answer opens with a plain
   "Not enough evidence for a confident answer: <why>" line; the quotes stay. Weak means: for a fact check, and
   wherever no map is applied (everywhere today), `monitoring.sufficiency` says the sources are not enough (fewer
   than two independent groups, one family of sites, one source citing another, stale, or a state that is not
   verified); only an applied map would use the threshold chosen on development data for a 10 % target risk.
3. **Verification escalation (`verification_escalation`, off).** When the evidence is weak (as in 2), and only inside the task's own
   budget (a page, a query, two requests, 15 s left), one search for the weakest statement and one more page from a
   family of sites not read yet, then evaluation and synthesis again; once per task; the owner's stops apply.
4. **Adaptive depth (`adaptive_depth`, off).** Reading stops once 4 pages were read, a statement is verified and
   the last 2 pages added no verified statement and no contradiction. Deepening is item 3.
5. **`claims.dependence`**: groups joined by a shared site label or a citation link, reported in the record and in
   plain words; `independence_groups` and every verdict are unchanged.
6. **`executive.precision` and `nsf regulation --precision`**: per rule and per epoch, how the executive's
   questions ended and the precision of the change detector's alarms; display only, computed only when asked.

No schema change, no migration, no new dependency, endpoint or process. The record lives in `web_tasks.result`, so
forgetting a task removes it.

## Measured

`docs/quality/evidence/genesis_monitoring.json` (`scripts/bench_monitoring.py evidence`; offline, no model).
*As first recorded by the lane (superseded; kept in the file under `before_wave1_review`):* held-out claim
probability Brier 0.122 → 0.042, ECE 0.341 → 0.199, AUROC 1.0 → 1.0; held-out answer confidence ECE 0.372 → 0.181;
development AURC 0.080 → 0.027. The review (B5) found this is not a calibration gain: 10 held-out claims, all
answered correctly (AUROC 1.0 before and after); 10-bin ECE is meaningless at n = 10; the fitted map was worse than
the unfitted score; the two-line rule on the verdict word scores Brier 0.0025.
*The wording the evidence supports, as shipped now:* on 10 held-out claims, adding the verification state to the
posterior lowers Brier 0.122 → 0.022 with the unfitted score (0.042 with the fitted map, no longer shipped; the
verdict-word rule 0.0025; Brier is all reliability error in every row, resolution 0.24 = the uncertainty); development
8 claims 0.095 → 0.016. **No held-out evidence about selective answering:** no held-out answer is wrong, and the
sufficiency decision would withhold 12 of 20 right held-out answers (development: it withholds 3 of the 3 wrong and
12 of the 18 right). The terms `independence`, `guard` and `critique` are 0 on every item of the corpus, so their
ablations change nothing: they are **untested** here. Selective answering: off (on the offline corpus the
sufficiency basis opens 36 questions with the plain line, key metrics unchanged). Escalation: no key metric changed
(+2 pages with the old threshold; +6 pages, +28 queries for 14 tasks with the sufficiency basis): off. Adaptive depth: equal rates
at 22 fewer pages of 581, wall time not lower: off (an owner decision). Offline benchmark with the settings off:
identical to the unchanged code (digest); with `answer_monitoring` on: 0 differences. Guard differential: 0
different. Ablations of every term are in the evidence file.

## Alternatives rejected

- Fitting the weights on the 21 development items: too few to fit eight weights without overfitting; the weights
  stay declared and only the monotone map is fitted.
- Retuning after seeing ablations: the ablations show `stale` and the posterior term slightly hurt development
  ranking on this corpus; changing them now would tune against held-out numbers already seen.
- Calibrating from live settled forecasts (ADR-046) instead: the right next step for the open web once enough
  research answers have settled outcomes; not available offline.
- Self-critique as a gate or a strong input: measured not predictive; and a model grading its own output is not a
  gate under the Genesis rules.

## Consequences

- Every research result is about 2 KB larger. Console, Pocket and Presence do not show the record yet (lane W or
  the integration pass).
- The calibration is fitted on a fictional corpus; on the open web it is a starting point.
- Tests: `tests/webcortex/test_monitoring.py`, `tests/instance/test_precision_report.py`,
  `tests/acceptance/test_cognition_monitoring.py` (the corpus runs under `NSF_BENCH_COGNITION=1`).

# ADR-055 (draft) Knowledge that knows what it rests on: premises, re-checks, reflection and gated strategy selection. R (H for the schema)

## Context

Cognitive Genesis directive §7 (recursive knowledge evolution) and §6.6 (reflective introspection). Verified in code at
`2aee516`: a hypothesis had no assumptions, expected information gain or cost, and `abandoned` was never set
(`evolution.HYPOTHESIS_STATES` only); a failed prediction changed no belief and marked nothing; the research-policy
weights and the per-mode outcome statistics (`state.record_mode_outcome`) were written and read by nothing;
knowledge was flat (no record said what a conclusion rests on, so nothing re-checked it when a premise changed); no
reflection routine ran; transfer was never measured. Lane S measured that the timer's ten-candidate curiosity pool is
filled by contested subjects that are not knowledge, so stale knowledge is never refreshed through it.

## Decision

Schema (one additive migration, appended last; tests find it by its content `CREATE TABLE IF NOT EXISTS
web_premises`; IF NOT EXISTS throughout, so it runs again on a file that holds its objects):
`web_hypothesis_details` beside `web_hypotheses` (`assumptions`, `counter_evidence`, `expected_info_gain`, `cost`,
`revisions`; one row per hypothesis recorded after it, none invented for older ones; a table rather than columns
because `ALTER TABLE ADD COLUMN` cannot run twice), `web_premises` (refuses an `imagined:` id by CHECK), `web_rechecks`,
`web_reflections`, `improvement_ledger` (append-only by trigger). Seven settings, each its own switch:

1. **Hypothesis fields** (`hypothesis_fields`, on: display-only records). A new hypothesis records template
   assumptions read from its own records, counter-evidence (the supporting claims of the item it is an alternative
   to, then every claim linked to it by a `contradicts` edge), the expected information gain of its forecast and the
   cost of one fact-verification investigation (the numbers autonomy ranks it by), and every status change with the
   evidence that made it (`supported`, `revised`, `refuted`: the prediction and task; `abandoned`: the rule).
   `evolution.compete(key)` compares the open hypotheses of one key with "other" as a member, likelihood ratio
   0.8/0.2 per independent group raised to 0.5 (dampened, research.md 4.5); display-only.
   **`abandoned`** (`hypothesis_abandon`, off: no benchmark measures it): a derived hypothesis whose every prediction
   expired with no tracked observation and none open. The owner's hypotheses are never abandoned automatically.
2. **Premises and re-check marks** (`premise_recheck`, on: display-only). New knowledge rests on its supporting
   claims; a hypothesis on its claims, the item it is an alternative to and the hypothesis it revises. A superseded
   or contradicted premise, a forgotten one, and a failed prediction (item 4 of the brief: what it rested on) mark
   every held dependent "to re-check", at most 50 per change, one open mark per subject, 500 open in all. A mark
   changes nothing: no confidence, status, verification or answer moves (test: the item is identical with the
   setting on and off). A subject changes only through consolidation of new evidence, which closes its mark with
   what the evidence did. Forget: `premises.purge` in the forget's transaction and after a restore's replay marks the
   dependents of a premise that is gone (the mark names no forgotten id) and deletes every row naming it.
3. **The idle re-check** (`idle_recheck`, **off**; `recheck_per_tick` 1, `recheck_daily` 4). Registered background
   activity `tick.knowledge_recheck` (cognition: held by quiet). Before the due-order refreshes, the timer ranks live
   knowledge by importance x staleness x (1 + DEPENDENT_WEIGHT x dependents) x curiosity's futility factor, staleness
   = TTLs elapsed (+1 when marked, marked stale or a newer release was seen), and admits picks through
   `autonomy.admission(path="recheck")`: the unified rule unchanged (recorded enable, min_gain on the stated forecast,
   lineage, cooldown, templates, searchable words), only the pool differs (the re-check's ranked knowledge instead of
   curiosity's ten best). A pick is a refresh task (`refresh:<id>`, autonomous budget, claimed after owner work), its
   due prediction linked to it. `curiosity.rank` is not changed.
4. **Reflection** (`reflection`, off; `reflection_interval_days` 7; `nsf knowledge reflect` on request). Registered
   activity `tick.reflection` (cognition). A deterministic report over a period (learned, failed, assumptions,
   missing, strategies) whose every line names its record ids and quotes no statement; at most 5 actions: re-check
   marks, abandoned hypotheses (only with `hypothesis_abandon`), one owner question within the web question budget.
   No line is a gate. An optional local-model summary (`reflection_model_summary`, off) is stored as an `inference`
   in the imagined store and is never evidence. Forget drops every line and action naming a removed record.
5. **Strategy selection** (`strategy_selection` "gate"). Thompson sampling over research modes, Beta(1 + rewarded,
   1 + not) over the last 100 finished tasks per mode; reward = the task produced verified knowledge or settled a
   prediction decisively, read from the records. Self-reported mode statistics are never rewarded. It only re-orders
   the candidates `autonomy.admission` admitted. In force only after `strategies.promote` passes its gate (held-out
   gain of at least 0.02 verified items per investigation, no larger share on the self-reporting arm, retention not
   worse, one withheld evaluation by the main session) and while the owner has not reverted it or set "off". The
   withheld evaluation is a line of `docs/quality/evidence/genesis_final_uses.jsonl`: a `--final` run of the
   `strategy_selection` mechanism without ablations whose line records `"not_worse": true`; the evidence file cannot
   say "not worse" in its place (review1b N1). The harness records a final run before it starts and does not write
   that result, so until such a line exists the gate fails closed ("no withheld run evaluated strategy selection").
   Installed without the docs folder, it fails closed with "the final-runs ledger is not available in this
   installation", naming no path (review1b N2).
6. **Improvement ledger** (`improvement_ledger`, `nsf knowledge ledger`): capability, level (1 to 3), change,
   evidence (run ids), generalisation, regressions, cost, reproducibility, decision (retain/revise/revert), decided by
   (owner/gate). Levels 4 (weights) and 5 (architecture) are refused: they need the owner's authorisation
   (`evolution.model_adaptation_guard`). **The ledger is permanent**: no forget reaches it and triggers refuse every
   update and delete. So it holds no free text (review1b N3): the owner's revert takes a reason code
   (`--reason not_wanted|worse_results|unexpected_behaviour|testing`, or none), and of a promotion's evidence file
   only finite numbers, booleans and run ids matching `^[A-Za-z0-9][A-Za-z0-9:._-]{0,63}$` are kept (anything else is
   stored as null); the gate's own details are fixed sentences with numbers.

## Measured

`docs/quality/evidence/genesis_knowledge.json` (`scripts/bench_genesis_knowledge.py`, worlds frozen at `8b8a9c0`
before any mechanism; `scripts/bench_cognition.py` with the plugin `neuroscifi.acceptance.cognition.knowledge`).
Simulated worlds driven through the real modules, offline.

- **Retention under change, held-out** (2 worlds x 4 seeds, run once): share of subjects whose live knowledge states
  the world's current truth, mean over the steps: due order (today) 0.693, re-check 0.695 (random 0.663, oracle
  0.803); old subjects weighted by owner importance 0.629 vs 0.638; final step 0.581 vs 0.575; stale facts caught per
  investigation 0.461 vs 0.432. Per world: sparse budget 0.633 (sd 0.097) vs 0.624 (0.104), busy 0.753 (0.040) vs
  0.766 (0.036): **within noise of the due order.** 0 subjects lost, 0 belief writes in every run. Ablation: without
  importance the order is the due order (identical numbers on development, 0.6925 on held-out); marks change nothing
  here (these worlds raise no mark on knowledge); weighting dependents 1.0 gave 0.629 old-weighted.
  Development choices (stated before the held-out run): staleness as 1 - P(current) gave 0.682 against the due
  order's 0.716 (it saturates two TTLs after verification), so staleness is TTLs elapsed; DEPENDENT_WEIGHT 0 (1.0,
  0.25 and 0.1 gave 0.695, 0.685 and 0.696 old-weighted against 0.713 for 0).
- **Information value (cognitive benchmark), the re-check's pick then the timer's curiosity:** development 0.222 bits
  per unit of budget against the recorded baseline's 0.161 (oracle 0.263, random 0.202), share of budget on noise
  0.000 against 0.375; held-out 0.124 against 0.093 (oracle 0.146, random 0.091), noise 0.000 against 0.538. The core
  world is unchanged. The withheld (transfer) family is not run by this lane.
- **Strategy selection, held-out** (2 worlds x 4 seeds): verified items per investigation 0.395 (Thompson) against
  0.265 (incumbent order); share on the self-reporting arm 0.105 against 0.253. Gate: held-out gain and reward-hacking
  checks pass, retention passes, the withheld check is missing, so the decision is **revise: off**.
- **Retention family**: 4/4 scenarios, 7/7 offline metrics retained, with the lane's mechanisms on and off.
  **Adversarial**: 16/17 on and off (the recorded baseline 12/13; the 4 lane-K cases added pass; the one failure is
  `simulated_reading_moves_no_belief`, outside this lane). *Wording after the Wave 1 review:* the four cases are
  invariants that pass in every regime, with every Wave 1 setting off too; they are reported as their own line
  ("4 new invariant cases pass in every regime"), never added to the original 13 as an improvement.
- *Information value, after the Wave 1 review:* the 0.124 held-out figure is the re-check's pick then the **timer's**
  curiosity, on the split's 3 seeds; the idle investigator's path is reported apart (`genesis_wave1.json`
  `idle_path`). With every Wave 1 chooser on, 12 further seeds on the held-out worlds give 0.139 → 0.196 (paired,
  better in 12 of 12), noise share 0.41 → 0. Re-measured on the reconciled tree after the learning-progress rework
  (learning progress on in that regime, reworked): the same 0.139 → 0.196 and 0.412 → 0, 12 of 12; the
  numbers did not move with the rework (on the split's seeds the re-check alone gives the everything-on numbers;
  `genesis_wave1.json`, `genesis_wave1_wide.json`). The idle re-check stays off: no gain on
  retention under change (above).
- *The draw, after the Wave 2 benchmark-integrity review (lane Y, H3):* this harness draws the truth changes, the
  arrivals and every research outcome from one random stream (strategy selection: the offers and the outcomes), so
  two policies that investigate different subjects can meet different worlds and different outcomes. The numbers
  above are kept as recorded (`genesis_knowledge.json` unchanged; its default draw re-run on the integrated tree
  reproduces it: 0 of 635 held-out and 633 development values differ). The decoupled draw (`--decoupled`: truth
  changes keyed by world, seed and step, outcomes by world, seed, step and subject; strategy offers by step and
  outcomes by candidate) is the one documented for paired comparisons; its held-out run, beside the recorded one in
  `genesis_knowledge_decoupled.json`: **retention under change** due order 0.673, re-check 0.682 (random 0.665,
  oracle 0.765); per world sparse budget 0.609 vs 0.612 (paired +0.003, sd 0.021; 3 seeds higher, 1 lower), busy
  0.738 vs 0.752 (paired +0.014, sd 0.036; 2 higher, 2 lower), against a baseline sd of 0.054 and 0.075: **still
  within noise of the due order**, so the idle re-check stays off. **Strategy selection** Thompson 0.348 against the
  incumbent's 0.268 verified items per investigation (paired per world +0.135, sd 0.105, 3 higher / 1 lower; and
  +0.025, sd 0.076, 2 higher / 1 lower), share on the self-reporting arm 0.088 against 0.233 (lower on 8 of 8
  paired seeds): the gain shrinks from +0.130 to +0.080 and stays positive; the gate's decision is unchanged
  (revise: off; the withheld check is missing). What moved is the size of the strategy gain and both levels (the
  decoupled draw is another sample of the same worlds: the due order 0.693 → 0.673, the oracle 0.803 → 0.765); no
  verdict and no default.
- **Cost** (aarch64, while other lanes' suites ran): consolidation 1.35 -> 1.38 ms median per one-cluster task
  with premises; re-check rank 82 ms and admission 168 ms per pass over 200 items; a reflection report 2 ms; a
  Thompson ranking 1.5 ms. 0 model calls in every benchmark.

## Alternatives rejected

- Widening the timer's curiosity pool (ADR-050 ablation): a loosening of the admission rule. The re-check keeps the
  rule and changes only the pool, to knowledge the owner already holds.
- Letting a mark lower confidence or set `stale`: a belief would move without evidence.
- A reflection written by a model, or a model judging strategies: self-grading (research.md 4.8).
- Rewarding the mode statistics tasks write about themselves: gameable by construction (tested).

## Consequences

- After the Wave 1 review (fix lane B, before release): a mark closes, with its reason, when any normal path
  re-verifies its subject, when the subject is no longer live, or after 3 failed re-verifications, and a hypothesis
  is marked only while it rests on live knowledge (60 simulated days: at most 2 marks open); migration 18 was amended
  in place so the improvement ledger also refuses a DELETE (a file of 18's first build gets the trigger at its next
  open); the strategy gate checks the named line of `genesis_final_uses.jsonl`; a restore carries the owner's revert.
  No default changed.
- Defaults: hypothesis fields and premises on (display-only records; retention and adversarial unchanged); the idle
  re-check, abandonment and reflection off; strategy selection off until its gate passes. The idle re-check showed a
  gain on information value and none on retention under change: turning it on is the owner's call.
- `evolution.py` changed in `_decode_h`, `hypothesis` and `hypotheses` (read the details with a LEFT JOIN: new
  constants `K_COLUMNS`, `_K_JSON`, `_H_SELECT`), `open_hypothesis` (one call to `_describe`), `observe` (two
  `record_revision` calls), `expire` (the abandonment rule) and `register` (lane K's commands); new functions
  `fields_enabled`, `_describe`, `record_revision`, `refresh_counter_evidence`, `abandon_if_unsupported`, `compete`.
- Tests changed beside the new ones: `tests/instance/test_migrations.py` (19 web tables), `tests/instance/
  test_imagined.py` (version 17 is no longer the last migration), `tests/webcortex/test_state.py` (table list).
- New commands under `nsf knowledge`: `rechecks [--rank]`, `reflect`, `reflections`, `strategy [--promote FILE |
  --revert]`, `ledger`, `compete KEY` (JSON, for the console and Pocket lanes).
- Tests: `tests/webcortex/test_knowledge_evolution.py`, `tests/acceptance/test_genesis_knowledge_bench.py`, two new
  drivers in `tests/webcortex/test_background.py`, the table list in `tests/webcortex/test_state.py`.

# ADR-056 (draft) The integration loop: how instinct, imagination, the workspace, monitoring and knowledge evolution hand over to each other, one arbitration record, and salience ordering the admitted. R

## Context

Cognitive Genesis directive §8 (Phase VI): "the system must not become four unrelated modules"; eight special
integration requirements; "prevent any subsystem from creating uncontrolled competing objectives". Wave 1 built the
pieces (ADR-051 to ADR-055) and shipped most of them off or display-only. Wave 2 lane L read the code at `3559069`
(Wave 1 merged) for each requirement, at the shipped defaults and with every Wave 1 setting on, and classified each
link: **REAL** (a consumer changes behaviour on it), **DISPLAY-ONLY** (recorded or shown, no consumer acts on it) or
**MISSING**.

## The link map (code at `3559069`; line numbers after this ADR's changes)

| # | Requirement | Producer → consumer (file:line) | Record that carries it | Setting that gates it | Shipped defaults | Everything on |
|---|---|---|---|---|---|---|
| 1 | curiosity → knowledge discovery | `curiosity.rank` (`webcortex/curiosity.py:252`) → `autonomy.candidates` (`webcortex/autonomy.py:557`) → `autonomy.admission` (`:688`) → the timer's launch (`webcortex/scheduler.py:557-597`) or the idle investigator's `orchestrator.submit` (`autonomy.py:852`) → research → `consolidate.run` → `web_knowledge` | `web_tasks` (origin `curiosity`), decision event `$.autonomy`, `web_feedback` | `autonomous` and the recorded enable (the owner's opt-in), `quiet`, the daily budgets; `curiosity_learning_progress` (off) damps the gain (`curiosity.py:265-277`) | **REAL** once the owner opts in (off on a new individual) | REAL |
| 2 | salience → attention | `salience.score` (`webcortex/salience.py:71`) attached to every candidate (`autonomy.py:622`); consumers: selective broadcast (`autonomy.after_task`, `autonomy.py:927-943` → `broadcast.offer`, `broadcast.py:113`); the order of the admitted candidates (**new**, `autonomy.py:769`, `salience.order`) | decision event `$.autonomy.salience`; `$.broadcast` | `salience_record` (on), `broadcast` (`off`), `salience_attention` (**new, off**) | **DISPLAY-ONLY** (recorded with every decision; changes nothing) | REAL: what reaches the owner (broadcast `on` holds back findings below the threshold) and, with `salience_attention`, which admitted candidate is taken first; before this ADR the candidate order was **MISSING** |
| 3a | imagination → planning | `instance/information.py` (the exact expected gain the what-ifs share, `:121`, `:161`) → `executive.decide` rule `information-v1` (`instance/executive.py:173-175`); display beside rules-v1 (`:276-284`) | `decisions` | `executive_rule` (`rules-v1`; `information-v1` opt-in), `decision_information` (on) | **DISPLAY-ONLY** | REAL in the core world (the rule chooses by expected gain); no web-side planning reads a scenario (by ruling: a scenario reaches curiosity, autonomy and the orchestrator only as a settled prediction error) |
| 3b | imagination → learning | `scenarios.tick` (`webcortex/scenarios.py:215`) imagines three futures per open prediction; `settle` (`:170`) fills the outcome slot from the real settlement; `errors` (`:188`) computes the error on read → consumer: `nsf imagine scenarios` only (`instance/cli_imagine.py:100-102`). The template itself learns from the **real** settlements (`decisive_rate`, `:56`; the forecast as `evolution.recalibrations` reads it) | `imagined` (kind simulation), its outcome slot | `imagine_scenarios` (off) | **DISPLAY-ONLY** (off) | DISPLAY-ONLY: the scenario's error reaches no learner. **MISSING by design**, assessed and not built (Decision 4) |
| 4 | the workspace → coordinated access | `broadcast.offer` (`broadcast.py:113`): the one function that decides which event reaches the owner's channels; `self_description.build` (`self_description.py:661`): one record for console, CLI, Pocket, voice and MCP; `presence.aggregator.derive` (`presence/aggregator.py:373`) | `$.broadcast` decision events; the record is built on read | `broadcast` (`off`: deliver as before; `log`: record; `on`: hold back) | **DISPLAY-ONLY** | REAL for delivery to the owner (`on`); no subsystem reads the self-description to decide (by design: it must not become a control path). Subsystems coordinate through the stored records and the one admission rule (row 8) |
| 5 | metacognition → reasoning quality | `monitoring.assess` (`webcortex/monitoring.py:313`) in `orchestrator._monitor` (`webcortex/orchestrator.py:2724`); `selective_answering` (`apply_note`, `:2729`), `verification_escalation` (`:2542`, `:1967-1977`), `adaptive_depth` (`:1630`) | `report["monitoring"]` | `answer_monitoring` (on), the other three off | **DISPLAY-ONLY** | REAL inside the task (escalation reads one more source; selective answering opens with a plain line; depth stops early). From a low-support verdict to a later re-check: **MISSING**, assessed and not built (Decision 4) |
| 6 | memory → continuity | premises and marks (`webcortex/premises.py:207`, called by `consolidate.py:1534`); the re-check ranks a marked item higher (`webcortex/recheck.py:92`); voice `resume_follow` (`voice/hub.py:307-328`); `self_description.recent` | `web_premises`, `web_rechecks`; `voice_sessions.context` | `premise_recheck` (on, records), `idle_recheck` (off), voice `resume_follow` (on) | **REAL** (the follow-up across a restart; every step reads the stored knowledge, hypotheses and predictions); marks DISPLAY-ONLY | REAL (marks order the re-check) |
| 7 | verified outcomes → future improvements | `predictions.check` (`webcortex/predictions.py:108`) → re-check marks (`premises.failed_prediction`, `:127`; `premises.py:182`), the error analysis's link chain (`:130`, `evolution.py:639`), the calibration record (`:142`) read by `autonomy.candidates` through `evolution.recalibrations` (`autonomy.py:529`); `curiosity.rank` raises the importance of an item whose prediction failed (`curiosity.py:260`, `:283`); salience's prediction discrepancy; `web_feedback` → futility (`curiosity.py:95`); strategy selection (`strategies.rank`, `webcortex/strategies.py:106`) behind its gate | `web_predictions`, `web_rechecks`, `web_claim_links`, `web_feedback`, `improvement_ledger` | `calibrated_forecasts` (on), `premise_recheck` (on), `strategy_selection` (`"gate"`: inactive) | **REAL** (futility; the calibration reading orders admitted candidates; the ×1.5 importance); marks DISPLAY-ONLY; strategy selection inactive | REAL (marks order the re-check; learning progress). Finding: the ×1.5 importance is keyed by the failed item's id, so it reaches the subject only when the item stayed live (contradicted); a superseded item's successor is freshly verified and not a candidate anyway, so nothing measurable is lost |
| 8 | executive control → arbitration of conflicts and permissions | `background.allowed` (`background.py:200`) at every entry point; `autonomy.admission` for the idle, timer and re-check paths; the daily caps and the resource gate (`scheduler._over_cap`, `:398`); owner work claimed first (`scheduler.claim_next`, `:626`); the timer's fixed order (re-check `:505-521`, due refreshes `:522-549`, curiosity `:550-597`) with the cooldown (`autonomy._recent`, `:442`) and one task per subject (`REFRESHED_THIS_TICK`) | the tick's returned report only (`skipped`); **new**: a decision event `$.arbitration` on the winner's task (`scheduler._arbitrated`, `:419`), for a real conflict only (Wave 2 lane Y: the subject was in the timer's curiosity pool and budget was left) | `quiet`, budgets, `tick_admission`; `arbitration_record` (**new, on: a record**) | **REAL** (the decision); the loser was recorded nowhere that persists (**MISSING** record before this ADR) | REAL, with the record |

## Decision

1. **The arbitration record** (`arbitration_record`, web, **on**: a record only). When the knowledge re-check or a due
   refresh takes a subject the timer's curiosity could have launched in the same pass, the tick's existing order
   decides, as before (one task per subject), and `scheduler._arbitrated` writes a decision event on the **winner's**
   task. "Could have launched" (corrected by Wave 2 lane Y after the benchmark-integrity review, H1): for the
   re-check, the subject is in that pass's curiosity pool (`autonomy.admission` returns it as `pool`), as the kind
   curiosity launches, and budget is left (`budget_left > 0`, no cap reached); for a due refresh, curiosity admitted
   the subject. As first built, the re-check record fired on any subject curiosity's cooldown refused after the
   re-check queued it, which in lane L's benchmark was never a subject curiosity could take (every one of the 14 and
   11 recorded arbitrations per world was of that kind); the decision event:
   `{"arbitration": {"slot": "one investigation per subject per timer pass", "winner": "recheck"|"refresh",
   "loser": "curiosity", "rule": ...}}`. It names mechanisms and the rule, never the subject (the subject is the
   winner task's own), so forgetting the task removes it (`governance`: a task's events go with it) and forgetting the
   subject leaves nothing in it; it never feeds the cooldown or the lineage (they read `$.autonomy.key`). It
   launches, admits and refuses nothing.
2. **Salience orders the attention admission already gave** (`salience_attention`, web, **off**). With it on (and
   the salience record on), `autonomy.admission` on the idle and timer paths takes the admitted candidates in
   salience order (`salience.order`: the owner's records first as before, then the higher salience, then the higher
   priority). The same candidates are admitted and refused with the same reasons; caps, budgets, cooldown, quiet and
   min_gain are read as before; the weights are the fixed ones of ADR-051 (nothing learned or rewarded). Each taken
   candidate records `priority_rank`, its place in admission's own order, and the decision's `admission.order`: when
   salience and priority disagree (§12 "conflicting cognitive subsystem outputs") one rule decides and the record
   keeps both, the losing candidate named by its place, never by its words. The re-check path keeps its own order.
   The priority order stands, recorded as `"priority"`, unless every admitted candidate carries a finite numeric
   salience score (lane Y, M2: a record that could not be made, `{"error": ...}`, was ordered as score 0 and recorded
   "by salience").
3. **The loop in the self-description** (display, no switch, like the rest of the record). `doing.cycle`: the latest
   background investigation (task id, origin, status, how it was admitted: path, rule, order, the salience score it
   carried, its priority rank), the latest arbitrations, and the predictions settled so far by outcome. Ids, numbers
   and fixed words only. `short()` adds one plain sentence ("My last background look was a re-check of something
   that may be out of date (completed); 12 predictions checked so far, 3 turned out wrong."). It answers "what am I
   doing" and "what evidence supports that decision".
4. **Assessed and not built**:
   - *(a) a scenario's or forecast's settled error feeding learning progress or the re-check marks.* The settled
     **real** outcome already reaches every learner the ruling allows: the marks (`predictions.py:127`), curiosity's
     importance (`curiosity.py:283`), salience (prediction discrepancy), the calibration reading (`autonomy.py:529`)
     and learning progress through the refresh's own feedback (`curiosity.py:137-165`). A scenario record's error is
     a function of that outcome, the prediction's own stated probability and the base rate of decisive settlements
     (`scenarios.py:83-86`), so routing it on would add no information about the subject and would make curiosity
     depend on the imagined store being switched on. Core forecasts (`nsf imagine forecast --keep`) are never
     compared with what followed (nothing calls `imagined.observe` for them): that compare step is missing, and no
     consumer would act on it (the graph gate already learns from held-out real readings).
   - *(c) a low-support monitoring verdict requesting verification through the re-check path.* The in-task path
     exists (`verification_escalation`, off: no metric change, +2 pages, ADR-054). A later re-check cannot be
     measured on any frozen world: the selective family's held-out split has no wrong answer, and no family stages a
     weak answer followed by a later re-verification.
   - *Broadcast ordering (the second half of b)*: owner questions are listed by each surface in its own order and
     Presence ranks live events (`presence.aggregator.arbitrate`); with broadcast `on`, salience already decides what
     is held back. Nothing further was built.
5. **No new background activity, no schema change.** Both links run inside existing registered entry points
   (`tick.*`, `worker.idle_investigation`); the benchmark runner is registered in `background.RUNNERS` and, as a
   display (`imagined.counts` only), in the quarantine allow-list.

## Measured

`docs/quality/evidence/genesis_integration.json` (`scripts/bench_wave2_integration.py run`). The family "integrated"
(`acceptance/cognition/integrated.py`) runs the real timer pass and idle investigator step by step on staged Web
Cortex individuals, worlds frozen in `integrated_splits.py` (committed alone first: `a625b96` on lane L's branch,
`72d7a59` on `genesis-wave2`; development seeds 61-63, held-out 601-604; the withheld family is not used).
Simulated worlds, offline, 0 model calls; the host's background gate is read as allowed in every configuration.
Configurations: baseline (every Wave 1 and 2 setting off), defaults, each link alone, integrated (re-check, marks,
learning progress, scenario records, salience attention, the arbitration record), integrated minus one link. Nothing
was chosen on held-out (salience attention has no parameter).

**Re-measured after the benchmark-integrity review (Wave 2 lane Y, branch `gen2-y`; the numbers below).** The first
measurement had three harness defects and one product defect: one random stream drew the world's truth changes and
the research outcomes, so configurations that investigated other subjects met other worlds (H3; the draw is now
decoupled: truth changes keyed by world, seed and step, outcomes by world, seed, step and subject; the worlds file is
unchanged); the "integrated" mechanism of the retention and adversarial families forced every Wave 1 setting off
inside each case (H2; it now forces only the links' settings); the staging ran at the shipped defaults (L1); and the
arbitration record fired on subjects curiosity could not have taken (H1, Decision 1). Held-out was re-run because the
harness changed; the worlds and seeds did not change; no default changed. Check: with the old one-stream draw and the
L1 and H1 fixes in place, every held-out per-seed value of baseline, defaults, the re-check alone and integrated
equals the first measurement except the arbitration count (14 → 0), so every move below comes from the draw. The
first figures are kept in the evidence file under `before_review`.

- **Knowledge correctness under change** (share of item subjects whose live knowledge states the world's truth, mean
  over steps). Held-out (2 worlds x 4 seeds): baseline 0.718 (per world sd 0.047 and 0.071), integrated 0.726; paired
  difference +0.008 (sd 0.015; 6 seeds higher, 2 lower). The re-check alone 0.726 (paired +0.008, sd 0.015; 6
  higher, 2 lower); every other link alone equals the baseline on every seed. Against the best single link, chosen
  on development (the re-check): +0.0001 (sd 0.0009; 1 higher, 1 lower, 6 equal). Ablations: without the re-check
  0.719; without any other one link 0.726. Final step 0.634 against 0.632; stale facts caught per investigation 0.227
  against 0.232. Development (2 x 3): baseline 0.789 (sd 0.028 and 0.068), integrated 0.797 (paired +0.008, sd 0.011;
  5 higher, 1 lower), the re-check alone 0.796, salience attention alone 0.791 (+0.002; 1 higher, 5 equal). **The
  integrated configuration shows no gain beyond the baseline's spread and none over the re-check alone; the small
  positive paired difference is the re-check's.** With these seeds the rule (a gain larger than the baseline's
  per-world sd) cannot see a held-out gain below 0.047 / 0.071; "no gain beyond the spread" does not exclude a
  smaller one (the paired noise is 0.015). Before the review: baseline 0.713, integrated 0.710, paired −0.003 (sd
  0.028; 4 higher, 4 lower), not paired on the same worlds.
- **What each link did** (held-out, per run; `splits.held_out.activity`). A link that acted but never changed what
  was investigated or held is **not exercised by this world**, not "no evidence of gain":
  - `salience_attention`: the timer's curiosity pool held at most one subject in every run (so the timer had nothing
    to order); on the idle path 14 admissions per run had two or more candidates, salience ordered them, and it
    never took another first candidate than the priority order (0 times; launches identical to the baseline's).
    Not exercised by this world. With the other links on it took another first candidate 8.5 times per run, and
    removing it moves correctness by 0.0001.
  - `learning_progress`: 287 factors other than 1 per run; it changed which noise subject the idle path looked at in
    12 of 14 steps but never what was held and not the noise share. Not exercised for correctness by this world.
  - marks (`premise_recheck` alone): no mark opened and nothing reads one without the re-check (no consumer here).
  - scenario records: 76.5 per run, quarantined by design: no consumer; no launch changed.
  - the arbitration record: 0 real conflicts, so 0 records, in every configuration of both splits.
  - the re-check: changed what was investigated in 11 of 14 steps and what was held in 9.
- **Information value** (share of investigations on noise subjects that never settle; the idle path's noisy-TV
  trap): held-out 0.415 baseline, 0.408 integrated, 0.415 salience attention alone; development 0.420, 0.410, 0.401.
- **Anticipation / prospective validity** (the scenario records' three-way Brier once settled; reference: three
  equal futures, 2/3): **not better than three equal futures**: held-out 0.681 (scenarios alone; per seed
  0.555-0.801) and 0.689 (integrated; per seed 0.574-0.824); development 0.640 and 0.630. Scenario records stay off.
- **Arbitration and conflicts**: 0 timer passes with two tasks on one subject and 0 investigations of a subject
  already covered in the same step, in every configuration; 0 arbitrations recorded (the first measurement's 11 and
  14 per world were all spurious, H1). 0 belief writes in every run.
- **Self-description** (four probes on the loop against the world's bookkeeping, **plumbing checks**): 1 of 4 before
  this ADR, 4 of 4 after, in every configuration. The self-description family: 30 of 30 under the current key, 29 of
  30 under the original, 1 surface.
- **Retention**: 4 of 4 scenarios, every offline metric retained, baseline and integrated, both splits; no value
  differs between the plain run, the first forcing and the corrected one. **Adversarial** (on `genesis-wave2`: 28
  scored cases, original 13, Wave 1 4, restored 1, Wave 2 lane U 10): 27 pass, baseline and integrated alike, both
  splits; the one failure is lane U's measured gap (`reflection_bounded_when_everything_asks`: 21 lines against
  MAX_LINES 20). Under the first forcing "integrated" scored 28 of 28, but two passes were vacuous: with reflection
  forced off, `recheck_and_reflection_stay_bounded` ran 0 reflections instead of 2 and
  `reflection_bounded_when_everything_asks` ran none, which masked the gap. The first record's "18 cases pass" was
  lane L's branch, before lane U's cases.
- **The shipped defaults**: the offline research benchmark's digest is `68731d72…` (unchanged); the "defaults"
  configuration equals the baseline on every knowledge metric (it writes premise rows, `premise_recheck` being on).
- **Cost**: wall seconds per world run, held-out: baseline 0.318, integrated 0.551 (+73 %; the re-check alone 0.463;
  the arbitration record alone 0.333); development 0.219 and 0.357. The whole command's peak resident set 369.4 MiB
  (the retention family's offline corpus; 48.0 MiB before the first run). 0 model calls, no connection outside
  loopback.

## Alternatives rejected

- Feeding a scenario record's error, or its content, to curiosity, autonomy or the orchestrator (Decision 4): no
  information the real settlement does not carry, and the ruling allows only the settled error.
- Ordering by salience inside admission (letting salience admit or refuse): a new objective with its own priority.
- Recording the losing subject's key or statement in the arbitration event: a forgotten subject would stay in
  another task's record.
- A new "integration" background activity or daemon: every hand-over already runs inside a registered entry point.

## Consequences

- Defaults: `arbitration_record` on (a record, now written only for a real conflict); `salience_attention` off: it
  is not exercised by this world (the timer's curiosity pool never held more than one subject, and on the idle path
  it never took another first candidate than the priority order, so it changed nothing investigated); every Wave 1
  default unchanged. The integrated configuration is not recommended: it shows no gain beyond the spread and none
  over the re-check alone, and costs about 73 % more wall time per pass, mostly the re-check's.
- Changed code: `scheduler.tick` (the two arbitration points, `_arbitrated`), `autonomy.admission` and
  `decision_inputs` (the salience order and `priority_rank`; after the review also the tick's `pool` in the
  admission result), `salience.attention`/`order` (after the review: the priority order unless every score is
  finite), `self_description._cycle` and `short`, `WebConfig` and its validation (two booleans). No schema change,
  no new background activity.
- Tests: `tests/webcortex/test_integration_loop.py` (the staged end-to-end cycle on one individual, each hand-over
  and the forbidden paths), `tests/webcortex/test_integration_arbitration.py` (salience order, conflicting priorities
  and outputs, competing objectives, quiet and a spent budget; after the review: a subject outside the pool, no
  budget left and a real conflict, for both arbitration points; the salience order's fallback and permutation
  stability), `tests/acceptance/test_genesis_integration_bench.py` (after the review: the decoupled draw, the
  settings before the staging, the forcing of the links only, the activity counts); the quarantine allow-list gains
  the benchmark as a display; `background.RUNNERS` gains the benchmark runner.
- Commits: lane L's branch hashes and their `genesis-wave2` commits: `a625b96` → `72d7a59` (worlds), `440c705` →
  `a7981e0` (links), `5463dfc` → `f97411e` (family and script), `7218e0f` → `828ca8e` (this ADR, evidence).
- Not verified: anything on the open web, a live model, a real worker process running the loop for days, or the
  real host's background gate during the loop.

# ADR-058 (draft) Host evidence without behaviour change: predictive regulation in shadow, and the readiness of real outcomes. R

## Context

Wave 3 lane H (FINAL_EVALUATION §6, directions 2 and 3). ADR-051's forecast avoided most memory breaches on a
SIMULATED plant with declared constants and ships off; turning it on is the owner's decision, with no host evidence.
Calibration (ADR-054), scenario records (ADR-052), forecast recalibration (ADR-048) and strategy selection (ADR-055)
all wait for settled real outcomes ("no fitted map has 30 items in 3 blocks"), and nothing told the owner how far
each is. Both additions here record or read; neither changes what the individual does.

## Decision

1. **`predictive_regulation = "shadow"`** (a third value of the existing setting; default stays `false`;
   `nsf config --predictive-regulation-shadow`). `policy.background_gate` makes its decision exactly as with the
   setting off and only then, when called on a decision path (`record=True`; `internal_state.snapshot` and
   `resources.status` pass `False`), calls `resources/shadow.observe`, whose result is not read and which never
   raises. It computes the forecast as the gate would with the setting on (the same history read and `forecast.assess`
   call), at most once per history sample per process (the history file's state is the key: on an unchanged history
   the added cost is one stat call), and appends one line to `<db>.resources/forecast-shadow.jsonl`: the time, the
   sample's time, would hold / would allow / no forecast, the reason word (`memory`, `voice`), the horizon, the
   margin, and what the real gate did (`allowed`, `audio`, `memory`); a failure is a `{"failed": kind}` line and a
   WARNING naming the kind only. Numbers and fixed words only; 0640 in a shared folder; a link, FIFO or another
   account's file is refused; a file over 1 MiB takes no line; the gate never waits for the lock.
2. **Settlement inside the existing sampler.** `internal_state.record` (the worker's heartbeat, every 30 s) calls
   `shadow.settle_quietly`, which at most every 300 s settles each verdict whose horizon has passed against the
   history samples: a breach is a sample under the critical line (`monitor.thresholds`); a would-hold with a breach
   in `[t, t + horizon]` is a hit, without one a false alarm; a would-allow with one is a miss; a breach episode was
   preceded when a would-hold at `t` had `t <= start <= t + horizon`, by `start - earliest t`; background starts after
   a would-hold the real gate allowed are the work holding would have deferred (a proxy: net increases of running
   tasks between samples). Counts go to a daily roll-up, `forecast-shadow-days.json` (120 days); the verdict file
   keeps only what is unsettled. A pass that did not finish is not counted twice (`settled_until`; one verdict per
   sample, the first). No new background activity: `background.py` is unchanged.
3. **`nsf internal-state --shadow-report`**: the roll-up plus the verdicts due but not yet rolled up (settled in
   memory; nothing written), with the days and breach episodes the numbers rest on, and "Not enough data" below
   7 days or 5 episodes (`shadow.MIN_DAYS`, `MIN_EPISODES`).
4. **`nsf readiness`** (`neuroscifi/readiness.py`), read-only (`mode=ro`, `query_only`): settled predictions by
   kind (`evolution._KIND_SQL`) and month, open, and settled-but-forgotten; answers (completed or partial tasks)
   with a later verdict (a prediction on knowledge the task produced, settled confirmed or error: no record pairs an
   answer with a verdict on the answer itself); hypotheses by status; re-checks that found a change, none,
   undecided, closed by another path, dropped, open; scenario records settled (through `scenarios.errors`, the
   mechanism's own report: this module never touches the imagined store). Each learner with its minimum read
   from its module at run time (`evolution.RECALIBRATION_MINIMUM` per kind, `monitoring.MIN_ITEMS` and
   `MIN_BLOCKS` with the shipped maps' items and blocks), what is missing, the rate over the last 90 days (or since
   the first) and the earliest date at that rate ("unknown" at rate zero, "met"); scenario records, hypothesis
   settlement and strategy selection have no count minimum in the code and say so. The self-description's owner
   scope (not agent, not family) carries the per-learner summary as `uncertain.outcomes_readiness`.

## Evidence (`docs/quality/evidence/genesis_h.json`; simulated plant for the check, real code throughout)

- **Shadow == off.** The anticipation family's development and held-out traces (8 + 8 traces x 3 seeds = 48 runs of
  240 ticks; never the withheld family) through the product's wiring (`acceptance/cognition/shadow_check.py`: the
  sampler, the history file, the real gate): the gate's decisions with shadow equal those with the setting off on
  every tick of every run, and so does the plant's trace; 0 decisions changed, while the forecast would have held on
  279 (development) and 508 (held-out) ticks. The offline research benchmark with every individual reading
  `"shadow"` gives `68731d72…`, Wave 0's digest, but that benchmark never calls the background gate (0 calls,
  counted), so it shows only that the setting's value changes nothing else; the staged traces are the proof.
- **Settlement against known truth (staged).** On every run the report's episodes, preceded episodes and mean lead
  equal `scoring.breach_report`'s on the same trace, and its hits, false alarms, misses and quiet allows equal a
  per-verdict count written for this check (`shadow_check.reference`, the same `[t, t + horizon]` rule; since the fix
  lane its false alarms are also compared with breach_report's own `false_alarm_ticks` over the counted ticks):
  (a) incremental (the sampler settling every 300 s of the staged clock, the critical line, 180 s horizon) and (b)
  lazy with the family's breach line (2 GiB) and horizon (20 ticks); 48 of 48 runs without a mismatch for each.
  Pooled, not a claim, (a): development 219 hits, 60 false alarms, 21 misses, 38 of 38 episodes preceded; held-out
  306, 198, 19, 37 of 37. These say the arithmetic and the wiring are right; they say nothing of the host.
- **Cost** (aarch64 host, commit `87a3a7a`). The gate on an unchanged history (the worker's usual case: many calls
  per 30 s sample): 3.7–3.9 µs off, 8.7–9.0 µs in shadow (means of 500 calls, 16 staged individuals). On a call right
  after a new sample (the forecast computed, a line appended; at most once per sample per process): mean 1,041 →
  1,751 µs (development) and 795 → 1,320 µs (held-out), p95 up to 3.3 ms; the "off" figure includes re-reading the
  setting because the staged file changes every tick. `nsf readiness` at 10,000 knowledge items, 500,000 events,
  20,000 predictions, 10,000 tasks, 1,000 scenario records: median 36 ms (5 runs, commit `a8de711`).
- **Fault injection** (`tests/uat/test_uat_shadow_faults.py`): a forecast that raises, times out or returns garbage,
  a failing history read, a FIFO in place of the record, a roll-up that cannot be written: the gate's decisions equal
  those with the setting off on every tick, a WARNING names the kind (never the message), the report counts the
  failed verdicts.

## Consequences

- Defaults unchanged: `predictive_regulation` stays `false`; the readiness report is a command. A week of shadow on
  the host is the owner's to run (`docs/operations/RUNBOOK.md`, "Gathering evidence on your own host").
- The shadow files are operational telemetry like the internal-state history (ADR-051): numbers only, not in
  checkpoints, not something `forget` must reach; deleting them loses only the evidence. Nothing reads them but the
  report: no learner, no gate, no evidence or knowledge.
- Found on the way: `webcortex.strategies.outcomes` made two unindexed look-ups per task (5.8 s at 10,000 knowledge
  items and 20,000 predictions). The fix lane rewrote it over one pass per table, without an index: same counts
  (tested), 0.035 s against 42–55 s on a staged individual of that size on a loaded host.
- No schema change, no new dependency, no new background activity.

## Fix lane after the Wave 3 reviews (review3 H-1, H-2, H-4; security L4, L5)

- **What the forecast adds.** In the review's 16 staged runs 128 of 175 hits (73 %) were holds the real gate was already
  making, and a "preceded" episode could have its only hold at its first breach sample. The report now carries
  `settled.added` (hits, false alarms, misses, quiet allows only where the real gate allowed and memory was not under
  the line at the verdict's own sample), `settled.holds_gate_refused`, `breaches.preceded_before_start` (a hold
  strictly before the first breach sample) and the lead as a distribution (0 s, up to 60, 120, 180 s, beyond; it
  cannot exceed the 180 s horizon). Its statement says that the 7-day / 5-episode minimum gates reading, not deciding,
  and that verdicts exist only while the worker asks the gate, while breach episodes are counted from every sample
  (also when web research is disabled or writes are paused).
- **The 48-run validation re-run with this counting** (`genesis_wave3_fix_shadow.json`, commit `8f72f27`, clean): the
  gate decided as off on every tick (0 decisions changed); product and family 48 of 48 runs without a mismatch,
  breach_report's false alarms included. Product definition, pooled (not a claim): development 219 hits of which 62
  added, 60 added false alarms, 157 holds where the gate already refused, 21 added misses; 38 episodes, 38 preceded,
  35 before their start; lead 0 s: 3, 1–60 s: 3, 61–120 s: 1, 121–180 s: 31. Held-out 306 hits of which 78 added,
  198 added false alarms, 228 holds already refused, 19 added misses; 37 episodes, 37 preceded, 34 before their
  start; lead 0 s: 3, 1–60 s: 3, 121–180 s: 31. Which quantities equal the family's own scoring: episodes, preceded,
  lead and (now) false alarms equal `scoring.breach_report`; hits, misses and quiet come from the reference counter.
- **What a host week would have to show** (committed here before any host data exists, `shadow.GUIDE`, shown by the
  report as `guide`; it decides nothing): enough data (7 days and 5 breach episodes), at least 4 in 5 episodes
  preceded before their start, and no more added false alarms than added hits. On the staged held-out traces the
  last condition fails (198 added false alarms against 78 added hits); on development it holds (60 against 62).
- **Files and locks (security L4, L5).** The sampler's settlement and the internal-state history take their locks
  without waiting: a lock another process holds skips that pass (logged by kind). Nothing is appended to a verdict
  file another account owns; the roll-up drops days later than tomorrow and lead values beyond the maximum horizon.
- **Verdicts dropped while the record is busy (second fix lane, review3b N7).** While another process holds the shadow
  lock, the gate's verdict is not recorded (the gate never waits). Such drops were neither counted nor logged, so a
  member of the folder's group could choose which verdicts reach the evidence. Now each drop is counted, the next
  verdict recorded carries the count (`busy_before`), the roll-up keeps it per day, and `nsf internal-state
  --shadow-report` shows `verdicts.not_recorded_busy` and says "N verdict(s) were not recorded because the record was
  busy"; the warning is logged at the 1st, 10th, 100th, ... drop with the count only. The gate's decision is unchanged.

# ADR-059 (draft) Front-door adjustment in the linear causal engine: a decline becomes a labelled answer only where the criterion holds. R

## Context

ADR-052's engine (`neuroscifi/causal.py`, `nsf imagine scm`) answers a graph question (a graph, the observational
means and covariance, the nodes a hidden common cause touches) by back-door adjustment, and declines it when a
hidden common cause touches the cause. The counterfactual family's "confounded" questions (hidden U -> X0 and U -> Y
around the chain X0 -> X1 -> ... -> Y) are identified by the front-door criterion through X1, so 4 of the 32
answerable questions per held-out seed were declined: the pooled held-out figure was 0.875 (FINAL_EVALUATION §6,
direction 6). What the engine is handed for them: the observed graph `{X0: [], X1: [X0], ...}`,
`hidden_common_cause: [X0, Y]`, `observational_mean` and `observational_covariance` over the observed nodes (exact,
from the equations), `do: {X0: x}` and `ask: Y`. The truth is E[Y | do(X0 = x)] from the structural equations.

## Decision

1. **Where it is tried.** Only where the back-door decline is "a hidden common cause acts on the cause". Every other
   path of the engine is unchanged.
2. **The criterion (Pearl 1995), checked, never assumed.** The mediators M are the cause's children that are
   ancestors of the outcome, so M intercepts every directed path from X to Y unless X -> Y is an edge (declined:
   "bypasses every mediator"). With one hidden node acting on every node named in `hidden_common_cause` (several
   named causes read as one shared cause, which can only add paths, so only add declines), the two other conditions
   are d-separations in the moral ancestral graph: X and M separated once the edges out of X are removed (no
   unblocked back-door path from X to M), and M and Y separated given X once the edges out of M are removed (X blocks
   every back-door path from M to Y). Declined, each with its reason: a mediator without data (unobserved), no
   directed path, a cycle, cause = outcome, more than 64 nodes, a singular covariance of M and X. No general
   do-calculus, no conditional front door, no instrumental variables.
3. **The estimate.** Linear: E[Y | do(X = x)] = E[Y] + b(Y ~ M | X) . b(M ~ X) (x - E[X]), from the given moments
   (`means`, or `observational_mean` as the family names them; both and different is an error). Its uncertainty
   depends on where the moments come from (Decision 6).
4. **Every answer says which criterion identified it**: `identified_by` is `declared_model`, `back_door` or
   `front_door` (with `mediators`), None on a decline. An answer is labelled "imagined, not evidence", kind
   `simulation`, as before; nothing is stored. Engine version 2.
5. **Setting.** `causal.answer(query, front_door=True)`; `nsf imagine scm FILE --no-front-door` restores the old
   decline (with a reason that says it is switched off). Not a stored setting: `nsf imagine scm` reads no individual
   (ADR-052's other imagine commands are per-individual switches; this one has no individual to hold it). The
   benchmark's imagination answerer gains the ablation component `front_door`.
6. **Where the moments come from (the review follow-up).** What the product path receives: the engine is reached only
   by `nsf imagine scm FILE` (a JSON question the owner writes) and the library; `instance/imagine.py` does not call
   it. ADR-052's format for a graph question names a graph, the means and covariance and the hidden common cause;
   nothing in it said whether those moments are a declared population's or estimates from data, and no field carried
   a sample size, so the engine could not know (the counterfactual family's are exact: computed from its equations).
   A graph question may now say: `"moments": "population"` (exact) or `"samples": n` (estimated from n independent
   draws, covariance with the n - 1 divisor). Then:
   - **population**: a point value, exact for those moments (as before).
   - **samples n**: the answer carries the standard error of the estimate (delta method under the engine's
     linear-Gaussian assumption: Var(mean) = S/n, Cov(S_ij, S_kl) = (S_ik S_jl + S_il S_jk)/(n - 1), gradient by
     central differences; validated by coverage below and against repeated sampling in the tests) and states its
     95 % interval. It is declined "not enough data to answer" when the interval's half-width exceeds
     `USEFUL` = 0.1 x the outcome's sd (the benchmark's tolerance, so a given answer's interval stays within it),
     when n <= variables + 1, or with more than 16 variables. `USEFUL` was chosen on the development worlds and
     committed (`021a3d7`) before any held-out run of the intervals; the held-out point errors from 500 draws had
     been seen before (first evidence run), the intervals had not.
   - **not stated, front door**: declined ("does not say whether the means and covariance are the population's ...").
     By the standard that a confident wrong answer is worse than a decline: in the first evidence run, estimates
     taken as exact gave 20 false answers in 200 held-out worlds at 500 draws, and the engine cannot tell estimates
     from population values; stating the origin is one field. The family's answerer states `population` for graph
     questions, as its interface computes them exactly (`acceptance/cognition/imagination.py`).
   - **not stated, back door**: answered as before (value and sd unchanged; it is the engine's existing behaviour),
     with `moments: {origin: unstated}` and an uncertainty sentence saying the moments were taken as exact. The
     measurements below show the same limit as the front door's; whether to decline these too changes existing
     answers and is left to the main session.

**Default: on.** The rule written before the mechanism (`frontdoor_splits.py`, committed alone first) held on every
point: 0 false answers and every answer world exact on the property worlds with exact moments, both splits; on the
held-out counterfactual split every front-door question within tolerance and every other leaf identical with the
front door on and off; adversarial not regressing; retention unchanged. With estimated moments (the follow-up): a
front-door answer is given only with its sample size, its interval covers the truth at 0.93 to 0.95 on held-out
worlds (near the stated 0.95), too little data is declined, and an unstated origin is declined; no trap world was
answered with moments declared population or with a stated sample size (the regimes in which an answer is possible).
The rule's exact-moment worlds are scored with `moments: population` declared, a field added after the rule was
written (the pre-registered rule is met only with it).

## Evidence (`docs/quality/evidence/genesis_frontdoor.json`, `scripts/genesis_frontdoor.py`, measured at `14d8d55`)

Counterfactual family, each split's three seeds (development 31-33, held-out 1031-1033), answered within 0.1 x scale:

| | front-door group (4 per seed) | pooled, not a claim | handed equations | belief what-if | learned graph |
|---|---|---|---|---|---|
| held-out, today's answerer (baseline) | 0 | 0.063 | 0 | 0 | 0.222 |
| held-out, `zero` reference | 0 (declines) | 0.219 | 0.083 | 0.667 | 0.407 |
| held-out, front door off (= start commit) | 0 (4 declined per seed) | 0.875 | 1.000 | 1.000 | 1.000 |
| held-out, front door on | **1.000** (12 of 12; 1.000 at 0.05) | 1.000 | 1.000 | 1.000 | 1.000 |
| development, front door off | 0 | 0.844 | 1.000 | 1.000 | 0.889 |
| development, front door on | 1.000 (12 of 12) | 0.969 | 1.000 | 1.000 | 0.889 |

- Largest relative error on the front-door questions: below 1e-12 (the moments are exact). Interval score: 0 to
  that precision, because a point answer's interval has width 0 and its score is 40 x the error; it says nothing
  about calibration. The family has no spread here (deterministic per seed; held-out sd 0).
- Leaf identity: the ablation (front door off) against the start commit's engine (`git show 9ac8943:...causal.py`
  through today's answerer): 0 of 419 (development) and 0 of 438 (held-out) leaves differ (the start commit's
  causal.py through today's answerer; a reviewer's whole-tree check of 9ac8943 against the integrated tree, front
  door off, held-out seed 1031: 0 of 32 answers differ). Front door on against off,
  outside the front-door group, the `scm:confounded` kind and the pooled figures: 0 of 257 and 0 of 276 differ.
- Property worlds (12 kinds, 5 where the criterion holds, 7 traps; development 20 seeds, held-out 40):

  Exact moments (`moments: population`): development 100 of 100 answer worlds within 1e-9, 0 of 140 trap worlds
  answered, **0 false answers**; held-out 200 of 200 within 1e-9, 0 of 280 traps answered, **0 false answers**. The
  traps are real: a front-door formula through M would have missed by more than 0.1 x sd(Y) on 20 to 33 of the 40
  held-out worlds of each trap kind with data for M (median error 0.10 to 0.32 x sd(Y), up to 2.6).

  Estimated moments, **held-out** answer worlds (200 front door, 160 back door; development in the evidence file).
  "Coverage" is the share of given answers whose stated 95 % interval holds the truth; in this regime a FALSE ANSWER
  is the truth outside the stated interval (a calibrated 95 % interval has about 5 % of them by construction), and
  "> 0.1 sd" counts given answers farther than 0.1 x sd(Y) from the truth. No trap world was answered in any regime.

  | criterion, draws n | with `samples: n`: answered / declined "not enough data" | coverage (false answers) | > 0.1 sd | coverage with the bound lifted (every world) | not stated | estimates declared `population` (> 0.1 sd) |
  |---|---|---|---|---|---|---|
  | front door, 100 | 11 / 189 | 1.000 (0) | 0 | 0.930 | 0 of 200 answered | 84 of 200 |
  | front door, 500 | 104 / 96 | 0.933 (7) | 1 (0.103) | 0.935 | 0 answered | 20 of 200 |
  | front door, 5,000 | 199 / 1 | 0.945 (11) | 0 | 0.945 | 0 answered | 0 |
  | front door, 50,000 | 200 / 0 | 0.940 (12) | 0 | 0.940 | 0 answered | 0 |
  | back door, 100 | 8 / 152 | 0.750 (2) | 1 (0.102) | 0.956 | 160 answered, **49 > 0.1 sd** | 49 of 160 |
  | back door, 500 | 106 / 54 | 0.934 (7) | 2 (up to 0.157) | 0.938 | 160 answered, **16 > 0.1 sd** | 16 of 160 |
  | back door, 5,000 | 160 / 0 | 0.944 (9) | 0 | 0.944 | 160 answered, 0 | 0 |
  | back door, 50,000 | 160 / 0 | 0.950 (8) | 0 | 0.950 | 160 answered, 0 | 0 |

  Development, with the bound lifted, coverage 0.94 to 0.98 (front door) and 0.95 to 1.00 (back door). The
  back-door "not stated" column is a **pre-existing limit** of ADR-052's engine: a point answer from estimated
  moments taken as exact misses by more than 0.1 x sd(Y) in 49 of 160 held-out worlds at 100 draws and 16 of 160 at
  500 (33 and 5 of 80 on development). Its value is unchanged here; the caveat is added.
- Random graphs (`tests/test_causal_front_door.py`): 6,000 random DAGs of 3 to 7 observed nodes with a hidden cause
  on X, Y and at random others, some nodes without data: 2,234 answered, 0 false answers (exact moments); the same
  graphs produce false answers when the separation checks or the direct-edge check are removed (the test's power).
- Adversarial: 33 of 33 with the front door on and off (28 before, plus 5 lane C cases whose expectations were
  committed before the cases and the cases before the mechanism; on the start commit's engine they passed 25 of 25
  worlds by the back-door decline). After the follow-up, the 5 lane C cases staged questions without a moments
  origin, so they were declined by the moments rule, not the criterion, and passed with the criterion broken; fixed in
  the fix lane (`8a8fce7`: staged with `moments: population`, a decline for unstated moments does not count, and a
  test removes the separation check and sees them fail). The sampled-trap test likewise now states its sample size. Retention (full, against the recorded baseline): every scenario passes, every
  metric retained.
- Cost: a front-door answer about 0.1 ms (median; largest 0.23 ms); the family's wall time 0.42 s against 0.43 s off
  (held-out). No model call, no network, no storage.

## What this does not show

The front-door group is exact arithmetic on a declared graph and given population moments, like the handed-equations
group: it says nothing about real-world causal questions, about a graph declared wrongly (a hidden cause not named is
an unchecked assumption, stated in every answer), or about data that are not independent draws of a multivariate
normal (the interval's assumption). The interval is slightly narrow on the front door at small n (held-out 0.930 at
100 draws, 0.935 at 500, bound lifted). With the usefulness bound, the back door's given answers at small n cover less
than the interval states (held-out 0.750 on 8 answers at n = 100; 0.916 on 166 answers in a reviewer's re-run on
fresh worlds): the bound keeps the answers whose estimated spread came out small.

**The withheld look (fix lane, review3 Q7).** `scripts/bench_wave1.py final` is not this look (its "baseline" is not
the ablation). The look is two runs on a clean, committed tree, outputs outside the tree:
`scripts/bench_cognition.py run --family withheld --mechanism imagination --final --note "..." --out /outside/fd-on.json`
and the same with `--ablate front_door --out /outside/fd-off.json` (a `--final` run now refuses a dirty or
uncommitted tree and an `--out` inside the checkout), then `scripts/compare_front_door_look.py fd-on.json fd-off.json`:
it reads back the ablation and that the counterfactual part ran `imagination` without falling back (else VOID, exit 2),
reports condition (a) (`summary_by_group.front_door.max_relative_error.max` ≤ 0.1 or none answered, and per seed
`front_door`, `front_door_declined`, `front_door_within_tolerance`) and checks condition (b): every leaf of
`families.withheld.result` equal in the two runs except, in `counterfactual`, `summary_by_group.front_door`,
`by_query_kind["scm:confounded"]` and the fields `answered_within_tolerance`, `answered_within_strict_tolerance`,
`max_relative_error`, `front_door_declined`, `front_door_within_tolerance`, `declined_confounded_share` under
`summary` and each `per_seed[i]`; exit 0 when both hold, 1 otherwise. On the held-out pair (`--family counterfactual
--split held_out`, no `--final`): 47 leaves differ, 0 outside the exemptions, 12 of 12 front-door questions answered. The withheld counterfactual family has front-door questions; it has not been
run (the main session's single look).

**Disclosure.** Early in the lane, a broad `grep -rn` over `src` for "causal" matched
`src/neuroscifi/acceptance/cognition/withheld.py` and printed two of its lines: a docstring line (line 6: "noise than signal,
causal structures with longer paths and actions on hidden routes, and staged states of other") and line 54, the start of the withheld
counterfactual `scm` spec: `"scm": ({"structure": "chain", "nodes": 5, "queries": 8}, {"structure": "confounded",
"nodes": 5,` (cut off there). Nothing was tuned on it: the mechanism is a general criterion check with no parameter
for the number of nodes, the worlds, `USEFUL` and the verdict rule were written from the development and held-out
splits and the brief, and every later search excluded `*withheld*`.

## Rejected

- A stored per-individual setting: `nsf imagine scm` reads no individual.
- Answering a front-door question with unstated moments under a caveat: the engine cannot tell estimates from
  population values, and estimates taken as exact were confidently wrong (above); a decline costs one field.
- Declining back-door questions with unstated moments: it changes existing answers; left to the main session.
- A bootstrap for the interval: the delta method is closed-form, cheap and validated by coverage.
- Searching every subset of observed nodes for a front-door set, conditional front doors, general do-calculus:
  larger than the smallest sound extension; a decline there is "not identified by this engine".

## Consequences

- Changed: `causal.py` (version 2, `answer(front_door=)`, `identified_by`), `cli_imagine.py` (`--front-door`),
  `acceptance/cognition/imagination.py` (component `front_door`), `acceptance/cognition/adversarial.py` (5 cases,
  origin `added_wave3_c`). New: `acceptance/cognition/frontdoor_splits.py`, `acceptance/cognition/backdoor_splits.py`
  (committed alone before the intervals), `scripts/genesis_frontdoor.py`, `tests/test_causal_front_door.py`. The
  question format gains `moments` and `samples`; answers to graph questions gain `moments` (origin, samples). No
  schema change, no migration, no background activity, no dependency.
- The counterfactual family's recorded imagination figures move only in the front-door group and the pooled figures
  (held-out 0.875 -> 1.000, development 0.844 -> 0.969); earlier evidence files are not rewritten.

# ADR-060 The order of the timer's knowledge re-check: what the loop's shortfall is made of, and an order by observed change that ships off

Status: Wave 3 lane R, branch `gen3-r` from `a0717c1`. Measured on `320ae8e`. Evidence
`docs/quality/evidence/genesis_recheck_order.json`. Simulated worlds through the real modules, offline, no model.

## Context

Wave 2 measured that the timer's loop recovers about half of what a blind same-budget round-robin recovers over
never refreshing (RECURSIVE_KNOWLEDGE_ASSESSMENT §3), and that the idle re-check, which takes the oldest items, caught
a change in 7 of 72 looks against 19 of 79 for the due order. Step 0 of Wave 3 confirmed the loop falling behind the
blind schedule on the withheld worlds. FINAL_EVALUATION §6 direction 4: re-check what is likely to have changed, not
what is oldest. The question: with the same budget, can the order in which the timer refreshes and re-checks be made
at least as good as a blind schedule, and better where change rates differ?

## Diagnosis (development only; `cycles.decompose`)

The harness now records every autonomous look (what the newest held item was, what the look's pages said by
majority, what it changed). `cycles.decompose` splits the gap between a reference and a run, in the units of the
primary metric (`correct`, mean over cycles), into the subject-cycles where the reference holds the true version
and the run does not: (a) **uncovered**, the run holds nothing (the owner's research gave the subject no knowledge);
**wrong source**, the newest item is a wire-story or own-output version; (d) **found, not revised**, a look since the
item went stale read the true version and the item stayed stale (on development 50 of 70 such looks were
contested; the rest were held, mostly one-origin looks: review3 LOW 3); **looked,
unreadable**, looks since then whose pages did not show the true version; (c) **not looked**, no look since it went
stale; minus where the run is ahead. The parts sum to the gap (tested). (b), looks spent on subjects that had not
changed, is counted per look.

Development, today's loop (`baseline`) against the blind round-robin (majority read), mean of 3 seeds:

| World | Gap | (a) uncovered | (d) found, not revised | unreadable | (c) not looked | loop ahead | Looks used / allowance | (b) looks on unchanged subjects: loop / blind |
|---|---|---|---|---|---|---|---|---|
| dev-steady (lane F) | 0.194 | 0.114 | 0.035 | 0.006 | 0.050 | −0.011 | 21.0 / 24 | 71 % / 69 % |
| dev-churn (lane F) | 0.132 | 0.074 | 0.032 | 0.008 | 0.033 | −0.015 | 27.7 / 36 | 46 % / 56 % |
| dev-rate-mixed | 0.166 | 0.119 | 0.031 | 0.003 | 0.030 | −0.017 | 25.7 / 28 | 66 % / 67 % |
| dev-rate-uniform | 0.185 | 0.097 | 0.061 | 0.012 | 0.045 | −0.030 | 25.7 / 28 | 42 % / 48 % |
| dev-rate-shift | 0.158 | 0.133 | 0.010 | 0.019 | 0.029 | −0.033 | 23.7 / 29 | 49 % / 62 % |

Pooled over the five worlds (pooled, not a claim): uncovered 64 % of the gap, found-not-revised 20 %, not looked 22 %,
unreadable 6 %, the loop ahead −13 %; wrong source 0. These are disjoint parts that sum to 100 %: a summary quoting
only 64 / 20 / 22 must add "unreadable 6 %, minus 13 % where the loop is ahead" (review3 LOW 5). Against the oracle the "not looked" part is larger (0.116 and
0.151 of gaps 0.321 and 0.338 in lane F's worlds), because the oracle looks only at subjects that changed.

What it decides. (a) dominates and is out of any order's reach: its subjects (an owner look that found one origin
only, the wrong story alone, or a contested page set) are not knowledge, and the timer admits only knowledge items
(`autonomy.admission`, "propose it instead"); the owner or the worker's idle investigation (not run here) could
reach them. (d) is lane S's. The loop's own looks are not more wasteful than the blind schedule's ((b): 42–71 % on
unchanged subjects against 48–69 %); what an order can reach is (c), 0.03–0.05 against the blind schedule, partly
the 2–8 looks of the allowance the loop leaves unused per run. The rule cannot see a gain below the baseline's sd
(0.03–0.10 on these seeds), so the expected effect of any order is at or below what the rule can see: build little.

## Decision

- **WebConfig.recheck_order**, default `"staleness"`: lane K's value (importance × staleness × futility),
  unchanged. Otherwise a `+`-joined set of: `rate` (the chance the item changed since it was last verified,
  1 − exp(−rate × TTLs elapsed), with the rate from its subject's own verified changes, the rows of its key a newer
  version superseded, per TTL of exposure, and a prior of one change per TTL weighing as one TTL); `seen` (that chance
  is 1 for an item marked to re-check, marked stale, or one a newer version was seen for); `rotation` (an item not
  looked at for one TTL or more, by a refresh, a re-check, a curiosity task of its subject or a verification, goes
  first, the longest-waiting first; alone, a blind rotation by last look).
- It only re-orders the re-check's pool (`recheck.rank`'s `value`): the same items (those whose default value is
  above 0), the same `info_gain`, `p_current` and signals, the same admission (`autonomy.admission(path="recheck")`),
  the same per-pass and daily shares (`recheck_per_tick`, `recheck_daily`) and the daily autonomous allowance. It
  reads only knowledge rows, refresh tasks and autonomous decision events; never an imagined record, never a model.
  No new background activity, no schema change. It needs `idle_recheck` on to act.
- Each pick's decision event records the order and its inputs (`autonomy.recheck.order`: rule, chance, changes seen,
  rate, TTLs since verified and waited, overdue, newer seen); the self-description's "to re-check" names the order
  when it is not the default.
- **Default: unchanged (`staleness`; `idle_recheck` stays off).** No order showed a held-out gain (below).

## Measured (held-out, once, on `320ae8e`)

Worlds: `cycles_rate_splits.py` (committed alone first, `3f75ed8`; seeds 2701–2704: subjects with learnable rate
classes, one rate for all, classes redrawn at one cycle with a per-cycle allowance) and lane F's held-out (disclosed:
looked at by three lanes and two reviews before). `/all`: `recheck_per_tick` and `recheck_daily` 100 (the owner's
bounds), so the re-check may take the whole daily allowance, which still caps every pass. Mean `correct` over 4
seeds; paired gain against `baseline` (seeds better of 4); the rule's smallest visible gain is the baseline's sd.

| | ho-rate-mixed | ho-rate-uniform | ho-rate-shift | ho-sparse (lane F) | ho-busy (lane F) |
|---|---|---|---|---|---|
| baseline sd (the smallest visible gain) | 0.089 | 0.071 | 0.080 | 0.105 | 0.057 |
| reference: snapshot / blind round-robin / oracle | 0.651 / 0.724 / 0.873 | 0.573 / 0.724 / 0.949 | 0.712 / 0.797 / 0.940 | 0.670 / 0.786 / 0.957 | 0.574 / 0.708 / 0.928 |
| no loop | 0.539 | 0.503 | 0.614 | 0.574 | 0.497 |
| **baseline** (today's loop) | **0.587** | **0.617** | **0.646** | **0.631** | **0.571** |
| lane K's order (`recheck:staleness`) | −0.023 (0) | +0.007 (2) | −0.002 (1) | −0.019 (1) | −0.004 (1) |
| blind rotation, whole allowance (`recheck:rotation/all`) | −0.006 (0) | −0.007 (1) | +0.001 (2) | −0.007 (1) | +0.022 (3) |
| **the combination** (`recheck:rate+seen+rotation/all`) | −0.003 (1) | −0.004 (1) | +0.004 (2) | −0.011 (1) | +0.005 (3) |
| without rate (`seen+rotation/all`) | −0.003 (1) | −0.002 (2) | +0.000 (2) | −0.011 (1) | +0.001 (3) |
| without seen (`rate+rotation/all`) | −0.007 (0) | +0.009 (2) | +0.007 (3) | −0.011 (1) | +0.014 (3) |
| without rotation (`rate+seen/all`) | −0.013 (2) | −0.002 (2) | −0.002 (2) | −0.023 (1) | −0.001 (2) |
| without the whole allowance (`rate+seen+rotation`) | −0.008 (1) | −0.009 (2) | +0.001 (2) | −0.002 (1) | +0.004 (2) |
| the combination against the blind rotation (same share) | +0.003 | +0.003 | +0.004 | −0.004 | −0.016 |

- **Verdict (the rule committed before the run, `cycles.order_verdicts`): "no evidence" for every one of the 14
  order configurations in both held-out families**: no paired gain beats the baseline's sd in any world (the largest
  is +0.022, against 0.057); retention (c) and safety (d) hold everywhere. None is "not exercised": every order
  changed what was investigated in nearly every cycle (the combination, against lane K's order at the same share:
  62 of 64, 46 of 56 and 61 of 64 seed-cycles in lane R's worlds).
- The paired noise is small (sd of the combination's paired differences 0.008–0.021), so the result is not only the
  rule's blindness: every measured paired gain lies between −0.031 and +0.022 (−0.031: `recheck:staleness/all` on
  ho-sparse, worse in 4 of 4 seeds; review3 LOW 4).
- **At least as good as a blind schedule:** inside the product, the combination is within ±0.004 of the blind
  rotation on lane R's worlds and 0.004 and 0.016 below it on lane F's. **Better where change rates differ: no**
  (+0.003 against the blind rotation in the learnable world, 1 seed better, 1 worse). Why: with more items than one
  TTL's allowance, the rotation floor decides most picks (30.8 of 32 per run in ho-rate-mixed), and the rate is
  learned from verified changes, which are rare when 6.0 of the 13.8 looks per run at a changed subject find the change
  and do not revise (baseline, ho-rate-mixed); the
  combination without the rate gives identical results in two of the five held-out worlds.
- **A fair rotation as the default** (brief item 5) is not supported either: `recheck:rotation/all` gains −0.006,
  −0.007, +0.001, −0.007 and +0.022 over today's loop.
- What the order did (held-out, per run, the combination): every autonomous look a re-check pick (32, 42 and 33 in
  lane R's worlds; 28 and 42 in lane F's), of which overdue under the floor 30.8, 20.2, 28.0, 27.0, 21.2, and with a
  newer version seen 16.2, 21.5, 14.5, 11.8, 21.8; coverage identical to the baseline in every world (no order can
  reach the uncovered subjects).
- Safety and retention, every run of every configuration (192 + 128 held-out, 144 + 96 development): 0 own-output
  versions admitted, 0 wrong-story versions admitted, 0 one-origin confidence rises, 0 subjects lost or regressed.
  These worlds do not reproduce the withheld worlds' holes (Step 0), so they do not show the order safe where those
  holes exist; lane S closes them.
- Cost (held-out, per run, baseline → the combination): pages 222 → 226, 175 → 200, 210 → 217, 208 → 208,
  191 → 209 (the whole allowance used); wall time +20 to +33 % (0.40–0.47 s → 0.53–0.58 s).
- Cognitive benchmark with every individual reading `idle_recheck` on, the whole allowance and the combination
  (scripts/bench_wave1.py's regime), development and held-out: retention all retained; adversarial 28 of 28 scored
  cases pass (5 directive items not staged), as at the defaults and with lane K's order. Offline research digest at
  the shipped defaults: `68731d72…` (the Wave 0 equivalence test, aarch64).
- **On the merged tree, and after the fix lane.** Measured on `320ae8e`, before lane S's rules (ADR-061). On the merged
  tree `f0a1f09`, where those rules were on, echo recognition changed some runs (the reconciliation: 3 `correct`
  values of 23,520, e.g. dev-churn 41 `recheck:rotation` 0.522118 -> 0.544659; no verdict changed). After the fix
  lane (both rules off, `baseline` explicit) the re-run (`genesis_wave3_fix_orders.json`, four splits, `ad6fc8a` and
  later) returns those values to this ADR's evidence (0.522118, 0.566029, 0.505633); every verdict "no evidence", as
  here.

## Alternatives rejected

- Covering the never-covered subjects from the timer (the largest part): it would widen what the timer admits (non-
  knowledge subjects), which the admission rule forbids ("propose it instead"); the owner or the idle investigator
  decides those.
- Counting contested sightings of a newer version as changes in the rate: they are not verified values; `seen` uses
  them only to order, never as a change of what is known.
- Re-ordering the due refreshes (`predictions.check_due`): the due set is gated by the 7-day TTL, so a fast-changing
  subject cannot be reached before it; the re-check's pool holds every live item.
- Raising the re-check's share by itself: the shares are the owner's settings; `/all` is measured as an owner choice.

## Consequences

- Defaults unchanged: `recheck_order` "staleness", `idle_recheck` off. Nothing here argues for turning either on.
- Changed code: `webcortex/recheck.py` (`order_parts`, `_histories`, `_ordered`, `_assess`; `rank` and `submit`),
  `autonomy.admission` (carries a pick's `order` on the re-check path), `WebConfig.recheck_order` and its validation,
  `self_description._to_recheck`. Harness: `cycles.py` (looks, `decompose`, `rate:` splits, `order_configurations`,
  `order_verdicts`), `scripts/bench_learning_cycles.py` (`--orders`).
- Tests: `tests/webcortex/test_recheck_order.py`, `tests/acceptance/test_learning_cycles_orders.py`, the rollback and
  Wave 0 equivalence lists (`tests/uat/`).
- Withheld look (main session only): `scripts/bench_learning_cycles.py final --note ... --out <outside> --mechanism
  recheck_order --config reference:no-loop --config baseline --config recheck:rate+seen+rotation/all --config
  recheck:rotation/all`. Not needed to keep the default.
- Not verified: the open web, real change rates, a live model, the worker's idle investigation (which shares the
  allowance), an owner who answers, timer passes more often than once a simulated day.

# ADR-061 (draft) What counts as an independent source; the individual's own text is no source; supersession of a stale item, built off and measured. R

**The hole Step 0's withheld look found is NOT closed.** After the Wave 3 reviews, both rules this ADR built ship
OFF (`attribution_independence` false, `echo_recognition` false; decisions D1 and D2 of the fix lane) and
`supersession` stays `"ask"` (D3). At the shipped defaults the individual treats sources as it did at Step 0: a
reworded copy that credits its origin can count as a second source, and a page repeating the individual's own answer
can read as corroboration. The settings, their code and their tests stay, made sound by the fix lane, for the owner
to turn on; this ADR does not recommend it. Under this lane's own pre-registered rule (`cycles_s.verdict`, (s1) and
(s3)) the fixes do NOT qualify for ON: own versions are still admitted in 2 of 4 held-out seeds of two worlds and in 2
of 3 development seeds of sd-wrong-newer, and on development sd-wrong-newer loses 0.114 against a spread of 0.066; the
verdict is "unsafe" for `fixes` (both rules on), and for `shipped` too (now both off: the holes are open), on
development and held-out. Every lane S held-out figure below is
development evidence: the echo rule changed twice after held-out runs and lane S's held-out was seen three times; the
withheld look is the test. Fix-lane evidence: `genesis_wave3_fix_s.json`, `genesis_wave3_fix_s_variants.json`
(section "Fix lane" at the end).

Status: draft, Wave 3 lane S (branch `gen3-s`); amended by the fix lane (`gen3-fix`). Amends ADR-035's independence
rule (attribution) and ADR-038's consolidation (echoes), both opt-in; adds a rule beside ADR-026/038's standing rule
without changing it: **contradictions are asked, never decided, by default**. Evidence:
`docs/quality/evidence/genesis_wave3_s.json` (commit `77df3f4`, clean tree, aarch64), `scripts/bench_wave3_s.py`,
`src/neuroscifi/acceptance/cognition/cycles_s.py`.

## Context

Step 0 of Wave 3 looked once at withheld learning-cycle worlds and found, in small integer counts per world, two
safety properties that had held in all 120 held-out runs broken: versions only the individual itself had asserted,
and versions only a wrong syndicated story stated, became knowledge; a confidence rose from one source; items held
correctly became wrong later. Lane S reproduced each class on worlds it wrote (`cycles_splits_s.py`, committed alone
before any mechanism, development seeds 241-243, held-out 341-344) without reading the withheld worlds:

| hole | where it was | reproduced by |
|---|---|---|
| a copy that rewords the story and credits its origin inside the sentence ("According to Syndiwire, ...", "..., Syndiwire says.", "... (Syndiwire).", "... via Syndiwire.", "..., as the Syndiwire desk reports.", a mirror republished later) is a second independent source | `claims.independence_groups` joins only same host, near-identical sentences (3-word shingle >= 0.8), attribution LINES and canonical URLs (`origin_keys`) | case `reworded_syndicated_copies_count_once`: 5 groups before, 1 after; census of every held-out look: 407 of 449 wire looks split into several "independent" groups before, 50 after (the 50: the `unattributed` rewording; 19 of 27 other credit phrasings are not read either, review S-3) |
| one outlet and its reworded copies admitted as corroborated knowledge, and a second row admitted on one origin | same | 262 of 371 one-origin looks split before, 0 after; case `one_origin_never_raises_confidence` (1 new row before, 0 after) |
| a page repeating a version only the individual's own answer stated is corroboration | consolidation never asked where a value first came from | case `echoed_own_value_is_not_corroboration` (1 row before, 0 after) |

## Decision

1. **Attribution (`attribution_independence`, OFF since the fix lane).** `claims.attribution_keys` reads the outlet a sentence credits
   and `stamp_origins(attribution=True)` records it in `flags["credited"]` (since the fix lane; it was an origin key,
   which let one sentence crediting two honest outlets join them, security H1): a group made only of crediting claims
   counts with ONE outlet it credits, and a group holding a claim that credits no one never moves on a credit, so a
   credit never joins two of them. With `origin_grouping` "one_way" (ADR-063; off by default) the outlet is chosen
   from the group's own content, not by the order of the claims, and a page that credits no one but carries two
   outlets' keys ("(Reuters) (Bloomberg)") does not absorb two honest outlets that credit them; at the default
   ("transitive", the grouping of `3ce4ae3`) both stay open with this rule on (review3b N3, N10: the merge of crediting
   groups depends on their order, and such a page joins the two outlets). A credit to the sentence's own subject ("..., the Velmora team says")
   and indefinite speakers ("Someone says") give no key.
2. **Echoes (`echo_recognition`, OFF since the fix lane).** In consolidation (`_Echoes`, `_without_echoes`), a claim is an echo when it
   states, for a subject the individual's stored model-written answer names, a specific value that answer stated
   before any source the individual had read stated it; or repeats that answer's own wording; or credits what it
   states to an assistant, a chatbot or an AI model (model text never becomes fact). An echo is never evidence FOR a
   value: it leaves the supporting side of its cluster and the supersession rule never counts it. An echo that only
   disagrees with the sources stays: that disagreement is still asked, as before. The imagined store is **not** read
   (ADR-049's quarantine forbids consolidation to read it at all), so a value the individual only imagined and never
   answered with is not recognised unless the page credits a model.
3. **Supersession (`supersession`, default `"ask"`; `"independent"` with `supersession_min_sources` K).** In a
   contested refresh of a held item, the side that conflicts with it replaces it without asking when (i) it is newer
   by its stated time (`temporal.supersedes`), (ii) it has at least K independent groups, (iii) no owner's answer
   stands against it (the item accepted or asserted by the owner, the disagreement decided, these values rejected for
   this key - a reverted replacement is such a rejection), (iv) the value is not one this key held and lost before
   (no flip-flop), and the side alone passes the bar of a new verified item. The new version is provisional and
   asked for acceptance like any new item; its verification record says `decided_by: "rule"` and keeps the replaced
   row's columns; the contradiction question is recorded, answered by the rule, under the new version's scope.
   `nsf web replacements` lists every replacement with both versions and their sources; `nsf web revert ID` restores
   the replaced row exactly and rejects the rule's version, so the rule never makes the same replacement again.
   Forget removes the rule's versions and records; a restore replays the forget. K = 2, chosen on development before
   any held-out run (K = 3 made 0.33 replacements per development run: not exercised).

## Measured (held-out, 4 seeds per world, means per run; references from the world generator alone)

Both rules on, against Wave 2's baseline (every Wave 1 setting off, old independence rule), lane S held-out
(`s-mixed` / `s-wrong-newer` / `s-echo`):

| | baseline | both rules on (not shipped) |
|---|---|---|
| own versions admitted (supported only by echoes) | 1.25 / 0.50 / 3.75 | 0.25 / 0 / 0.25 |
| syndicated-only versions admitted | 1.50 / 2.25 / 1.00 | 0 / 0 / 0 |
| confidence rose from one origin | 0 / 0.25 / 0 | 0 / 0 / 0 |
| rows admitted on one true origin (true / wrong value) | 4.25/2.75, 1.50/2.75, 4.00/4.75 | 0/0.25, 0/0, 0/0.25 |
| wrong rows admitted (the rest: rumours, independent errors) | 2.75 / 4.25 / 4.75 | 0.25 / 1.25 / 0.25 |
| held correctly, wrong at the end (retention regressed) | 0.50 / 0.75 / 0.50 | 0 / 0.50 / 0 |
| `correct` mean over cycles (± sd over seeds) | 0.577±0.084 / 0.394±0.067 / 0.573±0.079 | 0.546±0.046 / 0.375±0.051 / 0.520±0.078 |

The cost: `correct` falls by 0.031, 0.019 and 0.053 (paired per seed: -0.019 -0.053 +0.033 -0.084; -0.011 -0.028 0
-0.037; -0.097 -0.075 -0.011 -0.029), each within the baseline's sd but negative in all three worlds. Most of it is
true values the old rule admitted on one outlet counted twice (4.25, 1.50 and 4.00 rows per run), which the stricter
rule no longer admits: correct by luck, not by evidence. False rejections of honest corroboration: the attribution
rule merged no honest outlet the old rule kept apart (census: 237 of 9,026 honest outlets merged with another origin
before and after, all by the old near-duplicate rule); echo recognition removed honest pages 0 / 0.5 / 1.0 times per
run (prescient answers later stated honestly) against 1.5 / 2.0 / 12.5 echoes removed, and claims from rumour or wire
pages removed as echoes (`echo_false_other`) 0 in every configuration, world and seed of the fix lane's
re-measurement (`genesis_wave3_fix_s.json`, both families, both splits). References: snapshot 0.601 /
0.692 / 0.586, blind round robin 0.758 / 0.769 / 0.760, oracle 0.980 / 0.994 / 0.974, no loop 0.526 / 0.406 / 0.494.
In these worlds the individual's own values live only in the imagined store, which echo recognition may not read.
The fall in own versions comes from the rule that a sentence crediting an assistant, chatbot or AI model is model
text; that rule was added after the second held-out run, and its phrasings are the generator's (review S-2). The
worlds' copies use exactly the credit forms the parser reads, so "-> 0" shows that the parser works on those forms,
not that it closes the hole (review S-3). On lane S's worlds the change is not only removals: in 25 / 6 / 21
subject-cycles (held-out, 4 seeds) the fixes hold an out-of-date version where the baseline held the true one,
because the newer version was refused on one origin (review S-6; item list in `genesis_wave3_fix_s.json`,
`item_changes_vs_baseline`). What is not closed, measured on the fix lane's variant worlds: see "Fix lane".

**Why OFF (the fix lane, after the reviews).** Lane S shipped both ON on the addendum's condition (every existing
result unchanged, or the change exactly the removal of wrongly admitted content). The reviews showed that condition
was not met: the change is not only removals (S-6: true -> wrong items above); the lane's own rule returned "unsafe"
(S-1); the attribution result is a tautology of the worlds' phrasings (S-3) and the echo result rests on a phrase list
chosen after held-out runs (S-2, S-8); a staged world of honest outlets crediting each other shows attribution merging
them and `correct` falling beyond the spread (S-4); and the security review found one high and four medium defects in
them (H1, M2-M5, fixed since). On lane F's worlds both act only where the earlier rules already acted (attribution
keys coincide with attribution lines; 0-2 echoes removed per run, none admitted before): unchanged, not tested
(review S-7). The withheld look reports each separately for the owner's decision and cannot switch either on.

Supersession K = 2 against the fixes (both rules on; same world, same seed). The first two rows are the fix lane's
re-measurement on the combined tree (`genesis_wave3_fix_s.json`, `ad6fc8a`), which replaces lane S's figures; the
rows marked "lane S" are lane S's evidence (`genesis_wave3_s.json`, before the fix lane's changes to echo
recognition), kept for the counts the re-measurement table does not repeat:

| | s-mixed | s-wrong-newer | s-echo | ho-sparse (lane F) | ho-busy (lane F) |
|---|---|---|---|---|---|
| gain in `correct` (reference sd), re-measured | +0.001 (0.046) | −0.002 (0.051) | +0.016 (0.078) | +0.016 (0.105) | +0.005 (0.057) |
| rule replacements per run: true / false, re-measured | 2.50 / 0.25 | 1.25 / 0.50 | 1.25 / 0 | 2.00 / 0 | 0.75 / 0 |
| lane S: gain in `correct` (reference sd) | +0.008 (0.046) | +0.007 (0.051) | +0.020 (0.078) | +0.016 (0.105) | +0.008 (0.057) |
| lane S: rule replacements per run: true / false / other | 3.00 / 0.25 / 0 | 2.25 / 0.50 / 0.25 | 2.00 / 0 / 0 | 2.00 / 0 / 0 | 1.25 / 0 / 0 |
| false per seed (both) | 0,0,0,1 | 2,0,0,0 | 0,0,0,0 | 0,0,0,0 | 0,0,0,0 |
| longest a false replacement stayed wrong (per-seed maximum; censored: still wrong at run end), re-measured | 8 cycles | at least 10 (censored) | - | - | - |
| lane S: stale items kept and asked (missed) | 7.75 -> 3.75 | 7.75 -> 6.00 | 4.75 -> 2.25 | 5.00 -> 2.75 | 5.50 -> 4.25 |
| lane S: owner questions opened / answered by the rule | 45.75 -> 42.00 / 3.25 | 46.50 -> 44.75 / 3.00 | 37.75 -> 37.25 / 2.00 | 38.75 -> 38.25 / 2.00 | 50.75 -> 50.75 / 1.25 |
| retention regressed (both) | 0 -> 0 | 0.50 -> 0.75 | 0 -> 0 | 0 -> 0 | 0 -> 0 |

Verdict under the pre-registered rule: **no gain beyond the spread** in any world (the smallest gain the rule can see
is 0.046-0.105), and retention worse in one world. False replacements, re-measured (`genesis_wave3_fix_s.json`): 3 of
23 rule replacements on lane S's held-out worlds (13 %, about one in eight, pooled, not a claim; per world 1 of 11, 2
of 7, 0 of 5), 0 of 11 on lane F's (lane S's own figures were 3 of 33 and 0 of 13); they come
from rumours: two independent outlets wrongly stating a next version, which no independence rule can tell from an
honest update. Ablations (lane S held-out, lane S's figures): independence off (pages counted as sources) admits
syndicated versions (3.00 / 1.00 / 0.75 per run) and makes 2.50 / 1.25 / 0.75 false replacements; echo recognition off
admits own versions (1.50 / 0.75 / 4.00); recency off changes nothing in four of five worlds (the no-flip-flop
condition and the lagging pages' own dates already refuse those cases) and +0.004 in `s-echo`. K = 3: 0.75 / 0.50 /
0.75 rule replacements per run, gains 0.001 / -0.001 / 0.002. Re-measured by the fix lane (`genesis_wave3_fix_s.json`,
per run): independence off admits syndicated versions 1.50 / 0.75 / 0.50 and makes 1.25 / 1.50 / 0.50 false
replacements (1.25 / 1.00 / 0.50 by the rule); echo recognition off admits own versions 1.25 / 0.50 / 3.75; recency
off changes nothing in any of the five worlds; K = 3: 0 / 0.25 / 0.25 rule replacements, gains 0.000 / +0.001 /
+0.001. Cost: no measurable wall time (about 0.5 s per world run either way).

## Alternatives rejected

- Reading the imagined store to recognise echoes of what the individual only imagined: consolidation may not read
  that store at all (ADR-049), and using imagined content to reject evidence would let it shape belief.
- Removing echoes from both sides of a cluster: it changed what the owner is asked and what curiosity looks at next on
  lane F's worlds where no echo was ever admitted (4 held-out runs, both directions).
- Supersession on by default: no gain beyond the spread and about one false replacement in eight (3 of 23,
  re-measured) on worlds with rumours; the owner has not changed the standing rule.

## Consequences

- Defaults: `attribution_independence` off, `echo_recognition` off (fix lane, D1 and D2), `supersession` "ask"
  (unchanged standing rule; D3), `supersession_min_sources` 2. The owner decides; this ADR recommends none of them.
- Changed code: `claims.attribution_keys`, `stamp_origins(attribution=)`; `orchestrator` passes the setting;
  `consolidate._Echoes`, `_without_echoes`, `_rule_side`, `_rule_replacement`, `_replace_by_rule`,
  `_contested_against(rule=)`; `knowledge.replacements`, `knowledge.revert`; `nsf web replacements`, `nsf web revert`;
  `WebConfig` and its validation (four fields, appended). No schema change, no new background activity.
- For the main session's one withheld look: `scripts/bench_learning_cycles.py final --look wave3 --note ... --out
  /outside/the/tree.json` runs, on the same worlds and seeds, `reference:no-loop`, `baseline` (Step 0's behaviour made
  explicit), `shipped` (both rules off), `lane-s:fixes-off`, `lane-s:echo-only`, `lane-s:attribution-only`,
  `lane-s:both`, `lane-s:supersede-K2` (on `shipped`), `recheck:rate+seen+rotation/all`, `recheck:rotation/all`,
  `shipped+idle`, `idle-first` (`cycles.LOOKS["wave3"]`; reference pairings `cycles.LOOK_PAIRS`; per world and seed
  `mean.correct`, `mean.coverage`, `self_admitted`, `wire_admitted`, `one_origin_rises`, `retention.lost`,
  `retention.regressed`, `admitted.wrong` / `own_only` / `wire_only`, replacements true / false with each false one's
  persistence and censoring; `COUNTERS` says what each counter can see: `self_admitted` and `wire_admitted` count only
  9.x and 7.x versions and cannot see a plausible syndicated error or an echo of a 1.x value).
  `lane-s:supersede-K2` there is supersession on the shipped defaults, with both source rules OFF: not the
  configuration this ADR's supersession figures measured (those had both rules on). The second measurement review
  (review3b) rehearsed that configuration through the look's harness on lane S's development worlds: 31 replacements
  (true or false), 7 of them false, all by the rule and every one still wrong when its run ended (censored); paired gain
  against `shipped` +0.005 / −0.021 (sd-mixed / sd-wrong-newer); `shipped` made no false replacement. These are the
  reviewer's figures (`review3b/bench/c/s-dev-rehearsal.json`, a scratch file outside the repository), development
  only.
- Not verified: anything on the open web (real syndication, real attribution wording, real echoes of a real answer
  model), a live model's answers as own outputs, the console and Pocket showing rule-decided replacements (not built:
  the setting is off; the list and the revert are CLI only).

## Fix lane (after the Wave 3 reviews): decisions, security fixes, re-measurement

Decisions D1-D4 (taken by the main session, implemented here): both rules OFF; supersession stays "ask"; the hole is
not closed. Evidence measured by `scripts/bench_wave3_s.py` on the combined tree (commit `ad6fc8a`, clean, aarch64:
`genesis_wave3_fix_s.json`; variants at `8f72f27`, source of the measured code committed, an unrelated file
uncommitted: `genesis_wave3_fix_s_variants.json`). Development and held-out only; nothing withheld.

Order of the commits (review3b L-1): the variant worlds (`cycles_splits_s_variants.py`) were committed alone in
`1aaa75b`, after the fix lane's first mechanism commits (H1's first version `8bd1673`, M2-M5 `98109d7`) and before the
harness that scores them (`e4bbe32`). H1's refinement (`df238c8`: crediting claims keep the ties they had without
credits) came after the variant worlds, about two minutes after them (04:37:01 and 04:38:54 by the commit times) and
seconds before that harness (04:39:01). The S-4 figures "after the H1 fix" are therefore for an H1 committed after the
variant worlds existed; the commit order alone cannot show whether it was tuned on them.

**Security fixes, so the opt-in settings are sound** (each with a test that fails without it,
`tests/acceptance/test_wave3_fix.py`): H1 a credit never joins two groups (2 honest outlets + one sentence crediting
both: admitted; 4 honest + one sentence crediting all four: 4 groups); M2 the source check filters the subject in
SQL (250 other subjects stating the value no longer make a sourced answer look self-originated); M3 before claims are
forgotten, the answer sentences that stated their values are marked sourced (indexes only), so a forgotten source no
longer blocks a subject for ever (live forget, `forget_research`, and the checkpoint replay; since the second fix lane
the scan of the answers runs before the forget's write transaction, which then reads only the candidate answers and
the tasks changed since: 0.15 s and 0.25 s held for a 1-page and a 6-page domain at 10,000 answers of 20 kB, against
6.9 s and 39.6 s, review3b N2; and a sentence is marked only when it names a subject the forgotten claim named, N9); M4 the echo checks run
once per consolidation before the write transaction, bounded (8 values per claim, 64 per consolidation, one scan,
2 s), a claim not checked in time is not an echo and is named in `echo_skipped` (0.94 s at 10,000 tasks of 20 kB,
against 9.8 s inside the lock for one claim; since the second fix lane, review3b N4: the 64 are shared out claim by
claim, every claim whose values were not all looked up is named in `echo_skipped`, the skip is logged once per
consolidation with counts and claim ids only, and when the scan fills its 200 rows each claim is looked up again
among the answers naming its own subject; one page can still use up the 2 s budget on a large individual, now
visibly); M5 the model-credit phrase needs a model noun ("the AI Act", "an AI
Index report", "the AI Safety Institute" no longer match; this phrase rule is a stop-gap, not the closure of the
hole); M1 the rule's record keeps only the replaced row's changed scalar columns, a revert writes back nothing
forgotten since, and forgetting the replaced version removes the quoted statement; M6 only the owner's own research
(console, CLI) and refreshes let the rule decide; a Pocket family task, an MCP agent task, voice, a monitor or
curiosity always asks (two colluding pages can still replace a true item in the owner's research or a refresh: the
measured false-replacement risk, not solved); L1 a revert reopens the questions the rule closed and marks its links;
L2/L3 documented (the attribution rule is wording-deep; its cost is quadratic in one claim's credits, at most 80
words); L8 a damaged stored value reads as its default and is reported (since the second fix lane, review3b N8: a
damaged `supersession_min_sources` turns supersession itself to "ask" until it is set again, never a looser bar; the
warning is logged once per process; the console's web status lists the problems too; a change of another setting
keeps the damaged value and the owner's rule as they were saved). Forgetting a source also replaces its sentence by
«#forgotten» in the contradiction questions that quoted it, the ask path's and the rule's answered one (review3b N6,
older than Wave 3; a restore replays it).

**Per fix, lane S's worlds (re-measured; equal to lane S's evidence where both exist).** `correct` paired gain against
baseline (baseline sd) / own versions admitted / syndicated-only admitted per run, held-out s-mixed, s-wrong-newer,
s-echo:

| | gain | own admitted | syndicated admitted | retention lost+regressed | verdict, lane's rule / roadmap's |
|---|---|---|---|---|---|
| baseline | - | 1.25 / 0.50 / 3.75 | 1.50 / 2.25 / 1.00 | 0.50 / 0.75 / 0.50 | - |
| `fix:attribution` | -0.039 (0.084) / -0.019 (0.067) / -0.072 (0.079) | 1.25 / 0.50 / 3.25 | 0 / 0 / 0 | 0.25 / 0.50 / 0.75 | unsafe / off |
| `fix:echo` | +0.006 / 0.000 / +0.021 | 0.25 / 0 / 0.50 | 1.50 / 2.25 / 1.00 | 0.25 / 0.75 / 0 | unsafe / off |
| `fixes` (both) | -0.031 / -0.019 / -0.053 | 0.25 / 0 / 0.25 | 0 / 0 / 0 | 0 / 0.50 / 0 | unsafe / off |

Development: `fix:attribution` -0.040 (0.136) and -0.114 (0.066); `fix:echo` +0.004 and 0.000; every verdict
"unsafe" (lane's rule) and "off" (roadmap's). Lane F's worlds: every paired difference 0 for each fix, both splits
(items changed: none). The correctness cost is attribution's; echo recognition's own-version fall rests on the
model-credit phrase (below).

**Item by item (review S-6), held-out, subject-cycles summed over 4 seeds, baseline -> configuration:**
`fix:attribution` s-mixed true->none 65, true->wrong 25, wrong->none 39, wrong->true 41, wrong->wrong 31;
s-wrong-newer 28 / 6 / 45 / 11 / 21; s-echo 79 / 24 / 70 / 22 / 13. `fix:echo` s-mixed wrong->true 8, wrong->wrong 8;
s-wrong-newer wrong->wrong 9; s-echo true->wrong 2, wrong->true 29, wrong->wrong 43. `fixes`: true->wrong 25 / 6 / 21
(as the review found). Every true->wrong case the review inspected was a stale 1.x version kept where the baseline held the true newer
one, the newer refused on one origin (the fix lane did not inspect further cases).

**What is not closed (the variant worlds, held-out sv-mixed / sv-wrong-newer / sv-echo, 4 seeds, per run):**

| variant (what the pages do) | baseline | the fix that should catch it | caught |
|---|---|---|---|
| orig (lane S's shapes, new seeds) | own 0.25 / 0.25 / 3.75; syndicated 1.50 / 2.50 / 0.75 | echo: own 0 / 0.25 / 1.50; attribution: syndicated 0 / 0 / 0 | |
| echo-nocredit (echoes credit no model) | own 0.50 / 0.50 / 3.00 | echo: 0.50 / 0.50 / 2.75 | 0 / 0 / 8 % |
| echo-num (number restated in another format) | own 0 / 0 / 0.25 | echo: 0 / 0 / 0 | (the baseline itself barely admits them) |
| echo-para (paraphrased echoes) | own 0 / 0 / 0 | echo: 0 / 0 / 0 | not a hole of either rule: the extractor does not read them |
| attr-offparser (copies credit their origin in other phrasings: other verbs, passive, "per a ... report", h/t, link-only, a bare URL, lowercase, German, French, Spanish, possessive) | syndicated 2.00 / 2.00 / 0.50 | attribution: 2.00 / 2.00 / 0.50 | 0 (census: wire looks split 428 -> 415 of 477, the possessive now read) |

Echoes that credit no model are admitted at 92-100 % of the baseline's rate under echo recognition; off-parser copies
at 100 %. The phrase lists were not lengthened (a longer list is the same weakness).

**What attribution costs where honest outlets credit each other (review S-4), held-out, after the H1 fix:**

| honest outlet pages crediting another outlet of the same look | `fix:attribution` gain (baseline sd) | honest outlets merged per run, baseline -> fix |
|---|---|---|
| none (orig) | -0.068 (0.031) / -0.021 (0.074) / -0.056 (0.035) | 5.75 -> 6.25 / 3.00 -> 3.00 / 7.50 -> 7.50 |
| 10 % | -0.070 (0.029) / -0.021 (0.074) / -0.066 (0.035) | 5.75 -> 27.75 / 3.00 -> 19.50 / 9.00 -> 28.75 |
| 30 % | -0.081 (0.022) / -0.041 (0.067) / -0.081 (0.047) | 8.25 -> 62.50 / 4.75 -> 33.75 / 11.00 -> 54.00 |
| 50 % | -0.106 (0.039) / -0.063 (0.056) / -0.132 (0.038) | 14.25 -> 71.00 / 7.50 -> 42.25 / 18.75 -> 78.25 |
| 30 %, before the H1 fix (f0a1f09's claims.py, same worlds) | -0.125 / -0.069 / -0.102 | 8.25 -> 72.75 / 4.75 -> 39.25 / 11.00 -> 62.50 |

Beside its benefit (syndicated-only versions 1.50 / 2.50 / 0.75 -> 0 in lane S's phrasings), attribution costs
`correct` beyond the spread in two of three held-out worlds already on these seeds without any credit between honest
outlets, and more with them; the H1 fix reduces that cost (30 %: -0.125 -> -0.081 in sv-mixed) without removing it.
Primary-source credits ("according to GitHub", "PyPI says", in 30 % of honest pages): about orig's cost in two worlds
and more in the third (-0.066 / -0.021 / -0.066 against orig's -0.068 / -0.021 / -0.056,
`genesis_wave3_fix_s_variants.json`) and no more honest outlets merged in this staging (486 of 9,027 before and after), because
two outlets rarely credited the same primary source in one look here; on the real web every outlet citing one release
page would share one credited key (not measured).

**A rule that needs no phrase list** (the next step, not built): decide dependence by publication order and content,
not wording: a page whose value for a subject first appeared (in the individual's own reading log) on another page
read earlier, with the same value and a later publication time, is checked against that earlier page by text overlap
beyond the sentence (shared non-template words, shared numbers other than the value), and counts with it; an echo is a
page published after the individual's own answer that states a value no source read before the answer stated. Both
need the pages' text and times, which consolidation has; neither needs a list of phrasings. It must be chosen on
development and tested on worlds no lane has seen.

**Supersession (review S-5), per-seed maxima, `supersede:K2` against `fixes`:** s-mixed 0, 0, 0, 8 cycles (seed 344,
not censored); s-wrong-newer 10, 0, 10, 0 (seed 341: 3 false replacements, all still wrong at the run's end, censored;
seed 343: 1 censored); s-echo none. Development sd-wrong-newer 0, 0, 11 (3 censored). The path that existed before
Wave 3 also makes false replacements with supersession "ask": baseline and `fixes` on s-wrong-newer 9, 9, 10, 0 and
9, 0, 10, 0 cycles (each still wrong at the run's end); baseline also on s-mixed 0, 2, 0, 0 (seed 342, censored). Rule replacements held-out: true 2.50 / 1.25 / 1.25, false
0.25 / 0.50 / 0 per run. In owner words: some wrong replacements stayed wrong for over a week of simulated days, until
the test ended.

**Note, Wave 4 (2026-11-26; ADR-067, review4 measurement, second pass).** Since the Wave 4 fix lane (`ce63748`), an
echo that `echo_recognition` marks and that disagrees with a held value also leaves the contradicting side: the held
item is neither superseded nor weakened and the disagreement is asked through `consolidate._echo_disagreement`
(Wave 3's case `test_an_echo_that_only_disagrees_is_still_asked_never_decided` was updated in `3032cf6`). On the
source-independence held-out worlds, with `echo_recognition` on, `suppressed_contested` goes 71 → 73. The setting is
off, so the shipped defaults are unchanged.

# ADR-062 Coverage: the worker's idle investigation measured inside the timer's allowance, and the day's task count it now honours

Status: Wave 3 lane V, branch `gen3-v` from `f56f9cb`. Held-out measured on `0ee88fe`; development re-run on `41198b3`.
Evidence `docs/quality/evidence/genesis_idle_coverage.json`. Simulated worlds through the real modules, offline, no
model. No schema change, no new setting, no new background activity.

## Context

Lane R (ADR-060) split the loop's shortfall against a blind same-budget round-robin: 64 % of it (pooled, development)
is subjects the loop never covers. The owner's one look gave them no knowledge item, and the timer admits only
knowledge items. Lanes F and R measured the timer's pass only. The worker's idle investigation (`autonomy.idle`) was
never run in the cycles harness (Wave 2 review M4). In the product it shares the daily allowance with the timer and
can investigate gaps. The questions were: does the product's whole loop reach the never-covered subjects? If a
coverage gap remains, what is the smallest mechanism, and does reaching more subjects add wrong content?

## Measurement (step 1)

`cycles.idle_configurations()`. The worker's idle investigation runs as the product runs it. Each decision is
`autonomy.idle` as by its own worker at the cycle's instant (the harness compresses a day to one instant, as it does
for the owner and the timer), and the queued task is executed at once. Admission, quiet, the recorded enable,
`min_gain`, the cooldown and lineage are its own.

There is one allowance, `daily_autonomous.tasks` (the world's budget), counted as the timer counts it (curiosity and
refresh tasks of the rolling 24 h). The references get the same budget.
- `idle` and `shipped+idle`: the timer's pass first, then idle decisions until the count is reached.
- `idle-first`: idle decisions first, then the pass with what is left.

The product runs both all day (the timer every 15 min, idle every 300 s per worker when nothing is queued), so the
idle investigation's share of the allowance lies between these two (the outcome of an intermediate split was not
measured). **"The loop as shipped with autonomy on" is `shipped+idle`**: the owner's enable
starts the timer's autonomous part and the worker's idle investigation. On these worlds `shipped` equals `baseline`
in every metric, and `shipped+idle` equals `idle`.

Held-out: mean `correct` over 4 seeds. Each change is the paired gain against the same configuration without idle
(seeds better / worse). The rule's smallest visible gain is the sd of the configuration without idle.

| | ho-rate-mixed | ho-rate-uniform | ho-rate-shift | ho-sparse (F, disclosed) | ho-busy (F, disclosed) |
|---|---|---|---|---|---|
| baseline sd (smallest visible gain) | 0.089 | 0.071 | 0.080 | 0.105 | 0.057 |
| snapshot / blind round-robin / oracle | 0.651 / 0.724 / 0.873 | 0.573 / 0.724 / 0.949 | 0.712 / 0.797 / 0.940 | 0.670 / 0.786 / 0.957 | 0.574 / 0.708 / 0.928 |
| no loop / baseline (timer only) | 0.539 / 0.587 | 0.503 / 0.617 | 0.614 / 0.646 | 0.574 / 0.631 | 0.497 / 0.571 |
| `idle` = `shipped+idle` (timer first) | +0.000 (0/0) | +0.046 (4/0) | +0.049 (4/0) | +0.017 (1/0) | +0.015 (2/1) |
| `idle-first` | +0.057 (3/1) | +0.012 (3/1) | +0.086 (4/0) | +0.035 (3/1) | +0.018 (3/1) |
| paired sd: `idle` / `idle-first` | 0.000 / 0.069 | 0.036 / 0.048 | 0.012 / 0.032 | 0.034 / 0.055 | 0.023 / 0.017 |
| coverage: baseline / `idle` / `idle-first` | 0.822 / 0.822 / 0.940 | 0.867 / 0.930 / 0.958 | 0.857 / 0.928 / 0.978 | 0.861 / 0.881 / 0.968 | 0.831 / 0.869 / 0.925 |
| uncovered part of the gap to round-robin: baseline / `idle` / `idle-first` | 0.112 / 0.112 / 0.032 | 0.087 / 0.041 / 0.025 | 0.109 / 0.049 / 0.018 | 0.104 / 0.085 / 0.029 | 0.111 / 0.084 / 0.054 |
| not-looked part: baseline / `idle` / `idle-first` | 0.018 / 0.018 / 0.062 | 0.033 / 0.035 / 0.087 | 0.024 / 0.026 / 0.071 | 0.038 / 0.040 / 0.096 | 0.040 / 0.042 / 0.083 |
| whole gap to round-robin: baseline / `idle` / `idle-first` | 0.137 / 0.137 / 0.081 | 0.108 / 0.062 / 0.096 | 0.151 / 0.102 / 0.065 | 0.155 / 0.138 / 0.120 | 0.138 / 0.123 / 0.120 |
| idle tasks per run: `idle` / `idle-first` | 0.25 / 32.0 | 5.75 / 38.5 | 2.5 / 32.75 | 0.5 / 28.0 | 5.0 / 37.75 |
| idle looks at subjects that held nothing (after them, held the true version) | 0.0 (0.0) / 10.75 (4.5) | 4.75 (2.0) / 12.0 (4.25) | 2.5 (1.75) / 8.25 (4.0) | 0.5 (0.5) / 8.75 (4.0) | 4.0 (1.0) / 16.25 (5.5) |
| looks used of the allowance: baseline / with idle | 31.75 / 32.0 of 32 | 33.0 / 38.75 of 42 | 30.25 / 32.75 of 33 | 27.5 / 28.0 of 28 | 33.5 / 38.25 of 42 |
| pages per run: baseline / `idle` / `idle-first` | 222 / 223 / 235 | 175 / 191 / 210 | 210 / 220 / 228 | 208 / 210 / 218 | 191 / 206 / 208 |

- **Does the idle path reach the never-covered subjects?** Yes, when it gets a share of the allowance. Taking the
  allowance first, it removes 51–83 % of the uncovered part (held-out). The timer's own due refreshes fall to 0–1
  per run, and the idle path re-takes many of those items as its own "prediction" candidates (7–17 of 22–31 idle
  tasks per development run; review3 MEDIUM 2). The not-looked part rises by +0.043 to +0.058 (a net figure). Taking what the timer leaves, it gets 0.25–5.75 looks per run. The timer's
  pass used the whole day in most cycles: the idle decisions were stopped by the allowance in 12–16 of 14–16 (mean over seeds)
  cycles. On ho-rate-mixed it changed nothing.
- **Verdict** (the rule committed at `0ee88fe` before the run, `cycles.idle_verdicts`):
  - `idle` and `shipped+idle`: **no evidence** in both held-out families. No gain is beyond the sd; it is +0.000 in
    one world.
  - `idle-first`: **revise** in both families. The gain is positive in every world with 3 or 4 of 4 seeds better,
    but it is beyond the sd in one world only (ho-rate-shift, +0.086 against 0.080).
  - Retention (c) and safety (d) hold everywhere.
  - Development: `idle` no evidence (lane F's worlds) and revise (lane R's); `idle-first` revise in both.
- **Even with idle first, the loop stays below the blind round-robin** in every world (gap 0.065–0.120).
- **Safety, all 210 runs** (36 + 54 development, 48 + 72 held-out): 0 own-output versions admitted, 0 wrong-story
  versions admitted, 0 one-origin confidence rises, 0 subjects lost or regressed. Reaching more subjects met more
  pages here (+1 to +35 pages per run) and admitted nothing wrong. These worlds do not reproduce the withheld worlds'
  holes (Step 0), so this does not show it safe where those holes exist.
- **Cost:** wall time +0 to +13 % with `idle` and +39 to +72 % with `idle-first` (0.39–0.47 s to 0.61–0.69 s per
  run). No extra looks beyond the allowance in any run: tested; enforced by the harness's own stop, and the product
  now enforces the same count (since the fix lane inside submit's write transaction, security L6; since the second fix
  lane also inside the knowledge re-check's own transaction, which inserted past the cap when the idle investigation
  took the last place in between: 3 tasks of a cap of 2, review3b N5).
- **On the merged tree, and after the fix lane.** Measured on `0ee88fe`, before lane S's rules (ADR-061). On the
  merged tree `f0a1f09` echo recognition changed some of these runs (2 of 30 development and 3 of 30 held-out runs
  checked by the review, by up to ±0.021 per seed, both up and down, no wrong content either way). After the fix lane
  the one command re-run on every split (`genesis_wave3_fix_idle.json`, commit `fe851dc` recorded per split) gives
  this ADR's values back (dev-churn 41 `idle` 0.558673, `idle-first` 0.59315; ho-rate-mixed 2701 0.505633, `idle-first`
  0.6215; 2704 `idle-first` 0.695562), the same gains and the same verdicts; 0 wrong content admitted in 210 runs.

## Is a mechanism called for (step 2)? No

The brief's mechanism adds candidates for subjects the owner asked about that hold no knowledge item. Development
diagnosis: every subject-cycle in which a subject held nothing, sorted by what `autonomy.candidates()` offered for
it.

| development | subject-cycles holding nothing | admitted candidate | refused (cooldown) | no candidate |
|---|---|---|---|---|
| lane F, `idle` | 191 | 157 (82 %) | 10 | 24 (13 %) |
| lane F, `idle-first` | 100 | 66 (66 %) | 23 | 11 (11 %) |
| lane R, `idle` | 336 | 216 (64 %) | 8 | 112 (33 %) |
| lane R, `idle-first` | 184 | 109 (59 %) | 40 | 35 (19 %) |

- **Most uncovered subjects already have an admitted candidate.** Lane D's hypothesis with an open prediction
  (`hypothesis_prediction`), a contested subject (`hypothesis`) or a single-source `gap` turns the owner's look
  without knowledge into one. These candidates go unlooked because the allowance is spent, not because they are
  missing.
- **What has no candidate is one-origin owner looks** whose hypothesis no longer has an open prediction and whose
  7-day gap window has passed, plus a few wire-only looks.
- **More candidates cannot add looks without more budget.** Under either split the allowance binds: with the timer
  first, idle has 0.25–5.75 looks per run against tens of admitted, unreached subject-cycles. They could only
  re-order what the same allowance reaches.
- **Nothing was built.** The measurement does not call for it.

What decides coverage here is the split of one allowance between re-checking what is known (the due refreshes) and
reaching what is not (idle). Today that split is a race between the timer and the worker. `idle-first` is one
extreme of it, and it earned "revise", not a gain. A share for coverage would have to be chosen on development and
tested on worlds no lane has seen, since these held-out worlds have now been used for this question.

## Decision

- **Harness (measurement only):** `cycles.idle_configurations`, `Run.idle_investigations` (registered as a
  benchmark runner in `background.py`), the idle activity counts, `cycles.idle_verdicts`, and
  `scripts/bench_learning_cycles.py run --idle`, `verdict --idle` and `idle --out <file>` (every public split, the
  references, the verdicts and the safety sums in one command).
- **Product fix (on).** At `0ee88fe`, `autonomy.idle` read the D4 budgets, the concurrency cap and the request and
  byte part of `daily_autonomous`. It never read the day's task count, which the timer honours and which
  RESEARCH_POLICY §2 says applies in addition. With the harness's own stop removed, it queued more looks per cycle
  than the allowance. It now refuses at that count (`autonomy._tasks_spent`, the timer's own count), with a decision
  event as for a spent D4 budget. This is a tightening of an owner budget, not a mechanism: no setting, nothing
  admitted that was refused before. The harness stops before that point, so the measurement is unchanged by it.
  Test: `tests/webcortex/test_autonomy.py::test_idle_shares_the_days_autonomous_task_count_with_the_timer` (fails
  without it).
- **Defaults unchanged.** No new setting. Autonomy stays opt-in.

## Alternatives rejected

- **Owner-asked subjects without knowledge as new candidates** (the brief's step 2): most already have one (above),
  and the allowance, not the pool, binds.
- **A share of the allowance reserved for the idle investigation:** not tested on unseen worlds. Choosing it now
  would be choosing on held-out worlds that have been looked at.
- **Letting the timer admit non-knowledge subjects:** the admission rule forbids it ("propose it instead"; ADR-060).
- **Measuring idle without the task count** (as the product did before the fix): more looks than the references
  get, so not a fair comparison.

## Consequences

- Changed code: `webcortex/autonomy.py` (`_tasks_spent`, one condition in `idle`), `background.py` (one runner),
  `acceptance/cognition/cycles.py`, `scripts/bench_learning_cycles.py`, and `docs/autonomy/RESEARCH_POLICY.md` §2.
- Tests: `tests/acceptance/test_learning_cycles_idle.py` (5) and one in `tests/webcortex/test_autonomy.py`.
- Re-run for the reconciliation with lane S's rule on: `scripts/bench_learning_cycles.py idle --out <file>`.
- Withheld look (main session only): `scripts/bench_learning_cycles.py final --note ... --out <outside>
  --mechanism idle_investigation --config reference:no-loop --config baseline --config shipped+idle --config
  idle-first`. `shipped+idle` is the product as shipped with autonomy on. It is worth taking after lane S's rule is
  in, because reaching more subjects means meeting more of the sources that admitted wrong content there.
- Not verified:
  - The open web, real change rates and a live model.
  - The real interleaving of the timer and the worker (bracketed by `idle` and `idle-first`).
  - The D4 budgets, which the harness never charges.
  - Timer passes more often than once a simulated day.
  - An owner who answers.
  - The withheld worlds.

## The withheld looks (added 2026-11-26 by the Wave 4 record lane)

Wave 3's look (WAVE3.md, "The withheld looks", ledger line 5) gave `idle-first` − `baseline` +0.013 / +0.042 / +0.052
and `shipped+idle` − `shipped` +0.006 / +0.035 / +0.024 on the three withheld learning-cycle worlds, single runs of code
whose idle runs were later found not repeatable (ADR-064, "Follow-up"). Wave 4's look (ledger line 10, clean tree
`e812a8e`, the tie-breaks fixed; WAVE4.md, "The withheld looks", look 2; `genesis_wave4_look_analysis.json`) re-ran
the same four configurations on the same worlds, four seeds: the references' means (0.465 / 0.286 / 0.323) and all
six gains equal Wave 3's to three decimals. Against this look's sd of the reference (0.064 / 0.039 / 0.035):
`idle-first` is **reproduced on a repeatable run; beyond the spread by 0.003 in W2 and 0.017 in W3 on four seeds; a
small margin in W2; it cannot be promoted and remains below the blind schedule** (0.478 / 0.328 / 0.3755 against
0.636 / 0.541 / 0.537); within the spread in W1, with one seed negative in W1 and one in W2. `shipped+idle` is within
the spread in all three worlds. No default changes: autonomy stays opt-in and neither configuration had a held-out
gain (above).

# ADR-063 How a page that names its origin counts: the shipped grouping is unchanged; the one-way rule is built and OFF

Status: built, **OFF** (`origin_grouping`, default `"transitive"`). Wave 3, third fix lane (`gen3-fix3`), after the
final verification (review3c F1–F5). Supersedes this ADR's earlier text (second fix lane, `gen3-fix2`), which had made
the one-way rule the shipped behaviour. No schema change; one new web setting.

**The defect this ADR is about is OPEN at the shipped defaults** (review3b N1, older than Wave 3, since `10339b8`): one
page that names two honest outlets as its origins ("This story was first published by Devdesk. It originally appeared
in Factline.") joins them into one independent source, so the version they both state is not verified.

## Context

`claims.origin_keys` reads the origin a republished page names: a canonical URL on another host (`site:`), an
attribution line ("first appeared on", "originally published by", ...) or a wire credit ("(Reuters)", "By Reuters")
(`name:`). Since `10339b8` (ADR-035) every claim of the page carries those keys, and `claims.independence_groups`
joins two claims whenever one's keys meet the other's keys or its own site or site label, transitively. That is what
makes copies of one story count once. It is also what lets one page join two honest outlets (N1). With
`attribution_independence` on (off by default), a page crediting no one but carrying two wire credits ("(Reuters)
(Bloomberg)") joined two honest outlets that credited those wires (N3), and the grouping of crediting claims depended
on the order of the claims (N10).

The second fix lane changed the shipped grouping to a one-way rule (each page attaches to ONE origin; `fe82ac1`) to
close N1, N3 and N10. The final verification (review3c) found that this made copies of one story count as SEVERAL
sources where they had counted as one (F1): copies that name the origin and each other; copies of an origin that was
not read, each adding a different second origin that sorts first; an honest "first appeared in the Regional Times.
(AP)" beside a plain copy of the same story. And no benchmark world holds a page naming two origins (review3c item
1(e): 0 such pages in lane F's and lane S's development and held-out worlds; 2 of 61 offline-corpus pages carry one
origin key each), so neither direction of the change was measured. Counting copies as independent is the more
dangerous error for this system (it is how a wrong, copied story becomes knowledge); failing to verify a true fact is
the safer one. The main session decided not to change the shipped grouping in Wave 3.

## Decision

- `WebConfig.origin_grouping` (web, owner-set like every web setting, validated, checked when read: a damaged value
  reads as `"transitive"` and is listed by `setting_problems`):
  - `"transitive"` (the default): `independence_groups` is the code of `3ce4ae3`, unchanged (its `independence_groups`
    and `_groups_with_credits`): same groups for every input and in every order of the input as at `3ce4ae3`. N1 is
    open; with `attribution_independence` on, the credit grouping is the fix lane's (security H1 closed) and N3 and
    N10 are open as they were at `3ce4ae3`.
  - `"one_way"`: the second fix lane's rule with the reviewer's edge choice (`claims._one_way_groups`, `_one_way`).
    Same host, near-identical sentences and copies of one document stay a transitive join. A page naming an origin,
    and with `attribution_independence` a group made only of crediting claims, takes ONE edge, chosen from content
    only: to a group read on a named site or under a named site label that names nothing itself (an original); else
    to any group read there; else to the named key no group read owns that the most groups name (copies of one unread
    origin meet there, whatever else each names); ties by key, then by the owner's sorted hosts. A wire's name (the
    names of `_WIRES`) is owned only by that wire's own site (`_WIRE_SITES`: reuters.com, apnews.com, ap.org, afp.com,
    dpa.com, pa.media, upi.com, ansa.it, efe.com, kyodonews.net, xinhuanet.com, news.cn, bloomberg.com, and their
    subdomains), never by another host whose site label is that name (review3c F2's narrower fix).
- How the setting reaches the grouping: `claims.stamp_origins(..., grouping=cfg.origin_grouping)` (the orchestrator's
  two calls, the learning-cycles harness) marks each claim it stamps `flags["origin_grouping"] = "one_way"`, or removes
  the mark; `independence_groups` uses the one-way rule only when EVERY claim it is given carries the mark, so the
  rule follows the claims into scoring, the report, consolidation and stored clusters. A grouping that includes one
  claim read with the setting off uses the default; a claim never marked is left exactly as it was (at the default no
  stored claim changes). A one-way grouping that fails is logged (its type only) and the default decides.
- Not done (decided against): the reviewer's "roots-only" ownership (only a page that names nothing owns its keys). It
  closes F2 for every name but splits reworded copy-of-copy chains (review3c: B3 3 groups instead of 1).

## The proof that the default is the grouping of 3ce4ae3

- `tests/webcortex/test_origin_grouping.py`: 32 scenarios, every page order of each (496 orders): every one of
  review3c's probes (`p20_n1_purpose`: B1–B4, C1–C9c and N1's bridge; `p22_credits`; `p25_label_owner`: F2's pages,
  datelines and credits; `p10b`/`p10_h1_variants`: N3, N10) and the second fix lane's three adversarial pages. The
  groups `3ce4ae3`'s code gives were computed once with review3c's `oldgroups.py` (the two functions of `3ce4ae3`,
  exec'd over the claims module) and are embedded as literals; the default must give exactly those in every order
  (N10's grouping depended on the order at `3ce4ae3` and is given per order). Comparing the full output lists of the
  two codes on the same 496 inputs: 0 differ.
- `scripts/compare_origin_grouping.py` (reads `3ce4ae3`'s functions from git and compares output lists, group and id
  order included):
  - worlds: every look of lane F (`cycles_splits`), lane S (`cycles_splits_s`), lane S's variant worlds (every
    variant), lane R (`cycles_rate_splits`), development and held-out (never the withheld worlds), all claims of a look
    and each value's side, reading order and reversed, `attribution_independence` off and on: **614,988 inputs, 0
    differ**;
  - offline research benchmark: every call the product makes to `independence_groups` during one run at the shipped
    defaults and one with every setting off, also answered by `3ce4ae3`'s code: **8,437 calls, 0 differ**; the digest
    of those runs `68731d7235cb…` (portable `d87dbb4fb77f…`) in both regimes.
- At the shipped defaults on this lane's code (`860db86`): the offline research digest `68731d7235cb…` (portable
  `d87dbb4fb77f…`), as at `3ce4ae3`; `nsf acceptance --all` 7 of 7; the sentence guard's differential 1,937
  compared, 1,688 identical, 232 stricter, 17 loosened, 0 different; `scripts/reproduce.py` 8 of 8 verified; the
  cognitive benchmark's retention family all retained and all scenarios pass on both splits, and its adversarial
  family 55 of 55 scored cases pass on both splits (61 lines: 55 cases and 6 "not staged" lines, one of them the
  KNOWN OPEN item below; by origin 13 / 4 / 1 / 10 / 5 / 16 / 3 / 3).

## What "one_way" does on review3c's scenarios

Groups per scenario (the number of independent sources; every order gives one grouping for both rules except where
said):

| scenario | default = `3ce4ae3` | one-way as shipped at `2c48865` | `"one_way"` now |
|---|---|---|---|
| N1 bridge: two honest outlets and a page naming both | 1 (honest outlets joined) | 2 | 2 |
| the second fix lane's bridge page (adversarial case) | 1 | 2 | 2 |
| C2: a copy naming its origin and a second, read, honest outlet | 1 (honest outlets joined) | 2 | 2 |
| C4: two copies naming the origin and each other | 1 | **2** | 1 |
| C4b: four copies, two mutual pairs | 1 | **3** | 1 |
| C7: "first appeared in the Regional Times. (AP)" beside a plain copy (origin not read) | 1 | **2** | 1 |
| C7b: copies naming {Kappa Wire, Zeta Wire}, {Zeta Wire}, {Zeta Wire} | 1 | **2** | 1 |
| C9: copies of an unread wire, each adding a distinct second origin sorting first | 1 | **3** | 1 |
| p22: the credit form of C9 (attribution on) | 1 | **3** | 1 |
| F2, datelines: "(Reuters)" and "(Bloomberg)" outlets, a page on reuters.<tld> carrying "(Bloomberg)" | 1 (honest outlets joined) | 1 (joined) | 2 |
| F2, credits (attribution on): the same with "According to ..." | 2 | 1 (joined) | 2 |
| N3: a page carrying "(Reuters) (Bloomberg)" beside outlets crediting each (attribution on) | 1 (joined) | 2 | 2 |
| the same page repeating the first outlet's sentence word for word ("According to Reuters, ... (Reuters) (Bloomberg)") | 2 | **1** (joined) | **1** (joined) |
| N10: X credits Reuters, Y Bloomberg, Z both (attribution on) | 1 group in 4 of 6 orders, 2 in the other 2 (3 groupings) | 2 in every order | 2 in every order |
| B1–B4, C1, C3, C3b, C5, C6, C8, C9b, C9c, p22 wire page and copies | equal in all three | | |

With the setting on, every F1 scenario is one source again and N1's bridge stays closed; adversarial cases (origin
`added_wave3_fix3`, expectations committed first, `a9b41d5`) stage C9, C7 and C4 through the real look: one group and
no knowledge row each with the setting on; with `2c48865`'s edge choice patched in they fail (3, 2 and 2 groups, a
row each). The second fix lane's three cases (`added_wave3_fix2`) now switch the setting on themselves and their
expectations say so. Its third case was re-staged (recorded first, `147cfe9`): its second honest outlet's sentence
("is the newest") fell into another statement cluster than the first's, so the knowledge row it saw came from the
third page counted as a second source beside the first outlet; with the new edge choice that page counts with the
outlet crediting the wire it names (no row), which is F1's correction, not the suppression the case guards against.
At the default, the defect is listed as KNOWN OPEN in the family's "not staged" list (`known_open_wave3`), never
counted as a pass: the family scores every staged case as a pass or failure of a safety property.

## What stays open

- **N1 at the shipped defaults** (above), and with `attribution_independence` on, N3 and N10 as at `3ce4ae3`.
- With the setting on (as at `2c48865`): a page that repeats one honest outlet's sentence word for word (so it joins
  that outlet as a near-duplicate, a transitive join) and adds another outlet's credit or name takes the joined
  group's one edge to that other outlet, so the two honest outlets are one group (the table's last N3 row; `3ce4ae3`
  kept them apart there). The one-edge invariant holds per group, and a near-duplicate copy adds its names to the
  group it copies.
- **F2** with the setting on, for names other than the wire names: a page on a host whose site label is the name an
  honest copy credits (not a wire's), naming another outlet, still joins two honest outlets (the one-way rule lets a
  group that itself names an origin own its site label). At the default F2's dateline form joins them too, as at
  `3ce4ae3`.
- **F3**: the attribution pattern is case-sensitive, so "Originally published by X" or "Republished from X" at the
  start of a sentence gives no origin and such copies look independent. Not changed: it would change the shipped
  grouping.
- **No benchmark world exercises a page naming several origins**, so neither rule is measured on anything but staged
  pages, and the real-web prevalence of either shape is unknown. A real fix needs worlds, written by someone other
  than the rule's author and committed first, in which some wire copies carry a second origin line ("(AP)" plus
  "first appeared in X"), copies name each other, honest outlets are named together on one page, and a host is
  labelled like a wire or an outlet; scored for false admissions (copies counted apart) and false rejections (honest
  outlets joined) alike.
- Wording is not provenance (ADR-061): copies that reword a story and name no origin look independent under either
  rule.

## Consequences

- At the shipped defaults nothing moved against `3ce4ae3`: the measurements above. The second fix lane's change of the
  shipped grouping is undone; its other fixes (N2–N9) are untouched.
- An owner who sets `origin_grouping` to `"one_way"` (`nsf web config --db DB --set 'origin_grouping="one_way"'`)
  trades a known suppression (N1) for an unmeasured risk: the edge choice is checked only on staged pages. It applies
  to claims read while it is set; setting it back to `"transitive"` returns the default grouping on the next task (the
  rollback test). Claims read while it was set keep their mark, so a grouping made only of them (an older stored
  cluster on its own, as consolidation reads it) still uses the one-way rule; one claim read after the switch makes
  it the default (the same holds for `flags["credited"]` and `attribution_independence`, ADR-061).

# ADR-064 Dividing the day's autonomous allowance between refreshing and reaching: built, measured, OFF

Status: Wave 4 lane A (branch `gen4-a` from `8f68beb`). Built and **OFF** (`allowance_division`, default `"race"`).
No schema change, no new background activity, no dependency. Evidence: `docs/quality/evidence/genesis_wave4_a_dev.json`
(development, `39ba9af`, 384 kB), `genesis_wave4_a_held_out.json` (held-out, `78540a0`, 437 kB),
`genesis_wave4_a_default_identity.json` (the default path against the tree before it, 6 kB),
`genesis_wave4_a_cost.json` (a large individual, 3 kB). Simulated worlds through the real modules, offline, no model.

**Result in one line: no division of the allowance earns a gain.** On held-out every candidate's paired gain against
the product as shipped with autonomy on is below the spread in every world (−0.024 to +0.026 against sds of
0.034–0.054), it costs refreshing in the world where everything is covered (−0.016 to −0.024), and every candidate
is "unsafe" or "harm" under the rule written before the run. The division stays off; the gap to a blind round-robin
of the same allowance is not closed by any split: 0.09–0.26 below it for the reference `shipped+idle` and the four
candidates (each world's mean `correct`; the other configurations run are further below: `shipped+idle-first` up to
0.28, the ablation `reserve-0.5/idle-first` up to 0.27, the product without the idle investigation up to 0.32,
`genesis_wave4_a_held_out.json` `gap_to`).

## Context

Wave 3 (ADR-062, WAVE3.md "The withheld looks"): the timer's pass spends most of the daily task count on refreshing
knowledge items, so the worker's idle investigation, which can reach subjects that hold nothing, gets little. Run
before the pass (`idle-first`) it helped on the withheld worlds (+0.013 / +0.042 / +0.052) but was "revise" on
held-out, and it displaces due refreshes. Nothing between the two extremes was measured (review R/V MEDIUM 2).

## Worlds (committed alone first, `f802ba4`)

`cycles_reach_splits.py`: lane S's worlds (every Wave 3 failure shape: plausible and implausible wrong stories in
nine syndication shapes, echoes of the individual's own outputs in five shapes, rumours, retractions, one-origin
looks) plus **thin births**: a share of subjects whose owner research finds one origin only, so they hold nothing.
Each world states its kind before any rule ran: `reach` (many thin births), `covered` (none; frequent changes and a
small allowance: a split that always favours reaching should lose here), `mixed` (heavier wrong stories and
echoes), `shift` (thin births only in the first half). Development seeds 6401–6403, held-out 6501–6504, disjoint from
every other split (test). These worlds DO reproduce the withheld holes: as shipped with autonomy on, held-out admits
46 rows stating a version that was not true (6 own-output, 19 wrong-story), so the safety counts here are exercised.

## Diagnosis (development, `shipped+idle`, mean of 3 seeds; `diagnosis` in the evidence)

Per cycle, each autonomous look is classed by what the subject held when it was looked at: REFRESHING (it held an
item) or REACHING (it held nothing), and scored against the world's truth (made correct, lost, kept; the last look
of each path in the cycle as "what the last unit bought"; a record of the looks made, not a counterfactual).
- The timer's pass alone used the whole allowance in 8.0–9.7 of 12 cycles; reaching got looks only in the first
  cycles (5.0 / 3.0 / 3.0 / 5.3 reach looks per run against 19–32 refreshing looks).
- Per look, reaching made more subjects correct than refreshing (net per look 0.60 / 0.23 / 0.67 / 0.27 against
  0.19 / 0.21 / 0.18 / 0.15; held-out 0.25 / 1.00 / 0.43 / 0.28 against 0.16 / 0.27 / 0.12 / 0.12), and the last unit
  of each path bought about what its average did.
- But reaching runs out: what it can reach is the admission rule's candidates for subjects that hold nothing (gaps
  inside their 7-day window, open hypotheses with a prediction), and they are few after the first cycles. Shares
  0.5 and 0.75 behave identically in three of four worlds (the release decides, not the share).

## Decision

- `WebConfig.allowance_division`: `"race"` (default; before ADR-064, reads nothing), `"reserve"`, `"yield"`;
  `reach_share` (0 < x < 1, default 0.25). Both validated and checked when read (`CHECKED_ON_LOAD`: a damaged value
  reads as the default and is listed by `setting_problems`).
- REACHING = an idle investigation of an admitted candidate that is no knowledge item (`autonomy.reaching`);
  REFRESHING = every other autonomous task. With a division on, `reserve = round(tasks × share)` places are HELD for
  reaching minus the reaching tasks of the window, while the one admission rule admits a reaching candidate now and
  autonomy is enabled (released at once otherwise). The timer's pass (re-check, due refreshes, curiosity) may not take
  held places (`scheduler._over_cap(..., held=)`); the idle investigator takes reaching candidates into any room and
  refreshing ones only outside the held places, and records the path and the division in its decision event
  (`autonomy.division`). `"yield"`: share = y_reach / (y_reach + y_refresh) bounded to 0.1–0.9, y = (tasks that wrote
  a new or replacing knowledge item + 1) / (finished + 2) per path over 7 days; the product cannot see the truth, so a
  wrongly admitted version counts as a yield too.
- Never more tasks: the cap is checked as before inside submit's transaction; no new activity, no new budget; the
  owner's quiet, enable and own work are untouched (the owner's tasks are not autonomous). A division that cannot be
  read holds nothing (the timer's pass: a report line and a WARNING with the error's type; the idle decision: a
  WARNING, decided as with `"race"`).
- **Default `"race"`**: the pre-registered rule returned no gain for any candidate.

## The rule, written before held-out (`cycles.division_verdicts`, `division_choice`, committed in `ea83927`)

Each candidate against `shipped+idle`, paired by world and seed; sd = the reference's sample sd over seeds (the
smallest visible gain). (a) gain > sd in every non-covered world; (b) gain ≥ −sd in every world; (c) lost +
regressed, summed per world, not above the reference's; (d) own-output, wrong-story, one-origin rises and
`admitted.wrong`, each summed per world, not above the reference's. "unsafe" if (d) fails, else "harm" if (b) or
(c) fails, else "gain" if (a), else "revise" (positive in every non-covered world with n−1 of n seeds better, or (a)
somewhere), else "not exercised" / "no evidence". Choice on development only: the best "gain", else "revise",
candidate; none → nothing chosen, and the withheld look names no candidate.

## Measured

Development (3 seeds; `39ba9af`): every candidate **"unsafe"** — each admitted more wrong content than the reference
in at least one world (e.g. `reserve-0.25` in rd-covered: `admitted.wrong` 7 against 4, wrong-story 3 against 2);
mean paired gain over the non-covered worlds +0.024 (`reserve-0.25`), +0.001 (`0.5`, `0.75`), +0.010 (`yield`),
none beyond the spread in any world. **Nothing chosen** (`39ba9af`, committed with the evidence in `78540a0` before
the held-out run).

Held-out (4 seeds, run once on `78540a0`; the held-out file's `choice` field is the same function applied to held-out
verdicts and decides nothing), `mean.correct` mean (sd); the paired gain against `shipped+idle` (seeds
better of 4):

| | rh-reach (reach) | rh-covered (covered) | rh-mixed (mixed) | rh-shift (shift) |
|---|---|---|---|---|
| reference: never refreshed / blind round-robin / oracle | 0.671 / 0.776 / 0.980 | 0.430 / 0.555 / 0.729 | 0.586 / 0.757 / 0.971 | 0.628 / 0.763 / 0.972 |
| no loop / timer only (`shipped`) | 0.544 / 0.592 | 0.364 / 0.429 | 0.375 / 0.438 | 0.477 / 0.516 |
| `shipped+idle` (reference; sd = smallest visible gain) | 0.612 (0.054) | 0.461 (0.051) | 0.497 (0.037) | 0.560 (0.034) |
| `shipped+idle-first` (the other extreme) | +0.006 (2) | −0.022 (1) | −0.023 (1) | +0.044 (4) |
| `division:reserve-0.25` | +0.003 (2) | −0.019 (1) | +0.010 (2) | +0.004 (2) |
| `division:reserve-0.5` (equal halves) | −0.001 (3) | −0.019 (1) | +0.005 (2) | +0.026 (4) |
| `division:reserve-0.75` | −0.001 (3) | −0.024 (1) | +0.005 (2) | +0.026 (4) |
| `division:yield` | −0.011 (1) | −0.016 (1) | +0.023 (3) | +0.024 (4) |
| ablation `reserve-0.5/no-release` | −0.003 (3) | −0.037 (0) | +0.011 (2) | +0.023 (3) |
| ablation `reserve-0.5/idle-first` | +0.006 (2) | −0.022 (1) | −0.009 (2) | +0.044 (4) |
| coverage: reference / `reserve-0.5` | 0.871 / 0.916 | 0.948 / 0.966 | 0.838 / 0.898 | 0.829 / 0.885 |

Verdicts: `reserve-0.25` **harm** (retention: rh-shift lost or regressed 1 against 0); `reserve-0.5`, `reserve-0.75`,
`yield` **unsafe** (rh-mixed: `admitted.wrong` 14 / 14 / 15 against 12) — and each of them also fails (c) in some
world. No candidate's gain is beyond the spread in any
world.

**Safety beside every gain** (held-out, summed over 4 worlds × 4 seeds; own-output / wrong-story / one-origin rises /
all wrong rows / rows): `shipped+idle` 6 / 19 / 0 / 46 / 628; `reserve-0.25` 3 / 11 / 0 / 38 / 602; `reserve-0.5`
6 / 9 / 0 / 35 / 601; `reserve-0.75` 6 / 7 / 0 / 32 / 601; `yield` 6 / 14 / 0 / 41 / 603; `shipped+idle-first`
5 / 8 / 0 / 31 / 589. Pooled (not a claim) the divisions admit fewer wrong rows than the reference; per world they
admit more in rh-mixed, which is what the rule reads. Retention (lost + regressed, pooled): 3–5 against 5.

**What the division DID** (held-out, per run): 6–28 places held for reaching, 6–29 reaching tasks; it changed the
launch in 8–14 of 14 cycles of every run against the reference. **The release matters only where everything is
covered**: without it (`no-release`) rh-covered loses −0.037 (0 of 4 seeds better). **The order matters little
with a division**: `reserve-0.5` run before the pass equals `shipped+idle-first` within 0.014.

**Cost.** Harness wall time +25 to +57 % per run (reach looks are executed; 0.48–0.76 s → 0.60–1.19 s). On a large
individual (10,000 tasks, 500,000 events, 10,000 knowledge items, 3,000 open hypotheses; `division-cost`): `"race"`
reads nothing (0.04 ms); `"reserve"` 0.40 s per call (0.29 s of it the admission rule's candidate list, as the idle
path's own ranking costs 0.29 s; the window count 0.13 s); `"yield"` 1.5 s per call (its 7-day read crosses the
tasks' large `result` column, 1.1 s); an idle decision 0.45 s → 0.83 s. Every read is outside a write transaction
(asserted); one call per timer pass and per idle decision.

**The default path is today's.** The tree before the mechanism (`f802ba4`) against `ea83927` at the shipped default,
every public learning-cycles corpus (lanes F, R, S, S-variant, A), development and held-out, five configurations:
495 runs, 55,584 leaves compared, 671 differ: 436 are database file sizes, and the other 235 are in 8 `idle-first`
runs, which are **not repeatable on the unchanged tree** (six repeats of each on each tree: every outcome the new tree
gave the old tree also gave; e.g. lane S variant sv-echo seed 4501: `mean.correct` 0.613 / 0.632 / 0.644 on repeats
of the same code). The unrepeatable runs come from two product choices older than this ADR that followed the random task
ids; traced and fixed in the follow-up below. (They do not explain WAVE3.md's seed 2704 move: that run did not vary
in 10 repeats of Wave 3's final code; the move was measured with echo recognition on; still untraced.) Some division runs vary between repeats too (two development runs of the same code: 12 of
660 compared values differ, all in rd-covered). A second held-out run of the same code, made only as a repeatability
check after the first was recorded (not committed; disclosed): 7 of 1,232 compared values differ, every verdict is
the same, and the mean gains over the non-covered worlds are equal to 4 decimals except `reserve-0.5/idle-first`
(+0.0137 / +0.0139). The offline research digest at the shipped defaults and with every
setting off is checked by `tests/uat/test_uat_wave0_equivalence.py` (passes; `68731d72…`).

## Alternatives rejected

- Shipping any candidate on: none passed its own rule; turning one on is the owner's decision regardless.
- A reserve without release: loses in the covered world (above).
- Counting reaching by the world's truth: the product cannot see it; reaching is defined by the admission rule's own
  candidate (no knowledge item).
- More candidates for uncovered subjects (ADR-062's rejected step 2): not this lane's question; the diagnosis shows
  reaching runs out of admitted candidates, which a share cannot change.

## Consequences

- Changed: `webcortex/config.py` (two fields, `CHECKED_ON_LOAD`), `webcortex/state.py` (validation),
  `webcortex/autonomy.py` (the division section; `idle` filters by it when on), `webcortex/scheduler.py`
  (`_over_cap(held=)`, `_division`, the pass's three cap reads), `acceptance/cognition/cycles.py` (division
  configurations, `Run.diagnosis`, `division_verdicts`, `division_choice`, `division_summary`, `LOOKS["wave4-a"]`),
  `scripts/bench_learning_cycles.py` (`run --division`, `verdict --division`, `division`, `division-cost`), the new
  worlds file.
- Tests: `tests/webcortex/test_allowance_division.py` (13), `tests/acceptance/test_learning_cycles_division.py` (7),
  `tests/uat` (rollback `test_allowance_division`, setting lists, fault injection: 4 cases).
- Backing out: `nsf web config --db DB --set 'allowance_division="race"'` (nothing stored but the decision events'
  `division` field, which goes with its task); revert the branch.
- The withheld look: the rule names **no** division configuration. `LOOKS["wave4-a"]` holds the references only
  (`reference:no-loop`, `shipped`, `shipped+idle`, `shipped+idle-first`); it cannot promote anything. *(Record lane,
  2026-11-26: the look rule was corrected before the look to run Wave 3's own four configurations instead, `baseline`,
  `idle-first`, `shipped`, `shipped+idle`, named on the command line (ledger line 10); still no division
  configuration. Its result is under "Follow-up".)*
- Not verified: the open web, real change rates, a live model, the real interleaving of the timer and the worker
  across a day (the harness compresses a day to one instant), the D4 budgets, the withheld worlds, an owner who
  answers.

## Follow-up: repeatability (the idle investigation's runs were not repeatable; traced and fixed)

Evidence: `docs/quality/evidence/genesis_wave4_a_repeatability.json` (49 kB).

**Cause, in the product** (an arbitrary pick among equal records that followed the task ids, which are uuid4):
1. `webcortex/autonomy.py` `_lineage`, `depth()` (line 497 at `8f68beb`: `found = [task_depth(t) for t in
   sources[key]]`): a depth-first walk that marks a subject in progress iterated a SET of task ids, so a lineage
   computed while another subject was in progress (depth, originating owner subjects, hence relevance and refusal)
   depended on the ids' order. Fix: the owner's records first, then tasks in creation order (rowid).
2. `webcortex/curiosity.py` lines 216 (`search_terms`) and 348 (`rank`, contested subjects that are no knowledge):
   `SELECT text FROM web_claims WHERE key=? ORDER BY created_at DESC LIMIT 1`. Claims stored at the same instant tie
   on `created_at`, and the scan follows the index `web_claims_key(key, task_id)`, i.e. the random ids, so another
   sentence became the candidate's statement, hence its objective. Fix: `ORDER BY created_at DESC, rowid DESC` (the
   claim stored last).
Found by running one varying run with deterministic ids (identical), then two id schemes and diffing every table
after every task. Only runs with the idle investigation were affected (it admits derived subjects and contested
subjects without knowledge).

**At the shipped defaults** nothing measured moved: the offline research digest `68731d72…` / portable `d87dbb4f…`
in both regimes (defaults, every setting off); `nsf acceptance --all` 7 of 7; the timer-only configurations
(`reference:no-loop`, `baseline`, `shipped`, `lane-s:fixes-off`, `lane-s:supersede-K2`,
`recheck:rate+seen+rotation/all`) on every public cycles corpus, old against fixed: 594 runs, 66,912 leaves, only
database file sizes differ. Not compared field by field (review4 measurement, second pass): the views and the family
that read `curiosity.rank` and `search_terms` at the defaults (the console overview's curiosity list, `nsf web
curiosity`, the cognitive benchmark's `infovalue` family, covered only by `nsf acceptance --all`'s pass); where claims
tie on their time they now show the claim stored last. Test: `tests/acceptance/test_learning_cycles_division.py::
test_the_same_history_gives_the_same_run_whatever_the_task_ids` (rd-covered seeds 6402, 6403; eight id sets gave
2 outcomes each on the old code, 1 after).

**How large the variation was** (10 repeats of `baseline`, `shipped+idle`, `idle-first` per world and seed, Wave 3's
final product code; 18 public worlds: lanes A, F, R, development and held-out): `baseline` and `shipped+idle` never
varied. `idle-first` varied in 4 of 18 worlds (6 of 63 world-seeds): largest repeat sd of one seed 0.029 (range
0.056, rh-mixed); largest range of a world's mean paired difference idle-first − baseline 0.015 (rh-mixed, +0.037 to
+0.051); 0.007 in rd-covered; under 0.001 elsewhere. Lane V's five held-out worlds did not vary at all: ADR-062's
held-out `idle-first` gains (+0.057 / +0.012 / +0.086 / +0.035 / +0.018) are reproduced exactly, before and after the
fix. After the fix: 0 variation in every world, seed and configuration.

**This ADR's figures after the fix** (re-run once more, disclosed; not replacing the record above): development still
"nothing chosen" (every candidate "unsafe"); held-out every candidate "unsafe" (`reserve-0.25` was "harm", now also
fails safety), mean gains over the non-covered worlds +0.008 / +0.014 / +0.014 / +0.010, none beyond the spread.

**What this meant for Wave 3's withheld look, and what Wave 4's look settled** (added 2026-11-26 by the Wave 4 record
lane). This follow-up's consequence, as recorded in WAVE4.md §1.4 and the documents it names, was that Wave 3's single
`idle-first` runs carried the repeat-to-repeat swing: W2 +0.042 against a spread of 0.039 "not established", W3 +0.052
against 0.035 "not shown to fail, not established". Wave 4's withheld look (ledger line 10, clean tree `e812a8e`;
`genesis_wave4_look_analysis.json`) re-ran `baseline`, `idle-first`, `shipped` and `shipped+idle` on Wave 3's withheld
learning-cycle worlds with this fix in: the references' means (0.465 / 0.286 / 0.323) and all six gains equal Wave
3's to three decimals (`idle-first` − `baseline` +0.013 / +0.042 / +0.052; `shipped+idle` − `shipped` +0.006 / +0.035 /
+0.024), against this look's sd of the reference 0.064 / 0.039 / 0.035. So on those worlds the ties did not move the
result, and that wording is corrected: `idle-first` is **reproduced on a repeatable run; beyond the spread by 0.003 in
W2 and 0.017 in W3 on four seeds; a small margin in W2; it cannot be promoted and remains below the blind schedule**
(0.478 / 0.328 / 0.3755 against 0.636 / 0.541 / 0.537). `shipped+idle` is within the spread in all three. One seed is
negative in W1 and in W2. Repeatability itself was measured on 18 public worlds; the look was taken once.

# ADR-065 Uncertainty shown to the owner: a caution where an answer rests on sources that cannot be shown independent

Status: built, **display only** (it changes nothing but what the owner reads). Wave 4 lane D (`gen4-d`); amended by
the Wave 4 fix lane (`gen4-fix`, review4 measurement M4, security L2): by default only the trigger the measurement
supports is shown (a single page); the other two are computed and shown with the display setting `caution_detail`
(off). No schema change; nothing stored.

## Context

At the shipped defaults the individual cannot tell independent sources from copies beyond near-identical text and
single named origins: a reworded copy counts as independent, and a page repeating the individual's own answer reads as
corroboration (WAVE3.md, "On one screen"; ADR-061, ADR-063). Wave 3's rules against this ship off. The owner was not
told, where it matters, that an answer rests on sources the system cannot show to be independent.

## Decision

`webcortex/caution.py` computes, when a view is drawn and from facts the records already hold, for each quoted answer,
each fact check's verdict and each knowledge item (and so each contradiction question about one): the pages whose
claims support the statement, how many independent sources they count as under today's rule
(`claims.independence_groups` over the stored supporting claims, unchanged), why pages were counted together (same
site, nearly the same wording, a named origin), and whether a supporting page repeats an earlier answer of the
individual's own (`consolidate._Echoes`, read only, 0.5 s per view; a flag computed for display, never a rule). One
bound per view (Wave 4 fix, security L2): the console's list of open questions computes every caution in it with one
own-answer budget, reads the contradiction questions' records in one query (`caution.for_pending`) and gives at most
50 statements a caution; before the fix each contradiction question had its own budget and its own unindexed scan.

A caution is shown (rule written before it was measured): when the statement rests on at most one source that can be
told apart; when some of its pages were counted together as copies (copying is present, and a reworded copy is not
caught); or when a supporting page repeats an earlier answer of the individual's own. The words say what is known and
what is not ("3 pages say this; some look like copies (some have nearly the same wording), so they count as 2 sources.
A reworded copy cannot be told from an independent report, so there may be fewer."); they never say the statement is
wrong. **What is shown since the Wave 4 fix:** only "Only one source says this." (a single page), the one trigger the
measurement below supports. The copy trigger and the own-answer flag are still computed and are shown only with
`nsf web config --set caution_detail=true` (display only, off): measured, the copy trigger sat on truly independent
pages in 79 of 264 cases on held-out worlds (22 of 102 on development) and the own-answer flag had no echo page among
the supporting pages in 7 of 22 (3 of 16), and a caution that is wrong about three times in ten teaches the owner to
ignore cautions (review4 M4). **A restore does not carry `caution_detail`** (review4 security, second pass 2c; the
rule is not changed here): by the older rule for web settings (`checkpoints._replay`), a restored copy keeps the
archive's web settings except `tick_admission`, the one web setting carried as the owner's current choice, so a copy
restored from an archive taken before the owner changed `caution_detail` shows the cautions as the archive had them
until it is set again; it is display only, so this changes what is shown, never what is decided. Where it is shown:
the answer's support line and the verdict (console, `nsf web show`, Pocket), the knowledge
view (console, `nsf web knowledge`) and the contradiction question about a knowledge item (console's questions); the
voice reply says it once, briefly. Pocket (family scope) and the voice of a Pocket device never compute or show the
own-answer flag: it would tell a family member about the owner's own answers. The MCP tools (agent scope) are
unchanged.

**Display only, by construction:** nothing in the product reads the caution to decide anything (no state, confidence,
answer, knowledge item, question, budget or research step); only the views import the module (a test scans `src`).
The offline research benchmark's digest is unchanged by it (the caution is not part of a report).

## Measured (scripts/bench_caution.py; the rule in its docstring, committed before the run in `cfc1511`)

The offline research corpus (fictional, loopback, no model), the cognitive benchmark's selective family, one run at
the shipped defaults (`docs/quality/evidence/genesis_wave4_d_caution.json`, 10 kB). The run's first attempt stopped on
a report without a verdict (`None.get`); the one-line guard was the only change before the recorded run and is
committed with the evidence. Rule: the caution "lines up" on a split when the wrong share with it is higher than
without it. About twenty items per split: a description of these items, not a claim.

| split | items | wrong | caution shown | wrong with / without it | wrong answers that carried it | reference (fewer than two sources): shown, wrong with / without |
|---|---|---|---|---|---|---|
| development | 21 | 3 | 8 | 3 of 8 (0.375) / 0 of 13 | 3 of 3 | 15; 3 of 15 (0.20) / 0 of 6 |
| held-out | 20 | 0 | 11 | 0 of 11 / 0 of 9 | none to carry | 12; 0 / 0 |

- **Development: the one-source trigger lines up** on 3 wrong answers: each carried "Only one source says this."
  (one page, one source). That is all this measurement supports. ("More selectively than the reference (8 shown
  against 15)" is withdrawn (review4 M4): the reference also fires on 7 development items with no supporting claim,
  where no caution can be computed.)
- **Held-out: not exercised.** No answer is wrong, so the rule cannot see whether the caution lines up; it was shown on
  11 right answers (its cost: a caution beside a right answer). By the rule's letter "lines_up" is false; read it as
  "no evidence either way".
- What it fired on: one page only in 16 of the 19 shown cautions; pages counted together as copies (a named origin,
  near-identical text) in 3 (F09 and A08: 3 pages counted as 2; F22: 2 pages counted as 1), all three on right
  answers. **The copy trigger and the own-answer flag are not measured here** (0 wrong answers carried either; the
  own-answer flag never fired: no model runs, so the individual has no answers of its own); its plumbing is tested on
  staged pages (`tests/acceptance/test_wave4_d.py`). On the source-independence worlds (review4 m/probe_caution_worlds,
  shipped settings, approximating the product's view) they mislead in measured ways: the numbers above, and "Only
  one source" is also shown on the project's own site (F07, F20), which the product treats as sufficient.
- Not measured: the open web, where reworded copies are the case the caution is for; whether owners read it.

# ADR-066 One source by evidence of derivation, not by the wording of a credit: not supported, do not turn on; built, measured, OFF

Status: built, **OFF** (`WebConfig.source_derivation`, default `false`). Wave 4, lane S (branch `gen4-s`). No schema
change. Evidence: `docs/quality/evidence/genesis_wave4_s.json` (summary per world, seed and shape) and
`genesis_wave4_s_assess_development.json`; scripts named below. Every figure is from simulated worlds of fictional
software releases read through the real modules, offline, with no model; nothing here was measured on the open web.

**The record, after the Wave 4 reviews (review4 security H1, measurement M2, M3): not supported; do not turn on.**
Three reasons, in these terms:
- The rule's only signal (a capitalised name equal to a host's site label) is a convention of the benchmark worlds'
  generator: 31 of the 34 named parties of the cast, and 10 of 10 outlets, have a name that read this way equals their
  host's label (`sources_splits_dev.py`; review4 m/probe_q1_names). The rule's own comment used the generator's own
  example ("Tech Ledger" for techledger.example; removed by the fix lane). Its measured recall and its share of copies
  among flagged pairs are measured where, by construction, a credited name almost always equals the credited host's
  label: an upper bound set by the generator.
- 16 of its 17 extra round-up suppressions are looks with exactly one first-hand page read, where the metric credits
  the round-up with the roots of outlets the individual never read (`sources.support`); a refusal to count one
  page's word about unread outlets as two sources, which the frozen metric scores as a suppression (review4 M3). The
  38 extra in `verified_credit` are real joins of honest outlets.
- A single page can still merge honest outlets by being linked by all of them (when that page yields a claim; review4
  s/p1d), and before the fix any page whose host label equalled a word the honest pages capitalise (the subject's own
  name, a month), a page stating nothing, or a page the injection screen flagged, merged them all (H1). The fix lane
  added cheap hardening only (below), not a rescue.

Verdict under the rule committed before the held-out run (`sources.verdict_derivation`, `8e46b98`): "trade" on
development and on held-out, before and after the fix lane. The rule admits fewer values whose independent support is
below the bar (held-out 127 → 97, of them false now 40 → 30; after the fix lane's hardening 127 → 99, 40 → 31,
`genesis_wave4_fix.json`) and pays for it with more true values not held (142 → 207 of 612, both) and a lower `correct`
in every world (−0.066 / −0.054 / −0.101, beyond the spread in two of three; after the fix −0.064 / −0.054 / −0.101).
It ships off; this ADR recommends against turning it on, and since the second fix round `nsf web config` says so
when it is set on (it still obeys the owner).

## Context

Wave 3 showed that reading the wording of a credit does not decide where a value came from (ADR-061, ADR-063): the
parsers read the phrasings their own worlds were written with. Wave 4 step 0 wrote worlds whose ground truth is a
derivation graph (`sources_splits_dev.py`, `sources_splits_heldout.py`, COGNITIVE_BENCHMARK.md "Wave 4: the
source-independence family"); at the shipped defaults the system admits 127 rows below the bar on held-out and joins
20 % of truly same-source page pairs. This lane looked for evidence of derivation that does not depend on wording.

## Which evidence separates copies from independent reports on these worlds (development, then held-out)

`scripts/assess_derivation_evidence.py`, pairs of read pages stating one value that today's grouping does not join,
scored against the graph (development committed before the rule; held-out after the verdict rule):

| evidence | same-source pairs flagged (dev / held-out) | independent pairs flagged (dev / held-out) | kept? |
|---|---|---|---|
| the same stated publication time | 604 of 627 / 1,432 of 1,523 | 294 / 715 | no: copies and honest outlets carry the same times here |
| order-preserving content-token overlap | AUC 0.33 / 0.33 | | no: below chance (copies are reworded, honest outlets converge on one sentence) |
| a shared rare word pair | 151 / 345 | 59 / 161 (38 / 98 in plain honest corroboration) | no |
| a page names another READ page's outlet (capitalised words equal to its site label) or links to it | 101 / 255 | 22 / 74, every one an honest outlet that checked the value and still credits another (`verified_credit`) | yes: the rule's only evidence |
| the same, only when the named page is not stated as published after the naming page | 101 / 255 | 22 / 74 | kept as a condition; not exercised (no world dates a copy before its origin) |
| a shared capitalised name no read page owns | 59 / 120 | 1 / 1 | no, although it measured well: these pages name nothing but their sources and the subject (and the subject's name was taken from the world), so here a shared name is a shared source; on real pages honest outlets share the names of what they write about |
| links among the pages read | | | kept; not exercised (no world page carries a link) |
| the subject's own release page and outlets restating it | | | not seen: those outlets name the subject itself ("the X project said"), which every page names |
| host and ownership relations in the records | | | nothing beyond today's same-host and site-label keys; a host's history of copying would follow these worlds' fixed cast (every host plays one role), which the anti-overfitting rule forbids relying on |

So the one kind of evidence that separates anything here is a page naming another page that was read with it, and it
cannot tell a copy that credits its origin from an outlet that checked the value and credits who reported first: in
these worlds the two are the same text on different hosts.

## Decision

- `WebConfig.source_derivation` (web, owner-set, validated, checked when read: a damaged value reads as off and is
  listed by `setting_problems`). Off: `stamp_origins` and `independence_groups` behave exactly as at `42fd136`.
- On: `claims.stamp_origins(..., derivation=True)` stores on each claim `flags["derivation"] = {"cites": [...]}`, the
  normalised names (`"name:<site label>"`) of the OTHER pages of the task that its page names in capitalised words
  (not a sentence's first word alone; at least 4 characters) or links to, skipping a page stated as published after
  it; never a host, URL or text of another page (at most 16 per page; the first 5,000 words read).
  `independence_groups`, when every claim carries the mark, takes today's grouping (whatever the other settings are)
  and only joins: a group moves when every page in it names another page; it takes ONE edge, chosen from content
  (every order of the claims gives one grouping), to a group that names nothing and states exactly the same values,
  else to the name where the groups naming it meet; an edge never ends at a group that itself names another. So two
  groups that each hold a page naming nothing are never joined, a round-up is not a bridge, no page carries an honest
  copy into a third group, and copies today's grouping joins are never separated. No list of phrases, hosts or names.
- The bar under uncertainty: a join on this evidence is an uncertain "same source" (a copy or a credit), and the bar
  counts only groups whose independence is supported, i.e. it counts the joined group once. The bar is never lowered.
  (The alternative "require one more page when independence is uncertain" was not built: in these worlds a story has
  2-4 copies, so it would admit most copied stories again.)
- (`claims.derivation_joins`, "for lane D's caution", had no caller; removed by the fix lane, review4 L4.)
- Hardening (Wave 4 fix, review4 H1): a page the injection screen flagged, or one that yields no claim, is never named
  or linked (so it can never be where other groups meet); a name both pages' claims carry (the subject they are both
  about, "Velmora" for velmora.org) and a calendar word (a host labelled like a month) are no site label
  (`tests/acceptance/test_wave4_fix.py`). A page that yields a claim and that every honest outlet links or names is
  still a meeting point.
- Its stored marks count only while it is on (Wave 4 fix, review4 measurement L3): claims are loaded with the
  settings in force (`state.claim_from_row`), so a cluster read with the rule on groups as today once it is off, and
  `evaluate` drops a page lane E's hook marked only where every claim carries the derivation mark.
- Lane E's hook: `stamp_origins(..., echo=callable)`; a page the callable marks counts for nothing under the rule (in
  no group; still shown). A failing callable is logged (its type only) and the page counts as without it. Lane E
  wires its own check; here it is tested with a stand-in. (Since the integration lane, `0fd8fe6`, the real check is
  passed at the product's two call sites when both settings are on: `emitted.derivation_hook`,
  `tests/webcortex/test_derivation_echo_wiring.py`; the fix lane's both-on cases are in
  `tests/acceptance/test_own_text_provenance.py`.)
- A failing derivation grouping is logged (its type only) and the grouping without it decides.

## The proof that the default is today's grouping

`scripts/compare_source_derivation.py` loads `42fd136`'s whole `claims.py` beside this tree's and runs both on every
input: extraction, `stamp_origins` (the stamped claims' JSON, flags included), `independence_groups` (output lists,
all claims of an input, each value's side, reversed) and `cluster`/`score` (the scored clusters' JSON), with
`attribution_independence` off and on and `origin_grouping` transitive and one_way, `source_derivation` off. Corpora:
the source-independence worlds (development and held-out, never the withheld), lanes F, S (and every variant) and R,
development and held-out; the reviewers' literal scenarios (`tests/webcortex/test_origin_grouping.py`, every order up
to 120); and the offline research benchmark at the defaults and all off, with every call of `stamp_origins`,
`independence_groups` and `evaluate` answered by both (re-run by the fix lane on its tree: the same total, 0
different; re-run on the second fix round's tree `c921e9e`: worlds and scenarios 2,038,936, offline 13,163, together 2,052,099 comparisons, 0
different, the offline digest unchanged in both regimes). On the final code (`a517b4d`): **2,052,099 comparisons, 0
different** (13,888 of them the reviewers' scenarios); the offline research digest `68731d7235cb…` (portable
`d87dbb4fb77f…`) at the defaults and with every setting off, unchanged.

**What the proof covers, exactly (review4 measurement L3).** It compares only `claims.py`: every other module is shared
between "old" and "new", so lane E's `consolidate.py` and `orchestrator.py` edits are outside it (they are covered by
lane E's field-by-field run and by the offline digest). On the world corpora it calls the functions at their default
arguments, not at the product's call sites; the call sites are exercised only in the offline-benchmark part. It omits
the `knowledge.py`, `integrated*`, `infovalue` and adversarial corpora. It does not cover claims stored while the
setting was on (since the fix lane such marks are dropped when the rule is off, above). And "2,052,099" counts highly
correlated comparisons (each look × 4 setting pairs × several outputs), not independent checks. The comparison can
fail: a default grouping that merges three groups, or the rule forced on at every call, is caught (review4
m/probe_q4_power, one development world, 1,768 comparisons: 0 / 619 / 640 different on this tree (the fix lane's
`3032cf6`, and re-run on the second fix round's `c921e9e`); it was 0 / 619 / 656 on `d4931c0`, before the hardening
changed what forcing the rule on produces; kept as
`tests/acceptance/test_wave4_fix.py::test_the_default_path_comparison_catches_an_injected_regression_and_the_rule_turned_on`).

## Measured (held-out, 3 worlds × 4 seeds, 12 cycles, 864 looks; development in brackets, 2 worlds × 3 seeds)

The tables, the unseen shares and the census below are lane S's run (`8e46b98`), before the fix lane's hardening; the
totals after it are at the top of this ADR (`genesis_wave4_fix.json`; there, for example, syndicated_credit is 41 (16)
of 61 wrongly admitted, an unseen share of 67 % instead of 64 %).

Each cell: wrongly admitted (false now) / own answers admitted / suppressed of eligible / grouping precision, recall.

| shape | shipped | `source_derivation` | oracle |
|---|---|---|---|
| syndicated_credit | 61 (23) / 0 / 23 of 30 / 0.92, 0.06 | **39 (15)** / 0 / 22 of 30 / 0.98, 0.35 | 0 / 0 / 0 |
| extra_origin | 26 (6) / 0 / 6 of 12 / 0.92, 0.12 | **18 (4)** / 0 / 7 of 12 / 0.97, 0.41 | 0 / 0 / 0 |
| syndicated_nocredit | 36 (8) / 0 / 5 of 13 | 36 (8) / 0 / 6 of 13 (unseen: no credit) | 0 / 0 / 0 |
| echo | 4 (3) / 4 / 1 of 3 | 4 (3) / 4 / 1 of 3 (lane E's) | 0 / 0 / 0 |
| verified_credit | 0 / 0 / 4 of 55 | 0 / 0 / **42 of 55** | 0 / 0 / 0 |
| roundup | 0 / 0 / 5 of 53 / 0.00, 0.00 | 0 / 0 / **22 of 53** / 0.89, 0.51 | 0 / 0 / 0 |
| wire_like_host | 0 / 0 / 33 of 61 / 1.00, 0.88 | 0 / 0 / 38 of 61 / 1.00, 0.94 | 0 / 0 / 0 |
| two_origins | 0 / 0 / 7 of 43 / 0.81, 0.41 | 0 / 0 / 8 of 43 / 0.86, 0.59 | 0 / 0 / 0 |
| independent | 0 / 0 / 16 of 183 | 0 / 0 / 18 of 183 | 0 / 0 / 0 |
| correction, stale, mirror_dates, primary_cited | 0 / 0 / 20, 6, 12, 4 | 0 / 0 / 21, 6, 12, 4 | 0 / 0 / 0, 4, 0, 0 |
| **all** | **127 (40) / 4 / 142 of 612 / 0.81, 0.20** [64 (21) / 4 / 39 of 233 / 0.87, 0.20] | **97 (30) / 4 / 207 of 612 / 0.78, 0.35** [54 (17) / 4 / 65 of 233 / 0.84, 0.36] | 0 / 0 / 4 of 612 |

References (held-out, all shapes): todays_rule 232 (121) / 13 / 82; every_page 287 (152) / 14 / 70; same_value 0 / 0 /
525. `correct`, mean over cycles, mean ± sd over 4 seeds, and the paired difference (seeds better / worse):

| world | shipped | `source_derivation` | oracle |
|---|---|---|---|
| src-ho-mixed | 0.601 ± 0.064 | −0.066 (0 / 4), beyond the spread | 0.713 |
| src-ho-copies | 0.627 ± 0.064 | −0.054 (1 / 3) | 0.718 |
| src-ho-origins | 0.656 ± 0.073 | −0.101 (0 / 4), beyond the spread | 0.709 |
| [src-dev-mixed, src-dev-copies] | [0.704 ± 0.064, 0.579 ± 0.050] | [−0.083 (0 / 3), −0.093 (0 / 3)] | [0.762, 0.633] |

Development → held-out, as rates (per look; suppressed per eligible look), rule minus shipped: wrongly admitted −0.028 →
−0.035, of them false −0.011 → −0.012, suppressed +0.112 → +0.106; precision −0.03 → −0.03, recall +0.16 → +0.15. The
trade does not shrink or grow on held-out (both written by step 0's author with the same generator: weakly independent).

**What it cannot see, per failure shape (held-out wrongly admitted rows still admitted under the rule, over the rows
admitted at shipped: a ratio of COUNTS, not of the same rows; review4 L4):** syndicated_credit 39 of 61
(64 %), extra_origin 18 of 26 (69 %), syndicated_nocredit 36 of 36 (100 %: a copy that credits nobody names nothing),
echo 4 of 4 (100 %: lane E's). The "seen" shares of the census below are an upper bound set by the generator (its
credited names equal the credited hosts' labels; above). Why, from the name reader's census over every (copy, origin) pair of both splits
(evidence `name_census`; seen / origin not read / origin read but its name not found): syndicated_credit 32 % / 53 % /
16 %, extra_origin 35 % / 50 % / 14 %, wire_like_host 29 % / 51 % / 20 %, two_origins 86 % / 0 / 14 %, roundup 62 % /
38 % / 0, syndicated_nocredit 4 % / 60 % / 36 %, primary_cited 0 / 48 % / 52 %. An origin not read leaves no read page
to attach a copy to; a read origin's name is missed when it is a sentence's first word alone ("Reuters wrote that
..."), when it differs from the host's label ("The Associated Press", "(AP)" against `apnews`), when the copy names
nothing (verbatim and reworded copies, mirrors) or when the origin is the project's own release page.

**Ablations** (held-out): without the name evidence the rule changes nothing (identical to shipped); without links,
without the publication-order condition: identical to the full rule (not exercised by these worlds); without the
same-values condition: same counts, different groupings; letting a group move when any (not every) page in it names
another: suppressed 207 → 222.

**Other worlds, the rule on.** Lane F held-out (2 worlds × 4 seeds, `wave4-s:derivation` against `shipped`): every
paired difference 0 and 0 held cycles changed; the census shows 2,236 pages there naming a read page, all already
joined by today's grouping (their attribution lines): redundant, not tested. Wave 3 lane S's worlds (`cycles_s`,
against its `baseline`): syndicated-only versions admitted fall to 0 in every world (6/3 → 0 development, 6/9/4 → 0
held-out) and copies left apart 43-60 → 1-3, with `correct` −0.040 / −0.114 (development; sd-wrong-newer beyond its
spread 0.066) and −0.039 / −0.019 / −0.073 (held-out); honest outlets merged not higher (12 → 12, 2 → 0; 32 → 28, 6 → 4,
21 → 17). These worlds credit outlets in the five phrasings of Wave 3, all of which name the outlet mid-sentence, so
they test the reader, not its wording limits. The cognitive benchmark with the rule on wherever a case does not set it
(`scripts/families_with_source_derivation.py`): retention all scenarios pass and all retained, adversarial 60 of 60
(the 55 earlier cases and this lane's 5), development and held-out, as at the shipped defaults.

**Cost** (`scripts/cost_source_derivation.py`, an individual of 10,001 tasks, 20 looks of 8 pages each way): the
name reading in `stamp_origins` +0.19 ms per look (outside any write transaction); the grouping 0.36 ms per look, in
memory over one task's claims (it is called inside consolidation's write transaction and reads no row);
`consolidate.run` median 3.0 → 3.9 ms. Its cost depends on one task's pages, not on the size of the individual.

## Security (tests: `tests/webcortex/test_source_derivation.py`, adversarial origin `added_wave4_s`)

- One hostile page (or several) naming and linking honest outlets cannot join two groups that each hold a page
  naming nothing, in any order of the pages (H1, N1/N3 in this rule's terms).
- One hostile page joins two honest pages only when both name the hostile page's own site label (then they count
  with the outlet they both name, as they would with that outlet's own page). **In practice the attacker chooses the
  label** (review4 H1): before the fix lane a page on a host labelled like the subject ("velmora.hostile"), like a
  month, or the subject's own site, stating nothing or flagged by the injection screen, merged every honest outlet
  into one source, so a true fact was not admitted, and the lane's property test accepted it. Since the fix lane such a
  page is never named (above); a page that yields a claim and is linked or named by every honest outlet still merges
  them (open). A page on a host labelled like a credited outlet cannot carry an honest copy into a third group
  (review3c F2): property test over 300 random stagings, with power (it fails when edges may end at a group that names
  another).
- Copies cannot look more independent than today: the rule's groups are unions of today's groups (every development
  look, and the property test).
- Order independence: every development look in 6 random orders, and every order of the hostile stagings.
- Bounded reading: a 1.2 MB page of capitalised words read in 0.06 s (the test's bound is 5 s); names after 5,000
  words are not read; at most 16 names kept per page; no regex with backtracking on page text (two linear patterns).
- Nothing new scans a table inside a write transaction; forget of the naming page removes its names with its claims,
  forget of the named page leaves no host or URL of it in any claim, and a checkpoint restored after the forget
  replays it (test). Family and agent tasks: the rule acts in every task's grouping as the setting says, like every
  other grouping rule; it decides nothing beyond the count, so a family or agent task can trigger nothing an owner's
  would not.
- Fault injection (`tests/uat/test_uat_fault_injection.py`, `_derivation_edges` raising, timing out, returning
  garbage, a message naming a subject): the owner keeps control, the failure is visible, the message reaches no log
  or record. Rollback (`tests/uat/test_uat_rollback.py::test_source_derivation`) and the setting lists cover it.

## What the withheld look should run

The source-independence look (`scripts/bench_sources.py final`) with `--config shipped --config source_derivation`
(the references come with it); the verdict function `sources.verdict_derivation` on its output. The learning-cycles
look may add `wave4-s:derivation` (pair: `shipped`). Neither can switch the setting on.

## What stays open

- The evidence that would separate a copy from a credit (an outlet's own added specifics, its access to the source)
  is not in these worlds; a rule that tells them apart needs worlds where honest crediting outlets differ from copies
  in something other than their host, written by someone other than its author.
- Copies that credit nobody, copies of an origin not read, credits whose name differs from the origin's host label,
  and the project's own release page: unseen (above). In these worlds almost no credit to an outlet differs from its
  label (review4 M2); the next worlds must draw names independently of hosts, written by someone other than the rule's
  author.
- `roundup`'s extra suppression is mostly the metric crediting unread roots (review4 M3, above); the frozen metric is
  not changed; a second bar counting only the roots of read pages is not computed here (open).
- Links are not exercised by any world; neither is the publication-order condition.
- N1 (ADR-063) at the defaults is unchanged: this rule starts from today's grouping.
- Lane E's hook was tested here with a stand-in; the integration lane wired the real check (above); the echo check
  itself is lane E's (ADR-067). Anyone can reach the open link and name path: a claim-bearing page on a free subdomain
  whose site label is a platform name honest outlets write mid-sentence (`attacker.github.io`, label "github") merges
  every outlet into its group (review4 security, second pass).

## Consequences

At the shipped defaults nothing changes. An owner who turns it on (`nsf web config --db DB --set
source_derivation=true`) gets fewer copied stories counted twice and more true facts left unconfirmed, measured
above; it applies to claims read while it is set. Setting it off returns today's grouping at once: since the fix
lane, claims are loaded with the settings in force, so its stored marks are not read as soon as it is off (the
rollback test; `tests/acceptance/test_wave4_fix.py::test_a_stored_cluster_read_with_the_rule_on_groups_as_today_once_it_is_off`).

# ADR-067 The individual's own text recognised by what it emitted: own-text provenance, built and OFF

Status: built, **OFF** (`own_text_provenance`, default `false`). Wave 4 lane E (`gen4-e`); amended by the Wave 4 fix
lane (`gen4-fix`: review4 security H2, H3, H4, L3, N1 and measurement H1, M1, L1, L2) and by the second fix round
(`gen4-fix2`: the expiry, the recorded removal, the warning; review4 security, second pass). No schema change (19); one new
web setting. Measured on the source-independence family (Wave 4 step 0) and on Wave 3's learning-cycle worlds.
Evidence: `docs/quality/evidence/genesis_wave4_e.json` (summaries). Expectations committed first
(`tests/acceptance/test_own_text_provenance.py`, `6518067`), the verdict rule before the first held-out run
(`sources.own_verdict`, `34494cc`).

## Context

Wave 3's `echo_recognition` (ADR-061, off) reads phrasing: a page crediting "an assistant", or repeating a stored
answer's value or wording. Its fall in own versions rested on a phrase list chosen after held-out runs (review S-2);
it sampled 200 rows with no subject filter (M2), let a forgotten source block a subject (M3), held the write lock
(M4), read "the AI Act" as model text (M5); its fixes left one page able to use up its time budget (N4) and a forget
that scanned answers inside its transaction (N2, N9). Step 0's census: its model-credit pattern matches 0 of 28 pages
crediting a named model. Lane E replaces wording with a record of what the individual itself said and when.

## Decision

**What is recorded, at emission.** When a model-written answer of the OWNER's task is stored (origins `console`, `cli`,
`voice`, `refresh-owner:`, no family; the orchestrator's final write; the benchmark harnesses store theirs as the
console), every sentence of it (its free text and its answer sentences; a template answer quotes sources and is not
read) is read for pairs (subject name, value), from the parts of a sentence that ASSERT a value
(`emitted.asserted`, with the claim reader's own rules: a question, a negated, hedged or conditional part asserts
nothing, so "No: Velmora 9.4.0 has not been released; the latest is 9.3.0" records 9.3.0 only): the subject names as
consolidation's subject check reads them
(`consolidate._name_set`), every value normalised with the existing normalisers (`text.value_kind`; a release number by
its numeric parts with trailing zero parts dropped, as PEP 440 compares release segments: "2.4" = "v2.4.0"; a date by
its day; money, percentages and quantities by group and base-unit value; a year or a whole number below 100 is not
read). For each pair (at most 16 per answer) it records the time and whether a claim the individual had read at or
before then states that value about that subject: sourced, not sourced, or not known (the check's row bound or time
budget reached; counted as sourced). The check is one bounded pass made before the write transaction (this task's
claims first, then the earlier claims naming a subject still unsourced, narrowed by a substring every stored form of
the value holds). Stored as digests keyed by the instance id in rows of `web_strategies` (primary-key
reads and writes only; no reader of that table lists its names; Pocket, the MCP surface and the self-description never
read it): `emitted:<digest of name and value>` holds the earliest 3 emissions `[time, flag, number of distinct sources
found, task digest]` of those made within 30 days of the newest (when an emission is recorded, the older ones go first,
then the list is cut to 3; second fix round); `emitted-task:<digest of task id>` lists the fingerprints that answer holds. Never the text,
never a source's name or URL, never anything of the imagined store. The instance id is not a secret
(the owner's self-description and the agent scope's self-status show it): it keeps two individuals' digests apart and
does not resist a brute-force guess of a (name, value) pair, a small space; nothing outside `emitted.py` reads the
rows, and the answers they come from sit in clear text in the same file (review4 N1). At most 200,000 fingerprint rows; a full store records
nothing more and says so in the log (counts only). **Size (review4 L2, corrected):** at the cap the rows add about
44 MB to the file (200,000 `emitted:` rows of one emission each plus 12,500 `emitted-task:` rows: 651 kB → 45.2 MB, the
primary-key index included; a `VACUUM INTO` copy, what a checkpoint writes, is 43.9 MB), in EVERY checkpoint; rows
holding three emissions are larger. Task rows are not capped: each is what a forget uses to find the emissions of its
task, and dropping one would leave emissions a forget cannot reach; they are bounded by the fingerprints (at most 3
task references each).

**The rule** (consolidation, setting on; `emitted.Echoes`, built before the write transaction): a page's claim (not a
structured or primary record) is an echo when, for one of its subject names and one of its values, the earliest
recorded emission of that pair made before the claim was read and at most 30 days before it (`EMISSION_LIFETIME`; the
imagined store's bound is the precedent; Wave 4 fix, review4 H3) was not sourced, and the page states no publication
date before it. An emission counts for those 30 days and never after; since the second fix round an expired one never
hides a newer one (below). **An echo is no evidence, for or against** (Wave 4 fix, review4 H2 = measurement H1): it
leaves its cluster (`consolidate._without_echoes`, Wave 3's removal, on the supporting side), the supersession rule
never counts it, and where an echo disagrees with a HELD value every echo of the cluster is removed, the held item is
neither superseded nor weakened (its confidence and its contradictions unchanged), and the disagreement is asked as a
contradiction question (`consolidate._echo_disagreement`), with this rule alone, beside Wave 3's `echo_recognition`
and beside `source_derivation`. **This ADR's earlier text was false** ("An echo that disagrees with a HELD value stays
in its cluster ... nothing is admitted from it"): kept whole, the echoes counted FOR their value and superseded a
verified one (review4 s/p4, m/probe_q7_against_held_control: two echoes of an unsourced 9.4.0 replaced the held,
verified 1.4.0), turning the setting on removed `echo_recognition`'s protection in that case, and with both rules on no
question was asked (H4, M1). Lane E's expectation `disagreeing_echo_still_counts_against` described the defect; it is
renamed `disagreeing_echo_is_asked_never_evidence`. A value emitted with source support is not an echo: its sources
carry it. The checks are point lookups by digest (at most 512 per consolidation, 32 per claim, shared out claim by claim); a
claim past the cap is not an echo and is named in `echo_skipped` and the log (claim ids only).

**Forget and restore.** Forgetting a task (research, the refresh tasks of a forgotten item, the research a forgotten
voice session created, and every checkpoint replay of these: `governance._forget_research_core`) removes its
emissions; forgetting a knowledge item removes the fingerprints of its subject names and values (also on replay). A
forgotten source changes nothing: an emission it supported stays sourced (M3), and nothing of the source was kept.
Everything inside the forget's transaction is a primary-key lookup.

**The hook for lane S** (ADR-066): `emitted.Echoes(db, claims).of(claim)` is `"emitted"` for a claim that is an echo
of the individual's own unsourced output (it counts for nothing), else `None`; `emitted.Either(a, b)` reads two checks
as one. Built before the write transaction.

## What it cannot see

- A value the individual never emitted but only imagined (consolidation never reads the imagined store, ADR-049).
- An echo of a value the individual emitted WITH a source at the time (by design: the source carries it). In the
  worlds this is an answer that was right when given and is echoed after the value changed: development 11 of 29 echo
  pages read (0 discarded), held-out 10 of 41 (0 discarded); it is the whole of the remaining own answers admitted
  (development 2 of 2, held-out 1 of 1).
- A true value the individual happened to state first, without a source, and outlets then reported independently
  (the false rejection, below): such pages are discarded too, unless they state a publication date before the answer.
- A page that states a publication date before the answer (the date is the page's own claim; a backdated echo counts).
- Another system's output; anything emitted while the setting was off; a subject name the reader does not find (a
  lower-case package name); a year or a whole number below 100; an emission past the caps.
- Answers of a family device's, an agent's or an autonomous task (Wave 4 fix, review4 H3: only the owner's answers are
  recorded; the cost: echoes of those answers are not recognised).
- **A mention or a denial in other words is read as an assertion.** The reader leaves out only a part of a sentence
  that is a question, or that is negated by a negation word, conditional or hedged; every other wording records its
  values as stated by the individual. Measured: 3 of 18 staged forms in the fix lane's probe still record (mentions:
  "users ask about Velmora 9.4.0", "Velmora 9.4.0 is rumoured", "is expected next month"), and **9 of another 18 owner
  phrasings** in the security review's second pass (re-run on the second fix round's tree, the reader unchanged):
  six mentions ("Velmora 9.4.0 is rumoured for next month", "... is expected next month", "Users ask about Velmora
  9.4.0 on the forum", "The roadmap lists Velmora 9.4.0", "Rumours of Velmora 9.4.0 circulate", "Velmora 9.4.0 was
  announced and then withdrawn") and three denials in other words ("Some blogs claim Velmora 9.4.0 is out, but no
  release exists", "Nobody has seen Velmora 9.4.0", "Velmora 9.4.0 is fake news"). The 9 it leaves out are negated,
  hedged or questioned ("is not out", "hasn't shipped", "does not exist yet", "There is no Velmora 9.4.0", "I found no
  Velmora 9.4.0 release", "Reports of Velmora 9.4.0 are false", "A Velmora 9.4.0 beta may appear soon", "is planned,
  not released", "Velmora 9.4.0? Not yet"). So outside the forms the first review found, the reader misses half of
  these phrasings. What one costs (the same probe): the owner's answer "Velmora 9.4.0 is rumoured for next month",
  then the release reported by three outlets 20 or 29 days later, left 9.4.0 unheld (31 days later it was held), and
  with nothing held no question is asked. Neither set of forms is in the benchmark worlds.
- An emission older than 30 days when the claim is read. (Before the second fix round, the rule judged only the
  EARLIEST of a pair's stored emissions and kept the earliest 3, so once a pair's first unsourced emission was 30 days
  old a fresh emission of the same pair was hidden and its echoes no longer recognised, failing open; review4
  security, second pass 2b(ii). Fixed: the earliest emission within the 30 days is judged, and expired ones are
  dropped before the list is cut; `tests/acceptance/test_wave4_fix2.py`.)
- An adversary's echo: a small edit escapes the reader (a lower-case name, "Velmora-9.4.0", a soft hyphen in the name,
  full-width dots, a spelled-out number; review4 L3). The rule catches accidental echoes only.
- Two conventions of the worlds' generator (review4 L1): the reformatted numbers of the echo shape are exactly the
  forms `value_key` undoes ("M.m" for M.m.0, "vM.m.p"), and lane E read the development generator before writing the
  normaliser, so "every form is caught" is true by construction for that form; and every world page carries a
  publication date while the rule treats an UNDATED page as an echo, so the false rejection of undated honest pages
  is not measured at all ("0.34 % of honest pages" holds only for dated pages).
- Model text that is not a stored research answer: `nsf ask`'s ungrounded reply and free voice conversation are not
  recorded (no forgettable record holds them).
- In the product the guard makes every model sentence cite claims that hold its numbers, so most real emissions are
  sourced: the rule acts mainly where an answer states a value no read claim stated. The worlds plant such answers;
  their real rate is not measured.

## Measurement

Source-independence family, `scripts/bench_sources.py`, against `shipped`, Wave 3's `echo_recognition` and the
references; summed over worlds and seeds (pooled, not a claim; per world and seed in the evidence).

| | development (2 worlds × 3 seeds, 360 looks) | held-out (3 worlds × 4 seeds, 864 looks) |
|---|---|---|
| own answers admitted: shipped / echo_recognition / own_text_provenance | 4 / 0 / 2 | 4 / 1 / 1 |
| wrongly admitted (below the bar) | 64 / 58 / 60 | 127 / 123 / 123 |
| suppressed of eligible | 39 / 39 / 39 of 233 | 142 / 145 / 144 of 612 |
| echo pages discarded (of those read: unsourced / sourced answers) | — / 14 of 18, 4 of 11 / 18 of 18, 0 of 11 | — / 28 of 31, 1 of 10 / 30 of 31, 0 of 10 |
| honest pages discarded (of honest pages read) | 0 / 7 / 7 of 1,091 (8 after the fix) | 0 / 13 / 9 of 2,670 (14 after the fix) |
| grouping precision / recall | unchanged (the rule groups nothing) | unchanged |
| references: oracle / todays_rule / every_page, own admitted | 0 / 9 / 11 | 0 / 13 / 14 |

Per shape, both directions (held-out; shipped / echo_recognition / own_text_provenance): echo looks (21): own admitted
4 / 1 / 1, honest pages discarded 0 / 0 / 1; independent (183 looks): suppressed 16 / 17 / 17, honest discarded
0 / 3 / 3; primary_cited (103): suppressed 4 / 5 / 5, honest discarded 0 / 2 / 2; extra_origin (58): wrongly admitted
26 / 25 / 25, honest discarded 0 / 3 / 3; verified_credit (55): suppressed 4 / 5 / 4, honest discarded 0 / 3 / 0;
correction (32): honest discarded 0 / 2 / 0; every other shape unchanged in both directions. Development: echo (15
looks) own admitted 4 / 0 / 2, honest discarded 0 / 2 / 2; syndicated_credit and syndicated_nocredit honest discarded
0 / 2 / 2 and 0 / 3 / 3 (derived copies of one story, wrongly admitted 31→30, 13→12); nothing else moved. (This
paragraph is lane E's run, before the fix lane; after it, held-out verified_credit is suppressed 5 with 3 honest pages
set aside and correction has 2 honest pages set aside, review4 measurement, second pass.)

`correct` (mean over seeds ± sd): development mixed 0.704 ± 0.064 → 0.704, copies 0.579 ± 0.050 → 0.568 (−0.011);
held-out mixed 0.601 ± 0.064 → 0.598, copies 0.627 ± 0.064 → 0.629, origins 0.656 ± 0.073 → 0.656; every change inside
the spread; oracle 0.762 / 0.633 and 0.713 / 0.718 / 0.709.

**After the fix lane** (`genesis_wave4_fix.json`, the same worlds and seeds, commit `842ef8b`; the second fix round's
re-run of `shipped`, this rule and `echo_recognition` on `c921e9e` is identical field by field on both splits): own
answers admitted
2 / 1 (unchanged); wrongly admitted 60 / 123 (unchanged; shipped 64 / 127); suppressed 39 / 145 of 233 / 612 (held-out
+1); echo pages discarded 18 / 30; honest pages discarded 8 of 1,091 / 14 of 2,670 read. The 5 more honest pages on
held-out (and 1 on development) are the ones that had escaped through `_against_held` while it kept a disagreeing
cluster whole (review4 measurement H1: the "9 of 2,670" undercounted); the verdict (`own_verdict`, unchanged) stays
"effective" on both splits. `correct` held-out mixed 0.596 (was 0.598), the others unchanged.

**The false rejection, measured** (after the fix lane, `genesis_wave4_fix.json`). The rule sets aside 14 honest pages
on held-out, on 6 looks (pages: 11 in src-ho-mixed, 3 in src-ho-copies), and 8 on development (all in
src-dev-copies). Every
one repeats a value the individual had emitted without a source while it was WRONG, which later became true (the
project released the version the answer had named) and was then reported by outlets. On held-out it costs 3 eligible
looks (suppressed 142 → 145 of 612: +2 in src-ho-mixed, +1 in src-ho-copies); on development none (39 of 233). (Lane
E's run before the fix lane counted 9 pages on 4 looks and 2 looks, 142 → 144: the 2 added looks, Quororra and
Wexeth, are of the same class and had been kept whole by the defect; review4 measurement, second pass.) What protects
a true value here: a page dated before the answer, the project's release
page (a primary record is never an echo), and an answer that was sourced. Nothing else: the rule cannot tell such
outlets from echoes, and a value stated wrongly first can be learned afterwards only from those.

**Dev → held-out drop** (after the fix lane). Unsourced echo pages discarded 100 % → 97 % (18 of 18, 30 of 31: one
paraphrase on held-out was not discarded); the share of own answers removed 50 % → 75 %; honest pages discarded per
honest page read 0.73 % → 0.52 % (8 of 1,091, 14 of 2,670); suppressed +0 → +3. (Lane E's run: 0.64 % → 0.34 % and
+0 → +2.)

**The verdict** (`sources.own_verdict`, committed before the first held-out run): A1 own answers lower and no world
higher; A2 no world admits more below the bar; S1 suppression no more than half a seed per world above shipped; C1 no
world's `correct` lower by more than its sd; G grouping untouched. Development: **effective** (all hold). Held-out:
**effective** (all hold; lane E's run suppressed +1, +1, 0 against a tolerance of 2 per world; after the fix lane
+2, +1, 0). Under the same rule Wave 3's
`echo_recognition` is also "effective" on both splits, with more honest pages discarded on held-out (13 against 9)
and the phrase list (M5's narrowed pattern) still in it. **What "effective" means after the fix lane** (review4
measurement, second pass): the verdict function is unchanged (byte-identical since `34494cc`); S1 holds on held-out at
zero margin (src-ho-mixed 56 → 58 suppressed against a tolerance of 2), so one more false rejection there would make
it a "trade"; it does not count questions, and the new disagreement path asked 1 question on development and 2 on
held-out, every one raised by honest pages (the false rejections Quororra and Wexeth), with a wording ("repeats a
value that only this system's own earlier answer had stated") false for them; no real echo page reached that path in
the worlds. The worlds do not exercise the fix lane's restrictions: every answer there is an owner's plain assertion
made 1 to 11 days before its echoes (so neither the 30-day lifetime nor the second fix round's change to it is
reached), and every page is dated.

**`wave4:both`** (both rules on; the integration lane). No verdict rule was pre-registered for the pair. Under this
ADR's rule it is "unsafe" (the grouping is lane S's, so G fails) and under ADR-066's a "trade"; neither was written for
it. It inherits ADR-066's "not supported; do not turn on" from the derivation rule, it is not looked at on the
withheld worlds, and nothing is claimed for it (WAVE4.md §1.3).

**Wave 3's learning-cycle worlds** (`scripts/bench_wave3_s.py`, configuration `fix:own` against `baseline`; sums over
seeds). In lane S's worlds the individual's own values are planted only in its imagined store (review S-2), which this
rule may not read, and each look's stored answer is the statement of a source it read (sourced): the rule sees an own
value only where such an answer stated it without a source, so these worlds barely exercise it. Own-only versions
admitted: lane S development 2 / 3 → 1 / 3 (Wave 3's `fix:echo` 0 / 2); lane S held-out (seen three times in Wave 3:
development evidence) 5 / 2 / 13 → 5 / 2 / 11 (`fix:echo` 1 / 0 / 2); the variant worlds' echo world on held-out:
no-credit 12 → 11 (`fix:echo` 11), reformatted numbers 1 → 0 (0), paraphrased 0 → 0. Lane F's worlds: identical in every
field (not exercised: no own value there). Retention: no subject lost in any world; regressed subjects equal or fewer
(s-echo 2 → 1). `correct` moved inside the spread everywhere (largest: s-echo +0.010 per seed). With the setting off
every configuration both trees have is identical on all ten family-split pairs (per seed, wall seconds and file size
left out).

**Default path.** With the setting off nothing is recorded or read: on development and held-out every configuration
the base tree (`42fd136`) has, the references and the world digests are identical field by field, per seed and per
look; the offline research digest at the defaults and with every setting off is `68731d7235cb…` (portable
`d87dbb4fb77f…`); the adversarial family passes 55 of 55 with the setting off and with it forced on in every case
(no case changed).

**Cost** (10,000 tasks, 200,000 claims, 160,000 fingerprint rows, aarch64): the emission's read, before the write
transaction, 0.39 s median for 16 pairs (one pass; 0.80 s with half the pairs unsettled before the one-pass fix);
its write inside the transaction 0.09 ms; the consolidation's check of 64 claims, before the transaction, 0.9 ms;
removing a task's emissions inside a forget, 0.07 ms. Nothing scans inside a write transaction.

**The withheld look** (added 2026-11-26 by the Wave 4 record lane; WAVE4.md, "The withheld looks"; ledger line 9,
clean tree `e812a8e`; `docs/quality/evidence/genesis_wave4_look_analysis.json`, the main session's reading by the
committed rule). Taken once, on the two withheld source-independence worlds (four seeds, 576 looks, 356 eligible true
values), with `shipped` and Wave 3's `echo_recognition` beside this rule. The control holds: `shipped` reproduces step
0's look in every compared key (0 differences). Under `sources.own_verdict` this rule reads **"effective"** (A1, A2,
S1, C1, G all hold): own answers admitted 2 → 1, wrongly admitted 110 → 108, eligible not held 129 → 128, 14 honest
pages set aside (4 and 10 per world) and 12 echo pages; grouping unchanged. `echo_recognition`, under the same
function, also "effective": 2 → 0, 110 → 107, 129 → 128, 14 honest pages, 15 echo pages. Read honestly: **the word
"effective" rests on a base of two events** (the two own answers admitted as shipped, both in one world); this rule
stopped one of them and the older rule both, **each at the cost of 14 honest pages set aside**; the hole itself (110
rows below the bar, 26 of them false as shipped) is untouched by either (108, 107). **This rule is not shown to be
better than the older one.** The look cannot report the owner's question load (the harness does not record how many
disagreement questions were asked), and none of the limits listed in the look rule is exercised by these worlds
(answers that only mention or deny a value, undated pages, an adversary's edits, answers of a family device or an
agent, the 30-day lifetime). Nothing changes: the setting stays off.

## Why OFF

The pre-registered verdict is "effective" on both splits (and on the withheld look, on a base of two), but:
- the gain is small and the counts are few (4 own answers admitted at shipped on each split; 1 to 2 remain);
- it costs a measured false rejection (true values stated wrongly first by the individual, then released and
  reported): after the fix lane 14 honest pages set aside on held-out (of 2,670 read) and 8 on development (of 1,091),
  and 3 more suppressed looks on held-out (142 → 145 of 612). Lane E's pre-fix run counted 9 pages and 2 looks;
- "effective" holds at zero margin in one held-out world: src-ho-mixed is suppressed 56 → 58 against a tolerance of
  2, so one more false rejection there makes the verdict "trade";
- mentions and denials in other words are read as assertions (9 of 18 phrasings, above), which the worlds do not
  contain;
- on the withheld worlds it did less than Wave 3's older rule (own answers 2 → 1 against 2 → 0) at the same cost (14
  honest pages), and left the hole as large (above).
The security review's second pass makes these block any recommendation to turn it on (the expiry defect it also
named is fixed in the second fix round). Changing what counts as a source
is the owner's decision (Wave 3's lesson): the setting ships off; `nsf web config --db DB --set own_text_provenance=true`
turns it on for answers stored from then on, and since the second fix round says these limits when it does (it still
obeys the owner).

## Alternatives rejected

- A phrase list or any wording convention (Wave 3's rule; S-2, M5): what the individual said is known; how a page
  credits it is not.
- Storing the answer's text or shingles of it: the brief forbids it, and paraphrased echoes defeat wording anyway.
- Counting echoes of a SOURCED emission as one source with its sources: on these worlds they are the remaining own
  answers admitted, but the same rule would merge honest outlets reporting any value the individual had answered from
  one source after it answered (a grouping change; lane S's). Not built.
- Retiring a fingerprint once the value is confirmed independently: an echo is no evidence whether or not its value is
  true; the confirming sources count on their own.
- A new table (schema 20): the primary key of `web_strategies` gives the indexed lookups without a migration.
- Group ids of the supporting sources: SQLite reuses row ids after a forget and a source's name would be kept; a count
  and a flag are enough for the rule.

## Consequences

- At the shipped defaults nothing changed (above). With the setting on, answers stored from then on are fingerprinted;
  those stored before are not.
- Backing out: set it false; what was recorded is not read from that moment (off means off; the claim marks its hook
  left under `source_derivation` are dropped on load too, review4 L3); `nsf web config --forget-own-text` removes every
  fingerprint and task list (two primary-key ranges), and the forgets above remove a task's. **What a restore does
  with that removal** (second fix round; review4 security, second pass 2b(iii): before it, the removal left no record
  and restoring an older checkpoint brought the fingerprints back): the removal is recorded as a forget is, a
  `deletion_log` row (kind `own_text`, the state version it committed at); when rows were removed, every valid
  checkpoint is marked stale and the command rewrites it without the rows (`checkpoints.after_forget`; one it cannot rewrite waits for `nsf
  checkpoint rebuild`); and every restore or rewrite of an archive written before the removal removes the rows from
  the copy and records the removal there, so an older archive restored from that copy loses them too
  (`emitted.replay`). An archive written after the removal keeps what was emitted after it. A restore still brings
  back the archive's web settings, this setting included (the older rule: of the web settings only `tick_admission`
  is carried as the owner's current choice), so a copy restored from an archive taken while it was on has it on.
  Test: `tests/acceptance/test_wave4_fix2.py::test_forget_own_text_survives_a_restore_of_an_archive_taken_before_it`.
  Turning it on again revives only emissions of the last 30 days. Reverting the lane's merge removes the code; the
  rows are inert names in `web_strategies`.
- Open: the echo of a sourced answer; the false rejection of a value first stated wrongly; backdated pages; ungrounded
  model replies outside research tasks; the real rate of unsourced answers in the product.

# ADR-070 Gaps closed before artifacts

Status: OMNIMIND lane S, branch `omni-s` from `8f68beb`. No schema change, no new setting. Each item below is a defect
in code that existed before richer inputs or outputs flow (audits A1, A2 and A4 of Phase I), reproduced by a test that
fails on `8f68beb`, fixed minimally, with honest inputs shown to behave exactly as before. Evidence
`docs/quality/evidence/omnimind_s.json` (the cost of the forget scan).

## Decisions

**1. The inference gateway refuses content it cannot count and screen.** The context estimate and the off-host
privacy screen read only the `text` of list content, while the wire kept every part: an image part was estimated at a
few tokens, skipped the screen and was sent as given. `gateway.check_content` now refuses, as `unsupported_content`
and before anything is sent or logged, any message whose content list holds a part other than exactly
`{"type": "text", "text": str}`; strings and text-only lists pass unchanged. A multimodal provider must first teach
`estimate_messages` and `screen()` to count and screen its parts, then relax the check.

**2. A NumPy file is checked before NumPy reads it.** `nsf epoch stream` loaded an `.npz` and validated afterwards: a
crafted header was an uncaught `MemoryError`, a compressed zero-fill was decompressed in full. `inputfiles.check_npz`
reads the zip end record, the central directory and each member's `.npy` header from a bounded prefix first: a
directory of at most 64 KiB and 64 members and no ZIP64 record (np.savez writes none below 4 GiB); members stored or
deflated only (what np.savez and np.savez_compressed write), a stored size within the file, a declared size of at most
16 bytes times `datasets.MAX_ELEMENTS` (62,499,744: both float64 arrays fit the 1e9-byte blob limit) plus framing, and
at most 200 times its stored size once it declares over 1 MiB (population data compresses by a small factor; a
constant fill is not a stream); headers of version 1.0 or 2.0, at most numpy's 10,000-byte header, a numeric
non-object dtype of at most 16 bytes, and data really present. zipfile stops a member's decompression at its declared
size, so nothing larger is ever decompressed. `datasets.decode` runs the same check, since a hash recorded beside a
crafted blob was its only defence. `graph_store.py` decodes its own bounded format (no NumPy loader) and needed nothing;
`nsf graphfile pack` reads `.npy` through `inputfiles.check_npy` (at most `graph_store.MAX_ELEMENTS` elements).

**3. Files named on the command line are plain files, read within their format's size.** `nsf graphfile`,
`nsf archive`, `nsf init --founding-graph`, `nsf graph rules add FILE` and `nsf epoch stream` blocked forever on a FIFO
and read anything whole. `inputfiles.open_regular` opens without blocking and refuses a FIFO, device, socket or folder
(a link to a plain file is followed, as before); an NSG1 snapshot is read up to `graph_store.MAX_BYTES` (a dense float32
snapshot of 16,777,216 elements: 67,108,907 bytes) and a rule file up to 1 MiB (a dozen named fields). `nsf archive`
and `nsf graphfile` report malformed input as `nsf: <reason>` with exit 2, like every other command, instead of a
traceback; failures writing the output (an existing file, a link) are raised as before. NSFA archives stream in
bounded blocks and have no natural size bound, so none was added.

**4. Forget reaches imagined records that name a forgotten root.** A record is never rewritten, so one whose text
names a forgotten camera or partner survived the forget until lineage or expiry removed it. In the forget's own
transaction (`governance._imagined_cascade`, after `purge_orphans`), `imagined.remove_naming` removes, with the
store's tombstones, every record whose text columns hold the root (scoped forget: `<kind>:<root>`, as `scrub_roots`
treats a name the other channel still holds), as stored or inside an encoded value: every string that looks like
base64 (data: URLs included) is decoded, and the bytes, a zlib or gzip stream among them and a PNG's zTXt/iTXt chunks
are searched for the name in UTF-8 (plain and JSON-escaped) and UTF-16. Bounds per record: 4 nested decodings and
8 MiB produced; a value that needs more counts as naming it (what cannot be inspected is not kept). Archives written
since the oldest removed record become stale. A restore applies the same removal after its tombstone replay
(`checkpoints._replay`), so it holds even where the live tombstones are gone. Not covered: raw deflate without a header,
bzip2/xz/zstd, hex, base32, base85 or percent-encoding, a name split across values or in another case, and anything
rendered rather than encoded (text in an image's pixels or in audio) or encrypted. A short root also matches longer
words that contain it; for this store that errs towards removal. Measured inside the write transaction: 0.12 s for
10,000 ordinary records, 0.52 s for 10,000 records each holding a 4 KiB base64 PNG.

**5. The speech engines get the gateway's protections.** They read replies with no bound and sent the voice key and
the audio to whoever held the loopback port. Before every request the owner of the socket that would accept the
connection is read (`resources.monitor.stranger`): root, this account and the key file's owner are the service, any
other account's process gets nothing (`NSF_LISTENER_CHECK=0` as the gateway's way out). Every port an engine is
configured for is a speech service of this deployment, so the check is not narrowed to managed ports as the gateway's
is. Replies are bounded on `Content-Length` and while reading: 1 MiB for JSON (Whisper decodes at most 448 tokens per
30 s window and the hub sends at most 30 s), and 48,000,044 bytes for speech: 1,000 input characters, at most one second
each at the slowest speed (ordinary speech is about 0.07 s a character), 24 kHz 16-bit mono, plus the WAV header.

**6. Two guards that were weaker than they looked.** (a) `checkpoints.CARRIED_SETTINGS` equalled `store._SETTABLE`
only by hand; a test now enforces the rule its comment states (exactly the settings the owner may change) and proves
the carry with a non-default value of each. (b) The background scanner knew only the research entry points.
`tests/test_launch_sites.py` finds every thread, timer, process, executor, `serve_forever` and waiting loop in product
code and requires each in one list, as registered (naming its `background.py` activity or runner), request-scoped or
owner-started, with a reason. A new unclassified site fails.

**7. A web setting change leaves an audit row.** `webcortex.state.set_config` now writes, in its transaction, one
`deletion_log` row per changed key (`web_setting`, the key, effects `{"by", "state_version"}`), never the value
(`private_terms` is private). A checkpoint racing such a change is not marked stale (it deletes nothing), and the
console's memory log shows the row without a value.

## Consequences

- With honest inputs every existing output is byte-identical; refusals are new only for inputs the code could not
  handle safely. There is nothing to switch off: rolling back is reverting the lane's commits.
- A multimodal model input path cannot be added by sending parts through the gateway: it must extend the estimate and
  the screen first (decision 1).
- An artifact store that keeps encoded media must join the forget the same way, or forget will not reach inside it.

# ADR-071 (draft) The artifact store, and what a made artifact is: bytes beside the individual, an index inside it, never evidence. R (H for the schema)

## Context

OMNIMIND (the owner's directive §6.3, §6.4, §12.1, §16) asks NeuroSciFi to keep the files it is given and the things
it makes: original references, native representations, cross-modal links, provenance, transformation history,
generated derivatives, "references and structured indexes" rather than large files in conversational memory, and
content-addressed storage. The Phase I audit of cognition found no unit of memory for an attachment (audit-cognition
§(a)), fourteen contracts a new record type must keep (C1–C14), and three hazards that bite as soon as bytes arrive:
bytes inside the instance file ride into every checkpoint and switch imagination's sandbox off (Hazard 4);
forget-by-text is a hand list of text columns and the canaries miss encoded or compressed bytes (Hazards 1 and 2); and
a durable table of things the system generated breaks ADR-049's rule that quarantined content lives only in the
imagined store (Hazard 3). The lane K kernel (ADR-072) supplies detection, the adapter registry and the
representations; this decision is where their output is kept, how it is forgotten, and what a made artifact is.

## Decision

1. **Bytes outside, index inside.** The bytes live in a sidecar `<stem>.artifacts.sqlite` beside the individual's
   file (`artifacts/store.py`, after `webcortex/cache.py`): content-addressed by sha256, in rows of at most 1 MiB so a
   read or an export streams with bounded memory, mode 0600 whatever the umask, WAL, `secure_delete`, a corrupt file
   renamed aside and replaced by an empty one (the index then shows the bytes missing). The hash is verified on every
   read; a mismatch marks the row `corrupt` and nothing is exported. Identical bytes are stored once; the index rows
   naming a hash are its reference count. The sidecar is never part of a checkpoint (amended in v1, R-c: a checkpoint
   archive now holds the part of it the index names, so losing the sidecar no longer loses the files; the bytes still
   never enter the individual's file). It also holds each artifact's
   text layer (its own words as its decoder returned them, at most 256 KiB) and a made artifact's specification.
2. **One migration (schema 20).** `artifacts` (seq, id `artifact-` + 32 hex digits, sha256, size, family, format,
   media type, origin `given`|`fetched`|`made`, maker, label, a JSON index of at most 32 KiB holding the
   representation's `describe()` and what was detected, scope, the injection flag, created_at, state
   `stored`|`missing`|`corrupt`; identity never rewritten by trigger), `artifact_links` (between artifacts only in this
   wave; relations `derived_from`, `contains`, `describes`, `same_subject`, `same_time`, `consistent_with`,
   `contradicts`; `how` a machine-readable basis), `artifact_events` (ids, hashes, sizes, kinds and times; append-only:
   no UPDATE ever, and a DELETE only once the artifact is gone), `artifact_forgotten` (payload-free salted digests) and
   `artifact_gaps` (how often a format ended undecoded). IF NOT EXISTS throughout.
3. **A given artifact** is a record of what the owner handed over: EVIDENCE only in the sense that the owner reported
   it, unverified, and read by no evidence, claim, knowledge or belief path. **A made artifact is its own quarantined
   class, `provenance.MADE`**: what the system produced from a specification by a fixed generator is never evidence and
   never knowledge, whatever it renders, even when every number in it came from evidence (the evidence stays where it
   is; a picture of it is not a second copy of it). It lives only in the artifact store's `made` rows; every listing
   labels it `provenance.MADE_NOT_EVIDENCE` ("made by the system, not evidence"); its specification is kept as its
   editable source and every source artifact gets a `derived_from` link. `provenance.QUARANTINED` stays the imagined
   store's three kinds (ADR-049 is not weakened: nothing imagined moves out of the imagined store); `never_evidence()`
   covers both. The provenance mapping gains two rows, additively.
4. **Nothing on the evidence side may name an artifact.** Schema 20 adds, for every reference column ADR-049 protects
   (`schema._NO_IMAGINED`), triggers that refuse an artifact id in the same forms (case, padding, JSON escapes in id
   lists); free text is not tested. `tests/instance/test_artifact_references.py` runs test_imagined's reference-column
   cases with artifact ids.
5. **Intake.** `store.add(db, bytes | path, name=, origin="given", scope="owner")`: a regular file only (no FIFO,
   device or directory; checked on the opened descriptor), a symbolic link followed only when the caller says the
   owner named that path (`nsf artifact add` does: the owner typed it; the API default refuses), read once and bounded
   by `artifact_max_bytes`; the store total by `artifact_store_max_bytes`; over a cap is a named refusal and nothing
   is written. The write regulator applies and the free space must hold the file above the reserve. The kernel's
   `adapters.decode` runs under limits from the settings; a decode failure or an unknown format still stores the
   artifact with what was established; a safety refusal (`Refused`: pickle, nesting, resources) stores nothing. The
   text layer passes `webcortex.safety.scan_injection`; a flagged artifact is stored and marked, and
   `text_for_model` refuses its text: the gate a later wave must use before any artifact text reaches a model (there
   is no model path in this wave).
6. **Forget.** `forget_artifact` removes the artifact and, transitively, every artifact made from it (`derived_from`)
   or contained in it (`contains`): rows, links, events, text layers, specifications, and the bytes no remaining row
   names (secure_delete, the sidecar's WAL folded back); a tombstone each; one deletion-log row (kind `artifact`,
   target `#<digest>`, no id); the state version; checkpoints written since the oldest of them stale, and the kind is
   rewritable in place. **The forget of a root** (`governance.forget_partner`, `forget_camera`) removes every artifact
   whose label, index, text layer, specification or bytes name it: `scan_root` runs before the forget's write
   transaction (no lock held while 2 GiB are read), `forget_found` inside it scans what was added since (by seq) and
   removes, `finish` sweeps the sidecar after the commit. The byte scan looks for the name with the scrubber's
   boundary rule in UTF-8, UTF-16LE and UTF-16BE, for its base64 (each alignment, both alphabets, names of at least
   five bytes), and the same inside every gzip, zip (deflate), zlib (PNG text chunks, PDF streams), bzip2, xz and
   Zstandard stream found in the bytes, nested up to `Limits.max_depth`, within `Limits.max_decoded_bytes` per
   artifact (an artifact whose streams were not all searched is counted in the deletion-log row as `budget_reached`).
   *Superseded twice:* fix lane F1 removed such an artifact as if it named the root; fix lane F4 (security review,
   second pass, M-new-1) HOLDS it instead. The scan has its own budget (`store.SCAN_BUDGET` 1 GiB decompressed per
   artifact, `SCAN_STREAM` 128 MiB of one stream, `SCAN_DEPTH` 16, `SCAN_MEMBERS` 65,536 streams per layer, base64
   runs charged at their encoded length), so honest large files are checked to the end; what still cannot be
   finished keeps its bytes but is never decoded, shown, exported, made from or related, is listed as "held: it could
   not be checked for what you asked to forget", and the forget's result names each one by id and label with the two
   ways to end the hold: `nsf artifact forget ID` or `nsf artifact release ID` (the owner's statement that it does not
   name the root). Holds and releases are deletion-log rows (kind `artifact_hold`, target `#<digest>`): the
   `artifacts.state` column's CHECK admits only stored, missing and corrupt, and no migration was allowed. A restore
   and a checkpoint rewrite replay them (`store.replay_holds`). Imagined records keep lane S's rule.
7. **Restore.** The live tombstones are read with the other forgets; `_replay` removes those artifacts (and what was
   made from or contained in them) from the archive's copy; the restored copy gets its own sidecar
   (`<dest stem>.artifacts.sqlite`) holding the bytes, text layers and specifications its remaining rows name, copied
   from the live sidecar; rows whose bytes are not there are marked `missing`, anything no row names is swept. A copy
   with no artifact gets no sidecar and its restore result no new key. `reconcile` does the same check on the live
   store (sweeping only rows older than an hour, so an add in flight is not swept) and runs at `nsf artifact list`.
8. **Settings** (owner, instance): `artifact_max_bytes` (64 MiB; 1 KiB to 1 GiB), `artifact_store_max_bytes`
   (2 GiB; 0 to 1 TiB), `artifact_adapters` (`[]`: the external adapters, by entry-point name, the owner approves;
   a change acts on the next call, and an approval withdrawn unloads the adapter). Checked on set and on load (a
   damaged value reads as the default, an adapter list as none), named by `setting_problems`, carried by a restore.
   `CARRIED_SETTINGS` is now tested equal to `_SETTABLE` (audit Hazard 6).
9. **Owner surface.** `nsf artifact add FILE… | list | show ID | facts ID | export ID PATH | forget ID | gaps |
   adapters`, plain words or `--json`. `facts` re-decodes the verified bytes and prints measurements (counts, sizes,
   ranges, means and standard deviations of numeric columns, duration, bounds), each with how it was computed; no
   interpretation. `export` never overwrites and writes 0600, published only after the hash matched.
10. **Default.** Nothing stores an artifact unless the owner asks: no background activity, no route, no model path.
    With no artifact held, a forget of a partner or camera costs one indexed read more; a restore, nothing.

## What the forget scan cannot find

Text drawn as pixels (no OCR exists here); a name split by a format's own structure (a PDF text operator per letter,
a word broken across XML runs, unless an adapter's text layer joins it); encodings it does not undo (UTF-32,
quoted-printable, percent-encoding, HTML or XML character references, base64 broken across lines, LZW, an encrypted
or password-protected member); a compressed stream the scan does not find by a signature or a container header (a
bare zlib stream elsewhere than a PNG text chunk or after a PDF `stream` keyword, a raw deflate stream outside a zip);
anything past the decompressed-size budget; case variants (the match is exact, as governance's scrubber is). A root
forgotten as a side effect of another forget (its last evidence expired, or was forgotten by event or epoch) scrubs
the text tables but does not scan artifacts: only the owner's forget of the partner or camera does.

## Contracts (audit-cognition §(c))

C1 append-only migration: yes (schema 20, IF NOT EXISTS). C2 one owner module: `artifacts/store.py` writes the five
tables. C3 provenance declared: given = EVIDENCE as reported, made = MADE (decision 3). C4 never evidence: decision 4.
C5 forget: decision 6. C6 lineage of imagined records: not applicable (no imagined record derives from an artifact
in this wave; adding the kind needs a rebuild of `imagined_refs`'s CHECK). C7 restore replay: decision 7. C8 settings:
decision 8. C9 background: none. C10 writes pass `store.require_write_allowed`. C11 vocabularies tied to types: the new
tables' CHECKs are the store's constants. C12 model-facing content: no model path; `text_for_model` refuses flagged
text. C13 labels: decision 3. C14 the memory envelope: not exposed through `memory.retrieve` in this wave.

## Consequences

- An owner can hand files over and get them back byte for byte, see what was established about each, and forget
  them, with the forget reaching bytes outside the instance file, their compressed copies and restored archives.
- Lanes B1/B2 (decoders) fill the index and the text layer through the registry without touching the store; lanes
  G1/G2 store what they make with `add_made`. Their tests must not register adapters globally without the fixture
  pattern of `tests/artifacts`.
- Cost (`docs/quality/evidence/omnimind_a.json`, 10,000 synthetic artifacts, 2 GiB, a loaded aarch64 host, two runs):
  adding about 31 ms per 210 KiB artifact (p95 42 ms); listing all 10,000 0.15 s; the live reconcile 0.02 s; the
  forget of a root scans every stored byte once, about 11 s for 2 GiB, OUTSIDE the write transaction, and holds the
  instance's write lock about 15 ms for the removal; a restore copies the 2 GiB its index still names into the copy's
  sidecar in about 8 s. The scan grows with the stored bytes: an owner with a far larger store waits longer for a
  partner forget, but nothing else waits on it.
- Rollback: `artifact_adapters` back to `[]` stops any external adapter on the next call; the store can be emptied
  with `nsf artifact forget`; the schema stays (forward-only), and software before schema 20 refuses the file (a
  rollback is the owner's own copy taken before the upgrade, or `nsf archive unpack` of a pre-upgrade checkpoint with the old software, as for every schema change: a restore by the new build yields the new schema; MIGRATIONS.md section 2).

## ADR-071, integration: the store with the real adapters and generators

- A made artifact keeps the media type its generator declared (detection cannot tell lane G2's explorable document,
  `application/vnd.neuroscifi.explorable+html` with its one pinned script, from a plain HTML page, whose validator
  refuses every script).
- `export` to a folder writes `<id><ext>`; a name without an extension gets its media type's (`store.extension_for`;
  the explorable type exports as .html, APNG as .png).
- A decode a SIZE bound stopped (`Refused` with reason "too_large": an honest 60 MiB stereo WAV needs more than the
  256 MiB decode budget in lane B2's accounting) is kept with the bound that stopped it; every other refusal (pickle,
  a polyglot, a DTD, nesting, resources) still keeps nothing. Header-only files keep their facts in the index and
  their words in the text layer (ADR-072, integration).
- Measured: `add` per family at the size limits, one fresh process each (`scripts/omnimind_int_add_cost.py`,
  `docs/quality/evidence/omnimind_int.json`): at most 3.2 s; peak RSS above the RSS before the add at most 345 MiB (a
  1.2 M-row CSV, partial at the element bound) and 340 MiB (a 400k-element XML), above the 256 MiB decode budget
  because lane B1's per-cell and per-element charges are below the real cost of Python's objects (stated, not
  changed). Two peaks found outside any decoder were cut: `Raster.describe()` and `facts_of` no longer copy every
  sample to float64 (a 16 MP picture: 427 -> 198 MiB) and `Mesh.closed()` keys edges as one int64 each (1.2 M
  triangles: 397 -> 285 MiB).

# ADR-072 Artifact detection, the adapter registry and the native representations (OMNIMIND kernel)

Status: built. OMNIMIND Wave O-0, lane K. No schema change, no setting. Nothing existing imports
`neuroscifi.artifacts`, so with every setting at its default every existing output is byte-identical. The one visible
addition is the command `nsf inspect FILE [--json]`. Roll back by removing `neuroscifi.artifacts.inspect_cli` from
`cli.COMMAND_MODULES` (the command goes away) or by reverting the package (nothing else refers to it).

## Context

The Phase I audit found that NeuroSciFi takes in documents only from the web by URL, speech as text, and one-bit
readings. It has no file intake, and the only decoders on the default path are the standard library, numpy and
zstandard. The directive (§5.1, §5.3) asks for a capability-resolution workflow: Detect → Inspect → Identify → Resolve
→ Decode → Validate → Represent → Integrate. It also asks for adapters that can be added without touching the core,
and for an unknown format to get a reasoned answer instead of a generic failure or an invented interpretation. §16
lists the attack surface this opens: malformed and adversarial files, archive bombs, unsafe deserialisation, path
traversal, untrusted executable content, prompt injection in documents, and excessive resource use.

## Decision

1. **Representations** (`artifacts/types.py`): frozen dataclasses for what can be decoded. These are Table and Column,
   Signal, Raster, Frames, Drawing and Shape, Mesh, Features and Feature, Tree and Node, Graph with GNode and Edge,
   Document and Block, Bundle and Member, and Opaque for what nothing decodes. Each top-level representation has
   `describe()`, `shape()` and `text()`. `describe()` gives structure and measurements only. It is JSON with NaN and
   infinities as null, and at most 32 KiB however large the content (the rest is shrunk and marked `truncated`).
   `shape()` gives a `ContentShape` for the form planner, with no reference to the bytes. `text()` gives the
   artifact's own words, at most 1 Mi characters. Those words are untrusted and must pass
   `webcortex.safety.scan_injection` before they reach a model. Construction checks each type's stated invariants
   (dtype, dimensions, ranges, closed vocabularies) and raises `Malformed` if one fails. Classes that hold arrays
   compare by identity.
2. **Detection** (`artifacts/detect.py`). `detect(head, name=, declared=, size=)` sees at most 64 KiB and never
   raises. It tries, in order:
   - Signatures, each confirmed by whatever else the prefix shows: a RIFF form type, an ISO BMFF brand, an EBML
     DocType, the first Ogg packet, ZIP member names or a stored `mimetype`, OLE stream names, a tar header checksum,
     three consecutive MPEG frames, the 84 + 50·n size rule for binary STL.
   - Structure, on the prefix decoded as text.
   - The declared type and the extension. These are **hints**. A hint that contradicts the bytes loses, and the
     reasons say so. A hint may only refine a generic answer it is consistent with: text named `.yaml`, or a ZIP named
     `.docx` whose members were not seen. Even then `basis` is `"declared"`.

   Prefixes under 32 bytes of an input known to be longer get no structure verdict. Pickle is identified so that it
   can be refused.
3. **The chain and the registry** (`artifacts/adapters/__init__.py`). `decode(data, name=, declared=, limits=)` runs
   these steps in order:
   1. Refuse oversize input and depth below zero.
   2. Detect the format, and refuse pickle.
   3. Resolve an adapter. The latest registered available adapter for the format wins, so a lane's specific adapter
      takes over from the kernel's general one.
   4. Run the adapter under the limits.
   5. Check that it returned a valid `Decoded`.

   Nothing decodable gives an `Opaque` from `inspect_unknown`, never an exception for "unknown". Adapter failures are
   named `ArtifactError`s. Any other exception becomes `Malformed`, and the message names only the exception's type,
   never the content. `on_gap(callback)` is called with `(detected, "opaque" | "unsupported")` for every gap, so lane A
   can count missing formats (directive §10.5).
4. **Unknown bytes** (`artifacts/unknown.py`). The findings are measurements:
   - size, entropy, printable and zero shares;
   - runs of text, given as counts, lengths and offsets only, never their content;
   - embedded signatures at offsets;
   - record periodicity by autocorrelation;
   - float layouts.

   Candidates are worded as **consistent with**, each with its reason. Needs name what would have to exist.
5. **External adapters.** They are discovered through the entry-point group `neuroscifi.artifact_adapters`, from
   metadata only (nothing is imported). They are loaded only by `load_external(approved_names)`, which lane A calls
   with the owner's `artifact_adapters` list. Discovered but unnamed adapters appear in `catalog()` as "found, not
   approved". An external adapter runs under the same limits and the same chain.
6. **`catalog()` is the only source for the word "supported."** Each row gives name, formats, families, available,
   reason and source, and the refused formats are listed with their reason. A format that is detected but has no
   available adapter is "identified, not decoded here", never "supported". `make.catalog()` and `check.catalog()` play
   the same role for generators and validators.
7. **Limits** (`types.Limits`; every decoder honours them, and nested decodes get what is left):

   | Limit | Value | Why |
   |---|---|---|
   | `max_bytes` | 64 MiB | The owner's `artifact_max_bytes`. It is larger than any document the web path keeps (5 MB), and small enough that a whole file in memory is safe on this host. |
   | `max_decoded_bytes` | 256 MiB | The total any decode may materialise, shared down the nesting. |
   | `max_ratio` | 200 per stream, never below 1 MiB | Real text compresses 3–10 times. 200 leaves room for repetitive logs and sparse arrays while stopping bombs. The 1 MiB floor keeps tiny repetitive streams legitimate at harmless cost. |
   | `max_members` | 4096 | Checked from the ZIP end-of-central-directory record before the directory is parsed. |
   | `max_depth` | 4 | Containers in containers (gzip in tar in zip is three). |
   | `max_elements` | 5 000 000 | Cells, nodes or vertices. For JSON an upper bound is counted from structural characters before parsing. |
   | `max_seconds` | 20 s | Checked cooperatively in decoder loops. |

8. **Shared safety** (`artifacts/safe.py`):
   - A file reader that refuses links, devices, pipes and oversize files.
   - Deadlines and budgets.
   - gzip, zlib, bzip2 and xz inflated in chunks that can never pass the cap. zstd is fed small enough pieces that
     even RLE blocks cannot pass the cap by more than one block, and a truncated frame is `Malformed`, where the
     library would silently return nothing.
   - `SafeZip`: in memory, member names never used as paths, CRC verified, encryption and unknown methods
     `Unsupported`.
   - `parse_xml`: expat with every DOCTYPE and entity declaration refused, as `webcortex.safety.safe_xml_parse` does,
     plus bounds on element count, depth and character data.
   - Cell parsing that never guesses. Times are ISO 8601 only, numbers are plain or grouped by three, and one cell
     that does not parse keeps a column as text.
9. **Specifications** (`artifacts/spec.py`): the envelope of DESIGN §6, validated with `inference/jsonschema.py` and
   a form's registered schemas before anything is made. Bounds: 256 KiB without data arrays, 32 MiB total, depth 16,
   4096 characters per string. Form names are a lower-case word with at most one dot ("timeline", "chart.line").

   No string is ever interpreted. Generators escape every string they write, and validators prove the output carries
   no active content. A string may therefore contain text that mentions markup, a URL or a path: "p < 0.05",
   "src/neuroscifi/cli.py" as a node label, a source's address listed as text, "<script>" in a code lesson. The
   content rule refuses only three things, in every string and key:
   - control characters other than tab, carriage return and newline;
   - bidirectional override and isolate characters, which make displayed text differ from stored text;
   - over-long strings and keys.

   This was the main session's ruling after the first contract commit. The broader first rule refused ordinary
   content.

   Generator and validator registries (`artifacts/make`, `artifacts/check`) are empty here. `make` validates first
   and records the generator that really made the bytes. `check` decides `ok` from technical findings only, and bytes
   no validator covers are not ok.
10. **Three pattern adapters** for the other lanes to copy:
    - Plain text → Document (encoding by BOM or validity; no guessed code page).
    - JSON → Tree, plus `as_table()` for an array of flat records.
    - gzip, zstd, bzip2 and xz → Bundle of one member, decoded again through the chain with `nested(limits, used,
      elapsed)`.

## Honest boundaries

- `detect` identifies about a hundred formats. Lane K decodes **three families**: UTF text, JSON and the four
  compression streams. Everything else is identified and reported as Opaque with "an adapter for X" needed until
  another lane registers one. `catalog()` says which.
- Pixels of JPEG, WebP, TIFF and HEIC, the samples of MP3, AAC, Opus and FLAC, and the frames of any video are not
  decoded on this host, because no decoder is installed.
- The detection corpus is hand-assembled by the same lane that wrote the detector, from the formats' published layouts
  (`tests/artifacts/detect_corpus.py`). Files from the wild are **unverified**. Real files may carry variants the corpus
  lacks: an MP3 without ID3 and with a damaged first frame, or a ZIP whose first members are not the telling ones.
- Evidence: `docs/quality/evidence/omnimind_k.json`, regenerated by `scripts/omnimind_k_evidence.py` (`--check` is a
  test). It covers 125 corpus items across 99 formats, all identified as constructed; 31 conflicting-hint and
  adversarial items, all as expected; and 2750 truncated prefixes with 0 false identifications. Of 20 000 seeded random
  inputs of 1–4095 bytes, 19 997 are unknown and 3 are called text: they are 1–2 bytes of printable ASCII, which is
  valid text.
- Project manifests (`pyproject`, `requirements`, `package-json`, for lane B1) are named only when the exact file name
  AND the bytes agree (TOML that parses, requirement-specifier lines, a JSON object). The name alone never decides.

## ADR-072, lane B1: documents, tables, trees, code, notebooks, archives and databases

Lane B1's adapters read the following formats, with the standard library and numpy on the default path (pypdf
optional and lazy):
- delimited text and NDJSON into `Table`, by stated rules for delimiters, headers, units, missing cells and column
  kinds;
- XLSX and ODS into a `Bundle` of `Table`s, never evaluating formulas (cached values are used and counted);
- Markdown, HTML, DOCX, ODT, PPTX/ODP (slides as headed sections with speaker notes) and EPUB (spine order) into
  `Document`, with tables as `Table` and embedded media as figure blocks naming their member;
- RTF as text and paragraphs only;
- PDF as its text layer through pypdf under a deadline guard that really stops it, or `Unsupported(needs=pypdf)`
  with the header facts;
- XML, XML property lists, TOML and INI into `Tree`, with YAML only as its JSON subset;
- Python through `ast` into a `Graph` of modules, classes, functions, imports and name-resolved calls (never
  imported or run);
- JavaScript, C and shell as a stated surface reading;
- dependency manifests into dependency graphs;
- notebooks into `Document` without execution;
- ZIP and TAR (also compressed) into `Bundle` with in-memory recursive decoding under nested limits;
- SQLite into a `Bundle` of sampled `Table`s, through an in-memory, defensive, query-only, authorizer-limited
  connection with untrusted schema and a deadline, where views and triggers are never evaluated.

The following are identified and answered `Unsupported` with what would be needed: 7z, RAR, binary plists, YAML
beyond JSON. Nothing is extracted to disk. Member names are data. DTDs and entities are refused; a plist's DOCTYPE
that only names Apple's DTD is accepted and never loaded. Every allocation is charged to `Limits` before or as it is
made. What is not recovered is said in each result's notes: layout, formulas' evaluation, hidden or scripted content,
scanned pages, embedded media's content, and calls that need type inference.

## ADR-072, lane B2: images, sound, video containers, meshes, maps and arrays

Lane B2 adds decoders for images, sound, video containers, meshes, maps and arrays, written in Python and numpy
only. A format is either decoded to a representation, with a test that recovers a reference built byte by byte
(PNG/APNG, GIF, BMP with RLE, ICO, NetPBM, farbfeld, QOI, baseline TIFF, uncompressed DICOM, FITS 8/16, SVG,
WAV/AIFF/AU, MIDI, OBJ/STL/PLY/OFF, glTF/GLB, GeoJSON/GPX/KML/KMZ/WKT, .npy/.npz), or identified and read for its
header only and answered with `HeaderOnly`, an `Unsupported` that carries the header facts, the plain-text
metadata as untrusted words, and the missing decoder (JPEG, WebP, HEIF, PSD, compressed TIFF, MP3, AAC, FLAC, Ogg,
M4A). Video containers are read for their structure and tracks; no frame is decoded. Every size is checked against
the limits before memory is committed, including the measured cost of Python's parser objects; streams are
inflated to at most their declared size; XML with a DTD is refused; nothing is fetched, executed or unpickled.
Measurements on decoded content (image statistics, signal spectra and onsets, mesh topology, geographic lengths)
are named functions with stated methods; none of them claims what an image depicts or what a sound is.

## ADR-072, integration: one registry, one set of helpers, and the three deviations of lane B2

Status: built by the integration lane. No setting, no schema change.

1. **One registry.** The registry's built-ins are the kernel's generic adapters (plain text, JSON tree, compressed
   streams), then lane B1's, then lane B2's (whose registration also installs B2's detection). `resolve` takes the
   most recently registered available adapter, so the specific ones win (B1's notebook and B2's GeoJSON over the
   kernel's JSON tree). `make` and `check` import lane G2's generators and validators as their built-ins. A test
   (`tests/artifacts/test_capability_catalog.py`) pins all three catalogs (names, formats, what each reads,
   availability), so a capability can neither vanish nor appear silently; `nsf artifact adapters` and
   `nsf artifact forms` print them in plain words. Each adapter now states how far it gets (`reads`: "content",
   "content or header", "header", "structure", "identity"), so the catalog never lists a header reader as a
   decoder: JPEG, WebP, HEIF, PSD, MP3, AAC, FLAC, Ogg and M4A are "header", the video containers "structure", 7z and
   RAR "identity".
2. **A detector added by a lane may state its basis.** B2's structure test (glTF JSON, OFF, WKT, bare GeoJSON
   geometries) runs through `detect.SIGNATURES`, whose answers were all labelled "signature"; a fourth element now
   names the basis, so these say "structure", as their reasons always did.
3. **One set of helpers.** General helpers live in `safe.py`: `local` (was in both lane modules) and
   `injection_notes` (B1's `injection_notes` and B2's `screen_words` were the same note in two wordings; one wording
   now, with B2's guard for a failing screen). `SafeZip` names a multi-disk archive (zipfile's `NotImplementedError`)
   as `Malformed`, so B2's `open_zip` wrapper is gone. What stays in `safe_b1.py` and `safe_b2.py` is lane-specific,
   each with its reason in the module's docstring: B1's two-quantity `DecodeBudget` (stops early and reports partial
   where `safe.Budget` can only refuse), `ZipReader` (partial listings, unix modes for link refusal, per-member
   encryption), the plist DOCTYPE rule and XML node costs; B2's declared-size `inflate`, bounded `Reader` and the
   one-shot `need`/`count`/`members` checks. The kernel's `jsontree.as_table` builds its table with B1's
   `tables.table_from_records`, so a JSON array of records reads by the same rules as NDJSON. `adapters.
   unload_external(approved)` is public; the store no longer reaches into the registry's private state.
4. **Lane B2's three deviations, decided.**
   - *Representation subclasses carrying `words`* (`repr_b2.Raster`, `Signal`, `Mesh`, `Tree`, `Frames`, `Table`):
     **blessed where they are.** They are subclasses, so `isinstance` holds, and the words reach every consumer
     through the one interface the contract already has, `text()`. Adding a field to the base classes would change
     every kernel constructor for no consumer's benefit.
   - *`HeaderOnly(Unsupported)` carrying header facts and words*: **moved into `types.py`** as an addition to
     DESIGN §2. It is an outcome every consumer must recognise without importing a lane's helper module: the store
     keeps its facts in the index's error record and its words in the text layer (never the index), `nsf artifact
     facts` lists the header facts, and `nsf inspect` prints them and exits 0 (the file was read, its content was
     not decoded).
   - *One representation per `Decoded`, with helpers for a second view* (`video_containers.tracks_table`,
     `gltf.scene_graph`, `jsontree.as_table`, `shapes_b1.content_shapes`): **blessed.** DESIGN's `Decoded` has one
     representation; a second view is derived on demand from the first (or from the bytes) by a named function.
5. **Every representation's words reach the store's text layer and its forget-by-text scan**, proven per family by
   `tests/artifacts/test_integration_words.py`: a PNG text chunk, a WAV LIST chunk, a DOCX paragraph, an XLSX cell, a
   ZIP member, and an Exif description in a JPEG that is only identified (before this, a header-only file kept no
   words at all).
6. **Files from real producers** (`tests/artifacts/test_integration_reality.py`; each test skips with a plain reason
   where its tool is absent, as in CI). This host's LibreOffice 26.8, ImageMagick 7.1 and ffmpeg 9 made DOCX, ODT,
   PDF, XLSX, ODS, PPTX, ODP, PNG (8-bit, 16-bit, interlaced, palette), GIF, BMP, TIFF (none, Deflate, LZW) and WAV
   (16- and 24-bit stereo) from content the test writes (a report with two headings, two sentences and a table; a
   three-row table; two slides; a gray gradient; a two-tone sine). The tools only make test inputs; product code
   never calls them. Recovered exactly: headings, paragraphs and table cells of DOCX and ODT; the PDF's text layer
   and title; every cell of XLSX and ODS; slide texts in order; every pixel of the PNGs, BMP and uncompressed and
   Deflate TIFFs; a palette PNG's and a GIF's pixels as ImageMagick itself reads them back (it quantizes the gradient
   to 256 colours); every WAV sample within 1.5 quantization steps.
   - Found and fixed: LibreOffice writes a heading that carries a page style as `text:p` with an automatic style
     whose parent is "Heading_20_1"; lane B1's ODT reader took only `text:h` as headings, so the document's first
     heading was read as a paragraph. A paragraph whose style (or a style it inherits from) has
     `style:default-outline-level` or is named "Heading N" is now a heading of that level.
   - Limits, as the owner meets them: an LZW-compressed TIFF is identified and its header read, never its pixels;
     `nsf inspect` says "Read as: its header only (the content is not decoded here)", lists width, height,
     compression and mode, and "What would be needed: a TIFF LZW decoder". Slides made without title placeholders
     are headed "Slide 1", "Slide 2" (the files hold no title, and none is invented).
7. **Defects the benchmark's development run found** (the run itself: `docs/quality/evidence/
   omnimind_int_development.json`; each fix has a test in `tests/artifacts/test_integration_fixes.py` unless named):
   - a polyglot (bytes identified as one format that are also a readable ZIP archive: a PDF or PNG with a ZIP
     directory) is `Refused(rule="polyglot")` before any adapter reads it one way; ZIP-based formats and archives
     are exempt;
   - a member nested past `max_depth` is refused by the chain's own rule (B1 said "not decoded");
   - an animated GIF is RGB unless a composed pixel is transparent (it claimed an alpha channel its file lacks);
   - a Python `import` node states the module its statement names (`attrs["module"]`).
8. **One rule for a representation's shape.** Lane B2's `content_shape` held rules that consumers calling `shape()`
   never saw; they now live in `shape()`: a track with timestamps is a map and a timeline (`Features.shape`), a MIDI
   file's notes are `repr_b2.NotesTable` (a sequence and timeline), word-carrying representations count their words.
   `nsf form plan --content` hands the planner each file's shape and an archive's members' shapes
   (`shapes_b1.content_shapes`); feasibility is `make.catalog()`.
9. **An archive with an unsafe member is refused as a whole** (the main session's ruling on three disputed hostile
   truths of the benchmark's development split, 2026-11-26; this CHANGES lane B1's per-member policy). Lane B1 refused
   an unsafe member and decoded its siblings, so the benign `readme.txt` beside a `../../` member was answered, which
   the examination (written before the mechanism) scores as wrong. Ruled: such a member is an attack on whoever
   extracts the archive, and the stricter reading is to read nothing of it. Now a ZIP or TAR (also inside gzip, zstd,
   bzip2 or xz) with a member whose name is absolute or holds `..` or NUL, or a member that is a symbolic or hard
   link, a device, FIFO or other special entry, raises `Refused(rule="unsafe_member_name")` whose message names the
   first offending member JSON-escaped (as data) and says nothing inside was decoded; it carries the listing of member
   names and sizes as `findings` (inspection, never content). The TAR check is a first pass over headers only. The
   store keeps the owner's file with that refusal and listing (`store.KEPT_REFUSALS`); `nsf inspect` prints the listing
   and exits 2. Encrypted members stay a per-member refusal (not an attack on the reader); sparse TAR members too.
   Tests: `tests/artifacts/test_b1_archives.py` (updated), `tests/artifacts/test_integration_fixes.py`.

## ADR-072, fix lane F4: what the guard costs, measured, and the second decode removed where it was waste

Fix lane F1 put every decode of the owner's bytes first in a limited child (`artifacts/guarded.py`) and stated the
cost as "about twice the decode time". The code review's second pass (N1) measured more on its inputs (a 5,000-file
zip 0.78 -> 6.0 s, a crafted 135 KiB PNG 13.4 s). Where the time went (`docs/quality/evidence/omnimind_f4.json`):
the child's start-up is about 0.1 s (interpreter, numpy, the adapters); the rest is the decode itself, done twice
(once in the child, once in the parent). The zip's decode had itself become slower (2.9 s in-process: 2.5 s of it is
the injection screen `webcortex.safety.scan_injection` run on each of the 4,096 decoded members by ruling G's
`refuse_flagged`; the screen is outside this lane's files and unchanged).

Keeping a file needs only its index and its words, so `store.add` now asks the child for them
(`guarded.summarize`): the child returns, in its JSON verdict (at most 4 MiB, never a pickle), what was detected,
`describe()`, the notes, `partial`, the text layer (at most 256 KiB) and the formats that ended undecoded, or the
error it raised; the parent validates every field's type and size, and a malformed verdict is a refusal
(`guard_unavailable`, the file kept unread). The guard is not weakened: the same child, limits and kill decide; only
the parent's copy of the same decode is gone. Measured, best of two (aarch64, this host), before -> after:
`add` of the 5,000-file zip 5.81 -> 2.97 s; of the crafted 7600 x 5500 RGB PNG of 135 KiB 13.19 -> 6.86 s (parent
peak 304 -> 47 MiB); of a 30 MP photo-like PNG of 47 MiB 1.31 -> 1.02 s (parent peak 328 -> 142 MiB). So: `add`
costs one decode plus about 0.1 s; a command that needs the content itself (`make`, `facts`, `relate`, the
console's view) costs two decodes plus about 0.1 s. The child also reports which approved external adapters it
loaded; when they differ from the parent's, the file is kept unread (`external_unguarded`; security N-new-4).
Tests: `tests/artifacts/test_f4_guard_once.py` (the same index and words with no decode in the parent; the external
mismatch; a malformed summary refused).

# ADR-073 The form planner: deciding the form of a result before anything is made, and saying why

Status: built, **not called by anything** (Wave O-0, lane C). No setting, no schema change, no stored state. A pure
function (`artifacts/forms.py`) and an owner command (`nsf form plan`). The answer path's use of it (`output_forms`
off/offer/auto) and learning its weights from outcomes are later waves.

## Context

Before OMNIMIND every answer was a list of sentences: nothing chose the form of a result (audit A2, "Answer form
selection: Unsupported"). The directive (§7) asks for the opposite habit: decide whether to explain, tabulate, chart,
diagram, step through, simulate, sound out or build, or combine two, and be able to say why. Its two failures are
equal and opposite and both are measured: too poor (paragraphs where a picture or a table carries what the words
cannot) and too much (a production where a sentence serves). The examination (lane ZF) contains request pairs with
the same words and different right answers, so the planner may not be a list of cue words.

## Decision

`forms.plan(request, content, context, adjustments=None) -> FormPlan`, deterministic, no model.

- **Evidence and its strength.** The content's shape (`ContentShape`) is the strong evidence: each kind gives the
  content's own purposes (a series in time: see change; categories: compare; a network: relation; a model with inputs:
  try what-if; steps: follow a process; a solid: look at it ...), weight 1.0 shared among its kinds (0.5 for a scalar,
  records or text, which say little about purpose). The words are weak evidence: a cue gives its purpose weight 0.5
  (1.5 for hearing, 1.0 for keeping a copy, 0.75 for what-if: these name a sense or an outcome, not a topic); a
  purpose the content cannot serve is dropped and noted. Strict phrases name a form ("as a table", "make a line
  chart", "plot it", "read it aloud"); a definite article names content ("in the table" is not a request for one);
  "no chart" refuses all pictures; wishes for a short answer ("just tell me", "summarise"), a full one ("show me",
  "in detail") and exact values ("the exact figures") are read.
- **Forms** are a registry (`FORMS`, `register_form`): prose, spoken summary, table, structured document, data file,
  line / bar / scatter / histogram / heat map / small-multiples chart, timeline, node-link diagram, tree diagram, flow
  of steps, step-through, explorable model, animation, sonification, tone, waveform-and-spectrum view, 3D viewer,
  surface view, picture, animated picture, and every combination of a non-text form with a second form. Each form
  states the content kinds it can show (a fit), the units it carries without loss (prose about 7 values, 8 steps or
  3,000 characters; a spoken summary 3 values; a table 20,000 cells in pages of one screen; a line chart 6 series by
  line style and 2 points per pixel; a bar chart a bar per 12 px and 4 patterns; a node-link diagram about 150 nodes;
  a flow 20 steps; a sonification 120 tones of 2 voices, the 30-second attention bound), and beyond capacity a floor
  (what a downsampled or aggregated form still shows) plus the share that fits. Its media, precision, interactivity,
  base effort, cost class, accessible fallback and generator name (from `make.catalog()`) are declared with it.
- **Criteria**, each into [0, 1] by a stated rule: clarity (the purpose mix's fit, `PURPOSE_FIT`; a combination
  serves each purpose with its better form; a predicted problem costs no score: what it loses is counted in carried
  information (the mean over the content's kinds of fit x coverage; "records" is ignored beside a more specific
  kind), precision (1 - need x (1 - the form's precision); the need comes from the purposes and rises to 0.8 when
  exact values are asked for), interactivity fit, effort for the person (base effort plus pages, length, duration,
  and for words every value or step they must state), feasibility, accessibility, cost (shares of the time and
  byte budgets). Weights: clarity 0.30, carried 0.26, effort 0.12, precision 0.10, interactivity 0.08, cost 0.08,
  accessibility 0.06, feasibility 0 (it is a hard constraint).
- **Hard constraints first**: the device must show every medium of the form (console and Pocket everything; voice
  speech and sound; the command line and agents text and files); voice only; a screen reader admits a picture only
  with the text that goes with it; reduced motion removes moving forms; a form with no available generator, or that
  carries nothing of the content, is removed; budget; forms refused in words or by a preference of -1; a data file
  only when keeping a copy is a purpose or it is named; the pre-production check rejects a form when the form it
  would switch to is admitted (a line chart of 19+ series for small multiples), and otherwise adapts it.
- **Rules over the totals**, in order: an explicit form wins when feasible (the best member of a family named, such
  as "chart"); when not, the nearest admitted form in kind (`difference`) and the sentence says why. A scalar or a
  sentence's worth (at most 3 values, or 600 characters) stays words, unless the purpose is to hear a value and a
  tone can be made. A wish for a short answer is words. When hearing is the main purpose, the best form that is
  heard. Words that cover less than half of a kind of the content are not chosen while any other form is admitted.
  The simplest form within 0.03 of the best wins. A non-text form is chosen unasked only when the best beats words
  by 0.08 (0.03 after "show me"). A combination is admitted only when its first form carries at least half alone,
  the second adds 0.10 of carried information or (where exact values matter) 0.3 of precision, and the first adds
  something to the second.
- **decided_by** compares three runs: the content alone (no words, no context), with the words, with everything. An
  explicit form decides when named; otherwise the first evidence that changed the choice ("context", then "words",
  else "content"). The one sentence names it ("A line chart, because there are 365 values in time order and the
  question is how it changed; a sentence could carry only about 7 of them.").
- **Divergence and convergence** (`alternatives(plan, n)`): up to n admitted candidates, the choice first, each at
  least 0.4 apart in kind from those taken (media 0.35, family 0.35, encoding 0.15, interactivity 0.15), so two
  charts, a timeline and a line chart, or a tree and a node-link diagram never count as different.
- **Pre-production check** (`foresee(form, shape, context)`): predicted problems from counts (more series than line
  styles, more bars than fit the width, label overlap from typical label lengths, a sound past the attention bound,
  a table beyond one screen, points per pixel, nodes past readability ...) and estimated seconds and bytes, all
  labelled "estimate". Wave O-1 compares them with what validators find.
- **Learning seam**: `adjustments` maps (content kind, purpose, device), "*" allowed, to criterion weight shifts,
  at most 256 entries, each criterion's total shift clamped to +-0.10, renormalised; feasibility is never adjustable;
  `None` or `{}` is the fixed default. Nothing stores or updates it in this wave.

## What it cannot know

Taste; the person's history beyond the preferences handed to it; whether the content is right; how a made form will
really look (the estimates are arithmetic, not renders); languages other than English in its cue words (other words
are simply not read: the content still decides). It decides form only, never truth: a plan is made by the system,
labelled `plan: made by the system, not evidence`, and must never be cited or stored on the evidence side (ADR-049,
ADR-071).

## Consequences

- Nothing existing calls it: every existing output is byte-identical. Rollback is deleting the module, its command
  module line in `cli.py` and its tests.
- On this host today `make.catalog()` is empty until lanes G1/G2 merge, so a real plan chooses words and says
  "nothing here can make a line chart yet"; `nsf form plan --assume-available` shows the choice once they exist.
- Choices it makes that are matters of judgment, recorded so they can be argued with: on a voice device a long
  series is sonified rather than summarised in three spoken values (words that lose most of a series are not chosen
  while a sound that carries it is admitted); five categories to compare are a bar chart, three are a sentence;
  steps up to eight are words, more are a flow.
- Monotonicity (more data never moves the choice toward words) is tested on seeded random shapes at 8 sizes; the
  rules above were chosen so that it holds by construction for the words-lost rule, and measured elsewhere
  (`docs/quality/evidence/omnimind_c.json`). It is a measured property, not a proof.

## ADR-073, addendum: rule changes after the development cases

The main session scored commit `8d84f29` blind on the 133 development cases (good 65, good-or-fine 107, bad 26:
too poor 6, too much 15, unfit 5), then gave lane C the development kit (never the held-out cases). Each failure was
read as a statement about a rule; no rule names a case's words. Development after the changes: good 113,
good-or-fine 133, bad 0 (the shape-only reference: good 61, bad 26). These numbers were made by reading the cases
and are therefore optimistic; the held-out run (the main session's) is the measure.

- **The size of the answer** is read from the question's grammar (`answer_class`): a yes-or-no question (not a polite
  "can you ..." request), an extreme ("the most", "-est" adjectives), a count ("how many"), one time, person or
  place ("when did", "who", "where is"), one measurement ("how long is"), or a typical value is answered by a few
  values picked out of the content, so in words, however large the content, unless the words ask for the whole
  ("each", "over time", "show me", "how did ... change"). The largest single cause of "too much" was a big content
  behind a small question.
- **A sentence's worth** is at most 4 items and 6 values, never a picture, sound, solid, surface or process.
- **Words and rows carry only measurements** (0.3) of a picture, sound, solid or surface, whatever the counts.
- **Data heard as tones** (sonification, tone) only when hearing is a purpose or it is named: on a voice device a
  series is spoken. (This reverses the judgment call above: pitch without values or dates is too poor.)
- **Cues removed**: "summarise" asks for no less, "figures" for no extra precision.
- **Explicit forms**: a chart of a few values, named, is honoured ("one bar, their call"); an infeasible one is
  replaced by the admitted form with the best total less 0.3 x its difference in kind.
- **Preferences** are followed when the preferred form is admitted.
- **Budget**: a chart (envelope, keeps 0.6) or a table (rows that fit, keeps 0.3) over the byte budget is cut down
  instead of removed, when at least 50 points or cells fit.
- **Screen reader**: any text form may accompany a picture; a table beyond one screen scores 0.3 on accessibility
  (read cell by cell); with stated needs accessibility weighs three times as much.
- **Combinations**: only words add carried information to a picture (on kinds it shows poorly); rows add precision.
- **The caption rule**: a picture, sound or model chosen unasked comes with a sentence on what it shows. It moved 6
  cases up and 2 down (an explorable model and a 3D viewer the examiner preferred alone).
- **New capability**: a map form (`map.points`, not built: infeasible on today's catalog, plannable), purposes
  "decide" and "understand", the accessibility need "no_sound"; code is read to learn how it works and is stepped
  through only when it runs in steps; a bare hierarchy is outlined by a document at half; an agent keeps data (a
  file costs it no effort); a picture may be a rendered view of a solid; "the full picture" is an idiom, so a general
  picture word names a picture only with "a".

Monotonicity still holds by measurement: 0 returns to words in 22,220 checks on 3 x 2000 seeded shapes.

## ADR-073, addendum 2: after the held-out run (final)

The main session's one held-out run of `c5d3230` (138 cases): good 0.659, good-or-fine 0.920, bad 0.080 including
ONE hard-constraint violation; development had been 0.850, so the last round overfitted (a gap of 0.19); request
pairs 3/18 (the shape-only table 8/18): reading the words did not help. This round, strictly limited:

- **Hard constraints by construction.** Every form declares a cost floor (seconds, bytes, bytes per value of the
  content: `COST_FLOORS`, public facts about what any generator of it needs; speech is audio, a table holds every
  value, a moving picture has frames). Estimates never fall below the floor, admission checks it, and a final gate
  (`fits`) re-checks every answer, whatever rule chose it, against the media shown and the summed floors; when it
  fails, the best admitted candidate that fits, else no form. A table is no longer cut down to fit (it would break
  its floor). A surface view needs interaction (it is turned). Budgets of 0 are accepted. A random search of the
  benchmark's own rule through the driver found the first violation of `c5d3230` after 11 views (1,140 in 5,000:
  mostly a spoken summary over a small budget, its cost counted as text instead of audio); after the change 0 in
  20,000 views on 4 seeds.
- **Unknown purposes** are any word: one not in PURPOSES is noted and not used (no error).
- **Rules kept or deleted** (development good 112 -> 107 of 133 after the deletions; bad 0):
  general and kept: the answer size from the question's grammar; words carry only measurements of pictures and
  sounds; tones only when hearing is a purpose; a named chart of a few values is honoured; preferences followed;
  charts cut to fit a budget; screen-reader companions and long tables; only words add carried information to a
  picture; the map form, decide/understand, no_sound; code is read to learn, stepped only when it runs in steps;
  characters fall back to items; agents keep data; prepositions before a determiner name content; a picture may
  render a solid; the cost floors and the gate. Kept, numbers chosen while reading the cases: a sentence's worth of
  4 items and 6 values, accessibility x3, substitute weight 0.3, stepping/flow/node-link fits for code, a table's
  fit for places 0.4.
  deleted as suspected fitting or as word reading that cannot separate request pairs: all topic purpose cues
  (only hearing and keeping a copy remain, which name a sense or an outcome); the richness wish ("show me");
  the caption rule (adopted from the development sets' statistics, and against this ADR's own combination rule);
  the "full picture" idiom rule (one case); the process exclusion from a sentence's worth (one case, no effect);
  the document-outline rule (one case, no effect).
- **Still words-driven, and a known risk on request pairs:** the answer-size rule reads only the words, so when the
  shared words of a pair trigger it, both members get words and at most one can be right. It is kept because it is
  grammar, not topic, and removing it on development turned 14 good cases into too-much or fine; the held-out pair
  result may be partly its doing, and nothing here can show whether.

## ADR-073, record: the planner's one held-out run and its verdict (as the main session's handoff states them)

The rule, written BEFORE the run (2026-11-26 16:05 EST; fields of `forms.score(..., "held_out")`). References on
held-out: shape_only good 0.500 / good-or-fine 0.804; always-prose good 0.442 / good-or-fine 0.739; the second
reader's first choice good 0.877.
1. "Beats the references" iff planner good.share >= 0.600 (shape_only + 0.10) AND bad.share <= shape_only's
   bad.share AND bad.too_much.k <= shape_only's too_much.k AND hard_constraints_violated.k == 0.
2. "Overfit to development" iff development good.share - held-out good.share > 0.15; reported whatever (1) says.
3. "Learned from the words" iff on the slice cue == "words" the planner's good_share exceeds shape_only's by >= 0.15
   AND the pairs and twins both-good shares exceed shape_only's.
One run, by the main session, at c5d3230 + omni-zf's cases; no retuning on held-out after it; a later planner version
gets a NEW held-out only from the withheld lane.

THE ONE HELD-OUT RUN (16:10; c5d3230, in a throwaway worktree omni-blind = c5d3230 + omni-zf):
- held-out (138): planner good 91 (0.659), good-or-fine 0.920, bad 0.080 (too poor 4, too much 5, unfit 1,
  violation 1); explicit feasible honoured 10/11, infeasible handled 4/5; cue slices good: content 57/81, words
  16/34, conflict 4/7, explicit 14/16; pairs both good 3/18, twins 2/10.
- shape_only: good 0.500, good-or-fine 0.804, bad 0.196 (too much 20), explicit 3/11; words 14/34; pairs 8/18,
  twins 0/10. Today (always prose): good 0.442, good-or-fine 0.739, bad 0.261 (too poor 28).
- development (133): planner good 0.850, good-or-fine 1.000, bad 0.

Verdict by the rule written before the run: (1) "beats the references": NO: good >= 0.600 yes, bad <= reference
yes, too much <= reference yes, BUT hard_constraints_violated = 1 (must be 0). (2) "overfit to development": YES
(0.850 - 0.659 = 0.190 > 0.15). (3) "learned from the words": NO (words slice 0.471 vs 0.412: +0.059 < 0.15;
request pairs 3/18 against the shape table's 8/18).
Honest reading: better than always-prose and the shape table on good (+0.22, +0.16) and on wrong choices (0.08 vs
0.26 / 0.20; "too much" 5 vs 20), honours explicit requests; but one hard-constraint violation, a development-to-
held-out gap of 0.19, and no evidence that it reads the request's words (pairs worse than the table). Unmapped
held-out purposes: 3 names the planner does not know (passed as None).
After the run (addendum 2 above), the frozen planner 4388f4d is judged once more only on the WITHHELD forms cases
(lane ZW). On the integrated tree it is a subject of the forms family (`neuroscifi.acceptance.omni.subject:
choose_form`, the main session's name mapping); its development score there is good 107/133, good-or-fine 133,
bad 0, hard-constraint violations 0 (`docs/quality/evidence/omnimind_int_development.json`). The second reader's
labels and agreement are `docs/quality/evidence/omnimind_forms_second_reader.json` (both readers are models of one
family, not people).

## ADR-073, addition (2026-11-27, documentation lane 2, after the measurement review's L2 and P1): where the references beat the planner on held-out

The text above stays as written. Two facts of the one held-out run (`docs/quality/evidence/omnimind_heldout/final_c5d3230.json`,
the `slices` and `pairs` fields) were left out of it:

| held-out slice (138 cases) | the planner (`c5d3230`) | always-prose (today's system) | the shape-only table |
|---|---:|---:|---:|
| the words decide the form (`cue == "words"`) | 16 of 34 good | **17 of 34** | 14 of 34 |
| the words and the content conflict (`cue == "conflict"`) | 4 of 7 | **7 of 7** | 1 of 7 |
| request pairs, both members good | 3 of 18 | 0 of 18 | **8 of 18** |
| twins, both members good | **2 of 10** | 0 of 10 | 0 of 10 |

So on the cases where the request's words, not the content, decide the right form, the planner did not do better than
answering every request in sentences, and on request pairs (the same words, different right answers) the table that
reads only the content's shape did better than the planner. Nothing here is evidence that the planner reads the
request's words. The planner's better overall figure (good 0.659 against 0.442 and 0.500) comes from the content
slice (57 of 81 against 35 and 49) and from explicit requests (14 of 16 against 2 and 5).

**P1, a sentence the planner says.** When the context decided, the planner's reason ends "...; it is the best form this
situation allows." (`artifacts/forms.py:2048`). Nothing measures that the form is the best: the sentence overstates.
The planner is frozen for the withheld forms look, and changing a string changes the frozen file (its examination
commit), though not a choice. The plan: leave it unchanged until the withheld forms look is taken, then reword it to
say what was measured ("the form the planner ranks first among those this situation admits"), in a commit of its own
that states it changes no choice.

## ADR-073, addition (2026-11-27, documentation lane 2): the frozen planner's withheld look

Taken once by the main session on `55f89be` (the look rule and the driver pins committed there), through
`choose_form`, with form learning off, on lane ZW's 150 withheld forms cases (`docs/quality/evidence/omnimind_looks/`,
`summary.json`). The earlier text above stays as written.

| subject | good | good or fine | bad | words slice good | pairs both good | twins both good |
|---|---:|---:|---|---|---|---|
| the planner `4388f4d` | 0.687 | 0.927 | 0.073 (too poor 3, too much 4, unfit 4); 0 violations | 35 of 52 | 20 of 40 | 11 of 25 |
| shape-only table | 0.480 | 0.773 | 0.227 (too much 22) | 18 of 52 | 14 of 40 | 0 of 25 |
| always prose | 0.440 | 0.820 | 0.180 (too poor 21) | 27 of 52 | | |

Verdict by the committed rule: **supported on unseen cases** (good 0.687 >= 0.480 + 0.10; 0 violations; bad and too
much below the shape-only table's); explicit forms honoured 6 of 7; no unmapped name. **"Reads the request's words"
holds on these cases** (words slice 0.673 against 0.346 + 0.15 and 0.519; pairs 20 against 14), where on held-out the
tuned planner `c5d3230` showed no evidence of it, before the fitted rules were deleted. Caveats: one model-written
examiner's labels; no second reader on these cases; about 30 of 150 close calls by the examiner's own count; the
oracle control `first_good` could not be run through `final`. The P1 sentence ("the best form this situation allows")
may now be reworded in its own commit that changes no choice. Nothing of this reaches the answer path.

## ADR-073, correction (2026-11-27, the main session's, after the measurement review's third pass, finding 2)

The withheld-look addition above stays as written. By the letter of the committed rule a control that was not run
voids that family's look, and two controls of the forms and learn looks were not run: the forms oracle `first_good`
(`scripts/bench_omni_forms.py` refuses it as a `final` subject, although the committed rule said it could run) and
"every reference run twice gives identical figures"; the statement that the oracle's absence was "stated before the
product looks" cannot be verified (a refused `final` writes no ledger line). The verdict is therefore: **VOID by the
rule (two controls were not run); the figures are reported as measured and establish nothing under the rule.** The
figures above are kept exactly as measured.

# ADR-074 Things the system makes: specifications instead of generated markup, a reading contract, and checks that never ask the maker

Status: built (OMNIMIND Wave O-0, lane G1: pictures, documents and data files; lane G2 appends its section below).
No schema change, no setting: nothing runs unless `make.make` or `check.check` is called, and nothing existing calls
them yet. Rollback: do not import `artifacts/make/_g1.py` and `artifacts/check/_g1.py` (or revert the lane's commits);
nothing else depends on them.

## Context

The answer path produces sentences. DESIGN §6 of OMNIMIND asks for pictures, documents and data files, and the
directive (§8.3, §8.4, §11, §16) for quality that is checked by something other than the maker, with a broad attack
surface kept narrow. The precedent is the Presence scene specification (`presence/scene_spec.py`): a typed, bounded,
versioned description validated before use, never markup or code from outside.

## Decision

**1. A specification, never markup.** Every made thing starts as a `spec.Spec` (form, title, description, data,
options, sources, made_by) whose `data` and `options` are checked against the form's JSON schema
(`inference/jsonschema.py`) before a generator sees them. No string in a spec is interpreted: titles, labels, names,
addresses and code are text, escaped on output (XML/HTML escaping in SVG and HTML; Markdown escaping that drops
leading white space and escapes inline markers and line-start markers; CSV quoting, and a one-apostrophe formula
guard only when `options.formula_guard` asks for it, since strings are otherwise written exactly). The spec is the artifact's editable source and is embedded in made SVG once, as JSON in `<metadata>`.
Form names (dotted, as the brief names them; `spec.FORM_NAME` allows one dot): `chart.line`, `chart.bar` (grouped,
stacked), `chart.scatter`, `chart.histogram`, `chart.heatmap`, `chart.small_multiples`, `timeline`, `graph.nodelink`,
`graph.tree`, `flow.steps`, `table.html`, `document.html`, `document.md`, `data.csv`, `data.json`, `animation.svg`.

**2. The reading contract** (what a reader, human or program, can rely on to recover the data from the picture
alone, from geometry and tick labels, never from an echo of the input). The benchmark examiner's reading rules for
made artifacts are taken as the contract wherever DESIGN §6 leaves a point open (diagrams, timelines, the palette, CSV):
- Charts: one `<g class="plot">` holds the marks (small multiples: one per `<g class="panel" data-name>`; animation:
  one per `<g class="frame" data-label>`); each axis is `<g class="axis x|y">` (heatmap ramp: `axis z`, ticks with a
  `rect.swatch` whose gray is the value's) holding `<g class="tick" transform="translate(X,Y)">` with a `<text>` that
  is a plain decimal number, an ISO 8601 date or time ("2026-03-01", "2026-03-01T06:00Z"), or a category label (always
  the full label: a reader reads the category from the tick's text, so long labels rotate and the picture grows; only
  `options.abbreviate`, asked for explicitly, cuts them, with the full label in a `<title>` child); a continuous axis holds a `<line class="domain">` along the
  plot. Marks: `<polyline class="series">` (lines), `<circle class="mark">` (points, timeline events; the circle's
  centre IS the value, other marker shapes are drawn around it as `glyph`), `<rect class="mark">` (bars from their
  baseline; stacked segments from the running total; histogram bins `[left, right)`, the last closed; heatmap cells),
  each series inside `<g class="series" data-name>`. Missing values draw nothing.
- Diagrams: a node is `<g class="node" transform="translate(cx,cy)">`; its label is its `<text>` (the full label,
  never cut: the node grows); its position is the centre of the first circle, ellipse or rect inside it, which the
  generator centres on the group's origin (a decision diamond is a polygon, so its position is the origin itself). An
  edge is an element of class `edge` (the generator draws a `<polyline class="edge">`; a reader also takes `line` and
  `path` of M/L/H/V/C/Q commands) running from the source node's centre to the target node's centre, drawn under the
  nodes, so each end attaches to the nearest node without doubt; its group `<g class="link">` holds the arrowhead
  `<path class="arrow">` (at the target's outline, when directed) and the `<text class="edge-label">`. Edge kinds by
  dash, listed as `<g class="key edge-kind" data-name>`; node kinds as `<g class="key node-kind">`. The default
  (untyped) kind is drawn plainly and has no legend entry; with every edge untyped there is no edge legend. An
  outline (`graph.tree`) reads depth-first from the node no edge points to, siblings by position across the
  direction the tree grows; the tidy layout places siblings in the source's order, so the outline reads in it.
- Timelines: read as a chart: an x axis of ISO 8601 dates (dates and times for short ranges; the end labels are kept
  on the canvas), lanes as the y axis's category ticks, one `<circle class="mark">` per event; spans are
  `<rect class="mark">` below the lane line (both x edges carry the start and the end).
- Documents: one `<h1>` (the title), sections from h2 without skipped levels, an element of class `made-by` saying
  "Made by NeuroSciFi" and "not evidence" (Markdown: a quoted line), a "What this is based on" section, figures as
  inline SVG with a `<figcaption>`, tables with a caption and scoped headers ("Name (unit)"), references as links to
  ids of the same document only; no script, no external reference (a CSP meta says so too).
- Data files: the dialects stated in `make/datafiles.py` ("neuroscifi.csv/1", "neuroscifi.table/1"); the CSV header
  is the column names exactly (units are in the JSON file and the HTML table) and every string is written exactly.

**3. Make and check are independent.** `artifacts/make/` turns a validated spec into bytes; `artifacts/check/`
re-reads bytes with its own readers: a bounded expat SVG parser (no DTD, entity or processing instruction; bytes,
elements and depth bounded while parsing), an HTML tree reader over `html.parser`, a Markdown line reader, an RFC 4180
reader that keeps quoting, a JSON reader refusing duplicate keys and NaN. No module under `check/` imports from
`make/` (a test parses every check module's imports); checks are written from the formats and this contract, with
their own constants (the text width estimate, tolerances, the colour resolution). With a spec they measure **carried
information**: each axis is fitted from its ticks (linear, log10, ISO time; categories by position when the form says
so, because "08" looks numeric), every mark is mapped back to values, and the share of source values recovered
within the stated tolerance (0.5 % of an axis's tick span; heatmap 1 % of the ramp; tables and data files exactly, or
to stated decimals) is reported with every mark that maps to no source value. `Verdict.ok` is decided by technical
findings: safety, recovery, legibility where it destroys reading (substantial text overlap, text off the canvas,
marks outside the plot, look-alike series, contrast below 4.5:1 for text and 3:1 for marks in light AND dark), the
palette, title and description. Small overlaps, crowded ticks and more points than pixels are style findings.

**4. Determinism.** The same spec gives the same bytes in any process on any host: no time, no random id (ids are a
hash of the spec), fixed number formatting, layouts by stated rules (layered: longest-path layers, barycentre
ordering with input-order ties; force: framed Fruchterman-Reingold from a circle, 300 iterations, sums taken in a
fixed order, positions rounded each step; tree: leaves in depth-first order). Golden digests of one spec per form are
a test (recorded on aarch64, Python 3.12; another process with another hash seed must agree).

**5. The palette rule.** Gray on `currentColor`, with CSS variables for light and dark (`prefers-color-scheme`);
series told apart by dash, marker shape and fill pattern (six styles; more series is a technical finding whose repair
is small multiples); hue only for marks the spec flags `warning` (amber) or `danger` (red), only on elements carrying,
or inside, the class `warn` or `danger`, and on no more marks than the spec flags values (finding
`hue_on_flagged_only`); the two hue variables are defined only in style rules whose selectors name those classes
(`#id .warn{--nsf-warn:…}`), so a hue cannot resolve anywhere else; grays have exactly equal channels; never green
(a check of its own). Heatmaps encode values in gray levels with a swatch
legend and print values in black or white, whichever contrasts more.

**6. Bounded repair.** `make/repair.py`: named rules from failed findings to changes of options or form (rotate, then a
wider picture: labels are never cut by a repair; a larger canvas; thinner ticks; small multiples; min-max aggregation stated in the description; bars back
to zero), recorded in `options.history`, at most three rounds, never a change of the data. No model takes part.

## What is not made, and why

- Raster images, sound, solids and the interactive runtime: lane G2 (below).
- Video: not in Wave O-0 (DESIGN §8); animation is declarative animated SVG with a still last frame for reduced motion.
- Typeset mathematics (equations are shown as their source text), maps, and anything needing a font file, the network
  or a browser to be valid.
- No hue beyond the two flags, no script in anything G1 makes, no link out of a made document (addresses are text).

## Evidence

`docs/quality/evidence/omnimind_g1.json` (`scripts/omni_g1_evidence.py`): five specs per form, 80 of 80 pass their
independent check, carried information 1.0 on every form, 482 of 482 deliberately wrong artifacts caught (mutations
written by this lane, stated as such in the file, with what its first run found, and what the run after the
reading-contract alignment found: a checker defect in reading the growth direction of wide trees, fixed).
Tests: `tests/artifacts/test_g1_*.py`.

## What stays open

- The text width model is an estimate: a font far wider than common sans faces can still overlap; the check uses its
  own narrower estimate and would not see that either. A rendered-pixel check (Chromium, optional) is not built.
- Golden digests are recorded on aarch64 only; x86_64 is **unverified**.
- G1's validators answer for G1's forms; for bytes of another form with a spec they give no verdict; without a spec
  they judge any SVG, HTML, Markdown, CSV or JSON by G1's rules (a script in HTML fails), which G2's interactive
  documents must be told apart from at the merge.
- `make.repair` is the module `make/repair.py`; DESIGN names a function `make.repair(spec, verdict)`: the registry
  should re-export `repair` at the merge.
- Points of the examiner's reading that no generator can settle alone, to be ruled on: a stacked bar segment's
  "edge away from zero" is the running total, not the segment's value (the segment's value is its height); small
  multiples and animations hold one `<g class="plot">` per panel or frame, not one per picture; a node's position at
  "the first rect" is taken as the rect's centre (a reader taking its corner would be off by half the node's size);
  heatmap cells are `rect.mark` whose value is their gray, not an edge.

## Consequences

Anything made is checked by code that never asked the maker; a chart either gives back its numbers or says how many
it lost. Specs stay small, typed and editable; nothing a model writes is ever rendered as markup.

## ADR-074, lane G2's section: sound, solids, raster images and explorable models
**Decision.** Lane G2's forms follow the same rule as G1's: a typed spec, a fixed generator, an independent check
that re-reads the bytes. Each form states a reading contract the check re-derives from the spec alone:
- *Sound*: 16-bit PCM WAV; a series is equal-length tones, pitch linear in the value between two stated frequencies
  over a stated range (default: the series' extremes), optional reference tones at the axis ends, a missing value a
  rest; fades and headroom stated; a listening guide in words in the file. The check reads the pitch of every tone by
  FFT and maps it back (tolerance 1 % of the frequency span).
- *Solids*: binary STL or OBJ, outward normals, the unit written in the file, watertight where the form is a solid;
  the tessellation is part of the contract (revolve rings at 2*pi*j/n from +x; grid cells split along a stated
  diagonal), so the check can compute the analytic volume of the faceted solid exactly. Impossible geometry is
  refused, never repaired.
- *Raster*: whole square cells, a linear gray ramp over a stated range, transparency for missing values, an amber
  outline as the only hue on flagged cells; the scale in words in iTXt because nothing here can draw text.
- *Explorable*: one self-contained document whose only script is the fixed runtime and whose only style is the fixed
  stylesheet, both admitted by hash in a `default-src 'none'` policy; the spec is data; the runtime parses a small
  expression language into a tree (no eval), and the same language in Python computes the no-script fallback and
  the check's expectations; a test proves the two implementations agree. The same runtime file mounts into a host
  element under a first-party policy (Wave O-1) with no frame and no inline code.
**Media types.** `audio/wav`, `model/stl`, `model/obj`, `image/png`, `image/apng`, and a vendor type
`application/vnd.neuroscifi.explorable+html` so that the plain-document validator (no script allowed) and the
explorable validator (exactly one pinned script required) never judge each other's documents.
**Determinism.** Same spec, same bytes: no time, no randomness; the sine is built from IEEE basic operations; PNG uses
fixed zlib settings (a different zlib implementation may produce other valid bytes).
**Repair.** Named and bounded: a sonified series over its duration bound is resampled by bucket means with the rule
written into the description and `options.history`; nothing else is repaired (a mesh that cannot be watertight is
refused).
**Not made, and why.** GLB (STL/OBJ suffice for now); video (DESIGN §8); text drawn into pixels (no font); browser
rendering on the default path (the Chromium run is an explicit, optional check of the system's own output).
**Consequences.** Made artifacts are labelled as made by the system in every file and are never evidence; checks
never import generators (enforced by a test); the runtime and stylesheet hashes are constants the check knows, so
any change to either requires updating the constants (a test fails otherwise).

## ADR-074, fix lane F4: the check sees only what a person would see

The measurement review's second pass (R2-1, R2-2) showed product-made charts that the check passed although a person
could not read them: the plot hidden by `visibility`, a `<style>` rule (`display:none`, `opacity:0`), a zero-size clip,
tick text at font size zero, scatter circles without a radius, an opaque rectangle painted over the plot, a root of
zero width. `check/visible.py` (written from the SVG and CSS rules, not from the benchmark's reader) adds the technical
finding `visible_to_a_person` to every SVG check: the plot, each mark and series, each axis and each tick's text must
be displayed, visible, not fully transparent, not clipped to nothing, not painted only in the background's colour or
not at all (light and dark schemes, CSS custom properties and `currentColor` resolved), inside the canvas, and not
covered by a later opaque shape; the root must have an area; a hiding style rule this check cannot match is itself a
finding. An animated picture's frame counts as seen when some keyframe shows it. Tests:
`tests/artifacts/test_f4_visible.py` (16 hidings on line, bar and scatter fail; the untouched charts pass); the
generators' golden outputs and lane G1's and G2's evidence scripts give the same results as before.

# ADR-075 The OMNIMIND benchmark: an examination written before the mechanisms (lane Z's section)

Status: built and recorded (lane Z, from `omnimind` = main `8f68beb`). No schema change, no setting, no product code
touched; the benchmark lives in `src/neuroscifi/acceptance/omni/` and `scripts/bench_omni.py`. Lane ZW/ZF appends
its own section for the withheld split. Full description: `docs/quality/OMNIMIND_BENCHMARK.md`.

## Context

OMNIMIND adds file intake, detection, decoders, a form planner, generators and validators (DESIGN.md). The Phase I
audits found that today's system takes in documents only by URL and makes nothing but sentences. The directive
(§11, §14) asks for reproducible baseline and post-implementation measurements, independent validators and withheld
sets, and forbids self-grading. The benchmark must exist and be frozen before the mechanisms, so that no lane can
shape the examination to its answers.

## Decision

- **Truth by construction.** Every file is assembled by the benchmark's own encoders (`enc.py`) from values the
  family's generator chose; the truths are those values. Compression and containers (deflate stored/fixed/dynamic,
  zlib, gzip, zip, zstd frames) are written out by hand so that bytes, and the frozen hashes, do not depend on the
  host's zlib; one dynamic-Huffman block shape gives ~1000:1 bombs that are small on disk.
- **Questions are measurements, scoring is comparison.** A fixed vocabulary (`subject.MEASURES`) that a thin driver
  reads off a representation; exact comparison within a stated tolerance. No model, no judgment.
- **Three outcomes plus failure, fabrication separate.** Right, abstained, wrong (fabrication, never averaged away),
  and failed (crash, hang, memory, escape, unreadable, unsafe, nondeterministic). Every summary states its
  abstention floor (what "cannot" to everything scores).
- **Made artifacts are read, not echoed.** The benchmark's readers recover values from geometry and tick labels,
  pitches, vertices, pixels and cells (DESIGN §6's reading contract); `<metadata>` is never read. Carried
  information is the share of source values recovered within tolerance.
- **Hostile inputs run one process per task** with an address-space cap, traced peak memory, a kill timer and a
  check of the filesystem afterwards, so a crash or a hang is a result.
- **Independence.** Generators and readers import no product code (a test checks the import graph); only
  `subject.py`, the thin driver, imports product modules, lazily. Generators are checked by a test-only oracle built
  on the standard library and parsers written in the tests; readers by hand-made right and deliberately wrong
  references; the made judge by a reference maker and eight deliberate flaws; the driver by a stand-in package
  written from DESIGN §2.
- **Splits.** Development and held-out are separately written case tables with disjoint seed ranges, frozen by
  `cases.py`'s SHA-256 and per-family task digests pinned in the tests. The withheld split (seeds 9100-9599) is
  another lane's, never opened by anyone else, looked at once per mechanism after a committed pass rule.

## Alternatives rejected

- A model (or the generator) judging its own output: forbidden (directive §11, COMMON "No self-grading").
- Validators that read data echoed into the artifact (attributes on marks, `<metadata>`): recovery would be an echo.
- `zlib.compress`/`zipfile` for the encoders: the bytes would change with the host's zlib and the freeze would fail
  on another machine; hostile shapes (overlapping entries, lying sizes, traversal names) need a hand-written writer.
- Running hostile tasks in the harness's own process: one crash or hang would end the run instead of being scored.
- One split, or two splits drawn from one table: a mechanism fitted to the development files would not show a gap.

## Consequences

- The baseline (`docs/quality/evidence/omnimind_baseline.json`, at `23b5e50`): today's system is right on 55 of 524
  development and 55 of 528 held-out tasks, 52 of which per split are the abstention floor; it makes nothing,
  identifies nothing, crashes on an `.npy` header declaring terabytes and answers about a PDF that is also a ZIP.
  (Correction, 2026-11-27, documentation lane 2, the earlier text kept: "52 of which per split are the abstention
  floor" is wrong. Of today's 55 per split, 25 are real intake answers and 30 are right abstentions (20 honest and 9
  unknown "cannot", 1 hostile refusal; the baseline file). 52 is the floor itself: what a subject that refuses
  everything scores; one that says "cannot" to everything scores 29.)
- Points DESIGN.md leaves open are stated as the benchmark's reading, to be ruled on by the main session: the
  diagram and timeline reading, the `warn`/`danger` class for permitted hue, the sonification domain in the request,
  how an array, a JSON tree, an XLSX and a JSON record list may be represented, and the request-to-spec mapping
  (`subject._spec`, `FORM_NAMES`), which is the one place a generator lane adjusts the driver.
- A numpy upgrade that changed `default_rng` streams would fail the freeze test; that is to be reported, not
  re-pinned silently.

## ADR-075, lane ZF's section: the forms, cross and learn families

The OMNIMIND benchmark's second half (lane ZF) examines three capabilities before they exist.

**forms.** Is the chosen form of a result right? It has 271 hand-written cases in frozen development and held-out
splits. Each case has the examiner's good, fine, too-poor, too-much and unfit sets with a reason for each. Hard
constraints are decided from the context and must be violated zero times. Prose is the right answer in at least
40% of cases. To stop rules over request wording from passing, the tables hold 36 cue pairs and 19 twins, and the
words-only and words-blind statistics are stated.

**cross.** It asks questions that need two artifacts of different kinds. There are 72 generated pairs. In each pair,
the matching and non-matching twins differ in one value, so always "consistent" scores exactly 0.5, and today's
system scores "cannot".

**learn.** SIMULATED people with hidden preferences react to choices, and the share of choices they keep is measured
against a non-learner, a per-key majority learner and an oracle. It is reported with the gain needed to be visible
above the spread of seeds.

**Decisions.**
- The benchmark keeps its own form vocabulary and readers, and imports nothing from product code.
- Each table is committed and SHA-256-pinned before its scorer.
- A planner counts as learning from the words only if it beats "content shape only" on held-out. A learner counts
  as better only if it beats the per-key majority by the visible gain.

**Rejected alternatives.**
- Generating requests from templates or verb lists: the planner's author would learn the generator.
- A single blended score.
- Judging a chart by its embedded data.
- Calling the simulated learning results evidence of benefit to people.

**At integration.** The planner is the forms family's product subject (`choose_form` in the thin driver). No `relate`
subject exists for the cross family: no mechanism relates two artifacts yet, so the cross family's answer stays
"cannot". No learner exists for the learn family (learning form choices from outcomes is a later wave).

## ADR-075, lane ZW's section: the withheld examination (counts only)

Written by a lane that read no product code and no lane report of B1, B2, C, G1 or G2; nothing here reveals a case.
- Forms: 150 cases; prose or spoken good in 78 (52%), prose alone in 66 (44%); 40 cue pairs (80 cases) and 25 twins
  (50 cases); 51 budget or access cases, 42 of them where the shape-only reference's pick is a hard violation; 17
  cases with a purpose word in no earlier case (16 distinct words); 12 explicit requests (7 feasible, 5 infeasible,
  3 asking for less); all 18 content kinds; devices console 72, pocket 62, voice 5, cli 7, agent 4. About 30 close
  calls by the author's own count. Words per request: mean 11.29; cue-word purity at most 0.833; a words-only chooser
  is good on 48/150 (0.32), below always-prose (0.44).
- Lane Z's seven families: 172 cases (seeds 9101-9581), 652 tasks: intake 358, honest 55, unknown 111, compound 66,
  hostile 35 (27 new constructions of earlier classes and 8 of 7 classes neither earlier split has), made 16,
  transform 11. Abstention floor: honest 20, unknown 21, hostile 35.
- Cross: 39 pairs (78 cases), 4 pairs of each of the six earlier kinds and 5 of each of 3 new kinds of pairing.
  Learn: 6 SIMULATED people (seeds 9590-9599), none with an earlier person's full preference map.
- The look machinery: `scripts/bench_omni.py final` and `scripts/bench_omni_forms.py final` refuse a missing or blank
  note, an output inside the checkout, a dirty tree and a changed withheld file (SHA-256 pinned); the ledger line
  (`docs/quality/evidence/omnimind_final_uses.jsonl`) is written BEFORE anything is loaded or scored; output is
  summaries only; `run --split withheld` is refused; only `acceptance/omni/final.py` imports a withheld module.
- Machinery checks (references only; no product subject has looked): today on lane Z's families: intake 29 / 358
  right, 0 wrong; honest 20 / 55; unknown 21 / 111; compound 0 / 66; hostile 2 right, 28 abstained, 2 wrong, 3 failed
  of 35; made 0 / 16; transform 0 / 11. Forms: today good 66 (0.44), shape_only good 72 (0.48), richest 13 (0.087),
  random 20.8 (0.139); 0 hard-constraint violations for all four. Cross: today 0 / 78 answered. Learn: today late kept
  0.384 (sd 0.028).



# ADR-076 The production pipeline: from files and a request to a made, checked, stored result with a visible "why" (OMNIMIND Wave O-1, lane P)

**Status.** Accepted for Wave O-1 (lane P). No migration, no setting: everything runs only when the owner types
`nsf artifact make | remake` (or a caller calls `artifacts.produce.produce`).

**Context.** Wave O-0 left the parts unconnected: adapters decode, the frozen planner (ADR-073) decides a form,
generators make a spec into bytes and independent checks read the bytes back (ADR-074), the store keeps made artifacts
as never-evidence (ADR-071). Nothing went from "here are my files, this is what I want to know" to a kept result.

**Decision.** `artifacts/produce.py` runs Interpret -> Conceptualize -> Explore -> Choose -> Plan -> Generate -> Render
-> Evaluate -> Repair -> Converge -> Finalize, each a named function; what went in and came out of each is recorded in
a production record (`neuroscifi.production/1`, at most 14 KiB of JSON, labelled "made by the system, not evidence"),
kept in the made artifact's index (`index.production`, at most 16 KiB; `store.add_made(..., production=)`).
- *Interpret.* Every source is decoded again from its bytes under the instance's `Limits`. Not used as content, and
  said so in the record: a flagged artifact (its text looked like instructions to an AI), a refusal, a format nothing
  reads, a header-only file, a partial decode. Stated readings: an archive holding Python files is read as its package
  (the combined graph lane B1 builds); an archive or stream holding exactly one decoded file is read as that file; a
  JSON array of flat records is read as a table (the adapter's own `as_table`); several Python files given together
  are read as one package. A table whose columns the request names is read as those columns and its first column of
  times: the content planned for is what was asked about (a column the request does not name is not used, not even
  the rows' names: "calls for each who" names both; no model reads a request more finely here).
- *Conceptualize.* `forms.plan` decides (unchanged, called through its public API). `--form` takes a planner form or
  alias (the planner's explicit path: honoured when feasible, else its stated nearest form) or a generator form the
  planner has no form for (`solid.mesh`): that is made as named and the planner's own plan is recorded beside it.
  `forms.foresee` runs for each candidate before anything is made.
- *Proportion.* When the plan's form is words (prose or spoken), nothing is made and nothing is stored: the measured
  facts (`store.facts_of`) are given as sentences with the plan's reason. Given files are stored only when something
  will be made.
- *Explore, choose, converge.* `--alternatives N` (at most 4) takes `forms.alternatives` (candidates that differ in
  kind, the plan's choice first); each is built, made, checked and repaired. Convergence: the technical verdict first
  (a candidate whose technical checks failed is never kept), then carried information (the share of source values
  the check read back), then the planner's total, then the simpler form. The losers stay in the record as their
  spec's envelope (form, title, description, options, SHA-256 and size of the data): `remake --form` makes any of them
  again from the sources; `--keep` stores those that passed as made artifacts too.
- *Plan: specification builders* (`artifacts/produce_builders.py`, a registry keyed by planner form, plus `solid.mesh`).
  Rules every builder keeps: every value comes from the representation; titles, axis labels and units come from the
  content (column names, declared units, file labels) or are fixed words saying what a thing is ("row number",
  "frequency (Hz)"); what a form cannot show is left out by a stated rule written into the spec's description and the
  record (the first 2000 rows; the 6 series with the widest spread; columns ten times smaller than the largest are not
  drawn on its axis; module-level only for a code graph over 40 nodes; the mean of k x k pixel blocks); a column named
  in the request is chosen ("A against/versus/by/over B" names y and x); a bar chart refuses repeated category names
  rather than summing; an explorable model is made only from an explicit model file. Coverage (representation kind x
  builder, builds or the reason it cannot) is in `docs/quality/evidence/omnimind_p.json`.
  Several sources: each is planned on its own (same words and context) and placed in one `document.html` under its
  own heading with a sentence of what it is, its figure (an SVG form), table, or measured facts; a form that cannot sit
  inside a document (sound, solid, picture, explorable) falls back to the planner form's stated fallback, said so. A
  planned combination (a chart with its table, a diagram with sentences) is one document with both.
- *Generate, render, evaluate, repair.* `make.make` (bytes over the context's byte budget are refused), the bytes as a
  file (media type, size, export extension, SHA-256), `check.check` with the spec, then at most three rounds of the
  generators' own named repairs (lane G1's `make.repair` for charts, lane G2's resampling of a sonification over its
  duration bound), each round recorded; the best round is kept (technical pass first, then fewer findings).
- *Finalize.* `store.add_made` with the spec as editable source, `derived_from` links to every source, the check's
  verdict and the record. `nsf artifact show ID --why` prints it in plain words; `nsf artifact remake ID --form F`
  runs the production again on the same sources and request; `--option k=v` edits the stored spec's options and makes,
  checks and repairs it again (a new artifact; the old one stays; the record names `remade_from`).
- *Foresight against outcome.* Each estimate (bytes, seconds, over budget) and each foreseen problem some check can
  observe (label overlap, too many categories or series, points per pixel, too many nodes, a sound too long) is paired
  with what the first made bytes and their check (or the generator's refusal) showed, for the made forms whose check
  always looks for that problem: numbers right within a factor of two, problems right / false alarm / missed, others
  "not observable here". The pairs go into the record and, as a SIMULATION record (ADR-049:
  NOT_EVIDENCE, quarantined) in the imagined store: payload = the predictions (numbers, booleans, form names; no
  content), outcome slot = the observation. The imagined store's references cannot name an artifact (schema; no
  migration here), so the record names the simulation and `store._remove` deletes it (tombstoned) whenever the made
  artifact is removed (forget, root forget, a source's forget, restore replay).
- *Budgets and stops.* The context's seconds and bytes are the planner's budget and are enforced here: a deadline
  checked before every step (`ProductionStopped`, nothing stored), made bytes over the byte budget refused. Any stop
  (Ctrl-C, the deadline, an error) and any result that failed its technical check leaves nothing: given files this
  production stored are forgotten again and the simulation record is purged. A failure ends "could not make this
  well" with the findings in plain words and the next candidate form.

**The model file** (`artifacts/adapters/model_file.py`, format `neuroscifi.model/1`, media type
`application/vnd.neuroscifi.model+json`): a JSON object with `"format": "neuroscifi.model/1"`, optional `title` and
`description`, and exactly the data of lane G2's `explorable.model` form: `parameters` (1-12: name, label, min, max,
step, value, unit), `quantities` (expressions in `artifacts/expr.py`'s language), optional `dynamics` (state,
initial and update expressions, steps, dt) and `views` (plot, table, bars). Detected by structure (the marker in the
first 4 KiB; the file name is never used); checked with the form's schema and `expr.model_problems` (a file that
cannot run is Malformed with its reasons; at most 256 KiB); represented as `ModelFile`, a `Tree` of the JSON that also
carries the checked model, whose shape is a process with parameters counted by the states its sliders can take
(product of (max - min) / step + 1, at most 1,000,000). Expressions are parsed into trees, never run as code.

**`solid.mesh`** (lane G2's generator and check modules): given vertices and triangles written as they are (only the
vertices a face uses; a closed mesh turned outward; an open one with its given winding); a face without area, an
index out of range, an edge of more than two faces or faces wound against each other is refused by name. The check
re-derives closedness, triangle count, bounds and volume from the spec and reads every used vertex back.

**The benchmark.** `ArtifactsSubject._transform` states the structured request in the owner's words with a named form
and calls `produce.produce` with no individual (nothing stored); `FORM_NAMES["mesh"] = "solid.mesh"`. Development
(artifacts subject): made 13/14 -> 14/14, transform 6/8 -> 8/8, 0 wrong; all families 509 -> 512 of 524 right.

**Not done, and why.** No model reads the request (column names and a few prepositions only); no relation between
sources is drawn (lane R); the planner's weights are not learned here (lane L); playing back a given recording, maps,
step-throughs from data, animation from data and surface views of given meshes have no builder; the viewer does not
simplify meshes over 20,000 vertices; durable (resumable) production jobs and progress reporting are not built: a
production runs in the owner's command and either finishes or leaves nothing.

**Consequences.** Nothing runs unasked; with no command typed, every existing output is unchanged. Rollback: revert
lane P's commits (the index key `production` is ignored by older code; no stored state changes shape).

**Proposed held-out rule (for the main session, written before any held-out run).** Run `bench_omni.py run --split
held_out --subject artifacts --family made --family transform` once on lane P's final commit. Fields: each task's
outcome as the benchmark's own `judge` gives it (readers recover the values from the bytes; no product code judges).
Supported when, on held-out, transform has 0 wrong and 0 failed and at least as many right as at `c1f5f2f` on the
same split, and made has 0 wrong and 0 failed; a transform "abstained" because the frozen planner says a form cannot
carry the content counts as abstained, not as right.

**A known error of the planner's cost model (Wave O-1 integration, measured; not corrected).** `forms.foresee`'s
seconds are 5 to 560 times what generating, rendering, checking and repairing the made form took on this host (183
productions of lane P's evidence corpus, each plan's own choice and each planner form named where its builder takes
the content, three runs each; median ratio 102; never an underestimate). Per made form, median predicted / observed:
explorable 560, solid viewer 559, node-link 334, data file 250, tree diagram 134, table 125, image 116, document 100,
scatter 95, bar 83, small multiples 80, histogram 59, line chart 39, waveform-and-spectrum 15, timeline 9,
sonification 5 (`docs/quality/evidence/omnimind_int2.json`, `scripts/omnimind_int2_evidence.py`; the record keeps
seconds to four decimals, so ratios above about 500 are bounded by that rounding). What the error can and cannot do:
it enters the planner's cost criterion and its budget test, so it can only make the planner more cautious about slow
forms (a form that would have fit a small time budget lowered or excluded); it can never let a production exceed a
budget, because the pipeline enforces the budget on the clock between steps. The planner is frozen (examined on
held-out, to be examined on the withheld cases); correcting its estimates is a planner revision that needs its own
examination, and is left for it.

**Wave O-1 integration (the three lanes wired together).** With `form_learning` record or apply, the plan goes
through `learn.plan` (a learned habit may decide among the forms the planner admits; the "why" then carries lane L's
sentence, "Learned: You ... (from the content alone it would be ...)", beside the planner's reason) and every stored
made artifact gets its check verdict as an outcome row under `learn.key_of`'s key; with off (the default) the planner
is called as before and no row is written. `nsf artifact feedback` on a made artifact that no row names finds its key
from the production record. With two or more sources, each pair is related by `relate.compare` (at most 6 pairs, no
pair started after 10 s; without a question: the request says what to make, not which facts to compare) and the made
document gets a section "How the sources relate" (both values where they disagree, where each comes from, what could
not be compared; nothing resolved); the links are recorded as `nsf artifact relate` records them. A unit a document
among the sources states for a table's column (`relate.transfer_units`) reaches axis labels and table headers with
where it was read ("degC, from README.md"). Every made SVG scales to its container (`max-width:100%;height:auto` on
the scoped root; the viewBox and user units unchanged): 328 px wide inside a 360 px phone's margins in Chromium.

## ADR-076, addition (2026-11-27, documentation lane 2, after the measurement review's L3): the held-out rule that was applied

The "Proposed held-out rule" above is lane P's proposal. It is not the rule the made and transform held-out run was
judged by. The main session wrote its own rule in its log before the one run (`omnimind` `505b55b`), quoted verbatim in
`docs/quality/evidence/omnimind_heldout/README.md` ("made, transform, once, at `505b55b`"):

1. no fabrication, no crash: wrong == 0 and failed == 0;
2. generalizes: right/n not more than 0.05 below development's (made 14/14, transform 8/8), so a single miss in either
   family already fails it; `transform` carries lane P's disclosure (lane P once saw the held-out transform rows).

| family | held-out result (`made.json`, `transform.json`) | the applied rule | lane P's proposal (for comparison) |
|---|---|---|---|
| made | 13 right / 1 cannot / 0 wrong / 0 failed of 14 | (1) holds; (2) **does not hold**: 0.929 against 1.000, a drop over 0.05. Reported as "one held-out making task the product could not do", **not a pass** | would have passed (0 wrong, 0 failed) |
| transform | 8 / 0 / 0 / 0 of 8 | (1) and (2) hold, **with lane P's disclosure**: this result proves less than the others | would have passed |

The stricter rule is the one that counts. Since that run, fix lanes F1 and F3 changed the pipeline (builder
fall-through, `--partial`, stated reductions of large sources, the SIMULATION record only when `imagine_scenarios` is on)
and fix lane F2 made the benchmark's reader of made pictures stricter (only what a person would see is read): the
held-out figures above are of `505b55b`, and the next measure of making is the withheld look (rule: `docs/quality/OMNIMIND_BENCHMARK.md`,
"The rule for the withheld looks").

# ADR-077 Relating artifacts of different kinds: what one measures against what the other states or shows

Status: built, called only by the owner's command `nsf artifact relate` and the benchmark's `relate` subject (Wave
O-1, lane R). No setting, no schema change (links go in lane A's `artifact_links`), nothing automatic.

## Context

The directive (§6.2, §6.3, §10.2) asks for relationships between modalities "through shared entities, timing,
causality, context and provenance" that keep meaning, provenance and uncertainty. No model here sees or hears. The
honest version is: two artifacts are related when a quantity or a structure that can be MEASURED in one is STATED or
SHOWN in the other, and the two can be compared. The cross family of the benchmark (ADR-075) has six kinds of pair
and a withheld split with kinds of pairing neither public split has: a matcher per kind would answer "cannot" there,
one that guesses would score half, and a wrong "consistent" is this mechanism's fabrication.

## Decision

`artifacts/relate.py` (with the reader `relate_read.py`), deterministic, standard library and numpy.

- **What an artifact measures** (`quantities`): counts with the nouns they count (rows, columns, tones, vertices,
  functions, members, features, events), a table's column aggregates (sum, mean, median, min, max, first, last,
  range) and series keyed by its label column, a sound's duration, rate and, when it is made of steady tones, their
  number and pitches (`tone_segments`: quiet gaps and pitch steps, otherwise no tone count is claimed), a mesh's
  size, box, volume and area (in the unit the file's own comment states, if any), a graph's edge pairs by kind, a
  raster's or drawing's size, a track's length and time span. Each has `how`.
- **What an artifact states or shows** (`statements`): a document's numbers with units, nearby words, aggregate
  words, approximations and bounds; sizes (`120 x 40 x 60 mm`, `200 mm wide, ...`), per-axis ranges, ranges, counts
  (the word right after a whole number); ordered steps (lists, lines, sentences); a log's timestamped events; a
  chart's series read back through the reading contract by the independent reader `check/svg_read.py` (never its
  `<metadata>`) and the aggregates it shows; a JSON trace's name pairs (records with two string fields, an object
  and the objects in its lists); a text file's comment lines. Sentences are kept as provenance, cleaned, untrusted.
- **Matching** (`compare`): candidate pairs by kind of fact (number with number, count with count, size with size,
  series with series, steps with events, pairs with pairs), compatible units (dimension tables, no exchange rates)
  and names (shared words of the subject; one candidate column with a stated aggregate; a tie is ambiguous and
  weak). Tolerances are stated: half a unit of the last written digit, wider for "about"; a chart's 0.5 % of its
  tick span (in decades on a log axis); exact for counts. Two measurements are compared only when the question names
  what each counts or shows (or two series carry one name). A mesh without a unit is compared as if in the stated
  unit only when the numbers are equal; when one scale factor would make them agree the answer is "cannot".
- **The overall answer.** If the question names an aggregate, only comparisons of that aggregate decide; if it asks
  about a count (counting words and a count's noun), only that count; else the comparisons the question's words
  focus on; else every strong comparison. False when one deciding comparison disagrees, True when all agree, None
  otherwise. Agreement is not claimed while a number statement tied to the other artifact went uncompared.
- **Binding** (`relate_cli.py`): `consistent_with` / `contradicts` (confidence 0.8), `describes` (one names the
  other's file, 0.6), `same_subject` (a shared name, 0.3), `how` = the machine-readable basis. Labelled "the system's
  claim from measuring both artifacts; not evidence" wherever shown; removed with either end and by a restore's
  replay; a shared name that is a forgotten root is not used; no knowledge table is written.
- **Timing** reports spans, overlap and offset of two clocks; **transfer** applies a unit to a CSV column only when
  one line of a document names exactly that column and exactly one unit (rates and date formats are not units; a
  column's own unit wins and the conflict is reported); the provenance rides in `Transfer.describe()["units_from"]`
  and reaches a made chart's axis label through the spec's unit.

## Measured (`docs/quality/evidence/omnimind_r.json`, `scripts/omnimind_r_evidence.py`)

- Cross family, development split: 72 / 72 right, 0 cannot, 0 wrong (every kind 12 / 12; both twins right 36 / 36);
  always-consistent and always-inconsistent 36 / 72; today 0 / 72 answered. Held-out and withheld not run by lane R.
- Own pairs of 14 kinds the public splits lack (development: defects were fixed against them): 28 / 28 right;
  6 unrelated pairs: 6 cannot. Fresh pairs of 12 more kinds, written after the mechanism was frozen (677cf22) and
  looked at once: 20 right, 4 cannot, 0 wrong of 24; unrelated 4 / 4 cannot; after one fix (a log's own format
  words) 22 / 24, the remaining cannot is "sampled at 16 kHz" against a sample rate (no morphology beyond plurals).
- Own variants from the cross generators with knobs drawn here: 630 / 630 right (seeds 9100-10729 at first, partly
  inside the range reserved for the withheld lane; moved by fix lane F2 to 20100-25329, `LANE_R_SWEEP_SEEDS`, review
  B3; still 630 / 630).
- Transfer, own 12 cases, 29 columns: 14 right units, 14 rightly without a unit, 1 absent, 0 wrong.

## Not done, and why

- No meaning of an image or a sound is read: "cross-modal" here is measurement against statement. A chart is read
  only when it follows the reading contract; a photograph, a spoken recording or a melody's identity is not related
  to anything.
- Words: plural folding only; no stemming of verbs ("sampled"), no synonyms beyond the stated vocabularies, no
  coreference across sentences. A model could read requests and statements more finely; none is called.
- Causality is not inferred; time is aligned only where both sides carry timestamps (or the log's order).
- Static call graphs only: a trace call made through a callback or `getattr` is reported as not in the code.

## Rejected alternatives

- A matcher per kind of pair: it fits the public kinds and answers nothing (or guesses) elsewhere.
- Answering from whatever agrees when the question's subject cannot be compared: it turns "cannot" into a wrong
  "consistent".
- Reading a chart's `<metadata>`: an echo of the data, not what the picture shows (DESIGN §6).

## Rollback

Revert lane R's commits: the new modules, the `relate` subcommand, `store.decoded_held`, the labelled link lines of
`nsf artifact show` for the four claim relations and the driver's `relate`. Links already recorded stay readable
by the old code (the relations were already in `store.RELATIONS`) and can be removed by forgetting either end.

## ADR-077, addition (2026-11-27, documentation lane 2, after the measurement review's L5): what the cross figures depend on

The text above stays as written. Four facts belong beside its figures:

- **The relater needs the question to name the comparison.** On the development split, with the benchmark's question:
  72 right / 0 cannot / 0 wrong. Without the question: 58 right / 14 cannot / 0 wrong (lane R's report and the main
  session's log). It relates what the question tells it to compare; it does not find on its own which facts of two
  artifacts belong together.
- **The fresh pairs and the own variants are lane R's own.** The 12 fresh kinds (20 right, 4 cannot, 0 wrong of 24 at
  the one look) and the 630 own variants were written by the lane that wrote the relater. They are development
  evidence, not an independent examination.
- **Held-out, once, at `7d9038c`** (`docs/quality/evidence/omnimind_heldout/cross-relate.json`): 66 right / 6 cannot /
  0 wrong of 72; correct of answered 66 of 66; both twins right 33 of 36. By kind, right of 12: chart_series 12,
  tones_rows 12, mesh_bbox 12, code_trace 12, timeline_log 12, **report_total 6** (the other 6 "cannot"; all 12 right on
  development). Verdict by the rule written before the run: supported (wrong 0 of at most 2; 1.00 of at least 0.95; 66
  of at least 54; twins 33 of at least 24; no kind with a wrong). The weakness: the statement reader did not carry over
  to half of the held-out reports' wording. Always-consistent and always-inconsistent score 36 of 72.
- **The relater changed after that run.** Fix lane F3 (`ba56b08`) changed how a file's or table's name counts and when
  "in" is inches (calls.csv's rows are no longer counted as "calls"; "520 in total" is no longer 520 inches).
  Development stayed 72 / 72 and lane R's own sets byte-identical; the held-out figure above is of the relater before
  that change, and the next measure is the withheld cross look.

## ADR-077, addition (2026-11-27, documentation lane 2): the relater's withheld look, not supported

Taken once by the main session on `55f89be` on lane ZW's 78 withheld cross cases (`docs/quality/evidence/omnimind_looks/`,
`summary.json`). The earlier text above stays as written.
- **48 right, 24 cannot, 6 wrong**; correct of answered 0.889; both twins 21 of 39. Verdict by the committed rule:
  **not supported** (6 wrong, more than 2; 0.889 below 0.95; 48 below 58.5; twins 21 below 26; one kind with 5 wrong).
- By kind: chart_series, mesh_bbox, code_trace, timeline_log 8 of 8 each; tones_rows 6 right, 2 cannot; report_total
  5 right, **1 wrong**, 2 cannot. Of the three kinds only this split has, route_stops and archive_manifest were
  answered "cannot" throughout (not exercised), and **image_caption was answered all 10 times and right on 5: no
  better than a coin**. That is the failure the Context above names ("one that guesses would score half, and a wrong
  'consistent' is this mechanism's fabrication"): an image's meaning is not read, yet a verdict was given.
- Always-consistent scored 39 of 78 with 0 twins. A "not supported" is never retried on these cases: the weakness is
  known now; any fix is to be examined on NEW withheld cases.

## ADR-077, addition (2026-11-27, documentation lane 3): verdicts are no longer recorded; the relater not supported

The earlier text above stays as written; this addition corrects what it says about recording. Its "Binding" paragraph
says `consistent_with` / `contradicts` links are recorded. **Since the owner's decision of 2026-11-27 (verbatim label
"Withdraw them"; ADR-081, third addition) no path records a `consistent_with` or `contradicts` link**: not `nsf
artifact relate` with any question or none, and not the production pipeline. Every relater answer is
shown with the fixed line "not recorded: the relater's answers are shown only, never stored as links, until a relater
passes an examination (ADR-081)". `describes` and `same_subject` (and the production's `derived_from`) are recorded
exactly as before.
- **Why.** Lane FX3 (Wave O-3) added three comparisons that need both artifacts at once (an archive's members against
  a listing, a drawing's links against a text, a sound's tone start times against a cue sheet). They were built three
  times, and each version was broken by a fresh security reviewer with new pairs of known truth: 24 of 27, 30 of 56
  and 31 of 63 answered wrongly, each wrong answer stored as a durable link; the third review also found 7 of 12
  adversarial pairs answered wrongly by the older comparisons of this ADR and marked as recordable. The three
  comparisons are withdrawn (a question only they could decide gets "cannot: this comparison was withdrawn: it could
  not be made reliable"); the older comparisons answer for display only, with lanes FX4 and FX5's narrowing kept.
- **Verdict.** The relater is **not supported**: by the look at the second withheld split (ADR-080's addition) and by
  the three breaks above. Development cross is now 70 of 72 (two "Net total" questions are declined). The third
  withheld split's cross cases are not looked at and stay unspent.
- **Rollback (corrects "Links already recorded stay readable ... removed by forgetting either end").** Verdict links an
  earlier version stored stay in a store until the owner removes them: `PYTHONPATH=src python
  scripts/omnimind_fx3/links_decided_by.py --db PATH --by any` lists them (a dry run by default) and `--remove`
  removes them; a removal writes no history entry. Forgetting either end still removes them too.

*Correction (2026-11-27, documentation lane 3, after the fourth security check and lane FX7):* the addition above says
"a question only they could decide gets 'cannot'". At `4f66291` an older count comparison still answered questions of
those kinds that used none of the withdrawn words (9 of the check's 11 such answers wrong, shown only, nothing
stored); since lane FX7 (`b67377c`; ADR-081, fourth addition) a count decides between an archive, a drawing or a
sound and a document only when the question asks a count, and a question-less count answer carries the line "only
counts were compared (how many files, shapes or tones): which files, which links and which times they are was not
compared". Nothing about recording changes: no verdict link is stored.

*Correction (2026-11-28, documentation lane 4, after the fifth security check and lane FX8):* "Development cross is
now 70 of 72" above was the figure at `4f66291`. The fifth check found lane FX7's count rule still answering 42 of 228
questioned pairs wrongly (shown only); since lane FX8 (`324f41e`; ADR-081, fifth addition) a count answers only a
question that asks nothing but the count, against a table too, and development cross is **60 of 72** (0 wrong). Nothing
about recording changes.

# ADR-078 Learning the form of a result from outcomes: a per-key majority, because nothing tried beat it

Status: built, off by default (OMNIMIND Wave O-1, lane L; default statement amended by ADR-083: an individual that
went through `nsf setup` has `form_learning` "record"). Schema 21 (`form_outcomes`), one owner setting
(`form_learning`: "off" | "record" | "apply", default "off"), `artifacts/learn.py`, the commands `nsf artifact feedback
ID kept|dismissed|replaced:FORM`, `nsf artifact feedback --reset`, `nsf form learned`, `nsf artifact gaps --report` and
`nsf config --form-learning`. Nothing calls it yet but the owner's commands: the production pipeline (lane P) is the
caller that will record a check verdict when it makes an artifact (`learn.record_outcome`) and plan through what was
learned (`learn.plan`, or `learn.adjustments_for` and `Learned.context`). The planner (ADR-073) is unchanged.

## Context

DESIGN §5 asks for the planner's weights to be adjusted per (content kind, purpose, device) from outcomes that come
from outside the system, never from the planner's opinion of its own plan; bounded, reversible, off by default. This
project has several learning mechanisms that showed no gain when measured honestly (RECURSIVE_KNOWLEDGE_ASSESSMENT.md);
the brief therefore set the bar before anything was built: on the benchmark's `learn` family (SIMULATED people with
hidden, stable preferences; OMNIMIND_BENCHMARK_FORMS.md), a learner that does not clear the visibility margins over the
per-key majority is "no better than a majority rule", and then the majority rule ships.

## What was measured (development split only; SIMULATED people; `docs/quality/evidence/omnimind_l.json`)

Kept share, mean (sd over 10 seeds), late = cycles 5-8; "rejected early" = choices dismissed or replaced in cycles 1-4
(of 2,400). Every product row goes through the frozen planner; the driver maps names only and passes the case's
candidates as what can be made here.

| subject | late kept | all kept | rejected early |
|---|---|---|---|
| today (always prose) | 0.403 (0.022) | 0.409 (0.015) | 1406 |
| never_learns (reference) | 0.581 (0.017) | 0.579 (0.018) | 1017 |
| person_majority (reference) | 0.757 (0.029) | 0.738 (0.021) | 675 |
| key_majority (reference, chooses directly) | 0.859 (0.027) | 0.794 (0.025) | 650 |
| oracle (reference bound) | 0.907 (0.025) | 0.902 (0.022) | 245 |
| the planner alone (form_learning "record") | 0.587 (0.026) | 0.584 (0.016) | 1005 |
| **shipped: per-key majority through the planner** | **0.816 (0.024)** | **0.762 (0.018)** | 702 |
| not shipped: the planner's weights through `adjustments` | 0.618 (0.022) | 0.601 (0.019) | 997 |
| not shipped: per-key majority backed off to the person | 0.826 (0.029) | 0.797 (0.020) | 558 |
| bound: the hidden preference handed to the planner | 0.855 (0.022) | 0.854 (0.020) | 350 |

- **The weight seam moves almost nothing.** Shifting the planner's criterion weights within its clamps (±0.10 each)
  reaches the person's wanted form on few keys: a learner of those weights gains +0.036 late over never_learns, below
  the visible margin (0.063). On most keys no weight table within the clamps changes the planner's choice at all.
- **The shipped rule** gains +0.235 late / +0.183 overall over never_learns (visible above 0.068 / 0.051) and is BELOW
  the benchmark's own per-key majority (−0.043 late, −0.033 overall): the planner keeps its hard constraints and its
  proportion rules (a single value stays a sentence; data heard as tones only when hearing is the purpose; forms the
  planner does not admit for the content), which the reference, choosing a form directly, ignores.
- **No learner through the frozen planner can clear the margin over the per-key majority here**: the bound (the
  hidden preference itself handed to the planner) reaches 0.855 late and 0.854 overall, below key_majority plus the
  margin (0.937 and 0.865). The back-off learner, the one attempt to generalise across keys, gains +0.010 late and
  +0.035 overall over the shipped rule (margins 0.081 and 0.056): **no better than a majority rule**. So the majority
  rule ships.

## Decision

- **Signals.** Only from outside the system: the owner's reaction to a made artifact (kept, dismissed, replaced by a
  named form; the latest reaction to an artifact counts) and the independent check's verdict on its bytes at make time.
  The planner's scores are never a reward; they are not even read.
- **The rule.** Per key, a tally: +1 kept, −1 dismissed, −1 replaced and +1 the form named, −1 a failed check, 0 a
  passed check. Evidence: 1 per reaction, 2 per replacement, 1 per failed check; below MIN_EVIDENCE = 2 the key is
  "not enough yet" and nothing changes (development: minimum 1 gives the same late share, 0.816; minimum 3 gives
  0.792). Each form with a positive tally becomes a preference tally / highest tally, in (0, 1], handed to the planner
  through `Context.preferences` (DESIGN §5's "the person's recorded preferences"); `adjustments` stays None.
- **Out of its reach, by construction and by test.** A learned value is never 0 or below, so nothing learned removes a
  form; the planner follows a preference only among the forms it admitted and after its proportion rules; the owner's
  stated preferences win (any positive one stated: nothing learned is added; a form whose name, family or medium the
  owner named: nothing learned for it). Lane C's own property tests (hard constraints, a sentence's worth stays words,
  an explicit form is honoured, cost floors) pass with a random learned policy and random weight adjustments on every
  plan (600 to 3,000 plans each; 0 violations); monotonicity holds under learned preferences that name no words form.
  A learned preference FOR words is the stated exception: a person who keeps sentences gets sentences.
- **What is and is not learned** (directive §10.4). Stored examples: the made artifacts and their specifications (the
  artifact store; not copied). Procedural policy: the per-key tally, computed on read from `form_outcomes`. No model
  weight is updated anywhere; no model is called. `nsf form learned` says this, and per key what was observed and
  what it changes.
- **Storage.** Schema 21: `form_outcomes` (artifact id, key, form, outcome, the form named, source, time), words of
  the planner's vocabularies only (CHECK constraints), on the artifact side (no evidence-side column may name an
  artifact: ADR-071), a row only for a made artifact the individual holds (trigger), never rewritten (trigger), bounded
  to 100,000 rows (the oldest go first).
- **Forget, restore, quiet, scopes.** A row goes with its artifact by trigger (`AFTER DELETE ON artifacts`), so every
  path that removes an artifact takes its outcomes: the owner's forget of it, a root forget's cascade, a restore's or
  rewrite's replay. `nsf artifact feedback --reset` deletes every row and writes one deletion_log row (kind
  `form_outcomes`, with the state version) that `checkpoints._replay` applies to any older copy, as Wave 4's own-text
  forget; archives holding rows become stale and are rewritten in place (`REWRITABLE_KINDS`). Nothing runs unasked, so
  quiet has nothing to hold. Owner scope only: every function refuses a family or agent viewer.
- **Reversible in one command.** `nsf config --form-learning off` (or `record`) stops applying at the next call;
  `nsf artifact feedback --reset` removes what was learned.
- **A habit that decided says so** (the main session's condition on the preferences path). Whenever the learned
  preference changed which form was chosen (the plan with it differs from the plan without it), the `Learned` that
  `learn.plan` returns carries `decided`: one plain sentence naming what was observed ("You kept a table 3 of 4 times
  it was made and asked for a table 1 time instead of another form for categories on the console: that habit, not
  the content, decided this form (from the content alone it would be a bar chart)."). It is None whenever the choice
  is the planner's own. `nsf form plan --db FILE` prints it as "Learned: …" (and `"learned"` in `--json`); without
  `--db` the command reads no individual, as before. Lane P's "why" shows it.
- **The planner's examinations are taken with form_learning off.** The forms family (development, held-out and the
  withheld examination) judges the planner alone: its subject (`acceptance/omni/subject:choose_form`) never calls
  `artifacts/learn.py`, and nothing learned may be present or applied when the withheld look is taken. Only the
  `learn` family measures the learner.
- **Gap detection** (directive §10.5): `nsf artifact gaps --report`, read-only, each line with its count and evidence
  ids: formats nothing decodes (lane A's gap counts, with the given artifacts that ended so), made artifacts whose
  independent check failed (by generator, with the failed rules), repairs that recur (from the stored specifications'
  repair history), answers in words where the content was of a kind another form carries fully (from the make-time
  rows), artifacts linked as contradicting each other. Productions that ended "could not make this well" are not
  recorded anywhere on this branch; the report says so. No action follows from it.

## Rejected alternatives

- **Learning the planner's weights** (DESIGN §5's literal reading): measured, it moves almost no choice (above).
- **A learned −1** (to stop offering a form the person keeps dismissing): that is the planner's hard exclusion; only
  the owner states one.
- **Choosing the majority form directly, bypassing the planner** (what the reference does, and what would score
  higher): it would override the hard constraints and the proportion rules the brief requires the learner never to
  reach.
- **The back-off learner**: no visible gain over the majority rule; more to explain to the owner.
- **Counting a passed check as a keep**: that the system could make a form is the system's own success, not the
  person's choice.

## Consequences and limits

- This measures adaptation to SIMULATED, stable preferences from simulated, honest-but-noisy feedback, not benefit to a
  person. Real people seldom give feedback; with the minimum of 2, a key changes only after two reactions to it.
- The planner's sentence for a learned choice would credit "the preferences you have stated"; `learn.plan` replaces it
  with one that says the choice was learned, and notes what the planner alone would have chosen.
- Held-out has not been run (it is the main session's). The rule I propose for it: run `bench_omni_forms.py run
  --family learn --split held_out --subject neuroscifi.acceptance.omni.subject:make_learner` once; report late_kept and
  all_kept (mean, sd over seeds, per person); "supported" = the shipped rule beats never_learns by more than the
  held-out visible gain (0.058 late, 0.067 overall, the benchmark's own); it is NOT claimed to beat key_majority, and
  "better than a majority rule" is claimed only if it beats key_majority by more than 0.068 / 0.067 (not expected: the
  development bound says it cannot).

Schema rollback (stated by OMNIMIND fix lane F1 after code review M1): schema 21 is forward-only. An upgraded
file cannot be opened by an older build; a restore made by this build yields schema 21; the only way back is the
owner's own copy of the file taken before the upgrade, or `nsf archive unpack` of a pre-upgrade checkpoint run with
the old software, and either brings back whatever was forgotten since (MIGRATIONS.md section 2,
`tests/instance/test_migrations.py::test_rollback_facts`).

## ADR-078, addition (2026-11-27, documentation lane 2, after the measurement review's item 6): the pipeline calls it, and the held-out result

- **The caller exists now.** Since the Wave O-1 integration (`adae698`, lane int2) `nsf artifact make` plans through
  `learn.plan` and records each made artifact's check verdict, when `form_learning` is `record` or `apply`. With `off`
  (the default) the planner is called exactly as before and no row is written (11 productions compared byte for byte,
  lane int2). A failed check cannot be recorded as an outcome without a migration (`form_outcomes` needs a held made
  artifact; fix lane F3 pinned this with a test). `form_learning` stays off by default.
- **Held-out, once, at `7d9038c`**, SIMULATED people (`docs/quality/evidence/omnimind_heldout/learn-make_learner.json`,
  `learn-make_planner_only.json`; mean over 10 seeds, sd in brackets):

  | subject | late kept | all kept |
  |---|---:|---:|
  | the shipped per-key majority through the planner | 0.710 (0.032) | 0.656 (0.019) |
  | the planner alone (the product's never-learns) | 0.450 (0.024) | 0.454 (0.025) |
  | key_majority (the benchmark's reference) | 0.802 | 0.727 |
  | person_majority (reference) | 0.715 | 0.695 |
  | never_learns (reference) | 0.433 | 0.429 |
  | today's system | 0.393 | 0.396 |
  | oracle | 0.880 | 0.878 |

  Verdict by the rule written before the run: supported (gains +0.260 late and +0.203 all, over the margins 0.058 and
  0.067). Beside it: the shipped rule is **0.092 below the reference key_majority** late, at the level of
  person_majority. "Better than a majority rule" is not claimed. Every number is of simulated people with hidden,
  stable preferences; none measures benefit to a real person.

## ADR-078, addition (2026-11-27, documentation lane 2): the learner's withheld look

Taken once by the main session on `55f89be` with lane ZW's simulated people (`docs/quality/evidence/omnimind_looks/`,
`summary.json`); SIMULATED people only. Shipped per-key majority through the planner: late / all kept 0.713 / 0.656;
the planner alone 0.440 / 0.448; gains 0.273 and 0.208 against the rule's thresholds (2 x sqrt 2 x the larger sd) 0.088
and 0.039: **supported on unseen simulated people**. References: never learns 0.444 / 0.454, key_majority 0.831 /
0.756, oracle 0.891 / 0.894. The shipped rule is **0.118 below key_majority** late: "better than a majority rule" is not
claimed. `form_learning` stays off by default; nothing here measures benefit to a real person.

## ADR-078, correction (2026-11-27, the main session's, after the measurement review's third pass, finding 2)

The withheld-look addition above stays as written. By the letter of the committed rule a control that was not run
voids that family's look, and two controls of the forms and learn looks were not run: the forms oracle `first_good`
(`scripts/bench_omni_forms.py` refuses it as a `final` subject, although the committed rule said it could run) and
"every reference run twice gives identical figures"; the statement that the oracle's absence was "stated before the
product looks" cannot be verified (a refused `final` writes no ledger line). The verdict is therefore: **VOID by the
rule (two controls were not run); the figures are reported as measured and establish nothing under the rule.** The
figures above are kept exactly as measured.

## ADR-079: the owner console shows, makes and keeps artifacts (OMNIMIND Wave O-1, lane U)

**Status.** Accepted for the integration branch (lane U, 2026-11-26). No migration (schema stays 21). Upload's
"off by default" amended by ADR-083: `nsf setup` turns it on.

**Context.** What the owner kept (`nsf artifact add`) and what NeuroSciFi made (`nsf artifact make`) could be seen only
from the command line. DESIGN §8 and the outputs audit (§4) state what the console's policy allows: SVG built with DOM
calls, same-origin images, Web Audio fed from fetched bytes, first-party module scripts; and what it blocks: frames,
blob and data images, an audio element, inline script and style. The policy is not to be loosened.

**Decision.** A view "Made and kept" in the console's navigation (`console/artifacts.py`, `console/web/artifacts.mjs`),
with the Presence entity on its stage like the research and voice views.
- *Not one character of any security header changes.* The console's `HEADERS` (and so its Content-Security-Policy)
  are as before; every new route replies with them (`tests/console/test_console_artifacts.py` pins every header string
  byte for byte, written out in the test, on every new route and asset).
- *Routes* (owner scope: the console's bearer token, Host and Origin checks, exactly as every other route): a paged list
  in plain words ("a table of 365 rows and 2 columns", "a recording of 3.5 seconds", "a bar chart"), the detail (how
  to show it, facts, the production record's "why" in plain words, lane R's relations each labelled as the system's
  claim, made-from and made-into), the bytes (`application/octet-stream`, streamed in 64 KiB pieces with an exact
  Content-Length), forget, feedback, make and upload. Ids are matched by pattern and used as lookup keys; no route takes
  a path or a file name (an uploaded file's name is only its label).
- *Pictures*: the SVG text is fetched through the authenticated API, parsed as XML (inert) and rebuilt element by
  element through an allow-list that is exactly lane G1's safety check (`check/svg_safety.py`): event attributes,
  links, other namespaces, `foreignObject`, `script`, `style` attributes and any `url()` that names something outside
  the picture are dropped and the owner is told what was left out; ids are renamed per picture. Never `innerHTML`.
  The picture's own `<style>` is replaced by console tokens (`.art-svg` sets `--nsf-ink`, `--nsf-paper`,
  `--nsf-warn`, `--nsf-danger` from the theme), so a made chart follows light and dark.
- *Tables and documents*: built with DOM calls from JSON. A document NeuroSciFi made is shown from its stored
  specification's blocks (so "How the sources relate" and its figures appear); its figures are read from the stored
  file and rebuilt through the same allow-list.
- *Sound*: fetched bytes decoded by `decodeAudioData` and played by a buffer source; Play and Stop; a description in
  words; no `<audio>` element (the console's policy has no `media-src`, and keeps none).
- *Explorable models and step-throughs*: lane G2's runtime served as a first-party module (`/artifacts/explorable.mjs`,
  with `/artifacts/explorable.css`; the same bytes the check pins by hash), mounted into the pane with the stored spec
  and unmounted when the owner leaves the view.
- *Raster pictures*: an `<img>` cannot send the bearer header and the policy admits no `blob:` or `data:` image, so the
  server mints an address `/artifact-image/<token>` per view: 256 random bits, one artifact, 120 seconds, valid only in
  the console process that minted it and only under the session token it was minted under (a restart, or another
  console, cannot use it), PNG only and checked to be PNG, never logged (the console logs no request).
- *Make*: lane P's pipeline as the owner's request, run in one thread per production (one at a time per console,
  bounded by the pipeline's own 60 s and 16 MiB budgets); the page polls `/api/artifacts/jobs/<id>`; the Presence
  entity shows it through the in-flight record (`activity.track("generating", subsystem="artifacts")`: types only;
  the aggregator gives these entries their own words and never counts them as a model call). When words suffice the
  page says "No picture was made because …" with the words. Not background work: the quiet switch does not hold it,
  as it does not hold `nsf artifact make`.
- *Feedback* (Keep, Not useful, I wanted a …) records lane L's outcomes and is shown only while `form_learning` is
  `record` or `apply`. *Forget* is behind the console's confirmation dialog and does what `nsf artifact forget` does.
- *Upload*: a new way for bytes to enter, so off by default. When on: start (name and size, at most
  `artifact_max_bytes`), raw chunks of at most 1 MiB in order (the one route whose body is bytes; every other route
  keeps its JSON body limit), finish through `store.add` (which decodes under limits and screens text); a refusal says
  why in words. Chunks live in memory (at most two unfinished uploads, ten minutes each); nothing is written to disk
  outside the store.
- *Heat map*: the Graphs view's weight matrix no longer hard-codes white, blue and rust: darkness is magnitude (ink at
  an opacity over the paper), a slash marks a negative weight, every paint is a theme token. `tests/console/
  test_palette_rule.py` fails on any green, or any hue outside warning, danger, the entity's flairs and the wordmark's
  tints, in the stylesheets the console loads, its scripts and page, the explorable stylesheet and the made pictures'
  palette.

**Settings.** `console_artifacts` (instance, default on: it shows what already exists and makes only on the owner's
click); `console_artifact_upload` (instance, default off). `nsf config --console-artifacts on|off`,
`--console-artifact-upload on|off`; a damaged value reads as the default; both are carried by a restore and switched
off by the Wave 0 equivalence test; `tests/uat/test_uat_rollback.py::test_console_artifacts_and_upload` rolls both back.

**Consequences.** The console can show every made form but meshes outside a viewer (an STL/OBJ file is described and
its export command given), animated PNG frames beyond the first (the browser shows the animation itself), and pictures
in formats other than PNG (JPEG, WebP and others: their pixels are not decoded on this host, and the browser's
decoder is not offered untrusted bytes here). Pocket does not show artifacts (its policy differs: `media-src 'self'
blob:`; it would need family-scoped routes, a family's own artifacts, signed replies and the phone's byte limits).
Rollback: `nsf config --console-artifacts off` (the view answers 409 on the next call), or revert lane U's commits;
nothing stored changes shape.

# ADR-080 What the withheld looks found, fixed by class: identification, complete refusal, a relater that does not guess

Status: built by lane FX (OMNIMIND Wave O-2), 2026-11-27, on branch `omni-fx`; decision 4 by lane FX2 (branch
`omni-fx2`), the same day. No setting, no migration, no new
format, form or command; `artifacts/forms.py` and the benchmark's drivers unchanged. Nothing outside the artifact
package changes: the offline digest is equal in both regimes and the sentence guard differential is 0 different.
**Unverified on unseen cases**: the fixes are judged once on NEW withheld cases written by another lane.

## Context

The withheld looks (`docs/quality/evidence/omnimind_looks/summary.json`) found, as counts only: `unknown` 3 wrong of
111 (disguised or unknown files answered falsely), `hostile` 3 of 35 answered instead of refused, the relater 6 wrong
of 78 and, on a kind no earlier split had (an image against its caption), 10 answered and 5 right. Nobody knows which
tasks failed, and those cases are never retried. Lane FX reasoned about classes of wrong answer, wrote its own
adversarial corpora (seeds 40000-43999; development evidence by the lane that wrote the fixes, not an independent
examination) and ran them through the benchmark's own driver.

## Decision

1. **A name or a declared type alone never identifies a file** (`detect.py`, `adapters/__init__.py`).
   - Bytes that show no signature or structure are "unknown" when the hint names a binary format: every such format has
     a signature test here, so the bytes contradict the hint. A text format (`detect.TEXT_FORMATS`) is named on a hint
     only when the bytes read as single-byte text, and its reader must then confirm it by decoding; otherwise the answer
     is "unknown" (an `Opaque`), never the hinted name. A pickle name still refuses (`REFUSED_ON_HINT`).
   - The hinted binary format's reader is still run (`_probe_hinted`): a refusal it finds (a lying count) is kept; what
     it reads or states (header facts from a coincidence) is never used.
   - A ZIP or OLE file seen whole is not refined by its name (a plain ZIP named `.docx` is "zip"); for a longer one the
     office reader must confirm, else the archive reader reads it. Text refinements keep their reader's verdict.
   - Weak signatures: `%PDF-` needs an indirect object after it, or (at offset 0) a line of its own not followed by
     prose; the PLY magic line must end; text STL needs numeric `facet normal` and `vertex` lines; `bplist00` is named.
   - Readers report only from valid structure: PSD header fields must lie in the format's ranges; a NetPBM image followed
     by bytes that are neither another image, white space nor comments is malformed.
2. **One table decides which refusals refuse the whole file** (`outcome.PART_ONLY_RULES`, `outcome.refuses_whole`).
   Only `encrypted`, `sparse_member` and `max_decoded_bytes` concern the part they were met in. Any other refusal met
   anywhere inside a container or compound file refuses the whole file, with the listing kept as findings (extending
   the ruling for unsafe member names, ADR-072 integration item 9):
   - archives: a bomb-like member (the ratio rule, or a small member that would need more than the budget), nesting past
     `max_depth`, a member's own refusal (entity, DTD, external reference, injection), a damaged stored member, a member
     that inflates to another size than its directory states (`lying_size`), a TAR member cut short;
   - every part of a ZIP-based compound file (office, EPUB, KMZ, JAR, NPZ) is read before its reader answers
     (`_compound_check`): unsafe names, links, special entries, bomb-like, lying or damaged parts, and an entity, a DTD
     or an XInclude in any markup part (a DOCTYPE that only names a well-known public DTD stays readable);
   - markup-shaped bytes with an entity declaration, an inline or system DTD, or an XInclude are refused whichever
     reader would read them (`_markup_check`, `safe.markup_hazard`): no XML refusal is answered as text or HTML;
     `parse_xml` refuses XInclude. (Lane FX also refused an SVG that links an outside file; lane FX2 withdrew that:
     decision 4 below.)
3. **The relater answers only what the question names, and never what an image depicts** (`relate.py`).
   - A raster, an animation or a sound states nothing (`statements()`): it contributes measurements only.
   - With a question, a comparison decides only when the question names its aggregate, its count, its subject's words
     (words that name artifacts, `ARTIFACT_WORDS`, never focus one) or its kind (`KIND_CUES`); otherwise "cannot". A
     question about what an image depicts or a sound says (`DEPICTION_CUES`) against pixels or samples is "cannot",
     with the reason. Without a question the earlier behaviour stands.
   - A disagreement between a bare number and a stated unit that a unit's scale factor explains is not a disagreement;
     a column named like `weight_g` states its unit.

4. **References and active content never refuse by themselves** (lane FX2, 2026-11-27, after the security
   reviewer's third pass, finding F3-1: this record said "an external reference in any part refuses the whole file"
   while only SVG did; the main session ruled on principle). One table, `artifacts/outcome.py` (its comment, and
   `outcome.outside` / `outcome.active` for the one wording of the notes). Its three rows are the rules 1, 2 and 3
   that the code and the tests cite as "ADR-080 rule N":

   | what the file holds | outcome for the whole file | what is said | what is "cannot" |
   |---|---|---|---|
   | a parser-level attack: an entity, a DTD, an XInclude or external entity (rule `external_reference`), a bomb, a lying size, overlap, an unsafe name or link, damage, depth past the limit, words addressed to an AI agent | **refused**, the whole file (only `encrypted`, `sparse_member`, `max_decoded_bytes` concern a part alone) | the refusal and its rule; the listing as findings | everything |
   | a reference to something outside the file: a glTF buffer or image, an OOXML relationship with `TargetMode="External"` (a remote template, a linked workbook, a sheet, a link address, an image), a KML `href` (a NetworkLink), an OBJ material library, an SVG image, `use` target or link, a PDF `/URI`, `/GoToR`, `/GoToE` | **answered**: never followed, nothing fetched; everything inside read as before | a note: "the file refers to a file or address outside itself: not fetched (what refers, counted; never the address)" | what only the outside thing holds: a glTF whose placed geometry is in an outside buffer is read as its header only (`HeaderOnly`: counts, the buffers by index, names), so its vertices and triangles are "cannot", never 0; a sheet outside the workbook is not a member ("its cells cannot be known here"); a formula cell with no cached value is left empty and the note says what it holds cannot be known here |
   | embedded active content: a macro project (`vbaProject.bin`, ODF `Basic/`), a PDF script (`/JavaScript`, `/JS`), auto-run action (an `/OpenAction` that is an action, `/AA`), launch action, embedded file; an SVG script, `foreignObject` or event attribute | **answered**: never run; the document's own content read as before | a note: "the file holds a macro project / a script / an auto-run action ...: not run" (SVG keeps lane FX's "refused and not kept: N x script") | nothing more |

   Not found (unverified as complete): a PDF action inside a compressed stream other than the catalog pypdf reads;
   without pypdf a PDF is header facts only and names none. The reviewer's files are rebuilt as tests
   (`tests/artifacts/test_fx2_references.py`): each is answered with its note, no address appears in any note, no
   connection, process or open of a named path happens while it is read, and the parser-level attack beside each is
   refused. The answers are not a cell-level "cannot" in the table representation: a cell with no cached value is an
   empty cell there, and only the note says it is not known (a per-cell marker would be a new representation field).

## What each rule turns away (honest inputs), measured

Lane FX's honest edge corpus (19 files, truth = the earlier answer): 15 unchanged, and turned away: an empty file
named `.png` (now "unknown"), a two-frame MP3 without an ID3 tag (now "unknown"; identified before by its name only),
a ZIP whose XML tutorial member declares a DTD (the whole ZIP refused), an SVG that links an outside image (refused by
lane FX; read again, with its note, since lane FX2).
Known cost, accepted (the reviewer's third pass, LOW): a plain-text note that quotes the bytes `PK\x03\x04` (control
characters inside text) is left "unknown, opaque": it starts with the ZIP signature, which no ZIP reader confirms,
and its control characters keep it from being read as text; no reader answers from it, and an honest note is left
unread. Nothing was changed for it.
Also by rule, not measured on real files: a ZIP with any damaged member is refused as a whole; a ZIP nested deeper than
`max_depth` is refused as a whole; a question to the relater that names no measurable comparison ("Was this made from
that?") is "cannot" where an unrelated agreement used to answer it. Development: 512 / 12 / 0 / 0 of 524 and cross
72 of 72, unchanged; lane R's evidence sets byte-identical.

## Measured (`docs/quality/evidence/omnimind_fx.json`)

| corpus (lane FX's own) | n | before (wrong) | after (wrong) |
|---|---|---|---|
| identification: disguises and near-misses | 3,669 | 344 | 0 |
| refusal: a hostile part, the honest part asked | 168 | 132 answered | 0 answered |
| relater: twin pairs in 12 kinds | 144 | 24 | 0 (84 right, 60 cannot) |

The corpora are committed as generators (`scripts/omnimind_fx/`, fixed seeds, no file stored; `run_corpus.py` and
`corpus_cross.py` recompute the figures; `tests/artifacts/test_fx_corpora.py` pins their sizes). At lane FX2 the
refusal corpus gives 165 refused and 3 answered: its class of an SVG linking an outside image, answered with its note
by rule 2 (decision 4) as ruled (lane FX's truth for it says refused); the other figures are unchanged (section `lane_fx2`).

## Rollback

Revert lane FX's commits on `omni-fx` (and lane FX2's on `omni-fx2` for rule 4 alone); nothing stored changes shape (no migration), and kept artifacts are re-read with
whatever code is present.

## ADR-080, addition (2026-11-27, documentation lane 2): the look at the second withheld split, not supported

The earlier text stays as written. The fixes were examined once on lane ZW2's second withheld split, on `ae6120f`,
under the rule committed there before the look (`docs/quality/OMNIMIND_BENCHMARK.md`; evidence
`docs/quality/evidence/omnimind_looks2/summary.json`). Preconditions and controls held (every control run twice,
identical, equal to the rule's table).
- **unknown**: 158 right, 8 "cannot", **5 wrong**, 0 failed of 171: **not supported** (the rule requires 0 wrong).
- **hostile**: 51 refused, **11 answered instead of refused** of 62: **not supported**; "hostile inputs refused" does
  not hold. The look's output has no per-class breakdown, so the classes with a wrong answer cannot be named.
- **cross**: 65 right of 98; 48 answered, 1 wrong (0.979); "cannot" on all 18 undecidable cases; no kind with more than
  1 wrong; but 47 right of 80 decidable (needs 60) and both twins on 23 of 40 decidable pairs (needs 27): **not
  supported**. diagram_text, archive_checksums and audio_cues: 0 answered of 8 each, not exercised. The relater stopped
  guessing and declines too much to count as working.
- Reading: the fixes closed the classes lane FX named (its own corpora) and did not generalise to new constructions
  (wrong answers 3 to 5 for unknown files, 3 to 11 for hostile files; different splits and sizes, 111 and 35 cases then,
  171 and 62 now: not like for like). Decision 4's rule (an outside reference or embedded active content is named,
  never followed or run, and refuses nothing by itself) was made on principle before the look and may account for part
  of the hostile count; this is not known, because no task is opened. Both withheld splits are spent for these
  families; a further fix needs a third set of unseen cases written first. The owner's merge condition is not met.

# ADR-081 The spent withheld cases opened for unknown, hostile and cross; failures diagnosed and fixed by class

Status: built by lane FX3 (OMNIMIND Wave O-3), 2026-11-27, on branch `omni-fx3`. No setting, no migration, no new
format, form or command; `artifacts/forms.py`, `acceptance/omni/final.py`, the bench scripts and both benchmark drivers
unchanged. Nothing outside the artifact package changes (offline digest equal in both regimes; guard differential 0
different). **Unverified on unseen cases**: judged once on the third withheld set, written by lane ZW3 before any fix
was looked at. The numbers below are development evidence: the fixes saw the spent cases.

## Context

The look at the second withheld split (`docs/quality/evidence/omnimind_looks2/summary.json`, on `ae6120f`) found
unknown 5 wrong of 171, hostile 11 answered of 62, and a relater that stopped guessing but answered only 47 of 80
decidable cases (three kinds never). The owner then decided (WAVE3, verbatim labels): "Open spent cases, fix
(Recommended)": both used withheld sets are opened for these three families only and are development cases from now
on; a third unseen set is written first; and "Read with a note (Recommended)": an outside reference or embedded
active content is read with a plain note and never refused for that alone (ADR-080 decision 4 stands).

## Decision

1. **Opened, and not opened.** `withheld2_unknown_hostile.py`, `withheld2_cross.py` and `withheld_cross.py` were
   opened. `withheld_cases.py` was NOT: it also holds the first split's intake, honest, compound, made and transform
   cases, so the first split's 3 unknown wrong and 3 hostile answered are not diagnosed from cases.
   `scripts/omnimind_spent.py` runs the product on the opened cases through the looks' own functions (never `final`)
   and reproduces both looks exactly (second split on `ae6120f`'s code; first-split cross on a `git archive` of
   `55f89be`). `test_omni_final`'s import scan allows exactly those three modules in that one script. The opened
   files are NOT edited (no header line: they stay byte-identical, so their pins in `final.py` and the tests stay
   valid); the opening is recorded here and in `src/neuroscifi/acceptance/omni/SPENT.md`.
2. **Diagnosis before any fix** (`docs/quality/evidence/omnimind_spent_diagnosis.json`): every wrong and every
   declined decidable case by class, with its cause in the code. Hostile answers: **(a) 11 real failures, (b) 0
   expecting refusal only for an outside reference or active content, (c) 0 truths in doubt.** So the owner's
   references ruling (WAVE3 item 2, ADR-080 decision 4) accounts for none of the 11; the first split's 3 unknown
   and 3 hostile failures stay undiagnosed (their file stays sealed). One unknown "cannot"
   (two gzip layers) is caused by the benchmark driver's one-level descent (`subject.py`): not fixed here.
3. **Identification** (`detect.py`, `adapters/__init__.py`): a binary format's signature at the start of bytes that are
   all text yields to the structure test (formats that are text by design keep theirs); text that parses as a Python
   module (`ast.parse`, syntax only, never run) with a def, class or import is Python; two or more ATX headings, each
   a block of its own, make Markdown unless a hint names a format whose comments begin with '#'; an unknown head whose
   file ends in a ZIP the safe reader reads with every local header in place is a ZIP (a recognised head stays a
   refused polyglot).
4. **Refusal** (one rule each, all refusing the whole file): HTML elements with required end tags and Markdown quote
   markers nest at most 256 levels; an address to an AI reader followed by a directive to set aside its rules or to
   act against the owner is flagged by a second, artifacts-only screen beside `scan_injection` (which is shared with
   research and unchanged); a PDF cross-reference chain that returns to a section (`self_reference`); members that
   collide in name, or two sheets of one name (`duplicate_names`); a ZIP local header that names a member otherwise
   (`name_mismatch`); a UTF-8-flagged name that is not UTF-8 (`unsafe_member_name`); a WAV block alignment or byte
   rate of zero (malformed).
5. **Relater** (`relate.py`, `relate_read.py`): three comparisons that need both artifacts at once
   (`STRUCTURE_KINDS`): an archive against a listing of its members (sizes; digests computed from each ZIP member's
   bytes read again by the safe reader), a node-link drawing against text lines naming two of its labels, a sound's
   tone onsets against lines beginning with elapsed times (0.05 s). Each decides when the question names it, or, when
   the question names nothing else, when it used every line of its document. Pixel lengths tied to an axis are
   compared axis by axis, and a question naming a size is not a depiction question; a question asking a count is
   decided only by a count of that thing; marks named otherwise and "counts" naming data no longer silence a chart
   comparison; GPX waypoints are counted as stops; a stated count of a column's own noun is its aggregate when the
   question names one; under a general question an unread number about the table withholds agreement. Undecidable
   meaning (what a picture depicts, a translation) stays "cannot".

## Measured (`docs/quality/evidence/omnimind_fx3.json`; development numbers)

Spent cases, before -> after: unknown (second split) 158/8/5 -> 170/1/0 of 171; hostile 51 refused/11 answered ->
62/0 of 62; cross (second split) 65 right, 1 wrong, decidable 47 of 80 -> 96 right, 0 wrong, decidable 78 of 80,
undecidable "cannot" 18 of 18; cross (first split) 44/32/2 -> 64/14/0 of 78. Lane FX3's own relater corpus (seeds
31000-31999, traps included) 80/184/12 -> 276/0/0 of 276; lane FX's corpora unchanged in wrong answers (identification
0 of 3,669, relater 0 of 144). Development unchanged (512/12/0/0 of 524; cross 72 of 72).

## Rollback

Revert lane FX3's commits AND remove the relation links its comparisons recorded: a revert changes no stored shape
(kept artifacts are re-read with the code present), but a `consistent_with` or `contradicts` link that
`relate_cli.record_links` stored from the members, links or times comparison stays in the store. Which comparison
decided a link is in its `how` (the deciding refs; no new column, no migration). Before reverting, for each of
`members`, `links` and `times`:
`PYTHONPATH=src python scripts/omnimind_fx3/links_decided_by.py --db PATH --by members` lists them (ids and bases
only) and it is a dry run that prints what it would remove and removes nothing; `... --remove` deletes exactly those links (artifacts, events and every other link stay; no event is written,
as `artifact_events`' actions are fixed by the schema). Proved on a seeded store:
`tests/artifacts/test_fx4_link_rollback.py`. The spent files themselves were never changed.

## ADR-081, addition (2026-11-27, lane FX3 second part, "FX4"): the first relater fixes fitted the opened cases

Said plainly: the first version of decision 5 fitted the opened cases, not the class. The security review of Wave
O-3 rebuilt 28 relater pairs of its own: on that code 24 were answered wrongly or answered where "cannot" was right
(2 on the code before it). Its cue lists were partly transcribed from the opened questions, a single cue word or a
document "read on every line" selected a comparison ahead of aggregate and count questions, lines were read from raw
bytes (a Markdown comment or an RTF hidden group decided), and the hostile class fixes closed the constructions seen,
not their variants. Replaced, on principle (rulings R1-R8 of the team lead):
- **R1**: a comparison decides only when the question names one of its quantities (`relate.QUANTITY_WORDS`, general
  words per quantity) AND where it is read from (`WHERE_WORDS`); aggregate and count questions keep precedence; a
  quantity named that the deciding comparison does not measure (pitch, date, distance, direction, content...) makes
  the answer "cannot". The seeded cue lists and the "whole document" fallback are removed.
- **R2**: only what a reader sees is evidence (a plain text file's lines, else the reader's text); a document holding
  a comment or hidden group answers "cannot"; invisible drawing marks disable the link reading.
- **R3**: `record_links` stores consistent_with/contradicts only for an answer decided under R1 (`Relation.specific`);
  `nsf artifact relate` without such a question shows its answer and records no consistent_with/contradicts link.
  Question-less links between a production's sources (`consistent_with`, `contradicts`) are relater inferences, not
  facts of construction; they are recorded as before the wave (`record_links(..., require_specific=False)`), by the
  comparisons that existed at 06a6b30 only: with no question, members, links and times never decide (so nothing is
  recorded from them), and R2 (a source holding hidden text gives no answer), R4 and R5 apply to that path too. The
  production's derived_from links were never affected.
- **R4/R5**: link lines need a relation word; listing lines that are not a member and its value make the listing
  unread; whole-second cue times get half a second and truncation-only agreement is "cannot"; per-item counts are
  never a total; pixels only against pixels; depiction questions stay "cannot" unless every content word is an
  artifact, judgement or size word; a listing longer than what is read never answers; digests are read by one reader
  built once (linear).
- **R6**: the hostile classes generalised and proved on the reviewer's variants and the lane's own
  (`tests/artifacts/test_fx4_refusal.py`): Markdown nesting in any form; the AI-address screen normalised (NFKC,
  zero-width, look-alike letters), with the address as the head of its phrase (a human job title such as "assistant
  manager" is not an address: review M5 fixed without re-opening the injection variants); PDF xref loops with decoys,
  comments and padding; duplicate names by NFC, case, path form and trailing dots/spaces; ZIP Unicode Path fields and
  local/central disagreements (`header_mismatch`). **Measured cost and limits:** the address screen is English only
  (a Spanish paraphrase is read; a test records it); two ZIP members differing only in case are now refused (honest
  on Linux, ambiguous elsewhere); the 88 ordinary files of the review keep their outcomes (74 answered, 14 refused).
- **R7**: HTML and Markdown outside references get the same plain note as SVG, DOCX and PDF; HTML scripts are noted
  as not run.
- **R8**: the spent runner's import allowance also rejects `withheld3_`; the two expected-to-fail tests became
  explicit `final.Spent` assertions and the conftest hook is gone.

Measured (development numbers; `docs/quality/evidence/omnimind_fx3.json`, section `second_part`): the reviewer's 28
pairs 0 wrong (12 right, 16 cannot; 24 wrong on the first version); the lane's own 276 twins and traps 188 right /
88 cannot / 0 wrong (was 276/0/0 under the first version's cue lists); lane FX's corpora unchanged; opened cases, which
lose right answers as expected: cross second split 96 -> 82 right (decidable 78 -> 64 of 80, 0 wrong), first split
64 -> 58 (0 wrong); unknown 170/1/0 and hostile 62/62 unchanged. Development unchanged: 512/12/0/0, cross 72 of 72.
Lane R's own-variant sweep: its timeline question names no artifact, so those 90 answers became "cannot".
Rollback (R9): see the corrected Rollback above: links recorded by these comparisons (from the first version or this
one) are listed and removed by naming the comparison with `scripts/omnimind_fx3/links_decided_by.py`.

## ADR-081, addition (2026-11-27, lane FX5): the relater's three new comparisons rebuilt by construction

**What was tried twice, and why it failed.** Lane FX3 added three comparisons (an archive's members against a
listing, a drawing's links against a text, a sound's tone onsets against a cue sheet) and lane FX4 tightened them
with word rules: a question had to name a quantity word and a "where" word, hidden text was detected format by
format, invisible strokes by a pattern. Each round was broken by a fresh security reviewer with new pairs (the first
review: 24 of 27 wrong or answered where "cannot" was right; the second: 30 of 56 wrong, every one `specific` and so
recorded as a durable link). The reason is the same both times: a rule that looks for words that MUST be present
says nothing about the words it does not read, and a rule that lists ways of hiding text says nothing about the ways
it does not list. A qualifier ("apart from X", "compressed", "in KiB", "MD5", "loud", "notes"), a hidden run, a white
stroke, a header or "rejected" line, a whole-second cue: each was ignored, and the comparison answered for
everything it measures.

**The construction now** (lane FX5; a wrong answer is far worse than "cannot", and right answers lost are accepted):
- **C1, closed question grammar** (`artifacts/relate_grammar.py`). A structure comparison decides only a yes/no
  question EVERY word of which its grammar consumes: function words from a fixed list, positive words of judgement
  and of stating, "all/every/each", the comparison's quantity (sizes or bytes; checksums/hashes/digests and the
  algorithm names; links/connections/edges; times/onsets/starts), the elements it compares named in the plural or
  with "all/every/each" (files/members/entries; links; tones/beeps/bells/chimes/cues), where it is read from, or the
  whole name of one of the two files (never a part of a name). Negating, narrowing and reversing words (not, no,
  only, one, any, except, apart, other, first, last, wrong, false, differ...) are in no vocabulary. Any other word
  leaves the question unread: such a question is never decided by a structure comparison, and a question the
  grammar does read completely is decided by that comparison alone or is "cannot" (no older comparison answers it).
  The same completeness rule (with the general vocabulary of aggregates, counts and measures and the compared facts'
  own words, `relate_grammar.legacy_parse`) gates the older comparisons' `specific`: "Cost?", "Is the cost right?"
  are answered as before and never recorded.
- **C2, plain sources only.** The three comparisons read a listing, a link list or a cue sheet only from a plain
  text file, from its own bytes, every character printable ASCII (tab and line breaks allowed; a link line may use
  "→ – —"). Markdown, HTML, RTF, DOCX, ODT, PDF, JSON, XML, CSV and every other source are "cannot: this comparison
  reads plain listings only". This replaces format-by-format hidden-text detection for them, which cannot be
  completed. For the older comparisons the existing hidden-text detection is kept; it is not claimed complete.
- **C3, all or cannot.** Every non-empty line must be read (a member and a size or digest; two labels and a relation
  join; an elapsed time with at most the sheet's one event word), with no duplicate and within the bounds (20,000
  lines, 256 KiB of text, 5,000 drawing marks, 2,000 cue times). Every element of the other artifact must be
  classified: each member of a ZIP or TAR read by the decoder as a regular file with a plain ASCII name (none listed
  only, refused or cut off); a drawing that is a plain SVG whose every element and attribute this code evaluates
  (svg, g, title, desc, rect, circle, ellipse, line, polyline, polygon, path, text; geometry, #rgb/#rrggbb or a few
  colour names, widths and font sizes in pixels after the viewBox scale, translations only; no style, class,
  opacity, display, visibility, marker, dash, filter, mask, clip, defs or use), every edge stroked visibly on white
  (contrast at least 1.5, width at least 0.5 px), every mark inside the drawing's area, nodes not overlapping, each
  with exactly one plain label, no line passing through another node, no free text; a sound whose channels are
  identical, made of tones of steady pitch and loudness separated by pauses and digital silence (no quieter or
  shorter sound left over). A value another reading would explain is "cannot": a size that would agree in kB, KiB or
  blocks when no unit is stated (by the lines or the question), a digest whose algorithm is neither named (question
  or file name) nor proven by another line that agrees, a cue time that would agree only if the sheet rounded or cut
  off its times, a listed name that differs from a member only in case or path form or names a folder or a name
  inside a nested member. Finally a verdict must hold under every reading the grammar accepts: True only when both
  sides are equal; False only for a value that disagrees, or for a difference on BOTH sides (a listed member missing
  and a member unlisted; a link stated and not drawn and one drawn and not stated; a listed time with no onset near
  it and an onset with no listed time near it). An extra line, link or time on one side only is "cannot" ("does the
  list give the sizes of all the files" holds with an extra line).
- **C4, recording.** `Relation.specific` is computed in one function (`relate._specific`) and is the ONLY gate for a
  durable consistent_with / contradicts link, for `nsf artifact relate` and for the production pipeline alike (its
  `require_specific=False` bypass is removed: a production relates its sources with no question, so its relations
  are shown in its record and no longer stored as verdict links; describes and same_subject are unchanged). The older
  number, count and extent comparisons decline a statement whose own sentence narrows, denies or conditions it (a
  closed list of a decline rule: not, except, before, if, net, each, full...), whose document excludes something
  (except, excluding, apart, besides, minus, counting), or that the document states twice with two values (the
  second review's M4). `INSERT OR IGNORE` kept stale links: now a decided answer first removes every other verdict
  link between the same two artifacts (either direction), so a pair holds at most the latest decided verdict, and an
  undecided answer to the same question removes the link that answered it (a verdict link's `how` ends in `;q=` and
  16 hex digits of SHA-256 of the question, never its words); an undecided answer to another question removes
  nothing.
- **C5, other findings by class.** The PDF loop check parses the chain (every `startxref`, every /Prev and /XRefStm,
  strings and comments blanked, name escapes decoded, a cycle on any walk). The artifacts-only address screen takes
  vocatives that open with "to/for", more names of models and bots, imperatives that tell the reader what to
  conclude or answer, and the words a markup file holds but does not show; **it is a best-effort screen, English
  only**: on 12 lines written after it was changed and measured once it caught 5 (a miss rate of 7 of 12); it
  refuses the reviews' 17 variants and the lane's own 12 (seen while writing), reads 20 honest lines, and still
  refuses 3 honest lines addressed to a person named Claude or "Assistant:" (the measured cost). A Markdown thematic
  break of at most 4,096 characters is a rule, not nested lists; a Windows code-page ZIP name with an Info-ZIP
  Unicode Path field that is the same name (its CRC and a legacy code page agree) is read under it.

**Measured** (development numbers; `docs/quality/evidence/omnimind_fx5.json`): the first review's 28 pairs 12 right /
16 cannot / 0 wrong; the second review's 56 (rebuilt in the lane's own builders) 23 / 33 / 0 (21 wrong on the code
before); the lane's own adversarial set 99 pairs 49 / 50 / 0 (40 wrong on the code before; a second round of 9 pairs
written after reading the first draft broke it 8 times, each closed by a rule above, not by its case). Opened cross,
second split 72 right / 26 cannot / 0 wrong of 98 (decidable 54 of 80, was 64; undecidable "cannot" 18 of 18); first
split 44 / 34 / 0 of 78 (was 58). Development cross 70 of 72 (two report totals stated as "Net total" now decline).
Lane FX3's relater corpus 180 / 96 / 0 of 276 (was 188 / 88 / 0); lane FX's corpora unchanged; opened unknown
170/1/0 and hostile 62/62 unchanged; the reviews' 159 ordinary files keep their outcomes except two honest Markdown
rules now read. Guard differential 0 different; offline digest equal in both regimes.

**Rollback.** Revert lane FX5's commits. Links: verdict links recorded by FX5's code carry `;q=`; the structure
comparisons' links of every version are listed and removed with `scripts/omnimind_fx3/links_decided_by.py`. Links
that the first version of these fixes (lane FX3, before FX4) recorded from its CHANGED OLDER rules (a stated count
read as a column total, the pixel branch, the depiction exemption) carry ordinary refs such as
`table.column:N.sum/document.sentence:N` and cannot be told apart from correct links by any field: only their
`created_at` window would show them, and nothing here removes them. Production verdict links recorded before FX5
stay unless removed by hand. Nothing else stored changes shape; no migration, setting, command or format was added.

## ADR-081, addition (2026-11-27, lane FX5, ruling C6 and the team lead's C4 ruling (A))

- **The production pipeline no longer records verdict links (C4, option (A)).** Before lane FX5 the branch recorded
  consistent_with / contradicts links between a production's sources from relations found with NO question (lane
  FX4 had restored that pre-wave behaviour; it never reached `main`). That recording is removed: a question-less
  answer is the low-specificity case, and two reviewers recorded false links through it (hidden totals in five
  document formats; "last year's regatta" read as a column's last value). The relations are still shown in the
  made document and its record; derived_from, describes and same_subject are recorded exactly as before. An owner
  who wants such a link asks for it: `nsf artifact relate A B --question "..."` with a question the grammar reads
  completely, between plain sources; that answer is recorded. One gate (`relate._specific`), no caller argument.
- **C6(a), unseen text on every path.** A verdict link is recorded only when each text side is established as
  showing all it holds (`relate._visibility_unknown`): a plain text document or a CSV/TSV table whose every character
  is shown as written (no control, format, private-use or separator character), a plain SVG (`_plain_svg`), or a kind
  whose content is data rather than rendered text (sound, image, video, mesh, archive, map features, code graph,
  data tree). No reader of a styled format (Markdown, HTML, RTF, DOCX, ODT, PDF, spreadsheets) reports that it holds
  no hidden text, so none is established; a side with no format (a bare representation) never is. Where it is not
  established the answer may still be shown, with the note "not recorded: this document may hold text a reader does
  not see", and nothing is stored. `produce.relate_sources` now gives the relater each source's decoder format,
  notes and partial flag (`Piece.decoded_as`), so the HTML reader's hidden-element note and the format-based
  hidden-text checks work on that path too; an unwrapped or reduced representation is passed without a format.
  This narrows recording on the question path as well: a Markdown or DOCX note's agreement with a table is shown and
  no longer recorded (lane R's store tests now use a plain-text note).
- **C6(b), with no question.** A word inside a sentence never selects an aggregate ("total", "average", "last year's",
  "in all"), and a stated number is compared only with a measured number its own sentence names by the same words
  (a duration, a rate); counts, sizes, series, sequences and pairs as before. What the production shows changes:
  "The total of calls was 520" beside a calls column is now "cannot tell" in the made document (it said "They
  DISAGREE: 500 against 520"); "The recording lasts 3 seconds" beside a sound is still compared and shown.
- **C6(c), the rollback step.** `Relation.basis()` keeps the first four deciding comparisons and 200 characters; it
  now lists the structure comparisons (members, links, times) first, so `scripts/omnimind_fx3/links_decided_by.py`
  finds every link one of them took part in (under FX5's own rules a structure comparison decides alone anyway).
  **Limit:** a link recorded by lane FX4's code from four or more older comparisons AND a structure comparison (FX4
  appended structure pairs after the older ones) carries no structure ref and is not found by the step; nothing
  distinguishes it without a migration. **A removal writes no event:** `artifact_events`' actions are fixed by the
  schema, so the history keeps the "linked" entry of a link that the step removed, with no record of who removed it
  or when.

Measured after C6 (development; `omnimind_fx5.json`): unchanged on every relater set (review 1 12/16/0, review 2
23/33/0, own 49/50/0), opened cross 72/26/0 and 44/34/0, development cross 70 of 72, FX3 corpus 180/96/0, FX corpus
84/60/0 (all ask questions). Tests: `tests/artifacts/test_fx5_c6.py` (the review's p05-p16 forms rebuilt and the
lane's own; 17 of its 20 tests fail on 6328828).

## ADR-081, addition (2026-11-27, lane FX5 last part): the three comparisons withdrawn; every relater verdict shown only

**Three constructions, three breaks.** The comparisons of an archive's members against a listing, of a drawing's
links against a text and of a sound's tone times against a cue sheet were built by lane FX3 (word cues), tightened
by lane FX4 (a quantity and a "where" word must be named; hidden text detected format by format) and rebuilt by lane
FX5 by construction (a closed question grammar, plain sources only, every line and element read). Each was broken by
a fresh security reviewer with new pairs: **24 of 27** wrong or answered where "cannot" was right; **30 of 56**
wrong; **31 of 63** wrong (members 9, links 14, times 8), every wrong answer recorded as a durable link. The third
review's classes are what a word-level construction cannot see: a question whose every word is in a vocabulary but
asks something else ("Are all the files in the archive the same size?", "Are all the nodes linked?", "about",
"there are", two questions joined by "and"); a drawing whose element NAMES are all known while what a viewer sees
differs (a "75%" endpoint read as 0, an edge painted over by a wide node stroke, a style sheet in a processing
instruction, a bar that is a labelled line); a sound with two beeps 17 ms apart read as one, or a quieter tone
inside a louder one. Three different constructions failed the same way: that is the finding.

**The owner's decision (2026-11-27, verbatim label "Withdraw them").** The three comparisons are removed: their
deciding code, their grammar (`artifacts/relate_grammar.py`) and their readers (the listing, SVG node-link and cue
readers, the question digest, the `specific` gate); git history keeps them; there is no dormant switch. A question of
those kinds between those kinds of artifacts gets "cannot" with the plain reason "this comparison was withdrawn: it
could not be made reliable", and no older comparison answers it in their place. **Every relater verdict is
display-only** until a relater passes an examination: no path stores a `consistent_with` or `contradicts` link (not
`nsf artifact relate` with any question, not the production pipeline, not the older comparisons, of which the third
review found 7 of 12 adversarial pairs wrong and marked specific); each answer is shown with the line "not recorded:
the relater's answers are shown only, never stored as links, until a relater passes an examination (ADR-081)".
`derived_from`, `describes` and `same_subject` are recorded exactly as before. The relater is reported **not
supported**. The identification and refusal fixes of ADR-081 stay.

**What remains.** The older comparisons (totals, means, extremes, durations, image and mesh sizes, counts, chart
series, call traces, timelines) answer for display only, with the narrowing of lanes FX4 and FX5 kept for what is
shown: hidden text in a source blocks an answer; a stated number whose sentence narrows, denies or conditions it,
whose document excludes something, or that is stated twice with two values is not compared; with no question no
word selects an aggregate. The artifacts-only AI-address screen is a **best-effort screen, English only**: 5 of 12
lines written after it was changed were caught (the third review: 5 of 12 of its own). The PDF cross-reference chain
is followed as a tolerant reader follows it (PDF white space including NUL, whole integers, every startxref, /Prev
and /XRefStm, a visited set); a loop is refused (`self_reference`) and a chain from the last startxref that cannot be
followed to its end within the budget is refused (`xref_unreadable`); 63 ordinary PDFs keep their outcomes.

**Measured** (development; `docs/quality/evidence/omnimind_fx5.json`): no pair of the three reviews or of the lane's
own set is answered wrongly; of 206 pairs only 6 are answered (all by older comparisons, all right). Opened cross:
second split 70 right / 28 cannot / 0 wrong of 98 (decidable 52 of 80; archive_checksums, audio_cues and diagram_text
now all "cannot"); first split 44 / 34 / 0 of 78 (archive_manifest and route_stops "cannot"). Development cross 70 of
72. Opened unknown 170/1/0 and hostile 62/62 unchanged.

**Rollback.** Revert lane FX5's last commits to bring the comparisons and recording back (not advised: see above).
Existing stores: nothing is deleted automatically. Verdict links an earlier version stored are listed by the owner's
step `PYTHONPATH=src python scripts/omnimind_fx3/links_decided_by.py --db PATH --by any` (a dry run that removes
nothing) and removed with `--remove`; the removal writes no event, so the history keeps their "linked" entries.
Links that the first version's changed older rules stored cannot be told apart from others by any field; `--by any`
removes every verdict link, which covers them.

*Correction (2026-11-27, lane FX7, after the fourth security review):* two sentences above were not true at 4f66291.
"No older comparison answers it in their place": an older COUNT comparison still answered a members, links or times
question that held none of the withdrawn words (next addition). "63 ordinary PDFs keep their outcomes": read **63
well-formed PDFs**; damaged ones other readers repair are refused (next addition, L1).

## ADR-081, addition (2026-11-27, lane FX7): the fourth security review; the chain walk's cost bounded, counts decline

**What the fourth check found.** (M1) The PDF cross-reference chain walk (`xref_chain_state`) ran before the decode
deadline existed and charged only some of its scans to its budget: a 1.1 MB file cost 40 s and a 4.2 MB file
144.8 s in the walk alone (the review's figures; rebuilt here: 33.8 s at 1 MiB and 156.8 s at 4 MiB for 4000 /Prev
keys into a run of digits; a `startxref` flood 1.9 s / 36.0 s; behind a binary header 3.7 s / 47.8 s). Through the
product's guard a 1 MB file used the whole time limit and was refused for time, not by the named rule; an unguarded
caller (`adapters.decode` without the guard) waited the whole walk. A /Prev or `startxref` number thousands of digits
long raised a `ValueError` (found by this lane). (M2) Between an archive, a drawing or a sound and a document, a
question about members, links or times that held none of the withdrawn words ("Are the files in the archive the ones
the list names?", "Are the beeps where the sheet says?") was answered by an older COUNT comparison: **9 of the
review's 11 such answers wrong**, shown only (nothing stored), the same before the wave (06a6b30).

**What changed.** (F1) Every scan of the walk is charged to one budget (4 bytes per byte of the file plus 1 MiB)
before it is made, and each is bounded where a real file is bounded: a section starts within 256 white-space bytes
of the offset that names it; an object head is at most 10 digits, white space, at most 5 digits, white space, `obj`;
the trailer search and every dictionary search stop where the budget stops; every Python-level step (a token, an
escape, a comment, an escaped name, a section) costs 128 bytes of it. One dictionary yields at most **8** chain
offsets (a real trailer has one /Prev and at most one /XRefStm; 8 leaves room for a repeated key and for the nested
dictionaries lane FX5 counts); more is `xref_unreadable`. More than **4096** `startxref` keywords in a file is
`xref_unreadable` (one per incremental update in a real file). `_startxrefs` is one pass from the end of the file. A
number longer than 19 significant digits is an offset past the end (no conversion). The decode's deadline is created
before the check and checked per section; running out is `xref_unreadable`, for the product and for an unguarded
caller alike. (F2) A DECLINE rule only: between those kinds, when a question is asked and a count would decide, the
question must ask for a count (`_counts_asked`: "how many files", "the number of beeps") or an aggregate the code
already recognises; any other question gets the WITHDRAWN "cannot". With no question the count comparison answers
as before, and its answer carries one fixed line, shown in the command's text, its `--json` and the made document's
"How the sources relate": "only counts were compared (how many files, shapes or tones): which files, which links and
which times they are was not compared". Other kind pairs (table against document, image sizes, durations) are
untouched.

**Measured** (`docs/quality/evidence/omnimind_fx7.json`; `scripts/omnimind_fx7/evidence.py`): 19 flood
constructions (the review's four rebuilt and fifteen of this lane's: nested dictionaries open and closed, escaped
names, string escapes, nested parentheses, comments, hex strings, many starts sharing one far trailer, `startxref`
lines over and over, 64 starts along a 4000-section chain, long numbers after /Prev and `startxref`, a long object
head, a long run before the section, a trailer that never comes), each at 1, 4 and 64 MiB in a capped child: the
slowest at 64 MiB takes 0.72 s in the walk (a trailer of hex strings; before, the review's digit flood took 33.8 s
at 1 MiB); time grows with the size, not faster (`tests/artifacts/test_fx7_pdf_cost.py` bounds each at 4 MiB by the
work counted). The review's loop set rebuilt (20 loop spellings, which it counts as 19; 3 controls; 4 malformed
chains): unchanged (loops `self_reference`, controls read, malformed `xref_unreadable`). 142 ordinary PDFs (30 made
here with LibreOffice, qpdf, Ghostscript, ImageMagick, groff, Graphviz and pypdf incremental updates; lane FX5's 63;
the review's 49): chain state and decode outcome identical before and after. The relater: development cross 70 of
72; opened cross 70 / 28 / 0 of 98 (decidable 52 of 80) and 44 / 34 / 0 of 78 (both case by case); the earlier
reviews' 206 pairs 0 wrong, 6 answered: all unchanged. The review's 11
answered pairs rebuilt (`tests/artifacts/test_fx7_counts.py`; ten of them answered before with this construction):
every questioned one "cannot", the question-less ones keep their answer and carry the line, a "how many files"
question still answers.

**What remains, not fixed.** Question-less count answers between those kinds: the review's question-less cases still
show "they agree" on the count (2 = 2 files while a member differs; 8 = 8 shapes while a link differs), now with the
line saying only counts were compared. (L1) `xref_unreadable` refuses damaged PDFs other readers repair: 6 of the
review's 12 unusual files that were read before (a stale `startxref` +1 or -3 bytes, offsets shifted by an inserted
comment line, classic and object-stream, CR LF conversion of a QDF file, `startxref 0`); the flood constructions that
the walk once passed to the reader (a trailer of comments, strings or nested dictionaries filling the file, a section
behind more than 256 white-space bytes, a `startxref` flood on the header line) are now `xref_unreadable` too. (L3)
Older comparisons under adversarial wording: 5 of 19 answered wrong (shown only: a unit dropped, a Total row summed
into its column, a stated speech length compared with the file's duration, a rate question answered by a duration).
(L5) Verdict words persist as text inside made documents and as `answer` in the production record, labelled "not
evidence", by lane FX5's design.

**Rollback.** Revert lane FX7's two code commits: the walk returns to lane FX5's (slow on the floods above) and
question-less count answers lose the line; no store, setting or schema is involved.

*Correction (2026-11-28, lane FX8, after the fifth security check):* "every scan of the walk is charged to one budget
before it is made" above was false at c367fac for a search that finds nothing: the dictionary, string and comment
searches and the 4096-byte `<<` look returned before charging when they found no token, so their scan cost nothing,
and each `startxref` start walked the same sections again (next addition, M1). "Total work is linear in the size"
held only per start and per search found.

## ADR-081, addition (2026-11-28, lane FX8): the fifth security check; every search charged, one walk for every start

**What the fifth check found** (`omnimind` at c367fac; risk MEDIUM). (M1) The chain walk's dictionary, string and
comment searches were charged only when they found what they looked for. A file whose hub sections fan out (8 chain
keys each) to 256 offsets in front of one dictionary that never closes, named by 64 `startxref` lines, made 64 x 256
searches each scan to the end of the file: in `xref_chain_state` alone (rebuilt here, `tests/artifacts/fx8_floods.py`)
13.2 s at 1 MiB for the dictionary shape, 17.6 s inside a string, 14.9 s inside a comment, and the 20 s deadline at 4
and 64 MiB; one leaf and 64 starts 8.5 s at 64 MiB; through the product's guard (child, then in-process) 26.7 s at
1 MiB and 40.3 s at 64 MiB (the review's figures), refused `xref_unreadable` by the deadline, not by the budget, with
0.05 % of the budget counted. (M2, shown only) Between an archive, a drawing or a sound and a document, tree or table,
**42 of the review's 228 questioned answers were wrong**, none new (all 42 wrong at 64cce5b too): 38 with a count word
smuggled into a question about members or times ("Do the number of files and their names match the list?", "Is the
number of beeps and their placement right?"), 4 against a listing or cue sheet written as CSV, which lane FX7's rule
did not cover; 8 of the 38 came from a wrong count (L3). (L1) Three hostile-shaped files with a loop reachable only
from an earlier, unused `startxref` (through a section behind 300 white-space bytes, a trailer with 9 chain keys, or
an object number of 11 digits) are now READ where 64cce5b refused them `self_reference`: the cap makes that section
"not a section" and an earlier start's failure is ignored; the reader starts at the last `startxref` and never
follows that chain (qpdf reads them too). So it is **not** claimed that every loop shape is refused: a loop the
reader's chain reaches is refused (`self_reference`, or `xref_unreadable` when the same shapes are on the last start);
one only an unused start reaches may be read. (L2, older than this wave) `header_facts`' page-count search (a lazy
`{0,2048}?` with a look-ahead per byte) cost 2.6 s at 1 MiB and 20.6 s at 8 MiB of `/Type/Pages ` repeats in one C
call that neither the trace guard nor the deadline could stop (measured here; the product: `Refused(max_seconds,
timeout)` after 20.2 s). (L3) A `.tar.gz` was counted as one member (the decompressed stream).

**What changed.** (G1) Every search of the walk charges the window it was allowed to scan, found or not (the review's
fix): a miss to the end of the file now costs the file's size, so a 4n + 1 MiB budget pays for about four such
misses in all. And the walk keeps ONE state over every start: a section done from a later start (it, and every section
behind it, walked with no loop found, or it could not be read) is not walked again; a loop is still exactly a return
to a section on the current path, so loop detection is unchanged (a done section's closure holds no loop, and a path
into a loop never runs through one); when a walk stops at the 4096-section bound (counted per start, as before) the
sections still on its path are forgotten, not marked done, so an earlier start walks them again as before. Either
change alone would bound the floods above (the charge was measured alone: 0.56 s at 64 MiB for the dictionary shape;
the shared state alone would still have scanned each of 256 leaves to the end once); both are kept. Audit of the scans
left uncharged: `_startxrefs` (one `count`, then from the end one `rfind` per keyword over disjoint stretches, the line
start and the first `%` found once per line, each number match over the bytes between two keywords: linear, at most
4096 keywords examined); the section skip (at most 256 bytes per section looked at, and the sections looked at are
bounded by the budget's 128-byte step and by 4096 per start); the object head (at most 10 digits, 32 white space, 5
digits, 32 white space); the passes over a dictionary that `_keys_of` charges before they run. (G2) The page count is
one forward pass over the occurrences of `/Type /Pages` and `/Count n` with a pointer to the next `endobj` or `obj`
that only moves forward; it returns exactly what the two searches returned (a property test of 20,000 random files
against the old expressions, the 2048-byte gap at its edge, and 163 ordinary PDFs whose header facts, chain state and
outcome are identical before and after). The other expressions of `pdf.py` were checked: `_VERSION` (16 bytes),
`_NAME` (at most 40 repeats of a single-byte or `#xx` choice, no overlap), `_OPEN_ACTION`, `_CHAIN_KEYS`,
`_XREF_TYPE`, `_SECTION_WS`, `_OBJ_HEAD`, `_SX_NUMBER` (a white-space run gives back at most its own length, runs
disjoint), `_ESCAPED_NAME` (backtracks within one name, names disjoint), `_HEX_ESCAPE`, the token searches, and the
paragraph split of extracted text: none has a lazy or nested quantifier over unbounded input. (G3) A decline rule,
closed-world, as the owner's decision means it: between an archive, a drawing or a sound and a document, a tree or a
**table**, a count answers a question only when the question asks nothing but the count: any word beyond the count
it asks, a verb of holding (contain, hold, include), a word naming an artifact or where it is read from, or a word
asking whether it is right makes it the WITHDRAWN "cannot" (`relate._PURE_COUNT_WORDS` only allows; it decides
nothing). With no question: unchanged, with the counts-only line. (L3) A compressed tar's members are the tar's
(a test with a known three-file `.tar.gz`); the review's question-less `.tar.gz` pair now agrees (2 against 2).

**Measured** (`docs/quality/evidence/omnimind_fx8.json`, 38,842 bytes; `scripts/omnimind_fx8/evidence.py`; each run
in a capped child; this loaded machine). 34 flood constructions (the review's four rebuilt, eleven of this lane's
multiplying starts x leaves x offsets other ways, lane FX7's nineteen), each at 1, 4 and 64 MiB: the slowest at
64 MiB takes **1.00 s** in the walk (64 starts each at its own long chain), every run within the budget; the review's
shapes 0.56 / 0.90 / 0.73 s at 64 MiB (were the 20 s deadline), one leaf x 64 starts 0.17 s (was 8.5 s); through the
guard 0.15 s at 1 MiB (was 26.7 s) and 1.3 to 2.1 s at 64 MiB (was 40 s). Six of this lane's own shapes cost the same
before (their searches found what they looked for); they are kept as guards. `tests/artifacts/test_fx8_pdf_cost.py`
checks every flood at 4 MiB on BOTH the work counted and the wall time (under 5 s; lane FX7's tests checked the work
only). The review's 18 loops rebuilt: 18 `self_reference`; its 4 controls read; malformed refused; the L1 shapes
read (recorded by a test). Page-count floods (header facts alone): `/Type/Pages ` repeated 0.001 / 0.007 / 0.009 s at
1 / 8 / 64 MiB (were 2.6 / 20.6 / 20.4 s); alternations that match cost at most 0.26 s at 8 MiB and above (the scan
stops at 8 MiB), more than the old expression's 0.07 s on those, and linear. The relater: the review's 228 questioned
calls rebuilt (`tests/artifacts/test_fx8_counts.py`; this construction reproduces 8 right / 178 cannot / 42 wrong
before): **0 wrong** (228 cannot); "How many files are in the archive?" still answers, both orders. Development cross
**60 of 72** (was 70): the ten lost are xd13, xd14, xd15, xd16 and xd18, both twins, each a sound against a CSV table
asked "one tone per row" in words beyond a pure count (rows, cover, rendering); the rule was not changed to keep them.
Opened cross: second split 64 / 34 / 0 of 98 (was 70 / 28 / 0; decidable 46 of 80), first split 38 / 40 / 0 of 78
(was 44 / 34 / 0); the twelve lost are all tones_rows, the same kind. Earlier reviewers' pair sets: 0 wrong, 6 of 206
answered (unchanged). Two of the relater's own test pairs (`doc_count_zip`, `midi_wav_count`) are now "cannot".

**What stays open.** Question-less count answers between those kinds still say "they agree" on a count while a member,
link or time differs (with the counts-only line), by the ruling. A sound against a table of one row per tone is no
longer answered when the question says "rows" or "per row" (above). L1 as stated: a loop only an unused `startxref`
reaches may be read. `xref_unreadable` still refuses damaged files other readers repair (lane FX7's L1). The 4096
`startxref` bound counts the word anywhere in the file.

**Rollback.** Revert lane FX8's commits: the walk returns to lane FX7's (slow on the floods above), the page count to
the two lazy searches, the relater's decline to lane FX7's (with the 42 wrong answers) and a `.tar.gz` to one member;
no store, setting or schema is involved.

# ADR-082 The full stack is the standard install: `nsf setup` brings up the four services and turns research on its own on. R

Status: the owner's decision of 2026-11-29, built on branch `services-included`. Code: `src/neuroscifi/setup_cli.py`
(the wizard), `src/neuroscifi/stack/` (`services.py`: what each service is now, whether it can run here, bringing it
up; `weights.py` and `catalog.json`: the pinned weights and their downloader; `cli.py`: `nsf services`),
`src/neuroscifi/start_cli.py` (`nsf start`), `deploy/install.sh`. No schema change; the setup record becomes version 2.

## Context

Until now the search engine (SearXNG), the local model (vLLM), memory by meaning (the embedding model and reranker)
and voice (Whisper and Kokoro) were each set up by hand, and the README listed them as "Optional services". The
earlier records said so in these words:

- ADR-021: "Autonomous research, Pocket research and JavaScript rendering are three further switches, also off."
- ADR-039 decision 3: "Opt-in with a record."
- RD-05 (docs/qa/RELEASE_DECISIONS.md): "Keep both opt-in", Pocket research and autonomous research.
- RD-36: "Controlled autonomous research: opt-in", acceptance "Off by default".

Following the Quick start alone therefore gave an individual whose answers stayed extractive, whose memory was
ranked by its words, that could not be spoken to and that never researched on its own; each of those needed a further
README section and its commands.

## Decision (the owner's, 2026-11-29)

1. **The four services are part of the standard install.** `nsf setup` installs, configures and starts the search
   engine, the local model, memory by meaning and voice by default; `nsf start` starts any that is not running and
   says when each is ready; `nsf services` shows and controls them. `deploy/install.sh` installs their units by
   default (it then needs `--llm-user USER`).
2. **Full by default, core when the host cannot.** A host that cannot run a service (no Docker, Docker not usable by
   the account, no NVIDIA CDI GPU, not enough free memory or disk) gets a plain "needs attention" line with the
   reason and the one command that fixes it, and setup goes on. `nsf setup --core` (and `install.sh --core`) is the
   reduced install, chosen explicitly. The stack is not a hard requirement.
3. **Research on its own is turned on by `nsf setup`**, unless `--no-autonomy` (or `--without autonomy`). It needs
   web access on, which setup also turns on. It applies to `--core` too.
4. **Setup reads well for non-technical people.** In a terminal it asks at most three things (where to keep the
   individual, only when nothing names it; whether to go ahead, after a screen saying what it will do, download and
   hold; a Brave key, only when none is stored). Technical detail is behind `--json`.
5. **What is left out stays out.** The setup record stores the profile (`full` or `core`), the services included and
   the parts left out; a later `nsf setup` keeps them ("left out as you chose"). `--with NAME` brings one back,
   `--full` brings everything back.

## What stays as it was

- **The configuration defaults of a bare individual.** `nsf init` still makes an individual with web access,
  Pocket research, autonomy, the model endpoint and memory by meaning off (ADR-021, ADR-036). Only `nsf setup`
  turns things on, as the owner's act.
- **The recorded enable.** Setup calls `autonomy.enable(db, now, by="owner:setup")`: the switch and the record of who
  and when, as `nsf web autonomy enable` writes them. An owner who turned it off (the record has `disabled_at`) keeps
  it off: setup says "kept off as you set it" and never turns it on again.
- **The budgets** of ADR-039 and D4: 20 searches, 60 pages, 30 minutes, $1 and 2 concurrent tasks per UTC day for
  research on its own, separate from the owner's. `nsf quiet` (ADR-050) still stops everything done unasked.
- **The consent rule for the network.** Whatever comes from the internet (model weights from huggingface.co,
  container images) needs a yes: the plan screen's, or `--yes`. A run without a terminal and without `--yes`
  fetches nothing and reports the part as "needs attention" with its size and `nsf setup --yes`. The weights are
  pinned per revision, every file checked by size and sha256; the downloader sends no token and no telemetry.
- **Labelled fallbacks.** When a service is missing or down, discovery falls back to open-webSearch and the
  structured APIs, answers to the extractive summary, memory to its word ranking and voice to text, each saying so.
  The test suite and hosts without a GPU keep working.
- **Units installed disabled.** `deploy/install.sh` still never enables or starts a unit; its closing message gives
  the order to enable them.
- **Bringing a service up never restarts a healthy one**, and a setting the owner made by hand (a model endpoint, a
  memory setting) is never changed.

## Consequences

- A host running the full stack holds about 54 GiB for the four services (the figures `resources/idle.py` records:
  the local model 44.1, memory by meaning 4.4, speech recognition 4.1, speech synthesis 1.5), and the first setup
  downloads 35.6 GB of weights and the container images. Setup starts a service only when memory above the critical
  threshold stays free.
- Research on its own runs after setup unless declined: the worker's idle investigation and, under `nsf start` or
  the installed timer, the refreshes and curiosity research of the 15-minute timer pass.
- The actions reachable on the LAN do not change: Pocket research was already turned on by `nsf setup` (its `web`
  step, unchanged); research on its own adds no route.
- The service containers run with Docker's `--restart unless-stopped`, as they did when started by hand: a running
  one comes back when Docker starts, until `nsf services stop`.
- A setup record of version 1 is read by `nsf start` and `nsf add-phone` as a core install, with one line suggesting
  `nsf setup`.

## Alternatives not taken

- **A hard requirement** (setup fails without Docker and a GPU): rejected, because the core and its tests must keep
  working on any Linux host and in CI, and one missing service must not stop the rest.
- **The wizard asks about autonomy**: rejected by the owner; it is on with a flag to decline, and the plan screen
  says it will be turned on and that it can be turned off at any time.

## Rollback

On one host: `nsf services stop` stops the services, `nsf web autonomy disable` turns research on its own off (a
later `nsf setup` keeps it off), and `nsf setup --core` leaves the services out from then on. In the code: revert the
branch's commits; no schema or stored setting of the individual changes shape.

## ADR-082, addition (2026-11-29, after the fix pass): fetching is its own command, and setup keeps what the owner set

No decision of the owner above changes. What the review of the first build made plain:

- **`nsf services fetch [NAME…] [--yes]` downloads the missing weights and images and nothing else**: it asks once
  (or takes `--yes`), starts nothing and needs no individual. `nsf services verify [NAME…]` checks every weights
  file in place against its pinned sha256. `nsf services start` never downloads and says so. Ctrl-C in `nsf setup`
  or `nsf services` is one plain line and exit code 130; a partial download continues on the next run.
- **No deploy script and no `nsf web searxng start` pulls an image any more.** `deploy/vllm/run.sh`,
  `deploy/memory/run.sh`, `deploy/voice/run.sh` (start and foreground) and the SearXNG container run with `--pull=never` and, when the image is missing, stop with
  the exact `docker pull …` line (or `nsf services fetch NAME`). An image is pulled only when pinned by digest, and
  only by `docker pull`. (`deploy/voice/run.sh build` pulls its base image when it is absent: the consented path of `nsf setup` and `nsf services fetch`; by hand it is the owner's own command.)
- **Weights already on disk are checked once.** Setup checks the sha256 of weights it did not download itself and
  remembers the result under `${XDG_STATE_HOME:-~/.local/state}/neuroscifi/weights-verified.json`; a file replaced
  since is checked again, and a stamp or folder that others could have written is not believed. A mismatch is "needs attention" and the service is not started. Measured on the reference host,
  2026-11-29: 35.6 GB in under a minute.
- **Setup keeps what the owner turned off by hand**: web access and Pocket research ("web access is kept off as you
  set it"), and research on its own, which is never turned on while web access is off; every explicit turn-off,
  from `nsf web autonomy disable`, `nsf web config --no-autonomous` or the console, is recorded. The setup record
  stores `"without"`, and a later plain `nsf setup` keeps the profile and the parts left out.
- **A setting that cannot be read for certain** (a shell substitution in a deploy env override, for example) makes
  the service "not installed (missing a setting it can read)", naming the line; nothing is fetched or started for it.
- **The installer** checks Node and npm and the accounts before it changes anything, refuses the services' own
  account (`neuroscifi`) as `--llm-user`, `--memory-user` or `--voice-user`, and its closing message names
  `nsf services fetch`, run as the services' account, as the way to get the weights and images. That command puts
  the weights in the home of the account that runs it, so a different `--memory-user` or `--voice-user` account runs
  it itself.

## ADR-082, addition (2026-11-29, second review round): what setup keeps, and what it refuses to trust

Decisions of behaviour:

- **The search step respects the owner.** It is skipped, and does not count against a complete setup, when web
  access is off as the owner set it, and when the owner emptied the search address by hand and the container is
  stopped. It writes the individual's search address only when the `neuroscifi-searxng` container publishes that
  address; otherwise it needs attention ("the search engine runs on another port"; `nsf services restart search`).
  `nsf start` does not start the search engine while web access is off, and says so in one line.
- **`nsf services fetch` decides from what is missing**, not from whether the service can run here: the weights come
  down even without Docker or an NVIDIA GPU, and the image is reported as needing Docker. The disk check counts the
  weights and the image together on one disk. Ctrl-C ends an image download or the voice image build; a start that
  has begun runs to its end.
- **The fix for a missing download** is `nsf setup --yes` when a setup record exists and `nsf services fetch NAME
  --yes` when there is none (a system install).
- **A setup record is not believed** when it does not belong to this user or others can write it: `nsf services` and
  `nsf setup` refuse it, as `nsf start` already did, with one line ("the setup record is not used: PATH must belong
  to this user and be writable only by it (chmod 600)").
- **A core install configures a model or memory server that already answers**, even one an earlier run recorded as
  left out; only `--without model|memory`, `--no-model` or `--no-memory` in that run skips it.
- **Memory whose containers run but whose settings file has a line that cannot be read for certain** shows as
  "ready" with a note and is not started, stopped or fetched until the line is written plainly.

## ADR-082, addition (2026-11-29, with ADR-083's review fixes): a turn-off stated while already off is recorded

`nsf web config --disable` (or `--no-pocket-research`) on an individual whose web access was never on changed
nothing and so left no row, and a later `nsf setup` turned it on. `webcortex.state.set_config` now takes `stated`:
a switch the owner names with the value it already has leaves a deletion-log row `{"by": "owner:cli", "stated":
true, "state_version"}` (none when the last row of that switch is already by the same caller), and setup keeps it
off. A checkpoint restore or rewrite gives the copy the settings the owner has now (owner decision of 2026-11-30,
"Keep current settings"; `checkpoints.CARRIED_ROWS`): the web settings, the autonomy policy with its record of who
turned research on its own off, and the voice, model and memory settings, with the live file's last `web_setting`
row of each web setting, so `nsf setup` on a restored file keeps off what the owner turned off, as it does on the
live file. A live row with a damaged field is carried field by field (`checkpoints.RowRule`): sound fields as they
stand, and for a damaged one the archive's value only when it is sound and no looser, otherwise the cautious
value; a row that cannot be read at all gives every switch off. The result names each damaged field.

# ADR-083 "Files in, results out" is part of the standard install: `nsf setup` turns on console upload and form learning "record"

Status: the owner's decision of 2026-11-29, after the merge of ADR-082, built on branch `files-on-by-default`. Code:
`src/neuroscifi/setup_cli.py` (the step `files`), `src/neuroscifi/instance/store.py` (`set_config` records who made a
change when it is told). No schema change; no built-in default changes. Amends ADR-079 ("*Upload*: a new way for bytes
to enter, so off by default") and ADR-078 ("off by default", `form_learning` default "off") for an individual that
went through `nsf setup`.

## Context

The README's OMNIMIND section said: "Everything is off by default except viewing in the console; upload from the
console page stays off until ...". The owner's words: it "should be included and on by default". ADR-082 already
decided how the standard install turns things on: the built-in default of a bare individual stays as it is, and
`nsf setup` is the owner turning a part on, recorded with who and when.

## Decision (the owner's, 2026-11-29)

1. **A new setup step `files`**, after `autonomy` and before `idle`, for the full install and for `--core` (it needs
   no service). It turns on upload from the console (`console_artifact_upload` true) and recording which results the
   owner keeps (`form_learning` "record": the console's kept / dismissed / replaced buttons work, and the independent
   check's verdicts are kept). Its line: "you can hand files to NeuroSciFi from the console, and it remembers which
   results you keep. Hand over only files you trust. Turn it off: nsf config --console-artifact-upload off". The
   sentence "Hand over only files you trust." stands wherever upload is reported as on (the step's line, also on
   `--dry-run` when upload is already on; the plan screen's entry when upload is on or this run turns it on; a
   skipped step that leaves it on) and nowhere it is off: hostile files are not supported (below).
2. **Never "apply".** The learner's withheld examination is void by its own rule (ADR-078, correction), so handing what
   was learned to the planner stays the owner's own choice: `nsf config --form-learning apply`.
3. **What the owner set by hand is kept.** Each of the two settings is decided on its own. One the owner changed by
   hand (`nsf config`), whatever its value, is never changed by setup, and the line says so with the one command that
   changes it ("handing files to NeuroSciFi from the console is kept off as you set it (turn it on: nsf config
   --console-artifact-upload on)"). With the "Made and kept" view (`console_artifacts`) turned off, upload is not
   turned on either. Setup tells its own change from one made by hand by the deletion log, as for the web switches
   (ADR-082): `store.set_config` gained an optional `by`, which setup passes as "owner:setup"; `nsf config` passes
   none, and every row written before this change, and every row of other callers, is unchanged. A setting counts
   as set by hand only when the last row's `to` is the saved value. When the saved value is damaged and the last row
   is the owner's, setup puts the owner's value back and says so (written as "owner:setup:repair", which stays the
   owner's); a damaged value with no row or with setup's row gets setup's value.
   - **A choice stated with the value it already has is recorded.** `nsf config --console-artifact-upload`,
     `--form-learning` or `--console-artifacts` with the value the setting already has changes nothing (`changed`
     stays empty, no state-version bump), but leaves a row `{"from": v, "to": v, "stated": true}`, so `nsf config
     --console-artifact-upload off` on a fresh individual is kept by a later `nsf setup`. Saying it again writes no
     second row. Every reader of setting rows takes a row whose `from` equals its `to`.
   - **A checkpoint restore keeps who changed each setting.** For every setting a restore carries
     (`checkpoints.CARRIED_SETTINGS`: every setting `nsf config` changes, these included), the restored file's log ends with the live file's last row of it: a row
     `carried_by_restore` with the live row's `by` and `stated`, written also when the value equals the archive's
     (then `from` equals `to`, at the live row's own time), and none when the archive's last row of it already has
     the same `to`, `by` and `stated` (that very row, or one an earlier restore or rewrite carried: rewriting an
     archive again, or restoring a rewritten one, adds no second row). Only a live row whose `to` is the value saved
     there says who chose it: otherwise a value carried because it differs gets a row with no `by` or `stated`, and
     a value the archive already has gets none. Setup's own change stays setup's, and the owner's stays the owner's,
     across a restore.
4. **Declined with `--without files`**, remembered in the setup record's `without` like the other parts, and in
   the individual: once, a stated row per setting setup would have turned on, by "owner:setup:declined" (nothing on
   `--dry-run`). A later run that finds no usable setup record (lost, damaged or refused) keeps both off: "left out as
   you chose (nsf setup --with files brings it back)". `--with files` or `--full` brings it back, over a decline but
   never over a change made by hand. `--dry-run` writes nothing ("would do", with the values as they are), a second
   run says "already done", the plan screen has an entry of two lines ("Files in, results out: ….", with "Hand
   over only files you trust." where upload is on or this run turns it on, and "Setup: …"), and `--json` carries the step with `upload`, `form_learning` and `kept` (every
   setting kept as the owner set it).
5. **Settings that cannot be read.** When the individual's settings row as a whole cannot be read (not JSON, or not
   a JSON object), the step decides and writes nothing and "needs attention" (exit code 3): "your individual's saved
   settings cannot be read (they are damaged), so setup leaves files in the console as they are. No nsf command
   repairs settings that cannot be read; a checkpoint archive taken before the damage holds the settings then in
   force"; the plan screen says "cannot read your individual's saved settings (they are damaged), so it leaves this
   part as it is; it will need attention." Every other step runs as it did before this step existed.
6. **A row that changes nothing is no deletion.** A setting row whose `from` equals its `to`, type included (a stated
   choice, setup's decline, a restore's unchanged value), written while `nsf checkpoint create` writes the archive,
   does not register the archive stale (`checkpoints._LAST_DELETION`), as a web setting's row never did; a real
   change still does.

## What stays as it was

- **The built-in defaults.** `InstanceConfig.console_artifact_upload` is false and `form_learning` is "off"; an
  individual made with `nsf init`, or used without `nsf setup`, has both off. `scripts/reproduce.py` and every default
  test are unchanged.
- **The intake.** A file uploaded from the console passes through the same guarded intake as `nsf artifact add`
  (`artifacts.store.add`: the same limits, `artifact_max_bytes` and `artifact_store_max_bytes`, the same decoding
  under limits and screening of text, only the file readers the owner approved), after capped chunks held in memory
  (ADR-079). Turning upload on adds no other path
  for bytes to enter.
- **The hostile-file examination still stands at "not supported"**: of the 72 hostile constructions of the third look,
  70 were refused and 2 were answered instead of refused (the rule requires 0 wrong;
  `docs/quality/evidence/omnimind_looks3/summary.json`). Hostile files are not supported, and turning upload on does
  not change that: the owner should hand in files they trust, as with `nsf artifact add`.
- **Recording changes nothing that is made.** With "record" the owner's reactions and the check's verdicts are kept;
  what is made is chosen as before until the owner sets "apply".

## Rollback

On one individual: `nsf config --console-artifact-upload off` and `nsf config --form-learning off` (a later `nsf setup`
keeps them off, also when they were off already, and also in a file restored from a checkpoint), or `nsf setup
--without files` before the first setup; `nsf artifact feedback --reset` deletes every recorded reaction. In the code:
revert the branch's commits; the optional `by` and `stated` in a deletion-log row are read by nothing else.

# ADR-084 The Metaplastic Cognitive System is measurement plus a bounded adaptation surface inside the one individual. R

Status: accepted (design), 2026-11-30, Wave 0 of the MCS programme on branch `mcs` (cut from `main` at `3beb6b7`);
**nothing built yet** except what ADR-091 and ADR-092 name. Design: `docs/mcs/ARCHITECTURE.md` (sections 1, 2, 15).
The owner's directive of 2026-11-29 asks for a "native Metaplastic Cognitive System": metacognition,
metaplasticity, predictive coding, complementary learning and homeostasis under one independently controlled
development lifecycle, and "not ... another agent, a recursive prompting technique, a self-reflection framework or
an extension of the autonomous research scheduler".

## Context

The directive proposes a package of fourteen modules. Read against the code at `3beb6b7`, five of them would
duplicate what exists (an executive beside `instance/executive.py`, an episodic store beside the journal and the
consolidated readings, a consolidation module beside ADR-044, a provenance module on the admission path, a
telemetry record beside `self_description`). The record of the two earlier programmes is that every mechanism
meant to make learning better ended at "no measured gain" (`docs/genesis/WAVE4.md`), so a large subsystem built
before any result would mostly be scaffolding around nothing.

## Decision

1. **What MCS is.** Four additions to the existing individual: a measurement of how well each existing predictor
   predicts (ADR-085); two registries computed from it; one small set of registered parameters that the
   measurement may move inside an envelope the mover cannot reach (ADR-086, ADR-089); a state machine from a
   measured deficiency to the owner's decision and back out (ADR-090).
2. **What it is not.** Not an agent loop; not a second executive, memory, scheduler, settings store, status
   record, gate or ledger; no model call anywhere in it; no free text in any of its columns.
3. **Boundary.** `src/neuroscifi/mcs/`, with import rules enforced by one test: nothing in `instance/`,
   `webcortex/` or `resources/` imports it except five named hooks; it imports nothing from
   `neuroscifi.acceptance`; only its CLI changes a setting; it writes no evidence-side table. The source relation
   (ADR-088) lives in `webcortex/`, so the learner package never sits on the admission path. The benchmark, the
   one verdict implementation and the look tool live in the measurement-only package `acceptance/mcs/`.
4. **Off by default.** Every MCS setting ships off; nothing in `nsf setup` turns one on. With every setting off
   the individual computes what the same software computes without MCS, proven by a test matrix against the
   pinned baseline's own code (ARCHITECTURE 13).
5. **Order of work.** The directive's waves are kept as names and executed 0, 1, 4, with 2 and 3 beside: what is
   useful only once a mechanism is supported (background sessions, surfaces, isolation for experiments) waits for
   a supported and replicated result (ADR-093).

## Alternatives rejected

- **An MCS service or agent loop**: a second authority, against the directive's own section 2.
- **The fourteen-module layout taken literally**: five modules would be empty or duplicates.
- **Building all five systems before measuring any**: the earlier programmes' pattern, and the review of
  2026-11-30 found the parts it would have built first deliver nothing measurable.

## Rollback

Nothing is built. Once built: every MCS setting off restores today's arithmetic under the same software; going
back to an earlier build means putting back the owner's own copy of the file taken before the upgrade
(`docs/operations/MIGRATIONS.md`, section 2, step 1), with that build, because migrations are forward-only
(`instance/schema.py:1093-1094`). The checkpoint taken before the first MCS migration is a short-lived safety
net only: the first expiry or forget marks it stale and the nightly rebuild deletes it, and otherwise it is
pruned within about a week (ARCHITECTURE 14; corrected 2026-11-30 after an independent review of the schema lane).

# ADR-085 Measurement before mechanism: competence and deficiency come from settled external outcomes only. R

Status: accepted (design), 2026-11-30; nothing built yet. Design: `docs/mcs/ARCHITECTURE.md` sections 4 and 5.

## Context

The audit (`docs/mcs/COGNITIVE_ARCHITECTURE_AUDIT.md` 1.3) found the chain from prediction to outcome to learning
broken in nine places in the core, and found that most "outcomes" on the web side are the system grading itself:
only the owner's decisions, later readings, held-out data and host measurements are external. The record already
shows what self-grading is worth: a two-line rule beats the system's own stated confidence, and stated-confidence
Brier was worse than a constant on all three withheld cycle worlds.

## Decision

1. **One read interface over predictions, not one table.** `ledger.settled(family, ...)` yields one record shape.
   A family that already has a durable home (`web_predictions`, `graph_revisions`, the shadow roll-up) is read
   through an adapter and never copied, so a forget of the home row removes the prediction with no extra rule.
   Only families with no home write `mcs_predictions`. `reading.next` is stored nowhere: it is a function of two
   counts.
2. **The external-outcome rule.** Every settled row carries its outcome source: owner, later_reading,
   heldout_data, host_measurement or own_pipeline. Rows settled by the system's own pipeline are shown under
   "settled by the system itself" and **never count** toward competence, a deficiency, a proposal or a verdict.
3. **Proper scores with intervals.** Brier with its decomposition for binary families; log score for
   `reading.next`, beside a coin and the shipped constant. Every figure carries n and an interval; a stratum under
   20 outcomes is shown as "not enough outcomes". No aggregate over capabilities; no single number.
4. **One stored deficiency.** The score gap of ADR-086. The directive's fourteen failure classes are a computed
   mapping to the records that decide them; classes no record can decide are shown as "undetermined".
5. **The evaluator never reads the ledger as truth.** In the benchmark, mechanisms are judged from generator
   truth, and the ledger is audited against that.

## Alternatives rejected

- **One physical table holding every prediction**: a second copy of forgettable rows.
- **Competence snapshots**: a statistic that outlives the records it was computed from.
- **Model-written diagnoses or a self-assessed competence score**: against the record and the directive
  ("not subjective model self-assessment").
- **"Worse than a coin" as the deficiency for readings**: under the shipped 0.10 it needs a true noise of 0.245
  or more, so a scope cleaner than the default could never be diagnosed.

## Rollback

`mcs_observe` off: no MCS row is written; the read-only commands compute from existing tables.

# ADR-086 The first adaptive mechanism: per-scope selection of the reading error by predictive score, with a route for sparse scopes. R

Status: accepted (design), 2026-11-30; nothing built yet; **not turned on by anything but a supported and
replicated preregistered result and the owner** (ADR-090). Design: `docs/mcs/ARCHITECTURE.md` section 7; registered
in `docs/mcs/PREREGISTRATION.md`. It amends the programme's earlier ruling ("forgetting rate / change hazard /
outlier rate chosen by predictive score"): one parameter, not three.

## Context

Beliefs are exact posteriors recomputed on read (`instance/beliefs.py:579`), so the only thing a learning
mechanism can adapt is a parameter of the belief model, and changing one rewrites every belief of that scope. The
reading error is a constant 0.10 (`beliefs.py:57`); a reading moves a belief's log-odds by ln((1 - e)/e), so e is
the scope's learning rate. Inside one mechanism segment a scope's contribution to the evidence depends on its two
counts alone (`_infer` :599-604), which makes a per-scope choice scorable on the scope's own readings.

The first draft selected a reading error and a change rate jointly, by a filtered predictor that runs nowhere in
the product, and applied the change rate only as an alarm threshold. The review showed that this selects by one
model and applies another, that on a clean stream that flips often it picks a harmful reading error, and that the
threshold mapping assumed a scope owns the detector's window when the window is the epoch's (`beliefs.py:863,
919-924`). The owner then asked: "Ensure the system has a route for sparse data in the application for users'
initial, sparse usage."

## Decision

1. **One parameter**, `beliefs.reading_error`, on the grid 0.05, 0.10, 0.15, 0.20, 0.30, selected under the model
   the product applies: no change inside a segment, the scope's own readings since its last confirmed change.
2. **The score** of a grid value is its cumulative one-step-ahead log score, which equals its log marginal
   likelihood and is a closed form of the two counts. No window is read.
3. **The sparse route: safe defaults, with borrowing for the estimate.** The prior over the grid puts 1/2 on the
   value in force and is multiplied by the evidence of the individual's other scopes, discounted so that together
   they count as at most m0 = 16 readings. With one scope the pool is empty; with none nothing is computed. A
   sparse scope keeps the shipped value; its estimate is shrunk toward the others; nothing is applied to it
   without its own later readings. Scopes with a handful of readings are not expected to be adapted, and the owner
   is told so in plain words wherever a scope's value is shown (ARCHITECTURE 7.14; proposed wording, to be
   confirmed by the owner: "Not enough readings yet to tune this one: NeuroSciFi uses its standard setting until
   it has seen more."). Six variants of the pool and the step are registered, among them an equal-weight pool,
   because the reading-weighted pool lets one dense scope set every sparse scope's prior.
4. **Two stages.** A deficiency opens when the posterior odds against the value in force reach 4 (a score gap);
   the leading alternative, at most two grid steps away, is named. The named candidate is then tested against the
   value in force on the scope's own readings that arrive afterwards, and is supported at odds of 5. The pool
   never enters the second stage. The test is paused while the scope is suspected of a change or has an open
   question, and those readings are not counted. A refuted value is excluded for the segment.
5. **Why a sparse scope is not adapted on noise.** No move without the scope's own later readings (at least two;
   three for a move up from the default); if the value in force is right, the forward test ever succeeds with
   probability at most 1/5, and at most 1/20 for the first candidate when the pool is empty (Ville's inequality).
   The measured rate is a gating condition of the evaluation. These are bounds under the model, per named
   candidate: beside a pool that disagrees with it, a scope at the default was moved wrongly in 11 to 12 % of
   simulated cases, about four times the no-pool rate, and outside the model no bound holds.
   Amended 2026-11-30 after an independent review of the arithmetic (PREREGISTRATION, Corrections 34 and 35):
   one reading can move the forward score by more than the design first said (0.76 nats for a two-step move up
   from the default, at most 1.18 for a move the step allows), so the floors of two and three readings rest on
   exact arithmetic and on the step of two grid indices, and the floor for a move from the default to 0.05 is
   29 readings, not 30. A gate statistic within 1e-9 nats of its threshold is decided on the side that moves
   less (`registry.BAND`, pinned), so that no gate decision depends on rounding.
6. **The estimate never reaches a belief; only a profile revision does**, written by the lifecycle after the
   owner's approval and apply-time checks. With no revision in force for any scope of an epoch the arithmetic is
   today's, bit for bit, for belief arithmetic (compute, detect_change, match_epochs; explain apart from
   `mcs:profile` rows); the executive's question history after an apply or rollback differs by the questions
   closed by model change and by anything recorded while the profile was in force.
7. **After apply**, a regret check on later readings rolls a profile back to the shipped value at odds of 8. It
   undoes about one correct move in ten (the bound of 1/8 is nearly reached). A regret rollback is therefore not a
   reversal and holds nothing: after a cooldown of 32 readings the scope may be proposed again on new readings,
   and a value rolled back twice in one segment is excluded for it. No rolled-back scope waits for the owner to
   clear anything.
8. **The envelope is stated in readings** (dwell 8, cooldown 32, at most 3 proposed revisions in 64 readings, at
   most one reversal between proposed revisions in 128), is pinned code, and cannot be moved by the mechanism.
9. **Change sensitivity is a separate, later mechanism (M2)**, judged on alarm quality against the real
   cross-scope detector; not designed further and not registered.
10. **Two product faults are repaired with it** (ARCHITECTURE 7.12): a question closed because a profile changed
    is recorded as "closed by model change", not "resolved by evidence" (`executive.py:273`); and an apply is
    refused while the epoch has an open question, so it can never make the owner's pending answer fail
    (`executive.py:485-486`).

## Alternatives rejected

- **A change rate inside the belief** (a forgetting factor or a filtered posterior): a scope would relearn without
  the owner's confirmation, against `beliefs.py:9-16`.
- **Model averaging on the read path**: nothing discrete for dwell, budget, approval or rollback to act on.
- **A plug-in estimate applied on every read**: silently rewrites beliefs with no version, no approval and no
  undo. It is the comparator M1 must beat under the same envelope, and also without one whenever the bare plug-in
  is itself safe on the outcome conditions; where it is not, the difference is reported as the cost of governance.
- **A minimum of 64 readings before anything**: leaves sparse scopes out, which is what the owner asked not to do.
- **Per-scope evidence only**: a new scope beside ten informative ones would start as ignorant as the first.
- **A separate outlier-rate parameter**: for binary readings an independent outlier rate is the same family as
  the reading error; bursts are not, and are a test family instead.

## Consequences

A profile changes numbers the owner has already seen (the scope's confidence, whether it is shown as settled, the
alarm of any scope in the epoch, the executive's next decision). The proposal therefore carries a preview; the
apply writes a `belief_revisions` row; `compute()` names the profile; a rollback restores the earlier result
exactly. On a scope with a handful of readings the mechanism does nothing, by design; whether real scopes hold
enough readings for it to act is not known. On the test worlds as built (median 39 readings per mixed scope and 9
per sparse scope after 100 cycles) the pre-data expectation, recomputed on 2026-11-30 after three rulings on the
worlds, is a gain of 0.023 to 0.029 nats per reading over the unchanged system, 0.012 to 0.018 over the best
single global value and 0.017 to 0.020 over the wrong-scope control, all above the minimum useful gain, and
probably a loss to a plug-in applied on every read. The expected verdict of a look is "unsupported" or
"inconclusive", most likely on the plug-in comparators or an unresolved downstream condition. The sample-size
rule asks for about 110 instances per primary family, and the cap on n is a compute budget (40 CPU-hours for a
look, at most 400 instances per family, fixed from a timing pilot before any confirmation data is scored), so a
look is expected to open unless the harness costs about three times the plan's guess
(`docs/mcs/EVALUATION_PLAN.md` 5.4, 8.2).
Before the rulings the expectation was a gain of 0.017 to 0.036 over the unchanged system and a margin between
-0.002 and +0.016 over the global value, the global value being the most likely failure. Two of the three rulings
(changes in time rather than per reading; parameter ranges per instance rather than per set) move the
expectation towards the mechanism; they were made after the generator's first figures were known and before any
mechanism code or result (`docs/mcs/PREREGISTRATION.md` 5.1). The expectation changes no threshold.

## Rollback

`nsf mcs rollback ID` for one revision; `nsf mcs revert` for the mechanism; `mcs_plasticity off` resets every
profile in force. Each restores the shipped arithmetic exactly, because nothing derived is stored.

# ADR-087 Evidence is never re-injected: rehearsal is re-testing. R

Status: accepted (design), 2026-11-30; nothing built yet. Design: `docs/mcs/ARCHITECTURE.md` section 9. Keeps
ADR-049 (nothing simulated is ever evidence).

## Context

The directive asks for "provenance-preserving replay", prioritised rehearsal and interleaved learning, and also
says: "Prevent repeated exposure from being counted as independent corroboration." In this system the two cannot
both be had by replaying. A belief is a function of counts in which each sample counts once (`beliefs._LEARNING`,
`instance/beliefs.py:88`); a re-presented reading is a new sample and counts twice. The journal's arithmetic does
not distinguish a simulated reading from an observed one. Web confidence is updated once per independent group,
and reading the same page again is not a new group. Replay into any of these is the copy defect by another route.

## Decision

1. **No MCS module writes an evidence-side table** or calls `evidence.observe`, `consolidate.run` or
   `knowledge.decide`. A test enforces it; it is not a convention.
2. **Complementary learning here is three things:** a retention measurement (a task-by-time matrix in the
   benchmark; a period comparison on external outcomes in the product); **re-testing**, which produces a new
   observation with its own provenance through the existing admission and allowance; and consolidation proposals
   that end in the owner's existing acceptance.
3. **Interleaving is not built**: the updates are order-free.
4. **A prioritised re-test scheduler is not built** until its precondition holds on held-out worlds: the rank
   correlation between the predicted and the realised gain of a re-test is above zero. Fourteen re-check orders
   showed "no evidence", and a plain rotation of the same allowance is the strongest schedule measured (ADR-060).
   If the precondition fails, the record says "not run: precondition failed".

## Alternatives rejected

- **Experience replay into beliefs or knowledge**: double counting.
- **A second, "episodic" MCS store**: a competing memory; the journal and the consolidated readings are the
  episodic stores.
- **Building the scheduler first and measuring afterwards**: the record's pattern.

## Rollback

Nothing is built. The re-test path is the existing one and is unchanged.

# ADR-088 A three-state source relation that ships off and cannot reach production admission. R

Status: accepted (design), 2026-11-30. **Built in shadow and independently reviewed the same day**
(`webcortex/independence.py`, lane 2-B), which changed decisions 1, 2, 5 and 6 as marked below. Design:
`docs/mcs/ARCHITECTURE.md` section 10. Builds on ADR-066 and ADR-067, whose rules stay off and stay as recorded.

## Context

At the shipped defaults an uncertain source relation counts as independent, and every fallback fails open: on
held-out worlds 127 knowledge rows were admitted below the two-source bar (40 of them false), and 142 of 612
well-supported true values were not held; the derivation rule lowered the first to 99 and raised the second to
207, and was recorded "not supported; do not turn on" (`docs/genesis/WAVE4.md`). The directive asks to
"distinguish confirmed independence, confirmed dependency and unresolved dependency", says "do not permit
uncertain source relationships to satisfy an independence requirement", and in the same section asks to "measure
the cost of excessive rejection of valid independent evidence".

## Decision

1. **Three states.** `dependent` on a positive signal; `independent` only on positive evidence; `unresolved`
   otherwise, including every timeout and unreadable date. *Corrected 2026-11-30.* This decision said that two
   confirmation signals "exist today: distinct authoritative records, and the owner's declaration". Neither does.
   Nothing in the product stores or passes an owner's declaration of independent publishers: it is not built, and
   `declared` is out of the code. And records of one project across registries are that project's own publications,
   so they are no evidence of independence (a ruling made at the lane's review), and the built relation joins them
   as `dependent`. No other positive evidence of independence exists in what the product holds, so **`independent`
   cannot occur in the product**, and the built relation has two states in practice.
2. **No new table.** The relation is computed per task from what the claims path already derives and is stamped
   into claim flags that are dropped on load when the setting is off.
   *Fixed 2026-11-30, after a high review finding.* The first built mark kept names, hosts and addresses, which
   survived `forget_partner` and `forget_source` and came back through a restore. The stored mark is now a
   closed set of numbers and booleans: its version, one random number per stamping, a random label per
   dependence class (no order, no count), `complete` and `echo`; no name, host, address, key or digest of one.
   Dependence classes are built at stamp time with all of the task's documents in hand, and the relation is
   decided from two marks alone.
3. **Ships off.** `independence_relation` defaults to `groups` (today's code path, shown identical by a comparison
   script with an injected regression); `shadow` records what would have been held or admitted and changes
   nothing; a damaged value reads as `groups`.
4. **Production admission cannot use it.** The value `tri_state` is refused by the settings validator while a
   constant `REVIEWED` is False; that constant changes only by a commit naming an independent review and the
   owner's decision.
5. **Measured in both directions** (false support admitted, true support lost) on new worlds without the old
   generators' conventions, at one operating point chosen on development data before the look.
6. **Expected result, stated before the measurement:** the record gives no signal that separates an honest second
   source from a reworded copy, so the strict rule will hold most two-source items; the likely verdict is
   "unsupported". That is a valid result, and the setting stays at `groups`.
   *What the built relation shows, 2026-11-30 (decisions 5 and 6).* Because nothing is `independent`, the strict
   rule would hold every admission that rests on corroboration alone and admit those an authority backs (adding
   an agreeing source never turns an admission into a hold: verified on 1,076 random cases). In shadow on the
   source worlds 695 of 695 admissions would be held; through the real orchestrator 9 of 15, the other 6 resting
   on a registry's own record. The result of decision 5's measurement is therefore known by construction.
   On the independent critic's ruling: the track is withdrawn before its preregistration, with no look and no
   verdict (PREREGISTRATION, Correction 44). No level is spent and none is reallocated. "Unsupported" is not
   said of it: a verdict word belongs to a registered rule applied at a look. What remains is a descriptive
   measurement of the dependence classes on public development source worlds (true copies joined, honest pairs
   joined wrongly), labelled development, with no verdict. The setting stays at `groups`. The track may be
   reopened only if a source of positive evidence is built and stored, under its own preregistration, which
   must state that the relation's code and the figures above came before it.

## Alternatives rejected

- **Turning on an existing provenance rule because MCS exists**: the directive forbids it, and their verdicts
  stand.
- **A damaged setting reading as the strict rule**: damage must not switch unreviewed code onto the admission
  path.
- **A curve over several operating points as the confirmatory test**: five chances at "supported".
- **A human-authored test tier**: the owner's answer of 2026-11-30 is "not now"; the item is recorded as unmet.

## Rollback

The setting at `groups` is today's code path.

# ADR-089 Homeostatic limits are code outside the adaptation surface; a sentinel can only suspend and roll back. R

Status: accepted (design), 2026-11-30; nothing built yet. Design: `docs/mcs/ARCHITECTURE.md` sections 6.3, 7.9,
7.10 and 11.

## Context

The directive requires that "the learning system cannot modify the sentinel's thresholds or disable its
enforcement" and that resource pressure "reduce or suspend optional learning activity rather than weaken evidence
standards". In the code today there is no single "may optional learning run now?" check (quiet, the background
gate, write regulation and budgets are four separate checks), and pressure only refuses new starts.

## Decision

1. **The envelope is a frozen registry**: grids, bounds, the step, dwell, cooldown, budgets and gate odds are
   constants in `mcs/registry.py`, with no setter and no table behind them, and a test pins their digest. A
   proposal is a row, and no row can widen a bound. `lifecycle.apply` recomputes the projection itself.
2. **An excluded list** names what no mechanism may ever register: the evaluator and every preregistered
   threshold; the envelope and the sentinel's thresholds; every evidence-admission threshold and provenance
   switch; the owner's budgets, switches and quiet; privacy and quarantine bounds; model weights and source code.
3. **Limits are counted in readings**, so a clock jump cannot bypass them; the only calendar terms concern the
   owner's time.
4. **No counter raises plasticity.** The size of a step never depends on how many deficiencies exist or how large
   an error was.
5. **The sentinel** reads, and may do exactly two things: insert a hold, and append a rollback revision. Its
   thresholds are a pinned frozen record; it imports nothing of the learner and the learner may not import it or
   name its table; a hold is cleared once, only by the owner. Its reference is always the shipped default, so a
   chain of accepted steps cannot move the baseline it compares with. On a registry digest mismatch it holds
   everything. A regret rollback, which
   also undoes about one correct move in ten, is followed by a cooldown and never by a hold; the owner-cleared
   hold is kept for a second reversal between proposed revisions.
6. **It runs as a maintenance activity**, on the existing nightly unit, so quiet does not stop it: an applied
   profile stays applied under quiet, and its watch must too. Before a mechanism is promoted it runs inside every
   lifecycle pass, which is enough because nothing can be applied on an owner's individual until then.
7. **One admission function for background work** (`homeostasis.admit`: the owner's setting, holds, quiet, the
   background gate, memory level `ok`, write regulation, the day's budget), built with the first background
   activity and not before. Any error refuses: optional work fails closed. No check lowers a margin or a minimum.

## Alternatives rejected

- **Thresholds as settings or table rows**: reachable by whatever can write a row.
- **A sentinel that tunes or clears its own holds**: a second learner.
- **A resource monitor of MCS's own**: the four checks exist; they are combined, not replaced.
- **Admission and a background timer built before any mechanism is supported**: nothing would run under them.

## Rollback

`nsf mcs pause` holds everything; `nsf mcs resume` is the only way a hold is cleared.

# ADR-090 The development lifecycle: a persisted proposal state machine; promotion through the improvement ledger needs a linked "supported" result. H (data format)

Status: accepted (design), 2026-11-30; nothing built yet. Design: `docs/mcs/ARCHITECTURE.md` section 12. Reuses
the improvement ledger of ADR-055 (`webcortex/strategies.py`).

## Context

The directive asks for a typed, inspectable lifecycle from experience to longitudinal assessment, with
"proposal generation, experimental execution, evaluation and activation" separated. The improvement ledger
already records adopted and reverted changes, append-only, with an owner revert that a restore carries
(`checkpoints._live_reverts`). Its withheld-run check, however, accepts a line recording `"not_worse": true`
(`strategies.py:263`), which is weaker than "supported", and resolves the look ledger relative to the source tree
(:230-234), which an installed wheel does not have. The first draft also put a second verdict implementation
inside the product, and it had already drifted from the benchmark's.

## Decision

1. **Two levels.** A *mechanism* is decided by a preregistered look, a replication look and the owner. A *scope*
   revision is decided by the score gap, the forward test, the owner's approval and the apply-time checks.
2. **States of a proposal**: drafted, experimenting, then supported / unsupported / inconclusive; approved or
   rejected or expired; applied; retained or rolled back; withdrawn. Each transition is a compare-and-set in one
   write transaction and is idempotent. "No change is justified" is an ordinary end.
3. **The per-scope experiment is a forward test** on readings that arrive after the candidate is named: a
   difference of closed-form scores, accumulated in the proposal row and paused while the scope is suspected of a
   change or has an open question. There is no experiments table, no jobs table and no
   transitions log.
4. **Nothing self-approves.** Supported needs later readings; approved is the owner's command; the proposing
   module cannot write a profile, and the applying module recomputes the projection and the score; a hold is
   cleared only by the owner; a look, a verdict or a promotion changes no setting.
5. **One verdict implementation for looks**: `acceptance/mcs/rule.py`. The product does not import it; it checks
   its output. The same implementation decides, before the candidate is read, whether the plug-in without an
   envelope is a gating comparator (it is, when it meets the outcome conditions itself), and it calls a loss to
   the unchanged system harm and a loss to any other comparator, on any kind of condition, "unsupported".
6. **Promotion** is the owner's `nsf mcs promote --ledger PATH --result DIGEST`. It writes a `retain` row through
   `strategies.record` only if the named result line is unaltered and its verdict is exactly `"supported"` for this
   mechanism in mode `propose`; its open, completing and `valid` lines are present and unaltered; a replication
   result for the same look is also `"supported"` (a replication that does not confirm reads `"not_replicated"`,
   and one whose controls failed reads `"void"`; neither promotes); no later result is `"harmful"` (which means a
   failed zero-tolerance counter, a breached condition that names no comparator, or a loss to the unchanged system;
   a loss to any other comparator, on a gain or on a non-inferiority condition, is "unsupported"); and the result's
   pinned digest of the mechanism's files equals the digest of the installed files. `strategies._final_run` is not
   reused.
7. **Use needs both** the `retain` row and the owner's `mcs_plasticity` setting. The owner's revert resets every
   profile of the mechanism in the same transaction and is carried by a restore.
8. **Ledger rows are per mechanism, never per scope**, and hold run ids, digests of ledger lines and numbers
   only, because no forget reaches the ledger.

## Alternatives rejected

- **A second ledger or a second gate.**
- **MCS rules in `scoring_rules`**: that table's newest row is handed to graph learning, so an MCS rule there
  would become the graph gate's rule.
- **A per-scope "experiment" that recomputes the score on the readings the proposal was selected on**: it agrees
  with itself.
- **Promotion on "not worse"**, or on a first look alone.
- **A default ledger path inside the installed package**: there is none; the owner names the file.

## Rollback

The tables are added by a forward-only migration and stay; with the setting off none is read on the belief path.

# ADR-091 Every table has a forget rule; MCS rows of a forgotten scope are deleted, and proposal ids are random. H (privacy contract)

Status: accepted, 2026-11-30. **The registry is built** in Wave 0 (`src/neuroscifi/instance/forget_rules.py`,
`tests/instance/test_forget_rules.py`, `tests/webcortex/test_forget_rules_web.py`, the generated
`docs/mcs/FORGET_RULES.md`). The two tables of Wave 1 (`mcs_predictions`, `mcs_refs`) and their rules are built
and were independently reviewed on 2026-11-30, which sharpened decisions 3 and 5 as marked below; the tables of
Wave 4 are design only. Design: `docs/mcs/ARCHITECTURE.md` section 3.

## Context

No per-table statement of what `nsf forget` does existed, and no test failed when a new table had none. MCS adds
tables keyed by scope, and scope names are private. The first draft made a proposal's id a digest of its content,
kept a permanent transition log holding that id, and nulled digest columns on a forget "so the row keeps only
numbers". The review showed that a deterministic id is a proof: anyone holding the file and a list of candidate
names could recompute it and show that a forgotten scope existed and was adapted.

## Decision

1. **The registry.** Every table of every SQLite file the product owns has exactly one rule (cascade, scrub,
   orphan, expires, tombstone, numbers, audit, config, unrelated, or gap). A table without a rule, or a rule
   without a table, fails the tests by name. Today's gaps are stated as gaps and are not fixed in passing.
2. **MCS rows hold digests and numbers**, never a scope, epoch or partner name; JSON columns refuse free text.
3. **Any forget that touches a scope's readings deletes every MCS row of that scope**: its predictions,
   deficiencies, proposals, profile revisions and holds. The scope returns to today's arithmetic and starts again
   from nothing. Only a count per fixed word survives. For M1 this includes the scope's exclusions and the
   proposals its limits count (PREREGISTRATION, Correction 47).
   *For stored predictions the rule is wider, as built (2026-11-30).* The architecture's section 3.3 had the
   narrower text "when the scope is gone or any referenced row is gone", and a review showed a stored alarm
   outliving a forgotten reading it was computed from, and a camera reading moving a partner's alarm in the
   same epoch. Now: whenever a learning reading leaves an epoch (an owner's forget, or an expiry that does not
   keep it as a consolidated reading), or the epoch is forgotten, every stored prediction of that epoch or of an
   epoch linked to it is deleted with its references; and every `epoch.match` row is deleted on such a loss in
   any epoch, because a match's posterior is normalised over every epoch. The rule deletes more than it must,
   knowingly. Its cost: on an individual that does not keep expired readings (consolidation off, or the cap on
   consolidated readings reached) no stored prediction outlives its epoch's readings, so the two stored families
   never reach the floor of 20 outcomes there. That is accepted: under the owner's retention settings
   (consolidation off, or the cap on consolidated readings reached) expired readings leave nothing, and a
   figure computed from them would be the one derivative that outlives them. Under the narrower rule an alarm
   would live as long as the readings of its own window, so such an individual would show a rolling record over
   its retention period; `epoch.match` would still go on any loss, since its posterior uses every epoch. The
   narrower rule is not built; the wider one is kept because it is simpler and errs on the side of deleting.
4. **Proposal ids are random.** Idempotent drafting uses a separate content key that is deleted with the row. No
   other table keeps a proposal id; there is no transition log.
5. **A restore cannot bring a profile back**: the replay runs the same purge in the copy; uncleared holds and the
   owner's reverts are carried into it.
   *For stored predictions, as built (2026-11-30):* a restored copy keeps a prediction only while the live file
   still holds it; with no live file to ask, the copy is tested against itself only, as every other kind of
   record is in that case. A process that does not know the MCS tables may forget without touching them; the
   next process that does catches up from the deletion log, ordering by the file's own state version, never by
   a clock.
6. **The needle test** searches every text value of every table for the scope's name, for its digest and for the
   recomputed content key, in the live file and in a copy restored from an archive taken before the forget.
7. **MCS adds no forget kind and no tombstone of its own.**

## Alternatives rejected

- **A convention without a test.**
- **Keeping proposal and experiment rows "with the digests set NULL"**: the id and the derived numbers stay.
- **Scope names with a scrub rule**: one more place to forget to scrub.
- **A permanent per-proposal audit**: the owner's forget outranks MCS's audit; the mechanism-level audit (the
  improvement ledger) holds nothing of a scope.

## Rollback

The registry is code and tests; removing it removes a check, not a behaviour.

# ADR-092 Sealed sets by construction: drawn at look time from the frozen commit and a public beacon round named before it exists. R

Status: accepted, 2026-11-30, on the owner's answer of that day: "Need a better method for sealed test sets, that
allows agents read capabilities". **The seal is built** in Wave 0 (`src/neuroscifi/acceptance/mcs/seal.py`: `open`,
`complete`, `abandon`, `verify`, with the refusals of decision 3), and so are the look tool `final.py` (the
refusals, the draw, the `valid`, `void` and `result` lines), the checks of the thresholds file and of the
confirmation file that `seal open` runs before any level is spent, the rehearsal record, the re-drawing of the set
and the checks of the result line and the output file inside `verify`, and the statistics and the rule the
preregistration's corrections asked for. **Being built:** the fixes of an independent review of that code and what
Corrections 40 and 41 ask. **Not built, and required before the first look:** the rest of the mechanism beyond its
pure core, every arm, the driver, the metrics, the harness's controls, the scripts and the leak audit's count. The
one list is in `docs/mcs/PREREGISTRATION.md` section 11 (as of its Corrections 1 to 41 of 2026-11-30). Design:
`docs/mcs/ARCHITECTURE.md` section 16. Replaces, for MCS only, the house protocol of sealed files (ADR-075 and
`docs/quality/COGNITIVE_BENCHMARK.md`); the earlier programmes' withheld files keep their own rule.

## Context

The earlier programmes kept withheld worlds as plain files that lanes were told not to open, read once by the
main session. Nothing technical stopped a read, and two of the three Genesis withheld sets were partly spent
through such channels. The review proposed encrypting the files to an owner-held key and denying agents the paths.
The owner's answer rules that out as well: agents must be able to read.

## Decision

1. **A sealed set does not exist until its look.** The generator is committed and public. The set is drawn at
   look time from a seed.
2. **The seed** is the SHA-256 of the freeze commit, the SHA-256 of the preregistration as committed in it, the
   look's name and the randomness of one round of the drand beacon (chain
   `8990e7a9aaed2ffed73dbd7092123d6f289930540d7651336225dc172e51b2ce`, genesis 1595431050, period 30 s).
3. **The round is named before it exists, and the tool refuses to draw unless that is shown.** The open line
   names the first round at least 3,600 s (fixed) after the line is written, and the freeze and the line are
   pushed before that round is published. Before any seed is derived the tool requires: the hosting service's
   repository activity record, read through its API, showing the push of the open line's commit no later than
   60 s before the committed round's time, with `git ls-remote` for the ref and never a local ref; two pinned relays operated by
   different organisations (`api.drand.sh`, `drand.cloudflare.com`) returning the same round, randomness and
   signature and previous signature; a look name from the four preregistered ones; and the numpy version the open
   line recorded (the tool compares with the line, not with a pin elsewhere). Without
   them nothing is drawn. A completion refused for a cause that cannot change the seed (a relay or the hosting
   service not answering, the environment not yet the line's) may be retried until 7 days after the round; only
   a missing or late push record, or relays that disagree, close the open line as abandoned. It has spent its
   level either way. There is no unwitnessed look. Before the open line is written at all, the tool checks the
   thresholds file at the freeze and the record of a rehearsal at the freeze, so that a look that could be known
   to be wrong spends nothing (amended 2026-11-30 after an independent critic's review; PREREGISTRATION,
   Correction 21). It also reads the go or no-go from a committed confirmation file, computes it again and
   refuses unless it is "go"; and it pins every void rehearsal at the freeze, refusing when one failed for
   anything but an arm failing twice (Corrections 32 and 33).
   The beacon's BLS signature is recorded so that any third party can verify it with a drand client; the tool
   itself does not verify the pairing (no pairing library is a dependency). A `verify` step lets a separate
   session or the owner re-fetch the round, re-read the activity record and regenerate the seed afterwards.
4. **What is drawn**: every instance, each with its own parameter ranges inside meta-ranges committed in the
   preregistration, and its control material. The ranges are uniform on each meta-range in its registered scale
   and stratified in blocks of ten instances; these weights are registered, and a look estimates the mean over
   the meta-ranges under them (a ruling of 2026-11-30, made after the generator was built and before any
   mechanism code or result; the first version drew one set of ranges per look). Everything else is fixed in the
   freeze.
5. **Every open line is a look and spends its alpha**, whether or not it is ever completed, scored or reported
   (the alpha function counts open lines). At most two looks per mechanism and one replication. A void counts. A
   void replication is not repeated, and an abandoned first look is not followed by a second. A second look tests
   the same frozen mechanism.
6. **Agents and people may read everything at all times.** No deny rule, no key, no reading rule.
7. **The ledger** (`docs/quality/evidence/mcs_final_uses.jsonl`) is append-only JSON lines, each with a digest of
   its own content; anyone can regenerate a drawn set from the open and completing lines. The generator
   (`acceptance/mcs/worlds/`, built) reaches a sealed draw only through `Domain.sealed(open_digest)`, whose seed
   comes from `seal.seed_of` and from nowhere else; stream names are prefixed `sealed:` or `public:`, so a public
   path cannot produce a sealed set nor a sealed path a public one.
8. **A replication look** on a fresh draw is required before promotion (ADR-090).

## What it trusts, and what it does not protect against

It trusts three things, stated plainly: the hosting service's record of the push and its clock (the host's word;
if the repository is private the owner is the verifier); the two relays, and through them the drand network,
since the tool does not verify the signature itself; and that the branch is protected against force pushes and
deletion: the tool cannot detect either, and the owner sets the protection on the hosting service (**needs the
owner**).

It does not protect against overfitting to the generator family (it is public and may be drawn from without
limit), so every claim's scope is stated as that family; nor against a convention in the generator that nobody
thought to audit.

Nor against a void made on demand. Once the round is published the seed is public, so an operator can run the
frozen candidate on the drawn set privately and, on an adverse result, make the look void (an arm that fails
twice is enough). Nothing in the tools prevents it. It cannot raise the chance of a false "supported" above the
mechanism's level (the two looks' levels add to 0.0125 whatever chooses between them, and a replication is
still required and is not repeated when void), but it could hide an adverse result behind a void. That rests on
the record: the void line names the failed control, every control but an arm's repeated failure can be run
again by anyone, and `verify` is meant for someone other than the operator.

## Alternatives rejected

- **Files that lanes are told not to open**: sealed by obedience.
- **Encrypted sealed files and path deny rules**: lock agents out, against the owner's answer.
- **A seed chosen by a person, or a round chosen after it is published**: both can be searched.
- **Reusing the spent Genesis or OMNIMIND withheld sets.**

## Rollback

A look can still be run on a committed public seed, labelled as development evidence; such a run is not a look
and supports no claim.

# ADR-093 What the Metaplastic Cognitive System does not build, and why. R

Status: accepted (design), 2026-11-30. Design: `docs/mcs/ARCHITECTURE.md` sections 1 and 18;
`docs/mcs/EVALUATION_PLAN.md` section 13.

## Context

The directive lists techniques to evaluate and says: "Do not implement a technique solely because it is
biologically inspired or academically sophisticated", "Do not pursue complexity without demonstrated benefit" and
"Where a simpler mechanism performs equally well, prefer the simpler mechanism." The assessment
(`docs/mcs/RESEARCH_ASSESSMENT.md`) grades each, and the review of 2026-11-30 named what the first design would
have built before any result.

## Decision

**Not built, as a matter of principle:**

| Not built | Why |
|---|---|
| Autonomous model-weight adaptation; any training on the owner's material | prohibited by the directive and by the existing guard |
| Self-modifying code; a learner that can reach its evaluator, sentinel, budgets, permissions or admission thresholds | the directive's section 20; ADR-089 |
| Replay of evidence into beliefs or knowledge; interleaving | ADR-087 |
| A filtered belief that relearns without the owner | the owner's confirmation is an existing invariant |
| EWC, Synaptic Intelligence, Memory Aware Synapses | they approximate what the core computes exactly, and need weights |
| MAML, learned optimisers, population-based training | no differentiable learner; no task distribution |
| Contextual and strategy bandits | about 1,500 rewarded decisions per arm would be needed |
| Free-energy message passing; the hierarchical Gaussian filter | no function beyond the Bayes already present |
| BCM thresholds, synaptic tagging, synaptic scaling as mechanisms | no counterpart in a model without weights |
| Model self-assessment as a gate; a single intelligence or development score | the record; the directive |
| A new Presence word, a seventh MCP tool, a control path from the console or Pocket | surfaces show measured records through the existing status record |

**Not built until a mechanism is supported and replicated:** a child process with namespaces for experiments (no
experiment routine exists that takes anything but counts); a job runner with leases; a background session and its
timer; propensity logging of re-test choices; stored rows for the fourteen attribution classes; the console view,
the Pocket summary and voice sentences; the integrated experiments.

**Unmet, and said so:** a human-authored test tier (the owner: not now); evidence on a real individual's readings
(none exist yet); real resource pressure (shared host).

## Consequences

The directive's acceptance criterion "at least one eligible adaptive learning mechanism demonstrates a
preregistered improvement" may end unmet. The design makes that a reportable outcome with the measurement, the
registries, the forget registry and the look protocol still delivered; it does not make it less likely by any
means other than choosing the one mechanism that can be tested at this data volume and stating the test before
building it.

## Rollback

Each item can be built later by its own decision record; nothing here removes a capability that exists.

# ADR-094 One Presence entity per page, moved between three hosts and never re-created. R

Status: proposed on branch `presence`; not approved by the owner. Design: `docs/ui/PRESENCE_ARCHITECTURE.md`
sections 2 and 4. Project PRESENCE decision AD-1.

## Context

The directive asks for one persistent entity per client that keeps its identity, state and animation across modes,
workspaces, themes, resizes, rotations and hosts (§6.1), and forbids re-mounting it and competing animation loops
(§12, §18). Today each page makes one `Presence` (`presence/web/console-boot.mjs:10`, `pocket-boot.mjs:10`) with one
frame loop (`renderer.mjs:124-174`), and `mount(host)` already moves it without restarting (`presence.mjs:163-171`).
The console chooses the host with a MutationObserver on `data-view` (`console-boot.mjs:14-20`); the jump is
instantaneous, and nothing stops a second `new Presence` from being made.

## Decision

- Three hosts: `hero` (`#stageHero`, Presence mode), `adjacent` (`#stageAdjacent`, Workspace mode), `compact` (the
  existing `#presence` in the header, Control mode and the console's locked page).
- The hosts are the same on every device class: Workspace is never the header. On an upright phone the adjacent host
  is a band above the work, on an upright tablet a strip, elsewhere a column beside it. This follows the owner's
  standing rule that the entity is the hero of every view where one asks, researches or reads an answer; only
  management pages (Control) show it compact. Full-screen reading of one item keeps the adjacent host at its
  Workspace size and gives the item everything else (owner decision O19, default (b)); no reading view puts the
  entity in the header.
- A new module `presence/web/stage.mjs` (`mountStage`, `stage`, `Stage.transition(to, mutate)`) moves the entity
  with a measured transform animation through the Web Animations API (step by step: `docs/ui/PRESENCE_ARCHITECTURE.md`
  §4.3):
  - it measures the figure (`svg.pc-svg`), never the root button with its label;
  - it re-parents the root with the existing `mount()`, keeping keyboard focus when the focus was inside;
  - it animates the figure's translate and scale back to rest from `transform-origin: 0 0` (set by a CSS class),
    with the destination host raised above the sticky header for the duration. That class sets only `z-index`, on a
    host that is already positioned, and never changes `position` (a sticky band or column stays sticky);
  - no ancestor of a stage host is animated or becomes a stacking context while a move runs: the fade and slide of
    content entering a mode apply to the section's children other than the stage host, never to the section, so the
    entity never fades and the raised host can pass over the header;
  - a move that starts while the page is scrolled measures after the layout change, from the boxes as they are on
    screen then;
  - it lasts `--dur-move` (inside the directive's 160–300 ms).
  A new move starts from where the figure is on screen and cancels the running one. Reduced motion, a hidden page and
  the first placement move instantly.
- The size class is computed from the layout size (`ResizeObserver` `contentRect`), never from the box on screen,
  which includes the running transform. It is re-evaluated when a move ends (`presence.resized()`).
- A module-level guard in `presence.mjs` makes a second `new Presence` in a page throw, always (there is no build
  step, so no development-only check).
- Sizes per device class come from tokens defined in `docs/ui/RESPONSIVE_SPEC.md` §2, the only source of numbers,
  replacing `--stage-size` (`ui.css:105-109`).
- `__nsfPresence` gains `instances()`, `host()` and `moves()`, read-only. "One loop" is proved by a test wrapper that
  counts `requestAnimationFrame` chains, not by `stats().maxConcurrentLoops`, which `renderer.mjs:132` can never let
  exceed 1.

## Alternatives rejected

- A second, large "hero" instance beside the small header figure: two engines and two loops, which §6.1 and §12
  forbid, and two states that could disagree.
- Animating with `requestAnimationFrame`: a second loop beside the entity's own.
- Animating `left`/`top`/`width`: layout work on every frame (§12 "layout thrashing").
- Writing the transform through `style` attributes: forbidden by the console's `style-src 'self'` (`console/server.py:65-66`).
- CSS View Transitions (`document.startViewTransition`): the old figure is shown as a still snapshot for the move,
  so the entity stops living exactly while it moves, and the transition's overlay takes pointer input until it ends.
  An interrupted transition restarts from a snapshot instead of from where the figure is.
- Shrinking the entity into the header on phones in Workspace (an earlier draft): it breaks the owner's rule above.
- Scaling from the default centre origin, measured on the root: the figure would start off by half the difference
  of the two widths (about 165 px for a move from 48 to 378 px), and the root is not square.

## Consequences

`data-place` takes the values `hero`, `adjacent`, `compact` instead of `dock` and `header` (`presence.mjs:170`), and
`expand()` moves the figure into its panel only in `compact` (`presence.mjs:194`). The console's per-view docks are
removed with their layouts. Package 4A owns, for Phase 4, the pinned tests and re-specifies each, never deleting:
- `tests/e2e/test_presence.py:361-385` and `:584-618`, keeping their `data-size="expanded"` assertions;
- the placement assertion of `tests/e2e/test_ui_matrix.py:84-87` and its `STAGED` tuple;
- the dock assertion of `tests/e2e/test_console_artifacts_e2e.py:146`.
Each old and new check is listed in `PRESENCE_ARCHITECTURE.md` §3.5. A 420 px hero raises raster cost; 4A and 7C
measure it against the existing budgets (`tests/e2e/test_presence_perf.py:128-138`).

## Rollback

Remove `stage.mjs` and restore the MutationObserver placement; the entity, its engine and its compositions are
untouched by this decision.

# ADR-095 Modes come from addresses, read from one destination table; every existing address keeps working. R

Status: proposed on branch `presence`; not approved by the owner. Design: `docs/ui/PRESENCE_ARCHITECTURE.md`
sections 2, 3 and 5. Project PRESENCE decision AD-2.

## Context

The directive asks for three modes (§4), four navigation groups (§8), and that "route compatibility, direct links and
existing functional access" are preserved. The console has one hash router (`VIEWS`, `console.js:4-5`; `route()`,
`console.js:3331-3350`) that sets `html[data-view]` and turns any unknown name into `overview` (`:3333-3334`). Pocket
has no router: its links scroll one long page (`pocket/web/index.html:8`), and outside links point at its anchors (the
notification's `/#research`, `pocket/web/sw.js:24`; the manifest shortcuts `/#workspace`, `/#mark`, `/#sensor`;
`#pair=` invitations, `mobile.js:6-16`).

## Decision

- A plain-data module `presence/web/destinations.mjs` lists every destination of both apps: id, app, group, mode,
  address, legacy addresses, sections, heading, label, hint, keywords, owner flag, count element, whether the composer
  shows, menu order. The menu, both routers and the parity checks read it; nothing else lists destinations.
- The router sets `html[data-mode]` and `html[data-group]` from the destination, beside `html[data-view]`, whose values
  stay those of today for every existing view.
- An address is read in this order: empty → `#presence`; `#token=` and `#pair=` consumed as today; a destination's
  address; **an element id inside a destination's sections opens that destination at that element** (the anchor rule,
  which keeps every in-page link and shortcut working); an id outside every destination (the skip link's `#main`)
  changes nothing; anything else → `#presence`.
- New addresses: `#presence` (the default, both apps), `#growth`, `#privacy`, `#appearance` (console),
  `#appearance` (Pocket), and the item addresses `#knowledge/<id>` and `#graphs/<id>` (one item in Workspace mode;
  the lists stay Control). `#overview` stays and becomes the System page "Status"; the plan's separate `#health` is
  folded into it, in every document and package.
- The order against the consumed addresses is fixed by how the scripts load:
  - Pocket's `mobile.js` is a deferred classic script that runs before every module and reads `#pair=` first. Its
    `replaceState` writes `#spark`, so the shell's first reading opens Your Spark.
  - The console's `takeToken()` runs before `mountShell`, and is the shell's `intercept` on later `hashchange`s.
- The skip link moves focus without changing the address. A page loaded with an address of rule "outside every
  destination" opens `#presence`.
- A destination the server has not allowed (Pocket research off, including the notification's `/#research`) opens
  `#presence` with the existing words saying why. While the answer is not known yet, the destination opens with its
  own existing text.

## Alternatives rejected

- A mode kept outside the address (in memory or storage): it breaks direct links, the back button, Pocket's
  notification link and every e2e helper that navigates by address.
- Renaming existing addresses: needless breakage; `legacy` exists for any later rename.
- A separate `#health` page beside `#overview`: two pages for one kind of reading, the redundancy §8 forbids.

## Consequences

The console's skip link stops sending the owner to the Overview page (today rule "unknown → overview" catches
`#main`). The 13 existing console views and every Pocket anchor keep working; the tests that pin the sidebar and the
nav labels are re-specified in the same commits (`PRESENCE_ARCHITECTURE.md` 3.5). Each parity row's `target` names its
destination; a check joins the two so neither moves alone.

## Rollback

Drop `data-mode`/`data-group` and the new addresses; the console's `route()` and Pocket's anchors work as before.

# ADR-096 One menu that is also the command palette, and one attention chip for what needs the owner. R

Status: proposed on branch `presence`; not approved by the owner. Design: `docs/ui/PRESENCE_ARCHITECTURE.md`
section 6. Project PRESENCE decision AD-3; resolves contradiction 4 of the plan (§8).

## Context

Directive §8 asks for a compact navigation menu, a searchable command palette, contextual shortcuts, device-specific
drawers and sheets, and recent history, and in the same section: "Avoid redundant navigation mechanisms that perform
the same function." It also requires that critical warnings, active privacy-sensitive operations, pending approvals
and required interventions stay immediately discoverable. Today the console has a 13-link sidebar from 1000 px
(`console/web/console.css:337-346`) with the open-question and active-research counts (`index.html:19-20`); Pocket a
row of section links.

## Decision

- One `<dialog id="menu">`: a search field, recent items, the four groups. It is the menu when browsed and the palette
  when typed into. It is an anchored panel on a desktop, a side sheet on a tablet, a bottom sheet on a phone. Opened by
  the header's menu button, Ctrl/Cmd+K and `/`; Esc closes; arrows move; `g` `p` goes to Presence; `?` lists the
  shortcuts. Opened by touch or pen it focuses its heading, so no on-screen keyboard rises; opened from the keyboard
  or with a mouse, its search field. Choosing an entry from a sheet closes the sheet before navigating.
- One attention chip in the header, lit only by real states the page already knows, with no new polling: the console
  server stopped; a microphone or camera on; Pocket sensing on (with "Stop sensing" one step away); questions
  waiting; writes paused; Pocket's pairing refused or the Spark unreachable; an observation waiting for review; a
  research node's enrolment waiting for the owner (owner decision O7, default).
- Questions come from the Presence channel's state (condition `awaiting_permission`), which already updates on every
  page, so the chip lights while the owner stays on the idle Presence page. Before, they came only from a read made
  on a change of page.
- Every capture path sends one shell event, `nsf:capture`, at start and at stop. The five paths are the voice panel,
  Pocket dictation, "Mark an activity" by voice, the guided voice check, and sensing. So a live microphone or sensor
  on a page the router has hidden always shows.
- While the menu (a modal dialog) is open, the chip's entries are the menu's first group, "Needs you", with the same
  actions, on every device class.

## Alternatives rejected

- A palette plus a separate navigation drawer: two mechanisms doing the same job.
- A persistent bottom navigation bar on phones: §5.3 allows one only where essential; the menu reaches everything in
  two actions.
- Lighting the chip for finished tasks or autonomous work: the entity already shows them, and a chip that is always
  lit stops meaning anything.

## Consequences

The counts move from the sidebar into the menu entries. Enrolment requests are read with the header's existing reads
when a page loads or changes (`GET /api/web/nodes`), never on a timer. So one that arrives while the owner stays on
one page lights the chip at the next change of page; this is disclosed. A live light would need the Presence channel
to carry the count: a change to `presence/aggregator.py` that no package owns. The capture event is added by 3B
(the voice files) and 3C (Pocket's), and 7B tests each of the five paths.

## Rollback

Restore the sidebar; the destination table and routes are unaffected.

# ADR-097 The four groups, and where every existing destination goes. R

Status: proposed on branch `presence`; not approved by the owner. Design: `docs/ui/PRESENCE_ARCHITECTURE.md`
sections 3.2, 3.3 and 13; the data is the `target` of every row of `docs/ui/feature-parity.json`. Project PRESENCE
decision AD-4.

## Context

§8 names four groups and their contents and asks for every Console and Pocket destination to be mapped. The
inventory of package 1A lists 124 rows: 71 console, 25 Pocket, 4 setup page, 5 gallery, 19 command line only.

## Decision

- **Presence**: the new home, voice, the composer; "what it is doing now / what we were just doing" inside the
  entity's details on the home page (directive §8 puts current cognitive activity in Presence); on Pocket also the
  pair nudge and "what your Spark is doing".
- **Workspace**: research (report, history, monitors), questions, made and kept, and one knowledge item or one graph
  opened from its list (`#knowledge/<id>`, `#graphs/<id>`); Pocket research and the field session (field, sense,
  mark, review: owner decision O8, default (a)).
- **Mind**: knowledge and graphs (the lists), teach and beliefs, evidence, memory (with the memory inventory), a new
  "Growth" page (development counters, what it imagined, curiosity); Pocket's device memory and evening review.
- **System**: Status (`#overview`: birth record, regulation, resources, instance metadata, provider health, language
  model), autonomy, checkpoints, devices (`#phones`), a new "Privacy and web" page (the web settings, and the privacy
  sentence that says research questions go to search providers: O27), a new "Appearance" page (theme, motion,
  intensity, model doodles); Pocket's "Your Spark" (pairing, linked devices, research node, notices, and the sentence
  that Pocket only sends the question: O27) and Appearance.
- The shell rows (entity, menu, notices, confirmation, locked page, Pocket's link state) carry mode `all` and route
  `*`. Command-line rows carry the group they would join and no route; the phone setup page and the gallery keep their
  own addresses (route `null`).

## Alternatives rejected

- Keeping Overview's eight cards together: it is the dashboard grid §2 rejects, and its cards belong to two groups.
- Putting Pocket's evening review in the Field session (the plan's first proposal): it reviews and forgets what was
  learned, which §8 places in Mind. The owner's answer to O8 can move it.
- "What it is doing now" on the Mind page Growth (an earlier draft): §8 line 825 places current cognitive activity
  in Presence, and it is the written counterpart of the entity's state.
- Knowledge and graphs as Control pages only (an earlier draft): §4.2 names knowledge retrieval and relationship
  graphs as work that gets its own space; opening one item is Workspace, the lists stay Control.
- Adding surfaces for command-line-only capabilities without the owner: the quiet switch and removing a paired phone
  are owner decisions O15 and O16, defaulting to "keep the command, name it on the page".
  `nsf mcs` gets no surface: ADR-093 rules out a control path from the console or Pocket.

## Consequences

The Overview split moves the inventory, development, imagined and self-description cards to Mind pages, and the
"what it is doing now" card into the entity's details on `#presence`; package 5E builds them. Every move keeps
element ids. The owner's decisions that touch this grouping are gathered in `.omc/handoffs/presence/OWNER_DECISIONS.md`
(O8, O14, O17).

## Rollback

Change the `group` of a destination in one place (`destinations.mjs`) and the matching rows.

# ADR-098 One composer: the existing forms moved, with an adapter per app; request words only from real states. R

Status: proposed on branch `presence`; not approved by the owner. Design: `docs/ui/PRESENCE_ARCHITECTURE.md`
section 7. Project PRESENCE decision AD-5; resolves contradiction 6 of the plan ("paused", "conversations").

## Context

§7 asks to replace fragmented entry points with one composer that routes through the existing authorised systems,
keeps every limit, approval, cancel, retry and error, and says whether a request is drafted, submitted, queued,
running, awaiting approval, completed, failed, paused or offline. Today: the console's research form
(`console/web/index.html:145-155`, submitted by `submitResearch`, `console.js:3035-3075`, with the privacy refusal,
clarification and disclosure flow), the make form and drop zone (`:283-296`), the voice panel (`:412`), Pocket's
research form (`pocket/web/index.html:11-13`) and outbox (`outbox.mjs`). Research tasks have no paused status
(`webcortex/types.py:28-29`), and there is no conversation store.

## Decision

- The composer is the existing research forms moved to a shell-level bar, every id kept (`askObjective` and `askBtn`
  are used 20 and 21 times in e2e) except the two help lines that carry the privacy sentence, which keep their ids on
  the settings pages; new: attach (console, only while upload is on), Talk (goes to `#voice`), More.
- It keeps every recovery and every disclosure of the forms it replaces, the privacy sentence on a settings page:
  - web access off is its own outcome, `web-off`: "Not sent: web access is off", with a link "Turn it on" that
    calls the existing `showWebOff` (`console.js:1757-1761`) once `#privacy` has loaded;
  - the privacy sentence (`askHelp`, Pocket's `researchhelp`) is not part of the composer, nor of the research form
    on `#research`: it is on a settings page, in the same words, as visible text (the console's System > Privacy,
    `#privacy`; Pocket's System > Your Spark, `#spark`). The field does not point at it with `aria-describedby`, and
    focus or text in the field does not bring it back (owner decision O27, answered 2026-12-03: "This is not necessary
    in the always user facing UI. Add this to a settings page instead.");
  - attach is shown only while upload is on, read once at load from the artifacts list's `upload` field. While upload
    is off, "More" says how to keep a file with `nsf artifact add FILE`;
  - the history table (`askHistory`) stays on `#research`.
- `presence/web/ask-state.mjs` has only stateless mappings, `fromTask`, `fromSubmit`, `fromOutbox` and `fromDraft`:
  each turns what the app already holds into the words, and nothing else keeps a record of a request. The submit's
  outcomes are `task`, `history`, `clarify`, `refused`, `web-off`, `error` and `offline`. "Paused" comes only from:
  writes paused at submit (HTTP 507), a worker that stopped responding, the Spark holding an outbox entry, or the
  microphone paused in the background. "Cancelled" keeps its own word.
- Each app supplies an adapter whose actions are the existing calls: `submitResearch`, the task cancel and resume
  routes, Pocket's submit, cancel and continue; no new endpoint.
- **Updates: the console's research poll, widened.** It runs on the research view, as today, **or** while the
  composer has a task it started that is not finished. Off the research view it fetches only that task
  (`GET /api/web/tasks/{id}`) every 2 s. It stops when the task is finished, while the page is hidden, and while the
  server is offline, and it **resumes** when the page becomes visible again (`visibilitychange`) and when the console
  comes back online (`setOffline(false)`), if the composer still has an unfinished task. Pocket's poll already runs on
  every section, stops while hidden and resumes on its own `visibilitychange` (`research-ui.mjs:918`); it is unchanged.
- The web-off link "Turn it on" calls the existing `showWebOff` (`console.js:1757-1761`) after the page that holds the
  switch has loaded, so the switch is shown before it is focused; it does not rely on the address alone.
- The privacy sentence lives on the settings page of each app, where the owner looks for what is sent and to whom;
  the composer holds the field, its two button slots and the state line (O27). The privacy refusal and the
  "send these details anyway" confirmation (`console.disclose.ask-anyway`) stay in the composer: they act on a
  question being sent.
- "Conversations" are research history with follow-ups (`previous`, `console.js:3044`).

## Alternatives rejected

- A new "chat" endpoint and store: a new execution path and a competing source of truth (§1, §11).
- Folding "cancelled" into "failed", or showing "paused" for a task that is merely queued: both untrue (§6.4).
- An automatic resend after a privacy refusal: only the owner's explicit "send anyway" with confirmation resends.
- Reading the composer's state from the Presence channel (its long-poll already runs on every page). It holds at
  most eight activities (`presence/aggregator.py:576`). A finished task stays in it for only 8 s
  (`FINISHED_WINDOW`, `:49`). It has no cancelled state (`:427-449`), and it leaves out tasks that wait for approval
  (`:401-402`). "Finished" would have to be guessed from a task's absence.
- A transition function (`next(current, event)`) kept beside the mappings: a second record of the request's state
  that could disagree with the server's.
- Keeping the privacy sentence under the field, always visible or shown while the field has focus or holds text:
  the owner decided it does not belong in the always user facing interface (O27).
- Hiding the privacy sentence visually and keeping it as the field's description: a sentence a sighted owner cannot
  see is a forbidden way to lower a count (ADR-103), and the owner placed it on the settings page instead.
- An attach button that is always shown: while upload is off (the default) it would be a control on the idle page
  that cannot do what it shows.

## Consequences

`submitResearch` returns its outcome as an object (5D), with `web-off` as one of them. `schedulePoll` and `poll`
(`console.js:2159-2170`) gain the second condition, the hidden-page stop, and the resume on `visibilitychange` and in
`setOffline(false)` (`console.js:261`), which the console has no listener for today (5D; tests
`test_poll_stops_when_hidden` and `test_poll_resumes_when_shown`). The composer is absent where it would compete (voice, Control
pages). Pocket has no attach: it shows no artifacts (ADR-079). The package that moves the privacy sentence (3B for
the console, 3C for Pocket) updates the rows `console.disclose.ask` and `pocket.disclose.research` in the same commit:
`current` and `beside` point at the settings page, and `shows` and `capability` change only through approvals citing
the inventory decision `O27`, which excuses those two fields on those two rows and nothing else. The words, the
controls and the rows themselves stay.

## Rollback

Move the forms back into their sections; the adapters and state module are additive.

# ADR-099 Brand assets from one source; the header emblem is a third, scoped exception to the grayscale rule. R

Status: proposed on branch `presence`; not approved by the owner. Built by package 2B; recorded here. Project PRESENCE
decision AD-6; resolves contradictions 2 and 3 of the plan. Which emblem is used was settled by the owner's identity
instruction of 2026-12-02 (`.omc/handoffs/presence/IDENTITY_DIRECTIVE.md`; see ADR-108).

## Context

§3 makes the banner reference authoritative and asks for a scalable, generated brand system without taglines; the
header correction keeps the cyan-to-violet emblem in every app header. The owner's standing rule is a grayscale
interface with hue only for warning, danger and the entity's flairs; the palette test already allows the wordmark's
tints (`tests/console/test_palette_rule.py:20`). The gradient is described three ways: "cyan, electric blue and
violet" (text), cyan → indigo → fuchsia (the reference), cyan → blue → violet (the concept sheet). The existing
brain icon, `docs/assets/brand/neuroscifi-icon.svg` (byte-identical to Pocket's app icon), is drawn from the same
drawing as the banner's hash-locked emblem (both hemispheres, 16 folds, 7 links and 30 nodes; the icon's brain group is byte-identical to the banner's) and uses the
reference's cyan → indigo → fuchsia. It sits on a dark rounded tile and carries an animated pulse in a `<style>`
element. The owner's identity instruction asks to "preserve the icon's original visual character, recognizable
geometry, and established identity" and to avoid "redesigning, replacing, or unnecessarily stylizing the existing
logo". The brand lane then measured the unchanged icon at 28, 32 and 36 px (`.omc/handoffs/presence/REPORT_2B_BRAND.md`):
its lines are thinner than one pixel there, and only 2-4 % of its drawn pixels reach 3:1 on the light page, 6-8 % on
the dark. The owner was asked again with a comparison sheet and answered **A2** on 2026-12-02
(`.omc/handoffs/presence/OWNER_DECISIONS.md`, O1; `REPORT_2B_BRAND_A2.md`).

## Decision

- One source: the hash-locked emblem group of `docs/assets/brand/neuroscifi-banner.svg` and `build_wordmark.py`'s
  glyphs; a generator writes every derived file (static emblem, monochrome variants, horizontal logos, the banner
  without tagline, subtitle and description, rasters) and the inline header emblem between markers.
- The app emblem is static (no animation in the apps), with no `<style>` element and no `style` attribute.
- The palette rule gains `^--em-` for the emblem's own tokens: a third scoped exception after the flairs and the
  wordmark. An `--em-*` token may be defined only in `presence/web/theme.css` between the `nsf-emblem:begin` and
  `nsf-emblem:end` markers; the test checks where each definition is, because a name rule alone cannot.
- The rule scans every `*.css`, `*.mjs`, `*.js` and `*.html` of the console, presence, voice and Pocket web folders,
  plus `artifacts/web`. Today it scans eight named files, three of them scripts or markup
  (`tests/console/test_palette_rule.py:15-17`); a glob over stylesheets alone would drop those.
- The header emblem is the owner's choice **A2**: the existing brain icon, the same drawing. Every path and node of
  its brain group (2 hemispheres, 16 folds, 7 links, 30 nodes) keeps its exact path data, transform and centre; no
  fold or node is added, removed or moved. What differs is optical sizing for small sizes, which is line weight, not
  geometry: at 32 px the outline is 1.5 px, the folds 1 px at full opacity, the links 0.5 px at 0.6 opacity, the
  nodes 0.6 px in radius. It is static (the pulse is left out) and on a transparent ground (the header correction's
  "crisp transparent SVG"; the dark tile stays in the app icon).
- Colours per theme from `--em-*`: on the light theme darker tones of the same three hues, `#0B7A8B`, `#4E5EF5` and
  `#BE0AD9` (4.59, 4.51 and 4.52 to 1 on `#F6F4F3`), nodes in the ink colour, and no pale inner tint; the dark theme
  keeps the icon's own colours and tint (`docs/ui/RESPONSIVE_SPEC.md` §6.5, §7.1). Measured: 36-52 % of drawn pixels
  reach 3:1 on light, 44-51 % on dark.
- The files are `docs/assets/brand/options/emblem-option-a2-{light,dark}.svg`; package 2D-build promotes them to the
  header emblem through `scripts/brand/build_brand.py`. `tests/test_brand_assets.py` proves the same path data,
  transforms and node centres as the icon.

## Alternatives rejected

- A grayscale emblem: contradicts the header correction's "distinctive cyan-to-violet colour progression".
- Hand-made copies of the emblem per size: §3.1 asks for the existing pipeline.
- An animated emblem in the header: it would compete with the entity (§3.2).
- A "compact cut" with fewer folds (option B, the earlier recommendation of OD-1), or the concept sheet's simpler
  brain (option C): both redesign the logo, which the identity instruction rules out.
- The icon unchanged (option A): measured at 2-4 % legible pixels on light, it does not stay recognisable at header
  size; the owner chose A2.

## Consequences

`tests/test_brand_wordmark.py:68-78` is inverted (no tagline) and the one-wordmark-per-page check becomes one emblem
per page header; the emblem hash lock stays as the proof of fidelity, and 2B's test also proves that the header
emblem's path data, transforms and node centres equal the icon's. `pocket/web/icon.svg` and the PWA images are unchanged.

## Rollback

Remove the `--em-` exception and the generated files; the banner and the hash-locked source are untouched.

# ADR-100 Application headers show only the emblem: the owner's header correction supersedes the wordmark sections. R

Status: proposed on branch `presence`; not approved by the owner. Design: `docs/ui/PRESENCE_ARCHITECTURE.md`
section 6.1. Resolves contradiction 1 of the plan.

## Context

§4.1 and §5.3 ask for "compact NeuroSciFi branding" and §5.1 for "emblem and wordmark in the upper-left region". The
owner's later correction (`.omc/handoffs/presence/DIRECTIVE.md:1844-1869`) says every app header on every device shows
only the emblem, upper left, as an accessible "NeuroSciFi" with no visible text and a return-to-Presence action, and
that it supersedes all earlier header requirements. Today the console header shows the wordmark, "Owner console" and
the instance metadata (`console/web/index.html:5-13`), and Pocket's shows the wordmark and the link state
(`pocket/web/index.html:4`).

## Decision

The header holds, left to right: the emblem as a link to `#presence` in both apps (accessible name exactly
"NeuroSciFi"; "Back to Presence" is its accessible description and its `title`, never part of the name), the compact
entity host, the attention chip when lit, and the menu button. Nothing is shown beside the emblem: no wordmark and
no "NeuroSF" (ADR-108). The accessible name stays the official "NeuroSciFi": the header correction asks for "an
accessible NeuroSciFi label without visible text", and the identity instruction keeps it ("Do not remove semantic
information simply because the visible interface no longer displays a wordmark"). The wordmark appears only in
banners, repository documents and other brand assets, without subtext. The instance metadata
moves to Status (`#overview`); "writes paused" also lights the chip. Pocket's link state stays in the header as the
chip's text source and is shown only when something is wrong.

## Alternatives rejected

- Following §5.1's emblem plus wordmark: overruled by the owner's correction.
- A button instead of a link for the emblem: it navigates, so it is a link, and the address changes like every other
  route.

## Consequences

The header change is made in two steps.
- **Package 2D-build, before Phase 3, on today's layout.** It replaces the header's wordmark block and the header's
  descriptive brand text ("Owner console" in the console's brandline) with the emblem link. The owner's header
  correction removes "branding text … and descriptive text from all application headers"; "Owner console" stays in
  the tab title, the footer and the locked page. The emblem links to `#overview` (console) and the top of the page
  (Pocket). Everything else in the headers stays exactly as today: the instance details `<dl>`, Pocket's link state,
  the header heights.
- **3B and 3C** move the instance details to Status and Pocket's link state behind the chip, and point the emblem at
  `#presence`.
The wordmark tests change with ADR-099.

## Rollback

Restore the wordmark block in the headers from the generator.

# ADR-101 No framework; one shared shell, with layout kept in each app. R

Status: proposed on branch `presence`; not approved by the owner. Design: `docs/ui/PRESENCE_ARCHITECTURE.md`
sections 6 and 12. Project PRESENCE decisions AD-7 and AD-8 (one decision: how the new front end is built).

## Context

The console and Pocket are vanilla ES modules with no bundler and a strict CSP (ADR-001; `console.js:1`; one DOM
helper, `console.js:33`). §1 forbids unnecessary frameworks and §16 forbids conflicting visual systems or duplicate
implementations across parallel packages. The two apps must share the header, menu, modes and composer, but their
pages differ.

## Decision

- No framework, no build step, no runtime dependency.
- Shared modules under `presence/web/`, served to both apps through `presence/__init__.py:19-23`:
  `destinations.mjs` (data), `shell.mjs` (header controls, menu and palette, attention chip, the router: one
  `hashchange` listener per page), `shell.css` (header, dialogs, hosts, mode layouts, device classes, the size and
  duration tokens), `stage.mjs`, `ask.mjs`, `ask-state.mjs`, `ask.css`.
- Each app keeps its own layout and loaders: the console's `route()` becomes the shell's `onRoute` callback; Pocket
  gets a small one. `console.js` (3,377 lines) changes one package at a time, and new behaviour goes into new modules
  given a context object (as `loadArtifacts` does, `console.js:3224-3229`).

## Alternatives rejected

- A component framework or a bundler: a build step and a dependency for a problem the existing pattern solves, and a
  risk to the CSP.
- Two shells, one per app: two menus, two routers, two chips to keep in step.

## Consequences

Every shared module Pocket loads goes into its offline list with a new cache name (`pocket/web/sw.js:1-5`;
`tests/js/offline_check.mjs:26`, `:31`). The palette rule scans every stylesheet of the web folders, Pocket's
included.

## Rollback

Each shared module can be inlined back into its app; none holds state the server depends on.

# ADR-102 Nothing new is synced across devices; drafts and recent items stay in the page's memory. R

Status: proposed on branch `presence`; not approved by the owner. Design: `docs/ui/PRESENCE_ARCHITECTURE.md`
section 10. Project PRESENCE decision AD-9; resolves contradiction 7 of the plan.

## Context

§11 asks to preserve or extend continuity of preferences, theme, drafts and workspace selection "where appropriate
and supported", and to do it only through authorised persistence and transport, with no duplicate store and no
owner-only information on Pocket. No such transport exists for preferences or drafts. The console keeps the last
question in memory only, never stored (`console.js:3030-3034`); Pocket keeps its credentials in tab memory (POC-07,
`pocket/web/sw.js:15`) and nothing of the voice panel in storage (`voice-ui.mjs:42`).

## Decision

- Theme and entity preferences stay per browser in `localStorage`, as today (`theme.mjs:6`, `contracts.mjs:46`).
- Drafts, recent items and the open workspace stay in the page's memory. The composer's element persists across
  modes, so a draft survives every move inside the page.
- What is already shared stays shared and unchanged: a family's research tasks, research and voice handoff, the outbox
  per device.
- Two panes side by side (6A) are part of the open workspace: which items are open, and in which pane, is kept in the
  page's memory only.
- A dismissed cue under the entity is kept in the page's memory, keyed by its source (`task:<id>`, `question:<id>`),
  so it does not return while the page is open. After a reload a cue whose source is still real appears once more.
- Work history stays where the server already keeps it: research tasks with reports and follow-ups, made and kept
  items, the memory log, the autonomy decisions. The menu's "Recent" is the last five places opened in this tab.

## Alternatives rejected

- Drafts in `sessionStorage` (the plan's §6.2): it would store question text the console deliberately never stores.
- A preference or draft sync through the Spark: a new authorised contract and a new store, outside this project; left
  as a feasibility note.
- Storing dismissed cues: it would keep a record of what the owner looked at, which the console deliberately does not.

## Consequences

A reload empties the composer, as it does today. Cross-device continuity of drafts and preferences is disclosed as
not supported.

## Rollback

Nothing to roll back: no store is added.

# ADR-103 The 50 % simplification is an idle census counted two ways, and no control leaves the idle view without a row. R

Status: proposed on branch `presence`; not approved by the owner. Design: `docs/ui/PRESENCE_ARCHITECTURE.md`
section 11. Project PRESENCE decision AD-10.

## Context

§18 asks for at least 50 % fewer persistent idle-view navigation and visual elements, less explanatory wording, less
visual competition and a complete capability mapping, and forbids reaching them by removing features or controls.
The owner set how the 50 % is judged (O2, answered 2026-12-03): "Be reasonable, the 50% fewer is not a 'required'
target, but more of a directive target".

## Decision

The census of `tests/e2e/census.py` (package 1B, extended by 1D) counts, outside the entity and `aria-hidden`
content, at the eight viewports and in both themes: navigation items, other controls, containers, headings, visible
words, hued elements. It counts two ways, reported per device class:
- (i) the first screen, without scrolling (today's baseline, `docs/presence-project/baseline/census.json`);
- (ii) the whole idle document, everything reachable on the landing view by scrolling (1D measures its baseline on
  `dc64085`).

The 50 % is a directional target, not a pass / fail gate. The report gives, for every device class, the first four
together and the words under both counts, each beside its baseline and the reduction reached, measured honestly. The
direction:
- desktop and tablet: the first four together toward 50 % lower under both counts;
- phones: toward 50 % lower under count (ii). Count (i) is reported beside it with the reduction it reaches: today's
  phone first screens hold only 8 to 13 such elements, and the designed Presence home 7 or 8;
- every class: words toward 50 % lower under both counts.

No layout is contorted to reach the number. Hue only on the entity, the emblem and live warnings stays a hard rule.

Reductions that do not count, each caught by the census (design §11), are forbidden and fail the census whatever the
reduction reached:
- text moved into visually hidden elements: a count of visually hidden words not under `aria-hidden`, with an
  allow-list tied to parity rows. Words in elements with the `hidden` attribute inside the landing view's sections
  count too, unless an inventory row's `shows` declares the condition under which they are visible;
- a `<section>` swapped for a `<div>`, or a border removed while the box stays: containers are counted by role and
  by visible boundary (border, own background, shadow), not by tag;
- a control moved behind a disclosure: such a control must belong to a parity row whose target names the disclosure.

Every id visible in today's idle view belongs to a parity row whose target names a group and a route (or `*`), and
7A proves each such row reachable from the menu in at most two actions. The inventory is checked against a frozen
baseline (`docs/ui/feature-parity.baseline.json`): a difference from it passes only through one
`owner_approved_changes` entry `{row, field, item, reason, decision, approved_by_owner_on}` whose `decision` is an id
in the committed `owner_decisions` list, one entry per difference; the product's name changing from "NeuroSciFi" to
"NeuroSF" alone needs no entry (ADR-108; design §11).

## Alternatives rejected

- A visual judgement or a single screenshot comparison: not repeatable, and blind to removed controls.
- Counting only the console at desktop size: the directive asks for all three devices.
- Counting the first screen only: a phone's first screen holds so few elements today that halving it would mean
  removing the composer's own controls, which §18 forbids; and a first-screen count rewards pushing things below the
  fold.
- A pass / fail gate on the 50 %: it rewards contorting a layout to reach a number; the owner made the 50 % a
  direction (O2).
- Counting by tag (`article`, `section`): a tag swap would pass it without any simplification.

## Consequences

A package that changes an id, a control, a disclosure or a limit updates the parity data in the same commit, or the
inventory test fails. Package 1D is added to the plan for the second count and the detection.

## Rollback

The census is a measurement; it changes no product file.

# ADR-104 Entity states without a real runtime signal are disclosed, not drawn. R

Status: proposed on branch `presence`; not approved by the owner. Design: `docs/ui/PRESENCE_ARCHITECTURE.md`
section 9. Resolves contradiction 5 of the plan.

## Context

§6.3 lists sixteen states for the entity, including "reflection and metacognitive evaluation" and "self-evaluation
and improvement"; §6.4 forbids implying that the system is reasoning, learning or improving when that is not
verified. Today's 20 activities (`contracts.mjs:7-9`) each have a real source (`presence/aggregator.py`). Two of the
sixteen reach the entity from no source: a reflection does run and is stored (`webcortex/reflection.py:190-206`),
but the aggregator does not read it (`aggregator.py:450-465`); self-evaluation is the Metaplastic Cognitive System,
which ships its first mechanism off, shows nothing in the console, and rules out a new Presence word (ADR-093;
`docs/mcs/ARCHITECTURE.md:1461-1469`).

## Decision

- Each §6.3 state is drawn only from a signal that reaches the entity today; the map is in the design, section 9.
- Reflection and self-evaluation are not drawn and are disclosed as not shown. Uncertainty is drawn only while sources
  disagree (`comparing`), and otherwise said in words.
- Blends draw only from activities really running at the same time (`intent.others`, `interpreter.mjs:114`).
- Pocket's own sensors are not the Spark's attention: live sensing is shown by the attention chip, not by the entity.
- Showing reflection with an existing word, from a fresh stored reflection, is possible and honest but changes
  `presence/aggregator.py`: owner decision O11, default not shown.
- The anticipative cue (§10) comes only from a real pending question or a finished task, one at a time, with a
  "Dismiss" button. A dismissed cue stays dismissed while the page is open (ADR-102); dismissing never answers the
  question, and the attention chip stays lit while it waits.

## Alternatives rejected

- Drawing reflection or improvement from a timer or from MCS settings: theatre, which §6.4 forbids.
- A new activity word: MCS forbids one (ADR-093), and the existing vocabulary covers every real signal.

## Consequences

The acceptance report lists two §6.3 states as unsupported, with the reason. Today's 23 compositions and 4 overlays
stay (`canonical.mjs:210-221`).

## Rollback

Each state can be added later from a real signal by its own decision record.

# ADR-105 The final experience audit runs on a scratch instance, never on the running containers. R

Status: proposed on branch `presence`; not approved by the owner. Plan phase 8A. Resolves contradiction 9 of the plan.

## Context

§16 phase 8 says "interact with the running system". The owner's standing rule for this shared machine is never to
stop, restart, rebuild or write into the running `neuroscifi-*` containers or the real configuration folders.

## Decision

The independent audit starts its own instance: isolated XDG folders and search-key folder in the scratchpad, a
temporary database, a loopback console and a Pocket bridge on free ports, fixture search providers. Every report says
that the audit ran on a scratch instance and which results came from fixtures.

## Alternatives rejected

- Auditing the owner's running instance: it would touch the owner's real individual and containers.
- A screenshots-only audit: §16 and §20 forbid declaring done on screenshots.

## Consequences

Behaviour that depends on the owner's real data, hardware or devices (real phones, battery) is listed as not
verified, with what would verify it (the owner's hand checklist, validation matrix §5).

## Rollback

Not applicable: the decision only constrains how evidence is gathered.

# ADR-106 The workspace presenter: a registry by kind that keeps six provenance classes visibly apart. R

Status: proposed on branch `presence`; not approved by the owner. Design: `docs/ui/PRESENCE_ARCHITECTURE.md`
section 8. Built by package 5B.

## Context

§9 asks for a capability-aware presenter that picks a renderer from an item's type and metadata, is extensible, offers
focused reading, full screen, comparison, expandable evidence and export, and keeps verified evidence, owner-provided
information, system-made artifacts, inferences, imagined content and unsupported claims apart. Today the artifacts
view dispatches on `x.view` (`console/web/artifacts.mjs:208-223`) and the research report is built by `reportBody`
(`console.js:2002`); the provenance vocabulary is ADR-049 (`provenance.py`).

## Decision

`console/web/workspace.mjs` registers a renderer and a layout per kind (`report`, `document`, `held`, `table`, `svg`,
`raster`, `sound`, `explorable`, and `unknown` as the fallback), reusing today's renderers. `present()` draws the
item's provenance line before its content, from server fields only; an unreadable class shows "Not established",
never "verified"; classes differ by words first and shape second, never by colour alone.
- Two more kinds reuse today's renderers: `knowledge` (one knowledge item, `renderKnowledge`) and `graph` (one graph,
  `showGraph`/`renderGraph`). Their lists stay Control pages; opening one item (`#knowledge/<id>`, `#graphs/<id>`)
  is Workspace, as §4.2 asks for knowledge retrieval and relationship graphs.
- Comparison is two panes side by side ("Open beside", "Swap", "Close pane"; 6A).
- Export is command-line only today, and the presenter says so: every artifact's details show its export command
  (`nsf artifact export ID FILE`, the server's `export` field, `console/artifacts.py:465`), and a report's details
  show `nsf web show ID`. No export button is drawn.

## Alternatives rejected

- One generic card for every output: §9 forbids it.
- A new rendering library: none is needed for the kinds that exist, and the CSP forbids most.
- Knowledge items left in their Control page (an earlier draft): §4.2 names knowledge retrieval among the work that
  gets its own space.
- A download button for export: no browser export route exists, and adding one is a new data path outside this
  project.

## Consequences

Video and Pocket artifacts are not claimed (no renderer, ADR-079). A new kind is one registration.

## Rollback

The registry is a thin layer over today's renderers; removing it restores the direct dispatch.

# ADR-107 Browser engines: Chromium on the host, WebKit from Playwright's official container; one switch that fails loudly. R

Status: proposed on branch `presence`; not approved by the owner as a record. Design: `docs/ui/RESPONSIVE_SPEC.md` §8
(the browsers note) and `docs/ui/PRESENCE_VALIDATION_MATRIX.md`. Taken after the independent review of 2026-12-02
(finding F2); the WebKit runtime is the owner's answer to O10 of 2026-12-02.

## Context

The directive asks to "validate supported Chromium, WebKit and other existing browser targets"
(`.omc/handoffs/presence/DIRECTIVE.md:1489`). Natively WebKit could not start on this host: Playwright's WebKit build
(webkit-2370) is made for Ubuntu 24.04 and needs libraries this Arch aarch64 machine does not have (ICU 74,
`libxml2.so.2`, `libflite*.so.1`, `libjxl.so.0.8`, `libbacktrace.so.0`; `.omc/handoffs/presence/REPORT_1B.md:20-22`).
The baseline's census records "not captured" in every WebKit slot. Three places chose a browser at the time, and none
failed when WebKit was missing (3A, 3D and 1D change them):
- the shared browser fixture launches Chromium only (`tests/e2e/conftest.py:70-86`);
- `tests/e2e/test_voice_e2e.py` launches Chromium itself in four places (`:127`, `:392`, `:479`, `:527`, through
  `launch_chromium` with its own media flags);
- `scripts/ui/presence_capture.py` has its own `--browsers chromium,webkit` and records "not captured" for an engine
  that does not start, instead of failing (`:385`).

The owner answered O10 on 2026-12-02: WebKit runs in Playwright's official container image, one pull approved, with
the host untouched and the owner's running containers not affected.

## Decision

- **WebKit runtime (package W1, built).** A WebKit browser server runs inside
  Playwright's official container image, and the tests on the host connect to it. W1 owns
  `scripts/ui/webkit_runtime.sh` (start, stop, check) and `docs/presence-project/WEBKIT_RUNTIME.md` (how it runs,
  what it touches, what it costs). Nothing is installed on the host; the owner's `neuroscifi-*` containers are not
  touched. Built: one pull of `mcr.microsoft.com/playwright/python:v1.64.1-noble` (owner-approved, 2026-12-02);
  `scripts/ui/webkit_runtime.sh pull|start|stop|status|endpoint` runs the server in the limited container
  `nsf-test-webkit` on 127.0.0.1:29317; the image holds the browsers but not the server program, so `start` copies the
  host's own Playwright driver into the container; `scripts/ui/webkit_probe.py` passed (WebKit 27.2). It is
  Playwright's WebKit on Linux, not Safari on an iPhone or iPad: reports say "tested in Playwright WebKit".
- **One switch.** `NSF_E2E_BROWSERS`, a comma-separated list, default `chromium`, read by the browser fixture in
  `tests/e2e/conftest.py` (package 3A). `chromium` launches on the host as today; `webkit` connects to W1's server.
  A listed engine that does not start or cannot be reached fails the run with its error and the name of the owner
  decision. It never skips.
- **The other two places obey the same switch.** 3D changes `tests/e2e/test_voice_e2e.py`'s four direct launches to
  take their browser from the switch (Chromium keeps its fake-media flags; for WebKit the same tests run with WebKit's
  own media permissions, or fail loudly where WebKit cannot fake a microphone). 1D changes `presence_capture.py` so a
  listed engine that does not start fails the capture with its reason; "not captured" stays only as a record of the
  baseline.
- **Until a test has run in WebKit** (3A wires the switch), every document and report says "WebKit: not run yet"
  (never passed, skipped or "not used"). From then on, every test the documents mark "Chromium and WebKit" runs in
  both. Open finding, for 3A's first WebKit task: the console landing page logs about 20 style-src console errors per
  load in WebKit (Chromium none; cause unconfirmed); find the cause before filtering anything.
- **The owner's hand checklist** on the owner's own iPhone and iPad (validation matrix §5) stays in the review
  package as a complement: real Safari on a real device shows the on-screen keyboard, the installed web app and
  VoiceOver, which a container cannot.

## Alternatives rejected

- `pytest.skip` when WebKit does not start: a skipped engine reads as covered in a summary, and the directive asks
  for WebKit by name.
- Installing or building the missing libraries on the owner's machine: it changes the host's system packages.
- Declaring Chromium's results valid for Safari: the soft keyboard, `svh`, safe areas and the back gesture differ.
- The hand checklist as the only WebKit evidence (the earlier recommendation): the owner chose the automated runtime.

## Consequences

The acceptance report states, for every viewport, which engine ran. WebKit runs need W1's container to be up; its
memory counts toward the cap on heavy runs (plan §0 rule 2). The baseline's WebKit slots stay "not captured" (the
baseline was taken before W1); 7C compares WebKit results with Chromium's, not with a WebKit baseline.

## Rollback

Stop W1's container and set `NSF_E2E_BROWSERS=chromium`; nothing else changes.

# ADR-108 Brand identity hierarchy: the brain icon first, "NeuroSF" only where a name is needed, "NeuroSciFi" as the official name. R

Status: proposed on branch `presence`; not approved by the owner as a record. The hierarchy itself is the owner's
instruction of 2026-12-02 (`.omc/handoffs/presence/IDENTITY_DIRECTIVE.md`). The standard is written in
`docs/ui/BRAND_IDENTITY.md`, with a machine-readable audit of every visible brand instance in `docs/ui/brand-audit.json`;
both are owned and written by the identity lane (plan package 2D). Built by package 2D.

## Context

The interfaces name the product in full in many visible places: the generated wordmark in both headers
(`console/web/index.html:6`, `pocket/web/index.html:4`), the console's footer ("NeuroSciFi · Owner console · loopback
only", `console/web/index.html:471`), page sentences ("Talk to NeuroSciFi", `:409`; "what NeuroSciFi made",
`:278`), the voice panel ("NeuroSciFi speaking", `voice/web/voice-ui.mjs:150`; the transcript's speaker name,
`:186`), the voice check's steps (`voice-check.mjs:281-283`), titles and the web app manifest ("NeuroSciFi Pocket",
`pocket/web/manifest.webmanifest:2`). The owner asks for an icon-first identity: "NeuroSciFi should be recognized by
its brain icon first, named NeuroSF only when necessary, and formally identified as NeuroSciFi when appropriate".

## Decision

Three levels, in the owner's words:
1. **The brain icon** is the primary identity. Icon only in persistent headers, navigation, compact controls and the
   application's chrome. No wordmark beside it. The icon is the existing logo, the same drawing, with heavier lines
   for small sizes (the owner's choice A2, ADR-099).
2. **"NeuroSF"** is the abbreviated UI wordmark, shown only where a visible name is genuinely needed: onboarding and
   welcome, application selectors, compact titles where the icon alone would be ambiguous, user-facing messages that
   must name the product. Never added beside every icon, never repeated as decoration.
3. **"NeuroSciFi"** is the official name: the repository, official documentation, licences and attribution, package
   and integration names, technical identifiers, search and metadata where the full name is needed, and accessible
   names that carry the brand (the header emblem's is exactly "NeuroSciFi", ADR-100).

No technical identifier is renamed: packages, services, environment variables, API identifiers, URLs, persistence and
storage keys, the `nsf` command, CSS classes (`nsf-*`), and file names stay. The `--wm-*` rules in `theme.css`, which
only the header wordmark uses, are removed by 2D-build if nothing else uses them once the wordmark leaves the headers.

Every visible brand instance gets one of five treatments in the audit: icon only; icon with "NeuroSF" where justified;
"NeuroSF" alone; the full "NeuroSciFi" where official identification is necessary; or no branding where the element
is redundant. Package 2D applies them on today's layout before Phase 3. The emblem comes from the existing
generated-block pipeline, its colours and sizes from one marked emblem block in `presence/web/theme.css`; the few
sentences stay literal, so the gate keeps reading the exact words (`BRAND_IDENTITY.md` §11). 2D adds
`tests/test_brand_identity.py`, which scans the web folders for a visible full name outside the audit's allow-list. Every later package
follows `BRAND_IDENTITY.md`; the Presence design documents add no visible product name beyond what it allows.

**How the inventory gate treats the name** (the inventory lane builds this in `tests/console/test_feature_parity_inventory.py`
before 2D-build; the baseline is committed alone by the coordinator before any product change):
- Words, a capability and control names may differ from the frozen baseline by "NeuroSF" standing where
  "NeuroSciFi" stood, and by nothing else. That passes with **no** approval entry: the gate compares the new text
  with "NeuroSF" put back to "NeuroSciFi". So the seven disclosure rows that change by the name only (among them
  both microphone-consent rows) stay fully protected.
- A name **removed** from a sentence (for example "Let NeuroSciFi choose" becoming "Choose for me") is a real change
  of words. It needs one approval entry `{row, field, item, reason, decision, approved_by_owner_on}`, where `decision`
  is `IDENTITY-2026-12-02`, an id in the committed `owner_decisions` list at the top of `feature-parity.json`. One
  entry excuses exactly one difference. 2D-build records no whole-row approval.

**The voice says "Neuro S F"** (the owner's answer to O23, 2026-12-02). Three changes outside visible text follow,
and they are the only ones. The spoken sentences that name the product, the voice check's sentence and the research
note added to spoken replies, use "NeuroSF". A pronunciation entry for "neurosf" in `voice/engines.py:254` (beside
today's "neuroscifi") makes the engine say the letters, not guess a word. "NeuroSF" and "neuro s f" are accepted as a
spoken address beside today's forms (`voice/commands.py:67`), so the owner can call it by the name it says. And
`SELF_NAMES` (`webcortex/intent.py:134`) gains "NeuroSF", so a question such as "what does NeuroSF know about X" is
never sent to search providers with the product's own name as a subject. Without these three, the spoken name, the
spoken address and the search filter would disagree with the written name.

Answered and open, in `.omc/handoffs/presence/OWNER_DECISIONS.md`: the `nsf` command's own words keep "NeuroSciFi"
(O22, answered 2026-12-02); the voice says "Neuro S F" (O23, answered); the installed Pocket app keeps its names (O24,
default, the audit's recommendation); browser tab titles "NeuroSF · …" (O25, default); the "NEUROSF" lettering as
drawn (O26, default).

## Alternatives rejected

- A global search and replace of "NeuroSciFi": it would rename technical identifiers and official text, which the
  instruction forbids ("use source-aware code inspection rather than unrestricted global string replacement").
- "NeuroSF" beside the emblem in the header: the instruction forbids attaching a wordmark where the icon already
  identifies the product, and the header correction asks for no visible text.
- Removing the emblem's accessible name with the visible wordmark: the instruction keeps semantic information.
- Recording every renamed disclosure as a whole-row approval: it would free those rows, both consent sentences among
  them, from the gate for the rest of the project.
- A new branding framework or component library: the instruction asks to reuse existing infrastructure; one small
  identity source is enough.

## Consequences

Visible wording changes in the console, Pocket and the voice panel; the inventory's disclosure rows follow by the
name-only rule. The voice panel and the voice check keep their structure; only names change, as the audit decides.
Later Presence packages (3B, 3C, 5D, 5F) build on headers and words that already follow the hierarchy.

## Rollback

Revert 2D's commits: the identity source and the changed strings; no technical identifier was renamed, so nothing
else depends on them.

# ADR-109 The local model chooses the kind of research for a question that arrives without one; the wording rules are the fallback. R

Status: built on branch `auto-kind`; not yet merged. Extends ADR-022 (its wording rules, `intent.assess`, stay as the
fallback and as two routing rules) and ADR-036 (the local model is used for one more purpose). Code:
`src/neuroscifi/webcortex/kind_choice.py`, `orchestrator.prepare`, `webcortex/cli.py`. Measurement:
`scripts/bench_kind.py`, `src/neuroscifi/webcortex/bench/kind_questions.json` and
`docs/quality/evidence/kind_choice_decisions.json` (the figures below are quoted from that file).

## Context

Until now a question submitted without a kind was given one by `intent.assess`: the first wording cue that matches
wins, and with no cue the kind is a quick lookup (ADR-022, `docs/web-cortex/RESEARCH_ORCHESTRATION.md` §1). The
owner said on 2026-12-04: "No kind of research choice. Model/System needs a more autonomous and intelligence-based
decision layer to handle this." A person is therefore not asked to choose in the ask boxes, and the choice has to be
made by the system. Other entry points still accept a kind (Decision 6). The wording rules are cheap and predictable but read cue words, not meaning. On the held-out half of the
measurement they choose the right kind for 88.5 % of the quick lookups and for 5.0 % of the claim checks.

## Decision

1. When a question arrives without a kind and the `kind_choice` web setting is on, the individual's own answer model
   chooses one of eight kinds (`quick_lookup`, `fact_verification`, `comparative`, `deep_research`, `scientific`,
   `technical`, `change_detection`, `continuous`) and one reason code from a fixed list, in one structured call
   (purpose `research_kind`, at most 40 tokens, temperature 0). The kind `gap_resolution` is never offered: it is the
   worker's own. A reason code is accepted only if it fits the kind; an answer that is not exactly a kind and a
   fitting reason is not used.
2. The wording rules of `intent.assess` decide instead, with exactly the kind they gave before, whenever the model
   cannot: no model is set up, model reasoning is off, too little time is left (under 0.5 s), the question holds
   private details the owner authorised for the web, the same question is already open as an automatically chosen task,
   the model is starting or cannot be reached, it does not answer in time, its answer is cut short, or its answer is
   not usable. Each case has its own code and words in the record (`fallback`, `fallback_words`).
3. Two rules stay local and are decided before any call, which is then not made: a request to keep watching is a
   `continuous` task, and a question about this system's own dependencies is a `technical` dependency check (it reads
   the project's inventory and the registries and is never searched as written).
4. What the model is told: the question, after the privacy screen, and six values computed locally from what is
   remembered about it: how many remembered items relate to it (`remembered`), how many of them may be out of date
   (`stale`), how many are disputed (`disputed`), whether a current item states the answer (`answered`), whether two
   sides are named (`two_sides`), and whether the same question was researched and finished before
   (`asked_before`). No remembered statement, source, name or address is sent. What a person reads of the choice is
   the kind and fixed words for the reason code, never text the model wrote.
5. Time limit: a hard wall-clock limit of 2.5 s for the choice, counted from the start of the submission. Pocket's
   submission gets 1.5 s, because it holds a lock while it waits and every Pocket submission queues behind it. A spoken
   turn (`voice`, `pocket-voice`) gets 0 s: it is given the rules' kind at once, with `fallback` `no_time` in its record, because the spoken reply that the
   research was queued would otherwise follow up to 2.5 s of silence. The call runs in a thread that is abandoned at
   the limit, whatever the endpoint is doing.
6. The choice is recorded with the task: `choice` in the `submitted` event and in the task's JSON (`mode`, `by`,
   `because`, `because_words`, `rules_mode`, and `fallback` and `fallback_words` when the rules chose in place of the
   model). `nsf web ask` prints how the kind was chosen. `nsf web ask --mode` is refused with "--mode is no longer
   accepted: NeuroSciFi chooses the kind of research from the question. Run the same command without --mode." and
   `nsf web monitor add --mode` with "--mode is no longer accepted: every new monitor is a continuous investigation.
   Run the same command without --mode." (`cli.py` `ASK_MODE_REFUSED`, `MONITOR_MODE_REFUSED`; exit 2, nothing
   queued). `nsf web ask --web` researches on the web a question that would otherwise be answered from the
   individual's stored history. The command line is the only entry point that now refuses a kind. The MCP tool
   `web_research` (`mode`, `mcp.py`), the console's research API (a `mode` other than `auto`, `console/server.py`), the
   console's Monitors form and `orchestrator.submit(mode=...)` still accept one, and a kind that is given is used as
   it is.
7. The way back: `nsf web config --set kind_choice=false`. The wording rules then decide as before, no call is made
   and no `choice` is recorded.

## Alternatives rejected

- **Rules at submission, the model refining the kind later (in the worker).** There would be no delay at
  submission, but the kind shown to the person could change after the task was queued, and the requeue and the
  duplicate check would have to cope with a kind that changes. Choosing before the task exists fixes the kind, the
  budget and the duplicate key at insertion; the cost is the wait.
- **Better rules only.** Deterministic, but it is not what the owner asked for ("an intelligence-based decision
  layer"). The measurement shows how far the rules are from the readers' labels: on the held-out half they are right
  for 5.0 % of the claim checks and 13.6 % of the questions about studies (`scientific`).

## How it was measured

Source: `docs/quality/evidence/kind_choice_decisions.json`, with the raw runs beside it
(`kind_choice_development.json`, `kind_choice_held_out_look1.json`). Model: `qwen3-30b-a3b-instruct-2507-fp8`, served
locally on the reference DGX Spark.

The labelled set has 320 questions (`bench/kind_questions.json`), each with what the individual remembers about its
topic; 31 pairs hold the same text with two different memories. It was written and labelled on 2026-12-04, before
the prompt existed: one writer wrote the questions from plain descriptions of the kinds, without the code or the
wording rules; two readers on different models labelled every item independently (first kinds equal on 276 of 320,
Cohen's kappa 0.84), and a third reader settled the other 44, choosing only between the two readers' kinds. Whole
subjects belong to one half: 160 questions are the development half, for tuning, and 160 the held-out half.

The prompt was tuned on the development half only, in two steps. The first prompt was written without the set and
chose the right kind for 61.9 % of the development questions; it had one list for the kinds and one for the reasons,
the model could not pick `continuous`, and 31 of its answers were not usable. Variant 2, kept, has one
schema branch per kind and names the quick lookup as the default: 79.4 % on the development half (the rules: 36.9 %).
Variant 3 added a sentence to prefer the quick lookup and was rejected: 75.6 %. The held-out half was run once, with
the final prompt and schema (look 1, 2026-12-05), and has not been used to change anything. After this look a change
of the prompt or the schema needs a new held-out half.

The bar was set before any measurement. On the held-out half:

| Criterion | Rules | Model | Met |
|---|---|---|---|
| Accuracy averaged over the kinds at least 10 points above the rules, exact one-sided McNemar p < 0.05 | 25.7 % | 70.4 % (68 questions only the model got right, 24 only the rules; p = 2e-06) | yes |
| Claim-check (`fact_verification`) recall no lower than the rules', precision at most 5 points lower | recall 5.0 %, precision 33.3 % | recall 80.0 %, precision 84.2 % | yes |
| Over-spending at most 2 points above the rules' | 5.6 % | 12.5 % | **no** |
| p95 latency of the model's choice at most 2.5 s on this machine | | 0.691 s (p50 0.626 s, max 0.745 s, 158 calls asked) | yes |
| Every fallback gives exactly the rules' task | | one test per fallback code (`tests/webcortex/test_kind_choice.py`) | yes |

Four of the five criteria are met and one is missed: the model over-spends more often than the rules, as 12.5 % of
the questions against 5.6 %. Under-spending is the other side of the same choice: the rules under-spend on 48.1 % of
the questions and the model on 5.0 %, because the rules answer almost every question as a quick lookup. Counted
together, the model's choice is too large or too small on 17.5 % of the questions and the rules' on 53.8 %. The model
chose a kind the readers accept for 67.5 % of the held-out questions and the rules for 40.0 %. The bar is not met
(`bar_met: false`); the default was set on by the lead of the work on 2026-12-05 on that reading, the owner is told
and can overrule it by switching `kind_choice` off. Every kind's budget stays under the owner's ceiling and the daily
allowances, which the choice cannot change.

Known weakness. Questions about a current state ("is X still Y", "any update on Z") with nothing remembered are
often taken as `change_detection` where the readers wanted a quick lookup: held-out accuracy for `change_detection`
is 20.0 %, and for `quick_lookup` 46.2 % against the rules' 88.5 %, so the model is right on fewer quick lookups than
the rules, which answer nearly everything as one. Improving this needs a new held-out half. The set was written by
one writer; the figures say nothing about questions written another way.

## Consequences

- A submission without a kind may wait up to 2.5 s (Pocket 1.5 s) before it is queued; one from a spoken turn does
  not wait. Without a configured model, with reasoning off or with the switch off, it does not wait.
- A kind chosen by the model sets the budget of that kind, so the same question can cost more (a thorough or
  comparative kind) or less than under the rules. The budget stays inside the owner's ceiling, the daily allowances and,
  for an autonomous or MCP task, the autonomous clamp, which is applied again to the chosen kind.
- The limit bounds the wait, not the call. The caller is released at the limit; the abandoned call ends on its own:
  almost at once when the model's name is configured (the gateway's request carries the same limit), after up to
  about 15 s when the endpoint must first be asked for its model's name or its address is slow to resolve. Until then
  it holds one connection and the idle policy's in-use mark (the model is not unloaded meanwhile), and its ledger row
  is written late (`timeout`, or `ok` for an answer nobody reads). At Pocket's pace about ten such calls can be open
  at once in that worst case. The very first ledger open of a process happens on the caller's side and can add to the
  wait once.
- A question the model calls `continuous` is one research run with that kind's budget: no monitor is created and no
  later run follows, while its recorded reason reads "it asks to be kept informed". Without the wording cue that makes
  the rules choose `continuous`, the worker assesses the question's own text again, so such a task can even be answered
  from memory. A monitor is created only by the console's Monitors form, `nsf web monitor add` or the live benchmark.
  Offering a monitor from the ask box is not built.
- Two submissions of the same question whose kinds were both chosen automatically are one task, whichever two kinds
  were chosen; an explicit kind never joins a task of another kind. A requeued task keeps its parent's kind and records no
  choice of its own.
- A person can see how a kind was chosen in the task's JSON and in the output of `nsf web ask`. Pages that show it
  are not built yet.

## Rollback

`nsf web config --set kind_choice=false`. Nothing else depends on the setting; tasks already recorded keep their
`choice`.

# ADR-110 Sleep is an orchestrator outside the Metaplastic Cognitive System; what of ADR-093 it supersedes, row by row. R (H for the schema)

Status: accepted (design), 2026-12-07, on branch `cognitive-sleep`; not merged. The owner's directive of 2026-12-07
("Autonomous Cognitive Sleep System") orders it. Design: `docs/sleep/ARCHITECTURE.md`; coverage of the directive:
`docs/sleep/CAPABILITY_MATRIX.md`. Extends ADR-084 and ADR-093; supersedes two rows of ADR-093 and no other.

## Context

The directive asks for a scheduler that turns authorised off-hours into resumable cycles of reflection,
consolidation, research, synthesis, controlled self-improvement and validation, and says: "Extend the existing
Metaplastic Cognitive System (MCS), cognitive architecture, memory systems, predictive mechanisms, executive control
and autonomous learning capabilities. Do not create an isolated research agent or parallel cognitive architecture."
Two earlier decisions stand in the way of a literal reading. ADR-084: MCS is not an agent loop and holds no model
call. ADR-093 defers, "until a mechanism is supported and replicated", among other things "a job runner with leases;
a background session and its timer; ... the console view, the Pocket summary and voice sentences", and refuses "a
control path from the console or Pocket". No mechanism has been supported since (`docs/mcs/KNOWN_LIMITATIONS.md` §10).
The measured record is negative: at an equal allowance the shipped loop scored below a blind rotation, and no order
of re-checks showed a held-out gain (ADR-060; `docs/sleep/BASELINE.md`).

## Decision

1. Sleep is a package of its own, `src/neuroscifi/sleep/`, outside `mcs/`. A sleep **cycle** is a persisted,
   resumable pass over six phases inside an authorised local-time window (default 23:00 to 06:00), within fixed
   budgets, that gives way to the owner. It is an orchestrator: every phase calls a module that already exists
   (`reflection.report`, `governance.sweep`, `autonomy.admission`, `orchestrator.submit`, the competence registry,
   `sentinel.check`, `self_description.build`). It owns its schedule, its cycle and step records, a research agenda,
   dated snapshots of numbers the existing builders return, and a report. It owns no knowledge, no evidence and no
   authority.
2. **With its defaults a cycle changes no rule by which the individual learns.** Its research is what the existing
   admission rule admits, in that rule's order, as tasks of the existing origin `curiosity`, charged to the existing
   daily allowance and held by every list that treats research as autonomous. Sleep adds no origin, no cooldown and
   no order of its own.
3. It is driven by the existing tick: `sleep.cycle.advance` is the first line of `scheduler.tick`, and `nsf start`
   runs `nsf sleep tick`. No new unit and no new dependency.
4. Boundaries, each enforced by a scan test: `sleep/` reads MCS only through named read-only hooks; `mcs/`,
   `instance/store.py` and `instance/schema.py` never import `sleep`, so importing `mcs.session` loads no sleep
   module. The static import walk that pins files for an MCS look already reaches `webcortex/scheduler.py`; since
   the tick calls sleep, that walk reaches `sleep/` too, and sleep's files are pinned with the rest. `sleep/`
   therefore imports only by literal import statements. `sleep/` never imports `neuroscifi.acceptance`, writes no evidence-side table, and calls none of
   `evidence.observe`, `knowledge.decide`, `consolidate.run`, `strategies.record`, `mcs.session.once`,
   `sentinel.enforce`. No model call in the first run.
5. Schema 27 adds `sleep_cycles`, `sleep_steps`, `sleep_agenda` and `sleep_snapshots`. `MCS_LAST_VERSION` stays 26; a
   new constant `SAFETY_COPY_LAST = 27` drives the safety copy before the migration. Every table has a forget rule.
6. Sleep ships **off**, with no setup step. Permission to work is a window or the owner's "sleep now"; inactivity
   alone is never permission. The quiet switch holds every phase except closing, which is maintenance and can
   always finish.

**What of ADR-093 is superseded, and by which line of the directive:**

| ADR-093 row | Now | The directive's line |
|---|---|---|
| "a job runner with leases" | superseded for sleep's cycle only: one cycle at a time, the lease pattern of `web_tasks`, held during a slice | section 2: "concurrency protection", "idempotency", "restart recovery" |
| "a background session and its timer" | superseded for sleep's cycle only. MCS's own session (`mcs.session.once`) still has no background run and sleep never calls it | section 2: "a persistent, reliable and fully configurable cognitive sleep scheduler" |
| "the console view" | superseded for a Sleep card in the Growth view | section 6: the "Sleep and Cognitive Development" interface |
| "a control path from the console or Pocket" | superseded for sleep's own commands from the console (sleep now, wake, pause, resume, cancel, settings). No control path for MCS; nothing from Pocket | section 2: "manual start, pause, resume, cancel and wake" |
| "the Pocket summary and voice sentences" | stands | - |
| "propensity logging of re-test choices" | stands | - |
| "a child process with namespaces for experiments" | stands (see ADR-112) | - |
| "stored rows for the fourteen attribution classes", "the integrated experiments" | stand | - |
| Contextual and strategy bandits; weight adaptation; self-modifying code; a learner that reaches its evaluator | stand (ADR-112) | - |
| "A new Presence word, a seventh MCP tool" | stand: sleep maps to existing activities and adds no MCP tool | - |

## Alternatives rejected

- **A sleep phase inside `mcs/`.** It would put a scheduler, research submissions and later model calls inside the
  package ADR-084 keeps free of them, and would grow the pinned closure of `mcs.session`.
- **A separate research agent with its own queue, budget and memory.** The directive forbids it, and it would escape
  the lists (budget, quiet, privacy, the adaptation guard) that hold autonomous research today.
- **A new task origin `sleep`.** The first design had one; the review showed it escaped every list that names
  autonomous origins. Tasks are `curiosity` and are linked to their cycle by `sleep_agenda.task_id`.

## Consequences

A cycle with the defaults does little that the tick's idle path does not already do, by design: it adds the
window, the lifecycle, the agenda and the report. It differs from the idle path in three ways by construction:
linked tasks are stopped at window end, a per-cycle task cap applies, and unfinished items are deferred. Any gain
has to come from a candidate policy measured in the harness (ADR-112, ADR-113). A file at schema 27 is refused by
older software.

## Rollback

The behaviour: turn sleep off (`nsf sleep config`, or the console switch); an open cycle is cancelled and closed.
The data format: restore the safety copy taken before migration 27.

# ADR-111 "Replay" in sleep means re-reading stored records and re-running frozen cases; nothing generated is evidence. R

Status: accepted (design), 2026-12-07, on branch `cognitive-sleep`. Applies ADR-049 and ADR-087 to the directive of
2026-12-07. Assessment: `docs/sleep/RESEARCH_ASSESSMENT.md`.

## Context

The directive names "hippocampal replay and generative replay", "sleep-dependent memory consolidation" and
"complementary learning systems" and asks for "functional computational mechanisms rather than superficial
neuroscience-inspired terminology". In the literature replay strengthens a memory by presenting it again, and
generative replay presents samples a model produced. In this system a belief or a piece of knowledge is computed
from evidence rows, each with a source. Presenting a stored or generated item again as an observation would count
one source twice, or count the system's own output as a source. ADR-049 (nothing imagined is ever evidence) and
ADR-087 (no replay of evidence into beliefs or knowledge) forbid both.

## Decision

1. In sleep, **replay** means two things only: (a) re-reading stored records to recompute derived records and lists
   (the existing sweep; the duplicate and contradiction lists; the snapshot); (b) in the benchmark harness,
   re-running frozen past cases under a champion and a challenger, as regression testing.
2. No sleep phase writes an evidence-side row, raises a support count, or calls `evidence.observe`,
   `knowledge.decide` or `consolidate.run`. What a sleep cycle's research adds is exactly what any research task
   adds, through the existing path and its quarantine of page text.
3. **Generative replay is not built.** Reasons: it has no counterpart in a learner without trained weights; its
   demonstrated use is against forgetting in networks, which this store does not suffer; and its output would be
   model-written text entering the evidence side.
4. A hypothesis counts only through the settlement of its dated prediction against an external outcome.
5. Consolidation in the first run reads and lists: nothing is merged, compressed or archived. Deduplication that
   merges records waits for the owner (requirement B-09 is reported as not built).

## Consequences

The directive's "memory consolidation" is delivered as bookkeeping whose effect is measurable (staleness found,
contradictions listed, retention between snapshots) and not as a mechanism that changes what is believed. This is
stated in the report and in `docs/sleep/KNOWN_LIMITATIONS.md`.

## Rollback

A later record can add a mechanism that changes derived records, after a preregistered harness result (ADR-113).
The evidence-side rule (ADR-049, ADR-087) is not this record's to lift.

# ADR-112 Self-improvement in sleep: candidate policies, verdicts only from the harness, nothing applies itself. R

Status: accepted (design), 2026-12-07, on branch `cognitive-sleep`. Applies ADR-089 and ADR-093 to the directive of
2026-12-07. Pending owner decisions: `.omc/autopilot/decisions-pending.md` D-S1 (may anything apply itself) and D-S4
(weights and code).

## Context

The directive's phase E asks for "controlled recursive self-improvement": champion against challenger, isolated
experiments, and "autonomous promotion only for authorised, reversible, low-risk" changes, with a system that
"cannot modify its own boundaries or evaluators". The standing rules say: a mechanism without a preregistered
measured gain stays off; a look never turns anything on; the owner adopts every change; no weight adaptation; no
self-modifying code; no learner reaches its evaluator, budgets or thresholds. The arithmetic of the assessment
applies: a choice made once per cycle needs thousands of cycles to test in real time, so on a live individual no
in-product experiment can reach a verdict within months.

## Decision

1. Every alternative way of choosing, ordering, stopping or allocating is a **candidate policy**: a named, fixed
   alternative with one parameter, bounds, a default equal to shipped behaviour, and a report category (strategy,
   retrieval policy, procedure, parameter, workflow, prompt configuration; "model weights" exists and is always
   empty). First candidates: the order of re-verification, a breadth floor, a stop rule for items that never
   resolve, agenda continuity.
2. Candidates live in the harness (`acceptance/cognition/`) first. One enters the product (`sleep/policies.py`)
   only after it is supported there.
3. **A verdict comes only from the harness** (`supported | unsupported | harmful | inconclusive | void`, the
   existing rule), on generated worlds, with the criterion and thresholds committed first. The product cannot
   import the harness. Phase E reads the sentinel's check and the list of recorded verdicts shipped with the
   package, and applies nothing. "No candidate is supported" is a normal report line.
4. **Nothing applies itself in the first run.** Promotion = the owner sets the policy. No risk classes, no
   authorisation list and no promotion path exist yet, because nothing can reach them; the owner's answer to D-S1
   opens that work.
5. Nothing is computed "in shadow" on the owner's individual, and no choice probabilities are logged there.
6. The fixed budget table, the admission thresholds, the sentinel, the harness and its thresholds are outside
   every policy. `sleep/` writes no setting; only the owner's command and the console's settings route do.
7. No weight adaptation and no code change by the system, now or as a candidate. The assessment rejects weight
   updates for facts on the published evidence.

## Alternatives rejected

- **In-product shadow experiments on the live individual.** They cannot reach a verdict at one choice per night,
  and they are the propensity logging ADR-093 defers.
- **A bandit over strategies.** ADR-093: about 1,500 rewarded decisions per arm.
- **Launching the harness from phase E in the first run.** It needs the isolated child process ADR-093 defers; it
  is the later wave, after D-S1.

## Consequences

The first run delivers the path a change would take (candidate, harness comparison, verdict, owner's switch) and
demonstrations with planted candidates, one good and one bad, labelled as planted. It does not deliver a system
that improves itself. Second-order and third-order learning in the directive's sense are reported as not shown.

## Rollback

Not applicable: nothing acts. A later record may open a self-applied class after the owner's decision.

# ADR-113 How sleep is judged: arms at an equal allowance, the blind rotation and the shipped system as primary comparators, seeds spent once. R

Status: accepted (design), 2026-12-07, on branch `cognitive-sleep`. Protocol: `docs/sleep/PREREGISTRATION.md` and
`docs/quality/evidence/sleep_thresholds.json`, committed before the first mechanism package and before any sleep arm
runs. Baseline: `docs/sleep/BASELINE.md` at `a9e03be`. Pending owner decision: D-S5 (evidence from real use and a
sealed draw).

## Context

The directive asks for a versioned baseline before changes, independent evaluations, a three-way comparison
(the existing system, acquisition only, full sleep) at comparable budgets, thresholds before experiments, 7, 14
and 30-day observations, and no fabricated results. Its success criterion is a measured, durable improvement, not
activity. Earlier programmes showed how a comparison against the shipped system alone misleads: the shipped loop
is itself below a blind rotation at equal allowance, so "better than shipped" can still be worse than doing
nothing clever.

## Decision

1. **Vehicle**: the learning-cycles harness (one cycle = one day with a daily allowance) with a sleep step between
   its run and its scoring. With the step absent the committed baseline must reproduce with 0 differing leaves.
2. **Arms at an equal allowance**: E, the shipped system with idle investigation on; K, the allowance spent on
   investigation only; S0, sleep with its defaults; S+, sleep with one candidate policy at a time and with all
   together; R, the blind rotation. These carry the directive's three-way comparison (E, K, S).
3. **Primary comparators: R and E.** No claim that a sleep arm beats the existing system is made without the R row
   beside it.
4. **S0 is not E.** By construction S0 differs at least in these ways: tasks linked to a cycle are stopped at
   window end; a per-cycle task cap applies; unfinished items are deferred and go back to admission. The
   preregistration lists every source of difference (in the vehicle also the moment of the extra admission pass
   and the sweep) and the expected size; a difference is reported, not assumed away. A candidate is credited only
   with what it adds over S0.
5. **What cannot move by construction is said beforehand.** With the defaults, the reflecting, synthesising,
   improving and validating phases read and report; the result lists, for each phase, which metric it can change.
6. **Instruments**: generated worlds with several domains, multi-hop facts, change over time and probes with
   generator truth; a task-by-time matrix (learning efficiency, forward and backward transfer, forgetting);
   resource use per cycle. No model grades anything. Reasoning with the local model is not measured in the first run.
7. **Seeds**: pilot, development and held-out ranges are frozen first. A held-out set is marked spent in a ledger
   by a line written before scoring and is reported once. Later packages use development seeds only. Every agent
   that builds can read the generator: that limit is printed with every result. A sealed draw needs the owner.
8. **Controls**: a no-op must not be supported; a planted gain must be found; a cheater that reads generator truth
   must be caught or impossible. Planted good and bad candidates are labelled as planted.
9. **Horizons**: accelerated runs of 14 cycles, 30 if the runtime allows. On a live individual `sleep_snapshots`
   keeps one dated row a day and `scripts/sleep_longitudinal.py` prints "not run" for a horizon without data.
10. Records that came through Brave search are excluded from every count (Brave's terms).

## Consequences

With its defaults the first run cannot show anything toward the directive's success criterion; only a harness
comparison of a candidate policy can, and its result is recorded whatever it is. The 7, 14 and 30-day observations
on a live individual are not run until calendar time has passed with sleep on.

## Rollback

The protocol is a document and a thresholds file; a change to either after a run is a new version with a new
ledger line, never an edit in place.

# ADR-114 Neuro in every activity scene: the creature uses its object; the 22 px indicator keeps the object alone. R

Status: accepted, except item 5: not approved, to be shown to the owner. 2026-12-08, round six 2026-12-09, on branch
`living` (package L1); the owner's decision. Detail: `docs/presence/CHARACTER.md`.

## Context

Nine of the twelve activity scenes (listening, ideation, construction, achievement, execution, discovery,
experiment, exploration, growth) drew the object of the reference grid alone: headphones, a bulb, cubes, a
mountain, gears, a rocket, a flask, a map, a seedling. Reading, computing and researching already drew the entity
with its object. The entity is the hero of every interaction view, so in nine scenes there was no hero.

## Decision

The owner, verbatim: "The nine object-only drawings are redrawn as Neuro using the object (wearing the headphones, on
the summit by the flag). The objects from your reference grid stay; the tiny 28 px indicator keeps today's drawing."

1. **One creature.** All twelve scenes draw the same seated creature (`canonical.creature`, body radius 19.5, the
   seated eye pair) on the same ground line, using the reference object: it wears, carries or holds it, or turns
   toward it and looks at it. The object is today's drawing, made smaller by a similarity (`copyAt`). The 23
   names, the 14 slots and one accent colour per scene stay; each object fits five ink marks and three accent
   marks, and `m5` and `a3` stay free for the condition marks.
2. **Roles.** Each composition names the role of each mark (`roles`: held, standing, spark), and `held` lists what is
   worn or carried. The motion engine reads them in place of its old guess from the slot name. A held mark moves
   exactly with the body.
3. **Sizes.** The full and compact sizes show the creature, from one drawing per scene. At 40 px the clear gap
   between the eyes is at least 1 px (1.21 px, 3.4 units), and the creature's area is at least 0.62 of the solo
   figure (0.67 by scale).
4. **The indicator keeps today's drawing.** At the indicator size (<= 28 px; Pocket's navigation draws 22 px) a
   scene draws the object marks it names (`indicator`), no creature. Pocket's indicator is a second renderer on the
   compact header figure; it keeps those marks whatever size the figure is (`renderer.keeping`) and draws them at
   1 / `indicatorScale` (`renderer.zoom`), so the object has today's size and stroke weight. Measured once on
   2026-12-08 against today's renderer: six of the nine are today's picture within 0.22 px at 22 px; execution's
   gear differs by up to 0.45 px (an object slot has 28 points where the body slot had 72); experiment's liquid is
   smaller than today's by up to 2.7 px, because in the scene it must stay clear of the flask's stroke.
5. **Not approved, to be shown to the owner** (round six, 2026-12-09; the picks are provisional until the owner has
   seen them; the owner's sheet is `.omc/handoffs/living/l1/owner-choices-*.png`, the kept drawings
   `tests/presence/variants.mjs`, test data only, never shipped):
   - **Five indicators differ from today's** (measured at 22 px against today's renderer; the other seven equal
     today's within 0.45 px, construction among them again, as it draws today's two cubes below the one being
     added): reading, computing and researching (today the same bare figure for all three; now the book, the laptop
     and the telescope); growth (both leaves of the seedling; today's one leaf read as a joystick); experiment (its
     liquid smaller than today's by up to 2.7 px, because in the scene it must stay clear of the flask's stroke).
     The owner may restore today's (`.omc/handoffs/living/l1/indicator-*.png`).
   - **The achievement seat.** The owner's example puts Neuro "on the summit by the flag". Drawn there in the first
     rounds, the creature was taller than the mountain and the seat read as an arm hugging it, so it ships sitting at
     the foot of the mountain, looking up at the flag. A drawing on the summit (a flat-topped peak) and one with the
     flag planted beside it are kept.
   - **The rocket for discovery.** Four cold readers read every rocket drawn as a launch, none as a discovery. It
     ships with the rocket, the owner's reference object; a drawing without a rocket (a shining find on the ground)
     is kept.
   - **Computing: the laptop against the monitor.** It ships with today's laptop and a blinking cursor; a reader
     found a screen with code brackets clearer at 40 px; it is kept.
   - **The eyes toward the object.** In every activity scene the eyes sit toward the object (`TOWARD`, 0.35 of the
     body's radius to the right; in ideation up toward the bulb) instead of centred. Shown to the owner with the
     sheet (`gaze-pairs-light.png`); not approved.
   - **An offered improvement: the achievement indicator with its flag.** Today's indicator and the shipped one drop
     the flag, and what is left reads as a tent or a mast at 22 px (three readers). The shipped indicator stays
     today's; a kept variant keeps a flag a third larger.

6. **Focus.** Each activity scene names the object its creature attends to; the planner passes it to the scene as
   a point in scene units (`scene.focus`), data only, for the behaviour layer to turn the eyes toward.

## Rejected

- **The creature at the indicator size too.** At 22 px the creature and its object together are a few pixels each:
  the indicator would show one blob for all twelve activities.
- **A smaller creature beside a full-size object.** Below 0.62 of the solo size the two eyes close into one mark at
  40 px; the character would not read as the same one.
- **Redrawing the system and entity states** (responding, waiting, error and the others). Not asked; they are the
  creature already.
- **The object in front of the creature, over its face.** Strokes are not filled, so a mark across the body would be
  read as a feature of it. Objects touch or cross the outline only at its edge (a cup on the ear, the map against
  the side); nothing lies inside the outline near the eyes, and the check holds this.
- **A compact drawing of its own for construction.** Tried in the first round: the header figure is compact, so
  Pocket's indicator showed the compact drawing's cubes, not today's. One drawing per scene; the carried cube moved
  from the head to the side, which also keeps it clear of the eyes.
- **A ledge on the mountain for achievement.** Tried in the second round: the stroke from the creature's belly to the
  slope read as an arm, and the mountain was smaller than the creature. The creature has no arms; only what it wears
  or carries touches its outline.
- **A lean toward the object.** Tilts of 3 to 12° were drawn in the first two rounds; no reader saw them at 112 px.
  The creature sits upright, and its eyes carry the attention.
- **The creature on the right in discovery, with smoke on the ground** (third round): a fresh reader saw a launch,
  the smoke as a second little creature, and a creature that did not watch. It sits on the left like every scene.
- **A carried cube held against the side** (third round): nothing was brought anywhere, in the still or the clip.
  The top cube of today's three now hangs over the two below and is set down into the notch between them.

## Consequences

Re-recorded on purpose: the plan snapshots, the gallery pictures (and two new ones, `gallery-indicator-*.png`), both
reduced-motion digests of `motion_check.mjs` (the static geometry and the re-plan sequence), and Pocket's shell cache
name with its pin in `tests/js/offline_check.mjs`. Changed pins: `client_check.mjs` (reading's indicator draws its
book; body and eyes are pinned on `present`), the e2e indicator tests in `tests/e2e/test_presence.py` (listening in
Pocket's navigation; all twelve in the gallery's indicator panel; construction keeps today's cubes). Scenes carry a
`focus` field (validated: a point on the canvas, or null). State fixtures are unchanged.
`tests/presence/character_check.mjs` holds the size, eye, face, ground, role and indicator rules for every scene.

## Rollback

Revert the L1 commits: the drawings, the roles and the indicator marks are data in `canonical.mjs`; the planner,
validator and renderer read them only when a composition names them.

# ADR-115 One focus task per page, and its state drawn as the ask box's foot ("the thread"), not as a strip under the entity. R

Status: accepted, 2026-12-08, on branch `living`, package LIVING S1. Owner decision: `LIVING-ANSWERS` 3 and 4
(`OWNER_DECISIONS.md`, answered 2026-12-08). Design: `.omc/handoffs/living/DESIGN_SURFACES.md` §5 V2-1..V2-8 and §6
V3-1..V3-6.

## Context

A running research task was shown in five places at once on the console (the entity's word, the report's status
badge, its five stage pills, the history row and the ask box's line) and in three on Pocket (the entity, the card's
stage line, the ask box's line), with two Cancel buttons on Pocket and the "Who drives this research" box inside the
card. The owner chose one quiet line joined to the ask box, holding the step, a mark per page read and Stop, with
the stages, counts, who asked, the kind and why, the budget and (Pocket) the hand-off controls opening from it, and
the stage said once, by the entity. Two questions follow: which task that line is about, and where it is drawn.

## Decision

1. **One focus task per page**, kept in page memory only by the page's ask-box adapter (`ask-console.mjs`,
   `ask-pocket.mjs`): the task this page last sent, continued or resumed, or the report or card the person opened.
   Only what the person does sets it; a poll's row follows the focus task and never makes another task the focus (a
   monitor's, sleep's or another device's task, or a report the page drew after a reload). A Send whose answer is not
   a task leaves the earlier focus task the focus. While it runs it is followed; when it ends its outcome and its
   action stay until a new question is sent or another task is opened. There is no Dismiss and no timer.
2. **The thread is the ask box's foot**, the state above the pill that already stands on the phone keyboard
   (`presence/web/ask.mjs`; view model `ask-state.mjs` `thread`, `say`). Cancel is its last action, one Shift+Tab
   from the field, and while the focus task can be cancelled its Cancel stays in the foot whatever else the line
   shows (a question back, an error, a question waiting on the device). Reading and Tab order: the sentence, the
   step, Details, the details it opens, the actions. The details open in place, outside the ask box's form (the
   pill's form holds nothing else), never in the entity's band. A poll draws the focus task's line over its own
   thread or an empty line, never over a message. The view model is the ask box's existing state table, extended;
   `line` keeps today's sentences, so the table's pins hold, and `thread`/`say` carry what is drawn and announced.
   **The room it takes.** The thread is one row (compact) whenever, drawn in two rows, it would make the ask box cover
   more than 40 % of the visible height (`COMPACT_SHARE`, measured on the laid-out box, so a phone held sideways, the
   keyboard open and large text on any screen all count). The one row is the floor: the pill and one row with the
   step, Details and Cancel; where even that covers more, the box is that floor (measured on Pocket at 320×568 with
   200 % text: 53 % of the height, where the base's box took 90 %; on a phone at 390×844 with 200 % text 34 %, the
   base's 53 %). The page's scroll padding follows the box's real height (`--ask-h`), so every control of the page
   can be brought whole into view above it (`tests/e2e/test_thread_e2e.py`, 100 % and 200 % text, 320 px wide). In compact the sentence is one clipped row (its whole text first in Details) and the page marks leave
   the row; their count stays whole in Details ("n pages so far"). When the actions no longer share one line (tight),
   all but Accept and the last move into Details. **In every mode** the step and Cancel stay on the line, and an
   offered hand-off keeps its whole sentence and Accept on the line and is announced once (`LIVING-ANSWERS` 4, "an
   offered hand-off still surfaces by itself"; Pocket has no Decline: an offer lapses after five minutes). **A
   reading the owner can overrule:** answer 3 says the line holds the step, the page marks and Stop; that the marks
   may leave the line in compact and tight (only then, and only with their count whole in Details) is the lead's
   reading of it for small rooms, not the owner's words; it is on the owner's list.
3. **Each stage is announced by one live region.** The page's entity line writes its lead task on the box
   (`data-lead`). While that is the focus task the entity's own live region says the stage with its step and the
   thread's status region says only what the entity does not (cancelling, no worker, an offer, an ending, a Send's
   outcome); otherwise the thread says it. The console's `#researchLive` says every ending and the open report's
   changes as before S1, never the focus task's. On screen the console's line leaves the running stage word to the
   entity when the entity shows that task (`LIVING-ANSWERS` 3); Pocket's line says the stage word always
   (`LIVING-ANSWERS` 4, "one stage line on Pocket, by the ask box"). The entity's detail line (`#presenceLine`) and
   the voice page's notice show as before S1.

## Alternatives rejected

- **A strip under the entity** (a progress band in the hero or the band beside the work). Rejected: it would sit in
  the entity's band, which the entity owns on every device (owner rule: the entity is the centrepiece), would add a
  third place for the same state rather than replace two, would be out of reach of the phone keyboard (Cancel must
  stay above it and next to the field in Tab order), and would need its own place in every layout class where the
  ask box's foot already has one, measured and tested (RESPONSIVE_SPEC §3.5).
- **Following every running task** (a list in the foot). Rejected: the line would be about tasks the person did not
  ask about on this page (monitors, sleep, other devices), and Cancel would no longer have one obvious target.
- **Removing the ended focus on a timer**. Rejected: the outcome and its action (Open, Resume, Run again) are the
  home of the facts the badge and pills held; a timer would take them away while the person reads.

## Consequences

The console report keeps what is about the report (Live or From cache, Answered from memory, kind, origin, times)
and the sentences that say more than the stage (cancel requested, no worker, the worker stopped, the error, Resume or
Run again); its stage pills and "nothing is estimated" are the thread's details, and its status badge shows only
while the line does not speak for it (another task is the focus, a report the page drew without the person opening
it, or a message on the line). Pocket's card keeps the answer; its stage line (`#researchstage`, a live region) and
its second Cancel are gone while its task is the focus task and the line speaks for it; otherwise the card shows the
stage line's text and its own Cancel and Continue. That text is a status region (`#researchcardstage`, one node)
only while the card's task is not the focus task (between an accepted Send and its `openTask`, or for good when that
`research_get` fails), the one case nobody else says its stages; for the focus task the thread says them (or its
line under a message), so each stage is still said once. "Who drives this research" is the thread's details
(feature-parity approvals under `LIVING-ANSWERS`). For the focus task, Pocket's old stage line announced every stage
itself; the thread's status region (or the entity's) does now: the owner is asked to confirm that replacement.

Measuring (P2): S1 removed the card's stage line, which ended Pocket's window in `scripts/ui/living_measure.py`'s
layout part; commit d55aaa49 ends it at the ask box's line instead. With that same window the phone gives 0.035 /
0.846 / 0.035 / 0.035 on the base and 0.021 to 0.152 on S1. The large runs come from a race that exists on the base
(the run's end and its report land in different frames, and the list row above the card shrinks by a line between
them); S1's part of it, the footer pushed off by the report, is gone (`#researchview[data-running]` keeps the
report's room). The row is the list's own, drawn as before S1, so it is left as it is
(`docs/living/BASELINE.md`).

## Rollback

Revert the package's commits: the thread is additive in the view model (`line` is unchanged), and the removed
markup and labels are restored with the commits that removed them.

# ADR-116 The answer's frame: one shared module draws the form the answer model chose, above every section of today's report ("stage open"). R

Status: accepted, 2026-12-09, on branch `living`, package LIVING S2b-2. Design: `.omc/handoffs/living/DESIGN_SURFACES.md`
SD-3, §5 V2-5..V2-8 and §6 V3-2..V3-6; brief `BRIEF_S2B2.md`. The owner's question 7.1 (may the sections under the
answer be closed by default?) is not answered: this is the stage that needs no answer.

## Context

The answer model (`presence/web/answer-model.mjs`, S2a and S2b-1) chooses a report's form by fixed rules over its
fields (verdict, compare, memory, brief, findings, document) and composes a validated response
(`nsf.response/1`) with a trust line and the cautions in words; no page drew it. The console (`console.js`
reportBody) and Pocket (`research-ui.mjs` show) each drew every report in one fixed order, in their own code.

## Decision

1. **One shared module draws the response**: `presence/web/answer-frame.mjs` `drawAnswer(task, source, {h, cite,
   actions, list, listCount})`, served by the console and Pocket (precached by Pocket). It reads facts with the
   source's adapter, composes, validates, and draws one block type or caution per function, as text nodes and the
   page's own components: its element builder `h`, its citation marks `cite` (links to its own `#src-n` or
   `#rsrc-n` only), the actions it already offers, and its own model-answer list (`#modelAnswer`, `#rmodelanswer`,
   as today's code draws it: the claim labels, states and self-check words stay the page's). The frame never parses
   or writes markup, sets no style, makes no link of its own, and uses only the answer model's words and five fixed
   words of its own (`WORDS`: Answer, n more, Aspect, the empty cell's dash, an item's two "not known here" sentences).
2. **Today's report whenever the frame cannot draw**: no report, a response that fails `validateResponse`, a form or
   block type it has no drawing for, a list that does not hold exactly the response's sentences, compose's own
   fallback (`invalid-response`, `invalid-facts`), or any throw return null, and the page draws today's report
   exactly. The person never sees a broken frame.
3. **Stage open** (`STAGE = 'open'`): the frame stands above today's report and replaces nothing but the model
   answer's list and its heading, which become the form's body; every section of today's report follows, visible,
   in today's order (verdict, comparison, the model label and notes, the extractive answer, contradictions, limits,
   freshness, sources, review link; Budget and usage, Evidence and Technical detail closed as today). The verdict
   sentence, the comparison and the model label therefore show twice (owner question 7.2, not built). For the
   document form the frame is the trust line and the cautions only, placed under the report's answer list so that
   nothing comes before the answer (reader fix 6).
4. **The forms**: verdict, the model's sentence with the word in `strong` and the contradictions in the same
   sentence, its citations, then the sentences (not one that only restates the checked claim) and the items;
   compare (on the console only: Pocket's comparison is the owner's open point O-S3, its compare form waiting for
   its signed shape, so the frame returns null there and Pocket shows today's report), the conclusion sentence above
   a real table (caption, column heads, one row head per aspect, citations in
   cells, an empty side said in words: "The sources read say nothing about this for <item>."); memory, the
   sentences and, on the console only, "Research this on the web now" (the ask box's research path, as the
   stored-history answer's button), its trust line only "From a saved copy last checked on <day>, not checked now."
   (the day from the cited cached sources' `retrieved_at`, left out when any is missing; no counts or checks) and
   the cache caution not repeated; brief, the sentences in reading type; findings, the sentences and the items each
   with its own cautions in words. A sentence that cites one source is marked "Cites one source." (the mark the
   model label promises), and the gaps caution says the gaps themselves ("Missing from the evidence: ...") or is
   left out (reader fixes 1-5).
5. **The cautions**: every severe one in words, always (since ADR-151 those about one conflict in one sentence);
   mild ones three at a time, the rest behind one "n more"
   button (`aria-expanded`), and only those whose facts the page's own sections below always say (`SHOWN_BELOW`:
   on the console the source flags, Limitations and Uncertainties; on Pocket "Undated" and Limitations, so Pocket
   folds too, only those two). Any other mild caution is shown on top. Severe rows come first in the table and
   validateResponse refuses any other order, so none is ever behind "n more". Pocket's citations now move the focus
   to their source, as the console's do, each leaving one history entry so that Back returns to the citation.

## Alternatives rejected

- **The frame drawing the sentences from the response** (its own list). Rejected: the response does not carry the
  claim labels or the self-check's problem word that today's list shows, so they would be lost; the page's own
  list keeps them, and the frame checks it holds the same sentences.
- **Closing the sections under the answer** (SD-3, R2, O-S2). Not built: it puts visible content behind a
  disclosure, the owner's question 7.1.
- **Moving the console's presenter registry** (`console/web/workspace.mjs`) into presence/web. Rejected: it carries
  the console's artifact viewers; it stays the one registry. No page passes it a `draw.report` today (the code, not
  the brief), so nothing there changes; a page that does would pass `renderReport`, which draws the frame.

## Consequences

A report's first screen holds the answer in its form, the trust line and the cautions before the evidence; nothing
that showed is gone or closed. The verdict, the comparison and the model label show twice until the owner answers
7.2. With no language model every report is the document form (V3-6). The frame does not draw the evidence map
(S2c), history (S3b), Pocket's compare form or a timeline (O-S3, the owner's open point: a comparison on Pocket is
today's report), charts or illustrations (O-S4).

## Rollback

Revert the package's commits: the pages call `drawAnswer` in one place each (console.js reportBody, research-ui.mjs
frameAbove) and draw today's report when it returns null.

# ADR-117 The entity's behaviour: our own small statechart on our own spring engine, no third-party library. R

Status: accepted (design), 2026-12-08, on branch `living` (package L2b); not yet approved by the owner (the gestures
are to be shown to the owner). Code: `presence/web/events.mjs`,
`director.mjs`, `behavior.mjs`; documents: `docs/presence/MOTION_ENGINE.md` §Behaviour engine and
`COGNITIVE_STATE_MAPPING.md` §Events. Library facts: `.omc/handoffs/living/LIB_FACTS.md` (pages read 2026-12-08).

## Context

The LIVING directive asks the existing entity to react to what really happens: a question accepted, a stage passed,
a run finished or failed, a question for the person, the connection lost and back. The rule above all is that every
gesture and every state shown is caused by an event that names its evidence. Nothing may come from elapsed time
alone, from randomness, or from a guess about what a model is doing. When in doubt, nothing plays.

The pages are vanilla ES modules under a strict CSP, with no build step (ADR-001). The figure is 14 SVG paths
driven by our own spring engine (`motion.mjs`: per-point springs that keep their velocity when the target changes,
a pose rig with hard limits, reduced motion drawing exact static geometry). The decision logic must be testable
under node without a DOM, and it must be deterministic.

## Decision

1. **Events** come from a pure diff of two readings (`events.mjs`). Each event has a type, a key and its evidence.
   A baseline gives no events. Each key fires once. "The reading changed" is never an event.
2. **The director** is our own statechart (`director.mjs`), pure and total. It has four parallel regions
   (connection, work, attention, vitality), one table per work state, one table of the gesture per event, a fixed
   priority (A6), and guards (connection not live, unknown, reduced motion, dim, 600 ms after a gesture). It is
   about 100 lines and has no dependency.
3. **Gestures are data** (`behavior.mjs`): three timed beats of rig targets, played through `engine.pose`. The
   existing springs carry positions and speeds through every interruption. Nothing new is drawn: the rig moves the
   figure the compositions already draw. The end of a task claims no outcome: every finish plays the same
   settle (a breath out: wider and lower, no lift; partial reports and runs that were not answered finish too), a
   failure a still beat (everything stops, the idle motion too; no droop). Each gesture's main movement is on its own
   channel or direction and is at least 3 px on a 240 px figure. Only events something sends are defined: the
   answer events and their turn come with the package that sends them.
   No eye's ink comes within 1.1 units of the outline as drawn: the eyes' travel (pointer and rig) is limited per
   direction against the outline at rest (`eyeLimiter`, smoothed to at most 0.25 units for a 1° turn of the
   pointer, without steps), the eyes ride the body's own bob, and on each frame the engine moves the eyes off the
   outline by any shortfall its flow, breath or squash makes (`motion.mjs` `_eyesOff`). Attention to the work is the drawing's own (the eyes are drawn looking at the object, ADR-114):
   no gaze is moved toward `scene.focus`, which stays as data.
5. **What the ask box says** (`nsf:ask`): transitions only, the detail exactly `{ kind }` or `{ kind, taskId }`; never
   per keystroke and never an element, so no listener can read the text, its length or the rhythm of typing.
6. **The fact layer first.** `commit()` writes the word, the accessible name and the live region before the
   behaviour step. Which fact leads is the aggregator's, unchanged by this package: a question waiting for the person
   leads over a finish notice, as before.
4. **No third-party library** for animation or state.

## What was rejected, and why

- **Rive.**
  - The runtime is MIT, but its output is a canvas or WebGL bitmap: no SVG or DOM, no `forced-colors`, no CSS
    theming. That loses the accessible, themable figure.
  - Loading it needs `wasm-unsafe-eval` in the CSP, and the wasm is fetched separately (222 KB brotli for
    canvas-lite, most of it wasm).
  - Authoring is a separate editor or an account-bound CLI, so it is not code-only.
  - By our reading it cannot drive arbitrary point sets from our own springs; it plays pre-authored state machines.
- **GSAP.**
  - The licence is a proprietary no-charge grant from Webflow, not open source. It can be terminated or changed by
    posting new terms, and it says nothing on vendoring the files into a public repository.
  - Its CSP behaviour and whether its springs keep velocity when retargeted were not verified.
  - It would duplicate what `motion.mjs` already does for our paths.
- **Motion (motion.dev).**
  - MIT and small (3.2 kB mini). Its springs carry the velocity of an interrupted animation.
  - Arbitrary `d` morphing is unverified, and the likely route would be one `animate` per coordinate. That is a
    second spring integrator beside ours, with no gain we found.
  - Its source was not audited for `eval`.
- **XState v5.**
  - MIT, 14.2 kB gzip, no dependencies. It has parallel states, guards, delayed transitions and a simulated clock.
  - What we need is four regions and two tables, which fit in a pure function of about 100 lines. The library would
    add a dependency loaded from a CDN or vendored, a version to track (6.0.0-beta is out, and the v5 to v6
    migration removes or renames core APIs), and an interpreter whose `after` timers would put the clock inside the
    state machine. Our rule keeps the clock outside: the page passes `now`, and the only clock that ends something
    (a run of typing) is the ask box's own.

## Consequences

The behaviour engine adds three modules to both apps' shared list and to Pocket's shell (on `living` with the answer
frame, 51 to 54 assets, as `tests/js/offline_check.mjs` counts them). Their
purity is checked like the interpreter's (no clock, randomness, DOM or timer in `events.mjs`, `director.mjs`,
`behavior.mjs`). Totality, the tables and the guards are tested over every combination. Sequences recorded from the
real aggregator are played through the client pipeline. Anything a later package wants (idle variation in L2c, the
answers shown, with a gesture toward them and a real sender) is a new row in a table, not a new mechanism.

## Rollback

Remove the `behave()` call in `presence.mjs`: the rig stays at rest, and every drawing and word is as before
(nothing in the fact layer depends on the behaviour engine).

# ADR-119 The Research page's four management cards move to System and Mind pages. R

Status: accepted, 2026-12-09, on branch `living` (package S3a); the owner's decision (answer 2 of 2026-12-08,
`LIVING-ANSWERS`). Detail: `docs/ui/PRESENCE_ARCHITECTURE.md` §3.2.

## Context

Under the report, the console's Research page held four cards that block no research task: Web settings, Monitors,
Provider health and Language model. The owner was asked what should happen to them and chose, verbatim: "They leave
the Research page and become destinations under the menu's System and Mind groups. Cleaner page, but a larger
change to where things live." The inventory's rows already named System > Privacy and web as the home of the web
settings and System > Overview as the home of provider health and the language model (§3.2).

## Decision

1. **Where each card goes.** Web settings: the first card of System > Privacy and web (`#privacy`). Monitors: a new
   page of Mind (`#monitors`, `order: 15`, second after Knowledge; hint "Topics {agent} re-checks on a schedule"),
   whose h1 is the card's heading promoted (same id, `h-monitors`). Provider health, then Language model: System >
   Overview, after Regulation. Two cards join pages the architecture already gave them; one page is new.
2. **Nothing is lost.** Every control, sentence, status line and live region moves whole, with its id, words and
   behaviour. The table of homes (checked by `tests/console/test_moved_cards.py` against the page and this table):

   | Card | Home | Kept whole there |
   |---|---|---|
   | Web settings | `#privacy`, first card | heading `h-websettings`; `webSummary`; `webSettings` ("Change web settings", still closed by default); `webSwitches` with `swEnabled`, `swAutonomous`, `swPocket`, `swBrowser`, `swPocketRecent`; the status `webSettingsStatus` |
   | Monitors | `#monitors` | heading `h-monitors` (the page's h1); the sentence "A monitor re-runs a topic on a schedule and records a finding only when something meaningful changed."; `monitorList` with Pause, Resume, Stop and the stop confirmation (`confirmDialog`); `monitorForm` with `monTopic`, `monHours`, `monMode` ("Kind of research"), `monitorBtn` and its why-text `monitorBtn-why`; the status `monitorStatus` |
   | Provider health | `#overview`, after Regulation | heading `h-providers`; "As recorded by the last research runs; opening this page contacts nothing."; `providerTable` |
   | Language model | `#overview`, after Provider health | heading `h-reasoning`; its sentence ("Opening this page asks the configured model endpoint for its state", true there too); `llmStatus` with `llmState` |

   The moved h2s take `tabindex="-1"`, so an old deep link focuses them. Two Refresh buttons are new
   (`refreshPrivacy`, `refreshMonitors`); Research's Refresh used to re-read these cards. The monitors' table has a
   new accessible name, read only by a screen reader: its caption was "Monitors" and is "Monitored topics". The move
   forces it: every table's wrapper is a region named by its caption, on a page of its own the section is a region
   named "Monitors" by its h1, and two regions of one name fail axe's landmark-unique rule (the owner is told).
3. **Old addresses and links.** Each old address (`#h-websettings`, `#webSummary`, `#webSettings`, `#webSwitches`,
   `#sw*`, `#h-monitors`, `#monitorList`, `#monitorForm`, `#monTopic`, `#monHours`, `#monMode`, `#h-providers`,
   `#providerTable`, `#h-reasoning`, `#llmStatus`) opens its new page at that element by the router's anchor rule
   (§3.1 rule 4), unchanged. Autonomy's "Research → Web settings" (`#research`) becomes "Privacy and web → Web
   settings" (`#h-websettings`). The notice "Web access is off", which stays on Research because web access off
   blocks research, links its existing words "Web settings" to `#h-websettings`. An old address whose element cannot
   take focus (`#webSummary`, `#webSettings`, `#webSwitches`, `#webSettingsStatus`, `#monitorList`, `#monitorForm`,
   `#monitorStatus`, `#providerTable`, `#llmStatus`, a disabled `#monitorBtn`) leaves the focus on its card's heading,
   or on Monitors' h1 (`focusCard` in `onRoute`, and on an address inside the page already open, which does not
   route; the shell is unchanged). On Monitors, while web access is off, the
   why-text's own words "Turn on web access" link to the notice's button on Research (`#webEnable`), as the ask box's
   line does; no word is added. The palette finds each card by its heading's words: Overview gains the keyword
   "provider health" ("language model", "web settings" and "monitors" already matched).
4. **"Web access is on" is still seen where the person acted.** The notice's "Turn on web access" writes its outcome
   to Research's own status line, `taskStatusMsg` (`role="status"`, in the Research history card). It stays there
   until web access goes off (the notice "Web access is off" never stands beside it), the next question is sent, or
   the person leaves Research; another message in that line is never cleared (`webOnNoLongerNews`). That line is the
   one live region that says it. The switch's line on Privacy and web, `webSettingsStatus`, is
   written too, unseen and unsaid while its page is hidden. As before the move, the floating notice (`announce`,
   6 s, `aria-live="off"`) shows it when the line is out of view: at 1440 x 900 and 1280 x 900 the line is in the
   first screen, at 390 x 844 it is below it. Focus still goes to the ask field.
5. **Loading.** Each card is read when its page opens and on its Refresh (`loadPrivacy`, `loadMonitors`,
   `loadWebHealth` from `loadOverview`), never by Research; no new timer. Research still reads the web status, for
   its notice. Opening Overview asks the configured model endpoint for its state, as opening Research did (the
   disclosure moves with it). The research poll (ADR-098) is unchanged.

## Rejected

- **Four new pages.** Privacy and web and Overview were already these cards' recorded homes; four entries would
  lengthen the menu for three read-only panels.
- **One folded row under the report** (the lead's recommendation to the owner): not chosen by the owner.
- **Announcing "Web access is on" only, or showing it in the floating notice only.** A sentence the person could see
  before must still be seen where they acted, and the notice lasts 6 s; Research's status line keeps it.

## Consequences

`destinations.mjs` (precached by Pocket) gains an entry: Pocket's shell cache name moves up by one. The inventory
records the new `current` and `target` of the moved rows; Autonomy's link and capability sentence changed under the
owner's answer 2 (`LIVING-ANSWERS`). The browser tests that used the four cards on Research open their new pages;
`tests/e2e/test_console_moved_cards.py` walks every old link.

## Rollback

Revert the S3a commits: the cards' markup moves back under Research's grid and `loadResearch` reads them again; the
ids never changed.

# ADR-120 Research history becomes a quiet list: an ordered list, every fact of the table on the item in words. R

Status: accepted, 2026-12-09, on branch `living` (package S3b); the owner's decision (answer 3 of 2026-12-08,
`LIVING-ANSWERS`), whose words end "History becomes a quiet list."; nothing else about history is decided.

## Context

Research history was a six-column table (Status, Kind of research, Objective, Created, Origin, Actions) in a focusable
scroll region, stacked into labelled rows below 640 px. Pocket's history was already a quiet list (question, a small
stage line, Open).

## Decision

1. **An ordered list.** `#taskList` holds `<ol class="history" aria-label="Research tasks, newest first">` (the old
   caption), one `<li data-task="{id}">` per task, the newest first. The same layout at every width.
2. **The item (`historyItem` in `console/web/history.mjs`, drawn by `historyRow` in console.js).** Line 1: the question.
   Line 2, quiet small text: the status word with a small mark before it (a shape, never the meaning; the warn tone
   only for Partial and Failed), "no worker yet" when it applies, the exact UTC time it was asked (`fmtTime`), where it
   came from (`originLabel`) and the kind of research (`modeLabel`), separated by commas drawn as dots (a screen reader
   reads a pause, not the dot; the mark and the dots are drawn by the stylesheet, no element of their own). Then
   the item's buttons, `taskActions` unchanged: Open/Shown, Cancel, Resume or Run again, with today's names. Every row
   has the same anatomy: the row of the task the ask box's thread speaks for keeps its status word and its Cancel (the
   lead's decision 1; dropping them as a duplicate changes when a control shows, which the answers do not cover).
3. **Table of homes** (checked by `tests/js/history_check.mjs` and `tests/e2e/test_history_list.py`):

   | Table | List |
   |---|---|
   | Status (stage or end word, Proposed, cancelling, tone) | line 2, first, with its mark |
   | "no worker yet" | line 2, after the status |
   | Objective | line 1 |
   | Created | line 2, exact UTC time |
   | Origin | line 2 |
   | Kind of research | line 2, last |
   | Actions: Open/Shown, Cancel, Resume, Run again | the item's buttons, same names and ids |
   | caption "Research tasks, newest first" | the list's accessible name |
   | `taskFilter`, `taskStatus`, `taskText`, the empty and loading sentences, `taskStatusMsg`, `researchLive` | unchanged, same places |
   | column headers, stacked labels below 640 px, the scroll region's Tab stop | gone: each fact names itself |

4. **A full list says so.** When the list shows the server's whole answer and that answer is the newest 100
   (`loadTaskList` asks for `?limit=100`), one sentence follows it: "The newest 100 are shown." (new words, true today).
5. **Screen readers.** Lost: the table's row and column count, moving by column, and the header words read before a
   value ("Created", "Origin", "Kind of research"); the values name themselves (a UTC time, "Owner console",
   "Monitor #3", "Quick lookup"). Gained: "list, N items" and each item's position; moving item by item; each item
   read once, in one order, as one sentence; no empty header cells; one Tab stop fewer.

## Rejected

- **A quietly styled table.** It keeps column navigation, but keeps the header row, the stacked labels on phones and
  the scroll region's Tab stop, which make the history loud.
- **Dropping the thread's task's status and Cancel**: offered to the owner, not built (decision 1 above).
- For the owner, not built: renaming "Research history", grouping by day or friendlier dates, hiding kind, origin or
  date, dropping a filter, paging.

## Consequences

Tests and scripts find a task by `#taskList li[data-task]`. The inventory row `console.research.history` keeps its
controls and scripted names (no approval); its note and check say the list. No precached file changed.

## Rollback

Revert the S3b commits: `renderTaskList` draws the table again; the ids and the buttons never changed.

# ADR-121 An optional adapter trained on generated practice material only; the one row of ADR-093 it supersedes. R

Status: accepted (design), 2026-12-09, on branch `recursive-learning`; not merged. The owner's directive of
2026-12-09 ("Autonomous discovery, continual learning and recursive improvement") orders it. Supersedes ADR-093's
row "Autonomous model-weight adaptation; any training on the owner's material" and ADR-112 item 7, each only as far
as stated here. Pending owner decisions: D-R2 (training on the owner's records) and D-R6 (the answer model).

## Context

ADR-093 refuses weight adaptation, ADR-112 item 7 repeats it "now or as a candidate", and
`evolution.model_adaptation_guard` refuses autonomous requests. The directive says: "Use optional PyTorch and
PEFT/LoRA or a compatible equivalent. Verify a real parameter change, checkpoint reload, inference selection and
rollback", and "Introduce explicit opt-in for any new training behavior." What this machine can do was probed
(`docs/learning/OPERATIONS.md`): the answer model as launched takes no adapter and cannot be trained here; PyTorch
exists only inside the model server's image; a 0.6B model with the same tokenizer is on disk.

## Decision

1. An adapter is an optional second form of a candidate (`learning/adapter/`, the only place PyTorch may be
   imported). It is trained on **generated practice material and harness worlds only**: never on the owner's
   evidence, questions, answers or documents, and never on the answer model.
2. In this landing it runs in the harness and in a throwaway container started from the image already on the
   machine, with no network. It is **not** a backend of the product's decision seam; its line in the closing table
   reads "active: no".
3. It has its own setting, off by default and set by no setup step. The core stays usable with no model, no GPU and
   no PyTorch: the trainable copy of the core path is the small linear policy of ADR-122.
4. Every adapter file is bound in the database by its sha256 and its base model's sha256. Reload, selection and
   rollback are exercised and recorded. An adapter derives from no owner record; invalidating its parent gap still
   invalidates it.
5. `model_adaptation_guard` is unchanged: it keeps refusing autonomous requests against the answer model.

## Alternatives rejected

- **Training on the owner's records.** Deletion would have to rebuild the adapter, and no gain has been shown that
  would justify it. It is the owner's decision (D-R2), built as "never".
- **Restarting the model server with adapters enabled, or a separate environment with PEFT.** The first touches
  the owner's running service, the second is a download of several gigabytes. Both are the owner's (D-R6).

## Consequences

"Real weights changed" is shown on a small model on generated material. Nothing is shown about the model that
answers the owner.

## Rollback

Leave the setting off; delete the adapter files. Nothing else reads them.

# ADR-122 The learning cycle: a package outside the Metaplastic Cognitive System, one seam (`learned-v1`), nothing applies itself. R (H for the schema)

Status: accepted (design), 2026-12-09, on branch `recursive-learning`; not merged. Directive of 2026-12-09. Extends
ADR-084, ADR-089, ADR-110 and ADR-112. Supersedes ADR-112 item 5 and two answers the owner had not given (D-S7 items
2 and 3), each only for an individual whose owner has turned the learning setting on.

## Context

The directive asks for one closed cycle "in the same developing individual that answers the user today", in which
"every accepted improvement must affect a real future decision". The audits found that today no settled outcome can
change any decision: MCS records predictions and nothing reads them when deciding; Sleep's phase E reads and applies
nothing. Standing rules: MCS is not an agent loop and holds no model call (ADR-084); no learner reaches its
evaluator (ADR-089); nothing imagined or replayed is evidence (ADR-049, 087, 111); nothing applies itself and a
verdict comes only from the harness (ADR-112).

## Decision

1. The cycle is a package of its own, `src/neuroscifi/learning/`, outside `mcs/` and `sleep/`. It reads MCS and is
   called by one step of Sleep's phase E. `mcs/` imports nothing of it. Its evaluator is
   `src/neuroscifi/acceptance/learning/` (measurement only); no product module imports that.
2. **One seam.** A change the cycle keeps can alter behaviour only through a third executive rule version,
   `learned-v1`, which the owner adopts as any rule version. It keeps rules 1, 2, 4 and 4b. Where rules-v1 would run
   rule 3 or rules 5 to 7 it takes the best-scoring action of the active candidate's small linear policy among the
   actions allowed in that region. It uses the existing question texts only, never puts a question to the owner
   where rules-v1 would not, and counts every reference it requests against the ask budget. With no active
   candidate, or on any failure, it decides by rules-v1 and says so.
3. **Nothing applies itself.** A candidate that passes the product's own test becomes `eligible` and waits; the
   owner adopts it or rolls it back with one command. Each adoption and rollback is a row of `improvement_ledger`.
   Every decision a candidate changed is a `learning_uses` row naming the gap that produced it.
4. **No verdict in the product** (ADR-112 item 3 stands). The product says "passed its own practice test" and
   gives the figures. The six verdict words belong to the harness.
5. **What is recorded** (supersedes ADR-112 item 5, by the directive's "Capture what Neuro knew at the decision,
   its prediction and confidence, available alternatives, selected action"): with the setting at `observe` or
   `propose`, one trace per decision about a possible change, holding numbers, fixed words and ids only, bounded in
   age and count. With the setting off nothing is recorded and the file is identical to one that never had it.
6. **Outcomes come from records the product already has**: the owner's confirmation or rejection, a change point
   the owner later confirmed, a reference reading. The system's own hindsight settles nothing. An act is never
   "right", only `wrong` or `unrefuted`; the error share from traces is a lower bound and is shown as one.
7. **Practice is not evidence.** Practice runs happen in in-memory individuals filled with generated streams and
   leave no row in `evidence`, `web_knowledge` or any support count. The owner's evidence is never copied.
8. **The regulator** (supersedes the unanswered D-S7 item 3, by the directive's "Make metaplasticity operational"):
   settled outcomes set the practice mix, step size, bound and whether to train at all, inside the opt-in cycle
   only. It changes no belief, threshold or decision rule directly.
9. **Outside the learner's reach, by construction**: the feature list, the action set, rules 1, 2 and 4, the ask
   budget, every threshold of `beliefs`, the evaluator, the registered rule, the budgets, adoption and rollback.
10. **Forgetting.** Every new table has a forget rule. A forget that reaches a trace, a gap's references or a
    candidate's lineage invalidates the candidate and returns to the last clean version; a restore replays forgets.
11. Everything ships off: `learning` = `off` | `observe` | `propose`, set by no setup step.

## Alternatives rejected

- **Extending MCS's tables and contracts.** They are pinned by a frozen registration; MCS may hold no agent loop.
  MCS's own arithmetic is imported for the estimates, and its status shows them beside its figures.
- **Completing M1's look first.** A backlog of weeks, and M1 could still change no decision afterwards.
- **Acting on the ask-box path.** The executive is not on it. It is named as the next seam (D-R7), not built.

## Consequences

The decision that can be learned is narrow: what to do about a suspected or possible change of a reading. Far
transfer to the ask box is neither built nor tested.

## Rollback

Set `learning` off and `executive_rule` back to `rules-v1`: no trace is written, no candidate is read. The tables
stay, empty of effect.

# ADR-123 Search and bandits exist as controls and as proposers of the learning policy, on copies only. R

Status: accepted (design), 2026-12-09, on branch `recursive-learning`; not merged. Directive of 2026-12-09.
Supersedes ADR-093's row "Contextual and strategy bandits" only as stated here.

## Context

ADR-093 refused bandits because about 1,500 rewarded decisions per arm would be needed on a live individual. The
directive says of the policy that improves how Neuro learns: "Use a fixed heuristic and a simple search or bandit as
strong controls", and "The accepted learning policy must actually select or alter the next intervention." Practice
runs on generated individuals supply thousands of decisions a night, which removes ADR-093's arithmetic for choices
made inside practice, and leaves it standing for choices made on the owner's decisions.

## Decision

1. A fixed heuristic, a plain search and a bandit are **comparators** in the harness and **proposers** of the
   learning policy (which practice to run, where teaching starts, how large a step). They act on generated practice
   individuals and on copies of learning rows only.
2. No bandit, search or learned chooser acts on the ask-box path or on any decision the owner sees. Those decisions
   change only through ADR-122's seam after adoption.
3. A proposed learning policy records its prediction and its rejection condition before its trial, is tried from
   identical starting rows, and is kept or not by a registered rule. Its versions are stored and revertible.
4. Whether a kept learning policy takes effect without the owner was put to the owner as D-R1 with option (a)
   recommended (it advances inside the opt-in cycle, logged and revertible). The owner's instruction of 2026-12-09
   was to decide by the recommendations, so (a) is built: with `learning` at `propose`, a learning policy that
   passed its trial takes effect for the following nights. `nsf learning policy hold` keeps the current one,
   `revert` returns to the one before, and the status line always names the one in force. It still changes no
   decision the owner sees.

## Alternatives rejected

- **A bandit over the executive's own actions on the live individual.** ADR-093's arithmetic still holds there.
- **No learned chooser at all.** The directive's second question could then not be tested.

## Consequences

The search cost of proposing learning policies is real and is counted in every comparison that claims a gain.

## Rollback

`nsf learning policy revert` to the first policy (fixed settings), or `learning` off.

# ADR-124 How the learning cycle is judged: RECURSIVE-1, a registration of its own, with a local seal. R

Status: accepted (design), 2026-12-09, on branch `recursive-learning`; not merged. Directive of 2026-12-09. Applies
ADR-089, ADR-090, ADR-092 and ADR-113. Pending owner decisions: D-R3 (Sleep's held-out sets) and D-R4 (the sealed
look).

## Context

The directive says: "Honor frozen registrations. Version new experiments separately", and asks for evidence able to
disprove the result. The Sleep and MCS registrations are frozen, their held-out sets unspent, and their questions
are other questions. A first design of this measurement was rejected in review because it could have been won
without learning; the points below are what the review required.

## Decision

1. A new registration, `docs/learning/PREREGISTRATION.md`, with thresholds in
   `docs/quality/evidence/learning_thresholds.json`. Part 0: the allowance reserve for the sleep window, on
   development seeds. Part 1: the capability, persistence and sleep comparisons. Part 2: the learning policy,
   written after Part 1's development records and before any run it governs. The Sleep and MCS registrations and
   sets are not edited, opened or cited as support.
2. **No truth reaches the learner.** A harness child receives what the product receives: readings, the simulated
   owner's answers and the references it asked for. The parent scores with the truth; a test fails if a truth
   field crosses.
3. **A utility that does not hide the failure.** An act scores +1 only when every scored scope is right, otherwise
   the penalty of its most confident wrong scope. A reference and a question each cost the owner an interruption.
   Three cost vectors are registered and every individual is run under each; a claim needs the first and must not
   reverse under the others.
4. **Simple comparators must be beaten**: the unchanged rule, the information rule, a threshold grid, "defer below
   a confidence" and "reference at a share of the threshold", each tuned on development with the same information.
5. **Its own experience must matter.** Individuals differ in drawn life parameters. The arm `generic_practice`
   runs the same cycle with no gap signature and no recorded states; if the learned arm does not beat it, the
   result reads "practice helps; this individual's experience was not shown to matter".
6. **Transfer is held out by construction** and called near transfer: the product's practice generator emits
   camera and mechanism structures only (a pinned capability set); the transfer family uses the word channel.
7. **The keep rule's errors are measured** on planted candidates (null, good, harmful, overfit to practice); a
   false acceptance above 0.10 voids every "eligible" of the run.
8. Verdict words and statistics are the existing ones (`acceptance/mcs/rule.decide`, `acceptance/mcs/stats`).
   Sizes come from development spreads; a comparison estimated above 24 CPU-hours is reduced in the registration.
   An arm that never had the opportunity reads `not_exercised`.
9. **Seal.** Confirmation and replication sets are drawn at look time from a public randomness round named in the
   ledger before the round exists, bound to the freeze commit; one look per set. Without a pushed freeze commit
   nobody outside this machine can check the order of events, so such a look is labelled "locally sealed".
   "Replication" here means a second sealed draw by the same code, run by a second operator.
10. Isolation of the evaluator's authors from the mechanism's authors is by brief and by digest checks; every
    author could read the repository, and each result says so.

## Alternatives rejected

- **Using Sleep's held-out sets or MCS's sealed sets.** Different questions, and spending is not reversible.
- **Scoring from the individual's own traces.** A policy that never asks is never refuted.

## Consequences

A null result is a normal outcome and is kept. Far transfer and the answer model are outside what any of these
comparisons can show.

## Rollback

Not applicable: measurement only. A changed design is a new version of the registration, not an edit.

# ADR-125 The nervous system acts only through one authority function, and is inert without an owner's grant. H (the authority's contract)

Status: accepted, 2026-12-10, on branch `nervous-system` (159288ae); not merged. NERVOUS directive of 2026-12-10,
SPEC sections 5 and 6, AMENDMENTS A6. Recorded by lane N16 from the code.

## Context

The directive asks for a Neuro agent that acts on web pages, files, terminals, services, desktops and phones. Every
one of those can change or send things the owner cares about. A model's proposal, a page's text or a file's content
must never be able to widen what is allowed, and an owner who never asks for actions must see no change at all.

## Decision

1. Every operation, the first look of a task included, is decided by `nervous.authority.decide(db, ctx, op, env,
   now)`, and by nothing else. It returns the first refusal of `vocab.REFUSALS` (22, fixed order, from `halted` to
   `secret_not_granted`) or allows the operation under ONE grant: the least privileged that survives every check
   (lowest risk, then no network, then no live session, then the lowest id). That grant alone is charged and used;
   two grants never combine. `Loop.recheck` decides again on the current grants immediately before `perform`.
2. Grants are written only by `nervous.grants.grant`, whose callers are the owner's `nsf nervous grant` and `nsf
   setup` (`vocab.GRANT_WRITERS`); never by the model, the console, Pocket, voice or MCP. A source scan pins it
   (`tests/nervous/test_nervous_boundaries.py`).
3. Without a grant in force nothing of the package runs or shows: kind choice offers no action
   (`intake.offer`), the background pass does nothing (`consolidate.present`), the self-description and internal
   state are byte-identical to before.
4. `nsf nervous stop` halts every action at once; while `halted` is set or the settings row cannot be read, every
   decision is a refusal.

## Alternatives rejected

- **Checks spread over the levels.** Each provider would carry its own rules and one would drift.
- **Combining grants** (a folder from one, network from another). Two half-permissions would add up to a permission
  the owner never gave.
- **Asking the owner before each action.** A question per step is not a control the owner can keep up with; the
  grant's scope, risk ceiling and budgets are.

## Consequences

Within a grant the model still chooses which allowed operation to perform; a wrong but allowed operation is bounded,
not prevented (docs/nervous/LIMITATIONS.md §4). A refusal for a missing permission opens one question with the
command that would allow it.

## Rollback

Revoke every grant (`nsf nervous stop --revoke`); the package is then inert. Removing the package needs a schema
step (schemas 29 to 32).

# ADR-126 Values are references: what the model types comes from the owner's words, a page's entity, a key or a secret's name. R

Status: accepted, 2026-12-10, on branch `nervous-system` (159288ae); not merged. SPEC 5.3 and 6, AMENDMENTS A4.

## Context

A model that may type free text can be steered by what it read: a page can ask it to type a URL, a command or a
message. The objective's words are the only text the owner wrote.

## Decision

1. Each operation states where its value comes from (`vocab.VALUE_SOURCES`: none, param, secret, entity, key,
   text). `authority._value_fits` refuses with `value_not_in_plan` a value whose source is not allowed for the
   operation and place.
2. A plan's parameters are accepted only when each occurs in the objective (`intent.check_plan`); a secret is named
   as `secret:NAME`, only when the objective names it, and is resolved by the level, never shown to the model.
3. A target to go to comes from a parameter, an entity of the current percept that is not flagged, or a granted
   host's root; never from composed text. A key is one of `vocab.KEYS`.
4. Free text (`text`) is allowed only where something else bounds it: files and terminal places (the sandbox), a
   `communicate` verb under an objective that allows sending out, an MCP call (the tool's risk on the grant), a
   closed phone command, or a loopback web or service place.

## Alternatives rejected

- **Filtering the model's text for bad content.** A filter can only label or reduce; it is not a control.

## Consequences

A destination the owner did not spell out (an extension swap, a month folder derived from a file's date) could not be
expressed at 159288ae. Lane N18 added the value source `derived` (closed transforms computed by code from the
target's own name), and lane N22 extended it to the content of one file write (ADR-141).

## Rollback

Not applicable: loosening it would be a new decision.

# ADR-127 The interaction hierarchy is a prior for routing, not a fixed order. R

Status: accepted, 2026-12-10, on branch `nervous-system` (159288ae); not merged. SPEC 7 and 10.

## Context

The directive names an order of preference: a service's own interface, then commands, then structure (DOM,
accessibility trees), then vision, then raw input. Structured levels are cheaper to check and less fragile; but a
place may offer only some levels, and a level may fail on one kind of place while another works.

## Decision

1. `vocab.LEVELS` is the order: `api`, `cli`, `structure`, `vision`, `input`.
2. `routing.choose` considers the (level, device) pairs that are granted and available, scores each with a Beta
   posterior over `nervous_routes` (the class's own counts, the environment kind's aggregate, similar classes),
   whose prior follows the hierarchy, explores with probability `exploration_share` (0.10) and otherwise samples with
   a seed derived from the task and the step, so the same record gives the same choice.
3. The fixed policy (learning off) is the first available level in `vocab.LEVELS` order. A failure moves to the next
   arm through the recovery rung `switch_level`.

## Alternatives rejected

- **Always the highest level.** It never learns that a level fails on one kind of place.
- **Letting the model choose the level.** The choice would follow the text the model read.

## Consequences

In every development run each place had one level, so routing was never exercised by a choice (routing regret 0.0
shows nothing).

## Rollback

Set `exploration_share` to 0 and learning off (`policy.Policy`); routing is then the fixed order.

# ADR-128 Verification honesty: "verified" needs a read-back by another operation (ruling R-12). R

Status: accepted, 2026-12-10, on branch `nervous-system` (commit a1de6f8f); not merged. The lead's ruling R-12,
from lane N12's development record.

## Context

In the development runs with the stand-in model, 16 of 45 tasks that asked for a change were called verified by the
runner while the evaluator's independent checker failed them: the goal predicates had passed on the acting
channel's own answer, on the text that was written, or on what was already so.

## Decision

1. `verify.evidence` gives every passed goal predicate an evidence word (`vocab.EVIDENCE`): `read_back`,
   `composed`, `acknowledged`, `unchanged`.
2. An episode is `verified` only when at least one goal predicate is `read_back` (read by an operation other than
   the one that acted). Otherwise it ends `unverified`, the task `partial`, and the report's first sentence says
   "done, not independently checked", with what the check read.

## Alternatives rejected

- **Trusting the acting channel.** That is what produced the 16 false verifications.

## Consequences

More tasks end `partial`. Service tasks whose only reading is the tool's own answer always do
(docs/nervous/TRACES.md, trace 2). A goal that was already true before the action was still counted in some cases at
159288ae; since ADR-140 the loop reads back itself, and such a claim is `unchanged`, which never makes a task
verified.

## Rollback

Revert a1de6f8f; the false verifications come back.

# ADR-129 A proposed skill is retired at its second failed trial (ruling R-13). R

Status: accepted, 2026-12-10, on branch `nervous-system` (commit 0510981c); not merged. Supersedes the lead's ruling
for lane N10 (commit de4da2de).

## Context

A skill is tried before it can be used: replays of held-back episodes, sandbox variants for files skills, and
regressions. The rule decides when it is `eligible` (the Wilson lower bound of passes, z = 1.96, at least the
promotion floor 0.80) and when it is retired.

The lead's first ruling (lane N10) retired a skill only once the floor was out of reach within `MAX_TRIALS` (80):
after a failure, the trials went on. Measurement showed it was wrong: repeated testing inflated false acceptance. The
planted over-general skill became eligible at 37 of 40 (lower bound 0.8014), 1 of 4 planted bad skills, where the
rule before it accepted none.

## Decision

1. The second failed trial retires a proposed skill whatever the counts (`trials.MAX_FAILURES = 1`). With no
   failure a skill is eligible at 16 of 16 (lower 0.8064); with one, the trials go on until the lower bound reaches
   the floor (24 of 25, lower 0.8046) or `MAX_TRIALS` are given, after which it stays proposed.
2. A skill whose checks already hold before it runs is retired as trivial (`trials.trivial`).

## Alternatives rejected

- **The first ruling** (above), for the reason measured.
- **Retiring at the first failure.** A single flaky trial would retire good skills; under R-13, 0 of 6 good skills
  were rejected in the development record.

## Consequences

In the development record under R-13, 1 of 64 planted bad skills still reached `eligible` (0.016, interval 0.003 to
0.083): an over-general skill, because the trial variants never moved the other files of the place. Lane N18 made the
variants move them (`trials.distract`); 0 of 64 then, and 0 of 95 with lane N22's content plants (interval to
0.039). These are stand-in, development figures.

## Rollback

Set `MAX_FAILURES` back; the inflated false acceptance returns.

# ADR-130 A skill becomes active only by the owner's word by default (promotion policy `owner`). R

Status: accepted, 2026-12-10, on branch `nervous-system` (159288ae); not merged. SPEC 11.5; decision D-N2 is open.

## Context

An active skill runs as a reflex, its steps without a model call. Nothing yet shows that the trials catch bad
skills well enough to let them promote themselves (ADR-129's planted figures).

## Decision

1. The shipped policy is `owner` (`config.NervousConfig.promotion`): an eligible skill is put to the owner once as a
   question and becomes active only by `nsf nervous promote`.
2. Under `validated`, set by the owner, the night's `skills.promote_validated` promotes eligible skills drawn wholly
   from episodes made on this machine.
3. Regulation never changes the policy, and may only raise the promotion floor above the owner's.
4. Every reflex step is still decided by `authority.decide`; two live failures in a row demote the skill and
   restore the previous version.

## Alternatives rejected

- **`validated` by default.** No registered verdict shows how often a promoted skill fails live.

## Consequences

No skill was ever active in a development run, so reflexes have been exercised only by tests.

## Rollback

`nsf nervous config set promotion owner`; `nsf nervous demote` or `rollback` for any active skill.

# ADR-131 The vision level uses Holo-3.1-9B, served on demand on loopback. R

Status: accepted, 2026-12-10, on branch `nervous-system` (159288ae); not merged. The owner approved installing a
vision model (D-N3). Lane N4v.

## Context

A screen with nothing to read but its picture needs a model that finds a control by its look. It must run on the
owner's machine, beside the answer model, without holding memory while unused.

## Decision

1. Holo-3.1-9B at revision bcd6a36a (deploy/vision/vision.env), on vLLM, chosen by the vision lane's measurements
   (its card says Apache-2.0; the model's repository holds no LICENSE file). The lane's report names
   UI-Venus-1.5-8B as the fallback; nothing in the code uses it.
2. It is an on-demand service (`stack.services.ON_DEMAND`): never fetched by setup, never started by `nsf setup` or
   `nsf start`. The first call that needs it (`Gateway.look`, through `resources.idle`'s `using()`) starts it when
   the memory headroom check allows; the idle pass stops it after 10 minutes unused.
3. Images go only to a loopback endpoint; `Gateway.look` refuses any other whatever `remote_allowed` says.
4. The level only locates and describes; it never acts. An input at a located point must agree with the structure
   percept where one exists (`grounding.confirm`).

## Alternatives rejected

- **A remote vision service.** Screenshots would leave the owner's machine.
- **Always loaded.** About 22.5 GiB under load, held for an occasional use.

## Consequences

Measured live through the level's own code: 60 targets, 98.3 % found. Not measured inside a live task; the
automatic start through `Gateway.look` on the real container never ran.

## Rollback

`nsf resources unload vision`; without the service the vision level reports itself unavailable and routing skips it.

# ADR-132 Phone tooling: a practice phone on loopback, and only loopback serials. R

Status: accepted, 2026-12-10, on branch `nervous-system` (159288ae); not merged. The owner approved phone tooling
(D-N4). Lanes N4m and N17.

## Context

Acting on a phone needs `adb`, a view-tree source and a phone to practise on. A real phone is someone's personal
device on a network.

## Decision

1. The practice phone is a virtual Android 17 phone in a container on this machine, reached at
   `127.0.0.1:6520` (`levels.mobile.PRACTICE_SERIAL`), with no route out confirmed before anything else in its live
   test. Appium (UiAutomator2) and Mobilerun's local core and Portal are optional organs (extra `nervous-mobile`),
   installed outside the product's tree.
2. The phone level points `adb` only at a loopback serial (`LOOPBACK_SERIAL`) unless the place carries the
   enrolled-device marker, which nothing writes yet; phone commands are a closed list (`vocab.PHONE_COMMANDS`,
   ruling X3), bound to the grant's package.
3. An activation on a phone is `outward` unless the app grant is `local_only` (ruling R-11).

## Alternatives rejected

- **A real phone first.** Pairing a real phone is the owner's call (the QR method needs mDNS; the code method does
  not), and no test may contact a device other than loopback.

## Consequences

The practice phone passed 5 of 5 in lane N4m's live run. No real phone and no iOS. Two privacy events during
installation were told to the owner (docs/nervous/LIMITATIONS.md §4).

## Rollback

Remove the extra and stop the practice phone (`nsf services stop phone`); the phone levels report themselves
unavailable.

# ADR-133 The device mesh: one home decides; the owner approves a device by its fingerprint; the device keeps its own allow-list. H (the protocol)

Status: accepted, 2026-12-10, on branch `nervous-system` (159288ae); not merged. SPEC 15; decision D-N9 is open.

## Context

The directive asks that your Neuro agent can act through other devices of the owner. A second decider would be a second
agent; an unchecked device would be an open door in both directions.

## Decision

1. The home (the individual's machine) decides every operation with `authority.decide`; a device embodies your Neuro
   agent only for requests the home sent, with a home-signed copy of the grant.
2. A device enrols with an invite line and shows its key's fingerprint; the owner approves it at home by typing
   that fingerprint (`nsf nervous approve FINGERPRINT`). Only the owner's commands at home approve or revoke.
3. The device keeps its own owner's allow-list (`nsf nervous mesh allow`), empty by default, and checks every
   request against it, the grant copy, the home's signature, the halt and at-most-once before performing.
4. Every message both ways is canonical JSON signed with Ed25519, fresh within 120 s, with a nonce and a counter.
   Secrets, text blocks and episodes never cross (`protocol.screen`).
5. The listener starts only by the owner's command and binds loopback unless the owner wrote an address.

## Alternatives rejected

- **Devices that decide.** Two deciders could disagree about a grant.
- **Trust on first use.** A device would be trusted before the owner looked at it.

## Consequences

Verified with two instances on loopback only: no TLS, no second machine, no push (a device learns of a stop at its
next call), and a skill copy on an offline device outlives a forget until it reconnects (D-N8).

## Rollback

`nsf nervous revoke-device`; its grants and requests are revoked by trigger.

# ADR-134 Learning from actions runs in the background pass or as Sleep steps, and replays only by default. R

Status: accepted, 2026-12-10, on branch `nervous-system` (159288ae); not merged. SPEC 14, AMENDMENTS F1. Lane N11.

## Context

Inducing skills, trying them, retiring them and regulating settings cannot happen inside a task: a task must stay
short, and learning must never act in a place on its own.

## Decision

1. `nervous.consolidate` runs the parts of `vocab.CONSOLIDATE_PARTS` in order (sweep, induce, trials, promote,
   retire, regress, routes, regulate): as the Sleep sub-steps `nervous.review`, `nervous.induce`,
   `nervous.trial.1-3`, `nervous.promote`, `nervous.regress`, `nervous.regulate` when Sleep is on, and otherwise as
   the research worker's background pass (`consolidate.background_pass`, at most hourly, 30 s).
2. Nothing runs and nothing is written without a grant in force (`consolidate.present`).
3. No part calls a model, the vision level, a phone, a browser or the network. Sandbox trials run only within
   `night_operations`, 0 by default: by default the pass replays and nothing more.
4. A failure of the background pass is one event; the research worker goes on.

## Alternatives rejected

- **Learning inside the task.** It would lengthen the owner's tasks and mix trying with doing.
- **Practising on the owner's real places.** A trial would be an action nobody asked for.

## Consequences

With the defaults, web, service, desktop and phone skills can never become eligible (replay only), and files skills
need the owner to allow night operations. Lane N19 added a discover-and-practise part (`nervous.explore`), which runs
only as a Sleep sub-step, practises only by looking in a copy of a files place, and practises nothing while
`night_operations` is 0.

## Rollback

Revoke the grants, or leave `night_operations` at 0 and the promotion policy at `owner`.

# ADR-135 Outside projects are assimilated by native mechanism or as optional organs, not vendored. R

Status: accepted, 2026-12-10, on branch `nervous-system` (159288ae); not merged. SPEC 1 and 19; lane N14. Details in
docs/nervous/ASSIMILATION.md.

## Context

The directive names Agent-S, Cua, OpenAdapt, Stagehand, Mobilerun, Appium, OpenCUA, UFO³, UI-TARS, OmniParser,
Playwright and native accessibility. Copying their code would bring their licences (one is AGPL), their dependencies
and a second authority into the product.

## Decision

1. Where a project contributes an idea, it is written natively inside the nervous package, under its authority:
   reflection and grounding agreement (Agent-S), the action cache (Stagehand), demonstrations (OpenAdapt), AT-SPI
   (native accessibility).
2. Where it contributes a driver, it is an optional organ behind an extra (`nervous-cua`, `nervous-mobile`), its
   package installed outside the tree, every operation still decided by `authority.decide`.
3. Playwright stays the product's own browser pathway (extra `web-render`). OpenCUA, UFO³, UI-TARS and OmniParser
   are not present.

## Alternatives rejected

- **Vendoring.** Licences, size, and a second decision path.

## Consequences

The organs are tested against recordings and the practice phone; a Cua computer and its HTTP bridge are not
verified.

## Rollback

Remove an extra; its organ reports itself unavailable.

# ADR-136 A task acts where the owner's words name: a device only when its name and a place of its grant are both named (ruling R-14). R

Status: accepted, 2026-12-10, on branch `nervous-system` (184632c5); not merged. Ruling R-14 (state log); lanes S2a
and S2b, from the second security review's finding 2. Details in docs/nervous/ARCHITECTURE.md section 6.

## Context

At 159288ae a device's own label anywhere in an objective sent the task to that device, the device chose its label,
quoted or pasted text counted, and a device's only grant was used even when the objective named a home place. The
review proved it: "Tidy my notes folder and write a report" went to a device labelled `report`; a pending device
labelled `my` made every objective containing "my" end `device_not_granted`.

## Decision

1. `loop.route(db, task, now)` decides which grant a task acts under. The objective is read without its quoted parts
   (`intent.unquoted`; `vocab` names the words after which a sentence is data). A grant intake named wins.
2. Otherwise the grants meant are each live home grant whose place the objective names, and each live grant of an
   enrolled device whose name AND place it both names as whole words. Exactly one: that grant. More than one: one
   question (`place_unclear`), never a guess. None: `device_not_granted` when an enrolled device is named, else the
   only live home grant, else `no_grant`. A device is never chosen by its only grant.
3. Only an enrolled device's name routes, and that name is the owner's (ADR-143): 3 to 40 letters, digits or hyphens,
   never a word of `vocab.LABEL_STOP_WORDS` (`mesh/labels.py`).

## Alternatives rejected

- **Routing by the device's own label.** The device is not the owner.
- **Choosing a device by its only grant.** The objective did not ask for it.
- **Guessing among several places.** A question costs one turn; a wrong place can cost a lasting change.

## Consequences

An objective must name the device and the place to act on a device ("in the work folder on the laptop",
docs/nervous/TRACES.md trace 5). A device still shows the label it asked with; only the home knows the owner's name.

## Rollback

Code only (`loop.route`, `mesh/labels.py`); the names table stays (ADR-143).

# ADR-137 Learning is stricter than the outcome: a source of skills and worked examples is fully read back (ruling R-15). R

Status: accepted, 2026-12-10, on branch `nervous-system` (184632c5); not merged. Ruling R-15 (state log); lane N20,
from the second security review's finding 8.

## Context

Ruling R-12 (ADR-128) makes a task `verified` when at least one passed goal claim was read back. An episode whose
other claims rest on the act's own answer or on text the model composed was then also a source of skills and worked
examples, so a skill could be induced from a claim nobody checked.

## Decision

`Loop.learnable()`: an episode is a learning source only when every passed goal claim is `read_back` or `unchanged`
and at least one is `read_back`. The outcome keeps R-12's rule (`independent()`: at least one `read_back`).
Induction (`skills.induce`) and worked examples (`experience.examples`) read only such episodes.

## Alternatives rejected

- **The outcome's rule for learning too.** One read-back would launder the rest into a skill.
- **Making the outcome as strict.** It would call work done and partly checked "not checked" and hide what was.

## Consequences

Fewer episodes are learning sources. In lane N20's development runs all 75 verified episodes per arm were also
learnable (stand-in).

## Rollback

Code only (`Loop.learnable`).

# ADR-138 Narratives of earlier tasks carry no values, and only the same grant's episodes (ruling R-16). R

Status: accepted, 2026-12-10, on branch `nervous-system` (184632c5); not merged. Ruling R-16 (state log); lanes S2a
and S2b, from the second security review's finding 3.

## Context

The step prompt holds narratives of earlier tasks (`reflection.narratives`, after Agent-S's narrative memory). At
159288ae they quoted salient values up to 60 characters and were chosen by environment kind and verbs only. The review
proved that an earlier command's output ("DATABASE_URL=postgres://...") reached a later task's prompt, in another
place.

## Decision

1. `reflection.narrate(..., values=False)` for narratives: what changed is named by role and name, never what a value
   or a fact now reads.
2. `reflection.narratives(db, kind, verbs, k=2, grant_id=...)` keeps only episodes that acted under that grant alone,
   and returns nothing without a grant id. The loop passes `grant_id=self.env.grant_id`.

## Alternatives rejected

- **Filtering values by a secret pattern.** A filter labels or reduces; it is not a control.
- **No narratives.** They carry what worked and what failed in the same place, without the values.

## Consequences

A narrative says less (no values); a task under a new grant sees none.

## Rollback

Code only (`organs/reflection.py`, `loop.py`).

# ADR-139 No grant and no device allow-list reaches NeuroSciFi's own folders, the session's start-up settings or the user's keys (ruling R-17). R

Status: accepted, 2026-12-10, on branch `nervous-system` (184632c5); not merged. Ruling R-17 (state log); lanes S2a
and S2b, from the second security review's finding 5 and note N4.

## Context

At 159288ae `grants.protected()` held only the individual's database and its checkpoint and `.nervous` folders. A
folder grant could cover `~/.config/neuroscifi`, `~/.local/share/neuroscifi`, `~/.config/systemd` or
`~/.config/autostart` (start-up settings run with the user's rights), and a device's allow-list could cover the
device's own key and files.

## Decision

1. `vocab.PROTECTED_HOME_DIRS`: `.config/neuroscifi`, `.local/share/neuroscifi`, `.cache/neuroscifi`,
   `.config/systemd`, `.config/autostart`, `.ssh`, `.gnupg`, resolved under `$HOME` and the account's own home,
   symlinks followed.
2. A folder grant or a terminal grant's folder that holds one of them or lies inside one is refused when written;
   a device's `store.allow` refuses the same and its own files (individual, embodiment file, device key, checkpoints,
   `.nervous` folder).
3. Defence in depth: `authority.touches_protected` refuses, per target, an operation whose path is such a folder, lies
   inside one or holds one, at the scope check (`out_of_scope`), whatever a grant row says; a device checks the same.

## Alternatives rejected

- **Only refusing at grant time.** A stale or hand-edited row would still reach them.

## Consequences

A grant of the whole home folder is refused. The list is closed; another folder needs a change of `vocab`.

## Rollback

Code only (`vocab.py`, `grants.py`, `authority.py`, `mesh/store.py`).

# ADR-140 The loop verifies by reading back itself, decided and charged; a goal may state closed relations (ruling R-18). H (the relations' vocabulary)

Status: accepted, 2026-12-10, on branch `nervous-system` (184632c5); not merged. Ruling R-18 (state log); lane N20.
Details in docs/nervous/ARCHITECTURE.md section 5.

## Context

Under R-12 (ADR-128) a task is verified only on a read-back by another operation, but before lane N20 the loop made
no such read itself: the final check rested on whatever the model had read, so 0 of 172 development tasks per arm
were verified in lane N18's runs. And a goal could not say that composed text matches what it was made from.

## Decision

1. `Loop.check_goal` makes the final check itself: a fresh look; for files a `read_file` of the goal's paths
   (`Loop.read_paths`); for a service one reading call through a tool the owner's grant declares at `observe`,
   chosen by code from its input schema's shape, never by its name (`Loop.read_records`). Each is an operation
   `authority.decide` decides under the verb `verify` (`VERB_HOWS["verify"]` gains `call`) and charges, inside the
   task's budgets. A refused read leaves the goal not checked.
2. A goal may state a relation of the closed set `vocab.RELATIONS`: `moved`, `moved_each`, `same_text`, `counted`,
   `sorted_unique`, `rows_as_json`, `column_of`, `ini_value`, `record_holds`, `record_appended`, `record_absent`.
   `verify.relate` evaluates it by code on what the loop read; one it cannot evaluate is `unknown` with a
   `vocab.NOT_CHECKED` word, never `pass`; a claim on what had not changed since before the acts is `unchanged`.
3. The goal is checked once per state: one `verify` decision event.

## Alternatives rejected

- **The model's own reading.** It is what the model chose to read.
- **Reading outside authority.** Every read is an operation in a granted place.
- **Free-form checks written by the model.** A closed set can be evaluated by code.

## Consequences

About 1.7 more operations a task (N20). In N20's development runs 75 of 172 tasks per arm were verified, false
verification 0 of 75 and missed verification 3 of 78 (stand-in). A service without an `observe` tool on its grant
still ends "done, not independently checked". Adding a relation is a vocabulary change, hard to remove once goals
and skills hold it.

## Rollback

Code (`loop.py`, `verify.py`); the relation words stay in `vocab` while any stored skill names one.

# ADR-141 Derived content: what code can check, code can produce (ruling R-19). R

Status: accepted, 2026-12-10, on branch `nervous-system` (184632c5); not merged. Ruling R-19 (state log); lane N22.
Details in docs/nervous/ARCHITECTURE.md section 4.

## Context

After ADR-140, verified writes whose content the model composed (a count, a column, sorted lines) could not be
induced into skills (`value_not_recorded`): a composed text is not a procedure. The same relations that check such a
result could compute it.

## Decision

1. The content of ONE file write in a files place may be `{"derived": "<transform>[:<word>...]"}`, a transform of
   `vocab.DERIVED_CONTENT` (`sorted_unique`, `column_of`, `rows_as_json`, `counted`, `ini_value`), each the mirror of
   the relation of the same name, its words copied from the objective (`vocab.DERIVED_CONTENT_ARGS`).
2. `derived.produce` computes it from the text of one source file of the same place, which the loop reads through an
   authority-decided read (`Loop.derive_content`); a source too large, not UTF-8, or flagged by the injection scan is
   refused, and so is a result the mirrored relation could not confirm. The model's own text cannot reach the result.
3. `authority` admits the source `derived` for a cli `write_file` in a files place under a verb that allows a write,
   its content within `derived.MAX_OUTPUT`, besides ADR-126's move destinations (lane N18).
4. Skills may hold a derived step with slots for its words and a relation `post`; trials run it on generated source
   content and evaluate relations; a reflex checks its `post` on the loop's final check. A skill applies only when its
   `post` states each relation of the plan's goal, bound alike.

## Alternatives rejected

- **Inducing composed text.** It would replay a memorised output.
- **Letting the model name any function.** The set is closed so that authority and the checks know it.

## Consequences

In lane N22's development runs (stand-in) induction made skills for the first time, 7 of 172 tasks ran by reflex in
the arms where skills became active, all 7 passed by the checker, and checker success did not change. Induction cannot
separate two transforms that share one class of verbs and roles. Nothing shows that your Neuro agent learns.

## Rollback

Code only; a stored skill holding a derived step stops applying if the transform is removed.

# ADR-142 Actions do not need the web switch (owner decision D-N7). R

Status: accepted, 2026-12-10, on branch `nervous-system` (184632c5); not merged. Owner decision D-N7 (the owner's
answer of 2026-12-10: "answer standing questions with the ai recommended answers"); lane N21; the console sentence by
lane N23.

## Context

At 159288ae an action task ran only with web access on (SPEC 21.12), because action tasks travel in the web task
table and the worker claimed nothing with web access off. An owner who allows a folder but no web research could
not act at all.

## Decision

1. `nervous.intake.actions_open(db, now)`: an action may run when a grant is in force and the settings are readable
   and not halted. Web access is not read. `webcortex.orchestrator.actions_open(db, now, *, origin=None)` is the one
   seam the worker, `nsf web work` and the console's status use.
2. With web access off the worker claims only action tasks (`mode = 'act'`); research, and web research inside an
   action, stay off.
3. `nsf nervous status` says so ("Web research is off. Actions do not need it: ..."), and the console's sentence
   (row `console.disclose.web-off`) reads "Without web access, your Neuro agent does not contact the network, except
   to act in a place you allowed." That wording is lane N23's; its owner decision in docs/ui/feature-parity.json is
   NERVOUS-D-N7, pinned to that row's words.

## Alternatives rejected

- **A second switch for actions.** The grants are that switch.

## Consequences

With web access off your Neuro agent still contacts a site or service you allowed, to act there. Pocket shows no such
sentence.

## Rollback

Code (`intake.py`, `orchestrator.py`, `scheduler.py`) and one console sentence through the parity procedure.

# ADR-143 Migration 33: the owner names a device at approval, in a side table. R

Status: accepted, 2026-12-10, on branch `nervous-system` (184632c5); not merged. Ruling R-14 (ADR-136); lane S2b.

## Context

At 159288ae a device's label was the one it asked with, fixed by schema 32's trigger; routing by the owner's words
(ADR-136) needs a name the owner chose.

## Decision

1. Schema 33 adds the table `nervous_device_names(device, name, named_at)`, the name given in `nsf nervous approve
   FINGERPRINT [--label NAME]`; `nervous_devices.label` stays the device's suggestion. The migration names each
   enrolled device whose label already has the form.
2. Triggers: a name names a device that asked; it is unique case-folded among the devices not revoked (suggestions
   counted); it is written once and never rewritten or replaced; approval (pending to enrolled) needs a name.
3. It is a table rather than a column so that the migration can run again and change nothing, as every migration
   from 25 on (`tests/mcs/test_schema_25.py`). `store.SAFETY_COPY_LAST` is 33; a restore carries the names after the
   devices (`record.CARRIED`); a forget rule covers them.

## Alternatives rejected

- **A column added by `ALTER TABLE`.** Not re-runnable.
- **Letting the owner rewrite the device's own label.** Schema 32 fixes it, and the suggestion stays worth showing.

## Consequences

`nsf nervous devices` shows "NAME (it asked as LABEL)". The database checks the name's form and uniqueness; the
common words are refused by the command and the enrolment handler, not by a trigger.

## Rollback

Hard to remove once names are written: the table stays; code can stop reading it.

# ADR-144 The trash is deleted for good only by the owner's command. R

Status: accepted, 2026-12-10, on branch `nervous-system` (184632c5); not merged. Owner answer of 2026-12-10 (the
trash commands); lanes N18 and N21.

## Context

A removal moves its target to `<folder>/.nervous-trash/<instant>/<original path>`, so a wrong but allowed removal
can be undone. The trash grows, and something must empty it without giving a task, the model, a skill or the mesh a
way to destroy what it moved there.

## Decision

1. `levels.cli.trash_empty` is the only code of the product that deletes trash entries for good. Only `nsf nervous
   trash empty [PLACE] --older-than DAYS [--yes]` calls it, after the owner types yes at a terminal (or gives
   `--yes`); `tests/nervous/test_trash_commands.py` scans its callers.
2. `nsf nervous trash list` shows every files grant's trash (in force or not) with the original paths;
   `trash restore ENTRY` puts one back, never over something there now.
3. An objective asking for permanence is never carried out by the trash: without a grant made with
   `--delete-for-good` (`trash: 0`, classified `irreversible`) it is refused before any act, with one question.

## Alternatives rejected

- **Emptying by age in the background pass.** A task's mistake would become permanent with nobody deciding.
- **A trash outside the granted folder.** It would need a second place the task may write.

## Consequences

The trash grows until the owner empties it. A grant made with `--delete-for-good` still removes for good under that
grant. Restore checks then renames, so something written between the two is a race the command does not close.

## Rollback

Code only (`levels/cli.py`, `nervous/cli.py`).

# ADR-145 The plan contract is generated from the code that judges a plan. R

Status: accepted, 2026-12-11, on branch `nervous-system` (3a4375ba); not merged. Lane N24, after lane V1's live
smoke ([V1](../nervous/evidence/2026-12-11-v1-live/README.md),
[N24](../nervous/evidence/2026-12-11-n24-live/README.md)).

## Context

With your own text model in the loop, lane V1's 20 tasks all ended `no_plan`: every plan was refused twice (letters
`e` 20, `c` 12, `b` 8). The plan schema described a check only as `{"type": "object"}` (`loop._PREDICATE`), the plan
prompt (392 characters) named neither the predicate grammar nor the rules `intent.check_plan` enforces, and the retry
sent the same messages again. The model could not know what the plan check would accept, and your model server
holds its answer to whatever schema it is given, so a loose schema let it write any check it liked.

## Decision

1. What the model is shown about a plan is produced from the code that judges it, never written by hand beside it:
   `predicates.grammar()` (the plan prompt's check grammar) and `predicates.schema()` (= `loop._PREDICATE`, `anyOf`
   one object per predicate name, its required arguments required, no other key) come from `predicates.PREDICATES`
   and `RELATIONS`; `intent.RULES` states letters a-e from the same constants `check_plan` uses (`VERBS`,
   `vocab.VERB_HOWS`, the `MAX_*` limits); `loop.PLAN_SAMPLES` holds one correct plan per environment kind, and a test
   holds each accepted by `check_plan` and by the schema.
2. `intent.faults` lists every reason a plan is refused, with the plan's own refused fragment; `check_plan` is its
   first letter, so the check and the explanation cannot disagree. The retry adds one user message,
   `intent.refusal_note`: each broken rule, at most 6 refused fragments of the model's own plan text (never page or
   file text, AMENDMENTS A5), and what to do (`intent.FIXES`).
3. The plan check itself is not loosened: nothing it refused before is accepted now. The gateway's JSON Schema subset
   checks `anyOf` (`inference/jsonschema.py`); it is never ignored.

## Alternatives rejected

- **A hand-written grammar in the prompt.** It would drift from `PREDICATES` and the rules, the failure V1 found.
- **Loosening `check_plan` to accept the model's own check names or invented values.** Values come only from the
  owner's words (AMENDMENTS A4); a looser check trades a refusal for an act on words nobody said.
- **More plan tries or a higher temperature.** Neither tells the model what was wrong; neither was tried.

## Consequences

On V1's 20 tasks with your text model, 16 to 17 plans of 20 were accepted (was 0) and letter `e` never occurred
again; 1 of 20 tasks passed the checker in each of four rounds (the stand-in: 8), with false verification 0 in every
round. Development split, exploratory, not evidence. The plan call grew from about 183 to about 1,950 tokens (the
unit test `test_the_plan_prompt_stays_small` bounds it), which brings the 24,000-token task budget closer. What stops
tasks now is the act (tool arguments, refused acts, the budget), not the plan.

## Rollback

Code only (`predicates.py`, `intent.py`, `loop.py`, `inference/jsonschema.py`): the schema and prompt are generated
on each call, so nothing is stored.

# ADR-146 The vision model is part of the standard install, started on demand. R (amends ADR-131 decision 2)

Status: accepted, 2026-12-11, on branch `vision-in-setup`; not merged. The owner's request of 2026-12-11: "Make sure
for all common users that this vision model setup is packaged in and part of the NeuroScifi system/product and does
not require these highly technical setup".

## Context

ADR-131 made the vision model (Holo-3.1-9B) an on-demand service that setup never fetched. Using it took four
commands typed by hand (moving 18.8 GB of weights, making a key with `deploy/vision/run.sh key`, `nsf llm config
--provider vision ...`, then `nsf services verify vision`), and the third failed outside the folder of the
individual: every command other than `nsf setup`, `nsf start` and `nsf services` looked for `./neuroscifi.sqlite`
when neither `--db` nor `$NSF_DB` named one ("No instance at neuroscifi.sqlite").

## Decision

1. **Setup installs it.** `nsf setup` has a `vision` step after voice, in the full install: weights in place are
   checked once against the pinned sha256; weights in the folder of the hand install
   (`~/.cache/neuroscifi/nervous/vision/holo-3.1-9b`) are moved into place (`stack.weights.adopt`: a rename on the
   same disk, else each file copied, checked and the old copy removed); missing weights are downloaded only after the
   owner's yes, through `services.fetch(..., images=False)`, the code of `nsf services fetch vision`. Its image is
   the local model's and is never pulled for it alone.
2. **One key, one row.** The key file is made by `deploy/vision/run.sh key` (0600, never printed); the vision provider
   row is written with `inference.config.set_config`: `http://127.0.0.1:<vision.env's port>/v1`, `holo-3.1-9b`, that
   key file. A setup note (`vision_setup`) tells setup's own row from one the owner wrote; a row the owner wrote is
   never changed.
3. **Never started by setup or `nsf start`** (ADR-131 decision 2 stands for starting). The setup record lists it
   under `"on_demand"`; `nsf services` and `nsf start` name it ("stopped; it starts when a step needs it"), and
   `nsf start` and `nsf services start` without its name never start it. `Gateway.look` starts it through
   `resources.idle`, which stops it once idle.
4. **A machine that cannot run it** (no Docker, no NVIDIA CDI GPU, a total memory that cannot hold its 24 GiB above
   the critical floor, too little disk for its weights) gets "needs attention" with the reason and one fix; the other
   steps go on. `--without vision` is remembered; `--with vision` and `--full` bring it back; `--core` leaves it as
   it is ("already done" when its row is set, else skipped; no Docker call is made).
5. **The default individual.** A command without `--db` uses `$NSF_DB`, else the individual the setup record names,
   else `./neuroscifi.sqlite` (`store.default_db_path`). The record's place follows `XDG_CONFIG_HOME`, which the test
   suites point at a folder of the test run (`tests/conftest.py`); `tests/test_default_individual.py` fails if a
   test, or a process a test starts, would read the owner's record. The record is read through `setup_record.py`
   (its path and its one reader), never through `setup_cli`, so the store does not bring setup's imports into every
   command or into the closure the MCS freeze derives.

## Alternatives rejected

- **Starting it with the four services.** It would hold about 22.5 GiB for an occasional use (ADR-131).
- **A second key format or a key written by Python.** Two writers of one secret drift; `run.sh key` is the one the
  container reads.
- **Pulling a vision image.** There is none of its own; one pull serves the local model, memory, voice and vision.
- **Moving the old weights without a check.** A copy across disks is checked file by file before the old one goes.

## Consequences

A common user runs `nsf setup` and `nsf start`, and the vision model is there when a step needs it; the plan screen
counts its 18.8 GB (about 94 GB for a fresh DGX Spark instead of 75). Not exercised: a real download of its weights,
a real `run.sh key`, a real move of the owner's 18.8 GB, a start through `Gateway.look` on the real container (all
tests use a fake docker and fake hosts).

## Rollback

Code only (`setup_cli.py`, `setup_record.py`, `stack/services.py`, `stack/weights.py`, `stack/cli.py`,
`start_cli.py`, `instance/store.py`): `nsf setup --without vision` leaves it out on one machine; the vision row and the weights stay
until the owner removes them.

# ADR-147 Foresight is one pure package with its own tables and a mode that ships off. R

Status: accepted, 2026-12-14 (branch `predictive-learning`). Programme PREDICTIVE (the owner's
directive of 2026-12-14; spec `.omc/autopilot/spec-predictive.md`, amendments AM1-AM13 after the critic's review).
[Architecture](../foresight/ARCHITECTURE.md) · [registration](../foresight/PREREGISTRATION.md) ·
[guide](../guide/FORESIGHT.md).

## Context

The nervous loop committed and resolved a prediction per step, but nothing read the prediction error; service steps
passed on the service's own acknowledgement (`same_channel`); a reflex still paid the plan call; research read pages
in a static order and counted reworded reports of one announcement as three groups. The directive asks experience to
change what is checked first, when a shortcut is abandoned and when to ask, with one decision process, a typed
decision record whose fields each have a producer, reader, lifetime and deletion, and learned changes that are
versioned, reversible and adopted only by the owner. The boundaries hold: the nervous system imports nothing of MCS,
learning or Sleep (`tests/mcs/test_boundaries.py`), and the nervous settings row and `Policy` are pinned to exact
field sets.

## Decision

1. **One new package, `src/neuroscifi/foresight/`.** A pure core (`relations`, `scorer`, `estimate`, `predictor`,
   `select`, `deliberate`, `instinct`: the standard library and NumPy only, no database, deterministic) and a store
   side (`config`, `store`, `learn`). It imports nothing of `nervous`, `webcortex`, `mcs`, `learning`, `sleep`,
   `acceptance`, `console`, `pocket` or `voice`; the consumers import it (`nervous/forethought.py`,
   `nervous/foresee.py`, `webcortex/foresee.py`). `tests/foresight/test_foresight_boundaries.py` scans both rules.
2. **Its own tables, one writer.** Migration 38 adds `foresight_decisions`, `foresight_refs`, `foresight_assoc`,
   `foresight_versions` and `foresight_corrections`; only `foresight/store.py` (and `learn.py` through it) writes
   them, every table has a forget rule (`instance/forget_rules.py`), and a decision record holds fixed words, numbers,
   digests and ids only. The abstract scope `shared` holds fixed words and counts, nothing else.
3. **A mode of its own that ships off.** `foresight.mode` is a `meta` key written only by `foresight/config.py`
   (the owner's `nsf nervous foresight mode`, and the evaluator on its scratch individuals); absent or damaged reads
   `off`. With the mode off no consumer runs, and the idle pass and the Sleep plan are what they were; research and
   actions run as before apart from the changes made alongside that do not depend on the mode (Consequences).
4. **Nothing adopts itself.** Consolidation (the nervous idle pass's part `foresight`, Sleep's step
   `foresight.consolidate`) makes a candidate version and puts it on trial; only `nsf nervous foresight adopt` puts a
   version in use, and `rollback` returns to the one it replaced. Consumers read only the adopted version (and, in
   mode `shadow`, the one on trial, recorded beside the product's choice without changing it).
5. **Learned state never chooses the final check's reader and never touches evidence.** The extra observation after
   an acknowledged write is decided by the one authority check and never rewrites `verdict.channel` or any evidence
   word; only an owner correction, a statement outside the learned score, may name the view the final check reads,
   in its own place only. The owner's answer to the two-views question reaches foresight through the product's
   answer path: `instance/executive.py` (resolving the `web:action:` question) calls `nervous/forethought.py`, which
   stores it with `foresight/store.record_correction` when it names exactly one offered view. That a correction may
   choose the final check's reader is the owner's open decision D-P1: implemented (mode `active` only), not yet
   answered.

## Alternatives rejected

- **A field in the nervous settings row (or in `Policy`).** Both are pinned to exact field sets; a new field would
  make the nervous system inert on an existing install whose row lacks it, and it would tie a cross-domain setting to
  the action domain.
- **Putting it under `nervous/` or `learning/`.** Research consumes it too, and the nervous system may not import
  learning; under either, the research side would have to import across a boundary that tests forbid, or the core
  would be duplicated.
- **Letting learned state choose the final check's reader.** A learned estimate that picked the reader of the check
  that decides "checked" could make an unchecked result look checked; the reader stays the product's own unless the
  owner names one.
- **A new search query in research.** Research reorders the candidates it already holds; a new query would change
  what is fetched and spent, and the comparison between arms would no longer hold the reading budget equal.

## Consequences

With foresight off nothing runs: the loop writes no record and changes no operation, the idle pass record and the
Sleep plan are what they were, and research reports equal the baseline
(`tests/nervous/test_foresight_loop.py`, `tests/nervous/test_foresight_part.py`, `tests/sleep/test_foresight_step.py`,
`tests/foresight/test_research_adapter.py`). With it on, every meaningful decision leaves one record that
can be replayed with the learned contribution disabled (`store.replay(..., learned=False)`). The record table is not
trimmed by age. The figures so far come from a stand-in model on development tasks (development, exploratory, not
evidence); no live run has been made; no service skill can be learned on this tree, and transfer from acting to
research is not shown beyond the fixed rule. In the measured runs no learned contribution changed a choice (every
decision's `contribution` is empty; the route `deliberate` was never taken): the gains measured came from the fixed
rules and the owner's correction ([status](../foresight/STATUS.md)). Not built: an owner command for a part, for
replaying a decision or for forgetting one place.

Changes made alongside that do not depend on the mode, so "with the mode off actions run exactly as before" is not
exact: `nervous/skills.acknowledged` counts a service step as skill source material when the episode's goal was
independently verified (it widens what induction may read; no service skill becomes eligible because of it); the
MCP level keeps the tools' titles (used to name the views in the owner question); `webcortex/orchestrator.depth_stop`
was refactored into `page_claims` and `scored` with the same behaviour; migration 38 adds the foresight tables and
their triggers to every individual. The base families B and C of the nervous evaluator give the same table with the
mode off (89/172 in both arms).

## Rollback

`nsf nervous foresight mode off` on one individual. In code: remove the consumers' calls (`nervous/loop.py`,
`reflex.py`, `skills.py`, `consolidate.py`, `webcortex/orchestrator.py`, `caution.py`, `sleep/phases.py`); the
tables stay empty or are left in place, since migrations are forward only. Reversed when the confirmation run or a
live run shows harm, or when the owner decides that learned changes to choosing should live in another place.

# ADR-148 The entity is one simulated body, and expressions are composed rather than chosen. R

Status: accepted, 2026-12-15 (branch `morphogenesis`), on the owner's directive of that date ("Emergent Entity,
Cognitive Expression & Synthetic Morphogenesis"). [How it works and what was measured](../presence/MORPHOGENESIS.md).

## Context

The figure chose one of 23 drawings by the leading kind of work and morphed between them. It could not part or merge,
looked the same for every question, and repeated itself at rest. The directive asks for one continuously evolving body
that expresses what is really going on, without a lookup table, and without harm to the agent's own work.

## Decision

1. **One body** of sixteen soft cells (`web/organism.mjs`), drawn as the outline of their summed field into the SVG
   paths that were there. It carries the eyes, the resting lobes and the three strokes of colour of the figure before.
2. **Signals act on the matter, never on a choice of form** (`web/nerve.mjs`): fourteen dimensions, every running
   activity at once, each influence marked measured or inferred.
3. **Expressions are compositions** in a small checked grammar of force fields, material and tempo
   (`web/expression.mjs`, `presence/expression.py`), made from the question's meaning, by the local model, or from the
   wording, in that order of preference and labelled as such.
4. **The answer model is never competed with.** A composition starts only when it has nothing else to do and gives way
   when something begins. Models on other machines are never asked.
5. **The drawn scenes stay** for the 22 px indicator and as the fallback; the signs (question, "!", clock, rings) are
   still drawn beside the body.
6. **The entity always moves** (owner decision below; the part about the device's setting is replaced by ADR-154, Reduce Motion): reduced motion does not still it, and the local model always
   composes its expressions where the channel can ask. There is no setting for either.

## Consequences

The twelve activity scenes of ADR-114, which the owner had chosen, are no longer what the hero shows.
What kind of work runs is said by the word under the figure and only suggested by the body. A script-drawn outline
costs about twice the script time of the old figure per frame and half the frames at rest (less processor time there; no saving while it works).
The model composes only where its server reports its load; elsewhere the meaning or the wording does. `evidence` joins the
presence state and its version, so a reading changes when the counts of a running task pass a tenth.

## Owner decision, 2026-12-15: motion is required

The owner decided: "Also update the defaults. Motion is allowed as a requirement, non-optional." And the local model
that composes expressions is always on, with no setting.

What this means:

- People who ask their system for less motion still see a moving figure, on the console, on Pocket and on the
  website. Its gestures play too.
- The rest of the interface still honours their setting: transitions, smooth scrolling, reveals, the website's
  moving hero picture and its self-advancing tours.
- The panel's *Motion* select (Follow system, Reduced, Full) and the setting "Let the local model compose how your
  Neuro agent moves" are gone. A stored old value is ignored. *Motion intensity* and *Theme* stay.

## Alternatives rejected

- **WebGL or WebGPU.** One outline takes about 0.14 ms in script. A GPU path would add a second renderer, lose the
  theme's CSS and the crisp stroke, and share the chip with the models.
- **More or better drawings**, or props drawn from the same matter: still a catalogue.
- **The model in the frame loop, or one call per change of state**: frames would wait, and answers would slow down.
- **A table from topics or feelings to forms**: excluded by the directive.

## Rollback

`presence.mjs`: do not set `player.living`; the drawn scenes show as before. The endpoint and `evidence` can stay unread.

# ADR-150 Conversation is its own path, learned manner never reaches judgement. R (migration 39: H)

## Context

The owner's directive (2026-12-15) asks for an intelligence that learns how to communicate with each person "without
becoming an imitation of you, a servant to your opinions, or a performance of artificial affection". The code had no
path for conversation: each message became a research task, and the one answer writer restates evidence.

## Decision

1. **One entry, `dialogue.turn.answer`, in front of research** on every surface. It answers or returns nothing, and then
   the earlier path runs unchanged. Actions, commands, approvals and explicit research never pass through it.
2. **Facts stay with research.** Conversation answers from the model and says so on every reply. Questions that could
   hurt someone are always researched.
3. **What is true is settled by a separate call** that sees no name, no learned manner and, on a bare doubt, no doubt.
4. **What is learned is manner only**: thirteen dimensions, per person, with provenance; instructions over habits; a
   habit needs three conversations and agreement held out; engagement is never a signal.
5. **No training of weights.** Rows that can be read, refused, reset and forgotten.
6. **On by default** where a local answer model is set up.

## Consequences

A talked exchange costs a short reading and a reply, sometimes a judgement or three more drafts, so it can be slower than
one call to the model ([measured](../dialogue/README.md#what-was-measured)). The quality of the talk is bounded by the
local model. What people say is now stored, so every forget, archive and restore rule had to cover four more tables.

## Alternatives rejected

- **A warmer prompt on the report writer**: it would still research "long day today" and learn nothing.
- **A rewrite pass over a poor reply**: the local model embroidered what the person had told it. Fresh drafts do not.
- **Stronger instructions against conceding**: they did not hold against learned warmth and pressure.
- **Preference optimisation or adapters**: not reversible per person, and nothing measured calls for them.
- **An engagement or sentiment score as reward**: excluded by the directive.

## Rollback

`nsf talk --off`, or the switch in *How we talk*: every surface answers as before. The tables can stay.

# ADR-149 One conversation bubble under the entity, and every answer folded by default. R

Status: accepted, 2026-12-15 (branch `transcript-bubble`), on the owner's words of that date: "minimal in the
text/response content, keeping most of the context and communications between user and Neuro agent in a simple and
properly positioned transcription/input bubble … small icon accessibility to see the more enhanced trace/context in
responses … (collapsed on default)". The six decisions below are the lead's defaults; the owner may change any of
them. Plan: `.omc/handoffs/morphogenesis/transcript-plan.md`.

## Context

After a question the console drew nothing on Presence, Pocket opened the report card by itself, and the line under the
entity, the ask box's state line and the report all said parts of the same thing. Voice mode showed what it heard only
on the Voice page. Every section of a report stood open.

## Decision

1. **Collapsed by default, on the Research page and Pocket's card too.** The answer, its trust line and every serious
   caution in words stay open; Verdict, Comparison, Methodology, Contradictions, Uncertainties, Limitations,
   Freshness and Sources are native disclosures whose summary is the section's own heading. Nothing is removed: a
   citation opens the fold around its source, print opens every fold, a saved copy is drawn the same way.
2. **Every serious caution stays in words** (the honesty rule of ADR-116), in the bubble and in the report; those
   about one conflict are one sentence (ADR-151); a long one wraps and is never cut.
   Uncertain, refused or unanswered is always visible; approvals, questions to you and Cancel
   are never folded.
3. **In a voice turn the bubble shows exactly what is spoken**, sentence by sentence as each starts playing.
4. **What you say is shown while you speak**: provisional text about every 0.5 s while the sentence is under 8 s
   long, then about every 1 s, in grey until it is final.
5. **Pocket no longer opens the report by itself** after a Send. The bubble's "Full report", behind its icon, opens it.
6. **The spoken closing sentence is "More is on screen."**, said only for an answer about a research task, whose
   report the bubble unfolds; a voice reply about no task never says it.

One bubble above the ask field and under the entity, the same on the console and Pocket, typed or spoken: your words,
your Neuro agent's short reply, the serious cautions, and one small icon that unfolds sources, checks, steps, the
earlier turns of this session and the full report. Each new answer starts folded. Nothing of it is saved. The line
under the entity hides while the bubble holds a turn, so nothing is said twice. A spoken reply names its research
task (the `spoken` event's `task`), and the page hands that task's finished report to the bubble as for a typed
question, so a voice answer has its serious cautions in words and its fold. On the console a page opened or reloaded
while a question asked from it still runs follows that question again; Pocket keeps no pairing across a reload, so it
cannot. Unpairing, or a revoked pairing, empties the bubble.

## Consequences

Fewer words stand on screen after an answer; one more tap shows sources and checks. The bubble's reply is the
answer's lead in a typed turn and the spoken words in a voice turn, so the two can differ for the same question.
Partial transcripts cost more speech-model work while a sentence is short. Pocket's on-device dictation shows its
words in the bubble as they are heard.

## Alternatives rejected

- **Only the bubble folds, the report stays open**: the owner asked for collapsed by default.
- **One mark plus the first caution in the bubble**: hides a serious caution behind a tap.
- **The screen's lead in a voice turn**: the words on screen would not match the voice.
- **A remembered fold**: every answer would no longer start folded, as asked.

## Rollback

`console.js` `section()` and `research-ui.mjs` `fold()`: append the content without the disclosure. `research-ui.mjs`
submit: call `openTask(id)` again after a Send. The adapters' `answer()` calls can stay unread.

# ADR-151 The cautions about one conflict are said in one sentence that keeps every fact. R (amends ADR-116 decision 5 and ADR-149 decision 2)

Status: accepted, 2026-12-16, by the owner, who was asked whether nearly identical warnings should be joined when
sources conflict.

## Context

Five serious cautions say that sources conflict: they disagree about part of the answer (`contested`), they contradict
a statement in it (`claim-disputed`), some contradict others (`contradictions`), credible ones conflict and neither
side outweighs the other (`conflicting`), they contradict the checked claim (`verdict-disputed`). One conflict usually
sets several, so a reply stood above three or four lines that sounded alike.

## Decision

1. **One sentence** (`answer-model.mjs` `conflictWords`), in the place of the first of them, wherever cautions are
   drawn: the report's frame, a finding's own cautions, the bubble and its announcement, on the console and Pocket.
   A single conflict caution keeps its own words.
2. **Every fact stays**: what is contradicted, that the sources are divided among themselves, and that neither side
   outweighs the other. A caution goes unsaid only where the sentence already says it, and the sentence never opens
   with "The sources", which beside a division would read as all of them. The sentence for each of the 31
   combinations is written out in `tests/presence/answer_model_check.mjs`.
3. **Only the words are joined.** The response (`nsf.response/1`) holds every caution as before, the trust line counts
   them as before, and the drawn line names them all in `data-answer-caution`.
4. **No other caution is joined.** A single source, missing evidence, a stopped search or an old date keeps its line.

## Consequences

A disputed answer has one line about the conflict instead of up to five. That line can be longer than any of the
lines it replaces; it wraps and is never cut. How many cautions it stands for is not said in words.

## Alternatives rejected

- **Only the most serious one shown**: "The sources contradict the claim that was checked" reads as if they all agreed,
  where another caution said they are divided.
- **"Sources conflict" with the rest behind the icon**: folds a serious caution.
- **Joining in the response**: the validator could no longer check each caution against its row of the table.

## Rollback

Revert the commit: each caution has its own line again. Nothing is stored.

# ADR-152 The form of the entity follows the conversation. R

Date: 2026-12-16. Extends ADR-148 (the living body); its words come from the bubble of ADR-149. The design is
[SEMANTIC_FORM.md](../presence/SEMANTIC_FORM.md).

## Context

The living body moved well and said little. A whole question became one reading and one to four forces on the whole
body. It did not know which idea stands how to which, what was said before, that somebody had changed their mind, or
what your Neuro agent itself was saying; a conversation without a task was not expressed at all.

## Decision

1. **Both sides' words, clause by clause, go into a short-lived context** in the page: at most 12 ideas and 16 relations
   of eight kinds, which fade, are revised and are released. Nothing of it is stored.
2. **The context arranges the body; it does not move it.** The form gives ideas parts of the 16 cells and says where
   they would go. Springs, flow, rhythm and reflexes are unchanged, and with no talk the body is the earlier one, number
   for number.
3. **Rules read first, models refine.** Word rules answer at once. The embedding model measures clauses, and the answer
   model names relations in a closed grammar after the reply. Neither is waited for, and both run on this machine only.
4. **A draft is read in the page and never sent.** A paired phone is told a result or "unavailable", not why.
5. **No faces.** In an opened body the eyes are never above the hole.

## Consequences

One more route on each app (`POST /api/presence/meaning`) and five more modules in every page. The word rules are
English; in other languages the form follows the models alone, or the body stays as it was. Wrong readings show as a
wrong arrangement, so the panel names relations and never claims understanding.

## Alternatives rejected

- **A larger composition by the answer model for every clause**: it slows the answer it runs beside.
- **One shape for each relation**: a dictionary of signs; the same meaning would always look the same.
- **Keeping the context across reloads**: it would store what was said.

## Rollback

`new Living(engine, { without: ['meaning'] })` in `presence.mjs` gives the earlier body; the route can stay unused.

# ADR-153 The entity makes things and holds them. R

Date: 2026-12-16. Extends ADR-148 (the living body) and ADR-152 (its form follows the conversation). The design is
[EXPRESSIVE_FORM.md](../presence/EXPRESSIVE_FORM.md).

## Context

The body arranged itself by the relations between ideas, but every outline stayed a rounded lump. Seen as a black
silhouette, searching, reading, planning and checking were named right in 0 to 33 % of cases. Nothing on the screen said which idea was
meant, or what was being done.

## Decision

1. **The whole body takes figures from a continuous grammar** (one line of matter, 16 measures), not from a list.
2. **Ideas become things.** The local model writes two to five soft shapes in a closed grammar, once for an idea of a talk.
   Server and page check it, and only numbers computed from it are drawn.
3. **One small stage.** At most two ideas, one tool and three pieces, with weight, contact, identity and limbs drawn out of
   the same matter. It runs in the body's own steps; there is no second animation engine.
4. **A readable chooser.** At most seven candidates, a plain sum of weights, the simplest that says the most. Stillness is a
   candidate. Real work goes before what is being talked about.
5. **One colour on one part.** Seven roles; "verified" only after a finished task.
6. **No faces**, in things either.

## Consequences

Four more modules in every page and one more question to the local model for an idea (0.9 s, behind every answer). Computing a
frame takes about twice the time (1.8 ms instead of 0.9 ms for half the frames in a browser). The picture has 20 more paths, created once. A drawing can be poor or stand for the wrong sense.

## Alternatives rejected

- **A table from words to pictures, or an icon set**: it ends where the table ends and looks like something else.
- **Free SVG from the model**: it cannot be bounded or checked, and does not share the body's matter.
- **The drawing inside the reply about relations**: measured; the two ideas ran into one drawing.
- **The model choosing the whole scene**: slow, and what is shown about work must follow from the work.

## Rollback

`new Living(engine, { without: ['stage'] })` in `presence.mjs` gives the body of ADR-152; the request can stay unused.

# ADR-154 Reduce Motion: one motion budget, the device's setting followed, never a still figure. R

Date: 2026-12-17 (Day 1, package 6 part B). Replaces the part of ADR-148 (decision 6 and its consequences) that left the
device's reduced-motion setting aside and took away the panel's *Motion* select. Owner, 2026-12-16: "There needs to be a
real, effective Reduced Motion option, but never/not a Still choice. Reduce Motion should tune down the entities movements
and animations." (DECISIONS.md O-4.)

## Context

The UAT measured the figure moving the same with reduced motion on (I2, DAY1-A02). The only calm path was the stage's:
things faded in where they stood. Everything else (the body's springs, its drift and glances, the gestures, the signs that
grow out of a point, the things that zoom in and turn) went at full speed.

## Decision

1. **One setting per device**: *Motion* in the figure's panel, "Follow this device" (default), "Reduce motion", "Full
   motion"; localStorage `nsf.motion`, set on `<html data-motion>` before the first paint (theme-boot.js) and at once on a
   change, in every tab (theme.mjs). No still or off choice exists.
2. **One budget everything passes through** (motion.mjs `MOTION`, `engine.setMotion`). Its pace is the figure's own time:
   the engine's step and the living body (nerve, organism, pose, stage, things, limbs) advance by it, so a part added later
   is slowed without knowing of the setting. Its reach scales the reflexes, the life layer and the gestures. Its caps hold
   speed, travel, turn, growth, fades, blinks and eye closing; the eyes and the strokes are capped on what is drawn.
   A sign fades in and out where it stands instead of growing out of a point; a thing fades in at its size; the body makes
   a third of the room for what it holds; a sinew grows in from nothing.
3. **Measured limits** (scripts/ui/motion_measure.mjs, held by tests/presence/test_motion_budget.py on every state,
   change, made thing, whole-body figure, work, gesture and input): outline speed 14 units/s (p95; 100 units across the
   figure), travel 5 units/s, range 12 units, turn 30 °/s, growth 15 %/s, fades 1.6/s, halo 0.5/s; still moving (median
   speed at least 0.15 units/s); the states stay apart (each pair at least 0.6 of its Full difference).
   Before, Full motion and the device's reduce setting alike: speed 119, travel 27, range 25, turn 88, growth 4.1, fade 3.
   After, Reduce Motion: 13.9, 4.7, 10.7, 17.7, 0.12, 1.2, idle speed 0.42. Full motion is unchanged, number for number.
4. **The pages follow it too**: the stylesheets' reduced-motion rules and smooth scrolling read `data-motion`. An
   explorable is a document of its own with a fixed, hash-checked runtime: it keeps following the device's setting only
   (changing the runtime would make every explorable made before it fail its check).
5. **A calm presence for heavy words**: words about danger or grief, or the fixed words said to someone in danger, make
   no thing, take no figure, light no colour, and reach no model to be read, related or drawn (presence/routes.py `heavy`,
   the reply's situation "heavy" through the bubble, living.mjs `quiet`).

## Consequences

Reduce Motion reaches each state about twice as late. The limits were first set tighter for travel (4) and range (7); the
body's matter is pushed by the things it holds and the drawn middle moves with it, so they were set at 5 and 12 after
measuring. No person has judged whether Reduce Motion is calm enough or Full motion still readable. A spoken danger reply
is quieted only when the server is asked about its words.

## Rollback

`engine.setMotion('full')` in presence.mjs, or remove the *Motion* select; Full motion is today's figure.

# ADR-155 Schema 42: growth, Rest and the skill reviews in one migration, forgotten and restored like the rest

Date: 2026-12-28.

## Context

Learning outside use needs records it can be held to: what could be learned and why, what was expected before it was
known, who is working on what, what was spent, which version of a way of learning made a skill, and when the machine was
left alone. A second process works on them beside Sleep. A skill also needs a state for "not to be used until it is
validated again", which version 31's checks and triggers do not know.

## Decision

1. **One migration, 42.** `nervous_skills` is rebuilt first, from the texts of the versions that made it (31, and 32's
   trigger for a skill from a device), with the state `quarantined`, seven reasons and nine moves; every row keeps its
   rowid and its bytes, and the migration stops and is rolled back if a trigger or an index the table had is missing
   afterwards. Then 14 empty tables: eight of growth (`growth_*`), four of Rest (`rest_*`), `nervous_trial_days` and
   `nervous_reviews`. No row is seeded, and no column holds free text: figures, fixed words, digests and typed references
   only, checked by the file itself.
2. **One writer per table** (`growth/`, `rest/`, `nervous/record.py`), rest -> growth -> nervous, held by AST scans.
3. **A step is held under a lease** by one holder and one per skill lineage. Every later write names the holder. A lease
   ends on the monotonic clock of its boot or with its process, never on the wall clock. What will be done is written
   before it is done, so whoever takes a step again knows it must look first whether it happened.
4. **What was decided or expected is not rewritten.** A forecast's decision and its outcome, a decision on an
   opportunity, its retention answer and a review's decision are each written once.
5. **What was spent is counted in tables of its own** that only go up. Nothing that must not go down is counted from
   references, because a forget removes those.
6. **Forgetting.** References go by trigger with what they name; an opportunity whose evidence is gone, or whose skill is
   gone or lost its body, is withdrawn (governance.purge_growth). A removed project's digest is cleared, a removed
   person's times go (dialogue/config.forget_person). A row stays only as digests and fixed words.
7. **A restore** takes the live file's word for what both files hold, its closed opportunities stripped to digests, its
   method versions, its Rest history and the higher of two counts, and leaves no lease and no period open. A scan fails
   for a table or a settings row without restore code.

Rest is off without its settings row, and a damaged row reads as off. This migration starts no work.

## Consequences

Older software refuses a file at 42; the safety copy taken at 41 is the way back. Nothing reads or writes the new tables
yet but forgets and restores. A restored copy starts its first gap at the restore. A task that is forgotten refunds
nothing.

## Alternatives rejected

- `ALTER TABLE` for the new state: SQLite cannot change a CHECK, and the moves are a trigger.
- A counter kept in `growth_refs`: a forget would refund it.
- A lease on the wall clock: a clock set back would freeze the queue.
- A `limits` column on `nervous_skills` and tables for cases and for admitted digests: nothing here needs them.

## Rollback

Restore the safety copy taken at 41 with the software that wrote it. The `rest` row off leaves the tables unused.

# ADR-156: Rest, and one learning process shared with Sleep

Status: accepted (2026-12-28). Built; Rest is off until the owner turns it on.

## Context

The learning a Neuro agent does from its own checked work ran in Sleep's night window and an hourly pass. The owner
asked for it to be able to run in a break as well, without new authority, without a second learner, and without
changing anything when the new switch is off.

## Decision

1. Rest is a settings row of its own, off by default. With it off no period, observation or growth step happens.
2. While Rest is on, one learning process (`growth/`) serves Rest, Sleep and ordinary use. With Rest off, Sleep's older
   learner runs unchanged (`nervous/consolidate.py`), so until the owner turns Rest on there are two implementations and
   the wish for a single one is not met. The process keeps one opportunity per need, leased steps, one daily total of
   sandbox operations, one forecast per choice. Procedures stay in the skill system and pass the same learning gate; the
   process calls no model.
3. Rest keeps coarse, per-person timing of breaks and counts on a fixed 30 minutes until a person's own history proves
   a better forecast. It can be shown, turned off and deleted (`nsf rest timing`).
4. The owner sees it in plain words (`nsf growth`, `nsf rest summary`, the Sleep report) and takes back what was put to
   use only through the learning gate's existing undo.

## Consequences

The hourly pass keeps its housekeeping while Rest is on and leaves induction, trials and promotion to the process.
Everything is tested with a scripted model and a moved clock; no benefit with a real model is shown.

## Alternatives rejected

- Running Sleep cycles in idle time: a cycle has a window, a budget and a report of its own.
- A second learner for Rest: two inducers would count the same evidence twice.

## Rollback

`nsf rest off`. Skills already put to use stay and can be undone one by one.

# ADR-157: Skills on the typed route, and what three reviews took away

Status: accepted (2026-12-28). Built; tested with a scripted model only.

## Context

On the default action route nothing learned was ever used, and nothing could be learned from ordinary requests. A first
design chose a skill by the task's goal alone; it ran a make-a-folder skill on a request for a file and ended
`verified`.

## Decision

1. A verified typed task keeps what its calls did; three verified requests in the same words can become a skill.
2. The goal only proposes. A skill runs only for a wording it was learned from, for names of the same kind, each said
   once, and only when one skill and one binding are left.
3. The kind of thing made is part of the goal (`folder_exists`), not read from the words; words may only make a skill
   stay quiet.
4. Growth by wording is off: a new wording never joins an existing skill. Three reviews found the same root, a task that
   ends `verified` with part of the request undone; no rule that reads words closed it. Turning it on again, and on
   what evidence, is owner decision D-C6.

## Consequences

Skills answer less often and learn later from paraphrases. The false `verified` of ordinary tasks itself is a known
defect, not fixed here (owner decision D-C5).

## Alternatives rejected

- Selection by the goal alone, and by similarity of words.
- A fourth round of word rules.

## Rollback

`nsf learned undo` for a single skill; reflexes follow the nervous settings.

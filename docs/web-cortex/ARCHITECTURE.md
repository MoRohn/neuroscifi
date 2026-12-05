# Web Cortex architecture

Status: **binding for implementation**. A lane may add private helpers; changing a public signature in §4 needs
an entry in §8 and the same-commit update of this file. Requirement IDs (WEB-xx) are listed in
`docs/architecture/REQUIREMENTS_MATRIX.md` § WEB.

## 1. What Web Cortex is, in this codebase

NeuroSciFi 0.5 is a modular monolith: one Python package, one SQLite file per individual, a loopback owner
console and the Pocket bridge. It contains **no language model, no embedding encoder and no background
scheduler** (ADR-009, ADR-012), and until now it never contacted a network service. Web Cortex adds a governed
path to the public web *inside that shape*:

- it is a new package, `neuroscifi.webcortex`, called by the existing CLI, console and Pocket adapters;
- its accepted outputs live in the **same individual file** (migration 6), so forgetting, checkpoints,
  erasure and inventory cover them;
- raw downloaded content lives in a **separate public cache** (`<db stem>.webcache.sqlite`), never in
  checkpoints, and holds no queries (privacy boundary, ADR-023);
- the executive stays the decision point: knowledge enters semantic memory as *candidates*; the owner (or an
  explicitly configured policy) accepts it through the existing `pending` / `nsf resolve` path.

Honest limits that shape the design (each has an ADR in §8):

| Directive assumes | What exists | Consequence |
|---|---|---|
| LLM reasoning, synthesis | none on the host; no model in the package | Extractive, rule-based, testable synthesis. Every sentence in an answer is a quoted source sentence or a template over measured quantities. |
| Embeddings / vector DB / reranker | none (ADR-009) | BM25 + recency + source-independence ranking; GPU unused for retrieval. |
| Multi-node fabric | Pocket pairing families + the Spark | The Spark executes; Pocket devices and the console are access points. Routing is recorded, not federated. |
| Executive cognition over open text | binary-belief executive with `pending` questions | Web decisions are a separate, auditable policy (`intent.assess`); approvals reuse `pending`. |

## 2. Pipeline

```
INTENT ──▶ DISCOVERY ──▶ ACQUISITION ──▶ EXTRACTION ──▶ VERIFICATION ──▶ SYNTHESIS ──▶ MEMORY ──▶ PREDICTION ──▶ FEEDBACK
intent.py  search.py     net.py          extract.py     claims.py        synthesis.py  state.py    predictions.py  feedback
           providers/*   cache.py        (scrapling)    temporal.py                    consolidate curiosity.py   (state.py)
                         browser.py                     safety.py
                         crawl.py
                  └──────────────── orchestrator.py: tasks, budgets, checkpoints, cancel/resume ────────────────┘
                  scheduler.py (monitors, refresh, curiosity) · worker (queued tasks) · interfaces (CLI, console, Pocket, MCP)
```

Each stage is a pure-ish module with typed inputs/outputs (`types.py`), runnable and testable alone. The
orchestrator writes one episodic event per stage transition (`web_events`), which is what the UI shows as
Discovering → Reading → Evaluating → Synthesizing → Completed. No stage fabricates progress.

## 3. Trust boundaries

| Boundary | Control |
|---|---|
| Instance ↔ public web | `net.SafeFetcher` only. Resolve → validate every address → connect to the validated IP (no second lookup: DNS-rebinding safe) → TLS verified against the hostname → manual redirects, each hop re-validated → size, time, type limits → robots.txt for pages/feeds/crawls → per-host throttle, Retry-After. |
| Instance ↔ open-webSearch daemon | Loopback only, owner-configured URL, plain HTTP to 127.0.0.1. The daemon contacts search engines; its own fetch tools are **not** used. Its `/mcp` mode is not used (binds 0.0.0.0, no auth). |
| Browser rendering | Optional. Fresh Chromium context per page, no profile, no permissions, downloads off, service workers blocked; **every** request the page makes is intercepted and served through `SafeFetcher` (so SSRF and robots apply to sub-resources) or refused. |
| Retrieved content ↔ cognition | Content is data: stored, quoted, scored. `safety.scan_injection` flags and quarantines instruction-like text; flagged sentences never become claims. Nothing in content can start a fetch beyond the task's budgeted link-following, create a monitor, change config, or reach a tool. |
| Private memory ↔ search providers | `safety.privacy_screen` blocks queries containing e-mail addresses, phone numbers, IPs, file paths, secrets, partner/camera roots from the evidence journal, or owner-listed private terms, unless the owner passes explicit authorization. Monitors and curiosity queries are built from public claim text only. |
| Pocket ↔ research | Off unless `pocket_research` is enabled. Tasks are scoped to the submitting pairing family; other families get 404. Pocket can submit, read, cancel and save; it cannot accept knowledge, change config or forget the individual's memory. |

## 4. Module contracts (public API)

All functions take `now` (or an injected `clock`) explicitly. Errors crossing into the instance layer are
`instance.errors` types; acquisition failures are `types.FetchError` and are recorded, never swallowed.

### 4.1 Acquisition (`net.py`, `cache.py`, `extract.py`, `browser.py`, `crawl.py`)

```python
net.NetPolicy(allowed_schemes=("http","https"), allowed_ports=(80,443,8080,8443), max_redirects=5,
              max_bytes=5_000_000, timeout=15.0, user_agent=config.USER_AGENT,
              content_types=(...), deny_domains=(), min_domain_interval=1.0,
              host_intervals={"export.arxiv.org": 3.0, "eutils.ncbi.nlm.nih.gov": 0.34},
              max_api_bytes=16_000_000, subresource_interval=0.1)
net.RobotsRules.parse(text, user_agent) -> RobotsRules ; .allowed(url) -> bool   # RFC 9309: groups, * and $, longest match, Allow wins ties
net.check_address(ip: str) -> str | None             # reason it is forbidden, else None
net.check_url(url: str, policy) -> urllib.parse.SplitResult   # raises FetchError('blocked_policy')
net.SafeFetcher(policy, *, cache: PublicCache|None=None, resolver=None, connector=None,
                clock=time.time, sleep=time.sleep)
    .fetch(url, *, method="GET", body=None, headers=None, purpose="page"|"api"|"feed"|"crawl"|"robots"|"subresource",
           conditional=True, budget: Budget|None=None, usage: Usage|None=None) -> FetchResult
    .robots_allowed(url, *, budget=None, usage=None) -> bool
    .stats() -> dict                                  # per-host counts, errors, backoffs, bytes
    async .afetch(...)                                # asyncio.to_thread with a concurrency semaphore
# resolver(host, port) -> list[str]; connector(ip, port, timeout) -> socket.socket   (tests: fixtureweb)
# purpose 'api' skips robots (documented public APIs; own 16 MB size cap; never cached); page, feed, crawl and
# subresource obey robots.txt (cached 24 h). 'subresource' is for the browser's sub-requests: scripts and
# stylesheets allowed, never cached or extracted, 0.1 s same-host interval, no Crawl-delay.
# Gap between requests to a host = max(min_domain_interval, host_intervals[host], Crawl-delay).
# Identical concurrent GETs are coalesced. 429/503 Retry-After sets a host backoff (kept in the PublicCache, so
# every fetcher on it honours it); a request inside a backoff raises FetchError('rate_limited', retry_after=...).
# A 304 to a conditional GET returns the cached body with retrieval_mode='live' and header
# net.REVALIDATED_HEADER ('x-nsf-revalidated': '304'). Usage is charged one request per network call.

cache.PublicCache(path)          # separate SQLite file, mode 0600, no queries stored
    .lookup(url) -> dict|None    # {final_url, status, content_type, sha256, etag, last_modified, fetched_at}
    .put(result: FetchResult) -> str (sha256)  ; .body(sha256) -> bytes|None
    .robots(host) -> (text, fetched_at)|None ; .put_robots(host, text, fetched_at)
    .backoff(host) -> until|None ; .put_backoff(host, until)       # Retry-After, shared across fetchers
    .prune(now, *, max_bytes, max_age_seconds) -> dict ; .maybe_prune(now, *, max_bytes, max_age_seconds, every=3600.0) -> dict|None
    .forget_url(url) ; .forget_domain(domain) -> int              # also drop bodies no remaining row references
    .stats() -> dict

extract.extract(result: FetchResult, *, engine="auto"|"scrapling"|"trafilatura") -> Document
extract.extract_html(body: bytes, url: str, *, retrieved_at, retrieval_mode, engine="auto") -> Document
extract.extract_pdf(body: bytes, url: str, *, retrieved_at, max_pages=30) -> Document
extract.parse_feed(body: bytes, url: str) -> list[dict]      # {title, url, published_at, summary}
extract.parse_sitemap(body: bytes, url: str) -> list[dict]   # {url, lastmod}
extract.registrable_domain(host) -> str ; extract.canonical_url(url) -> str
# HTML parsed with scrapling.Selector(huge_tree=False). Hidden content (display:none, hidden, aria-hidden,
# <template>, zero-width chars) is removed and counted in flags["hidden_removed"]. JS-shell pages set
# flags["js_suspected"]. Bounded: 50,000 elements, Markdown only for main content <= 10,000 elements, 500,000
# characters (cut -> flags["truncated_extraction"]); doc.text has one line per block element. Dates from a feed item's
# published_hint, JSON-LD, meta (article:published_time, dc.date, citation_*, Unix epochs), <time>; HTTP Last-Modified
# only ever sets modified_at (metadata["modified_source"]), never published_at.

browser.BrowserRenderer(fetcher: SafeFetcher, *, executable=None, timeout=20.0)
    .available() -> (bool, str)
    .render(url, *, budget, usage) -> FetchResult    # retrieval_mode='rendered'; charges browser_sessions=1

crawl.crawl(fetcher, seeds, *, budget, usage, max_pages, max_depth, same_site=True, sitemaps=True) -> list[FetchResult]
crawl.discover_feeds(html: bytes, url) -> list[str]
# The orchestrator does not call crawl.crawl: its own follow() (<= 2 same-site links, purpose 'crawl') keeps
# per-document checkpoints, cancel checks, lease renewal and render escalation (RESEARCH_ORCHESTRATION §3).
```

### 4.2 Discovery (`search.py`, `providers/*`, `intent.py`)

```python
search.SearchProvider (Protocol): name: str; kinds: frozenset[str]; search(query: Query, limit: int, *, budget, usage) -> list[SearchResult]
search.ProviderError(provider, detail, *, retryable=True)
search.ProviderRegistry(providers: list, *, clock=time.time, failure_threshold=3, cooldown=300.0)
    .search(plan: QueryPlan, *, budget, usage, per_query=8) -> SearchOutcome   # parallel per query, fallback, RRF fusion, dedupe by canonical URL
    .record(name, ok: bool, latency: float, error: str|None=None)
    .status() -> list[dict]       # per provider/engine: state (closed|open|half_open), successes, failures, last_error, p50 latency
    .load_state(dict) / .dump_state() -> dict   # persisted by state.py (procedural memory)
providers.openwebsearch.OpenWebSearchProvider(base_url, engines, *, timeout=20.0)   # per-engine health and fallback, strips HTML
    .health() -> dict             # GET /health and /status
providers.openwebsearch.Daemon(node="node", package_dir=deploy/open-websearch, host="127.0.0.1", port=3210)  # start/stop/status
providers.structured: WikipediaProvider, ArxivProvider, OpenAlexProvider, CrossrefProvider, PubMedProvider,
    PyPIProvider, NpmProvider, OSVProvider, GitHubReleasesProvider   # all via SafeFetcher(purpose="api")
providers.feeds.FeedProvider(feed_urls, fetcher=, clock=)   # one fetch per feed per 300 s; the owner's feeds (state.get_feeds)
providers.corpus.CorpusProvider(results)                    # offline/bench
providers.build(config: WebConfig, fetcher: SafeFetcher, *, feeds=None, clock=time.time) -> list[SearchProvider]
#   config.providers in order, then a FeedProvider when `feeds` lists any URL ('feeds' is in providers.KNOWN)

kind_choice.choose(db, objective, known, now, *, timeout=None, origin=None, cfg=None, rules=None, family=None, private=False, already_open=False) -> dict | None
#  The kind of research for a question submitted without one (orchestrator.prepare, ADR-109): the answer model chooses
#  within 2.5 s (Pocket 1.5 s, spoken turns 0), the wording rules of intent.assess are the fallback; None when the
#  `kind_choice` setting is off. Record: {mode, by: "model"|"rules", because, because_words, rules_mode, fallback?, fallback_words?}.

intent.assess(question: str, *, now, known: list[dict] = ()) -> dict
#  the fallback rules of kind_choice, and the two routing rules that stay local (continuous, dependency check)
#  {"needs_web": bool, "reasons": [str], "mode": MODES, "freshness_class": FRESHNESS_CLASSES,
#   "recency_window": seconds|None, "kinds": [QUERY_KINDS], "entities": [str], "urls": [str],
#   "comparison": [str, str]|None, "claim": str|None, "packages": [..], "memory_items": [knowledge ids]}
#  `known` = matching accepted/provisional knowledge with freshness; fresh, uncontested knowledge that
#  intent.covers(item, question) (states >= 60 % of the question's topical stems) -> needs_web False, memory_items set.
intent.covers(item: dict, question: str) -> bool
intent.strip_local(text, local_terms=()) -> (text, removed)   # self-references (SELF_NAMES, "our/my ...", private terms) are local context
intent.plan(question: str, assessment: dict, *, now, local_terms=()) -> QueryPlan   # decomposition, expansion, temporal/site/kind routing
intent.refine(plan, outcome: SearchOutcome, assessment, *, now, local_terms=()) -> QueryPlan|None   # one refinement round when results are thin
```

### 4.3 Evidence and time (`text.py`, `claims.py`, `temporal.py`, `safety.py`, `synthesis.py`)

```python
text.tokens(s) -> list[str] ; text.sentences(s) -> list[str] ; text.BM25(docs: list[list[str]]).scores(q) -> list[float]
text.shingles(s, k=5) -> set ; text.jaccard(a, b) -> float ; text.values(s) -> list[str]   # numbers, versions, percents, unit-normalised quantities
text.sentences(s, *, hard_newlines=False) -> list[str] ; text.heading_like(line, title="") -> bool   # headings and titles are not claims
text.values_conflict(va, vb) -> str|None   # like-for-like per comparison group; bare numbers attach to a quantity by magnitude

safety.scan_injection(text) -> list[dict]    # {pattern, excerpt, offset}
safety.quarantine(doc: Document) -> Document # removes flagged sentences; doc.flags["injection"] (full findings; reports carry {pattern, count} only)
safety.privacy_screen(query: str, *, private_terms=()) -> list[dict]   # empty list = safe to send
safety.untrusted(text, source) -> dict        # {"untrusted": True, "source": url, "text": ...} envelope for agents

claims.extract_claims(doc: Document, question: str, *, max_claims=8) -> list[Claim]
claims.cluster(claims: list[Claim]) -> list[ClaimCluster]
claims.independence_groups(claims) -> list[list[str]]   # same registrable domain or near-duplicate text => one group
claims.contradictions(a: Claim, b: Claim) -> str|None   # reason or None
claims.score(cluster, *, now, freshness_class, ttl_overrides=None) -> ClaimCluster   # Beta posterior; rank/popularity never counted as truth
claims.is_adversarial(claim) -> bool ; claims.registry_record(doc) -> bool   # adversarial claims weigh 0; only registry records are 'observed' at retrieval

temporal.FRESHNESS: dict[class -> {"ttl": seconds, "description": str}]
temporal.classify(question: str, assessment: dict|None=None) -> str
temporal.parse_date(text: str, *, now=None) -> float|None ; temporal.event_dates(sentence, *, reference) -> list[float]
temporal.is_stale(last_verified_at, freshness_class, now, *, ttl_overrides=None, newer_release_seen=False, revision_seen=False) -> (bool, str)
temporal.window_ok(published_at, window, now) -> bool|None   # None = undated
temporal.supersedes(new: dict, old: dict) -> bool  ; temporal.describe_age(ts, now) -> str

synthesis.synthesize(question, assessment, documents, clusters, *, now, usage, failures, ttl_overrides=None) -> dict  # the Report, §5
# SUPPORTED_MIN_CONFIDENCE = 0.72 (= WebConfig.auto_provisional_min_confidence default)
synthesis.context_pack(report: dict, *, max_tokens) -> dict  # bounded working-memory bundle with citations + uncertainty
sense.separate(question, assessment, documents, names, *, mentions) -> dict|None   # word sense of the subject (EVIDENCE_AND_PROVENANCE §9)
```

### 4.4 Memory, orchestration, autonomy (`state.py`, `orchestrator.py`, `consolidate.py`, `curiosity.py`, `predictions.py`, `scheduler.py`, `services.py`)

```python
state.get_config(db) -> WebConfig ; state.set_config(db, changes: dict, now) -> WebConfig ; state.require_enabled(db)
services.build(db, db_path, *, fixture=None, providers=None, clock=time.time, sleep=time.sleep) -> Services   # fetcher, cache, registry (+ FeedProvider), renderer, clock
    .prune_cache(now=None) -> dict|None                   # cache retention (maybe_prune; at most hourly)
state.get_feeds(db) -> [url] ; set_feeds / add_feed / remove_feed(db, ..., now)   # meta key webcortex.feeds, <= 50 URLs
orchestrator.submit(db, objective, now, *, mode=None, budget=None, origin="cli", family=None,
                    authorization=None, parent=None, proposed=False, context=None) -> dict   # task row; 'queued'
#   mode=None: the kind of research is chosen by kind_choice.choose (ADR-109); a mode that is given is used as it is
#   authorization applies to this task's own queries; refused for curiosity/refresh and unauthorised monitors;
#   autonomous origins get request/byte budgets clamped to scheduler.autonomous_remaining
orchestrator.run(db, task_id, services) -> dict    # executes stages, checkpoints after each, honours cancel
orchestrator.cancel(db, task_id, now, *, family=None) -> dict
orchestrator.resume(db, task_id, services) -> dict # continues from the last checkpoint; cached documents reused
orchestrator.requeue(db, task_id, now, *, origin=None, family=None) -> dict   # failed: same id queued; partial/cancelled: linked child task
orchestrator.get(db, task_id, *, family=None) -> dict ; orchestrator.listing(db, *, family=None, status=None, limit=50)
orchestrator.evidence(db, task_id, *, family=None) -> dict    # sources, claims, links ("show your evidence")
consolidate.run(db, task_id, now, *, holder=None, set_aside=None) -> dict   # candidates -> knowledge (provisional|pending owner) with versions; set_aside = the report's
knowledge.query(db, topic, now, *, limit=10) -> dict   # what is known, from where, verified when, stale, provisional, contested
#   "retrieval": {"mode": "lexical"|"semantic", ...} says which ranking produced the items, and why the semantic one
#   could not be used when it was asked for (semantic.py, optional; MEMORY_INTEGRATION §5.1)
knowledge.staleness(item, now, cfg=None, db=None) -> (bool, str)   # with db: newer_release_seen / revision_seen
knowledge.feedback(db, subject: int|str, *, limit=5) -> list[dict]   # newest web_feedback rows for a knowledge id or key
knowledge.review(db, knowledge_id, accept: bool, now, *, note="") -> dict   # also reachable via nsf resolve
knowledge.archive / reject / forget(db, knowledge_id, now) ; knowledge.refresh(db, knowledge_id, now) -> task
curiosity.rank(db, now, *, limit=10) -> list[dict]  # {target, kind, info_gain, cost, utility, reason}
predictions.record(db, knowledge_id, expectation, check_after, now) ; predictions.check_due(db, now, services) -> list
scheduler.monitor_add(db, topic, now, *, interval, mode="continuous", budget=None, authorized_by) -> dict
scheduler.autonomous_remaining(db, now, cfg) -> {"requests": int, "bytes": int}   # daily allowance left
scheduler.tick(db, now, services, *, max_tasks=None, queue=False) -> dict   # due monitors, refreshes, curiosity (if autonomous), cache retention
scheduler.work(db_path, *, once=False, stop=None, ...) -> dict   # drains queued tasks (worker service)
```

### 4.5 Interfaces

- CLI `nsf web …` (`webcortex/cli.py`): `config`, `status`, `health`, `daemon start|stop|status`, `search`, `fetch`,
  `ask`, `tasks`, `show`, `evidence`, `cancel`, `resume`, `requeue`, `knowledge`, `review`, `refresh`, `archive`, `reject`,
  `forget`, `monitor add|list|pause|resume|stop`, `feeds add|remove|list`, `cache stats|prune`, `tick`, `work`, `curiosity`,
  `predictions`, `deps`, `bench`, `mcp`. Operation: RUNBOOK.
- Console (loopback): `/api/web/*` routes, a Research view, and an embedded worker (`nsf console --no-web-worker`
  leaves queued tasks to `neuroscifi-webcortex.service`). Routes: API_CONTRACTS §8.
- Pocket (opt-in): `research_submit`, `research_list`, `research_get`, `research_cancel` actions under the
  existing bearer/pairing model; family-scoped (ADR-028; API_CONTRACTS §8).
- MCP stdio server (`nsf web mcp`): read-mostly tools `web_search`, `web_research`, `web_task`, `web_evidence`,
  `web_knowledge`. Outputs wrap content in `safety.untrusted` envelopes. No forget/config tools.

## 5. The research report (task result)

```json
{"question": "...", "mode": "deep_research", "as_of": 1795200000.0, "live": true,   // illustrative shape
 "answer": [{"text": "quoted or templated sentence", "citations": [1, 3], "confidence": 0.82, "status": "corroborated"}],
 "findings": [...], "contradictions": [{"a": {...}, "b": {...}, "reason": "different values: 2.3 vs 2.4", "assessment": "..."}],
 "uncertainties": ["..."], "limitations": ["no source dated within the 7-day window", "brave: rate_limited"],
 "freshness": {"class": "breaking", "window_seconds": 604800, "satisfied": false, "newest_source_at": ...},
 "sources": [{"n": 1, "title": "...", "url": "...", "domain": "...", "published_at": ..., "retrieved_at": ...,
              "retrieval_mode": "live", "kind": "page", "flags": {...}}],
 "verdict": null | {"label": "supported|disputed|insufficient|contested", "confidence": 0.7, "reasons": [...]},
 "comparison": null | {"items": [...], "rows": [...]},
 "methodology": null | [{"source": 2, "design": "in vitro", "sample": "n = 24", "kind": "primary|review|preprint"}],
 "usage": {...}, "budget": {...},
 "sense": null | {"name": "Rust", "sense": "software", "label": "the programming language", "by": "technical question",
                  "others": ["a video game"], "sources": {"url": "software", ...}, "set_aside": ["url", ...],
                  "note": "NeuroSciFi note: this answer is about Rust, the programming language. ..." | null},
 "set_aside": {"url": "another sense of Rust (video game)", "url2": "about another entity than the question's", ...}}
```

`sense` is set when the sources read hold two or more senses of the question's subject ("Rust" the programming
language and the video game): the sources of the other senses are read, listed and never cited
(EVIDENCE_AND_PROVENANCE §9).

`set_aside` lists every source read but never cited, with why (another entity, a record that never names the
checked statement's subject, another sense, another ecosystem's package). Consolidation receives it from the run
and removes those sources' claims, so they never become knowledge, owner questions or hypotheses
(EVIDENCE_AND_PROVENANCE §9).

`live` is true only if at least one cited source was retrieved live during this task; otherwise the report
says `"live": false` and every source carries `retrieval_mode: "cache"`.

## 6. Data (migration 6, owner `webcortex/state.py`)

| Table | Memory role | Notes |
|---|---|---|
| `web_tasks` | working memory / executive state | id (uuid), objective, mode, status, stage, origin, family digest, budget, usage, checkpoint, result, error, timestamps |
| `web_events` | **episodic** | one row per stage event: started, query, search, fetch, extract, claim, error, decision, finding, completed, cancelled |
| `web_sources` | provenance | url, canonical, domain, title, dates, retrieval mode, content sha (→ public cache), flags; per task |
| `web_claims` | extracted claims (raw ≠ accepted) | text, key, kind, polarity, values, published/event/retrieved/verified, source, task |
| `web_claim_links` | knowledge graph edges | supports / contradicts / supersedes / duplicates |
| `web_knowledge` | **semantic + temporal** | versioned statements: provisional / accepted / stale / archived / rejected, validity interval, superseded_by, supporting & contradicting claim ids, freshness class, pending id |
| `web_entities`, `web_mentions` | knowledge graph | entity resolution by normalised name |
| `web_strategies` | **procedural** | provider/mode outcome statistics, circuit-breaker state |
| `web_monitors` | continuous investigation | topic, plan, interval, budget, baseline, authorised by, status |
| `web_predictions` | prediction | expectation about a knowledge item, check time, outcome (confirmed / error / inconclusive) |
| `web_feedback` | metacognition | before/after confidence, effect (strengthened / weakened / unchanged / reversed / new), information gain |

Public cache (`<stem>.webcache.sqlite`): `documents(sha256, body, content_type, bytes, first_seen)`,
`urls(url, final_url, status, sha256, etag, last_modified, fetched_at)`, `robots(host, text, fetched_at)`.

## 7. Execution placement

The process that runs `orchestrator.run` (CLI `nsf web ask`, `nsf web work` service, or `nsf web tick` timer) is
the executing node; on a deployment that is the DGX Spark. Pocket devices and the console submit and read;
they never fetch. GPU is not used: no stage has a model to run (ADR-022). The worker records `executed_on`
(hostname digest, cpu count, load) per task.

## 8. Decisions and recorded contract changes

Decisions: `docs/architecture/ARCHITECTURAL_DECISIONS.md` ADR-021 … ADR-030.

Additive changes made during implementation (all backwards compatible with §4):

| Module | Change |
|---|---|
| types | `JsonMixin.to_json` serialises nested contract objects; `Usage.charge` is atomic under one module lock. |
| net | `NetPolicy.max_concurrency`; `SafeFetcher.sitemaps(url)`; `FetchError.url` omits the query string (queries stay out of logs); API responses are never cached (they embed queries); any forbidden DNS answer refuses the host; `localhost`, `.local`, `.internal`, `home.arpa` and non-canonical numeric hosts refused; robots.txt capped at 512 KiB, Crawl-delay at 60 s. |
| extract | `extract_html(..., headers=None, final_url=None, published_hint=None)` (`extract(..., published_hint=)`), `extract_pdf(..., retrieval_mode, final_url)`; off-site `rel=canonical` recorded, not used. |
| crawl / browser | `crawl(..., failures=list)` collects failures; `BrowserRenderer.last_events`; Chromium's own DNS and proxy are disabled so it cannot open sockets itself; WebSocket, RTCPeerConnection and EventSource constructors throw. |
| search / providers | `ProviderError(code=)`; empty-result health rule documented in `search.py`; `OpenWebSearchProvider(clock, failure_threshold, cooldown)`; `Daemon(state_dir)` stops only the process it started; `FeedProvider(feed_urls, fetcher=)`; arXiv over https. |
| intent | `assess` adds `sites`, `language`, `notes`, `why`; bare arithmetic needs no web. |
| claims / synthesis | `evaluate`, `posterior`, `info_gain` (bits); age discounts evidence only for breaking, volatile and release classes; report answer items carry `type: quote|template`; scientific findings carry `section`, technical findings `package`. |
| orchestration | `submit(..., proposed=False)` for curiosity proposals awaiting `web:research:<id>`; `services.build(..., providers, clock, sleep)`; `scheduler.tick(..., queue)`; `scheduler.work` returns `{"processed": [...]}`; contested clusters without knowledge become `web:contested:<task>:<n>` informational questions; one open question per knowledge item (updates appended). |
| schema | 12 `web_*` tables; `web_claims` keyed `(task_id, id)`. |
| remediation: net / cache / browser (`df00137`) | `net.RobotsRules` (RFC 9309) replaces `urllib.robotparser`; `NetPolicy.host_intervals`, `max_api_bytes` (16 MB), `subresource_interval`; purpose `subresource` (browser only); 304 revalidation is `live` with `x-nsf-revalidated`; Retry-After backoff stored in the public cache (`backoff` table); `PublicCache.maybe_prune`, `meta` table, `backoff()`/`put_backoff()`; `forget_*` drop orphan bodies; `Services.prune_cache`. The `5f09ac3` rows above that say API responses are "never cached" and robots.txt is "capped at 512 KiB" still hold (the cap applies to the fetch; 500 KiB is parsed). |
| remediation: evidence (`df00137`) | `text.values` unit normalisation, like-kind `values_conflict` with the magnitude rule; `text.heading_like`, `sentences(hard_newlines=)`; claim id keeps numbers; `claims.is_adversarial` (weight 0, excluded from groups, posterior, verdict, contradictions), `claims.registry_record`; `ttl_overrides` in `claims.score`, `evaluate`, `synthesize`; reports carry `{pattern, count}` for injection, never excerpts; `extract` bounds (`MAX_ELEMENTS`, `MAX_MARKDOWN_ELEMENTS`, `flags.truncated_extraction`); two-source floor 0.72 (ADR-026). |
| remediation: orchestration (`df00137`) | `intent.strip_local`, `SELF_NAMES`, `local_terms` on `plan`/`refine`; `intent.covers`, `assessment.memory_items`; owner authorisation per task (`disclosed_under_authorization` event); `select` ranks 3 x `max_pages`, failed fetches cost no page, web slots reserved in scientific/deep modes; `orchestrator.requeue`; `scheduler.autonomous_remaining` and budget clamp at submit; monitor meaningful-change rule with `seen_keys`; feeds (`state.get_feeds`, `FeedProvider` in `providers.build`, `nsf web feeds`); `knowledge.staleness(..., db)` with `newer_release_seen`/`revision_seen`; `knowledge.feedback`; `extract` and `synthesized` events; consolidation holds adversarial claims; memory answers flag provisional knowledge; lease renewal after every fetch and search; `nsf web requeue`, `nsf web cache stats|prune`. |
| UAT fixes: evidence (uncommitted over `64da95b`) | `claims.primary_subject`, `subjects_compatible`, `record_identity` (clusters need compatible subjects or the same record); `claims.bearing`/`agrees` (support, contradict, related; related is neither cited nor counted); highest version leads release/package records (`text.version_key`); `claims.describe_conflict` and `description` on contradictions; `claims.fragment`, `adversarial_document`, `is_reportable`, `synthesis.report_safe_text` (no adversarial or injection text in any report field); code literals are not negation; `text.value_nouns`, `values_equal`, `values_agree`, quotation-aware `sentences`; `synthesis.parse_statement` and slot-checking `_verdict` (`shape`, `supporting`, `contradicting`; `verdict` null with no claims); findings carry `related`, `copies`, `independent_sources`, `superseded`; 21 injection patterns; `safety` phone detection needs formatting or context; `extract`: `published_hint`, epoch meta dates, `Last-Modified` fills `modified_at` only. Bench: citation precision per cited source, fact-check discrimination, latest-version and cross-subject metrics. |
| UAT fixes: discovery | `WikipediaProvider.article`, search hits `snippet_only`; plain package names with a release cue to `pypi:`/`npm:` lookups (`intent._plain_packages`, soft 404 miss, `search.REGISTRY_QUERY` never falls back to web); comparison sides exclude the predicate; `intent.searchable_text`, `query_text`, `refine(..., remaining=)`; feed relevance rule (`FEED_BM25_FLOOR`, two terms or all entities) and per-feed `last_attempts`; daemon `port_in_use`, `status()` ownership fields (`started_here`, `owned_by_pid_file`, `alive`, `port_in_use`), 0700 state directory and 0600 pid and log files. |
| UAT fixes: orchestration and memory | `consolidate.next_version` (MAX+1), owner rejection stands; `knowledge.decide` (one transition, decision history); owner refreshes use origin `refresh-owner:<id>` (`origin_label`); `forget_knowledge` forgets unfinished refresh tasks (`refresh_tasks_forgotten`) and forget results carry `next_steps`; run result status `forgotten`; `CONFIG_RECHECK` (2 s) stops a run when web is turned off and skips newly denied hosts; all-failed reading ends `failed`; render shortfall limitation and rendered pages cached (`#nsf-rendered`); proposals counted against and clamped to the daily allowance; lease holder `host:pid:thread:start`, `services.holder_alive`, `worker_alive`; crawl page by page, topic-less crawls by salience; identical submissions deduplicated, `requeue` idempotent; corrupt public cache quarantined and rebuilt, `nsf doctor` `public_cache`; free-space regulation without a path. Recorded clock exceptions: RESEARCH_ORCHESTRATION §10. |
| UAT fixes: Pocket | Per-family device cap 6 (`409 family_full`) and persisted per-family research rate limit (10 per hour, `submissions` table); `members.sponsor` and `created`, `list-pairings` columns, `erase-pairing --family`, `unpair` with `{"family": true}`; 10 s whole-request deadline, 8 connections per address, eviction of the oldest waiting connection; `research_submit` body up to 1024 bytes (ADR-028); `Server: NeuroSciFi-Pocket` and headered error pages; stale invitation replacement rules; one-line port-in-use error; precache cache `neuroscifi-pocket-shell-8`. |
| word sense (T1-07, R4) | `sense.py` (`separate`, `source_sense`, `question_cue`, `SENSES`); report key `sense`; `synthesis.first_release` ranking cue for first-release questions; `orchestrator._sense_note` adds the sense note to `reasoning.note`; the encyclopedia query of a technical one-fact question gets "software" only when the question names no other sense. |
| interfaces | `orchestrator.submit(..., context={"packages": [...]})` for technical mode; `cli.SERVICES_OPTIONS` test hook; console `web_worker`, `worker_options`; Pocket `state.research` flag, precache 9 assets (ADR-015); HTTP routes in API_CONTRACTS §8. |

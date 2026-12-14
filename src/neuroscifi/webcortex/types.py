"""Shared contracts for every Web Cortex stage (binding: see docs/web-cortex/ARCHITECTURE.md §4).

Plain dataclasses so every stage can be tested alone. Times are Unix seconds (float) passed in by the caller;
nothing below the CLI/HTTP layer reads the clock except through an injected `clock`. Everything a stage returns
to the instance layer must be JSON-serialisable through `to_json()`.

Trust rule: every field whose value came from the network (titles, text, snippets, claim text, metadata) is
UNTRUSTED DATA. It may be stored, ranked, quoted and shown, but it is never executed, never used as a tool
argument without validation, and never treated as an instruction.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields, replace
import math
import threading
from typing import Any

# ---- vocabularies ------------------------------------------------------------------------------------------

MODES = ("quick_lookup", "deep_research", "continuous", "comparative", "scientific", "technical",
         "change_detection", "fact_verification", "gap_resolution")
QUERY_KINDS = ("web", "news", "academic", "technical", "encyclopedia")
RESULT_KINDS = ("web", "academic", "package", "advisory", "release", "feed", "encyclopedia")
RETRIEVAL_MODES = ("live", "cache", "api", "feed", "rendered")   # 'cache' = served from the public cache, not live
DOC_KINDS = ("page", "pdf", "api", "feed", "text", "json")
FRESHNESS_CLASSES = ("breaking", "volatile", "release", "scientific", "stable")
CLAIM_KINDS = ("finding", "interpretation", "statement", "metadata")
# What web_tasks.mode holds (its CHECK): the research modes and `act`, an action task (NERVOUS SPEC 10.1). MODES stays
# the research modes, so research budgets, the console's mode lists and kind choice's kinds do not change.
TASK_MODES = MODES + ("act",)
TASK_STATES = ("queued", "discovering", "reading", "evaluating", "synthesizing", "acting", "completed", "partial",
               "failed", "cancelled")
TERMINAL_STATES = ("completed", "partial", "failed", "cancelled")
# UI stage names (Discovering -> Reading -> Evaluating -> Synthesizing -> Completed)
STAGES = ("discovering", "reading", "evaluating", "synthesizing")
# The statuses of a task a worker is running: the research stages and `acting`, an action task's (NERVOUS AMENDMENTS
# E4; every reader of "running" reads this tuple; presence/web/answer-model.mjs, ask-state.mjs and
# pocket/web/research-ui.mjs hold it in their own words, tests/nervous/test_task_integration.py keeps them equal).
RUNNING_STATES = STAGES + ("acting",)
FETCH_ERROR_CODES = ("blocked_policy", "blocked_robots", "dns_failure", "connect_failed", "timeout", "http_error",
                     "too_large", "unsupported_type", "rate_limited", "too_many_redirects", "tls_error",
                     "disabled", "budget_exhausted", "decode_error",
                     # the request was cut on a stop that was then withdrawn: the page was not read, and nothing is
                     # concluded about the site (net.SafeFetcher._cut)
                     "interrupted")


class JsonMixin:
    def to_json(self) -> dict:
        def clean(value):
            if isinstance(value, float) and not math.isfinite(value):
                return None
            if isinstance(value, bytes):
                return None   # bodies never travel as JSON
            if hasattr(value, "to_json"):
                return value.to_json()
            if isinstance(value, dict):
                return {str(k): clean(v) for k, v in value.items()}
            if isinstance(value, (list, tuple)):
                return [clean(v) for v in value]
            return value
        return {f.name: clean(getattr(self, f.name)) for f in fields(self) if f.name not in getattr(self, "_SKIP", ())}


# ---- discovery ---------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Query(JsonMixin):
    """One search request sent to a provider. `text` has passed safety.privacy_screen before it leaves."""
    text: str
    kind: str = "web"                 # one of QUERY_KINDS; routes to providers that serve it
    since: float | None = None        # only results published at or after this time (best effort per provider)
    site: str | None = None           # restrict to one registrable domain (best effort)
    language: str | None = None       # BCP-47 tag, e.g. "en"
    purpose: str = ""                 # why this query exists (sub-question, expansion, refinement) for the episode log


@dataclass(frozen=True)
class SearchResult(JsonMixin):
    url: str
    title: str
    snippet: str
    provider: str                     # e.g. "openwebsearch", "arxiv", "osv"
    engine: str | None = None         # e.g. "duckduckgo" inside openwebsearch
    rank: int = 0                     # 1-based rank within the provider response
    kind: str = "web"                 # one of RESULT_KINDS
    published_at: float | None = None
    metadata: dict = field(default_factory=dict)   # structured fields: doi, authors, abstract, version, ...
    score: float = 0.0                # fused score assigned by the registry (higher is better)


@dataclass(frozen=True)
class QueryPlan(JsonMixin):
    queries: tuple[Query, ...]
    subquestions: tuple[str, ...] = ()
    max_sources: int = 6
    notes: tuple[str, ...] = ()


@dataclass
class SearchOutcome(JsonMixin):
    results: list[SearchResult]
    attempts: list[dict]              # [{provider, engine, query, ok, n, error, latency}]
    failures: list[dict]              # attempts that failed or returned nothing usable
    listed: list[dict] = field(default_factory=list)   # feed items considered, relevant or not (`last_listed`)


# ---- acquisition -------------------------------------------------------------------------------------------

class FetchError(Exception):
    """Acquisition failure with a stable code (FETCH_ERROR_CODES). Never hide one: record it on the task."""

    def __init__(self, code: str, url: str, detail: str = "", *, retry_after: float | None = None,
                 status: int | None = None):
        assert code in FETCH_ERROR_CODES, code
        super().__init__(f"{code}: {url}: {detail}")
        self.code, self.url, self.detail, self.retry_after, self.status = code, url, detail, retry_after, status

    def to_json(self) -> dict:
        return {"code": self.code, "url": self.url, "detail": self.detail, "retry_after": self.retry_after,
                "status": self.status}


@dataclass
class FetchResult(JsonMixin):
    url: str                          # as requested
    final_url: str                    # after validated redirects
    status: int
    headers: dict                     # lower-case names
    content_type: str                 # media type without parameters, e.g. "text/html"
    body: bytes
    retrieved_at: float
    retrieval_mode: str = "live"      # live | cache (304 or fresh cache hit) | rendered
    redirects: list = field(default_factory=list)
    truncated: bool = False
    elapsed: float = 0.0
    remote_ip: str | None = None      # the validated address actually connected to
    _SKIP = ("body",)


@dataclass
class Document(JsonMixin):
    """Extracted, untrusted content of one source."""
    url: str
    final_url: str
    canonical_url: str
    domain: str                       # registrable domain, e.g. "example.co.uk"
    title: str
    text: str                         # main text, hidden/injected content removed (see flags)
    retrieved_at: float
    retrieval_mode: str               # one of RETRIEVAL_MODES
    kind: str = "page"                # one of DOC_KINDS
    content_type: str = "text/html"
    content_sha256: str = ""          # key into the public cache
    markdown: str = ""
    published_at: float | None = None
    modified_at: float | None = None
    authors: list = field(default_factory=list)
    language: str | None = None
    links: list = field(default_factory=list)       # absolute URLs found in the main content (bounded)
    flags: dict = field(default_factory=dict)       # injection: [..], hidden_removed: int, truncated, js_suspected
    metadata: dict = field(default_factory=dict)    # doi, version, venue, abstract, license, ...


# ---- evidence ----------------------------------------------------------------------------------------------

@dataclass
class Claim(JsonMixin):
    id: str                           # sha256(source canonical url + "\n" + normalised text)[:24]
    text: str                         # one sentence (or a structured statement for API sources), untrusted
    source_url: str
    domain: str
    title: str
    retrieved_at: float
    key: str = ""                     # normalised subject signature used for clustering
    kind: str = "statement"           # one of CLAIM_KINDS
    polarity: int = 1                 # +1 asserts, -1 negates
    values: list = field(default_factory=list)      # extracted numbers / versions / dates as strings
    published_at: float | None = None
    event_at: float | None = None
    relevance: float = 0.0
    doc_sha256: str = ""
    sentence_index: int = 0
    flags: dict = field(default_factory=dict)


@dataclass
class ClaimCluster(JsonMixin):
    key: str
    claims: list                      # list[Claim]
    independent_sources: int          # distinct groups after domain and near-duplicate grouping
    supporting: list                  # claim ids
    contradicting: list               # [{"a": id, "b": id, "reason": str}]
    confidence: float                 # posterior mean that the cluster's statement holds
    uncertainty: float                # posterior standard deviation
    status: str = "single_source"     # single_source | corroborated | contested | insufficient
    statement: str = ""               # representative claim text


# ---- budgets -----------------------------------------------------------------------------------------------

_CHARGE_LOCK = threading.Lock()   # one lock for every Usage: fetches and searches charge from many threads


class Stopped(Exception):
    """The owner's stop, raised by a task's gate on a thread that is not the run's own: inside a search provider's
    call (search.ProviderRegistry.search(wanted=...)) or a render's sub-request (browser.BrowserRenderer.render(
    gate=...)), before a request is sent. `why` says which stop (the task was cancelled, web access was turned
    off, ...). `denied`: not the task but the host about to be contacted is refused (on the owner's deny list as
    it is now); the other requests of the task go on. Never a FetchError: it says nothing about the site."""

    def __init__(self, why, *, denied=False):
        super().__init__(str(why))
        self.why, self.denied = str(why), bool(denied)


def stop_verdict(wanted, url=None) -> Stopped | None:
    """What a task's gate says now, asked from a thread that is not the run's own: None (go on) or the stop.
    `wanted(url)` answers a reason, a Stopped (to say `denied`) or nothing; a gate that fails is a stop (nothing
    goes out past a gate that cannot be read)."""
    if wanted is None:
        return None
    try:
        why = wanted(url)
    except Exception as error:
        return Stopped(f"gate failed ({type(error).__name__})")
    if not why:
        return None
    return why if isinstance(why, Stopped) else Stopped(why)


def raising_gate(wanted):
    """`wanted` as a gate that raises (SafeFetcher.gated, search.ask_gate), or None without one."""
    if wanted is None:
        return None

    def ask(url):
        stop = stop_verdict(wanted, url)
        if stop is not None:
            raise stop
    return ask


UNUSED_SHARE = 0.10            # of max_requests / max_bytes: what read-ahead may send or receive unused
UNUSED_BYTES_FLOOR = 256 * 1024


class BudgetExceeded(Exception):
    def __init__(self, resource: str, used, limit):
        super().__init__(f"budget exhausted: {resource} {used} of {limit}")
        self.resource, self.used, self.limit = resource, used, limit


@dataclass
class Budget(JsonMixin):
    max_queries: int = 6
    # every network request the task is charged for, incl. API calls and robots.txt: charged <= max_requests.
    # Requests of pages fetched ahead of their turn and then not used are counted apart
    # (Usage.prefetch_unused_requests) and are on top, within the task's unused allowance (unused_allowance) and
    # within max_requests itself: so everything a task sends is at most max_requests + the smaller of the two (a
    # render's sub-requests have their own allowance, max_render_requests)
    max_requests: int = 40
    max_pages: int = 8                # documents acquired (fetched or rendered)
    max_bytes: int = 20_000_000
    max_seconds: float = 120.0
    max_depth: int = 1                # link-following depth for bounded crawls (0 = no following)
    max_browser_sessions: int = 0     # renders per task; 0 disables JavaScript rendering for the task
    max_render_requests: int = 100    # sub-requests ONE render may make (its own allowance, not max_requests)
    max_concurrency: int = 4
    max_context_tokens: int = 2000    # working-memory pack size (approx. 1 token ~ 0.75 words)

    @classmethod
    def from_json(cls, raw: dict | None, *, base: "Budget | None" = None) -> "Budget":
        base = base or cls()
        if not raw:
            return replace(base)
        known = {f.name for f in fields(cls)}
        return replace(base, **{k: v for k, v in raw.items() if k in known})

    def unused_allowance(self, window: int) -> tuple[int, int]:
        """(requests, bytes) the task's read-ahead may send and receive without the task using them, when it reads
        `window` pages at once (config.read_ahead): UNUSED_SHARE of the budget, and never less than what a full
        window needs (a robots.txt and a page for each page in flight, which is what the pages ahead hold while
        they are fetched, and room for one of them to be wasted) / UNUSED_BYTES_FLOOR.

        Requests are held to it exactly (net.SafeFetcher.speculate): what the task's fetches ahead have sent
        unused, plus what its fetches ahead in flight have sent or hold, never exceeds it, so a fetch ahead that
        would pass it is not started, and one under way stops before the request (its claim goes on from there on
        the task's own budget). As unused requests accumulate, fewer pages fit ahead, and with the allowance spent
        the task reads one page at a time for the rest of the run, which is the same reading, slower.
        Bytes: no page is fetched ahead once the bytes received ahead and not used have reached the allowance;
        the pages in flight at that moment still finish (each within the document size limit and the task's
        max_bytes)."""
        window = max(1, int(window))
        return (max(2 * window, int(self.max_requests * UNUSED_SHARE)),
                max(UNUSED_BYTES_FLOOR, int(self.max_bytes * UNUSED_SHARE)))

    def clamp(self, ceiling: "Budget") -> "Budget":
        """Never exceed the owner's configured ceiling."""
        return Budget(**{f.name: min(getattr(self, f.name), getattr(ceiling, f.name)) for f in fields(self)})


@dataclass
class Usage(JsonMixin):
    queries: int = 0
    requests: int = 0
    pages: int = 0
    bytes: int = 0
    seconds: float = 0.0
    browser_sessions: int = 0
    tokens: int = 0
    render_requests: int = 0          # sub-requests of all renders (each within budget.max_render_requests)
    # Requests sent and bytes received for pages fetched ahead of their turn (config.read_ahead) that the task then
    # did not use: real traffic to the sites, counted apart from requests/bytes (what the task used and was charged).
    # The daily allowances add them to requests/bytes (scheduler.traffic).
    prefetch_unused_requests: int = 0
    prefetch_unused_bytes: int = 0

    def refund(self, *, requests=0):
        """Take back requests charged just before they would have been sent and then not sent (net.SafeFetcher: the
        task was stopped while the connection was being opened, and nothing was written on it)."""
        with _CHARGE_LOCK:
            self.requests = max(0, self.requests - requests)

    def charge_unused(self, *, requests=0, bytes=0):
        """Count what an unused read-ahead fetch sent and received (net.SafeFetcher.speculate). Never checked
        against the budget: the traffic already happened, and the task never used it."""
        with _CHARGE_LOCK:
            self.prefetch_unused_requests += requests
            self.prefetch_unused_bytes += bytes

    def to_json(self) -> dict:
        """As JsonMixin, without the unused-prefetch counters while they are 0, so a task that fetched nothing ahead
        (read_ahead 1) records exactly the usage it always did."""
        out = super().to_json()
        for name in ("prefetch_unused_requests", "prefetch_unused_bytes"):
            if not out.get(name):
                out.pop(name, None)
        return out

    def charge(self, budget: Budget, *, queries=0, requests=0, pages=0, bytes=0, browser_sessions=0):
        """Check then add, atomically. Raises BudgetExceeded before the limit would be passed (pre-flight)."""
        with _CHARGE_LOCK:
            self._charge(budget, queries, requests, pages, bytes, browser_sessions)

    def _charge(self, budget, queries, requests, pages, bytes, browser_sessions):
        deltas = {"queries": queries, "requests": requests, "pages": pages, "bytes": bytes,
                  "browser_sessions": browser_sessions}
        for name, delta in deltas.items():
            limit = getattr(budget, "max_" + name)
            if delta > 0 and getattr(self, name) + delta > limit:
                raise BudgetExceeded(name, getattr(self, name) + delta, limit)
        self.queries += queries
        self.requests += requests
        self.pages += pages
        self.bytes += bytes
        self.browser_sessions += browser_sessions

    @classmethod
    def from_json(cls, raw: dict | None) -> "Usage":
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in (raw or {}).items() if k in known})


def as_dict(value: Any):
    """JSON form of a contract object, list of them, or a plain value."""
    if hasattr(value, "to_json"):
        return value.to_json()
    if isinstance(value, (list, tuple)):
        return [as_dict(v) for v in value]
    if isinstance(value, dict):
        return {k: as_dict(v) for k, v in value.items()}
    return value


__all__ = [n for n in dir() if not n.startswith("_")] + ["asdict"]

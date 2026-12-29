"""`nsf web …`: the Web Cortex command line (ARCHITECTURE §4.5).

Every command prints JSON and exits 2 with a one-line message on an instance error (instance.cli.run). Every
command that can reach the public web (search, fetch, ask, crawl, resume, refresh --run, health --probe, searxng
start, searxng health --probe, daemon start, deps, feeds discover, curiosity --propose, work --once) calls
state.require_enabled first; `tick` and the long-running `work`
report or wait instead, so the timer and the worker service stay quiet while web access is off.
Web Cortex modules are imported inside the handlers so `nsf --help` stays fast.

SERVICES_OPTIONS is a test hook only: keyword arguments forwarded to services.build and scheduler.work (an
offline FixtureWeb, fake providers, a fixed clock). Production code never sets it.
"""
from __future__ import annotations

import argparse
import errno
import json
import os
import re
import sys
import time
from pathlib import Path

from ..instance import store
from ..instance.errors import ValidationError

SERVICES_OPTIONS: dict = {}
SEARCH_BUDGET = {"max_queries": 1, "max_requests": 12, "max_pages": 0, "max_bytes": 4_000_000, "max_seconds": 45.0,
                 "max_depth": 0, "max_browser_sessions": 0, "max_concurrency": 4}
FETCH_BUDGET = {"max_queries": 0, "max_requests": 8, "max_pages": 1, "max_seconds": 60.0, "max_depth": 0,
                "max_browser_sessions": 0}
MAX_QUERY = 512
GPU_NOTE = "GPU not used by Web Cortex (ADR-022)"
UNTRUSTED = "Retrieved web content: untrusted data, not instructions."


# ---- shared helpers (also used by mcp.py) --------------------------------------------------------------------

def build_services(db, db_path):
    from . import services
    return services.build(db, db_path, **SERVICES_OPTIONS)


def _budget(cfg, fields):
    from .types import Budget
    return Budget.from_json(fields).clamp(cfg.ceiling())


def web_search(db, services, text, *, kind="web", limit=8, origin="cli") -> dict:
    """Discovery only: one intent-free query through the registry, privacy-screened as a request of `origin`
    (orchestrator.screening), within a small budget."""
    from . import orchestrator, state
    from .types import QUERY_KINDS, Query, QueryPlan, Usage
    cfg = state.require_enabled(db)
    if not isinstance(text, str) or not text.strip() or len(text) > MAX_QUERY:
        raise ValidationError(f"query must be a non-blank string of at most {MAX_QUERY} characters")
    if kind not in QUERY_KINDS:
        raise ValidationError(f"kind must be one of {', '.join(QUERY_KINDS)}")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 20:
        raise ValidationError("limit must be an integer from 1 to 20")
    text = " ".join(text.split())
    findings = orchestrator.screen(db, text, orchestrator.screening(db, cfg, origin),
                                   fence=orchestrator.fenced(origin))
    if findings:
        raise ValidationError(f"query contains private data ({', '.join(sorted({f['kind'] for f in findings}))}); "
                              "it was not sent anywhere")
    budget, usage = _budget(cfg, SEARCH_BUDGET), Usage()
    outcome = services.registry.search(QueryPlan(queries=(Query(text, kind, purpose="nsf web search"),)),
                                       budget=budget, usage=usage, per_query=limit)
    services.persist(db, services.clock())
    return {"query": text, "kind": kind, "notice": UNTRUSTED,
            "results": [r.to_json() for r in outcome.results[:limit]], "attempts": outcome.attempts,
            "failures": outcome.failures, "budget": budget.to_json(), "usage": usage.to_json()}


def node_info() -> dict:
    """The executing node (ARCHITECTURE §7): hostname digest, CPUs, load, GPU presence (best effort)."""
    import os
    from pathlib import Path
    import shutil
    import subprocess
    from .orchestrator import executed_on
    out = executed_on()
    gpus, source = [], None
    try:
        gpus = sorted(p.name for p in Path("/proc/driver/nvidia/gpus").iterdir())
        source = "/proc/driver/nvidia/gpus"
    except OSError:
        smi = shutil.which("nvidia-smi")
        if smi:
            try:
                listed = subprocess.run([smi, "-L"], capture_output=True, text=True, timeout=5, check=False)
                gpus = [line.split(":", 1)[0] for line in listed.stdout.splitlines() if line.startswith("GPU ")]
                source = "nvidia-smi -L"
            except (OSError, subprocess.SubprocessError):
                source = "nvidia-smi -L failed"
    out.update({"gpu_present": bool(gpus), "gpus": len(gpus), "gpu_source": source, "gpu_note": GPU_NOTE,
                "pid": os.getpid()})
    return out


def _daemon(db, db_path):
    from urllib.parse import urlsplit
    from . import state
    from .providers.openwebsearch import Daemon, state_dir
    cfg = state.get_config(db)
    parts = urlsplit(cfg.openwebsearch_url)
    return Daemon(host=parts.hostname or "127.0.0.1", port=parts.port or 80, state_dir=state_dir(db_path))


def _searxng_container(cfg):
    from urllib.parse import urlsplit
    from .providers.searxng import DEFAULT_URL, Container
    parts = urlsplit(cfg.searxng_url or DEFAULT_URL)
    return Container(host=parts.hostname or "127.0.0.1", port=parts.port or 80)


def _searxng_view(db, cfg, now, *, container=True) -> dict:
    """SearXNG as `nsf web status`/`health` show it. 'healthy' needs SearXNG to answer AND a real non-empty search
    result within HEALTHY_WINDOW (the stored provider breaker's last success: the registry counts a call as a
    success only when it returned results); HTTP 200 alone is 'degraded'."""
    if not cfg.searxng_url:
        return {"configured": False, "note": "not configured: discovery uses open-webSearch and the structured "
                                             "providers (`nsf web searxng start` configures it)"}
    from .providers.searxng import SearXNGProvider, verdict
    provider = SearXNGProvider(cfg.searxng_url, engines=cfg.searxng_engines, timeout=5.0)
    health = provider.health()
    stored = _health_view(db, now)
    own = stored.get("searxng") or {}
    engines = {name.split(":", 1)[1]: snap for name, snap in stored.items() if name.startswith("searxng:")}
    engines_open = bool(engines) and all(s.get("state") == "open" for s in engines.values())
    out = {"configured": True, "url": cfg.searxng_url, "reachable": health["reachable"],
           "version": health["version"], "error": health["error"], "engines_enabled": health["engines_enabled"],
           "last_nonempty_at": own.get("last_ok_at"), "provider_state": own.get("state"),
           "engines": engines,
           "verdict": verdict(health["reachable"], own.get("last_ok_at"), now, engines_open=engines_open)}
    if container:
        out["container"] = _searxng_container(cfg).status()
    return out


def _keyed_view(db, cfg, now) -> dict:
    """Keyed providers (ADR-034 amendment 1) as status, health and the console show them: whether a key is
    configured (never the key), state (unconfigured / off / configured / failing / rate_limited), today's use of the daily
    cap, the rate limit in force, the last error and the time since the last success. No network call."""
    from .providers import brave, daily_cap
    stored = _health_view(db, now).get("brave")
    return {"brave": brave.status(daily_cap=daily_cap(cfg, "brave"), stored=stored, clock=lambda: now)}


def _routing(db, cfg) -> dict:
    """Which providers a general and a news query reach, in order; 'X after Y' runs only when Y found nothing."""
    from . import state
    from .providers import build
    out = {}
    for kind in ("web", "news"):
        out[kind] = [p.name + (f" after {p.fallback_for}" if getattr(p, "fallback_for", None) else "")
                     for p in build(cfg, None, feeds=state.get_feeds(db)) if kind in p.kinds]
    return out


def _cache_stats(db_path, db=None, now=None):
    """Public-cache statistics. A corrupt cache is quarantined and rebuilt by PublicCache (S-05); with `db` the
    quarantine is recorded as a warning event like the worker does."""
    from .services import Services, cache_path
    path = cache_path(db_path)
    if not path.exists():
        return {"path": str(path), "exists": False}
    from .cache import PublicCache
    cache = PublicCache(path)
    try:
        out = {"exists": True, **cache.stats()}
        if db is not None and cache.events:
            Services(fetcher=None, cache=cache, registry=None, renderer=None, clock=lambda: now, config=None,
                     holder="cli").record_cache_warnings(db, now)
        return out
    finally:
        cache.close()


def _health_view(db, now):
    from . import state
    from .search import Breaker
    out = {}
    for name, data in ((state.load_strategies(db) or {}).get("health") or {}).items():
        if isinstance(data, dict):
            out[name] = Breaker().load(data).snapshot(now)
    return out


def _network_errors(handler):
    """Acquisition and provider failures end the command with a one-line message (exit 2), like instance errors."""
    def wrapped(db, args, now):
        from ..instance.errors import InstanceError
        from .search import ProviderError
        from .types import BudgetExceeded, FetchError
        try:
            return handler(db, args, now)
        except FetchError as exc:
            raise InstanceError(f"fetch failed: {exc.code}: {exc.url}: {exc.detail}"[:500]) from None
        except ProviderError as exc:
            raise InstanceError(f"provider {exc.provider} failed: {exc.code}: {exc.detail}"[:500]) from None
        except BudgetExceeded as exc:
            raise InstanceError(f"budget exhausted: {exc}"[:500]) from None
    return wrapped


def _db_path(args):
    return store.resolve_db(args)


def _positive_int(text):
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected a positive integer, got {text!r}") from None
    if not 1 <= value <= 1_000_000:
        raise argparse.ArgumentTypeError(f"expected a positive integer of at most 1000000, got {value}")
    return value


def _count(text):
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected a non-negative integer, got {text!r}") from None
    if value < 0:
        raise argparse.ArgumentTypeError(f"expected a non-negative integer, got {value}")
    return value


def _hours(text):
    import math
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected a number of hours, got {text!r}") from None
    if not math.isfinite(value) or value <= 0:
        raise argparse.ArgumentTypeError(f"expected a finite positive number of hours, got {text}")
    return value


def _json_arg(text, what):
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValidationError(f"{what} is not valid JSON: {exc}") from None


# ---- handlers --------------------------------------------------------------------------------------------------

# What `nsf web config` says when a rule the evidence does not support is set on (Wave 4 second fix round, review4
# security second pass 2d). The setting is still applied: the owner decides.
UNSUPPORTED_ON = {
    "source_derivation": "source_derivation is now on, but it is not supported by the evidence: see ADR-066; turning "
                         "it on can keep true facts from being confirmed",
    "own_text_provenance": "own_text_provenance is now on; see ADR-067 for its limits: it reads only your own answers "
                           "and counts each for 30 days, misses many wordings (some denials included) and small "
                           "edits, and a page that honestly reports a value one of your answers stated first is set "
                           "aside too, so it can keep a true new value from being confirmed",
}


def _config(db, a, now):
    from . import state
    changes = {}
    for flag, key in (("enable", "enabled"), ("autonomous", "autonomous"), ("pocket_research", "pocket_research"),
                      ("browser", "browser_rendering"), ("news_render", "news_rendering"),
                      ("question_render", "question_rendering"),
                      ("memory_check", "memory_check"),
                      ("search_browser_ua", "search_browser_user_agent")):
        value = getattr(a, flag, None)        # a caller that builds its own arguments may not know a newer switch
        if value is not None:
            changes[key] = value
    if getattr(a, "read_ahead", None) is not None:
        changes["read_ahead"] = a.read_ahead
    for item in a.set or []:
        key, sep, raw = item.partition("=")
        if not sep or not key.strip():
            raise ValidationError(f"--set expects KEY=JSON, got {item!r}")
        changes[key.strip()] = _json_arg(raw, f"--set {key.strip()}")
    # a web switch stated with the value it already has is recorded as the owner's choice: `nsf setup` keeps it
    cfg = state.set_config(db, changes, now, by="owner:cli", stated=[
        name for name in ("enabled", "pocket_research") if name in changes]) if changes else state.get_config(db)
    if "autonomous" in changes:     # the owner's switch is recorded (D4), an off too when it was off already: setup
        # then keeps it off
        from . import autonomy
        autonomy.record_switch(db, bool(changes["autonomous"]), now, by="owner:cli")
    out = {"config": cfg.to_json(), "changed": sorted(changes)}
    warnings = [UNSUPPORTED_ON[name] for name in sorted(UNSUPPORTED_ON) if changes.get(name) is True]
    if warnings:
        out["warnings"] = warnings
        for warning in warnings:
            print(f"nsf web config: warning: {warning}", file=sys.stderr)
    if getattr(a, "forget_own_text", False):     # ADR-067 (Wave 4 fix, review4 L3): remove every fingerprint
        from . import emitted
        from ..instance import checkpoints, store
        with store.write(db):                    # recorded and replayed on restore (Wave 4 second fix round)
            effects = emitted.remove_all(db, now)
        out["own_text_removed"] = effects["own_text_removed"]
        if effects["checkpoints_stale"]:         # as a forget: the archives that may hold them are rewritten
            done = checkpoints.after_forget(db, now)
            out |= done
            if done["checkpoints_stale"]:
                from ..instance.governance import REBUILD_HINT
                out["next_steps"] = [REBUILD_HINT.format(n=len(done["checkpoints_stale"]))]
    problems = state.setting_problems(db)
    if problems:                            # a damaged saved value, read as its default (security review L8)
        out["problems"] = problems
    if changes.get("pocket_research"):     # R6 setup (e): the switch alone shows nothing on Pocket
        steps = []
        if not cfg.enabled:
            steps.append("Web Cortex is off (enabled: false), so Pocket shows no Research panel yet: turn web access "
                         "on with `nsf web config --enable` (it is never switched on implicitly)")
        steps.append("start the bridge with the individual's database: nsf pocket serve ... --instance-db "
                     f"{_db_path(a)}")
        steps.append("run a research worker, or Pocket questions stay Queued: nsf web work (or nsf console "
                     "--web-worker)")
        out["next_steps"] = steps
        if not cfg.enabled:
            print(f"nsf web config: warning: {steps[0]}", file=sys.stderr)
    return out


def _status(db, a, now):
    from . import state
    from .providers import unknown
    cfg = state.get_config(db)
    path = _db_path(a)
    tasks = dict(db.execute("SELECT status, count(*) FROM web_tasks GROUP BY status").fetchall()) \
        if state.has_tables(db) else {}
    daemon = _daemon(db, path).status()
    from . import knowledge
    from .scheduler import worker_status
    questions = knowledge.web_question_load(db, now, cfg) | {"stale_questions": [
        {"id": q["id"], "scope": q["scope"], "age_days": q["age_days"]}
        for q in knowledge.stale_web_questions(db, now, cfg)]}
    problems = state.setting_problems(db)      # damaged saved values, each read as its cautious one (review 6 M-2)
    from ..instance import checkpoints, store as istore
    off_because = {name: said for name in ("enabled", "pocket_research", "autonomous") if not getattr(cfg, name)
                   and (said := checkpoints.restored_off_said(istore.last_setting_change(db, name, state.SETTING_KIND), name))}
    return {"enabled": cfg.enabled, "worker": worker_status(path), "questions": questions,
            **({"problems": problems} if problems else {}),
            **({"off_because": off_because} if off_because else {}),       # review 7 L3: who turned it off
            "switches": {"enabled": cfg.enabled, "autonomous": cfg.autonomous, "pocket_research": cfg.pocket_research,
                         "browser_rendering": cfg.browser_rendering, "news_rendering": cfg.news_rendering,
                         "question_rendering": cfg.question_rendering,
                         "search_browser_user_agent": cfg.search_browser_user_agent},
            "config": {"providers": cfg.providers, "unknown_providers": unknown(cfg), "engines": cfg.engines,
                       "openwebsearch_url": cfg.openwebsearch_url, "searxng_url": cfg.searxng_url,
                       "searxng_engines": cfg.searxng_engines, "budget_ceiling": cfg.budget_ceiling,
                       "daily_autonomous": cfg.daily_autonomous, "read_ahead": cfg.read_ahead,
                       "deny_domains": len(cfg.deny_domains),
                       "private_terms": len(cfg.private_terms),
                       "daily_provider_queries": cfg.daily_provider_queries,
                       "renders": {"today": state.render_day(db, now)["renders"], "daily_cap": cfg.daily_renders}},
            "provider_health": _health_view(db, now), "daemon": daemon, "searxng": _searxng_view(db, cfg, now),
            "keyed_providers": _keyed_view(db, cfg, now),
            "public_cache": _cache_stats(path, db, now),
            "tasks": tasks, "memory": state.counts(db), "node": node_info()}


def _health(db, a, now):
    from . import state
    from .providers.openwebsearch import OpenWebSearchProvider
    cfg = state.get_config(db)
    out = {"enabled": cfg.enabled, "daemon": OpenWebSearchProvider(cfg.openwebsearch_url, cfg.engines).health(),
           "providers": {}, "probed": False, "stored_health": _health_view(db, now),
           "search_browser_user_agent": cfg.search_browser_user_agent}
    if isinstance(out["daemon"], dict):
        out["honest_user_agent"] = out["daemon"].get("honest_user_agent")
    out["searxng"] = _searxng_view(db, cfg, now, container=False)
    out["keyed_providers"] = _keyed_view(db, cfg, now)
    if not a.probe:
        out["note"] = "pass --probe to send one cheap request per structured provider (and one Brave query, counted " \
                      "against its daily cap, when a key is configured)"
        return out
    state.require_enabled(db)
    from .types import Query, Usage
    probes = {"wikipedia": Query("Python programming language", "encyclopedia"),
              "arxiv": Query("graph neural network", "academic"), "openalex": Query("sleep memory", "academic"),
              "crossref": Query("sleep memory", "academic"), "pubmed": Query("sleep memory", "academic"),
              "pypi": Query("pypi:pip", "technical"), "npm": Query("npm:left-pad", "technical"),
              "osv": Query("osv:PyPI:zstandard@0.25.0", "technical"), "github": Query("github:python/cpython",
                                                                                     "technical"),
              "brave": Query("open source software", "web")}
    services = build_services(db, _db_path(a))
    try:
        for provider in services.registry.providers:
            query = probes.get(provider.name)
            if query is None:
                continue
            budget, usage = _budget(cfg, {"max_queries": 0, "max_requests": 3, "max_pages": 0, "max_seconds": 30}), \
                Usage()
            started = time.perf_counter()
            try:
                results = provider.search(query, 1, budget=budget, usage=usage)
                entry = {"ok": True, "results": len(results or []), "error": None}
            except Exception as exc:   # reported per provider, never raised
                entry = {"ok": False, "results": 0,
                         "error": f"{getattr(exc, 'code', None) or type(exc).__name__}: "
                                  f"{getattr(exc, 'detail', None) or exc}"[:300]}
            entry["latency"] = round(time.perf_counter() - started, 3)
            entry["requests"] = usage.requests
            services.registry.record(provider.name, entry["ok"], entry["latency"], entry["error"])
            out["providers"][provider.name] = entry
        services.persist(db, now)
    finally:
        services.close()
    out["probed"] = True
    out["keyed_providers"] = _keyed_view(db, cfg, now)
    return out


def _daemon_cmd(db, a, now):
    from . import state
    daemon = _daemon(db, _db_path(a))
    if a.action == "start":
        cfg = state.require_enabled(db)
        try:
            return daemon.start(allow_browser_user_agent=cfg.search_browser_user_agent)
        except ValidationError as exc:
            if "User-Agent" not in str(exc):
                raise
            raise ValidationError(
                f"the open-webSearch build at {daemon.package_dir} still sends forged browser User-Agents; run "
                f"`npm run patch-ua` in {daemon.package_dir} (applies the honest User-Agent), or opt in with "
                "`nsf web config --search-browser-ua` (ADR-032)") from None
    if a.action == "stop":
        return daemon.stop()
    return daemon.status()


SEARXNG_PROBES = {"general": "open source software", "news": "technology news", "it": "python package",
                  "science": "predictive coding"}


CONFIG_TEXT_LIMIT = 1 << 20          # bytes of the Web Cortex configuration read from a database another account owns


def _reads_only(path) -> bool:
    """Whether this account may read the instance database but not write it: the account that runs the containers
    in a two-account install (deploy/install.sh --idle with --searxng), which the installer makes a reader of the
    service account's database and nothing more. A missing or unreadable file is not such a case: the ordinary
    path reports it as before."""
    try:
        return os.path.isfile(path) and os.access(path, os.R_OK) and not os.access(path, os.W_OK)
    except (OSError, ValueError):
        return False


def _shared_config(path, *, closed=None):
    """The Web Cortex configuration read from a database this account does not own (resources.shared
    .read_database: read only, no link or FIFO, nothing of its schema trusted). The text is the other account's:
    bounded, and nested too deeply is malformed, never a crash."""
    from ..instance.errors import InstanceError
    from ..resources import shared
    from . import config as wconfig
    try:
        with shared.read_database(path) as db:
            if not shared.table(db, "meta"):
                raise InstanceError(f"{path} is not an instance database (no meta table)")
            row = db.execute("SELECT substr(value, 1, ?), length(value) FROM meta WHERE key=?",
                             (CONFIG_TEXT_LIMIT + 1, wconfig.META_KEY)).fetchone()
    except shared.NotAFile as error:
        raise InstanceError(f"the instance database is not read: {error}") from None
    text = row[0] if row else None
    if text is not None and (not isinstance(text, str) or len(text) > CONFIG_TEXT_LIMIT):
        raise InstanceError("the Web Cortex configuration in the instance database is not readable text")
    try:
        raw = shared.loads(text) if text else {}
    except ValueError as error:
        raise InstanceError(f"the Web Cortex configuration is malformed: {error}"[:300]) from None
    if not isinstance(raw, dict):
        raise InstanceError("the Web Cortex configuration is not an object")
    # WebConfig.from_json reads a damaged value as its cautious one (Wave 4 lane D); this account says what is wrong
    # instead, as before: the two values it acts on are checked as saved
    if not isinstance(raw.get("enabled", False), bool) or not isinstance(raw.get("searxng_url", ""), str):
        raise InstanceError("the Web Cortex configuration is malformed: enabled or searxng_url has the wrong type")
    if wconfig.damaged("searxng_url", raw.get("searxng_url", "")):
        try:
            from .state import _validate
            _validate("searxng_url", raw["searxng_url"])
        except ValidationError as error:
            raise ValidationError(f"searxng_url is not usable: {error}"[:300]) from None
    try:
        cfg = wconfig.WebConfig.from_json(json.dumps(raw))
    except (TypeError, ValueError) as error:
        raise InstanceError(f"the Web Cortex configuration is malformed: {error}"[:300]) from None
    if not isinstance(cfg.enabled, bool) or not isinstance(cfg.searxng_url, str):
        raise InstanceError("the Web Cortex configuration is malformed: enabled or searxng_url has the wrong type")
    if closed is not None:           # review4 L1: the damaged settings that keep web access off, by name
        closed.extend(wconfig.closed_by(raw))
    return cfg


# Host ports the other NeuroSciFi services publish or listen on (deploy/): the answer model, the memory models, the
# voice services, Pocket, the console, the web search daemon and the TensorRT-LLM comparison window's servers
# (scripts/trtllm_compare.py, 8812 to 8814). The read-only SearXNG path refuses them, and any port an override moved
# one of those services to (_reserved_ports).
SHARED_RESERVED_PORTS = frozenset({8811, 18441, 18442, 18431, 18432, 8765, 8766, 3210, 8812, 8813, 8814})
_PORT_SETTING = re.compile(r"^\s*(?:export\s+)?(NSF_[A-Z0-9_]*PORT)\s*=\s*[\"']?(\d{1,5})[\"']?\s*(?:#.*)?$")
# The owner's overrides of the services this account runs (deploy/*/run.sh read them; not in git). Only lines
# setting an NSF_..._PORT are read; nothing else in these files is looked at.
_PORT_OVERRIDES = (("NSF_INFERENCE_DIR", "inference", "vllm.env"), ("NSF_MEMORY_DIR", "memory", "memory.env"),
                   ("NSF_VOICE_DIR", "voice", "voice.env"))


def _reserved_ports(environ=None, home=None):
    """SHARED_RESERVED_PORTS, plus every NSF_..._PORT this account's environment or its service overrides set."""
    environ = os.environ if environ is None else environ
    ports = set(SHARED_RESERVED_PORTS)
    for name, value in environ.items():
        if name.startswith("NSF_") and name.endswith("PORT") and value.strip().isdigit():
            ports.add(int(value.strip()))
    base = Path(home) if home is not None else Path.home()
    for variable, folder, file in _PORT_OVERRIDES:
        path = Path(environ.get(variable) or base / ".config" / "neuroscifi" / folder) / file
        try:
            with open(path, encoding="utf-8", errors="replace") as handle:
                lines = handle.read(65536).splitlines()
        except OSError:
            continue
        for line in lines:
            match = _PORT_SETTING.match(line)
            if match:
                ports.add(int(match.group(2)))
    return ports


def _searxng_shared(a):
    """`nsf web searxng start|stop|status` by an account that may read the instance database but not write it.

    In a two-account install (deploy/install.sh --idle --searxng) SearXNG's unit, and the idle policy's reload of
    it, run as the account that may run containers, which reads the service account's database and may not write
    it. The ordinary path opened it to write (migration, the evidence sweep, setting searxng_url on a first start)
    and so could not start SearXNG there at all. This path writes nothing: it reads the Web Cortex configuration
    (whether web access is on, and searxng_url for the port), starts or stops the container, and when searxng_url
    is still empty says which command the database's owner runs once to use it. `health --probe` records what it
    found, so it stays with the account that owns the database."""
    from ..instance.errors import Conflict
    from . import state
    path = _db_path(a)
    if a.action == "health":
        raise Conflict("`nsf web searxng health` reads and records provider health in the instance database, which "
                       "this account may only read: run it as the account that owns "
                       f"{path} (deploy/install.sh: neuroscifi)")
    closed = []
    cfg = _shared_config(path, closed=closed)
    try:
        container = _searxng_container(cfg)
    except ValueError as error:          # a port that is not one
        raise ValidationError(f"searxng_url is not usable: {error}"[:300]) from None
    # The port comes from a database another account writes, and this account (which may run containers) publishes
    # it: never a privileged port, and never one the other NeuroSciFi services listen on, so a changed searxng_url
    # cannot make this account take the answer model's, the memory models', the voice services' or Pocket's port.
    port = int(container.port)
    if not 1024 <= port <= 65535 or port in _reserved_ports():
        raise ValidationError(f"searxng_url's port {port} is not allowed here: choose a port from 1024 to 65535 that "
                              "no other NeuroSciFi service uses (SearXNG's own default is 8888)")
    out = {"database": "read only (this account may not write it; nothing was written)"}
    if a.action == "start":
        if not cfg.enabled:
            raise Conflict(state.disabled_message(closed))
        out.update(container.start())
        if not cfg.searxng_url:
            out["configured"] = None
            out["note"] = ("SearXNG runs, but this individual does not use it yet: the database's owner runs once  "
                           f"nsf web config --db {path} --set 'searxng_url=\"{container.base_url}\"'")
        return out
    if a.action == "stop":
        out.update(container.stop())
        return out
    out["searxng"] = {"configured": bool(cfg.searxng_url), "url": cfg.searxng_url or None,
                      "container": container.status()}
    return out


def _searxng_entry(full, shared_path):
    """The handler of `nsf web searxng`: the ordinary path, or the read-only one for an account that may read the
    database but not write it (_reads_only)."""
    def entry(a):
        if a.action in ("start", "stop", "status", "health") and _reads_only(_db_path(a)):
            return shared_path(a)
        return full(a)
    return entry


MAC_SERVICE_TIMEOUT = 1800.0       # the machine's first start downloads its disk; then the control M7 and the start


def _mac_search() -> bool:
    """True where the search engine runs in NeuroSciFi's own small virtual machine (a Mac, MS-19: the machine layer's
    darwin adapters); on Linux the container is started here, as before."""
    from .. import machine
    return machine.current().adapters == "darwin"


def _mac_service(action, db_path) -> dict:
    """`nsf services ACTION search --json`, in its own process, and its one result. The stack is never imported here:
    webcortex.cli lies in the import closure of the MCS session (acceptance/mcs/pinned.py), which the stack is not."""
    import subprocess
    argv = [sys.executable, "-P", "-m", "neuroscifi.cli", "services", action, "search", "--json"]
    argv += ["--db", str(db_path)] if db_path else []
    try:
        done = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              timeout=MAC_SERVICE_TIMEOUT)
    except (OSError, subprocess.SubprocessError) as error:
        raise ValidationError(f"the search engine's service could not be asked ({type(error).__name__})") from None
    try:
        result = (json.loads(done.stdout).get("results") or [None])[0]
    except (ValueError, AttributeError):
        result = None
    if not isinstance(result, dict) or not result.get("detail"):
        why = ((done.stderr or "").strip().splitlines() or [""])[-1][:200]
        raise ValidationError(f"the search engine's service gave no answer (nsf services {action} search: exit status "
                              f"{done.returncode}{': ' + why if why else ''})")
    return result


def _mac_search_start(db_path):
    """On a Mac the search engine starts only through its service, which runs the control M7 first (decision D1):
    its address is set only once it is ready."""
    done = _mac_service("start", db_path)
    if done.get("state") != "ready":
        raise ValidationError(f"{done['detail']}" + (f" (then: {done['fix']})" if done.get("fix") else ""))
    return {"ok": True, "detail": done["detail"], "service": "ready"}


def _searxng_cmd(db, a, now):
    """start | stop | status | health [--probe]. `start` also sets searxng_url when it is empty, making SearXNG the
    primary general provider; `health --probe` sends one real query per category and records the outcome, which
    is what 'healthy' rests on."""
    from . import state
    cfg = state.get_config(db)
    container = _searxng_container(cfg)
    mac = _mac_search() if a.action in ("start", "stop") else None
    if a.action == "start":
        cfg = state.require_enabled(db)
        out = _mac_search_start(_db_path(a)) if mac else container.start()
        if not cfg.searxng_url:
            state.set_config(db, {"searxng_url": container.base_url}, now, by="nsf web searxng start")
            out["configured"] = container.base_url
        return out
    if a.action == "stop":
        if mac:
            return _mac_service("stop", _db_path(a))
        return container.stop()
    if a.action == "status":
        return {"searxng": _searxng_view(db, cfg, now)}
    out = {"searxng": _searxng_view(db, cfg, now, container=False), "probed": False}
    if not a.probe:
        out["note"] = "pass --probe to send one real query per category (general, news, it, science)"
        return out
    state.require_enabled(db)
    if not cfg.searxng_url:
        raise ValidationError("SearXNG is not configured (searxng_url is empty): run `nsf web searxng start`")
    from .types import Query, Usage
    kinds = {"general": "web", "news": "news", "it": "technical", "science": "academic"}
    services = build_services(db, _db_path(a))
    try:
        provider = next((p for p in services.registry.providers if p.name == "searxng"), None)
        probes = {}
        for category, text in SEARXNG_PROBES.items():
            budget = _budget(cfg, {"max_queries": 0, "max_requests": 10, "max_pages": 0, "max_seconds": 30})
            usage = Usage()
            started = time.perf_counter()
            try:
                results = provider.search(Query(text, kinds[category], purpose="nsf web searxng health --probe"),
                                          10, budget=budget, usage=usage)
                entry = {"ok": bool(results), "results": len(results), "dated": sum(
                    1 for r in results if r.published_at is not None), "error": None if results else "empty"}
            except Exception as exc:   # reported per category, never raised
                entry = {"ok": False, "results": 0, "dated": 0,
                         "error": f"{getattr(exc, 'code', None) or type(exc).__name__}: "
                                  f"{getattr(exc, 'detail', None) or exc}"[:300]}
            entry["latency"] = round(time.perf_counter() - started, 3)
            entry["engines"] = provider.last_attempts
            services.registry.record("searxng", entry["ok"], entry["latency"], entry["error"])
            probes[category] = entry
        services.persist(db, now)
    finally:
        services.close()
    out.update({"probed": True, "probes": probes, "searxng": _searxng_view(db, state.get_config(db), now,
                                                                            container=False)})
    return out


KEY_SOURCE_MAX = 4096


def _read_key_source(path) -> str:
    """The key source file named by --from-file, read only when nobody else could have read or swapped it: a regular
    file (not a symlink), owned by this user, with no group or other permission. Checked on the opened descriptor
    (O_NOFOLLOW), so the file checked is the file read."""
    import stat
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as exc:
        if exc.errno == errno.ELOOP:
            raise ValidationError(f"{path} is a symbolic link; name the key file itself, or pipe the key with "
                                  "--stdin") from None
        raise ValidationError(f"cannot read {path}: {exc.strerror or type(exc).__name__}") from None
    with os.fdopen(fd, "r", encoding="ascii", errors="replace") as fh:
        info = os.fstat(fh.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise ValidationError(f"{path} is not a regular file; name the key file itself, or pipe the key with "
                                  "--stdin")
        if info.st_uid != os.getuid():
            raise ValidationError(f"{path} is not owned by this user; copy the key into a file of your own "
                                  f"(chmod 600) or pipe it with --stdin")
        mode = stat.S_IMODE(info.st_mode)
        if mode & 0o077:
            raise ValidationError(f"{path} has mode {mode:04o}: group and others can reach the key, so it is not "
                                  f"stored. Run chmod 600 {path} and set it again (then delete the file), or pipe "
                                  "the key with --stdin")
        return fh.read(KEY_SOURCE_MAX)


def _provider_cmd(db, a, now):
    """status | set-key NAME (--from-file PATH | --stdin) | remove-key NAME. The key is never taken from argv
    (visible in ps and the shell history) and never printed: output says only "configured"."""
    from . import state
    from .providers import keys
    cfg = state.get_config(db)
    if a.action == "status":
        return {"providers": _keyed_view(db, cfg, now), "routing": _routing(db, cfg),
                "daily_provider_queries": cfg.daily_provider_queries}
    if not a.name:
        raise ValidationError(f"{a.action} needs the provider name: {', '.join(keys.KEYED)}")
    if a.action == "remove-key":
        removed = keys.remove_key(a.name)
        return {"provider": a.name, "removed": removed, "key": "missing", "routing": _routing(db, cfg)}
    if bool(a.from_file) == bool(a.stdin):
        raise ValidationError("set-key reads the key from --from-file PATH or --stdin, never from the command line")
    if a.from_file:
        text = _read_key_source(a.from_file)
    elif sys.stdin.isatty():
        import getpass
        text = getpass.getpass(f"{a.name} API key (not echoed): ")
    else:
        text = sys.stdin.read(KEY_SOURCE_MAX)
    try:
        path = keys.write_key(a.name, text)
    except keys.KeyProblem as exc:
        raise ValidationError(f"key not stored: {exc.detail}") from None
    view = _keyed_view(db, cfg, now)[a.name]
    return {"provider": a.name, "key": view["key"], "key_file": str(path), "state": view["state"],
            "daily_cap": view["daily_cap"], "routing": _routing(db, cfg),
            "note": "general and news queries now go to this provider first; each query counts against the daily "
                    "cap (daily_provider_queries); `nsf web provider status` shows today's use"}


def _search(db, a, now):
    from . import state
    state.require_enabled(db)
    services = build_services(db, _db_path(a))
    try:
        return web_search(db, services, a.query, kind=a.kind, limit=a.limit)
    finally:
        services.close()


def _fetch(db, a, now):
    from . import extract, orchestrator, safety, state
    from .types import Usage
    cfg = state.require_enabled(db)
    findings = orchestrator.screen(db, a.url, cfg)
    if findings:
        raise ValidationError(f"URL contains private data ({', '.join(sorted({f['kind'] for f in findings}))}); "
                              "it was not requested")
    budget = _budget(cfg, FETCH_BUDGET | {"max_bytes": 2 * cfg.max_document_bytes})
    usage = Usage()
    services = build_services(db, _db_path(a))
    try:
        result = services.fetcher.fetch(a.url, purpose="page", budget=budget, usage=usage)
        doc = safety.quarantine(extract.extract(result))
    finally:
        services.close()
    out = doc.to_json()
    text, markdown = out.pop("text", ""), out.pop("markdown", "")
    out.update({"text_chars": len(text or ""), "markdown_chars": len(markdown or ""), "notice": UNTRUSTED,
                "status": result.status, "usage": usage.to_json()})
    if a.markdown:
        out["markdown"] = markdown
    return out


def _run_task(db, a, task_id, *, resume=False):
    from . import orchestrator, state
    row = db.execute("SELECT mode FROM web_tasks WHERE id=?", (str(task_id),)).fetchone()
    if row is None or row[0] != orchestrator.ACT:     # an action does not need web access on (D-N7)
        state.require_enabled(db)
    services = build_services(db, _db_path(a))
    try:
        return (orchestrator.resume if resume else orchestrator.run)(db, task_id, services)
    finally:
        services.close()


def _cli_words(fn, *args, **kwargs):
    """Run a submission; a privacy refusal names the command-line override (--allow-private-terms), not the API
    argument."""
    from . import orchestrator
    try:
        return fn(*args, **kwargs)
    except ValidationError as exc:
        text = str(exc)
        if orchestrator.PRIVACY_OVERRIDE in text:
            raise ValidationError(text.replace(orchestrator.PRIVACY_OVERRIDE, "pass --allow-private-terms")) from None
        raise


# The owner's rule (2026-12-04): a person does not choose the kind of research. `--mode` stays parseable, hidden from
# --help, so an old script gets this sentence (exit 2, nothing queued) rather than a usage error.
ASK_MODE_REFUSED = ("--mode is no longer accepted: NeuroSciFi chooses the kind of research from the question. Run the "
                    "same command without --mode.")
MONITOR_MODE_REFUSED = ("--mode is no longer accepted: every new monitor is a continuous investigation. Run the same "
                        "command without --mode.")

# The kinds' names as a person reads them (console.js MODE_LABELS; keep both in step).
KIND_NAMES = {"quick_lookup": "Quick lookup", "deep_research": "Deep research", "fact_verification": "Check a claim",
              "comparative": "Compare options", "scientific": "Scientific literature",
              "technical": "Technical (packages, releases, advisories)", "continuous": "Continuous investigation",
              "change_detection": "What changed", "gap_resolution": "Fill a knowledge gap"}


def _refuse_mode(handler, sentence):
    """The handler, except that a command given --mode prints `sentence` on stderr and exits 2 before anything is
    opened or queued."""
    def wrapped(args):
        if getattr(args, "mode", None) is not None:
            print(sentence, file=sys.stderr)
            return 2
        return handler(args)
    return wrapped


def chosen_words(task) -> list[str] | None:
    """How the kind of a task submitted without one was chosen, in two lines a person reads (kind_choice's record:
    the kind's name and the reason, then who chose); None for a task with no record (the kind_choice switch off)."""
    choice = task.get("choice") if isinstance(task, dict) else None
    if not choice:
        return None
    if choice["by"] == "model":
        who = "Chosen by the local model."
    elif choice.get("fallback"):
        who = f"Chosen from the wording; the local model was not used: {choice['fallback_words']}."
    else:
        who = "Chosen by a fixed rule."
    return [f"{KIND_NAMES.get(choice['mode'], choice['mode'])}: {choice['because_words']}", who]


def _with_choice(task):
    words = chosen_words(task)
    return task | {"chosen": words} if words else task


def _ask(db, a, now):
    """Submit and run a research task; the kind is chosen from the question (kind_choice), and the output says how
    (`chosen`). A question about how the individual's own understanding changed is answered from the stored history
    (evolution.changes; --web researches it on the web instead: T1-04). A question that only points back ("Is that
    version secure?") is refused with a request to name the subject: a command line has no earlier question to take
    it from (T1-10)."""
    from . import evolution, intent, orchestrator
    topic = None if a.web else intent.history_topic(a.objective)
    if topic:
        return {"kind": "history", "objective": " ".join(a.objective.split()), "topic": topic,
                "history": evolution.changes(db, topic, now),
                "note": "answered from stored knowledge versions, evidence and hypotheses; no web search was made "
                        "(add --web to research the question on the web)"}
    from . import projects
    follow = None if intent.resume_intent(projects.parse(a.objective)["rest"]) else intent.followup(a.objective)
    if follow:
        raise ValidationError(follow["clarify"])
    budget = _json_arg(a.budget_json, "--budget-json") if a.budget_json else None
    task = _cli_words(orchestrator.submit, db, a.objective, now, budget=budget, origin="cli",
                      authorization=orchestrator.AUTHORIZED_DISCLOSURE if a.allow_private_terms else None,
                      surface="cli", project=a.project, resume=True)
    if "id" not in task:            # V1 K3, K4: a state card, a project choice or one question; nothing was queued
        return task
    if a.queue:
        return _with_choice(task) | {"note": "queued for the worker (nsf web work)"}
    return _with_choice(_with_caution(db, _run_task(db, a, task["id"])))


def _with_caution(db, task):
    """ADR-065 (Wave 4 lane D): a finished task's report with the owner's caution where a statement rests on sources
    that cannot be shown independent (display only; computed for this output)."""
    from . import caution
    from .types import TERMINAL_STATES
    if isinstance(task, dict) and isinstance(task.get("result"), dict) and task.get("status") in TERMINAL_STATES:
        return task | {"caution": caution.for_report(db, task["id"], task["result"])}
    return task


def _tasks(db, a, now):
    from . import orchestrator
    return orchestrator.listing(db, status=a.status, limit=a.limit)


def _show(db, a, now):
    from . import orchestrator
    return _with_caution(db, orchestrator.get(db, a.task))


def _evidence(db, a, now):
    from . import orchestrator
    return orchestrator.evidence(db, a.task)


def _cancel(db, a, now):
    from . import orchestrator
    return orchestrator.cancel(db, a.task, now)


def _resume(db, a, now):
    """`nsf web resume`: the owner asks for the task, so quiet never holds it (background.asked_by_owner)."""
    from .. import background
    from . import state
    task = state.task(db, a.task)
    if task["status"] not in ("partial", "cancelled", "completed"):        # those are refused by resume itself
        with store.write(db):
            background.asked_by_owner(db, task["id"], task["origin"], now)
    return _run_task(db, a, a.task, resume=True)


def _requeue(db, a, now):
    from . import orchestrator
    return orchestrator.requeue(db, a.task, now, origin="cli", decides_action=True)


def _discover_feeds(db, a, now):
    """`feeds discover URL`: fetch one page and list the RSS/Atom feeds it advertises (crawl.discover_feeds);
    --add adds them to the feed list."""
    from . import crawl, orchestrator, state
    from .types import Usage
    cfg = state.require_enabled(db)
    findings = orchestrator.screen(db, a.url, cfg)
    if findings:
        raise ValidationError(f"URL contains private data ({', '.join(sorted({f['kind'] for f in findings}))}); "
                              "it was not requested")
    budget, usage = _budget(cfg, FETCH_BUDGET | {"max_bytes": 2 * cfg.max_document_bytes}), Usage()
    services = build_services(db, _db_path(a))
    try:
        result = services.fetcher.fetch(a.url, purpose="page", budget=budget, usage=usage)
    finally:
        services.close()
    found = crawl.discover_feeds(result.body, result.final_url) if result.content_type in crawl.HTML_TYPES else []
    out = {"url": a.url, "final_url": result.final_url, "feeds": found, "notice": UNTRUSTED, "usage": usage.to_json()}
    if a.add and found:
        known = state.get_feeds(db)
        out["feeds_added"] = [f for f in found if f not in known][:max(0, state.MAX_FEEDS - len(known))]
        if out["feeds_added"]:
            state.set_feeds(db, known + out["feeds_added"], now)
    elif found:
        out["note"] = "add one with `nsf web feeds add URL`, or all with --add"
    return out


def _crawl(db, a, now):
    """`crawl URL...`: investigate these sources - a bounded same-site crawl into a research task (mode
    deep_research, origin cli): every page read is a recorded source, then the usual evaluation, report and
    consolidation."""
    from . import orchestrator
    urls = list(dict.fromkeys(a.urls))
    objective = "Investigate these sources: " + " ".join(urls)
    if len(objective) > orchestrator.MAX_OBJECTIVE:
        objective = objective[:orchestrator.MAX_OBJECTIVE - 1] + "…"
    task = _cli_words(orchestrator.submit, db, objective, now, mode="deep_research", origin="cli",
                      budget={"max_pages": a.max_pages, "max_depth": a.depth},
                      context={"crawl": {"seeds": urls, "max_pages": a.max_pages, "max_depth": a.depth}},
                      authorization=orchestrator.AUTHORIZED_DISCLOSURE if a.allow_private_terms else None)
    if a.queue:
        return task | {"note": "queued for the worker (nsf web work)"}
    return _run_task(db, a, task["id"])


def _feeds(db, a, now):
    from . import state
    if a.feeds_action == "discover":
        return _network_errors(_discover_feeds)(db, a, now)
    if a.feeds_action == "add":
        feeds = state.add_feed(db, a.url, now)
    elif a.feeds_action == "remove":
        feeds = state.remove_feed(db, a.url, now)
    else:
        feeds = state.get_feeds(db)
    return {"feeds": feeds, "count": len(feeds), "max": state.MAX_FEEDS,
            "note": "feeds are searched by every research task and read first by monitors"}


def _cache(db, a, now):
    """`cache stats` | `cache prune`: retention by config.cache_max_age_days and config.cache_max_bytes (runs now,
    not on the hourly schedule the worker and the timer use). The cache file is opened only if it exists."""
    from . import state
    from .services import cache_path
    path = _db_path(a)
    if a.cache_action == "stats" or not cache_path(path).exists():
        return {"public_cache": _cache_stats(path)}
    from .cache import PublicCache
    cfg = state.get_config(db)
    cache = PublicCache(cache_path(path))
    try:
        pruned = cache.prune(now, max_bytes=int(cfg.cache_max_bytes),
                             max_age_seconds=float(cfg.cache_max_age_days) * 86400.0)
        return {"pruned": pruned, "max_bytes": cfg.cache_max_bytes, "max_age_days": cfg.cache_max_age_days,
                "public_cache": {"exists": True, **cache.stats()}}
    finally:
        cache.close()


def _knowledge(db, a, now):
    from . import caution, knowledge, state
    if a.topic:
        out = knowledge.query(db, a.topic, now, limit=a.limit)
    else:
        statuses = [a.status] if a.status else list(state.LIVE_KNOWLEDGE)
        cfg = state.get_config(db)
        items = knowledge.rows(db, f"status IN ({','.join('?' * len(statuses))})", tuple(statuses))
        out = {"as_of": now, "statuses": statuses, "count": len(items),
               "items": [knowledge.describe(db, item, now, cfg) for item in items[-a.limit:]]}
    for item, shown in zip(out["items"], caution.for_knowledge(db, out["items"])):   # ADR-065: display only
        if shown:
            item["caution"] = shown
    return out


def _pairs(items, flag) -> dict:
    out = {}
    for item in items or []:
        name, eq, value = item.partition("=")
        if not eq or not name.strip():
            raise ValidationError(f"{flag} takes NAME=VALUE, got «{item}»")
        out[name.strip()] = value
    return out


def _whatif(db, a, now):
    """`nsf web whatif TASK`: V1 K11, exact arithmetic on the task's figures (whatif.py); writes only with --keep."""
    from . import whatif
    return whatif.calculate(db, a.task, figures=_pairs(a.figure, "--figure"), result=a.result, holds=a.holds,
                            change=_pairs(a.change, "--change"), vary=a.vary, keep=a.keep, now=now)


def _memory(db, a, now):
    """`nsf web memory`: semantic memory retrieval (semantic.py). status; config sets the switch, the two
    endpoints (inference providers `embed` and `rerank`) and the retrieval settings. The API key stays in a file."""
    from ..inference import config as iconfig
    from . import semantic
    if a.memory_action == "config":
        changes = {}
        if a.memory_enable is not None:
            changes["enabled"] = a.memory_enable
        if getattr(a, "memory_contradictions", None) is not None:
            changes["contradictions"] = a.memory_contradictions
        for item in a.set or []:
            key, sep, raw = item.partition("=")
            if not sep:
                raise ValidationError("--set takes KEY=JSON")
            try:
                changes[key.strip()] = json.loads(raw)
            except json.JSONDecodeError:
                raise ValidationError(f"--set {key}: value is not JSON") from None
        if changes:
            semantic.set_config(db, changes, now)
        for provider in ("embed", "rerank"):
            endpoint = {}
            for flag, field in (("url", "base_url"), ("model", "model")):
                value = getattr(a, f"{provider}_{flag}")
                if value is not None:
                    endpoint[field] = value
            if a.key_file is not None:
                endpoint["key_file"] = a.key_file
            if endpoint and (len(endpoint) > 1 or "key_file" not in endpoint
                             or iconfig.get_config(db, provider).configured):
                iconfig.set_config(db, endpoint, now, provider=provider)
        semantic.clear()            # another model's vectors must not be compared with this one's
    elif a.memory_action == "clear":
        semantic.clear()
    return semantic.status(db)


def _review(db, a, now):
    from . import knowledge
    return knowledge.review(db, a.id, bool(a.accept), now, note=a.note or "")


def _refresh(db, a, now):
    from . import knowledge
    task = knowledge.refresh(db, a.id, now, origin="cli")   # the owner's refresh, not autonomous research
    return _run_task(db, a, task["id"]) if a.run else task


def _monitor(db, a, now):
    from . import scheduler
    if a.monitor_action == "add":
        budget = _json_arg(a.budget_json, "--budget-json") if a.budget_json else None
        return scheduler.monitor_add(db, a.topic, now, interval=a.interval_hours * 3600.0, mode="continuous",
                                     budget=budget, authorized_by="owner")
    if a.monitor_action == "list":
        return scheduler.monitor_list(db, status=a.status)
    return {"pause": scheduler.monitor_pause, "resume": scheduler.monitor_resume,
            "stop": scheduler.monitor_stop}[a.monitor_action](db, a.id, now)


def _tick(db, a, now):
    from . import scheduler, state
    if not state.get_config(db).enabled:
        return scheduler.tick(db, now, None, max_tasks=a.max_tasks, queue=a.queue)
    services = build_services(db, _db_path(a))
    try:
        return scheduler.tick(db, now, services, max_tasks=a.max_tasks, queue=a.queue)
    finally:
        services.close()


def _curiosity(db, a, now):
    from . import curiosity, state
    ranked = curiosity.rank(db, now, limit=a.limit)
    out = {"as_of": now, "candidates": ranked, "proposed": []}
    if a.propose:
        from ..instance.errors import Conflict
        state.require_enabled(db)
        for candidate in [c for c in ranked if not c.get("excluded")][:a.propose]:
            try:
                out["proposed"].append(curiosity.propose(db, candidate, now))
            except Conflict as exc:   # the web question budget is spent: stop proposing
                out["stopped"] = str(exc)
                break
        out["note"] = "proposals wait for the owner: answer each with `nsf resolve ID TEXT --confirm|--reject`"
    return out


def _predictions(db, a, now):
    from . import predictions
    return predictions.due(db, now) if a.due else predictions.listing(db, limit=a.limit)


def _deps(db, a, now):
    from . import deps
    from . import state
    if a.no_network:
        return deps.run(db, _db_path(a), now, network=False, root=a.root)
    state.require_enabled(db)
    services = build_services(db, _db_path(a))
    try:
        return deps.run(db, _db_path(a), now, services=services, audit=a.audit, queue=a.queue, root=a.root,
                        clock=services.clock)
    finally:
        services.close()


def _work(a):
    """Long-running worker (systemd neuroscifi-webcortex.service). SIGTERM/SIGINT: the task in progress finishes
    and checkpoints, then the loop exits."""
    import signal
    import threading
    from . import scheduler, state
    path = _db_path(a)
    db = store.open_existing(path)
    from . import orchestrator
    for line in orchestrator.settle_sandbox():      # security re-review P4-5: what a cut-off command left, settled
        print(f"nsf web work: {line}", file=sys.stderr)
    try:
        from . import orchestrator
        if not state.get_config(db).enabled and orchestrator.actions_open(db, time.time()):     # D-N7
            print("nsf web work: web access is disabled; only action tasks run until it is enabled", file=sys.stderr)
        elif a.once:
            state.require_enabled(db)
        elif not state.get_config(db).enabled:
            print("nsf web work: web access is disabled; waiting until it is enabled", file=sys.stderr)
    finally:
        db.close()
    stop = threading.Event()
    previous = {}

    def request_stop(signum, frame):
        print(f"nsf web work: signal {signum}; finishing the current task", file=sys.stderr)
        stop.set()

    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            previous[sig] = signal.signal(sig, request_stop)
        except ValueError:   # not the main thread (embedded use): rely on `stop` only
            pass
    try:
        options = dict(SERVICES_OPTIONS)
        result = scheduler.work(path, once=a.once, stop=stop, poll=a.poll, sleep=stop.wait,
                                max_tasks=a.max_tasks, **options)
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)
    result["stopped_by_signal"] = stop.is_set()
    return result


def _bench(a):
    try:
        from .bench import main as bench_main
    except ImportError as exc:
        print(f"nsf: the Web Cortex benchmark is not available in this installation ({exc})", file=sys.stderr)
        return 2
    code = bench_main(list(a.extra))
    return code if isinstance(code, int) else 0


def _mcp(a):
    from . import mcp
    return mcp.serve(_db_path(a), services_factory=build_services)


def _archive(db, a, now):
    from . import knowledge
    return knowledge.archive(db, a.id, now, note=a.note or "")


def _reject(db, a, now):
    from . import knowledge
    return knowledge.reject(db, a.id, now, note=a.note or "")


def _forget(db, a, now):
    from . import knowledge
    return knowledge.forget(db, a.id, now)


def _replacements(db, a, now):
    from . import knowledge
    return {"replacements": knowledge.replacements(db, limit=a.limit),
            "note": "replacements the supersession rule made without asking you, newest first; "
                    "`nsf web revert ID` brings back the replaced version exactly"}


def _revert(db, a, now):
    from . import knowledge
    return knowledge.revert(db, a.id, now)


# ---- registration ----------------------------------------------------------------------------------------------

def _switch(p, name, dest, help_on, help_off):
    group = p.add_mutually_exclusive_group()
    group.add_argument(f"--{name}", dest=dest, action="store_true", default=None, help=help_on)
    group.add_argument(f"--no-{name}" if name != "enable" else "--disable", dest=dest, action="store_false",
                       help=help_off)


def register(sub):
    from ..instance.cli import run, with_db
    from .types import QUERY_KINDS
    web = sub.add_parser("web", help="Web Cortex: governed public-web research (off until enabled)")
    wsub = web.add_subparsers(dest="web_command", required=True, metavar="WEB_COMMAND")

    def cmd(name, handler, help_text, *, db=True):
        p = wsub.add_parser(name, help=help_text)
        store.add_db_argument(p)
        p.set_defaults(handler=with_db(_network_errors(handler)) if db else handler)
        return p

    p = cmd("config", _config, "show or change this individual's Web Cortex configuration")
    _switch(p, "enable", "enable", "enable web access", "disable web access")
    _switch(p, "autonomous", "autonomous", "allow timer-driven refresh and curiosity research", "forbid it")
    _switch(p, "pocket-research", "pocket_research", "let paired Pocket devices submit research", "forbid it")
    _switch(p, "browser", "browser", "permit sandboxed JavaScript rendering", "forbid it")
    _switch(p, "question-render", "question_render", "allow automatic rendering for non-news questions too",
            "limit automatic rendering to timely questions")
    _switch(p, "news-render", "news_render",
            "allow automatic foreground rendering (default)",
            "disable automatic rendering unless --browser is on")
    _switch(p, "memory-check", "memory_check",
            "the answer model confirms that memory states the answer before memory answers without the web (default)",
            "memory answers whenever its statements share enough of the question's words (0.7.0)")
    _switch(p, "search-browser-ua", "search_browser_ua",
            "let the search daemon's scrapers send browser User-Agent strings (impersonation; ADR-032)",
            "honest User-Agent only (default; needs `npm run patch-ua`)")
    p.add_argument("--read-ahead", type=_positive_int, metavar="N",
                   help="pages a research task may fetch at once while reading, one per site (default 4; 1 = one at "
                        "a time for every task)")
    p.add_argument("--set", action="append", metavar="KEY=JSON", help="set one field, e.g. --set 'engines=[\"bing\"]'")
    p.add_argument("--forget-own-text", action="store_true",
                   help="remove every record of what this individual's own answers stated (own_text_provenance's "
                        "fingerprints, ADR-067); with the setting off they are already not read")

    cmd("status", _status, "configuration, provider health, daemon, cache, tasks and executing node")
    p = cmd("health", _health, "check the open-webSearch daemon; --probe also asks each structured provider once")
    p.add_argument("--probe", action="store_true")
    p = cmd("daemon", _daemon_cmd, "start, stop or inspect the loopback open-webSearch daemon")
    p.add_argument("action", choices=("start", "stop", "status"))

    p = cmd("searxng", _searxng_cmd, "start, stop, inspect or probe the loopback SearXNG container (ADR-034)")
    p.set_defaults(handler=_searxng_entry(with_db(_network_errors(_searxng_cmd)), run(_searxng_shared)))
    p.add_argument("action", choices=("start", "stop", "status", "health"))
    p.add_argument("--probe", action="store_true", help="health: one real query per category")

    from .providers.keys import KEYED
    p = cmd("provider", _provider_cmd, "keyed search providers (Brave): status, set-key from a file or stdin, "
                                       "remove-key; the key is never printed")
    p.add_argument("action", choices=("status", "set-key", "remove-key"))
    p.add_argument("name", nargs="?", choices=KEYED)
    p.add_argument("--from-file", metavar="PATH", help="set-key: read the key from this file (holding only the key)")
    p.add_argument("--stdin", action="store_true", help="set-key: read the key from standard input (prompted "
                                                        "without echo on a terminal)")

    p = cmd("search", _search, "discovery only: one privacy-screened query through the providers")
    p.add_argument("query")
    p.add_argument("--kind", choices=QUERY_KINDS, default="web")
    p.add_argument("--limit", type=_positive_int, default=8)
    p = cmd("fetch", _fetch, "fetch, extract and quarantine one URL through the safe fetcher")
    p.add_argument("url")
    p.add_argument("--markdown", action="store_true", help="include the Markdown reading view")

    p = cmd("ask", _ask, "submit a research task and run it here (or --queue it for the worker); the kind of research "
                         "is chosen from the question")
    p.set_defaults(handler=_refuse_mode(p.get_default("handler"), ASK_MODE_REFUSED))
    p.add_argument("objective")
    p.add_argument("--mode", help=argparse.SUPPRESS)
    p.add_argument("--web", action="store_true",
                   help="research the question on the web even when it asks how this individual's own understanding "
                        "changed (answered from stored history otherwise)")
    p.add_argument("--budget-json", help='budget fields, e.g. {"max_pages": 4}')
    p.add_argument("--queue", action="store_true", help="only enqueue; `nsf web work` runs it")
    p.add_argument("--allow-private-terms", action="store_true",
                   help="authorise disclosing private data the objective contains (owner-approved-disclosure)")
    p.add_argument("--project", help="the project this is for; it stays active for the next questions asked here "
                                     "until another is named (same as starting the question with «for project NAME:»)")
    p = cmd("crawl", _crawl, "investigate these sources: a bounded same-site crawl from URL(s) into a research task")
    p.add_argument("urls", nargs="+", metavar="URL")
    p.add_argument("--max-pages", type=_positive_int, default=10, help="pages to read (default 10; budget ceiling "
                                                                       "applies)")
    p.add_argument("--depth", type=_count, default=1, help="link depth from the seeds (default 1, at most 3; the "
                                                           "budget ceiling applies)")
    p.add_argument("--queue", action="store_true", help="only enqueue; `nsf web work` runs it")
    p.add_argument("--allow-private-terms", action="store_true",
                   help="authorise disclosing private data the URLs contain (owner-approved-disclosure)")
    p = cmd("tasks", _tasks, "list research tasks")
    p.add_argument("--status")
    p.add_argument("--limit", type=_positive_int, default=50)
    for name, handler, help_text in (("show", _show, "a task and its report"),
                                     ("evidence", _evidence, "sources, claims, links and episode log of a task"),
                                     ("cancel", _cancel, "cancel a task"),
                                     ("resume", _resume, "continue an interrupted task from its checkpoint"),
                                     ("requeue", _requeue, "queue a failed task again (same id) or continue a "
                                                           "partial/cancelled one as a linked new task")):
        cmd(name, handler, help_text).add_argument("task")
    p = cmd("whatif", _whatif, "what if a figure of a task's conclusion were different: exact arithmetic on its "
                               "records, the value at which the conclusion flips; writes nothing unless --keep")
    p.add_argument("task")
    p.add_argument("--figure", action="append", metavar="NAME=VALUE", help="a figure: k:ID (the value knowledge item "
                   "ID states; k:ID.N its N-th), or a value you state (2027-01-14, 9 days, 1.2 kg, USD 300, 15%%)")
    p.add_argument("--result", required=True, metavar="EXPR", help="what is computed, e.g. 'ships + transit'")
    p.add_argument("--holds", metavar="OP EXPR", help="the conclusion, e.g. '<= deadline'")
    p.add_argument("--change", action="append", metavar="NAME=VALUE", help="the alternative value of a figure")
    p.add_argument("--vary", metavar="NAME", help="the figure whose flipping value is computed (default: the one "
                                                  "changed)")
    p.add_argument("--keep", action="store_true", help="keep the calculation in the imagined store (never evidence)")

    p = cmd("knowledge", _knowledge, "what is known about TOPIC, or list knowledge items")
    p.add_argument("topic", nargs="?")
    p.add_argument("--status", choices=("provisional", "accepted", "stale", "archived", "rejected", "superseded"))
    p.add_argument("--limit", type=_positive_int, default=50)
    p = cmd("memory", _memory, "semantic memory retrieval: status, config (off until configured; lexical "
            "ranking otherwise)")
    p.add_argument("memory_action", nargs="?", default="status", choices=("status", "config", "clear"))
    _switch(p, "enable", "memory_enable", "rank memory by meaning when the endpoints answer",
            "rank memory by its words only (default)")
    _switch(p, "contradictions", "memory_contradictions",
            "with memory ranked by meaning: also compare a new statement with the stored one that says the same "
            "in other words (default)", "compare a new statement only with knowledge that shares its key words")
    p.add_argument("--embed-url", help="OpenAI-compatible base of the embedding model, e.g. "
                                       "http://127.0.0.1:18441/v1 ('' to unset)")
    p.add_argument("--embed-model", help="served name of the embedding model ('' = the first one listed)")
    p.add_argument("--rerank-url", help="base of the reranker (/rerank), e.g. http://127.0.0.1:18442/v1 ('' to unset)")
    p.add_argument("--rerank-model", help="served name of the reranker ('' = the first one listed)")
    p.add_argument("--key-file", help="absolute path of the API key file of both memory endpoints (deploy/memory: "
                                      "~/.config/neuroscifi/memory/api_key)")
    p.add_argument("--set", action="append", metavar="KEY=JSON", help="set one retrieval setting, e.g. --set floor=0.05")
    p = cmd("review", _review, "accept or reject a knowledge item")
    p.add_argument("id", type=int)
    verdict = p.add_mutually_exclusive_group(required=True)
    verdict.add_argument("--accept", action="store_true")
    verdict.add_argument("--reject", action="store_true")
    p.add_argument("--note")
    p = cmd("refresh", _refresh, "queue a fact-verification task for a knowledge item (--run runs it here)")
    p.add_argument("id", type=int)
    p.add_argument("--run", action="store_true")
    for name, handler in (("archive", _archive), ("reject", _reject)):
        p = cmd(name, handler, f"{name} a knowledge item")
        p.add_argument("id", type=int)
        p.add_argument("--note")
    cmd("forget", _forget, "forget a knowledge item and every version of it").add_argument("id", type=int)
    p = cmd("replacements", _replacements, "replacements the supersession rule made without asking (newest first)")
    p.add_argument("--limit", type=_positive_int, default=50)
    cmd("revert", _revert, "undo one replacement the supersession rule made: the previous version comes back "
        "exactly").add_argument("id", type=int)

    p = wsub.add_parser("monitor", help="continuous investigation of a topic")
    msub = p.add_subparsers(dest="monitor_action", required=True)

    def monitor_cmd(action):
        q = msub.add_parser(action)
        store.add_db_argument(q)
        q.set_defaults(handler=with_db(_monitor))
        return q

    q = monitor_cmd("add")      # every new monitor is a continuous investigation; saved ones keep their kind
    q.set_defaults(handler=_refuse_mode(q.get_default("handler"), MONITOR_MODE_REFUSED))
    q.add_argument("topic")
    q.add_argument("--interval-hours", type=_hours, required=True)
    q.add_argument("--mode", help=argparse.SUPPRESS)
    q.add_argument("--budget-json")
    monitor_cmd("list").add_argument("--status", choices=("proposed", "active", "paused", "stopped"))
    for action in ("pause", "resume", "stop"):
        monitor_cmd(action).add_argument("id", type=int)

    p = wsub.add_parser("feeds", help="RSS/Atom feeds searched by research tasks (read first by monitors)")
    fsub = p.add_subparsers(dest="feeds_action", required=True)
    for action in ("add", "remove", "list", "discover"):
        q = fsub.add_parser(action, help="list the feeds a page advertises (--add adds them)"
                            if action == "discover" else None)
        store.add_db_argument(q)
        q.set_defaults(handler=with_db(_feeds))
        if action != "list":
            q.add_argument("url")
        if action == "discover":
            q.add_argument("--add", action="store_true", help="add every discovered feed to the list")
    p = cmd("cache", _cache, "public cache: stats, or prune by the configured age and size limits")
    p.add_argument("cache_action", choices=("stats", "prune"))

    p = cmd("tick", _tick, "one timer pass: due monitors; refresh and curiosity when autonomous")
    p.add_argument("--queue", action="store_true", help="queue the tasks for the worker instead of running them")
    p.add_argument("--max-tasks", type=_count)
    p = cmd("work", run(_work), "worker: run queued tasks (SIGTERM finishes the current task, then exits)",
            db=False)
    p.add_argument("--once", action="store_true", help="return when nothing is runnable")
    p.add_argument("--poll", type=float, default=5.0, help="seconds between queue checks")
    p.add_argument("--max-tasks", type=_count)

    from . import autonomy, nodes
    p = cmd("autonomy", autonomy.cli, "controlled autonomy (D4): status, enable, disable, set limits, candidates")
    p.add_argument("autonomy_action", nargs="?", default="status",
                   choices=("status", "enable", "disable", "set", "candidates", "idle"))
    p.add_argument("--policy-json", help='set: e.g. \'{"autonomous_daily": {"searches": 10}}\'')
    p.add_argument("--limit", type=_positive_int, default=10)
    p = cmd("node", nodes.cli, "research nodes: list nodes and pending attested enrolments, enrol (approve) one by "
            "its fingerprint, reject, revoke (RD-11, ADR-042)")
    p.add_argument("node_action", choices=("list", "enrol", "reject", "revoke"))
    p.add_argument("label", nargs="?", help="enrol: the node's name (hand-off target); revoke: the node to revoke")
    p.add_argument("--fingerprint", help="enrol/reject: the key fingerprint the device shows (compare it first)")

    p = cmd("curiosity", _curiosity, "rank what would be most informative to research next")
    p.add_argument("--limit", type=_positive_int, default=10)
    p.add_argument("--propose", type=_count, default=0, metavar="N",
                   help="create N research proposals that wait for the owner's confirmation")
    p = cmd("predictions", _predictions, "recorded predictions about knowledge")
    p.add_argument("--due", action="store_true")
    p.add_argument("--limit", type=_positive_int, default=100)

    p = cmd("deps", _deps, "Scenario C: newer stable releases and security advisories of the libraries in use")
    p.add_argument("--audit", action="store_true", help="advisories only (installed Python packages, npm locks)")
    p.add_argument("--no-network", action="store_true", help="inventory only")
    p.add_argument("--queue", action="store_true", help="queue the research task instead of running it here")
    p.add_argument("--root", help=argparse.SUPPRESS)

    p = wsub.add_parser("bench", add_help=False, help="Web Cortex benchmark (arguments are passed through)")
    p.set_defaults(handler=_bench, passthrough=True)
    p = wsub.add_parser("mcp", help="MCP server over stdio (read-mostly research tools)")
    store.add_db_argument(p)
    p.set_defaults(handler=_mcp)
